"""Exercise generation with Gemini, fake mode, validation, and fallback models."""

import json
import os
from dataclasses import dataclass, field
from typing import List, Optional

from pydantic import BaseModel, ValidationError

from validation import tidy, validate_exercise

PROMPT_VERSION = "v5"
MAX_TRIES = 3
TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}

DEFAULT_MODEL = "gemini-3.1-flash-lite"
DEFAULT_FALLBACKS = ["gemini-3.6-flash"]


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
        format_rules = """
- exactly 4 different options
- exactly 1 option must be correct
- the correct answer must appear word for word in the options
- all distractors must be plausible enough to test the learner
- no distractor may also be grammatically or semantically acceptable
- the question must contain exactly one gap written as ___
"""

    else:
        format_rules = """
- options must be an empty list []
- the question must contain exactly one gap written as ___
- the correct answer must contain one to three words
- exactly ONE natural English answer may fit the gap
- the correct_answer must be text that can literally be inserted into the gap
- do not use labels such as "no article", "zero article", or grammatical terminology as the answer
"""

    category_rules = {
        "verbs": """
VERB-SPECIFIC RULES:
- Prefer testing a grammatical verb form, tense, aspect, or a strongly fixed verb construction.
- Do NOT create an open lexical gap where many different verbs could make sense.
- Use explicit grammatical clues such as time expressions, sequence of events, auxiliaries, or conditionals.
- For gap-fill exercises, avoid vague structures such as:
  "The company decided to ___..."
  "She wants to ___..."
  "They tried to ___..."
  because many verbs can fit.
""",

        "articles": """
ARTICLE-SPECIFIC RULES:
- The gap must specifically test a, an, the, or absence of an article.
- The surrounding context must make definiteness or indefiniteness clear.
- For B1 and B2, do not rely only on very basic a/an-before-vowel rules.
- At higher levels, prefer contextual article use, reference, institutions, abstract nouns, or fixed patterns.
""",

        "prepositions": """
PREPOSITION-SPECIFIC RULES:
- Prefer established collocations or structures where one preposition is clearly required.
- Avoid contexts where several prepositions could be acceptable with slightly different meanings.
- For B1 and B2, use more advanced collocations or formal prepositional constructions.
""",

       "vocabulary": """
VOCABULARY-SPECIFIC RULES:
- Vocabulary gap-fill exercises must have exactly one natural answer.
- Do NOT create an open-ended verb slot unless the answer is part of a fixed idiom or highly fixed collocation.
- Avoid vague patterns such as:
  "The company decided to ___ a meeting."
  "She wants to ___ a team."
  "They managed to ___ an increase."
  "The company decided to ___ its strategy."
  because several verbs can fit naturally.

- Prefer one of these designs:
  1. a fixed idiom,
  2. a highly fixed collocation,
  3. an embedded definition or paraphrase,
  4. a contrast that makes only one word appropriate,
  5. context that explicitly describes the meaning of the target word.

- Before returning a vocabulary gap-fill, generate at least THREE realistic alternative answers internally.
- Insert each alternative into the sentence.
- If any alternative produces a natural and semantically reasonable sentence, reject the draft and create a new exercise.
- Do not choose an answer merely because it is the most precise or most common collocation. It must be the only clearly acceptable answer.
- For B1 and B2 vocabulary exercises, prefer meaningful lexical distinctions, idioms, or fixed collocations rather than simply making the sentence longer.
"""
    }

    return f"""Generate exactly one English-learning exercise.

Requested CEFR level: {level}
Requested category: {category}
Exercise type: {readable_type}

FORMAT REQUIREMENTS:
{format_rules}

{category_rules[category]}

GENERAL LANGUAGE REQUIREMENTS:
- Use natural, idiomatic, grammatically correct English.
- The exercise must specifically test {category}.
- The difficulty must genuinely match CEFR level {level}.
- Do not make the exercise substantially easier than the requested level.
- Add enough context to make the intended answer clear.

CEFR GUIDANCE:
- A1: basic everyday language and very simple structures.
- A2: familiar situations with a broader range of basic grammar and vocabulary.
- B1: intermediate structures, collocations, or vocabulary requiring contextual understanding.
- B2: advanced structures, less obvious collocations, nuanced vocabulary distinctions, or more complex contextual interpretation.

For B1 and B2:
- avoid exercises that mainly test elementary A1/A2 rules;
- do not make the sentence longer only to make it look more advanced;
- the linguistic decision itself must be appropriate for the requested level.

UNIQUE-ANSWER REQUIREMENT:
This is extremely important.

Before returning the exercise, mentally test the blank with at least THREE plausible alternative answers.

Ask:
- Could a synonym also fit?
- Could another verb naturally fit?
- Could another preposition work with a different but reasonable meaning?
- Could another article be justified by the context?
- Could another common English expression complete the sentence?

If ANY alternative is grammatically and semantically natural:
REJECT YOUR OWN DRAFT AND WRITE A NEW EXERCISE.

Do not return the exercise until only one natural answer remains.

For gap-fill exercises:
- context must constrain the answer, not merely suggest it;
- avoid open-ended semantic gaps;
- prefer grammatical constraints, fixed collocations, or explicit contextual clues.

MULTIPLE-CHOICE CHECK:
Test each of the four options by inserting it into the sentence.

For every distractor verify:
- it is definitely wrong in this exact context;
- it cannot be defended as an alternative correct answer;
- the explanation does not make an incorrect linguistic claim simply to reject it.

EXPLANATION REQUIREMENTS:
- one or two concise sentences;
- explain why the answer is correct in this exact context;
- if useful, briefly explain why the closest alternative is wrong;
- do not make absolute claims that are linguistically inaccurate;
- make the explanation suitable for a {level} learner.

FINAL INTERNAL QUALITY CHECK:
Before returning the JSON, verify all of the following:

1. The sentence is grammatical and natural.
2. The exercise actually tests {category}.
3. The linguistic difficulty matches {level}.
4. Exactly one natural answer exists.
5. No reasonable synonym or alternative expression also fits.
6. Every multiple-choice distractor is genuinely incorrect.
7. The correct answer can literally be inserted into the gap.
8. The explanation is linguistically accurate.
9. The explanation does not falsely claim that another valid construction is impossible.

If any check fails, rewrite the exercise before returning it.

Use these exact values:
"category": "{category}"
"level": "{level}"
"exercise_type": "{exercise_type}"
"""


def _create_client():
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options=types.HttpOptions(
            timeout=60000
        ),
    )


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
