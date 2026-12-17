"""Bounded exact interpreter for the executable graph IR.

Every public query runs in a disposable process with a wall-clock deadline.
Input text is parsed as mathematical syntax and interpreted node by node.
No Python objects, attributes, subscripts, imports or user-defined calls are
addressable from a graph. Models and proof receipts contain only JSON values.
"""
from __future__ import annotations

import ast
import itertools
import json
import keyword
import math
import multiprocessing
import re
import subprocess
import sys
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

import sympy as sp
import z3

from .ir import ConstraintNode, ExecutableProblemGraph, SymbolSpec, Wire, canonical_hash

MAX_SYMBOLS = 48
MAX_EXPRESSIONS = 128
MAX_NODES = 256
MAX_ASSIGNMENTS = 65_536
MAX_BITS = 4096
MAX_TIMEOUT_MS = 30_000
_CALLS = {"set", "abs", "min", "max", "sum", "prod", "card", "ite"}


class Unsupported(ValueError):
    pass


@dataclass(frozen=True)
class SolverResult(Wire):
    status: str
    answers: tuple = ()
    witness: dict = field(default_factory=dict)
    certificate: dict = field(default_factory=dict)
    reason: str = ""
    _sequence = ("answers",)


def _unknown(message):
    return SolverResult("UNKNOWN", reason=str(message))


def _number(x):
    if type(x) is int and x.bit_length() <= 256:
        return Fraction(x)
    if type(x) is str and len(x) <= 128 and re.fullmatch(
            r"[+-]?\d+(?:(?:\.\d+)|(?:/\d+))?", x, re.ASCII):
        return Fraction(x)
    raise Unsupported("expected a bounded exact integer, decimal or fraction")


def _wire(x):
    if type(x) in (int, bool):
        return x
    if isinstance(x, (set, frozenset)):
        return sorted(x)
    if isinstance(x, Fraction):
        return x.numerator if x.denominator == 1 else str(x)
    if z3.is_true(x) or z3.is_false(x):
        return z3.is_true(x)
    if z3.is_int_value(x):
        return x.as_long()
    if z3.is_rational_value(x):
        return _wire(x.as_fraction())
    if z3.is_algebraic_value(x):
        return {"algebraic_real": x.sexpr()}
    raise Unsupported("non-exact model value")


def _identifier(s):
    return (type(s) is str and 0 < len(s) <= 96 and s.isidentifier()
            and unicodedata.normalize("NFKC", s) == s and not s.startswith("_")
            and not keyword.iskeyword(s) and s not in _CALLS)


def normalize_expression(expr: str) -> str:
    """Canonical math typography shared by the parser and graph transformations."""
    if type(expr) is not str or not 0 < len(expr) <= 2048:
        raise Unsupported("invalid expression length")
    if any(c in expr for c in ("#", "\n", "\r", "\\")):
        raise Unsupported("comments, escapes and newlines are not mathematical syntax")
    expr = unicodedata.normalize("NFKC", expr).strip()
    expr = expr.translate(str.maketrans({"×": "*", "÷": "/", "−": "-", "^": "**"}))
    # A numeric coefficient followed by parentheses denotes multiplication in
    # school algebra. Identifier calls still require an allowlisted operator.
    expr = re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?=\()", r"\1*", expr)
    return re.sub(r"(?<![<>=!])=(?!=)", "==", expr)


def exact_expression_tree(expr):
    """Parse for rewriting. Python's AST alone rounds decimal literals on unparse."""
    source = normalize_expression(expr)
    tree = ast.parse(source, mode="eval").body
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise Unsupported("expression node budget exceeded")

    class ExactDecimals(ast.NodeTransformer):
        def visit_Constant(self, node):
            if type(node.value) is float:
                value = _number(ast.get_source_segment(source, node))
                return ast.parse(str(value), mode="eval").body
            return node

    return ExactDecimals().visit(tree)


class Expression:
    def __init__(self, expr, names):
        expr = normalize_expression(expr)
        self.tree = ast.parse(expr, mode="eval").body
        nodes = list(ast.walk(self.tree))
        if len(nodes) > MAX_NODES:
            raise Unsupported("expression node budget exceeded")
        # Literals use their original token, never a binary float approximation.
        self.numbers = {}
        for n in nodes:
            if isinstance(n, ast.Constant):
                if type(n.value) is bool:
                    continue
                self.numbers[id(n)] = _number(ast.get_source_segment(expr, n))
            elif isinstance(n, ast.Name):
                if n.id not in names and n.id not in _CALLS:
                    raise Unsupported("undeclared symbol: " + n.id)
            elif isinstance(n, ast.Call):
                if (not isinstance(n.func, ast.Name) or n.func.id not in _CALLS or n.keywords
                        or not (1 <= len(n.args) <= 32 or n.func.id == "set" and not n.args)):
                    raise Unsupported("unsupported function")
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
                if (not isinstance(n.right, ast.Constant) or type(n.right.value) is not int
                        or not 0 <= n.right.value <= 12):
                    raise Unsupported("power requires a literal exponent in 0..12")
            elif not isinstance(n, (ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp,
                                    ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
                                    ast.BitAnd, ast.BitOr, ast.Not, ast.USub, ast.UAdd, ast.And,
                                    ast.Or, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
                                    ast.In, ast.NotIn, ast.Set)):
                raise Unsupported("unsupported syntax: " + type(n).__name__)
        self._cost(self.tree)

    def _cost(self, n):
        # Cap polynomial degree and intermediate coefficient growth before
        # handing an input to a CAS. Repeated squaring also hits this bound.
        if isinstance(n, ast.BinOp):
            a, b = self._cost(n.left), self._cost(n.right)
            if isinstance(n.op, ast.Pow):
                cost = a * max(1, n.right.value)
            elif isinstance(n.op, (ast.Mult, ast.Div)):
                cost = a + b
            else:
                cost = max(a, b) + 1
        else:
            cost = max((self._cost(c) for c in ast.iter_child_nodes(n)), default=1)
        if cost > 128:
            raise Unsupported("expression algebraic complexity exceeds bound")
        return cost


@dataclass
class _Set:
    # Map each possible integer member to its membership predicate.
    members: dict


def _bool(v):
    return type(v) is bool or z3.is_bool(v)


def _all(args, smt):
    if not all(_bool(x) for x in args):
        raise Unsupported("expected Boolean relation")
    return z3.And(*args) if smt else all(args)


def _any(args, smt):
    if not all(_bool(x) for x in args):
        raise Unsupported("expected Boolean relation")
    return z3.Or(*args) if smt else any(args)


def _not(x, smt):
    if not _bool(x):
        raise Unsupported("expected Boolean relation")
    return z3.Not(x) if smt else not x


def _num(v):
    if isinstance(v, (_Set, frozenset)) or _bool(v):
        raise Unsupported("expected number")
    return v


def _int_term(v):
    if isinstance(v, Fraction):
        if v.denominator != 1:
            raise Unsupported("integer required")
        return v.numerator
    if type(v) is int or z3.is_int(v):
        return v
    raise Unsupported("mod requires integer arguments")


def _compare(op, a, b, smt):
    if isinstance(op, (ast.In, ast.NotIn)):
        _num(a)
        if isinstance(b, _Set):
            c = z3.Or(*[z3.And(a == v, bit) for v, bit in b.members.items()])
        elif isinstance(b, frozenset):
            c = a in b
        else:
            raise Unsupported("membership requires a finite set")
        return _not(c, smt) if isinstance(op, ast.NotIn) else c
    if isinstance(a, _Set) or isinstance(b, _Set):
        if not isinstance(a, _Set) or not isinstance(b, _Set):
            raise Unsupported("incompatible sets")
        keys = a.members.keys() | b.members.keys()
        ab = _all([z3.Implies(a.members.get(k, False), b.members.get(k, False)) for k in keys], True)
        ba = _all([z3.Implies(b.members.get(k, False), a.members.get(k, False)) for k in keys], True)
        if isinstance(op, ast.Eq):
            return z3.And(ab, ba)
        if isinstance(op, ast.NotEq):
            return z3.Not(z3.And(ab, ba))
        if isinstance(op, ast.LtE):
            return ab
        if isinstance(op, ast.GtE):
            return ba
        return z3.And(ab, z3.Not(ba)) if isinstance(op, ast.Lt) else z3.And(ba, z3.Not(ab))
    if _bool(a) != _bool(b) or isinstance(a, frozenset) != isinstance(b, frozenset):
        raise Unsupported("comparison sort mismatch")
    if isinstance(op, ast.Eq):
        return a == b
    if isinstance(op, ast.NotEq):
        return a != b
    if _bool(a):
        raise Unsupported("Boolean order unsupported")
    if isinstance(op, ast.Lt):
        return a < b
    if isinstance(op, ast.LtE):
        return a <= b
    if isinstance(op, ast.Gt):
        return a > b
    return a >= b


class Interpreter:
    def __init__(self, env, mode):
        self. env = env
        self.mode = mode
        self.smt = mode == "z3"
        self.guards = []

    def run(self, expr):
        def visit(n):
            if isinstance(n, ast.Constant):
                if type(n.value) is bool:
                    return z3.BoolVal(n.value) if self.smt else n.value
                val = expr.numbers[id(n)]
                if self.smt:
                    return z3.IntVal(val.numerator) if val.denominator == 1 else z3.Q(val.numerator, val.denominator)
                return sp.Rational(val.numerator, val.denominator) if self.mode == "sympy" else val
            if isinstance(n, ast.Name):
                if n.id not in self. env:
                    raise Unsupported("function name is not a value")
                return self. env[n.id]
            if isinstance(n, ast.Set):
                values = set()
                for e in n.elts:
                    sign = 1
                    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
                        sign, e = -1, e.operand
                    if not isinstance(e, ast.Constant) or type(e.value) is not int:
                        raise Unsupported("set literals require signed integer constants")
                    values.add(sign * e.value)
                values = frozenset(values)
                return _Set(dict.fromkeys(values, True)) if self.smt else values
            if isinstance(n, ast.BinOp):
                a, b = visit(n.left), visit(n.right)
                op = n.op
                if isinstance(a, (_Set, frozenset)) or isinstance(b, (_Set, frozenset)):
                    if type(a) != type(b) or not isinstance(op, (ast.BitOr, ast.BitAnd, ast.Sub)):
                        raise Unsupported("unsupported set operation")
                    if self.smt:
                        keys = a.members.keys() | b.members.keys()
                        bits = {}
                        for k in keys:
                            x, y = a.members.get(k, False), b.members.get(k, False)
                            bits[k] = (z3.Or(x, y) if isinstance(op, ast.BitOr) else
                                       z3.And(x, y if isinstance(op, ast.BitAnd) else z3.Not(y)))
                        return _Set(bits)
                    return a | b if isinstance(op, ast.BitOr) else a & b if isinstance(op, ast.BitAnd) else a - b
                _num(a)
                _num(b)
                if isinstance(op, ast.Add):
                    result = a + b
                elif isinstance(op, ast.Sub):
                    result = a - b
                elif isinstance(op, ast.Mult):
                    result = a * b
                elif isinstance(op, (ast.Div, ast.Mod)):
                    self.guards.append(b != 0)
                    if isinstance(op, ast.Mod):
                        # Z3's modulo is Euclidean even for a negative divisor.
                        aa, bb = _int_term(a), _int_term(b)
                        result = aa % bb if self.smt else Fraction(aa % abs(bb))
                    else:
                        if self.smt and z3.is_int(a) and z3.is_int(b):
                            a = z3.ToReal(a)
                        result = a / b
                elif isinstance(op, ast.Pow):
                    # Repeated multiplication preserves the integer sort in SMT.
                    result = math.prod([a] * n.right.value, start=visit_one())
                else:
                    raise Unsupported("unsupported binary arithmetic operator")
                if isinstance(result, Fraction) and max(result.numerator.bit_length(), result.denominator.bit_length()) > MAX_BITS:
                    raise Unsupported("exact value exceeds bit budget")
                return result
            if isinstance(n, ast.UnaryOp):
                a = visit(n.operand)
                if isinstance(n.op, ast.Not):
                    return _not(a, self.smt)
                return -_num(a) if isinstance(n.op, ast.USub) else _num(a)
            if isinstance(n, ast.Compare):
                a = visit(n.left)
                clauses = []
                for op, right in zip(n.ops, n.comparators):
                    b = visit(right)
                    clauses.append(_compare(op, a, b, self.smt))
                    a = b
                return _all(clauses, self.smt)
            if isinstance(n, ast.BoolOp):
                vals = [visit(v) for v in n.values]
                return _all(vals, self.smt) if isinstance(n.op, ast.And) else _any(vals, self.smt)
            if isinstance(n, ast.IfExp):
                return branch(n.test, n.body, n.orelse)
            if isinstance(n, ast.Call):
                if n.func.id == "set" and not n.args:
                    return _Set({}) if self.smt else frozenset()
                if n.func.id == "ite" and len(n.args) == 3:
                    return branch(*n.args)
                args = [visit(a) for a in n.args]
                fn = n.func.id
                if fn in {"sum", "prod", "card"} and len(args) == 1:
                    members = args[0]
                    if isinstance(members, _Set):
                        terms = [z3.If(bit, v if fn != "card" else 1, 1 if fn == "prod" else 0)
                                 for v, bit in members.members.items()]
                    elif isinstance(members, frozenset):
                        terms = [1 if fn == "card" else v for v in members]
                    else:
                        raise Unsupported("expected a finite set")
                    if self.smt:
                        return math.prod(terms, start=z3.IntVal(1)) if fn == "prod" else sum(terms, z3.IntVal(0))
                    return Fraction(math.prod(terms) if fn == "prod" else sum(terms))
                for a in args:
                    _num(a)
                if fn == "abs" and len(args) == 1:
                    return conditional(args[0] >= 0, args[0], -args[0])
                if fn in {"min", "max"}:
                    result = args[0]
                    for x in args[1:]:
                        result = conditional(x <= result if fn == "min" else x >= result, x, result)
                    return result
                raise Unsupported("unsupported function arity")
            raise Unsupported("unsupported expression node")

        def branch(condition, yes, no):
            test = visit(condition)
            if not _bool(test):
                raise Unsupported("expected Boolean condition")
            if not self.smt:
                return visit(yes if test else no)
            begin = len(self.guards)
            a = visit(yes)
            middle = len(self.guards)
            b = visit(no)
            self.guards[begin:] = ([z3.Implies(test, g) for g in self.guards[begin:middle]]
                                   + [z3.Implies(z3.Not(test), g) for g in self.guards[middle:]])
            return conditional(test, a, b)

        def visit_one():
            if self.smt:
                return z3.IntVal(1)
            return sp.Integer(1) if self.mode == "sympy" else Fraction(1)

        def conditional(test, yes, no):
            if not _bool(test) or _bool(yes) != _bool(no) or isinstance(yes, (_Set, frozenset)) or isinstance(no, (_Set, frozenset)):
                raise Unsupported("invalid conditional expression")
            return z3.If(test, yes, no) if self.smt else yes if test else no

        return visit(expr.tree)


def _validate(symbols):
    if len(symbols) > MAX_SYMBOLS:
        raise Unsupported("symbol budget exceeded")
    names = set()
    if not isinstance(symbols, (tuple, list)):
        raise Unsupported("symbols must be an array")
    for s in symbols:
        if not isinstance(s, SymbolSpec):
            raise Unsupported("expected SymbolSpec")
        if not _identifier(s.name) or s.name in names:
            raise Unsupported("invalid or duplicate symbol name")
        names.add(s.name)
        if s.domain not in {"rational", "real", "integer", "boolean", "finite", "finite_set"}:
            raise Unsupported("unsupported symbol domain")
        if not isinstance(s.values, (list, tuple)):
            raise Unsupported("finite domain values must be an array")
        if s.domain in {"finite", "finite_set"}:
            if (len(s.values) > 32 or any(type(v) is not int or v.bit_length() > 128 for v in s.values)
                    or len(set(s.values)) != len(s.values)):
                raise Unsupported("invalid finite universe")
        elif s.values:
            raise Unsupported("values require finite domain")
        for bound in (s.lower, s.upper):
            if bound is not None:
                if s.domain in {"finite_set", "boolean"}:
                    raise Unsupported("numeric bound on nonnumeric symbol")
                _number(bound)
    return names


def _axis(s):
    lo = None if s.lower is None else _number(s.lower)
    hi = None if s.upper is None else _number(s.upper)
    if s.domain == "boolean":
        return (False, True)
    if s.domain == "finite_set":
        if len(s.values) > 16:
            return None
        return _Powerset(tuple(sorted(s.values)))
    if s.domain == "finite":
        return tuple(Fraction(v) for v in sorted(s.values)
                     if (lo is None or v >= lo) and (hi is None or v <= hi))
    if lo is None or hi is None:
        return None
    if lo > hi:
        return ()
    if s.domain == "integer":
        if math.floor(hi) - math.ceil(lo) >= MAX_ASSIGNMENTS:
            return None
        return range(math.ceil(lo), math.floor(hi) + 1)
    return (lo,) if hi == lo else None


class _Powerset:
    def __init__(self, values):
        self.values = values

    def __len__(self):
        return 1 << len(self.values)

    def __getitem__(self, index):
        return frozenset(v for j, v in enumerate(self.values) if index & (1 << j))


def _axes(symbols):
    axes = [_axis(s) for s in symbols]
    if any(a is None for a in axes) or math.prod(map(len, axes)) > MAX_ASSIGNMENTS:
        return None
    return axes


def _enumerate(symbols, axes, cons, slots, sense, objective, deadline):
    n = feasible = 0
    best = winner = answers = None
    ambiguous = False
    # Keep multiplicities: choosing two representatives of the same orbit
    # is different from choosing one representative of each of two orbits.
    orbit_rows = [] if sense == "count" and symbols and all(
        s.domain == "integer" and not s.role and not s.time_index and not s.stem_span
        for s in symbols) and len({s.unit for s in symbols}) == 1 else None
    indices = () if any(len(axis) == 0 for axis in axes) else itertools.product(*(range(len(a)) for a in axes))
    for row in indices:
        values = (axis[index] for axis, index in zip(axes, row))
        n += 1
        if n % 32 == 0 and time.monotonic() >= deadline:
            raise Unsupported("obligation timed out")
        # Fraction preserves exact division even for integer-only axes.
        env = {s.name: Fraction(v) if type(v) is int else v for s, v in zip(symbols, values)}
        run = Interpreter(env, "exact").run
        if not all(run(c) for c in cons):
            continue
        feasible += 1
        if sense == "sat":
            return SolverResult("SAT", witness={k: _wire(v) for k, v in env.items()},
                                certificate={"backend": "enumeration", "visited": n})
        if sense == "exact" and feasible > 1:
            return _unknown("underconstrained: multiple feasible assignments")
        if sense == "count":
            if orbit_rows is not None:
                orbit_rows.append(tuple(sorted(int(v) for v in env.values())))
            continue
        vals = tuple(_wire(run(slot)) for slot in slots)
        score = run(objective) if objective else None
        if winner is None or (sense == "minimize" and score < best) or (sense == "maximize" and score > best):
            best, answers, winner = score, vals, {k: _wire(v) for k, v in env.items()}
            ambiguous = False
        elif score == best and vals != answers:
            ambiguous = True
    cert = {"backend": "enumeration", "proof": "exhaustion", "visited": n, "feasible": feasible}
    if sense == "count":
        if orbit_rows is not None:
            cert["unordered_tuples"] = {
                "arity": len(symbols), "distinct": len(set(orbit_rows)),
                "multiset_sha256": canonical_hash(sorted(orbit_rows)),
            }
        return SolverResult("VERIFIED", (feasible,), certificate=cert)
    if not feasible:
        return SolverResult("UNSAT" if sense == "sat" else "INFEASIBLE", certificate=cert)
    if ambiguous:
        return _unknown("requested slots differ between optimal assignments")
    if sense in {"minimize", "maximize"}:
        cert.update(objective=sense, optimum=_wire(best), strictly_better="UNSAT")
    return SolverResult("VERIFIED", answers, winner, cert)


def _zmodel(symbols):
    env, domain = {}, []
    for s in symbols:
        if s.domain == "finite_set":
            env[s.name] = _Set({v: z3.Bool(f"@{s.name}:{v}") for v in sorted(s.values)})
            continue
        factory = {"integer": z3.Int, "finite": z3.Int, "boolean": z3.Bool,
                   "rational": z3.Real, "real": z3.Real}
        v = env[s.name] = factory[s.domain](s.name)
        if s.domain == "finite":
            domain.append(z3.Or(*[v == n for n in s.values]))
        for val, lower in [(s.lower, True), (s.upper, False)]:
            if val is not None:
                f = _number(val)
                expr = z3.Q(f.numerator, f.denominator)
                domain.append(v >= expr if lower else v <= expr)
    return env, domain


def _model_term(model, x):
    if isinstance(x, _Set):
        return [v for v, bit in sorted(x.members.items()) if z3.is_true(
            model.eval(z3.BoolVal(bit) if type(bit) is bool else bit, model_completion=True))]
    if type(x) is bool:
        return x
    return _wire(model.eval(x, model_completion=True))


def _differences(model, xs):
    clauses = []
    for x in xs:
        terms = x.members.values() if isinstance(x, _Set) else (x,)
        for term in terms:
            if isinstance(term, z3.AstRef):
                clauses.append(term != model.eval(term, model_completion=True))
    return z3.Or(*clauses)


def _engine(symbols, constraints, slot_exprs, sense, obj_expr, deadline, backend):
    names = _validate(symbols)
    if len(constraints) + len(slot_exprs) > MAX_EXPRESSIONS:
        raise Unsupported("constraint or output budget exceeded")
    if sense not in {"exact", "count", "minimize", "maximize", "sat"}:
        raise Unsupported("unsupported objective")
    if (sense in {"minimize", "maximize"}) != (obj_expr is not None):
        raise Unsupported("objective expression and polarity disagree")
    if sense == "count" and tuple(slot_exprs) != ("count",):
        raise Unsupported("count requires a single count slot")
    if sense not in {"sat", "count"} and not slot_exprs:
        raise Unsupported("missing requested slots")
    cons = [Expression(c.expression if isinstance(c, ConstraintNode) else c, names) for c in constraints]
    slots = [] if sense == "count" else [Expression(e, names) for e in slot_exprs]
    objective = Expression(obj_expr, names) if obj_expr is not None else None
    env, domain = _zmodel(symbols)
    interp = Interpreter(env, "z3")
    statements, total_statements, total_cons, partial_cons = [], [], [], []
    for c in cons:
        before = len(interp.guards)
        val = interp.run(c)
        if not _bool(val):
            raise Unsupported("constraint is not Boolean")
        statements.append(val)
        if len(interp.guards) == before:
            total_statements.append(val)
            total_cons.append(c)
        else:
            partial_cons.append(c)
    outputs = [interp.run(s) for s in slots]
    score = _num(interp.run(objective)) if objective else None

    def check(clauses, opt=None):
        solver = z3.Solver() if opt is None else z3.Optimize()
        ms = int((deadline - time.monotonic()) * 1000)
        if ms <= 0:
            raise Unsupported("obligation timed out")
        solver.set(timeout=ms)
        solver.add(*clauses)
        if opt is not None:
            (solver.minimize if sense == "minimize" else solver.maximize)(opt)
        status = solver.check()
        if status == z3.unknown:
            raise Unsupported(solver.reason_unknown())
        return None if status == z3.unsat else solver.model()

    if interp.guards:
        # Verify that partial operators are defined on the admissible domain.
        # A hidden zero denominator must never remove a counterexample.
        if check(domain + total_statements + [z3.Not(z3.And(*interp.guards))]) is not None:
            raise Unsupported("division or modulo may be undefined")

    axes = _axes(symbols)
    if backend == "enumeration" and axes is None:
        raise Unsupported("domain exceeds exact enumeration budget")
    if axes is not None and (backend == "enumeration" or sense == "count" or
                             (backend == "auto" and math.prod(map(len, axes)) <= 2048)):
        return _enumerate(symbols, axes, total_cons + partial_cons, slots, sense, objective, deadline)
    if sense == "count":
        raise Unsupported("count requires bounded enumerable domains")
    base = domain + statements
    model = check(base, score)
    if model is None:
        return SolverResult("UNSAT" if sense == "sat" else "INFEASIBLE",
                            certificate={"backend": "z3", "proof": "UNSAT"})
    witness = {k: _model_term(model, term) for k, term in env.items()}
    if any(s.domain == "rational" and isinstance(witness[s.name], dict) for s in symbols):
        raise Unsupported("model requires an irrational value for a rational symbol")
    if sense == "sat":
        return SolverResult("SAT", witness=witness, certificate={"backend": "z3"})
    cert = {"backend": "z3"}
    if objective:
        bound = model.eval(score, model_completion=True)
        better = score < bound if sense == "minimize" else score > bound
        if check(base + [better]) is not None:
            return _unknown("candidate optimum lacks a strict bound or attainment")
        cert.update(objective=sense, optimum=_wire(bound), strictly_better="UNSAT")
        if check(base + [score == bound, _differences(model, outputs)]) is not None:
            return _unknown("requested slots differ between optimal assignments")
    elif check(base + [_differences(model, env.values())]) is not None:
        return _unknown("underconstrained: multiple feasible assignments")
    else:
        cert["unique_assignment"] = "UNSAT for any different assignment"
    return SolverResult("VERIFIED", tuple(_model_term(model, v) for v in outputs), witness, cert)


def _expanded_terms(node):
    """Bound monomial count before SymPy expansion."""
    if isinstance(node, ast.UnaryOp):
        return _expanded_terms(node.operand)
    if not isinstance(node, ast.BinOp):
        return 1
    a, b = _expanded_terms(node.left), _expanded_terms(node.right)
    if isinstance(node.op, ast.Mult):
        return min(4097, a * b)
    if isinstance(node.op, ast.Pow):
        # Number of monomials in (m terms)^p via stars and bars.
        return min(4097, math.comb(a + node.right.value - 1, node.right.value))
    return min(4097, a + b)


def _equiv(left, right, symbols, deadline):
    names = _validate(symbols)
    aa, bb = Expression(left, names), Expression(right, names)
    if any(axis is not None and not len(axis) for axis in map(_axis, symbols)):
        return _unknown("empty symbol domain")
    # For total polynomial identities SymPy's exact normal form covers all
    # values. Fall back to a model search on the declared domains otherwise.
    polynomial = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name, ast.Load,
                  ast.Add, ast.Sub, ast.Mult, ast.Pow, ast.USub, ast.UAdd)
    if (all(s.domain in {"integer", "rational", "real", "finite"} for s in symbols)
            and all(isinstance(n, polynomial) and not (isinstance(n, ast.Constant) and type(n.value) is bool)
                    for expr in (aa, bb) for n in ast.walk(expr.tree))
            and all(_expanded_terms(expr.tree) <= 4096 for expr in (aa, bb))):
        env = {name: sp.Symbol(name, real=True) for name in names}
        calc = Interpreter(env, "sympy")
        if sp.expand(calc.run(aa) - calc.run(bb)) == 0:
            return SolverResult("VERIFIED", certificate={"backend": "sympy", "proof": "polynomial identity"})
    res = _engine(symbols, (f"({left}) != ({right})",), (), "sat", None, deadline, "auto")
    if res.status == "SAT":
        return SolverResult("REFUTED", witness=res.witness, certificate=res.certificate)
    if res.status == "UNSAT":
        return SolverResult("VERIFIED", certificate=res.certificate)
    return res


def _evaluate(kind, args, deadline):
    try:
        if kind == "equiv":
            return _equiv(*args, deadline)
        return _engine(*args[:-1], deadline, args[-1])
    except (ValueError, TypeError, ArithmeticError, SyntaxError, RecursionError, z3.Z3Exception) as exc:
        return _unknown(f"{type(exc).__name__}: {str(exc)[:240]}")


def _worker(send, kind, args, deadline):
    result = _evaluate(kind, args, deadline)
    try:
        send.send(result)
    finally:
        send.close()


def _isolated_interpreter(kind, args, deadline):
    # Forking a threaded interpreter can inherit locks held by another thread.
    # A fresh interpreter receives inert JSON on stdin and returns one receipt.
    try:
        items = list(args)
        idx = 2 if kind == "equiv" else 0
        _validate(items[idx])
        items[idx] = [s.to_dict() for s in items[idx]]
        if kind == "engine":
            items[1] = [c.expression if isinstance(c, ConstraintNode) else c for c in items[1]]
        packet = json.dumps([kind, items, deadline], allow_nan=False)
        if len(packet) > 512000:
            return _unknown("obligation input exceeds byte budget")
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "audit.v3_vceg.v3.formal_v3.sandbox_solver", "--query"],
            cwd=Path(__file__).resolve().parents[4], input=packet, capture_output=True, text=True,
            timeout=max(0, deadline - time.monotonic()), check=False,
        )
        if proc.returncode:
            return _unknown("isolated interpreter failed")
        if time.monotonic() > deadline:
            return _unknown("obligation timed out")
        return SolverResult.from_dict(json.loads(proc.stdout))
    except subprocess.TimeoutExpired:
        return _unknown("obligation timed out")
    except (OSError, TypeError, ValueError) as exc:
        return _unknown(exc)


def _bounded(kind, args, timeout_ms):
    if type(timeout_ms) is not int or not 0 < timeout_ms <= MAX_TIMEOUT_MS:
        return _unknown("timeout budget must be in 1..30000 ms")
    deadline = time.monotonic() + timeout_ms / 1000
    if threading.active_count() > 1 or sys.platform == "win32":
        return _isolated_interpreter(kind, args, deadline)
    # fork avoids importing the caller's application as a spawn entry point.
    # Backends are imported before the fork. The child handles one proof only.
    ctx = multiprocessing.get_context("fork")
    receive, send = ctx.Pipe(duplex=False)
    p = ctx.Process(target=_worker, args=(send, kind, args, deadline))
    p.start()
    send.close()
    try:
        if receive.poll(max(0, deadline - time.monotonic())):
            result = receive.recv()
            if time.monotonic() <= deadline:
                return result
        return _unknown("obligation timed out")
    except (EOFError, OSError):
        return _unknown("solver worker interrupted")
    finally:
        receive.close()
        if p.is_alive():
            p.kill()
        p.join()
        p.close()


def solve_graph(graph: ExecutableProblemGraph, timeout_ms: int = 2000, *, backend: str = "auto") -> SolverResult:
    """Solve requested slots in order. Extrema include a model and strict bound."""
    if backend not in {"auto", "z3", "enumeration"}:
        return _unknown("unsupported backend")
    if isinstance(graph, dict):
        try:
            graph = ExecutableProblemGraph.from_dict(graph)
        except (TypeError, ValueError) as exc:
            return _unknown(exc)
    if not isinstance(graph, ExecutableProblemGraph):
        return _unknown("expected an ExecutableProblemGraph")
    try:
        graph.validate_structure()
    except (TypeError, ValueError) as exc:
        return _unknown(exc)
    args = (graph.symbols, graph.constraints, tuple(s.expression for s in graph.requested_slots),
            graph.objective.sense, graph.objective.expression, backend)
    result = _bounded("engine", args, timeout_ms)
    if result.status == "VERIFIED" and graph.objective.sense in {"minimize", "maximize"}:
        cert = result.certificate.copy()
        cert.update(graph_sha256=graph.sha256,
                    excluded={"expression": graph.objective.expression,
                              "operator": "<" if graph.objective.sense == "minimize" else ">",
                              "value": cert["optimum"]})
        return SolverResult(result.status, result.answers, result.witness, cert)
    return result


def check_sat(symbols, constraints, timeout_ms: int = 2000) -> SolverResult:
    """Find an exact satisfying assignment or return UNSAT/UNKNOWN."""
    return _bounded("engine", (symbols, constraints, (), "sat", None, "auto"), timeout_ms)


def expression_equivalent(left: str, right: str, symbols=(), timeout_ms: int = 2000) -> SolverResult:
    """Symbolic identity or a bidirectional equality check on the symbol domains."""
    return _bounded("equiv", (left, right, symbols), timeout_ms)


if __name__ == "__main__" and sys.argv[1:] == ["--query"]:
    kind, arguments, deadline = json.loads(sys.stdin.buffer.read(512001))
    index = 2 if kind == "equiv" else 0
    arguments[index] = tuple(SymbolSpec.from_dict(s) for s in arguments[index])
    print(json.dumps(_evaluate(kind, arguments, deadline).to_dict(), allow_nan=False))
