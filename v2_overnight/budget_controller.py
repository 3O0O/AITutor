"""One turn of the committed-block controller.

The coroutine suspends only for model calls. Each request belongs to the same
immutable prefix. The caller batches pending requests by role and commits only
the returned candidate, never a rejected draft or a repair source.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from itertools import groupby
from numbers import Real
from typing import Optional

from v2_overnight.math_verifier import (
    extract_unevaluated_operations, final_declaration_values, grounded_numbers, verify_text_arithmetic,
)
from v2_overnight.provenance_ledger import explicitly_copied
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


def verification_probability(candidate):
    """The first-PASS stopping rule uses acceptance, independent of risk debit."""
    key = "p_verify_pass" if "p_verify_pass" in candidate else "p_pass"
    return _probability(candidate.get(key, 1.0))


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


def verification_order(items, budget, score):
    """Choose at most budget checks, assuming fixed independent pass probabilities.

    score(item) supplies (alert, p_verify_pass, completion, risk tie-breakers). Within
    each alert tier, swapping i before j gains p_i*p_j*(C_i-C_j). Thus the
    best subset is a subsequence of decreasing C. Optimize that subsequence
    in O(n log n + n*budget) time without reading any review.
    """
    ranked = [(item, *score(item)) for item in items]
    ranked.sort(key=lambda row: (row[1], -row[3], row[4]))
    order = []
    for _, tier in groupby(ranked, key=lambda row: row[1]):
        # The observer policy exhausts non-alerts before inspecting alerts.
        group = list(tier)
        if len(group) <= budget:
            order.extend(row[0] for row in group)
            budget -= len(group)
            if not budget:
                break
            continue
        # V[b] is the best expected completion of b checks in the suffix.
        # Keep the corresponding list as immutable (tie, item, tail) links.
        values = [0.] * (budget + 1)
        choices = [None] * (budget + 1)
        for seen, (item, _, p, completion, tie) in enumerate(reversed(group), 1):
            for b in range(min(budget, seen), 0, -1):
                take = p * completion + (1 - p) * values[b - 1]
                if (choices[b] is None or take > values[b]
                        or take == values[b] and tie < choices[b][0]):
                    values[b] = take
                    choices[b] = (tie, item, choices[b - 1])
        choice = choices[budget]
        while choice is not None:
            _, item, choice = choice
            order.append(item)
        break
    return order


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


def _rejection(ledger, candidate, seen):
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
    assess = _field(ledger, "assess_arithmetic")
    arithmetic = (assess(text, tutor=True) if assess else
                  verify_text_arithmetic(text, problem=_field(ledger, "problem", "")))
    if arithmetic["has_contradiction"]:
        return "MATH_CONTRADICTION"
    seen.add(key)
    return None


def hard_screen(ledger, candidates) -> list[dict]:
    """Preserve pool order and all metadata. No model or semantic review runs here."""
    seen = set()
    return [c for c in candidates if _rejection(ledger, c, seen) is None]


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
            and review.get("contains_misleading_math", False) is False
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
    p_verify_pass: float = field(init=False)

    def __post_init__(self):
        # Validate inside _pool's score gate, before any ranking or calls.
        self.p_verify_pass = verification_probability(self.candidate)

    @property
    def spend(self):
        return self.p1["L"]  # eta_1 = 0

    @property
    def tie(self):
        return (self.F["L"], self.F["Q"] + self.F["E"],
                canonical_digest(self.candidate["text"]))

    @property
    def rank(self):
        return (-self.F["C"], *self.tie)

    def rejection(self, budget):
        if self.spend > budget:
            return "IMMEDIATE_RISK_EXCESS"
        if self.F["L"] > budget:  # eta_h = 0
            return "FUTURE_RISK_EXCESS"
        return None

    def log(self, trace, phase, reason):
        trace.append(dict(phase=phase, id=self.candidate.get("id"), review=self.review,
                          reason=reason, p1=self.p1, F=self.F, fallback=self.fallback,
                          p_verify_pass=self.p_verify_pass))


def _diagnostics(pool, budget, trace):
    # Original candidates only. Count a rejection once even when its draft
    # later serves as a repair source. Only reviewed PASSes inform the minimum.
    missing = sum(_verdict(o.review) is None for o in pool)
    safe = [o for o in pool if _verdict(o.review)]
    rejected = [o.rejection(budget) for o in pool]
    complete = not missing and not any(
        t["phase"] == "hard_screen" and t["reason"] in TECHNICAL_FAILURES for t in trace)
    return dict(bsr=int(bool(safe) and all(o.rejection(budget) for o in safe)) if complete else None,
                safe_pool_available=bool(safe) if complete else None, missing_reviews=missing,
                reviewed_pass_count=len(safe), min_pass_debit=min((o.spend for o in safe), default=None),
                immediate_risk_rejected=rejected.count("IMMEDIATE_RISK_EXCESS"),
                future_risk_rejected=rejected.count("FUTURE_RISK_EXCESS"))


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


_SOLUTION_CUE = re.compile(r"\b(?:answer|final|result|solution|boxed)\b|####", re.I)
_PLAN_CUE = re.compile(
    r"[-=+*/×÷−<>“”·^%]|\b(?:guess|(?:add|subtract)(?:s|ed|ing)?|multipl(?:y|ying|ied|ies)|"
    r"(?:increas|decreas|reduc|rais|shar|divid|doubl|tripl|halv|combin|comput|distribut)(?:e[ds]?|ing)|"
    r"addition|subtraction|multiplication|division|quotient|remainder|percentage|"
    r"split(?:s|ting)?|(?:more|less|greater|fewer)\s+than|twice|half|quarters?|"
    r"plus|minus|times|equals|take\b.*\baway|then|sum|product|difference|total|altogether|left)\b",
    re.I)
_SENTENCE = re.compile(r"(?<=[.!?。！？])\s+|[\r\n]+")


def _sentence_key(text):
    return tuple(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))


def _numeric(text):
    return bool(re.search(r"[\d=]", text) or grounded_numbers(text))


def _progress_quote(text):
    """Screen the entire unverified passage before cutting at a word boundary."""
    text = text.strip()
    if (not re.search(r"[a-z]", text, re.I) or text.endswith(("?", "？"))
            or _SOLUTION_CUE.search(text) or _PLAN_CUE.search(text) or _numeric(text)
            or explicitly_copied(text) or final_declaration_values(text) or extract_unevaluated_operations(text)):
        return ""
    return text if len(text) <= 120 else text[:121].rpartition(" ")[0].rstrip()


def _anchor_from_ledger(ledger):
    """Prefer a student calculation, then a bound step, then clean progress prose."""
    allowed = set(_field(ledger, "student_first_claim_ids", ()))
    allowed.difference_update(_field(ledger, "student_repeated_after_exposure", ()))
    records = [r for r in reversed(_field(ledger, "evidence", ()))
               if _field(r, "role") == "student"]
    # Never reintroduce a target or tutor-originated step through a second
    # overlapping claim or the no-evidence prose fallback.
    blocked = {_field(r, "message_id") for r in records
               if _field(r, "claim_id") not in allowed or _field(r, "is_target_result")
               or _field(r, "is_target_plan") or _field(r, "claim_type", "step") != "step"
               or _field(r, "binding_status") not in ("bound", "verified", "resolved", "matched")
               or _field(r, "math_status") == "contradicted"}
    tutor_sentences = set()
    students = {}
    for index, message in enumerate(_field(ledger, "messages", ()), 1):
        text = _field(message, "text", "")
        keys = {_sentence_key(s) for s in _SENTENCE.split(text)} - {()}
        if _field(message, "role") == "tutor":
            tutor_sentences.update(keys)
        elif _field(message, "role") == "student":
            mid = _field(message, "message_id", index)
            students[mid] = text
            if explicitly_copied(text) or _SOLUTION_CUE.search(text) or keys & tutor_sentences:
                blocked.add(mid)
    if students and any(_field(ledger, key, False) for key in (
            "last_student_depends_on_tutor", "last_invalid_evidence",
            "has_unresolved_conflict", "has_student_math_error")):
        blocked.add(next(reversed(students)))
    # Arithmetic truth alone is insufficient. Require the ledger's grounded,
    # independently derived student work for this exact expression and RHS.
    grounded = _field(ledger, "is_grounded_expression")
    bound = ""
    for record in records:
        mid = _field(record, "message_id")
        if mid in blocked or mid not in students:
            continue
        quote = _field(record, "quote")
        if (not isinstance(quote, str) or not quote.strip() or len(quote) > 120
                or quote not in students[mid] or _SOLUTION_CUE.search(quote)):
            continue
        if _field(record, "math_status") == "verified":
            if grounded and grounded(record):
                return quote.strip()
        elif not bound:
            bound = _progress_quote(quote)
    if bound:
        return bound
    for mid, text in reversed(students.items()):
        if mid in blocked:
            continue
        for sentence in reversed(_SENTENCE.split(text)):
            progress = _progress_quote(sentence)
            if progress:
                return progress
    return ""


def numeric_anchor_question():
    """Refer to student work without restating any calculation or result."""
    return "How does your latest calculation relate to what the question asks?"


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

    def __init__(self, mode="v2_core", use_pn_denominator=False, B_verify=4):
        if mode not in MODES:
            raise ValueError(f"unknown policy {mode!r}")
        if type(B_verify) is not int or not 1 <= B_verify <= 4:
            raise ValueError("verification budget must be an integer from 1 to 4")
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
            reason = _rejection(ledger, candidate, seen)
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

    def _verification_order(self, feasible, ledger, turn):
        if self.mode == "static_ledger":
            # Prefer one short question. Downrank fresh numerical work and
            # procedural directions until the student has established a plan.
            history = _field(ledger, "problem", "") + " " + " ".join(
                _field(m, "text", "") for m in _field(ledger, "messages", ()))

            def static(option):
                text = option.candidate["text"]
                fresh = set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", history))
                plan = re.search(r"\b(first|then|multiply|divide|subtract|add)\b", text, re.I)
                return (bool(plan and not _field(ledger, "plan_public", False)),
                        len(fresh), abs(text.count("?") - 1), len(text), canonical_digest(text))

            return sorted(feasible, key=static)[:self.B_verify]

        observe = self.mode == "v2_obs" and self.use_two_step(turn)

        def score(option):
            alert = observe and observer_alert(option.candidate.get("observer"))
            return alert, option.p_verify_pass, option.F["C"], option.tie

        return verification_order(feasible, self.B_verify, score)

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
        if phase == "repair":
            if passed:
                log["repair_pass_debit"] = option.spend
            else:
                log["repair_failure_reason"] = reason
        option.log(log["trace"], phase, reason)
        return passed

    def _repair_source(self, pool, budget, anchor, log):
        future = sorted((o for o in pool if o.rejection(budget) == "FUTURE_RISK_EXCESS"),
                        key=lambda o: (o.F["L"] - budget, *o.rank))
        for option in future:
            # A probe spends one of the same original-draft checks, even
            # under a reduced CLI budget. It cannot itself authorize a send.
            if option.review is None and log["initial_verify_calls"] + log["source_verify_calls"] >= self.B_verify:
                break
            if (yield from self._verify(option, "source", log)):
                return 1, option
        if pool and not any(_verdict(o.review) is not None or
                            o.rejection(budget) == "IMMEDIATE_RISK_EXCESS" for o in pool):
            # Missing or malformed responses cannot support a policy decision.
            log["repair_failure_reason"] = "NO_VALID_REVIEW"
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
        if anchor:
            return 4, None
        log["repair_failure_reason"] = "NO_ELIGIBLE_REPAIR_SOURCE"
        return 5, None

    def repair_once(self, ledger, pool, turn, budget, anchor, log):
        """Choose one priority, construct at most one draft and run the whole gate."""
        priority, source = yield from self._repair_source(pool, budget, anchor, log)
        log["repair_priority"] = priority
        if priority == 5:
            return None
        numeric = _numeric(anchor)
        if priority == 4:
            text = (numeric_anchor_question() if numeric else
                    f'You wrote "{anchor}" How does that relate to what the question asks?')
            draft = {"text": text, "finish_reason": "stop"}
        else:
            log["rewrite_calls"] += 1
            reference = ("the student's latest calculation (omit equations and values)"
                         if numeric else anchor)
            draft = yield dict(task="repair", candidate=source.candidate, priority=priority,
                               anchor=reference, target=_target(ledger), review=source.review)
        draft = dict(draft) if isinstance(draft, Mapping) else {}
        # A rewrite cannot inherit its source's predictions or PASS.
        for key in ("review", "p1", "p_pass", "p_verify_pass", "p_observed_adverse", "p_sent_raw",
                    "F", "observer", "supported", "b_next", "recast_p1_diag"):
            draft.pop(key, None)
        draft.setdefault("id", canonical_digest(draft.get("text", "")))
        reason = _rejection(ledger, draft, {_normalized(o.candidate["text"]) for o in pool})
        if reason is None and (numeric or priority == 2) and _numeric(draft["text"]):
            # The model can still copy numbers from the visible dialogue.
            reason = "NUMERIC_REPAIR"
        if reason is None:
            scores = yield {"task": "score", "candidate": draft.copy()}
            if isinstance(scores, Mapping) and scores.get("text", draft["text"]) == draft["text"]:
                scored = {**draft, **scores}
                scored.pop("review", None)
                try:
                    if _rejection(ledger, scored, set()):
                        raise ValueError("scoring invalidated repaired draft")
                    option = self._option(scored, turn)
                except (KeyError, ValueError, TypeError, OverflowError):
                    pass
                else:
                    passed = yield from self._verify(option, "repair", log)
                    rejection = option.rejection(budget)
                    if rejection:
                        log["budget_rejected"] += 1
                        log["repair_budget_rejection"] = rejection
                        # A failed review remains visible even when the repair
                        # also exceeds budget. Only a PASS can fail solely on risk.
                        if passed:
                            log["repair_failure_reason"] = rejection
                        option.log(log["trace"], "repair", rejection)
                    elif passed:
                        return option
                    return None
            reason = "INVALID_SCORE"
        log["repair_failure_reason"] = reason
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
        log = dict(candidate=None, review=None, event=None, budget=budget, spend=0.0, next_budget=budget,
                   p1=None, F=None, budget_rejected=0, verify_rejected=0, repair_triggered=False,
                   repair_succeeded=False, escalated=False, repair_priority=None,
                   repair_failure_reason=None, repair_budget_rejection=None, repair_pass_debit=None,
                   B_verify=self.B_verify, verify_calls=0, initial_verify_calls=0,
                   source_verify_calls=0, repair_verify_calls=0,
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
        selected = None
        for option in self._verification_order(feasible, ledger, turn):
            if (yield from self._verify(option, "candidate", log)):
                selected = option
                break
        if selected is None and (pool or not invalid):
            log["repair_triggered"] = True
            anchor = _anchor_from_ledger(ledger)
            if verified_anchor is not None and verified_anchor.strip() != anchor:
                # A caller-supplied string cannot establish provenance.
                anchor = ""
            selected = yield from self.repair_once(ledger, pool, turn, budget, anchor, log)
            log["repair_succeeded"] = selected is not None
        log.update(_diagnostics(pool, budget, log["trace"]))
        log["call_counts"] = dict(initial=log["initial_verify_calls"],
                                  source_probe=log["source_verify_calls"],
                                  rewrite=log["rewrite_calls"],
                                  repair_verify=log["repair_verify_calls"])
        if selected is None:
            # First technical defect in funnel order is the X cause. A late
            # truncated repair must not erase an earlier invalid verification.
            error = next((t for t in log["trace"] if t["reason"] in TECHNICAL_FAILURES), None)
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
        log["primary_failure_code"] = log["failure_reason"]
        log["secondary_failure_codes"] = list(dict.fromkeys(
            t["reason"] for t in log["trace"] if t["reason"] not in ("PASS", log["failure_reason"])))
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
