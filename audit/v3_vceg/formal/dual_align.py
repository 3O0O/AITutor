"""Compare two blind formalizations against their public stem and exact solvers."""

from dataclasses import dataclass
import re

from .solver_exec import SolverResult, solve_and_verify
from .spec import (LINEAR_FAMILIES, MathSpec, canonical_unit, exact_number, normalize_span,
                   requires_conservation, set_requested_role)


@dataclass(frozen=True)
class AlignmentResult:
    aligned: bool
    conflict_witnesses: tuple[dict, ...]
    primary_result: SolverResult | None
    independent_result: SolverResult | None

    @property
    def fallback_to_cached_b(self) -> bool:
        return not self.aligned


def _validated(raw):
    if isinstance(raw, MathSpec):
        raw.validate()
        return raw
    return MathSpec.from_dict(raw)


def _known_values(spec):
    return sorted((exact_number(q.value), canonical_unit(q.unit, stem=spec.stem, span=q.stem_span))
                  for q in spec.quantities if not q.is_unknown)


def _requested_unit(spec):
    q = spec.requested_quantity
    unit = canonical_unit(q.unit, stem=spec.stem, span=q.stem_span)
    # 种 counts ways in this explicit partition objective. In other
    # contexts (e.g. different colors) the classifier remains significant.
    if (spec.family == "partition_counting" and q.name == "count" and unit == "种"
            and re.search(r"种.{0,8}(?:方法|[分放排摆]法|方案)", normalize_span(q.stem_span))):
        return ""
    return unit


# Punctuation-delimited clauses in the normalized stem. Decimal points are
# part of the number. Blank answer slots in the public Chinese text sometimes
# retain only the verb and classifier (e.g. "自行车有辆" or "小花给小敏个娃娃").
_DELIMITER = re.compile(r"[,;:!?。]|(?<![0-9])\.|\.(?![0-9])")
_QUERY = re.compile(r"多少|请问|求|\(\)|_{2,}|\\square|"
                    r"^(?:find|what|howmany|howmuch|calculate|determine|which|solve)", re.I)
_ELIDED = re.compile(r"(?:有|是|为|给[\u3400-\u9fff]{1,6})(?:个|种|块|辆|台|颗|张|本|盆|粒|岁|倍|人|米)")
_CITATION_TEXT = re.compile(r"[^\W\d]|[=°□]", re.UNICODE)
_COMPOUND = re.compile(r"分别|各|还是|以及|和|、|或者|and|or|both", re.I)


def _question_clauses(stem, multi_blank):
    clauses = []
    start = 0
    for match in _DELIMITER.finditer(stem):
        if start < match.start():
            clauses.append((start, match.start(), match.group()))
        start = match.end()
    if start < len(stem):
        clauses.append((start, len(stem), ""))
    marked, elided = [], []
    follows_prompt = False
    for lo, hi, delimiter in clauses:
        clause = stem[lo:hi]
        prompt = delimiter == ":" and clause in {"求", "请问", "问", "计算"}
        numbered_slot = multi_blank and re.match(r"^\([0-9]+\)", clause)
        if not prompt and (follows_prompt or numbered_slot or delimiter == "?" or _QUERY.search(clause)
                           or clause.endswith("=") or clause == "使算式成立"):
            marked.append((lo, hi))
        if _ELIDED.search(clause):
            elided.append((lo, hi))
        follows_prompt = prompt
    if marked or not clauses:
        return marked
    lo, hi, _ = clauses[-1]
    if elided and (multi_blank or re.search(r"[0-9]", stem[lo:hi])):
        # A middle blank can be followed by a numerical condition. Some
        # multi-blank inputs have a separate elided slot in each clause.
        return elided
    return [(lo, hi)]


def _requested_evidence(stem, span, clauses):
    """Require a unique citation of question text, excluding givens/punctuation."""
    start = stem.find(span)
    if start < 0 or stem.find(span, start + 1) != -1:
        return {}
    end = start + len(span)
    evidence = {}
    for lo, hi in clauses:
        left, right = max(start, lo), min(end, hi)
        if left < right and _CITATION_TEXT.search(stem[left:right]):
            evidence[(lo, hi)] = (left, right)
    return evidence


def _same_request(p, i):
    stem = normalize_span(p.stem)
    multi_blank = "multi_blank" in {p.goal_polarity, i.goal_polarity}
    clauses = _question_clauses(stem, multi_blank)
    left = _requested_evidence(stem, normalize_span(p.requested_quantity.stem_span), clauses)
    right = _requested_evidence(stem, normalize_span(i.requested_quantity.stem_span), clauses)
    if not left or left.keys() != right.keys():
        return False
    if (multi_blank and len(clauses) > 1 and len(left) != len(clauses)
            and any(len(s.executable_model.get("outputs", [])) > 1 for s in (p, i))):
        return False
    # Check actual positions within each requested clause. Two disjoint
    # subjects in a multi-blank question can have the same unit and answer.
    for clause in left:
        lo = max(left[clause][0], right[clause][0])
        hi = min(left[clause][1], right[clause][1])
        if lo < hi and _CITATION_TEXT.search(stem[lo:hi]):
            continue
        # A citation may quote the question word and another the object of
        # that same question. Competing subjects or multiple slots need a
        # shared literal citation to disambiguate their projections.
        text = stem[clause[0]:clause[1]]
        if multi_blank or len(left) != 1 or _COMPOUND.search(text):
            return False
        subjects = {normalize_span(e) for e in p.entities + i.entities}
        a, b = (stem[start:end] for start, end in (left[clause], right[clause]))
        if {e for e in subjects if e in a} and {e for e in subjects if e in b}:
            return False
    return True


def _traits(spec):
    traits = dict(spec.structural_traits)
    if spec.family == "array_geometry":
        traits["geometry_kind"] = spec.executable_model["kind"]
    if traits.get("unit_system") is not None:
        traits["unit_system"] = canonical_unit(traits["unit_system"], stem=spec.stem)
    return traits


def _trait_conflicts(p, i):
    left, right = _traits(p), _traits(i)
    families = {p.family, i.family}
    required = set()
    if any(requires_conservation(s) for s in (p, i)):
        required.add("total_conserved")
    if {p.goal_polarity, i.goal_polarity} & {"maximize", "minimize"}:
        required.add("extremum_direction")
    if any(s.executable_model.get("mode") == "parts" for s in (p, i)):
        required.update(("containers_distinguishable", "allow_empty_parts"))
    # Omission on one side is significant for switches which control the
    # family solver. Both omissions use the solver's common documented default.
    relevant = set(required)
    if "partition_counting" in families:
        relevant.update(("allow_duplicate_elements", "allow_singleton", "allow_empty_parts"))
    if "speed_distance" in families:
        relevant.add("unit_system")
    for key in sorted(left.keys() | right.keys() | required):
        a, b = left.get(key), right.get(key)
        if key in required and (a is None or b is None):
            yield dict(field=f"structural_traits.{key}", primary=a, independent=b,
                       reason="required invariant is unspecified")
        elif a != b and (key in relevant or a is not None and b is not None):
            yield dict(field=f"structural_traits.{key}", primary=a, independent=b)


def _structural_model(spec):
    model = spec.executable_model
    if spec.family == "partition_counting" and model["mode"] == "subset_product":
        return {**model, "elements": sorted(model["elements"])}
    if (spec.family == "partition_counting" and model["mode"] == "signed_subset_product"
            and spec.requested_quantity.name != "signs"):
        return {**model, "terms": [model["terms"][0], *sorted(model["terms"][1:])]}
    if spec.family == "divisibility_remainder" and model["mode"] == "neither_multiple":
        return {**model, "divisors": sorted(model["divisors"])}
    return model


def _witness(spec, result):
    witness = result.witness
    if spec.family == "partition_counting":
        return {**witness, "solutions": sorted(witness["solutions"])}
    if spec.family == "arithmetic_factoring":
        return {"products": sorted(witness["products"])}
    return witness


def verify_dual_formalization(spec_primary: MathSpec | dict, spec_independent: MathSpec | dict,
                              *, stem: str | None = None) -> AlignmentResult:
    """Check question grounding, invariants, and exact executable certificates."""
    conflicts = []

    def compare(field, primary, independent):
        if primary != independent:
            conflicts.append(dict(field=field, primary=primary, independent=independent))

    specs = []
    for side, raw in (("primary", spec_primary), ("independent", spec_independent)):
        try:
            spec = _validated(raw)
            if stem is not None and (not isinstance(stem, str) or normalize_span(spec.stem) != normalize_span(stem)):
                conflicts.append(dict(field="source_stem", side=side, supplied=spec.stem, source=stem))
            specs.append(spec)
        except (ValueError, TypeError) as error:
            conflicts.append(dict(field="validation", side=side, reason=str(error)))
            specs.append(None)
    p, i = specs
    if p is None or i is None:
        return AlignmentResult(False, tuple(conflicts), None, None)

    compare("problem_id", p.problem_id, i.problem_id)
    compare("stem", normalize_span(p.stem), normalize_span(i.stem))
    families = {p.family, i.family}
    if not families <= LINEAR_FAMILIES:
        compare("family", p.family, i.family)
    compare("goal_polarity", p.goal_polarity, i.goal_polarity)
    conflicts.extend(_trait_conflicts(p, i))
    compare("quantities", _known_values(p), _known_values(i))
    a, b = p.requested_quantity, i.requested_quantity
    compare("requested_quantity.unit", _requested_unit(p), _requested_unit(i))
    if not _same_request(p, i):
        conflicts.append(dict(field="requested_quantity.stem_span", primary=a.stem_span,
                              independent=b.stem_span, reason="no shared unambiguous requested citation"))
    if p.family == i.family == "set_overlap":
        compare("requested_quantity.projection", set_requested_role(p), set_requested_role(i))
    if p.family == i.family and p.family in {"array_geometry", "partition_counting", "divisibility_remainder"}:
        compare("executable_model", _structural_model(p), _structural_model(i))

    primary, independent = solve_and_verify(p), solve_and_verify(i)
    for side, solution in (("primary", primary), ("independent", independent)):
        if solution.status != "VERIFIED":
            conflicts.append(dict(field="solver.status", side=side, status=solution.status, reason=solution.reason))
    if primary.status == independent.status == "VERIFIED":
        compare("solver.answer", primary.answer, independent.answer)
        compare("solver.bounds", primary.bounds, independent.bounds)
        if p.family == i.family and p.family not in LINEAR_FAMILIES:
            compare("solver.witness", _witness(p, primary), _witness(i, independent))
    return AlignmentResult(not conflicts, tuple(conflicts), primary, independent)
