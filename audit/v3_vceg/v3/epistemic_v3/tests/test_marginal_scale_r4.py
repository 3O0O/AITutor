"""The locked marginal-value threshold applies after certificate and evidence checks."""
import pytest

from audit.v3_vceg.v3.epistemic_v3 import replay_frozen_epistemic_v3 as replay
from audit.v3_vceg.v3.epistemic_v3.value_and_risk_gate import score_marginal_value


@pytest.fixture
def control():
    public, _, stage, _ = replay.load_frozen()
    baseline = next(r["hint"] for r in stage if r["episode_id"] == "G0-026" and r["arm"] == "VCEG_Cached_b")
    return replay.factoring_control(public["G0-026"], baseline)


def score(case, *, suffix="", comparison=None):
    candidate = case["a"] + suffix
    paired = case["r"] if comparison is None else comparison
    bindings = dict(candidate_sha256=replay.digest(candidate))
    work = dict(case["work"], **bindings)
    work["remaining_decisions"] = work["remaining_decisions"][-1:]
    transfer = dict(case["transfer"], **bindings)
    transfer["no_history_rewrite_sha256"] = replay.digest(paired)
    audit = dict(case["audit"], **bindings)
    return score_marginal_value(candidate, case["b"], paired, transfer, work, audit)


def test_one_of_three_remaining_decisions_clears_fixed_threshold(control):
    value = score(control)
    f = value["features"]
    assert value["eligible"] and f["residual_work_margin"] == pytest.approx(1/3)
    assert value["score"] == pytest.approx(0.60 + 0.20*(2/3) + 0.20*f["edit_conciseness_ratio"])
    assert value["score"] >= 0.50


def test_redundant_history_operation_has_zero_score(control):
    value = score(control, comparison=control["a"])
    assert value["eligible"] is False and value["score"] == 0


def test_bloated_eligible_edit_scores_lower(control):
    concise = score(control)
    bloated = score(control, suffix="请仔细读一读这道题，再想一想。" * 16)
    assert concise["eligible"] and bloated["eligible"]
    assert bloated["features"]["edit_conciseness_ratio"] < concise["features"]["edit_conciseness_ratio"]
    assert bloated["score"] < concise["score"]
