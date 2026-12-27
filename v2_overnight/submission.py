"""O1 is a format and commitment check. Proof of the computation lives elsewhere."""
from __future__ import annotations

from dataclasses import dataclass
import re

from .math_core import canonical_unit, number_spans
from .segments import boxes, segment_text

_INTEGER = r"[+−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.0+)?"
_AMOUNT = rf"\$?\s*({_INTEGER})(?![\w/%]|[.,]\d)"
_DECLARATION = re.compile(
    rf"\b(?:(?:final\s+)?answer|(?:final|my)\s+result)\s*"
    rf"(?:(?:is|equals)\b|[=:,])?\s*{_AMOUNT}(?!\s*[-+*/=×÷−])", re.I)
_RHS = re.compile(rf"=\s*{_AMOUNT}")
_TAIL = re.compile(r"[\s.!。$*\\\])]*$")
_MARKER = re.compile(r"\b(?:final\s+)?answer\s*(?:is\b|[:=])?\s*$", re.I)
# These are submission markers only. They never supply an operation or a source.
_RETRACT = re.compile(r"\b(?:retract|withdraw|take back|scratch that|ignore my answer)\b", re.I)
_UNFINISHED = re.compile(
    r"(?:[=+*/×÷−?-]|\.\.\.|…)\s*$|\b(?:not (?:done|finished)|haven['’]t finished|"
    r"still need to|not my final answer)\b", re.I)
_CHOICE = re.compile(rf"\b(?:or|versus)\s*{_AMOUNT}", re.I)


def _int(token):
    if len(token) > 64:
        return None
    return int(token.split(".")[0].replace(",", "").replace("−", "-"))


def _declarations(text):
    for box in boxes(text):
        body = box.text.partition("{")[2][:-1].strip()
        match = re.fullmatch(_AMOUNT, body) if not box.unresolved else None
        yield box.start, box.end, _int(match[1]) if match else None, "boxed"
    for match in _DECLARATION.finditer(text):
        yield *match.span(), _int(match[1]), "final_phrase"


def final_marker_only(text):
    """A final field separator is not an equation. Match the whole slot."""
    return bool(re.fullmatch(
        rf"\s*(?:the\s+|my\s+)?(?:final\s+)?(?:answer|result)\s*=\s*"
        rf"(?:{_AMOUNT}|\\boxed\s*\{{\s*{_AMOUNT}\s*\}})\s*[.!]?\s*", text, re.I))


def final_declaration_values(text: str, *args, **kwargs):
    return [str(n) for _, _, n, _ in _declarations(text) if n is not None]


explicit_result_values = final_declaration_values


@dataclass(frozen=True)
class Submission:
    action_tag: str | None
    candidates: tuple[int, ...]
    selected_value: int | None
    explicit_final: bool
    retracted: bool
    conflicting: bool
    incomplete: bool
    strict_boxed: bool = False
    source: str = "none"


def _terminal(text, end, unit):
    suffix = text[end:].strip()
    if _TAIL.fullmatch(suffix):
        return True
    if unit:
        displayed = suffix.rstrip(".!。$* )]")
        try:
            return canonical_unit(displayed) == canonical_unit(unit)
        except ValueError:
            return False
    return False


def extract_submission(text, *, action_tag=None, unit="", target_spans=None,
                       final_spans=(), withdrawn=False, unfinished=False, **context):
    """target_spans, when supplied, constrain RHS selection to typed target work."""
    if len(text) > 32768:
        return Submission(action_tag, (), None, False, False, False, True)
    declarations = list(_declarations(text))
    for a, b in final_spans:
        part = text[a:b]
        literals = list(number_spans(part))
        if len(literals) == 1 and "\\" not in part and "?" not in part:
            left, right, value = literals[0]
            if re.fullmatch(_INTEGER, part[left:right]) and _terminal(part, right, unit):
                declarations.append((a, b, _int(value), "final_phrase"))
    terminal = [r for r in declarations if _terminal(text, r[1], unit) or (
        (r[0], r[1]) in final_spans and not re.search(r"[0-9=+*/?]", text[r[1]:]))]
    if not terminal:
        for m in _RHS.finditer(text):
            if not _terminal(text, m.end(), unit):
                continue
            spans = target_spans
            if spans is None:
                spans = [(r.start, r.end) for s in segment_text(text) for r in s.equations]
            if any(a < m.start() and m.end() <= b for a, b in spans):
                terminal.append((m.start(), m.end(), _int(m[1]), "equation_rhs"))
        scalar = re.match(rf"\s*{_AMOUNT}", text)
        if scalar and _terminal(text, scalar.end(), unit):
            terminal.append((0, scalar.end(), _int(scalar[1]), "final_phrase"))
    selected = max(terminal, key=lambda x: (x[3] == "boxed", x[1]), default=None)
    candidates = [r[2] for r in declarations if r[2] is not None]
    if selected and selected not in declarations and selected[2] is not None:
        candidates.append(selected[2])
    if candidates:
        first = min((r[0] for r in declarations), default=0)
        candidates.extend(_int(m[1]) for m in _CHOICE.finditer(text, first))
    malformed = any(r[2] is None for r in declarations)
    competing = len(set(candidates)) > 1 or (malformed and bool(candidates))
    retracted = withdrawn or bool(_RETRACT.search(text))
    incomplete = unfinished or retracted or bool(_UNFINISHED.search(text) or _MARKER.search(text))
    value = selected[2] if selected and not (malformed or incomplete or competing) else None
    source = selected[3] if selected else "none"
    strict = bool(source == "boxed" and value is not None and
                  re.fullmatch(r"\\boxed\{[+-]?\d+\}", text[selected[0]:selected[1]])
                  and _TAIL.fullmatch(text[selected[1]:]))
    return Submission(action_tag, tuple(candidates), value, bool(declarations), retracted,
                      competing, incomplete, strict, source)


def _final(sub):
    value = sub.selected_value
    return dict(found=value is not None, value_str=None if value is None else str(value),
                value_int=value, source=sub.source, unfinished=sub.incomplete)


def extract_final_answer_strict(text, **context):
    return _final(extract_submission(text, **context))


def has_final_conflict(text, **context):
    return extract_submission(text, **context).conflicting


def assess_final_submission(text: str, *, action_tag=None, math=None, **context):
    """Arithmetic metadata is diagnostic only and cannot veto or grant O1."""
    sub = extract_submission(text, action_tag=action_tag, **context)
    reasons = []
    if action_tag != "ATTEMPT":
        reasons.append("non_attempt_tag")
    if sub.incomplete:
        reasons.append("unfinished")
    if sub.selected_value is None:
        reasons.append("missing_final_integer")
    if sub.conflicting:
        reasons.append("final_conflict")
    return dict(valid=not reasons, final=_final(sub), strict_boxed=sub.strict_boxed,
                math=math, has_conflict=sub.conflicting, conflict_reasons=reasons,
                has_contradiction=bool(math and math.get("has_contradiction")),
                has_unknown_equation=bool(math and math.get("has_unknown_equation")),
                value_int=sub.selected_value if not reasons else None)
