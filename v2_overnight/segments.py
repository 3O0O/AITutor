"""Source coordinates are Python Unicode offsets. No semantic segmentation."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

from .math_core import UNIT_ABBREVIATION, _VARIABLE, canonical_unit, coefficient_symbol, quantity_dimensions


class Region(NamedTuple):
    start: int
    end: int
    text: str
    unresolved: bool = False


@dataclass(frozen=True)
class Segment:
    idx: int
    start: int
    end: int
    text: str
    equations: tuple[Region, ...]
    finals: tuple[Region, ...]


MAX_REGIONS_PER_WINDOW = 8
_BOX = re.compile(r"\\boxed\b\s*")
_BOUNDARY = re.compile(r"[;!?。！？\n]+|\.(?!\d)")
_OP = r"+*/×÷−=≈≠≤≥<>^-"
_TRANSLATE = str.maketrans("×÷−", "*/-")
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+"
_TOKEN_NUMBER = re.compile(_NUMBER)
_TOKEN = re.compile(rf"{_NUMBER}|[a-zA-Z_]\w*|\\[a-zA-Z]+|\S")
_REL = frozenset("=≈≠≤≥<>")
_BINARY = frozenset("+-*/×÷−")
_EXTRA = frozenset((r"\times", r"\cdot", r"\div", r"\frac"))
_WORD = r"([A-Za-z][A-Za-z_]{0,31})\b"
_UNIT_SUFFIX = re.compile(rf"[ \t]*{_WORD}(?:(?:\s*/\s*|\s+per\s+){_WORD})?", re.I)
_COMMON_UNITS = frozenset("USD cent hr min day wk month yr in ft lb oz kg meter gram liter second page pair".split())


def displayed_unit(text, end, units=(), *, after_variable=False):
    """Read the adjacent display independently of where a quoted RHS ends."""
    suffix = _UNIT_SUFFIX.match(text, end) if end and (after_variable or text[end - 1].isdigit()) else None
    if not suffix:
        return ""
    unit = canonical_unit(suffix[1])
    if suffix[1].lower() == "in" and text[suffix.end():].lstrip()[:1].isalpha():
        return ""  # preposition before a phrase, not inches
    known = {name for u in units for name, _ in quantity_dimensions(u)}
    if (unit in known or unit in _COMMON_UNITS or suffix[2] or
            len(suffix[1]) >= 4 and suffix[1].lower().endswith("s")):
        return canonical_unit("/".join(filter(None, suffix.groups())))
    return ""


def boxes(text: str):
    """Report broken boxes too. A malformed box cannot be ignored."""
    cursor = 0
    for match in _BOX.finditer(text):
        if match.start() < cursor:
            continue
        end = match.end()
        if not text.startswith("{", end):
            yield Region(match.start(), end, text[match.start():end], True)
            continue
        depth = 1
        end += 1
        while depth and end < len(text):
            depth += (text[end] == "{") - (text[end] == "}")
            end += 1
        cursor = end
        yield Region(match.start(), end, text[match.start():end], bool(depth))


def _ends(text):
    depth = cursor = 0
    for match in _BOUNDARY.finditer(text):
        for c in text[cursor:match.start()]:
            if c in "{([":
                depth += 1
            elif c in "})]":
                depth = max(depth - 1, 0)
        cursor = match.end()
        if depth:
            continue
        if "\n" in match[0]:
            left = text[:match.start()].rstrip()[-1:]
            right = text[cursor:].lstrip()[:1]
            if (left and left in _OP) or (right and right in _OP):
                continue
        yield cursor
    yield len(text)


def _anchors(part, offset):
    """Maximal numeric runs. Relations are mandatory even in unfamiliar syntax.

    Requiring a single containing step for a whole run protects prefixes, signs,
    suffixes and intervening links. Unsupported relations remain visible.
    """
    tokens = list(_TOKEN.finditer(part))
    symbols = [m[0] for m in tokens] + [""] * 4
    # Mark delimiters before classifying either neighbor. A prose label
    # touching '-' or '(' must not turn into a unit or algebra variable.
    for i, m in enumerate(tokens):
        op, rhs, after = symbols[i:i+3]
        if op not in ("-", "(") or not rhs.isalpha():
            continue
        if _VARIABLE.fullmatch(rhs) and not after.isalpha():
            continue
        if op == "(" or tokens[i+1].start() == m.end():
            symbols[i] = " "
    run = []

    def emit():
        if not run:
            return
        chars = [m[0] for m in run]
        if (len(run) == 3 and chars[1] == "/" and chars[0].isdigit() and chars[2].isdigit()
                and run[-1].end() - run[0].start() == sum(map(len, chars)) <= 64
                and 0 < int(chars[0]) < int(chars[2])):
            return  # an isolated proper fraction literal
        relation = any(c in _REL for c in chars)
        operation = any(c in _EXTRA or c in _OP for c in chars[1:])
        implicit = any((b == "(" and (a[-1].isdigit() or a == ")")) or
                       (_TOKEN_NUMBER.fullmatch(a) and coefficient_symbol(b, run[i].end() == run[i+1].start()))
                       for i, (a, b) in enumerate(zip(chars, chars[1:])))
        if not relation and not implicit and not any(c in _EXTRA for c in chars):
            # A standalone rate literal like "4 weeks/month", "12 inches/foot",
            # or "$20/hour" only uses "/" before a unit word with a single number.
            ops = [i for i, c in enumerate(chars) if i > 0 and c in _OP]
            num_count = sum(bool(c and (c[0].isdigit() or (c.startswith(".") and len(c) > 1))) for c in chars)
            if (ops and num_count == 1
                    and all(chars[i] == "/" and i + 1 < len(chars) and chars[i + 1].isalpha()
                            and not _VARIABLE.fullmatch(chars[i + 1]) for i in ops)):
                return
        if relation or implicit or operation or chars[0] in _EXTRA:
            a, b = run[0].start(), run[-1].end()
            yield Region(offset + a, offset + b, part[a:b])

    descriptor_end = -1
    for i, m in enumerate(tokens):
        prev, s, nxt = symbols[i-1], symbols[i], symbols[i+1]
        if s in ("=", ")") and not run:  # no mathematical left operand
            continue
        variable = _VARIABLE.fullmatch(s) and (
            (prev and prev in _OP + "(") or (nxt and nxt in _OP + ")")
            or (_TOKEN_NUMBER.fullmatch(prev) and (tokens[i-1].end() == m.start() or coefficient_symbol(s, False))))
        # A word used as an operand, e.g. "width + 5 = 20", is distinct
        # from a prose caption immediately before "=".
        named = s.isalpha() and (
            (nxt in _BINARY and symbols[i+3] in _REL and _TOKEN_NUMBER.fullmatch(symbols[i+2])
             and (m.end() == tokens[i+1].start() or tokens[i+1].end() < tokens[i+2].start()))
            or (prev in _BINARY and nxt in _REL and run))
        # Keep unit-bearing operands connected across operators. Without
        # this, an equality could be cropped at e.g. "2 USD + 3 USD = 3".
        # Retain "packs of tuna" before an operator. Also retain nested
        # counts so "3 packs of 4 cookies * ..." cannot restart at 4.
        if (_TOKEN_NUMBER.fullmatch(prev) and s.isalpha() and nxt.lower() == "of"
                and (symbols[i+3] in _BINARY or symbols[i+3] in _REL or _TOKEN_NUMBER.fullmatch(symbols[i+2]))):
            descriptor_end = i+2
        bridge = nxt == "per" and symbols[i+3] and symbols[i+3] in _OP
        each = s.lower() == "each" and any(t[0] in _BINARY for t in run)
        # Keep trailing abbreviations on both sides, including in 2h = 120min.
        suffix = UNIT_ABBREVIATION.fullmatch(s) and not (s.lower() == "in" and nxt.isalpha())
        unit = (run and re.fullmatch(r"[A-Za-z_]\w*", s)
                and not (s.lower() == "each" and nxt == "=" and len(run) <= 2)
                and ((prev[-1].isdigit() and (suffix or bridge or nxt and nxt in _OP or nxt.lower() == "each"))
                     or prev in ("/", "*", "per") and len(run) >= 2
                     or s == "per" and nxt.isalpha() or each))
        if (i <= descriptor_end or unit or s in _OP + "$%()" or s in _EXTRA or variable or named or s[0].isdigit()
                or s.startswith(".") and len(s) > 1):
            run.append(m)
        else:
            yield from emit()
            run.clear()
    yield from emit()


@lru_cache(maxsize=256)
def segment_text(text: str) -> tuple[Segment, ...]:
    if len(text) > 32768:
        return (Segment(0, 0, len(text), text, (Region(0, len(text), text, True),), ()),)
    cuts = []
    for end in _ends(text):
        if text[cuts[-1] if cuts else 0:end].strip():
            cuts.append(end)
    if not cuts and text:
        cuts.append(len(text))
    if cuts:
        cuts[-1] = len(text)
    result = []
    start = 0
    for end in cuts:
        part = text[start:end]
        finals = tuple(Region(start + a, start + b, x, bad) for a, b, x, bad in boxes(part))
        regions = tuple(_anchors(part, start))
        # A comma-separated list can be arbitrarily dense. Assign global slot
        # IDs once, cutting only between complete arithmetic regions.
        for i in range(0, len(regions) or 1, MAX_REGIONS_PER_WINDOW):
            stop = i + MAX_REGIONS_PER_WINDOW
            cut = regions[stop].start if stop < len(regions) else end
            group = tuple(b for b in finals if start <= b.start < cut)
            result.append(Segment(len(result), start, cut, text[start:cut], regions[i:stop], group))
            start = cut
    return tuple(result)


def numbered_slots(text: str) -> dict[str, str]:
    """Lossless wire view of the source. IDs are message-global."""
    return {str(slot.idx): slot.text for slot in segment_text(text)}


def equation_anchors(text: str) -> dict[str, dict]:
    """Number occurrences in source order, including repeats and false claims."""
    regions = ((s.idx, r.text) for s in segment_text(text) for r in s.equations)
    return {f"E{i}": {"slot": idx, "expr": expr} for i, (idx, expr) in enumerate(regions)}


def _tokens(text):
    return [(m[0].translate(_TRANSLATE), m.start(), m.end()) for m in _TOKEN.finditer(text)]


def locate_expr_quote(text, quote, start=0):
    """Whitespace between tokens may vary. Never fuse digits or split a name."""
    if not isinstance(quote, str) or not quote.strip() or len(quote) > 2048:
        raise ValueError("INVALID_QUOTE")
    haystack = _tokens(text)
    needle = [s for s, _, _ in _tokens(quote)]
    for i, (first, left, _) in enumerate(haystack):
        if left < start or first != needle[0]:
            continue
        group = haystack[i:i + len(needle)]
        if [s for s, _, _ in group] == needle:
            return left, group[-1][2]
    raise ValueError("INVALID_QUOTE")


def validate_step_quotes(slot: Segment, steps: list) -> list[tuple[int, int]]:
    """Bind in source order. Verbal triggers cannot cover symbolic arithmetic."""
    if len(slot.text) > 32768 or len(steps) > 64:
        raise ValueError("TOO_LONG")
    # Python's exact E occurrences already have immutable offsets. Searching
    # again could bind "1 / 3" to a preceding prose fraction "1/3".
    if len(steps) == len(slot.equations) and all(
            not r.unresolved and len(r.text) <= 2048 and step.get("expr_quote") == r.text
            for step, r in zip(steps, slot.equations)):
        return [(r.start, r.end) for r in slot.equations]
    spans, expressions = [], []
    cursor = 0
    for step in steps:
        if "expr_quote" in step:
            a, b = locate_expr_quote(slot.text, step["expr_quote"], cursor)
            expressions.append((slot.start + a, slot.start + b))
        else:
            trigger = step.get("trigger_quote")
            if not isinstance(trigger, str) or not trigger.strip():
                raise ValueError("INVALID_QUOTE")
            a = slot.text.find(trigger, cursor)
            b = a + len(trigger)
            if a < 0 or (a and slot.text[a-1].isdigit() and trigger[0].isdigit()) or (
                    b < len(slot.text) and slot.text[b].isdigit() and trigger[-1].isdigit()):
                raise ValueError("INVALID_QUOTE")
        spans.append((slot.start + a, slot.start + b))
        cursor = b
    # A single oversized quote containing two independent assertions is
    # not a witness for either assertion. A chain is one connected run.
    remaining = list(slot.equations)
    for a, b in expressions:
        covered = [r for r in remaining if a <= r.start and r.end <= b]
        if len(covered) > 1:
            raise ValueError("MULTIPLE_EXPRESSIONS")
        if covered:
            remaining.remove(covered[0])
    if remaining:
        raise ValueError("UNCOVERED_MATH")
    return spans
