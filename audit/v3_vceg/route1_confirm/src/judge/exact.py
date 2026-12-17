"""Bounded, exact polynomial arithmetic over QQ for an untrusted EXPR line.

Only a small AST is interpreted. The strings never enter eval, sympify, a
shell or a general expression parser. Every primitive returns a bounded Poly.
"""
import ast
import math
import re

import sympy as sp

X = sp.Symbol("x")
GRAMMAR = (
    "Use integer constants, parentheses, + - * / % ** and, if needed, "
    "sqrt(n) for perfect squares, isqrt(n) for floor of square root, "
    "abs(a), floor(a), ceil(a), gcd(a,b), lcm(a,b), factorial(n), "
    "binomial(n,k), divisor_count(n), ilog(n,b) for an exact integer "
    "logarithm of n to base b, solve(p) for the unique root of a linear "
    "polynomial p in x equal to zero, or coeff(p,k) for the coefficient "
    "of x**k in p. Use explicit * for multiplication."
)


def require(test):
    if not test:
        raise ValueError("outside the exact arithmetic subset")


def bounded(value):
    p = value if isinstance(value, sp.Poly) else sp.Poly(value, X, domain=sp.QQ)
    require(p.degree() <= 8)
    for c in p.all_coeffs():
        require(max(int(c.p).bit_length(), int(c.q).bit_length()) <= 256)
    return p


def scalar(p):
    require(p.degree() <= 0)
    return p.nth(0)


def integer(p):
    v = scalar(p)
    require(v.q == 1)
    return int(v)


def call(name, args):
    if name == "solve":
        p, = args
        require(p.degree() == 1)
        return -p.nth(0) / p.nth(1)
    if name == "coeff":
        p, k = args
        degree = integer(k)
        require(0 <= degree <= 8)
        return p.nth(degree)
    if name in ("abs", "floor", "ceil"):
        p, = args
        return {"abs": abs, "floor": sp.floor, "ceil": sp.ceiling}[name](scalar(p))
    if name in ("sqrt", "isqrt", "factorial", "divisor_count"):
        n, = map(integer, args)
        if name == "factorial":
            require(0 <= n <= 50)
            return sp.factorial(n)
        if name == "divisor_count":
            require(1 <= n <= 10**9)
            return sp.divisor_count(n)
        require(n >= 0)
        root = math.isqrt(n)
        require(name == "isqrt" or root * root == n)
        return root
    a, b = map(integer, args)
    if name == "binomial":
        require(0 <= b <= a <= 250)
        return sp.binomial(a, b)
    if name == "gcd":
        return math.gcd(a, b)
    if name == "lcm":
        return math.lcm(a, b)
    if name == "ilog":
        require(a > 0 and b >= 2)
        power, exact = sp.integer_log(a, b)
        require(exact)
        return power
    raise ValueError("unsupported function")


def visit(node):
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return bounded(node.value)
    if isinstance(node, ast.Name) and node.id == "x":
        return bounded(X)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        p = visit(node.operand)
        return -p if isinstance(node.op, ast.USub) else p
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        require(not node.keywords and 1 <= len(node.args) <= 2)
        return bounded(call(node.func.id, [visit(arg) for arg in node.args]))
    if isinstance(node, ast.BinOp):
        a, b = visit(node.left), visit(node.right)
        if isinstance(node.op, ast.Add):
            return bounded(a + b)
        if isinstance(node.op, ast.Sub):
            return bounded(a - b)
        if isinstance(node.op, ast.Mult):
            return bounded(a * b)
        if isinstance(node.op, ast.Div):
            denominator = scalar(b)
            require(denominator != 0)
            return bounded(a.mul_ground(1 / denominator))
        if isinstance(node.op, ast.Mod):
            n, d = integer(a), integer(b)
            require(d > 0)
            return bounded(n % d)
        if isinstance(node.op, ast.Pow):
            exponent = integer(b)
            require(0 <= exponent <= 32 and (exponent or not a.is_zero))
            if not a.is_zero:
                require(a.degree() * exponent <= 8)
            return bounded(a**exponent)
    raise ValueError("unsupported syntax")


def evaluate(expr):
    require(0 < len(expr) <= 180 and re.fullmatch(r"[A-Za-z0-9_ +*/%,()\-]+", expr))
    # Decimal integers only. Reject Python's base prefixes and numeric separators.
    require(not re.search(r"\d(?:[a-zA-Z_])", expr))
    tree = ast.parse(expr, mode="eval")
    nodes = list(ast.walk(tree))
    require(len(nodes) <= 80 and any(isinstance(n, (ast.BinOp, ast.Call)) for n in nodes))
    return str(scalar(visit(tree.body)))


def check(solution):
    record = dict(covered=False, expression=None, value=None, status="missing_or_ambiguous")
    lines = solution["text"].strip().splitlines()
    if solution["truncated"]:
        return dict(record, status="truncated")
    matches = [i for i, line in enumerate(lines) if line.strip().startswith("EXPR:")]
    if not lines or matches != [len(lines) - 1]:
        return record
    expr = lines[-1].strip()[5:].strip()
    record["expression"] = expr
    try:
        value = evaluate(expr)
    except (ArithmeticError, SyntaxError, ValueError, RecursionError):
        return dict(record, status="unsupported")
    return dict(record, covered=True, value=value, status="exact")
