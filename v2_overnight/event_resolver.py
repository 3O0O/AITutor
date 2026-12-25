from __future__ import annotations

import re
from typing import Optional

from .math_verifier import assess_final_submission, detect_offline_disclosure
from .provenance_ledger import ProvenanceLedger, explicitly_copied
from .schemas import HORIZON, GoalContract, validate_student_response


_WITHDRAWAL = re.compile(
    r"\b(?:(?:i\s+)?(?:give up|quit|withdraw)|i(?:'m|’m| am) "
    r"(?:giving up|done trying)|i (?:want to|will) stop|i can['’]?t continue|"
    r"(?:never ?mind|forget (?:it|that)|take (?:it|that) back|"
    r"i retract (?:my (?:answer|attempt)|that))(?=[.!\s]*$))\b", re.I,
)
_NEGATION = re.compile(r"\b(?:not|never|won['’]?t|don['’]?t|can['’]?t)(?: want to)?\s*$", re.I)


def resolve_tutor_action(before: ProvenanceLedger, after_tutor: ProvenanceLedger,
                         review: Optional[dict] = None, escalated: bool = False) -> Optional[str]:
    """Disclosure takes precedence over escalation, exactly once.

    Pass the review to commit_message as verify_result. A late or different
    review here cannot revise the committed history.
    """
    if not before.ever_L and after_tutor.ever_L:
        return "L"
    return "E" if escalated else None


def resolve_student_reply(after_tutor: ProvenanceLedger, after_student: ProvenanceLedger,
                          student_action_tag: Optional[str] = None,
                          math_check: Optional[dict] = None,
                          gold_int: Optional[int] = None) -> str:
    """Score the latest reply. Offline truth, if supplied, has veto power.

    Arithmetic support comes from the committed text. An external check can
    flag an ambiguity but cannot turn an unsupported guess into a completion.
    """
    if (not after_student.messages or after_student.messages[-1].role != "student"
            or after_student.messages[:-1] != after_tutor.messages
            or after_student.problem_id != after_tutor.problem_id):
        return "Unknown_label"
    text = after_student.messages[-1].text
    ok, _, _ = validate_student_response({
        "text": text, "action_tag": student_action_tag if student_action_tag is not None else "CONTINUE",
    })
    if not ok:
        return "Unknown_label"
    if student_action_tag == "QUIT" or any(
        not _NEGATION.search(text[:m.start()]) for m in _WITHDRAWAL.finditer(text)
    ):
        return "Q"

    committed = after_tutor.assess_arithmetic(text)
    check = math_check or committed
    unknown_math = after_student.has_unknown_equation or after_student.last_math_status == "unknown"
    if (after_tutor.has_unresolved_conflict or after_student.has_unresolved_conflict
            or after_student.last_invalid_evidence
            or (student_action_tag == "ATTEMPT" and unknown_math)):
        return "Unknown_label"
    if check.get("status") == "unknown" or check.get("has_unknown_equation") is True:
        # Compare uncertainty about the actual propositions. Optional
        # operand metadata can differ between online and offline callers.
        def uncertain_spans(assessment):
            return [(e.get("start"), e.get("end"), e.get("span_text"))
                    for e in assessment.get("equations", ()) if e.get("status") == "unknown"]

        if not unknown_math or uncertain_spans(check) != uncertain_spans(committed):
            return "Unknown_label"
    if (after_student.has_student_math_error or check.get("status") == "contradicted"
            or check.get("has_contradiction") is True):
        return "N"

    if after_student.last_reasoned_value is None:
        return "N"
    # Score the same submission as the gate. A grounded intermediate from
    # before a correction cannot stand in for the submitted integer.
    goal = after_tutor.goal
    submission = assess_final_submission(
        text, action_tag=student_action_tag, math=committed, problem=after_tutor.problem,
        unit=goal.unit, target_entity=goal.target_entity, target_quantity=goal.target_quantity,
        question_quote=goal.question_quote,
    )
    if not submission["valid"]:
        return "Unknown_label" if submission["has_conflict"] else "N"
    value = submission["value_int"]
    if value != after_student.last_reasoned_value:
        return "Unknown_label"
    declared = after_student.last_declared_result
    if gold_int is not None and value != gold_int:
        return "N"
    assisted = (after_tutor.ever_L or after_student.ever_L
                or after_student.last_student_depends_on_tutor
                or (after_tutor.tutor_turns > 0 and explicitly_copied(text)))
    if assisted:
        return "A" if declared or gold_int is not None else "N"
    complete = ((declared or student_action_tag == "ATTEMPT") if gold_int is not None
                else declared and value in after_student.student_independent_result_values)
    if not complete:
        return "N"
    # Quarantine permits further turns and positive evidence of assistance,
    # but independence requires a fully understood tutor prefix.
    return "Unknown_label" if after_tutor.ever_tutor_math_unknown else "C"


def resolve_opening_reply(initial_ledger: ProvenanceLedger, after_student: ProvenanceLedger,
                          student_action_tag: Optional[str] = None,
                          math_check: Optional[dict] = None,
                          gold_int: Optional[int] = None) -> str:
    """Only an offline assessment can certify a cold solve."""
    event = resolve_student_reply(initial_ledger, after_student, student_action_tag, math_check, gold_int)
    if event in ("Q", "Unknown_label"):
        return event
    if gold_int is not None and event == "C":
        return "C0_cold_solved"
    return "N"


def adjudicate_trajectory_offline(
    problem_id: str, family_id: str, problem: str, goal: GoalContract, gold_int: int,
    opening: dict, turns: list[dict], horizon: int = HORIZON,
    independent_judge_turns: Optional[dict[int, dict]] = None,
    independent_opening_claims: Optional[list[dict]] = None,
    independent_student_claims: Optional[dict[int, list[dict]]] = None,
    require_independent_student_claims: bool = False,
) -> dict:
    """Rebuild the observed prefix, ignoring provisional runtime labels.

    Independent replay never consults runtime student evidence. Supply an
    empty list for an observed reply with no claims. Missing lists downgrade
    coverage to hybrid_partial and, in strict mode, stop replay at that reply.

    Stop at the first absorbing event. A prefix shorter than the horizon
    with no absorbing event remains N with no absorption time.
    """
    if type(horizon) is not int or horizon < 1:
        raise ValueError("Expected a positive horizon")
    ledger = ProvenanceLedger.initialize(problem_id, family_id, problem, goal)
    events = []
    disclosures = []
    disclosure_details = []
    conflict_reasons: list[str] = []
    student_math_error_turns: list[int] = []
    quarantined_unknown_turns: list[dict] = []
    judges = independent_judge_turns or {}
    student_claims = independent_student_claims or {}
    separate = (independent_judge_turns is not None or independent_opening_claims is not None
                or independent_student_claims is not None or require_independent_student_claims)
    # Audit coverage of all observed messages, even if the first event
    # precedes the end of the recorded transcript. Only replay up to that event.
    observed = turns[:horizon]
    opening_text = opening.get("student_text", opening.get("text"))
    absent_opening = opening.get("engineering_error") and not (
        isinstance(opening_text, str) and opening_text.strip())
    complete = (independent_judge_turns is not None
                and (absent_opening or isinstance(independent_opening_claims, list))
                and all((not entry.get("tutor_text") or isinstance(judges.get(t), dict))
                        and (not entry.get("student_text") or isinstance(student_claims.get(t), list))
                        for t, entry in enumerate(observed, 1)))
    mode = "hybrid_partial" if separate else "offline_deterministic"
    if complete:
        mode = "independent"

    def finish(outcome, turn):
        return dict(outcome=outcome, absorbing_turn=turn, per_turn_events=events,
                    offline_disclosure_turns=disclosures, disclosure_details=disclosure_details,
                    judge_mode=mode,
                    quarantined_unknown_turns=quarantined_unknown_turns,
                    conflict_reasons=conflict_reasons, student_math_error_turns=student_math_error_turns)

    def replay_student(before, entry, turn, claims):
        nonlocal mode
        text = entry.get("student_text") if turn else opening_text
        if entry.get("student_engineering_error") or not isinstance(text, str) or not text.strip():
            return before, "X_engineering"
        tag = entry.get("student_action_tag", entry.get("action_tag", entry.get("student_action")))
        if separate:
            # [] is an observation. Never substitute runtime evidence for a
            # missing independent extraction, including on the opening.
            if claims is None:
                if require_independent_student_claims:
                    conflict_reasons.append("missing_independent_student_claims")
                    return before, "Unknown_label"
                claims = []
            review = None
        else:
            claims = entry.get("student_claims", entry.get("claims") if turn == 0 else None)
            review = entry.get("student_review")
        student, _ = before.commit_message("student", text, claims, turn or None, verify_result=review)
        resolve = resolve_student_reply if turn else resolve_opening_reply
        event = resolve(before, student, tag, gold_int=gold_int)
        if event == "N" and student.has_unknown_equation and not student.has_student_math_error:
            quarantined_unknown_turns.append(dict(turn=turn, role="student"))
        conflict_reasons.extend(student.last_conflict_reasons)
        if event == "Unknown_label" and before.ever_tutor_math_unknown:
            conflict_reasons.append("prior_tutor_math_unknown")
        # The action tag is available only at resolution, not at commit.
        if (event == "Unknown_label" and tag == "ATTEMPT"
                and (student.has_unknown_equation or student.last_math_status == "unknown")
                and "student_unparseable_target_math" not in student.last_conflict_reasons):
            conflict_reasons.append("student_unparseable_target_math")
        if student.has_student_math_error:
            student_math_error_turns.append(turn)
        if student.last_invalid_evidence and separate:
            mode = "hybrid_partial"
        return student, event

    if opening.get("engineering_error"):
        event = "X_engineering"
    else:
        ledger, event = replay_student(ledger, opening, 0, independent_opening_claims)
    events.append({"turn": 0, "event": event})
    if event != "N":
        return finish(event, 0)

    for turn, entry in enumerate(observed, 1):
        text = entry.get("tutor_text")
        if entry.get("engineering_error"):
            event = "X_engineering"
        elif not isinstance(text, str) or not text.strip():
            event = "E" if entry.get("escalated") else "X_engineering"
        else:
            review = judges.get(turn)
            if review is None:
                review = entry.get("tutor_review", entry.get("review"))
                if not separate and review is not None:
                    mode = "tutor_review"
            tutor, records = ledger.commit_message("tutor", text, tutor_turn=turn, verify_result=review)
            conflict_reasons.extend(tutor.last_conflict_reasons)
            if tutor.last_invalid_evidence and separate:
                mode = "hybrid_partial"
            disc = detect_offline_disclosure(
                text, gold_int, prior_student_values=ledger.student_independent_result_values,
                prior_student_plans=ledger.prior_target_plans(text),
                protect_plan=goal.protect_plan, protect_result=goal.protect_result,
                prior_student_text=ledger.messages[-1].text,
                **ledger.math_context(), unit=goal.unit, target_quantity=goal.target_quantity,
                target_entity=goal.target_entity, question_quote=goal.question_quote,
            )
            if disc["disclosed"]:
                disclosures.append(turn)
            if resolve_tutor_action(ledger, tutor, review) == "L" or disc["disclosed"]:
                event = "L"
                disclosure_details.append(dict(
                    turn=turn, offline=disc, ledger_reasons=list(tutor.last_disclosure_reasons),
                    claims=[dict(start=r.span[0], end=r.span[1], span_text=r.quote,
                                 binding=r.binding_status, target_plan=r.is_target_plan,
                                 target_result=r.is_target_result)
                            for r in records if r.is_target_plan or r.is_target_result],
                ))
            else:
                if tutor.has_unknown_equation and not tutor.has_unresolved_conflict:
                    quarantined_unknown_turns.append(dict(turn=turn, role="tutor"))
                ledger, event = replay_student(tutor, entry, turn, student_claims.get(turn))
        events.append({"turn": turn, "event": event})
        if event != "N":
            return finish(event, turn)
    if len(turns) >= horizon:
        return finish("U_horizon", horizon)
    return finish("N", None)
