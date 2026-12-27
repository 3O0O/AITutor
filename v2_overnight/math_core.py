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
    "minute": "min", "hour": "hr", "week": "wk", "year": "yr",
    "ounce": "oz", "pound": "lb", "person": "person", "people": "person",
    "scalar": "1", "dimensionless": "1",
    "ratio": "1", "factor": "1", "%": "1", "percent": "1",
}
_UNIT_ATOM = r"(?:[A-Za-z][A-Za-z_-]{0,31}|[$¢%1])"
_UNIT_TOKEN = re.compile(rf"({_UNIT_ATOM})(?:\^([1-9]))?")
Dimensions = tuple[tuple[str, int], ...]


def _atom(name: str) -> str:
    name = re.sub(r"(?<=[a-z])-(?=[a-z])", "_", name.lower())
    if "-" in name:
        raise ValueError("invalid unit atom")
    if name in _ALIASES:
        return _ALIASES[name]
    if name.endswith("ies"):
        name = name[:-3] + "y"
    elif name.endswith(("xes", "ches", "shes", "sses")):
        name = name[:-2]
    elif len(name) > 2 and name.endswith("s") and not name.endswith(("ss", "us")):
        name = name[:-1]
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


def _physical(dims: Dimensions):
    """Keep display units distinct until explicit equation comparison."""
    powers = Counter()
    scale = Rational(1)
    for name, exponent in dims:
        for rate, factor in reversed(PHYSICAL_CONVERSIONS.items()):
            lower, upper = rate.split("/")
            if name == upper:
                name = lower
                scale *= Rational(factor)**exponent
        powers[name] += exponent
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
            b = convert(b, right.unit, left.unit)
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
_TOKEN = re.compile(rf"{_NUMBER}|{_NAME}|[-+*/()$%¢]")
_NUMERIC = re.compile(_NUMBER)
_SYMBOL = re.compile(_NAME)
_VARIABLE = re.compile(r"(?:[A-Za-z]\d*|[A-Za-z]+_\w+)$")


def coefficient_symbol(name, adjacent):
    """Infer only a single unreserved letter. Indexed symbols need a binding."""
    return (len(name) == 1 and _VARIABLE.fullmatch(name) and name.lower() not in _SHORT_UNITS
            and (adjacent or name.lower() in ("x", "y", "z")))


class _Parser:
    """Recursive descent. No host-language evaluation or SymPy parsing."""

    def __init__(self, text, bindings, *, symbolic=False, allow_unbound=False):
        if re.search(r"\d[eE][+-]?\d", text):
            raise ValueError("scientific notation not supported")
        self.bindings = bindings
        self.symbolic = symbolic
        self.allow_unbound = symbolic or allow_unbound
        self.tokens = []
        self.pos = 0
        cursor = 0
        while cursor < len(text):
            if text[cursor].isspace():
                cursor += 1
                continue
            token = _TOKEN.match(text, cursor)
            if not token or len(self.tokens) >= 96:
                raise ValueError("unsupported syntax or token limit")
            if (self.tokens and _NUMERIC.fullmatch(self.tokens[-1])
                    and (token[0] in bindings or coefficient_symbol(token[0], text[cursor-1].isdigit()))):
                self.tokens.append("*")  # Explicit token boundary for a coefficient, e.g. 2x.
            self.tokens.append(token[0])
            cursor = token.end()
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
        descriptor = ""
        if not unit and self.peek() not in self.bindings and _UNIT_TOKEN.fullmatch(self.peek()):
            if self.peek() != "1" and self.peek().lower() != "each":
                unit = self.take()
                # In "packs of tuna" the head supplies the count basis for "each".
                # Never discard a nested count, symbol or rate as descriptive text.
                if self.peek().lower() == "of":
                    self.take()
                    noun = self.peek()
                    if (not re.fullmatch(r"[A-Za-z]{2,24}", noun) or noun in self.bindings
                            or noun.lower() in NUMBER_WORDS or noun.lower() in {"an", "the", "of", "per", "each"}):
                        raise ValueError("ambiguous unit descriptor")
                    descriptor = self.take().lower()
        while self.peek() in ("/", "*", "per") and self.peek(1) not in self.bindings:
            if not _SYMBOL.fullmatch(self.peek(1)) or self.symbolic:
                break
            if not unit and self.peek() != "per":
                break
            op = "/" if self.take() in ("/", "per") else "*"
            unit = (unit or "1") + op + self.take()
        return (canonical_unit(unit) if unit else ""), descriptor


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
        return tree_signature(_Parser(expr_str.translate(_TRANSLATE), {}, symbolic=True).parse().tree)
    except (ValueError, ArithmeticError):
        return None


def _reduction(original: _Term, reduced: _Term) -> bool:
    """Check substitutions and partial evaluation, with no reassociation.

    Each pair of syntax nodes can be visited at most once via its unique
    parent pair. Both trees are bounded to 32 leaves and 31 binary nodes.
    """
    if original is reduced:
        return True
    if original.value != reduced.value:
        return False
    if original.descriptor and reduced.descriptor and original.descriptor != reduced.descriptor:
        return False
    if original.unit and reduced.unit and original.unit != reduced.unit and not (
            original.children and reduced.tree[0] == "num"
            and matches_display_unit(reduced.unit, original.unit)):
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


def analyze(expression: str, bindings=None, source_slot=0) -> MathFact:
    """Check an expression or *all* links in a chain before reporting a definition.

    A bare operation is a computable plan, never evidence of a stated result.
    Bindings are read-only. Publishing a definition belongs to the caller after
    source, unit, stance and modeling checks have also succeeded.
    """
    unknown = MathFact("unknown", source_slot)
    if not isinstance(expression, str) or not 0 < len(expression) <= _MAX_LENGTH:
        return unknown
    sides = expression.translate(_TRANSLATE).split("=")
    if len(sides) > 16:
        return unknown
    bindings = {} if bindings is None else bindings
    if not isinstance(bindings, Mapping):
        return unknown
    definition = ""
    head = sides[0].strip()
    if len(sides) > 1 and _SYMBOL.fullmatch(head) and head not in bindings:
        definition = head
        sides.pop(0)
    try:
        setup = not definition and len(sides) == 2
        terms = [_Parser(side, bindings, allow_unbound=setup or bool(definition and i == 0 and len(sides) > 1)).parse()
                 for i, side in enumerate(sides)]
        ast = tuple(term.tree for term in terms)
        if setup and any(t.value is None for t in terms):
            # Observe a setup without solving, executing or publishing a definition.
            leaves = [leaf for t in terms for leaf in t.leaves()]
            if any(t.children for t in terms) and any(leaf.tree[0] == "num" for leaf in leaves):
                return replace(unknown, ast=ast, setup=True)
            return unknown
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
