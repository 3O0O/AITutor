"""Compile a private, source-bound fact inventory from the raw problem alone."""
from __future__ import annotations

import json
import re
from contextlib import contextmanager
from dataclasses import replace

from .math_core import (
    CONTEXTUAL_CONVENTIONS, PHYSICAL_CONVERSIONS, UNIT_ABBREVIATION, canonical_unit, number_spans, parse_number,
)
from .schemas import (
    GoalContract, ProblemFact, TargetSpec, PHYSICAL_IDS, PROBLEM_INVENTORY_PROMPT, build_schema_retry_instruction,
    canonical_digest, require_keys, short_label, validate_problem_inventory, validate_problem_inventory_detailed,
)


def inventory_output_contract(facts):
    """Only program-owned IDs and licensed units may guide annotation or repair."""
    return dict(fact_keys=list(facts), last_fact_id=next(reversed(facts), None),
                allowed_units={k: v["allowed_units"] for k, v in facts.items() if "allowed_units" in v})


def build_goal_prompt(problem: str, answer_type: str = "integer") -> str:
    # C/P rates are registered by the compiler. They are never annotation slots.
    source = problem_anchors(problem)
    data = {key: source[key] for key in ("facts", "sentences", "question_quote")}
    data["output_contract"] = inventory_output_contract(data["facts"])
    anchors = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return PROBLEM_INVENTORY_PROMPT + "\nAnchors\n" + anchors + "\nProblem\n" + problem


def build_goal_retry_instruction() -> str:
    return build_schema_retry_instruction("problem_inventory", ["JSON_CORRUPT"])


def public_goal(goal: GoalContract) -> dict:
    return goal.public_goal()


def render_goal_for_tutor(goal: GoalContract) -> str:
    return json.dumps(public_goal(goal), ensure_ascii=False)


# Literal licensing rules only. A trigger licenses a typed quantity and never
# supplies an operation, a dependency, a target binding or an answer.
_SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
          "fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_WORD = re.compile(
    r"(?<![\w-])(?:(" + "|".join(_TENS) + r")(?:(?:-|\s+)(" + "|".join(_SMALL[1:10]) +
    r"))?|(" + "|".join(_SMALL) + r"))\b",
    re.I,
)
_PREFIX = re.compile(r"\b(?:negative|minus|(?:hundred|thousand|million|billion)(?: and)?)\s+$", re.I)
_SUFFIX = re.compile(r"-quarters?\b|[-\s]+(?:hundred|thousand|million|billion|half|thirds?|fourths?|quarters?\s+of)\b", re.I)
_FRACTION_RATIO = re.compile(r"\s+(?:of(?!\s+(?:a|an|one|1)\b)|as\s+(?:much|many)|more|less|fewer)\b", re.I)
# Anchor the return itself: "to 5 and back" must keep 5 as a separate source.
_ROUND_TRIP = r"round[- ]trips?|and\s+back"
_ARTICLE = re.compile(r"^\s*(a|an)\s+[A-Za-z]", re.I)
# A larger numeral is never evidence for an additional article-derived one.
_NUMBER_WORDS = frozenset(_SMALL + _TENS + "hundred thousand million billion trillion dozen half quarter twice double".split())
_LEXICAL = (
    (r"twice|double(?!-)", "2", ("1",)),
    (_ROUND_TRIP, "2", ("1", "journey/round_trip")),
    (r"half", "1/2", ("1",)),
    (r"one[- ]third", "1/3", ("1",)),
    (r"one[- ]fourth", "1/4", ("1",)),
    (r"three\s+times", "3", ("1",)),
    (r"every\s+(?:third|3rd)", "3", ("1", "day/letter")),
    (r"pairs?", "2", ("item/pair",)),
)
_PHYSICAL_PAIRS = {
    "in/ft": (r"inch(?:es)?|in(?=\s*/\s*ft\b)", r"feet|foot|ft"),
    "min/hr": (r"minutes?|mins?", r"hours?|hrs?|(?<=\d)h\b"),
    "hr/day": (r"hours?|hrs?|(?<=\d)h\b", r"days?"),
    "day/wk": (r"days?", r"weeks?|wks?"),
    "cent/USD": (r"cents?|¢", r"dollars?|USD|\$"),
}
_COINS = {
    "cent/penny": r"penn(?:y|ies)", "cent/nickel": r"nickels?", "cent/dime": r"dimes?",
    "cent/quarter": r"(?<!-)quarters?(?![-\s]+(?:of|past|to|hour|mile|year|pound|cup|gallon)\b)",
}
_CONTEXT = {
    **{unit: "|".join(pair) for unit, pair in _PHYSICAL_PAIRS.items()},
    **_COINS,
    "day/month": r"month(?:s|ly)?",
    "wk/month": r"month(?:s|ly)?",
    "bracelet/pair": r"pairs?|(?:two|2) for",
    "journey/round_trip": _ROUND_TRIP,
}


def _locate(problem, raw):
    quote, index = raw["quote"], raw.get("occurrence", 1)
    if (not isinstance(quote, str) or not quote.strip() or len(quote) > 2048
            or type(index) is not int or not 1 <= index <= 256):
        raise ValueError("INVALID_QUOTE")
    # Never use reported offsets, even to choose among repeated quotes.
    start = -1
    for _ in range(index):
        start = problem.find(quote, start + 1)
        if start < 0:
            raise ValueError("INVALID_QUOTE")
    if "occurrence" not in raw and problem.find(quote, start + 1) >= 0:
        raise ValueError("AMBIGUOUS_QUOTE")
    return start, start + len(quote)


@contextmanager
def _inventory_entry(path):
    """Attach only program-generated locations to diagnostics sent to the model."""
    try:
        yield
    except (ValueError, TypeError, ArithmeticError) as exc:
        field = {"AMBIGUOUS_QUOTE": ".quote", "INVALID_UNIT": ".unit",
                 "INVALID_CONVENTION": ".convention_id", "INVALID_ENUM": ".kind"}.get(str(exc), "")
        exc.inventory_path = path + field
        raise


_PERIODS = {"hourly": "hr", "daily": "day", "weekly": "wk", "monthly": "month", "yearly": "yr"}
_PERIOD = re.compile(r"(?:\b(?:an?|every|each|per)\s+|/\s*)(hour|hr|day|week|wk|month|year|yr)\b", re.I)


def named_period(text, unit):
    return any(canonical_unit(m[1]) == unit for m in _PERIOD.finditer(text))


def period_rate(unit, state, text=None):
    """Expand a single numerator only for a named, evidenced time basis."""
    period = _PERIODS.get(state.lower())
    if not period or unit in ("1", period) or "/" in unit or "*" in unit:
        return unit
    if text is not None and not named_period(text, period):
        return unit
    return f"{unit}/{period}"


def _semantics(raw, text=None):
    try:
        unit = canonical_unit(short_label(raw["unit"]))
    except ValueError as exc:
        raise ValueError("INVALID_UNIT") from exc
    tags = {k: short_label(raw[k]) for k in ("entity", "attribute", "state")}
    return dict(unit=period_rate(unit, tags["state"], text) if text else unit, **tags)


def _typed(problem, raw):
    span = _locate(problem, raw)
    return dict(quote=raw["quote"], span=span, **_semantics(raw, raw["quote"]))


def scope_bounds(scope, facts, *, strict=False):
    """Return required and permitted source IDs. Only the compiler can mark articles."""
    if not isinstance(scope, str) or not scope.strip():
        raise ValueError("INVALID_SCOPE")
    sources = {q.fact_id for q in facts if q.kind != "CONVENTION"}
    if scope == "all" or not strict and "," not in scope and not re.search(r"\b(?:[FC]\d+|P_\w+)\b", scope):
        return sources - {q.fact_id for q in facts if q.is_article}, sources
    members = [s.strip() for s in scope.split(",")]
    selected = set(members)
    if (len(selected) != len(members) or not selected <= {q.fact_id for q in facts}
            or not selected & sources):
        raise ValueError("INVALID_SCOPE")
    # A restricted list explicitly asks for each listed source, even a single item.
    required = selected & sources
    return required, required


def source_scope(scope, facts, *, strict=False):
    return scope_bounds(scope, facts, strict=strict)[0]


def same_target_scope(goal, scope, used):
    """Compare only strict wire scopes. Legacy owner names are never aliases for all."""
    if scope == goal.target.scope:
        return True
    try:
        required, allowed = scope_bounds(scope, goal.facts, strict=True)
        needed, permitted = scope_bounds(goal.target.scope, goal.facts, strict=True)
    except ValueError:
        return False
    # An optional article omitted from a restricted list must not be used through an alias.
    return required == needed and (allowed ^ permitted).isdisjoint(used)


def _physical_facts(problem, facts):
    """Only typed pairs and monetary denominations can supply conversion factors."""
    def mention(pattern):
        return re.search(r"(?<![A-Za-z_])(?:" + pattern + r")(?![A-Za-z_])", problem, re.I)

    coins = {u: m for u, pattern in _COINS.items() if (m := mention(pattern))}
    if len(coins) < 2 and not mention(r"coins?|money|cents?|¢|dollars?|USD|\$"):
        coins.clear()
    supplied = {(f.unit, f.value) for f in facts}
    for unit, factor in PHYSICAL_CONVERSIONS.items():
        if (unit, str(factor)) in supplied:
            continue
        if unit in _COINS:
            first = second = coins.get(unit)
        else:
            first, second = map(mention, _PHYSICAL_PAIRS[unit])
            if unit == "cent/USD" and not first:
                first = next(iter(coins.values()), None)  # Cents bridge dollars to a named coin.
        if first and second:
            yield ProblemFact(PHYSICAL_IDS[unit], first[0], first.span(), str(factor), unit,
                              "physical", "conversion", "exact", "CONVENTION", convention_id=unit)


def word_number_spans(text):
    """Complete unsigned cardinal words through ninety-nine with exact source spans."""
    for m in _WORD.finditer(text):
        if _PREFIX.search(text[max(0, m.start()-32):m.start()]) or _SUFFIX.match(text, m.end()):
            continue
        tens, ones, small = m.groups()
        value = _SMALL.index(small.lower()) if small else (
            10 * (2 + _TENS.index(tens.lower())) + (_SMALL.index(ones.lower()) if ones else 0))
        yield m.start(), m.end(), str(value)


def _numbers(problem):
    yield from number_spans(problem)
    yield from word_number_spans(problem)


def _rates(problem):
    """Rates are immutable references. A convention costs an assumption only upon use."""
    i = 0
    for unit, factor in CONTEXTUAL_CONVENTIONS.items():
        if unit == "bracelet/pair" and not re.search(r"\bbracelets?\b", problem, re.I):
            continue
        match = re.search(r"\b(?:" + _CONTEXT[unit] + r")\b", problem, re.I)
        if match:
            i += 1
            yield ProblemFact(f"C{i}", match[0], match.span(), str(factor), unit,
                              "context", "conversion", "assumed", "CONVENTION",
                              convention_id=unit, assumption_ancestry=(unit,))
    yield from _physical_facts(problem, ())
    percent = next(((a, b) for a, b, _ in number_spans(problem) if problem[a:b].endswith("%")), None)
    if percent:
        yield ProblemFact("P_PERCENT_BASE", problem[slice(*percent)], percent, "1", "1",
                          "percent", "baseline", "whole", "CONVENTION", convention_id="100%")


def proportional_fraction(problem, start, end, value):
    return ("/" in problem[start:end] and 0 < parse_number(value) < 1
            and not problem[:start].rstrip().endswith("$") and _FRACTION_RATIO.match(problem, end))


def _fact_anchors(problem):
    # Prefer complete licensed phrases over components such as "three" in
    # "three times". Optional articles come last so they cannot renumber quantities.
    numbers = list(_numbers(problem))
    interior = {i for a, b, _ in numbers for i in range(a+1, b)}
    lexical = [(m.start(), m.end(), value, units) for pattern, value, units in _LEXICAL
               for m in re.finditer(r"\b(?:" + pattern + r")\b", problem, re.I) if m.start() not in interior]
    used = {i for a, b, *_ in lexical for i in range(a, b)}
    explicit = [(a, b, v, ()) for a, b, v in numbers if a not in used]
    articles = [(m.start(), m.end(), "1", ()) for m in
                re.finditer(r"\b(?:a|an)\s+([a-z]+(?:-[a-z]+)*)\b", problem, re.I)
                if _NUMBER_WORDS.isdisjoint(m[1].lower().split("-")) and m.start(1) not in used]
    bracelets = bool(re.search(r"\bbracelets?\b", problem, re.I))
    anchors, seen = {}, set()
    for i, (a, b, value, units) in enumerate(sorted(explicit + lexical) + articles, 1):
        entry = dict(span=[a, b], quote=problem[a:b], value=value,
                     kind="LINGUISTIC" if units else "EXPLICIT", optional=i > len(explicit) + len(lexical))
        if units:
            entry["allowed_units"] = list(units)
            phrase = entry["quote"].lower()
            entry["optional"] = (phrase in seen or "journey/round_trip" in units
                                 or "item/pair" in units and bracelets)
            seen.add(phrase)
        elif entry["quote"].endswith("%") or proportional_fraction(problem, a, b, value):
            entry["allowed_units"] = ["1"]
        anchors[f"F{i}"] = entry
    return anchors


def _sentences(problem):
    if not isinstance(problem, str) or not problem.strip() or len(problem) > 32768:
        raise ValueError("INVALID_INVENTORY")
    sentences, start = {}, 0
    for match in re.finditer(r"""[.?!]["']?(?=\s|$)|$""", problem):
        end = match.end()
        if (end < len(problem) and match[0] == "." and
                problem[max(start, end - 6):end].lower().split()[-1] in {"mr.", "mrs.", "ms.", "dr."}):
            continue
        text = problem[start:end].strip()
        if text:
            offset = problem.index(text, start, end)
            sentences[f"Q{len(sentences)}"] = (text, (offset, offset + len(text)))
        start = end
    default = next((k for k in reversed(sentences) if "?" in sentences[k][0]), next(reversed(sentences)))
    return sentences, default


def problem_anchors(problem):
    """Return a JSON projection. Compilation recomputes every span from the source."""
    if problem == "":  # The runner hashes the blank prompt template.
        return dict(facts={}, conventions={}, physical={}, sentences={}, question_quote="")
    sentences, default = _sentences(problem)
    rates = list(_rates(problem))

    def references(prefix):
        return {r.fact_id: dict(quote=r.quote, span=list(r.span), value=r.value, unit=r.unit)
                for r in rates if r.fact_id.startswith(prefix)}

    facts = _fact_anchors(problem)
    for fact in facts.values():
        start, end = fact["span"]
        fact["context"] = f"{problem[max(0, start - 20):start]}[{problem[start:end]}]{problem[end:end + 20]}"
    return dict(facts=facts, conventions=references("C"), physical=references("P"),
                sentences={k: text for k, (text, _) in sentences.items()}, question_quote=sentences[default][0])


def price_aliases(goal, problem):
    """Repeated mentions of a printed unit price share one dependency, never mere equal amounts."""
    seen, aliases = {}, {}
    for q in goal.facts:
        if not (q.kind == "EXPLICIT" and q.attribute == "price" and q.unit.startswith("USD/")):
            continue
        a, b = q.span
        item = re.search(r"\b([A-Za-z]+)\s+for\s+\$\s*$", problem[:a], re.I)
        if (item and canonical_unit(item[1]) == q.unit.split("/")[1]
                and re.match(r"\s+each\b", problem[b:], re.I)):
            key = (q.entity, q.unit, q.value, q.state)
            aliases[q.fact_id] = seen.setdefault(key, q.fact_id)
    return aliases


def unit_after(problem, q):
    compact = UNIT_ABBREVIATION.match(problem, q.span[1])
    if compact:
        return canonical_unit(compact[0])
    word = re.match(r"\s+([A-Za-z]+)\b", problem[q.span[1]:])
    return canonical_unit(word[1]) if word else ""


def single_rate_basis(scalar, unit, problem):
    """A scoped comparison can name one denominator unit explicitly."""
    numerator, _, basis = unit.partition("/")
    phrase = re.split(r"[.;,?!]", problem[scalar.span[0]:scalar.span[1]+96], maxsplit=1)[0]
    if basis and any(canonical_unit(word) == basis for word in
                     re.findall(r"\b(?:one|a|an|1)\s+([A-Za-z]+)\b", phrase, re.I)):
        return numerator
    return ""


def _fact(key, raw, problem, numbers):
    require_keys(raw, ("quote", "entity", "attribute", "state", "unit", "kind"),
                 ("occurrence", "span", "value", "convention_id"))
    fields = _typed(problem, raw)
    start, end = fields["span"]
    unit, kind = fields["unit"], raw["kind"]
    supplied = str(parse_number(raw["value"])) if "value" in raw else None
    assumptions = ()
    is_article = False
    if kind != "CONVENTION" and "convention_id" in raw:
        raise ValueError("INVALID_CONVENTION")

    def anchors(pattern):
        trigger = re.compile(r"(?<!\w)(?:" + pattern + r")(?!\w)", re.I)
        return [m.span() for m in trigger.finditer(problem, start) if m.end() <= end]

    if kind == "EXPLICIT":
        if supplied is None:
            raise ValueError("MISSING_FIELD")
        hits = [(a, b, v) for a, b, v in numbers if start <= a and b <= end and v == supplied]
        quote = raw["quote"]
        article = _ARTICLE.match(quote) if supplied == "1" and not hits else None
        if (article and not any(c.isnumeric() for c in quote)
                and _NUMBER_WORDS.isdisjoint(re.findall(r"[a-z]+", quote.lower()))):
            a, b = article.span(1)
            if not (start + a and problem[start + a - 1].isalnum()):
                hits = [(start + a, start + b, "1")]
                is_article = True
    elif kind == "LINGUISTIC":
        hits = [(a, b, value) for phrase, value, units in _LEXICAL if unit in units
                for a, b in anchors(phrase)]
    elif kind == "CONVENTION":
        if "convention_id" not in raw:
            raise ValueError("MISSING_FIELD")
        if (unit not in _CONTEXT or unit != raw["convention_id"]
                or unit in _COINS and not any(q.unit == unit for q in _physical_facts(problem, ()))
                or unit == "bracelet/pair" and not re.search(r"\bbracelets?\b", problem, re.I)):
            raise ValueError("INVALID_CONVENTION")
        if unit in CONTEXTUAL_CONVENTIONS:
            assumptions = (unit,)
            constant = CONTEXTUAL_CONVENTIONS[unit]
        else:
            constant = PHYSICAL_CONVERSIONS[unit]
        sites = anchors(_CONTEXT[unit])
        if unit == "cent/USD":
            sites.extend(m.span() for m in re.finditer(r"[$¢]", problem) if start <= m.start() < end)
        hits = [(a, b, str(constant)) for a, b in sites[:1]]
    else:
        raise ValueError("INVALID_ENUM")
    if len(hits) != 1 or supplied is not None and supplied != hits[0][2]:
        raise ValueError("UNGROUNDED_VALUE")
    a, b, value = hits[0]
    fact = ProblemFact(**fields, fact_id=key, value=value, kind=kind,
                       occurrence=raw.get("occurrence"), convention_id=raw.get("convention_id"),
                       assumption_ancestry=assumptions, is_article=is_article)
    return fact, (a, b)


def _legacy_inventory(raw, problem):
    """Compatibility reader for existing fully quoted fixtures."""
    facts, target = raw["facts"], raw["target"]
    with _inventory_entry("target"):
        require_keys(target, ("quote", "entity", "attribute", "state", "unit", "scope"),
                     ("occurrence", "span", "question_span"))
        fields = _typed(problem, target)
    numbers = list(_numbers(problem))
    seen, compiled = {}, []
    for i in range(1, len(facts) + 1):
        key = f"F{i}"
        if key not in facts:
            raise ValueError("INVALID_FACT_ID")
        with _inventory_entry(f"facts.{key}"):
            fact, anchor = _fact(key, facts[key], problem, numbers)
        # Distinct physical or contextual conversions can share a calendar word.
        licenses = seen.setdefault(anchor, set())
        if licenses and (not fact.convention_id or None in licenses or fact.convention_id in licenses):
            raise ValueError("DUPLICATE_FACT")
        licenses.add(fact.convention_id)
        compiled.append(fact)
    compiled.extend(_physical_facts(problem, compiled))
    return compiled, fields


def _rate_facts(problem, compiled):
    """Supply omitted denominators from the printed basis and a matching inventory unit."""
    counts = [q for q in compiled if q.kind == "EXPLICIT" and q.attribute == "count" and not q.is_article]
    bundles = [q for q in compiled if q.fact_id.startswith("C") and q.quote.lower().endswith(" for")]

    def with_basis(q, basis, numerator="USD"):
        unit = f"{numerator}/{basis}"
        with _inventory_entry(f"facts.{q.fact_id}"):
            if q.unit not in (numerator, unit):
                raise ValueError("INVALID_UNIT")
        return replace(q, unit=unit)

    bases = {f.unit.partition("/")[0] for f in compiled if f.kind == "EXPLICIT" and not f.is_article}

    def rate_fact(q):
        if q.kind != "EXPLICIT" or q.is_article:
            return q
        a, b = q.span
        measured = q.unit.partition("/")[0]
        # The text must actually name both units. A dimension needed only to
        # make a later product work is never sufficient evidence.
        if measured not in {"1", "USD"} and unit_after(problem, q) == measured:
            rate = re.match(r"\s*\w+\s+(?:per|for each)\s+([A-Za-z]+)\b", problem[b:], re.I)
            each = re.search(r"\beach\s+([A-Za-z]+)\s+(?:weighs|takes|uses|requires)\s+$",
                             problem[max(0, a-64):a], re.I)
            if bool(rate) != bool(each):
                item = canonical_unit((rate or each)[1])
                if item in bases - {"1", measured}:
                    return with_basis(q, item, measured)
        if q.attribute != "price":
            return q
        item = re.search(r"\b([a-z]{1,32})\s+(?:for|at)\s+\$\s*$", problem[:a], re.I)
        if item and re.match(r"\s+each\b(?=\s*(?:[.,;!?]|and\b|$))", problem[b:], re.I):
            basis = canonical_unit(item[1])
            if (basis not in {"1", "USD", "cent"} and q.entity.lower() in (basis, item[1].lower())
                    and any(c.unit == basis for c in counts)):
                return with_basis(q, basis)
        for rate in bundles:
            if problem[rate.span[1]:a].strip() != "$" or not re.match(r"\s*(?:[.,;!?]|$)", problem[b:]):
                continue
            basis, _, bundle = rate.unit.partition("/")
            if any(c.span[0] == rate.span[0] and c.value == rate.value and c.unit == basis
                   and c.entity.lower() == q.entity.lower() == basis for c in counts):
                return with_basis(q, bundle)
        return q

    return [rate_fact(q) for q in compiled]


def _annotated_inventory(raw, problem):
    tags = ("entity", "attribute", "state", "unit")
    target, facts = raw["target"], raw["facts"]
    sentences, default = _sentences(problem)
    with _inventory_entry("target"):
        require_keys(target, (*tags, "scope"), ("target_sentence_idx",))
        if "target_sentence_idx" in raw and "target_sentence_idx" in target:
            raise ValueError("EXTRA_FIELDS")
        index = raw.get("target_sentence_idx", target.get("target_sentence_idx", default))
        key = f"Q{index}" if type(index) is int else index
        if not isinstance(key, str) or key not in sentences:
            raise ValueError("INVALID_PAYLOAD")
        quote, span = sentences[key]
        fields = dict(quote=quote, span=span, **_semantics(target, quote))
    with _inventory_entry("target.scope"):
        scope = target["scope"]
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("INVALID_SCOPE")
        selected = set(s.strip() for s in scope.split(","))
    anchors = _fact_anchors(problem)
    with _inventory_entry("facts"):
        if facts.keys() - anchors.keys():
            raise ValueError("EXTRA_FIELDS")
    compiled = []
    for key, anchor in anchors.items():
        with _inventory_entry(f"facts.{key}"):
            if key not in facts:
                if anchor["optional"]:
                    continue
                raise ValueError("MISSING_FIELD")
            tag = facts[key]
            require_keys(tag, (), (*tags, "use"))
            if type(tag.get("use", True)) is not bool:
                raise ValueError("INVALID_PAYLOAD")
            if not tag.get("use", True):
                if not anchor["optional"] and (scope == "all" or key in selected):
                    raise ValueError("INVALID_SCOPE")
                continue
            require_keys(tag, tags, ("use",))
            # A shared rate may govern several numbers in the same sentence.
            # An unrelated period elsewhere in the problem cannot supply it.
            local = next((text for text, (a, b) in sentences.values() if a <= anchor["span"][0] < b), "")
            semantic = _semantics(tag, local if anchor["kind"] == "EXPLICIT" else None)
            if "allowed_units" in anchor and semantic["unit"] not in anchor["allowed_units"]:
                raise ValueError("INVALID_UNIT")
            compiled.append(ProblemFact(key, anchor["quote"], anchor["span"], anchor["value"],
                                        kind=anchor["kind"], **semantic,
                                        is_article=anchor["kind"] == "EXPLICIT" and anchor["optional"]))
    if not compiled:
        raise ValueError("MISSING_FIELD")
    compiled.extend(_rates(problem))
    return _rate_facts(problem, compiled), fields


def compile_inventory(raw, problem, problem_id, family_id, *, anchored=None):
    if anchored is None:
        anchored = not (isinstance(raw, dict) and isinstance(raw.get("target"), dict)
                        and "quote" in raw["target"])
    require_keys(raw, ("facts", "target"), ("target_sentence_idx",) if anchored else ())
    facts, target = raw["facts"], raw["target"]
    if not isinstance(problem, str) or len(problem) > 32768 or not isinstance(facts, dict) or len(facts) > 64:
        raise ValueError("INVALID_INVENTORY")
    if not facts:
        raise ValueError("MISSING_FIELD")
    compiled, fields = (_annotated_inventory if anchored else _legacy_inventory)(raw, problem)
    with _inventory_entry("target.scope"):
        source_scope(target["scope"], compiled, strict=anchored)
        t = TargetSpec(**fields, scope=short_label(target["scope"]))
    digest = canonical_digest((problem_id, family_id, problem, [f.to_dict() for f in compiled], t.to_dict()))
    goal = GoalContract(digest, problem_id, family_id, t.entity, t.attribute, "integer", t.unit,
                        t.span, t.quote, "", facts=tuple(compiled), target=t)
    return dict(goal=replace(goal, goal_text=render_goal_for_tutor(goal)), inventory=raw)


def parse_and_validate_goal(raw_json, problem_id: str, family_id: str, problem: str) -> GoalContract:
    """Expose errors as an unresolved goal to compatibility callers. Never infer a fallback."""
    ok, goal, _ = validate_problem_inventory(raw_json, problem, problem_id=problem_id, family_id=family_id)
    if ok:
        return goal
    empty = GoalContract(canonical_digest((problem_id, family_id, problem)), problem_id, family_id,
                         "unspecified", "requested quantity", "integer", "unspecified", (0, 0), "",
                         "", target_status="unresolved")
    return replace(empty, goal_text=render_goal_for_tutor(empty))
