"""Compare quantified mathematical projections after proven definitional elimination.

The original graphs are authoritative for solving, transfer and work-left. Only
anonymous internal scalar coordinates with explicit, total type-preserving
definitions can disappear from the auxiliary comparison.
"""
from __future__ import annotations

import ast
from copy import deepcopy
from dataclasses import replace

from ..formal_v3.dual_align_v3 import verify_dual_formalization_v3
from ..formal_v3.ir import ConstraintNode, SolutionGraph
from ..formal_v3.sandbox_solver import exact_expression_tree


def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _sort(expr, types):
    # Total polynomial terms only. In particular, division and fractional
    # powers could introduce partiality or integrality conditions.
    if isinstance(expr, ast.Constant) and type(expr.value) is int:
        return "integer"
    if isinstance(expr, ast.Name):
        return types.get(expr.id)
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, (ast.UAdd, ast.USub)):
        return _sort(expr.operand, types)
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Sub, ast.Mult)):
        operands = (_sort(expr.left, types), _sort(expr.right, types))
        if all(kind in ("integer", "rational", "real") for kind in operands):
            return max(operands, key=("integer", "rational", "real").index)
    return None


def _substitute(text, name, rhs):
    class Substitute(ast.NodeTransformer):
        def visit_Name(self, node):
            return deepcopy(rhs) if node.id == name else node

    tree = exact_expression_tree(text)
    if name not in _names(tree):
        return text
    result = ast.unparse(Substitute().visit(tree))
    if len(result) > 2048:
        raise ValueError("Expanded proof term exceeds budget")
    return result


def _eliminate(graph):
    steps = {step.output for step in graph.solution.steps}
    kept = set(graph.solution.requested_outputs) | {s.expression.strip() for s in graph.requested_slots}
    symbols = list(graph.symbols)
    constraints = [c.expression for c in graph.constraints]
    slots = list(graph.requested_slots)
    objective = graph.objective
    evidence = []
    for symbol in graph.symbols:
        name = symbol.name
        if (name not in steps or name in kept or symbol.role or symbol.unit or symbol.time_index or symbol.stem_span
                or symbol.domain not in ("integer", "rational", "real") or symbol.values):
            continue
        types = {s.name: s.domain for s in symbols}
        for idx, expression in enumerate(constraints):
            eq = exact_expression_tree(expression)
            if not (isinstance(eq, ast.Compare) and len(eq.ops) == 1 and isinstance(eq.ops[0], ast.Eq)):
                continue
            lhs, rhs = eq.left, eq.comparators[0]
            if isinstance(rhs, ast.Name) and rhs.id == name:
                lhs, rhs = rhs, lhs
            if not isinstance(lhs, ast.Name) or lhs.id != name or name in _names(rhs):
                continue
            inferred = _sort(rhs, types)
            admissible = {"integer": ("integer",), "rational": ("integer", "rational"),
                          "real": ("integer", "rational", "real")}
            if inferred not in admissible[symbol.domain]:
                continue
            term = ast.unparse(rhs)
            conditions = []
            for op, bound in ((">=", symbol.lower), ("<=", symbol.upper)):
                if bound is not None:
                    conditions.append(f"({term}) {op} ({bound})")
            constraints = [_substitute(txt, name, rhs) for j, txt in enumerate(constraints) if j != idx] + conditions
            slots = [replace(s, expression=_substitute(s.expression, name, rhs)) for s in slots]
            if objective.expression is not None:
                objective = replace(objective, expression=_substitute(objective.expression, name, rhs))
            symbols.remove(symbol)
            evidence.append({"coordinate": name, "definition": expression, "substitution": term,
                             "domain": symbol.domain, "term_domain": inferred, "retained_bounds": conditions})
            break
    if not evidence:
        return graph, evidence
    reduced = replace(graph, symbols=tuple(symbols), constraints=tuple(ConstraintNode(x) for x in constraints),
                      requested_slots=tuple(slots), objective=objective, solution=SolutionGraph())
    reduced.validate_structure()
    return reduced, evidence


def _canonical_projection(graph):
    reduced, proof = _eliminate(graph)
    symbols = list(reduced.symbols)
    constraints = [c.expression for c in reduced.constraints]
    slots = list(reduced.requested_slots)
    objective = reduced.objective
    # Intervals and their equivalent explicit inequalities describe the same
    # feasible set. Keep count axes bounded for the exhaustive counter and
    # retain all public given bounds, which the dual verifier varies.
    if objective.sense != "count":
        for i, sym in enumerate(symbols):
            if sym.domain not in ("real", "rational", "integer") or sym.role == "given":
                continue
            bounds = [f"{sym.name} {op} ({value})" for op, value in ((">=",sym.lower),("<=",sym.upper))
                      if value is not None]
            if bounds:
                symbols[i] = replace(sym, lower=None, upper=None)
                constraints.extend(bounds)
                proof.append({"coordinate":sym.name, "interval_as_predicates":bounds})
    # Anonymous symbols directly bound to an ordered requested slot already
    # have a semantic identity. Alpha-rename only those symbols. A named
    # mathematical role or source citation always stays attached to its slot.
    occupied = {s.name for s in symbols}
    for index, slot in enumerate(slots):
        old = slot.expression.strip()
        indices = [i for i,s in enumerate(symbols) if s.name == old and not s.role]
        name = f"projected_blank_{index+1}"
        if len(indices) != 1 or name in occupied:
            continue
        i, = indices
        new = ast.Name(id=name, ctx=ast.Load())
        symbols[i] = replace(symbols[i], name=name)
        occupied.add(name)
        constraints = [_substitute(x, old, new) for x in constraints]
        slots = [replace(s, expression=_substitute(s.expression, old, new)) for s in slots]
        if objective.expression is not None:
            objective = replace(objective, expression=_substitute(objective.expression,old,new))
        proof.append({"original_output":old, "canonical_output":name, "slot":index})
    if not proof:
        return graph, proof
    reduced = replace(reduced, symbols=tuple(symbols), constraints=tuple(ConstraintNode(x) for x in constraints),
                      requested_slots=tuple(slots), objective=objective, solution=SolutionGraph())
    reduced.validate_structure()
    return reduced, proof


def compare_blind_graphs(primary, independent, *, stem, timeout_ms=2000):
    original = verify_dual_formalization_v3(primary, independent, stem=stem, timeout_ms=timeout_ms).to_dict()
    if (original["status"] == "VERIFIED" or not original["conflicts"]
            or any(c.get("field") != "relation" for c in original["conflicts"])
            or any((original[k] or {}).get("status") != "VERIFIED" for k in ("primary_result", "independent_result"))):
        return original
    try:
        left, le = _canonical_projection(primary)
        right, re = _canonical_projection(independent)
        if not le and not re:
            return original
        compared = verify_dual_formalization_v3(left, right, stem=stem, timeout_ms=timeout_ms).to_dict()
        preserved = all((compared[k] or {}).get("answers") == original[k]["answers"]
                        for k in ("primary_result", "independent_result"))
        proof = {"original_conflicts": original["conflicts"], "primary": le, "independent": re,
                 "projection_sha256": [left.sha256, right.sha256], "comparison": compared}
        if compared["status"] == "VERIFIED" and preserved:
            return {**original, "status": "VERIFIED", "conflicts": [], "projection_evidence": proof}
        return {**original, "projection_evidence": proof}
    except (ValueError, TypeError, SyntaxError, ArithmeticError, RecursionError) as exc:
        return {**original, "projection_evidence": {"status": "UNKNOWN", "reason": str(exc)}}
