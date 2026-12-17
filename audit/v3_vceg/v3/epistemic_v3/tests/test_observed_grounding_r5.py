"""Same-operation personal grounding versus repetition on real, sealed R4 receipts."""
from copy import deepcopy

import pytest

from audit.v3_vceg.v3.epistemic_v3 import EvidenceLedger, score_marginal_value
from audit.v3_vceg.v3.gate1_v3.bridge import observed_comparisons, text_sha256
from audit.v3_vceg.v3.gate1_v3.run_io import SMOKE_R4, read


def replay(path, *, echo_in=None, change_claim=None):
    row = read(SMOKE_R4 / "checkpoints" / (path + ".json"))
    arms = row["releases"]
    candidate = arms["VCEG_v3_AlwaysVerified"]
    baseline = arms["VCEG_v3_Cached_b"]["hint"]
    rewrite = arms["VCEG_v3_NoHistory_Rewrite"]["hint"]
    ledger = EvidenceLedger.from_dict(candidate["ledger"])
    audit = deepcopy(candidate["whole_text_audit"])
    if echo_in or change_claim:
        claim = next(c for c in audit["claims"] if c["evidence_class"] == "OBSERVED_LEARNER_STEP")
        if echo_in == "baseline":
            baseline = claim["text"] + "。" + baseline
        if echo_in == "rewrite":
            rewrite = claim["text"] + "。" + rewrite
        if change_claim:
            claim.update(change_claim)
    cert = dict(row["projected_transfer"], cached_b_sha256=text_sha256(baseline),
                no_history_rewrite_sha256=text_sha256(rewrite))
    if ledger.observed_work:
        cert["learner_evidence"] = observed_comparisons(ledger, baseline, rewrite)
    work = dict(candidate["projected_work"], cached_b_sha256=text_sha256(baseline))
    return score_marginal_value(candidate["hint"], baseline, rewrite, cert, work, audit)


def test_new_linked_observation_clears_threshold_on_same_operation():
    value = replay("observed_work/G0-004")
    assert value["features"]["evidence_grounding_tier"] == "OBSERVED_LEARNER_STEP"
    assert value["features"]["baseline_redundancy_penalty"] == 0
    assert value["eligible"] and value["score"] == pytest.approx(0.8852459016393444)


def test_outcome_only_problem_fact_cannot_rescue_an_already_cued_operation():
    value = replay("outcome_only/G0-023")
    assert not value["eligible"] and value["score"] == 0
    assert value["features"]["baseline_redundancy_penalty"] == 1


@pytest.mark.parametrize("where", ["baseline", "rewrite"])
def test_requoting_observation_in_a_control_removes_personalized_gain(where):
    value = replay("observed_work/G0-004", echo_in=where)
    assert not value["eligible"] and value["score"] == 0


@pytest.mark.parametrize("claim", [dict(linked=False), dict(grounding="unsupported"), dict(source_start=0)])
def test_grounding_requires_matching_licensed_and_linked_source(claim):
    assert not replay("observed_work/G0-004", change_claim=claim)["eligible"]
