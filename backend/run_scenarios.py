"""
test scenarios for the learner model, run against the real API.

Run from the backend/ folder:
    python3 run_scenarios.py

Each scenario uses a fresh, temporary database and fake mode, so the result
depends only on the adaptive logic and never on the AI. The expected values are
derived from the update rule before the scenario runs, then compared with what
the system actually did.

Output: backend/results/scenario_report.md and scenario_report.csv
"""

import csv
import os
import tempfile
from pathlib import Path

# Fake mode and a throw-away database, set BEFORE the app is imported.
os.environ["USE_FAKE"] = "1"
os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp()) / "scenarios.db")

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from generator import FAKE_ITEMS  # noqa: E402
from learner_model import ALPHA, START_SCORE, update_score  # noqa: E402

client = TestClient(main.app)
RESULTS = Path(__file__).resolve().parent / "results"
results = []


def answer(session, category, correct):
    """Get an exercise of this category (manual mode) and answer it right or wrong."""
    ex = client.post("/generate-exercise", json={
        "session_id": session, "level": "B1", "weak_area": category, "exercise_type": "gap_fill",
    }).json()
    given = FAKE_ITEMS[category][2] if correct else "wrong answer"
    return client.post("/answer", json={
        "session_id": session, "exercise_id": ex["exercise_id"], "given_answer": given,
    }).json()


def next_category(session):
    return client.post("/next-exercise", json={
        "session_id": session, "level": "B1", "exercise_type": "multiple_choice",
    }).json()["chosen_category"]


def record(scenario, description, expected, actual):
    results.append({"scenario": scenario, "description": description,
                    "expected": str(expected), "actual": str(actual),
                    "result": "PASS" if str(expected) == str(actual) else "FAIL"})


# ---------------------------------------------------------------------------

def scenario_a():
    """Repeated wrong answers make a category the highest priority."""
    s = "scenario_a"
    answer(s, "verbs", True)          # some prior practice in other categories
    answer(s, "articles", True)
    expected_score = START_SCORE
    for _ in range(3):
        expected_score = update_score(expected_score, False)
        summary = answer(s, "prepositions", False)["learner"]
    record("A", "Score of prepositions after 3 wrong answers", expected_score,
           summary["scores"]["prepositions"])
    record("A", "Category chosen next by the system", "prepositions", next_category(s))


def scenario_b():
    """Correct answers afterwards lower the priority step by step."""
    s = "scenario_b"
    score = START_SCORE
    for _ in range(3):
        score = update_score(score, False)
        answer(s, "prepositions", False)
    # expected: how many correct answers until the score is back at the others' level (50)
    expected_steps, sim = 0, score
    while sim < START_SCORE:
        sim = update_score(sim, True)
        expected_steps += 1
    steps, scores_seen = 0, []
    while next_category(s) == "prepositions" and steps < 20:
        summary = answer(s, "prepositions", True)["learner"]
        scores_seen.append(summary["scores"]["prepositions"])
        steps += 1
    record("B", "Correct answers until prepositions is no longer chosen", expected_steps, steps)
    record("B", "Score rises with every correct answer",
           True, all(b > a for a, b in zip(scores_seen, scores_seen[1:])))


def scenario_c():
    """A new learner: all scores equal, tie-break decides."""
    s = "scenario_c"
    record("C", "First category for a new learner (tie-break: list order)", "verbs", next_category(s))
    answer(s, "verbs", True)
    answer(s, "verbs", False)
    # verbs now below 50 -> chosen again; articles etc. still 50
    expected = "verbs" if update_score(update_score(START_SCORE, True), False) < START_SCORE else "articles"
    record("C", "Category after one correct and one wrong verb answer", expected, next_category(s))


def scenario_d():
    """Scores stay within 0-100 however long the learner practises."""
    s = "scenario_d"
    for _ in range(30):
        top = answer(s, "vocabulary", True)["learner"]["scores"]["vocabulary"]
    for _ in range(30):
        bottom = answer(s, "articles", False)["learner"]["scores"]["articles"]
    record("D", "Vocabulary after 30 correct answers is at most 100", True, 0 <= top <= 100)
    record("D", "Articles after 30 wrong answers is at least 0", True, 0 <= bottom <= 100)


def scenario_e():
    """Server-side answer checking and data protection rules."""
    s = "scenario_e"
    ex = client.post("/generate-exercise", json={
        "session_id": s, "level": "A2", "weak_area": "articles", "exercise_type": "gap_fill"}).json()
    record("E", "Browser does not receive the correct answer in advance", False, "correct_answer" in ex)
    r = client.post("/answer", json={"session_id": s, "exercise_id": ex["exercise_id"],
                                     "given_answer": "  AN. "}).json()
    record("E", "Answer accepted regardless of case, spaces and full stop", True, r["correct"])
    dup = client.post("/answer", json={"session_id": s, "exercise_id": ex["exercise_id"],
                                       "given_answer": "an"})
    record("E", "Second answer to the same exercise is refused (HTTP)", 409, dup.status_code)
    bad = client.post("/next-exercise", json={"session_id": "Jane Doe <jane@mail.com>",
                                              "level": "B1", "exercise_type": "gap_fill"})
    record("E", "Session ID that is not anonymous-looking is refused (HTTP)", 422, bad.status_code)


def scenario_f():
    """The learner model survives a restart (SQLite, SQLite)."""
    s = "scenario_f"
    before = answer(s, "verbs", False)["learner"]["scores"]
    import importlib
    import db
    importlib.reload(db)                      # new module state = like a fresh server process
    after = TestClient(main.app).get(f"/learner/{s}").json()["scores"]
    record("F", "Scores identical after reloading from the database", before, after)


# ---------------------------------------------------------------------------

def main_run():
    for scenario in (scenario_a, scenario_b, scenario_c, scenario_d, scenario_e, scenario_f):
        scenario()

    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / "scenario_report.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["scenario", "description", "expected", "actual", "result"])
        w.writeheader()
        w.writerows(results)

    passed = sum(r["result"] == "PASS" for r in results)
    lines = [f"# Scenario tests of the learner model (alpha = {ALPHA})", "",
             f"{passed} of {len(results)} checks passed.", "",
             "| Scenario | Check | Expected | Actual | Result |", "|---|---|---|---|---|"]
    lines += [f"| {r['scenario']} | {r['description']} | {r['expected']} | {r['actual']} | {r['result']} |"
              for r in results]
    (RESULTS / "scenario_report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main_run()
