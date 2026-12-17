"""Small exact polynomial fragment shared by answer aliases and completed steps.

A monomial is a sorted tuple of single-letter variables. We only divide by
nonzero rational constants, so polynomial identities preserve their domain.
Calculation keys retain the operation, even when its value is a constant.
"""

import ast
import re
import unicodedata
from fractions import Fraction

_NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)\s*%?")
_TABLE = str.maketrans({"×": "*", "·": "*", "÷": "/", "−": "-", "⁄": "/"})
_MAX_TERMS = 128


def normalize_notation(text):
    # NFKC alone turns 2² into 22. Protect exponent boundaries first.
    text = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+", lambda m: "^(" + unicodedata.normalize("NFKC", m[0]) + ")", text)
    # Preserve a mixed numeral's addition before NFKC flattens 1½ into 11/2.
    text = re.sub(r"(\d+)([¼½¾⅐-⅞])", lambda m: "(" + m[1] + "+" + unicodedata.normalize("NFKC", m[2]) + ")", text)
    text = re.sub(r"[¼½¾⅐-⅞]", lambda m: "(" + unicodedata.normalize("NFKC", m[0]) + ")", text)
    return unicodedata.normalize("NFKC", text).translate(_TABLE)


def _sum(a, b, sign=1):
    result = a.copy()
    for monomial, value in b.items():
        result[monomial] = result.get(monomial, 0) + sign * value
        if not result[monomial]:
            del result[monomial]
    return result


def _product(a, b):
    if len(a) * len(b) > _MAX_TERMS * 2:
        raise ValueError("polynomial exceeds expansion limit")
    result = {}
    for m, x in a.items():
        for n, y in b.items():
            if len(m) + len(n) > 16:
                raise ValueError("polynomial exceeds degree limit")
            k = tuple(sorted(m + n))
            result[k] = result.get(k, 0) + x * y
    return {k: v for k, v in result.items() if v}


def _op(kind, a, b):
    if kind is ast.Add:
        return _sum(a, b)
    if kind is ast.Sub:
        return _sum(a, b, -1)
    if kind is ast.Mult:
        return _product(a, b)
    if kind is ast.Div and set(b) == {()}:
        return {k: v / b[()] for k, v in a.items()}
    if kind is ast.Pow and set(b) <= {()}:
        n = b.get((), Fraction(0))
        if n.denominator == 1 and 0 <= n <= 8 and (a or n):
            result = {(): Fraction(1)}
            for _ in range(int(n)):
                result = _product(result, a)
            return result
    raise ValueError("operation outside polynomial fragment")


def _operand_key(form, poly):
    if form[0] == "Div" and form[1][0] == form[2][0] == "number":
        return ("number", str(poly.get((), 0)))
    return form


def analyze(expression):
    """Return (canonical polynomial, structural calculation key), or raise ValueError."""
    if len(expression) > 256:
        raise ValueError("expression exceeds length limit")
    source = normalize_notation(expression).strip()
    if not source or not re.fullmatch(r"[0-9a-zA-Z.()+*/^%\s-]+", source, re.ASCII):
        raise ValueError("unsupported polynomial syntax")
    if re.search(r"[a-zA-Z]\s*[a-zA-Z]|[0-9][eE][+\-]?[0-9]", source):
        raise ValueError("only single-letter variables and decimal notation are supported")
    source = re.sub(r"(?<=[0-9)%])\s*(?=[A-Za-z(])", "*", source)
    source = source.replace("^", "**")
    values = {}

    def literal(match):
        token = match[0].strip()
        if len(token) > 80:
            raise ValueError("literal exceeds length limit")
        value = Fraction(token.removesuffix("%").strip())
        key = f"_c{len(values)}"
        values[key] = value / 100 if token.endswith("%") else value
        return key + match[0][len(match[0].rstrip()):]

    try:
        tree = ast.parse(_NUMBER.sub(literal, source), mode="eval")
    except (SyntaxError, RecursionError) as error:
        raise ValueError("unsupported expression") from error
    if sum(1 for _ in ast.walk(tree)) > 120:
        raise ValueError("expression exceeds node limit")

    def visit(node):
        if isinstance(node, ast.Name):
            if node.id in values:
                value = values[node.id]
                return ({(): value} if value else {}), ("number", str(value))
            if re.fullmatch(r"[A-Za-z]", node.id):
                return {(node.id,): Fraction(1)}, ("variable", node.id)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            poly, form = visit(node.operand)
            if isinstance(node.op, ast.UAdd):
                return poly, form
            return {k: -v for k, v in poly.items()}, ("negative", form)
        if isinstance(node, ast.BinOp):
            left, first = visit(node.left)
            right, second = visit(node.right)
            op = type(node.op)
            poly = _op(op, left, right)
            if len(poly) > _MAX_TERMS or any(max(abs(v.numerator).bit_length(),
                                                  v.denominator.bit_length()) > 2048 for v in poly.values()):
                raise ValueError("polynomial exceeds size limit")
            first, second = _operand_key(first, left), _operand_key(second, right)
            if op in (ast.Add, ast.Mult):
                first, second = sorted((first, second))
            return poly, (op.__name__, first, second)
        raise ValueError("unsupported expression node")

    polynomial, structure = visit(tree.body)
    return tuple(sorted(polynomial.items())), structure


def polynomial_key(expression):
    """Canonical key for identities in the supported rational polynomial fragment."""
    return analyze(expression)[0]
