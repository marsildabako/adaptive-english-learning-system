"""Learner-score updates and weakest-category selection."""

import os

CATEGORIES = ["verbs", "articles", "prepositions", "vocabulary"]

START_SCORE = 50.0

# Recent answers receive 20% weight by default.
ALPHA = float(os.getenv("LEARNER_ALPHA", "0.2"))


def update_score(previous_score: float, correct: bool, alpha: float = ALPHA) -> float:
    """Update one category score after an answer."""
    current_result = 100.0 if correct else 0.0
    new_score = alpha * current_result + (1 - alpha) * previous_score
    return round(new_score, 1)


def weakest_category(scores: dict, attempts: dict) -> str:
    """Lowest score wins. On a tie, the less practised category, then list order."""
    return min(CATEGORIES, key=lambda c: (scores[c], attempts[c], CATEGORIES.index(c)))
