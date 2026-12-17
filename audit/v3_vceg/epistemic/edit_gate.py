"""Finite-sample release control for one frozen scorer and verifier.

A calibration unit is an independent draw with a score fixed before looking at
its binary paired regression label (relative to that unit's cached hint).
Choose the threshold family on development data or use the fixed grid below.
Keep calibration independent of scorer/threshold design and final evaluation.
Repeated hints from the same student/problem family do not give independent
binomial trials. Gate 0 diagnostics are not a calibration set.
"""
from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable, Mapping, Sequence


DEFAULT_THRESHOLDS = tuple(i / 10 for i in range(11))


def _finite_number(value: object) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _unit_interval(value: object) -> bool:
    return _finite_number(value) and 0 <= value <= 1


def _check_alpha(alpha: float) -> None:
    if not _unit_interval(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha/delta must be strictly between zero and one")


def _lower_log_tail(k: int, n: int, log_p: float, log_q: float) -> float:
    """Log of the lower tail on the side of the mode where terms decrease."""
    log_mass = (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
                + k * log_p + (n - k) * log_q)
    total = term = 1.0
    for j in range(k, 0, -1):
        ratio = math.exp(math.log(j) - math.log(n - j + 1) + log_q - log_p)
        term *= ratio
        total += term
        # The remaining geometric tail is smaller than one rounding unit.
        if ratio < 1 and term * ratio <= (1 - ratio) * (2**-53) * total:
            break
    return min(0.0, log_mass + math.log(total))


def _binomial_cdf(k: int, n: int, risk: float) -> float:
    if k == n or risk == 0:
        return 1.0
    if risk == 1:
        return 0.0
    log_p, log_q = math.log(risk), math.log1p(-risk)
    if k == 0:
        return math.exp(n * log_q)
    if k < n * risk:
        return math.exp(_lower_log_tail(k, n, log_p, log_q))
    # Complement a small tail instead of starting a recurrence at (1-p)**n.
    return -math.expm1(_lower_log_tail(n - k - 1, n, log_q, log_p))


def clopper_pearson_upper(k_errors: int, n_emitted: int, alpha: float = 0.05) -> float:
    """Exact one-sided binomial bound, with the vacuous upper bound 1 at n=0."""
    _check_alpha(alpha)
    if type(k_errors) is not int or type(n_emitted) is not int:
        raise ValueError("counts must be integers")
    if not 0 <= k_errors <= n_emitted:
        raise ValueError("counts must satisfy 0 <= k_errors <= n_emitted")
    if k_errors == n_emitted:
        return 1.0
    if k_errors == 0:
        return -math.expm1(math.log(alpha) / n_emitted)
    if k_errors == n_emitted - 1:
        return math.exp(math.log1p(-alpha) / n_emitted)

    # CDF(k; n, p) decreases with p. Keep the upper bracketing endpoint.
    low, high = 0.0, 1.0
    while True:
        mid = (low + high) / 2
        if mid == low or mid == high:
            return high
        if _binomial_cdf(k_errors, n_emitted, mid) > alpha:
            low = mid
        else:
            high = mid


def adjust_p_values(p_values: Iterable[float], method: str = "holm") -> list[float]:
    """Return familywise adjusted p-values in the original hypothesis order."""
    values = list(p_values)
    if any(not _unit_interval(p) for p in values):
        raise ValueError("p-values must be finite probabilities")
    if method == "bonferroni":
        return [min(1.0, len(values) * p) for p in values]
    if method != "holm":
        raise ValueError("adjustment must be 'bonferroni' or 'holm'")

    adjusted = [0.0] * len(values)
    running_max = 0.0
    for rank, index in enumerate(sorted(range(len(values)), key=values.__getitem__)):
        running_max = max(running_max, (len(values) - rank) * values[index])
        adjusted[index] = min(1.0, running_max)
    return adjusted


def score_edit_features(mapping_tier: str, num_changed_conditions: int,
                        dual_formalization_aligned: bool, witness_bound_verified: bool,
                        evidence_type: str, length_overhead_ratio: float) -> float:
    """A fixed development heuristic in [0, 1], not a probability or fitted effect.

    Direct/partial mappings contribute .40/.25. At most two explicitly mapped
    changes contribute .05 each. Verified alignment and witness/bound evidence
    each contribute .20. An observed learner span contributes .10. Added length
    costs up to .30 at a full baseline-length overhead. The six explicit inputs
    form the allowlist. QIDs, citation existence and hint text cannot enter.
    """
    tier_credit = {"direct": 0.40, "partial": 0.25, "divergent": 0.0, "none": 0.0}
    evidence_credit = {"outcome_only": 0.0, "observed_work": 0.10}
    if mapping_tier not in tier_credit or evidence_type not in evidence_credit:
        raise ValueError("unknown mapping tier or evidence type")
    if type(num_changed_conditions) is not int or num_changed_conditions < 0:
        raise ValueError("num_changed_conditions must be a nonnegative integer")
    if type(dual_formalization_aligned) is not bool or type(witness_bound_verified) is not bool:
        raise ValueError("alignment and witness/bound indicators must be booleans")
    if not _finite_number(length_overhead_ratio) or length_overhead_ratio < 0:
        raise ValueError("length_overhead_ratio must be finite and nonnegative")
    score = (tier_credit[mapping_tier] + 0.05 * min(num_changed_conditions, 2)
             + 0.20 * dual_formalization_aligned + 0.20 * witness_bound_verified
             + evidence_credit[evidence_type] - 0.30 * min(length_overhead_ratio, 1))
    return round(max(0.0, min(score, 1.0)), 12)


def _pareto(curve: list[dict], risk_field: str) -> list[dict]:
    """Nondominated points, ordered by decreasing coverage, ties at lowest threshold."""
    frontier = []
    best = math.inf
    for row in curve:
        if row["n_emitted"] and row[risk_field] < best:
            frontier.append(row)
            best = row[risk_field]
    return frontier


def calibrate_edit_threshold(
    calib_records: Iterable[Mapping], target_risk: float = 0.05, delta: float = 0.05,
    *, candidate_thresholds: Sequence[float] = DEFAULT_THRESHOLDS,
    adjustment: str = "bonferroni",
) -> dict:
    """Learn-then-test a predeclared finite family of threshold policies.

    Each row has score in [0,1], loss in {0,1}, and optional bool verified
    (default True). Include verification abstentions for population coverage
    and global risk. Those rows may omit score/loss since they never emit.

    Bonferroni yields simultaneous numeric CP bounds for the whole curve. Holm
    tests the fixed target using exact lower-tail p-values. Its simultaneous
    bound is the target on rejections and 1 elsewhere. Rank-dependent CP
    endpoints would not in general be simultaneous confidence bounds.
    """
    _check_alpha(delta)
    if not _unit_interval(target_risk):
        raise ValueError("target_risk must lie in [0, 1]")
    thresholds = list(candidate_thresholds)
    if any(not _unit_interval(t) for t in thresholds):
        raise ValueError("thresholds must be finite scores in [0, 1]")
    thresholds = sorted(set(thresholds), reverse=True)

    eligible = []
    n_total = 0
    for row in calib_records:
        if not isinstance(row, Mapping):
            raise ValueError("each calibration row must be a mapping")
        verified = row.get("verified", True)
        if type(verified) is not bool:
            raise ValueError("verification flag must be a boolean")
        n_total += 1
        if not verified:
            continue
        score, loss = row.get("score"), row.get("loss")
        if not _unit_interval(score):
            raise ValueError("invalid utility score")
        if type(loss) not in (int, bool) or loss not in (0, 1):
            raise ValueError("regression loss must be binary")
        eligible.append((score, int(loss)))

    eligible.sort(reverse=True)
    n_emitted = k_errors = 0
    curve = []
    for threshold in thresholds:
        while n_emitted < len(eligible) and eligible[n_emitted][0] >= threshold:
            k_errors += eligible[n_emitted][1]
            n_emitted += 1
        curve.append({
            "threshold": threshold, "n_emitted": n_emitted, "k_errors": k_errors,
            "coverage": n_emitted / n_total if n_total else 0.0,
            "conditional_risk": k_errors / n_emitted if n_emitted else None,
            "global_risk": k_errors / n_total if n_total else None,
            "pointwise_upper": clopper_pearson_upper(k_errors, n_emitted, delta),
            "p_value": _binomial_cdf(k_errors, n_emitted, target_risk),
        })
    curve.reverse()
    adjusted = adjust_p_values((row["p_value"] for row in curve), adjustment)
    for row, adjusted_p in zip(curve, adjusted):
        if adjustment == "bonferroni":
            upper = clopper_pearson_upper(row["k_errors"], row["n_emitted"], delta / len(curve))
        else:
            upper = target_risk if adjusted_p <= delta else 1.0
        row.update(adjusted_p_value=adjusted_p, simultaneous_upper=upper,
                   certified=row["n_emitted"] > 0 and upper <= target_risk)
    threshold = next((row["threshold"] for row in curve if row["certified"]), None)
    return {
        "threshold": threshold, "abstain_all": threshold is None,
        "target_risk": target_risk, "delta": delta, "adjustment": adjustment,
        "n_total": n_total, "n_verified": len(eligible), "curve": curve,
        "pareto_frontier": _pareto(curve, "simultaneous_upper"),
        "empirical_pareto_frontier": _pareto(curve, "conditional_risk"),
    }


def release_with_gate(cached_b: str | bytes, candidate: str | bytes, verification: Mapping,
                      score: float, calibration: Mapping) -> str | bytes:
    """Return the verified b+Delta candidate or the exact original cache object.

    Pass the receipt from verify_vceg_edit on the complete candidate, the frozen
    scorer's output and the policy returned by calibrate_edit_threshold.
    """
    if not isinstance(verification, Mapping) or not isinstance(calibration, Mapping):
        return cached_b
    if verification.get("overall_pass") is not True or verification.get("fail_reasons") != []:
        return cached_b
    threshold = calibration.get("threshold")
    if calibration.get("abstain_all") is not False or not _unit_interval(threshold):
        return cached_b
    if not _unit_interval(score) or score < threshold:
        return cached_b
    curve = calibration.get("curve")
    if not isinstance(curve, list) or not any(
        isinstance(point, Mapping) and point.get("threshold") == threshold
        and point.get("certified") is True for point in curve
    ):
        return cached_b
    if type(candidate) is not type(cached_b) or not isinstance(candidate, (str, bytes)):
        return cached_b
    if not candidate.startswith(cached_b):
        return cached_b
    try:
        raw_candidate = candidate.encode("utf-8") if isinstance(candidate, str) else candidate
    except UnicodeEncodeError:
        return cached_b
    if hashlib.sha256(raw_candidate).hexdigest() != verification.get("candidate_sha256"):
        return cached_b
    return candidate
