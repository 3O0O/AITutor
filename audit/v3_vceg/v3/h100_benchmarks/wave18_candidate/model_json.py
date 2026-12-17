"""Decode one model answer, never search for a parseable fragment of a reply."""
import json
import math
import re


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON field")
        obj[key] = value
    return obj


def _finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite JSON number")
    return number


_DECODER = json.JSONDecoder(object_pairs_hook=_unique, parse_constant=_finite, parse_float=_finite)
_LEAD = re.compile(
    r"(?:(?:here(?: is|'s) (?:the |a )?(?:requested )?(?:json(?: (?:object|response|output))?|answer))"
    r"|json(?: (?:object|response|output))?|answer|response|output)\s*:\s*", re.I)
_FENCE = re.compile(r"```(?:json)?[ \t]*\r?\n\s*", re.I)
# Only an identifiable prose footer is disposable. In particular, scalar JSON
# values, broken continuations, another container or another fence are not.
_PROSE = re.compile(r"(?:\*{0,2}(?:explanation|notes?|reasoning|rationale|details?|description)"
                    r"\*{0,2}\s*:\*{0,2}|(?:here,|this |the |in this |these |i |each ))", re.I)
_TRAILING_SCALAR = re.compile(r'\s*(?:true|false|null|nan|[+-]?infinity|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?'
                    r'|"(?:[^"\\]|\\.)*")\s*$', re.I | re.M)


def loads(text):
    """Permit one complete object/array, optional JSON fence and bounded prose.

    The decoder consumes strings (including braces and escaped quotes) exactly.
    No backslash repair, JSONC, eval, substring extraction or longest-match rule.
    Callers still enforce their own schema and all semantic checks.
    """
    if not isinstance(text, str):
        raise TypeError("expected JSON text")
    wire = text.strip().removeprefix("\ufeff").lstrip()
    lead = _LEAD.match(wire)
    if lead:
        wire = wire[lead.end():]
    fence = _FENCE.match(wire)
    start = fence.end() if fence else 0
    obj, end = _DECODER.raw_decode(wire, start)
    if not isinstance(obj, (dict, list)):
        raise ValueError("expected a JSON container")
    # json.loads accepts lone surrogate escapes. They cannot be committed
    # losslessly by the UTF-8 evidence and receipt serializers.
    json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
    tail = wire[end:]
    if fence:
        close = re.match(r"[ \t]*\r?\n[ \t]*```", tail)
        if not close:
            raise ValueError("incomplete or ambiguous JSON fence")
        tail = tail[close.end():]
    if tail.strip():
        prose = tail.lstrip()
        if (not tail[0].isspace() or not _PROSE.match(prose)
                or re.search(r'[{}\[\]]|```', prose) or _TRAILING_SCALAR.search(prose)
                or re.search(r'(?m)^\s*["\x27].*["\x27]\s*:', prose)
                or re.search(r'(?i)\b(?:true|false|null|correction|instead|actually|revised answer)\b', prose)):
            raise ValueError("ambiguous JSON footer")
    return obj
