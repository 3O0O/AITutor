"""Student provenance for closed arithmetic. An exact computation alone cannot attribute a claim."""
from __future__ import annotations

import ast
import io
import tokenize


def tokens(text):
    """Compare complete mathematical tokens, preserving order, signs and operators."""
    text = text.translate(str.maketrans("−×÷", "-*/"))
    for spelling, op in ((r"\cdot", "*"), (r"\times", "*"), (r"\div", "/")):
        text = text.replace(spelling, " " + op + " ")
    out = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            s = token.string
            if token.type in (tokenize.NL, tokenize.NEWLINE):
                continue
            elif s.strip():
                # An English full stop after an integer belongs to the prose.
                out.append(s.removesuffix(".") if token.type == tokenize.NUMBER else s)
    except (tokenize.TokenError, IndentationError):
        return ()
    return tuple(out)


_OPERATORS = {"+", "-", "*", "/", "//", "^", "**", "%", "!"}


def _occurs(source, expression):
    """A subexpression which happens to end at '=' is not a complete equality."""
    for i in range(len(source) - len(expression) + 1):
        j = i + len(expression)
        if source[i:j] != expression:
            continue
        if i and source[i - 1] in _OPERATORS | {"("}:
            continue
        if j < len(source) and source[j] in _OPERATORS | {")"}:
            continue
        yield i


def _number(node):
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        node = node.operand
    return isinstance(node, ast.Constant) and type(node.value) in (int, float)


def _bound_solve(source, lhs, rhs):
    """Support an explicit one-variable solve a*x=b followed by x=c.

    Permit checking a*c=b or b/a=c. Do not infer a variable, a missing operand
    or a choice of operation from a problem, tutor message or a bare number.
    """
    left, right = (ast.parse(s.strip(), mode="eval").body for s in (lhs, rhs))
    if not isinstance(left, ast.BinOp) or not all(map(_number, (left.left, left.right, right))):
        return False
    a, b, c = [tokens(ast.unparse(x)) for x in (left.left, left.right, right)]
    if isinstance(left.op, ast.Mult):
        coefficient, target, value = a, c, b
    elif isinstance(left.op, ast.Div):
        coefficient, target, value = b, a, c
    else:
        return False
    for i, name in enumerate(source):
        if not name.isidentifier() or name in {"fact", "sqrt"}:
            continue
        if source[i:i+2+len(value)] != (name, "=") + value or i not in _occurs(source, (name, "=") + value):
            continue
        for product in (coefficient + (name,), coefficient + ("*", name), (name, "*") + coefficient):
            for equation in (product + ("=",) + target, target + ("=",) + product):
                for j in _occurs(source, equation):
                    if j + len(equation) <= i:
                        return True
    return False


def supported(text, item, spec):
    """Return evidence type or abstain. Called only on closed, evaluated relations."""
    source = tokens(text)
    if not source:
        return None
    for l, r in (("lhs", "rhs"), ("rhs", "lhs")):
        for record in (item, spec):
            claim = tokens(record[l]) + ("=",) + tokens(record[r])
            if next(_occurs(source, claim), None) is not None:
                return "student_equality"
        if _bound_solve(source, spec[l], spec[r]):
            return "student_equation_and_solution"
    return None
