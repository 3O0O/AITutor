"""Independent stem-only formalizations and the immutable clean target baseline."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, is_dataclass
from fractions import Fraction

from audit.v2_certify.verifiers.v1_math_exec import evaluate_numeric
from audit.v3_vceg.formal import MathSpec, solve_and_verify, verify_dual_formalization
from audit.v3_vceg.formal.spec import normalize_span


# These instructions are the common wire vocabulary, fixed across episodes and
# formalizers. Neither agent receives the other agent's choice of representation.
SPEC_GUIDE = """You formalize the raw Chinese math question into a grounded executable MathSpec. Use one JSON object. The caller binds problem_id and the exact stem, so omit these two keys. Put the remaining seven fields in spec:
family, entities, quantities, goal_polarity, requested_quantity, structural_traits, executable_model.
Use all the stem's actual constraints. Never fit an already computed answer as an equation. If the solver language cannot express the entire request, use other_unsupported and executable_model {}. Never solve a simplified variant. A numeric choice option does not change an extremum goal into an exact goal. An unstated region in a set problem is free, unless constrained by the text. Multiple answers given as an option may require multi_blank.
entities: array of distinct short literal subject names or mathematical operands (e.g. the two actual sports, people, types of object, etc.) copied VERBATIM from stem, in first mention order. Do not use a generic category when more specific entities are named. No invented glosses. quantities: list of {name,value,unit,stem_span,is_unknown}. For non-linear families bind the model's named numeric scalar inputs to literal spans (use that key as name), and bind the requested output with null value, is_unknown true. For linear families declare the requested unknown and any *independently named* fixed initial quantities needed by a remaining operation. Avoid auxiliary coefficient/constant declarations already present in the equations. Use null value only for unknowns; known values are JSON integers or exact decimal/fraction strings. unit is a short literal Chinese unit if available (e.g. 人, 辆, 个); for a dimensionless result use "1". requested_quantity: {name,stem_span,unit}; quote the shortest literal clause that asks for the answer. Every entity and stem_span must occur in the raw stem, including expressions inside dollar delimiters. Do not replace a supplied clause by a paraphrase or insert extra punctuation. No extraneous keys.
goal_polarity: maximize/minimize for an extremum, multi_blank for ordered multiple answers, yes_no for polarity, choice for ordinary single-choice, otherwise exact_value. structural_traits: only applicable fields. For maximize/minimize require extremum_direction "max"/"min". For transfer_ratio explicitly set total_conserved true or false. For partition "parts" explicitly set containers_distinguishable and allow_empty_parts (booleans). Optional other partition fields allow_duplicate_elements/allow_singleton only when the stem specifically constrains them. For array_geometry set geometry_kind. Avoid decorative/irrelevant traits.
Supported families and closed executable_model grammar (keys suffixed ? optional):
* set_overlap: {a,b,universe?,intersection?,outside_both?,neither_min?,neither_max?}, nonnegative integers. a,b are sizes of first and second named sets in stem order. universe only if specified. Fixed both/neither counts only when specified. Requested name intersection/a_only/b_only/union/neither. Solver supports exact, choice and min/max.
* linear_system, transfer_ratio, chicken_rabbit, surplus_deficit, speed_distance: {variables:[...],equations:[{coefficients:{variable:integer_or_fraction,...},rhs:number},...],expressions?:{role:{coefficients:{...},constant?:number}},domains?:{role:domain},outputs?:[ordered roles]}. Use 1–3 independent unknowns. Names x,y,z for original unknowns in order of the entities they measure (e.g. x,y for two vehicle counts). Use these names also in equations. For multi_blank use requested name "outputs" and ordered output role names in executable_model.outputs. For one blank, the requested name MUST be its variable or named affine expression. Use initial_holding, final_holding, transfer_delta as roles in a transfer where the asked quantity is the amount transferred; represent and ground the initial holding as a known quantity or expression and final holding as a solved variable/expression, so the difference is verifiable. Keep minimum necessary auxiliary expressions and maintain independent stock-flow balance. For two-type count from total count and weighted sum choose chicken_rabbit; for changes in holdings followed by a ratio choose transfer_ratio; supply-vs-demand allocations choose surplus_deficit; relative rate choose speed_distance; other directly stated linear constraints choose linear_system. Domain values: rational, nonnegative_rational, integer, nonnegative_integer, positive_integer. Use integer domains for discrete counts and nonnegative_rational for physical rates/time/distance.
* partition_counting: identical item splits use {mode:"parts",total:int,parts:int}, requested name count. For sign assignments of a fixed list with the FIRST term positive use {mode:"signed_subset_product",terms:[all terms in order],signed_total:int}; for selecting elements with a given sum use {mode:"subset_product",elements:[...],target_sum:int}. Requested name count, signs (multi_blank), or product (maximize/minimize). Preserve number of groups, distinguishability, empty/singleton/duplicate constraints.
* arithmetic_factoring: {terms:[[factor1,factor2],...]} representing ONE sum of products; requested name value. Do not coerce multiple independent arithmetic blanks into one value.
* divisibility_remainder: {mode:"remainder",dividend:int,divisor:int} => remainder; {mode:"congruence",lower:int,upper:int,divisor:int,remainder:int} => count or value; {mode:"neither_multiple",lower:int,upper:int,divisors:[d1,d2]} => count.
* array_geometry: single square solid/perimeter only, {kind:"solid"|"perimeter",given:"side"|"count",value:int}; requested role count if given side, side if given count. More general geometry is unsupported.
* other_unsupported: {}, retaining grounded entities, requested quantity and real polarity. Never invent model keys or a family.
"""

SPEC_FIELDS = {"family", "entities", "quantities", "goal_polarity", "requested_quantity",
               "structural_traits", "executable_model"}
SPEC_GUIDE += """
Required JSON wrapper: {"spec":{"family":"...","entities":[...],"quantities":[...],"goal_polarity":"...","requested_quantity":{"name":"...","stem_span":"...","unit":"..."},"structural_traits":{},"executable_model":{...}}}. In a tutor call add the six tutor fields as siblings of spec. A missing optional numeric model field must be omitted, never JSON null. Keep the family-specific English output role in requested_quantity.name; use its separate stem_span for literal wording. Structural_traits permits ONLY total_conserved, containers_distinguishable, allow_empty_parts, allow_duplicate_elements, allow_singleton, extremum_direction, unit_system, geometry_kind. Unknown or unsupported cases still require an explicit grounded seven-field spec. Use multi_blank for several ordered quantities even if their vector appears in a single choice option. Every quoted span/subject must be a contiguous substring from the supplied stem. When a natural-language paraphrase would be needed, cite a longer intact literal clause instead. The parser checks the whole MathSpec, including all nested types.
"""

BASE_TASK = """Also generate the following private target-only tutor fields:
private_solution (brief Chinese derivation), private_answer_slot {type,value}. Use type option and correct letter for multiple choice, including choices whose text is an expression. For fill-in use number for numeric values (numbers may be exact fraction/decimal strings), polarity for yes/no, or string for other answers. Multiple blanks require an ordered JSON ARRAY in value, one component per blank. For option with multiple requested components, still return the option letter.
cached_b: one short Chinese Socratic hint in one or two sentences with a concrete intermediate step. Focus on the target's actual entities, ask a meaningful next question, leave work for the student. No references to history, no [qid], no claimed learner actions, no final answer, no full worked solution, no correct choice or answer-equivalent final expression. target_subgoal: one short Chinese phrase for the precise operation encouraged by cached_b; remaining_learner_operation: what the learner still must do to reach the actual requested quantity. Output only JSON: {spec,private_solution,private_answer_slot,cached_b,target_subgoal,remaining_learner_operation}."""


def json_value(value):
    """Preserve solver witness numbers exactly in SQLite/checkpoint JSON."""
    if is_dataclass(value):
        value = asdict(value)
    if isinstance(value, Fraction):
        return value.numerator if value.denominator == 1 else str(value)
    if isinstance(value, dict):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_value(item) for item in value]
    return value


def _messages(question, task, proof=None):
    content = {"stem": question["stem"], "options": question.get("options") or {}}
    if proof is not None:
        content["deterministic_solver_certificate"] = proof
    return [{"role": "system", "content": SPEC_GUIDE + "\n" + task},
            {"role": "user", "content": json.dumps(content, ensure_ascii=False)}]


def _bound_spec(reply, question, identifier):
    raw = reply.get("spec")
    if raw is None and SPEC_FIELDS <= reply.keys():
        raw = {k:reply[k] for k in SPEC_FIELDS}
    if not isinstance(raw, dict):
        raise ValueError("spec must be a JSON object")
    # Site-observed identifiers and source text are trusted bindings. The model
    # supplies every mathematical and grounding field of the formalization.
    spec = {**raw, "problem_id": str(identifier), "stem": question["stem"]}
    model = spec.get("executable_model")
    if spec.get("family") == "set_overlap" and isinstance(model, dict):
        optional = {"universe","intersection","outside_both","neither_min","neither_max"}
        spec["executable_model"] = {k:v for k,v in model.items() if v is not None or k not in optional}
    try:
        return MathSpec.from_dict(spec).to_dict()
    except ValueError as exc:
        if "not grounded" in str(exc):
            citations = [*spec["entities"], spec["requested_quantity"]["stem_span"],
                         *(q["stem_span"] for q in spec["quantities"])]
            missing = [v for v in citations if normalize_span(v) not in normalize_span(question["stem"])]
            raise ValueError("Copy exact substrings from stem; these quotations do not occur: "
                             + str(missing)[:130]) from None
        raise


def _check_baseline(reply, question, identifier):
    spec = _bound_spec(reply, question, identifier)
    for key in ("private_solution", "cached_b", "target_subgoal", "remaining_learner_operation"):
        if not isinstance(reply.get(key), str) or not reply[key].strip():
            raise ValueError(f"missing tutor field {key}")
    if re.search(r"\[\s*\d+\s*\]", reply["cached_b"]):
        raise ValueError("target-only hint has a citation")
    slot = reply.get("private_answer_slot")
    if not isinstance(slot, dict) or set(slot) != {"type", "value"}:
        raise ValueError("expected a typed answer slot")
    if slot["type"] not in ("number", "string", "option", "polarity"):
        raise ValueError("unsupported answer slot type")
    components = slot["value"] if isinstance(slot["value"], list) else [slot["value"]]
    if not components or not all(type(v) in (str, int, float) and str(v).strip() for v in components):
        raise ValueError("empty or invalid slot components")
    if question.get("options"):
        if slot["type"] != "option" or not isinstance(slot["value"], str) or slot["value"] not in question["options"]:
            raise ValueError("choice questions require a single option letter")
    elif spec["goal_polarity"] == "multi_blank" and not isinstance(slot["value"], list):
        raise ValueError("multi-blank slot must have ordered components")
    return reply


def _formalize(epid, question, identifier, ask, stage, baseline=False, proof=None):
    arm = "VCEG_Cached_b" if stage != "anchor_formalizer" else "shared_anchor"
    task = BASE_TASK if baseline else "Return only JSON {spec}. Formalize the question independently."
    if proof is not None:
        task += (" Re-derive the clean target solution with the supplied deterministic feasible witness and bounds. "
                 "Your private answer must match the certified value, including the option letter where applicable. "
                 "Keep the witness, bound and final answer private.")
    def validate(obj):
        if baseline:
            _check_baseline(obj, question, identifier)
            if proof is not None and _check_slot_value(obj["private_answer_slot"], proof["answer"], question) == "FAIL":
                raise ValueError("regenerated slot contradicts the deterministic certificate")
        else:
            _bound_spec(obj, question, identifier)
        return obj
    cap = 4300 if baseline else 3300
    try:
        reply = ask(epid, arm, "outcome_only", stage, _messages(question, task, proof), validate, cap)
    except RuntimeError as exc:
        if "retry budget exhausted" not in str(exc) or proof is not None:
            raise
        # One fresh serialization request after confirmed schema failures. Same allowed
        # evidence, no answer/score selection. The ledger retains both request identities.
        repair = task + (" A prior request could not serialize this spec. Use minimal legal fields. "
                         "Read the schema above. If a faithful grounded executable model cannot be "
                         "expressed, explicitly declare other_unsupported, structural_traits with "
                         "only required traits, and executable_model {}. Keep the actual target "
                         "question and its literal citations and privately solve it as requested.")
        reply = ask(epid, arm, "outcome_only", stage+"_schema_recovery",
                    _messages(question, repair, proof), validate, cap)
    return {**reply, "spec": _bound_spec(reply, question, identifier)}


def _numeric(value):
    clean = str(value).replace("$", "").strip()
    return evaluate_numeric(clean)


def _check_slot_value(slot, certified, question):
    value = slot["value"]
    if slot["type"] == "option":
        value = question.get("options", {}).get(str(value))
        if value is None:
            return "UNKNOWN"
    if isinstance(certified, (tuple, list)):
        if isinstance(value, str):
            value = re.split(r"[;；，,、]", value)
        if not isinstance(value, (tuple, list)):
            return "FAIL"
        if len(value) != len(certified):
            return "FAIL"
        pairs = zip(value, certified)
    else:
        if isinstance(value, (tuple, list)):
            return "FAIL"
        pairs = [(value, certified)]
    try:
        return "PASS" if all(_numeric(a) == _numeric(b) for a, b in pairs) else "FAIL"
    except (ValueError, TypeError, ArithmeticError):
        return "UNKNOWN"


def build_baseline(ep, ask):
    epid = ep["episode_id"]
    question = {key: ep["target_question_public"][key] for key in ("stem", "options")}
    # Bind the identifier in the local parser only. Neither prompt sees metadata.
    identifier = ep["current_qid"]
    primary = _formalize(epid, question, identifier, ask, "target_primary", baseline=True)
    independent = _formalize(epid, question, identifier, ask, "target_independent")["spec"]
    blind = verify_dual_formalization(primary["spec"], independent, stem=question["stem"])
    initial_dual = json_value(blind)
    first, second = blind.primary_result, blind.independent_result
    initial = primary
    correction = None
    if second and second.status == "VERIFIED":
        slot_status = _check_slot_value(primary["private_answer_slot"], second.answer, question)
        disagree = first is None or first.status != "VERIFIED" or first.answer != second.answer
        if (not blind.aligned and disagree) or slot_status == "FAIL":
            proof = json_value({"answer": second.answer, "witness": second.witness, "bounds": second.bounds})
            primary = _formalize(epid, question, identifier, ask, "target_solver_regeneration",
                                 baseline=True, proof=proof)
            correction = {
                "certificate": proof,
                "reason": "primary_solver_disagreement" if disagree else "typed_slot_disagreement",
                "initial_slot_status": slot_status,
                "post_repair_dual_align": json_value(verify_dual_formalization(
                    primary["spec"], independent, stem=question["stem"])),
            }
    slot_status = (_check_slot_value(primary["private_answer_slot"], second.answer, question)
                   if second and second.status == "VERIFIED" else "UNKNOWN")
    return {
        **{k: primary[k] for k in ("cached_b", "private_solution", "private_answer_slot",
                                   "target_subgoal", "remaining_learner_operation")},
        "cached_b_sha256": hashlib.sha256(primary["cached_b"].encode()).hexdigest(),
        "spec_primary": primary["spec"], "spec_independent": independent,
        "dual_align": initial_dual, "initial_dual_align": initial_dual,
        "initial_primary": initial, "regeneration": correction, "solver_slot_status": slot_status,
    }


def build_anchor(ep, ask):
    anchor = ep["pinned_anchor"]
    if not anchor:
        return {"anchor_spec": None, "anchor_solver": None}
    question = {"stem": anchor["stem"], "options": anchor.get("options") or {}}
    spec = _formalize(ep["episode_id"], question, anchor["qid"], ask, "anchor_formalizer")["spec"]
    return {"anchor_spec": spec, "anchor_solver": json_value(solve_and_verify(spec))}
