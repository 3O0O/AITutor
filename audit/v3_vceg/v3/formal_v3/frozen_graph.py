"""Lower one blind v2 wire spec to v3 without solutions, judges, IDs or the other spec.

This compatibility reader is the only family-dispatched part of v3 solving.
Unspecified historical equations are not reconstructed from an official answer.
"""
from __future__ import annotations

from fractions import Fraction
import re

from audit.v3_vceg.formal.spec import LINEAR_FAMILIES, MathSpec, linear_domains, set_requested_role
from .ir import (ConstraintNode, DomainInvariant, ExecutableProblemGraph, ObjectiveSpec,
                 RequestedSlot, SymbolSpec)
from .normalized_v2_adapter import _math_text


class MissingModel(ValueError):
    """The frozen wire data does not encode this obligation."""


def _affine(row):
    terms = [f"({k})*{var}" for var, k in row["coefficients"].items() if Fraction(k)]
    return " + ".join([str(row.get("constant", 0)), *terms])


def _bound(domain):
    return 1 if domain.startswith("positive") else 0 if domain.startswith("nonnegative") else None


def _time(span):
    if re.search("原来|原有|original|initial", span):
        return "initial"
    return ""


def lower_frozen(raw: dict) -> ExecutableProblemGraph:
    s = MathSpec.from_dict(raw)
    m, q = s.executable_model, s.requested_quantity
    symbols, constraints, slots, invariants = [], [], [], []
    domain = "algebra"
    sense = {"exact_value": "exact", "multi_blank": "exact", "choice": "exact",
             "maximize": "maximize", "minimize": "minimize"}.get(s.goal_polarity)
    if not sense:
        raise MissingModel(f"no executable {s.goal_polarity} projection in frozen spec")

    def slot(role, expression, span=q.stem_span, unit=q.unit):
        slots.append(RequestedSlot(role, expression, unit, _time(span), span))

    def variable(name, domain_type="integer", lo=0, hi=None):
        symbols.append(SymbolSpec(name, domain_type, lo, hi))

    if s.family in LINEAR_FAMILIES:
        if s.family == "transfer_ratio" and "total_conserved" in s.structural_traits:
            invariants.append(DomainInvariant("total_conserved", s.structural_traits["total_conserved"], domain))
        domains = linear_domains(s.family, m)
        for name in m["variables"]:
            d = domains[name]
            variable(name, "integer" if "integer" in d else "rational", _bound(d))
        constraints.extend(f"{_affine(eq)} == ({eq['rhs']})" for eq in m["equations"])
        expressions = {k: _affine(v) for k, v in m.get("expressions", {}).items()}
        for name, ex in expressions.items():
            lo = _bound(domains[name])
            if lo is not None:
                constraints.append(f"({ex}) >= {lo}")
            if "integer" in domains[name]:
                # An auxiliary integer variable preserves integrality of an affine observable.
                aux = f"observable_{len(symbols)}"
                variable(aux, "integer", lo)
                constraints.append(f"{aux} == ({ex})")
        for given in s.quantities:
            if not given.is_unknown and given.name in domains:
                ex = expressions.get(given.name, given.name)
                constraints.append(f"({ex}) == ({given.value})")
        for j, name in enumerate(m.get("outputs", [q.name])):
            # v2 has a single request citation for its entire ordered output vector.
            role = "requested" if "outputs" not in m else f"blank_{j + 1}"
            slot(role, expressions.get(name, name))
    elif s.family == "set_overlap":
        domain = "set_regions"
        roles = {"intersection": "both", "a_only": "first_only", "b_only": "second_only",
                 "union": "first_only + both + second_only", "neither": "neither",
                 "universe": "first_only + both + second_only + neither"}
        name = set_requested_role(s) or {"total": "universe", "universe": "universe"}.get(q.name)
        if name not in roles:
            raise MissingModel("undeclared region projection")
        for v in ("both", "first_only", "second_only"):
            variable(v)
        constraints.extend([f"first_only + both == {m['a']}", f"second_only + both == {m['b']}"])
        needs_outside = set(m) & {"universe", "outside_both", "neither_min", "neither_max"}
        if needs_outside or name in {"universe", "neither"}:
            variable("neither")
        for key, lhs in {"universe": roles["universe"] + " ==", "outside_both": "neither ==",
                         "intersection": "both ==", "neither_min": "neither >=",
                         "neither_max": "neither <="}.items():
            if key in m:
                constraints.append(f"{lhs} {m[key]}")
        slot(name, roles[name])
    elif s.family == "arithmetic_factoring":
        expr = "+".join(f"{a}*{b}" for a, b in m["terms"])
        if q.name not in {"value", "total_value"} and _math_text(q.name) != expr:
            raise MissingModel("unbound arithmetic projection")
        slot("value", expr)
    elif s.family == "array_geometry":
        domain = "geometry"
        variable("side", lo=1)
        variable("count", lo=1)
        if m["kind"] == "solid":
            constraints.append("count == side * side")
        else:
            constraints.append("(count == 1 and side == 1) or (side > 1 and count == 4*(side-1))")
        constraints.append(f"{m['given']} == {m['value']}")
        if q.name not in {"side", "count"}:
            raise MissingModel("unbound geometry projection")
        slot(q.name, q.name)
        invariants.append(DomainInvariant("geometry_kind", m["kind"], domain))
    elif s.family == "partition_counting" and m["mode"] == "parts":
        domain = "partition"
        if q.name != "count" or sense != "exact":
            raise MissingModel("no frozen partition count projection")
        sense = "count"
        if m["parts"] > 32:
            raise MissingModel("partition arity exceeds replay budget")
        parts = [f"part_{j}" for j in range(m["parts"])]
        for v in parts:
            variable(v, lo=int(not s.structural_traits["allow_empty_parts"]), hi=m["total"])
        constraints.append(f"{' + '.join(parts)} == {m['total']}")
        if not s.structural_traits["containers_distinguishable"]:
            constraints.extend(f"{a} <= {b}" for a, b in zip(parts, parts[1:]))
        if s.structural_traits.get("allow_duplicate_elements") is False:
            constraints.extend(f"{a} != {b}" for j, a in enumerate(parts) for b in parts[j+1:])
        if s.structural_traits.get("allow_singleton") is False and len(parts) == 1:
            constraints.append("False")
        for key in ("allow_empty_parts", "containers_distinguishable"):
            invariants.append(DomainInvariant(key, s.structural_traits[key], domain))
        slot("count", "count")
    elif s.family == "partition_counting":
        domain = "finite_subset"
        signed = m["mode"] == "signed_subset_product"
        members = m["terms"][1:] if signed else m["elements"]
        if len(set(members)) != len(members) or q.name not in {"max_product", "min_product", "product"}:
            raise MissingModel("no distinct finite-set product projection")
        symbols.append(SymbolSpec("subset", "finite_set", values=tuple(sorted(members))))
        constraints.append(f"{sum(m['terms'])} - 2*sum(subset) == {m['signed_total']}" if signed
                           else f"sum(subset) == {m['target_sum']}")
        if not s.structural_traits.get("allow_empty_parts", signed):
            constraints.append("card(subset) > 0")
        if s.structural_traits.get("allow_singleton") is False:
            constraints.append("card(subset) != 1")
        slot("product", "prod(subset)")
    elif s.family == "divisibility_remainder":
        if m["mode"] == "remainder" and q.name == "remainder":
            slot("remainder", f"{m['dividend']} % {m['divisor']}")
        elif m["mode"] in {"congruence", "neither_multiple"} and q.name in {"value", "count"}:
            variable("member", lo=m["lower"], hi=m["upper"])
            if m["mode"] == "congruence":
                constraints.append(f"member % {m['divisor']} == {m['remainder']}")
            else:
                constraints.extend(f"member % {d} != 0" for d in m["divisors"])
            if q.name == "count":
                sense = "count"
            slot(q.name, q.name if sense == "count" else "member")
        else:
            raise MissingModel("unbound residue projection")
    else:
        raise MissingModel("no executable relation supplied by blind formalizer")

    for j, fact in enumerate(s.quantities):
        if not fact.is_unknown:
            # Keep independent source citations, even if another citation duplicates the same fact.
            value = str(fact.value)
            symbols.append(SymbolSpec(f"given_{j}", "rational", value, value, unit=fact.unit,
                                      role="given", stem_span=fact.stem_span))
    objective = ObjectiveSpec(sense, slots[0].expression if sense in {"minimize", "maximize"} else None)
    return ExecutableProblemGraph(symbols=tuple(symbols), constraints=tuple(map(ConstraintNode, constraints)),
                                  requested_slots=tuple(slots), objective=objective, invariants=tuple(invariants),
                                  domain=domain, stem=s.stem)
