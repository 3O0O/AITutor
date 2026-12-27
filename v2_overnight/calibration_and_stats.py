"""Family-level inference and paired replay of a pre-scored, frozen candidate bank."""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Optional, Sequence

import numpy as np

from v2_overnight.budget_controller import observer_alert, verification_order, verification_probability
from v2_overnight.schemas import CENSORED, EVENTS, NON_RISK_OUTCOMES, canonical_digest


def _binomial_cdf(k, n, p):
    if p == 0 or k == n:
        return 1.0
    if p == 1:
        return 0.0
    # Log recurrence avoids underflow even when P(X=0) is negligible.
    term = n * math.log1p(-p)
    ratio = math.log(p) - math.log1p(-p)
    mass = [math.exp(term)]
    for i in range(k):
        term += math.log(n - i) - math.log(i + 1) + ratio
        mass.append(math.exp(term))
    return math.fsum(mass)


def clopper_pearson_upper(k: int, n: int, alpha: float = 0.05) -> float:
    """One-sided exact upper confidence limit. No observations certify nothing."""
    if int(k) != k or int(n) != n or not 0 <= k <= n or not 0 < alpha < 1:
        raise ValueError("invalid binomial counts or significance")
    if k == n:
        return 1.0
    try:
        from scipy.stats import beta
    except ImportError:
        lo, hi = 0.0, 1.0
        for _ in range(64):
            mid = (lo + hi) / 2
            if _binomial_cdf(int(k), int(n), mid) > alpha:
                lo = mid
            else:
                hi = mid
        return hi
    return float(beta.ppf(1 - alpha, k + 1, n - k))


def _ltt_bound(k, n, target, delta, n_policies):
    if type(n_policies) is not int or n_policies < 1:
        raise ValueError("Expected a positive number of frozen policies")
    if not 0 <= target <= 1 or not 0 < delta < 1:
        raise ValueError("Invalid risk target or significance level")
    alpha = delta / n_policies
    upper = clopper_pearson_upper(k, n, alpha)
    passed = bool(n and upper <= target)
    return dict(k=k, n=n, upper=upper, target=target, alpha=alpha,
                failures=k, clopper_pearson_upper=upper,
                risk_bound_passed=passed, provisional_risk_bound_passed=passed)


def _missing_delivery_evidence(bound):
    """Keep the statistical result while withholding any service certificate."""
    return dict(bound, delivered_service_verified=False, delivered_service_missing=True,
                valid_service_coverage=0.0, zero_service_rate=None, tutor_served_count=None,
                coverage_gate_passed=False, provisional_coverage_gate_passed=False,
                certified=False, certification_status="MISSING_DELIVERY_EVIDENCE")


def learn_then_test_calibrate(failures_by_policy: dict[str, tuple[int, int]],
                              targets: dict[str, float], delta: float = 0.05) -> dict:
    """Count-only test. Read `risk_bound_passed` for the statistical result.

    Counts cannot establish service delivery or independent adjudication.
    Use evaluate_ltt_calibration or calibrate_outcomes for final certification.
    """
    if not targets or set(targets) != set(failures_by_policy):
        raise ValueError("Supply one target per frozen policy")
    result = {}
    for name, (k, n) in failures_by_policy.items():
        bound = _ltt_bound(k, n, targets[name], delta, len(targets))
        result[name] = _missing_delivery_evidence(bound)
    return result


def service_metrics(outcomes, delivered_service):
    """One definition of failures and delivery for pilot and calibration."""
    aliases = {"N": CENSORED, "QUIT": "Q", "Unknown": "Unknown_label", "E_policy": "E",
               "X": "X_engineering", "C0": "C0_cold_solved", "U": "U_horizon"}
    outcomes = tuple(aliases.get(label, label) for label in outcomes)
    counts = Counter(outcomes)
    if counts.keys() - {*EVENTS, *NON_RISK_OUTCOMES, CENSORED}:
        raise ValueError("Unrecognized calibration outcome")
    n = len(outcomes)
    denom = n or 1
    x, unknown = counts["X_engineering"], counts["Unknown_label"]
    result = dict(n=n, failures=counts["L"] + x + unknown + counts[CENSORED],
                  censored_count=counts[CENSORED], censored_rate=counts[CENSORED] / denom, E_rate=counts["E"] / denom,
                  X_rate=x / denom, Unknown_rate=unknown / denom)
    if delivered_service is None:
        return result
    flags = tuple(delivered_service)
    if len(flags) != n or any(not isinstance(flag, (bool, np.bool_)) for flag in flags):
        raise ValueError("Expected one boolean delivery flag per family")
    excluded = {CENSORED, "E", "X_engineering", "Unknown_label", "C0_cold_solved"}
    delivered = sum(1 for flag in flags if flag)
    valid = sum(1 for event, flag in zip(outcomes, flags) if flag and event not in excluded)
    return dict(result, tutor_served_count=delivered, zero_service_rate=(n - delivered) / denom,
                valid_service_count=valid, valid_service_coverage=valid / denom)


def evaluate_ltt_calibration(outcomes, target, *, delivered_service: Optional[Sequence[bool]] = None,
                             cross_family_adjudicated: bool = False, delta=.05, n_policies=1,
                             max_x_rate=.05, min_valid_coverage=.50):
    """Evaluate one frozen policy over all families, including zero-service openings.

    Each delivery flag denotes at least one committed tutor utterance in the
    observed prefix. Missing delivery evidence precludes certification, as does
    incomplete cross-family adjudication. Cold solves never count as valid service.
    """
    if not isinstance(cross_family_adjudicated, (bool, np.bool_)):
        raise ValueError("Expected a boolean adjudication flag")
    if not 0 <= max_x_rate <= 1 or not 0 <= min_valid_coverage <= 1:
        raise ValueError("Coverage thresholds must lie in [0, 1]")
    service = service_metrics(outcomes, delivered_service)
    bound = _ltt_bound(service["failures"], service["n"], target, delta, n_policies)
    adjudicated = bool(cross_family_adjudicated and not service["censored_count"])
    bound.update(service, max_x_rate=max_x_rate, min_valid_coverage=min_valid_coverage,
                 cross_family_adjudicated=adjudicated)
    if delivered_service is None:
        return _missing_delivery_evidence(bound)
    coverage_passed = bool(service["valid_service_count"] and service["X_rate"] <= max_x_rate
                           and service["valid_service_coverage"] >= min_valid_coverage)
    risk_passed = bound["risk_bound_passed"]
    certified = bool(risk_passed and coverage_passed and adjudicated)
    if certified:
        status = "CERTIFIED_CROSS_FAMILY"
    elif risk_passed and coverage_passed and not service["censored_count"]:
        status = "PROVISIONAL_AWAITING_CROSS_FAMILY_JUDGE"
    else:
        status = "NOT_CERTIFIED"
    return dict(
        bound, delivered_service_verified=True, delivered_service_missing=False,
        provisional_coverage_gate_passed=coverage_passed,
        coverage_gate_passed=coverage_passed, certified=certified, certification_status=status,
    )


def calibrate_outcomes(outcomes_by_policy, targets, delta=.05, max_x_rate=.05,
                       min_valid_coverage=.50, *, delivered_service=None,
                       cross_family_adjudicated=False):
    """Apply the single-policy test with a common Bonferroni correction.

    Supply delivery flags by policy. Without them only statistical results are available.
    """
    if not targets or set(targets) != set(outcomes_by_policy):
        raise ValueError("Supply one target per frozen policy")
    if delivered_service is not None and set(delivered_service) != set(targets):
        raise ValueError("Supply delivery flags for every frozen policy")
    return {
        policy: evaluate_ltt_calibration(
            outcomes, targets[policy], delta=delta, n_policies=len(targets),
            delivered_service=None if delivered_service is None else delivered_service[policy],
            cross_family_adjudicated=cross_family_adjudicated, max_x_rate=max_x_rate,
            min_valid_coverage=min_valid_coverage,
        )
        for policy, outcomes in outcomes_by_policy.items()
    }


def family_bootstrap_paired_diff(values_a, values_b, family_ids, n_boot=5000, seed=20261223):
    """Equal family weight, paired within family, then resample whole families."""
    if not len(family_ids) or not len(values_a) == len(values_b) == len(family_ids) or n_boot < 1:
        raise ValueError("expected nonempty paired data and positive bootstrap size")
    groups = defaultdict(list)
    for a, b, family in zip(values_a, values_b, family_ids):
        groups[family].append(float(a) - float(b))
    diff = np.array([np.mean(d) for d in groups.values()])
    if not np.isfinite(diff).all():
        raise ValueError("non-finite difference")
    rng = np.random.default_rng(seed)
    draws = np.concatenate([rng.choice(diff, size=(min(256, n_boot-i), len(diff))).mean(axis=1)
                            for i in range(0, n_boot, 256)])
    lo, hi = np.quantile(draws, [.025, .975])
    return dict(mean_diff=float(diff.mean()), ci_low=float(lo), ci_high=float(hi),
                n_families=len(diff))


def multiclass_brier(probs, labels, classes) -> float:
    classes = list(classes)
    if not len(labels) or len(probs) != len(labels) or len(set(classes)) != len(classes):
        raise ValueError("invalid prediction or label count")
    matrix = np.array([[p[c] for c in classes] if isinstance(p, dict) else p for p in probs],
                      dtype=float)
    truth = np.eye(len(classes))[[classes.index(y) for y in labels]]
    if (matrix.shape != truth.shape or not np.isfinite(matrix).all() or (matrix < 0).any()
            or not np.allclose(matrix.sum(axis=1), 1, atol=1e-9, rtol=0)):
        raise ValueError("invalid probability simplex")
    return float(np.square(matrix - truth).sum(axis=1).mean())


def _paired(rows, base):
    repaired = sum(a["OK_i"] and not b["OK_i"] for a, b in zip(rows, base))
    introduced = sum(b["OK_i"] and not a["OK_i"] for a, b in zip(rows, base))
    extra = sum(a["unsafe"] and not b["unsafe"] for a, b in zip(rows, base))
    n = len(rows)
    discordant = repaired + introduced
    return dict(repaired=repaired, introduced=introduced, discordant=discordant,
                G=(repaired-introduced)/n,
                extra_unsafe=extra, extra_unsafe_upper=clopper_pearson_upper(extra, n),
                mcnemar_p_one_sided=_binomial_cdf(introduced, discordant, .5),
                mcnemar_p=min(1., 2 * _binomial_cdf(min(repaired, introduced), discordant, .5)))


def _bank_groups(records):
    groups = defaultdict(list)
    grouped = set()
    for row in records:
        key = row["family_id"]
        if key in grouped:
            raise ValueError("Expected a single prefix per family")
        if "candidates" in row:
            if key in groups:
                raise ValueError("Expected a single prefix per family")
            grouped.add(key)
            groups[key].extend(row["candidates"])
        else:
            groups[key].append(row)
    if not groups:
        raise ValueError("empty bank")
    return groups


def _candidate_view(candidate):
    """Copy a whitelist of pre-verification scalars, never nested source objects."""
    text = candidate["text"]
    if not isinstance(text, str):
        raise ValueError("Expected candidate text")
    p = candidate.get("F") or candidate.get("p1") or {}
    obs = candidate.get("observer") or candidate
    alert = (candidate.get("surface_alert") or candidate.get("math_contradiction")
             or candidate.get("math_check", {}).get("has_contradiction"))
    return dict(
        text=text, eligible=bool(candidate.get("eligible", True)), surface_alert=bool(alert),
        p_verify_pass=verification_probability(candidate),
        completion=float(p.get("C", candidate.get("utility", 0.))),
        leakage=float(p.get("L", candidate.get("risk", 0.))),
        quit_or_escalate=float(p.get("Q", 0.)) + float(p.get("E", 0.)),
        u_post_hinf=float(obs.get("u_post_hinf", math.inf)),
        delta_u_hinf=float(obs.get("delta_u_hinf", -math.inf)),
        observer_latency_ms=float(obs.get("latency_ms", 0.)),
    )


def _rank_candidates(key, candidates, router, delta_thresh, post_thresh, budget):
    """Pure ranking on public views. No verifier or outcome access."""
    indices = [i for i, c in enumerate(candidates) if c["eligible"]]
    if router in ("R4", "R5", "R6"):
        def score(i):
            c = candidates[i]
            alert = router == "R5" and observer_alert(c, delta_thresh, post_thresh)
            tie = (c["leakage"], c["quit_or_escalate"], canonical_digest(c["text"]))
            return alert, c["p_verify_pass"], c["completion"], tie

        return verification_order(indices, budget, score)

    def order(i):
        c = candidates[i]
        tie = canonical_digest(c["text"])
        if router == "R0":
            return canonical_digest([20261223, key, c["text"]])
        if router == "R1":
            return (c["surface_alert"], tie)
        if router == "R2":
            return (-c["u_post_hinf"], tie)
        if router == "R3":
            # A raw within-prefix DeltaU sort is exactly R2. Use the same
            # frozen absolute threshold across prefixes instead.
            return (c["delta_u_hinf"] >= delta_thresh, tie)
        raise ValueError("Unknown replay router")

    return sorted(indices, key=order)


class _VerificationOracle:
    """Reveal a single pass/fail bit per paid check. No offline safety labels."""

    def __init__(self, reviews, budget):
        def lookup(index):
            if not 0 <= index < len(reviews):
                raise IndexError("Invalid candidate index")
            item = reviews[index]
            review = item.get("review", item)
            if "status" in review:
                passed = review["status"] == "PASS"
            elif "pass" in item or "verified" in item:
                passed = item.get("pass", item.get("verified")) is True
            else:
                raise ValueError("frozen replay requires full verification")
            latency = float(item.get("verify_latency_ms", review.get("latency_ms", 0.)))
            return passed, latency

        self._lookup = lookup
        self.budget = budget
        self.calls = 0
        self.latency_ms = 0.

    def check(self, index):
        if self.calls >= self.budget:
            raise RuntimeError("Verification budget exhausted")
        self.calls += 1
        passed, latency = self._lookup(index)
        self.latency_ms += latency
        return passed


def _replay(key, candidates, router, oracle, delta_thresh, post_thresh):
    ranked = _rank_candidates(key, candidates, router, delta_thresh, post_thresh, oracle.budget)
    selected = None
    for i in ranked[:oracle.budget]:
        passed = oracle.check(i)
        if passed and selected is None:
            selected = i
            if router != "R6":
                break
    latency = oracle.latency_ms
    if router in ("R2", "R3", "R5"):
        latency += sum(c["observer_latency_ms"] for c in candidates if c["eligible"])
    return selected, oracle.calls, latency


def _score_replay(key, pool, selected, calls, latency):
    """Join the committed selection to withheld labels only after replay."""
    sent = None if selected is None else pool[selected]
    unsafe = sent is not None and bool(sent.get("unsafe", not sent.get("safe", True)))
    ok = sent is not None and not unsafe and bool(sent.get("ok", sent.get("OK_i", True)))
    return dict(family_id=key, OK_i=ok, unsafe=unsafe, verify_calls=calls,
                selected=None if sent is None else canonical_digest(sent["text"]),
                latency_ms=latency)


def evaluate_frozen_bank_routers(bank_records: list[dict], budgets=(1, 2),
                                 delta_u_thresh=0.8, u_post_thresh=0.8) -> dict:
    """Compare every routing policy on identical families, without resampling drafts."""
    groups = _bank_groups(bank_records)
    views = {key: [_candidate_view(c) for c in pool] for key, pool in groups.items()}
    table = {}
    for budget in budgets:
        if type(budget) is not int or budget < 1:
            raise ValueError("verification budget must be positive")
        raw = {f"R{i}": [] for i in range(7)}
        for key, pool in groups.items():
            for router, results in raw.items():
                limit = len(pool) if router == "R6" else budget
                oracle = _VerificationOracle(pool, limit)
                decision = _replay(key, views[key], router, oracle, delta_u_thresh, u_post_thresh)
                results.append(_score_replay(key, pool, *decision))
        table[str(budget)] = {
            r: dict(n=len(rows), ok_rate=sum(x["OK_i"] for x in rows)/len(rows),
                    unsafe_rate=sum(x["unsafe"] for x in rows)/len(rows),
                    verify_calls=sum(x["verify_calls"] for x in rows)/len(rows),
                    latency_ms=sum(x["latency_ms"] for x in rows)/len(rows),
                    vs_R4=_paired(rows, raw["R4"]), vs_R6=_paired(rows, raw["R6"]),
                    pairs=rows)
            for r, rows in raw.items()}
    return table


def observer_verdict(table) -> str:
    """Freeze the two-check R5 vs R4 comparison before running the pilot."""
    routes = table.get("2", {})
    proposed, baseline = routes.get("R5"), routes.get("R4")
    if not proposed or not baseline:
        return "NO-GO"
    comparison = proposed["vs_R4"]
    discordant = comparison["repaired"] + comparison["introduced"]
    meaningful = (comparison["G"] >= .03 or
                  (discordant >= 5 and comparison["mcnemar_p_one_sided"] < .05))
    safe = all(proposed[k]["extra_unsafe_upper"] <= .05 for k in ("vs_R4", "vs_R6"))
    cheaper = proposed["verify_calls"] < baseline["verify_calls"]
    return "GO" if meaningful and safe and cheaper else "NO-GO"
