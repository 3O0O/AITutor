"""Bounded linear elimination in the unknowns, with exact rational parameters.

Each recorded pivot acts on every column of the augmented matrix, including
the identity block. The resulting left inverse and substitution into the raw
relations certify the projection. No eliminated row supplies a learner step.
"""
import ast
from fractions import Fraction
import re

import z3

from .cross_paradigm_align import (FIELDS, OPS, REL, _expr, inputs, need,
                                   symbolic_pair, tree, validate_unknowns)

ZERO = ast.Constant(value=0)
ONE = ast.Constant(value=1)


def _small(node):
    need(sum(1 for _ in ast.walk(node)) <= 96, "elimination expression budget")
    return node


def _neg(x):
    if x is ZERO:
        return ZERO
    if isinstance(x, ast.UnaryOp) and isinstance(x.op, ast.USub):
        return x.operand
    return _small(ast.UnaryOp(ast.USub(), x))


def _mul(x, y):
    if x is ZERO or y is ZERO:
        return ZERO
    if x is ONE:
        return y
    if y is ONE:
        return x
    if isinstance(x, ast.UnaryOp) and x.operand is ONE:
        return _neg(y)
    if isinstance(y, ast.UnaryOp) and y.operand is ONE:
        return _neg(x)
    return _small(ast.BinOp(x, ast.Mult(), y))


def _div(x, y):
    if x is ZERO or y is ONE:
        return x
    if isinstance(y, ast.UnaryOp) and y.operand is ONE:
        return _neg(x)
    return _small(ast.BinOp(x, ast.Div(), y))


def _sub(x, y):
    if y is ZERO:
        return x
    if x is ZERO:
        return _neg(y)
    return _small(ast.BinOp(x, ast.Sub(), y))


def _linear(node, unknowns):
    """Return coefficients and intercept. Reject nonaffinity before simplification."""
    zeros = [ZERO] * len(unknowns)
    if not set(inputs(node)) & set(unknowns):
        return [*zeros, node]
    if isinstance(node, ast.Name):
        zeros[unknowns.index(node.id)] = ONE
        return [*zeros, ZERO]
    if isinstance(node, ast.UnaryOp):
        row = _linear(node.operand, unknowns)
        return row if isinstance(node.op, ast.UAdd) else list(map(_neg, row))
    need(isinstance(node, ast.BinOp) and type(node.op) in OPS, "nonaffine relation")
    left, right = node.left, node.right
    if isinstance(node.op, (ast.Add, ast.Sub)):
        a, b = _linear(left, unknowns), _linear(right, unknowns)
        return [_sub(x, _neg(y) if isinstance(node.op, ast.Add) else y) for x, y in zip(a, b)]
    if isinstance(node.op, ast.Mult) and set(inputs(right)) & set(unknowns):
        left, right = right, left
    need(not set(inputs(right)) & set(unknowns), "nonaffine product or divisor")
    fn = _mul if isinstance(node.op, ast.Mult) else _div
    return [fn(x, right) for x in _linear(left, unknowns)]


def _eliminate(matrix, count):
    rows = [row + [ONE if i == j else ZERO for j in range(len(matrix))]
            for i, row in enumerate(matrix)]
    pivots = []
    for j in range(count):
        candidates = [(sum(1 for _ in ast.walk(rows[i][j])), i)
                      for i in range(j, len(rows)) if rows[i][j] is not ZERO]
        need(candidates, "rank-deficient affine system")
        _, selected = min(candidates)
        rows[j], rows[selected] = rows[selected], rows[j]
        pivot = rows[j][j]
        pivots.append((selected, pivot))
        rows[j] = [_div(x, pivot) for x in rows[j]]
        rows[j][j] = ONE
        for i, row in enumerate(rows):
            if i == j or row[j] is ZERO:
                continue
            rows[i] = [_sub(x, _mul(row[j], y)) for x, y in zip(row, rows[j])]
            rows[i][j] = ZERO
    return rows[:count], pivots


def _evaluate(node, env):
    result = _expr(node, env, Fraction)
    if max(result.numerator.bit_length(), result.denominator.bit_length()) > 256:
        raise ArithmeticError("oversized affine rational")
    return result


def _poles(node):
    return [n.right for n in ast.walk(node) if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div)]


class AffineSystem:
    def __init__(self, wire, names):
        names = tuple(names)
        fields = FIELDS | {"unknowns"}
        need(set(wire) in (fields, fields | {"slots"}), "unexpected affine fields")
        need(all(type(wire[k]) is str and 1 <= len(wire[k].strip()) <= 96 and wire[k].isprintable()
                 for k in ("target_entity", "target_role", "target_unit", "requested")),
             "invalid affine target")
        sorts = wire["unknowns"]
        validate_unknowns(sorts, names)
        need(len(sorts) <= 8, "affine elimination budget")
        self.sorts = sorts.copy()
        self.output = wire["requested"]
        need(self.output in sorts and 1 <= len(names) <= 32, "unbound affine projection")
        eqs, clauses = wire["equations"], wire["constraints"]
        need(type(eqs) is list and len(sorts) <= len(eqs) <= 20
             and type(clauses) is list and len(clauses) <= 16, "affine equation budget")
        cols = tuple(k for k in sorts if k != self.output) + (self.output,)
        self.relations, self.constraints, self.guards = [], [], []
        self.dependencies = set()
        matrix = []

        def component(node):
            env = {n: Fraction(1) for n in names + cols}
            need(set(inputs(node)) <= env.keys(), "unbound affine name", "unbound_symbol")
            # Validate syntax without choosing numeric parameters. A divisor
            # such as p0-p1 may legitimately vanish at an arbitrary test point.
            _expr(node, {n: z3.Real(n) for n in env}, z3.RealVal)
            self.guards.extend(_poles(node))
            return _linear(node, cols)

        for equation in eqs:
            need(type(equation) is str and 1 <= len(equation) <= 256, "invalid affine equation")
            parts = re.split(r"(?<![<>=!])==?(?!=)", equation)
            need(len(parts) == 2, "expected affine equality")
            lhs, rhs = map(tree, parts)
            need((set(inputs(lhs)) | set(inputs(rhs))) & set(cols), "constant affine relation")
            self.relations.append((lhs, rhs))
            self.dependencies.update((set(inputs(lhs)) | set(inputs(rhs))) & set(names))
            row = [_sub(a, b) for a, b in zip(component(lhs), component(rhs))]
            row[-1] = _neg(row[-1])
            matrix.append(row)
        self.relations = tuple(self.relations)
        for clause in clauses:
            test = tree(clause)
            need(isinstance(test, ast.Compare) and len(test.ops) == 1 and type(test.ops[0]) in REL
                 and inputs(test), "unjustified affine constraint")
            a, b = test.left, test.comparators[0]
            component(a)
            component(b)
            self.constraints.append((REL[type(test.ops[0])], a, b))
        rows, pivots = _eliminate(matrix, len(cols))
        self.guards.extend(p for _, p in pivots)
        self.defs = {k: row[len(cols)] for k, row in zip(cols, rows)}
        self.certificate = dict(
            columns=list(cols), pivots=[dict(row=i, nonzero=ast.unparse(p)) for i, p in pivots],
            left_inverse=[[ast.unparse(n) for n in row[len(cols)+1:]] for row in rows],
            substitution={k: ast.unparse(expr) for k, expr in self.defs.items()},
            original_relations=list(eqs), sorts=self.sorts)
        self._matrix = matrix
        self._inverse = [r[len(cols)+1:] for r in rows]

    def prove_elimination(self, names):
        """E*A = I proves uniqueness. A*x = b proves existence, even with extra rows."""
        for i, row in enumerate(self._inverse):
            for j in range(len(row[:len(self.defs)])):
                total = ZERO
                for factor, original in zip(row, self._matrix):
                    total = _sub(total, _neg(_mul(factor, original[j])))
                symbolic_pair({"lhs": total}, {"rhs": ONE if i == j else ZERO}, names)
        for lhs, rhs in self.relations:
            symbolic_pair({**self.defs, "#lhs": lhs}, {**self.defs, "#rhs": rhs}, names)

    def solve(self, values, intervention=None):
        need(intervention is None, "affine elimination is not a pedagogical route")
        env = {k: Fraction(v) for k, v in values.items()}
        if not all(_evaluate(d, env) != 0 for d in self.guards):
            raise ArithmeticError("vanishing affine pivot or divisor")
        result = {k: _evaluate(node, env) for k, node in self.defs.items()}
        env.update(result)
        if any(self.sorts[k] == "integer" and x.denominator != 1 for k, x in result.items()):
            raise ArithmeticError("nonintegral affine witness")
        if any(_evaluate(a, env) != _evaluate(b, env) for a, b in self.relations):
            raise ArithmeticError("unsatisfied original affine relation")
        if any(not op(_evaluate(a, env), _evaluate(b, env)) for op, a, b in self.constraints):
            raise ArithmeticError("infeasible affine side condition")
        return result

    def prove_unique(self, values, target):
        """Separately verify both implications at this point on the original unknowns."""
        actual = self.solve(values)
        env = {k: z3.RealVal(str(v)) for k, v in values.items()}
        env.update({k: z3.Real(k) for k in self.defs})
        val = lambda expr: _expr(expr, env, z3.RealVal)
        base = [val(d) != 0 for d in self.guards]
        base.extend(z3.IsInt(env[k]) for k in self.defs if self.sorts[k] == "integer")
        base.extend(val(a) == val(b) for a, b in self.relations)
        base.extend(op(val(a), val(b)) for op, a, b in self.constraints)
        original = z3.And(*base)
        lifted = z3.And(*(env[k] == z3.RealVal(str(x)) for k, x in actual.items()))
        solver = z3.Solver()
        solver.set(timeout=500)
        need(solver.check(original) == z3.sat, "missing affine solver witness")
        need(solver.check(original, env[self.output] != z3.RealVal(str(target))) == z3.unsat,
             "nonunique affine answer")
        need(solver.check(original, z3.Not(lifted)) == z3.unsat and
             solver.check(lifted, z3.Not(original)) == z3.unsat,
             "unknown or asymmetric affine elimination")
