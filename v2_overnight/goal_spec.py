"""Compile a private, source-bound fact inventory from the raw problem alone."""
from __future__ import annotations

import json
import re
from contextlib import contextmanager
from dataclasses import replace
from graphlib import CycleError, TopologicalSorter

from .math_core import (
    CONTEXTUAL_CONVENTIONS, PHYSICAL_CONVERSIONS, PHYSICAL_UNITS, UNIT_ABBREVIATION,
    canonical_unit, number_spans, parse_number,
    NUMBER_WORDS as _NUMBER_WORDS, SMALL_NUMBERS as _SMALL, TENS as _TENS,
)
from .schemas import (
    GoalContract, ProblemFact, SchemaDefect, TargetSpec, PHYSICAL_IDS, PROBLEM_INVENTORY_PROMPT,
    build_schema_retry_instruction, canonical_digest, require_keys, short_label,
    validate_problem_inventory, validate_problem_inventory_detailed,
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
_INCH = re.compile(r"(?<![a-z_])(?:inch(?:es)?|(?<=\d)in|in(?=\s*/\s*ft\b))(?![a-z_])", re.I)
_PHYSICAL_PAIRS = {
    "in/ft": (_INCH.pattern, r"feet|foot|ft"),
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
def _inventory_entry(path, errors=None, annotation=None):
    """Attach only program-generated locations to diagnostics sent to the model."""
    try:
        yield
    except (ValueError, TypeError, ArithmeticError) as exc:
        field = getattr(exc, "field", None) or {
            "AMBIGUOUS_QUOTE": "quote", "INVALID_UNIT": "unit",
            "INVALID_CONVENTION": "convention_id", "INVALID_ENUM": "kind",
        }.get(str(exc))
        if not getattr(exc, "inventory_path", None):
            exc.inventory_path = f"{path}.{field}" if field else path
        if errors is None:
            raise
        # A rejected kind already has a diagnostic. Its users cannot be
        # typed yet, but repeating that error would exhaust the retry list.
        if field in ("unit", "per") and isinstance(annotation, dict):
            atom = annotation.get(field)
            if isinstance(atom, str) and any(e.inventory_path == "kinds." + atom for e in errors):
                return
        # Only independent, compiler-owned fields go into the bounded retry.
        if len(errors) < 6 and all(e.inventory_path != exc.inventory_path for e in errors):
            errors.append(exc)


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


def _target_scope(scope, facts, anchored):
    """Close restricted targets over declared inputs, leaving evidence scopes literal."""
    selected = source_scope(scope, facts, strict=anchored)
    scope = short_label(scope)
    if not anchored or scope == "all":
        return scope
    by_id = {q.fact_id: q for q in facts}
    pending = list(selected)
    original_size = len(selected)
    while pending:
        q = by_id[pending.pop()]
        for ref in (*q.scales, q.per_count):
            key = ref.removeprefix("-")
            if key and key not in selected:
                selected.add(key)
                pending.append(key)
    if len(selected) == original_size:
        return scope
    return short_label(",".join(k for k in by_id if k in selected))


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
    """Only repeated, identically typed price declarations share a source."""
    seen, aliases = {}, {}
    for q in goal.facts:
        if q.kind == "EXPLICIT" and q.attribute == "price" and "/" in q.unit:
            key = (q.entity, q.group, q.state, q.unit, q.per, q.per_count, q.value)
            aliases[q.fact_id] = seen.setdefault(key, q.fact_id)
    return aliases


def unit_after(problem, q):
    compact = UNIT_ABBREVIATION.match(problem, q.span[1])
    if compact:
        return canonical_unit(compact[0])
    word = re.match(r"[-\s]+([A-Za-z]{1,32})\b", problem[q.span[1]:])
    return canonical_unit(word[1]) if word and word[1].lower() != "in" else ""


def _source_role(problem, end, unit, value, role=""):
    """A literal fill marker constrains the fraction even if its label omits it."""
    if unit == "1" and 0 < parse_number(value) < 1:
        marker = re.match(r"[-\s]+(\w+)", problem[end:])
        if marker and marker[1].lower() in {"full", "filled"}:
            if role not in {"", "fill"}:
                raise SchemaDefect("INVALID_SCOPE", field="role")
            return "fill"
    if role == "fill":
        raise SchemaDefect("INVALID_SCOPE", field="role")
    return role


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
                       role=_source_role(problem, b, unit, value),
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


# The inventory is the only place where a local sort may be declared.
# Its display form is injective so the unchanged evidence grammar needs no K IDs.
_ROLES = {"", "stock", "add", "remove", "member", "waste", "count", "rate", "fill", "offset", "share", "scale"}
_MONEY = {"USD", "cent", "penny", "nickel", "dime", "quarter"}
_CONSTRAINTS = ("ordered_difference", "equal_share", "aggregate")


def _tag(raw, field):
    try:
        return short_label(raw[field])
    except ValueError as exc:
        raise SchemaDefect("INVALID_PAYLOAD", field=field) from exc


def _kinds(problem, raw, errors=None):
    if not isinstance(raw, dict) or len(raw) > 64 or set(raw) != {f"K{i+1}" for i in range(len(raw))}:
        raise ValueError("INVALID_PAYLOAD")

    # Inflect only a noun head. A plural-looking modifier may be a proper
    # name, and must survive exactly as it does in the evidence unit grammar.
    source, nouns = [], []
    for match in re.finditer(r"[a-z]+|[^\s_-]", problem.lower()):
        word = match[0]
        source.append(word)
        noun = canonical_unit(word) if re.fullmatch("[a-z]{1,32}|[$¢]", word) else word
        # Neither the preposition "in" nor a possessive 's supplies a unit.
        if (noun == "in" and not _INCH.match(problem, match.start()) or
                len(word) == 1 and problem[max(0, match.start()-1):match.start()] in ("'", "’")):
            noun = None
        nouns.append(noun)

    def grounded(parts):
        checks = [(nouns, canonical_unit(w)) if i + 1 == len(parts) or parts[i+1] == "of" else (source, w)
                  for i, w in enumerate(parts)]
        return any(all(tokens[i+j] == w for j, (tokens, w) in enumerate(checks))
                   for i in range(len(source) - len(parts) + 1))

    names = {}
    for key in sorted(raw, key=lambda k: int(k[1:])):
        with _inventory_entry("kinds", errors):
            name = _tag(raw, key)
            if not re.fullmatch(r"[A-Za-z]+(?:[ _-][A-Za-z]+)*", name) or len(name) > 32:
                raise SchemaDefect("INVALID_UNIT", field=key)
            parts = re.split(r"[ _-]", name.lower())
            head = "_".join(parts).partition("_of_")[0]
            display = canonical_unit(head)
            if (not grounded(parts) or display == "1" or display in names.values()
                    or canonical_unit(display) != display):
                raise SchemaDefect("INVALID_UNIT", field=key)
            names[key] = display
    return names


def inventory_unit_hint(problem, raw, key, units):
    """Render licensed alternatives using only compiler-validated kind IDs."""
    if not any("/" in unit for unit in units):
        return f" For facts.{key}.unit use only " + " or ".join(map(json.dumps, units)) + "."
    try:
        kinds = _kinds(problem, raw.get("kinds", {}))
    except ValueError:
        kinds = {}  # An invalid kind table cannot supply a trusted K ID.
    atoms = {v: k for k, v in kinds.items()} | {u: u for u in PHYSICAL_UNITS}
    options = []
    for unit in units:
        x, _, y = unit.partition("/")
        if not y:
            options.append(f'unit="{x}" without per')
        elif x in atoms and y in atoms:
            options.append(f'{unit} as ' + json.dumps(dict(unit=atoms[x], per=atoms[y])))
        else:
            options.append(f"{unit} with K IDs for local kinds")
    return f" For facts.{key} choose " + " or ".join(options) + "."


def _signature(raw, kinds, problem, *, target=False):
    def atom(field):
        name = _tag(raw, field)
        # Resolve a physical alias on either side of a rate. A compound
        # like coffee_cup stays local even when its final word is a unit.
        if name in kinds:
            return kinds[name] if kinds[name] in PHYSICAL_UNITS else name
        unit = canonical_unit(name) if re.fullmatch(r"[a-zA-Z]+|1|[$¢]", name) else ""
        if unit not in PHYSICAL_UNITS or unit == "in" and not _INCH.search(problem):
            raise SchemaDefect("INVALID_UNIT", field=field)
        return unit

    if "owner" not in raw and "entity" not in raw:
        raise SchemaDefect("MISSING_FIELD", field="entity")
    sort = atom("unit")
    per = atom("per") if "per" in raw else ""
    if per in ("1", sort):
        raise SchemaDefect("INVALID_UNIT", field="per")
    values = dict(entity=_tag(raw, "owner" if "owner" in raw else "entity"),
                  attribute=_tag(raw, "attribute"), state=_tag(raw, "state"),
                  unit=kinds.get(sort, sort), sort_id=sort, per=per)
    if per:
        values["unit"] += "/" + kinds.get(per, per)
    if not target:
        role = raw.get("role", "")
        if not isinstance(role, str) or role not in _ROLES:
            raise SchemaDefect("INVALID_ENUM", field="role")
        values["role"] = role
        for key in ("per_count", "group"):
            if key in raw:
                values[key] = _tag(raw, key)
    return values


def _ids(ids, known, n=None, *, signed=False):
    if (not isinstance(ids, list) or not ids or len(ids) > 64 or n and len(ids) != n
            or any(not isinstance(k, str) for k in ids)):
        raise ValueError("INVALID_SCOPE")
    keys = [k.removeprefix("-") for k in ids] if signed else ids
    if ids[0] != keys[0] or not set(keys) <= known.keys() or len(set(keys)) != len(ids):
        raise ValueError("INVALID_SCOPE")
    return tuple(ids)


_ORDINALS = dict(zip("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(),
                     map(str, range(1, 13))))


def _member_id(fact, noun, sentences):
    """Resolve ordinal aliases once, scoped to this member's own source sentence."""
    text = next(text for text, (a, b) in sentences.values() if a <= fact.span[0] < b)
    words = re.findall(r"[a-z]+|[0-9]+", text.lower())
    parts = re.findall(r"[a-z]+|[0-9]+", fact.entity.lower())
    head = noun.split("_")
    # A generic member entity may carry its printed ordinal in state.
    if parts == head and fact.state.lower() in _ORDINALS and fact.state.lower() in words:
        return _ORDINALS[fact.state.lower()]
    if parts[:len(head)] == head:
        del parts[:len(head)]
    elif parts[-len(head):] == head:
        del parts[-len(head):]
    if len(parts) != 1:
        return ""
    label = parts[0]
    index = _ORDINALS.get(label, label)
    if index.isdigit():
        index = index.lstrip("0")
        return index if any(_ORDINALS.get(w, w) == index for w in words) else ""
    return label if label in words and any(words[i:i+len(head)] == head for i in range(len(words))) else ""


def _whole_count(q):
    return (q.kind == "EXPLICIT" and not q.is_article and not q.per and q.sort_id != "1"
            and q.value.isdigit() and int(q.value) > 0)


def _check_price(problem, anchor, prior, refs, price, kinds):
    """Distinguish a printed group price from a price explicitly quoted per item."""
    a, b = price.span
    gap = problem[anchor["span"][1]:a].rstrip("$ ").lower().split()
    if not gap or gap[-1] != "for" or not anchor["value"].isdigit() or int(anchor["value"]) < 2:
        return
    item = price.unit.partition("/")[2]
    count_unit = refs[prior].unit if prior in refs else ""
    noun = "_".join(gap[:-1])
    bases = {count_unit, item}
    if prior not in refs:
        # Dropping both the count and the price denominator cannot erase
        # the printed bundle when its noun is a grounded inventory kind.
        bases.update(kinds.values())
    if noun and (len(noun) > 32 or not re.fullmatch(r"[a-z]+(?:[-_][a-z]+)*", noun)
                 or canonical_unit(noun) not in bases):
        return
    # Only the adjacent qualifier can displace the bundle requirement.
    suffix = re.match(r"\s*(?:(?:cents?|dollars?|USD|¢)\s*)?"
                      r"(?:apiece\b|each\b(?=\s*(?:$|[.,;:!?)]|and\b|or\b))"
                      r"|(?:(?:per|each)\s+|/\s*)([a-z]{1,32})\b)", problem[b:], re.I)
    if suffix:
        basis = canonical_unit(suffix[1]) if suffix[1] else item
        if not item or item != count_unit or basis not in (item, "item"):
            raise SchemaDefect("INVALID_UNIT", field="per")
    if price.per_count != ("" if suffix else prior):
        raise SchemaDefect("INVALID_UNIT", field="per_count")


def _bound_inventory(problem, anchors, facts, raw, sentences, fields, kinds, errors):
    """Check assertions against immutable anchors. Never infer a missing rate or multiply a value."""
    refs = {q.fact_id: q for q in facts}
    previous = dict(zip(list(anchors)[1:], anchors))
    # Check links against declared active IDs, independently of whether
    # their units compiled. A bad unit must not create dangling-ID errors.
    active = {k: tag for k, tag in raw["facts"].items()
              if k in anchors and isinstance(tag, dict) and tag.get("use", True) is True}
    bindings = {}
    for key, tag in active.items():
        if "scales" in tag:
            with _inventory_entry(f"facts.{key}.scales", errors):
                basis = tag["scales"]
                if isinstance(basis, str):
                    basis = [basis] if re.fullmatch(r"F[0-9]+", basis) else [
                        k for k, row in active.items() if row.get("group") == basis]
                bindings[key] = _ids(basis, active, signed=True)
    for i, q in enumerate(facts):
        with _inventory_entry("facts." + q.fact_id, errors):
            a, b = q.span
            suffix = "cent" if problem[b:].lstrip().startswith("¢") else unit_after(problem, q)
            printed = "USD" if problem[:a].rstrip().endswith("$") else suffix
            if (q.kind == "EXPLICIT" and not q.is_article and printed in PHYSICAL_UNITS
                    and q.sort_id != printed):
                hint = f'Use printed unit "{printed}".'
                if q.role in {"scale", "fill"} or "scales" in raw["facts"][q.fact_id]:
                    hint += " Remove scales and the scale/fill role. Recheck scope and comparison IDs."
                raise SchemaDefect("INVALID_UNIT", field="unit", hint=hint)
            prior = previous.get(q.fact_id)
            if prior and printed in _MONEY and (prior in refs or prior not in active):
                _check_price(problem, anchors[prior], prior, refs, q, kinds)
            if q.per_count:
                count = refs.get(q.per_count)
                if not count and q.per_count in active:
                    continue  # Its own annotation already failed.
                if not count or not _whole_count(count) or q.per != count.sort_id or int(count.value) < 2:
                    raise SchemaDefect("INVALID_UNIT", field="per_count")
                basis = "pair" if count.value == "2" else "bundle"
                q = replace(q, unit=q.unit.split("/")[0] + "/" + basis)

            if q.role == "rate" and not q.per:
                raise SchemaDefect("INVALID_UNIT", field="per")
            with _inventory_entry(f"facts.{q.fact_id}.scales"):
                scales = bindings.get(q.fact_id, ())
                factor = q.unit == "1" and (q.kind == "LINGUISTIC" or q.quote.endswith("%") or "/" in q.value)
                if (scales and (q.unit != "1" or q.role == "offset")
                        or not scales and (factor or q.role in {"fill", "scale"})):
                    raise ValueError("INVALID_SCOPE")
            facts[i] = replace(q, scales=scales)

    # Forward bindings such as "half of 20" are valid, cyclic definitions are not.
    with _inventory_entry("facts", errors):
        try:
            edges = {key: [k.removeprefix("-") for k in ids] for key, ids in bindings.items()}
            TopologicalSorter(edges).prepare()
        except CycleError as exc:
            raise SchemaDefect("INVALID_SCOPE", path=f"facts.{exc.args[1][0]}.scales") from exc

    target = raw["target"] if isinstance(raw["target"], dict) else {}
    for field in _CONSTRAINTS:
        if field not in target:
            continue
        with _inventory_entry("target." + field, errors):
            ids = target[field]
            if field == "equal_share":
                ids = _ids(ids, active | sentences, 3)
                if ids[0] not in active or ids[1] not in active or ids[2] not in sentences:
                    raise ValueError("INVALID_SCOPE")
                if not fields or active.keys() != refs.keys():
                    continue  # Wait for valid signatures before checking the balance.
                count, rest = refs[ids[0]], refs[ids[1]]
                text, (a, b) = sentences[ids[2]]
                # The cited equality must affirm this measurement on this remainder.
                words = re.findall(r"[a-z]+", text.lower())
                measure = {fields["attribute"].lower(), "amount"}
                if (count.sort_id != rest.sort_id or not all(_whole_count(q) for q in (count, rest))
                        or count.unit in PHYSICAL_UNITS and any(unit_after(problem, q) != q.unit for q in (count, rest))
                        or not a <= rest.span[0] < b or {"not", "different", "unequal"} & set(words)
                        or not any(x in {"same", "equal"} and y in measure for x, y in zip(words, words[1:]))):
                    raise ValueError("INVALID_SCOPE")
                # The count IDs alone cannot witness a balance. Require the
                # partition's sources in scope before asking for evidence.
                _, permitted = scope_bounds(target["scope"], facts, strict=True)
                roles = {"stock", "member", "waste"}
                measures = [f for f in facts if f.attribute == fields["attribute"]
                            and f.unit == fields["unit"].partition("/")[0]
                            and (f.fact_id in permitted or f.role in roles)]
                if (not set(ids[:2]) <= permitted or sum(f.role == "stock" for f in measures) != 1
                        or int(count.value) > int(rest.value) and not any(f.role == "member" for f in measures)
                        or any(f.fact_id not in permitted or f.role not in roles for f in measures)):
                    raise ValueError("INVALID_SCOPE")
                fields[field] = ids
                for i, fact in enumerate(facts):
                    if fact.role == "member":
                        facts[i] = replace(fact, member_id=_member_id(fact, count.unit, sentences))
            else:
                fields[field] = _ids(ids, active, 2 if field == "ordered_difference" else None)


def _omit_empty_options(tag, optional):
    """Only declared optional slots can be absent. Keep false, zero and unknown keys for validation."""
    if not isinstance(tag, dict):
        return tag
    return {k: v for k, v in tag.items() if not (
        k in optional and (v is None or v == "" or v == [] and k in ("scales", *_CONSTRAINTS)))}


def _licensed_unit(problem, anchor, semantic, kinds):
    allowed = anchor.get("allowed_units")
    if not allowed or semantic["unit"] in allowed:
        return True
    if kinds is None or "item/pair" not in allowed or kinds.get(semantic["per"]) != "pair":
        return False
    # A pair licenses a count of local items. A physical numerator needs
    # its own explicit referent, never just a price elsewhere in the text.
    if semantic["sort_id"] in kinds:
        return True
    named = re.match(r"\s+of\s+([a-z]{2,32})\b", problem[anchor["span"][1]:], re.I)
    return bool(named and named[1].lower() != "in" and semantic["sort_id"] != "1"
                and canonical_unit(named[1]) == semantic["sort_id"])


def _annotated_inventory(raw, problem, kinds, errors):
    typed = kinds is not None
    tags = ("attribute", "state", "unit") if typed else ("entity", "attribute", "state", "unit")
    fact_options = ("use", "per", "per_count", "group", "role", "scales") if typed else ("use",)
    target_options = ("target_sentence_idx", "per", *_CONSTRAINTS) if typed else ("target_sentence_idx",)

    def allowed(tag, options):
        # Keep the legacy owner alias exclusive with the canonical entity key.
        if not typed or not isinstance(tag, dict):
            return options
        return (*options, "entity" if "entity" in tag else "owner")

    if typed:
        raw = _omit_empty_options(raw, ("target_sentence_idx",))
        raw["target"] = _omit_empty_options(raw["target"], target_options)
        raw["facts"] = {k: _omit_empty_options(v, fact_options) for k, v in raw["facts"].items()}
    target, facts = raw["target"], raw["facts"]
    sentences, default = _sentences(problem)
    fields, selected = {}, set()
    with _inventory_entry("target", errors, target):
        require_keys(target, (*tags, "scope"), allowed(target, target_options))
        if "target_sentence_idx" in raw and "target_sentence_idx" in target:
            raise SchemaDefect("EXTRA_FIELDS", unexpected=["target_sentence_idx"])
        index = raw.get("target_sentence_idx", target.get("target_sentence_idx", default))
        key = f"Q{index}" if type(index) is int else index
        if not isinstance(key, str) or key not in sentences:
            path = "target_sentence_idx" if "target_sentence_idx" in raw else "target.target_sentence_idx"
            raise SchemaDefect("INVALID_PAYLOAD", path=path)
        quote, span = sentences[key]
        semantics = _signature(target, kinds, problem, target=True) if typed else _semantics(target, quote)
        if typed and not semantics["per"]:
            # Same shorthand as the ledger, licensed by the selected question.
            unit = period_rate(semantics["unit"], semantics["state"], quote)
            semantics.update(unit=unit, per=unit.partition("/")[2])
        fields = dict(quote=quote, span=span, **semantics)
    anchors, rates = _fact_anchors(problem), tuple(_rates(problem))
    scope = target.get("scope") if isinstance(target, dict) else None
    with _inventory_entry("target.scope", errors):
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("INVALID_SCOPE")
        members = [s.strip() for s in scope.split(",")]
        selected = set(members)
        if typed and scope != "all":
            known = (anchors.keys() & facts.keys()) | {q.fact_id for q in rates}
            if len(selected) != len(members) or not selected <= known:
                raise ValueError("INVALID_SCOPE")
    with _inventory_entry("facts", errors):
        require_keys(facts, (), anchors)
    compiled = []
    for key, anchor in anchors.items():
        with _inventory_entry(f"facts.{key}", errors, facts.get(key)):
            if key not in facts:
                if anchor["optional"]:
                    continue
                raise ValueError("MISSING_FIELD")
            tag = facts[key]
            options = allowed(tag, fact_options)
            require_keys(tag, (), (*tags, *options))
            if type(tag.get("use", True)) is not bool:
                raise ValueError("INVALID_PAYLOAD")
            if not tag.get("use", True):
                # The key whitelist still applies. Inactive descriptions never
                # enter the reference table or license any dependency.
                if key in selected or not typed and scope == "all" and not anchor["optional"]:
                    raise SchemaDefect("INVALID_SCOPE", field="use")
                continue
            require_keys(tag, tags, options)
            if typed:
                semantic = _signature(tag, kinds, problem)
            else:
                local = next((text for text, (a, b) in sentences.values() if a <= anchor["span"][0] < b), "")
                semantic = _semantics(tag, local if anchor["kind"] == "EXPLICIT" else None)
            if not _licensed_unit(problem, anchor, semantic, kinds):
                raise ValueError("INVALID_UNIT")
            semantic["role"] = _source_role(problem, anchor["span"][1], semantic["unit"],
                                            anchor["value"], semantic.get("role", ""))
            compiled.append(ProblemFact(key, anchor["quote"], anchor["span"], anchor["value"],
                                        kind=anchor["kind"], **semantic,
                                        is_article=anchor["kind"] == "EXPLICIT" and anchor["optional"]))
    if typed:
        _bound_inventory(problem, anchors, compiled, raw, sentences, fields, kinds, errors)
    if errors:
        errors[0].other_defects = errors[1:]
        raise errors[0]
    if not compiled:
        raise ValueError("MISSING_FIELD")
    compiled.extend(rates)
    return compiled, fields


def compile_inventory(raw, problem, problem_id, family_id, *, anchored=None):
    if anchored is None:
        anchored = not (isinstance(raw, dict) and isinstance(raw.get("target"), dict)
                        and "quote" in raw["target"])
    typed = anchored and isinstance(raw, dict) and {"facts", "target", "kinds"} <= raw.keys()
    errors = [] if typed else None
    with _inventory_entry("$", errors):
        require_keys(raw, ("facts", "target"), ("target_sentence_idx", "kinds") if anchored else ())
    facts, target = raw["facts"], raw["target"]
    if not isinstance(problem, str) or len(problem) > 32768:
        raise ValueError("INVALID_INVENTORY")
    if not isinstance(facts, dict) or len(facts) > 64:
        raise SchemaDefect("INVALID_PAYLOAD", path="facts")
    if not facts:
        raise ValueError("MISSING_FIELD")
    names = {} if typed else None
    with _inventory_entry("kinds", errors):
        names = _kinds(problem, raw["kinds"], errors) if "kinds" in raw else None
    # The ledger reverses this display map. Physical aliases must never
    # shadow closed dimensions or their exact conversion factors.
    kinds = tuple((k, v) for k, v in (names or {}).items() if v not in PHYSICAL_UNITS)
    compiled, fields = _annotated_inventory(raw, problem, names, errors) if anchored else _legacy_inventory(raw, problem)
    with _inventory_entry("target.scope"):
        t = TargetSpec(**fields, scope=_target_scope(target["scope"], compiled, anchored))
    digest = canonical_digest((problem_id, family_id, problem, [f.to_dict() for f in compiled], t.to_dict(), kinds))
    goal = GoalContract(digest, problem_id, family_id, t.entity, t.attribute, "integer", t.unit,
                        t.span, t.quote, "", facts=tuple(compiled), target=t, kinds=kinds)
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
