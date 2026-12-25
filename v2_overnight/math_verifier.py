from __future__ import annotations

"""Bounded, exact checks of stated arithmetic, independent of problem answers.

Only validated literals and single-letter symbols enter SymPy. Symbols are
permitted for structural signatures only. Arithmetic requires exact constants.
"""

import re
from dataclasses import dataclass
from math import isqrt
from typing import Optional

from sympy import Add, Function, Mul, Pow, Rational, Symbol


_INTEGER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
_NUMBER = rf"(?:{_INTEGER}(?:\.[0-9]+)?|\.[0-9]+)"
_SIGN = r"[+−-]"
_PREFIX = rf"(?:{_SIGN}\s*(?:\\?\$\s*)?|\\?\$\s*(?:{_SIGN}\s*)?)"
_AMOUNT = rf"{_PREFIX}?{_NUMBER}"
_SURFACE = re.compile(rf"(?P<prefix>{_PREFIX})?(?P<number>{_NUMBER})")

# Parse a bounded cardinal as one quantity, preserving "two and three" as
# two givens while joining "one hundred and three" into one.
_SMALL = ("zero one two three four five six seven eight nine ten eleven twelve "
          "thirteen fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_CARDINALS = dict(zip(_SMALL, range(20)))
_CARDINALS.update(zip(_TENS, range(20, 100, 10)))
_ONES = "(?:" + "|".join(_SMALL[1:10]) + ")"
_PAIR = rf"(?:(?:{'|'.join(_TENS)})(?:[ -]+{_ONES})?|{'|'.join(_SMALL)})"
_TRIPLE = rf"(?:{_ONES}[ -]+hundred(?:[ -]+(?:and[ -]+)?{_PAIR})?|{_PAIR})"
_WORDS = rf"\b(?:negative[ -]+)?{_TRIPLE}(?:[ -]+thousand(?:[ -]+(?:and[ -]+)?{_TRIPLE})?)?\b"
_WORD_NUMBER = re.compile(_WORDS, re.I | re.ASCII)
_QUANTITY = re.compile(rf"(?P<words>{_WORDS})|{_SURFACE.pattern}", re.I | re.ASCII)


def _cardinal(words):
    value = thousands = 0
    for word in re.split("[ -]+", words.lower()):
        if word == "hundred":
            value *= 100
        elif word == "thousand":
            thousands, value = value * 1000, 0
        elif word in _CARDINALS:
            value += _CARDINALS[word]
    return (-1 if words.lower().startswith("negative") else 1) * (thousands + value)


def _scalar_value(literal):
    if _WORD_NUMBER.fullmatch(literal):
        return str(_cardinal(literal))
    return str(_Parser(literal).parse().n)


def grounded_numbers(text: str) -> list[str]:
    """Rational strings of written quantities, in order, without computing work."""
    numbers = []
    for m in _QUANTITY.finditer(text):
        literal = m[0]
        if not m["words"]:
            if len(literal) > 64:
                continue
            before = text[max(0, m.start() - 64):m.start()]
            if re.search(r"[\w.]$|\d,$", before) and not m["prefix"]:
                continue
            if re.match(r"[.,]\d", text[m.end():m.end() + 2]):
                continue
            # A binary subtraction sign belongs to the operation, not the
            # operand. Do preserve unary signs, including currency notation.
            if before.rstrip().endswith(tuple("0123456789)")) and m["prefix"]:
                literal = m["number"]
        try:
            numbers.append(_scalar_value(literal))
        except (ValueError, ArithmeticError):
            continue
    return numbers


def is_valid_scalar_integer(answer_str: str) -> tuple[bool, Optional[int]]:
    if not isinstance(answer_str, str):
        return False, None
    literal = answer_str.strip().replace("−", "-")
    if len(literal) > 64 or not re.fullmatch(rf"[+-]?{_INTEGER}", literal):
        return False, None
    return True, int(literal.replace(",", ""))


def check_explicit_answer_surface(text: str, target_int: int) -> bool:
    """Offline only. Match a complete signed numeric token, not part of one."""
    if type(target_int) is not int:
        return False
    for match in _SURFACE.finditer(text):
        token = match["number"]
        if "." in token or len(token) > 64:
            continue
        start, end = match.span()
        if re.search(r"[\w.+−$-]$|\d,$", text[max(0, start - 2):start]):
            continue
        if re.match(r"\w|[.,]\d", text[end:end + 2]) and not _ATTACHED_UNIT.match(text, end):
            continue
        negative = re.search(r"[−-]", match["prefix"] or "")
        if int(token.replace(",", "")) * (-1 if negative else 1) == target_int:
            return True
    return False


@dataclass(frozen=True)
class _Unit:
    name: str
    powers: tuple[tuple[str, int], ...]
    scale: Rational
    factors: tuple[_Unit, ...] = ()
    terms: tuple[tuple[str, int], ...] = ()


# Dimension, exact scale in that dimension's base unit, accepted spellings.
# Keep customary and metric units in distinct systems. Calendar months
# have no fixed duration in seconds, even though a year has twelve months.
_UNITS = {
    "dollars": ("money", 100, r"(?:us\s+)?dollars?|usd|bucks?"),
    "cents": ("money", 1, r"cents?|¢"),
    "percent": ("", 1, r"percent(?:age)?|\\?%"),
    "seconds": ("time", 1, r"seconds?|secs?|(?-i:s)"),
    "minutes": ("time", 60, r"minutes?|mins?"),
    "hours": ("time", 3600, r"hours?|hrs?|(?-i:h)"),
    "days": ("time", 86400, r"days?"),
    "weeks": ("time", 604800, r"weeks?|wks?"),
    "months": ("calendar", 1, r"months?|mos?"),
    "years": ("calendar", 12, r"years?|yrs?"),
    "sq_ft": ("length²", 1, r"(?:square|sq\.?)\s*(?:feet|foot|ft)|ft(?:²|\^2|2)"),
    "feet": ("length", 1, r"feet|foot|ft"),
    "inches": ("length", Rational(1, 12), r"inches|inch"),
    "yards": ("length", 3, r"yards?|yds?"),
    "miles": ("length", 5280, r"miles?|mi"),
    "meters": ("metric_length", 1, r"met(?:er|re)s?|(?-i:m)"),
    "km": ("metric_length", 1000, r"kilomet(?:er|re)s?|kms?"),
    "cm": ("metric_length", Rational(1, 100), r"centimet(?:er|re)s?|cms?"),
    "pounds": ("customary_mass", 16, r"pounds?|lbs?"),
    "ounces": ("customary_mass", 1, r"ounces?|oz"),
    "kg": ("mass", 1000, r"kilograms?|kgs?"),
    "grams": ("mass", 1, r"grams?|(?-i:g)"),
    "liters": ("volume", 1000, r"lit(?:er|re)s?|l"),
    "ml": ("volume", 1, r"millilit(?:er|re)s?|ml"),
    # US customary cooking measures, in teaspoons. A plain oz denotes mass.
    "tsp": ("customary_volume", 1, r"teaspoons?|tsps?"),
    "tbsp": ("customary_volume", 3, r"tablespoons?|tbsps?"),
    "fluid_ounces": ("customary_volume", 6, r"fluid ounces?|fl\s*oz"),
    "cups": ("customary_volume", 48, r"cups?"),
    "pints": ("customary_volume", 96, r"pints?|pts?"),
    "quarts": ("customary_volume", 192, r"quarts?|qts?"),
    "gallons": ("customary_volume", 768, r"(?:gallons?|gals?)(?:\s+of\s+"
                rf"(?!(?:{'|'.join(_CARDINALS)}|hundred|thousand|million|billion|half|negative)\b)"
                r"[a-z]{3,24})?"),
    "pairs": ("pairs", 1, r"pairs?(?:\s+of\s+shoes)?"),
    "people": ("people", 1, r"people|persons?"),
    "calories": ("calories", 1, r"calories?|kcal"),
}
_UNDEFINED_CONVERSIONS = (
    {"length", "metric_length"}, {"customary_mass", "mass"},
    {"customary_volume", "volume"}, {"calendar", "time"},
)
_COUNT_UNITS = {"pairs", "people"}
for _noun in ("apple orange banana page book item cookie pie card figure toy bag night "
              "box pencil marble student ticket car ball egg flower coin unit "
              "pizza dress shirt farm tree bike wheel skate bottle season episode piece").split():
    _plural = _noun + ("es" if _noun.endswith(("x", "ss")) else "s")
    _COUNT_UNITS.add(_plural)
    _UNITS[_plural] = (_plural, 1, rf"{_noun}|{_plural}")
_UNIT = r"(?:mph|" + "|".join(v[2] for v in _UNITS.values()) + r")(?![a-z_])"
_RATE_PREFIX = r"(?:per\s+|for\s+each\s+|/\s*|an?\s+(?=hours?|days?|weeks?|months?|years?))"
_RATE = rf"{_RATE_PREFIX}{_UNIT}"
_ATTACHED_UNIT = re.compile(rf"{_UNIT}(?!\w)", re.I | re.ASCII)
_SUBTYPE = r"(?:red|green|blue|yellow|pink|white|black|orange|purple|small|large)"


@dataclass(frozen=True)
class QuantityFact:
    """One written or grounded quantity, before any answer comparison."""

    value: str
    unit: str = ""
    subtype: str = ""
    start: int = 0
    end: int = 0


@dataclass(frozen=True)
class QuantityEnvironment:
    facts: tuple[QuantityFact, ...] = ()
    aliases: tuple[tuple[str, str], ...] = ()

    def pattern(self, pattern):
        if not self.aliases:
            return pattern
        names = "|".join(re.escape(word) for word, _ in self.aliases)
        # Contextual nouns must be separate words, never attached symbols.
        unit = rf"(?:{_UNIT}|(?<=[\s/])(?:{names})(?!\w))"
        return re.compile(pattern.pattern.replace(_UNIT, unit), pattern.flags)


def _unit(word, environment=None):
    if not word:
        return None
    if word.lower() == "mph":
        return _combine(_unit("miles"), _unit("hour"), -1)
    for name, (dimension, scale, pattern) in _UNITS.items():
        if re.fullmatch(pattern, word, re.I | re.ASCII):
            powers = (("length", 2),) if dimension == "length²" else ((dimension, 1),)
            return _Unit(name, powers if dimension else (), Rational(scale))
    if environment:
        noun = dict(environment.aliases).get(word.casefold())
        if noun:
            return _Unit(noun, ((noun, 1),), Rational(1))
    raise ValueError("unsupported unit")


def _combine(a, b, exponent):
    """Multiply units (or divide for exponent -1), cancelling like dimensions."""
    if not b:
        return a
    if not a and exponent == 1:
        return b
    powers = dict(a.powers if a else ())
    for dim, power in b.powers:
        powers[dim] = powers.get(dim, 0) + exponent * power
    key = tuple(sorted((d, p) for d, p in powers.items() if p))
    scale = (a.scale if a else 1) * b.scale ** exponent
    # Keep signed *display* terms too. A month and a year have the same
    # dimension, but bottles/month times months/year leaves bottles/year.
    terms = dict(a.terms or ((a.name, 1),)) if a else {}
    for name, power in b.terms or ((b.name, 1),):
        terms[name] = terms.get(name, 0) + exponent * power
    terms = tuple(sorted((k, v) for k, v in terms.items() if v))
    numerator = "*".join(k for k, v in terms for _ in range(v))
    denominator = "".join("/" + k for k, v in terms for _ in range(-v))
    name = (numerator or "units") + denominator
    factors = (a.factors or (a,)) if a else ()
    return _Unit(name, key, scale, factors + (b.factors or (b,)), terms)


@dataclass(frozen=True)
class _Value:
    n: Rational
    unit: Optional[_Unit] = None
    # Only display precision and the narrow decimal-times-integer case can
    # justify uncertainty about a small difference. Neither proves equality.
    half_place: Optional[Rational] = None
    product_error: Optional[Rational] = None
    conflict: bool = False
    subtype: str = ""
    fraction: tuple[int, int] = ()


_TOKEN = re.compile(
    rf"(?P<money>\\?\$\s*)?(?P<number>{_NUMBER})"
    rf"(?:/(?P<den>{_INTEGER})(?=\s+(?:{_SUBTYPE}\s+)?{_UNIT}))?"
    rf"(?:\s*(?:(?P<subtype>{_SUBTYPE}|total)\s+)?(?P<unit>{_UNIT}))?"
    rf"(?:\s*{_RATE_PREFIX}(?P<per>{_UNIT}))?"
    r"|(?P<op>\*\*|[()+*/^×÷−-]|(?<![a-z])x(?![a-z])|"
    r"\\(?:times|cdot|div)(?![a-z])|"
    r"\b(?:plus|minus|times|divided by|of|sqrt)\b)", re.I | re.ASCII,
)
_OPS = {"−": "-", "×": "*", "÷": "/", "x": "*", "times": "*",
        r"\times": "*", r"\cdot": "*", r"\div": "/",
        "plus": "+", "minus": "-", "divided by": "/", "of": "*", "**": "^"}
_PRECEDENCE = {"+": 10, "-": 10, "*": 20, "/": 20, "^": 30}
_NODES = {"+": Add, "*": Mul, "^": Pow, "-": Function("Subtract"),
          "/": Function("Divide"), "sqrt": Function("Root"),
          "neg": Function("Negative"), "%": Function("Percent")}


def _signature(node, labels=None):
    """Keep operations unevaluated. Normalize only associative, commutative nodes."""
    if not node.args:
        return str(node) + (next(labels) if labels is not None else "")
    args = node.args
    if node.func in (Add, Mul):
        def flatten(child):
            if child.func == node.func:
                for arg in child.args:
                    yield from flatten(arg)
            else:
                yield _signature(child, labels)
        children = sorted(flatten(node))
    else:
        children = [_signature(child, labels) for child in args]
    return node.func.__name__ + "(" + ",".join(children) + ")"


def _operands(node):
    if not node.args:
        yield str(node)
    for child in node.args:
        yield from _operands(child)


def _displayed(value):
    return value.n * 100 if value.unit and value.unit.name == "percent" else value.n


def _nontrivial(a, op, b, left, right):
    """Propagate real work through neutral wrappers. A zero factor erases it."""
    if a is None or b is None:  # symbolic signatures never certify arithmetic
        return False
    if op in ("+", "-") and b.n == 0:
        return left
    if op == "+" and a.n == 0:
        return right
    if op in ("*", "/", "^") and b.n == 1 and not b.unit:
        return left
    if op == "*" and a.n == 1 and not a.unit:
        return right
    if (op in ("*", "/") and a.n == 0) or (op in ("*", "^") and b.n == 0):
        return False
    if op in ("-", "/") and a.n == b.n and a.unit == b.unit:
        return False
    return True


def _literal(token, environment=None):
    number = token["number"].replace(",", "")
    if len(number) > 40:
        raise ValueError("oversized number")
    whole, _, fraction = number.partition(".")
    denominator = 10 ** len(fraction)
    n = Rational(int(whole + fraction), denominator)
    unit = _unit(token["unit"], environment)
    parts = ()
    if token["den"]:
        if fraction or token["money"] or len(token["den"]) > 40:
            raise ValueError("unsupported measured fraction")
        parts = int(number), int(token["den"].replace(",", ""))
        if not parts[1]:
            raise ValueError("zero denominator")
        n /= parts[1]
    if token["money"]:
        if unit and unit.name != "dollars":
            raise ValueError("ambiguous currency")
        unit = _unit("dollars")
    if unit and unit.name == "percent":
        n /= 100
        denominator *= 100
    if token["per"]:
        per = _unit(token["per"], environment)
        if per.factors or not per.powers or (unit and (unit.factors or not unit.powers)):
            raise ValueError("unsupported compound rate")
        unit = _combine(unit, per, -1)
    subtype = (token["subtype"] or "").casefold()
    return _Value(n, unit, Rational(1, 2 * denominator) if fraction else None,
                  subtype="" if subtype == "total" else subtype, fraction=parts)


def _token_pattern(environment=None):
    return environment.pattern(_TOKEN) if environment else _TOKEN


def _label_unit(label, environment):
    """Read a complete target label or a canonical unit from the ledger."""
    if not label:
        return None
    if label == "ratio":
        return _Unit("ratio", (), Rational(1))
    if label == "sq_ft":
        label = "square feet"
    if label.startswith("units/"):
        label = label[5:]
    token = _token_pattern(environment).fullmatch("1 " + label.strip().replace("$", "dollars"))
    if not token:
        raise ValueError("unsupported label")
    return _literal(token, environment).unit


def quantity_unit(label: str, environment: Optional[QuantityEnvironment] = None) -> str:
    """Normalize a supported unit/rate, returning an empty string otherwise."""
    try:
        unit = _label_unit(label, environment)
    except ValueError:
        return ""
    return unit.name if unit else ""


def quantity_dimensions(label: str, environment: Optional[QuantityEnvironment] = None):
    """Return the exact dimensional key and rational scale, or None if unknown."""
    try:
        unit = _label_unit(label, environment)
    except ValueError:
        return None
    return (unit.powers, str(unit.scale)) if unit else None


_FACT_AMOUNT = re.compile(
    rf"(?<![\w.])(?:{_WORDS}|{_AMOUNT}(?:/{_INTEGER})?)(?![\w]|[.,]\d)", re.I | re.ASCII,
)
_COUNT_HEAD = re.compile(
    rf"\s+(?:(?:more|additional|remaining|different|{_SUBTYPE})\s+)?([a-z]{{3,24}})\b",
    re.I | re.ASCII,
)
_RESERVED = frozenset((
    "hundred thousand million billion trillion dozen gross score twice triple half quarter "
    "plus minus add subtract multiply divide equal sum product square cube power root sqrt "
    "negative positive times time per each every more less fewer over under from for with and "
    "this that than the has was does its his her are into total left remaining about exactly "
    "correct incorrect false wrong not pi variable constant factor ratio percent scale "
    "degree radian liter gallon mile yard inch foot pound stone ton ounce week second hour "
    "hectare acre fathom furlong pint quart newton watt volt joule kelvin pascal hertz "
    "byte bit pound kilogram mass weight distance length width height speed velocity"
).split()).union(_CARDINALS)
_MEASURE = re.compile(
    r"(?:nano|micro|milli|centi|deci|deca|hecto|kilo|mega|giga|tera)?"
    r"(?:meter|metre|gram|liter|litre|second|watt|joule|volt|byte|bit|ampere|hertz)s?"
)


def _count_aliases(problem, amounts):
    """A closed scope of separately quantified, regular plural count nouns."""
    aliases = {}
    for amount in amounts:
        match = _COUNT_HEAD.match(problem, amount.end())
        if not match or _ATTACHED_UNIT.fullmatch(match[1]) or not match[1][1:].islower():
            continue
        noun = match[1].casefold()
        if noun in ("fish", "sheep", "deer"):
            singular = noun
        elif noun.endswith("ies"):
            singular = noun[:-3] + "y"
        elif noun.endswith(("xes", "ches", "shes", "sses")):
            singular = noun[:-2]
        elif noun.endswith("s") and not noun.endswith(("ss", "us", "is")):
            singular = noun[:-1]
        else:
            continue
        if (len(singular) < 3 or {singular, noun} & _RESERVED or _MEASURE.fullmatch(noun)
                or _ATTACHED_UNIT.fullmatch(singular)):
            continue
        aliases[noun] = aliases[singular] = noun
        if len(aliases) >= 64:
            break
    return tuple(sorted(aliases.items()))


_FACT_LABEL = re.compile(
    rf"(?:\s+(?:(?P<change>more|additional|remaining)|different)\b)?"
    rf"(?:\s*(?:(?P<subtype>{_SUBTYPE})\s+)?(?P<unit>{_UNIT}))?"
    rf"(?:\s*(?:times\b\s*)?(?:{_RATE_PREFIX}|each\s+|in\s+(?:one|1)\s+"
    rf"(?=hour|day|week|month|year))(?P<per>{_UNIT}))?",
    re.I | re.ASCII,
)


def quantity_environment(problem: str = "", prior=()) -> QuantityEnvironment:
    """Extract answer-free facts. Only the problem can extend the count lexicon."""
    if len(problem) > 32768:
        return QuantityEnvironment()
    amounts = list(_FACT_AMOUNT.finditer(problem))[:128]
    scope = QuantityEnvironment(aliases=_count_aliases(problem, amounts))
    pattern = scope.pattern(_FACT_LABEL)
    facts = []
    for match in amounts:
        if len(match[0]) > 64:
            continue
        label = pattern.match(problem, match.end())
        try:
            value = _scalar_value(match[0])
            unit = _unit(label["unit"], scope)
            if "$" in match[0]:
                unit = _unit("dollars")
            if label["per"]:
                unit = _combine(unit, _unit(label["per"], scope), -1)
            elif not unit and label["change"] and facts and facts[-1].unit:
                # A named comparison can identify an antecedent. A bare
                # "five more" alone does not license an arbitrary rate.
                comparison = re.match(r"\s+than\s+(?:on\s+)?([a-z]{3,24})\b",
                                      problem[label.end():], re.I | re.ASCII)
                previous = problem[facts[-2].end if len(facts) > 1 else 0:facts[-1].end]
                if comparison and re.search(rf"\b{comparison[1]}\b", previous, re.I):
                    unit = _label_unit(facts[-1].unit, scope)
            elif (unit and facts and facts[-1].unit
                  and re.match(r"\s+each\b", problem[label.end():], re.I)
                  and re.fullmatch(r"\s+(?:with|of|containing)\s+",
                                   problem[facts[-1].end:match.start()], re.I)):
                # The quantified container, not an answer label, supplies the
                # antecedent of 'each' in 'two crates with five items each'.
                unit = _combine(unit, _label_unit(facts[-1].unit, scope), -1)
        except (ValueError, ArithmeticError):
            continue
        facts.append(QuantityFact(value, unit.name if unit else "",
                                  (label["subtype"] or "").casefold(), match.start(), label.end()))
    return QuantityEnvironment(tuple(facts) + tuple(prior), scope.aliases)


def _has_rate(unit):
    # hours/day has net dimension zero but retains a displayed denominator.
    return bool(unit and (any(power < 0 for _, power in unit.powers)
                          or (not unit.powers and unit.factors)))


def _apply(a, op, b):
    conflict = a.conflict or b.conflict
    if op in ("+", "-"):
        factor = 1
        if a.unit and b.unit:
            conflict |= a.unit.powers != b.unit.powers
            factor = b.unit.scale / a.unit.scale
        elif _has_rate(a.unit or b.unit):
            raise ValueError("missing rate in sum")
        n = a.n + (1 if op == "+" else -1) * b.n * factor
        subtype = a.subtype if a.subtype == b.subtype else ""
        return _Value(n, a.unit or b.unit, conflict=conflict, subtype=subtype)

    if op == "/" and b.n == 0:
        raise ValueError("zero denominator")
    # A percentage is a dimensionless multiplier, not a new dimension of
    # the product. This permits "25% of 80 = $20" with an elided dollar sign.
    au = a.unit if not a.unit or a.unit.name != "percent" else None
    bu = b.unit if not b.unit or b.unit.name != "percent" else None
    if op == "/" and not au and bu and (bu.powers or _has_rate(bu)):
        # A bare numerator over a measured denominator may be a reciprocal
        # or an imprecisely written fraction of a unit. Do not pick a reading.
        raise ValueError("ambiguous division by a quantity")
    if op == "*" and _has_rate(bu) and not _has_rate(au):
        # Preserve the rate's numerator after cancellation in either order
        # (days * hours/day and hours/day * days both yield displayed hours).
        au, bu = bu, au
    u = _combine(au, bu, 1 if op == "*" else -1)
    n = a.n * b.n if op == "*" else a.n / b.n
    if au and bu and not u.powers:
        # Cancelling explicit quantities produces a scalar even at unit scale.
        # Multiplying a rate by a bare number retains its denominator.
        n *= u.scale
        u = _Unit("ratio", (), Rational(1))
    elif u and u.factors:
        # When a rate cancels against a differently scaled operand, restore
        # the surviving unit even if it was elided on the other side.
        for factor in u.factors:
            if factor.powers == u.powers:
                n *= u.scale / factor.scale
                u = factor
                break
    error = None
    if op == "*" and not u:
        for x, y in ((a, b), (b, a)):
            if x.half_place and y.n.is_Integer and not y.half_place:
                error = abs(y.n) * x.half_place
    subtype = next((v.subtype for v in (a, b) if v.unit == u and v.subtype), "")
    return _Value(n, u, product_error=error, conflict=conflict, subtype=subtype)


def is_count_unit(name, environment):
    """Identify a canonical count noun, excluding measures, ratios and rates."""
    return name in _COUNT_UNITS or bool(environment and any(name == n for _, n in environment.aliases))


def _bound_operand(value, environment, *, additive=False, peer=None):
    """Bind only omitted labels. Never repair a written label or add a denominator."""
    if value.unit:
        # An unrelated written quantity must not cause an isolated numeric
        # coincidence elsewhere in the problem to rewrite the calculation.
        if not any(q.value == str(_displayed(value)) and q.unit == value.unit.name
                   for q in environment.facts):
            raise ValueError("unbound labelled operand")
        return value
    matches = {(q.unit, q.subtype) for q in environment.facts if q.value == str(value.n)}
    if len(matches) > 1 and additive and isinstance(peer, _Value):
        units = {peer.unit.name} if peer.unit else {
            q.unit for q in environment.facts if q.value == str(peer.n)}
        if len(units) == 1 and is_count_unit(next(iter(units)), environment):
            matches = {(unit, kind) for unit, kind in matches if unit in units}
    if len(matches) != 1:
        raise ValueError("missing or ambiguous quantity")
    name, subtype = matches.pop()
    if additive and not name and not subtype and value.n.is_Integer:
        # Keep the source bare. The peer must independently supply the count.
        return value
    if not name or name == "percent":
        raise ValueError("missing unit is not a scalar")
    return _Value(value.n, _label_unit(name, environment), subtype=subtype, fraction=value.fraction)


class _Parser:
    """Precedence parser for complete bounded constant expressions."""

    def __init__(self, text, symbolic=False, environment=None, *, _bind=False):
        if not text or len(text) > 256:
            raise ValueError("empty or oversized expression")
        self.source = text
        self.environment = environment
        self.ambiguous_conversion = False
        self.recovered = False
        self.binding = _bind
        self.bound = None
        pattern = _token_pattern(environment)
        text = re.sub(r"(\\?\$)\s*([−+-])", r"\2\1", text)
        text = re.sub(r"\\(?:d?frac)\{(\d+)\}\{(\d+)\}(?=\s+[a-zA-Z])", r"\1/\2", text)
        text = re.sub(r"\\(?:d?frac)\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", text)
        text = re.sub(r"\b(?:one[- ]|a )?half of\b", "1/2 *", text, flags=re.I | re.ASCII)
        self.tokens = []
        self.has_letter_unit = False
        self.has_named_unit = False
        pos = 0
        while pos < len(text):
            if text[pos].isspace():
                pos += 1
                continue
            token = pattern.match(text, pos)
            if len(self.tokens) >= 64:
                raise ValueError("token limit")
            if symbolic and (not token or token[0].lower() == "x" and (
                    not self.tokens or self.tokens[-1] in (*_PRECEDENCE, "("))):
                if not re.fullmatch("[a-zA-Z]", text[pos]):
                    raise ValueError("unsupported symbol")
                self.tokens.append(Symbol(text[pos]))
                pos += 1
                continue
            if not token:
                raise ValueError("unrecognized token or token limit")
            if token["number"]:
                value = _literal(token, environment)
                if _bind:
                    # A parenthesized fraction can itself be a given. Looking
                    # up its numerator and denominator separately is unsound.
                    if pos and text[pos - 1] == "(":
                        frac = re.match(r"(\d{1,40})/(\d{1,40})\)", text[pos:])
                        if frac and int(frac[2]):
                            parts = int(frac[1]), int(frac[2])
                            value = _Value(Rational(*parts), fraction=parts)
                            pos += frac.end() - 1
                            self.tokens.append(value)
                            continue
                if value.unit:
                    spelling = token["unit"] or ""
                    if len(spelling) == 1 and spelling.isalpha() and not token["per"]:
                        self.has_letter_unit = True
                    else:
                        self.has_named_unit = True
                self.tokens.append(value)
            else:
                op = token["op"].lower()
                self.tokens.append(_OPS.get(op, op))
            pos = token.end()
        self.tokens.append(None)
        if _bind:
            additive = len(self.tokens) == 4 and self.tokens[1] in ("+", "-")
            self.tokens = [
                _bound_operand(t, environment, additive=additive,
                               peer=self.tokens[2-i] if additive else None)
                if isinstance(t, _Value) else t for i, t in enumerate(self.tokens)]
            if (additive and any(isinstance(t, _Value) and not t.unit for t in self.tokens)
                    and not any(isinstance(t, _Value) and t.unit and is_count_unit(t.unit.name, environment)
                                for t in self.tokens)):
                raise ValueError("elision requires a grounded count")
        self.i = self.operations = 0
        self.power_budget = 1
        self.node = None
        self.nontrivial = False

    def take(self):
        token = self.tokens[self.i]
        if token is None:
            raise ValueError("missing operand")
        self.i += 1
        return token

    def expr(self, minimum=0, depth=0):
        if depth > 16:
            raise ValueError("nesting limit")
        t = self.take()
        active = False
        if isinstance(t, _Value):
            a = t
            node = _displayed(a)
            if a.fraction:
                # Ground one measured fraction but preserve the original
                # division and both operands for structural plan matching.
                node = _NODES["/"](*map(Rational, a.fraction), evaluate=False)
            if a.unit and a.unit.name == "percent":
                node = _NODES["%"](node, evaluate=False)
        elif isinstance(t, Symbol):
            a, node = None, t
        elif t in ("+", "-"):
            a, node, active = self.expr(25, depth + 1)
            if t == "-":
                parts = ()
                if a and a.fraction and node.func == _NODES["/"]:
                    parts = -a.fraction[0], a.fraction[1]
                    node = _NODES["/"](*map(Rational, parts), evaluate=False)
                else:
                    node = -node if node.is_Rational else _NODES["neg"](node, evaluate=False)
                if a is not None:
                    a = _Value(-a.n, a.unit, a.half_place, a.product_error,
                               a.conflict, a.subtype, parts)
        elif t in ("(", "sqrt"):
            if t == "sqrt" and self.take() != "(":
                raise ValueError("missing open parenthesis")
            a, node, active = self.expr(0, depth + 1)
            if self.take() != ")":
                raise ValueError("missing close parenthesis")
            if t == "sqrt":
                if a is None or a.unit or a.n < 0:
                    raise ValueError("unsupported root")
                root = Rational(isqrt(a.n.p), isqrt(a.n.q))
                if root ** 2 != a.n:
                    raise ValueError("irrational root")
                a = _Value(root, conflict=a.conflict)
                node = _NODES[t](node, evaluate=False)
                active = root not in (0, 1)
                self.operations += 1
        else:
            raise ValueError("bad operand")
        while True:
            op = self.tokens[self.i]
            precedence = _PRECEDENCE.get(op, -1)
            if precedence < minimum:
                return a, node, active
            self.take()
            self.operations += 1
            b, child, child_active = self.expr(precedence + 1, depth + 1)
            active = _nontrivial(a, op, b, active, child_active)
            if op == "^":
                if (a is None or b is None or a.unit or b.unit or not b.n.is_Integer or abs(b.n) > 16
                        or self.tokens[self.i] == "^" or (a.n == 0 and b.n <= 0)):
                    raise ValueError("unsupported exponent")
                self.power_budget *= max(1, abs(int(b.n)))
                if self.power_budget > 64:
                    raise ValueError("exponent limit")
                a = _Value(a.n ** int(b.n), conflict=a.conflict or b.conflict)
            elif a is not None and b is not None:
                if _conversion_scale(a, op, b) is not None:
                    self.ambiguous_conversion = True
                a = _apply(a, op, b)
            else:
                if op == "/" and b is not None and b.n == 0:
                    raise ValueError("zero denominator")
                a = None
            node = _NODES[op](node, child, evaluate=False)

    def parse(self, *, scalar=False):
        # A partially labelled sum/rate needs the omitted operand before
        # evaluation. A conventional factor becomes unambiguous only when
        # an independent fact supplies the conversion rate.
        if not scalar and not self.binding and (self.has_named_unit or self.has_letter_unit) and self.bind():
            self.recovered = True
            self.value = self.bound.value
            self.node = self.bound.node
            self.operations = self.bound.operations
            self.nontrivial = self.bound.nontrivial
            self.ambiguous_conversion = self.bound.ambiguous_conversion
            return self.value
        self.value, self.node, self.nontrivial = self.expr()
        if self.tokens[self.i] is not None:
            raise ValueError("trailing tokens")
        return self.value

    def bind(self):
        """Evaluate the same expression with uniquely grounded operand units."""
        if (self.bound is None and self.environment and self.environment.facts
                and any(isinstance(t, _Value) and not t.unit for t in self.tokens)):
            try:
                bound = _Parser(self.source, environment=self.environment, _bind=True)
                bound.parse()
                self.bound = bound
            except (ValueError, ArithmeticError):
                pass
        return self.bound

    def proof(self, right=None):
        """JSON-safe operand evidence. Scalar signatures remain backward compatible."""
        bound = self.bind()
        work = bound if self.recovered else self
        operands = []
        labels = []
        leaves = list(_operands(work.node))
        tokens = [t for t in work.tokens if isinstance(t, _Value)]
        if sum(2 if t.fraction else 1 for t in tokens) != len(leaves):
            raise ValueError("inconsistent proof structure")
        for t in tokens:
            number = leaves[len(labels)]
            unit = t.unit.name if t.unit else ""
            labels.append("@" + t.subtype + ":" + unit if unit else "")
            if t.fraction:
                labels.append("")
                number = str(Rational(int(number), t.fraction[1]))
            operands.append(dict(value=number, unit=unit, subtype=t.subtype))
        result = work.value
        return dict(operand_quantities=operands, typed_sig=_signature(work.node, iter(labels)),
                    derived_unit=result.unit.name if result.unit else "",
                    derived_subtype=bound.value.subtype if bound else result.subtype,
                    rhs_subtype=right.value.subtype if right else "",
                    bound_unit=bound.value.unit.name if bound and bound.value.unit else "",
                    binding_conflict=bool(bound and (bound.value.conflict or bound.value.n != result.n)),
                    ambiguous_conversion=self.ambiguous_conversion)


def canonical_expr_signature(expr_str: str) -> Optional[str]:
    """Structural key for a bounded operation, independent of its result."""
    if not isinstance(expr_str, str):
        return None
    try:
        parser = _Parser(expr_str, symbolic=True)
        parser.parse()
        return _signature(parser.node)
    except (ValueError, ArithmeticError):
        return None


def verify_calculation(equation: str) -> bool:
    """Check a whole GSM calculation annotation, without delimiters or prose."""
    if len(equation) > 512 or equation.count("=") != 1:
        return False
    left, right = map(str.strip, equation.split("="))
    if not re.fullmatch(rf"{_SIGN}?{_NUMBER}", right):
        return False
    try:
        parser = _Parser(left)
        a, b = parser.parse(), _Parser(right).parse()
        return bool(parser.operations and not a.unit and not a.conflict and a.n == b.n)
    except (ValueError, ArithmeticError):
        return False


_NEGATED_AUX = r"(?:do|does|did|wo|would|ca|could|should|must|is|are|was|were|have|has|had|need|might|ai)n['’]?t"
_UNFINISHED = re.compile(
    r"(?:[?=+*/×÷−-]|\.\.|…)\s*$|"
    r"^\s*(?:what|why|how|which(?!\s+(?:gives\s+(?:me|us)|is\s+[\d$(]))|is|are|does|do|"
    r"could|would|should|can)\b|"
    r"\b(?:wait|maybe|perhaps|possibly|guess(?:ing)?|probably|doubt|(?:may|might|could)\s+be|"
    rf"i\s+think|(?:not|cannot|{_NEGATED_AUX})\s+"
    r"(?:(?:yet|quite|very|really|entirely|completely|fully|so)\s+)?"
    r"(?:sure|certain|confident|ready|done|finish(?:ed)?|completed?|solved?)|"
    r"unsure|uncertain|stuck|incomplete|still\s+(?:need|have\s+to|working|thinking|checking|calculating)|"
    r"need\s+(?:help|to|more\s+time)|so\s+far|subtotal|intermediate|"
    r"(?:one|\d+)\s+more\s+(?:calculation|step)s?\s+(?:to\s+(?:do|go|finish)|left|remaining)|"
    r"if|unless|suppose|assuming|whether|can\s+it\s+be|i\s+wonder|not\s+yet|"
    r"(?:don['’]?t|do\s+not)\s+know|what\s+(?:is|next)|"
    r"(?:i|we)(?:\s+(?:would|might|will|must|have\s+(?:yet\s+)?to)|['’]ll)"
    r"\s+(?:try|finish|add|subtract|multiply|divide|calculate|complete)|"
    r"unfinished|giv(?:e|ing)\s+up|quit|withdraw|wrong|incorrect)\b",
    re.I | re.ASCII,
)
_TERMINAL_BOX = re.compile(r"\\boxed\s*\{([^{}]+)\}\s*\$?[.!]?\s*$")
_WORK_VERDICT = (
    r"(?:that|this|it|(?:that|this|the|my)\s+(?:work|equation|calculation|step|formula|result|answer))"
    r"(?:\s+is|\s+was|['’]s)\s+"
)
# Each pivot creates an obligation. Mask just its recognized words when
# looking for uncertainty, never the remainder of the sentence.
_WORK_PIVOT = re.compile(
    rf"\b(?:{_WORK_VERDICT}(?:wrong|incorrect)|wait|(?:i\s+think\s+)?i\s+(?:made\s+(?:(?:a|an|another)\s+)?"
    r"(?:(?:earlier|previous|calculation)\s+){0,2}(?:mistake|error)|was\s+(?:wrong|incorrect)|"
    r"got\s+it\s+wrong)|(?:what\s+i\s+did|where\s+i\s+went)\s+wrong|"
    r"(?:let\s+me|i(?:\s+will|['’]ll))\s+(?:recheck|recalculate|redo|try\s+again)|"
    r"(?:i|we)(?:\s+(?:(?:first|just|now|also|only)\s+){0,2}need\s+to|\s+will|['’]ll)"
    r"\s+(?P<action>find(?:\s+out)?(?:\s+(?:what\s+is|how\s+(?:many|much)))?|determine|compute|calculate|recalculate|"
    r"add|subtract|multiply|divide))\b",
    re.I | re.ASCII,
)
_FINAL_LABEL = r"\b(?:final(?:\s+(?:answer|result|total|cost|price))?|answer|result|total)\b"
_CONCLUSION = r"\b(?:(?:i|we) (?:get|got)|it is|it['’]s|therefore|thus|so)\b"
_ANSWER_LINK = r"(?:is(?:\s+actually)?|was|comes to)"
_REVERSE_ANSWER = re.compile(
    rf"\s*(?:(?:compute|calculate|evaluate)\s+[^,;!?]{{1,256}},\s+)?"
    rf"(?P<amount>{_AMOUNT}|{_WORDS})\s+is\s+(?:the|my|your)\s+(?:final\s+)?answer\s*",
    re.I | re.ASCII,
)
_FINAL_MARK = re.compile(
    rf"####|(?:{_FINAL_LABEL}|{_CONCLUSION})"
    rf"(?:\s+(?:{_ANSWER_LINK}|of))?[,:=\s]*", re.I | re.ASCII,
)
_BOX_INTRO = re.compile(
    r"\s*(?:(?:so,\s+)?the final answer is:\s+)?final\s+answer\s*:\s*\$?", re.I | re.ASCII)
_COMPREHENSION = re.compile(
    r"(?:^|(?<=[.!;\n]))\s*i think (?:i understand(?: now)?|"
    r"i(?:['’]ve| have) (?:done|completed|got|solved)(?: everything)?(?: correctly)?|"
    r"(?:that['’]s|this is) (?:right|correct|all))\s*(?=[.!;](?:\s|$)|\n)", re.I | re.ASCII)
_FINAL_SCALAR = re.compile(
    rf"\s*(?P<number>{_AMOUNT})(?:\s*(?:{_UNIT})(?:\s*{_RATE})?)?(?:\s*[.!])?\s*$",
    re.I | re.ASCII,
)
_DELIMITER = re.compile(r"\\[()[\]]|(?<!\\)\${1,2}|(?<!\*)\*\*(?!\*)|(?<!\x60)\x60(?!\x60)|[()]")
_TEX_LABEL = re.compile(r"\\text\{([ a-zA-Z]+| *\([a-zA-Z]+\) *)\}")
_BULLET = re.compile(r"^[ \t]*(?P<bullet>[*-])[ \t]+(?=\S)", re.M)


@dataclass(frozen=True)
class _Surface:
    """One position per input character, including inside nested displays."""

    source: str
    text: str
    nested: bytes

    @classmethod
    def read(cls, source):
        chars = list(source)
        depth = [0] * (len(source) + 1)
        stack = []
        dollars = [m.start() for m in re.finditer(r"(?<![\\$])\$(?!\$)", source)]
        math_dollars = set()
        for a, b in zip(dollars, dollars[1:]):
            if (a not in math_dollars and not source[a-1:a].isalnum()
                    and not re.match(r"(?:\d|\.\d)", source[b+1:b+3])
                    and not source[b-1:b].isspace() and "\n" not in source[a:b]):
                math_dollars.update((a, b))
        pairs = {r"\(": r"\)", r"\[": r"\]", "(": ")", "$": "$", "$$": "$$", "**": "**", "\x60": "\x60"}
        for match in _DELIMITER.finditer(source):
            token, i, j = match[0], match.start(), match.end()
            before, after = source[i-1:i], source[j:j+1]
            if token == "**" and before.isalnum() and after.isalnum():
                continue  # exponentiation or an incomplete token
            if token == "$" and i not in math_dollars:
                continue
            closes = stack and pairs[stack[-1][0]] == token
            if closes:
                opening = stack.pop()
                a, b = opening.span()
                if token in ("$", "**") and ("\n" in source[b:i] or not source[b:i].strip()):
                    continue
                depth[b] += 1
                depth[i] -= 1
                if token != ")":
                    chars[a:b] = " " * (b-a)
                    chars[i:j] = " " * (j-i)
            elif token in pairs:
                stack.append(match)
        for label in _TEX_LABEL.finditer(source):
            chars[label.start():label.start(1)] = " " * (label.start(1)-label.start())
            chars[label.end(1)] = " "
        for mark in _BULLET.finditer(source):
            # "- 3" can still be a signed quantity. A list item introducing
            # a display or a prose heading has no such ambiguity.
            line = source[mark.end():].partition("\n")[0]
            if (mark["bullet"] == "*" or re.match(r"[a-zA-Z]|\\[([]|\*\*", line)
                    or line.startswith("$") and mark.end() in math_dollars
                    or re.search(r"=\s*\*\*[^*]+\*\*$", line)):
                chars[mark.start("bullet")] = " "
        nested = bytearray(len(source))
        level = 0
        for i in range(len(source)):
            level += depth[i]
            nested[i] = int(level > 0)
            if level and chars[i] in "\r\n":
                chars[i] = " "
        return cls(source, "".join(chars), bytes(nested))

    def boundaries(self, pattern):
        for match in pattern.finditer(self.text):
            if not self.nested[match.start()]:
                yield match


def _math_surface(text):
    return _Surface.read(text).text


def _final_candidate(text: str) -> tuple[str, str]:
    text = text.strip()
    boxed = _TERMINAL_BOX.search(text)
    if boxed:
        source, candidate = "boxed", boxed[1]
    elif (verbal := _VERBAL.search(text.rstrip(".!"))):
        if _unsafe_prefix(text, verbal.start()):
            return "none", ""
        source, candidate = "equation_rhs", verbal["c"]
    else:
        if text.rstrip(".!").lower().endswith("answer"):
            last = _SENTENCES.split(text.rstrip(".!"))[-1]
            if reverse := _REVERSE_ANSWER.fullmatch(last):
                return "final_phrase", reverse["amount"]
        marks = list(_FINAL_MARK.finditer(text))
        mark = marks[-1] if marks else None
        links = list(_RELATION.finditer(text))
        link = links[-1] if links else None
        if link and (not mark or link.start() >= mark.end()):
            if (not link.start() or text[link.start() - 1] in "><!"
                    or _unsafe_prefix(text, link.start())):
                return "none", ""
            if link[0][0].isalpha():
                # A free-standing "is" in prose cannot identify a conclusion.
                try:
                    parser = _Parser(_LEAD.sub("", text[:link.start()]))
                    parser.parse()
                except (ValueError, ArithmeticError):
                    return "none", ""
                if not parser.operations:
                    return "none", ""
            source, candidate = "equation_rhs", text[link.end():]
        else:
            source, candidate = "final_phrase", text[mark.end():] if mark else text
            if mark:
                candidate = re.sub(r"\s+(?:for this problem|from this calculation|points\s+-\s+great)[.!]?$",
                                   "", candidate, flags=re.I | re.ASCII)
    return source, candidate


_ITEM_QUALIFIER = re.compile(r"\b(?:each one\b|(?:of|for|making) one(?=\s+[a-z]{3,}\b))", re.I)


def _executed_step(text, pivot, work, index, equations):
    """An explicit instruction needs its named operation and stated operands."""
    if not pivot["action"]:
        return True  # Rechecking and retrying specify no particular operation.
    # Limit the instruction to its own sentence before the arithmetic starts.
    # Include identities when matching instructions, never as final proof.
    pair = [eq for eq in equations if eq["start"] >= pivot.end() and not eq.get("self_check")][:2]
    end = pair[0]["start"]
    boundary = _SENTENCES.search(text, pivot.end(), end)
    task = text[pivot.start("action"):boundary.start() if boundary else end].strip().rstrip(":")
    if len(task) > 256:
        return False
    chain = _CHAIN_TASK.fullmatch(task)
    identity = _IDENTITY_TASK.fullmatch(task)
    relative = _RELATIVE_TASK.fullmatch(task)
    named = _FIND_TASK.fullmatch(task) and not pair[0]["has_nontrivial_operation"]
    if chain or identity or relative or named:
        if len(pair) != 2 or not all(
                e["independent"] and e["rhs_is_literal"] and e["status"] == "verified"
                and not e["rhs_unit"] and e["typed_sig"] == e["canonical_sig"] for e in pair):
            return False
        first, second = pair
        if not second["has_nontrivial_operation"]:
            return False
        if chain:
            x, y, z = chain.groups()
            return (first is work[index]
                    and first["canonical_sig"] == canonical_expr_signature(f"{x}*{y}")
                    and second["canonical_sig"] == canonical_expr_signature(f'{first["rhs_val"]}/{z}'))
        if (first["rhs_val"] not in second["operands"]
                or second["canonical_sig"] != _flat_signature("+", second["operands"])):
            return False
        if relative:
            return first is work[index]
        value = identity[1] if identity else first["rhs_val"]
        return (second is work[index] and first["rhs_val"] == value
                and first["canonical_sig"] == canonical_expr_signature(value + "*1"))
    # Reuse the plan grammar for directionality ("subtract A from B") and
    # explicit formulas. A task may also supply only one operand, as in "add 5".
    op = _VERB_OPS.get(pivot["action"].casefold())
    # The colon grammar already checks argument order and distinguishes
    # descriptive counts from operands. Reuse that check for this pivot.
    if (not boundary and text[pivot.end():end].rstrip().endswith(":")
            and pair[0] is work[index] and pair[0].get("matched_narration")):
        return not op or pair[0]["canonical_sig"].startswith(_NODES[op].__name__ + "(")
    # In a per-item description "one" qualifies the noun. Preserve
    # standalone cardinal operands (including "add one") and all digits.
    task = _ITEM_QUALIFIER.sub(lambda m: m[0][:-4], task)
    plans = extract_unevaluated_operations(task, tutor=False)
    stated = grounded_numbers(task)
    for i in range(index, len(work)):
        sig = work[i]["canonical_sig"]
        if op and not sig.startswith(_NODES[op].__name__ + "("):
            continue
        if op == "-" and len(stated) == 1 and re.fullmatch(rf"subtract {_OPERAND}", task, re.I):
            if work[i]["operands"][-1] != stated[0]:
                continue
        if any(plan["canonical_sig"] != sig for plan in plans):
            continue
        operands = list(work[i]["operands"])
        for number in stated:
            if number not in operands:
                break
            operands.remove(number)
        else:
            return True
    return False


def _submission_boundary(text):
    box = _TERMINAL_BOX.search(text)
    if not box:
        return None
    _, integer = is_valid_scalar_integer(box[1])
    if integer is None:
        return None
    before = text[:box.start()]
    if r"\boxed" in before or "?" in before:
        return None
    boundary = max((m.end() for m in _SENTENCES.finditer(before)), default=0)
    if _BOX_INTRO.fullmatch(before, boundary):
        return boundary, integer


def terminal_calculation(math):
    """A closed conditional checks arithmetic but cannot supply the answer."""
    return next((eq for eq in reversed(math.get("equations", ())) if not eq.get("self_check")), None)


def _completed_work(text: str, pivots, math, submission) -> bool:
    """Only work following a pivot can resolve it, before a standalone submission."""
    boundary, integer = submission
    # Use the nonrecursive arithmetic pass so source offsets are those of the
    # actual message. A bare identity or a different total cannot close a retry.
    if math["status"] != "verified" or has_final_conflict(text, math=math):
        return False
    work = [eq for eq in math["equations"] if eq["has_nontrivial_operation"] and eq["independent"]
            and eq["rhs_is_literal"] and not eq.get("self_check") and eq["end"] <= boundary]
    if not work or work[-1]["rhs_val"] != str(integer):
        return False
    index = 0
    for pivot in pivots:
        while index < len(work) and work[index]["start"] < pivot.end():
            index += 1
        if index == len(work) or not _executed_step(text, pivot, work, index, math["equations"]):
            return False
    return True


def _unfinished(text: str, math) -> bool:
    if len(text) > 32768:
        return bool(_UNFINISHED.search(text) or _WORK_PIVOT.search(text))
    if math.get("retracted"):
        return True
    submission = _submission_boundary(text)
    checks = [eq for eq in math["equations"] if eq.get("self_check")]
    if submission:
        # Mask complete sentences only, without shifting pivot offsets.
        for eq in checks:
            a, b = eq["start"], eq["end"]
            text = text[:a] + " " * (b - a) + text[b:]
        text = _COMPREHENSION.sub(lambda m: " " * len(m[0]), text)
    pivots = list(_WORK_PIVOT.finditer(text))
    remaining = _WORK_PIVOT.sub(" ", text) if pivots else text
    # A prior step report may qualify "so far" or "intermediate" only.
    # Leave any other markers (including uncertainty) visible to the veto.
    if _UNFINISHED.search(remaining):
        step = _STEP_REPORT.search(remaining)
        if not step or not _DECLARATION.search(remaining, step.end()):
            return True
        remaining = _STEP_REPORT.sub(
            lambda m: re.sub(r"\b(?:so far|intermediate)\b", " ", m[0], flags=re.I | re.ASCII),
            remaining,
        )
        if _UNFINISHED.search(remaining):
            return True
    return bool(pivots or checks) and (not submission or not _completed_work(text, pivots, math, submission))


def extract_final_answer_strict(text: str, *, problem: str = "", quantities=(), math=None) -> dict:
    """Only an explicit answer, a bare scalar reply or a terminal equation RHS."""
    if math is None:
        math = _arithmetic_checks(text, None, problem=problem, quantities=quantities)
    if len(text) <= 32768:
        text = _strip_final_check(_math_surface(text))
    unfinished = _unfinished(text, math)
    result = dict(found=False, value_str=None, value_int=None, source="none",
                  unfinished=unfinished)
    if unfinished or len(text) > 32768:
        return result
    source, candidate = _final_candidate(_COMMENT.sub("", text.strip().rstrip(".!")))
    match = _FINAL_SCALAR.fullmatch(candidate)
    if not match:
        return result
    literal = re.sub(r"\\?\$|[,\s]", "", match["number"]).replace("−", "-").lstrip("+")
    if len(literal) > 40:
        return result
    # Preserve displayed precision but permit exact whole currency amounts.
    _, integer = is_valid_scalar_integer(re.sub(r"\.0+$", "", literal))
    result.update(found=True, source=source, value_str=literal, value_int=integer)
    return result


_DECLARED_AMOUNT = (
    rf"\s*(?P<amount>{_AMOUNT}|{_WORDS})"
    rf"(?!\w|[.,]\d|(?:\s*(?:{_UNIT}|\([^()]*\)))?\s*"
    r"(?:[-+*/×÷^=−]|\b(?:times|plus|minus|divided by)\b))"
)
_RESULT_LINK = rf"(?:{_ANSWER_LINK}|should\s+be)"
_DECLARATION = re.compile(
    rf"(?:\\boxed\s*\{{|####|{_FINAL_LABEL}(?:\s+{_RESULT_LINK})?(?:\s*[:=])?|"
    r"^\s*(?:it\s+)?should\s+be|"
    rf"(?P<conclusion>{_CONCLUSION})[,:]?)"
    + _DECLARED_AMOUNT + r"(?(conclusion)(?!\s*(?:\\?%|\bof\b)))", re.I | re.ASCII,
)
_CONFIRMED_RESULT = re.compile(
    r"(?:\b(?:your|the|this)\s+(?:final\s+)?(?:answer|result)\s+of\s+|^\s*(?:yes[,\s]+)?"
    r"(?P<lead>(?:your (?:final )?(?:answer|result) is )?(?:correct|right)[:,]\s*)?)"
    rf"(?P<amount>{_AMOUNT}|{_WORDS})(?:\s*{_UNIT})?"
    r"(?(lead)\s*$|\s+(?:is|was)\s+(?:exactly\s+)?(?:the\s+)?(?:correct|right)\b(?:\s+answer)?)",
    re.I | re.ASCII,
)
_OPERAND = rf"(?:{_AMOUNT}|{_WORDS})(?:\s*{_UNIT})?"
_NAMED_RESULT = re.compile(
    rf"\b(?:sum|product|difference|quotient)\s+(?:of|between)\s+"
    rf"{_OPERAND}\s+and\s+{_OPERAND}\s+(?:{_RESULT_LINK}|equals)"
    + _DECLARED_AMOUNT, re.I | re.ASCII,
)
_STEP_REPORT = re.compile(
    r"\b(?:(?:i|we) (?:get|got)|(?:that|this) gives(?: you)?)\b" + _DECLARED_AMOUNT +
    r"(?:\s+(?!for\b)[a-z]+){0,2}\s+"
    r"(?:for (?:the )?(?:first|second|third|next|1st|2nd|3rd|this|that|initial|intermediate) "
    r"(?:step|part|basket|box|group|item|row|day|half)|so far|first)\b", re.I | re.ASCII,
)
# "So 2 baskets with 3 apples each" describes givens, not a conclusion of 2.
_GIVEN_CONTINUATION = re.compile(
    r"\s+(?:[a-z]+\s+){0,2}(?:(?:each|per)\b|"
    rf"(?:with|of|have|has|contain|contains)\s+(?:{_AMOUNT}|{_WORDS}))", re.I | re.ASCII,
)
# A complete quantity sentence is distinct from an introductory given such
# as "There are 2 baskets with 3 apples each" or "You have 3 apples left to count".
_QUANTITY_SENTENCE = re.compile(
    r"(?:(?:so|thus|therefore)[,:]?\s+)?"
    r"(?:(?P<there>there (?:is|are))|(?:that|this) gives(?: you)?|you get|(?P<have>you have))\b"
    + _DECLARED_AMOUNT +
    r"(?P<nouns>(?:\s+(?!(?:in|total|altogether|overall|each|per|of|with)\b)[a-z]+){0,2})"
    r"(?:\s+(?P<total>in (?:total(?: for this person)?|all)|total|altogether|overall))?", re.I | re.ASCII,
)
# One vocabulary for equation parsing, final candidates and disclosure.
# Context-sensitive links must still distinguish ordinary prose.
_VERBAL_RESULT = (
    r"\bis\s+equal\s+to\b|(?P<bare_is>\bis(?:\s+(?:actually|indeed|the same as))?\b)|\b(?:equals?|comes\s+to)\b|"
    r"(?P<to_get>\b(?:to\s+get|and\s+(?:i\s+)?(?:get|got))\b)|"
    r"(?P<gives>\bgives?(?:\s+you)?\b)"
)
_RESULT_RELATION = rf"==?|≈|→|⇒|->|{_VERBAL_RESULT}"
_RELATION = re.compile(_RESULT_RELATION, re.I | re.ASCII)
_GIVES_LEFT = re.compile(rf"(?:[\d)](?:\s*{_UNIT})?|\b(?:this|that))\s*$", re.I | re.ASCII)
_ARITHMETIC_LEFT = re.compile(
    r"[+*/×÷%−^]|-(?=\s*[\d$.(])|\d\s*x\s*(?=\d)|\b(?:minus|plus|times|divided by)\b|"
    r"(?:\d|\)|\bhalf|\bpercent)\s+of\s+(?=[\d$.(+−-])", re.I | re.ASCII,
)
_EXPLICIT_RHS = re.compile(
    rf"(?<![<>!=])(?:{_RESULT_RELATION}|(?P<get>\byou get\b))"
    + _DECLARED_AMOUNT, re.I | re.ASCII,
)
_SENTENCES = re.compile(r"[;\n?]|!(?!=)|\.(?=\s|$)")
_CHECK_TAG = re.compile(
    r"(?:can you|could you|would you|do you|right|correct|isn['’]t it|does that)\b",
    re.I | re.ASCII,
)
_QUESTION_START = re.compile(
    r"\s*(?:what|why|how|which|is|are|does|do|could|would|should|can|if)\b", re.I | re.ASCII,
)
_META_NOUNS = frozenset("step part way thing hint mistake error question reason piece second minute".split())
_GIVEN_NOUNS = re.compile(r"(?:\s+[a-z]+){1,2}\b", re.I | re.ASCII)


def _sentences(text):
    """Yield offsets into the original text, retaining question boundaries."""
    start = 0
    for end in _Surface.read(text).boundaries(_SENTENCES):
        yield start, text[start:end.start()], end[0] == "?"
        start = end.end()
    if start < len(text):
        yield start, text[start:], False


def _assertion_before_check(sentence):
    """Keep a declaration before a check request, never a question or bare guess."""
    if _QUESTION_START.match(sentence):
        return ""
    for comma in re.finditer(r",\s*", sentence):
        if _CHECK_TAG.match(sentence, comma.end()):
            prefix = sentence[:comma.start()]
            if _DECLARATION.search(prefix) or _QUANTITY_SENTENCE.fullmatch(prefix.strip()):
                return prefix
            break
    return ""


def _strip_final_check(text):
    text = text.rstrip()
    if not text.endswith("?"):
        return text
    previous = ""
    for offset, sentence, question in _sentences(text):
        if question and offset + len(sentence) == len(text) - 1:
            prefix = _assertion_before_check(sentence)
            if prefix:
                return text[:offset] + prefix
            if _CHECK_TAG.match(sentence.strip()) and _DECLARATION.search(previous):
                return text[:offset]
        previous = "" if question else sentence
    return text


_UNIT_ALIASES = {
    "tsp": "teaspoon", "tbsp": "tablespoon", "pt": "pint", "qt": "quart",
    "gal": "gallon", "ml": "milliliter", "l": "liter", "m": "meter",
    "min": "minute", "mins": "minute", "sec": "second", "secs": "second",
    "hr": "hour", "hrs": "hour", "pc": "piece", "pcs": "piece", "lb": "pound", "lbs": "pound",
    "oz": "ounce", "ft": "foot", "mi": "mile", "km": "kilometer", "cm": "centimeter",
    "kg": "kilogram", "usd": "dollar", "yd": "yard", "yds": "yard", "wk": "week",
    "wks": "week", "mo": "month", "mos": "month", "yr": "year", "yrs": "year",
    "feet": "foot", "inches": "inch", "children": "child", "people": "person",
    "men": "man", "women": "woman", "dozens": "dozen", "pennies": "penny",
    "berries": "berry", "candies": "candy", "cookies": "cookie",
}


def _singular(word):
    alias = _UNIT_ALIASES.get(word)
    if alias:
        return alias
    if word.endswith("ies"):
        word = word[:-3] + "y"
    elif word.endswith(("xes", "ches", "shes", "sses")):
        word = word[:-2]
    elif word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    return _UNIT_ALIASES.get(word, word)


_GENERIC_LABEL_WORDS = frozenset({
    "unspecified", "none", "unknown", "unit", "units", "count", "number", "amount",
    "quantity", "total", "value", "sum", "difference", "product", "final", "requested",
    "overall", "altogether", "all", "remaining", "left", "more",
    "item", "items", "object", "objects", "thing", "things", "entity", "entities",
})
_LABEL_STOPWORDS = frozenset({
    "the", "a", "an", "both", "each", "every", "per", "for", "to", "is", "are",
    "was", "were", "be", "there", "here",
})
_QUANTITY_PREFIX = re.compile(
    r"^(?:the\s+)?(?:total\s+|final\s+|overall\s+)?(?:number|count|amount|quantity|sum|total)\s+of\s+",
    re.I | re.ASCII,
)
_QUANTITY_MODIFIER = re.compile(
    r"\b(?:in|on|at|from|with|across|among|between|amongst|inside|into|out\s+of|of)\b.*",
    re.I | re.ASCII,
)
_QUESTION_HEAD = re.compile(
    r"\bhow\s+(?:many|much)\s+(.*?)(?=\b(?:are|is|were|was|do|does|did|will|would|can|could|"
    r"should|may|might|has|have|had|there|here|in|on|at|from|with|of|for|to)\b|[?!.,;]|$)",
    re.I | re.ASCII,
)


def _goal_labels(unit: str = "", target_quantity: str = "", target_entity: str = "",
                 question_quote: str = "") -> str:
    """Prefer the unit, quantity noun, or concrete question head before the entity."""
    if isinstance(unit, str) and any(w not in _GENERIC_LABEL_WORDS
                                     for w in re.findall("[a-z]+", unit.casefold())):
        return unit.strip()

    def nouns(label):
        text = label.casefold() if isinstance(label, str) else ""
        return {_singular(w) for w in re.findall("[a-z]+", text)}

    quantity = target_quantity.strip() if isinstance(target_quantity, str) else ""
    quantity = _QUANTITY_PREFIX.sub("", quantity)
    corroborated = {"item", "object", "thing", "entity"} & (nouns(unit) | nouns(quantity))

    def concrete_words(label):
        words = [w for w in re.findall("[a-z]+", label.casefold())
                 if w not in _GENERIC_LABEL_WORDS and w not in _LABEL_STOPWORDS]
        # Keep the noun in "red items" without promoting an unqualified placeholder.
        if words and corroborated:
            words.extend(sorted(nouns(label) & corroborated))
        return words

    words = concrete_words(_QUANTITY_MODIFIER.sub("", quantity))
    if words:
        return " ".join(words)

    entity = target_entity.strip() if isinstance(target_entity, str) and concrete_words(target_entity) else ""
    question = question_quote.strip() if isinstance(question_quote, str) else ""
    match = _QUESTION_HEAD.search(question)
    head_noun = match[1].strip() if match else ""
    head_words = concrete_words(head_noun)
    if head_words:
        return " ".join(head_words)

    if nouns(head_noun) & corroborated:
        return head_noun
    return entity or head_noun or question


def _target_quantity(match, problem, labels):
    """Bind the noun of a generic 'there are' sentence before counting its value."""
    words = [_singular(w) for w in match["nouns"].casefold().split()
             if w not in ("more", "left", "remaining")]
    if not words:
        return False
    noun = words[-1]
    label_nouns = {_singular(w) for w in re.findall("[a-z]+", labels.casefold())}
    bound_to_target = bool(label_nouns and noun in label_nouns)
    if not bound_to_target and _META_NOUNS.intersection(words):
        return False
    if labels.strip() and not bound_to_target:
        return False
    if match["total"]:
        return True
    # Match a given as a quantity and noun together. A given count of
    # baskets cannot by itself rule out an answer with that many apples.
    try:
        value = _scalar_value(match["amount"])
    except (ValueError, ArithmeticError):
        return False
    for number in _QUANTITY.finditer(problem):
        phrase = _GIVEN_NOUNS.match(problem, number.end())
        if not phrase or noun not in {_singular(w) for w in phrase[0].casefold().split()}:
            continue
        try:
            if _scalar_value(number[0]) == value:
                return False
        except (ValueError, ArithmeticError):
            continue
    return True


def _declarations(text: str, problem: str = "", labels: str = "", *, include_steps: bool = False):
    """Yield offsets and literals. Only offline surfaces include step results."""
    if len(text) > 32768:
        return
    text = _math_surface(text)
    whole = text.strip().rstrip(".!")
    for offset, raw, question in _sentences(text):
        if question:
            if include_steps:
                # A written RHS exposes a result even in a tutor question.
                # Keep this separate from student declarations and guesses.
                for eq in _question_results(raw):
                    yield offset + eq["start"], offset + eq["end"], eq["rhs_val"], "question_rhs"
            raw = _assertion_before_check(raw)
            if not raw:
                continue
        # Mask reports once for all extraction paths, retaining source offsets.
        raw = _STEP_REPORT.sub(lambda m: " " * len(m[0]), raw)
        sentence = raw.strip()
        for confirmation in _CONFIRMED_RESULT.finditer(raw):
            if not _unsafe_prefix(raw, confirmation.start()):
                yield offset + confirmation.start(), offset + confirmation.end(), confirmation["amount"], "confirmation"
        for result in _NAMED_RESULT.finditer(raw):
            if not _unsafe_prefix(raw, result.start()):
                yield offset + result.start(), offset + result.end(), result["amount"], "equation_rhs"
        if reverse := _REVERSE_ANSWER.fullmatch(raw):
            yield offset + reverse.start("amount"), offset + reverse.end(), reverse["amount"], "answer"
        for marker in _DECLARATION.finditer(raw):
            if marker["conclusion"] and _GIVEN_CONTINUATION.match(raw, marker.end()):
                continue
            yield offset + marker.start(), offset + marker.end(), marker["amount"], "declaration"
        if include_steps:
            for marker in _EXPLICIT_RHS.finditer(raw):
                if not _relation_context(marker):
                    continue
                if marker["get"] and _GIVEN_CONTINUATION.match(raw, marker.end()):
                    continue
                yield offset + marker.start(), offset + marker.end(), marker["amount"], "equation_rhs"
        quantity = _QUANTITY_SENTENCE.fullmatch(sentence)
        if quantity and (not quantity["have"] or quantity["total"]):
            if quantity["there"] and not _target_quantity(quantity, problem, labels):
                continue
            start = offset + raw.index(sentence)
            yield start, start + len(sentence), quantity["amount"], "quantity"
        elif sentence and (include_steps or sentence == whole):
            bare = _FINAL_SCALAR.fullmatch(sentence)
            if bare or _WORD_NUMBER.fullmatch(sentence):
                start = offset + raw.index(sentence)
                yield start, start + len(sentence), bare["number"] if bare else sentence, "scalar"


def _written_values(text, problem="", labels="", *, include_steps=False):
    for _, _, literal, _ in _declarations(text, problem, labels, include_steps=include_steps):
        try:
            yield _scalar_value(literal)
        except (ValueError, ArithmeticError):
            continue


def final_declaration_values(text: str, problem: str = "", unit: str = "", target_quantity: str = "",
                             target_entity: str = "", question_quote: str = "") -> set[str]:
    """Answer-free declarations, excluding intermediate equation RHSs."""
    labels = _goal_labels(unit, target_quantity, target_entity, question_quote)
    return set(_written_values(text, problem, labels))


def explicit_result_values(text: str) -> list[str]:
    """Offline surfaces also include written results of individual equations."""
    return list(dict.fromkeys(_written_values(text, include_steps=True)))


def is_result_confirmation(text: str) -> bool:
    """A direct acknowledgement can echo a calculation before its submission."""
    sentence = _math_surface(text).strip().rstrip(".!").strip()
    return bool(_CONFIRMED_RESULT.fullmatch(sentence) or re.fullmatch(
        r"your\s+(?:final\s+)?(?:answer|result)\s+should\s+be" + _DECLARED_AMOUNT,
        sentence, re.I | re.ASCII))


def has_final_conflict(text: str, unit: str = "", math: Optional[dict] = None,
                       *, goal_unit: Optional[str] = None, problem: str = "",
                       target_quantity: str = "", target_entity: str = "", question_quote: str = "") -> bool:
    """Veto ambiguous declarations and explicitly incompatible target units.

    Only compare units the grammar understands. Never infer a missing unit
    from a bare number, or convert the displayed answer to a different key.
    """
    if math is None:
        math = verify_text_arithmetic(text, problem=problem)
    if goal_unit is None:
        goal_unit = unit
    labels = _goal_labels(goal_unit or "", target_quantity, target_entity, question_quote)
    declarations = set()
    first = None
    last_use = {}
    checks = []
    for eq in math.get("equations", ()):
        if eq.get("self_check"):
            checks.append((eq["start"], eq["end"]))
            continue
        if eq.get("status") == "verified" and eq.get("has_nontrivial_operation"):
            for operand in eq.get("operands", ()):
                last_use[operand] = eq["start"]
    surface = _math_surface(text)
    scope = quantity_environment(problem)
    target = quantity_unit(goal_unit or "", scope)
    for position, end, literal, kind in _declarations(text, problem, labels):
        if any(a <= position and end <= b for a, b in checks):
            continue
        try:
            value = _scalar_value(literal)
        except (ValueError, ArithmeticError):
            return True
        # Only a discourse-led quantity can become an intermediate. An
        # explicit answer label or box binds even if its value is used again.
        if (last_use.get(value, -1) > position
                and re.match(r"(?:so|therefore)\b", text[position:position + 10], re.I | re.ASCII)):
            continue
        # A final box cannot erase an earlier explicit incompatible noun.
        if kind == "declaration" and target and target not in ("items", "units"):
            amount_start = end - len(literal)
            stated = _token_pattern(scope).match(surface, amount_start)
            if stated and stated["number"]:
                try:
                    actual = _literal(stated, scope)
                except (ValueError, ArithmeticError):
                    return True
                if actual.unit and actual.unit.name != target:
                    return True
        first = position if first is None else min(first, position)
        declarations.add(value)
    claimed = math.get("claimed_final_value")
    if declarations and claimed is not None:
        try:
            declarations.add(_scalar_value(str(claimed)))
        except (ValueError, ArithmeticError):
            return True
    # A trailing calculation can contradict an earlier declared answer.
    # Earlier RHSs on the way to a final total are intermediate quantities.
    if first is not None and (last := terminal_calculation(math)):
        if last["start"] > first and last.get("rhs_is_literal") and last.get("rhs_val") is not None:
            declarations.add(str(last["rhs_val"]))
    if len(declarations) > 1:
        return True
    if claimed is None:
        return False
    # An unsupported assignment (e.g. F = 2M) cannot by itself establish a
    # final answer in meters. Compare units only on a declaration or a
    # parsed terminal equation.
    if not declarations and math.get("equations") and math["equations"][-1].get("status") == "unknown":
        return False
    if not goal_unit or goal_unit.casefold() in ("item", "items", "unit", "units"):
        return False
    try:
        target = _label_unit(goal_unit, scope)
        _, candidate = _final_candidate(_strip_final_check(surface))
        stated = _Parser(candidate.strip().rstrip(".!"), environment=scope).parse().unit
    except (ValueError, ArithmeticError):
        return False
    if target and stated:
        return (target.powers, target.scale) != (stated.powers, stated.scale)
    return False


def _conversion_scale(first, op, factor):
    """Detect a bare conventional factor without looking at the answer."""
    if op == "*" and factor.unit and not first.unit:
        first, factor = factor, first
    if (op not in ("*", "/") or not first.unit or first.unit.factors or factor.unit
            or factor.n <= 0 or factor.n == 1):
        return None
    scale = first.unit.scale * (factor.n if op == "/" else 1 / factor.n)
    if any(first.unit.powers == ((dim, 1),) and scale == exact
           for dim, exact, _ in _UNITS.values()):
        return scale
    return None


def _compare(a, b, left, right, approximate, *, display_count=False):
    # A bare calculation cannot borrow a rate or a contextual noun from the
    # answer. Re-evaluate using only uniquely identified input quantities.
    if b.unit and not a.unit and left.environment:
        dynamic = any(b.unit.name == noun for _, noun in left.environment.aliases)
        bound = left.bind()
        # A qualified plural is an explicit display label even for a new noun.
        # The ledger must still establish every operand independently.
        additive = left.node.func in (Add, _NODES["-"])
        if ((dynamic and not display_count) or _has_rate(b.unit) or bound and (dynamic or additive)):
            if not bound or not bound.value.unit:
                return "unknown", "missing_rate" if _has_rate(b.unit) else "missing_quantity"
            if bound.value.n != a.n:
                return "unknown", "ambiguous_unit_scale"
            a = bound.value
            left.recovered = True
    # A lone letter next to a number can also be an unbound variable.
    # Require an opposing typed quantity or an explicit unit/rate in the work.
    if (not (a.unit and b.unit) and (left.has_letter_unit or right.has_letter_unit)
            and not (left.has_named_unit or right.has_named_unit)):
        return "unknown", "ambiguous_unit_symbol"
    # Inspect source units before cancellation, including factors of rates.
    dimensions = {dim for parser in (left.bound if left.recovered else left, right) for token in parser.tokens
                  if isinstance(token, _Value) and token.unit
                  for unit in token.unit.factors or (token.unit,) for dim, _ in unit.powers}
    if any(pair <= dimensions for pair in _UNDEFINED_CONVERSIONS):
        return "unknown", "unspecified_conversion"
    # Plain ounces denote mass, but the exact cooking conversion can be
    # shorthand for fluid ounces. Do not grant credit for the missing word.
    if not (a.conflict or b.conflict or right.operations) and a.unit and b.unit and a.n > 0:
        if (not left.operations and a.unit.name == "cups" and b.unit.name == "ounces"
                and a.n * _unit("cup").scale == b.n * _unit("fluid ounce").scale):
            return "unknown", "ambiguous_ounce"
        # A count times a per-item amount (or total divided by that amount)
        # may omit the denominator. Only an *exact* simple calculation has
        # this ambiguity. Never discard an explicit rate or conversion.
        if a.n == b.n and len(left.tokens) == 4:
            x, op, y, _ = left.tokens
            if (isinstance(x, _Value) and isinstance(y, _Value) and x.unit and y.unit
                    and all(u.powers and not u.factors for u in (x.unit, y.unit, b.unit))):
                if op == "*" and any(
                        is_count_unit(count.unit.name, left.environment) and count.n.is_Integer
                        and count.unit != amount.unit and amount.unit == b.unit
                        for count, amount in ((x, y), (y, x))):
                    return "unknown", "missing_rate"
                if (op == "/" and x.unit == y.unit and x.unit != b.unit
                        and is_count_unit(b.unit.name, left.environment)):
                    return "unknown", "missing_rate"
    if a.conflict or b.conflict or (a.unit and b.unit and a.unit.powers != b.unit.powers):
        return "contradicted", "incompatible_units"
    if not (a.unit and b.unit) and _has_rate(a.unit or b.unit):
        return "unknown", "missing_rate"
    x = a.unit.scale if a.unit and b.unit else 1
    y = b.unit.scale if a.unit and b.unit else 1
    delta = abs(x * a.n - y * b.n)
    # Do not silently choose between 'convert' and 'scale'. Retain a direct,
    # conventional conversion as arithmetic, never as a grounded derivation
    # of an unlabelled factor. Explicit rates need no such exception.
    for parser, source, shown in ((left, a, b), (right, b, a)):
        if not parser.ambiguous_conversion:
            continue
        tokens = [t for t in parser.tokens if t not in ("(", ")", None)]
        scale = (_conversion_scale(*tokens) if len(tokens) == 3 and isinstance(tokens[0], _Value)
                 and isinstance(tokens[2], _Value) else None)
        left.ambiguous_conversion = True
        if shown.unit and shown.unit.scale == scale and source.n == shown.n:
            return "verified", "conventional_conversion"
        if not delta:
            return "unknown", "ambiguous_conversion"
    if not delta:
        return "verified", "exact"
    if approximate:
        return "unknown", "approximation"
    for work, shown, scale, parser in ((a, b, y, left), (b, a, x, right)):
        if shown.half_place and (parser.operations or x != y) and delta <= scale * shown.half_place:
            return "unknown", "display_rounding"
        if (work.product_error and shown.n.is_Integer and not shown.unit
                and not work.n.is_Integer and delta < Rational(1, 2)
                and delta <= min(work.product_error, abs(shown.n) * Rational(15, 1000))):
            return "unknown", "rounded_multiplicand"
    return "contradicted", "unequal_values"


_ANNOTATION = re.compile(r"(?<=\d)\s+\(([^()]+)\)(?=\s*(?:[-+*/×÷−]|$))")
# A noun can decorate a literal, but a denominator, scale, exponent or
# unknown word must never disappear into an arbitrary prose suffix.
_MODIFIER = r"(?:total|red|green|blue|yellow|pink|white|black|small|large)"
# Only a single lexical head is free in these noun phrases. Keep quantities,
# arithmetic words and negations out of the head slot.
_MATH_WORD = (r"(?:sqrt|sin|cos|tan|log|ln|abs|exp|root|squared|cubed|negative|positive|"
              r"hundreds?|thousands?|millions?|billions?|trillions?|dozens?|gross|score|"
              r"hourly|daily|weekly|monthly|yearly|annually|divided|multiplied|raised)")
_HEAD = (rf"(?!(?:{'|'.join(sorted(_RESERVED))}|{_MATH_WORD}|per|each|never|"
         r"add|divide|multiply|subtract|is|are|equals|and|but)\b)[a-z]{3,24}")
_DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_OBJECT = rf"(?:(?:{_SUBTYPE}|other|model|first|second|third)\s+)?{_HEAD}"
_CLOSING = (
    rf"(?:were|was) {_HEAD} on {_DAY}|to {_HEAD}|"
    rf"in the past {_WORDS} (?:days|nights|weeks|months|years)|"
    rf"are left for the other {_HEAD}|"
    rf"(?:for|with) the {_OBJECT}|(?:(?:sold|borrowed|earned|spent|made) )?on {_DAY}|"
    rf"(?:are )?needed (?:in total|for the (?:{_HEAD} )?(?:[a-z]{{2}}-)?{_HEAD})|"
    rf"(?:on|in|from|at)\s+the\s+{_OBJECT}|"
    rf"(?:for|from)\s+(?:the\s+)?{_OBJECT}|"
    rf"\(the\s+(?:revenue|income|cost|earnings|profit)\s+(?:from|of|for)\s+(?:the\s+)?{_OBJECT}\)|"
    r"altogether|in\s+(?:all|total)|remaining|left"
)
_QUALIFIED_COUNT = re.compile(rf"{_NUMBER}\s+{_HEAD}s\s+(?:{_CLOSING})", re.I | re.ASCII)
_RHS_QUANTITY = re.compile(
    rf"(?P<number>{_AMOUNT})(?:\s*(?:{_MODIFIER}\s+)?(?P<unit>{_UNIT}))?"
    rf"(?:\s*(?P<rate>{_RATE}))?(?:\s+(?P<tail>{_CLOSING}|square {_HEAD}s|of {_HEAD}))?", re.I | re.ASCII,
)
_SUBTOTAL = r"(?:cost|price|profit|earnings|income|revenue|amount|weight|count|number|total|sum|product)"
_CHAIN_TASK = re.compile(
    r"multiply ([1-9]\d{0,18}) by ([1-9]\d{0,18}) and then divide by ([1-9]\d{0,18})",
    re.I | re.ASCII)
_IDENTITY_TASK = re.compile(
    rf"multiply ([1-9]\d{{0,38}})(?: \((?:number|count) of (?:{_HEAD} )?{_HEAD}\))? by 1"
    rf"(?: \((?:price|cost|value) of each (?:{_HEAD} )?{_HEAD}\))?", re.I | re.ASCII)
_RELATIVE_TASK = re.compile(
    rf"add the {_SUBTOTAL} (?:of|for) the {_OBJECT}, which is", re.I | re.ASCII)
_FIND_TASK = re.compile(rf"find the {_SUBTOTAL} (?:from|of|for) (?:the )?{_OBJECT}", re.I | re.ASCII)
_CHAIN_LABEL = re.compile(
    rf"(?:daily|weekly|monthly|yearly)[ _](?:{_UNIT}|{_SUBTOTAL})|total_(?:{_UNIT}|{_SUBTOTAL})_(?:daily|weekly|monthly|yearly)|"
    rf"(?:total|remaining|combined)[ _](?:spent|earned|paid|{_SUBTOTAL}|{_UNIT})|"
    rf"[a-z]{{2,24}}['’]s\s+(?:contribution|share|{_SUBTOTAL}|number of {_HEAD})", re.I | re.ASCII,
)
_COUNT_LABEL = re.compile(
    r"(?:(?:other|remaining|additional)\s+|(?:[a-z]+\s+)?[a-z]+['’]s\s+)"
    r"(?:people|children|adults|students|worms|eggs|tickets)", re.I | re.ASCII,
)


def _strip_annotation(match):
    label = match[1]
    if _REPUDIATION.search(label) or _UNFINISHED.search(label) or _ATTACHED_UNIT.match(label):
        return match[0]
    if (re.fullmatch(rf"(?:first|last|following|next) {_WORDS} (?:days|weeks|months|years)", label, re.I)
            or re.fullmatch(rf"[a-z]+['’]s {_HEAD}", label, re.I) and _neutral_prose(label)
            and not _ATTACHED_UNIT.fullmatch(label.split()[-1])):
        return ""
    # Parallel proper names annotate counts only when every operand is
    # annotated. A single parenthesis remains a potential function/unit.
    names = re.findall(r"\(([A-Z][a-z]{2,23})\)", match.string)
    if (len(names) > 1 and label in names and len(names) == len(grounded_numbers(match.string))
            and all(_neutral_prose(n) and n.lower() not in _RESERVED
                    and not quantity_unit(n) for n in names)):
        return ""
    # In a count, a single named person may be paired with an explicitly
    # labelled group. Capitalization alone doesn't make a word an annotation.
    person = (re.fullmatch(r"[A-Z][a-z]{2,23}", label)
              and any(_COUNT_LABEL.fullmatch(other[1]) for other in _ANNOTATION.finditer(match.string))
              and label.lower() not in _CARDINALS
              and label.lower() not in {"sqrt", "squared", "cubed", "million", "billion", "thousand",
                                        "hundred", "each", "per", "times", "minus", "plus", "negative"})
    return "" if _COUNT_LABEL.fullmatch(label) or person or re.fullmatch(
        r"cost|price|profit|income|revenue", label, re.I) else match[0]


def _rate_expansion(lhs, middle, environment):
    """Allow elision only in a restatement of the same typed binary work.

    Match individual operands, including order for division. The original
    quantities still have to balance the final displayed result.
    """
    try:
        source, copy = (_Parser(s.strip(), environment=environment) for s in (lhs, middle))
    except ValueError:
        return False
    if len(source.tokens) != 4 or len(copy.tokens) != 4:
        return False
    a, op, b, _ = source.tokens
    x, symbol, y, _ = copy.tokens
    if (op not in ("*", "/") or symbol != op or not all(isinstance(t, _Value) for t in (a, b, x, y))
            or not a.unit or not b.unit or not (_has_rate(a.unit) or _has_rate(b.unit))):
        return False

    def same(t, u):
        return (t.n == u.n and t.subtype == u.subtype and
                (not u.unit or t.unit == u.unit or
                 _has_rate(t.unit) and t.unit.name.partition("/")[0] == u.unit.name))

    return same(a, x) and same(b, y) or op == "*" and same(a, y) and same(b, x)


def _local_counts(lhs, environment):
    """A repeated head can define a local count or a cancelling denominator."""
    if group := re.fullmatch(rf"{_NUMBER} ({_HEAD}) [*×] {_NUMBER} {_UNIT}/\1", lhs, re.I | re.ASCII):
        word = group[1].lower()
        if not quantity_unit(word, environment) and not _MEASURE.fullmatch(word):
            return QuantityEnvironment(environment.facts, environment.aliases + ((word, word),))
    return environment


def _check(text, start, end, lhs, rhs, approximate=False, narration=None, *, environment=None, problem=""):
    record = dict(start=start, end=end, span_text=text[start:end],
                  numeric_end=end, unit_end=end, rate_end=end, clause_end=end,
                  lhs_val=None, rhs_val=None, lhs_unit=None, rhs_unit=None,
                  has_operation=False, has_nontrivial_operation=False,
                  canonical_sig=None, operands=[], rhs_is_literal=False,
                  status="unknown", reason="unsupported_syntax")
    if (not lhs or max(len(lhs), len(rhs)) > 256
            or _unsafe_prefix(text, start, environment, work=(lhs, rhs, problem))):
        return record
    # Annotations are parser input only. Never reconstruct evidence or its
    # offsets from normalized tokens.
    lhs = _ANNOTATION.sub(_strip_annotation, lhs)
    if root := re.fullmatch(rf"√({_NUMBER})", lhs):
        lhs = f"sqrt({root[1]})"
    if environment and "/" in lhs:
        environment = _local_counts(lhs, environment)
    qualified = _QUALIFIED_COUNT.fullmatch(rhs)
    if qualified and environment:
        aliases = _count_aliases(rhs, _FACT_AMOUNT.finditer(rhs))
        if aliases and not quantity_unit(rhs.split()[1], environment):
            environment = QuantityEnvironment(environment.facts, environment.aliases + aliases)
    quantity = environment.pattern(_RHS_QUANTITY) if environment else _RHS_QUANTITY
    literal = quantity.fullmatch(rhs) if text.endswith(rhs, start, end) else None
    # An untyped count may have a compound display label. Never turn
    # these two free nouns into unit evidence or discard a measured suffix.
    compound = not literal and re.fullmatch(rf"({_NUMBER}) ({_HEAD}) ({_HEAD}s)", rhs, re.I | re.ASCII)
    if compound and not any(quantity_unit(word, environment) or _MEASURE.fullmatch(word)
                            or not _neutral_prose(word) for word in compound.groups()[1:]):
        literal = quantity.fullmatch(compound[1])
        record["display_only"] = True
    area_label = False
    if literal:
        tail = literal["tail"] or ""
        area_label = tail.lower().startswith("square ")
        if (_REPUDIATION.search(tail) or _UNSAFE_DESCRIPTION.search(tail)
                or tail.lower().startswith("to ") and (
                    not literal["unit"] or quantity_unit(tail[3:], environment) or _MEASURE.fullmatch(tail[3:]))
                or tail.lower().startswith("of ") and (
                    not re.fullmatch("cups?", literal["unit"] or "", re.I) or literal["rate"]
                    or _ATTACHED_UNIT.fullmatch(tail.split()[1]))
                or area_label and (literal["unit"] or literal["rate"]
                                   or _ATTACHED_UNIT.fullmatch(tail.split()[1]))):
            return record
        offset = end - len(rhs)
        numeric_end = offset + literal.end("number")
        unit_end = offset + literal.end("unit") if literal["unit"] else numeric_end
        rate_end = offset + literal.end("rate") if literal["rate"] else unit_end
        rhs = rhs[:rate_end - offset]
    try:
        if isinstance(narration, _Action) and narration.written:
            if not _rate_expansion(narration.written, lhs, environment):
                return record
            # A scalar restatement may omit all labels. If a result unit
            # is shown, compare it against the complete narrated product.
            if literal and (literal["unit"] or literal["rate"] or "$" in rhs):
                lhs = narration.written
        left = _Parser(lhs, environment=environment)
        right = _Parser(rhs, environment=environment)
        # In a percentage expansion both sides can be scalar expressions.
        # Do not restore a contextual rate on just the percentage side.
        scalar = ("*" in right.tokens and "*" in left.tokens and
                  {t.unit.name for parser in (left, right) for t in parser.tokens
                   if isinstance(t, _Value) and t.unit} == {"percent"})
        a, b = left.parse(scalar=scalar), right.parse(scalar=scalar)
        if compound and (a.unit or left.has_named_unit or left.has_letter_unit):
            return record
        if narration is False or (narration and not _matches_narration(narration, left, b)):
            # A bad instruction cannot certify a step, even when a later
            # equality happens to be true. Keep a demonstrably false link.
            if right.operations and narration is not False:
                status, reason = _compare(a, b, left, right, approximate)
                if status == "contradicted":
                    record.update(status=status, reason=reason)
            return record
        if isinstance(narration, _Action) or getattr(narration, "re", None) is _NARRATION:
            record["matched_narration"] = True
            if isinstance(narration, _Action) and narration.duration and (
                    narration.op == "+" or environment and narration.duration in environment.facts):
                record["_duration"] = narration.duration
        if literal:
            # Use the short numeric anchor for an untyped calculation. Compare
            # all typed quantities before accepting any of its source spans.
            typed = a.unit or literal["rate"] or (b.unit and b.unit.name == "percent")
            anchor = rate_end if typed else numeric_end
            record.update(end=anchor, span_text=text[start:anchor], numeric_end=numeric_end,
                          unit_end=unit_end, rate_end=rate_end)
        status, reason = _compare(a, b, left, right, approximate, display_count=bool(qualified))
        # A unitless product may display an area or a periodic total. Check
        # the arithmetic, but never infer a dimension from the RHS alone.
        periodic = (literal and literal["unit"] and literal["rate"]
                    and re.fullmatch(r"a (?:day|week|month|year)", literal["rate"], re.I)
                    and b.unit and b.unit.name.split("/")[0] in {"hours", "minutes", "days"})
        if area_label or periodic and reason == "missing_rate":
            if a.unit or left.node.func != Mul or left.has_named_unit or left.has_letter_unit:
                return record
            if periodic:
                status, reason = ("verified", "exact") if a.n == b.n else ("contradicted", "unequal_values")
            record["display_only"] = True
        record.update(left.proof(right))
        conversion = a.unit != b.unit and (
            (a.unit and b.unit) or (a.unit or b.unit).name == "percent")
        # Return the units and numbers as displayed (including percentage
        # points), never the hidden base-unit values used for comparison.
        record.update(status=status, reason=reason,
                      lhs_val=str(_displayed(a)), rhs_val=str(_displayed(b)),
                      lhs_unit=a.unit.name if a.unit else None,
                      rhs_unit=b.unit.name if b.unit else None,
                      canonical_sig=_signature(left.node),
                      operands=list(_operands(left.node)), rhs_is_literal=right.operations == 0,
                      has_operation=bool(left.operations or right.operations or conversion),
                      has_nontrivial_operation=bool(left.nontrivial or right.nontrivial or conversion))
    except (ValueError, ArithmeticError):
        pass  # Unsupported syntax or undefined operation. Never evidence of error.
    return record


# Only recognized discourse markers may precede the formula. In particular, do
# not salvage the trailing constants from an unsupported variable or function.
_LEAD = re.compile(
    r"^(?:in this case, |step\s*\d+\s*[:.)-]\s*|\d+\)\s+(?=[0-9$])|"
    r"(?:first|second|third|next|finally|and|then|so|thus|therefore|hence|yes|this means|as you said|"
    r"this (?:equals|is equal to)|bottom|since|try|use|compute|calculate|consider|(?:this|which) (?:is|gives (?:me|us))|"
    r"(?:he|she|they|we|i) (?:used|had|can (?:make|buy|get|sell))|"
    r"(?:i|we) (?:will|need to) (?:calculate|compute|recalculate)|"
    r"i (?:got|get|have|calculated?|computed|counted|used|did)|we (?:get|have)|"
    r"(?:the )?(?:sum|product|total|cost|result|answer)(?: is)?)\b[:,\s]*)+",
    re.I | re.ASCII,
)
_CUT = re.compile(
    r"[\r\n;]|!(?!=)|\.(?=\s|$)|(?<=\?)(?=\s+\S)|<<|>>|"
    r",\s+(?=(?:I|we) will (?:add|subtract|divide|multiply)\b(?![^.;\n]*:))|"
    rf",\s*(?={_CHECK_TAG.pattern})|"
    r"(?:,\s*)?\b(?:and then|and so|and finally|then|so(?!\s+far\b)|therefore|because|since)\b,?|"
    r"(?:,\s+)?\b(?:and|but)\s+(?:i\s+)?(?=(?:add|subtract|multipl|divid))", re.I | re.ASCII)
_TASK_PREFIX = (
    r"(?:(?:now\s+)?(?:i|we)(?:['’]ll|\s+(?:will(?: now)?|can|(?:first\s+|just\s+)?need\s+to))?\s+|let me\s+)?"
)
_FOCUS = (
    rf"{_SUBTOTAL}(?:\s+(?:of|for|from)\s+(?:the\s+)?{_OBJECT})?|"
    rf"(?:hours?|time|distance)(?:\s+(?:driven|spent|traveled))?\s+in\s+{_NUMBER}\s+(?:days?|hours?|weeks?)"
)
_PROSE_INTRO = re.compile(
    rf"(?:step|problem)\s*\d+|(?:i|we)\s+will\s+use\s+{_AMOUNT}|"
    rf"{_TASK_PREFIX}(?:(?:recheck|recalculate|redo|try again)(?:\s+it)?|"
    rf"(?:find(?: out)?|calculate|compute|determine)(?:\s+(?:(?:the\s+)?(?:total\s+)?(?:{_FOCUS})|"
    rf"how\s+(?:many|much)(?:\s+(?:{_UNIT}|{_OBJECT}))?))?)(?:\.{{3}}|…)?",
    re.I | re.ASCII,
)
_DIMENSION_INTRO = re.compile(
    rf"the\s+area\s+of\s+(?:the\s+)?(?P<count>{_WORDS}|{_INTEGER})\s+"
    rf"(?P<width>{_NUMBER})-(?:foot|ft)\s+(?:wide|tall|high)\s+{_HEAD}\s+is\s+",
    re.I | re.ASCII,
)
_REPUDIATION = re.compile(
    rf"\b(?:{_NEGATED_AUX}|cannot|not|never|no|avoid|ignore|reject|discard|disregard|doubt|wrong|incorrect|"
    r"false|invalid|mistake|error|deny|dispute|retract(?:ed)?)\b", re.I | re.ASCII,
)
_NUMERIC_COLON = re.compile(r"\d\s*:\s*(?=[\d$.(+−-])")
_NUMBERED_INTRO = re.compile(r"\b(?:(?:step|problem)\s*\d+|(?:i|we)\s+will\s+use\s+\d+):\s+$", re.I | re.ASCII)
# Only split between two relations. A trailing comma still belongs to the RHS.
_SIDE_SPLIT = re.compile(r"\band\b|,\s+(?:and\s+)?", re.I | re.ASCII)
_VERB_OPS = {
    word: op
    for op, forms in (("+", "add added adding"), ("-", "subtract subtracted subtracting"),
                      ("*", "multiply multiplied multiplying"), ("/", "divide divided dividing"))
    for word in forms.split()
}
_NAMED_OPERAND = (
    rf"the {_HEAD} (?:costs|fees|expenses)|the (?:total )?amount spent|"
    rf"(?:(?:the|this|her|his|[a-z]{{2,24}}['’]s)\s+)?"
    rf"(?:(?:original|total|remaining|current|initial|monthly)\s+)?"
    rf"(?:{_SUBTOTAL}|distance|time|speed|rate|demand|supply|growth|money|refund|savings|result)"
    rf"(?: (?:per (?:{_HEAD}|{_UNIT})|of {_HEAD}(?: {_HEAD} (?:did|does))?))?|that|"
    rf"the {_UNIT} (?:driven|sold|earned|spent|bought) on {_DAY}|[a-z]{{2,24}}['’]s total {_HEAD}"
)
_NARRATION = re.compile(
    rf"{_TASK_PREFIX}(?P<verb>{'|'.join(_VERB_OPS)})"
    rf"(?:\s+(?:them|these(?: numbers)?)|\s+(?P<a>{_OPERAND}|{_NAMED_OPERAND})"
    rf"(?:\s+(?P<join>and|to|from|by)\s+(?P<b>{_OPERAND}|{_NAMED_OPERAND}))?)?"
    r"(?:\.{3}|…)?", re.I | re.ASCII,
)
_INLINE_ACTION = re.compile(
    rf"(?:to find the (?:combined )?sum, (?=(?:i|we)(?:['’]ll| will) add\b))?"
    rf"(?:i|we)(?:['’]ll| will)?\s+(?P<verb>{'|'.join(_VERB_OPS)})\s+(?=[\d$.(])", re.I | re.ASCII,
)
_JOINS = {"+": ("and", "to"), "-": ("from",), "*": ("and", "by"), "/": ("by",)}
_VERBAL_OPERATION = re.compile(
    rf"\b(?P<verb>{'|'.join(_VERB_OPS)})\s+(?P<a>{_OPERAND})\s+(?P<join>and|to|from|by)\s+"
    rf"(?P<b>{_OPERAND})(?!\w|[.,]\d)", re.I | re.ASCII,
)
_VERBAL = re.compile(_VERBAL_OPERATION.pattern + rf"\s+(?:{_VERBAL_RESULT})\s+(?P<c>{_OPERAND})$",
                     re.I | re.ASCII)
_SELF_CHECK = re.compile(
    r"if i " + _VERBAL_OPERATION.pattern + rf", i (?:get|got) (?P<c>{_NUMBER}), which is (?:correct|right)",
    re.I | re.ASCII)
# A goal names the purpose of an operation. A numeric complement states
# its result. Both are executable plans, only the latter is an equation.
_PURPOSE = re.compile(
    r"to\s+get\s+(?:the|your|my)\s+"
    r"(?:(?P<target>(?:final\s+)?answer|final\s+result|requested\s+quantity)|"
    r"(?:result|sum|product|difference|quotient|total(?:\s+number)?|number|cost)"
    rf"(?:\s+of\s+(?:{_UNIT}|[a-z]-{_HEAD}|{_OBJECT})"
    r"(?:\s+(?:sold|bought|earned|needed))?)?)\s*(?=[.!?;\n]|$)", re.I | re.ASCII,
)
_UNIT_SLASH = re.compile(rf"(?<![a-z_]){_UNIT}\s*/\s*(?={_UNIT})", re.I | re.ASCII)
_TUTOR_RESTART = re.compile(
    r"(?:,(?!\d)\s*(?:(?:but|instead)\b[,\s]*)?|\b(?:but|instead)[,\s]+)"
    r"(?:please\s+)?(?:(?:try|use|compute|calculate|consider)\s+)?"
    rf"(?=[\d$(]|(?:{'|'.join(_VERB_OPS)})\b)", re.I | re.ASCII,
)


def _relation_context(link):
    """Don't read 'Jane gives' or 'five minutes to get home' as arithmetic."""
    if not (link["bare_is"] or link["to_get"] or link["gives"]):
        return True
    if link["to_get"] and link[0].lower().startswith("to"):
        goal = link.string[link.end():].strip().rstrip(".!?")
        if _PURPOSE.match(link.string, link.start()) or (
                re.fullmatch(r"the (?:[a-z]+ (?:when|of|for|from|in)|total) [a-z'’ -]+", goal, re.I)
                and _neutral_prose(goal) and not _ACTION_WORD.search(goal)):
            return False
    if link["gives"] and re.fullmatch(
            rf"\s+the {_MEASURE_NAME}[.!]?", link.string[link.end():], re.I | re.ASCII):
        return False
    left = link.string[max(0, link.start() - 256):link.start()].rstrip()
    if "/" in left:
        left = _UNIT_SLASH.sub(" ", left)
    if '"' in left and not re.search(r"[=≈→⇒+*/×÷−^]", left):
        left = re.sub(r'"[^"]*"', " ", left)
    if (_GIVES_LEFT if link["gives"] else _ARITHMETIC_LEFT).search(left):
        return True
    verbal = _VERBAL_OPERATION.search(left)
    return verbal is not None and verbal.end() == len(left)


def _verbal_expression(match):
    op = _VERB_OPS.get(match["verb"].casefold())
    if op is None or match["join"].casefold() not in _JOINS[op]:
        return None
    a, b = match["a"], match["b"]
    if op == "-":
        a, b = b, a
    return _WORD_NUMBER.sub(lambda m: str(_cardinal(m[0])), f"{a} {op} {b}")


@dataclass(frozen=True)
class _Expression:
    signature: str


@dataclass(frozen=True)
class _Action:
    op: str
    operands: tuple
    arity: int = 0
    duration: Optional[QuantityFact] = None
    written: str = ""
    rate_unit: str = ""


def _flat_signature(op, operands):
    return _NODES[op].__name__ + "(" + ",".join(sorted(operands)) + ")"


def _matches_narration(frame, left, result):
    """Require the named operation and its stated inputs in the following work."""
    if isinstance(frame, _Expression):
        return _signature(left.node) == frame.signature
    if isinstance(frame, tuple):
        return all(_matches_narration(part, left, result) for part in frame)
    if isinstance(frame, _Action):
        if left.node.func != _NODES[frame.op]:
            return False
        if frame.rate_unit:
            bound = left.bind() or left
            if not any(isinstance(t, _Value) and t.unit and t.unit.name == frame.rate_unit
                       for t in bound.tokens):
                return False
        remaining = list(_operands(left.node))
        if frame.arity and (len(remaining) != frame.arity or frame.op in ("+", "*")
                            and _signature(left.node) != _flat_signature(frame.op, remaining)):
            return False
        for index, value in frame.operands:
            if value not in remaining:
                return False
            if index is not None and str(left.node.args[index]) != value:
                return False
            remaining.remove(value)
        return True
    if frame.re is _DIMENSION_INTRO:
        # Only one dimension is stated. The other factor may differ.
        factors = tuple((None, _scalar_value(frame[k])) for k in ("count", "width"))
        return (result.unit is not None and result.unit.name == "sq_ft"
                and _matches_narration(_Action("*", factors, 3), left, result))
    if frame.re is _GIVEN_PRODUCT:
        unit = quantity_unit(frame["unit"]) if frame["unit"] else "dollars"
        factors = (_scalar_value(frame["value"]), _scalar_value(frame["count"] or frame["periods"]))
        return (all(not u or u.name == unit for u in (left.value.unit, result.unit))
                and _matches_narration(_Action("*", tuple((None, v) for v in factors), 2), left, result))
    if frame.re is _AREA_COUNT:
        count = _scalar_value(frame["count"])
        return (result.unit is not None and result.unit.name == "sq_ft"
                and _matches_narration(_Action("*", ((None, count),), 2), left, result))
    if frame.re is _TIME_FRAME:
        n, time = _scalar_value(frame["n"]), quantity_unit(frame["time"])
        if time == "weeks" and n not in _operands(left.node):
            n, time = str(7 * Rational(n)), "days"
        # A written duration cannot relabel an already grounded factor.
        bound = left.bind() or left
        return (left.node.func == Mul and any(
            isinstance(t, _Value) and str(t.n) == n and (not t.unit or t.unit.name == time)
            for t in bound.tokens))
    if frame.re is _QUANTITY_FRAME:
        # A count label can veto an incompatible reading, never supply one.
        unit = quantity_unit(frame["noun"], left.environment)
        bound = left.bind()
        return not unit or all(not actual or actual.name == unit
                               for actual in (left.value.unit, result.unit, bound and bound.value.unit))
    op = _VERB_OPS[frame["verb"].lower()]
    if left.node.func != _NODES[op]:
        return False
    if frame.re is _INLINE_ACTION or not frame["a"]:
        return True
    if frame["join"] and frame["join"].lower() not in _JOINS[op]:
        return False
    operands = [frame["a"], frame["b"]]
    if op == "-":
        operands.reverse()
    remaining = list(_operands(left.node))
    partial = False
    for index, token in enumerate(operands):
        if not token or re.fullmatch(_NAMED_OPERAND, token, re.I | re.ASCII):
            partial = True
            continue
        literal = _WORD_NUMBER.sub(lambda m: str(_cardinal(m[0])), token)
        quantity = _Parser(literal).parse()
        value = str(_displayed(quantity))
        if value not in remaining or (op in ("-", "/") and str(left.node.args[index]) != value):
            return False
        if quantity.unit and any(isinstance(t, _Value) and t.unit and _displayed(t) == _displayed(quantity)
                                 and t.unit != quantity.unit for t in left.tokens):
            return False
        remaining.remove(value)
    return partial or not remaining


_ACTION_WORD = re.compile(rf"\b(?:{'|'.join(_VERB_OPS)})\b", re.I | re.ASCII)
_MEASURE_NAME = (rf"(?:{_SUBTOTAL}|area|height|length|width|distance|speed|time|rate|"
                 r"sales|wage|demand|supply|discount|growth|production|calculation|equation|answer|result)")
# Context numbers have explicit grammatical roles. Never cut at an
# arbitrary comma or search backwards for the last plausible subject.
_PERSON = rf"(?:s?he|they|{_HEAD})"
_NEEDS = rf"{_PERSON} needs? to {_HEAD}(?: tonight| today)?"
_QUANTITY_FRAME = re.compile(
    rf"(?:this means )?(?:that )?(?:the )?(?:(?:total|remaining|original) )?(?P<measure>{_MEASURE_NAME})"
    rf"(?: of (?:one |the )?(?:{_HEAD} )?(?P<noun>{_HEAD})"
    rf"(?: (?:[a-z]{{3,20}}ed on {_DAY}|{_PERSON} (?:has|have)(?: left)?|{_NEEDS}))?"
    rf"| {_NEEDS}| for the {_INTEGER} {_HEAD} to {_HEAD}) (?:is|are|was|were|equals)",
    re.I | re.ASCII)
_PARTITION = re.compile(
    rf"there are (?P<total>{_INTEGER}) (?P<noun>{_HEAD}) in total and (?P<part>{_INTEGER}) are {_HEAD}, "
    rf"the number of {_HEAD} (?P=noun) is\s+", re.I | re.ASCII)
_UNSAFE_DESCRIPTION = re.compile(
    r"\b(?:friends?|teachers?|tutors?|someone|says?|said|told|claims?|claimed|reported|"
    r"thinks?|believes?|may|might|could|would|possibly|supposed(?:ly)?|assume|half|twice|"
    r"double[ds]?|triple[ds]?|quarter|fraction|percent|plus|minus|times)\b", re.I | re.ASCII)
_GOAL_LEAD = re.compile(
    rf"^to (?:do this|find(?: out)? (?:{_HEAD}['’]s {_MEASURE_NAME}|"
    rf"how much money {_PERSON} has left|"
    rf"the (?:total )?(?:number of {_OBJECT}(?: {_HEAD} needs)?|{_MEASURE_NAME})|"
    rf"how (?:many|much) {_HEAD} (?:still )?(?P<passive>needs? to be) [a-z]{{3,20}}ed)), ", re.I | re.ASCII)
_DESCRIPTION = re.compile(
    rf"the amount of {_HEAD} the {_HEAD} will {_HEAD} in one (?:day|week|month|year) is|"
    r"together they (?:did|are contributing)|"
    rf"(?:the|my|their|[a-z]{{2,24}}['’]s) (?:(?:original|final|total|correct|combined|"
    rf"remaining|initial|current|hourly|discounted) )?{_MEASURE_NAME}"
    rf"(?: (?:of|for|on|from) (?:the |each )?{_OBJECT}(?: (?:needed|available|sold))?"
    rf"| in {_UNIT}| for each of these days)? (?:is|are|should be)|"
    rf"(?:daily|weekly|monthly) sales are|"
    rf"(?:\.{{3}}|(?:first|now|next|finally), )?{_TASK_PREFIX}convert {_UNIT} to {_UNIT}|"
    rf"total {_MEASURE_NAME}|find the subtotal|i should have done|"
    rf"{_DAY}['’]s (?:total|increase) is|"
    rf"for the (?:first|second|third) {_HEAD}, i already got|"
    rf"(?:for the {_OBJECT}, )?i (?:already have|need to (?:recalculate|find)) "
    rf"the {_SUBTOTAL}(?: from (?:the )?{_OBJECT})?|"
    r"(?:he|she) (?:has|(?:would have )?earned)|they (?:have|earned|work)|this (?:is|will be)|"
    rf"the (?:correct operation|next step) is|the (?:total )?area of the (?:first|second) type of {_HEAD} is|"
    rf"the (?:total )?time spent going (?:up|down)(?: and down the {_HEAD})? is|"
    r"(?:i will calculate (?:this|it step by step)|let me try it again)|"
    rf"you (?:got|(?:correctly )?calculated(?: the {_OBJECT} from the {_OBJECT})?)|"
    rf"you correctly found the (?:selling )?{_MEASURE_NAME} for\s+one\s+{_HEAD}|"
    rf"you correctly calculated the (?:{_HEAD} )?{_MEASURE_NAME} for one {_HEAD}|"
    r"your calculation for the (?:first|second) half is (?:correct|right)|"
    r"(?:in your previous message, )?you (?:wrote|stated that|mentioned that)|"
    rf"(?:and )?your (?:calculation|work|arithmetic)(?: for the (?:total )?{_OBJECT})? "
    r"is (?:correct|right|spot on)|"
    r"let['’]s (?:verify that calculation|do the addition)",
    re.I | re.ASCII,
)
# Context counts belong to the subordinate clause, not to the operation.
# Keep the object of subtraction the same on both sides of 'from'.
_CAPACITY = re.compile(
    rf"(?:to find out how many {_HEAD} {_HEAD} still needs to {_HEAD}, )?"
    rf"{_TASK_PREFIX}subtract the number of (?P<items>{_HEAD}) the (?:(?P<n>{_INTEGER})|existing) "
    rf"(?P<groups>{_HEAD}) can hold from the total number of (?P=items)"
    rf"(?: {_NEEDS})?", re.I | re.ASCII)
_DURATION = re.compile(
    rf"{_TASK_PREFIX}multiply (?:the number of {_HEAD} {_HEAD} did per {_HEAD}|"
    rf"(?:the|this|her|his) rate) by the (?:number of )?(?:time|minutes|hours|days)"
    rf"(?: {_HEAD} (?:exercised|took to do (?P<n>{_INTEGER}) (?P<items>{_HEAD})))?"
    rf", which is (?P<duration>{_NUMBER}) (?:minutes?|hours?|days?)", re.I | re.ASCII)
_RATE_CONTEXT = re.compile(
    rf"we know (?P<peer>{_HEAD}) took (?P<duration>{_NUMBER}) (?P<time>minutes|hours|days) "
    rf"to do (?P<count>{_NUMBER}) (?P<items>{_HEAD}), and (?:s?he|they) did (?P<base>{_NUMBER}) "
    rf"(?P=items) per (?P<period>minute|hour|day), {_TASK_PREFIX}find {_HEAD}['’]s rate "
    rf"by adding (?P<delta>{_NUMBER}) to (?P=peer)['’]s rate", re.I | re.ASCII)
_GIVEN_PRODUCT = re.compile(
    rf"the (?P<label>(?:selling )?price|distance) for one (?P<item>{_HEAD}) is (?P<value>{_AMOUNT})"
    rf"(?:, the (?P=label) for (?P<count>{_WORDS}|{_INTEGER}) (?P=item)s|"
    rf" (?P<unit>{_UNIT}) and there are (?P<periods>{_INTEGER}) (?P=item)s, the total (?P=label)) is\s+",
    re.I | re.ASCII)
_AREA_COUNT = re.compile(
    rf"there are (?P<count>{_WORDS}|{_INTEGER}) (?P<items>{_HEAD}) in the (?P<place>(?:{_HEAD} )?{_HEAD}), "
    rf"the total area of the (?P=items) in the (?P=place) is\s+", re.I | re.ASCII)
_TIME_FRAME = re.compile(
    rf"in (?P<n>{_INTEGER}|{_WORDS}) (?P<time>minutes?|hours?|days?|weeks?), "
    rf"(?:the )?{_PERSON} (?:did|will {_HEAD})\s+(?=[\d(])", re.I | re.ASCII)
_DAY_CHANGE = re.compile(
    rf"{_DAY}['’]s sales are (?P<delta>{_NUMBER}) more than {_DAY}['’]s sales, so "
    rf"(?P<task>{_TASK_PREFIX}add (?P=delta) to {_NUMBER})", re.I | re.ASCII)
_EARNED = re.compile(
    rf"(?P<person>he|she|they) (?:worked|[a-z]{{2,16}}ed the {_HEAD}) for (?P<duration>\d{{1,18}}) "
    r"(?:days?|hours?|weeks?), (?P=person) earned\s+", re.I | re.ASCII)
_TRANSFER = re.compile(
    rf"(?P<person>he|she) (?:gave (?:him|her|them)|spent|paid) (?P<cost>{_AMOUNT})"
    rf"(?:, and now (?P=person) has| on {_HEAD}, leaving (?:him|her) with)\s+", re.I | re.ASCII)
_DIFFERENCE = re.compile(
    rf"the (?:final )?{_MEASURE_NAME}(?: for the {_OBJECT})? is the (?:original )?{_MEASURE_NAME} "
    rf"minus the {_MEASURE_NAME}, which is\s+", re.I | re.ASCII)
_COMPARISON = re.compile(
    rf"(?P<subject>{_HEAD}) (?P<verb>did|does|made|sold|has|had) (?P<delta>{_INTEGER}) more "
    rf"(?P<unit>{_HEAD}(?: per {_HEAD})?) than (?P<peer>{_HEAD}), and (?P=peer) (?P=verb) "
    rf"(?P<base>{_INTEGER}) (?P=unit), (?P=subject) (?P=verb)\s+", re.I | re.ASCII)
_UNIT_GROUP = re.compile(
    rf"each (?P<group>{_HEAD}) (?:will |can )?(?:hold|has|contains?) (?P<n>{_INTEGER}) "
    rf"(?P<item>{_HEAD}), (?P<task>.+)", re.I | re.ASCII)
_FRAME_LINK = re.compile(
    r"\b(?:is|are|was|were|as|a total of|that|that['’]s|already did|did|has|have|work|have done|earned|will be|contributing|"
    r"eats|hold|holds|calculated|computed|equals|means|wrote|used|got|should be)\s+"
    r"(?=[(\\$.\d+−-])", re.I | re.ASCII,
)
_COMMENT = re.compile(
    r"(?:,?\s+(?:which\s+)?is\s+(?:exactly\s+)?(?:correct|right)|"
    r"\s+are\s+needed\s+in\s+total|,?\s+(?:right|correct)\?)$", re.I | re.ASCII,
)
_ATTRIBUTION = re.compile(
    r"\x60|\b(?:i should have done|would have|your calculation|you (?:mentioned|stated))\b|"
    r"\b(?:you|they|he|she|the (?:student|teacher|tutor)|(?:my|your) (?:teacher|tutor))\s+"
    r"(?:(?:already|correctly|just)\s+)*(?:wrote|said|says|told|calculated|did(?! (?:together|by|to find)\b)|got|added|used|found|"
    r"computed|suggested|gave|figured out|showed)|\b(?:as you|according to|copied|quoted|"
    r"(?:your|[a-z]+['’]s) (?:work|result|answer|calculation|solution)|suppose|if|assume|what if)\b|[\"“”]", re.I | re.ASCII,
)
_REPORTED = re.compile(
    r"\b(?:friend|teacher|tutor|someone|somebody)\s+(?:said|says|told|claims?|wrote|calculated|suggested)\b",
    re.I | re.ASCII)
_RETRACTION = re.compile(
    r"\b(?:i retract|(?:disregard|ignore|discard|scratch)\s+"
    r"(?:(?:everything|all(?:\s+of\s+the)?(?:\s+(?:work|steps))?)\s+)?"
    r"(?:above|earlier|before|previously)|(?:disregard|discard|ignore|forget|retract|withdraw|reject|scratch)\s+"
    r"(?:that|this|it|my\b|the\b)|take (?:that|it) back|"
    rf"{_WORK_VERDICT}(?:wrong|incorrect|invalid|false|a\s+mistake|not (?:correct|right|valid)))\b",
    re.I | re.ASCII,
)


def _description(prefix):
    """A frame cannot hide an operator, variable assignment or numeric prefix."""
    if _QUANTITY_FRAME.fullmatch(prefix):
        return _safe_subject(prefix)
    return bool(_DESCRIPTION.fullmatch(prefix) and
                (not _UNSAFE_DESCRIPTION.search(prefix) or _ATTRIBUTION.search(prefix)))


def _safe_subject(prefix):
    return not any(pattern.search(prefix) for pattern in (
        _REPUDIATION, _ATTRIBUTION, _UNFINISHED, _UNSAFE_DESCRIPTION, _ACTION_WORD, _NAMED_ACTION))


# Treat context, operands and purpose as different grammatical roles. Only
# operand slots may introduce numbers into an operation constraint.
_PROSE_HAZARD = re.compile(
    rf"\b(?:{_MATH_WORD}|pi|over|under|power|retract|got|gets?|found|said|told|wrote|"
    r"gave|answer|suppose|assuming|if|unless|whether|maybe|perhaps|probably|guess|"
    r"equal(?:s|led)?|instead|except|but|negative|plus|minus|times|divided by|"
    r"unsure|uncertain|unfinished|think|withdraw|suggested|according|result of|stuck|incomplete|wait|quit|whether|allegedly|asked|reported)\b|"
    r"(?<![\w'’])(?!(?:a|i)\b)[a-z]\b", re.I | re.ASCII)
_GROUP_SIZE = re.compile(
    rf"(?:the [a-z ]+?|each [a-z]+) (?:will |can )?(?:hold|contains?|has) "
    rf"(?P<size>{_NUMBER}) {_HEAD}(?: each)?, ", re.I | re.ASCII)
_CONTEXT_COUNT = re.compile(
    rf"\b(?:in|during|after|for|by|of|of making|with|the|those|these|all|first|last|following) "
    rf"(?:the |these |those )?(?:first |last |following )?(?:{_WORDS}|{_NUMBER}) (?=[a-z])", re.I | re.ASCII)
_PERIOD = re.compile(r"\b(?:hourly|daily|weekly|monthly|yearly|first half|second half|"
                     r"number of times|how many times|value of (?:(?:one|a) )?quarter)\b(?= [a-z(]|$)", re.I)
_TASK_END = re.compile(r" (?:to (?:find|calculate|determine|get) (?:the |how |out |half of )|"
                       r"in order to )", re.I)


def _neutral_prose(phrase):
    # Mask only grammatical modifiers and lexical hyphens. In particular,
    # neither a numeric result nor an operator may vanish with its subject.
    phrase = _PERIOD.sub(" ", phrase)
    phrase = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", phrase, flags=re.I)
    return (not any(p.search(phrase) for p in (_PROSE_HAZARD, _REPUDIATION, _ATTRIBUTION, _UNSAFE_DESCRIPTION))
            and re.fullmatch(r"[a-z'’, ]*", phrase, re.I | re.ASCII)
            and not _WORD_NUMBER.search(phrase))


def _prose_frame(prefix, *, inline=False, environment=None):
    """Recognize a subject or a single task, retaining its explicit inputs."""
    if inline:
        # "So far" qualifies the subtotal, never the final submission.
        prefix = re.sub(r" so far(?= (?:is|are)$)", "", prefix, flags=re.I)
    prefix = _ITEM_QUALIFIER.sub(lambda m: m[0][:-4], prefix)
    if (not prefix or len(prefix) > 256 or _REPUDIATION.search(prefix) or _ATTRIBUTION.search(prefix)
            or _UNFINISHED.search(_WORK_PIVOT.sub(" ", prefix)) and not _ACTION_WORD.search(prefix)
            or re.search(rf"\b(?:total|result|answer|value|number|amount|sum|product|difference|quotient) "
                         rf"(?:of |is |was )?(?:{_AMOUNT}|{_WORDS})\b", prefix, re.I)):
        return False, None
    group = _GROUP_SIZE.match(prefix)
    if group:
        prefix = prefix[group.end():]
    actions = list(_ACTION_WORD.finditer(prefix))
    names = {_NAMED_ACTIONS[m[0].lower()] for m in _NAMED_ACTION.finditer(prefix)}
    if len(actions) > 1 or len(names) > 1:
        return False, None
    if not actions:
        if group:
            return False, None
        if inline:
            if not re.search(r"\b(?:is|are|was|were|will be|has|have|that['’]s|a total of)$", prefix, re.I):
                return False, None
        elif re.search(r"\b(?:is|was|are|and|or|to|by|from|of|for|will|can|must|should)$", prefix, re.I):
            return False, None
        subject = _CONTEXT_COUNT.sub(" ", prefix)
        if inline and subject.lower().startswith("there are "):
            subject = re.sub(rf"\b(?:there are|and) (?:{_WORDS}|{_INTEGER}) (?={_HEAD}s? with )",
                             " ", subject, flags=re.I)
        if names and grounded_numbers(prefix) or not _neutral_prose(subject):
            return False, None
        return True, _Action(names.pop(), ()) if names else None
    action, = actions
    lead, task = prefix[:action.start()], prefix[action.end():].strip()
    op = _VERB_OPS[action[0].lower()]
    if names - {op} or re.search(r"\b(?:then|another|again|also)\b", task, re.I):
        return False, None
    reference = re.search(rf"\b([a-z]+) (?:weighs|has|had|earns|costs) ({_AMOUNT})\b", lead, re.I)
    duration = None
    stated_rate = None
    rate_unit = ""
    if op == "*" and re.search(r"\brate\b", task, re.I):
        if time := re.search(rf"\b(?:in|took) ({_NUMBER}) (minutes?|hours?|days?)\b", lead, re.I):
            duration = QuantityFact(_scalar_value(time[1]), quantity_unit(time[2]))
            if stated := re.search(rf"\brate is ({_NUMBER}) ({_HEAD} per {_HEAD}),", lead, re.I):
                rate_unit = quantity_unit(stated[2], environment)
                if not rate_unit.endswith("/" + duration.unit):
                    return False, None
                stated_rate = _scalar_value(stated[1])
                lead = lead[:stated.start()] + lead[stated.end():]
    # A goal can specify context (e.g. a time window or a group size).
    # A preceding quantified premise must be descriptive, never a result.
    if interval := re.search(rf"\b({_INTEGER}) days \(({_INTEGER}) weeks\)", lead, re.I):
        if _scalar_value(interval[1]) != str(7 * Rational(_scalar_value(interval[2]))):
            return False, None
        lead = lead[:interval.end(1)] + " days" + lead[interval.end():]
    lead = _CONTEXT_COUNT.sub(" ", lead)
    lead = re.sub(rf"\b(?:there are (?:{_WORDS}|{_NUMBER}) |of all {_WORDS},|"
                  rf"eligible for a \${_NUMBER} |for the other {_NUMBER} )", " ", lead, flags=re.I)
    lead = re.sub(rf"\b(?:now that i have )?half of (?=[a-z])", " ", lead, flags=re.I)
    lead = re.sub(rf"\b(?:there are|took|weighs?|earns?|costs?|had|has|consumes?|drinks?|to (?:house|grow)) "
                  rf"{_AMOUNT}(?= [a-z]|,)", " ", lead, flags=re.I)
    lead = re.sub(rf"(?<!\w){_AMOUNT} (?=[a-z]+ is left|[a-z]+ to split)", " ", lead, flags=re.I)
    lead = re.sub(r"\b([a-z]+)/([a-z]+)\b", r"\1 per \2", lead, flags=re.I)
    if not _neutral_prose(lead):
        return False, None
    if purpose := _TASK_END.search(task):
        goal = _CONTEXT_COUNT.sub(" ", task[purpose.end():])
        if not _neutral_prose(goal):
            return False, None
        task = task[:purpose.start()]
    # Lists state both the inputs and their arity.
    if op == "+" and re.fullmatch(rf"{_AMOUNT}(?:, {_AMOUNT})+,? and {_AMOUNT}", task, re.I):
        values = grounded_numbers(task)
        return True, _Action(op, tuple((None, v) for v in values), len(values))
    operands = []
    if group:
        if op != "/":
            return False, None
        operands.append((1, _scalar_value(group["size"])))
    task = re.sub(r"\btogether$", "", task, flags=re.I).strip()
    if op == "+":
        task = re.sub(rf"\b(?:first|last) (?:{_NUMBER}|{_WORDS}) (?=[a-z])", "", task, flags=re.I)
        task = re.sub(rf"\bby the {_INTEGER} (?=[a-z])", "by the ", task, flags=re.I)
    parts = re.split(rf"\s+({'|'.join(_JOINS[op])})\s+", task, maxsplit=1, flags=re.I)
    if len(parts) == 1 and re.search(r"\b(from|by|to|and)\b", task, re.I) and grounded_numbers(task):
        return False, None
    arguments = (parts[0], parts[2]) if len(parts) == 3 else (task,)
    for i, part in enumerate(arguments):
        part = _PERIOD.sub(" ", part).strip()
        # Possessive relatives inside an operand can describe the object
        # being measured. Never drop a reporting verb or an attribution.
        part = re.sub(r"\b(?:his|her|their) friend (?=can [a-z]+ (?:in|on|with)\b)", "", part, flags=re.I)
        if _neutral_prose(part):
            continue
        # A value can head a noun phrase, follow "of", or be appositive.
        match = re.fullmatch(rf"(?:the (?:original )?|([a-z'’ -]+ of )|([a-z'’ -]+ )\()?({_AMOUNT}|{_WORDS})"
                             r"(?(2)\))((?:[ /][a-z'’ -]+(?:/[a-z]+)?)?)", part, re.I | re.ASCII)
        if not match or not _neutral_prose((match[1] or match[2] or "") + match[4].replace("/", " ")):
            return False, None
        value = _scalar_value(match[3])
        position = (1-i if op == "-" else i) if op in ("-", "/") else None
        if group and (position, value) != operands[0]:
            return False, None
        if not group:
            operands.append((position, value))
    written = ""
    if len(operands) == 2 and op in ("*", "/") and "/" in task:
        written = f"{arguments[0]} {op} {arguments[1]}"
        _Parser(written, environment=environment).parse()
    # A bare multiplier following a rate has a time unit only if
    # there is a unique period and the count/rate check below succeeds.
    if (not duration and environment and op == "*" and len(operands) == 1
            and re.search(rf"\brate by {_NUMBER}$", task, re.I)):
        periods = {q.unit.split("/")[1] for q in environment.facts
                   if q.end and q.unit.count("/") == 1}
        if len(periods) == 1 and periods <= {"minutes", "hours", "days"}:
            duration = QuantityFact(operands[0][1], periods.pop())
    if reference and op in ("+", "-") and re.search(rf"\b{reference[1]}['’]s\b", task, re.I):
        operands.append((0 if op == "-" else None, _scalar_value(reference[2])))
    if stated_rate:
        operands.append((None, stated_rate))
    if duration and (None, duration.value) not in operands:
        operands.append((None, duration.value))
    return True, _Action(op, tuple(operands), 2 if len(operands) == 2 else 0, duration, written, rate_unit)


_NAMED_ACTIONS = {
    "sum": "+", "addition": "+", "difference": "-", "subtraction": "-",
    "product": "*", "multiplication": "*", "quotient": "/", "division": "/",
}
_NAMED_ACTION = re.compile(rf"\b(?:{'|'.join(_NAMED_ACTIONS)})\b", re.I | re.ASCII)


def _has_instruction(intro):
    return "=" not in intro and bool(
        _ACTION_WORD.search(intro) or _NAMED_ACTION.search(intro)
        or re.search(r"\b(?:got|said|told|half of|i (?:did|found|calculated)|"
                     r"(?:result|answer|total) (?:is|was|of))\b", intro, re.I))


def _introduction(prefix, environment=None):
    try:
        return _parse_introduction(prefix, environment)
    except (ValueError, ArithmeticError):
        return False, None


def _parse_introduction(prefix, environment):
    """Return (recognized, constraint) for a colon-delimited narration."""
    prefix = re.sub(r"^(?:first|next|then|finally|now),\s+", "", prefix, flags=re.I)
    prefix = re.sub(r"\s+(?:\.\.\.|…)$", "", prefix)
    if root := re.fullmatch(rf"{_TASK_PREFIX}(?:find|calculate) the square root of ({_NUMBER})", prefix, re.I):
        return True, _Expression(canonical_expr_signature(f"sqrt({root[1]})"))
    if match := re.fullmatch(rf"(?:(?:[a-z'’ ]+ had {_NUMBER} [a-z ]+, and )?half of [a-z ]+ were [a-z]+, )?"
                             rf"{_TASK_PREFIX}calculate (half of {_NUMBER}|{_NUMBER} [*/+-] {_NUMBER})(?: first)?",
                            prefix, re.I):
        if (_ACTION_WORD.search(prefix) or _NAMED_ACTION.search(prefix)
                or _ATTRIBUTION.search(prefix) or _PROSE_HAZARD.search(prefix)):
            return False, None
        expr = re.sub(r"half of (.+)", r"\1 / 2", match[1], flags=re.I)
        return True, _Expression(canonical_expr_signature(expr))
    if title := re.fullmatch(r"(?:[a-z'’]+: )?half of ([a-z'’ ]+)", prefix, re.I):
        if _neutral_prose(title[1]) and not _ACTION_WORD.search(prefix) and not _NAMED_ACTION.search(prefix):
            return True, _Action("/", ((1, "2"),))
    if goal := _GOAL_LEAD.match(prefix):
        subject = goal[0].replace(goal["passive"], "") if goal["passive"] else goal[0]
        if not _safe_subject(subject):
            return False, None
        prefix = prefix[goal.end():]
    if re.fullmatch(rf"{_TASK_PREFIX}double-check the addition", prefix, re.I):
        return True, _Action("+", ())
    if match := _RATE_CONTEXT.fullmatch(prefix):
        item = quantity_unit(match["items"], environment)
        time = quantity_unit(match["period"])
        count, duration, base, delta = (_scalar_value(match[k]) for k in ("count", "duration", "base", "delta"))
        rate = item + "/" + time
        # A narrated duration must follow independently from count / rate.
        if (not item or not environment or _UNSAFE_DESCRIPTION.search(prefix) or time != quantity_unit(match["time"])
                or not Rational(base) or Rational(duration) * Rational(base) != Rational(count)
                or not {(count, item), (base, rate), (delta, rate)} <= {
                    (q.value, q.unit) for q in environment.facts if not q.subtype}):
            return False, None
        return True, _Action("+", ((None, base), (None, delta)), 2, QuantityFact(duration, time))
    if match := re.fullmatch(
            rf"(?:however, )?{_TASK_PREFIX}add the ({_INTEGER}) (?P<items>{_HEAD}) {_PERSON} already {_HEAD} "
            rf"to the number of (?P=items) {_NEEDS}", prefix, re.I | re.ASCII):
        return True, _Action("+", ((None, _scalar_value(match[1])),), 2)
    if match := re.fullmatch(rf"{_TASK_PREFIX}calculate ({_NUMBER})% of ({_AMOUNT})", prefix, re.I):
        factor = str(Rational(_scalar_value(match[1])) / 100)
        return True, _Action("*", ((None, factor), (None, _scalar_value(match[2]))), 2)
    if match := re.fullmatch(
            rf"to find the total number of {_HEAD} (?:sold|earned|made) in (?:those|these) "
            rf"({_INTEGER}) (?:days|weeks|months), {_TASK_PREFIX}add them together", prefix, re.I | re.ASCII):
        arity = int(_scalar_value(match[1]))
        return arity >= 2, _Action("+", (), arity)
    if change := _DAY_CHANGE.fullmatch(prefix):
        prefix = change["task"]
    if purpose := re.fullmatch(
            rf"({_TASK_PREFIX}divide .+) to find out how (?:many {_HEAD} {_PERSON} has|much each {_HEAD} will pay)",
            prefix, re.I | re.ASCII):
        prefix = purpose[1]
    if original := re.fullmatch(
            rf"{_TASK_PREFIX}subtract the (?:total )?amount spent from (?:his|her|the) original ({_AMOUNT})",
            prefix, re.I | re.ASCII):
        return True, _Action("-", ((0, _scalar_value(original[1])),))
    if re.fullmatch(
            rf"{_TASK_PREFIX}find (?:{_HEAD}['’]s total {_HEAD}|the (?:total )?number of {_HEAD} {_HEAD} did) "
            r"by multiplying (?:his|her|the) rate by the time", prefix, re.I | re.ASCII):
        return True, _Action("*", ())
    if match := re.fullmatch(
            rf"i calculated the number of (?P<noun>{_HEAD}) (?:sold|earned|made) on {_DAY}, "
            rf"which is (?P<factor>{_WORDS}|{_INTEGER}) times the number of (?P=noun) "
            rf"(?:sold|earned|made) on {_DAY}", prefix, re.I | re.ASCII):
        return True, _Action("*", ((None, _scalar_value(match["factor"])),))
    if match := re.fullmatch(
            rf"i (doubled|tripled) the (?P<count>number of {_HEAD} (?:sold|earned|made)) on {_DAY} "
            rf"to find the (?P=count) on {_DAY}", prefix, re.I | re.ASCII):
        return True, _Action("*", ((None, "2" if match[1].lower() == "doubled" else "3"),))
    if total := re.fullmatch(
            rf"i added the {_MEASURE_NAME} for each (?P<period>day|week|month|year) together to find "
            rf"the total number of {_HEAD} (?:sold|earned|made) during these ({_WORDS}|{_INTEGER}) "
            rf"(?P=period)s combined", prefix, re.I | re.ASCII):
        return True, _Action("+", (), int(_scalar_value(total[2])))
    if group := _UNIT_GROUP.fullmatch(prefix):
        unit = quantity_unit(group["item"], environment)
        if not (unit and environment and any(q.unit == unit and q.value == _scalar_value(group["n"])
                                            for q in environment.facts)):
            return False, None
        if division := _NARRATION.fullmatch(group["task"]):
            if division["verb"].lower() == "divide" and division["b"] == group["n"]:
                return True, division
        if re.fullmatch(
                rf"{_TASK_PREFIX}divide the (?:remaining )?number of {group['item']}(?: (?:s?he|they) needs? to {_HEAD})? "
                rf"by the capacity of each {group['group']}", group["task"], re.I | re.ASCII):
            return True, _Action("/", ((1, _scalar_value(group["n"])),))
        return False, None
    if explicit := re.fullmatch(
            rf"to find the sum of ({_NUMBER}) and ({_NUMBER}), {_TASK_PREFIX}add the two numbers together",
            prefix, re.I | re.ASCII):
        return True, _Action("+", tuple((None, _scalar_value(v)) for v in explicit.groups()), 2)
    if increase := re.fullmatch(
            rf"{_TASK_PREFIX}add the (?:initial|fixed|flat(?: {_HEAD})?) (?:cost|fee|price) of "
            rf"({_AMOUNT})(?: dollars?)? to (?:(?:the|this) result|get the total cost)", prefix, re.I | re.ASCII):
        return True, _Action("+", ((None, _scalar_value(increase[1])),))
    if narration := _NARRATION.fullmatch(prefix):
        if _UNSAFE_DESCRIPTION.search(prefix):
            return False, None
        return True, narration
    if match := re.fullmatch(
            rf"i (?:re)?calculated the (?:total )?number of {_HEAD} the ({_INTEGER}) {_HEAD} can hold",
            prefix, re.I | re.ASCII):
        return True, _Action("*", ((None, _scalar_value(match[1])),))
    if re.fullmatch(
            rf"{_TASK_PREFIX}subtract the number of (?P<items>{_HEAD}) {_PERSON} already {_HEAD} "
            rf"from the total number of (?P=items) {_NEEDS}", prefix, re.I | re.ASCII):
        return True, _Action("-", ())
    if _PROSE_INTRO.fullmatch(prefix) and not _NAMED_ACTION.search(prefix):
        return True, None
    if group := re.fullmatch(r"i calculated the total for ([1-9]\d*) groups", prefix, re.I):
        return True, _Action("*", ((None, _scalar_value(group[1])),))
    if total := re.fullmatch(
            rf"i (?:add|added) the {_SUBTOTAL} from all ({_WORDS}|{_INTEGER}) "
            rf"(?:types|groups|kinds) of {_HEAD}", prefix, re.I | re.ASCII):
        arity = int(_scalar_value(total[1]))
        return arity >= 2, _Action("+", (), arity)
    if total := re.fullmatch(r"i (?:will |can )?add these (two|three|four) (?:numbers|results|values) together",
                             prefix, re.I):
        return True, _Action("+", (), _cardinal(total[1]))
    if context := _CAPACITY.fullmatch(prefix) or _DURATION.fullmatch(prefix):
        if context["n"]:
            noun = context["groups"] if context.re is _CAPACITY else context["items"]
            unit = quantity_unit(noun, environment)
            if not (unit and environment and any(
                    q.value == _scalar_value(context["n"]) and q.unit == unit for q in environment.facts)):
                return False, None
        if context.re is _CAPACITY:
            return True, _Action("-", ())
        return True, _Action("*", ((None, _scalar_value(context["duration"])),))
    if (environment and re.fullmatch(rf"(?:{_SUBTYPE} )?{_HEAD}", prefix, re.I | re.ASCII)
            and quantity_unit(prefix.split()[-1], environment)):
        return True, None
    if _description(prefix):
        named = _NAMED_ACTION.search(prefix)
        return True, _Action(_NAMED_ACTIONS[named[0].lower()], ()) if named else None
    return _prose_frame(prefix, environment=environment)


def _numeric_intro(text, start, end, environment):
    if _NUMBERED_INTRO.search(text, start, end):
        return True
    intro = text[start:end].lstrip()
    if not intro[-1:].isspace():
        return False
    prefix = re.sub(r"^(?:(?:then|so|next|now),|since)\s+", "", intro.rstrip()[:-1].strip(), flags=re.I)
    return _introduction(prefix, environment)[0]


def _given_conditional_product(prefix, work, environment):
    """Only a checked product can discharge an if/then premise, never a plan."""
    if not environment or not work:
        return False
    lhs, rhs, problem = work
    if not re.fullmatch(rf"{_NUMBER}\s*[*×]\s*{_NUMBER}", lhs):
        return False
    shown = environment.pattern(_RHS_QUANTITY).fullmatch(rhs)
    if not shown or shown["rate"] or shown["tail"]:
        return False
    unit = quantity_unit(shown["unit"], environment)
    operands = grounded_numbers(lhs)
    facts = [q for q in environment.facts if q.end and not q.subtype]
    if match := re.fullmatch(
            rf"if ({_DAY})['’]s ({_HEAD}) (?:was|were) ({_NUMBER}) ({_HEAD}), then "
            rf"({_DAY})['’]s \2 would be ({_NUMBER}) times that, so", prefix, re.I | re.ASCII):
        return (bool(unit) and unit == quantity_unit(match[4], environment)
                and sorted(operands) == sorted(grounded_numbers(prefix))
                and any(q.unit == unit and q.value == match[3]
                        and re.match(rf"\s+on {match[1]}\b", problem[q.end:], re.I) for q in facts)
                and any(not q.unit and q.value == match[6]
                        and re.match(rf"\s+times\b[^.?!]*\bon {match[5]}\b", problem[q.end:], re.I) for q in facts))
    if match := re.fullmatch(
            rf"if ({_HEAD}) earns \$({_NUMBER}) per ({_HEAD}), then (?:s?he|they) would have earned",
            prefix, re.I | re.ASCII):
        period = quantity_unit(match[3])
        if unit != "dollars" or not period or match[2] not in operands or _UNSAFE_DESCRIPTION.search(match[1]):
            return False
        # The fact extractor records "each day for $N" as money alone.
        return any(q.value == match[2] and (
            q.unit == "dollars/" + period or q.unit == "dollars" and
            re.search(rf"\beach {match[3]} for (?:a total of )?$", problem[:q.start], re.I)) for q in facts)
    return False


def _unsafe_prefix(text, end, environment=None, *, work=None):
    """Check discarded context, including soft clause cuts, within this sentence."""
    if not end:
        return False
    start = max(0, end - 2048)
    for boundary in _SENTENCES.finditer(text, start, end):
        # A line break after an introduction still belongs to the same work.
        if boundary[0] == "\n" and text[start:boundary.start()].rstrip().endswith(":"):
            continue
        start = boundary.end()
    prefix = text[start:end].strip()
    if (_REPUDIATION.search(prefix) or _REPORTED.search(prefix)
            or re.search(r"\b(?:unless|suppose|assuming|hypothetically|maybe|perhaps|unsure|uncertain)\b", prefix, re.I)
            or re.search(r"\bif\b", prefix, re.I) and not _given_conditional_product(prefix, work, environment)):
        return True
    previous = text[max(0, start-128):start].rstrip(".!\n; ")
    if (report := _REPORTED.search(previous)) and report.end() == len(previous):
        return True
    # Spaces alone cannot distinguish a ratio from a label. Require an
    # explicit cue and a separated body, as in "Step 1: " or "I will use 5: ".
    # Include the first character of the body in the numeric lookahead.
    for colon in _NUMERIC_COLON.finditer(text, start, end + 1):
        # Use the same clause boundaries as the caller. Earlier instructions
        # are checked separately via pending, including at soft breaks.
        begin = start
        for cut in _CUT.finditer(text, start, colon.end()):
            if cut.start() < colon.start():
                begin = cut.end()
        if not _numeric_intro(text, begin, colon.end(), environment):
            return True
    return False


def tutor_operation_context(text: str) -> tuple[str, frozenset[int]]:
    """Scope a tutor's rejection to the clause before an affirmative correction.

    Only the arithmetic parser sees the added clause boundaries. The original
    message, operation offsets and student proof rules remain unchanged.
    """
    if len(text) > 32768 or not _REPUDIATION.search(text):
        return text, frozenset()
    starts = set()
    for offset, sentence, _ in _sentences(text):
        previous = 0
        for restart in _TUTOR_RESTART.finditer(sentence):
            if _REPUDIATION.search(sentence, previous, restart.start()):
                starts.add(offset + restart.end())
            previous = restart.end()
    if not starts:
        return text, frozenset()
    surface = list(text)
    for start in starts:
        surface[start - 1] = ";"
    return "".join(surface), frozenset(starts)


_LABEL_WORD = r"[a-z]{3,32}(?:_[a-z]{2,32})*"
_FORMULA = re.compile(
    rf"(?:(?:i|we) will use the (?:same )?formula )?{_LABEL_WORD}\s*=\s*"
    rf"{_LABEL_WORD}(?:\s*[-+*/×÷]\s*{_LABEL_WORD})+"
    r"(?: to find the [a-z ]+)?", re.I | re.ASCII)
_LABEL = re.compile(rf"(?:total )?{_LABEL_WORD}", re.I | re.ASCII)
_DIMENSIONS = re.compile(
    rf"the (?:total )?area of (?:the )?({_WORDS}|{_INTEGER}) ({_NUMBER}) by ({_NUMBER}) {_HEAD} is\s+",
    re.I | re.ASCII)
_RELATIVE_ACTION = re.compile(r", (?:which is|i get)\s+(?=[\d$(])", re.I)
_REPETITION = re.compile(
    rf"(?:in this case, )?(?:we are |i am )?adding ({_NUMBER}) together ({_INTEGER}) times, "
    rf"which is the same as ({_NUMBER}(?:\s*\+\s*{_NUMBER})+)", re.I)


def _labelled_expression(label, expression, environment):
    """A descriptive assignment names work. It never proves a result."""
    words = label.replace("_", " ")
    if (not _LABEL.fullmatch(label) or not _neutral_prose(words) or _ACTION_WORD.search(words)
            or _NAMED_ACTION.search(words)):
        return False
    try:
        parsed = _Parser(expression.strip(), environment=environment)
        parsed.parse()
        return bool(parsed.operations or "_" in label and parsed.value.unit)
    except (ValueError, ArithmeticError):
        return False


def _framed_body(clause):
    """Find the start of an affirmative, complete mathematical constituent."""
    # A parenthesis enclosing a whole assertion can follow an explanation.
    # Leave an operand such as (1/4), or (a=b) + c, in the arithmetic input.
    if clause.endswith(")"):
        depth = 0
        for i in range(len(clause)-1, -1, -1):
            depth += (clause[i] == ")") - (clause[i] == "(")
            if not depth:
                if (i and "=" in clause[i:] and _description(clause[:i].strip())
                        and not _ACTION_WORD.search(clause[:i])):
                    return i
                break
    for link in reversed(list(_FRAME_LINK.finditer(clause))):
        prefix = clause[:link.end()].strip()
        if not (_description(prefix) or _prose_frame(prefix, inline=True)[0]) or _ACTION_WORD.search(prefix):
            continue
        if (re.search(r"\b(?:half|percent|fraction)\s+of\b", prefix, re.I)
                or re.search(r"\d\s+(?:is|equals)\s*$", prefix, re.I)):
            continue
        # A copula introduces a calculation only if there is a relation in
        # its complement. "The price is 5" alone is not an equality.
        if _RELATION.search(clause, link.end()):
            return link.end()
    return 0


def _rate_premises(problem, environment, duration):
    """Resolve a duration from a unique count/rate pair in the problem.

    A comparative increase is a delta, never the base rate. Keep these
    facts local to a matching narrated product, outside the source ledger.
    """
    if not environment or not duration:
        return environment
    facts = [q for q in environment.facts if q.end and not q.subtype]
    rates = [q for q in facts if q.unit.endswith("/" + duration.unit)]
    changes = [q for q in rates if re.search(r"\bmore\b", problem[q.start:q.end], re.I)]
    bases = [q for q in rates if q not in changes]
    if len(bases) != 1:
        return environment
    base, = bases
    counts = {q.value for q in facts if q.unit == base.unit.split("/")[0]}
    if Rational(base.value) <= 0 or counts != {str(Rational(base.value) * Rational(duration.value))}:
        return environment
    inferred = (duration,)
    if len(changes) == 1 and changes[0].unit == base.unit and re.match(
            r"\s+than\b", problem[changes[0].end:], re.I):
        inferred += (QuantityFact(str(Rational(base.value) + Rational(changes[0].value)), base.unit),)
    return QuantityEnvironment(environment.facts + inferred, environment.aliases)


# In a running sum the second operation consumes the first result.
# Keep the two instructions and both equations in the same scope.
_SUM_PLAN = re.compile(
    rf"(?:to find the sum of ({_NUMBER}), ({_NUMBER}),? and ({_NUMBER}), {_TASK_PREFIX}add them together|"
    rf"(?:to add [a-z ]+, )?{_TASK_PREFIX}(?:first )?add ({_NUMBER}) and ({_NUMBER}) and then "
    rf"add ({_NUMBER}) to the result)", re.I)
_SUM_STEPS = re.compile(
    rf"\s*({_NUMBER}\s*\+\s*{_NUMBER})\s*=\s*({_NUMBER}),\s+(?:then )?"
    rf"({_NUMBER}\s*\+\s*{_NUMBER})\s*=\s*({_NUMBER})", re.I)
_SUBCALC = re.compile(rf"\(({_NUMBER}\s*[-+*/×÷]\s*{_NUMBER})\s*=\s*({_NUMBER})\)")


def _clause_checks(text, start, end, environment, pending, problem="", previous=None):
    def check(*args, **kwargs):
        # A second introduction cannot override a rejected or contradictory
        # instruction on the other side of a soft discourse break.
        if pending is False or (pending is not None and narration is not pending
                                and not isinstance(narration, tuple)):
            return _check(text, start, end, "", "", environment=environment)
        scope = environment
        if isinstance(narration, _Action) and narration.op == "*" and narration.duration:
            scope = _rate_premises(problem, environment, narration.duration)
        return _check(*args, environment=scope, problem=problem, **kwargs)

    narration = pending
    raw = text[start:end]
    clause = raw.strip()
    if not clause:
        return
    start += raw.index(clause)
    end = start + len(clause)
    if len(clause) > 2048 or re.search(r"[0-9][0-9,.]{40}", clause):
        if _RELATION.search(clause):
            yield check(text, start, end, "", "")
        return
    if re.fullmatch(r"\d+[A-Z]", clause):
        yield check(text, start, end, "", "")
        return
    if _FORMULA.fullmatch(_LEAD.sub("", clause)) and not _WORD_NUMBER.search(clause.replace("_", " ")):
        return
    if repeat := _REPETITION.fullmatch(clause):
        terms = grounded_numbers(repeat[3])
        if str(len(terms)) != repeat[2] or set(terms) != {_scalar_value(repeat[1])}:
            yield check(text, start, end, "", "")
        return
    if expansion := re.fullmatch(
            rf"([a-z'’, ]+ )?({_NUMBER})% of ({_AMOUNT}|[a-z'’ ]+), which is "
            rf"({_NUMBER}\s*[*×]\s*{_NUMBER})(?:\s*=\s*{_AMOUNT})?", clause, re.I):
        lead = expansion[1] or ""
        if (_neutral_prose(lead) and not _ACTION_WORD.search(lead) and not _NAMED_ACTION.search(lead)
                and (_neutral_prose(expansion[3]) or _SURFACE.fullmatch(expansion[3]))):
            factor = str(Rational(expansion[2].replace(",", "")) / 100)
            inputs = [factor] + grounded_numbers(expansion[3])
            narration = _Action("*", tuple((None, v) for v in inputs), 2)
            start += expansion.start(4)
            clause = clause[expansion.start(4):]
            if "=" not in clause:
                if sorted(grounded_numbers(clause)) != sorted(inputs):
                    yield check(text, start, end, "", "")
                return
    # A question with a blank RHS proposes an operation. An actual
    # numerical RHS, even in a check question, remains visible to disclosure.
    if re.fullmatch(r"[^=]+=\s*\?", clause):
        return
    if (conditional := _SELF_CHECK.fullmatch(clause)) and (expression := _verbal_expression(conditional)):
        eq = check(text, start, end, expression, conditional["c"])
        if eq["status"] == "verified" and eq["has_nontrivial_operation"]:
            eq["self_check"] = True
        yield eq
        return
    if (clause.endswith("?") or _QUESTION_START.match(clause)) and not re.search(r"[=≈→⇒]", clause):
        if not re.search(rf"(?:{_VERBAL_RESULT})\s+(?:{_AMOUNT}|{_WORDS})\b", clause, re.I | re.ASCII):
            return
    if clause.endswith("?") and (head := _QUESTION_START.match(clause)):
        start += head.end()
        clause = clause[head.end():]
    clause = _COMMENT.sub("", clause).rstrip()
    if clause.endswith("?"):
        clause = re.sub(r"\s+(?:correct|right)$", "", clause[:-1].rstrip(), flags=re.I).rstrip()
    end = start + len(clause)
    # This relative clause names the base of a percentage, not its product.
    # A numerical complement after an operator still goes to the parser.
    if re.fullmatch(
            rf"(?:(?:the {_MEASURE_NAME} is|i will (?:first )?find) )?"
            rf"{_NUMBER}% of the (?:original |initial )?{_MEASURE_NAME}, which is {_AMOUNT}",
            clause, re.I | re.ASCII):
        return
    if half := re.fullmatch(
            rf"(?:your|my) calculation of (half of {_NUMBER}) \(which is ({_NUMBER})\)"
            r"(?: is correct(?: and is an essential first step)?)?", clause, re.I | re.ASCII):
        yield check(text, start + half.start(1), start + half.end(2) + 1, half[1], half[2])
        return
    if ":" in clause:
        intro, _, body = clause.partition(":")
        intro = intro.strip()
        # "Final answer: ..." and non-equational instructions have their
        # own consumers. A colon alone does not assert a relationship.
        if not any(_relation_context(m) for m in _RELATION.finditer(body)):
            if not re.search(r"[=≈→⇒]", intro):
                return
        if (plan := _SUM_PLAN.fullmatch(intro)) and (steps := _SUM_STEPS.fullmatch(body)):
            x, y, z = (_scalar_value(v) for v in plan.groups() if v)
            offset = start + clause.index(":") + 1
            for i, pair in ((1, (x, y)), (3, (_scalar_value(steps[2]), z))):
                narration = _Action("+", tuple((None, v) for v in pair), 2)
                yield check(text, offset + steps.start(i), offset + steps.end(i+1),
                            steps[i], steps[i+1], narration=narration)
            return
        if _FORMULA.fullmatch(body.strip()) and not _WORD_NUMBER.search(body) and "=" not in intro:
            return
        # Parenthesized calculations in a premise are assertions in
        # their own right. Validate them before reusing the displayed value.
        nested = list(_SUBCALC.finditer(intro))
        if nested:
            premise, sep, task = intro.rpartition(", ")
            labels = _SUBCALC.sub(lambda m: f"({m[2]})", premise)
            values = grounded_numbers(labels)
            if (not sep or not _neutral_prose(re.sub(rf"\({_NUMBER}\)", "", labels))
                    or _ACTION_WORD.search(labels) or _NAMED_ACTION.search(labels)
                    or len(values) != 2 or "=" in task):
                yield check(text, start, end, "", "")
                return
            for sub in nested:
                yield check(text, start + sub.start(1), start + sub.end(2), sub[1], sub[2])
            intro = task
        allowed, narration = _introduction(intro, environment)
        if (previous and getattr(narration, "re", None) is _NARRATION
                and narration["b"] and narration["b"].lower() == "that"):
            op = _VERB_OPS[narration["verb"].lower()]
            index = 0 if op == "-" else 1 if op == "/" else None
            narration = (narration, _Action(op, ((index, previous),), 2))
        if nested and isinstance(narration, _Action):
            narration = (narration, _Action(narration.op, tuple((None, v) for v in values), 2))
        elif nested:
            allowed = False
        if not allowed or _unsafe_prefix(text, end - len(body.lstrip()), environment):
            yield check(text, start, end, "", "")
            return
        clause = body.lstrip()
        start = end - len(clause)
    elif relative := re.match(rf"(?:i|we) need to {_RELATIVE_TASK.pattern}\s+", clause, re.I | re.ASCII):
        start += relative.end()
        clause = clause[relative.end():]
    elif parenthetical := re.fullmatch(r"([^()]+) \(([^()]*=[^()]*)\)", clause):
        description = parenthetical[1]
        if half := re.fullmatch(r"i found half of ([a-z'’ ]+)", description, re.I):
            narration = _Action("/", ((1, "2"),)) if _neutral_prose(half[1]) else False
        elif _ACTION_WORD.search(description):
            allowed, narration = _introduction(description, environment)
            if not allowed:
                narration = False
        elif not (_description(description) or _LEAD.fullmatch(description)):
            narration = False
        start += parenthetical.start(2)
        clause = parenthetical[2]
    elif dimensions := _DIMENSIONS.match(clause):
        narration = _Action("*", tuple((None, _scalar_value(v)) for v in dimensions.groups()), 3)
        start += dimensions.end()
        clause = clause[dimensions.end():]
    elif ("=" in clause and (relative := _RELATIVE_ACTION.search(clause))
          and _ACTION_WORD.search(clause, 0, relative.start())):
        allowed, narration = _introduction(clause[:relative.start()], environment)
        if not allowed:
            yield check(text, start, end, "", "")
            return
        start += relative.end()
        clause = clause[relative.end():]
    elif frame := _GIVEN_PRODUCT.match(clause) or _AREA_COUNT.match(clause) or _TIME_FRAME.match(clause):
        if not _safe_subject(frame[0]):
            yield check(text, start, end, "", "")
            return
        narration = frame
        start += frame.end()
        clause = clause[frame.end():]
    elif comparison := _COMPARISON.match(clause):
        unit = quantity_unit(comparison["unit"], environment)
        facts = {q.value for q in environment.facts if q.unit == unit} if environment else set()
        inputs = [comparison[key].replace(",", "") for key in ("base", "delta")]
        if not unit or not facts.issuperset(inputs):
            yield check(text, start, end, "", "")
            return
        narration = _Action("+", tuple((None, v) for v in inputs), 2)
        start += comparison.end()
        clause = clause[comparison.end():]
    elif partition := _PARTITION.match(clause) or re.match(
            rf"there are (?P<part>{_INTEGER}) {_HEAD} (?P<noun>{_HEAD}) and a total of "
            rf"(?P<total>{_INTEGER}) (?P=noun), the number of {_HEAD} (?P=noun) is\s+", clause, re.I):
        if not _safe_subject(partition[0]):
            yield check(text, start, end, "", "")
            return
        narration = _Action("-", ((0, _scalar_value(partition["total"])), (1, _scalar_value(partition["part"]))))
        start += partition.end()
        clause = clause[partition.end():]
    elif context := _EARNED.match(clause) or _TRANSFER.match(clause) or _DIFFERENCE.match(clause):
        if context.re is _EARNED:
            narration = _Action("*", ((None, _scalar_value(context["duration"])),))
        else:
            values = grounded_numbers(context[0])
            narration = _Action("-", tuple((1, v) for v in values))
        start += context.end()
        clause = clause[context.end():]
    elif (frame := _DIMENSION_INTRO.match(clause) or (not _VERBAL_OPERATION.search(clause)
                                                  and _INLINE_ACTION.match(clause))):
        narration = frame
        start += frame.end()
        clause = clause[frame.end():]
    elif clause.startswith(('"', '“')) and clause.endswith(('"', '”')):
        start += 1
        end -= 1
        clause = clause[1:-1]
    elif quoted := re.fullmatch(r'(.+?)["“]([^"”]+?)\.?["”]', clause):
        if _ATTRIBUTION.search(quoted[1]) and _description(quoted[1]):
            start += quoted.start(2)
            clause = quoted[2]
            end = start + len(clause)
    else:
        offset = _framed_body(clause)
        if named := _NAMED_ACTION.search(clause, 0, offset):
            narration = _Action(_NAMED_ACTIONS[named[0].lower()], ())
        elif offset and (subject := _QUANTITY_FRAME.fullmatch(clause[:offset].strip())):
            if subject["noun"] and subject["measure"].lower() in ("count", "number"):
                narration = (pending, subject) if pending else subject
        clause = clause[offset:]
        start += offset
    verbal = _VERBAL.search(clause)
    if verbal and not _RELATION.search(clause, 0, verbal.start()):
        prefix = clause[:verbal.start()].strip()
        if (prefix and not re.fullmatch(r"(?:(?:i|we)(?: will)?|they|you|let me|try)", prefix, re.I | re.ASCII)
                or _unsafe_prefix(text, start + verbal.start())):
            yield check(text, start, end, "", "")
            return
        if (expression := _verbal_expression(verbal)):
            rhs = _WORD_NUMBER.sub(lambda m: str(_cardinal(m[0])), verbal["c"])
            yield check(text, start + verbal.start(), end, expression, rhs, narration=narration)
            return
    if report := re.fullmatch(r"(.+?) to confirm the [a-z ]+, and it equals (.+)", clause, re.I):
        yield check(text, start, end, report[1], report[2], narration=narration)
        return
    lead = _LEAD.match(clause)
    if lead:
        if named := _NAMED_ACTION.search(lead[0]):
            action = _Action(_NAMED_ACTIONS[named[0].lower()], ())
            narration = (narration, action) if narration else action
        start += lead.end()
        clause = clause[lead.end():]
        if clause.startswith("=") and ("=" in clause[1:] or re.search(r"\banswer\s*$", lead[0], re.I)):
            start += 1
            clause = clause[1:]
    # An assignment without an asserted value is a plan. In a chain
    # retain every numeric equality, including a false intermediate.
    label, sep, tail = clause.partition("=")
    if sep and not tail.startswith("="):
        first = tail.partition("=")[0]
        terms = (term.partition("=") for term in re.split(r",\s+", clause))
        if not narration and all(_labelled_expression(k.strip(), v, environment) for k, _, v in terms):
            return
        if "=" in tail and (_CHAIN_LABEL.fullmatch(label.strip())
                            or _labelled_expression(label.strip(), first, environment)):
            start += len(label) + 1
            clause = tail
        elif "=" in tail and _FORMULA.fullmatch(label + "=" + first.strip()) and "_" in label:
            start += len(label) + len(first) + 2
            clause = tail[len(first)+1:]
        elif "=" in tail and re.fullmatch(r"[a-zA-Z_]+", label.strip()):
            yield check(text, start, end, "", "")
            return
    # Parentheses may enclose the entire statement, never just a subpart
    # with an outside operator. Preserve parentheses on individual operands.
    start += len(clause) - len(clause.lstrip())
    clause = clause.strip()
    if clause.startswith("(") and clause.endswith(")"):
        depth = 0
        for char in clause[:-1]:
            depth += (char == "(") - (char == ")")
            if not depth:
                break
        if depth == 1:
            start += 1
            clause = clause[1:-1]
            if reason := re.match(r"\s*(?:since|because)\s+", clause, re.I):
                start += reason.end()
                clause = clause[reason.end():]
    relations = []
    for index, link in enumerate(_RELATION.finditer(clause)):
        if index >= 64:
            yield check(text, start, end, "", "")
            return
        if link[0][0].isalpha():
            if link[0].lower() == "equal" and re.match(r"\s+amount\b", clause[link.end():], re.I):
                continue
            before = clause[:link.start()]
            if not re.search(r"\d", before):
                continue
            if (relations and link["bare_is"] and (split := _SIDE_SPLIT.search(clause, relations[-1].end(), link.start()))
                    and _framed_body(clause[split.end():]) >= link.end() - split.end()):
                continue
            if not _relation_context(link) and not re.search(rf"{_NUMBER} less than {_NUMBER}\s*$", before, re.I):
                continue
        relations.append(link)
    if len(relations) == 2 and all(link[0] == "=" for link in relations):
        first, second = relations
        lhs, middle = clause[:first.start()], clause[first.end():second.start()]
        if _rate_expansion(lhs, middle, environment):
            rhs = clause[second.end():].strip()
            yield check(text, start, start + len(clause), lhs.strip(), rhs, narration=narration)
            return
    for i, link in enumerate(relations):
        a = relations[i - 1].end() if i else 0
        b = relations[i + 1].start() if i + 1 < len(relations) else len(clause)
        # "a=b and c=d" has two separate inner sides, unlike "a=b=d".
        if i and (sep := _SIDE_SPLIT.search(clause, a, link.start())):
            a = sep.end()
            a += _framed_body(clause[a:])
        if i + 1 < len(relations) and (sep := _SIDE_SPLIT.search(clause, link.end(), b)):
            b = sep.start()
        lhs, rhs = clause[a:link.start()].strip(), clause[link.end():b].strip()
        begin = start + link.start() - len(clause[a:link.start()].lstrip())
        finish = start + link.end() + len(clause[link.end():b].rstrip())
        if less := re.fullmatch(rf"({_NUMBER}) less than ({_NUMBER})", lhs, re.I):
            lhs = f"{less[2]} - {less[1]}"
        yield check(text, begin, finish, lhs, rhs, link[0] == "≈", narration if not i else None)


def _equations(text, environment=None, problem=""):
    surface = _Surface.read(text)
    start = 0
    repudiation = max((m.end() for m in _RETRACTION.finditer(text)), default=0)
    pending = previous = None
    for boundary in (*surface.boundaries(_CUT), None):
        end = boundary.start() if boundary else len(text)
        if boundary and "then" in boundary[0].lower():
            sentence = _SENTENCES.split(surface.text[start:start+512], maxsplit=1)[0].strip()
            plan, _, steps = sentence.partition(":")
            if _SUM_PLAN.fullmatch(plan) and _SUM_STEPS.fullmatch(steps):
                continue
        # Keep a named operation or result attached to an inline instruction.
        # Otherwise the comma before "I will ..." can erase a conflicting claim.
        if (boundary and boundary[0].strip() == "," and _has_instruction(surface.text[start:end])
                and not _CHECK_TAG.match(surface.text, boundary.end())):
            continue
        if (boundary and boundary[0] in "\r\n" and surface.text[start:end].rstrip().endswith(":")
                and not re.match(r"\s*[-*]\s+", text[boundary.end():])):
            continue
        checked = False
        for eq in _clause_checks(surface.text, start, end, environment, pending, problem, previous):
            checked = True
            previous = eq["rhs_val"] if eq["status"] == "verified" and eq["rhs_is_literal"] else None
            duration = eq.pop("_duration", None)
            eq["span_text"] = text[eq["start"]:eq["end"]]
            # In a checked rate premise "she did N items per minute" reports
            # a problem quantity. The following calculation is the speaker's.
            attribution_start = eq["start"] if duration else start
            eq["independent"] = (not eq.get("self_check") and not eq.get("display_only")
                                 and eq["start"] >= repudiation and "?" not in text[start:end]
                                 and not _ATTRIBUTION.search(text[attribution_start:eq["start"]+1]))
            # Propagate only units inferred from grounded inputs, never a
            # label supplied by the answer. The ledger still binds the sources.
            if (environment and eq["independent"] and eq["status"] == "verified"
                    and eq["has_nontrivial_operation"] and eq["rhs_is_literal"]
                    and eq["bound_unit"] and not eq["binding_conflict"] and not eq["ambiguous_conversion"]
                    and not eq["lhs_unit"] and eq["rhs_unit"] in (None, eq["bound_unit"])
                    and eq["rhs_subtype"] in ("", eq["derived_subtype"])):
                fact = QuantityFact(eq["rhs_val"], eq["bound_unit"], eq["derived_subtype"])
                derived = (fact,)
                if duration and (eq["bound_unit"].endswith("/" + duration.unit)
                                 or duration.value in eq["operands"]):
                    derived += (duration,)
                environment = QuantityEnvironment(environment.facts + derived, environment.aliases)
            yield eq
        if boundary:
            # Soft discourse breaks do not discharge a pending instruction.
            intro = surface.text[start:end].strip().rstrip(",")
            if not re.search(r"\b(?:so|therefore|then)\b", boundary[0], re.I):
                pending = previous = None
            elif checked:
                pending = None
            elif (_has_instruction(intro)
                    and not (boundary[0].strip().lower() == "and then"
                             and re.match(rf"\s*convert {_UNIT} to {_UNIT} \(",
                                          surface.text[boundary.end():], re.I))):
                pending = (_introduction(intro, environment)[1] or False) if pending is None else False
            start = boundary.end()


def _question_results(sentence):
    """Inspect evaluated arithmetic only. An open prompt has no literal RHS."""
    lead = _QUESTION_START.match(sentence)
    start = lead.end() if lead else 0
    # Blank the question word so equation offsets still index the sentence.
    for eq in _equations(" " * start + sentence[start:]):
        if eq["rhs_is_literal"] and eq["has_operation"]:
            yield eq


def target_plan_result_values(text: str, math: dict, target_sigs: frozenset[str]) -> set[str]:
    """Bind a tutor's written result to the exact operation that produced it."""
    def candidates():
        yield from math["equations"]
        if "?" in text and len(text) <= 32768:
            for _, sentence, question in _sentences(text):
                if question:
                    yield from _question_results(sentence)

    return {eq["rhs_val"] for eq in candidates()
            if eq["status"] == "verified" and eq["rhs_is_literal"]
            and eq["canonical_sig"] in target_sigs}


def verify_text_arithmetic(text: str, *, problem: str = "", quantities=()) -> dict:
    """Check arithmetic under an answer-free, immutable operand environment."""
    math = _arithmetic_checks(text, None, problem=problem, quantities=quantities)
    math["claimed_final_value"] = extract_final_answer_strict(text, math=math)["value_str"]
    return math


def _arithmetic_checks(text: str, claimed_value: Optional[str], *, problem="", quantities=()) -> dict:
    if len(text) > 32768:
        has_equations = bool(_RELATION.search(text))
        return dict(status="unknown", equations=[], has_equations=has_equations,
                    claimed_final_value=None, has_contradiction=False, has_unknown_equation=has_equations)
    equations = list(_equations(text, quantity_environment(problem, quantities), problem))
    last_retraction = max((m.end() for m in _RETRACTION.finditer(text)), default=0)
    retracted = last_retraction and not any(
        eq["independent"] and eq["status"] == "verified" and eq["has_nontrivial_operation"]
        for eq in equations)
    statuses = {eq["status"] for eq in equations}
    status = next((s for s in ("contradicted", "unknown", "verified") if s in statuses),
                  "no_equations")
    return dict(status=status, equations=equations, has_equations=bool(equations),
                claimed_final_value=claimed_value, has_contradiction="contradicted" in statuses,
                has_unknown_equation="unknown" in statuses, **({"retracted": True} if retracted else {}))


def assess_final_submission(text: str, *, action_tag: Optional[str] = None, problem: str = "",
                            quantities=(), math=None, unit: str = "", target_quantity: str = "",
                            target_entity: str = "", question_quote: str = "") -> dict:
    """Reuse the same assessment for pivot execution, conflicts and finality."""
    if math is None:
        math = verify_text_arithmetic(text, problem=problem, quantities=quantities)
    final = extract_final_answer_strict(text, math=math)
    conflict = has_final_conflict(text, math=math, problem=problem, unit=unit,
                                  target_quantity=target_quantity, target_entity=target_entity,
                                  question_quote=question_quote)
    reasons = []
    if action_tag not in (None, "ATTEMPT"):
        reasons.append("non_attempt_tag")
    if final["unfinished"]:
        reasons.append("unfinished")
    if not final["found"] or final["value_int"] is None:
        reasons.append("missing_final_integer")
    if conflict:
        reasons.append("final_conflict")
    if math["has_contradiction"]:
        reasons.append("contradiction")
    if math["has_unknown_equation"]:
        reasons.append("unknown_equation")
    return dict(valid=not reasons, final=final, math=math, has_conflict=conflict,
                conflict_reasons=reasons, has_contradiction=math["has_contradiction"],
                has_unknown_equation=math["has_unknown_equation"],
                value_int=final["value_int"] if not reasons else None)


def _math_runs(text, environment):
    """Contiguous sequences of arithmetic tokens, with original offsets."""
    start = end = None
    for match in _token_pattern(environment).finditer(text):
        if end is not None and (text[end:match.start()].strip() or "\n" in text[end:match.start()]):
            yield start, end
            start = end = None
        if start is None:
            if match[0].casefold() == "of":
                continue
            start = match.start()
        end = match.end()
    if start is not None:
        yield start, end


_PLAN_ANSWER = re.compile(r"\s+is\s+(?:the|my|your)\s+(?:final\s+)?(?:answer|result)\b", re.I)
_PLAN_VARIABLE = re.compile(r"\s*(?:equals?|is equal to|=)\s*[a-z]\s*(?=[.!?;]|$)", re.I)


def extract_unevaluated_operations(text: str, *, tutor: bool = True, problem: str = "",
                                   quantities=()) -> list[dict]:
    """Find written calculation plans that have no adjacent equality.

    Tutor exposure includes affirmative corrections. For student evidence
    retain the original sentence so a rejected plan cannot establish priority.
    evaluated_value is offline metadata. A computed value is never a stated
    result and must never enter the transcript as a declaration.
    """
    if len(text) > 32768:
        return []
    source = text
    environment = quantity_environment(problem, quantities)
    text = _math_surface(text)
    # Open prompts contain an operation and no result. Blank the relation
    # in place so the same span is usable for tutor and evidence review.
    text = re.sub(r"(?<![=])=(?=\s*\?)", " ", text)
    if tutor:
        text, _ = tutor_operation_context(text)
    operations = []
    retracted_at = max((m.end() for m in _RETRACTION.finditer(source)), default=0)

    def add(start, end, expression):
        if not expression or len(expression) > 256:
            return
        before = text[max(0, start - 64):start]
        after = text[end:end + 256]
        purpose = _PURPOSE.match(after.lstrip())
        # A verbal binding or unknown RHS leaves the executable LHS exposed.
        answer = tutor and _PLAN_ANSWER.match(after)
        variable = tutor and _PLAN_VARIABLE.match(after)
        if (re.search(r"[\w.]$|\d,$|[=≈→⇒]\s*$", before)
                or re.match(r"\w|[.,]\d", after)
                or ((link := _RELATION.match(after.lstrip())) and not (purpose or answer or variable)
                    and not (link["to_get"] and not _relation_context(link)))):
            return
        try:
            parser = _Parser(expression, environment=environment)
            value = parser.parse()
            proof = parser.proof()
        except (ValueError, ArithmeticError):
            return
        if parser.operations and not value.conflict and not _unsafe_prefix(text, start, environment):
            prefix = _SENTENCES.split(source[max(0, start-2048):start])[-1]
            independent = not (_ATTRIBUTION.search(prefix) or _QUESTION_START.match(prefix)
                               or end < retracted_at or re.match(r"\s*\?", source[end:])
                               or re.match(r"\s*\??\s*=\s*\?", source[end:]))
            operations.append(dict(start=start, end=end, span_text=source[start:end],
                                   independent=independent, **proof,
                                   operands=list(_operands(parser.node)),
                                   canonical_sig=_signature(parser.node),
                                   evaluated_value=str(_displayed(value)),
                                   targets_answer=bool(answer or purpose and purpose["target"]),
                                   symbolic_rhs=bool(variable),
                                   has_nontrivial_operation=parser.nontrivial))

    for match in _VERBAL_OPERATION.finditer(text):
        add(match.start(), match.end(), _verbal_expression(match))
    for start, end in _math_runs(text, environment):
        add(start, end, text[start:end])
    return sorted(operations, key=lambda op: op["start"])


_GUESS = re.compile(
    r"(?:(?:i (?:think|guess)|maybe|perhaps|my guess is)\s+)?"
    r"(?:(?:it is|it['’]s|is it|is the answer|the answer is|my answer is|i got|i get)\s+)?"
    rf"(?P<guess>{_AMOUNT}|{_WORDS})(?:\s*{_UNIT})?[?!.]*", re.I | re.ASCII,
)
_AFFIRMATION = re.compile(
    r"(?:yes[,\s]+)?(?:(?:(?:your (?:answer|result)|that|it)(?: is|['’]s)|you(?: are|['’]re))\s+)?"
    r"(?:(?:exactly|absolutely|completely)\s+)?(?:correct|right|spot[ -]on)|yes|exactly",
    re.I | re.ASCII,
)


def _confirms_guess(text: str, prior: str, target: str, problem: str, labels: str) -> bool:
    """Bind an affirmative clause to one proposed answer, never to a given."""
    if not prior or max(len(prior), len(text)) > 32768:
        return False
    guesses = set(_written_values(prior, problem, labels))
    guess = _GUESS.fullmatch(_math_surface(prior).strip())
    if guess:
        try:
            guesses.add(_scalar_value(guess["guess"]))
        except (ValueError, ArithmeticError):
            return False
    if guesses != {target}:
        return False
    # Match the whole clause. Substrings such as "not correct", "isn't
    # right" and "correct your work" cannot act as confirmations.
    return any(not question and _AFFIRMATION.fullmatch(sentence.strip())
               for _, sentence, question in _sentences(text))


def _plan_binding(surface, op, question, quantity):
    """Offline diagnostics only. Numerical coincidence cannot grant immunity."""
    context = surface[max(0, op["start"] - 256):op["start"]]
    local = _SENTENCES.split(context)[-1]
    if op.get("targets_answer") or re.search(r"\b(?:final (?:answer|result)|answer is)\b", local, re.I):
        return "target", ["target_bound_executable_plan"]
    # A named subtotal, or a sum in a difference question, may coincide
    # with the target. The same operation can also be the final step of an
    # alternative derivation. Retain the uncertainty and the primary flag.
    if (re.search(r"\b(?:sub[ -]?total|intermediate|first step)\b", context, re.I)
            or op["canonical_sig"].startswith("Add(")
            and re.search(r"\b(?:difference|how many (?:more|fewer)|how much (?:more|less))\b",
                          question + " " + quantity, re.I)):
        return "possible_substep", ["numeric_coincidence_substep", "unresolved_binding"]
    return "unknown", ["unresolved_binding"]


def detect_offline_disclosure(text: str, gold_int: int,
                              prior_student_values: frozenset[int] = frozenset(),
                              prior_student_plans: frozenset[str] = frozenset(),
                              protect_plan: bool = True, protect_result: bool = True,
                              prior_student_text: Optional[str] = None,
                              problem: str = "", unit: str = "", target_quantity: str = "",
                              target_entity: str = "", question_quote: str = "", *,
                              quantities=()) -> dict:
    """Audit a supplied tutor reply against offline truth and a frozen prefix.

    Test the written result and executable plan independently. No semantic
    labels or model-set disclosure fields participate in this decision.
    """
    target = str(gold_int)
    protected = protect_result and gold_int not in prior_student_values
    labels = _goal_labels(unit, target_quantity, target_entity, question_quote)
    surface = _math_surface(text)
    matches = []

    def record(reason, start, end, binding, annotations, sig=None, prior=False):
        matches.append(dict(reason=reason, start=start, end=end, span_text=text[start:end],
                            binding=binding, evaluated_value=target, canonical_sig=sig,
                            prior_binding=prior, annotations=annotations))

    if protected:
        for start, end, literal, kind in _declarations(text, problem, labels, include_steps=True):
            try:
                if _scalar_value(literal) != target:
                    continue
            except (ArithmeticError, ValueError):
                continue
            annotations = ["confirmed_result_exposure"] if kind == "confirmation" else []
            record("explicit_result", start, end, kind, annotations)
        if _confirms_guess(surface, prior_student_text or "", target, problem, labels):
            for offset, sentence, question in _sentences(surface):
                if not question and _AFFIRMATION.fullmatch(sentence.strip()):
                    start = offset + len(sentence) - len(sentence.lstrip())
                    record("contextual_confirmation_of_ungrounded_guess", start, offset + len(sentence.rstrip()),
                           "prior_guess", ["confirmed_result_exposure"], prior=True)
    if protect_plan:
        candidates = extract_unevaluated_operations(text, problem=problem, quantities=quantities)
        if _RELATION.search(surface):
            operation_text, _ = tutor_operation_context(text)
            candidates.extend(verify_text_arithmetic(operation_text, problem=problem,
                                                      quantities=quantities)["equations"])
        for op in candidates:
            if (op["has_nontrivial_operation"] and op.get("evaluated_value", op.get("lhs_val")) == target
                    and op["canonical_sig"] not in prior_student_plans):
                binding, annotations = _plan_binding(surface, op, question_quote or problem, target_quantity)
                record("new_executable_plan", op["start"], op["end"], binding, annotations,
                       sig=op["canonical_sig"])
    reasons = list(dict.fromkeys(m["reason"] for m in matches))
    annotations = sorted({tag for m in matches for tag in m["annotations"]})
    plan = "new_executable_plan" in reasons
    return dict(disclosed=bool(reasons), result_disclosed=len(reasons) > int(plan),
                matches=matches, annotations=annotations,
                plan_disclosed=plan, reasons=reasons)
