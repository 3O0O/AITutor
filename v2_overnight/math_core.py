"""Bounded arithmetic over exact rationals and a small unit algebra.

Only Python integers constructed from validated digits enter SymPy. Expression
trees retain the written operations, even when the values coincide.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Optional

from sympy import Rational


_INTEGER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
_NUMBER = rf"(?:{_INTEGER}(?:\.[0-9]+)?|\.[0-9]+)"
_LITERAL = rf"(?:{_INTEGER}\s*/\s*{_INTEGER}|{_NUMBER})%?"
# Shared with inventory anchoring. A written quantity cannot be a unit descriptor.
SMALL_NUMBERS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                 "fourteen fifteen sixteen seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBER_WORDS = frozenset(SMALL_NUMBERS + TENS + "hundred thousand million billion trillion dozen half quarter twice double".split())
_SURFACE = re.compile(rf"(?<![\w.])(?P<sign>[+−-]\s*(?:\$\s*)?)?(?P<value>{_LITERAL})")
# SI m is a metre. Minutes use min. A bound variable takes precedence in the parser.
_SHORT_UNITS = {"m": "meter", "h": "hr", "g": "gram", "l": "liter", "s": "second"}
_ABBR = "(?ai:" + "|".join((*_SHORT_UNITS, *"min hr ft in lb oz kg km cm mm mg ml".split())) + ")"
UNIT_ABBREVIATION = re.compile(_ABBR + r"(?!\w|[.,]\d|%)")
_QUANTITY_END = re.compile(r"\d\s*" + _ABBR + "$")
_TRANSLATE = str.maketrans("×÷−", "*/-")
_MAX_LENGTH = 2048


def is_valid_scalar_integer(answer_str: str) -> tuple[bool, Optional[int]]:
    if not isinstance(answer_str, str):
        return False, None
    literal = answer_str.strip().replace("−", "-")
    if len(literal) > 64 or not re.fullmatch(rf"[+-]?{_INTEGER}", literal):
        return False, None
    return True, int(literal.replace(",", ""))


def _bounded(value: Rational) -> Rational:
    if max(int(value.p).bit_length(), int(value.q).bit_length()) > 256:
        raise ValueError("rational exceeds size bound")
    return value


def parse_number(token: str) -> Rational:
    """One signed decimal, fraction or percentage. No expressions."""
    if type(token) is int:
        return _bounded(Rational(token))
    if isinstance(token, Rational):
        return _bounded(token)
    if not isinstance(token, str) or len(token) > 64:
        raise ValueError("invalid number")
    token = token.strip().replace("−", "-")
    if not re.fullmatch(rf"[+-]?{_LITERAL}", token):
        raise ValueError("invalid number")
    scale = 100 if token.endswith("%") else 1
    integer = token.rstrip("%").replace(",", "")
    if "/" in integer:
        numerator, denominator = map(int, integer.split("/"))
        if not denominator:
            raise ValueError("zero denominator")
    else:
        numerator = int(integer.replace(".", ""))
        denominator = 10 ** len(integer.partition(".")[2])
    return _bounded(Rational(numerator, scale * denominator))


def number_spans(text: str):
    """Yield complete numeric token intervals and their normalized values."""
    for match in _SURFACE.finditer(text):
        start, end = match.span()
        if (re.search(r"\d,$", text[max(0, start-2):start])
                or re.match(r"\w|[.,]\d|%", text[end:end+2]) and not UNIT_ABBREVIATION.match(text, end)):
            continue
        sign = match["sign"] or ""
        if sign:
            before = text[max(0, start-64):start].rstrip()
            if before.endswith(tuple("0123456789)")) or _QUANTITY_END.search(before):
                start, sign = match.start("value"), ""
        try:
            value = parse_number(("-" if sign.startswith(("-", "−")) else "") + match["value"])
        except ValueError:
            continue
        yield start, end, str(value)


def grounded_numbers(text: str) -> list[str]:
    return [value for _, _, value in number_spans(text)]


def check_explicit_answer_surface(text: str, target_int: int) -> bool:
    return type(target_int) is int and any(
        is_valid_scalar_integer(text[a:b].replace("$", "")) == (True, target_int)
        for a, b, _ in number_spans(text)
    )


# A key names the numerator and denominator in that order. Contextual
# conventions never participate in automatic physical conversions.
PHYSICAL_CONVERSIONS = MappingProxyType({
    "in/ft": 12, "min/hr": 60, "hr/day": 24, "day/wk": 7, "cent/USD": 100,
    "cent/penny": 1, "cent/nickel": 5, "cent/dime": 10, "cent/quarter": 25,
})
CONTEXTUAL_CONVENTIONS = MappingProxyType({
    "day/month": 30, "wk/month": 4, "bracelet/pair": 2, "journey/round_trip": 2,
})
_ALIASES = {
    **_SHORT_UNITS, "metre": "meter", "litre": "liter",
    "$": "USD", "usd": "USD", "dollar": "USD", "¢": "cent",
    "feet": "ft", "foot": "ft", "inch": "in", "inches": "in",
    "minute": "min", "hour": "hr", "week": "wk", "year": "yr", "sec": "second",
    "kilometer": "km", "kilometre": "km", "kilogram": "kg", "milliliter": "ml",
    "millilitre": "ml", "gal": "gallon",
    "fluid_ounce": "fluid_oz", "ounce": "oz", "pound": "lb", "person": "person", "people": "person",
    "scalar": "1", "dimensionless": "1",
    "ratio": "1", "factor": "1", "%": "1", "percent": "1",
}
_UNIT_ATOM = r"(?:[A-Za-z][A-Za-z_-]{0,31}|[$¢%1])"
_UNIT_TOKEN = re.compile(rf"({_UNIT_ATOM})(?:\^([1-9]))?")
Dimensions = tuple[tuple[str, int], ...]


# Ambiguous endings (-ies, -ves, -oes) cannot be stripped uniformly.
# Inflect the head only, preserving modifiers such as the name in Mars_bar.
_IRREGULAR = {
    "cookies": "cookie", "pies": "pie", "brownies": "brownie", "movies": "movie",
    "loaves": "loaf", "halves": "half", "knives": "knife", "leaves": "leaf",
    "tomatoes": "tomato", "potatoes": "potato", "feet": "foot", "people": "person",
}


def _singular(word: str) -> str:
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("xes", "ches", "shes", "sses")):
        return word[:-2]
    if len(word) > 2 and word.endswith("s") and not word.endswith(("ss", "us")):
        return word[:-1]
    return word


def _atom(name: str) -> str:
    name = re.sub(r"(?<=[a-z])-(?=[a-z])", "_", name.lower())
    if "-" in name:
        raise ValueError("invalid unit atom")
    if name in _ALIASES:
        return _ALIASES[name]
    prefix, sep, head = name.rpartition("_")
    name = prefix + sep + _singular(head)
    return _ALIASES.get(name, name)


def _dimensions(powers: Counter) -> Dimensions:
    if len(powers) > 16 or any(abs(power) > 16 for power in powers.values()):
        raise ValueError("dimension bound")
    return tuple(sorted((key, power) for key, power in powers.items() if power))


def quantity_dimensions(unit: str) -> Dimensions:
    """Parse products and left-associative quotients without inferring rates."""
    if not isinstance(unit, str) or len(unit) > 128:
        raise ValueError("invalid unit")
    unit = re.sub(r"\s+per\s+", "/", unit.strip().replace("·", "*"), flags=re.I)
    unit = re.sub(r"^\$\s*(?=[A-Za-z])", "", unit)  # $USD, $dollars, but keep $/item
    powers = Counter()
    sign = 1
    for token in re.split(r"([*/])", unit):
        if token in ("*", "/"):
            sign = 1 if token == "*" else -1
            continue
        match = _UNIT_TOKEN.fullmatch(token.strip())
        if not match:
            raise ValueError("invalid unit atom")
        name = _atom(match[1])
        if name != "1":
            powers[name] += sign * int(match[2] or "1")
    return _dimensions(powers)


def combine_dimensions(left: Dimensions, op: str, right: Dimensions) -> Dimensions:
    if op in ("+", "-"):
        if left != right:
            raise ValueError("incompatible addends")
        return left
    if op not in ("*", "/"):
        raise ValueError("unsupported operation")
    powers = Counter(dict(left))
    for name, exponent in right:
        powers[name] += exponent if op == "*" else -exponent
    return _dimensions(powers)


def _unit_text(dims: Dimensions) -> str:
    numerator = "*".join(name for name, k in dims for _ in range(k)) or "1"
    return numerator + "".join("/" + name for name, k in dims for _ in range(-k))


def canonical_unit(unit: str) -> str:
    return _unit_text(quantity_dimensions(unit))


def matches_display_unit(display: str, actual: str) -> bool:
    """A result may omit a denominator established by the typed inputs."""
    unit = canonical_unit(actual)
    return canonical_unit(display) in (unit, unit.partition("/")[0])


# Exact scales. US liquid measures and avoirdupois mass are distinct.
# Calendar months never cancel against days or weeks without a convention.
_GALLON = Rational(3785411784, 1000000)
_POUND = Rational(45359237, 100000)
_SCALES = {
    "USD": ("cent", 100), "penny": ("cent", 1), "nickel": ("cent", 5),
    "dime": ("cent", 10), "quarter": ("cent", 25),
    "min": ("second", 60), "hr": ("second", 3600), "day": ("second", 86400),
    "wk": ("second", 604800), "yr": ("month", 12),
    "in": ("meter", Rational(127, 5000)), "ft": ("meter", Rational(381, 1250)),
    "km": ("meter", 1000), "kg": ("gram", 1000), "lb": ("gram", _POUND), "oz": ("gram", _POUND/16),
    "liter": ("ml", 1000), "gallon": ("ml", _GALLON), "quart": ("ml", _GALLON/4),
    "pint": ("ml", _GALLON/8), "cup": ("ml", _GALLON/16),
}
PHYSICAL_UNITS = frozenset(_SCALES) | {u for u, _ in _SCALES.values()} | {"1"}


def _physical(dims: Dimensions):
    powers, scale = Counter(), Rational(1)
    for name, exponent in dims:
        base, factor = _SCALES.get(name, (name, 1))
        powers[base] += exponent
        scale *= Rational(factor)**exponent
    return _dimensions(powers), _bounded(scale)


def convert(value, source: str, target: str) -> Rational:
    source_dims, source_scale = _physical(quantity_dimensions(source))
    target_dims, target_scale = _physical(quantity_dimensions(target))
    if source_dims != target_dims:
        raise ValueError("no physical conversion")
    return _bounded(parse_number(value) * source_scale / target_scale)


@dataclass(frozen=True)
class MathFact:
    status: str
    source_slot: int = 0
    ast: tuple = ()
    exact_value: Optional[Rational] = None
    operands: tuple[str, ...] = ()
    dimensions: Dimensions = ()
    nontrivial: bool = False
    rhs_unit: str = ""
    tree: tuple = ()
    definition: str = ""
    evaluated: bool = False
    operand_units: tuple[str, ...] = ()
    substitution_ok: bool = False
    side_values: tuple[Rational, ...] = ()
    witnesses: tuple[tuple[int, str], ...] = ()  # numeric leaf index and local symbol
    operand_percent: tuple[bool, ...] = ()
    setup: bool = False


@dataclass(frozen=True)
class _Term:
    tree: tuple
    value: Optional[Rational]
    unit: str = ""
    children: tuple = ()
    percent: bool = False
    each: bool = False
    descriptor: str = ""

    @property
    def fraction_literal(self):
        # A stated exact rational may itself be the result of a computation.
        # Keep the division tree for binding when it occurs among the inputs.
        return (self.tree[0] == "/" and self.value.q != 1 and not self.unit
                and self.tree[1:] == (("num", str(self.value.p)), ("num", str(self.value.q))))

    def leaves(self):
        if not self.children:
            yield self
        for child in self.children:
            yield from child.leaves()


class _Contradiction(ValueError):
    pass


def _operation(left: _Term, op: str, right: _Term) -> _Term:
    a, b = left.value, right.value
    if op == "/" and b == 0:
        raise ValueError("zero divisor")
    if left.each or right.each:
        # "each" licenses the adjacent written count as the denominator.
        # The ledger must still match this exact rate against its source.
        rate, basis = (left, right) if left.each else (right, left)
        if (op != "*" or basis.each or basis.children or rate.unit in ("", "1") or basis.unit in ("", "1")
                or any(c in rate.unit + basis.unit for c in "*/")):
            raise ValueError("ambiguous rate basis")
        priced = replace(rate, unit=canonical_unit(rate.unit + "/" + basis.unit), each=False)
        left, right = (priced, basis) if left.each else (basis, priced)
    unit = left.unit or right.unit
    if op in ("+", "-") and left.unit and right.unit and left.unit != right.unit:
        try:
            scaled = convert(1 if b is None else b, right.unit, left.unit)
            b = None if b is None else scaled
        except ValueError as exc:
            raise _Contradiction("incompatible addends") from exc
    if op in ("*", "/") and unit:
        dims = combine_dimensions(quantity_dimensions(left.unit or "1"), op,
                                  quantity_dimensions(right.unit or "1"))
        unit = _unit_text(dims)
    value = None
    if a is not None and b is not None:
        if op == "+":
            value = a + b
        elif op == "-":
            value = a - b
        elif op == "*":
            value = a * b
        else:
            value = a / b
        value = _bounded(value)
    return _Term((op, left.tree, right.tree), value, unit, (left, right))


_NAME = r"[A-Za-z][A-Za-z_0-9]{0,23}"
_TOKEN = re.compile(rf"{_NUMBER}|[a-zA-Z_]\w*|\\[a-zA-Z]+|\S")
_REL = frozenset("=≈≠≤≥<>")
_OP = _REL | set("+-*/^")
_EXTRA = frozenset((r"\times", r"\cdot", r"\div", r"\frac"))
_NUMERIC = re.compile(_NUMBER)
_SYMBOL = re.compile(_NAME)
_VARIABLE = re.compile(r"(?:[A-Za-z]\d*|[A-Za-z]+_\w+)$")
_UNIT_BOUNDARY = NUMBER_WORDS | {"of", "per", "each"}


def coefficient_symbol(name, adjacent):
    """Infer only a single unreserved letter. Indexed symbols need a binding."""
    return (len(name) == 1 and _VARIABLE.fullmatch(name) and name.lower() not in _SHORT_UNITS
            and (adjacent or name.lower() in ("x", "y", "z")))


def source_tokens(text):
    """Keep source offsets on every token, including unsupported punctuation."""
    return [(m[0].translate(_TRANSLATE), m.start(), m.end()) for m in _TOKEN.finditer(text)]


def _unit_tail(words, i, unit, bindings=(), symbolic=False):
    """One quantity grammar for both region recognition and evaluation.

    Capture a descriptor even when it contains a nested count. The evaluator
    will reject the entire span rather than retry at an inner number.
    """
    descriptor = ()
    if not unit and _UNIT_TOKEN.fullmatch(words[i]) and words[i] not in bindings and (
            words[i].lower() not in ("1", "each", "of", "per")):
        start = i
        i += 1
        # Multiword count names immediately before an operator or rate marker.
        # A numeral or algebraic operand can never be part of such a name.
        while (i - start < 4 and words[i].isalpha() and not _VARIABLE.fullmatch(words[i])
               and words[i] not in bindings and words[i].lower() not in _UNIT_BOUNDARY):
            i += 1
        if words[i] not in _OP and words[i].lower() not in {"of", "per", "each"}:
            i = start + 1
        unit = "_".join(words[start:i])
        if words[i].lower() == "of":
            i += 1
            start = i
            while words[i] and (words[i][0].isalnum() or _NUMERIC.fullmatch(words[i])):
                if words[i].lower() in {"per", "each"}:
                    break
                i += 1
            descriptor = words[start:i] or [""]
    while (not symbolic and words[i] in ("/", "*", "per") and (unit or words[i] == "per")
           and _SYMBOL.fullmatch(words[i+1]) and words[i+1] not in bindings
           and not coefficient_symbol(words[i+1], True)):
        unit = (unit or "1") + ("*" if words[i] == "*" else "/") + words[i+1]
        i += 2
    return i, unit, descriptor


def expression_spans(text):
    """Maximal connected expressions, including invalid and incomplete ones."""
    tokens = source_tokens(text)
    words = [t[0] for t in tokens] + [""] * 4
    # Hyphenated prose and parenthetical prose cannot start numeric operands.
    for i, (op, _, end) in enumerate(tokens):
        rhs, after = words[i+1:i+3]
        if op in ("-", "(") and rhs.isalpha() and (not _VARIABLE.fullmatch(rhs) or after.isalpha()):
            if op == "(" or tokens[i+1][1] == end:
                words[i] = " "
    start, i, active, typed = 0, 0, False, False
    while i <= len(tokens):
        prev, word, nxt = words[i-1], words[i], words[i+1]
        if _NUMERIC.fullmatch(word):
            j = i + 1 + (nxt == "%")
            coefficient = coefficient_symbol(nxt, bool(nxt) and tokens[i][2] == tokens[i+1][1])
            if coefficient:
                active = True
                i += 2
                continue
            k, unit, _ = _unit_tail(words, j, "USD" if prev == "$" else "")
            each = words[k].lower() == "each"
            k += each
            # Bare trailing prose is outside the arithmetic span. The ledger
            # independently checks the unit at this exact display boundary.
            compact = UNIT_ABBREVIATION.fullmatch(words[j]) and not (
                words[j].lower() == "in" and words[j+1].isalpha())
            if each and words[k] == "=" and not active:
                i = start = k  # a price caption, not a numeric equality
            elif (words[k] in _OP or compact or "/" in unit or
                  typed and unit.isalpha() and _atom(unit) in PHYSICAL_UNITS and unit.lower() != "in"):
                i = k
                typed = typed or bool(unit)
            else:
                i = j
            continue
        variable = _VARIABLE.fullmatch(word) and (
            prev in _OP or nxt in _OP or prev == "(" or nxt == ")" or
            _NUMERIC.fullmatch(prev) and tokens[i-1][2] == tokens[i][1])
        named = _SYMBOL.fullmatch(word) and (
            nxt in ("+", "-", "*", "/") and _NUMERIC.fullmatch(words[i+2]) and words[i+3] in _OP
            and (tokens[i][2] == tokens[i+1][1] or tokens[i+1][2] < tokens[i+2][1])
            or prev in ("+", "-", "*", "/") and nxt in _REL and i > start)
        if i == start and word in ("=", ")"):
            start += 1
        elif word in _OP or word in _EXTRA or word in ("$", "%", "(", ")", "¢") or variable or named:
            active |= (word in _EXTRA or word in _OP and i > start or
                       word == "(" and (prev[-1:].isdigit() or prev == ")"))
        else:
            if active:
                a, b = tokens[start][1], tokens[i-1][2]
                fraction = i - start == 3 and b - a <= 64 and re.fullmatch(r"(\d+)/(\d+)", text[a:b])
                if not fraction or not 0 < int(fraction[1]) < int(fraction[2]):
                    yield a, b
            start, active, typed = i + 1, False, False
        i += 1


class _Parser:
    """Bounded recursive descent over the very same source tokens."""

    def __init__(self, tokens, bindings, *, symbolic=False, allow_unbound=False):
        self.bindings = bindings
        self.symbolic = symbolic
        self.allow_unbound = symbolic or allow_unbound
        self.tokens = []
        self.pos = 0
        for i, (word, start, _) in enumerate(tokens):
            if len(self.tokens) >= 96:
                raise ValueError("token limit")
            if (i and _NUMERIC.fullmatch(tokens[i-1][0]) and
                    (word in bindings or coefficient_symbol(word, tokens[i-1][2] == start))):
                self.tokens.append("*")
            self.tokens.append(word)
        self.tokens.extend(("", ""))

    def peek(self, offset=0):
        return self.tokens[self.pos + offset]

    def take(self):
        self.pos += 1
        return self.tokens[self.pos-1]

    def eat(self, token):
        if self.peek() != token:
            return False
        self.pos += 1
        return True

    def parse(self):
        value = self.expression(0)
        if self.peek() or value.each:
            raise ValueError("trailing tokens")
        if sum(1 for _ in value.leaves()) > 32:
            raise ValueError("operand limit")
        return value

    def expression(self, depth):
        term = self.product(depth)
        while self.peek() in ("+", "-"):
            term = _operation(term, self.take(), self.product(depth))
        return term

    def product(self, depth):
        term = self.primary(depth)
        while self.peek() in ("*", "/", "("):
            if self.peek() == "(" and term.tree[0] == "var":
                raise ValueError("function calls not supported")
            op = "*" if self.peek() == "(" else self.take()
            term = _operation(term, op, self.primary(depth))
        return term

    def primary(self, depth):
        if depth > 16:
            raise ValueError("nesting limit")
        sign = self.take() if self.peek() in ("+", "-") else ""
        if self.eat("("):
            result = self.expression(depth+1)
            if not self.eat(")"):
                raise ValueError("unclosed parentheses")
        elif _SYMBOL.fullmatch(self.peek()):
            name = self.take()
            value = self.bindings.get(name)
            if value is None and (name in self.bindings or not self.allow_unbound):
                raise ValueError("unbound variable")
            result = _Term(("var", name), None if value is None else parse_number(value))
        else:
            unit = "USD" if self.eat("$") else ""
            if unit and not sign and self.peek() in ("+", "-"):
                sign = self.take()
            if not _NUMERIC.fullmatch(self.peek()):
                raise ValueError("expected operand")
            n = parse_number(sign + self.take())
            percent = self.eat("%")
            if percent:
                if unit:
                    raise ValueError("currency percent")
                n = _bounded(n / 100)
            unit, descriptor = self.read_unit(unit)
            each = self.peek().lower() == "each"
            if each:
                self.take()
            return _Term(("num", str(n)), n, unit, percent=percent, each=each, descriptor=descriptor)
        if sign == "-":
            return _operation(_Term(("num", "0"), Rational(0)), "-", result)
        return result

    def read_unit(self, unit):
        self.pos, unit, descriptor = _unit_tail(self.tokens, self.pos, unit, self.bindings, self.symbolic)
        if len(descriptor) > 6 or any(
                not re.fullmatch(r"[A-Za-z]{2,24}", word) or word in self.bindings
                or word.lower() in NUMBER_WORDS or word.lower() in {"an", "the", "of"} for word in descriptor):
            raise ValueError("ambiguous unit descriptor")
        return (canonical_unit(unit) if unit else ""), " ".join(descriptor).lower()


_OPERATIONS = {"+": "Add", "-": "Subtract", "*": "Mul", "/": "Divide"}


def tree_signature(tree: tuple) -> str:
    """Normalize only associativity and commutativity, never the result."""
    op = tree[0]
    if op in ("num", "var"):
        return tree[1]

    def flatten(node):
        if op in ("+", "*") and node[0] == op:
            for child in node[1:]:
                yield from flatten(child)
        else:
            yield tree_signature(node)

    children = [item for child in tree[1:] for item in flatten(child)]
    if op in ("+", "*"):
        children.sort()
    return _OPERATIONS[op] + "(" + ",".join(children) + ")"


def canonical_expr_signature(expr_str: str) -> Optional[str]:
    if not isinstance(expr_str, str) or len(expr_str) > _MAX_LENGTH:
        return None
    try:
        return tree_signature(_Parser(source_tokens(expr_str), {}, symbolic=True).parse().tree)
    except (ValueError, ArithmeticError):
        return None


def _reduction(original: _Term, reduced: _Term) -> bool:
    """Check substitutions and partial evaluation, with no reassociation.

    Each pair of syntax nodes can be visited at most once via its unique
    parent pair. Both trees are bounded to 32 leaves and 31 binary nodes.
    """
    if original is reduced:
        return True
    if original.descriptor and reduced.descriptor and original.descriptor != reduced.descriptor:
        return False
    value = reduced.value
    if original.unit and reduced.unit and original.unit != reduced.unit and not (
            original.children and reduced.tree[0] == "num"
            and matches_display_unit(reduced.unit, original.unit)):
        try:
            value = convert(value, reduced.unit, original.unit)
        except ValueError:
            return False
    if original.value != value:
        return False
    if reduced.tree[0] == "num" or reduced.fraction_literal:
        return True
    if reduced.tree[0] == "var":
        return original.tree == reduced.tree
    if original.tree[0] != reduced.tree[0]:
        return False
    a, b = original.children
    c, d = reduced.children
    return ((_reduction(a, c) and _reduction(b, d))
            or (original.tree[0] in ("+", "*") and _reduction(a, d) and _reduction(b, c)))


def _agree(terms, work):
    # An unlabeled side may never erase conflicting dimensions elsewhere.
    labeled = next((term for term in terms if term.unit), terms[0])
    if work.unit and work.children:
        labeled = work
    for term in terms:
        if term.unit:
            if (labeled.children and term.tree[0] == "num" and term.value == labeled.value
                    and matches_display_unit(term.unit, labeled.unit)):
                continue
            try:
                if convert(term.value, term.unit, labeled.unit) != labeled.value:
                    return False
            except ValueError:
                return False
        elif term.value != labeled.value:
            return False
    return True


def _substitutes(work: _Term, other: _Term) -> bool:
    if _reduction(work, other):
        return True
    # A pure regrouping can change the binary shape. Keep the names of bound
    # variables and do not erase any explicit unit from a replaced operand.
    return (work.value == other.value and not any(t.unit for t in work.leaves())
            and not any(t.unit for t in other.leaves())
            and tree_signature(work.tree) == tree_signature(other.tree))


def _instantiate(formula, numeric, definition):
    """Match one explicit substitution in written order, without solving for symbols."""
    if not formula.children:
        raise ValueError("missing operation")
    seen, witnesses = {}, []
    position = 0

    def visit(term, sample):
        nonlocal position
        op = term.tree[0]
        if term.children:
            if op != sample.tree[0]:
                raise ValueError("changed operation")
            a, b = term.children
            c, d = sample.children
            return _operation(visit(a, c), op, visit(b, d))
        position += 1
        if op == "num" and term == sample:
            return term
        name = term.tree[1]
        if op != "var" or name == definition or sample.tree[0] != "num":
            raise ValueError("unsupported substitution")
        if term.value is not None:  # Keep the source identity of any previous definition.
            if term.value != sample.value:
                raise _Contradiction("conflicting definition")
            return _Term(term.tree, term.value, sample.unit)
        if seen.setdefault(name, sample.value) != sample.value:
            raise _Contradiction("inconsistent substitution")
        witnesses.append((position - 1, name))
        return sample

    instantiated = visit(formula, numeric)
    return instantiated, tuple(witnesses)


def _affine(term):
    """Exact coefficient and constant of one unknown. Never solve for it."""
    if term.value is not None:
        return Rational(0), term.value
    if not term.children:
        return Rational(1), Rational(0)
    left, right = term.children
    op = term.tree[0]
    if op == "*" and left.value is not None:
        left, right = right, left
    m, b = _affine(left)
    if op in ("+", "-"):
        n, c = _affine(right)
        factor = convert(1, right.unit, left.unit) if left.unit and right.unit else 1
        if op == "-":
            factor = -factor
        return _bounded(m + factor*n), _bounded(b + factor*c)
    if right.value is None:
        raise ValueError("nonlinear constraint")
    factor = right.value if op == "*" else 1 / right.value
    return _bounded(m*factor), _bounded(b*factor)


def analyze(expression: str, bindings=None, source_slot=0) -> MathFact:
    """Check an expression or *all* links in a chain before reporting a definition.

    A bare operation is a computable plan, never evidence of a stated result.
    Bindings are read-only. Publishing a definition belongs to the caller after
    source, unit, stance and modeling checks have also succeeded.
    """
    unknown = MathFact("unknown", source_slot)
    if not isinstance(expression, str) or not 0 < len(expression) <= _MAX_LENGTH:
        return unknown
    sides = [[]]
    for token in source_tokens(expression):
        if token[0] == "=":
            sides.append([])
        else:
            sides[-1].append(token)
    if len(sides) > 16 or re.search(r"\d[eE][+-]?\d", expression):
        return unknown
    bindings = {} if bindings is None else bindings
    if not isinstance(bindings, Mapping):
        return unknown
    definition = ""
    head = sides[0][0][0] if len(sides[0]) == 1 else ""
    if len(sides) > 1 and _SYMBOL.fullmatch(head) and head not in bindings:
        definition = head
        sides.pop(0)
    try:
        setup = not definition and len(sides) == 2
        terms = [_Parser(side, bindings, allow_unbound=setup or bool(definition and i == 0 and len(sides) > 1)).parse()
                 for i, side in enumerate(sides)]
        ast = tuple(term.tree for term in terms)
        if setup and any(t.value is None for t in terms):
            # Both sides may be expressions with repeated occurrences of the
            # same symbol. If it cancels, the remaining constants must agree.
            leaves = [leaf for t in terms for leaf in t.leaves()]
            if len({t.tree[1] for t in leaves if t.value is None}) != 1 or not any(t.children for t in terms):
                return unknown
            slope, constant = _affine(_operation(terms[0], "-", terms[1]))
            if not slope and constant:
                raise _Contradiction("inconsistent constraint")
            return replace(unknown, ast=ast, setup=True, operands=tuple(t.tree[1] for t in leaves),
                           operand_units=tuple(t.unit for t in leaves))
        witnesses = ()
        if terms[0].value is None:
            terms[0], witnesses = _instantiate(terms[0], terms[1], definition)
        operations = [t for t in terms if t.children]
        work = terms[0] if witnesses else next((t for t in operations if not t.fraction_literal),
                                               (operations or terms)[0])
        status = "verified" if _agree(terms, work) else "contradicted"
        if definition:
            ast = (("var", definition),) + ast
        leaves = tuple(work.leaves())
        # A repeated unlabeled result cannot erase an earlier display unit.
        evaluated = len(ast) > 1 and any(not t.children or t is not work and t.fraction_literal
                                         for t in terms)
        output_unit = next((t.unit for t in reversed(terms) if t is not work and t.unit), "")
        if definition and len(terms) == 1:
            output_unit = work.unit
        substitution_ok = all(_substitutes(work, term) for term in terms)
        if status != "verified" or not substitution_ok:
            definition, witnesses = "", ()
        return MathFact(
            status=status, source_slot=source_slot, ast=ast, exact_value=work.value,
            operands=tuple(leaf.tree[1] for leaf in leaves),
            dimensions=quantity_dimensions(work.unit or "1"), nontrivial=bool(work.children),
            rhs_unit=output_unit if evaluated else "", tree=work.tree,
            definition=definition, evaluated=evaluated,
            operand_units=tuple(leaf.unit for leaf in leaves),
            operand_percent=tuple(leaf.percent for leaf in leaves),
            substitution_ok=substitution_ok,
            side_values=tuple(t.value for t in terms), witnesses=witnesses,
        )
    except _Contradiction:
        return MathFact("contradicted", source_slot)
    except (ValueError, ArithmeticError):
        return unknown


def verify_equation(expression: str, source_slot=0, *, environment=None) -> MathFact:
    if not isinstance(expression, str) or "=" not in expression:
        return MathFact("unknown", source_slot)
    return analyze(expression, environment, source_slot)


def verify_calculation(equation: str) -> bool:
    """Restrict manifest annotations to plain numeric calculations."""
    if not isinstance(equation, str) or len(equation) > 512 or equation.count("=") != 1:
        return False
    left, right = equation.translate(_TRANSLATE).split("=")
    if not re.fullmatch(rf"[+-]?{_NUMBER}", right.strip()) or re.search(r"[^0-9,.()+*/% \t-]", left):
        return False
    fact = verify_equation(equation)
    return fact.nontrivial and fact.status == "verified"
