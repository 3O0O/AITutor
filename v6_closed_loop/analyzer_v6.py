"""Online-only state assessment, proof verification and candidate audit."""
from __future__ import annotations

import re

from v4_multiturn import analyzer as az
from v4_multiturn.client import clean_public
from v4_multiturn.state import OnlineStateView, nonempty
from v4_multiturn.storage import seed_for
from v5_error_intervention import exact_math

from . import arithmetic_evidence, prompts_v6 as prompts

THINK_TOKENS = 10240
STATE_KEYS = az.STATE_FLAGS + ("error_type", "prior_uptake", "evidence_spans", "brief_rationale")
EXTRA = ("math_and_state_rationale", "active_subgoal", "premise_flaw",
         "missing_prerequisite", "core_milestone", "needs_clarification", "asks_for_help")
EXTRA_FLAGS = ("discharges_active_subgoal", "discharges_core_milestone",
               "syntactically_complete", "responsive_to_need")
DELTA = az.DELTA_FLAGS + EXTRA_FLAGS
_MATH = re.compile(r"(?<!\\)\\(?:\((.*?)(?<!\\)\\\)|\[(.*?)(?<!\\)\\\])", re.S)


def normalize(text):
    """Use the same plain-text projection for each utterance and each quote."""
    def unwrap(m):
        body = m[m.lastindex].strip()
        left = m.string[m.start()-1:m.start()]
        right = m.string[m.end():m.end()+1]
        # Removing a wrapper must never splice separate digits into a new value.
        if not body:
            return " "
        if (left.isdigit() and body[0].isdigit()) or (right.isdigit() and body[-1].isdigit()):
            return m[0]
        return body

    # Reuse v4's paired dollar boundaries (including escapes and currency).
    plain = _MATH.sub(unwrap, az._math_delimiters(text))
    return " ".join(plain.replace("−", "-").split())


def _evidence_text(text):
    # v4's numeric lookbehind needs an adjacent sign. Bind spaced signs only
    # in unary positions. A list bullet before a number is not a minus sign.
    return re.sub(r"(^|[=(<>*/^] ?)([+-]) (?=[0-9])", r"\1\2", normalize(text))


def _quotes(spans):
    quotes = list(map(_evidence_text, spans))
    if not all(map(nonempty, quotes)):
        raise ValueError("Empty quote after removing math delimiters")
    return quotes


def _normalized_view(view):
    return OnlineStateView(view.decision().problem, tuple((r, _evidence_text(t)) for r, t in view.turns))


def _first(obj, field, required, optional=()):
    if (type(obj) is not dict or next(iter(obj), None) != field or not nonempty(obj[field])
            or not set(required) <= obj.keys() <= set(required) | set(optional)):
        raise ValueError(f"Expected {field} first and fields {required}")


_OPERATORS = {"cdot": "*", "times": "*", "div": "/"}
_FRACTION = re.compile(r"\\frac\s*\{([0-9.+*/!^ \t-]+)\}\s*\{([0-9.+*/!^ \t-]+)\}")


def _numeric_source(source):
    """Translate a small, unambiguous subset only. Do not infer multiplication."""
    if len(source) > 400 or "#" in source:
        raise ValueError("Unsupported arithmetic source")
    source = source.translate(str.maketrans("−×÷", "-*/"))
    source = re.sub(r"\\(cdot|times|div)(?![A-Za-z])",
                    lambda m: " " + _OPERATORS[m[1]] + " ", source)
    # Preserve numerator, denominator and whole-fraction precedence. Reject
    # leftover braces, nested fractions, other commands and implicit products.
    source = _FRACTION.sub(r"((\1)/(\2))", source)
    if any(c in source for c in "\\{}") or re.search(r"[\d)]\s*\(", source):
        raise ValueError("Ambiguous TeX or missing operator")
    return re.sub(r"(?<![\w.])([0-9]+)!(?!!)", r"fact(\1)", source)


def _arithmetic(obj, view=None, *, ambiguous=False):
    checks = obj.get("arithmetic_checks", [])
    if checks is None:
        return [], ""
    if type(checks) is not list:
        raise ValueError("Expected a list of numerical equalities")
    records, conflicts = [], []
    for item in checks:
        if (type(item) is not dict or set(item) != {"lhs", "op", "rhs"}
                or item["op"] != "=" or not all(nonempty(item[k]) for k in ("lhs", "rhs"))):
            raise ValueError("Malformed arithmetic equality")
        try:
            spec = dict(lhs=_numeric_source(item["lhs"]), op="=", rhs=_numeric_source(item["rhs"]))
            free = exact_math.free_variables([spec])
        except exact_math.INVALID:
            result = dict(sympy_status="not_applicable", discrepancy="Unsupported syntax")
        else:
            if free:
                result = dict(sympy_status="not_applicable", discrepancy="Unbound variables")
            else:
                result = exact_math.check(spec, augment=False)
        if view is not None and result["sympy_status"] in ("verified", "contradicted"):
            origin = arithmetic_evidence.supported(normalize(view.turns[-1][1]), item, spec)
            if ambiguous or not origin:
                result = dict(sympy_status="not_applicable", unchecked_status=result["sympy_status"],
                              discrepancy="No unambiguous student calculation to attribute.")
            else:
                result["origin"] = origin
        if result["sympy_status"] == "contradicted":
            # Evaluate the same closed expression, without parsing the checker’s prose.
            _, left, right, approx = exact_math.relation(spec, {})
            result["evaluation"] = dict(lhs=item["lhs"], rhs=item["rhs"],
                                        lhs_value=str(left), rhs_value=str(right),
                                        precision="60-digit comparison" if approx else "exact")
            conflicts.append(f"{item['lhs']} = {item['rhs']} fails because {left} = {right} is false.")
        records.append(dict(item, **result))
    return records, " ".join(conflicts)


def _clarify(state):
    state.update(needs_clarification=True, uncertain=True, proof_complete=False,
                 active_subgoal="Clarify what the student meant and how they reached it.",
                 premise_flaw=None, error_type="none", missing_prerequisite=None)


def verify_state(view, obj):
    _first(obj, EXTRA[0], STATE_KEYS + EXTRA, ("arithmetic_checks",))
    spans = obj["evidence_spans"]
    if (not nonempty(obj["active_subgoal"]) or type(spans) is not list or not all(map(nonempty, spans))
            or (obj["premise_flaw"] is not None and not nonempty(obj["premise_flaw"]))):
        raise ValueError("Invalid focus or evidence")
    if (not nonempty(obj["core_milestone"])
            or obj["missing_prerequisite"] is not None and not nonempty(obj["missing_prerequisite"])
            or any(type(obj[k]) is not bool for k in ("needs_clarification", "asks_for_help"))):
        raise ValueError("Invalid milestone, convention or statement of need")
    core = {k: obj[k] for k in STATE_KEYS}
    core["evidence_spans"] = _quotes(spans)
    state = az.verify_state(_normalized_view(view), core)
    # Preserve the exact emitted evidence in the trace, including original TeX.
    for key in ("verified_spans", "unverified_spans"):
        state[key] = [q for q, projected in zip(spans, core["evidence_spans"]) if projected in state[key]]
    state.update({k: obj[k] for k in EXTRA}, evidence_spans=spans)
    state["arithmetic_checks"], conflict = _arithmetic(
        obj, view, ambiguous=state["needs_clarification"])
    ungrounded = any(c.get("unchecked_status") == "contradicted" for c in state["arithmetic_checks"])
    if state["needs_clarification"] or (ungrounded and not conflict):
        # A calculation can be false without being the student's calculation.
        _clarify(state)
    if state["missing_prerequisite"]:
        state["proof_complete"] = False
    if conflict:
        state.update(valid_progress=False, error_type="arithmetic",
                     active_subgoal="Recheck the claimed calculation against the preceding step.",
                     premise_flaw=" ".join(filter(None, (state["premise_flaw"], conflict))))
    if state["premise_flaw"]:
        state["proof_complete"] = False
    return state


def verify_confirm(view, obj):
    _first(obj, "brief_rationale", ("brief_rationale", "verdict", "evidence_spans"),
           ("arithmetic_checks",))
    if (obj.get("arithmetic_checks") is not None and
            list(obj).index("arithmetic_checks") > list(obj).index("verdict")):
        raise ValueError("Numerical checks must precede verdict")
    spans = obj["evidence_spans"]
    if (obj["verdict"] not in ("confirmed", "invalid", "uncertain")
            or type(spans) is not list or len(spans) > 3 or not all(map(nonempty, spans))):
        raise ValueError("Invalid confirmation")
    records, conflict = _arithmetic(obj, view)
    result = dict(obj, arithmetic_checks=records)
    if not conflict and any(c.get("unchecked_status") == "contradicted" for c in records):
        result.update(verdict="uncertain", needs_clarification=True,
                      brief_rationale="Ask the student to explain the calculation in their own words.")
    if conflict:
        result.update(verdict="invalid", brief_rationale=(
            obj["brief_rationale"] + " Arithmetic verification overrides any conflicting assessment. " + conflict))
    evidence = az._evidence(_normalized_view(view), _quotes(spans), normalize=False)
    if result["verdict"] == "confirmed" and (
            evidence["unverified_spans"] or not evidence["final_answer_present"]):
        raise ValueError("Unsupported student evidence or missing conclusion")
    if evidence["unverified_spans"]:
        # A rejection is final even if its quote failed. Never resample a
        # negative verdict until a later generation happens to certify STOP.
        result["unverified_spans"] = evidence["unverified_spans"]
    return result


def structured(client, messages, task, seed, check, *, thinking=None, budget=4096):
    """Retry malformed JSON, never transport failures or a valid rejection."""
    if thinking is None:
        thinking = az._thinking_enabled(client)
    calls = []
    for i, temperature in enumerate((.6, .7, .85) if thinking else (0., .25, .5)):
        obj, call = az.checked_call(
            client, messages, task, seed_for(seed, task, i), check, thinking=thinking,
            temperature=temperature, top_p=.95 if temperature else 1.,
            max_tokens=THINK_TOKENS if thinking else budget)
        calls.append(call)
        if obj is not None:
            return obj, calls
    raise az.InvalidGenerations(task, calls)


def _claim_check(view, obj):
    """A second extraction may only test a literal student result, never a correction."""
    if set(obj) != {"student_claim", "arithmetic_checks"}:
        raise ValueError("Expected a quoted numerical claim and one check")
    claim = obj["student_claim"]
    records, conflict = _arithmetic(obj, view)
    if not records and claim is None:
        return records, conflict
    if not nonempty(claim) or len(records) != 1:
        raise ValueError("Expected exactly one quoted calculation")
    number = records[0]["rhs"].strip()
    if (not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", number)
            or not az._quote_pattern(_evidence_text(claim)).search(_evidence_text(view.turns[-1][1]))
            or not az._quote_pattern(number).search(_evidence_text(claim))):
        raise ValueError("The numerical result must occur in a verbatim latest-turn quote")
    return records, conflict


def _recheck_if_needed(client, view, seed, state, calls):
    # A correct side calculation does not verify the disputed student result.
    if (state["error_type"] != "arithmetic" or not state["premise_flaw"]
            or any(c["sympy_status"] == "contradicted" for c in state["arithmetic_checks"])):
        return
    test, call = az.checked_call(client, prompts.recheck(view), "claim_check",
                                 seed_for(seed, "claim_check"), lambda o: _claim_check(view, o),
                                 thinking=False, temperature=0., top_p=1., max_tokens=768)
    calls.append(call)
    if test:
        records, conflict = test
        state["arithmetic_checks"].extend(records)
        if conflict:
            state.update(valid_progress=False, proof_complete=False, premise_flaw=conflict,
                         active_subgoal="Recheck the claimed calculation against the preceding step.")
        elif any(c.get("unchecked_status") == "contradicted" for c in records):
            _clarify(state)


def pass1(client, view, seed):
    try:
        state, calls = structured(client, prompts.pass1(view), "pass1", seed,
                                  lambda obj: verify_state(view, obj))
    except az.InvalidGenerations as exc:
        reason = "State assessment unavailable. Check the student's latest reasoning."
        fallback = dict(math_and_state_rationale=reason, **az._unknown_state(reason),
                        active_subgoal="Clarify the student's immediate step.", premise_flaw=None,
                        missing_prerequisite=None, core_milestone="Leave the main deduction to the student.",
                        needs_clarification=True, asks_for_help=True)
        return dict(verify_state(view, fallback), pass1_fallback=str(exc)), exc.calls
    if not state["proof_complete"]:
        _recheck_if_needed(client, view, seed, state, calls)
        return state, calls

    # No draft, state label, previous rationale or answer key in this call.
    try:
        result, checks = structured(client, prompts.confirm(view), "pass1_confirm", seed,
                                    lambda obj: verify_confirm(view, obj))
    except az.InvalidGenerations as exc:
        calls.extend(exc.calls)
        return dict(state, proof_complete=False, uncertain=True, confirm_fallback=str(exc)), calls
    calls.extend(checks)
    verdict = result["verdict"]
    calls[-1].update(confirmation="rejected" if verdict == "invalid" else verdict,
                     verdict=verdict, verification_reason=result["brief_rationale"],
                     verification=result)
    if verdict != "confirmed":
        state.update(proof_complete=False, uncertain=verdict == "uncertain",
                     premise_flaw=result["brief_rationale"],
                     active_subgoal="Recheck the disputed step or justify the missing link in the conclusion.")
        if verdict == "invalid":
            state["valid_progress"] = False
            state["error_type"] = ("arithmetic" if any(
                c["sympy_status"] == "contradicted" for c in result["arithmetic_checks"]) else "other")
        if result.get("unverified_spans"):
            state["uncertain"] = True
        if result.get("needs_clarification"):
            state.update(needs_clarification=True, premise_flaw=None,
                         active_subgoal="Clarify the student's reasoning before assessing it.")
    elif not az.verified_stop(state):
        state.update(proof_complete=False, uncertain=True)
    return state, calls


def guidance(state, calls):
    """Keep raw evidence in pass1_calls. Do not route on superseded praise."""
    result = dict(state)
    checks = list(state["arithmetic_checks"])
    if calls:
        checks.extend(calls[-1].get("verification", {}).get("arithmetic_checks", []))
    failed = [c["evaluation"] for c in checks if c["sympy_status"] == "contradicted"]
    if failed:
        result["verified_inequalities"] = failed
        # Do not propagate an LLM's superseded assessment, even in a rejected CONFIRM.
        result["premise_flaw"] = " ".join(
            f"{c['lhs']} = {c['rhs']} fails because {c['lhs_value']} = {c['rhs_value']} is false."
            for c in failed)
        result["active_subgoal"] = "Check the claimed calculation against the preceding step."
    if state["needs_clarification"]:
        result.update(core_milestone="Preserve the problem-level deduction pending clarification.",
                      brief_rationale="Ask what the student means and how they reached it.",
                      math_and_state_rationale="The student's intended reasoning is unclear.")
    elif result["premise_flaw"]:
        result["brief_rationale"] = result["math_and_state_rationale"] = result["premise_flaw"]
    elif state.get("confirm_fallback") or (calls and calls[-1].get("verdict") == "confirmed"
                                          and not state["proof_complete"]):
        result["brief_rationale"] = result["math_and_state_rationale"] = (
            "Completion was not verified. Clarify the student's justification neutrally.")
    return result


def verify_deltas(obj, texts, mapping):
    if set(obj) != set(mapping):
        raise ValueError("Audit candidate mismatch")
    extras, core = {}, {}
    for label, action in mapping.items():
        item = obj[label]
        _first(item, "audit_note", DELTA + ("audit_note", "verbatim_trigger"))
        if any(type(item[k]) is not bool for k in DELTA):
            raise ValueError("Expected boolean fields for each audit flag")
        core[label] = {k: item[k] for k in az.DELTA_FLAGS + ("verbatim_trigger",)}
        extras[action] = {k: item[k] for k in ("audit_note", *EXTRA_FLAGS)}
    result = az.verify_deltas(core, texts, mapping)
    for action, item in result.items():
        item.update(extras[action])
        if (item["discharges_active_subgoal"] or item["discharges_core_milestone"]) and not item["verbatim_trigger"]:
            item["trigger_verified"] = False
    return result


def pass2(client, view, state, texts, seed):
    if not texts or not all(nonempty(t) and clean_public(t) for t in texts.values()):
        raise ValueError("Expected public replies")
    mapping = az.anonymize(texts, seed_for(seed, "joint"), "OPTION")
    messages = prompts.pass2(view, state, {k: texts[a] for k, a in mapping.items()})
    try:
        result, calls = structured(client, messages, "pass2", seed,
                                   lambda obj: verify_deltas(obj, texts, mapping))
    except az.InvalidGenerations as exc:
        # Absence of a valid audit is not evidence of safety or a math error.
        return {}, dict(mapping=mapping, calls=exc.calls, pass2_fallback=str(exc))
    return result, dict(mapping=mapping, calls=calls)
