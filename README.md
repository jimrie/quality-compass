# Quality Compass

An AI assistant that turns a feature request into clarifying questions, a
risk analysis, and a draft test strategy, plus the evaluation suite that
measures how well it does that.

**Tallowbrook is a fictional product.** All requests and data are synthetic.

## Run the app
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Without an API key, the app runs in **sample mode** and shows a saved example.
To analyze your own requests, copy `.streamlit/secrets.example.toml` to
`.streamlit/secrets.toml` and add your Anthropic API key. `secrets.toml` is
gitignored.

## Run the tests
```bash
python -m pytest        # parser and app tests (no API key needed)
python validate_keys.py # checks the eval answer keys and category coverage
```

## How it's organized
| Path | What it is |
|---|---|
| `app.py` | Streamlit app |
| `compass/core.py` | Prompt building, model calls, and response parsing, shared by the app and the eval suite |
| `prompts/` | Versioned system prompts |
| `product_overview.md`, `taxonomy.md` | Knowledge the assistant is given |
| `answer_keys/`, `scoring_rules.md` | Eval suite; never shown to the assistant |
| `examples/` | Demo requests (kept separate from the eval suite) and a saved sample response |
| `tests/` | Unit tests for parsing and end-to-end tests of the app |
| `validate_keys.py` | Validates the answer keys and reports category coverage |
