"""SQLite persistence for sessions, exercises, answers and learner scores."""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from learner_model import CATEGORIES, START_SCORE

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id  TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exercises (
    exercise_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at      TEXT NOT NULL,
    session_id      TEXT,
    mode            TEXT NOT NULL,      -- adaptive, manual or batch
    source          TEXT NOT NULL,      -- fake or ai
    provider        TEXT,
    model           TEXT,
    prompt_version  TEXT,
    level           TEXT NOT NULL,
    category        TEXT NOT NULL,
    exercise_type   TEXT NOT NULL,
    question        TEXT NOT NULL,
    options_json    TEXT NOT NULL,
    correct_answer  TEXT NOT NULL,
    explanation     TEXT NOT NULL,
    attempts        INTEGER NOT NULL,
    rejections_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS answers (
    answer_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT NOT NULL,
    session_id    TEXT NOT NULL REFERENCES sessions(session_id),
    exercise_id   INTEGER NOT NULL REFERENCES exercises(exercise_id),
    category      TEXT NOT NULL,
    given_answer  TEXT NOT NULL,
    correct       INTEGER NOT NULL,
    score_before  REAL NOT NULL,
    score_after   REAL NOT NULL,
    alpha         REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS scores (
    session_id  TEXT NOT NULL REFERENCES sessions(session_id),
    category    TEXT NOT NULL,
    score       REAL NOT NULL,
    attempts    INTEGER NOT NULL,
    PRIMARY KEY (session_id, category)
);
"""


def db_path() -> Path:
    return Path(os.getenv("DB_PATH", str(DEFAULT_PATH)))


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


# Learners

def ensure_session(session_id: str) -> None:
    """Create the learner with neutral start scores if it does not exist yet."""
    with connect() as conn:
        created = conn.execute(
            "INSERT OR IGNORE INTO sessions (session_id, created_at) VALUES (?, ?)",
            (session_id, now()),
        ).rowcount
        if created:
            conn.executemany(
                "INSERT INTO scores (session_id, category, score, attempts) VALUES (?, ?, ?, 0)",
                [(session_id, c, START_SCORE) for c in CATEGORIES],
            )


def get_scores(session_id: str) -> Tuple[Dict[str, float], Dict[str, int]]:
    ensure_session(session_id)
    with connect() as conn:
        rows = conn.execute(
            "SELECT category, score, attempts FROM scores WHERE session_id = ?", (session_id,)
        ).fetchall()
    scores = {r["category"]: r["score"] for r in rows}
    attempts = {r["category"]: r["attempts"] for r in rows}
    return ({c: scores[c] for c in CATEGORIES}, {c: attempts[c] for c in CATEGORIES})


def get_history(session_id: str, limit: int = 20) -> List[dict]:
    with connect() as conn:
        rows = conn.execute(
            """SELECT a.created_at, a.category, e.question, a.given_answer, a.correct,
                      a.score_before, a.score_after
               FROM answers a JOIN exercises e ON e.exercise_id = a.exercise_id
               WHERE a.session_id = ? ORDER BY a.answer_id DESC LIMIT ?""",
            (session_id, limit),
        ).fetchall()
    history = [dict(r) for r in reversed(rows)]
    for h in history:
        h["correct"] = bool(h["correct"])
    return history


# Exercises and answers

def save_exercise(result, mode: str, session_id: Optional[str] = None) -> int:
    ex = result.exercise
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO exercises (created_at, session_id, mode, source, provider, model,
                   prompt_version, level, category, exercise_type, question, options_json,
                   correct_answer, explanation, attempts, rejections_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (now(), session_id, mode, result.source, result.provider, result.model,
             result.prompt_version, ex.level, ex.category, ex.exercise_type, ex.question,
             json.dumps(ex.options), ex.correct_answer, ex.explanation, result.attempts,
             json.dumps(result.rejections)),
        )
        return cur.lastrowid


def get_exercise(exercise_id: int) -> Optional[dict]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM exercises WHERE exercise_id = ?", (exercise_id,)).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["options"] = json.loads(data.pop("options_json"))
    data["rejections"] = json.loads(data.pop("rejections_json"))
    return data


def already_answered(session_id: str, exercise_id: int) -> bool:
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM answers WHERE session_id = ? AND exercise_id = ?", (session_id, exercise_id)
        ).fetchone()
    return row is not None


def record_answer(session_id: str, exercise_id: int, category: str, given_answer: str,
                  correct: bool, score_before: float, score_after: float, alpha: float) -> None:
    """Store the answer and score update in one transaction."""
    with connect() as conn:
        conn.execute(
            """INSERT INTO answers (created_at, session_id, exercise_id, category, given_answer,
                   correct, score_before, score_after, alpha)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (now(), session_id, exercise_id, category, given_answer, int(correct),
             score_before, score_after, alpha),
        )
        conn.execute(
            "UPDATE scores SET score = ?, attempts = attempts + 1 WHERE session_id = ? AND category = ?",
            (score_after, session_id, category),
        )
