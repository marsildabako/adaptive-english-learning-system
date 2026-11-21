"""Tests for exercise validation and answer checking."""

from generator import Exercise
from validation import check_answer, tidy, validate_exercise


def mc(**changes):
    data = dict(category="prepositions", level="B1", exercise_type="multiple_choice",
                question="She arrived ___ the airport.", options=["at", "in", "on", "to"],
                correct_answer="at", explanation="We use 'at' with specific places.")
    data.update(changes)
    return Exercise(**data)


def problems(ex, level="B1", category="prepositions", exercise_type="multiple_choice"):
    return validate_exercise(tidy(ex), level, category, exercise_type)


def test_valid_exercise_has_no_problems():
    assert problems(mc()) == []


def test_answer_must_be_among_options():
    assert any("not exactly one of the options" in p for p in problems(mc(correct_answer="by")))


def test_exactly_four_options():
    assert any("expected exactly 4" in p for p in problems(mc(options=["at", "in", "on"])))


def test_options_must_differ():
    assert any("not all different" in p for p in problems(mc(options=["at", "At", "on", "to"])))


def test_exactly_one_gap():
    assert any("2 gaps" in p for p in problems(mc(question="She ___ at ___ the airport.")))
    assert any("0 gaps" in p for p in problems(mc(question="She arrived at the airport.")))


def test_longer_gap_marker_is_tidied():
    assert problems(mc(question="She arrived _____ the airport.")) == []


def test_wrong_level_or_category_is_rejected():
    assert any("level" in p for p in problems(mc(level="B2")))
    assert any("category" in p for p in problems(mc(category="verbs")))


def test_explanation_required():
    assert any("explanation" in p for p in problems(mc(explanation="")))


def test_gap_fill_options_are_cleared_and_long_answers_rejected():
    ex = mc(exercise_type="gap_fill", options=["x"])
    assert tidy(ex).options == []
    assert problems(ex, exercise_type="gap_fill") == []
    long = mc(exercise_type="gap_fill", correct_answer="at the very big")
    assert any("longer than" in p for p in problems(long, exercise_type="gap_fill"))


def test_check_answer_is_tolerant_but_exact():
    assert check_answer("at", " AT. ")
    assert check_answer("don't", "don’t")
    assert not check_answer("at", "in")
