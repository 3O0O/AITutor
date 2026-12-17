"""Check an operation transfer between two already-formalized math problems.

A mapping has six required fields. `anchor_op` identifies a reusable operation.
`target_subgoal` and `remaining_steps_to_requested` contain closed operation
records with an `op` and an `output`. The verifier binds quoted outputs to
the target request or its ordered blank clauses. Arithmetic operands may
refer to model roles, quoted givens or unambiguous known numeric values.
`role_correspondences` pairs grounded source and target references.
`changed_conditions` records each changed field, its old and new values and
the operation implementing the adaptation. `candidate_hint_goal` must be on
the verified path to the requested quantity.

For example, a ratio transfer may start at {"op": "linear_solve", "output":
"final_holding"}, then use {"op": "subtract", "operands": ["final_holding",
"initial_holding"], "output": "transfer_delta", "value": 1}. The second step
is checked as an identity between the target's named affine quantities.
"""

from dataclasses import dataclass, field
from copy import deepcopy
from fractions import Fraction
import re
from typing import Any

from .solver_exec import solve_and_verify
from .spec import (
    LINEAR_FAMILIES, MathSpec, canonical_unit, exact_number, normalize_span, requires_conservation,
    set_requested_role,
)


@dataclass(frozen=True)
class MappingResult:
    status: str
    classification: str
    reason: str
    witness: dict = field(default_factory=dict)


class MappingFailure(ValueError):
    def __init__(self, reason, **witness):
        super().__init__(reason)
        self.reason = reason
        self.witness = witness


def _require(condition, reason, **witness):
    if not condition:
        raise MappingFailure(reason, **witness)


def _keys(obj, required, optional=()):
    return (isinstance(obj, dict) and set(required) <= obj.keys()
            and obj.keys() <= set(required) | set(optional))


def _sequence(value):
    return isinstance(value, (list, tuple))


def _number(value):
    if isinstance(value, Fraction):
        return value
    try:
        return exact_number(value)
    except ValueError as error:
        raise MappingFailure("INVALID_NUMBER") from error


def _matches(value, expected):
    if _sequence(expected):
        return (_sequence(value) and len(value) == len(expected)
                and all(_matches(x, y) for x, y in zip(value, expected)))
    if type(expected) is int or isinstance(expected, Fraction):
        return _number(value) == expected
    return type(value) is type(expected) and value == expected


_METHODS = {
    "set_regions": {"set_overlap", "divisibility_remainder"},
    "linear_solve": LINEAR_FAMILIES,
    "assume_one_type": LINEAR_FAMILIES,
    "count_parts": {"partition_counting"},
    "signed_balance": {"partition_counting"},
    "subset_product": {"partition_counting"},
    "factor": {"arithmetic_factoring"},
    "array_count": {"array_geometry"},
    "remainder": {"divisibility_remainder"},
    "congruence": {"divisibility_remainder"},
}
_STEP_FIELDS = {
    "set_regions": (), "linear_solve": (), "assume_one_type": ("baseline",),
    "count_parts": (), "signed_balance": ("total", "negative_coefficient", "rhs"),
    "subset_product": (), "factor": ("factor", "quotients"), "array_count": (),
    "remainder": (), "congruence": (), "subtract": ("operands",), "add": ("operands",),
    "complement": ("input",),
}

# Each adaptation must cite an executable operation suited to the changed fact.
_METHOD_FOR_FIELD = {
    "goal_polarity": set(_METHODS),
    "requested_quantity": set(_METHODS),
    "containers_distinguishable": {"count_parts"},
    "allow_empty_parts": {"count_parts", "subset_product"},
    "allow_duplicate_elements": {"count_parts", "subset_product"},
    "allow_singleton": {"subset_product", "count_parts"},
    "total_conserved": {"linear_solve", "assume_one_type"},
    "array_geometry": {"array_count"},
}
_REASON_FOR_FIELD = {
    "goal_polarity": "NEGATIVE_TRANSFER_POLARITY",
    "requested_quantity": "INCOMPLETE_PARTIAL_TRANSFER",
    "containers_distinguishable": "NEGATIVE_TRANSFER_DISTINGUISHABILITY",
    "total_conserved": "INCOMPLETE_PARTIAL_TRANSFER",
    "array_geometry": "NEGATIVE_TRANSFER_ARRAY_GEOMETRY",
}


def _literal(text):
    return normalize_span(text).replace(r"\times", "×")


def _contains(text, literal):
    """Match normalized quotes without taking part of a number or identifier."""
    if not literal or literal not in text:
        return False
    pattern = re.escape(literal)
    if literal[0].isascii() and literal[0].isalnum():
        pattern = r"(?<![a-zA-Z0-9_])" + pattern
    if literal[-1].isascii() and literal[-1].isalnum():
        pattern += r"(?![a-zA-Z0-9_])"
    if literal[0].isdigit():
        pattern = r"(?<![0-9][./])" + pattern
    if literal[-1].isdigit():
        pattern += r"(?![./][0-9])"
    return re.search(pattern, text) is not None


def _literal_binding(spec, ref):
    _require(type(ref) in (str, int), "TARGET_ENTITY_BINDING", reference=ref)
    if type(ref) is int:
        _number(ref)
    _require(type(ref) is not str or len(ref) <= 32768, "TARGET_ENTITY_BINDING")
    literal = _literal(str(ref))
    _require(0 < len(literal) <= 32768 and any(ch.isalnum() for ch in literal),
             "TARGET_ENTITY_BINDING", reference=ref)
    try:
        number = exact_number(literal)
    except ValueError:
        _require(_contains(_literal(spec.stem), literal), "TARGET_ENTITY_BINDING", reference=ref)
        if len(literal) == 1:
            _require(any(_literal(e) == literal for e in spec.entities),
                     "TARGET_ENTITY_BINDING", reference=ref)
    else:
        _require(any(not q.is_unknown and exact_number(q.value) == number for q in spec.quantities)
                 or any(_literal(e) == literal for e in spec.entities),
                 "TARGET_ENTITY_BINDING", reference=ref)
    return literal


def _bindings(anchor, target, links):
    pairs = list(links.items()) if isinstance(links, dict) else links
    _require(_sequence(pairs) and len(pairs) <= 1024, "TARGET_ENTITY_BINDING")
    targets = {}
    entities = {_literal(e): e for e in target.entities}
    anchor_entities = {_literal(e) for e in anchor.entities}
    covered = set()
    for link in pairs:
        _require(_sequence(link) and len(link) == 2, "TARGET_ENTITY_BINDING")
        source, destination = link
        source = _literal_binding(anchor, source)
        destination = _literal_binding(target, destination)
        # A longer quote can identify an entity, as can its unambiguous short
        # form. A generic substring shared by two clubs cannot cover both.
        subject = _entity_ref(entities, destination)
        if subject:
            covered.add(subject)
        dest_key = subject or destination
        source_key = _entity_ref(anchor_entities, source) or source
        _require(dest_key not in targets or targets[dest_key] == source_key,
                 "TARGET_ENTITY_BINDING", target=destination, conflicting_sources=[targets.get(dest_key), source])
        targets[dest_key] = source_key
    required = entities.keys()
    clauses = _blank_clauses(target)
    if clauses:
        # An ordered request listing every subject can include incidental
        # annotations elsewhere in the stem (e.g. the wheels being counted).
        subjects = [{e for e in entities if _contains(clause, e)} for clause in clauses]
        if all(subjects):
            required = set.union(*subjects)
    missing = sorted(entities[e] for e in required - covered)
    _require(not missing, "TARGET_ENTITY_BINDING", missing=missing)


def _entity_ref(entities, literal):
    if literal in entities:
        return literal
    matches = [e for e in entities if _contains(literal, e)
               or (len(literal) >= 2 and _contains(e, literal))]
    return matches[0] if len(matches) == 1 else None


def _blank_clauses(spec):
    outputs = spec.executable_model.get("outputs", ())
    if len(outputs) < 2:
        return []
    text = _literal(spec.requested_quantity.stem_span)
    clauses = [s for s in re.split(r"[,;。!?、]+|(?<![0-9])\.+(?![0-9])", text) if s]
    return clauses if len(clauses) == len(outputs) else []


def _output_aliases(spec):
    """Ground names for outputs in their ordered requested blank clauses."""
    requested = spec.requested_quantity
    request_span = _literal(requested.stem_span)
    aliases = {}

    def add(quote, role):
        literal = _literal(quote)
        if any(ch.isalnum() for ch in literal) or (literal == "=" and spec.family == "arithmetic_factoring"):
            aliases.setdefault(literal, set()).add(role)

    add(requested.stem_span, requested.name)
    model = spec.executable_model
    roles = {*model.get("variables", ()), *model.get("expressions", ())}
    unknowns = [q for q in spec.quantities if q.is_unknown]
    for q in unknowns:
        if q.name in roles:
            add(q.stem_span, q.name)
        elif _literal(q.stem_span) == request_span:
            add(q.name, requested.name)

    if spec.family == "set_overlap" and set_requested_role(spec):
        add(set_requested_role(spec), requested.name)
    clauses = _blank_clauses(spec)
    if clauses:
        entities = {_literal(entity) for entity in spec.entities}
        names = {entity: set() for entity in entities}
        for q in unknowns:
            names.setdefault(_literal(q.stem_span), set()).add(q.name)
        # An entity alone identifies a blank only if its clause names a
        # single subject. E.g. "A minus B" does not ask for A's holding.
        subjects = [{e for e in entities if _contains(s, e)} for s in clauses]
        for quote, qnames in names.items():
            indices = [i for i, clause in enumerate(clauses) if _contains(clause, quote)]
            if len(indices) == 1:
                i = indices[0]
                slot = model["outputs"][i]
                _require(not (qnames & roles) - {slot}, "TARGET_QUANTITY_BINDING",
                         span=quote, declared=sorted(qnames & roles), ordered_output=slot)
                if not qnames and subjects[i] != {quote}:
                    continue
                add(quote, slot)
                for name in qnames:
                    add(name, slot)
    return aliases


def _bound_role(spec, aliases, ref):
    """Resolve only explicit model roles, grounded spans or unique known values."""
    _require(type(ref) in (str, int), "TARGET_QUANTITY_BINDING", role=ref)
    if type(ref) is int:
        _number(ref)
    name = str(ref)
    _require(len(name) <= 32768, "TARGET_QUANTITY_BINDING")
    quote = _literal(name)
    candidates = set(aliases.get(quote, ()))
    model = spec.executable_model
    if name in {spec.requested_quantity.name, *model.get("variables", ()), *model.get("expressions", ())}:
        candidates.add(name)
    try:
        number = exact_number(quote)
    except ValueError:
        number = None
    if number is not None:
        candidates.clear()
    quoted = not candidates and _contains(_literal(spec.stem), quote)
    tokens = re.findall(r"[+-]?[0-9]+(?:[./][0-9]+)?", quote) if quoted else []
    quoted_value = _number(tokens[0]) if len(tokens) == 1 else None
    for q in spec.quantities:
        if q.is_unknown:
            continue
        if number is not None:
            matches = exact_number(q.value) == number
        else:
            matches = (q.name == name or quote == _literal(q.stem_span)
                       or (quoted_value == exact_number(q.value) and _contains(quote, _literal(q.stem_span))))
        if matches:
            candidates.add(q.name)
    _require(len(candidates) <= 1 and (number is None or candidates), "TARGET_QUANTITY_BINDING", role=ref,
             ambiguous=sorted(candidates))
    return next(iter(candidates), name)


def _request_shape(spec):
    """Identify the projection computed by a reusable family operation."""
    name = spec.requested_quantity.name
    if spec.family in LINEAR_FAMILIES:
        model = spec.executable_model
        roles = model.get("outputs", [name])
        expressions = model.get("expressions", {})
        return tuple(("affine", len(expressions[r]["coefficients"])) if r in expressions
                     else ("variable",) for r in roles)
    if spec.family == "set_overlap":
        return ("venn", set_requested_role(spec))
    if spec.family == "arithmetic_factoring":
        return ("sum_of_products",)
    return (spec.family, name)


def _matches_request(ref, spec):
    request = spec.requested_quantity
    span = _literal(request.stem_span)
    if isinstance(ref, str):
        return ref == request.name or (len(ref) <= 32768 and _literal(ref) == span)
    if not (_keys(ref, ("name", "stem_span", "unit"))
            and all(type(v) is str and len(v) <= 32768 for v in ref.values())):
        return False
    return (ref["name"] == request.name and _literal(ref["stem_span"]) == span
            and canonical_unit(ref["unit"], stem=spec.stem, span=span)
            == canonical_unit(request.unit, stem=spec.stem, span=span))


def _adaptations(anchor, target, changes, steps):
    _require(_sequence(changes) and len(changes) <= len(_METHOD_FOR_FIELD),
             "INVALID_CHANGED_CONDITIONS")
    declared = {}
    for change in changes:
        _require(_keys(change, ("field", "from", "to", "using")),
                 "INVALID_CHANGED_CONDITIONS")
        name = change["field"]
        _require(isinstance(name, str) and name in _METHOD_FOR_FIELD
                 and name not in declared, "INVALID_CHANGED_CONDITIONS")
        declared[name] = change

    for name, methods in _METHOD_FOR_FIELD.items():
        needs_declaration = False
        if name == "goal_polarity":
            old, new = anchor.goal_polarity, target.goal_polarity
        elif name == "requested_quantity":
            old, new = anchor.requested_quantity.name, target.requested_quantity.name
            # A checked chain ending at the new request already shows how to
            # reach it. A changed optimization goal has its own checked gate.
            # Renaming two directly analogous outputs needs no adaptation.
            needs_declaration = (len(steps) == 1 and steps[0]["output"] == new
                                 and anchor.goal_polarity == target.goal_polarity
                                 and _request_shape(anchor) != _request_shape(target))
            if not needs_declaration and name not in declared:
                continue
        elif name == "array_geometry":
            old, new = (s.executable_model.get("kind") if s.family == "array_geometry"
                        else None for s in (anchor, target))
        else:
            old, new = (s.structural_traits.get(name) for s in (anchor, target))
        if old == new and not (name == "requested_quantity" and needs_declaration):
            _require(name not in declared, "SPURIOUS_CHANGED_CONDITION", field=name)
            continue
        change = declared.get(name)
        reason = _REASON_FOR_FIELD.get(name, "NEGATIVE_TRANSFER_CONSTRAINT")
        if change is None:
            raise MappingFailure(reason, field=name, anchor=old, target=new)
        using = change["using"]
        if name == "requested_quantity":
            values_match = (change["from"] != change["to"]
                            and _matches_request(change["from"], anchor)
                            and _matches_request(change["to"], target))
        else:
            values_match = (type(change["from"]) is type(old) and change["from"] == old
                            and type(change["to"]) is type(new) and change["to"] == new)
        _require(values_match and isinstance(using, str) and using in methods
                 and any(s["op"] == using for s in steps),
                 reason, field=name, anchor=old, target=new)
        if name == "goal_polarity" and new in ("minimize", "maximize"):
            _require(any(s["op"] == using and s["output"] == target.requested_quantity.name
                         for s in steps), reason, field=name, target=new)
        if name == "requested_quantity":
            _require(any(s["op"] == using and s["output"] == new for s in steps),
                     reason, field=name, target=new)
    return tuple(declared)


def _method_applies(spec, method):
    if method not in _METHODS or spec.family not in _METHODS[method]:
        return False
    mode = spec.executable_model.get("mode")
    if method == "set_regions" and spec.family == "divisibility_remainder":
        return mode == "neither_multiple"
    if method == "count_parts":
        return mode == "parts"
    if method == "signed_balance":
        return mode == "signed_subset_product"
    if method == "subset_product":
        return (mode in ("signed_subset_product", "subset_product")
                and spec.requested_quantity.name in ("min_product", "max_product", "product")
                and spec.goal_polarity in ("minimize", "maximize"))
    if method in ("remainder", "congruence"):
        return mode == method
    return True


def _check_anchor_op(anchor, op):
    _require(_method_applies(anchor, op), "ANCHOR_OPERATION_MISMATCH", operation=op)
    if op == "assume_one_type":
        _require(any(solve_and_verify(anchor, {"kind": op, "baseline": name}).status
                     == "VERIFIED" for name in anchor.executable_model["variables"]),
                 "ANCHOR_OPERATION_MISMATCH", operation=op)
    elif op == "factor":
        # Distributivity applies to rational coefficients as well as integers.
        _require(len(anchor.executable_model["terms"]) >= 2, "ANCHOR_OPERATION_MISMATCH")


def _check_claim(spec, claim):
    result = solve_and_verify(spec, claim)
    _require(result.status == "VERIFIED", "FALSE_TARGET_OPERATION",
             claim=claim, solver_status=result.status, evidence=result.witness)
    return result


def _linear_form(spec, role):
    """Canonical affine identity in the target variables, independent of solution."""
    model = spec.executable_model
    variables = model["variables"]
    if role in variables:
        return tuple(Fraction(v == role) for v in variables) + (Fraction(0),)
    if role in model.get("expressions", {}):
        expr = model["expressions"][role]
        return (tuple(exact_number(expr["coefficients"].get(v, 0)) for v in variables)
                + (exact_number(expr.get("constant", 0)),))
    for q in spec.quantities:
        if q.name == role and not q.is_unknown:
            return (Fraction(0),) * len(variables) + (exact_number(q.value),)
    raise MappingFailure("TARGET_QUANTITY_BINDING", role=role)


def _arithmetic_step(spec, result, step, previous):
    operands = step["operands"]
    _require(spec.family in LINEAR_FAMILIES and _sequence(operands) and len(operands) == 2
             and all(isinstance(x, str) for x in operands) and previous in operands,
             "INCOMPLETE_PARTIAL_TRANSFER")
    units = {q.name: canonical_unit(q.unit, stem=spec.stem, span=q.stem_span) for q in spec.quantities}
    req = spec.requested_quantity
    units[req.name] = canonical_unit(req.unit, stem=spec.stem, span=req.stem_span)
    used_units = {units[role] for role in (*operands, step["output"]) if role in units}
    _require(len(used_units) <= 1, "TARGET_UNIT_MISMATCH", units=sorted(used_units))
    left, right = (_linear_form(spec, r) for r in operands)
    sign = -1 if step["op"] == "subtract" else 1
    form = _linear_form(spec, step["output"])
    residual = tuple(a + sign * b - output for a, b, output in zip(left, right, form))
    # A stem formalizer may encode a balance as an affine observable or as a
    # separate equation among named stocks and flows. Both prove this step.
    _require(_is_balance(residual, spec.executable_model),
             "FALSE_TARGET_OPERATION", operation=step["op"], operands=operands)
    values = result.witness["values"]
    return form[-1] + sum(c * values[v] for c, v in zip(form, spec.executable_model["variables"]))


def _is_balance(residual, model):
    if not any(residual):
        return True
    pivot = next(i for i, value in enumerate(residual) if value)
    for equation in model["equations"]:
        row = tuple(exact_number(equation["coefficients"].get(v, 0)) for v in model["variables"])
        row += (-exact_number(equation["rhs"]),)
        if row[pivot] and all(a * row[pivot] == b * residual[pivot] for a, b in zip(residual, row)):
            return True
    return False


def _target_step(spec, result, step, previous):
    op, output = step["op"], step["output"]
    requested = spec.requested_quantity.name
    if op in ("subtract", "add"):
        return _arithmetic_step(spec, result, step, previous)
    if op == "complement":
        _require(previous == step["input"] == "union"
                 and spec.family == "divisibility_remainder"
                 and spec.executable_model.get("mode") == "neither_multiple"
                 and output == requested, "INCOMPLETE_PARTIAL_TRANSFER")
        count = spec.executable_model["upper"] - spec.executable_model["lower"] + 1
        return count - sum(result.witness["regions"][:3])
    _require(_method_applies(spec, op), "TARGET_OPERATION_MISMATCH", operation=op)
    slots = spec.executable_model.get("outputs", ())
    if op == "linear_solve" and previous in slots and output in slots:
        # The same solved system gives a separate certificate for each blank.
        return result.witness["values"][output]
    if previous is not None:
        _require(op == "subset_product" and previous == "negative_sum"
                 and step.get("input") == previous, "INCOMPLETE_PARTIAL_TRANSFER")
    else:
        _require("input" not in step, "INCOMPLETE_PARTIAL_TRANSFER")
    if op == "linear_solve" and output != requested:
        values = result.witness["values"]
        _require(output in values, "TARGET_QUANTITY_BINDING", role=output)
        return values[output]
    if op == "set_regions" and spec.family == "divisibility_remainder":
        _require(output == "union", "TARGET_QUANTITY_BINDING", role=output)
        return sum(result.witness["regions"][:3])
    if op == "signed_balance":
        _require(output == "negative_sum", "TARGET_QUANTITY_BINDING", role=output)
        checked = _check_claim(spec, {"kind": op, **{f: step[f] for f in _STEP_FIELDS[op]}})
        return checked.witness["negative_sum"]
    _require(output == requested, "TARGET_QUANTITY_BINDING", role=output)
    if op in ("factor", "assume_one_type"):
        _check_claim(spec, {"kind": op, **{f: step[f] for f in _STEP_FIELDS[op]}})
    if op == "count_parts" and "parts" in step:
        _check_claim(spec, {"kind": "partition", "parts": step["parts"]})
    return result.answer


def _steps(proposed, spec, aliases):
    remaining = proposed["remaining_steps_to_requested"]
    _require(_sequence(remaining) and len(remaining) <= 16, "INVALID_MAPPING")
    steps = [proposed["target_subgoal"], *remaining]
    checked = []
    for step in steps:
        _require(isinstance(step, dict) and isinstance(step.get("op"), str),
                 "INVALID_OPERATION")
        op = step["op"]
        _require(op in _STEP_FIELDS, "UNSUPPORTED_OPERATION", operation=op)
        optional = ["value"]
        if op == "count_parts":
            optional.append("parts")
        if op == "subset_product":
            optional.append("input")
        _require(_keys(step, ("op", "output", *_STEP_FIELDS[op]), optional)
                 and isinstance(step["output"], str), "INVALID_OPERATION", operation=op)
        submitted = step["output"]
        step = {**step, "output": _bound_role(spec, aliases, submitted)}
        if submitted != step["output"]:
            step["submitted_output"] = submitted
        for field in ("baseline", "input"):
            if field in step:
                step[field] = _bound_role(spec, aliases, step[field])
        if "operands" in step:
            _require(_sequence(step["operands"]) and len(step["operands"]) == 2,
                     "INCOMPLETE_PARTIAL_TRANSFER")
            step["operands"] = [_bound_role(spec, aliases, r) for r in step["operands"]]
        checked.append(step)
    # Some producers repeat the first projection at the start of "remaining".
    # Fold only the literally repeated, assertion-free linear operation.
    if (len(checked) >= 2 and set(steps[0]) == {"op", "output"}
            and steps[0]["op"] == "linear_solve" and steps[0] == steps[1]):
        del checked[1]
    return checked


def verify_operation_mapping(anchor_spec: MathSpec | dict, target_spec: MathSpec | dict,
                             proposed_mapping: dict[str, Any]) -> MappingResult:
    """Verify the submitted target operation and its path to the current request.

    Pass results contain an executable witness for each target step. An unknown
    method or unsupported model abstains. A contradictory mapping yields FAIL.
    """
    try:
        checked_specs = []
        for spec in (anchor_spec, target_spec):
            if type(spec) is dict:
                checked_specs.append(MathSpec.from_dict(spec))
            elif isinstance(spec, MathSpec):
                spec.validate()
                checked_specs.append(spec)
            else:
                raise ValueError("expected MathSpec or its JSON object")
        anchor_spec, target_spec = checked_specs
    except (ValueError, TypeError, AttributeError) as exc:
        return MappingResult("FAIL", "rejected_negative_transfer", "INVALID_SPEC",
                             {"detail": str(exc)})
    if "other_unsupported" in (anchor_spec.family, target_spec.family):
        return MappingResult("UNKNOWN", "unknown_unsupported", "UNSUPPORTED_FAMILY")
    conservation_required = any(requires_conservation(s) for s in (anchor_spec, target_spec))
    try:
        p = proposed_mapping
        _require(_keys(p, ("anchor_op", "target_subgoal", "role_correspondences",
                           "changed_conditions", "remaining_steps_to_requested",
                           "candidate_hint_goal")), "INVALID_MAPPING")
        _bindings(anchor_spec, target_spec, p["role_correspondences"])
        for side, spec in (("anchor", anchor_spec), ("target", target_spec)):
            if conservation_required and spec.structural_traits.get("total_conserved") is None:
                if (anchor_spec.family == target_spec.family == "linear_system" and
                        all(s.structural_traits.get("total_conserved") is None
                            for s in (anchor_spec, target_spec))):
                    raise MappingFailure("INCOMPLETE_PARTIAL_TRANSFER", field="total_conserved",
                                         detail="the transfer request lacks a declared stock balance")
                return MappingResult("UNKNOWN", "unknown_unsupported", "UNRESOLVED_CONSERVATION",
                                     {"side": side, "field": "total_conserved"})
        aliases = _output_aliases(target_spec)
        steps = _steps(p, target_spec, aliases)
        changes = _adaptations(anchor_spec, target_spec, p["changed_conditions"], steps)
        op = p["anchor_op"]
        _require(isinstance(op, str) and op in _METHODS, "UNSUPPORTED_OPERATION")
        anchor_result, target_result = (solve_and_verify(s) for s in (anchor_spec, target_spec))
        for result in (anchor_result, target_result):
            if result.status == "UNKNOWN":
                return MappingResult("UNKNOWN", "unknown_unsupported", result.reason)
            _require(result.status == "VERIFIED", "UNSOLVED_MODEL", solver_status=result.status)
        _check_anchor_op(anchor_spec, op)
        _require(op == steps[0]["op"], "UNRELATED_TARGET_OPERATION",
                 anchor_op=op, target_op=steps[0]["op"])
        path = {}
        checked_steps = []
        previous = None
        for step in steps:
            role = step["output"]
            _require(role not in path, "CYCLIC_TARGET_PATH", role=role)
            value = _target_step(target_spec, target_result, step, previous)
            if "value" in step:
                _require(_matches(step["value"], value), "FALSE_TARGET_OPERATION",
                         role=role, claimed=step["value"], verified=value,
                         evidence=target_result.witness)
            path[role] = value
            checked_steps.append({**deepcopy(step), "value": value})
            previous = role
        requested = target_spec.requested_quantity.name
        slots = target_spec.executable_model.get("outputs", [])
        projected = (bool(slots) and steps[0]["op"] == "linear_solve"
                     and all(step["op"] == "linear_solve" for step in steps)
                     and set(slots) == path.keys())
        if projected:
            path[requested] = tuple(path[slot] for slot in slots)
            previous = requested
        hint_role = _bound_role(target_spec, aliases, p["candidate_hint_goal"])
        _require(hint_role in path and previous == requested,
                 "INCOMPLETE_PARTIAL_TRANSFER", hint_goal=hint_role, reached=previous,
                 requested=requested)
        _require(path[requested] == target_result.answer, "FALSE_TARGET_OPERATION")
        kind = ("partial_verified_with_changed_conditions" if changes or (len(steps) > 1 and not projected)
                else "direct_verified")
        return MappingResult("PASS", kind, "VERIFIED",
                             {"path": path, "steps": tuple(checked_steps),
                              "changed_conditions": deepcopy(p["changed_conditions"]),
                              **({"ordered_outputs": tuple(slots)} if projected else {}),
                              "target_witness": target_result.witness,
                              "target_bounds": target_result.bounds})
    except MappingFailure as err:
        if err.reason == "UNSUPPORTED_OPERATION":
            return MappingResult("UNKNOWN", "unknown_unsupported", err.reason, err.witness)
        return MappingResult("FAIL", "rejected_negative_transfer", err.reason, err.witness)
