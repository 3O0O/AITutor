"""Recover transfer paths from aligned scalar relations, before substituting public data.

Varying each distinct input numeral prevents a coincidental answer on the
single solved instance from selecting the teaching operation. The caller also
checks the projected slots in the original executable graph and submits the
resulting steps to the native path and counterfactual transfer verifier.
"""
from __future__ import annotations

import ast
import re

import sympy as sp
from sympy.solvers.solveset import NonlinearError

from ..formal_v3.sandbox_solver import exact_expression_tree


class _Unsupported(ValueError):
    pass


class _Family:
    def __init__(self, graph):
        self.axes = {s.name: sp.Dummy(s.name) for s in graph.symbols}
        self.public = {int(x) for x in re.findall(r'(?<![\d.])\d+(?![\d.])', graph.stem)}
        self.parameters = {}
        self.equations = []
        self.boundaries = []
        lower, upper = {}, {}
        for symbol in graph.symbols:
            if symbol.lower is not None and symbol.lower == symbol.upper:
                self.equations.append((ast.Name(id=symbol.name, ctx=ast.Load()),
                                       exact_expression_tree(str(symbol.lower))))
        for constraint in graph.constraints:
            expr = exact_expression_tree(constraint.expression)
            if not isinstance(expr, ast.Compare):
                continue
            # Chained comparisons encode the same conjunction as separate bounds.
            for left, op, right in zip([expr.left, *expr.comparators], expr.ops, expr.comparators):
                if isinstance(op, ast.Eq):
                    self.equations.append((left, right))
                elif isinstance(op, (ast.GtE, ast.LtE)):
                    self.boundaries.append((left, right))
                    low, high = (left, right) if isinstance(op, ast.LtE) else (right, left)
                    for name, bound, table in ((high, low, lower), (low, high, upper)):
                        if isinstance(name, ast.Name) and isinstance(bound, ast.Constant) and type(bound.value) is int:
                            table.setdefault(name.id, set()).add(bound.value)
        # Equal opposing bounds are rigid. Keep each public numeral symbolic
        # during family proofs exactly as for an explicit equality to that given.
        for name in sorted(lower.keys() & upper.keys()):
            for value in sorted(lower[name] & upper[name]):
                self.equations.append((ast.Name(id=name, ctx=ast.Load()), ast.Constant(value=value)))

    def algebra(self, node):
        if isinstance(node, ast.Name) and node.id in self.axes:
            return self.axes[node.id]
        if isinstance(node, ast.Constant) and type(node.value) is int:
            n = node.value
            if n == 0:
                return sp.Integer(0)
            if n in self.public:
                return self.parameters.setdefault(n, sp.Symbol(f'amount_{n}', positive=True))
            if n == 1:
                return sp.Integer(1)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -self.algebra(node.operand)
        if isinstance(node, ast.BinOp):
            left = self.algebra(node.left)
            right = self.algebra(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div) and right != 0:
                return left / right
        raise _Unsupported('outside affine source language')

    def solution(self, equations):
        if not equations or not self.axes:
            return {}
        # Solve a candidate equality at the active boundary. Clearing a denominator
        # here proposes an algebraic path; the native graph retains the original
        # inequality and independently proves the path at its attained optimum.
        expressions = [sp.together(self.algebra(left) - self.algebra(right)).as_numer_denom()[0]
                       for left, right in equations]
        # Only solve systems linear in their graph coordinates, leaving all
        # original source quantities as independent formal parameters.
        try:
            solutions = sp.linsolve(expressions, tuple(self.axes.values()))
        except NonlinearError as exc:
            raise _Unsupported('source family is nonlinear') from exc
        if not solutions:
            raise _Unsupported('inconsistent parametric family')
        return dict(zip(self.axes.values(), next(iter(solutions))))

    def source(self, expression):
        if not expression.free_symbols <= set(self.parameters.values()):
            raise _Unsupported('quantity still depends on an unknown graph coordinate')
        return re.sub(r'\bamount_(\d+)\b', r'\1', str(expression))


def _multiples(a, b):
    for left, right in ((a, b), (b, a)):
        if isinstance(right, ast.BinOp) and isinstance(right.op, ast.Mult):
            yield left, right.left, right.right
            yield left, right.right, right.left
        if isinstance(left, ast.BinOp) and isinstance(left.op, ast.Div):
            yield left.left, left.right, right


def _ratio(family, requested):
    for i, (a, b) in enumerate(family.equations):
        for major, minor, factor in _multiples(a, b):
            # Omit the ratio equation. Conservation and the initial/final
            # relation must already hold when the split between holdings varies.
            substitutions = family.solution(family.equations[:i] + family.equations[i+1:])
            ratio = family.algebra(factor).xreplace(substitutions)
            public_ratio = next((n for n,v in family.parameters.items() if v == ratio and n > 1), None)
            if public_ratio is None:
                continue
            high, low = (family.algebra(x).xreplace(substitutions) for x in (major, minor))
            combined = sp.expand(high + low)
            parameters = set(family.parameters.values())
            if not combined.free_symbols or not combined.free_symbols <= parameters:
                continue
            if not high.free_symbols - parameters or not low.free_symbols - parameters:
                continue
            req = requested.xreplace(substitutions)
            for holding, numerator in ((high, 'total * ratio'), (low, 'total')):
                initial = sp.expand(holding - req)
                given = {'total': family.source(combined), 'ratio': public_ratio}
                steps = [['holding', f'{numerator} / (ratio + 1)']]
                if initial in parameters:
                    given['initial'] = family.source(initial)
                    steps.append(['change', 'holding - initial'])
                elif sp.expand(holding + req) in parameters:
                    given['initial'] = family.source(sp.expand(holding + req))
                    steps.append(['change', 'initial - holding'])
                elif initial != 0:
                    continue
                return dict(operation='ratio_share', givens=given, steps=steps, outputs=[steps[-1][0]])
    return None


def _relative(family, requested, sense):
    candidates = [family.equations]
    if sense == 'minimize':
        candidates = [family.equations + [boundary] for boundary in family.boundaries] + candidates
    for equations in candidates:
        try:
            answer = sp.factor(requested.xreplace(family.solution(equations)))
        except _Unsupported:
            continue
        parts = sorted(answer.free_symbols, key=str)
        if len(parts) != 3 or not set(parts) <= set(family.parameters.values()):
            continue
        for a in parts:
            b, c = (x for x in parts if x != a)
            for b, c in ((b, c), (c, b)):
                if sense == 'exact' and sp.expand(answer - (a-b)*c) == 0:
                    given = {'fast': family.source(a), 'slow': family.source(b), 'time': family.source(c)}
                    steps = [['closing', 'fast - slow'], ['distance', 'closing * time']]
                elif sense == 'minimize' and sp.cancel(answer - (a+b/c)) == 0:
                    given = {'slow': family.source(a), 'gap': family.source(b), 'time': family.source(c)}
                    steps = [['closing', 'gap / time'], ['speed', 'slow + closing']]
                else:
                    continue
                return dict(operation='relative_speed', givens=given, steps=steps, outputs=[steps[-1][0]])
    return None


def _union(family, requested):
    answer = sp.expand(requested.xreplace(family.solution(family.equations)))
    if not answer.free_symbols <= set(family.parameters.values()):
        return None
    terms = answer.as_coefficients_dict()
    pos = [p for p, c in terms.items() if c == 1]
    neg = [p for p, c in terms.items() if c == -1]
    if len(pos) not in (2,3) or len(neg) != 1 or set(pos + neg) != answer.free_symbols or len(terms) != len(pos)+1:
        return None
    overlap = neg[0]
    outside = None
    if len(pos) == 3:
        # Identify the two marginals *by shared membership*, before designating
        # the third addend as outside. An arbitrary ordering would invent roles.
        pairs = [(family.algebra(a),family.algebra(b)) for a,b in family.equations]
        axes = set(family.axes.values())
        common_cells = {v for a,b in pairs for v,w in ((a,b),(b,a)) if v in axes and w == overlap}
        margins = {v for a,b in pairs for v,w in ((a,b),(b,a))
                   if v in pos and any(w.coeff(cell) == 1 for cell in common_cells)}
        if len(margins) != 2:
            return None
        outside = next(p for p in pos if p not in margins)
        pos = sorted(margins, key=str)
    given = {'first': family.source(pos[0]), 'second': family.source(pos[1]), 'both': family.source(overlap)}
    steps = [['union', 'first + second - both']]
    if outside is not None:
        given['outside'] = family.source(outside)
        steps.append(['population', 'union + outside'])
    return dict(operation='inclusion_exclusion', givens=given, steps=steps, outputs=[steps[-1][0]])


def flow_draft(graph):
    if len(graph.requested_slots) != 1 or graph.objective.sense not in ('exact','minimize'):
        return None
    if len(graph.symbols) > 10 or len(graph.constraints) > 24:
        return None
    family = _Family(graph)
    try:
        requested = family.algebra(exact_expression_tree(graph.requested_slots[0].expression))
        if graph.objective.sense == 'exact' and re.search(r'倍|ratio|times as',graph.stem,re.I):
            return _ratio(family, requested)
        if re.search(r'速度|时速|每[分小秒]|追及|追上|speed|velocity', graph.stem,re.I):
            return _relative(family, requested, graph.objective.sense)
        if graph.objective.sense == 'exact' and re.search(r'重复|共同|都|全对|两者|不是|overlap|both|union', graph.stem,re.I):
            return _union(family, requested)
    except _Unsupported:
        return None
    return None
