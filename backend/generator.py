"""Exercise generation with Gemini, fake mode, validation, and fallback models."""

import json
import os
from dataclasses import dataclass, field
from typing import List, Optional

from pydantic import BaseModel, ValidationError

from validation import tidy, validate_exercise

PROMPT_VERSION = "v2"
MAX_TRIES = 2
TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACKS = ["gemini-3.8-flash"]


class Exercise(BaseModel):
    category: str
    level: str
    exercise_type: str
    question: str
    options: List[str]
    correct_answer: str
    explanation: str


@dataclass
class GenerationResult:
    exercise: Exercise
    source: str
    provider: Optional[str] = None
    model: Optional[str] = None
    attempts: int = 1
    rejections: List[str] = field(default_factory=list)
    prompt_version: str = PROMPT_VERSION


class GenerationError(Exception):
    pass


def model_chain() -> List[str]:
    main = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    env = os.getenv("FALLBACK_MODELS")
    fallbacks = (
        [m.strip() for m in env.split(",") if m.strip()]
        if env is not None
        else DEFAULT_FALLBACKS
    )
    return [main] + [m for m in fallbacks if m != main]


def fake_mode() -> bool:
    return os.getenv("USE_FAKE") == "1" or not os.getenv("GEMINI_API_KEY")


def describe_mode() -> str:
    if fake_mode():
        return "fake"
    return f"ai (gemini: {' -> '.join(model_chain())})"


FAKE_ITEMS = {
    "prepositions": (
        "She arrived ___ the airport.",
        ["at", "in", "on", "to"],
        "at",
        "We use 'at' with specific points or places such as an airport or a station.",
    ),
    "articles": (
        "I saw ___ elephant at the zoo.",
        ["a", "an", "the", "no article"],
        "an",
        "We use 'an' before a vowel sound.",
    ),
    "verbs": (
        "Yesterday she ___ to work by bus.",
        ["go", "goes", "went", "gone"],
        "went",
        "'Yesterday' signals the past simple, and the past simple of 'go' is 'went'.",
    ),
    "vocabulary": (
        "The opposite of 'cheap' is ___.",
        ["expensive", "poor", "easy", "small"],
        "expensive",
        "'Expensive' means costing a lot of money, the opposite of 'cheap'.",
    ),
}


def fake_exercise(level: str, category: str, exercise_type: str) -> Exercise:
    question, options, answer, explanation = FAKE_ITEMS[category]
    return Exercise(
        category=category,
        level=level,
        exercise_type=exercise_type,
        question=question,
        options=options if exercise_type == "multiple_choice" else [],
        correct_answer=answer,
        explanation=explanation,
    )


SYSTEM_PROMPT = (
    "You are an experienced EFL teacher who writes precise, unambiguous exercises. "
    "Return only the requested structured exercise."
)


def build_prompt(level: str, category: str, exercise_type: str) -> str:
    readable_type = exercise_type.replace("_", " ")
    if exercise_type == "multiple_choice":
        format_rules = (
            "- exactly 4 different options\n"
            "- exactly 1 correct answer, which must be one of the options word for word\n"
            "- the 3 wrong options must be clearly wrong in this sentence\n"
            "- the question contains exactly one gap written as ___"
        )
    else:
        format_rules = (
            "- options must be an empty list []\n"
            "- the question contains exactly one gap written as ___\n"
            "- exactly 1 acceptable answer of one to three words, so that no other answer fits"
        )

    return f"""Generate exactly one English exercise.

Level: {level}
Category: {category}
Exercise type: {readable_type}

Requirements:
{format_rules}
- natural English
- vocabulary and grammar suitable for {level} learners (CEFR)
- the exercise must test {category}, not another area
- include a short explanation (one or two sentences) of why the answer is correct

Use these exact values:
"category": "{category}", "level": "{level}", "exercise_type": "{exercise_type}"
"""


def _create_client():
    from google import genai

    return genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def _call_model(client, model: str, prompt: str) -> Exercise:
    from google.genai import types

    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.3,
            response_mime_type="application/json",
            response_schema=Exercise,
        ),
    )

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, Exercise):
        return parsed
    if parsed is not None:
        return Exercise.model_validate(parsed)
    return Exercise.model_validate(json.loads(response.text or ""))


def _status_code(err: Exception):
    for name in ("status_code", "code"):
        value = getattr(err, name, None)
        if isinstance(value, int):
            return value
    return None


def _is_transient(err: Exception) -> bool:
    status = _status_code(err)
    if status is not None:
        return status in TRANSIENT_STATUS
    return type(err).__name__ in {
        "APIError",
        "ServerError",
        "ClientError",
        "TimeoutError",
        "ConnectionError",
    }


def ai_generate(level: str, category: str, exercise_type: str) -> GenerationResult:
    client = _create_client()
    prompt = build_prompt(level, category, exercise_type)

    attempts = 0
    rejections: List[str] = []
    last_error: Optional[Exception] = None

    for model in model_chain():
        for _ in range(MAX_TRIES):
            attempts += 1
            try:
                exercise = tidy(_call_model(client, model, prompt))
            except (ValidationError, json.JSONDecodeError, ValueError) as err:
                rejections.append(f"{model}: reply did not match the schema")
                last_error = err
                continue
            except Exception as err:
                if _is_transient(err):
                    status = _status_code(err) or "connection error"
                    rejections.append(f"{model}: unavailable ({status})")
                    last_error = err
                    break
                raise GenerationError(f"Gemini request failed: {err}") from err

            problems = validate_exercise(exercise, level, category, exercise_type)
            if not problems:
                return GenerationResult(
                    exercise=exercise,
                    source="ai",
                    provider="gemini",
                    model=model,
                    attempts=attempts,
                    rejections=rejections,
                )
            rejections.append(f"{model}: " + "; ".join(problems))

    raise GenerationError(
        f"No valid exercise after {attempts} attempts. Last problems: "
        + (rejections[-1] if rejections else str(last_error))
    )


def generate(level: str, category: str, exercise_type: str) -> GenerationResult:
    if fake_mode():
        return GenerationResult(fake_exercise(level, category, exercise_type), "fake")
    return ai_generate(level, category, exercise_type)
