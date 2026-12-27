"""Source coordinates are Python Unicode offsets. No semantic segmentation."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

from .math_core import PHYSICAL_UNITS, canonical_unit, expression_spans, quantity_dimensions, source_tokens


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
_WORD = r"([A-Za-z][A-Za-z_]{0,31})\b"
_UNIT_SUFFIX = re.compile(rf"[ \t]*{_WORD}(?:(?:\s*/\s*|\s+per\s+){_WORD})?", re.I)
_COMMON_UNITS = (PHYSICAL_UNITS - {"1"}) | {"page", "pair"}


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
        regions = tuple(Region(start + a, start + b, part[a:b]) for a, b in expression_spans(part))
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


def locate_expr_quote(text, quote, start=0):
    """Whitespace between tokens may vary. Never fuse digits or split a name."""
    if not isinstance(quote, str) or not quote.strip() or len(quote) > 2048:
        raise ValueError("INVALID_QUOTE")
    haystack = source_tokens(text)
    needle = [s for s, _, _ in source_tokens(quote)]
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
