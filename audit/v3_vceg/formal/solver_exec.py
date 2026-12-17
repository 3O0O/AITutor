"""Exact solvers for validated stem specifications and a closed vocabulary of claims.

VERIFIED certifies the modeled quantity. FALSIFIED retains a solution of the model
and records the failed claim. UNKNOWN covers unsupported questions, non-unique
answers and enumeration budgets. INVALID and INFEASIBLE distinguish an ill-typed
instance from a well-formed instance with an empty feasible set.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import combinations
from math import isqrt, lcm, prod

from .spec import LINEAR_FAMILIES, MathSpec, exact_number, linear_domains, set_requested_role


@dataclass
class SolverResult:
    status: str
    answer: object = None
    witness: dict = field(default_factory=dict)
    bounds: dict = field(default_factory=dict)
    reason: str = ""


class _BudgetError(Exception):
    pass


# Count search nodes as well as complete assignments. A limit never yields a
# partial count or an optimum over a truncated feasible set.
MAX_SEARCH_NODES = 100_000
MAX_PARTS = 32
MAX_SOLUTIONS = 10_000
EXACT_GOALS = {"exact_value", "choice"}


def _verified(answer, witness, bounds=None):
    return SolverResult("VERIFIED", answer, witness, bounds or {})


def _unknown(reason):
    return SolverResult("UNKNOWN", reason=reason)


def _infeasible(reason):
    return SolverResult("INFEASIBLE", reason=reason)


def _q(value):
    """Allow exact computed answers to exceed the size of a model input literal."""
    if type(value) is int or isinstance(value, Fraction):
        return Fraction(value)
    return exact_number(value)


def _regions(a, b, overlap, neither):
    return (overlap, a - overlap, b - overlap, neither)


def _set_overlap(spec, m):
    a, b = m["a"], m["b"]
    universe = m.get("universe")
    neither_lo = m.get("neither_min", 0)
    neither_hi = m.get("neither_max")
    if "outside_both" in m:
        neither_lo = max(neither_lo, m["outside_both"])
        neither_hi = min(m.get("neither_max", m["outside_both"]), m["outside_both"])
    low, high = 0, min(a, b)
    if universe is not None:
        low = max(low, a + b - universe + neither_lo)
        if neither_hi is not None:
            high = min(high, a + b - universe + neither_hi)
    if "intersection" in m:
        low = max(low, m["intersection"])
        high = min(high, m["intersection"])
    if low > high or (neither_hi is not None and neither_lo > neither_hi):
        return _infeasible("no nonnegative four-region Venn assignment satisfies the constraints")

    def regions(i):
        outside = neither_lo if universe is None else universe - a - b + i
        return _regions(a, b, i, outside)

    left, right = regions(low), regions(high)
    role = set_requested_role(spec)
    values = {
        "intersection": (low, high), "a_only": (a - low, a - high),
        "b_only": (b - low, b - high), "union": (a + b - low, a + b - high),
        "neither": (left[3], right[3] if universe is not None else neither_hi),
    }
    if spec.requested_quantity.name in {"universe", "total"} and "intersection" in m and "outside_both" in m:
        # The fixed overlap and outside count determine all four regions.
        role = "universe"
        total = a + b - m["intersection"] + m["outside_both"]
        values[role] = (total, total)
    if role not in values:
        return _unknown("unsupported set quantity")
    v0, v1 = values[role]
    if role == "neither" and universe is None and neither_hi is not None:
        right = _regions(a, b, high, neither_hi)
    if v1 is None:
        lower, upper = v0, None
    else:
        lower, upper = min(v0, v1), max(v0, v1)
    bounds = {"lower": lower, "upper": upper, "min_inter": low, "max_inter": high,
              "neither_lower": left[3],
              "neither_upper": neither_hi if universe is None else right[3],
              "intersection_upper_by_membership": min(a, b),
              "intersection_lower_by_universe": 0 if universe is None else max(0, a + b - universe)}
    witnesses = {"min_regions": left, "max_regions": right}
    polarity = spec.goal_polarity
    if polarity == "maximize":
        answer = upper
    elif polarity == "minimize" or (polarity in EXACT_GOALS and lower == upper):
        answer = lower
    else:
        return SolverResult("UNKNOWN", witness=witnesses, bounds=bounds,
                            reason="the feasible set does not determine the requested set quantity")
    if answer is None:
        return SolverResult("UNKNOWN", witness=witnesses, bounds=bounds,
                            reason="requested set quantity has no finite upper bound")
    attained = left if answer == v0 else right
    both, a_only, b_only, outside = attained
    if (min(attained) < 0 or both + a_only != a or both + b_only != b
            or (universe is not None and sum(attained) != universe)
            or outside < neither_lo or (neither_hi is not None and outside > neither_hi)):
        raise ValueError("invalid constructed Venn witness")
    return _verified(answer, {"regions": attained, **witnesses}, bounds)


def _linear(spec, m):
    variables = m["variables"]
    n = len(variables)
    expressions = m.get("expressions", {})
    equations = list(m["equations"])
    for quantity in spec.quantities:
        if quantity.is_unknown:
            continue
        if quantity.name in variables:
            equations.append({"coefficients": {quantity.name: 1}, "rhs": quantity.value})
        elif quantity.name in expressions:
            expr = expressions[quantity.name]
            equations.append({"coefficients": expr["coefficients"],
                              "rhs": _q(quantity.value) - _q(expr.get("constant", 0))})
    rows = [[_q(eq["coefficients"].get(v, 0)) for v in variables] + [_q(eq["rhs"])]
            for eq in equations]
    pivot_cols = []
    for col in range(n):
        i = len(pivot_cols)
        pivot = next((j for j in range(i, len(rows)) if rows[j][col]), None)
        if pivot is None:
            continue
        rows[i], rows[pivot] = rows[pivot], rows[i]
        scale = rows[i][col]
        rows[i] = [value / scale for value in rows[i]]
        for j, row in enumerate(rows):
            if j != i and row[col]:
                rows[j] = [v - row[col] * w for v, w in zip(row, rows[i])]
        pivot_cols.append(col)
    if any(not any(row[:n]) and row[-1] for row in rows):
        return _infeasible("inconsistent linear equations")
    if len(pivot_cols) != n:
        return _unknown("rank-deficient system; a unique feasible assignment is unproved")
    values = dict(zip(variables, (row[-1] for row in rows[:n])))
    for role, expr in expressions.items():
        values[role] = (_q(expr.get("constant", 0))
                        + sum(_q(k) * values[v] for v, k in expr["coefficients"].items()))
    for v, domain in linear_domains(spec.family, m).items():
        value = values[v]
        if ("integer" in domain and value.denominator != 1
                or domain.startswith("nonnegative") and value < 0
                or domain == "positive_integer" and value <= 0):
            return _infeasible(f"{v} violates its declared domain {domain}")
    for eq in equations:
        if sum(_q(k) * values[v] for v, k in eq["coefficients"].items()) != _q(eq["rhs"]):
            raise ValueError("linear solution failed substitution")
    if spec.goal_polarity == "multi_blank":
        if not m.get("outputs"):
            return _unknown("missing ordered blank roles")
        answer = tuple(values[v] for v in m["outputs"])
    elif (spec.requested_quantity.name in values
          and spec.goal_polarity in EXACT_GOALS | {"maximize", "minimize"}):
        answer = values[spec.requested_quantity.name]
    else:
        return _unknown("linear system does not specify the requested output")
    return _verified(answer, {"values": values}, {"lower": answer, "upper": answer})


def _parts(spec, m):
    if spec.requested_quantity.name != "count" or spec.goal_polarity not in EXACT_GOALS:
        return _unknown("unsupported partition objective")
    traits = spec.structural_traits
    ordered = traits.get("containers_distinguishable")
    empties = traits.get("allow_empty_parts")
    if ordered is None or empties is None:
        return _unknown("part order and emptiness require explicit declarations")
    repeats = traits.get("allow_duplicate_elements")
    repeats = repeats if repeats is not None else True
    total, slots = m["total"], m["parts"]
    if slots > MAX_PARTS:
        raise _BudgetError("part count exceeds search depth")
    smallest = 0 if empties else 1
    solutions = []
    visited = 0

    def visit(prefix, remaining, k, minimum):
        nonlocal visited
        visited += 1
        if visited > MAX_SEARCH_NODES or len(solutions) > MAX_SOLUTIONS:
            raise _BudgetError("partition enumeration budget exceeded")
        if k == 1:
            if remaining >= minimum and (repeats or remaining not in prefix):
                solutions.append((*prefix, remaining))
            return
        last = remaining - (k - 1) * smallest if ordered else remaining // k
        if last - minimum > MAX_SEARCH_NODES:
            raise _BudgetError("partition search interval exceeds enumeration budget")
        for part in range(minimum, last + 1):
            if repeats or part not in prefix:
                next_minimum = smallest if ordered else part + int(not repeats)
                visit((*prefix, part), remaining - part, k - 1, next_minimum)

    if slots != 1 or traits.get("allow_singleton") is not False:
        visit((), total, slots, smallest)
    if len(solutions) > MAX_SOLUTIONS:
        raise _BudgetError("partition witness budget exceeded")
    return _verified(len(solutions), {"solutions": tuple(solutions)})


def _subsets(spec, m):
    signed = m["mode"] == "signed_subset_product"
    if signed:
        terms = m["terms"]
        eligible = terms[1:]  # The first term has no sign slot before it.
        target_sum = Fraction(sum(terms) - m["signed_total"], 2)
    else:
        eligible = m["elements"]
        target_sum = Fraction(m["target_sum"])
    if (1 << len(eligible)) > MAX_SEARCH_NODES:
        raise _BudgetError("subset enumeration budget exceeded")
    traits = spec.structural_traits
    allow_repeat = traits.get("allow_duplicate_elements") is True
    allow_single = traits.get("allow_singleton") is not False
    allow_empty = traits.get("allow_empty_parts")
    if allow_empty is None:
        allow_empty = signed  # Every sign may be '+' unless a minus is required.
    found = {}
    first_signs = None
    assignment_count = 0
    for k in range(len(eligible) + 1):
        if k == 0 and not allow_empty:
            continue
        if k == 1 and not allow_single:
            continue
        for idx in combinations(range(len(eligible)), k):
            subset = tuple(sorted(eligible[i] for i in idx))
            if sum(subset) != target_sum or (not allow_repeat and len(set(subset)) != k):
                continue
            assignment_count += 1
            found[subset] = prod(subset)
            if first_signs is None and signed:
                first_signs = tuple(-1 if i in idx else 1 for i in range(len(eligible)))
            if len(found) > MAX_SOLUTIONS:
                raise _BudgetError("subset witness budget exceeded")
    solutions = tuple(sorted(found))
    witness = {"solutions": solutions, "negative_sum" if signed else "target_sum": target_sum}
    role = spec.requested_quantity.name
    if role == "count" and spec.goal_polarity in EXACT_GOALS:
        return _verified(assignment_count if signed else len(solutions), witness)
    if not solutions:
        return _infeasible("no admissible subset realizes the target sum")
    if signed and role == "signs" and spec.goal_polarity == "multi_blank":
        return _verified(first_signs, witness)
    if role not in {"product", "max_product", "min_product"}:
        return _unknown("unsupported subset quantity")
    direction = spec.goal_polarity
    if (direction not in {"maximize", "minimize"} or role == "max_product" and direction != "maximize"
            or role == "min_product" and direction != "minimize"):
        return _unknown("subset product needs a matching extremum direction")
    lower, upper = min(found.values()), max(found.values())
    answer = upper if direction == "maximize" else lower
    witness["optimal"] = next(s for s in solutions if found[s] == answer)
    return _verified(answer, witness, {"lower": lower, "upper": upper})


def _factoring(spec, m):
    if spec.requested_quantity.name not in {"value", "total_value"} or spec.goal_polarity not in EXACT_GOALS:
        return _unknown("unsupported arithmetic objective")
    products = tuple(_q(a) * _q(b) for a, b in m["terms"])
    return _verified(sum(products), {"products": products})


def _divisibility(spec, m):
    role = spec.requested_quantity.name
    mode = m["mode"]
    if mode == "remainder":
        if role != "remainder" or spec.goal_polarity not in EXACT_GOALS:
            return _unknown("unsupported remainder objective")
        q, r = divmod(m["dividend"], m["divisor"])
        return _verified(r, {"quotient": q, "remainder": r})
    lo, hi = m["lower"], m["upper"]
    if mode == "neither_multiple":
        if role != "count" or spec.goal_polarity not in EXACT_GOALS:
            return _unknown("unsupported complement objective")
        a, b = m["divisors"]
        def multiples(d):
            return hi // d - (lo - 1) // d

        count_a, count_b, common = multiples(a), multiples(b), multiples(lcm(a, b))
        neither = hi - lo + 1 - count_a - count_b + common
        return _verified(neither, {"a": count_a, "b": count_b, "intersection": common,
                                   "regions": (common, count_a - common, count_b - common, neither)})
    d, r = m["divisor"], m["remainder"]
    first = lo + (r - lo) % d
    count = max(0, 1 + (hi - first) // d)
    last = first + (count - 1) * d
    witness = {"first": first if count else None, "last": last if count else None,
               "stride": d, "count": count}
    if role == "count" and spec.goal_polarity in EXACT_GOALS:
        return _verified(count, witness)
    if role != "value":
        return _unknown("unsupported congruence objective")
    if not count:
        return _infeasible("no residue-class member in range")
    if spec.goal_polarity == "maximize":
        ans = last
    elif spec.goal_polarity == "minimize" or (count == 1 and spec.goal_polarity in EXACT_GOALS):
        ans = first
    else:
        return _unknown("residue class does not uniquely determine the requested value")
    return _verified(ans, witness, {"lower": first, "upper": last})


def _geometry(spec, m):
    side_given = m["given"] == "side"
    if spec.requested_quantity.name != ("count" if side_given else "side") or spec.goal_polarity not in EXACT_GOALS:
        return _unknown("unsupported square array objective")
    value = m["value"]
    solid = m["kind"] == "solid"
    if side_given:
        side = value
    else:
        side = isqrt(value) if solid else (1 if value == 1 else value // 4 + 1)
    if side < 1:
        return _infeasible("square array must have a positive side")
    count = side**2 if solid else (1 if side == 1 else 4 * (side - 1))
    if not side_given and count != value:
        return _infeasible("count cannot form the specified square array")
    return _verified(count if side_given else side, {"kind": m["kind"], "side": side, "count": count})


def _assume_one_type(model, values, baseline):
    variables = model["variables"]
    if len(variables) != 2 or baseline not in variables:
        return False, {}
    alternative = next(v for v in variables if v != baseline)
    count, score = None, None
    for eq in model["equations"]:
        a, b = (_q(eq["coefficients"].get(v, 0)) for v in (baseline, alternative))
        if a == b and a != 0:
            count = _q(eq["rhs"]) / a
        elif a != b:
            score = (a, b, _q(eq["rhs"]))
    if count is None or score is None:
        return False, {}
    base_rate, alt_rate, actual = score
    all_base = base_rate * count
    replacements = (actual - all_base) / (alt_rate - base_rate)
    feasible = (count >= 0 and 0 <= replacements <= count and replacements.denominator == 1
                and count.denominator == 1 and replacements == values[alternative]
                and count - replacements == values[baseline])
    return feasible, {"baseline": baseline, "all_baseline_total": all_base,
                      "per_replacement_change": alt_rate - base_rate, "alternative": alternative,
                      "replacements": replacements}


def _same_answer(spec, result, claimed):
    if isinstance(result.answer, tuple):
        if type(claimed) not in (tuple, list):
            return False
        if len(result.answer) != len(claimed):
            return False
        numbers = tuple(_q(v) for v in claimed)
        m = spec.executable_model
        if (m.get("mode") == "signed_subset_product" and spec.requested_quantity.name == "signs"):
            if any(s not in (-1, 1) for s in numbers):
                return False
            terms = m["terms"]
            negative = tuple(sorted(v for sign, v in zip(numbers, terms[1:]) if sign == -1))
            return negative in result.witness["solutions"]
        return numbers == result.answer
    return _q(claimed) == result.answer


def _check_claim(spec, result, claim):
    if not isinstance(claim, dict):
        claim = {"kind": "answer", "value": claim}
    kind = claim.get("kind")
    required = {
        "answer": {"value"}, "quantity": {"role"}, "partition": {"parts"},
        "factor": {"factor", "quotients"}, "signed_balance": {"total", "negative_coefficient", "rhs"},
        "assume_one_type": {"baseline"}, "expression": {"role", "coefficients"},
    }
    if not isinstance(kind, str) or kind not in required:
        return _unknown("unsupported claim kind")
    extra = {"constant"} if kind == "expression" else set()
    keys = claim.keys() - {"kind"}
    if not required[kind] <= keys <= (required[kind] | extra):
        raise ValueError("incorrect claim fields")
    m = spec.executable_model
    role = spec.requested_quantity.name
    proof = {}
    if kind == "answer":
        ok = _same_answer(spec, result, claim["value"])
        if not ok and spec.goal_polarity in {"maximize", "minimize"}:
            proof = {"claimed": claim["value"], "attained": result.answer, **result.bounds}
    elif kind == "quantity":
        ok = claim["role"] == role
        proof = {"requested_role": role, "candidate_role": claim["role"]}
    elif kind == "partition":
        parts = claim["parts"]
        if type(parts) not in (list, tuple) or len(parts) > MAX_PARTS:
            raise ValueError("expected a bounded list of parts")
        if any(type(p) is not int for p in parts):
            raise ValueError("parts must be exact integers")
        ok = m.get("mode") == "parts" and len(parts) == m["parts"]
        if ok:
            values = tuple(parts) if spec.structural_traits["containers_distinguishable"] else tuple(sorted(parts))
            ok = values in result.witness["solutions"]
        proof = {"candidate_parts": tuple(parts), "required_parts": m.get("parts")}
    elif kind == "factor":
        if spec.family != "arithmetic_factoring":
            return _unknown("factor claim requires a sum-of-products model")
        factor = _q(claim["factor"])
        quotients = claim["quotients"]
        if type(quotients) not in (tuple, list):
            raise ValueError("factor quotients must be a sequence")
        ok = len(quotients) == len(m["terms"]) and factor != 0
        reduced_terms = []
        if ok:
            for (a, b), supplied in zip(m["terms"], quotients):
                a, b, q = _q(a), _q(b), _q(supplied)
                if factor * q == a:
                    reduced_terms.append(q * b)
                elif factor * q == b:
                    reduced_terms.append(a * q)
                else:
                    ok = False
                    break
        ok = ok and factor * sum(reduced_terms) == result.answer
        proof = {"factor": factor, "reduced_terms": tuple(reduced_terms)}
    elif kind == "signed_balance":
        if m.get("mode") != "signed_subset_product":
            return _unknown("sign balance requires a signed-term model")
        total = sum(m["terms"])
        ok = (_q(claim["total"]) == total and _q(claim["negative_coefficient"]) == -2
              and _q(claim["rhs"]) == m["signed_total"])
        proof = {"total": total, "negative_coefficient": -2,
                 "negative_sum": result.witness["negative_sum"], "rhs": m["signed_total"]}
    elif kind == "assume_one_type":
        if spec.family not in LINEAR_FAMILIES:
            return _unknown("type replacement requires a linear model")
        ok, proof = _assume_one_type(m, result.witness["values"], claim["baseline"])
    else:  # A named affine expression for the requested quantity.
        if spec.family not in LINEAR_FAMILIES:
            return _unknown("affine expression claim requires named linear quantities")
        values = result.witness["values"]
        coefficients = claim["coefficients"]
        if not isinstance(coefficients, dict) or not coefficients:
            raise ValueError("expression requires named inputs")
        ok = claim["role"] == role and coefficients.keys() <= values.keys()
        if ok:
            computed = (_q(claim.get("constant", 0))
                        + sum(_q(k) * values[v] for v, k in coefficients.items()))
            ok = computed == result.answer
            proof = {"computed": computed, "requested_role": role}
    witness = {**result.witness, "claim_check": proof}
    return replace(result, status="VERIFIED" if ok else "FALSIFIED", witness=witness,
                   reason="" if ok else f"{kind} claim conflicts with the verified model")


def solve_and_verify(spec: MathSpec | dict, claim=None) -> SolverResult:
    """Solve a grounded model and optionally verify a closed, typed mathematical claim.

    A scalar (or ordered list of blank values) checks the requested answer. A
    claim object can instead check membership of a partition, a factor with
    its per-term quotients, a signed balance, an all-one-type derivation, a
    named role, or a named affine expression. Each check retains its model's
    witnesses, including the extremal counterexample to an incorrect answer.
    """
    try:
        if type(spec) is dict:
            spec = MathSpec.from_dict(spec)
        if not isinstance(spec, MathSpec):
            raise ValueError("expected MathSpec or its JSON object")
        spec.validate()
        family, model = spec.family, spec.executable_model
        if family == "set_overlap":
            result = _set_overlap(spec, model)
        elif family in LINEAR_FAMILIES:
            result = _linear(spec, model)
        elif family == "partition_counting":
            result = _parts(spec, model) if model["mode"] == "parts" else _subsets(spec, model)
        elif family == "arithmetic_factoring":
            result = _factoring(spec, model)
        elif family == "divisibility_remainder":
            result = _divisibility(spec, model)
        elif family == "array_geometry":
            result = _geometry(spec, model)
        else:
            return _unknown("unsupported problem family")
        if result.status == "VERIFIED" and claim is not None:
            return _check_claim(spec, result, claim)
        return result
    except _BudgetError as exc:
        return _unknown(str(exc))
    except (ValueError, TypeError, KeyError, ZeroDivisionError, OverflowError) as exc:
        return SolverResult("INVALID", reason=str(exc))
