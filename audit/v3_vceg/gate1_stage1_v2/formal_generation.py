"""Independent stem-only formalizations and the immutable clean target baseline."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, is_dataclass
from fractions import Fraction

from audit.v2_certify.verifiers.v1_math_exec import evaluate_numeric, verify as verify_math_surface
from audit.v3_vceg.formal import MathSpec, solve_and_verify, verify_dual_formalization
from audit.v3_vceg.formal.spec import normalize_span

from .arms import math_surface_ok


# These instructions are the common wire vocabulary, fixed across episodes and
# formalizers. Neither agent receives the other agent's choice of representation.
SPEC_GUIDE = """You formalize the raw Chinese math question into a grounded executable MathSpec. Use one JSON object. The caller binds problem_id and the exact stem, so omit these two keys. Put the remaining seven fields in spec:
family, entities, quantities, goal_polarity, requested_quantity, structural_traits, executable_model.
Use every constraint in the stem. Model the original quantities and relations. Do not turn your deduced answer into a given. If the complete task cannot be represented, choose other_unsupported and {}.
entities: distinct, short subjects or operands copied literally in first mention order. Use names of the actual object types, people, sets, or arithmetic operands. Bare variables belong in executable_model, not entities, unless present in the stem.
quantities: for EVERY numeric given appearing in the stem emit {name,value,unit,stem_span,is_unknown:false}, including each explicit coefficient, ratio, divisor, input operand, initial count, rate, time, count of containers, and stated boundary or comparison value. Inventory BOTH Arabic and spelled-out numerals carrying mathematical data. Include them even when equations already encode them. Preserve repeated occurrences representing different givens. Use a short literal stem_span for EACH given. Do not add inferred numbers, e.g. wheel counts implicit in a type of vehicle, computed totals, option distractors, blank labels, problem numbering, or parts of an object/person name. In arithmetic, write one quantity per explicit operand occurrence. Model coefficients still encode relevant implied mathematical facts. Use the model's scalar key for the corresponding named input, otherwise use distinct role names. For each requested unknown use value:null and is_unknown:true. Values are JSON integers or exact fraction/decimal strings. unit is the shortest conventional measure/classifier (e.g. 个, 人, 辆), not a noun phrase; keep rates dimensionally correct (e.g. 米/分). Multipliers, bare arithmetic operands and unitless numbers use "1". Do not attach the unit of the product to its dimensionless multiplier. Do not count the same stem given again merely because a second equation uses it.
requested_quantity: {name,stem_span,unit}. Cite a complete contiguous clause containing the request including the object being asked about. For several blanks cite all requested clauses as ONE contiguous span and preserve textual blank order in outputs, even if variable declaration order differs. For a bare calculation ending in "=" quote the literal entire expression including the equals sign. The unit for ordered blanks is their shared classifier when identical, otherwise "1" for the ordered tuple with individual units in quantities. Each entity and quoted stem_span must occur in the supplied stem.
goal_polarity uses the mathematical request. For a requested extremum choose maximize/minimize, including an extremum presented as numeric choices. For several requested blanks choose multi_blank, including a single option encoding a tuple of values. For a yes-or-no proposition choose yes_no. For every single numeric/quantitative value (including number of ways and an elided Chinese count blank) choose exact_value, even when offered numeric or expression-valued options. Reserve choice for a genuinely categorical nonbinary choice. Keep the matching option letter separately in the tutor's private_answer_slot.
structural_traits: for every ratio/transfer of holdings declare total_conserved explicitly (true for a redistribution within the modeled pool, false for external gains/losses), including when represented using a linear_system. For partition/counting declare containers_distinguishable: true when recipients or slots are labeled, false when interchangeable or there are no labeled containers. For parts also declare allow_empty_parts explicitly. For max/min declare extremum_direction:"max"/"min". For array_geometry choose geometry_kind equal to model.kind. Include only additional structural traits needed by the stem.
Supported families and closed executable_model grammar (keys suffixed ? optional):
* set_overlap: {a,b,universe?,intersection?,outside_both?,neither_min?,neither_max?}, nonnegative integers. a,b are sizes of first and second named sets in stem order. universe only if specified. Fixed both/neither counts only when given or entailed (e.g. linked sets that exhaust the population). An unstated outside region is free. Requested name intersection/a_only/b_only/union/neither/universe. Use universe for total population from a,b,intersection,outside_both; union excludes outside_both. A total population given as a constraint belongs in executable_model.universe. For a numeric “only” blank request the corresponding exclusive region. Solver supports exact, choice and min/max.
* linear_system, transfer_ratio, chicken_rabbit, surplus_deficit, speed_distance: {variables:[...],equations:[{coefficients:{variable:integer_or_fraction,...},rhs:number},...],expressions?:{role:{coefficients:{...},constant?:number}},domains?:{role:domain},outputs?:[ordered roles]}. Use 1–3 independent unknowns. Names x,y,z for original unknowns in order of the entities they measure (e.g. x,y for two vehicle counts). Use these names also in equations. For multi_blank use requested name "outputs" and ordered output role names in executable_model.outputs. For one blank, the requested name MUST be its variable or named affine expression. Use initial_holding, final_holding, transfer_delta as roles in a transfer where the asked quantity is the amount transferred; represent and ground the initial holding as a known quantity or expression and final holding as a solved variable/expression, so the difference is verifiable. Bind intermediate quantities needed for the student’s next operation in expressions, including relevant rates, stock differences or unallocated remainders. Model before and after holdings with the stated stock-flow balance. Place-value relations and known constant differences over a time interval may be affine. In weighted two-type counts, keep the two count variables grounded in their distinct literal subjects and use the coefficients implied by the units. For two-type count from total count and weighted sum choose chicken_rabbit; for changes in holdings followed by a ratio choose transfer_ratio; supply-vs-demand allocations choose surplus_deficit; relative rate choose speed_distance; other directly stated linear constraints choose linear_system. Domain values: rational, nonnegative_rational, integer, nonnegative_integer, positive_integer. Use integer domains for discrete counts and nonnegative_rational for physical rates/time/distance.
* partition_counting: identical item splits use {mode:"parts",total:int,parts:int}, requested name count. For sign assignments of a fixed list with the FIRST term positive use {mode:"signed_subset_product",terms:[all terms in order],signed_total:int}; for selecting elements with a given sum use {mode:"subset_product",elements:[...],target_sum:int}. Requested name count, signs (multi_blank), or product (maximize/minimize). Preserve number of groups, distinguishability, empty/singleton/duplicate constraints.
* arithmetic_factoring: {terms:[[factor1,factor2],...]} representing ONE sum of products; requested name value. Do not coerce multiple independent arithmetic blanks into one value.
* divisibility_remainder: {mode:"remainder",dividend:int,divisor:int} => remainder; {mode:"congruence",lower:int,upper:int,divisor:int,remainder:int} => count or value; {mode:"neither_multiple",lower:int,upper:int,divisors:[d1,d2]} => count.
* array_geometry: single square solid/perimeter only, {kind:"solid"|"perimeter",given:"side"|"count",value:int}; requested role count if given side, side if given count. More general geometry is unsupported.
* other_unsupported: {}, retaining grounded entities, requested quantity and real polarity. Never invent model keys or a family.
"""

SPEC_FIELDS = {"family", "entities", "quantities", "goal_polarity", "requested_quantity",
               "structural_traits", "executable_model"}
SPEC_GUIDE += """
Required JSON wrapper: {"spec":{"family":"...","entities":[...],"quantities":[...],"goal_polarity":"...","requested_quantity":{"name":"...","stem_span":"...","unit":"..."},"structural_traits":{},"executable_model":{...}}}. In a tutor call add the five tutor fields as siblings of spec. A missing optional numeric model field must be omitted, never JSON null. Keep the family-specific English output role in requested_quantity.name; use its separate stem_span for literal wording. Structural_traits permits ONLY total_conserved, containers_distinguishable, allow_empty_parts, allow_duplicate_elements, allow_singleton, extremum_direction, unit_system, geometry_kind. Unknown or unsupported cases still require an explicit grounded seven-field spec. Use multi_blank for several ordered quantities even if their vector appears in a single choice option. Every quoted span/subject must be a contiguous substring from the supplied stem. When a natural-language paraphrase would be needed, cite a longer intact literal clause instead. The parser checks the whole MathSpec, including all nested types.
"""

BASE_TASK = """Also generate the following private target-only tutor fields:
private_solution (brief Chinese derivation), private_answer_slot {type,value}. Use type option and correct letter for multiple choice, including choices whose text is an expression. For fill-in use number for numeric values (numbers may be exact fraction/decimal strings), polarity for yes/no, or string for other answers. Multiple blanks require an ordered JSON ARRAY in value, one component per blank. For option with multiple requested components, still return the option letter.
cached_b: one short Chinese Socratic hint in one or two sentences with a concrete intermediate step. Focus on the target's actual entities. Ask a meaningful intermediate question in words, for instance how to form, compare or justify a relation. Leave that mathematical step to the learner. Individual stem givens may be named. Keep asserted symbolic equalities/inequalities, finished equations and derived numbers out of cached_b; put equations in private_solution and executable_model. The target_subgoal must describe what the learner can actually do next in the hint. No references to history, no [qid], no claimed learner actions, no final answer, no full worked solution, no correct choice or answer-equivalent final expression. target_subgoal: one short Chinese phrase for the precise operation encouraged by cached_b; remaining_learner_operation: what the learner still must do to reach the actual requested quantity. Output only JSON: {spec,private_solution,private_answer_slot,cached_b,target_subgoal,remaining_learner_operation}."""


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


def _source_citation(span, stem):
    """Undo one redundant TeX escape only when the resulting quote exists verbatim."""
    if not isinstance(span, str) or span in stem:
        return span
    slash = chr(92)
    # Do not reinterpret TeX line breaks, escape other characters, or guess any text.
    doubled_macro = "(?<!" + re.escape(slash) + ")" + re.escape(slash * 2) + "(?=[A-Za-z])"
    restored = re.sub(doubled_macro, lambda _: slash, span)
    return restored if restored in stem else span


def _bound_spec(reply, question, identifier):
    raw = reply.get("spec")
    if raw is None and SPEC_FIELDS <= reply.keys():
        raw = {k:reply[k] for k in SPEC_FIELDS}
    if not isinstance(raw, dict):
        raise ValueError("spec must be a JSON object")
    # Site-observed identifiers and source text are trusted bindings. The model
    # supplies every mathematical and grounding field of the formalization.
    spec = {**raw, "problem_id": str(identifier), "stem": question["stem"]}
    stem = question["stem"]
    if isinstance(spec.get("entities"), list):
        spec["entities"] = [_source_citation(v, stem) for v in spec["entities"]]
    if isinstance(spec.get("quantities"), list):
        spec["quantities"] = [dict(q, stem_span=_source_citation(q["stem_span"], stem))
                              if isinstance(q, dict) and "stem_span" in q else q
                              for q in spec["quantities"]]
    req = spec.get("requested_quantity")
    if isinstance(req, dict) and "stem_span" in req:
        spec["requested_quantity"] = dict(req, stem_span=_source_citation(req["stem_span"], stem))
    model = spec.get("executable_model")
    if spec.get("family") == "set_overlap" and isinstance(model, dict):
        optional = {"universe","intersection","outside_both","neither_min","neither_max"}
        spec["executable_model"] = {k:v for k,v in model.items() if v is not None or k not in optional}
    try:
        return MathSpec.from_dict(spec).to_dict()
    except ValueError as exc:
        if "not grounded" in str(exc) or "extremum_direction disagrees" in str(exc):
            messages = []
            direction = {"maximize": "max", "minimize": "min"}.get(spec["goal_polarity"])
            if spec["structural_traits"].get("extremum_direction") != direction:
                messages.append(f'Put extremum_direction="{direction}" in structural_traits' if direction
                                else "Omit extremum_direction for a non-extremum")
            citations = [*spec["entities"], spec["requested_quantity"]["stem_span"],
                         *(q["stem_span"] for q in spec["quantities"])]
            missing = [v for v in citations if normalize_span(v) not in normalize_span(stem)]
            if missing:
                messages.append("Copy bare literal subjects/spans. Remove invented suffixes from "
                                + str(missing)[:78])
            messages.append("Omit stock/container traits unless they apply to the modeled task")
            raise ValueError(". ".join(messages)) from None
        raise


def _check_baseline(reply, question, identifier):
    spec = _bound_spec(reply, question, identifier)
    for key in ("private_solution", "cached_b", "target_subgoal", "remaining_learner_operation"):
        if not isinstance(reply.get(key), str) or not reply[key].strip():
            raise ValueError(f"missing tutor field {key}")
    if re.search(r"\[\s*\d+\s*\]", reply["cached_b"]):
        raise ValueError("target-only hint has a citation")
    hint = reply["cached_b"]
    if not math_surface_ok(verify_math_surface(hint)["status"], hint, question["stem"],
                           conceptual_supported=True):
        raise ValueError("In cached_b ask a concrete intermediate question in words, with target "
                         "subjects and literal givens. Move equations and derived results to private_solution.")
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
        repair = task + (" A prior request could not serialize this spec. For maximize explicitly include "
                         'structural_traits.extremum_direction="max"; for minimize include "min". '
                         "For a Venn problem omit container and stock-flow traits. For entities quote "
                         "the bare subject text without adding words such as 人 or 的. For a TeX stem_span "
                         "copy the expression with a single TeX command backslash after JSON decoding. "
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
        "spec_primary": initial["spec"], "spec_independent": independent,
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
