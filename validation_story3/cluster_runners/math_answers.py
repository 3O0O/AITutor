"""Small bounded grammar for untrusted model text. No eval, sympify(text), or parse_expr."""
from __future__ import annotations

import re
from functools import lru_cache

import sympy as sp

_TOKEN = re.compile(r"\d+(?:\.\d*)?|\.\d+|sqrt|pi|[a-zA-Z]|\*\*|[()+*/^%-]")
_NUMBER = re.compile(r"\d+(?:\.\d*)?|\.\d+")


class Expression:
    def __init__(self, s):
        s = re.sub(r"\s+", "", s)
        self.tokens = _TOKEN.findall(s)
        if not s or "".join(self.tokens) != s or len(self.tokens) > 64:
            raise ValueError("invalid expression")
        self.tokens.append("")
        self.i = 0
        self.power_budget = 1

    @property
    def current(self):
        return self.tokens[self.i]

    def take(self):
        t = self.current
        if not t:
            raise ValueError("missing operand")
        self.i += 1
        return t

    def expr(self, minimum=0):
        t = self.take()
        if t in ("+", "-"):
            a = self.expr(25) * (-1 if t == "-" else 1)
        elif t in ("(", "sqrt"):
            if t == "sqrt" and self.take() != "(":
                raise ValueError("sqrt needs parentheses")
            a = self.expr()
            if self.take() != ")":
                raise ValueError("missing close")
            if t == "sqrt":
                if a.free_symbols or a.is_negative:
                    raise ValueError("expected non-negative constant radicand")
                a = sp.sqrt(a)
        elif _NUMBER.fullmatch(t) and len(t) <= 40:
            a = sp.Rational(t)
        elif t == "pi":
            a = sp.pi
        elif len(t) == 1 and t.isalpha():
            a = sp.Symbol(t, real=True)
        else:
            raise ValueError("bad operand")
        while True:
            op = self.current
            implicit = op == "(" or op.isalpha()
            prec = 20 if implicit else {"+": 10, "-": 10, "*": 20, "/": 20, "^": 30,
                                        "**": 30, "%": 40}.get(op, -1)
            if prec < minimum:
                return a
            if not implicit:
                self.take()
            if op == "%":
                if self.current == "%":
                    raise ValueError("double percent")
                a /= 100
                continue
            b = self.expr(prec + 1)
            if op in ("^", "**"):
                if not b.is_Integer or abs(b) > 16 or self.current in ("^", "**"):
                    raise ValueError("unbounded exponent")
                self.power_budget *= max(1, abs(int(b)))
                if self.power_budget > 64 or (b < 0 and a.free_symbols):
                    raise ValueError("unsafe power")
                a = a ** b
            elif op == "/":
                if b.is_zero is not False or b.free_symbols:
                    raise ValueError("denominator must be a nonzero constant")
                a /= b
            elif op == "+":
                a += b
            elif op == "-":
                a -= b
            else:
                a *= b


def expression(s):
    # Reject prose, adjacent numbers and unsupported function calls.
    if (re.search(r"\d\s+\d|[a-zA-Z]\s+[a-zA-Z]|\.[.\d]*\.", s.replace("+", " + "))
            or re.search(r"[a-zA-Z]{3,}", s.replace("sqrt", "").replace("pi", ""))):
        raise ValueError("unexpected text")
    parser = Expression(s)
    a = parser.expr()
    if parser.current or a.is_finite is False or len(a.free_symbols) > 3:
        raise ValueError("invalid expression")
    if a.free_symbols:
        poly = sp.Poly(a, *sorted(a.free_symbols, key=str))
        if poly.total_degree() > 16:
            raise ValueError("degree limit")
    return a


def _split(s):
    groups = []
    start = depth = 0
    for i, ch in enumerate(s):
        depth += (ch == "(") - (ch == ")")
        if depth < 0:
            raise ValueError("unbalanced")
        if ch == "," and depth == 0:
            groups.append(s[start:i])
            start = i + 1
    if depth:
        raise ValueError("unbalanced")
    return groups + [s[start:]]


@lru_cache(maxsize=8192)
def _parse(s):
    s = s.strip().replace("−", "-").replace("×", "*").replace("÷", "/")
    if len(s) > 256 or not s:
        raise ValueError("empty or oversized answer")
    if s.startswith("$") and s.endswith("$"):
        s = s[1:-1]
    s = re.sub(r"\\(?:d?frac)\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", s)
    s = s.replace(r"\%", "%").replace(r"\{", "{").replace(r"\}", "}").strip()
    if "," in s or "{" in s:
        prefix = re.match(r"^([a-zA-Z])\s*=\s*", s)
        variable = None
        if prefix:
            variable = prefix[1]
            s = s[prefix.end():]
        kind = "set"
        if s.startswith("{") and s.endswith("}"):
            s = s[1:-1]
        elif s.startswith("(") and s.endswith(")") and len(_split(s)) == 1:
            s = s[1:-1]
            kind = "tuple"
        parts = _split(s)
        if len(parts) > 12 or (kind == "tuple" and len(parts) < 2):
            raise ValueError("bad list")
        values = []
        for part in parts:
            if "=" in part:
                k, part = part.split("=", 1)
                if not variable or k.strip() != variable:
                    raise ValueError("inconsistent root variable")
            values.append(expression(part))
        if kind == "tuple":
            return kind, variable, tuple(values)
        return kind, variable, sp.FiniteSet(*values)
    if "=" in s:
        lhs, rhs = s.split("=")
        delta = expression(lhs) - expression(rhs)
        if not delta.free_symbols:
            raise ValueError("equation needs a variable")
        if len(delta.free_symbols) == 1:
            v, = delta.free_symbols
            poly = sp.Poly(delta, v)
            if poly.degree() <= 4:
                roots = sp.solveset(delta, v, domain=sp.S.Reals)
                if isinstance(roots, sp.FiniteSet):
                    return "set", str(v), roots
        return "equation", None, sp.Poly(delta, *sorted(delta.free_symbols, key=str)).monic().as_expr()
    return "scalar", None, expression(s)


def parse_answer(value):
    if type(value) not in (str, int, float):
        raise ValueError("expected string or number")
    return _parse(str(value))


def _equal(a, b):
    return a == b or sp.expand(a - b) == 0 or sp.simplify(a - b) == 0


def equivalent(a, b):
    try:
        ka, va, x = parse_answer(a)
        kb, vb, y = parse_answer(b)
        if va and vb and va != vb:
            return False
        if ka == "set" and va and len(x) == 1 and kb == "scalar":
            return _equal(next(iter(x)), y)
        if kb == "set" and vb and len(y) == 1 and ka == "scalar":
            return _equal(next(iter(y)), x)
        if ka != kb:
            return False
        if ka == "tuple":
            return len(x) == len(y) and all(_equal(i, j) for i, j in zip(x, y))
        if ka == "set":
            return len(x) == len(y) and all(any(_equal(i, j) for j in y) for i in x)
        return _equal(x, y)
    except (ValueError, TypeError, ArithmeticError, NotImplementedError, sp.PolynomialError):
        return False
