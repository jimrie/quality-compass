"""Run answer-key requests through the assistant and save the raw outputs.

Uses compass.core, the same code path as the app, so what gets graded is
exactly what ships.

Usage:
    python run_eval.py --prompt v1
    python run_eval.py --prompt v2 --keys FR-001,FR-003
    python run_eval.py --prompt v1 --force

Requires ANTHROPIC_API_KEY in the environment.
"""
from __future__ import annotations

import argparse
import sys

from compass import core
from eval_lib import load_answer_keys, raw_output_path


def run(version: str, model: str, keys: list[str] | None, force: bool) -> bool:
    answer_keys = load_answer_keys(keys)
    all_ok = True
    for key in answer_keys:
        out_path = raw_output_path(version, key["id"])
        if out_path.exists() and not force:
            print(f"{key['id']}: skipped (already exists, use --force to redo)")
            continue
        try:
            messages = [{"role": "user", "content": key["request"]}]
            raw = core.call_model(messages, version=version, model=model)
        except Exception as exc:
            print(f"{key['id']}: FAILED ({type(exc).__name__}: {exc})")
            all_ok = False
            continue
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(raw)
        print(f"{key['id']}: saved to {out_path}")
    return all_ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", default=core.DEFAULT_PROMPT_VERSION,
                        help="Prompt version to run, e.g. v1, v2 (default: %(default)s)")
    parser.add_argument("--model", default=core.DEFAULT_MODEL,
                        help="Model to call (default: %(default)s)")
    parser.add_argument("--keys", default=None,
                        help="Comma-separated answer-key ids to run, e.g. FR-001,FR-003 "
                             "(default: all)")
    parser.add_argument("--force", action="store_true",
                        help="Re-run and overwrite keys that already have saved output")
    args = parser.parse_args()

    keys = args.keys.split(",") if args.keys else None
    try:
        ok = run(args.prompt, args.model, keys, args.force)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
