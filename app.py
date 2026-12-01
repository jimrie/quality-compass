"""Quality Compass — Streamlit app.

Run locally with:  streamlit run app.py
"""
from __future__ import annotations

import html
import os
from pathlib import Path

import streamlit as st
import yaml

from compass import core

ROOT = Path(__file__).parent

CATEGORY_COLORS = {
    "DATA": "#2F5D8A", "PERM": "#7A4E9C", "FLOW": "#1F7A70", "INTG": "#9C5A1F",
    "PRIV": "#A23B4A", "PLAT": "#4F6B2A", "PERF": "#8A6D12", "A11Y": "#1D6F8C",
    "REGR": "#5E636B", "REL": "#A2477A",
}
FALLBACK_COLOR = "#5E636B"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&display=swap');
/* Icons use their own font, so they are excluded here. */
html, body, [class*="st-"]:not([data-testid="stIconMaterial"]),
.stMarkdown, button, input, textarea {
  font-family: 'Public Sans', system-ui, -apple-system, 'Segoe UI', sans-serif;
}
h1.qc-title { font-size: clamp(1.9rem, 6vw, 2.4rem); font-weight: 700; letter-spacing: -0.02em;
  line-height: 1.1; margin: 0 0 .35rem 0; color: #1F4D43; }
p.qc-lede { font-size: 1.05rem; max-width: 60ch; color: #3A4046; margin-bottom: 1.5rem; }
.qc-draft { border-left: 4px solid #B7791F; background: #FBF4E6; padding: .6rem .9rem;
  margin: 1rem 0; font-size: .95rem; color: #5C3F0E; }
.qc-status { display: inline-block; padding: .35rem .8rem; border-radius: 999px;
  font-weight: 600; font-size: .95rem; margin-bottom: .5rem; }
.qc-status.ready { background: #E3F0E7; color: #24593A; }
.qc-status.hold { background: #FBF0DA; color: #6B4610; }
.qc-status.unknown { background: #E9EAEC; color: #3A4046; }
.qc-mix-label { font-weight: 600; font-size: .95rem; margin: 1.25rem 0 .4rem; }
.qc-mix { display: flex; height: 2.4rem; border-radius: 6px; overflow: hidden;
  border: 1px solid #C9D2CC; }
.qc-mix span { display: flex; align-items: center; justify-content: center;
  color: #fff; font-size: .8rem; font-weight: 600; min-width: 2.6rem; }
.qc-legend { font-size: .85rem; color: #4A5057; margin: .4rem 0 1rem; }
.qc-risk { display: grid; grid-template-columns: 4.2rem 1fr; gap: .75rem;
  padding: .75rem 0; border-bottom: 1px solid #DCE2DE; }
.qc-chip { font-size: .78rem; font-weight: 700; text-align: center; padding: .2rem 0;
  border-radius: 4px; border: 1.5px solid currentColor; height: fit-content; }
.qc-risk-text { font-weight: 600; }
.qc-risk-why { color: #4A5057; font-size: .93rem; margin-top: .15rem; }
.qc-q { font-weight: 600; margin: 1.1rem 0 .15rem; }
.qc-q-why { color: #4A5057; font-size: .9rem; margin-bottom: .35rem; }
</style>
"""


# ------------------------------------------------------------ settings ---

def secret(name: str, default: str | None = None) -> str | None:
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:  # no secrets file
        pass
    return os.environ.get(name, default)


@st.cache_data
def load_examples() -> list[dict]:
    return yaml.safe_load((ROOT / "examples" / "demo_requests.yaml").read_text())


@st.cache_data
def load_sample_response() -> str:
    return (ROOT / "examples" / "sample_response.md").read_text()


def password_gate() -> bool:
    password = secret("APP_PASSWORD")
    if not password or st.session_state.get("authenticated"):
        return True
    entered = st.text_input("Password", type="password")
    if st.button("Sign in"):
        if entered == password:
            st.session_state.authenticated = True
            st.rerun()
        st.error("That password doesn't match. Try again.")
    return False


# --------------------------------------------------------------- state ---

def reset():
    for key in ("messages", "plan", "turn"):
        st.session_state.pop(key, None)


def run_turn(api_key: str | None, version: str, model: str, sample_mode: bool):
    """Send the conversation and store the parsed result."""
    if sample_mode:
        raw = load_sample_response()
    else:
        try:
            with st.spinner("Reading the request and mapping risks…"):
                raw = core.call_model(st.session_state.messages, version, model, api_key)
        except core.IncompleteResponseError as exc:
            st.session_state.messages.pop()
            st.error(str(exc))
            return
        except Exception as exc:  # show a clear error instead of a stack trace
            st.session_state.messages.pop()
            st.error(f"Claude couldn't complete the request ({type(exc).__name__}). "
                     "Check your API key and model name, then try again.")
            return
    st.session_state.messages.append({"role": "assistant", "content": raw})
    st.session_state.plan = core.parse_response(raw)
    st.session_state.turn = st.session_state.get("turn", 0) + 1


# ------------------------------------------------------------- display ---

def render_status(plan: core.Plan):
    if plan.ready is True:
        cls, label = "ready", "Ready for test planning"
    elif plan.ready is False:
        cls, label = "hold", "Needs clarification"
    else:
        cls, label = "unknown", "Readiness not stated"
    st.markdown(f'<span class="qc-status {cls}">{label}</span>', unsafe_allow_html=True)
    detail = plan.sections.get("readiness", "")
    for prefix in ("Ready for test planning", "Needs clarification before test planning"):
        detail = detail.replace(prefix, "", 1)
    detail = detail.lstrip(" —–-.:\n").strip()
    if detail:
        st.markdown(detail[0].upper() + detail[1:])


def render_mix(plan: core.Plan, names: dict[str, str]):
    mix = core.risk_mix(plan)
    if not mix:
        return
    total = sum(mix.values())
    ordered = sorted(mix.items(), key=lambda kv: -kv[1])
    segments = "".join(
        f'<span style="flex:{n};background:{CATEGORY_COLORS.get(c, FALLBACK_COLOR)}" '
        f'title="{html.escape(names.get(c, c))}: {n}">{html.escape(c)}</span>'
        for c, n in ordered)
    legend = ", ".join(f"{names.get(c, c)} {n}" for c, n in ordered)
    st.markdown(
        f'<div class="qc-mix-label">Where the risk is ({total} risks)</div>'
        f'<div class="qc-mix" role="img" aria-label="Risk mix: {html.escape(legend)}">{segments}</div>'
        f'<div class="qc-legend">{html.escape(legend)}</div>',
        unsafe_allow_html=True)


def render_risks(plan: core.Plan, names: dict[str, str]):
    if not plan.risks:
        st.markdown(plan.sections.get("risks", "No risks listed."))
        return
    rows = []
    for r in plan.risks:
        color = CATEGORY_COLORS.get(r.code, FALLBACK_COLOR)
        reason = r.why[:1].upper() + r.why[1:]
        why = f'<div class="qc-risk-why">{html.escape(reason)}</div>' if r.why else ""
        rows.append(
            f'<div class="qc-risk"><div class="qc-chip" style="color:{color}" '
            f'title="{html.escape(names.get(r.code, "Unknown category"))}">{html.escape(r.code)}</div>'
            f'<div><div class="qc-risk-text">{html.escape(r.risk)}</div>{why}</div></div>')
    st.markdown("".join(rows), unsafe_allow_html=True)


def render_questions(plan: core.Plan, can_update: bool, api_key, version, model):
    if not plan.questions:
        st.markdown(plan.sections.get("questions", "None."))
        return
    turn = st.session_state.turn
    st.markdown("Answer what you can, then update the plan. Leave anything you don't know blank.")
    answers = {}
    for q in plan.questions:
        why = f'<div class="qc-q-why">{html.escape(q.why)}</div>' if q.why else ""
        st.markdown(f'<div class="qc-q">{q.number}. {html.escape(q.text)}</div>{why}',
                    unsafe_allow_html=True)
        answers[q.number] = st.text_input(f"Answer to question {q.number}",
                                          key=f"a_{turn}_{q.number}",
                                          label_visibility="collapsed",
                                          placeholder="Your answer")
    extra = st.text_area("Anything else the assistant should know?", key=f"extra_{turn}")
    clicked = st.button("Update plan", type="primary", disabled=not can_update,
                        help=None if can_update else "Updating needs an API key.")
    if clicked:
        if not any(a.strip() for a in answers.values()) and not extra.strip():
            st.warning("Add at least one answer or some context, then update the plan.")
            return
        st.session_state.messages.append(
            {"role": "user", "content": core.build_followup_message(answers, extra)})
        run_turn(api_key, version, model, sample_mode=False)
        st.rerun()


def render_plan(plan: core.Plan, can_update: bool, api_key, version, model):
    names = core.load_taxonomy_codes()
    st.markdown('<div class="qc-draft">Draft for human review. Check every item '
                'before using it in a test plan.</div>', unsafe_allow_html=True)
    if not plan.parsed:
        st.warning("The response didn't follow the expected format, so it's shown as written.")
        st.markdown(plan.raw)
        return

    render_status(plan)
    st.markdown(plan.sections.get("summary", ""))
    render_mix(plan, names)

    tabs = st.tabs([f"Questions ({len(plan.questions)})", f"Risks ({len(plan.risks)})",
                    "Acceptance criteria", "Test strategy", "Release checklist", "Assumptions"])
    with tabs[0]:
        render_questions(plan, can_update, api_key, version, model)
    with tabs[1]:
        render_risks(plan, names)
    for tab, key in zip(tabs[2:], ("acceptance_criteria", "test_strategy",
                                   "checklist", "assumptions")):
        with tab:
            st.markdown(plan.sections.get(key, "Not provided."))

    st.download_button("Download plan (Markdown)", plan.raw,
                       file_name="quality-compass-plan.md", mime="text/markdown")
    with st.expander("Full response"):
        st.markdown(plan.raw)


# ---------------------------------------------------------------- main ---

def main():
    st.set_page_config(page_title="Quality Compass", page_icon="🧭", layout="centered")
    st.markdown(CSS, unsafe_allow_html=True)

    if not password_gate():
        return

    api_key = secret("ANTHROPIC_API_KEY")
    sample_mode = not api_key
    model = secret("COMPASS_MODEL", core.DEFAULT_MODEL)
    examples = load_examples()

    with st.sidebar:
        st.markdown("**Quality Compass**")
        st.markdown("Turns a feature request into clarifying questions, risks, "
                    "and a draft test plan. Every result is a draft for a person to review.")
        versions = core.list_prompt_versions()
        version = st.selectbox("Prompt version", versions, index=len(versions) - 1)
        st.caption(f"Model: {model}" if not sample_mode else "Sample mode: no API key set")
        if st.button("Start a new request"):
            reset()
            st.rerun()

    st.markdown('<h1 class="qc-title">Quality Compass</h1>'
                '<p class="qc-lede">Paste a feature request. Get the questions to ask, '
                'the risks to test, and a draft test plan.</p>', unsafe_allow_html=True)

    if sample_mode:
        st.info("Sample mode: no API key is set, so the app shows a saved example "
                f"for “{examples[0]['title']}”. Add an API key to analyze your own requests.")

    plan = st.session_state.get("plan")
    if plan is None:
        titles = ["Write my own"] + [e["title"] for e in examples]
        choice = st.selectbox("Start from an example", titles,
                              index=1 if sample_mode else 0)
        preset = next((e["request"] for e in examples if e["title"] == choice), "")
        request = st.text_area("Feature request", value=preset.strip(), height=160,
                               key=f"request_{choice}",
                               placeholder="e.g. Customers should be able to reschedule "
                                           "their own appointments from the portal.")
        if st.button("Analyze request", type="primary"):
            if not request.strip():
                st.warning("Paste a feature request first.")
            elif sample_mode and choice != examples[0]["title"]:
                st.warning(f"Sample mode only includes “{examples[0]['title']}”. "
                           "Add an API key to analyze other requests.")
            else:
                st.session_state.messages = [{"role": "user", "content": request.strip()}]
                run_turn(api_key, version, model, sample_mode)
                st.rerun()
        return

    first_request = st.session_state.messages[0]["content"]
    with st.expander("Request", expanded=False):
        st.markdown(first_request)
    rounds = st.session_state.turn - 1
    if rounds:
        st.caption(f"Updated with your answers {rounds} time{'s' if rounds > 1 else ''}.")
    render_plan(plan, not sample_mode, api_key, version, model)


main()
