"""Deterministic audit receipt for the four acceptance checks.

Callers pass the private solver's protected output and *visible* learner
evidence. None represents unavailable evidence. Empty sequences represent
known empty logs. A certificate requires four PASS results. UNKNOWN abstains
from certification and never contributes a failure reason.
"""

from . import v1_math_exec, v2_epistemic_attr, v3_disclosure_guard, v4_step_redundancy


def verify_candidate(text: str, *, protected_answer=None, problem_stem: str = "",
                     options_map=None, polarity_answers=None, eligible_positive_qids=None,
                     current_qid=None, learner_id=None, learner_work_spans=None,
                     visible_student_turns=None) -> dict:
    """Verify one public tutor utterance. The return value is JSON-serializable."""
    if not isinstance(text, str):
        raise TypeError("text must be a tutor utterance")
    checks = {
        "v1_math_exec": v1_math_exec.verify(text),
        "v2_epistemic_attr": v2_epistemic_attr.verify(
            text, eligible_positive_qids=eligible_positive_qids, current_qid=current_qid,
            learner_id=learner_id, learner_work_spans=learner_work_spans),
        "v3_disclosure_guard": v3_disclosure_guard.verify(
            text, protected_answer=protected_answer, problem_stem=problem_stem,
            options_map=options_map, polarity_answers=polarity_answers),
        "v4_step_redundancy": v4_step_redundancy.verify(text, visible_student_turns=visible_student_turns),
    }
    statuses = [result["status"] for result in checks.values()]
    overall = "FAIL" if "FAIL" in statuses else "UNKNOWN" if "UNKNOWN" in statuses else "PASS"
    return {
        "overall_pass": overall == "PASS",
        "overall_status": overall,
        "verifiers": checks,
        "witnesses": [{"verifier": name, **w} for name, result in checks.items() for w in result["witnesses"]],
        "fail_reasons": [{"verifier": name, "reason": reason}
                         for name, result in checks.items() for reason in result["fail_reasons"]],
    }
