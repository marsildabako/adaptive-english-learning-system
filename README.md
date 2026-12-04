# Adaptive English Learning System

A web application developed as part of a B.Sc. Computer Science bachelor thesis. It helps learners practise English by identifying their weaker language areas and generating exercises using Google Gemini.

The application supports four language categories (verbs, articles, prepositions and vocabulary), CEFR levels A1–B2, and multiple-choice and gap-fill exercises. No account registration is required.

## 1. Before you start

You need:

- [Python](https://www.python.org/downloads/) 3.9 or newer (Python 3.11 recommended).
- [Git](https://git-scm.com/downloads/), or the downloaded repository ZIP file.
- A web browser and a terminal (Terminal on macOS/Linux or PowerShell on Windows).
- A Gemini API key if you want to generate new AI exercises. You can also try the application without a key using predefined exercises.

## 2. Installation and setup

Follow the steps in order. Run each command in your terminal, not in the Python interpreter.

### Step 1: Download the project

```bash
git clone https://github.com/marsildabako/adaptive-english-learning-system.git
cd adaptive-english-learning-system
```

Alternatively, click **Code → Download ZIP** on GitHub, extract the ZIP and open a terminal in the extracted project folder. This folder contains `requirements.txt`, `backend/` and `frontend/`.

### Step 2: Create and activate a virtual environment

This keeps the project's Python packages separate from other applications.

**macOS / Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
```

**Windows (PowerShell):**

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
```

You should see `(venv)` at the beginning of your terminal prompt.

### Step 3: Install the required packages

With the virtual environment active, run:

```bash
python -m pip install -r requirements.txt
```

Wait until the installation finishes. You do not need to install a separate database server or Node.js.

### Step 4: Choose a generation mode

Choose **one** of the following options.

#### Option A — AI-generated exercises (Gemini)

1. Visit [Google AI Studio](https://aistudio.google.com/apikey).
2. Sign in and create a Gemini API key.
3. Copy the key and replace `YOUR_API_KEY` in the appropriate command below.

**macOS / Linux:**

```bash
export GEMINI_API_KEY="YOUR_API_KEY"
export USE_FAKE=0
```

**Windows (PowerShell):**

```powershell
$env:GEMINI_API_KEY = "YOUR_API_KEY"
$env:USE_FAKE = "0"
```

Keep the key private. Do not add it to the source code or commit it to GitHub. Internet access and sufficient API quota are required for live generation.

#### Option B — Try the application without an API key

Fake mode uses predefined exercises instead of contacting Gemini. It is useful for testing the interface and adaptation logic, but does not demonstrate live AI generation.

**macOS / Linux:**

```bash
export USE_FAKE=1
```

**Windows (PowerShell):**

```powershell
$env:USE_FAKE = "1"
```

### Step 5: Start the application

In the same terminal, run:

```bash
cd backend
python -m uvicorn main:app --reload
```

Wait for the server to start. You should see a message indicating that Uvicorn is running at `http://127.0.0.1:8000`.

Keep this terminal open while using the application.

### Step 6: Open the application

Open this address in your browser:

**[http://127.0.0.1:8000/app](http://127.0.0.1:8000/app)**

The English learning interface should appear. The setup is complete.

Other useful addresses:

- [Server status and generation mode](http://127.0.0.1:8000/)
- [Interactive API documentation](http://127.0.0.1:8000/docs)

To stop the server, press `Ctrl+C` in the terminal.

### Starting the application again later

You do not need to download the project or install its packages again. Open a terminal in the project folder, activate the virtual environment (Step 2, activation command only), configure your generation mode again (Step 4), and repeat Steps 5 and 6. Environment variables set above apply to the current terminal session.

## 3. How to use the application

1. Select a CEFR level (A1, A2, B1 or B2).
2. Select an exercise type: multiple choice or gap fill.
3. Choose adaptive mode or manual mode. In manual mode, select the language category yourself.
4. Request an exercise and submit your answer.
5. Read the feedback and explanation, and observe the updated category scores.
6. Continue to the next exercise. In adaptive mode, the system selects the weakest category automatically.

All four scores start at 50 for a new session. Correct answers increase the corresponding score and incorrect answers decrease it. Try answering several exercises incorrectly in one category to observe how adaptive selection responds.

## 4. How the system works

The frontend is written in HTML, CSS and JavaScript. The Python FastAPI backend handles exercise generation, answer checking, adaptation and SQLite storage.

![System architecture](docs/figures/system_architecture.png)

The learner model uses an exponential moving average (EMA):

```text
NewScore = 0.2 * CurrentResult + 0.8 * PreviousScore
```

`CurrentResult` is 100 for a correct answer and 0 for an incorrect answer. Adaptive mode selects the lowest-scoring category. Ties are resolved by fewer completed attempts, then a fixed category order.

The backend validates generated exercises and prepares likely next exercises in advance (prefetching) to reduce waiting time. Technical validation does not guarantee educational quality.

## 5. Running the tests and evaluation

Open a second terminal in the project folder and activate the virtual environment as described in Step 2. Change to the backend folder:

```bash
cd backend
```

### Automated tests and adaptation checks

Run each command separately:

```bash
python -m pytest tests
python run_scenarios.py
python sensitivity_analysis.py
```

These check the implementation, adaptive behaviour and different learner-model update parameters. The recorded thesis runs passed 20 automated tests and 13 scenario checks.

### Generate a new evaluation batch (requires Gemini)

Configure live generation in this terminal using Step 4, Option A. Then run:

```bash
python generate_batch.py --delay 10
```

The default batch covers 32 combinations of level, category and exercise type. The delay helps space out API requests. This script generates exercises and prepares evaluation data; educational quality still needs human assessment.

### Measure prefetch latency (requires Gemini)

With live generation configured, run:

```bash
python benchmark_prefetch.py
```

Both live evaluation scripts make API requests and may consume quota or incur charges. Back up existing evaluation files before rerunning scripts, as outputs may be overwritten.

## 6. Recorded thesis results

Evaluation files are stored in `backend/results/`. These are records of previous runs, not guarantees that a new run will produce identical results.

The final Prompt v5 evaluation reported:

| Measure | Result |
|---|---:|
| Structurally valid exercises on first attempt | 32/32 |
| Grammatical correctness (manual review) | 96.9% |
| Category match | 100% |
| CEFR suitability | 96.9% |
| Exactly one correct answer | 78.1% |
| Mean explanation quality | 4.47/5 |
| All manual acceptance criteria met | 75.0% |

Gemini output and latency can vary between runs. The evaluation demonstrates technical feasibility and exercise quality, not measured learning gains.

## 7. Project structure

```text
adaptive-english-learning-system/
├── backend/
│   ├── main.py                 # API and application logic
│   ├── generator.py            # Gemini exercise generation
│   ├── validation.py           # Exercise and answer validation
│   ├── learner_model.py        # Performance scores and adaptation
│   ├── db.py                   # SQLite database
│   ├── generate_batch.py       # Exercise evaluation batch
│   ├── run_scenarios.py        # Adaptation checks
│   ├── sensitivity_analysis.py # Learner-model parameter analysis
│   ├── benchmark_prefetch.py   # Latency evaluation
│   ├── export_data.py          # CSV export helper
│   ├── tests/                  # Automated tests
│   └── results/                # Evaluation files
├── frontend/                   # HTML, CSS and JavaScript
├── docs/figures/                # System diagrams
├── requirements.txt            # Python dependencies
├── .env.example                # Example configuration
└── README.md
```

## 8. Troubleshooting

| Problem | What to check |
|---|---|
| Python command not found | Install Python and reopen your terminal. On Windows, try `py --version`. |
| PowerShell blocks activation | Use `venv\Scripts\python.exe` directly instead of activating the environment (from the project root). After changing to `backend`, use `..\venv\Scripts\python.exe` instead of `python`. |
| `requirements.txt` not found | Run Step 3 from the project root, not the backend folder. |
| `No module named uvicorn` | Activate the virtual environment and repeat Step 3. |
| `Could not import module main` | Make sure you are in the `backend` folder. |
| Browser cannot connect | Check that the server is running and open the `/app` address. |
| Port 8000 already in use | Stop the other server using that port and restart the application. |
| Only predefined exercises appear | Check the API key and `USE_FAKE` setting, then restart the server from the same terminal. |
| Gemini generation fails | Check your API key, internet connection, quota and model availability. Fake mode can be used to test the rest of the system. |

## 9. Privacy and scope

The prototype uses session identifiers rather than user accounts. The Gemini key and answer checking remain on the backend. Do not commit API keys or local database files. This is a research prototype for local use, not a production learning platform.
