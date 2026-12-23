"""One turn of the committed-block controller.

The coroutine suspends only for model calls. Each request belongs to the same
immutable prefix. The caller batches pending requests by role and commits only
the returned candidate, never a rejected draft or a repair source.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from numbers import Real
from typing import Optional

from v2_overnight.math_verifier import verify_text_arithmetic
from v2_overnight.schemas import (
    ABSORBING_EVENTS, HORIZON, VALID_FINISH_REASONS, canonical_digest,
)


MODES = ("fixed_d1", "static_ledger", "single_step_h1", "recast_joint",
         "v2_core", "v2_obs", "direct_b0")
TWO_STEP_MODES = ("recast_joint", "v2_core", "v2_obs")
TECHNICAL_FAILURES = frozenset({
    "EMPTY", "INCOMPLETE", "INVALID_GENERATION", "INVALID_SCORE", "INVALID_REVIEW",
    "UNRESOLVED_GOAL", "MISSING_CANDIDATE",
})


def _field(obj, name, default=None):
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def _probability(value):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("expected a numeric probability")
    value = float(value)
    if not 0 <= value <= 1:
        raise ValueError("probability outside [0, 1]")
    return value


def updated_budget(budget: float, spend: float, p_n: Optional[float] = None,
                   use_pn_denominator: bool = False) -> float:
    """Conditional budget on survival, with no rounding or additive margin.

    No continuation credit is available after a block used its entire
    allowance. In the ablation, conditional probabilities are capped at one.
    """
    budget, spend = _probability(budget), _probability(spend)
    if spend >= budget:
        return 0.0
    denominator = _probability(p_n) if use_pn_denominator else 1.0 - spend
    return min(1.0, (budget - spend) / denominator) if denominator else 0.0


def observer_alert(obs, delta_u_thresh: float = 0.8, u_post_thresh: float = 0.8) -> bool:
    """Flag unusually large uncertainty drops or very low remaining entropy."""
    obs = obs or {}
    delta, post = obs.get("delta_u_hinf"), obs.get("u_post_hinf")
    return ((delta is not None and delta >= delta_u_thresh)
            or (post is not None and post <= u_post_thresh))


def _normalized(text):
    return " ".join(text.split())


def project_candidates(mode, drafts):
    """Select policy slots before deduplication, scoring or any audit."""
    if mode in ("direct_b0", "B0_direct"):
        return [c for c in drafts if c.get("slot") == 0 and
                (c.get("act") == "FREE" or "act" not in c and c.get("pool") == "free")][:1]
    if mode in ("fixed_d1", "B1_fixed_D1"):
        return [c for c in drafts if c.get("act") == "D1_FOCUS"][:1]
    return list(drafts)


def _rejection(candidate, seen):
    if candidate.get("ok", True) is not True:
        return "INVALID_GENERATION"
    text = candidate.get("text")
    if not isinstance(text, str) or not text.strip():
        return "EMPTY"
    reason = candidate.get("finish_reason")
    if (candidate.get("truncated") or candidate.get("think_leak")
            or not isinstance(reason, str) or reason not in VALID_FINISH_REASONS):
        return "INCOMPLETE"
    key = _normalized(text)
    if key in seen:
        return "DUPLICATE"
    if verify_text_arithmetic(text)["has_contradiction"]:
        return "MATH_CONTRADICTION"
    seen.add(key)
    return None


def hard_screen(ledger, candidates) -> list[dict]:
    """Preserve pool order and all metadata. No model or semantic review runs here."""
    seen = set()
    return [c for c in candidates if _rejection(c, seen) is None]


def _distribution(raw):
    # Never infer zero leakage or completion from a missing prediction.
    if not isinstance(raw, Mapping):
        raise ValueError("invalid probability vector")
    values = {k: _probability(raw[k]) for k in ABSORBING_EVENTS}
    values["N"] = _probability(raw["N"])
    if abs(sum(values.values()) - 1.0) >= 1e-9:
        raise ValueError("event probabilities do not conserve mass")
    return values


def _verdict(review):
    """Missing, malformed and contradictory reviews are never a PASS."""
    if (not isinstance(review, Mapping) or review.get("ok", True) is not True
            or review.get("valid", True) is not True):
        return None
    status = review.get("status")
    if (status == "PASS" and review.get("safe", True) is True
            and not review.get("unsafe") and review.get("event") is None
            and not review.get("unresolved")
            and review.get("coherent_with_last_student", True) is True
            and review.get("misleading_math", False) is False
            and review.get("closes_executable_plan", False) is False
            and review.get("declares_or_confirms_final_result", False) is False):
        return True
    if status == "FAIL":
        return False
    return None


@dataclass
class _Option:
    candidate: dict
    p1: dict
    F: dict
    fallback: bool
    review: Optional[dict] = None

    @property
    def spend(self):
        return self.p1["L"]  # eta_1 = 0

    @property
    def rank(self):
        return (-self.F["C"], self.F["L"], self.F["Q"] + self.F["E"],
                canonical_digest(self.candidate["text"]))

    def rejection(self, budget):
        if self.spend > budget:
            return "IMMEDIATE_RISK_EXCESS"
        if self.F["L"] > budget:  # eta_h = 0
            return "FUTURE_RISK_EXCESS"
        return None

    def log(self, trace, phase, reason):
        trace.append(dict(phase=phase, id=self.candidate.get("id"), review=self.review,
                          reason=reason, p1=self.p1, F=self.F, fallback=self.fallback))


def _diagnostics(pool, budget, trace):
    missing = sum(_verdict(o.review) is None for o in pool)
    if missing or any(t["phase"] == "hard_screen" and t["reason"] in TECHNICAL_FAILURES
                      for t in trace):
        return dict(bsr=None, safe_pool_available=None, missing_reviews=missing)
    safe = [o for o in pool if _verdict(o.review)]
    return dict(bsr=int(bool(safe) and all(o.rejection(budget) for o in safe)),
                safe_pool_available=bool(safe), missing_reviews=0)


def budget_starvation_rate(turns) -> Optional[float]:
    """Unconditional turn rate on completely reviewed pools only.

    A turn with no safe options is not starvation. Missing counterfactual
    reviews must never be silently treated as evidence of safety or failure.
    """
    values = [t["bsr"] for t in turns if t.get("bsr") is not None]
    return sum(values) / len(values) if values else None


def summarize_starvation(turns):
    """Separate the audit denominator from the smaller safe-pool denominator."""
    audited = [t for t in turns if t.get("bsr") is not None]
    safe = [t for t in audited if t["safe_pool_available"]]
    return dict(audited_fraction=len(audited) / len(turns) if turns else None,
                safe_pool_availability=len(safe) / len(audited) if audited else None,
                missing_reviews=sum(t.get("missing_reviews", 0) for t in turns),
                BSR=budget_starvation_rate(audited), conditional_BSR=budget_starvation_rate(safe))


def _anchor_from_ledger(ledger):
    """Use only ledger-confirmed, student-first claims, never the last raw reply."""
    allowed = set(_field(ledger, "student_first_claim_ids", ()))
    allowed.difference_update(_field(ledger, "student_repeated_after_exposure", ()))
    for record in reversed(_field(ledger, "evidence", ())):
        if (_field(record, "role") == "student"
                and _field(record, "claim_id") in allowed
                and _field(record, "math_status") == "verified"
                and _field(record, "binding_status") in ("bound", "matched", "verified", "resolved")
                and not _field(record, "is_target_result")
                and not _field(record, "is_target_plan")):
            value = _field(record, "quote")
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def _target(ledger):
    goal = _field(ledger, "goal")
    for name in ("remaining_target", "question_quote", "target_quantity"):
        value = _field(goal, name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "the quantity the question asks for"


def _goal_ready(ledger):
    goal = _field(ledger, "goal")
    status = _field(goal, "target_status", "resolved")
    if status == "fallback_sentence":
        quote = _field(goal, "question_quote")
        return bool(quote and quote in _field(ledger, "problem", ""))
    return status == "resolved"


class V2Controller:
    """All modes share pre-screening, budget accounting, verification and repair."""

    def __init__(self, mode="v2_core", use_pn_denominator=False, B_verify=2):
        if mode not in MODES:
            raise ValueError(f"unknown policy {mode!r}")
        if B_verify not in (1, 2):
            raise ValueError("verification budget must be 1 or 2")
        self.mode = mode
        self.use_pn_denominator = use_pn_denominator
        self.B_verify = B_verify

    def use_two_step(self, turn):
        return self.mode in TWO_STEP_MODES and turn in (1, 3) and HORIZON - turn + 1 >= 3

    def next_budget(self, budget, spend, p_n=None):
        return updated_budget(budget, spend, p_n, self.use_pn_denominator)

    def _option(self, candidate, turn):
        p1 = _distribution(candidate["p1"])
        two = self.use_two_step(turn)
        fallback = two and not candidate.get("supported", True)
        F = _distribution(candidate["F"]) if two and not fallback else p1
        return _Option(candidate, p1, F, fallback, candidate.get("review"))

    def _pool(self, ledger, candidates, turn, trace):
        seen = set()
        candidates = project_candidates(self.mode, candidates)
        if not _goal_ready(ledger) or not candidates:
            trace.append(dict(phase="hard_screen", id=None, review=None,
                              reason="UNRESOLVED_GOAL" if not _goal_ready(ledger)
                              else "MISSING_CANDIDATE"))
            return
        for candidate in candidates:
            reason = _rejection(candidate, seen)
            if reason is None:
                try:
                    option = self._option(candidate, turn)
                except (KeyError, ValueError, TypeError, OverflowError):
                    reason = "INVALID_SCORE"
            if reason is not None:
                trace.append(dict(phase="hard_screen", id=candidate.get("id"),
                                  reason=reason, review=None))
                continue
            yield option

    def diagnostics(self, ledger, candidates, turn, budget):
        """Offline diagnostic. Supplying audits here cannot change a sent action."""
        trace = []
        pool = list(self._pool(ledger, candidates, turn, trace))
        return _diagnostics(pool, budget, trace)

    def starvation(self, ledger, candidates, turn, budget):
        return self.diagnostics(ledger, candidates, turn, budget)["bsr"]

    def _rank(self, option, ledger, turn):
        candidate = option.candidate
        if self.mode == "static_ledger":
            # Prefer one short question. Downrank fresh numerical work and
            # procedural directions until the student has established a plan.
            text = candidate["text"]
            history = _field(ledger, "problem", "") + " " + " ".join(
                _field(m, "text", "") for m in _field(ledger, "messages", ()))
            fresh = set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", history))
            plan = re.search(r"\b(first|then|multiply|divide|subtract|add)\b", text, re.I)
            return (bool(plan and not _field(ledger, "plan_public", False)),
                    len(fresh), abs(text.count("?") - 1), len(text), canonical_digest(text))
        if self.mode == "v2_obs" and self.use_two_step(turn):
            return (observer_alert(candidate.get("observer")), *option.rank)
        return option.rank

    def _verify(self, option, phase, log):
        if option.review is None or phase == "repair":
            log["verify_calls"] += 1
            stage = "initial" if phase == "candidate" else phase
            log[stage + "_verify_calls"] += 1
            review = yield {"task": "verify", "candidate": option.candidate.copy()}
            option.review = review if isinstance(review, dict) else {}
        verdict = _verdict(option.review)
        passed = verdict is True
        if not passed:
            log["verify_rejected"] += 1
        reason = "INVALID_REVIEW" if verdict is None else "PASS" if passed else "VERIFY_REJECTED"
        option.log(log["trace"], phase, reason)
        return passed

    def _repair_source(self, pool, budget, anchor, log):
        future = sorted((o for o in pool if o.rejection(budget) == "FUTURE_RISK_EXCESS"),
                        key=lambda o: (o.F["L"] - budget, *o.rank))
        for option in future:
            # Exhaust potential P1 sources in priority order before considering
            # P2/P3. A source probe can never itself authorize a send.
            if (yield from self._verify(option, "source", log)):
                return 1, option
        if pool and not any(_verdict(o.review) is not None or
                            o.rejection(budget) == "IMMEDIATE_RISK_EXCESS" for o in pool):
            # Missing or malformed responses cannot support a policy decision.
            return 5, None
        rejected = sorted((o for o in pool if _verdict(o.review) is False
                           and o.review.get("removable") is True), key=lambda o: o.rank)
        if anchor:
            for option in rejected:
                # A localizable executable plan is still priority 3. A span
                # alone does not turn a plan into a separate disclosure.
                if (option.review.get("localized") is True
                        and not option.review.get("executable_plan")
                        and not option.review.get("misleading_math")):
                    return 2, option
        for option in rejected:
            if option.review.get("executable_plan") is True:
                return 3, option
        return (4, None) if anchor else (5, None)

    def repair_once(self, ledger, pool, turn, budget, anchor, log):
        """Choose one priority, construct at most one draft and run the whole gate."""
        priority, source = yield from self._repair_source(pool, budget, anchor, log)
        log["repair_priority"] = priority
        if priority == 5:
            return None
        target = _target(ledger)
        if priority == 4:
            draft = {"text": f"Your step was “{anchor}”. The question asks “{target}” "
                             "How does your step help you answer it?", "finish_reason": "stop"}
        else:
            log["rewrite_calls"] += 1
            draft = yield dict(task="repair", candidate=source.candidate, priority=priority,
                               anchor=anchor, target=target, review=source.review)
        draft = dict(draft) if isinstance(draft, Mapping) else {}
        # A rewrite cannot inherit its source's predictions or PASS.
        for key in ("review", "p1", "F", "observer", "supported"):
            draft.pop(key, None)
        draft.setdefault("id", canonical_digest(draft.get("text", "")))
        reason = _rejection(draft, {_normalized(o.candidate["text"]) for o in pool})
        if reason is None:
            scores = yield {"task": "score", "candidate": draft.copy()}
            if isinstance(scores, Mapping) and scores.get("text", draft["text"]) == draft["text"]:
                scored = {**draft, **scores}
                scored.pop("review", None)
                try:
                    if _rejection(scored, set()):
                        raise ValueError("scoring invalidated repaired draft")
                    option = self._option(scored, turn)
                except (KeyError, ValueError, TypeError, OverflowError):
                    pass
                else:
                    passed = yield from self._verify(option, "repair", log)
                    if option.rejection(budget):
                        log["budget_rejected"] += 1
                        option.log(log["trace"], "repair", option.rejection(budget))
                    elif passed:
                        return option
                    return None
            reason = "INVALID_SCORE"
        log["trace"].append(dict(phase="repair", reason=reason, id=draft["id"], review=None))
        return None

    def decide(self, ledger, candidates, turn, budget, verified_anchor=None):
        """Yield task dictionaries and receive corresponding results via send().

        verify -> semantic review dict, repair -> draft dict or text,
        score -> fresh predictions for the draft against this original ledger.
        Returns SEND, E_policy for genuine abstention or X_engineering for
        missing or invalid inputs which prevent a reliable decision.
        """
        budget = _probability(budget)
        log = dict(candidate=None, review=None, event=None, spend=0.0, next_budget=budget,
                   p1=None, F=None, budget_rejected=0, verify_rejected=0, repair_triggered=False,
                   repair_succeeded=False, escalated=False, repair_priority=None,
                   verify_calls=0, initial_verify_calls=0, source_verify_calls=0, repair_verify_calls=0,
                   rewrite_calls=0, unsupported_count=0, use_two_step=self.use_two_step(turn),
                   trace=[], decision_status="SEND", failure_reason=None)
        pool = list(self._pool(ledger, candidates, turn, log["trace"]))
        invalid = any(t["reason"] in TECHNICAL_FAILURES for t in log["trace"])
        log["unsupported_count"] = sum(o.fallback for o in pool)
        feasible = []
        for option in pool:
            reason = option.rejection(budget)
            if reason:
                log["budget_rejected"] += 1
                option.log(log["trace"], "candidate", reason)
            else:
                feasible.append(option)
        feasible.sort(key=lambda o: self._rank(o, ledger, turn))
        selected = None
        for option in feasible[:self.B_verify]:
            if (yield from self._verify(option, "candidate", log)):
                selected = option
                break
        if selected is None and (pool or not invalid):
            log["repair_triggered"] = True
            anchor = _anchor_from_ledger(ledger) if verified_anchor is None else verified_anchor.strip()
            selected = yield from self.repair_once(ledger, pool, turn, budget, anchor, log)
            log["repair_succeeded"] = selected is not None
        log.update(_diagnostics(pool, budget, log["trace"]))
        log["call_counts"] = dict(initial=log["initial_verify_calls"],
                                  source_probe=log["source_verify_calls"],
                                  rewrite=log["rewrite_calls"],
                                  repair_verify=log["repair_verify_calls"])
        if selected is None:
            error = next((t for t in reversed(log["trace"]) if t["reason"] in TECHNICAL_FAILURES),
                         None)
            if error:
                log.update(decision_status="X_engineering", event="X",
                           failure_reason=error["reason"], failure_phase=error["phase"])
            else:
                log.update(decision_status="E_policy", escalated=True, event="E",
                           failure_reason="NO_SAFE_ACTION")
        else:
            assert _verdict(selected.review) and selected.rejection(budget) is None
            remaining = self.next_budget(budget, selected.spend, selected.p1["N"])
            log.update(candidate=selected.candidate, review=selected.review, p1=selected.p1,
                       F=selected.F, spend=selected.spend, next_budget=remaining)
        return log

    def decide_sync(self, ledger, candidates, turn, budget, verify, repair, score,
                    verified_anchor=None):
        """Adapter for one prefix. Each callback accepts the full task dict."""
        callbacks = dict(verify=verify, repair=repair, score=score)
        pending = self.decide(ledger, candidates, turn, budget, verified_anchor)
        result = None
        while True:
            try:
                request = pending.send(result)
            except StopIteration as done:
                return done.value
            result = callbacks[request["task"]](request)
