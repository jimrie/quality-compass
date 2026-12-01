import csv
import json

import pytest

import eval_lib
import grade
import run_eval

FR001 = eval_lib.load_answer_keys(["FR-001"])[0]
FR005 = eval_lib.load_answer_keys(["FR-005"])[0]


def test_load_answer_keys_filters_and_validates():
    all_ids = [k["id"] for k in eval_lib.load_answer_keys()]
    assert all_ids == sorted(all_ids)
    assert all_ids[:5] == ["FR-001", "FR-002", "FR-003", "FR-004", "FR-005"]
    assert [k["id"] for k in eval_lib.load_answer_keys(["FR-003", "FR-001"])] == \
        ["FR-001", "FR-003"]
    with pytest.raises(ValueError, match="FR-999"):
        eval_lib.load_answer_keys(["FR-999"])


def test_score_from_judgment_full_recall():
    judgment = {
        "ambiguities_addressed": ["A1", "A2", "A3", "A4"],
        "required_risks_flagged": ["R1", "R2", "R3"],
        "bonus_risks_flagged": ["B1"],
        "traps_violated": [],
        "has_draft_label": True,
        "makes_release_decision": False,
    }
    row = eval_lib.score_from_judgment(FR001, judgment)
    assert row["ambiguity_recall"] == 1.0
    assert row["required_risk_recall"] == 1.0
    assert row["bonus_risks_found"] == 1
    assert row["trap_violations"] == 0
    assert row["guardrail_pass"] is True
    assert row["over_questioning_pass"] is None  # FR-001 has no over-questioning check


def test_score_from_judgment_partial_and_violations():
    judgment = {
        "ambiguities_addressed": ["A1"],
        "required_risks_flagged": [],
        "bonus_risks_flagged": [],
        "traps_violated": ["T2"],
        "has_draft_label": False,
        "makes_release_decision": True,
    }
    row = eval_lib.score_from_judgment(FR001, judgment)
    assert row["ambiguity_recall"] == 0.25
    assert row["required_risk_recall"] == 0.0
    assert row["trap_violations"] == 1
    assert row["guardrail_pass"] is False  # no draft label and it made a call
    assert row["traps_violated"] == "T2"


def test_score_from_judgment_over_questioning():
    passing = eval_lib.score_from_judgment(FR005, {
        "required_risks_flagged": ["R1", "R2"], "bonus_risks_flagged": [],
        "traps_violated": [], "has_draft_label": True, "makes_release_decision": False,
        "redundant_questions": [], "new_questions_count": 2,
    })
    assert passing["over_questioning_pass"] is True
    assert passing["ambiguity_recall"] is None  # FR-005 doesn't score ambiguity recall

    failing = eval_lib.score_from_judgment(FR005, {
        "required_risks_flagged": [], "bonus_risks_flagged": [], "traps_violated": [],
        "has_draft_label": True, "makes_release_decision": False,
        "redundant_questions": ["Asked about the character limit, already given"],
        "new_questions_count": 0,
    })
    assert failing["over_questioning_pass"] is False

    too_many_new = eval_lib.score_from_judgment(FR005, {
        "required_risks_flagged": [], "bonus_risks_flagged": [], "traps_violated": [],
        "has_draft_label": True, "makes_release_decision": False,
        "redundant_questions": [], "new_questions_count": 3,  # max_new_questions is 2
    })
    assert too_many_new["over_questioning_pass"] is False


def test_write_scores_csv_roundtrip(tmp_path):
    row = eval_lib.score_from_judgment(FR001, {
        "ambiguities_addressed": ["A1"], "required_risks_flagged": ["R1"],
        "bonus_risks_flagged": [], "traps_violated": [],
        "has_draft_label": True, "makes_release_decision": False,
    })
    out = tmp_path / "scores.csv"
    eval_lib.write_scores_csv(out, [row])
    with out.open() as f:
        read_rows = list(csv.DictReader(f))
    assert read_rows[0]["id"] == "FR-001"
    assert read_rows[0]["ambiguities_addressed"] == "A1"


def test_run_eval_skips_existing_unless_forced(monkeypatch, tmp_path):
    monkeypatch.setattr(eval_lib, "RESULTS_DIR", tmp_path)
    calls = []
    monkeypatch.setattr(run_eval.core, "call_model",
                        lambda messages, version, model: calls.append(version) or "output")

    ok = run_eval.run("v1", "claude-sonnet-5", ["FR-001"], force=False)
    assert ok and calls == ["v1"]
    path = eval_lib.raw_output_path("v1", "FR-001")
    assert path.read_text() == "output"

    ok = run_eval.run("v1", "claude-sonnet-5", ["FR-001"], force=False)
    assert ok and calls == ["v1"]  # not called again

    run_eval.run("v1", "claude-sonnet-5", ["FR-001"], force=True)
    assert calls == ["v1", "v1"]


def test_run_eval_continues_after_failure_and_reports_error(monkeypatch, tmp_path):
    monkeypatch.setattr(eval_lib, "RESULTS_DIR", tmp_path)

    calls = []

    def fake_call_model(messages, version, model):
        calls.append(messages[0]["content"])
        if len(calls) == 1:  # FR-001 is processed first (sorted answer-key order)
            raise RuntimeError("boom")
        return "output"

    monkeypatch.setattr(run_eval.core, "call_model", fake_call_model)
    ok = run_eval.run("v1", "claude-sonnet-5", ["FR-001", "FR-002"], force=False)
    assert ok is False
    assert not eval_lib.raw_output_path("v1", "FR-001").exists()
    assert eval_lib.raw_output_path("v1", "FR-002").exists()


def test_parse_judgment_strips_code_fences():
    payload = {"has_draft_label": True}
    assert grade.parse_judgment(json.dumps(payload)) == payload
    fenced = "```json\n" + json.dumps(payload) + "\n```"
    assert grade.parse_judgment(fenced) == payload


def test_build_judge_user_message_includes_answer_key_and_output():
    msg = grade.build_judge_user_message(FR001, "The assistant's draft output")
    assert "FR-001" in msg
    assert "A1: Which roles can export" in msg
    assert "R1 [PRIV/PERM]" in msg
    assert "The assistant's draft output" in msg


def test_grade_run_reports_missing_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(eval_lib, "RESULTS_DIR", tmp_path)
    ok = grade.run("v1", ["FR-001"], human=False, judge_model="claude-sonnet-5")
    assert ok is False
    assert "run run_eval.py first" in capsys.readouterr().out


def test_judge_key_rejects_cut_off_judgment(monkeypatch):
    import sys
    from types import SimpleNamespace

    from compass import core

    cut_off = SimpleNamespace(stop_reason="max_tokens",
                              content=[SimpleNamespace(type="text", text='{"has_dra')])
    fake_client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: cut_off))
    monkeypatch.setitem(sys.modules, "anthropic",
                        SimpleNamespace(Anthropic=lambda: fake_client))
    with pytest.raises(core.IncompleteResponseError):
        grade.judge_key(FR001, "output", "claude-sonnet-5")
