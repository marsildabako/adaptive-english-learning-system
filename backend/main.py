"""FastAPI backend for the adaptive English learning prototype."""

from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from typing import Dict, List, Literal, Optional, Tuple

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
from generator import GenerationError, describe_mode, generate
from learner_model import ALPHA, update_score, weakest_category
from validation import check_answer

app = FastAPI(title="Adaptive English Learning")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
db.init_db()

# Generate the next adaptive exercise in the background after an answer.
_prefetch_pool = ThreadPoolExecutor(max_workers=2)
_prefetch_lock = Lock()
_prefetch_jobs: Dict[Tuple[str, str, str, str], Future] = {}

# Request and response models

Level = Literal["A1", "A2", "B1", "B2"]
Category = Literal["verbs", "articles", "prepositions", "vocabulary"]
ExerciseType = Literal["multiple_choice", "gap_fill"]
SessionId = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")


class ExerciseRequest(BaseModel):
    level: Level
    weak_area: Category
    exercise_type: ExerciseType
    session_id: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")


class AdaptiveRequest(BaseModel):
    session_id: str = SessionId
    level: Level
    exercise_type: ExerciseType


class AnswerIn(BaseModel):
    session_id: str = SessionId
    exercise_id: int
    given_answer: str = Field(max_length=200)


class PublicExercise(BaseModel):
    """What the browser receives: no correct answer and no explanation before answering."""
    exercise_id: int
    category: str
    level: str
    exercise_type: str
    question: str
    options: List[str]
    source: str


class AdaptiveExercise(BaseModel):
    exercise: PublicExercise
    chosen_category: str
    reason: str
    scores: dict


# Helpers

def create_exercise(level: str, category: str, exercise_type: str, mode: str,
                    session_id: Optional[str]) -> PublicExercise:
    try:
        result = generate(level, category, exercise_type)
    except GenerationError as err:
        raise HTTPException(status_code=502, detail=str(err))
    return public_exercise_from_result(result, mode, session_id)


def learner_summary(session_id: str) -> dict:
    scores, attempts = db.get_scores(session_id)
    return {
        "session_id": session_id,
        "alpha": ALPHA,
        "scores": scores,
        "attempts": attempts,
        "weakest": weakest_category(scores, attempts),
        "history": db.get_history(session_id),
    }


def _prefetch_key(session_id: str, level: str, exercise_type: str, category: str):
    return (session_id, level, exercise_type, category)


def ranked_categories(scores: dict, attempts: dict) -> List[str]:
    """Rank categories using the same rules as weakest-category selection."""
    order = {name: i for i, name in enumerate(scores.keys())}
    return sorted(
        scores.keys(),
        key=lambda name: (scores[name], attempts.get(name, 0), order[name]),
    )


def prefetch_likely_next(session_id: str, level: str, exercise_type: str,
                         scores: dict, attempts: dict) -> None:
    """Prepare the two categories most likely to be selected after the current answer."""
    for category in ranked_categories(scores, attempts)[:2]:
        start_prefetch(session_id, level, exercise_type, category)


def start_prefetch(session_id: str, level: str, exercise_type: str, category: str) -> None:
    """Start generating the likely next adaptive exercise without blocking the answer response."""
    key = _prefetch_key(session_id, level, exercise_type, category)
    with _prefetch_lock:
        existing = _prefetch_jobs.get(key)
        if existing is None or existing.cancelled():
            _prefetch_jobs[key] = _prefetch_pool.submit(generate, level, category, exercise_type)


def take_prefetched(session_id: str, level: str, exercise_type: str, category: str):
    """Return the prefetched generation result, waiting only for any unfinished part."""
    key = _prefetch_key(session_id, level, exercise_type, category)
    with _prefetch_lock:
        future = _prefetch_jobs.pop(key, None)
    if future is None:
        return None
    try:
        return future.result()
    except GenerationError:
        return None
    except Exception:
        return None


def public_exercise_from_result(result, mode: str, session_id: Optional[str]) -> PublicExercise:
    exercise_id = db.save_exercise(result, mode, session_id)
    ex = result.exercise
    return PublicExercise(
        exercise_id=exercise_id, category=ex.category, level=ex.level,
        exercise_type=ex.exercise_type, question=ex.question, options=ex.options,
        source=result.source,
    )


# Endpoints

@app.get("/")
def home():
    return {"message": "Backend works", "mode": describe_mode(), "database": str(db.db_path())}


@app.post("/generate-exercise", response_model=PublicExercise)
def generate_exercise(req: ExerciseRequest):
    """Manual mode: the learner chooses the category."""
    if req.session_id:
        db.ensure_session(req.session_id)
    return create_exercise(req.level, req.weak_area, req.exercise_type, "manual", req.session_id)


@app.post("/next-exercise", response_model=AdaptiveExercise)
def next_exercise(req: AdaptiveRequest):
    """Generate the next exercise from the learner's weakest category."""
    scores, attempts = db.get_scores(req.session_id)
    category = weakest_category(scores, attempts)

    result = take_prefetched(req.session_id, req.level, req.exercise_type, category)
    if result is not None:
        exercise = public_exercise_from_result(result, "adaptive", req.session_id)
    else:
        exercise = create_exercise(req.level, category, req.exercise_type, "adaptive", req.session_id)

    # While the learner works on this exercise, prepare the two categories
    # that are most likely to be needed next.
    prefetch_likely_next(
        req.session_id, req.level, req.exercise_type, scores, attempts
    )

    return AdaptiveExercise(
        exercise=exercise,
        chosen_category=category,
        reason=f"'{category}' has the lowest score ({scores[category]:.1f}/100).",
        scores=scores,
    )


@app.post("/answer")
def answer(ans: AnswerIn):
    """Check an answer and update the corresponding learner score."""
    exercise = db.get_exercise(ans.exercise_id)
    if exercise is None:
        raise HTTPException(status_code=404, detail="Unknown exercise")
    db.ensure_session(ans.session_id)
    if db.already_answered(ans.session_id, ans.exercise_id):
        raise HTTPException(status_code=409, detail="This exercise has already been answered")

    correct = check_answer(exercise["correct_answer"], ans.given_answer)
    category = exercise["category"]
    scores, _ = db.get_scores(ans.session_id)
    before = scores[category]
    after = update_score(before, correct)
    db.record_answer(ans.session_id, ans.exercise_id, category, ans.given_answer,
                     correct, before, after, ALPHA)

    # Make sure the newly selected weak areas are also being prepared.
    if exercise["mode"] == "adaptive":
        updated_scores, updated_attempts = db.get_scores(ans.session_id)
        prefetch_likely_next(
            ans.session_id, exercise["level"], exercise["exercise_type"],
            updated_scores, updated_attempts,
        )

    return {
        "correct": correct,
        "correct_answer": exercise["correct_answer"],
        "explanation": exercise["explanation"],
        "learner": learner_summary(ans.session_id),
    }


@app.get("/learner/{session_id}")
def get_learner_state(session_id: str):
    """Inspect the learner model: scores, weakest category, last answers."""
    if not session_id.replace("_", "").replace("-", "").isalnum() or len(session_id) > 64:
        raise HTTPException(status_code=422, detail="Invalid session ID")
    return learner_summary(session_id)


# Serve the frontend at http://127.0.0.1:8000/app

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
