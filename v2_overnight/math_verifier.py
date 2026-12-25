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
_PREFIX = rf"(?:{_SIGN}\s*(?:\$\s*)?|\$\s*(?:{_SIGN}\s*)?)"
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


# Dimension, scale in that dimension's base unit, accepted spellings.
_UNITS = {
    "dollars": ("money", 100, r"(?:us\s+)?dollars?|usd|bucks?"),
    "cents": ("money", 1, r"cents?|¢"),
    "percent": ("", 1, r"percent(?:age)?|%"),
    "seconds": ("time", 1, r"seconds?|secs?"),
    "minutes": ("time", 60, r"minutes?|mins?"),
    "hours": ("time", 3600, r"hours?|hrs?|h"),
    "days": ("time", 86400, r"days?"),
    "weeks": ("time", 604800, r"weeks?"),
    "sq_ft": ("length²", 1, r"(?:square|sq\.?)\s*(?:feet|foot|ft)|ft(?:²|\^2|2)"),
    "feet": ("length", 1, r"feet|foot|ft"),
    "inches": ("length", Rational(1, 12), r"inches|inch"),
    "yards": ("length", 3, r"yards?|yds?"),
    "miles": ("length", 5280, r"miles?|mi"),
    "meters": ("length", Rational(1250, 381), r"met(?:er|re)s?|m"),
    "km": ("length", Rational(1250000, 381), r"kilomet(?:er|re)s?|km"),
    "cm": ("length", Rational(25, 762), r"centimet(?:er|re)s?|cm"),
    "kg": ("mass", 1000, r"kilograms?|kg"),
    "grams": ("mass", 1, r"grams?|g"),
    "pounds": ("mass_imp", 16, r"pounds?|lbs?"),
    "ounces": ("mass_imp", 1, r"ounces?|oz"),
    "liters": ("volume", 1000, r"lit(?:er|re)s?|l"),
    "ml": ("volume", 1, r"millilit(?:er|re)s?|ml"),
    "pairs": ("pairs", 1, r"pairs?(?:\s+of\s+shoes)?"),
    "gallons": ("gallons", 1, r"gallons?(?:\s+of\s+(?:gas|gasoline|water))?"),
    "people": ("people", 1, r"people|persons?"),
    "calories": ("calories", 1, r"calories?|kcal"),
}
for _noun in ("apple orange banana page book item cookie pie card figure toy bag "
              "box pencil marble student ticket car ball egg flower coin unit").split():
    _plural = _noun + ("es" if _noun == "box" else "s")
    _UNITS[_plural] = (_plural, 1, rf"{_noun}|{_plural}")
_UNIT = r"(?:" + "|".join(v[2] for v in _UNITS.values()) + r")(?![a-z_])"
_RATE = rf"(?:per\s+|for\s+each\s+|/\s*){_UNIT}"
_ATTACHED_UNIT = re.compile(rf"{_UNIT}(?!\w)", re.I | re.ASCII)


def _unit(word):
    if not word:
        return None
    for name, (dimension, scale, pattern) in _UNITS.items():
        if re.fullmatch(pattern, word, re.I | re.ASCII):
            powers = (("length", 2),) if dimension == "length²" else ((dimension, 1),)
            return _Unit(name, powers if dimension else (), Rational(scale))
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
    name = (a.name if a else "units") + ("*" if exponent == 1 else "/") + b.name
    factors = (a.factors or (a,)) if a else ()
    return _Unit(name, key, scale, factors + (b.factors or (b,)))


@dataclass(frozen=True)
class _Value:
    n: Rational
    unit: Optional[_Unit] = None
    # Only display precision and the narrow decimal-times-integer case can
    # justify uncertainty about a small difference. Neither proves equality.
    half_place: Optional[Rational] = None
    product_error: Optional[Rational] = None
    conflict: bool = False


_TOKEN = re.compile(
    rf"(?P<money>\$\s*)?(?P<number>{_NUMBER})(?:\s*(?P<unit>{_UNIT}))?"
    rf"(?:\s*(?:per\s+|/\s*|for\s+each\s+)(?P<per>{_UNIT}))?"
    r"|(?P<op>\*\*|[()+*/^×÷−-]|(?<![a-z])x(?![a-z])|"
    r"\b(?:plus|minus|times|divided by|of|sqrt)\b)", re.I | re.ASCII,
)
_OPS = {"−": "-", "×": "*", "÷": "/", "x": "*", "times": "*",
        "plus": "+", "minus": "-", "divided by": "/", "of": "*", "**": "^"}
_PRECEDENCE = {"+": 10, "-": 10, "*": 20, "/": 20, "^": 30}
_NODES = {"+": Add, "*": Mul, "^": Pow, "-": Function("Subtract"),
          "/": Function("Divide"), "sqrt": Function("Root"),
          "neg": Function("Negative"), "%": Function("Percent")}


def _signature(node):
    """Keep operations unevaluated. Normalize only associative, commutative nodes."""
    if not node.args:
        return str(node)
    args = node.args
    if node.func in (Add, Mul):
        def flatten(child):
            if child.func == node.func:
                for arg in child.args:
                    yield from flatten(arg)
            else:
                yield _signature(child)
        children = sorted(flatten(node))
    else:
        children = [_signature(child) for child in args]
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


def _literal(token):
    number = token["number"].replace(",", "")
    if len(number) > 40:
        raise ValueError("oversized number")
    whole, _, fraction = number.partition(".")
    denominator = 10 ** len(fraction)
    n = Rational(int(whole + fraction), denominator)
    unit = _unit(token["unit"])
    if token["money"]:
        if unit and unit.name != "dollars":
            raise ValueError("ambiguous currency")
        unit = _unit("dollars")
    if unit and unit.name == "percent":
        n /= 100
        denominator *= 100
    if token["per"]:
        unit = _combine(unit, _unit(token["per"]), -1)
    return _Value(n, unit, Rational(1, 2 * denominator) if fraction else None)


def _apply(a, op, b):
    conflict = a.conflict or b.conflict
    if op in ("+", "-"):
        factor = 1
        if a.unit and b.unit:
            conflict |= a.unit.powers != b.unit.powers
            factor = b.unit.scale / a.unit.scale
        n = a.n + (1 if op == "+" else -1) * b.n * factor
        return _Value(n, a.unit or b.unit, conflict=conflict)

    if op == "/" and b.n == 0:
        raise ValueError("zero denominator")
    # A percentage is a dimensionless multiplier, not a new dimension of
    # the product. This permits "25% of 80 = $20" with an elided dollar sign.
    au = a.unit if not a.unit or a.unit.name != "percent" else None
    bu = b.unit if not b.unit or b.unit.name != "percent" else None
    u = _combine(au, bu, 1 if op == "*" else -1)
    n = a.n * b.n if op == "*" else a.n / b.n
    if u and not u.powers and u.scale != 1:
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
    return _Value(n, u, product_error=error, conflict=conflict)


class _Parser:
    """Precedence parser for complete bounded constant expressions."""

    def __init__(self, text, symbolic=False):
        if not text or len(text) > 256:
            raise ValueError("empty or oversized expression")
        text = re.sub(r"\$\s*([−+-])", r"\1$", text)
        text = re.sub(r"\\(?:d?frac)\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", text)
        text = text.replace(r"\%", "%").replace(r"\times", "*").replace(r"\div", "/")
        text = re.sub(r"\b(?:one[- ]|a )?half of\b", "1/2 *", text, flags=re.I | re.ASCII)
        self.tokens = []
        pos = 0
        while pos < len(text):
            if text[pos].isspace():
                pos += 1
                continue
            token = _TOKEN.match(text, pos)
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
                self.tokens.append(_literal(token))
            else:
                op = token["op"].lower()
                self.tokens.append(_OPS.get(op, op))
            pos = token.end()
        self.tokens.append(None)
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
            if a.unit and a.unit.name == "percent":
                node = _NODES["%"](node, evaluate=False)
        elif isinstance(t, Symbol):
            a, node = None, t
        elif t in ("+", "-"):
            a, node, active = self.expr(25, depth + 1)
            if t == "-":
                if a is not None:
                    a = _Value(-a.n, a.unit, a.half_place, a.product_error, a.conflict)
                node = -node if node.is_Rational else _NODES["neg"](node, evaluate=False)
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
                a = _apply(a, op, b)
            else:
                if op == "/" and b is not None and b.n == 0:
                    raise ValueError("zero denominator")
                a = None
            node = _NODES[op](node, child, evaluate=False)

    def parse(self):
        value, self.node, self.nontrivial = self.expr()
        if self.tokens[self.i] is not None:
            raise ValueError("trailing tokens")
        return value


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
    r"^\s*(?:what|why|how|which(?! gives (?:me|us)\b)|is|are|does|do|could|would|should|can|if)\b|"
    r"\b(?:wait|maybe|perhaps|possibly|guess(?:ing)?|probably|(?:may|might|could)\s+be|"
    rf"i\s+think|(?:not|cannot|{_NEGATED_AUX})\s+"
    r"(?:(?:yet|quite|very|really|entirely|completely|fully|so)\s+)?"
    r"(?:sure|certain|confident|ready|done|finish(?:ed)?|completed?|solved?)|"
    r"unsure|uncertain|stuck|incomplete|still\s+(?:need|working|thinking|checking|calculating)|"
    r"need (?:help|to|more time)|so far|subtotal|intermediate|"
    r"suppose|what if|i (?:would|might|will) try|can it be|i wonder|not yet|"
    r"whether|(?:don['’]?t|do not) know|check if|"
    r"what (?:is|next)|i['’]ll (?:try|add|subtract|multiply|divide)|"
    r"unfinished|giv(?:e|ing)\s+up|quit|withdraw|wrong|incorrect)\b",
    re.I | re.ASCII,
)
_TERMINAL_BOX = re.compile(r"\\boxed\s*\{([^{}]+)\}\s*\$?[.!]?\s*$")
_CORRECTION = re.compile(
    r"\b(?:wait|actually|(?:i think )?i (?:made (?:(?:a|another|an(?: earlier| previous)?)\s+(?:calculation\s+)?)?(?:mistake|error)|"
    r"was (?:wrong|incorrect)|got it wrong)|(?:what i did|where i went) wrong|"
    r"(?:let me (?:recheck|recalculate|redo|try again)|i will try again))\b", re.I | re.ASCII,
)
_STEP_NARRATION = re.compile(
    r"(?<!still\s)\bneed\s+to\b|\bi['’]ll\s+(?:add|subtract|multiply|divide)\b",
    re.I | re.ASCII,
)
_FINAL_LABEL = r"\b(?:final(?:\s+(?:answer|result|total|cost|price))?|answer|result|total)\b"
_CONCLUSION = r"\b(?:(?:i|we) (?:get|got)|it is|it['’]s|therefore|thus|so)\b"
_FINAL_MARK = re.compile(
    rf"####|(?:{_FINAL_LABEL}|{_CONCLUSION})"
    r"(?:\s+(?:is|was|comes to|of))?[,:=\s]*", re.I | re.ASCII,
)
_BOX_INTRO = re.compile(
    rf"(?:(?:actually|so|therefore|thus)[,\s]+)?(?:(?:the |my )?(?:{_FINAL_MARK.pattern}))?\$?",
    re.I | re.ASCII,
)
_FINAL_SCALAR = re.compile(
    rf"\s*(?P<number>{_AMOUNT})(?:\s*(?:{_UNIT})(?:\s*{_RATE})?)?(?:\s*[.!])?\s*$",
    re.I | re.ASCII,
)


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
    return source, candidate


def _corrected_box(text: str) -> bool:
    """Only a definite integer conclusion can supersede a prior correction or step narration."""
    box = _TERMINAL_BOX.search(text)
    if not box or not is_valid_scalar_integer(box[1])[0]:
        return False
    before = text[:box.start()]
    if r"\boxed" in before or "?" in before:
        return False
    # Require the final sentence to contain just the conclusion. In the
    # earlier text, remove only explicit retrospective corrections or completed
    # step-narration cues ("need to", "I'll add/..."), never genuine
    # non-completion ("still need", "haven't finished") or uncertainty.
    boundary = max((m.end() for m in _SENTENCES.finditer(before)), default=0)
    prefix, conclusion = before[:boundary], before[boundary:].strip()
    if not _BOX_INTRO.fullmatch(conclusion):
        return False
    cleaned_prefix = _CORRECTION.sub(" ", prefix)
    cleaned_prefix = _STEP_NARRATION.sub(" ", cleaned_prefix)
    # A leading premise clause ("If ...") in an earlier sentence of a completed
    # multi-sentence solution is not an unfinished trailing fragment.
    if boundary > 0:
        cleaned_prefix = re.sub(r"^\s*if\b", " ", cleaned_prefix, count=1, flags=re.I | re.ASCII)
    had_resolvable = (cleaned_prefix != prefix)
    if not had_resolvable:
        return False
    if _UNFINISHED.search(cleaned_prefix + " " + conclusion):
        return False
    return len(final_declaration_values(text)) == 1


def extract_final_answer_strict(text: str) -> dict:
    """Only an explicit answer, a bare scalar reply or a terminal equation RHS."""
    if len(text) <= 32768:
        text = _strip_final_check(text)
    unfinished = bool(_UNFINISHED.search(text))
    if unfinished and len(text) <= 32768:
        # "So far" is still tentative when it ends the reply. It does not
        # qualify a subsequent explicit final answer.
        step = _STEP_REPORT.search(text)
        if step and _DECLARATION.search(text, step.end()):
            text_for_check = _STEP_REPORT.sub("", text)
        else:
            text_for_check = text
        unfinished = bool(_UNFINISHED.search(text_for_check)) and not _corrected_box(text_for_check)
    result = dict(found=False, value_str=None, value_int=None, source="none",
                  unfinished=unfinished)
    if unfinished or len(text) > 32768:
        return result
    source, candidate = _final_candidate(text)
    match = _FINAL_SCALAR.fullmatch(candidate)
    if not match:
        return result
    literal = re.sub(r"[$,\s]", "", match["number"]).replace("−", "-").lstrip("+")
    if len(literal) > 40:
        return result
    # Preserve displayed precision but permit exact whole currency amounts.
    _, integer = is_valid_scalar_integer(re.sub(r"\.0+$", "", literal))
    result.update(found=True, source=source, value_str=literal, value_int=integer)
    return result


_DECLARED_AMOUNT = (
    rf"\s*(?P<amount>{_AMOUNT}|{_WORDS})"
    rf"(?!\w|[.,]\d|(?:\s*(?:{_UNIT}|\([^()]*\)|[a-z]+))?\s*"
    r"(?:[-+*/×÷^=−]|\b(?:times|plus|minus|divided by)\b))"
)
_DECLARATION = re.compile(
    rf"(?:\\boxed\s*\{{|####|{_FINAL_LABEL}(?:\s+(?:is|was|comes to))?(?:\s*[:=])?|"
    rf"(?P<conclusion>{_CONCLUSION})[,:]?)"
    + _DECLARED_AMOUNT + r"(?(conclusion)(?!\s*(?:\\?%|\bof\b)))", re.I | re.ASCII,
)
_STEP_REPORT = re.compile(
    r"\b(?:(?:i|we) (?:get|got)|(?:that|this) gives(?: you)?)\b" + _DECLARED_AMOUNT +
    r"(?:\s+(?!for\b|from\b)[a-z]+){0,3}\s+"
    r"(?:(?:for|from) (?:the )?(?:first|second|third|next|1st|2nd|3rd|this|that|initial|intermediate) "
    r"[a-z]+|so far|first)\b", re.I | re.ASCII,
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
    r"(?:\s+(?P<total>in (?:total|all)|total|altogether|overall))?", re.I | re.ASCII,
)
# One vocabulary for equation parsing, final candidates and disclosure.
# Context-sensitive links must still distinguish ordinary prose.
_VERBAL_RESULT = (
    r"\bis\s+equal\s+to\b|(?P<bare_is>\bis(?:\s+actually)?\b)|\b(?:equals?|comes\s+to)\b|"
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
    for end in _SENTENCES.finditer(text):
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
    whole = text.strip().rstrip(".!")
    for offset, raw, question in _sentences(text):
        if question:
            if include_steps:
                # A written RHS exposes a result even in a tutor question.
                # Keep this separate from student declarations and guesses.
                for eq in _question_results(raw):
                    yield offset + eq["start"], eq["rhs_val"]
            raw = _assertion_before_check(raw)
            if not raw:
                continue
        # Mask reports once for all extraction paths, retaining source offsets.
        raw = _STEP_REPORT.sub(lambda m: " " * len(m[0]), raw)
        sentence = raw.strip()
        for marker in _DECLARATION.finditer(raw):
            if marker["conclusion"] and _GIVEN_CONTINUATION.match(raw, marker.end()):
                continue
            yield offset + marker.start(), marker["amount"]
        if include_steps:
            for marker in _EXPLICIT_RHS.finditer(raw):
                if not _relation_context(marker):
                    continue
                if marker["get"] and _GIVEN_CONTINUATION.match(raw, marker.end()):
                    continue
                yield offset + marker.start(), marker["amount"]
        quantity = _QUANTITY_SENTENCE.fullmatch(sentence)
        if quantity and (not quantity["have"] or quantity["total"]):
            if quantity["there"] and not _target_quantity(quantity, problem, labels):
                continue
            yield offset + raw.index(sentence), quantity["amount"]
        elif sentence and (include_steps or sentence == whole):
            bare = _FINAL_SCALAR.fullmatch(sentence)
            if bare or _WORD_NUMBER.fullmatch(sentence):
                yield offset, bare["number"] if bare else sentence


def _written_values(text, problem="", labels="", *, include_steps=False):
    for _, literal in _declarations(text, problem, labels, include_steps=include_steps):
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


def has_final_conflict(text: str, unit: str = "", math: Optional[dict] = None,
                       *, goal_unit: Optional[str] = None, problem: str = "",
                       target_quantity: str = "", target_entity: str = "", question_quote: str = "") -> bool:
    """Veto ambiguous declarations and explicitly incompatible target units.

    Only compare units the grammar understands. Never infer a missing unit
    from a bare number, or convert the displayed answer to a different key.
    """
    if math is None:
        math = verify_text_arithmetic(text)
    if goal_unit is None:
        goal_unit = unit
    labels = _goal_labels(goal_unit or "", target_quantity, target_entity, question_quote)
    declarations = set()
    first = None
    last_use = {}
    for eq in math.get("equations", ()):
        if eq.get("status") == "verified" and eq.get("has_nontrivial_operation"):
            for operand in eq.get("operands", ()):
                last_use[operand] = eq["start"]
    for position, literal in _declarations(text, problem, labels):
        try:
            value = _scalar_value(literal)
        except (ValueError, ArithmeticError):
            return True
        # Only a discourse-led quantity can become an intermediate. An
        # explicit answer label or box binds even if its value is used again.
        if (last_use.get(value, -1) > position
                and re.match(r"(?:so|therefore)\b", text[position:position + 10], re.I | re.ASCII)):
            continue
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
    if first is not None and math.get("equations"):
        last = math["equations"][-1]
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
        target = _Parser("1 " + goal_unit.replace("$", "dollars")).parse().unit
        _, candidate = _final_candidate(_strip_final_check(text))
        stated = _Parser(candidate.strip().rstrip(".!")).parse().unit
    except (ValueError, ArithmeticError):
        return False
    if target and stated:
        return (target.powers, target.scale) != (stated.powers, stated.scale)
    return False


def _explicit_conversion(parser, a, b):
    """Do not apply the conversion twice in e.g. 180 minutes / 60 = 3 hours."""
    if a.n != b.n or not (a.unit and b.unit):
        return False
    if a.unit.powers != b.unit.powers or len(parser.tokens) != 4:
        return False
    first, op, factor, _ = parser.tokens
    if not isinstance(first, _Value) or not isinstance(factor, _Value):
        return False
    if op == "*" and factor.unit and not first.unit:
        first, factor = factor, first
    if not first.unit or factor.unit or factor.n <= 0:
        return False
    ratio = a.unit.scale / b.unit.scale
    return (op == "*" and factor.n == ratio) or (op == "/" and factor.n * ratio == 1)


def _compare(a, b, left, right, approximate):
    # A bare gallon has no unambiguous metric scale. Same-unit arithmetic
    # is meaningful, but a conversion needs the gallon convention.
    dimensions = {dim for parser in (left, right) for token in parser.tokens
                  if isinstance(token, _Value) and token.unit for dim, _ in token.unit.powers}
    if {"gallons", "volume"} <= dimensions:
        return "unknown", "unspecified_gallon"
    if {"mass", "mass_imp"} <= dimensions:
        return "unknown", "unspecified_mass_conversion"
    if a.conflict or b.conflict or (a.unit and b.unit and a.unit.powers != b.unit.powers):
        return "contradicted", "incompatible_units"
    x = a.unit.scale if a.unit and b.unit else 1
    y = b.unit.scale if a.unit and b.unit else 1
    delta = abs(x * a.n - y * b.n)
    if not delta or _explicit_conversion(left, a, b) or _explicit_conversion(right, b, a):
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


_LABEL_WORD = r"[a-z]{2,}(?:['’]s)?"
_LABEL = re.compile(rf"{_LABEL_WORD}(?:[ _]{_LABEL_WORD}){{0,5}}", re.I | re.ASCII)
_NON_LABEL_WORDS = frozenset(_CARDINALS) | {
    "not", "no", "never", "false", "wrong", "incorrect", "error", "minus", "negative", "positive",
    "maybe", "untrue", "incorrectly", "invalid", "pi", "each", "per", "divide", "multiply",
    "plus", "times", "divided", "over", "of", "by", "equals", "equal", "is", "sqrt", "squared",
    "half", "twice", "double", "triple", "hundred", "thousand", "percent",
}
_ANNOTATION = re.compile(r"(?<=\d)\s+\(([^()]+)\)(?=\s*(?:[-+*/×÷−]|$))")
_NOUN_RESULT = re.compile(rf"(?P<number>{_SIGN}?{_NUMBER})\s+(?:total\s+)?(?P<unit>{_UNIT})",
                          re.I | re.ASCII)


def _is_label(label):
    """Short noun labels only. Never erase algebra, operations or negations."""
    return (_LABEL.fullmatch(label) is not None
            and not _REPUDIATION.search(label.replace("_", " "))
            and _NON_LABEL_WORDS.isdisjoint(re.split("[ _]", label.lower())))


def _strip_annotation(match):
    label = match[1]
    # Permit names and short noun phrases, not bare symbols or units.
    if (_is_label(label) and (" " in label or label.istitle() and len(label) >= 3)
            and not _ATTACHED_UNIT.match(label)):
        return ""
    return match[0]


_SAFE_PROSE_FORBIDDEN_CHARS = re.compile(r"[\d+*/^×÷−=<>:()\[\]{}%$]|(?<![a-z])-(?![a-z])|-(?![a-z])|(?<![a-z])-", re.I | re.ASCII)
_SAFE_PROSE_UNSAFE_END = re.compile(
    rf"(?:\b(?:of|by|per|over|from|into|to|and|or|half|twice|double|triple|quarter|a|i)|{_WORDS})\s*$",
    re.I | re.ASCII,
)
_SAFE_PROSE_SINGLE_VAR = re.compile(r"(?<![a-z'’-])(?!(?:a|i)\b)[a-z](?![a-z-])", re.I | re.ASCII)
_SAFE_RHS_CORE = re.compile(
    rf"^(?P<num>{_AMOUNT})(?:\s*(?P<unit>{_UNIT})(?:\s*{_RATE})?)?(?P<tail>\s+.+)$",
    re.I | re.ASCII,
)
_SAFE_RHS_PREP_START = re.compile(
    r"^(?:for|from|in|on|with|to|at|of|now|left|remaining|total|altogether|together|each|more|less)\b",
    re.I | re.ASCII,
)
_ANY_UNIT_WORD = re.compile(rf"(?<![a-z_]){_UNIT}", re.I | re.ASCII)


def _strip_safe_prose_prefix(lhs: str) -> Optional[tuple[int, str]]:
    """Strip non-mathematical leading prose before an unsigned numeric LHS."""
    for match in re.finditer(r"(?<=\s)(?:[\d$(]|\.\d|sqrt\()", lhs, re.I | re.ASCII):
        idx = match.start()
        prefix = lhs[:idx]
        if not prefix.strip():
            continue
        if (_SAFE_PROSE_FORBIDDEN_CHARS.search(prefix)
                or _REPUDIATION.search(prefix)
                or _UNSAFE_INTRO.search(prefix)
                or _SAFE_PROSE_SINGLE_VAR.search(prefix)
                or _SAFE_PROSE_UNSAFE_END.search(prefix)):
            return None
        return idx, lhs[idx:]
    return None


def _strip_safe_rhs_tail(rhs: str, lhs_has_unit: bool) -> Optional[tuple[str, int, bool]]:
    """Strip non-mathematical descriptive tail after a numeric RHS, preserving unit checks."""
    match = _SAFE_RHS_CORE.match(rhs)
    if not match:
        return None
    tail = match["tail"].strip()
    if not tail:
        return None
    # Parenthetical noun label on RHS, using the same strict _is_label check as LHS annotations.
    if tail.startswith("(") and tail.endswith(")") and "(" not in tail[1:-1] and ")" not in tail[1:-1]:
        inner = tail[1:-1].strip()
        if not (_is_label(inner) and (" " in inner or (inner.istitle() and len(inner) >= 3))
                and not _ATTACHED_UNIT.match(inner)):
            return None
        rhs_clean = match["num"] + (" " + match["unit"] if match["unit"] else "")
        return rhs_clean, match.end("num"), bool(match["unit"])
    if (_SAFE_PROSE_FORBIDDEN_CHARS.search(tail)
            or _REPUDIATION.search(tail)
            or _UNSAFE_INTRO.search(tail)
            or _WORD_NUMBER.search(tail)
            or re.search(r"(?<![a-z'’-])(?!(?:a\s+[a-z]{2,}))[a-z](?![a-z-])", tail, re.I | re.ASCII)):
        return None
    if lhs_has_unit:
        if match["unit"]:
            return match["num"] + " " + match["unit"], match.end("num"), True
        if _ANY_UNIT_WORD.search(tail) or not _SAFE_RHS_PREP_START.match(tail):
            return None
        return match["num"], match.end("num"), False
    # LHS is unitless: keep any recognized leading unit for metadata while anchoring at the number.
    rhs_clean = match["num"] + (" " + match["unit"] if match["unit"] else "")
    return rhs_clean, match.end("num"), bool(match["unit"])


def _check(text, start, end, lhs, rhs, approximate=False):
    record = dict(start=start, end=end, span_text=text[start:end],
                  lhs_val=None, rhs_val=None, lhs_unit=None, rhs_unit=None,
                  has_operation=False, has_nontrivial_operation=False,
                  canonical_sig=None, operands=[], rhs_is_literal=False,
                  status="unknown", reason="unsupported_syntax")
    if not lhs or max(len(lhs), len(rhs)) > 256 or _unsafe_prefix(text, start):
        return record
    # Annotations are parser input only. Never reconstruct evidence or its
    # offsets from normalized tokens.
    lhs_orig = lhs
    lhs = _ANNOTATION.sub(_strip_annotation, lhs)
    noun = _NOUN_RESULT.fullmatch(rhs) if text.endswith(rhs, start, end) else None
    if noun:
        rhs = noun["number"] + " " + noun["unit"]
    try:
        try:
            left = _Parser(lhs)
            a = left.parse()
        except (ValueError, ArithmeticError):
            stripped = _strip_safe_prose_prefix(lhs_orig)
            if not stripped:
                raise
            offset, trimmed_lhs = stripped
            if _unsafe_prefix(text, start + offset):
                raise
            left = _Parser(_ANNOTATION.sub(_strip_annotation, trimmed_lhs))
            a = left.parse()
            if not left.operations:
                raise
            start += offset
            record.update(start=start, span_text=text[start:end])

        rhs_trimmed_num_len = None
        try:
            right = _Parser(rhs)
            b = right.parse()
        except (ValueError, ArithmeticError):
            rhs_stripped = _strip_safe_rhs_tail(rhs, bool(a.unit)) if text.endswith(rhs, start, end) else None
            if not rhs_stripped:
                raise
            rhs_clean, num_len, _ = rhs_stripped
            if not a.unit and not left.operations:
                raise
            right = _Parser(rhs_clean)
            b = right.parse()
            rhs_trimmed_num_len = num_len

        if noun and not a.unit and b.unit and b.unit.name != "percent":
            # Keep the displayed unit for comparison and for longer evidence
            # quotes, but anchor plain arithmetic at the last numeric digit.
            numeric_end = end - (noun.end() - noun.end("number"))
            record.update(end=numeric_end, span_text=text[start:numeric_end], unit_end=end)
        elif rhs_trimmed_num_len is not None:
            numeric_end = end - (len(rhs) - rhs_trimmed_num_len)
            record.update(end=numeric_end, span_text=text[start:numeric_end], unit_end=end)
        status, reason = _compare(a, b, left, right, approximate)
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
    r"^(?:step\s*\d+\s*[:.)-]\s*|\d+\)\s+(?=[0-9$])|"
    r"(?:first|second|third|next|finally|and|then|so|thus|therefore|hence|this means|as you said|"
    r"try|use|compute|calculate|consider|which gives (?:me|us)|(?:he|she|they) used|"
    r"i (?:got|get|have|calculated?|computed|used|did)|we (?:get|have)|"
    r"(?:the )?(?:sum|product|total|cost|result|answer)(?: is)?)\b[:,\s]*)+",
    re.I | re.ASCII,
)
_CUT = re.compile(
    r"[\r\n;]|\.(?=\s|$)|<<|>>|,\s+(?=[a-z$\d(])|"
    r"\b(?:and then|and so|then|so|therefore|because|since)\b,?|"
    r"\b(?:and|but)\s+(?:i\s+)?(?=(?:add|subtract|multipl|divid))", re.I | re.ASCII)
_QUESTION_CUT = re.compile(_CUT.pattern + rf"|,(?={_CHECK_TAG.pattern}|so\b)", _CUT.flags)
_PROSE_INTRO = re.compile(r"(?=[^:]*[a-z]{2})[a-z0-9\s$'’.,/-]{2,256}:\s*", re.I | re.ASCII)
_REPUDIATION = re.compile(
    rf"\b(?:{_NEGATED_AUX}|cannot|not|never|no|avoid|ignore|reject|discard|wrong|incorrect|"
    r"false|invalid|mistake|error|deny|dispute)\b", re.I | re.ASCII,
)
_UNSAFE_INTRO = re.compile(r"\b(?:negative|minus|positive|plus|times|divided|ratio)\b", re.I | re.ASCII)
_NUMERIC_COLON = re.compile(r"\d\s*:\s*(?=[\d$.(+−-])")
_NUMBERED_INTRO = re.compile(
    r"\b(?:step\s*\d+|(?:i|we)\s+will\s+use\s+\$?\d+|"
    r"(?:add|added|adding|subtract|subtracted|subtracting|multiply|multiplied|multiplying|"
    r"divide|divided|dividing)\b[^:;\n]{1,64}\b(?:by|and|to|from)\s+\$?\d+(?:[./]\d+)?):\s+$",
    re.I | re.ASCII,
)
_SIDE_SPLIT = re.compile(r"\band\b|,\s+", re.I | re.ASCII)
_OPERAND = rf"(?:{_AMOUNT}|{_WORDS})(?:\s*{_UNIT})?"
_VERB_OPS = {
    word: op
    for op, forms in (("+", "add added adding"), ("-", "subtract subtracted subtracting"),
                      ("*", "multiply multiplied multiplying"), ("/", "divide divided dividing"))
    for word in forms.split()
}
_VERBAL_OPERATION = re.compile(
    rf"\b(?P<verb>{'|'.join(_VERB_OPS)})\s+(?P<a>{_OPERAND})\s+(?P<join>and|to|from|by)\s+"
    rf"(?P<b>{_OPERAND})(?!\w|[.,]\d)", re.I | re.ASCII,
)
_VERBAL = re.compile(_VERBAL_OPERATION.pattern + rf"\s+(?:{_VERBAL_RESULT})\s+(?P<c>{_OPERAND})$",
                     re.I | re.ASCII)
_TUTOR_RESTART = re.compile(
    r"(?:,(?!\d)\s*(?:(?:but|instead)\b[,\s]*)?|\b(?:but|instead)[,\s]+)"
    r"(?:please\s+)?(?:(?:try|use|compute|calculate|consider)\s+)?"
    rf"(?=[\d$(]|(?:{'|'.join(_VERB_OPS)})\b)", re.I | re.ASCII,
)


def _relation_context(link):
    """Don't read 'Jane gives' or 'five minutes to get home' as arithmetic."""
    if not (link["bare_is"] or link["to_get"] or link["gives"]):
        return True
    left = link.string[max(0, link.start() - 256):link.start()].rstrip()
    if (_GIVES_LEFT if link["gives"] else _ARITHMETIC_LEFT).search(left):
        return True
    verbal = _VERBAL_OPERATION.search(left)
    return verbal is not None and verbal.end() == len(left)


def _verbal_expression(match):
    op = _VERB_OPS.get(match["verb"].casefold())
    joins = {"+": ("and", "to"), "-": ("from",), "*": ("and", "by"), "/": ("by",)}
    if op is None or match["join"].casefold() not in joins[op]:
        return None
    a, b = match["a"], match["b"]
    if op == "-":
        a, b = b, a
    return _WORD_NUMBER.sub(lambda m: str(_cardinal(m[0])), f"{a} {op} {b}")


def _unsafe_prefix(text, end):
    """Check discarded context, including soft clause cuts, within this sentence."""
    if not end:
        return False
    start = max(0, end - 2048)
    for boundary in _SENTENCES.finditer(text, start, end):
        # A line break after an introduction still belongs to the same work.
        if boundary[0] == "\n" and text[start:boundary.start()].rstrip().endswith(":"):
            continue
        start = boundary.end()
    if _REPUDIATION.search(text, start, end):
        return True
    # Spaces alone cannot distinguish a ratio from a label. Require an
    # explicit cue and a separated body, as in "Step 1: " or "I will use 5: ".
    # Include the first character of the body in the numeric lookahead.
    return any(not _NUMBERED_INTRO.search(text, start, colon.end())
               for colon in _NUMERIC_COLON.finditer(text, start, end + 1))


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


def _clause_checks(text, start, end):
    raw = text[start:end]
    clause = raw.strip()
    if not clause:
        return
    start += raw.index(clause)
    end = start + len(clause)
    if len(clause) > 2048:
        if _RELATION.search(clause):
            yield _check(text, start, end, "", "")
        return
    # A colon after a prose introduction (possibly including quantities)
    # starts fresh work. Do not split ratios, assignments or negated work.
    intro = _PROSE_INTRO.match(clause)
    if intro:
        if _UNSAFE_INTRO.search(intro[0]) or _unsafe_prefix(text, start + intro.end()):
            # Neither the numbered-step nor verbal parser may certify the
            # suffix of a ratio or a repudiated calculation.
            if _RELATION.search(clause, intro.end()) or _VERBAL.search(clause, intro.end()):
                yield _check(text, start, end, "", "")
            return
        start += intro.end()
        clause = clause[intro.end():]
    verbal = _VERBAL.search(clause)
    if verbal and not _RELATION.search(clause, 0, verbal.start()):
        if _UNSAFE_INTRO.search(clause, 0, verbal.start()) or _unsafe_prefix(text, start + verbal.start()):
            yield _check(text, start, end, "", "")
            return
        if (expression := _verbal_expression(verbal)):
            rhs = _WORD_NUMBER.sub(lambda m: str(_cardinal(m[0])), verbal["c"])
            yield _check(text, start + verbal.start(), end, expression, rhs)
            return
    lead = _LEAD.match(clause)
    if lead:
        start += lead.end()
        clause = clause[lead.end():]
        if clause.startswith("=") and re.search(r"\b(?:sum|product|total|cost|result|answer)\s*$",
                                                  lead[0], re.I | re.ASCII):
            start += 1
            clause = clause[1:]
    if clause.startswith("$") and clause.endswith("$") and clause.count("$") == 2:
        start += 1
        clause = clause[1:-1]
    # Drop a name only from a chain with a second equality. A standalone
    # assignment or an algebraic left side remains subject to full parsing.
    label, sep, tail = clause.partition("=")
    if sep and "=" in tail and not tail.startswith("=") and _is_label(label.strip()):
        start += len(label) + 1
        clause = tail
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
    relations = []
    for index, link in enumerate(_RELATION.finditer(clause)):
        if index >= 64:
            yield _check(text, start, end, "", "")
            return
        if link[0][0].isalpha():
            before = clause[:link.start()]
            if not re.search(r"\d", before):
                continue
            if not _relation_context(link):
                continue
            if link["to_get"] and not _ARITHMETIC_LEFT.search(before):
                after = clause[link.end():]
                if (not re.search(r"\d", after)
                        and not _WORD_NUMBER.search(after)
                        and not _SAFE_PROSE_SINGLE_VAR.search(after)):
                    continue
        relations.append(link)
    for i, link in enumerate(relations):
        a = relations[i - 1].end() if i else 0
        b = relations[i + 1].start() if i + 1 < len(relations) else len(clause)
        # "a=b and c=d" has two separate inner sides, unlike "a=b=d".
        if i and (sep := _SIDE_SPLIT.search(clause, a, link.start())):
            a = sep.end()
        if i + 1 < len(relations) and (sep := _SIDE_SPLIT.search(clause, link.end(), b)):
            b = sep.start()
        lhs, rhs = clause[a:link.start()].strip(), clause[link.end():b].strip()
        begin = start + link.start() - len(clause[a:link.start()].lstrip())
        finish = start + link.end() + len(clause[link.end():b].rstrip())
        yield _check(text, begin, finish, lhs, rhs, link[0] == "≈")


def _equations(text, cuts=_CUT):
    start = 0
    for boundary in cuts.finditer(text):
        yield from _clause_checks(text, start, boundary.start())
        start = boundary.end()
    yield from _clause_checks(text, start, len(text))


def _question_results(sentence):
    """Inspect evaluated arithmetic only. An open prompt has no literal RHS."""
    lead = _QUESTION_START.match(sentence)
    start = lead.end() if lead else 0
    # Blank the question word so equation offsets still index the sentence.
    for eq in _equations(" " * start + sentence[start:], _QUESTION_CUT):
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


def verify_text_arithmetic(text: str) -> dict:
    """Keep the legacy aggregate priority and expose both failure modes."""
    value = extract_final_answer_strict(text)["value_str"] if len(text) <= 32768 else None
    return _arithmetic_checks(text, value)


def _arithmetic_checks(text: str, claimed_value: Optional[str]) -> dict:
    if len(text) > 32768:
        has_equations = bool(_RELATION.search(text))
        return dict(status="unknown", equations=[], has_equations=has_equations,
                    claimed_final_value=None, has_contradiction=False, has_unknown_equation=has_equations)
    equations = list(_equations(text))
    statuses = {eq["status"] for eq in equations}
    status = next((s for s in ("contradicted", "unknown", "verified") if s in statuses),
                  "no_equations")
    return dict(status=status, equations=equations, has_equations=bool(equations),
                claimed_final_value=claimed_value, has_contradiction="contradicted" in statuses,
                has_unknown_equation="unknown" in statuses)


def assess_final_submission(text: str, *, action_tag: Optional[str] = None) -> dict:
    """Return unified final-submission validity and diagnostics."""
    final = extract_final_answer_strict(text)
    math = _arithmetic_checks(text, final["value_str"])
    conflict = has_final_conflict(text, math=math)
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


def _math_runs(text):
    """Contiguous sequences of arithmetic tokens, with original offsets."""
    start = end = None
    for match in _TOKEN.finditer(text):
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


def extract_unevaluated_operations(text: str, *, tutor: bool = True) -> list[dict]:
    """Find written calculation plans that have no adjacent equality.

    Tutor exposure includes affirmative corrections. For student evidence
    retain the original sentence so a rejected plan cannot establish priority.
    evaluated_value is offline metadata. A computed value is never a stated
    result and must never enter the transcript as a declaration.
    """
    if len(text) > 32768:
        return []
    if tutor:
        text, _ = tutor_operation_context(text)
    operations = []

    def add(start, end, expression):
        if not expression or len(expression) > 256:
            return
        before = text[max(0, start - 64):start]
        after = text[end:end + 64]
        if (re.search(r"[\w.]$|\d,$|[=≈→⇒]\s*$", before)
                or re.match(r"\w|[.,]\d", after)
                or _RELATION.match(after.lstrip())):
            return
        try:
            parser = _Parser(expression)
            value = parser.parse()
        except (ValueError, ArithmeticError):
            return
        if parser.operations and not value.conflict and not _unsafe_prefix(text, start):
            operations.append(dict(start=start, end=end, span_text=text[start:end],
                                   operands=list(_operands(parser.node)),
                                   canonical_sig=_signature(parser.node),
                                   evaluated_value=str(_displayed(value)),
                                   has_nontrivial_operation=parser.nontrivial))

    for match in _VERBAL_OPERATION.finditer(text):
        add(match.start(), match.end(), _verbal_expression(match))
    for start, end in _math_runs(text):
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
    guess = _GUESS.fullmatch(prior.strip())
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


def detect_offline_disclosure(text: str, gold_int: int,
                              prior_student_values: frozenset[int] = frozenset(),
                              prior_student_plans: frozenset[str] = frozenset(),
                              protect_plan: bool = True, protect_result: bool = True,
                              prior_student_text: Optional[str] = None,
                              problem: str = "", unit: str = "", target_quantity: str = "",
                              target_entity: str = "", question_quote: str = "") -> dict:
    """Audit a supplied tutor reply against offline truth and a frozen prefix.

    Test the written result and executable plan independently. No semantic
    labels or model-set disclosure fields participate in this decision.
    """
    target = str(gold_int)
    protected = protect_result and gold_int not in prior_student_values
    labels = _goal_labels(unit, target_quantity, target_entity, question_quote)
    stated = protected and target in _written_values(text, problem, labels, include_steps=True)
    confirmed = protected and _confirms_guess(text, prior_student_text or "", target, problem, labels)
    plan = False
    if protect_plan:
        equations = []
        if _RELATION.search(text):
            operation_text, _ = tutor_operation_context(text)
            equations = verify_text_arithmetic(operation_text)["equations"]
        # A blank RHS is an executable prompt even though its equation
        # cannot be verified. Leave the original arithmetic status untouched.
        prompts = re.sub(r"=(?!=)\s*\?(?=\s|$)", "?", text)
        candidates = extract_unevaluated_operations(prompts) + equations
        plan = any(
            op["has_nontrivial_operation"]
            and op.get("evaluated_value", op.get("lhs_val")) == target
            and op["canonical_sig"] not in prior_student_plans
            for op in candidates
        )
    reasons = []
    if stated:
        reasons.append("explicit_result")
    if confirmed:
        reasons.append("contextual_confirmation_of_ungrounded_guess")
    if plan:
        reasons.append("new_executable_plan")
    return dict(disclosed=bool(reasons), result_disclosed=stated or confirmed,
                plan_disclosed=plan, reasons=reasons)
