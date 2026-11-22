"""Tests for generation retries and model fallback."""

import pytest

import generator
from generator import Exercise, GenerationError


class Overloaded(Exception):
    status_code = 503


class BadKey(Exception):
    status_code = 401


def good(model):
    return Exercise(
        category="verbs",
        level="A2",
        exercise_type="multiple_choice",
        question="Yesterday she ___ home.",
        options=["go", "went", "goes", "gone"],
        correct_answer="went",
        explanation="Past simple of 'go' is 'went'."
    )


def bad(model):
    return Exercise(
        category="verbs",
        level="A2",
        exercise_type="multiple_choice",
        question="Yesterday she ___ home.",
        options=["go", "goes", "gone"],
        correct_answer="went",
        explanation="Past simple of 'go' is 'went'."
    )


@pytest.fixture
def ai_mode(monkeypatch):
    monkeypatch.delenv("USE_FAKE", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("FALLBACK_MODELS", raising=False)
    monkeypatch.setattr(generator, "_create_client", lambda: None)


def script(monkeypatch, replies):
    """Make the LLM answer with the given list of functions/exceptions, in order."""
    calls = []

    def fake_call(client, model, prompt):
        calls.append(model)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply(model)

    monkeypatch.setattr(generator, "_call_model", fake_call)
    return calls


def test_invalid_reply_is_retried(ai_mode, monkeypatch):
    calls = script(monkeypatch, [bad, good])

    result = generator.generate("A2", "verbs", "multiple_choice")

    assert result.attempts == 2
    assert len(result.rejections) == 1
    assert "expected exactly 4" in result.rejections[0]

    assert calls == [
        "gemini-3.1-flash-lite",
        "gemini-3.1-flash-lite",
    ]


def test_overloaded_model_falls_back(ai_mode, monkeypatch):
    calls = script(monkeypatch, [Overloaded("busy"), good])

    result = generator.generate("A2", "verbs", "multiple_choice")

    assert result.model == "gemini-3.6-flash"

    assert calls == [
        "gemini-3.1-flash-lite",
        "gemini-3.6-flash",
    ]


def test_gives_up_after_all_attempts(ai_mode, monkeypatch):
    script(monkeypatch, [bad] * 6)

    with pytest.raises(GenerationError):
        generator.generate("A2", "verbs", "multiple_choice")


def test_non_transient_error_is_not_retried(ai_mode, monkeypatch):
    calls = script(monkeypatch, [BadKey("invalid key"), good])

    with pytest.raises(GenerationError):
        generator.generate("A2", "verbs", "multiple_choice")

    assert len(calls) == 1


def test_prompt_contains_the_request():
    prompt = generator.build_prompt("B2", "articles", "gap_fill")

    assert "Requested CEFR level: B2" in prompt
    assert "Requested category: articles" in prompt
    assert "gap fill" in prompt