"""
export the logged data (e.g. after the user test) for analysis.

Run from the backend/ folder:
    python3 export_data.py

Output (in backend/results/export/):
    sessions.csv, exercises.csv, answers.csv, scores.csv   the raw tables
    session_summary.csv   one row per learner (anonymous session ID):
        answers, accuracy, exercises per mode, how often the adaptive system
        switched category, the final scores and the weakest category

Session IDs are random strings, so the files contain no personal data.
Match a participant's questionnaire to their data via the session ID shown
at the top of the app, never via names.
"""

import csv
import sqlite3

import db
from learner_model import CATEGORIES, weakest_category

OUT = db.Path(__file__).resolve().parent / "results" / "export"


def dump(conn, table):
    rows = conn.execute(f"SELECT * FROM {table}").fetchall()
    with open(OUT / f"{table}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if rows:
            w.writerow(rows[0].keys())
            w.writerows([tuple(r) for r in rows])
    return len(rows)


def session_summary(conn):
    sessions = [r["session_id"] for r in conn.execute("SELECT session_id FROM sessions ORDER BY created_at")]
    out = []
    for s in sessions:
        answers = conn.execute(
            "SELECT correct FROM answers WHERE session_id = ? ORDER BY answer_id", (s,)).fetchall()
        modes = dict(conn.execute(
            "SELECT mode, COUNT(*) FROM exercises WHERE session_id = ? GROUP BY mode", (s,)).fetchall())
        adaptive = [r["category"] for r in conn.execute(
            "SELECT category FROM exercises WHERE session_id = ? AND mode = 'adaptive' ORDER BY exercise_id",
            (s,))]
        switches = sum(1 for a, b in zip(adaptive, adaptive[1:]) if a != b)
        sc = {r["category"]: (r["score"], r["attempts"]) for r in conn.execute(
            "SELECT category, score, attempts FROM scores WHERE session_id = ?", (s,))}
        scores = {c: sc[c][0] for c in CATEGORIES}
        attempts = {c: sc[c][1] for c in CATEGORIES}
        n = len(answers)
        row = {
            "session_id": s,
            "answers": n,
            "accuracy": round(sum(a["correct"] for a in answers) / n, 3) if n else "",
            "adaptive_exercises": modes.get("adaptive", 0),
            "manual_exercises": modes.get("manual", 0),
            "adaptive_category_switches": switches,
        }
        row.update({f"final_score_{c}": scores[c] for c in CATEGORIES})
        row["weakest_at_end"] = weakest_category(scores, attempts)
        out.append(row)

    with open(OUT / "session_summary.csv", "w", newline="", encoding="utf-8") as f:
        if out:
            w = csv.DictWriter(f, fieldnames=list(out[0]))
            w.writeheader()
            w.writerows(out)
    return len(out)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    db.init_db()
    conn = sqlite3.connect(db.db_path())
    conn.row_factory = sqlite3.Row
    try:
        for table in ("sessions", "exercises", "answers", "scores"):
            print(f"{table}: {dump(conn, table)} rows")
        print(f"session_summary: {session_summary(conn)} learners")
    finally:
        conn.close()
    print(f"\nFiles saved in {OUT}")


if __name__ == "__main__":
    main()
