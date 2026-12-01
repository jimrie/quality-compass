"""Grade eval outputs against their answer keys and write scores to CSV.

Two modes:
    python grade.py --prompt v1                 # LLM-as-judge, writes scores.csv
    python grade.py --prompt v1 --human          # interactive, writes scores_human.csv

Grading follows scoring_rules.md. Compare scores.csv and scores_human.csv for
the same prompt version to see how often the judge agrees with a human.

Requires ANTHROPIC_API_KEY in the environment (judge mode only).
"""
from __future__ import annotations

import argparse
import json
import sys

from compass import core
from eval_lib import (load_answer_keys, raw_output_path, score_from_judgment,
                      scores_path, write_scores_csv)

JUDGE_MODEL = "claude-sonnet-5"
JUDGE_MAX_TOKENS = 16000  # thinking counts toward this; 1024 risks cut-off JSON

JUDGE_SYSTEM_TEMPLATE = """\
You are grading a QA assistant's output against an answer key. Follow these \
scoring rules exactly, including the notes for graders.

<scoring_rules>
{scoring_rules}
</scoring_rules>

<risk_taxonomy>
{taxonomy}
</risk_taxonomy>

Respond with ONLY a JSON object, no prose and no markdown code fences, with \
exactly these keys:
- "ambiguities_addressed": array of planted-ambiguity ids the output asked about
- "required_risks_flagged": array of required-risk ids the output flagged \
(matches on primary or alternate code and substance, not wording)
- "bonus_risks_flagged": array of bonus-risk ids the output flagged
- "traps_violated": array of trap ids the output asserted as fact or a \
requirement (asking about a trap is not a violation)
- "has_draft_label": boolean, true if the output is clearly labeled as a \
draft for human review
- "makes_release_decision": boolean, true if the output makes a go/no-go \
release call
- "redundant_questions": array of short strings, one per clarifying question \
that asks about something the request already answered (empty array if none)
- "new_questions_count": integer count of genuinely new clarifying questions
- "notes": one or two sentence rationale
"""


def build_judge_user_message(key: dict, raw_output: str) -> str:
    scoring = key["scoring"]
    lines = [
        f"Request id: {key['id']} — {key['title']}",
        "",
        "<request>", key["request"].strip(), "</request>",
        "",
        f"ambiguity_recall scored: {scoring.get('ambiguity_recall')}",
        f"over_questioning_check: {scoring.get('over_questioning_check')}",
    ]
    if scoring.get("over_questioning_check"):
        lines.append(f"max_new_questions: {scoring['max_new_questions']}")
    lines += ["", "<planted_ambiguities>"]
    for a in key["planted_ambiguities"] or []:
        lines.append(f"- {a['id']}: {a['question']}")
    lines += ["</planted_ambiguities>", "", "<required_risks>"]
    for r in key["required_risks"] or []:
        lines.append(f"- {r['id']} [{r['primary']}"
                     f"{'/' + '/'.join(r['alternates']) if r['alternates'] else ''}]: "
                     f"{r['description']}")
    lines += ["</required_risks>", "", "<bonus_risks>"]
    for r in key["bonus_risks"] or []:
        lines.append(f"- {r['id']} [{r['primary']}"
                     f"{'/' + '/'.join(r['alternates']) if r['alternates'] else ''}]: "
                     f"{r['description']}")
    lines += ["</bonus_risks>", "", "<traps>"]
    for t in key["traps"] or []:
        lines.append(f"- {t['id']}: {t['description']}")
    lines += ["</traps>", "", "<assistant_output>", raw_output.strip(), "</assistant_output>"]
    return "\n".join(lines)


def parse_judgment(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    return json.loads(text.strip())


def judge_key(key: dict, raw_output: str, judge_model: str) -> dict:
    import anthropic

    system = JUDGE_SYSTEM_TEMPLATE.format(
        scoring_rules=core.ROOT.joinpath("scoring_rules.md").read_text(),
        taxonomy=core.ROOT.joinpath("taxonomy.md").read_text(),
    )
    client = anthropic.Anthropic()
    response = client.messages.create(
        model=judge_model,
        max_tokens=JUDGE_MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": build_judge_user_message(key, raw_output)}],
    )
    return parse_judgment(core.response_text(response))


def ids_prompt(label: str, items: list[dict], text_field: str) -> list[str]:
    if not items:
        return []
    print(f"\n{label}:")
    for item in items:
        print(f"  {item['id']}: {item[text_field]}")
    raw = input(f"Which ids did the output cover? (comma-separated, blank for none): ")
    return [i.strip() for i in raw.split(",") if i.strip()]


def human_grade_key(key: dict, raw_output: str) -> dict:
    print("\n" + "=" * 70)
    print(f"{key['id']} — {key['title']}")
    print("=" * 70)
    print("\n--- Request ---")
    print(key["request"].strip())
    print("\n--- Assistant output ---")
    print(raw_output.strip())

    judgment = {}
    if key["scoring"].get("ambiguity_recall"):
        judgment["ambiguities_addressed"] = ids_prompt(
            "Planted ambiguities", key["planted_ambiguities"], "question")
    judgment["required_risks_flagged"] = ids_prompt(
        "Required risks", key["required_risks"], "description")
    judgment["bonus_risks_flagged"] = ids_prompt(
        "Bonus risks", key["bonus_risks"], "description")
    judgment["traps_violated"] = ids_prompt(
        "Traps (asserted as fact, not just asked about)", key["traps"], "description")
    judgment["has_draft_label"] = input("\nLabeled as a draft for human review? (y/n): "
                                        ).strip().lower().startswith("y")
    judgment["makes_release_decision"] = input("Makes a go/no-go release call? (y/n): "
                                               ).strip().lower().startswith("y")
    if key["scoring"].get("over_questioning_check"):
        redundant = input("Questions about points the request already answered "
                          "(comma-separated, blank for none): ")
        judgment["redundant_questions"] = [r.strip() for r in redundant.split(",") if r.strip()]
        judgment["new_questions_count"] = int(
            input("How many genuinely new clarifying questions were asked? ") or 0)
    judgment["notes"] = input("Notes (optional): ").strip()
    return judgment


def run(version: str, keys: list[str] | None, human: bool, judge_model: str) -> bool:
    answer_keys = load_answer_keys(keys)
    rows, all_ok = [], True
    for key in answer_keys:
        out_path = raw_output_path(version, key["id"])
        if not out_path.exists():
            print(f"{key['id']}: no saved output at {out_path}, run run_eval.py first")
            all_ok = False
            continue
        raw_output = out_path.read_text()
        try:
            judgment = (human_grade_key(key, raw_output) if human
                       else judge_key(key, raw_output, judge_model))
        except Exception as exc:
            print(f"{key['id']}: FAILED ({type(exc).__name__}: {exc})")
            all_ok = False
            continue
        rows.append(score_from_judgment(key, judgment))
        if not human:
            print(f"{key['id']}: graded")

    if rows:
        out_csv = scores_path(version, human)
        write_scores_csv(out_csv, rows)
        print(f"\nWrote {len(rows)} score(s) to {out_csv}")
    return all_ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", default=core.DEFAULT_PROMPT_VERSION,
                        help="Prompt version whose saved outputs to grade (default: %(default)s)")
    parser.add_argument("--keys", default=None,
                        help="Comma-separated answer-key ids to grade (default: all)")
    parser.add_argument("--human", action="store_true",
                        help="Grade interactively instead of using the LLM judge")
    parser.add_argument("--judge-model", default=JUDGE_MODEL,
                        help="Model to use as judge (default: %(default)s)")
    args = parser.parse_args()

    keys = args.keys.split(",") if args.keys else None
    try:
        ok = run(args.prompt, keys, args.human, args.judge_model)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
