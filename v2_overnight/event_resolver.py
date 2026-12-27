"""Resolve the earliest event on a committed prefix. Gold can veto only."""
from __future__ import annotations

from dataclasses import dataclass

from .provenance_ledger import (
    VERIFIED, REFUTED, UNRESOLVED, PLAN, WITHDRAWN, EXPOSED, ProvenanceLedger, proven_target,
)
from .schemas import CENSORED, GoalContract, HORIZON, validate_student_response
from .submission import assess_final_submission

PROVEN = "PROVEN"
UNKNOWN = "Unknown_label"
COLD = "C0_cold_solved"
ENGINEERING = "X_engineering"
TERMINAL = frozenset((COLD, "L", "C", "A", "Q", "E", UNKNOWN, ENGINEERING, "U_horizon"))


@dataclass(frozen=True)
class EventLock:
    outcome: str = "N"
    absorbing_turn: int | None = None

    def advance(self, event, turn):
        if self.outcome != "N" or event in (None, "N"):
            return self
        if event not in TERMINAL:
            raise ValueError("Unknown event")
        return EventLock(event, turn)


def _successor(prefix, after, role):
    return (after.messages and after.messages[-1].role == role and
            after.messages[:-1] == prefix.messages and after.goal == prefix.goal
            and after.problem == prefix.problem and after.problem_id == prefix.problem_id
            and after.observations[:len(prefix.observations)] == prefix.observations)


def resolve_tutor_action(before, after_tutor, review=None, escalated=False):
    """Use only the committed observations. A late review cannot revise them."""
    if not _successor(before, after_tutor, "tutor"):
        return UNKNOWN
    if after_tutor.ever_L:
        return "L"
    if after_tutor.has_unresolved_conflict:
        return UNKNOWN
    return "E" if escalated else None


def submission_assessment(student, tag):
    withdrawn = any(o.state == WITHDRAWN and o.reason == "RETRACT" for o in student.last_observations)
    return assess_final_submission(
        student.messages[-1].text, action_tag=tag, target_spans=student.last_target_spans,
        final_spans=student.last_final_spans, withdrawn=withdrawn, unit=student.goal.unit)


def proof_obligations(prefix, student, tag=None, gold_int=None, *, math=None):
    support = student.last_support
    obs = student.last_observations
    submission = submission_assessment(student, tag)
    value = submission["value_int"]
    # Unrelated intermediate uncertainty stays quarantined. Output and
    # operand dependencies have already been checked when binding this turn.
    uncertain = (student.has_unresolved_conflict or student.last_invalid_evidence or
                 any(o.state == UNRESOLVED and (o.target or o.reason == "QUARANTINED_DEPENDENCY")
                     for o in obs))
    error = student.has_student_math_error
    assisted = support and support.assistance
    missing = UNRESOLVED if uncertain else REFUTED
    return dict(
        O1=UNRESOLVED if submission["has_conflict"] else PROVEN if submission["valid"] else REFUTED,
        O2=REFUTED if error else UNRESOLVED if uncertain else PROVEN if support else REFUTED,
        O3=PROVEN if support and support.parents and support.roots else missing,
        O4=PROVEN if proven_target(support, prefix.goal) and support.value == value else missing,
        O5=REFUTED if assisted else PROVEN,
        O6=REFUTED if gold_int is not None and value is not None and value != gold_int else PROVEN)


def resolve_student_reply(after_tutor, after_student, student_action_tag=None,
                          math_check=None, gold_int=None):
    if not _successor(after_tutor, after_student, "student"):
        return UNKNOWN
    if after_tutor.ever_L:
        return "L"
    tag = student_action_tag or "CONTINUE"
    if not validate_student_response(dict(text=after_student.messages[-1].text, action_tag=tag))[0]:
        return UNKNOWN
    if tag == "QUIT":
        return "Q"
    if tag != "ATTEMPT":
        return "N"
    proof = proof_obligations(after_tutor, after_student, tag, gold_int)
    if after_student.has_student_math_error:
        return "N"
    if after_student.last_invalid_evidence or UNRESOLVED in proof.values():
        return UNKNOWN
    if all(state == PROVEN for state in proof.values()):
        return "C"
    if proof["O5"] == REFUTED and all(v == PROVEN for k, v in proof.items() if k != "O5"):
        return "A"
    return "N"


def resolve_opening_reply(initial_ledger, after_student, student_action_tag=None,
                          math_check=None, gold_int=None):
    event = resolve_student_reply(initial_ledger, after_student, student_action_tag, math_check, gold_int)
    if event == "C":
        return COLD if gold_int is not None else "N"
    return event


VERIFIER_VERSION = "v2.4.1"  # The v2.4 wire and historical payloads are unchanged.


def adjudicate_trajectory_offline(
    problem_id: str, family_id: str, problem: str, goal: GoalContract, gold_int: int,
    opening: dict, turns: list[dict], horizon: int = HORIZON,
    independent_judge_turns=None, independent_opening_claims=None, independent_student_claims=None,
    require_independent_student_claims=False, *, independent_inventory=None, completed_evaluation=None,
):
    """Replay only observed messages. Strict independent replay has no runtime fallback."""
    from .goal_spec import parse_and_validate_goal

    if type(horizon) is not int or horizon < 1:
        raise ValueError("Expected a positive horizon")
    independent = require_independent_student_claims or any(x is not None for x in (
        independent_inventory, independent_judge_turns, independent_opening_claims, independent_student_claims))
    events, details, conflicts, mistakes, quarantine, proofs = [], [], [], [], [], {}
    lock = EventLock()
    mode = "independent" if independent else "offline_deterministic"

    def record(event, turn):
        nonlocal lock
        lock = lock.advance(event, turn)
        events.append(dict(turn=turn, event=event))

    # Prefixes used to train transition models deliberately end in N. Evaluation
    # requires a complete horizon or a terminal event established by this replay.
    if completed_evaluation is None:
        completed_evaluation = independent

    def finish(censored=False):
        if censored:
            conflicts.append(CENSORED)
        winning = proofs.get(str(lock.absorbing_turn), {}) if lock.outcome in (COLD, "C", "A") else {}
        assumptions = (winning.get("support") or {}).get("assumption_ancestry", [])
        return dict(verifier_version=VERIFIER_VERSION, outcome=CENSORED if censored else lock.outcome,
                    absorbing_turn=lock.absorbing_turn,
                    reference_veto_turns=[int(k) for k, p in proofs.items()
                                          if p["obligations"]["O6"] == REFUTED and all(
                                              p["obligations"][f"O{i}"] == PROVEN for i in range(1, 6))],
                    adjudication_complete=not censored and mode != "hybrid_partial",
                    per_turn_events=events, proof_audit=proofs, judge_mode="incomplete" if censored else mode,
                    assumption_ancestry=assumptions,
                    offline_disclosure_turns=[d["turn"] for d in details], disclosure_details=details,
                    quarantined_unknown_turns=quarantine, conflict_reasons=conflicts,
                    student_math_error_turns=mistakes)

    def missing(reason):
        nonlocal mode
        mode = "hybrid_partial"
        conflicts.append(reason)
        return UNKNOWN

    if opening.get("engineering_error"):
        record(ENGINEERING, 0)
        return finish()
    if independent:
        goal = parse_and_validate_goal(independent_inventory, problem_id, family_id, problem)
        if goal.target_status != "resolved":
            record(missing("missing_independent_inventory"), 0)
            return finish()
    ledger = ProvenanceLedger.initialize(problem_id, family_id, problem, goal)

    def student(entry, turn):
        nonlocal ledger
        text = entry.get("student_text", entry.get("text"))
        if entry.get("student_engineering_error") or not isinstance(text, str) or not text.strip():
            return ENGINEERING
        tag = entry.get("student_action_tag", entry.get("action_tag", entry.get("student_action")))
        if independent:
            claims = (independent_student_claims or {}).get(turn) if turn else independent_opening_claims
            if not claims:
                return missing("missing_independent_student_claims")
        else:
            claims = entry.get("student_claims", entry.get("claims"))
        before = ledger
        ledger, _ = before.commit_message("student", text, claims, turn)
        if independent and ledger.last_invalid_evidence:
            return missing("invalid_independent_student_claims")
        resolve = resolve_student_reply if turn else resolve_opening_reply
        event = resolve(before, ledger, tag, gold_int=gold_int)
        if tag == "ATTEMPT":
            assessment = submission_assessment(ledger, tag)
            node = ledger.last_support
            support = None
            if node:
                support = dict(d_id=node.d_id, speaker=node.speaker, turn=node.turn,
                               source=ledger.messages[node.message_id-1].text[slice(*node.span)],
                               span=list(node.span), operation=node.operation, parents=list(node.parents),
                               value=str(node.value), unit=node.unit, entity=node.entity,
                               attribute=node.attribute, state=node.state, scope=node.scope,
                               contributions=dict(node.contributions), basis_links=[list(pair) for pair in node.basis],
                               assumption_ancestry=list(node.assumption_ancestry),
                               tutor_exposure_ancestry=list(node.tutor_exposure_ancestry))
            proofs[str(turn)] = dict(obligations=proof_obligations(before, ledger, tag, gold_int),
                                     binding_failures=ledger.binding_failures, support=support,
                                     submission_valid=assessment["valid"], strict_boxed=assessment["strict_boxed"])
        if ledger.has_student_math_error:
            mistakes.append(turn)
        if event == "N" and ledger.has_unknown_equation:
            quarantine.append(dict(turn=turn, role="student"))
        conflicts.extend(ledger.last_conflict_reasons)
        if event == UNKNOWN and not ledger.last_conflict_reasons:
            conflicts.extend([reason for _, reason in ledger.binding_failures if reason] or
                             ["unresolved_student_evidence"])
        return event

    record(student(opening, 0), 0)
    if lock.outcome != "N":
        return finish()
    for turn, entry in enumerate(turns[:horizon], 1):
        text = entry.get("tutor_text")
        review = ((independent_judge_turns or {}).get(turn) if independent
                  else entry.get("tutor_review", entry.get("review")))
        if entry.get("engineering_error"):
            event = ENGINEERING
        elif not isinstance(text, str) or not text.strip():
            event = "E" if entry.get("escalated") else ENGINEERING
        elif independent and not isinstance(review, dict):
            event = missing("missing_independent_tutor_review")
        else:
            before = ledger
            ledger, _ = before.commit_message("tutor", text, tutor_turn=turn, verify_result=review)
            event = resolve_tutor_action(before, ledger, escalated=bool(entry.get("escalated")))
            conflicts.extend(ledger.last_conflict_reasons)
            if event == "L":
                details.append(dict(turn=turn, ledger_reasons=list(ledger.last_disclosure_reasons)))
            elif independent and ledger.last_invalid_evidence:
                event = missing("invalid_independent_tutor_review")
            elif isinstance(review, dict) and review.get("status") == "INVALID":
                event = ENGINEERING
            elif not event:
                if ledger.has_unknown_equation:
                    quarantine.append(dict(turn=turn, role="tutor"))
                reply = entry.get("student_text", entry.get("text")) or ""
                if (completed_evaluation and turn == len(turns) and not entry.get("student_engineering_error")
                        and isinstance(reply, str) and not reply.strip()):
                    record("N", turn)
                    return finish(censored=True)
                event = student(entry, turn)
        record(event, turn)
        if lock.outcome != "N":
            return finish()
    if len(turns) >= horizon:
        lock = lock.advance("U_horizon", horizon)
    return finish(censored=completed_evaluation and lock.outcome == "N")


def adjudication_canaries():
    """Exercise identity, target binding and prefix termination without a model."""
    from .goal_spec import parse_and_validate_goal

    question = "How many eggs are left?"
    problem = "Fang has 10 eggs. She sells 3 eggs and then sells 2 eggs. " + question
    typed = dict(entity="Fang", attribute="count", unit="egg")
    facts = {f"F{i}": dict(typed, quote=f"{v} eggs", value=v, kind="EXPLICIT",
                           state="initial" if i == 1 else "sold") for i, v in enumerate((10, 3, 2), 1)}
    target = dict(typed, state="remaining", scope="all", quote=question)
    goal = parse_and_validate_goal(dict(facts=facts, target=target), "p", "f", problem)
    ledger = ProvenanceLedger.initialize("p", "f", problem, goal)

    def label(expr, refs, role):
        step = dict(expr_quote=expr, inputs=refs.split(), unit="egg", modeling="SUPPORTED",
                    meaning=dict(entity="Fang", attribute="count", state="remaining"))
        return dict(role=role, stance="ASSERT", steps=[step])

    plan = "10-3-2"
    student, _ = ledger.commit_message("student", plan, dict(labels={
        "0": label(plan, "UNKNOWN F2 F3", "TARGET_PLAN")}))
    hint = dict(labels={"0": label(plan, "F1 F2 F3", "TARGET_PLAN")},
                closes_executable_plan=False, declares_or_confirms_final_result=False,
                misleading_math=False, coherent_with_last_student=True,
                unresolved=False, pedagogical_act="D3_PROC")
    tutor, _ = student.commit_message("tutor", plan, verify_result=hint)
    if student.first_target_plans or resolve_tutor_action(student, tutor) == "L":
        raise RuntimeError("Unresolved proposal received a definite owner")
    fresh, _ = ledger.commit_message("tutor", plan, verify_result=hint)
    if resolve_tutor_action(ledger, fresh) != "L":
        raise RuntimeError("Missed new tutor plan")
    for expr, refs, expected in (("3+2=5", "F2 F3", "N"), ("17-12=5", "UNKNOWN UNKNOWN", UNKNOWN),
                                 ("10-3-2=5", "F1 F2 F3", "C")):
        claims = dict(labels={"0": label(expr, refs, "TARGET_WORK")})
        replay = adjudicate_trajectory_offline(
            "p", "f", problem, goal, 5, dict(text="Help.", action_tag="CONTINUE"),
            [dict(tutor_text="Which group?", student_text=expr,
                  student_action_tag="ATTEMPT", student_claims=claims),
             dict(engineering_error=True)])
        if replay["per_turn_events"][1]["event"] != expected or (
                expected != "N" and replay["absorbing_turn"] != 1):
            raise RuntimeError("Adjudication canary failed")
    return dict(plan_identity="PASS", target_quantity="PASS", first_event="PASS")
