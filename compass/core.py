"""Core logic shared by the Streamlit app and the eval runner.

Everything that decides what the model sees and how its answer is read lives
here, so the app and the eval suite always test the same behavior.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = os.environ.get("COMPASS_MODEL", "claude-sonnet-5")
DEFAULT_PROMPT_VERSION = "v1"
# Thinking tokens count toward this limit, so leave plenty of room.
MAX_TOKENS = 16000


class IncompleteResponseError(RuntimeError):
    """The model stopped before finishing (token limit or refusal).

    Raised instead of returning partial text, so a cut-off answer is never
    shown as a full plan or graded as if it were complete.
    """

SECTION_KEYS = {
    1: "summary",
    2: "readiness",
    3: "questions",
    4: "risks",
    5: "acceptance_criteria",
    6: "test_strategy",
    7: "checklist",
    8: "assumptions",
}
DRAFT_LABEL = "DRAFT — requires human review before use."


# ---------------------------------------------------------------- prompt ---

def load_prompt(version: str = DEFAULT_PROMPT_VERSION) -> str:
    path = ROOT / "prompts" / f"{version}.md"
    if not path.exists():
        raise FileNotFoundError(f"No prompt file at {path}")
    return path.read_text()


def list_prompt_versions() -> list[str]:
    return sorted(p.stem for p in (ROOT / "prompts").glob("v*.md"))


def build_system_prompt(version: str = DEFAULT_PROMPT_VERSION) -> str:
    """Prompt instructions plus the project knowledge the assistant may use.

    Answer keys and scoring rules are deliberately never included.
    """
    overview = (ROOT / "product_overview.md").read_text()
    taxonomy = (ROOT / "taxonomy.md").read_text()
    return (
        f"{load_prompt(version)}\n\n"
        f"<product_overview>\n{overview}\n</product_overview>\n\n"
        f"<risk_taxonomy>\n{taxonomy}\n</risk_taxonomy>"
    )


def load_taxonomy_codes() -> dict[str, str]:
    """Map risk code -> category name, read from taxonomy.md."""
    text = (ROOT / "taxonomy.md").read_text()
    rows = re.findall(r"^\| ([A-Z0-9]+) \| ([^|]+?) \|", text, flags=re.MULTILINE)
    return {code: name.strip() for code, name in rows if code != "Code"}


def build_followup_message(answers: dict[int, str], extra_context: str = "") -> str:
    """Turn the reviewer's answers into the next user turn."""
    lines = ["Here are answers to your clarifying questions:"]
    for number in sorted(answers):
        if answers[number].strip():
            lines.append(f"{number}. {answers[number].strip()}")
    if extra_context.strip():
        lines += ["", "Additional context:", extra_context.strip()]
    lines += [
        "",
        "Update your full response using this information, keeping the same "
        "sections and format. Remove questions that are now answered.",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------ model ---

def call_model(messages: list[dict], version: str = DEFAULT_PROMPT_VERSION,
               model: str = DEFAULT_MODEL, api_key: str | None = None) -> str:
    """Send the conversation to Claude and return the response text."""
    import anthropic  # imported here so parsing and tests work without the SDK

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    response = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=build_system_prompt(version),
        messages=messages,
    )
    return response_text(response)


def response_text(response) -> str:
    """Return the text of a complete response, or raise IncompleteResponseError."""
    if response.stop_reason == "max_tokens":
        raise IncompleteResponseError(
            "The response hit the token limit and was cut off. "
            "Try a shorter request, or raise MAX_TOKENS in compass/core.py.")
    if response.stop_reason == "refusal":
        raise IncompleteResponseError(
            "Claude declined to answer this request. Rephrase it and try again.")
    return "".join(block.text for block in response.content if block.type == "text")


# ---------------------------------------------------------------- parsing ---

@dataclass
class Risk:
    code: str
    risk: str
    why: str = ""


@dataclass
class Question:
    number: int
    text: str
    why: str = ""


@dataclass
class Plan:
    raw: str
    sections: dict[str, str] = field(default_factory=dict)
    risks: list[Risk] = field(default_factory=list)
    questions: list[Question] = field(default_factory=list)
    has_draft_label: bool = False
    ready: bool | None = None  # None when the readiness line can't be read

    @property
    def parsed(self) -> bool:
        return len(self.sections) >= 6


HEADING_RE = re.compile(r"^#{1,4}\s*(\d)\.\s*(.+?)\s*$", re.MULTILINE)
RISK_RE = re.compile(r"^\s*(?:[-*]\s*)?`?\[([A-Z0-9]+)\]\s*(.+?)`?\s*$")
QUESTION_RE = re.compile(r"^\s*(\d+)[.)]\s+(.+)$")
WHY_RE = re.compile(r"\(?\s*\*{0,2}why (?:it|this) matters\b", re.IGNORECASE)
DASH_SPLIT_RE = re.compile(r"\s+[—–]\s+")
HYPHEN_SPLIT_RE = re.compile(r"\s+-\s+")


def _clean(text: str) -> str:
    return text.strip().strip("`").strip()


def parse_response(raw: str) -> Plan:
    plan = Plan(raw=raw)
    first_line = next((l for l in raw.splitlines() if l.strip()), "")
    plan.has_draft_label = first_line.strip().strip("*_").startswith("DRAFT")

    matches = list(HEADING_RE.finditer(raw))
    for i, match in enumerate(matches):
        key = SECTION_KEYS.get(int(match.group(1)))
        if not key:
            continue
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        plan.sections[key] = raw[match.end():end].strip()

    readiness = plan.sections.get("readiness", "").lower()
    if "needs clarification" in readiness:
        plan.ready = False
    elif "ready for test planning" in readiness:
        plan.ready = True

    for line in plan.sections.get("risks", "").splitlines():
        m = RISK_RE.match(line)
        if m:
            body = m.group(2)
            # Prefer an em or en dash; fall back to a spaced hyphen.
            parts = DASH_SPLIT_RE.split(body, maxsplit=1)
            if len(parts) == 1:
                parts = HYPHEN_SPLIT_RE.split(body, maxsplit=1)
            plan.risks.append(Risk(m.group(1), _clean(parts[0]),
                                   _clean(parts[1]) if len(parts) > 1 else ""))

    current = None
    for line in plan.sections.get("questions", "").splitlines():
        m = QUESTION_RE.match(line)
        if m:
            current = Question(int(m.group(1)), m.group(2).strip())
            plan.questions.append(current)
        elif current and line.strip():
            current.text += " " + line.strip()  # continuation line (e.g. the "why")
    for q in plan.questions:
        m = WHY_RE.search(q.text)
        if m:
            q.text, q.why = q.text[:m.start()].strip(), q.text[m.start():].strip()
    return plan


def risk_mix(plan: Plan) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in plan.risks:
        counts[r.code] = counts.get(r.code, 0) + 1
    return counts
