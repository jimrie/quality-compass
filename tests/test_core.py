from pathlib import Path

from compass import core

SAMPLE = (Path(__file__).parent.parent / "examples" / "sample_response.md").read_text()


def test_sample_parses_all_sections():
    plan = core.parse_response(SAMPLE)
    assert plan.parsed
    assert set(plan.sections) == set(core.SECTION_KEYS.values())


def test_draft_label_and_readiness():
    plan = core.parse_response(SAMPLE)
    assert plan.has_draft_label
    assert plan.ready is False


def test_risks_parsed_with_codes_and_reasons():
    plan = core.parse_response(SAMPLE)
    assert len(plan.risks) == 7
    first = plan.risks[0]
    assert first.code == "FLOW"
    assert first.risk.startswith("Two dispatchers")
    assert first.why.startswith("last write")
    assert set(core.risk_mix(plan)) <= set(core.load_taxonomy_codes())


def test_questions_include_continuation_lines():
    plan = core.parse_response(SAMPLE)
    assert [q.number for q in plan.questions] == [1, 2, 3, 4, 5]
    first = plan.questions[0]
    assert first.text.endswith("only the assigned technician?")
    assert first.why.startswith("Why it matters:")


def test_risk_line_variants():
    raw = ("### 4. Risks\n"
           "- `[PRIV] Export exposes PII — needs audit log`\n"
           "[DATA] Time-zone bugs - reminders sent at wrong hour\n"
           "[PERF] Bulk export is slow\n")
    risks = core.parse_response(raw).risks
    assert [r.code for r in risks] == ["PRIV", "DATA", "PERF"]
    assert risks[0].why == "needs audit log"
    assert risks[1].risk == "Time-zone bugs"  # hyphen inside a word is not a split
    assert risks[2].why == ""


def test_em_dash_preferred_over_hyphen():
    raw = "### 4. Risks\n[FLOW] Re-assign - then undo — state drifts\n"
    risk = core.parse_response(raw).risks[0]
    assert risk.risk == "Re-assign - then undo"
    assert risk.why == "state drifts"


def test_ready_and_unparseable_responses():
    ready = core.parse_response("### 2. Readiness\nReady for test planning — complete spec.")
    assert ready.ready is True
    junk = core.parse_response("I'm not sure what you mean.")
    assert not junk.parsed and junk.ready is None and not junk.has_draft_label


def test_followup_skips_blank_answers():
    msg = core.build_followup_message({2: "Email only", 1: "  ", 3: "Owners too"}, "Launch is Q1")
    assert "1." not in msg
    assert msg.index("2. Email only") < msg.index("3. Owners too")
    assert "Launch is Q1" in msg


def test_system_prompt_excludes_answer_keys():
    prompt = core.build_system_prompt("v1")
    assert "<risk_taxonomy>" in prompt and "<product_overview>" in prompt
    assert "planted_ambiguities" not in prompt and "traps" not in prompt.lower()


def _fake_response(stop_reason, text="hello"):
    from types import SimpleNamespace
    return SimpleNamespace(stop_reason=stop_reason, content=[
        SimpleNamespace(type="thinking", thinking=""),
        SimpleNamespace(type="text", text=text),
    ])


def test_response_text_returns_text_of_complete_response():
    assert core.response_text(_fake_response("end_turn", "the plan")) == "the plan"


def test_response_text_rejects_cut_off_or_refused_responses():
    import pytest
    with pytest.raises(core.IncompleteResponseError, match="token limit"):
        core.response_text(_fake_response("max_tokens"))
    with pytest.raises(core.IncompleteResponseError, match="declined"):
        core.response_text(_fake_response("refusal"))
