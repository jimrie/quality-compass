"""End-to-end run of the app in sample mode (no API key needed)."""
import os
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
os.environ.pop("ANTHROPIC_API_KEY", None)


def button(at, label):
    return next(b for b in at.button if b.label == label)


def test_sample_mode_flow():
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("Sample mode" in i.value for i in at.info)

    button(at, "Analyze request").click().run()
    assert not at.exception
    assert [t.label for t in at.tabs][:2] == ["Questions (5)", "Risks (7)"]
    assert button(at, "Update plan").disabled  # updating needs an API key


def test_start_new_request_resets():
    at = AppTest.from_file(APP, default_timeout=30).run()
    button(at, "Analyze request").click().run()
    button(at, "Start a new request").click().run()
    assert "plan" not in at.session_state
    assert button(at, "Analyze request")


def test_sample_mode_rejects_other_requests():
    at = AppTest.from_file(APP, default_timeout=30).run()
    select = next(s for s in at.selectbox if s.label == "Start from an example")
    select.set_value("Write my own").run()
    at.text_area[0].input("Let customers cancel appointments online.").run()
    button(at, "Analyze request").click().run()
    assert any("Sample mode only includes" in w.value for w in at.warning)
    assert "plan" not in at.session_state


def test_answering_questions_updates_plan(monkeypatch):
    """Live mode with a fake model: answers go back to the model and the plan updates."""
    from compass import core

    sample = (Path(APP).parent / "examples" / "sample_response.md").read_text()
    updated = sample.replace(
        "Needs clarification before test planning — the request doesn't say whether "
        "dragging can also change the time, how technicians are notified, or how "
        "conflicts are handled.",
        "Ready for test planning — the remaining details are answered.")
    calls = []

    def fake_call(messages, version, model, api_key):
        calls.append([m["content"] for m in messages])
        return sample if len(calls) == 1 else updated

    monkeypatch.setattr(core, "call_model", fake_call)
    at = AppTest.from_file(APP, default_timeout=30)
    at.secrets["ANTHROPIC_API_KEY"] = "test-key"
    at.run()
    select = next(s for s in at.selectbox if s.label == "Start from an example")
    select.set_value("Drag-and-drop scheduling").run()
    button(at, "Analyze request").click().run()
    assert not at.exception
    assert not button(at, "Update plan").disabled

    # Clicking with no answers warns and does not call the model again.
    button(at, "Update plan").click().run()
    assert any("Add at least one answer" in w.value for w in at.warning)
    assert len(calls) == 1

    at.text_input[0].input("Only the technician, not the time").run()
    button(at, "Update plan").click().run()
    assert not at.exception
    assert len(calls) == 2
    assert "1. Only the technician, not the time" in calls[1][-1]
    assert at.session_state.plan.ready is True
    assert len(at.session_state.messages) == 4


def test_incomplete_response_shows_reason_and_no_plan(monkeypatch):
    from compass import core

    def fake_call(messages, version, model, api_key):
        raise core.IncompleteResponseError("The response hit the token limit and was cut off.")

    monkeypatch.setattr(core, "call_model", fake_call)
    at = AppTest.from_file(APP, default_timeout=30)
    at.secrets["ANTHROPIC_API_KEY"] = "test-key"
    at.run()
    select = next(s for s in at.selectbox if s.label == "Start from an example")
    select.set_value("Drag-and-drop scheduling").run()
    button(at, "Analyze request").click().run()
    assert not at.exception
    assert any("token limit" in e.value for e in at.error)
    assert "plan" not in at.session_state
    assert at.session_state.messages == []  # failed turn is removed so a retry starts clean
