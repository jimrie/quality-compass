# Quality Compass — project context

## Goal
Quality Compass is an AI assistant that turns a feature request into clarifying
questions, a categorized risk analysis, and a draft test strategy, for QA,
product, and implementation teams, including less technical users.

The project has two equal halves:
1. **The product:** a Streamlit app people can actually use and demo.
2. **The proof:** an evaluation suite that measures whether the assistant's
   output is correct, and shows improvement across prompt versions.

The eval half is what makes this project distinctive. Features should be
measurable, and claims about quality should be backed by eval results.

## Current status
- **Done:** risk taxonomy, product overview, scoring rules, 20 answer keys
  (FR-001 to FR-020, reviewed by the project owner) with a validator, prompt v1, the Phase 1 app (core
  module, Streamlit UI with question-and-answer loop, sample mode), and the
  Phase 2 scripts (`run_eval.py`, `grade.py` with judge and `--human` modes,
  shared helpers in `eval_lib.py`). 27 passing tests.
- **Blocked on:** an Anthropic API key. Then: first live run in the app, then
  `python run_eval.py --prompt v1` and hand-grade with `grade.py --human`.

## Roadmap
1. **Phase 2: eval runner.** Scripts are written; still to do with a live key:
   - `run_eval.py` sends each answer key's `request` through `compass.core`
     (same code path as the app) and saves raw output to
     `results/raw/<prompt-version>/FR-00X.md` (gitignored). `--prompt`,
     `--keys`, `--force`.
   - `grade.py` grades with an LLM judge using `scoring_rules.md` and writes
     `results/<version>/scores.csv`; `--human` writes `scores_human.csv`.
   - Hand-grade the v1 outputs first; use those grades to measure how often the
     judge agrees with a human.
   - Iterate the prompt (v2, v3) and record results in a table.
2. **More answer keys.** Target of 20 reached. Every category has at least 4
   required risks; DATA is over-represented (14). Styles: terse (FR-006, 008,
   012), rambling with an unrelated aside (FR-007, 013), forwarded support
   ticket (FR-011), self-contradicting (FR-015), user story (FR-016), exec
   request with a deadline (FR-017), bug report proposing its own fix (FR-018),
   unverified claim (FR-019), clean control cases (FR-005, 010, 020).
   Draft keys go to the owner for review one request at a time, in chat.
3. **Phase 3: feedback library.** Reviewers approve, edit, delete, or add items
   in the app. Corrections are saved and similar past examples are added to the
   prompt for new requests. The model is not retrained. Evaluate with and
   without the library, including a check that nothing got worse.
4. **Deploy** to Streamlit Community Cloud with `APP_PASSWORD` set and a
   spending limit on the API account.
5. **Case study:** one page covering the problem, workflow, guardrails, eval
   method, results by prompt version, failure modes found, and next steps.

## Rules that protect the eval (do not break these)
- **The assistant never sees answer keys or scoring rules.** Only
  `product_overview.md` and `taxonomy.md` go in the system prompt.
  `tests/test_core.py` checks this.
- **Prompts stay general.** Never add anything to a prompt that targets a
  specific answer key (e.g., a risk that only exists in one FR). That is
  teaching to the test.
- **Demo requests are separate from eval requests.** `examples/` is for demos;
  `answer_keys/` is the test set. Phase 3 feedback must never be collected on
  eval requests, or the assistant would be learning the answers.
- **The app and eval share `compass/core.py`.** What gets tested is exactly
  what ships. Don't duplicate prompt building or parsing elsewhere.

## Scoring rules summary (full version in scoring_rules.md)
- Metrics: ambiguity recall, required-risk recall, bonus risks found, trap
  violations, guardrail compliance (draft label, no release decision).
- Asking about a trap is fine; asserting it as a requirement is a violation.
- Ambiguities and risks are scored separately, even when they overlap.
- A risk matches if filed under its primary code or any listed alternate.
- FR-005 and FR-010 are clean control cases: skip ambiguity recall, check for over-questioning.
- Owner's QA judgment from key review: new features suggested by a request
  (e.g., bulk actions) belong in their own tickets, so asserting them is a trap;
  unrelated asides should be split into a separate linked follow-up, not folded
  in (bugs become their own bug ticket). Live security exposure gets escalated
  immediately. Contradictions get flagged, ideally with the likely intended
  reading, before any work starts. Scope that needs alignment with the
  requester and developers should be asked about, not decided either way.
  Deadlines are whole-team decisions, not QA's alone. Root causes are for
  developers to investigate; QA flags that a proposed fix may not match the
  problem.
  Treat these as conventions for future answer keys.

## Architecture
| Path | Purpose |
|---|---|
| `app.py` | Streamlit UI |
| `compass/core.py` | System prompt assembly, model call, response parsing |
| `prompts/vN.md` | Versioned system prompts; never edit an old version, add a new one |
| `product_overview.md` | Fictional product (Tallowbrook) the requests refer to |
| `taxonomy.md` | Risk categories; source of truth for valid codes |
| `answer_keys/FR-00X.yaml` | Eval requests with planted ambiguities, risks, and traps |
| `scoring_rules.md` | Grading rules |
| `validate_keys.py` | Schema check and category coverage report for answer keys |
| `examples/` | Demo requests and the saved response used in sample mode |
| `tests/` | Parser unit tests and end-to-end app tests (Streamlit AppTest) |

The prompt's output format (numbered `###` headings, `[CODE] Risk — why` lines,
"Pending: question N") is what the parser relies on. If a new prompt version
changes the format, update the parser and tests in the same change.

## Commands
```bash
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py        # sample mode if no API key is set
python -m pytest            # must pass before committing
python validate_keys.py     # run after any answer-key change
```
API key goes in `.streamlit/secrets.toml` (gitignored; see
`secrets.example.toml`). Default model is `claude-sonnet-5`, overridable with
`COMPASS_MODEL`.

## Conventions and gotchas
- Every change comes with tests; keep all tests passing.
- Model output shown in custom HTML must go through `html.escape`.
- Read model text through `core.response_text`, which raises
  `IncompleteResponseError` on `max_tokens` or `refusal` so cut-off output is
  never shown or graded. Thinking tokens count toward `max_tokens`.
- The CSS font rule must exclude `[data-testid="stIconMaterial"]`, or
  Streamlit's icons render as text like "arrow_right".
- Check UI changes visually on desktop and mobile widths (about 390px);
  Playwright screenshots work well for this.
- Writing style for UI copy: plain, sentence case, active verbs; errors say
  what happened and how to fix it.

## Decisions made
- QA focus rather than GIS: most recent and most technical experience.
- Streamlit app instead of a Claude Project: reusable, demo-friendly, usable by
  non-technical people, and shares code with the eval.
- "Learning" means a feedback library of reviewed examples, not fine-tuning.
- Product renamed from Crewbook to Tallowbrook because Crewbook is a real product.
