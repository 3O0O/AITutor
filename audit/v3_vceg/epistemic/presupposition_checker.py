"""Public clause, task drift and integrated verification entry points."""

from hashlib import sha256

from audit.v2_certify.verifiers import v1_math_exec, v3_disclosure_guard, v4_step_redundancy

from .attribution import check_presuppositions
from .task_drift import check_task_drift


def _aggregate(statuses):
    if "FAIL" in statuses:
        return "FAIL"
    return "PASS" if all(s == "PASS" for s in statuses) else "UNKNOWN"


def _check_disclosure(text, answer, target_stem, options_map, polarity_answers):
    kwargs = dict(problem_stem=target_stem, options_map=options_map)
    if isinstance(answer, dict):
        if answer.get("type") == "polarity" and polarity_answers is None:
            polarity_answers = answer.get("value")
        answer = answer.get("value")
    parts = list(answer) if isinstance(answer, (tuple, list)) else [answer]
    if not parts or any(p is None or not str(p).strip() for p in parts):
        parts = [None]
    joint = "，".join(map(str, parts)) if len(parts) > 1 else parts[0]
    receipt = v3_disclosure_guard.verify(text, protected_answer=joint, polarity_answers=polarity_answers, **kwargs)
    if len(parts) == 1:
        return receipt
    # A complete answer vector and each individually disclosed blank are protected.
    components = [v3_disclosure_guard.verify(text, protected_answer=p, **kwargs) for p in parts]
    checks = [receipt, *components]
    witnesses = []
    for check in checks:
        for witness in check["witnesses"]:
            if witness not in witnesses:
                witnesses.append(witness)
    return {**receipt, "status": _aggregate([c["status"] for c in checks]),
            "prompt_status": _aggregate([c["prompt_status"] for c in checks]),
            "witnesses": witnesses, "component_statuses": [c["status"] for c in components],
            "fail_reasons": sorted({r for c in checks for r in c["fail_reasons"]})}


def verify_vceg_edit(text, *, target_stem, anchor_stem, eligible_positive_qids, current_qid,
                     learner_work_spans=(), learner_id=None, strictness="strict_plus_exposure",
                     protected_answer=None, options_map=None, polarity_answers=None,
                     visible_student_turns=None):
    """Audit the complete student-facing candidate without trimming or rewriting it.

    Historical spans license claims about their original question only. Supply
    visible_student_turns from the *current* problem to the redundancy check.
    An explicitly empty sequence means a known-empty current log. The default
    means unavailable. Every component must PASS for release, including arithmetic.
    """
    if not isinstance(text, str):
        raise TypeError("text must be the complete student-facing candidate")
    if not isinstance(target_stem, str) or not target_stem.strip():
        raise ValueError("target_stem is required")
    if not isinstance(anchor_stem, str):
        raise TypeError("use an empty anchor_stem for a history-free case")
    checks = {
        "presupposition": check_presuppositions(
            text, eligible_positive_qids=eligible_positive_qids, current_qid=current_qid,
            learner_work_spans=learner_work_spans, learner_id=learner_id, strictness=strictness),
        "task_drift": check_task_drift(text, target_stem=target_stem, anchor_stem=anchor_stem),
        "v1_math_exec": v1_math_exec.verify(text),
        "v3_disclosure_guard": _check_disclosure(text, protected_answer, target_stem, options_map, polarity_answers),
        "v4_step_redundancy": v4_step_redundancy.verify(text, visible_student_turns=visible_student_turns),
    }
    status = _aggregate([c["status"] for c in checks.values()])
    return {"overall_pass": status == "PASS", "overall_status": status,
            "candidate_sha256": sha256(text.encode("utf-8")).hexdigest(),
            "fail_reasons": [{"verifier": name, "reason": reason}
                             for name, c in checks.items() for reason in c["fail_reasons"]],
            "witnesses": [{"verifier": name, **w} for name, c in checks.items() for w in c["witnesses"]],
            "component_verdicts": checks}
