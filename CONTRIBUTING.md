# Contributing to Finvy

Thanks for your interest in improving Finvy. This guide explains how to set up the project, make a change and get it merged.

## Ways to contribute

- Report a bug or suggest a feature with the [issue templates](https://github.com/chivukula-vydik/finvy-public/issues/new/choose).
- Pick up an item from the [Roadmap](README.md#roadmap) or the [Known issues](docs/ML_PIPELINE.md#known-issues). Good first targets: aligning `Inference.py` features, fixing RLHF fine-tuning, session expiry, and paying down ESLint warnings.
- Improve the docs. If something confused you, it will confuse the next person too.

For anything larger than a small fix, open an issue first so we can agree on the approach.

## Development setup

Follow [Quick start, Option B](README.md#option-b-local-development) to run Qdrant, the AI engine, the API and the frontend locally. You need Python 3.11, Node.js 20 and a Gemini API key for chat features.

```bash
cp .env.example .env
npm ci --legacy-peer-deps
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirementsml.txt pytest ruff
```

## Before you open a pull request

Run the same checks as CI:

```bash
# Frontend
npm run lint
npm run build

# Backend
cd backend
ruff check . --select E9,F63,F7,F82
python -m pytest tests/test_auth_guard.py tests/test_sessions.py tests/test_settings.py tests/test_trading.py

# ML package (if you touched it)
cd ml && python -m pytest tests
```

`tests/test_rag.py` and `tests/test_eval_finvy.py` call Gemini and Qdrant, so run them locally when you change RAG code. They are not part of CI.

## Guidelines

- **Keep changes focused.** One logical change per pull request.
- **Security first.** Any route that reads or writes user data must use `get_current_user` or `require_owner` (see [docs/AUTH.md](docs/AUTH.md#authorization-rules)) and should have a test in `backend/tests/test_auth_guard.py`.
- **Never commit secrets** or real user data. `.env`, `*.db` and `qdrant_storage/` are ignored. Keep it that way.
- **No new `any` in TypeScript.** Existing ones are being paid down.
- **Match the surrounding style.** Python follows the existing formatting in `backend/api/`. New routes go in the matching `api/routes/` module. TypeScript follows the ESLint config.
- **Update the docs** when behaviour, endpoints or environment variables change, including `.env.example` and the tables in `README.md`.
- **Models:** do not commit datasets or fold checkpoints. If you retrain, update `models/training_report.json` and explain the change in the pull request.

## Commit messages

Use short, imperative messages with a type prefix:

```text
feat(agent): support "cancel my stop loss" intent
fix(auth): expire sessions after 30 days
docs: explain BM25 cache behaviour
```

Common types: `feat`, `fix`, `docs`, `refactor`, `test`, `build`, `ci`, `chore`.

## Pull request process

1. Fork the repository and create a branch from `main`.
2. Make your change with tests and docs.
3. Fill in the pull request template, including how you tested it.
4. CI must pass. A maintainer will review, may ask for changes, and then merges.

## Code of Conduct

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
