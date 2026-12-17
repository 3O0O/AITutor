"""English target-only surface adapter with native proof and edit-receipt replay."""

import re

QUESTION = re.compile(r"^(?:what|which|how|why|where|when|could|can|would|does|do|is|are|will)\b", re.I)
DIRECTIVE = re.compile(r"^(?:compare|identify|check|choose|consider|find|write|list|describe|explain|sketch|try|decide|estimate|look|think|use|represent|express|determine|examine|notice|recall|relate)\b", re.I)
ATTRIBUTION = re.compile(r"\b(?:you(?:'ve| have| already| previously)|you (?:used|solved|found|applied|showed|chose)|did you|remember when)\b", re.I)
ENDORSEMENT = re.compile(r"\b(?:that(?:'s| is) (?:correct|right)|you(?:'re| are) (?:correct|right)|(?:you|you've|you have)[^.!?]{0,100}\b(?:correctly|accurately)|(?:great|excellent) job (?:solving|calculating|verifying)|you did all the right steps)\b", re.I)
TERMINAL = re.compile(r"\b(?:the (?:final )?answer is|the result is|(?:add|subtract|multiply|divide)\s+[-+]?\d+(?:\.\d+)?\s+(?:and|from|by|to)\s+[-+]?\d+)\b", re.I)
STOP = set("what which where when could would there their them then they that this from with will have each some find given problem using into only does your should first next many".split())


def validate_surface(question, stem):
    if not isinstance(question, str):
        raise ValueError("Missing English question or directive")
    q = question.strip()
    if not 1 <= len(q) <= 160 or not q.isascii() and re.search(r"[\u3400-\u9fff]", q):
        raise ValueError("Use a single English prompt within 160 characters")
    if (not ((q.endswith("?") and QUESTION.match(q)) or (q.endswith(".") and DIRECTIVE.match(q)))
            or re.search(r"[?!;\n]|\.(?:\s|$)|\band then\b", q[:-1], re.I)):
        raise ValueError("Ask one focused question or give one focused imperative")
    if ATTRIBUTION.search(q) or TERMINAL.search(q) or "=" in q:
        raise ValueError("Remove unobserved learner actions, answers and closed arithmetic instructions")
    def terms(s):
        return {w for w in re.findall(r"[a-z]{3,}|\b[a-z]\b|\d+", s.lower()) if w not in STOP and w not in {"a","i"}}
    if not terms(q) & terms(stem):
        raise ValueError("Ground the action in a quantity, symbol or entity in the public problem")
    return q


def write_english_candidate(ask, ledger, context):
    from audit.v3_vceg.v3.gate1_v3 import rewrite_gen_v3 as native
    from audit.v3_vceg.v3.epistemic_v3.discourse_rewriter import _evaluate

    base = ledger.cached_b
    units = native.segment_baseline(base)
    payload = dict(current_target=ledger.target_stem,
                   units=[dict(index=u.index, role=u.role, verbatim=u.text) for u in units])
    attempts = []
    for attempt in range(3):
        key = "rewrite/current" if not attempt else f"rewrite/current/repair_{attempt}"
        proposed = ask(key, "", payload)
        row = {"attempt":attempt}
        attempts.append(row)
        if "wire_error" in proposed:
            row["reason"]=str(proposed["wire_error"])[:300]
            payload["verifier_feedback"]="The edit wire was invalid. Return one JSON object with unit, operation and question."
            continue
        if "abstain" in proposed:
            row["reason"] = str(proposed["abstain"])[:300]
            break
        try:
            index = proposed.get("unit")
            if type(index) is not int or not 0 <= index < len(units) or proposed.get("operation") != "REPLACE_UNIT":
                raise ValueError("Select one existing integer unit index and REPLACE_UNIT")
            unit = units[index]
            q = validate_surface(proposed.get("question"),ledger.target_stem)
            before, after = native.unit_edit_context(units,(index,))
            native._check_retained_bindings(before+after,q)
            replacement = q + unit.text[len(unit.text.rstrip()):]
            hint = before + replacement + after
            if hint == base or len(q)>max(120,2*len(unit.text)):
                raise ValueError("Supply a bounded, substantive change")
            if ENDORSEMENT.search(hint):
                raise ValueError("The whole reply endorses unverified work. Replace that unit or abstain.")
            if TERMINAL.search(hint) or native._verbal_terminal(hint,context,ledger.target_stem):
                raise ValueError("Remove terminal answer or setup")
            native._seam_guard(hint,q,before,after)
            links = (native.ClaimLink(unit.char_start,unit.char_start+len(q),"target"),)
            script = native.SemanticEditScript("REPLACE_UNIT",native.text_sha256(base),(index,),
                                               replacement_text=replacement,claim_to_evidence_links=links)
            work,args,source = native._selected_work(hint,context)
            row["work_pass"] = work.status=="MEANINGFUL_WORK_PRESERVED"
            if not row["work_pass"]:
                raise ValueError(work.status)
            checked = native.project_work(work,cached_b=base,candidate=hint,operation_id="target_only_rewrite",**args)
            math = native.audit_baseline_math(hint)
            if math.status in ("ERROR","UNKNOWN"):
                raise ValueError("Arithmetic check failed")
            audit = native.audit_whole_text(hint,ledger,claim_links=links,work_context=context)
            row["audit_pass"] = audit["passed"]
            if not audit["passed"]:
                raise ValueError(", ".join(audit["reason_codes"]))
            text,receipt = _evaluate(base,script,ledger,checked)
            if text!=hint or not native.verify_edit_receipt(base,hint,script,ledger,checked,receipt):
                raise ValueError("Edit receipt did not replay")
            row["accepted"] = True
            return dict(hint=hint,decision="edit",reason="verified English target edit",attempts=attempts,
                        work_left=work.to_dict(),work_context_source=source,projected_work=checked,
                        whole_text_audit=audit,math_audit=math.to_dict(),script=script.to_dict(),
                        ledger=ledger.to_dict(),edit_receipt=receipt.to_dict())
        except (ValueError,TypeError,KeyError) as exc:
            row["reason"] = str(exc)[:300]
            payload.update(previous=proposed,verifier_feedback=row["reason"])
    return dict(hint=base,decision="abstain",reason=attempts[-1]["reason"],attempts=attempts)
