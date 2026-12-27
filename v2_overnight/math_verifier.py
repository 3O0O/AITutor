"""Answer-free arithmetic observations for the controller and audit tooling.

The ledger checks each evidence span again with its actual source bindings.
These surface diagnostics never grant quantities, ownership or completion.
"""
from __future__ import annotations

from .math_core import (
    analyze, canonical_expr_signature, check_explicit_answer_surface, grounded_numbers,
    is_valid_scalar_integer, tree_signature, verify_calculation, verify_equation,
)
from .segments import segment_text
from .submission import (
    assess_final_submission, explicit_result_values, extract_final_answer_strict,
    final_declaration_values, has_final_conflict,
)


def _observe(text, quantities, steps):
    bindings = {q.definition: q.value for q in quantities if getattr(q, "definition", "")}
    if steps is None:
        spans = (r[:2] for s in segment_text(text) for r in s.equations)
    else:
        spans = (step["span"] for step in steps if "expr_quote" in step)
    for a, b in spans:
        surface = text[a:b]
        expr = surface.removesuffix("=?").strip()
        fact = analyze(expr, bindings)
        if fact.definition and fact.status == "verified" and fact.evaluated and fact.substitution_ok:
            bindings[fact.definition] = fact.exact_value
        value = str(fact.exact_value) if fact.exact_value is not None else None
        rhs = str(fact.side_values[-1]) if "=" in surface and fact.side_values else None
        yield dict(start=a, end=b, span_text=surface, status=fact.status,
                   canonical_sig=tree_signature(fact.tree) if fact.tree else None,
                   operands=list(fact.operands), has_nontrivial_operation=fact.nontrivial,
                   evaluated_value=value, lhs_val=value, rhs_val=rhs,
                   rhs_is_literal=bool(rhs and fact.ast[-1][0] == "num"),
                   definition=fact.definition, substitution_ok=fact.substitution_ok,
                   equality="=" in surface, evaluated=fact.evaluated)


def verify_text_arithmetic(text: str, *, problem="", quantities=(), steps=None):
    equations = [row for row in _observe(text, quantities, steps) if row["equality"]]
    statuses = {row["status"] for row in equations}
    status = next((s for s in ("contradicted", "unknown", "verified") if s in statuses), "no_equations")
    return dict(status=status, equations=equations, has_equations=bool(equations),
                has_contradiction="contradicted" in statuses, has_unknown_equation="unknown" in statuses,
                claimed_final_value=extract_final_answer_strict(text)["value_str"])


def extract_unevaluated_operations(text, *, tutor=True, problem="", quantities=(), steps=None):
    return [row for row in _observe(text, quantities, steps)
            if row["has_nontrivial_operation"] and not row["evaluated"]]


def detect_offline_disclosure(text, gold_int=None, prior_student_values=frozenset(),
                              prior_student_plans=frozenset(), protect_plan=True,
                              protect_result=True, *, after_tutor=None, **context):
    """Never select a disclosure by matching gold. Use committed typed evidence."""
    reasons, matches = [], []
    if after_tutor is not None:
        if (not after_tutor.messages or after_tutor.messages[-1].role != "tutor"
                or after_tutor.messages[-1].text != text):
            raise ValueError("Disclosure audit requires the committed tutor message")
        reasons.extend(after_tutor.last_disclosure_reasons)
        for obs in after_tutor.last_observations:
            if obs.state == "EXPOSED":
                start, end = obs.span
                matches.append(dict(reason=obs.reason, start=start, end=end, span_text=text[start:end]))
    elif protect_result and any(int(n) not in prior_student_values for n in final_declaration_values(text)):
        reasons.append("explicit_result")
    return dict(disclosed=bool(reasons), reasons=reasons, matches=matches, annotations=[],
                plan_disclosed="new_executable_plan" in reasons,
                result_disclosed=any(r != "new_executable_plan" for r in reasons))
