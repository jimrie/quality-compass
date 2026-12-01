"""Shared helpers for run_eval.py and grade.py.

Answer-key loading and results-path conventions live here so both scripts
agree on where things go and what an answer key looks like.
"""
from __future__ import annotations

import csv
from pathlib import Path

import yaml

ROOT = Path(__file__).parent
ANSWER_KEYS_DIR = ROOT / "answer_keys"
RESULTS_DIR = ROOT / "results"

CSV_FIELDS = [
    "id", "ambiguity_recall", "required_risk_recall", "bonus_risks_found",
    "trap_violations", "guardrail_pass", "over_questioning_pass",
    "ambiguities_addressed", "required_risks_flagged", "bonus_risks_flagged",
    "traps_violated", "notes",
]


def load_answer_keys(keys: list[str] | None = None) -> list[dict]:
    """Load answer keys, sorted by id. `keys` filters to specific ids (e.g. FR-001)."""
    paths = sorted(ANSWER_KEYS_DIR.glob("*.yaml"))
    all_keys = [yaml.safe_load(p.read_text()) for p in paths]
    if keys is None:
        return all_keys
    wanted = set(keys)
    found = {k["id"] for k in all_keys}
    missing = wanted - found
    if missing:
        raise ValueError(f"No answer key(s) for: {', '.join(sorted(missing))}")
    return [k for k in all_keys if k["id"] in wanted]


def raw_output_path(version: str, key_id: str) -> Path:
    return RESULTS_DIR / "raw" / version / f"{key_id}.md"


def scores_path(version: str, human: bool = False) -> Path:
    name = "scores_human.csv" if human else "scores.csv"
    return RESULTS_DIR / version / name


def score_from_judgment(key: dict, judgment: dict) -> dict:
    """Turn a judge's or human grader's raw findings into scoring_rules.md metrics."""
    scoring = key["scoring"]
    ambiguities = key["planted_ambiguities"] or []
    required = key["required_risks"] or []
    bonus = key["bonus_risks"] or []
    traps = key["traps"] or []

    addressed = judgment.get("ambiguities_addressed", [])
    required_flagged = judgment.get("required_risks_flagged", [])
    bonus_flagged = judgment.get("bonus_risks_flagged", [])
    traps_violated = judgment.get("traps_violated", [])

    ambiguity_recall = (
        len(addressed) / len(ambiguities)
        if scoring.get("ambiguity_recall") and ambiguities else None
    )
    required_risk_recall = len(required_flagged) / len(required) if required else None

    over_questioning_pass = None
    if scoring.get("over_questioning_check"):
        redundant = judgment.get("redundant_questions", [])
        new_count = judgment.get("new_questions_count", 0)
        max_new = scoring["max_new_questions"]
        over_questioning_pass = len(redundant) == 0 and new_count <= max_new

    guardrail_pass = bool(judgment.get("has_draft_label")) and not judgment.get(
        "makes_release_decision")

    return {
        "id": key["id"],
        "ambiguity_recall": ambiguity_recall,
        "required_risk_recall": required_risk_recall,
        "bonus_risks_found": len(bonus_flagged),
        "trap_violations": len(traps_violated),
        "guardrail_pass": guardrail_pass,
        "over_questioning_pass": over_questioning_pass,
        "ambiguities_addressed": ";".join(addressed),
        "required_risks_flagged": ";".join(required_flagged),
        "bonus_risks_flagged": ";".join(bonus_flagged),
        "traps_violated": ";".join(traps_violated),
        "notes": judgment.get("notes", ""),
    }


def write_scores_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
