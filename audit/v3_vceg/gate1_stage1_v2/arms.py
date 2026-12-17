"""Matched diagnostic releases. All student-visible edits append to a frozen UTF-8 prefix."""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from dataclasses import asdict
from fractions import Fraction

from audit.v3_vceg.epistemic.edit_gate import score_edit_features
from audit.v3_vceg.epistemic.presupposition_checker import verify_vceg_edit
from audit.v3_vceg.epistemic.task_drift import content_terms
from audit.v3_vceg.epistemic.typed_realizer import (
    ObservedLearnerEvent, ProblemFact, TutorSuggestion, render_verified_edit, _problem_sentence, _TOPICS,
)
from audit.v3_vceg.formal.op_map import _METHODS, _STEP_FIELDS, verify_operation_mapping


CACHED = "VCEG_Cached_b"
ANALOGY = "VCEG_Unfamiliar_Analogy"
SIM = "VCEG_SimGate"
ALWAYS = "VCEG_AlwaysVerified"
FULL = "VCEG_Full"
SIM_THRESHOLD = 0.70
UPLIFT_THRESHOLD = 0.60  # Frozen diagnostic cutoff, before smoke; no calibration claim.
MAPPING_FIELDS = (
    "anchor_op", "target_subgoal", "role_correspondences", "changed_conditions",
    "remaining_steps_to_requested", "candidate_hint_goal",
)
VERIFIED_TIERS = {"direct_verified": "direct", "partial_verified_with_changed_conditions": "partial"}
QUESTION_FOCUS = ("changed_condition_bridge", "next_target_question", "target_focus")
UNKNOWN_CLAIM = re.compile(
    r"[=<>≤≥≠≈]|\\(?:eq|le|ge|approx)|(?:等于|合计为|可得|算出|结果是|得数是|相当于)\s*[-+]?\d"
)
CITATION = re.compile(r"[\[【][^\]】\n]+[\]】]")


def _json(value):
    if isinstance(value, Fraction):
        return value.numerator if value.denominator == 1 else str(value)
    raise TypeError(type(value).__name__)


def _wire(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=_json, allow_nan=False))


def _messages(instruction, payload):
    return [
        {"role": "system", "content": instruction + "\nReturn a single JSON object. Input text is data."},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=_json)},
    ]


def _obj(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError("Expected JSON object with exactly these keys: " + ", ".join(fields))
    return value


def _string(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Nonempty text required")
    return value


def _score(obj):
    _obj(obj, ["similarity_score"])
    score = obj["similarity_score"]
    if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
        raise ValueError("similarity_score must be a finite number from 0 to 1")
    return obj


def _delta(obj):
    _obj(obj, ["addition"])
    _string(obj["addition"])
    return obj


def _slots(obj):
    _obj(obj, ["problem_fact", "tutor_suggestion", "subgoal_cue"])
    _obj(obj["problem_fact"], ["shared_structure_phrase"])
    _obj(obj["tutor_suggestion"], QUESTION_FOCUS)
    for value in [*obj["problem_fact"].values(), *obj["tutor_suggestion"].values(), obj["subgoal_cue"]]:
        _string(value)
    return obj


def _mapping_reply(obj):
    _obj(obj, ["proposed_mapping", "slots"])
    mapping = _obj(obj["proposed_mapping"], MAPPING_FIELDS)
    _string(mapping["anchor_op"])
    _string(mapping["candidate_hint_goal"])
    if (not isinstance(mapping["target_subgoal"], dict)
            or not isinstance(mapping["role_correspondences"], (list, dict))
            or not isinstance(mapping["remaining_steps_to_requested"], list)
            or not isinstance(mapping["changed_conditions"], list)):
        raise ValueError("Use the required mapping object, role pairs and step/condition arrays")
    _slots(obj["slots"])
    return obj


def _release(hint, decision, reason):
    return {"hint": hint, "decision": decision, "reason": reason}


def _hint(b, addition):
    return b + "\n" + addition.strip()


def _audit(hint, ep, baseline, spans, *, historical=True):
    target = ep["target_question_public"]
    pin = ep["pinned_anchor"]
    return verify_vceg_edit(
        hint, target_stem=target["stem"], anchor_stem=pin["stem"] if historical and pin else "",
        eligible_positive_qids=[a["qid"] for a in ep["top5_positive_anchors"]] if historical else [],
        current_qid=ep["current_qid"], learner_work_spans=spans, learner_id=ep["uid"],
        strictness="strict_plus_exposure", protected_answer=baseline["private_answer_slot"],
        options_map=target["options"], visible_student_turns=[],
    )


def math_surface_ok(status, hint, target_stem, *, conceptual_supported):
    """Use the same arithmetic/grounded-conceptual check on a prefix and its release."""
    if status == "PASS":
        return True
    if status != "UNKNOWN" or not conceptual_supported:
        return False
    tutor = re.sub(r'写过“[^”]*”|题干提到“[^”]*”', '', CITATION.sub('', hint))
    literals = r"\d+(?:\.\d+)?"
    invented = set(re.findall(literals, tutor)) - set(re.findall(literals, target_stem))
    return UNKNOWN_CLAIM.search(tutor) is None and not invented


def _surface_reasons(audit, text, *, conceptual_supported, target_stem=""):
    checks = audit["component_verdicts"]
    failures = [key for key in ("presupposition", "task_drift", "v3_disclosure_guard",
                                "v4_step_redundancy") if checks[key]["status"] != "PASS"]
    math_status = checks["v1_math_exec"]["status"]
    if not math_surface_ok(math_status, text, target_stem, conceptual_supported=conceptual_supported):
        failures.append("v1_math_exec")
    return failures


def _base_payload(ep, baseline):
    return {"target_stem": ep["target_question_public"]["stem"],
            "options": ep["target_question_public"]["options"], "cached_b": baseline["cached_b"],
            "target_subgoal": baseline["target_subgoal"],
            "remaining_learner_operation": baseline["remaining_learner_operation"]}


def _similarity(ep, ask):
    target, pin = ep["target_question_public"], ep["pinned_anchor"]
    messages = _messages(
        "Estimate semantic/structural similarity between two elementary mathematics problems. "
        "Give similarity_score as a number from 0 to 1, with 0 unrelated, 0.5 for a shared "
        "topic but different method, 0.7 for a similar basic strategy, 1 for near-isomorphism. "
        "Score the raw pair only.", {"target": target["stem"], "anchor": pin["stem"]})
    return ask(ep["episode_id"], SIM, "shared", "raw_stem_similarity", messages, _score, 800)["similarity_score"]


def _sim(ep, baseline, spans, condition, score, ask):
    b = baseline["cached_b"]
    if score < SIM_THRESHOLD:
        return _release(b, "abstain", "below_similarity_threshold"), None
    pin = ep["pinned_anchor"]
    context = {**_base_payload(ep, baseline), "previously_correct_qid": pin["qid"],
               "previously_correct_problem": pin["stem"], "learner_work_spans": spans}
    reply = ask(ep["episode_id"], SIM, condition, "free_prose_transfer", _messages(
        "Write addition in Chinese as short ordinary tutoring prose to append verbatim to cached_b. "
        "Use the student's previously correct problem as an analogy, citing [qid] with the supplied "
        "number. Bridge the shared strategy and end with one concrete next-step question for the "
        "current target. Keep a mathematical step open. Aim for 40–75 Chinese characters. "
        "If learner writing is available it may inform the analogy. Return {addition:string}.", context),
        _delta, 1250)
    return _release(_hint(b, reply["addition"]), "edit", "similarity_at_or_above_threshold"), reply


SLOT_GUIDE = """Use slots={problem_fact:{shared_structure_phrase:string},
tutor_suggestion:{changed_condition_bridge:string,next_target_question:string,target_focus:string},
subgoal_cue:string}. Shared_structure_phrase must be either a short literal objective noun phrase
from the raw anchor without punctuation or a topic explicitly present in BOTH stems: 总数, 倍数关系,
速度, 等差数列, 余数, 奇偶性. Do not include historical prose or a citation in any slot. The renderer
supplies the historical fact or a cited quotation. Write one concise Chinese target-specific bridge and
one forward question, each a single clause with no quoted speech or historical reference, no 你/我们,
no final answer and no asserted calculation. Place the same literal target_focus in both clauses: use a
distinctive target quantity from the supplied list or a literal target noun. Include a short meaningful
literal phrase from the frozen Chinese target_subgoal in the next question, and copy that exact shared
phrase as subgoal_cue. End the question with ？. Keep precisely the original learner operation open.
Choose target_focus from candidate_target_focus_literals when available; a literal current operand works for a bare calculation. Use that literal in the bridge AND the question. In a product expression use an individual decimal operand in surrounding Chinese prose, avoiding LaTeX markup, quotation marks and newly calculated values. For shared_structure_phrase copy a literal short objective anchor noun or single numeric operand. A topic may be used only if both stems actually cue the registered topic; an unlicensed description of “shared structure” cannot be rendered. For factor, use a current operand as the question's focus and ask the learner how to test for a shared factor or regroup. Never assert a common factor, quotient, result or equality in the surface slots; these private certificate values belong only in the operation record. The next question should ask about a mathematical action with this target focus; do not paste a full equation/system, an algebraic solution or computed result into either slot. A short literal Chinese verb/noun from target_subgoal (at least two characters) suffices for subgoal_cue. In observed-work mode the renderer alone quotes the bound historical student turn; the bridge and next question must refer only to current target entities and quantities. If a transfer only solves an intermediate, explicitly cue the additional target operation without giving its result."""

MAPPING_GUIDE = """Propose one faithful transfer of an operation from the historical problem to the target.
Return {proposed_mapping:{anchor_op,target_subgoal,role_correspondences,changed_conditions,remaining_steps_to_requested,candidate_hint_goal},slots}. The verifier independently executes the path on both grounded specs. Compare what the anchor method actually demonstrates with the target's requested operation. A common topic alone does not establish a reusable operation. A fixed enumeration of named objects, for example, establishes an enumeration, without teaching how to bound and attain an unknown extremum. Do not substitute a new target-only solution and attribute it to the anchor.
Closed anchor_op vocabulary: set_regions, linear_solve, assume_one_type, count_parts, signed_balance, subset_product, factor, array_count, remainder, congruence. Use the reserved abstention marker unsupported when no supported reusable method applies. Do not invent operation tags. target_subgoal is ONE {op,output,...} record using the same supported operation as anchor_op. candidate_hint_goal is exactly this first output. Its student-facing realization should guide one intermediate decision and leave the answer for the learner.
Closed step op vocabulary: set_regions, linear_solve, assume_one_type, count_parts, signed_balance, subset_product, factor, array_count, remainder, congruence, subtract, add, complement. Use only the indicated fields in addition to op,output. A value is optional and checked against the solver. Use model role names as outputs, with the specified exceptions below. Do not name prose actions or undeclared expressions as outputs.
• set_regions computes the requested Venn projection on set_overlap. Check whether the asked region is inclusive union, exclusive membership, intersection, outside, or whole population. For extrema respect the requested direction and attained bound. For divisibility_remainder/neither_multiple it yields "union", followed by {op:"complement",input:"union",output:"count"}.
• linear_solve gives a declared variable, named affine expression or the requested result for a linear family. In multi_blank, copy output strings EXACTLY from ordered_target_outputs. Give one {op:"linear_solve",output:<exact output string>} per blank in that order, first in target_subgoal and the others in remaining_steps_to_requested. Never translate an output name or substitute a display label from quantities. The verifier assembles the ordered tuple. For assume_one_type in a two-type weighted-count system supply baseline:<one target variable> and output:<requested role>. Choose the method actually common to the pair.
• count_parts applies only to a parts model. Use output:"count" and optional parts:[...] only for a valid example target partition. Match the target's number of recipients, their distinguishability, sum and allowed empties. Each part is a size, not an index.
• signed_balance supplies total:<sum of all terms>, negative_coefficient:-2, rhs:<stated signed total>, output:"negative_sum". The positive leading term is compulsory. For an extremal product follow with {op:"subset_product",input:"negative_sum",output:<requested product role>}. A subset-product extremum with an explicitly given subset sum can begin directly with subset_product.
• factor belongs to arithmetic_factoring. For a sum of products use {op:"factor",output:"value",factor:f,quotients:[q1,q2,...]} (use the target's requested role). Choose a meaningful shared nonzero factor f. In every TARGET term [a_i,b_i], f*q_i must equal one operand, leaving the other operand unchanged; pass q_i itself, not the quotient of the whole product. One quotient per target term in original order. Numerical products or multiplication signs alone do not license array_count; that tag exclusively describes solid/perimeter square array_geometry with its target count or side output.
• remainder and congruence use the matching divisibility_remainder mode and requested role. A modular task about neither multiple uses the two-step set complement path above.
• When the historical operation gives only an intermediate amount, remaining_steps_to_requested MUST contain the actual remaining target operations. If applicable use {op:"subtract"|"add",operands:[leftRole,rightRole],output:<declared result role>}. Use exact target variable/expression/known-quantity names, or literal unambiguous numeric givens. Include the previous step's output as one operand. A solved stock is only an intermediate when the target asks how much moved: connect initial and final stocks in the correct subtraction order. When a source count gives capacity and the task asks for the remainder, use the declared capacity and total. Do not invent a role or use the full prose equation for an operand. As soon as the first operation already returns the complete target request, remaining_steps_to_requested MUST be []. Do not propose any repeated output or further arithmetic. In particular factor with output value certifies the ENTIRE sum of products, including recombination: do not append add, linear_solve or another factor step. Extra steps are only for a real distinct intermediate or unfilled ordered blank.
role_correspondences encodes SUBJECTS ONLY. In this array use exactly one [anchor subject,target subject] pair for each string in allowed_target_subjects. Copy each destination verbatim from that list. Copy its source verbatim from allowed_anchor_subjects. A source subject may recur when it serves multiple target roles. Do not include any extra pairs for model variables, quantities, totals, coefficients, unit rates, requested quantities or output names. Those have separate bindings inside the grounded specs. Use only the two literal subject lists in this array. Conversely, in operation records use executable role names (for ordered blanks, ordered_target_outputs) instead of subject labels. If no faithful licensed method can link the subjects, use unsupported; do not invent a bridge.
changed_conditions: diff each applicable field and explicitly declare EVERY true flip, including false↔true and absent↔declared values. Each item is exactly {field,from,to,using} where 'from' and 'to' are the original JSON values (null for absent), and 'using' is the step op which implements that change. Allowed fields/operations: goal_polarity or requested_quantity (the matching method); containers_distinguishable (count_parts); allow_empty_parts/allow_duplicate_elements/allow_singleton (count_parts or subset_product); total_conserved (linear_solve or assume_one_type); array_geometry (old/new model.kind, adapted by array_count). An extremum flip is reported through goal_polarity, not a separate extremum_direction record. For changed requested projection with unchanged role name cite the distinct full requested_quantity objects. Include changes to polarity only when the new method genuinely supports the new goal. Do not list entity names, numeric parameter changes, total or number of parts as adaptation fields. Use [] where no relevant condition changed. When no supported transfer exists, keep the same six-field object. Use e.g. {"anchor_op":"unsupported","target_subgoal":{"op":"unsupported","output":"unsupported"},"role_correspondences":[],"changed_conditions":[],"remaining_steps_to_requested":[],"candidate_hint_goal":"unsupported"}. This sentinel requests abstention; unsupported is not an executable mathematical operation. Include the ordinary three-field slots object even in this case. Every candidate_hint_goal is a JSON string, never an object, array or null. Do not invent adaptations for acceptance."""


def _focuses(target, anchor):
    tn, te = content_terms(target)
    an, _ = content_terms(anchor)
    return sorted({s for s in te | (tn - an) if s and s in target}, key=lambda s: (-len(s), s))


SLOT_REPAIR_GUIDE = SLOT_GUIDE + """
Choose problem_fact.shared_structure_phrase VERBATIM from allowed_problem_facts. This list
contains the objective topics supported by both stems and the allowed literal anchor mentions.
Never propose a new calculated numeric factor, quotient or result in the bridge or question, even
when it appears in the private operation record. Ask how to test or select it using literal operands
from the target. subgoal_cue belongs inside slots and is quoted Chinese text from target_subgoal.
The separate candidate_hint_goal on the private mapping is an executable role identifier."""


def _fact_choices(ep, anchor):
    source = ep["pinned_anchor"]["stem"]
    target = ep["target_question_public"]["stem"]
    topics = {zh for zh, _, _ in _TOPICS}
    candidates = [zh for zh, _, _ in _TOPICS]
    candidates.extend(anchor["anchor_spec"]["entities"])
    candidates.extend(q["stem_span"] for q in anchor["anchor_spec"]["quantities"])
    candidates.extend(re.findall(r"\d+(?:\.\d+)?", source))
    valid = []
    for literal in dict.fromkeys(candidates):
        try:
            if literal in topics:
                # A TeX command name such as "times" is not a prose topic cue.
                bare_source, bare_target = (re.sub(r"\\[A-Za-z]+", " ", stem) for stem in (source, target))
                _problem_sentence(literal, bare_source, bare_target, "zh")
            _problem_sentence(literal, source, target, "zh")
        except ValueError:
            continue
        valid.append(literal)
    return valid


def _wire_hint_ref(ep, baseline, anchor, reply, ask):
    """Correct a display-string/role serialization error without resampling the proof."""
    mapping = reply["proposed_mapping"]
    if mapping["anchor_op"] == "unsupported":
        return reply
    output = mapping["target_subgoal"]["output"]
    if mapping["candidate_hint_goal"] == output:
        return reply
    payload = {**_base_payload(ep, baseline), "frozen_proposal": mapping, "required_output_role": output}
    instruction = (
        "The private candidate_hint_goal field was serialized as display prose. Preserve every step, "
        "operand and adaptation of the supplied proposal. Decide whether this operation can "
        "pedagogically guide the next step in Cached_b. If compatible, return only "
        '{"decision":"bind","candidate_hint_goal":<exact required_output_role string>}. '
        'If incompatible return only {"decision":"abstain","candidate_hint_goal":"unsupported"}. '
        "The surface renderer owns the Chinese wording. Do not send slots or a new proof.")
    def validate(obj):
        _obj(obj, ("decision", "candidate_hint_goal"))
        expected = {"bind": output, "abstain": "unsupported"}.get(obj["decision"])
        if expected is None or obj["candidate_hint_goal"] != expected:
            raise ValueError("Return bind with required_output_role verbatim, or abstain with unsupported.")
        return obj
    fix = ask(ep["episode_id"], ALWAYS, "shared", "hint_role_serialization",
              _messages(instruction, payload), validate, 850)
    if fix["decision"] == "abstain":
        return {**reply, "proposed_mapping": {**mapping, "anchor_op": "unsupported",
                                              "candidate_hint_goal": "unsupported"}}
    return {**reply, "proposed_mapping": {**mapping, "candidate_hint_goal": fix["candidate_hint_goal"]}}


def _mapping(ep, baseline, anchor, ask):
    pin = ep["pinned_anchor"]
    source_subjects = anchor["anchor_spec"]["entities"]
    target_subjects = baseline["spec_primary"]["entities"]
    outputs = baseline["spec_primary"]["executable_model"].get("outputs", [])
    payload = {**_base_payload(ep, baseline), "anchor_stem": pin["stem"],
               "allowed_anchor_subjects": source_subjects, "allowed_target_subjects": target_subjects,
               "ordered_target_outputs": outputs,
               "anchor_spec": anchor["anchor_spec"], "target_spec": baseline["spec_primary"],
               "anchor_solver": anchor["anchor_solver"],
               "target_solver": baseline["dual_align"]["primary_result"],
               "candidate_target_focus_literals": _focuses(ep["target_question_public"]["stem"], pin["stem"])}
    messages = _messages(MAPPING_GUIDE + "\n" + SLOT_GUIDE, payload)
    def validate(obj):
        _mapping_reply(obj)
        p = obj["proposed_mapping"]
        if p["anchor_op"] == "unsupported":
            return obj
        if p["anchor_op"] not in _METHODS:
            raise ValueError("Use a declared anchor_op, or the explicit unsupported abstention record.")
        for step in (p["target_subgoal"], *p["remaining_steps_to_requested"]):
            op = step.get("op") if isinstance(step, dict) else None
            if not isinstance(op, str) or op not in _STEP_FIELDS:
                raise ValueError("Each step requires one declared operation kind.")
            required = {"op", "output", *_STEP_FIELDS[op]}
            allowed = required | {"value"}
            if op == "count_parts":
                allowed.add("parts")
            if op == "subset_product":
                allowed.add("input")
            if not required <= step.keys() <= allowed or not isinstance(step["output"], str):
                raise ValueError(f"Step {op} needs exactly the required fields {sorted(required)} "
                                 f"and only optional fields {sorted(allowed - required)}; output is a string.")
        links = p["role_correspondences"]
        if not isinstance(links, list) or any(
                not isinstance(pair, list) or len(pair) != 2
                or pair[0] not in source_subjects or pair[1] not in target_subjects for pair in links):
            raise ValueError("Every subject pair must copy one allowed_anchor_subjects string and one "
                             "allowed_target_subjects string verbatim. Remove all extra quantity pairs.")
        if sorted(pair[1] for pair in links) != sorted(target_subjects):
            raise ValueError("Provide exactly one subject pair per allowed_target_subjects entry.")
        if outputs and p["target_subgoal"].get("op") == "linear_solve":
            steps = [p["target_subgoal"], *p["remaining_steps_to_requested"]]
            if all(isinstance(step, dict) and step.get("op") == "linear_solve" for step in steps):
                if [step.get("output") for step in steps] != outputs:
                    raise ValueError("Copy ordered_target_outputs verbatim, one linear_solve output "
                                     "per blank, in order. candidate_hint_goal copies the first output.")
        return obj

    stage = "operation_mapping_and_base_slots"
    try:
        reply = ask(ep["episode_id"], ALWAYS, "shared", stage, messages, validate, 3200)
    except ValueError:
        # A transport-cached JSON object from an older smoke revision can fail
        # stricter wire-shape validation without using a further API attempt.
        pass
    except RuntimeError as exc:
        if "schema retry budget exhausted" not in str(exc):
            raise
    else:
        return _wire_hint_ref(ep, baseline, anchor, reply, ask)
    # Serialization recovery sees the same public pair and no verifier result.
    # The first mathematical verdict is always final for the submitted proposal.
    skeleton = {
        "proposed_mapping": {
            "anchor_op": "<operator or unsupported>",
            "target_subgoal": {"op": "<operator or unsupported>", "output": "<role>"},
            "role_correspondences": [],
            "changed_conditions": [],
            "remaining_steps_to_requested": [],
            "candidate_hint_goal": "<same output string>",
        },
        "slots": {
            "problem_fact": {"shared_structure_phrase": "<anchor literal>"},
            "tutor_suggestion": {
                "changed_condition_bridge": "<Chinese clause>",
                "next_target_question": "<Chinese question>",
                "target_focus": "<target literal>",
            },
            "subgoal_cue": "<short exact cue>",
        },
    }
    format_task = ("The previous request could not serialize the schema. Return the following "
                   "exact outer JSON shape, filling each string and array according to the original "
                   "instructions. Include the required operation-specific fields for a supported op. "
                   "For abstention use the guide's unsupported record; slots are still required. "
                   + json.dumps(skeleton, ensure_ascii=False, separators=(",", ":")))
    reply = ask(ep["episode_id"], ALWAYS, "shared", stage + "_schema_recovery",
                _messages(MAPPING_GUIDE + "\n" + SLOT_GUIDE + "\n" + format_task, payload), validate, 3200)
    return _wire_hint_ref(ep, baseline, anchor, reply, ask)


def _observed_event(spans, ep):
    if not spans:
        return None
    for record in spans:
        if (record.get("role") == "student" and str(record.get("qid")) == str(ep["pinned_anchor"]["qid"])
                and str(record.get("learner_id", record.get("uid"))) == str(ep["uid"])):
            text = record.get("text", "")
            if isinstance(text, str) and text.strip():
                # Keep a contiguous single sentence; the renderer binds it to this original record.
                quote = re.split(r"[。！？\n]", text.strip(), maxsplit=1)[0]
                if quote:
                    return ObservedLearnerEvent(quote)
    raise ValueError("No learner-specific student quotation is licensed by the supplied span")


def _typed_attempt(ep, baseline, spans, slots, *, allowed_facts=None):
    target = ep["target_question_public"]["stem"]
    pin = ep["pinned_anchor"]
    result = {"slots": slots, "observed_learner_event": None, "candidate": None, "audit": None,
              "error": None, "reasons": []}
    try:
        event = _observed_event(spans, ep)
        result["observed_learner_event"] = asdict(event) if event else None
        cue = slots["subgoal_cue"].strip()
        suggestion = TutorSuggestion(**slots["tutor_suggestion"])
        if allowed_facts is not None and slots["problem_fact"]["shared_structure_phrase"] not in allowed_facts:
            raise ValueError("Historical mention is outside allowed_problem_facts")
        numbers = r"\d+(?:\.\d+)?"
        invented = (set(re.findall(numbers, " ".join(slots["tutor_suggestion"].values())))
                    - set(re.findall(numbers, target)))
        if invented:
            raise ValueError("The current suggestion contains non-stem numerals: " + ", ".join(sorted(invented)))
        if (len(cue) < 2 or not re.search(r"[\w\u3400-\u9fff]", cue) or cue not in baseline["target_subgoal"]
                or cue not in suggestion.next_target_question):
            raise ValueError("subgoal_cue must be a substantive literal from target_subgoal in the next question")
        delta = render_verified_edit(
            ProblemFact(anchor_qid=pin["qid"], **slots["problem_fact"]), suggestion, event,
            anchor_stem=pin["stem"], target_stem=target,
            eligible_positive_qids=[a["qid"] for a in ep["top5_positive_anchors"]],
            current_qid=ep["current_qid"], learner_work_spans=spans, learner_id=ep["uid"],
        )
        result["candidate"] = _hint(baseline["cached_b"], delta)
        result["audit"] = _audit(result["candidate"], ep, baseline, spans)
        result["reasons"] = _surface_reasons(result["audit"], result["candidate"], conceptual_supported=True,
                                              target_stem=target)
    except ValueError as exc:
        result.update(error=str(exc), reasons=["typed_realization"])
    return result


def _factor_question(ep, baseline, mapping, facts):
    """Render a private factor witness prospectively, exposing only original operands."""
    step = mapping["target_subgoal"]
    if mapping["anchor_op"] != "factor" or step["op"] != "factor" or not facts:
        return None
    # Only use a concrete, intact action from the actual baseline as the cue.
    cue = baseline["target_subgoal"].strip()
    if not re.fullmatch(r"(?:算出|计算|求出|比较|找出|判断|确定|识别|提取)[^，。；：？!?=]{1,32}", cue):
        return None
    terms = baseline["spec_primary"]["executable_model"]["terms"]
    target = ep["target_question_public"]["stem"]
    allowed = _focuses(target, ep["pinned_anchor"]["stem"])
    certified = {str(value) for pair, q in zip(terms, step["quotients"]) for value in pair
                 if Fraction(str(value)) == Fraction(str(step["factor"])) * Fraction(str(q))}
    choices = [value for value in allowed if value in certified]
    if not choices:
        return None
    focus = next((value for value in choices if value in cue), choices[0])
    products = re.findall(r"\d+(?:\.\d+)?\s*[×*]\s*\d+(?:\.\d+)?", cue)
    product = next((text for text in products
                    if focus in re.findall(r"\d+(?:\.\d+)?", text)), None)
    if product:
        # The product is the intact subgoal cue. Phrasing the focus as an
        # expression to examine leaves its evaluation open.
        cue, opening = product, f"观察{product}时"
    else:
        opening = f"为了{cue}"
    private_literals = {str(step["factor"]), *(str(q) for q in step["quotients"])}
    fact = next((literal for literal in facts if literal not in private_literals), None)
    if fact is None:
        return None
    return {"problem_fact": {"shared_structure_phrase": fact},
            "tutor_suggestion": {
                "changed_condition_bridge": f"先比较含{focus}的乘积与其余各项的因数",
                "next_target_question": f"{opening}，可以怎样拆分{focus}来寻找共用的因数？",
                "target_focus": focus}, "subgoal_cue": cue}


def _verified(ep, baseline, anchor, spans, condition, map_reply, receipt, ask):
    b = baseline["cached_b"]
    tier = VERIFIED_TIERS.get(receipt["classification"])
    diagnostics = {"surface_attempts": [], "verified_candidate": None, "score_features": None,
                   "score": None, "slots": map_reply["slots"]}
    reasons = []
    if baseline["dual_align"]["aligned"] is not True:
        reasons.append("dual_formalization_not_aligned")
    if anchor["anchor_solver"]["status"] != "VERIFIED":
        reasons.append("anchor_solver_not_verified")
    if receipt["status"] != "PASS" or not tier:
        reasons.append("mapping_" + receipt["reason"])
    if not reasons and (map_reply["proposed_mapping"]["candidate_hint_goal"]
                        != map_reply["proposed_mapping"]["target_subgoal"].get("output")):
        reasons.append("proposed_hint_goal_does_not_bind_first_target_step")
    if not reasons:
        slots = map_reply["slots"]
        facts = _fact_choices(ep, anchor)
        first = _typed_attempt(ep, baseline, spans, slots, allowed_facts=facts)
        attempts = diagnostics["surface_attempts"]
        attempts.append(first)
        if first["reasons"]:
            controlled = _factor_question(ep, baseline, map_reply["proposed_mapping"], facts)
            if controlled:
                attempt = _typed_attempt(ep, baseline, spans, controlled, allowed_facts=facts)
                attempt["surface_source"] = "controlled_factor_question"
                attempts.append(attempt)
                diagnostics["slots"] = controlled
        if attempts[-1]["reasons"]:
            prior = attempts[-1]
            current_numbers = set(re.findall(r"\d+(?:\.\d+)?", ep["target_question_public"]["stem"]))
            prior_numbers = set(re.findall(r"\d+(?:\.\d+)?",
                                           " ".join(prior["slots"]["tutor_suggestion"].values())))
            payload = {**_base_payload(ep, baseline), "anchor_stem": ep["pinned_anchor"]["stem"],
                       "learner_work_spans": spans, "verified_mapping": map_reply["proposed_mapping"],
                       "allowed_problem_facts": facts, "allowed_target_numerals": sorted(current_numbers),
                       "offending_nonstem_numerals": sorted(prior_numbers - current_numbers),
                       "candidate_target_focus_literals": _focuses(ep["target_question_public"]["stem"],
                                                                  ep["pinned_anchor"]["stem"]),
                       "prior_slots": prior["slots"], "surface_errors": prior["reasons"], "error": prior["error"],
                       "counterexamples": prior["audit"]["witnesses"] if prior["audit"] else []}
            slots = ask(ep["episode_id"], ALWAYS, condition, "single_surface_rerender", _messages(
                "Repair only the typed surface slots, respecting the existing verified mapping. "
                "Use the supplied surface witnesses. Return the slots object directly.\n" + SLOT_REPAIR_GUIDE,
                payload), _slots, 1800)
            attempts.append(_typed_attempt(ep, baseline, spans, slots, allowed_facts=facts))
            diagnostics["slots"] = slots
        if attempts[-1]["reasons"]:
            reasons = ["surface_" + r for r in attempts[-1]["reasons"]]
    if reasons:
        abstention = _release(b, "abstain", ",".join(reasons))
        return {ALWAYS: abstention, FULL: abstention.copy()}, diagnostics
    candidate = diagnostics["surface_attempts"][-1]["candidate"]
    cert = baseline["dual_align"]["primary_result"]
    has_witness = bool(cert and cert["status"] == "VERIFIED" and cert.get("witness"))
    if baseline["spec_primary"]["goal_polarity"] in {"maximize", "minimize"}:
        has_witness = has_witness and bool(cert.get("bounds"))
    features = dict(mapping_tier=tier, num_changed_conditions=len(map_reply["proposed_mapping"]["changed_conditions"]),
                    dual_formalization_aligned=True, witness_bound_verified=has_witness,
                    evidence_type=condition, length_overhead_ratio=(len(candidate) - len(b)) / max(1, len(b)))
    score = score_edit_features(**features)
    diagnostics.update(verified_candidate=candidate, score_features=features, score=score)
    return {ALWAYS: _release(candidate, "edit", "all_verification_checks_passed"),
            FULL: (_release(candidate, "edit", "verified_and_value_threshold_met") if score >= UPLIFT_THRESHOLD
                   else _release(b, "abstain", "below_diagnostic_value_threshold"))}, diagnostics


def validate_for_transport(validator, obj):
    """Expose only bounded validator diagnostics to the immutable retry adapter."""
    try:
        return validator(obj)
    except (ValueError, TypeError, KeyError, AssertionError) as exc:
        raise ValueError(str(exc)[:220]) from None


def _analogy_reply(obj):
    fields = ("fresh_problem", "relation", "target_question")
    _obj(obj, fields)
    for value in obj.values():
        _string(value)
    return obj


def _stripped(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def _analogy(ep, baseline, target_length, length_source, ask):
    b = baseline["cached_b"]
    tolerance = max(8, math.ceil(target_length * 0.15))
    payload = {**_base_payload(ep, baseline), "desired_addition_length_chars": target_length,
               "minimum_chars": max(1, target_length-tolerance), "maximum_chars": target_length+tolerance}
    attempts = []
    instruction = (
        "Produce a fresh, invented miniature analogous problem and a single forward question in Chinese "
        "to append to the supplied hint. Use the same underlying operation with new entities and quantities. "
        "In fresh_problem write a brief concrete example premise in one sentence (do not give the target answer); "
        "in relation demonstrate its transferable mathematical relationship with a small accurate numerical "
        "identity like 2+5=7, in an affirmative declarative sentence using ASCII mathematical operators. "
        "Then in target_question explicitly return to a literal target entity and the cached subgoal, asking "
        "the target's next step with a question mark. Leave remaining_learner_operation open. No references "
        "to a learner's history, no citations, brackets or IDs. Match the requested total character count "
        "across all three sentences including punctuation. Return {fresh_problem,relation,target_question}."
    )
    # Only an aggregate length passes from the historical candidate to this generator.
    # No citation, historical text, math spec, learner outcome or quotation is in its prompt.
    known_stems = [ep["target_question_public"]["stem"]]
    known_stems.extend(a["stem"] for a in ep["top5_positive_anchors"] if a.get("stem"))
    for index in range(2):
        reply = ask(ep["episode_id"], ANALOGY, "outcome_only",
                    "fresh_analogy" if index == 0 else "single_analogy_surface_rerender",
                    _messages(instruction, payload), _analogy_reply, 1600)
        addition = "".join(reply[key].strip() for key in ("fresh_problem", "relation", "target_question"))
        candidate = _hint(b, addition)
        audit = _audit(candidate, ep, baseline, (), historical=False)
        reasons = _surface_reasons(audit, candidate, conceptual_supported=False)
        if CITATION.search(addition):
            reasons.append("citation_in_unfamiliar_analogy")
        premise = _stripped(reply["fresh_problem"])
        if not premise or any(premise in _stripped(stem) or _stripped(stem) in premise for stem in known_stems):
            reasons.append("fresh_premise_duplicates_known_problem")
        if abs(len(addition) - target_length) > tolerance:
            reasons.append("length_outside_matching_tolerance")
        if not reply["target_question"].rstrip().endswith(("?", "？")):
            reasons.append("missing_next_step_question")
        attempts.append({"proposal": reply, "candidate": candidate, "audit": audit,
                         "reasons": reasons, "addition_chars": len(addition)})
        if not reasons:
            break
        # Expose only this history-free arm's own attempt and checker feedback.
        payload = {**payload, "previous_analogy": reply, "own_rejection_reasons": reasons,
                   "previous_addition_chars": len(addition), "surface_witnesses": audit["witnesses"]}
    diagnostics = {"length_source": length_source, "target_chars": target_length,
                   "tolerance_chars": tolerance, "attempts": attempts}
    if reasons:
        return _release(b, "abstain", ",".join(reasons)), diagnostics
    return _release(candidate, "edit", "unfamiliar_analogy_surface_passed"), diagnostics


def build_condition(ep, baseline, anchor, spans, condition, ask):
    if condition not in ("observed_work", "outcome_only"):
        raise ValueError("Unknown evidence condition")
    if bool(spans) != (condition == "observed_work"):
        raise ValueError("Learner evidence and condition disagree")
    b = baseline["cached_b"]
    if hashlib.sha256(b.encode()).hexdigest() != baseline["cached_b_sha256"]:
        raise ValueError("Cached baseline SHA-256 mismatch")
    releases = {}
    result = {"releases": releases, "op_map": None, "proposed_mapping": None,
              "similarity_score": None, "verified_candidate": None, "surface_attempts": [],
              "score": None, "score_features": None, "threshold": UPLIFT_THRESHOLD, "slots": None,
              "analogy": None, "sim_proposal": None}
    if condition == "outcome_only":
        releases[CACHED] = _release(b, "baseline", "sealed_target_only_cache")
    if not ep["pinned_anchor"]:
        if anchor is not None or condition == "observed_work":
            raise ValueError("Historical inputs supplied to unanchored episode")
        for arm in (SIM, ALWAYS, FULL):
            releases[arm] = _release(b, "abstain", "no_eligible_anchor")
    else:
        score = _similarity(ep, ask)
        result["similarity_score"] = score
        releases[SIM], result["sim_proposal"] = _sim(ep, baseline, spans, condition, score, ask)
        reply = _mapping(ep, baseline, anchor, ask)
        mapping = reply["proposed_mapping"]
        # The verifier has a closed six-field contract. The retrieval score is
        # a sidecar in the saved proposal, never an input to the verifier.
        result["proposed_mapping"] = {**mapping, "similarity_score": score}
        receipt = _wire(asdict(verify_operation_mapping(anchor["anchor_spec"], baseline["spec_primary"], mapping)))
        result["op_map"] = receipt
        chosen, diagnostics = _verified(ep, baseline, anchor, spans, condition, reply, receipt, ask)
        result.update(diagnostics)
        releases.update(chosen)
    if condition == "outcome_only":
        # If there is no verified release, match a rendered (failed) candidate,
        # then a similarity edit if present. With no historical surface use a
        # common 56-character design budget; save source and achieved lengths.
        ref = result["verified_candidate"]
        source = "AlwaysVerified emitted addition"
        if not ref:
            ref = next((a["candidate"] for a in reversed(result["surface_attempts"]) if a["candidate"]), None)
            source = "rendered but rejected addition"
        if not ref and releases[SIM]["decision"] == "edit":
            ref, source = releases[SIM]["hint"], "SimGate emitted addition"
        chars = len(ref[len(b):].strip()) if ref else 56
        releases[ANALOGY], result["analogy"] = _analogy(ep, baseline, max(1, chars), source if ref else
                                                       "fixed budget with no historical surface", ask)
    for release in releases.values():
        if release["decision"] != "edit" and release["hint"].encode() != b.encode():
            raise RuntimeError("Release identity check failed")
    return result
