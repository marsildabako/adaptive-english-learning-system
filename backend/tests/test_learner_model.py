"""Tests for learner-score updates and weakest-category selection."""

from learner_model import CATEGORIES, update_score, weakest_category


def test_ema_formula():
    assert update_score(50, False, alpha=0.3) == 35.0      # 0.3*0 + 0.7*50
    assert update_score(50, True, alpha=0.3) == 65.0       # 0.3*100 + 0.7*50
    assert update_score(17.15, True, alpha=0.3) == 42.0


def test_scores_stay_between_0_and_100():
    score = 50
    for _ in range(100):
        score = update_score(score, True)
    assert 0 <= score <= 100
    for _ in range(100):
        score = update_score(score, False)
    assert 0 <= score <= 100


def test_weakest_is_lowest_score():
    scores = {"verbs": 70, "articles": 85, "prepositions": 45, "vocabulary": 90}
    attempts = {c: 3 for c in CATEGORIES}
    assert weakest_category(scores, attempts) == "prepositions"


def test_tie_break_prefers_less_practised_then_list_order():
    scores = {c: 50 for c in CATEGORIES}
    assert weakest_category(scores, {c: 0 for c in CATEGORIES}) == "verbs"
    attempts = {"verbs": 2, "articles": 1, "prepositions": 0, "vocabulary": 0}
    assert weakest_category(scores, attempts) == "prepositions"
