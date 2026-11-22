# Adaptive English Learning System

Bachelor-thesis prototype for adaptive English practice using a transparent performance-based learner model and dynamically generated exercises from Google Gemini.

The application tracks recent performance separately for **verbs, articles, prepositions, and vocabulary**. In adaptive mode, the backend selects the current weakest category and requests a new exercise for the learner's selected CEFR level and exercise type.

## Features

- CEFR levels **A1, A2, B1, B2**
- Categories: **verbs, articles, prepositions, vocabulary**
- Exercise types: **multiple choice** and **gap fill**
- Adaptive and manual modes
- EMA-based learner model with default `alpha = 0.2`
- Deterministic weakest-category selection and tie-breaking
- Google Gemini structured exercise generation
- Prompt v5 with category-specific quality constraints
- Server-side answer checking
- Structural validation and retry/fallback logic
- SQLite persistence with anonymous session identifiers
- Predictive two-category prefetching for lower perceived latency
- Fake generation mode for offline development/testing
- Automated tests and evaluation scripts

## Architecture

![System architecture](docs/figures/system_architecture.png)

The browser communicates only with the FastAPI backend. The backend owns learner-state updates, answer checking, Gemini access, validation, prefetching, and SQLite persistence. Correct answers and the Gemini API key are not exposed to the browser before submission.

## Learner model

For the category of the completed exercise:

```text
NewScore = alpha * CurrentResult + (1 - alpha) * PreviousScore
```

where `CurrentResult = 100` for a correct answer and `0` for an incorrect answer.

All four category scores start at `50`. In adaptive mode, the next category is selected by:

1. lowest score;
2. fewer completed attempts if scores are tied;
3. fixed category order if both are tied.

![Learner model update](docs/figures/learner_model_update.png)

## Adaptive flow

![Adaptive learning flow](docs/figures/adaptive_learning_flow.png)

## Predictive prefetching

The backend uses a two-worker thread pool to prepare likely next exercises for the current weakest and second-weakest categories while the learner works on the current item. After the learner submits an answer, a matching completed prefetch can be returned immediately; otherwise the normal generation path is used.

![Prefetching logic](docs/figures/prefetching_logic.png)

A 10-run benchmark with a 5-second simulated lead time produced a 90% prefetch completion rate and reduced median visible waiting time from **0.93 s** to **0.00 s**. The same small benchmark also contained one large slow-response outlier, so tail latency remained dependent on the external Gemini service. See `backend/results/prefetch_benchmark_summary.md`.

## Project structure

```text
.
├── backend/
│   ├── main.py                  # FastAPI endpoints and prefetch orchestration
│   ├── generator.py             # Gemini Prompt v5, structured generation, fallback/retry
│   ├── validation.py            # Generated-content and learner-answer checks
│   ├── learner_model.py         # EMA update and weakest-category selection
│   ├── db.py                    # SQLite persistence
│   ├── generate_batch.py        # 32-exercise evaluation batch
│   ├── run_scenarios.py         # Scenario-based technical evaluation
│   ├── sensitivity_analysis.py  # Alpha/update-rule comparison
│   ├── benchmark_prefetch.py    # Real-API latency benchmark
│   ├── export_data.py           # CSV export helper
│   ├── tests/                   # Pytest suite
│   └── results/                 # Thesis evaluation artifacts
├── frontend/
│   ├── index.html
│   ├── style.css
│   └── script.js
├── docs/figures/                # Thesis/system diagrams
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Setup

Requirements: **Python 3.9+**.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Set the Gemini API key in the current shell:

```bash
export GEMINI_API_KEY="your-gemini-key"
```

Then run the backend:

```bash
cd backend
uvicorn main:app --reload
```

Open:

- `http://127.0.0.1:8000/app` — application
- `http://127.0.0.1:8000/` — health/mode information
- `http://127.0.0.1:8000/docs` — FastAPI interactive API documentation

Without a Gemini key, or with `USE_FAKE=1`, the application runs in fake mode using predefined exercises.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Health check and generation mode |
| `POST` | `/generate-exercise` | Manual mode: generate for a chosen category |
| `POST` | `/next-exercise` | Adaptive mode: select weakest category and return next exercise |
| `POST` | `/answer` | Check answer, store interaction, update learner model |
| `GET` | `/learner/{session_id}` | Return scores, weakest category, and recent answers |

## Gemini configuration

Current generator defaults:

- prompt version: `v5`
- temperature: `0.3`
- primary model: `gemini-3.1-flash-lite`
- fallback: `gemini-3.6-flash`
- maximum attempts per configured model: `3`
- request timeout: `60 seconds`

Prompt v5 was refined after earlier evaluation runs identified two main weaknesses: CEFR-level calibration and ambiguity in open gap-fill exercises.

The final prompt adds:

- explicit CEFR-level guidance;
- category-specific generation rules;
- stronger constraints for gap-fill exercises;
- self-checking for alternative valid answers;
- stricter multiple-choice distractor validation;
- additional rules for vocabulary and fixed collocations;
- checks for inaccurate explanation claims.

These can be changed with environment variables where supported by the implementation.

## Validation

Generated exercises are checked before use. The validator verifies, among other things:

- requested level/category/type match;
- exactly one `___` gap;
- exactly four distinct options for multiple-choice items;
- correct multiple-choice answer occurs exactly once among the options;
- gap-fill answer is short enough for the implemented format;
- explanation is present.

Technical validation does **not** guarantee educational quality.

In the final Prompt v5 batch, all **32/32 exercises were generated successfully and passed structural validation on the first attempt**, while **75.0%** met all manual educational acceptance criteria.

The remaining weaknesses were mainly answer ambiguity in some gap-fill exercises and occasional linguistic inaccuracies, showing that structurally valid AI output is not automatically pedagogically valid.

## Evaluation

From `backend/`:

```bash
python3 -m pytest tests
python3 run_scenarios.py
python3 sensitivity_analysis.py
python3 generate_batch.py --delay 10
python3 benchmark_prefetch.py
```

Current recorded results include:

- **20/20 automated tests passed**
- **13/13 scenario checks passed**
- final Prompt v5 generation batch: **32/32 exercises generated**
- **32/32 structurally valid on the first attempt**
- **0 generation failures**
- manual exercise review:
  - **96.9% grammatically correct**
  - **100% requested-category match**
  - **96.9% CEFR appropriate**
  - **78.1% exactly one correct answer**
  - **mean explanation quality: 4.47/5**
  - **75.0% met all acceptance criteria**

The final evaluation shows that Prompt v5 improved CEFR calibration substantially while answer uniqueness remained the most important educational-quality limitation.

Raw and summary artifacts are stored under `backend/results/`.

## Reproducibility notes

LLM output is non-deterministic and the external provider can change model behaviour or availability. Evaluation artifacts in `backend/results/` represent the recorded thesis runs; rerunning generation may produce different exercises or latency values.

The prompt was developed iteratively. Earlier prompt versions were used to identify recurring weaknesses before the final v5 configuration was evaluated. The reported final results therefore describe the recorded performance of the refined prototype configuration rather than a general guarantee of future Gemini output quality.

## Privacy and secrets

- Do **not** commit a real `GEMINI_API_KEY`.
- Local SQLite databases are excluded by `.gitignore`.
- The prototype uses anonymous session IDs and does not require account registration.
- Correct answers are stored and checked on the backend rather than exposed before submission.

## Thesis context

This repository accompanies a B.Sc. Computer Science thesis on combining a transparent performance-based learner model with AI-generated English exercises. The research focuses on technical adaptation behaviour, comparison with more elaborate learner-modelling approaches, and the distinction between structural validity and educational quality in dynamically generated learning content.
