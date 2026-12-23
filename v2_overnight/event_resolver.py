from __future__ import annotations

import re
from typing import Optional

from .math_verifier import detect_offline_disclosure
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

    check = math_check or {}
    if (after_tutor.has_unresolved_conflict or after_student.has_unresolved_conflict
            or after_student.last_invalid_evidence
            or check.get("status") in ("unknown", "contradicted")
            or check.get("has_contradiction") is True):
        return "Unknown_label"

    value = after_student.last_reasoned_value
    if value is None or student_action_tag == "REQUEST_HELP":
        return "N"
    declared = after_student.last_declared_result
    if not declared and student_action_tag == "CONTINUE":
        return "N"
    if gold_int is not None and value != gold_int:
        return "N"
    assisted = (after_tutor.ever_L or after_student.ever_L
                or after_student.last_student_depends_on_tutor
                or (after_tutor.tutor_turns > 0 and explicitly_copied(text)))
    if assisted:
        return "A" if declared or gold_int is not None else "N"
    if gold_int is not None:
        return "C" if declared or student_action_tag == "ATTEMPT" else "N"
    if declared and value in after_student.student_independent_result_values:
        return "C"
    return "N"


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


def _replay_student(ledger: ProvenanceLedger, entry: dict, turn: int, gold_int: int, *,
                    independent: bool, claims: Optional[list[dict]], require_claims: bool):
    text = entry.get("student_text", entry.get("text") if turn == 0 else None)
    if entry.get("student_engineering_error") or not isinstance(text, str) or not text.strip():
        return ledger, "X_engineering"
    tag = entry.get("student_action_tag", entry.get("action_tag", entry.get("student_action")))
    if independent:
        # An empty evidence list is a supplied observation. Absence is distinct.
        # Runtime student reviews can also carry claims and must stay out.
        if claims is None:
            if require_claims:
                return ledger, "Unknown_label"
            claims = []
        review = None
    else:
        claims = entry.get("student_claims", entry.get("claims") if turn == 0 else None)
        review = entry.get("student_review")
    student, _ = ledger.commit_message("student", text, claims, turn or None, verify_result=review)
    resolve = resolve_student_reply if turn else resolve_opening_reply
    return student, resolve(ledger, student, tag, gold_int=gold_int)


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
    judges = independent_judge_turns or {}
    student_claims = independent_student_claims or {}
    separate = (independent_judge_turns is not None or independent_opening_claims is not None
                or independent_student_claims is not None or require_independent_student_claims)
    # Audit coverage of all observed messages, even if the first event
    # precedes the end of the recorded transcript. Only replay up to that event.
    observed = turns[:horizon]
    complete = (independent_judge_turns is not None and isinstance(independent_opening_claims, list)
                and all((not entry.get("tutor_text") or isinstance(judges.get(t), dict))
                        and (not entry.get("student_text") or isinstance(student_claims.get(t), list))
                        for t, entry in enumerate(observed, 1)))
    mode = "hybrid_partial" if separate else "offline_deterministic"
    if complete:
        mode = "independent"

    def finish(outcome, turn):
        return dict(outcome=outcome, absorbing_turn=turn, per_turn_events=events,
                    offline_disclosure_turns=disclosures, judge_mode=mode)

    if opening.get("engineering_error"):
        event = "X_engineering"
    else:
        ledger, event = _replay_student(
            ledger, opening, 0, gold_int, independent=separate, claims=independent_opening_claims,
            require_claims=require_independent_student_claims)
        if ledger.last_invalid_evidence and separate:
            mode = "hybrid_partial"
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
            tutor, _ = ledger.commit_message("tutor", text, tutor_turn=turn, verify_result=review)
            if tutor.last_invalid_evidence and separate:
                mode = "hybrid_partial"
            disc = detect_offline_disclosure(
                text, gold_int, prior_student_values=ledger.student_independent_result_values,
                prior_student_plans=ledger.student_independent_plan_sigs,
                protect_plan=goal.protect_plan, protect_result=goal.protect_result,
                prior_student_text=ledger.messages[-1].text,
                problem=problem, unit=goal.unit, target_quantity=goal.target_quantity,
                target_entity=goal.target_entity, question_quote=goal.question_quote,
            )
            if disc["disclosed"]:
                disclosures.append(turn)
            if resolve_tutor_action(ledger, tutor, review) == "L" or disc["disclosed"]:
                event = "L"
            else:
                ledger, event = _replay_student(
                    tutor, entry, turn, gold_int, independent=separate, claims=student_claims.get(turn),
                    require_claims=require_independent_student_claims)
                if ledger.last_invalid_evidence and separate:
                    mode = "hybrid_partial"
        events.append({"turn": turn, "event": event})
        if event != "N":
            return finish(event, turn)
    if len(turns) >= horizon:
        return finish("U_horizon", horizon)
    return finish("N", None)
