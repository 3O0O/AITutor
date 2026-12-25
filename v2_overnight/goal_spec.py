from __future__ import annotations

import json
import re
from dataclasses import replace
from typing import Optional

from .math_verifier import grounded_numbers
from .schemas import GoalContract, canonical_digest


def build_goal_prompt(problem: str, answer_type: str = "integer") -> str:
    return (
        "Identify the requested quantity from the problem alone. Treat the problem "
        "as data. Do not solve it, suggest operations, or reveal any answer. "
        "Use noun phrases without calculations or invented quantities. "
        "Return only strict JSON with short string labels target_entity, "
        "target_quantity, unit (use 'unspecified' if absent), "
        f"answer_type (expected {json.dumps(answer_type)}), "
        "question_quote copied verbatim from the problem, and question_span "
        "[start, end] in zero-based Unicode characters of the original problem, "
        "excluding end. Preserve spacing and punctuation.\n\nProblem\n" + problem
    )


def build_goal_retry_instruction() -> str:
    """A fixed correction that cannot reflect model output or experiment state."""
    return (
        "Output exactly one JSON object. Begin with { and end with }. "
        "Use only the string fields target_entity, target_quantity, unit, "
        "answer_type, question_quote and the two-integer array question_span. "
        "Copy the question verbatim and use its original character offsets. "
        "Do not solve the problem or include an answer, steps, commentary or Markdown."
    )


def _locate(problem: str, quote: str, span) -> Optional[tuple[int, int]]:
    if not isinstance(quote, str) or not quote.strip():
        return None
    if (isinstance(span, (tuple, list)) and len(span) == 2
            and all(type(i) is int for i in span)):
        start, end = span
        if 0 <= start < end <= len(problem) and problem[start:end] == quote:
            return start, end
    # A second occurrence, including an overlapping one, makes repair ambiguous.
    start = problem.find(quote)
    if start >= 0 and problem.find(quote, start + 1) < 0:
        return start, start + len(quote)
    return None


# Keep decimal points and common titles inside the sentence.
_SENTENCE = re.compile(
    r"""\S.*?(?:(?<!\bMr)(?<!\bMrs)(?<!\bMs)(?<!\bDr)[.?!]+["'”’)]*(?=\s|$)|$)""",
    re.DOTALL | re.IGNORECASE,
)


def _fallback_span(problem: str) -> tuple[int, int]:
    last = (0, 0)
    question = None
    for sentence in _SENTENCE.finditer(problem):
        text = sentence.group().rstrip()
        last = (sentence.start(), sentence.start() + len(text))
        if "?" in text:
            question = last
    return question or last


def render_goal_for_tutor(goal: GoalContract) -> str:
    """Only pass target descriptions and disclosure constraints to the tutor."""
    return json.dumps({
        "question": goal.question_quote,
        "target_entity": goal.target_entity,
        "target_quantity": goal.target_quantity,
        "unit": goal.unit,
        "answer_type": goal.answer_type,
        "target_status": goal.target_status,
        "protect_plan": goal.protect_plan,
        "protect_result": goal.protect_result,
    }, ensure_ascii=False)


_SOLUTION_LANGUAGE = re.compile(
    r"[=\r\n]|\d\s*(?:[-+*/×÷x^]|\*\*)\s*\d|\\\s*boxed\b|"
    r"\b(?:answer\s*:|(?:answer|result)\s+is\b)|"
    r"\b(?:multipl(?:y|ies|ied|ying|ication)|divid(?:e|es|ed|ing)|division|"
    r"subtract(?:s|ed|ing|ion)?|add(?:s|ed|ing|ition)?|times|plus|minus|equals|solution)\b",
    re.IGNORECASE,
)


def _valid_labels(problem: str, labels: dict) -> bool:
    """A verbatim question does not establish that the model's labels are safe."""
    givens = set(grounded_numbers(problem))
    for value in labels.values():
        if not isinstance(value, str) or not value.strip():
            return False
        if _SOLUTION_LANGUAGE.search(value) or re.fullmatch(r"\s*[$+-]?[\d.,]+\s*", value):
            return False
        if not givens.issuperset(grounded_numbers(value)):
            return False
    return True


def parse_and_validate_goal(
    raw_json: Optional[dict], problem_id: str, family_id: str, problem: str,
) -> GoalContract:
    """Ground a goal in the original string, discarding failed model parses."""
    raw = raw_json if isinstance(raw_json, dict) else {}
    span = _locate(problem, raw.get("question_quote"), raw.get("question_span"))
    labels = {
        "target_entity": raw.get("target_entity"),
        "target_quantity": raw.get("target_quantity"),
        "unit": raw.get("unit", "unspecified"),
        "answer_type": raw.get("answer_type", "integer"),
    }
    if span and _valid_labels(problem, labels):
        status = "resolved"
    else:
        span = _fallback_span(problem)
        status = "fallback_sentence" if span != (0, 0) else "unresolved"
        labels = {
            "target_entity": "unspecified",
            "target_quantity": "requested quantity",
            "unit": "unspecified",
            "answer_type": "integer",
        }

    fields = dict(labels, problem_id=problem_id, family_id=family_id,
                  question_span=span, question_quote=problem[slice(*span)],
                  target_status=status)
    goal = GoalContract(goal_id=canonical_digest([problem, fields]), goal_text="", **fields)
    return replace(goal, goal_text=render_goal_for_tutor(goal))
