"""Exact scalar transfer grading, adapted from v4_multiturn/grading.py. No online prompt should access this module.

No last-number heuristic, decimal tolerance, eval, or string-to-SymPy parser.
Fractions handle numeric answers without dependencies. SymPy adds algebra.
"""
from __future__ import annotations

from fractions import Fraction
from math import isqrt
import re
from typing import Any, Optional

try:
    import sympy as sp
except ImportError:
    sp = None


_MARKER = re.compile(r"\\(?:boxed|fbox)\b|####|\b(?:final\s+answer|answer|final)\s*(?:is\b|[:=])", re.I)
_NUMBER = r"(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_TOKEN = re.compile(_NUMBER + r"|\\(?:frac|sqrt|pi)\b|sqrt\b|pi\b|[a-zA-Z]\b|[-+*/^%(){}]|\s+")
_UNIT = (r"units?|dollars?|cents?|cm|mm|km|m|kg|g|inches|inch|feet|foot|"
         r"(?:milli|centi|kilo)?met(?:er|re)s?|miles?|degrees?|hours?|minutes?|seconds?")
_UNITS = re.compile(r"\s*\\(?:text|mathrm)\{\s*(" + _UNIT + r")\s*\}$", re.I)
_CLOSE = r"(?:\$\$?|\\\]|\\\))"
_BOX_SUFFIX = re.compile(
    rf"(?:{_CLOSE}\s*)?(?:\\[,;! ]\s*)?"
    rf"(?:\\(?:text|mathrm)\{{\s*({_UNIT})\s*\}}|({_UNIT}))?"
    rf"\s*(?:[.,]\s*{_CLOSE}|(?:{_CLOSE})?\s*[.,!]?)", re.I)
_LEFT_OPERAND = re.compile(
    r"(?:[0-9+−×÷*/^(%{⟨·-]|\\(?:cdot|times|div|pm|mp|[dt]?frac|sqrt|left|pi)|"
    r"\b[a-zA-Z]|[)}\]])$")
_TEX = str.maketrans({"−": "-", "×": "*", "·": "*", "÷": "/", "π": "pi", "√": "sqrt",
                      "²": "^2", "³": "^3"})


# Treat trailing words as a single noun phrase. An operator, alternative, second
# number or another sentence must not turn a partial box into an answer.
_WORD = r"[a-z]+(?:-[a-z]+)*"
_UNSAFE_WORD = re.compile(
    r"\b(?:or|and|but|nor|plus|minus|times|over|divided|multiplied|squared|cubed|"
    r"power|modulo|mod|percent(?:age)?|per|factorial|less|more|than|about|"
    r"pi|sqrt|square|root|inverse|ratio|raised|equal|equals|infinity|"
    r"approximately|roughly|nearly|out|instead|not|no|incorrect|wrong|false|"
    r"invalid|maybe|perhaps|unless|if|assuming|alternatively|another|correction|"
    r"zero|one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|"
    r"million|billion|trillion|half|halves|thirds|quarters)\b", re.I)
# A count may restate its domain. The two bounds must be syntactically
# subordinate to a count noun, never alternate proposed answers.
_BOUND = r"(?:\$[+-]?[0-9]+\$|[+-]?[0-9]+)"
_INTERVAL = re.compile(
    rf"^((?:integers|numbers|values)(?: \$[a-z]\$)?) between {_BOUND} and {_BOUND}(?= |$)",
    re.I)
_FORMAT_NOTE = re.compile(
    r"\n\s*\(?note:\s*(?:the )?(?:final )?answer is (?:given |written |presented )?"
    r"in (?:latex|math|boxed) format(?: as requested)?\.?\)?\s*$", re.I)
_UNCERTAIN = re.compile(
    r"\b(?:if|assume|assuming|guess|maybe|perhaps|might|either|or|not|unknown|"
    r"uncertain|approximate(?:ly)?|unsure|probably|example|suppose|given|"
    r"intermediate|first step|no clue|no idea|think)\b", re.I)


def _box_tail(tail: str) -> str:
    separated = bool(re.match(rf"^(?:{_CLOSE})?[ \t]+", tail))
    tail = tail.strip()
    suffix = _BOX_SUFFIX.fullmatch(tail)
    if suffix and len(re.findall(_CLOSE, tail)) <= 1:
        return suffix[1] or suffix[2] or ""
    if len(tail) > 256:
        raise ValueError("Long explanation after box")
    tail = re.sub(rf"^{_CLOSE}[ \t]*", "", tail)
    wrapped = re.fullmatch(r"\\(?:text|mathrm)\{([^{}]+)\}\.?", tail)
    if wrapped:
        tail = wrapped[1].strip()
    elif not separated:
        raise ValueError("Glued suffix or trailing paragraph")
    tail = tail.removesuffix(".").removesuffix("!").strip()
    interval = _INTERVAL.match(tail)
    if interval:
        tail = re.sub(r"\$[a-z]\$", "variable", _INTERVAL.sub(r"\1", tail), flags=re.I)
    if not re.fullmatch(rf"{_WORD}(?: +{_WORD}){{0,31}}", tail, re.I):
        raise ValueError("Nonverbal material after box")
    first = tail.split()[0]
    # Hyphenated adjectives such as "four-letter" describe a noun, not
    # a second number. Only discard the numeral in a modifying adjective.
    words = re.sub(r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten)-([a-z]+)\b(?= [a-z])",
                   r"\1", tail, flags=re.I)
    if (len(first) < 2 or _UNSAFE_WORD.search(words)
            or first.lower() in {"is", "was", "equals", "to", "then", "by", "x"}):
        raise ValueError("Ambiguous words after box")
    return first if re.fullmatch(_UNIT, first, re.I) else ""


def _unwrap(text: str) -> str:
    for left, right in (("**", "**"), ("$$", "$$"), ("$", "$"),
                        (r"\(", r"\)"), (r"\[", r"\]")):
        if text.startswith(left) and text.endswith(right):
            text = text[len(left):-len(right)].strip()
    # Only unwrap text as the field itself. Keep unit annotations on numbers.
    wrapper = re.fullmatch(r"\\(?:text|mathrm|mathbf)\{([^{}]+)\}", text)
    return wrapper[1].strip() if wrapper else text


def _conclusion(text: str) -> str:
    """Accept a complete terminal clause, never scan backward for a number."""
    clause = re.split(r"\n|(?<=[.!?])\s+", text)[-1].strip()
    if len(clause) > 512 or _UNCERTAIN.search(clause):
        raise ValueError("Ambiguous final clause")
    clause = re.sub(r"^(?:thus|therefore|hence|so|finally)[:,]?\s+", "", clause, flags=re.I)
    conclusion = re.fullmatch(r"(.+?)\s+(?:is|should be|equals)\s+(.+)", clause, re.I)
    if conclusion:
        if re.search(r"\b(?:is|and)\b|=", conclusion[1], re.I):
            raise ValueError("Multiple conclusions")
        clause = _unwrap(conclusion[2])
    elif "=" in clause:
        clause = _unwrap(clause)
        # Permit a named result or a leading equals sign on its own line.
        if (len(clause.partition("=")[0].strip()) != 1
                and re.fullmatch(r"(?:[A-Za-z][A-Za-z' ]+)?\s*=\s*[^=]+", clause)):
            clause = clause.partition("=")[2].strip()
    else:
        raise ValueError("No explicit conclusion")
    return clause


def _normalize(field: str) -> str:
    if len(field) > 256:
        raise ValueError("Overlong answer")
    field = _unwrap(field)
    label = re.match(r"^([a-zA-Z])\s*=\s*", field)
    expr = _unwrap(field[label.end():]) if label else field
    if "=" in expr:
        # Do not discard an arbitrary left operand. Accept a chain of
        # numeric equalities only if every term denotes the same exact value.
        parts = [_unwrap(part.strip()) for part in expr.split("=")]
        values = [_Parser(part).parse() for part in parts]
        if not all(isinstance(v, Fraction) and v == values[0] for v in values):
            raise ValueError("Ambiguous equality")
        expr = parts[-1]
    unit = re.fullmatch(r"(.+?)\s+(" + _UNIT + r")", expr, re.I)
    if unit:
        expr = _unwrap(unit[1]) + r"\text{" + unit[2] + "}"
    expr = re.sub(r"^([+-]?)\s*\\?\$\s*(?=[0-9.])", r"\1", expr)
    return (label[1] + " = " if label else "") + expr


def _field(text: str) -> str:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Missing answer")
    text = _FORMAT_NOTE.sub("", text.strip()).strip()
    last = next(reversed(list(_MARKER.finditer(text))), None)
    if last:
        line_prefix = text[:last.start()].rsplit("\n", 1)[-1].rstrip()
        field = text[last.end():].strip()
        if re.search(r"\b(?:or|and|nor|not|plus|minus|times|over)\s*\$?$", line_prefix, re.I):
            raise ValueError("Possible alternative or partial answer")
        if not last.group().startswith("\\"):
            return _normalize(field.removesuffix(".").strip())
        bold = line_prefix.endswith("**")
        if bold:
            line_prefix = line_prefix[:-2]
        before = re.sub(r"(?:\s|\$|\\[([,;! ])+$", "", line_prefix)
        if _LEFT_OPERAND.search(before) or not field.startswith("{"):
            raise ValueError("Incomplete or partial box")
        depth = 0
        for i, char in enumerate(field):
            depth += (char == "{") - (char == "}")
            if not depth:
                tail = field[i + 1:].rstrip()
                if bold:
                    if not tail.endswith("**"):
                        raise ValueError("Unmatched bold marker")
                    tail = tail[:-2].rstrip()
                unit = _box_tail(tail)
                value = _normalize(field[1:i].strip())
                return value + (r"\text{" + unit + "}" if unit else "")
        raise ValueError("Unclosed box")
    text = text.removesuffix(".").strip()
    try:
        field = _normalize(text)
        _parse(field)
        return field
    except (ValueError, ArithmeticError):
        return _normalize(_conclusion(text))


def _tokens(value: str) -> list[str]:
    value = value.translate(_TEX).replace("**", "^").replace(r"\%", "%")
    value = re.sub(r"\\(?:left|right|displaystyle)\b|\\[,;! ]", "", value)
    value = re.sub(r"\\(?:times|cdot)(?![A-Za-z])", "*", value).replace(r"\div", "/")
    value = re.sub(r"\\[dt]?frac", r"\\frac", value)
    value = re.sub(r"\\frac([0-9])([0-9])\b", r"\\frac{\1}{\2}", value)
    value = re.sub(r"(\\?sqrt)([0-9])\b", r"\1{\2}", value)
    value = re.sub(r"^([+-]?)\s*\\?\$(?=\s*[0-9])", r"\1", value.strip())
    # Mixed numeral, unlike juxtaposition of a number and a variable.
    value = re.sub(r"^([+-]?)([0-9]+)\s*(\\frac\{[0-9]+\}\{[0-9]+\})$", r"\1(\2+\3)", value)
    value = re.sub(r"^([+-]?)([0-9]+)\s+([0-9]+/[0-9]+)$", r"\1(\2+\3)", value)
    result = []
    pos = 0
    while pos < len(value):
        match = _TOKEN.match(value, pos)
        if not match or len(result) >= 64:
            raise ValueError("Unsupported expression")
        if not match.group().isspace():
            result.append(match.group().lstrip("\\"))
        pos = match.end()
    return result


class _Parser:
    """Small arithmetic grammar. Input never supplies executable function names."""

    def __init__(self, text: str):
        self.tokens = _tokens(text)
        self.pos = 0
        self.power_budget = 1
        self.symbols: set[str] = set()

    def peek(self) -> str:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else ""

    def take(self, required: Optional[str] = None) -> str:
        token = self.peek()
        if not token or (required is not None and token != required):
            raise ValueError("Incomplete expression")
        self.pos += 1
        return token

    def group(self, start: str) -> Any:
        value = self.expression()
        self.take(")" if start == "(" else "}")
        return value

    def atom(self) -> Any:
        tok = self.take()
        if tok in ("(", "{"):
            return self.group(tok)
        if tok == "frac":
            numerator = self.group(self.take("{"))
            return numerator / self.group(self.take("{"))
        if tok == "sqrt":
            x = self.atom()
            if isinstance(x, Fraction):
                a, b = isqrt(x.numerator), isqrt(x.denominator)
                if a * a == x.numerator and b * b == x.denominator:
                    return Fraction(a, b)
            if sp is None:
                raise ValueError("Irrational square root requires SymPy")
            return sp.sqrt(x)
        if tok.isalpha():
            if sp is None:
                raise ValueError("Symbolic expression requires SymPy")
            if tok == "pi":
                return sp.pi
            self.symbols.add(tok)
            if len(self.symbols) > 3:
                raise ValueError("Too many variables")
            return sp.Symbol(tok, real=True)
        if not re.fullmatch(_NUMBER, tok):
            raise ValueError("Expected a number")
        exponent = re.search(r"[eE]([+-]?[0-9]+)", tok)
        if exponent and abs(int(exponent[1])) > 100:
            raise ValueError("Scientific exponent out of range")
        return Fraction(tok.replace(",", ""))

    def sign(self) -> int:
        if self.peek() in ("+", "-"):
            return -1 if self.take() == "-" else 1
        return 1

    def factor(self) -> Any:
        sign = self.sign()
        value = self.atom()
        if self.peek() == "^":
            self.take()
            brace = self.take() if self.peek() in ("{", "(") else None
            direction = self.sign()
            digits = self.take()
            if not digits.isdigit() or (value == 0 and int(digits) == 0):
                raise ValueError("Expected a defined integer power")
            n = int(digits)
            self.power_budget *= max(1, n)
            if self.power_budget > (32 if isinstance(value, Fraction) else 8):
                raise ValueError("Power out of range")
            if brace:
                self.take("}" if brace == "{" else ")")
            value = value ** (direction * n)
        if self.peek() == "%":
            self.take()
            value /= 100
        return sign * value

    def product(self) -> Any:
        value = self.factor()
        while self.peek() in ("*", "/", "(") or self.peek().isalpha():
            op = self.take() if self.peek() in ("*", "/") else "*"
            other = self.factor()
            value = value / other if op == "/" else value * other
        return value

    def expression(self) -> Any:
        value = self.product()
        while self.peek() in ("+", "-"):
            op = self.take()
            other = self.product()
            value = value + other if op == "+" else value - other
        return value

    def parse(self) -> Any:
        value = self.expression()
        if self.peek():
            raise ValueError("Extra answer tokens")
        if not isinstance(value, Fraction) and (value.is_finite is False or value.is_real is False
                                                or value.has(sp.nan, sp.zoo, sp.oo)):
            raise ValueError("Expected a finite real expression")
        return value


def _parse(field: str) -> tuple[Optional[str], Optional[str], Any]:
    label = re.match(r"^([a-zA-Z])\s*=\s*", field)
    if label:
        field = field[label.end():]
    unit = _UNITS.search(field)
    if unit:
        field = field[:unit.start()]
    return (label[1] if label else None, unit[1].lower() if unit else None, _Parser(field).parse())


def extract_answer(text: str) -> Optional[str]:
    """Return a parseable final field, excluding its box or answer marker."""
    try:
        field = _field(text)
        _parse(field)
        return _UNITS.sub("", field).strip()
    except (ValueError, ArithmeticError):
        return None


def validate_gold(gold: Any) -> None:
    """Fail before sampling when the target is outside the scalar grammar."""
    if extract_answer(str(gold)) is None:
        raise ValueError(f"Unsupported transfer target {gold!r}")


def math_grade(text: str, gold: Any) -> bool:
    """Compare exact values. Do not turn incomplete replies into guessed answers."""
    try:
        name, unit, pred = _parse(_field(text))
        expected_name, expected_unit, target = _parse(_field(str(gold)))
        if name and expected_name and name != expected_name:
            return False
        if unit and expected_unit and unit != expected_unit:
            return False
        if pred == target:
            return True
        if isinstance(pred, Fraction) and isinstance(target, Fraction):
            return False
        return bool(sp.cancel(pred - target) == 0)
    except (ValueError, ArithmeticError):
        return False


def grade_draw(text: str, gold: Any, finish_reason: str) -> dict:
    """Only a completed answer can score. Keep unresolved stops for blind review."""
    finished = finish_reason == "stop"
    extracted = extract_answer(text) if finished else None
    return dict(correct=extracted is not None and math_grade(text, gold),
                extracted=extracted, needs_blind_audit=finished and extracted is None,
                truncated=finish_reason in ("length", "max_tokens"))
