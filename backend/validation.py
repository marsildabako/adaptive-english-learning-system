"""
Validation of generated exercises and server-side answer checking.

The JSON schema (Pydantic) already guarantees that every field is present and
has the right type. These checks go further and test the CONTENT rules that
the prompt asks for. An exercise that breaks one of them is rejected and
generated again.

What these checks cannot judge (grammatical correctness of the sentence,
CEFR suitability and ambiguity in meaning) is rated manually during evaluation.
"""

import re
from typing import List

GAP = "___"
GAP_PATTERN = re.compile(r"_{3,}")
MAX_QUESTION_LENGTH = 300
MIN_EXPLANATION_LENGTH = 10
MAX_GAP_ANSWER_WORDS = 3


def normalise_text(text: str) -> str:
    """Lower case, straight apostrophes, single spaces, no final punctuation."""
    text = text.replace("’", "'").replace("‘", "'")
    text = re.sub(r"\s+", " ", text.strip().lower())
    return text.rstrip(".!?,;:")


def tidy(exercise):
    """Harmless clean-up before checking: trim spaces and unify the gap marker.
    Returns a new exercise object of the same type."""
    data = exercise.model_dump()
    data["question"] = GAP_PATTERN.sub(GAP, data["question"].strip())
    data["options"] = [o.strip() for o in data["options"]]
    data["correct_answer"] = data["correct_answer"].strip()
    data["explanation"] = data["explanation"].strip()
    if data["exercise_type"] == "gap_fill":
        data["options"] = []
    return type(exercise)(**data)


def validate_exercise(exercise, level: str, category: str, exercise_type: str) -> List[str]:
    """Return a list of problems. An empty list means the exercise is accepted."""
    problems = []

    # It must be the exercise that was requested.
    if exercise.level != level:
        problems.append(f"level is '{exercise.level}', expected '{level}'")
    if exercise.category != category:
        problems.append(f"category is '{exercise.category}', expected '{category}'")
    if exercise.exercise_type != exercise_type:
        problems.append(f"exercise type is '{exercise.exercise_type}', expected '{exercise_type}'")

    # The question must contain exactly one gap and have a sensible length.
    gaps = exercise.question.count(GAP)
    if gaps != 1:
        problems.append(f"question has {gaps} gaps, expected exactly 1")
    if len(exercise.question) > MAX_QUESTION_LENGTH:
        problems.append(f"question longer than {MAX_QUESTION_LENGTH} characters")

    # Answer and options.
    answer = exercise.correct_answer
    if not answer:
        problems.append("correct answer is empty")

    if exercise_type == "multiple_choice":
        options = exercise.options
        if len(options) != 4:
            problems.append(f"{len(options)} options, expected exactly 4")
        if any(not o for o in options):
            problems.append("an option is empty")
        normalised = [normalise_text(o) for o in options]
        if len(set(normalised)) != len(normalised):
            problems.append("options are not all different")
        matches = normalised.count(normalise_text(answer)) if answer else 0
        if matches != 1:
            problems.append("correct answer is not exactly one of the options")
    else:
        if answer and len(answer.split()) > MAX_GAP_ANSWER_WORDS:
            problems.append(f"gap-fill answer longer than {MAX_GAP_ANSWER_WORDS} words")

    # Explanation.
    if len(exercise.explanation) < MIN_EXPLANATION_LENGTH:
        problems.append("explanation missing or too short")

    return problems


def check_answer(correct_answer: str, given_answer: str) -> bool:
    """Server-side check: case, spaces, apostrophe style and final punctuation are ignored."""
    return normalise_text(given_answer) == normalise_text(correct_answer)
