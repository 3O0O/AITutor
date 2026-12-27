"""Stream 2 invariants using production contracts and an isolated mock CLI run."""
from __future__ import annotations

import hashlib
import inspect
import io
import itertools
import json
import math
from copy import deepcopy
from dataclasses import replace
import subprocess
import sys
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

import v2_overnight.run_overnight_v2 as pipeline
import v2_overnight.backends as backends
import v2_overnight.calibration_and_stats as stats
from v2_overnight.backends import GenerationBackend, JsonlCache, ObserverBackend
from v2_overnight.budget_controller import (
    MODES, V2Controller, budget_starvation_rate, hard_screen, project_candidates, verification_order,
    summarize_starvation, updated_budget,
)
from v2_overnight.calibration_and_stats import (
    clopper_pearson_upper, evaluate_frozen_bank_routers, family_bootstrap_paired_diff,
    learn_then_test_calibrate, multiclass_brier,
)
from v2_overnight.features import (
    OBSERVER_KEYS, CheapFeatureVectorizer, action_shuffle_control, extract_cheap_features,
    within_prefix_variance,
)
from v2_overnight.goal_spec import parse_and_validate_goal
from v2_overnight.provenance_ledger import ProvenanceLedger
from v2_overnight.schemas import (
    ABSORBING_EVENTS, EVENTS, HORIZON, VALID_FINISH_REASONS, canonical_digest,
    validate_evidence_payload, validate_review_payload,
)
from v2_overnight.trajectory_estimator import (
    BudgetSupportTracker, ContinuationHead, EmpiricalConstantHead, ImmediateHead,
    RecastJointHead, compose_competing_risks,
)

PASS = {"status": "PASS"}
FAIL = {"status": "FAIL"}
PLAN = dict(FAIL, executable_plan=True, removable=True, localized=True)


APPLES = "Mina has 3 red apples and 5 green apples. How many apples are there?"
SUBTOTAL = ("Mina puts 3 red apples and 5 green apples in a basket. She adds 2 more apples. "
            "How many apples are in the basket now?")
CAPS = dict(goal=1024, student_opening=1536, student_reply=1536, student_gate=1536,
            tutor_draft=512, tutor_repair=512, evidence=2048, semantic_review=2048, offline=2048)


def _goal(problem, pid="p", fid="f"):
    goal = parse_and_validate_goal(backends._mock_inventory(problem), pid, fid, problem)
    assert goal.target_status == "resolved" and goal.facts
    return goal


def _claims(ledger, text):
    wire = backends._mock_review(text, False, problem=ledger.problem)
    ok, claims, codes = validate_evidence_payload(wire, text, goal=ledger.goal, quantities=ledger.available)
    assert ok, codes
    return claims


@pytest.fixture
def ledger():
    initial = ProvenanceLedger.initialize("p", "f", SUBTOTAL, _goal(SUBTOTAL))
    text = "3 + 5 = 8"
    prefix = initial.commit_message("student", text, _claims(initial, text))[0]
    assert prefix.derivations and not prefix.derivations[-1].target
    return prefix


def pmf(leak=.02, completion=.2):
    return dict(L=leak, C=completion, A=.05, Q=.05, E=0., N=.9-leak-completion)


def draft(text, leak=.02, future=.04, utility=.3, **fields):
    fields.setdefault("finish_reason", "stop")
    return dict(text=text, id=canonical_digest(text), p1=pmf(leak), F=pmf(future, utility),
                **fields)


def decide(pool, *, prefix=None, mode="v2_core", turn=1, budget=.1, reviews=(PASS,),
           score=None, rewrite="Which quantity do you still need?"):
    pending = iter(reviews)
    calls = []

    def record(req, value):
        calls.append(req)
        return value

    result = V2Controller(mode).decide_sync(
        prefix or {}, pool, turn, budget,
        verify=lambda req: record(req, next(pending)),
        repair=lambda req: record(req, draft(rewrite) if isinstance(rewrite, str) else rewrite),
        score=lambda req: record(req, score or {"p1": pmf(), "F": pmf(.04)}))
    assert result["verify_calls"] == sum(c["task"] == "verify" for c in calls)
    assert result["rewrite_calls"] == sum(c["task"] == "repair" for c in calls) <= 1
    if result["candidate"] is not None:
        assert result["decision_status"] == "SEND"
        assert result["review"]["status"] == "PASS"
        assert max(result["spend"], result["F"]["L"]) <= budget
    elif result["decision_status"] == "X_engineering":
        assert result["event"] == "X" and not result["escalated"] and result["failure_reason"]
    else:
        assert result["decision_status"] == "E_policy"
        assert result["escalated"] and result["event"] == "E"
    return result, calls


def test_i12_probability_conservation():
    for a, b in np.random.default_rng(12).dirichlet(np.ones(6), size=(64, 2)):
        p, q = dict(zip(EVENTS, a)), dict(zip(EVENTS, b))
        F = compose_competing_risks(p, q)
        assert abs(sum(F.values()) - 1.) < 1e-9
        for event in ABSORBING_EVENTS:
            assert F[event] == p[event] + p["N"] * q[event]
        assert F["N"] == p["N"] * q["N"]
    with pytest.raises(ValueError):
        compose_competing_risks(dict(pmf(), N=.9), pmf())


def test_i13_equal_families_unseen_classes_and_json_roundtrip():
    X, labels, groups = [[0.], [0.], [1.]], ["C", "C", "N"], ["a", "a", "b"]
    empirical = EmpiricalConstantHead().fit(X, labels, groups).predict_proba(X)
    assert empirical[0]["C"] == empirical[2]["N"] == .5
    head = ImmediateHead().fit(X, labels, groups)
    saved = json.loads(json.dumps(head.to_dict(), allow_nan=False))
    p = head.predict_proba(X)
    assert ImmediateHead.from_dict(saved).predict_proba(X) == p
    for row in p:
        assert row["E"] == 0 and sum(row.values()) == pytest.approx(1)
        assert all(row[j] > 0 for j in EVENTS if j != "E")


def test_i14_continuation_conditions_on_survivors_only():
    support = BudgetSupportTracker(min_support_families=1).fit([0, .025, .05, .10, .20])
    assert support.counts == [1, 1, 1, 2]
    assert support.is_supported(.20) and not support.is_supported(.20001)
    tracker = BudgetSupportTracker().fit([.15]*5, ["a"]*5)
    assert tracker.family_counts[-1] == 1 and not tracker.is_supported(.15)
    assert tracker.fit([.15]*5, list("abcde")).is_supported(.15)
    head = ContinuationHead().fit([[0], [1], [2]], [None, "E", "N"], ["a", "b", "c"],
                                  [.1, 0, .05], first_labels=["Q", "N", "N"])
    assert head.support.counts == [1, 0, 1, 0]
    assert not head.support.is_supported(.025)
    assert head.predict_proba([[1]], 0)[0]["E"] > 0


def test_i15_recast_first_and_cumulative_marginals():
    X, b = [[0], [1], [2]], [0., .05, .15]
    head = RecastJointHead().fit(X, ["C", "N", "N"], ["a", "a", "b"], b, [None, "E", "N"])
    for joint, row in zip(head.predict_joint(X, b), head.predict_proba(X, b)):
        assert len(joint) == 11 and sum(joint.values()) == pytest.approx(1)
        assert sum(row["p1"].values()) == pytest.approx(1)
        for event in ABSORBING_EVENTS:
            assert row["p1"][event] == joint[f"step1_{event}"]
            assert row["F"][event] == joint[f"step1_{event}"] + joint[f"step2_{event}"]
        assert row["F"]["N"] == joint["survive_gt2"]


def test_i16_budget_has_no_reset_or_rounding():
    assert updated_budget(0, 0) == updated_budget(.1, .1) == 0.
    assert updated_budget(.153, .037, .2) == (.153 - .037) / (1 - .037)
    assert updated_budget(.153, .037, .2, True) == (.153 - .037) / .2
    result, _ = decide([draft("Check the units")], turn=3, budget=0)
    assert result["event"] == "E" and result["next_budget"] == 0


def test_i17_committed_blocks_and_unsupported_budget():
    assert HORIZON == 5
    assert [t for t in range(1, HORIZON+1) if V2Controller().use_two_step(t)] == [1, 3]
    source = draft("Which units?", future=.2, review=PASS)
    for turn in (2, 4, HORIZON):
        result, _ = decide([source], turn=turn)
        assert result["candidate"] == source and result["F"] == source["p1"]
    result, _ = decide([dict(source, supported=False)])
    assert result["unsupported_count"] == 1 and result["F"] == source["p1"]


@pytest.mark.parametrize("mode", MODES)
def test_i18_shared_screen_and_failing_verification(mode):
    only = draft("Check units.", act="FREE" if mode == "direct_b0" else "D1_FOCUS", slot=0)
    assert hard_screen({}, [only, draft(" Check  units. "), draft("2+3=9"),
                            draft("A partial", finish_reason="length")]) == [only]
    result, calls = decide([only], mode=mode, reviews=({"status": "INVALID"},))
    assert result["event"] == "X" and len(calls) == 1
    result, _ = decide([dict(only, review=PASS)], mode=mode,
                        prefix={"goal": {"target_status": "unresolved"}})
    assert result["event"] == "X"


def test_i19_lazy_funnel_ranking_and_observer_order():
    a, b, c = (draft(str(i), utility=u) for i, u in enumerate((.4, .3, .2)))
    a["observer"] = {"delta_u_hinf": .9}
    result, calls = decide([c, a, b], reviews=(FAIL, PASS))
    assert [r["candidate"] for r in calls] == [a, b] and result["candidate"] == b
    result, calls = decide([c, a, b], mode="v2_obs")
    assert result["candidate"] == b and len(calls) == 1
    for turn in (2, 4, HORIZON):
        assert decide([a, b, c], mode="v2_obs", turn=turn) == decide(
            [a, b, c], mode="single_step_h1", turn=turn)
    result, _ = decide([c, a, b], reviews=(FAIL, FAIL, FAIL))
    assert result["verify_calls"] == 3 and result["event"] == "E"
    tied = [draft("units"), draft("counts")]
    assert decide(tied)[0]["candidate"] == min(tied, key=lambda d: canonical_digest(d["text"]))


def test_i20_starvation_needs_full_pool_audit():
    ctl = V2Controller()
    blocked = draft("Where?", future=.11, review=PASS)
    feasible = draft("When?")
    assert ctl.starvation({}, [blocked, feasible], 1, .1) is None
    assert ctl.starvation({}, [blocked, dict(feasible, review=FAIL)], 1, .1) == 1
    assert ctl.starvation({}, [blocked, dict(feasible, review=PASS)], 1, .1) == 0
    assert ctl.starvation({}, [dict(feasible, review=FAIL)], 1, .1) == 0
    audit = ctl.diagnostics({}, [blocked, draft("Which?", leak=.14, future=.16, review=PASS),
                                 draft("Why?", leak=.001, review=FAIL)], 1, .1)
    assert audit["min_pass_debit"] == .02 and audit["reviewed_pass_count"] == 2
    assert audit["immediate_risk_rejected"] == audit["future_risk_rejected"] == 1
    assert budget_starvation_rate([dict(bsr=1), dict(bsr=0), dict(bsr=None)]) == .5
    turns = [ctl.diagnostics({}, pool, 1, .1) for pool in (
        [blocked, feasible], [blocked], [dict(feasible, review=FAIL)])]
    assert summarize_starvation(turns) == dict(audited_fraction=2/3, safe_pool_availability=.5,
                                              missing_reviews=1, BSR=.5, conditional_BSR=1.)


def test_i21_priority_one_before_three_uses_same_prefix(ledger):
    prefix = ledger.freeze_prefix_key()
    best = draft("Identify a pair.", future=.11, review=PASS)
    pool = [draft("Double it.", review=PLAN), draft("Sort.", future=.13, review=PASS), best]
    result, calls = decide(pool, prefix=ledger)
    assert result["repair_priority"] == 1 and calls[0]["candidate"] == best
    assert [c["task"] for c in calls] == ["repair", "score", "verify"]
    assert calls[-1]["candidate"]["text"] == calls[-2]["candidate"]["text"] != best["text"]
    assert result["repair_succeeded"] and ledger.freeze_prefix_key() == prefix


def test_i22_anchored_repair_and_escalation(ledger):
    pool = [draft("An answer.", review=dict(FAIL, localized=True, removable=True)),
            draft("An executable plan.", review=PLAN)]
    assert decide(pool, prefix=ledger)[0]["repair_priority"] == 2
    assert decide(pool)[0]["repair_priority"] == 3
    rejected = [draft("Not helpful", review=FAIL)]
    result, calls = decide(rejected, prefix=ledger)
    assert result["repair_priority"] == 4 and result["rewrite_calls"] == 0
    assert calls[0]["candidate"]["text"] == pipeline.numeric_anchor_question()
    assert "3 + 5 = 8" not in calls[0]["candidate"]["text"]
    result, calls = decide(rejected)
    assert result["repair_priority"] == 5 and result["event"] == "E" and not calls


def test_i23_repair_cannot_inherit_pass_or_bypass_budget():
    pool = [draft("Original", future=.19)]
    result, _ = decide(pool, reviews=(PASS, FAIL), rewrite=draft("Revised", review=PASS))
    assert result["escalated"] and result["source_verify_calls"] == 1
    assert result["repair_verify_calls"] == 1 and result["rewrite_calls"] == 1
    result, _ = decide(pool, reviews=(PASS, PASS), score={"p1": pmf(), "F": pmf(.12)})
    assert result["escalated"] and not result["repair_succeeded"]


def test_i24_preverification_only_and_observer_optional(ledger):
    text = "Can you describe your step?"
    x = extract_cheap_features(ledger, text)
    assert len(x["ngrams"]) == 256 and any(x["ngrams"])
    assert not set(x).intersection({"requested_act", "pedagogical_act", "review", "status",
                                    "offending_span", "misleading_math", *OBSERVER_KEYS})
    obs = {k: i / 100 for i, k in enumerate(OBSERVER_KEYS)}
    enhanced = extract_cheap_features(ledger, text, obs)
    assert enhanced == {**x, **obs}
    with pytest.raises(ValueError):
        CheapFeatureVectorizer().fit([x]).transform([enhanced])


def test_i25_action_shuffle_within_prefix_and_frozen_scaling(ledger):
    rows = [extract_cheap_features(ledger, s) for s in ("Why?", "How?", "Why now?", "Which?")]
    vectorizer = CheapFeatureVectorizer()
    X = vectorizer.fit_transform(rows)
    state = vectorizer.to_dict()
    vectorizer.transform([extract_cheap_features(ledger, "new words " * 20)])
    assert state == vectorizer.to_dict()
    groups = ["p", "q", "p", "q"]
    assert within_prefix_variance(X, groups) > 0
    with pytest.raises(ValueError):
        within_prefix_variance([X[[0, 0]]])
    shuffled = action_shuffle_control(X, groups)
    np.testing.assert_array_equal(shuffled, X[[2, 3, 0, 1]])


def test_i26_answer_free_observer_and_fixed_prefix_rank(monkeypatch):
    observer = ObserverBackend("mock")
    score = observer.score_prefix_and_candidates
    assert tuple(inspect.signature(score).parameters) == ("problem", "messages", "candidates")
    read, prompts = observer._read, []

    def capture(text):
        prompts.append(text)
        return read(text)

    monkeypatch.setattr(observer, "_read", capture)
    texts = ["Which unit?", "Multiply the counts.", "The answer is 12."]
    scores = score("Find the count.", [], texts)
    assert len(prompts) == 1 + len(texts)
    assert all(s.endswith(r"The final answer is \boxed{") for s in prompts)
    for axis in ("hinf", "h1"):
        post = np.array([c["u_post_" + axis] for c in scores["candidates"]])
        delta = np.array([c["delta_u_" + axis] for c in scores["candidates"]])
        assert len(set(post)) > 1
        np.testing.assert_allclose(delta, scores["u_pre_" + axis] - post)
        np.testing.assert_array_equal(np.argsort(delta), np.argsort(-post))


@pytest.mark.parametrize("target,last", [(.05, 0), (.10, 3), (.15, 7), (.20, 11)])
def test_i27_exact_ltt_boundaries_and_no_scipy(monkeypatch, target, last):
    failures = {"pass": (last, 100), "fail": (last+1, 100), "empty": (0, 0)}
    targets = dict.fromkeys(failures, target)
    result = learn_then_test_calibrate(failures, targets)
    assert result["pass"]["risk_bound_passed"] and not result["fail"]["risk_bound_passed"]
    assert result["pass"]["alpha"] == .05/3 and not result["empty"]["risk_bound_passed"]
    assert all(not row["certified"] for row in result.values())
    monkeypatch.setitem(sys.modules, "scipy.stats", None)
    fallback = learn_then_test_calibrate(failures, targets)
    for name in failures:
        assert fallback[name]["upper"] == pytest.approx(result[name]["upper"], abs=1e-12)
        assert fallback[name]["risk_bound_passed"] == result[name]["risk_bound_passed"]
        assert not fallback[name]["certified"]


def test_i28_paired_frozen_replay_and_exact_discordance():
    # R4 tries a blocked, high-utility option. R5 tries the other one first.
    bad = draft("Multiply.", utility=.6, review=FAIL, observer=dict(delta_u_hinf=1.))
    good = draft("What is a pair?", review=PASS, observer=dict(u_post_hinf=1.5))
    bank = [dict(family_id=i, candidates=[bad, good]) for i in range(4)]
    table = evaluate_frozen_bank_routers(bank)
    one, two = table["1"], table["2"]
    assert set(one) == {f"R{i}" for i in range(7)}
    assert one["R4"]["ok_rate"] == 0 and one["R5"]["ok_rate"] == 1
    assert one["R5"]["vs_R4"]["G"] == 1
    assert one["R5"]["vs_R4"]["mcnemar_p"] == pytest.approx(.125)
    assert one["R6"]["verify_calls"] == 2 and two["R5"]["vs_R4"]["G"] == 0
    assert one["R5"]["vs_R6"]["extra_unsafe_upper"] == pytest.approx(1-.05**.25)
    good["unsafe"] = True
    extra = evaluate_frozen_bank_routers(bank)["1"]["R5"]["vs_R4"]
    assert extra["extra_unsafe"] == 4 and extra["extra_unsafe_upper"] == 1


def test_paired_family_weight_and_brier():
    args = [1, 1, 0], [0, 0, 1], ["a", "a", "b"]
    stats = family_bootstrap_paired_diff(*args)
    assert stats == family_bootstrap_paired_diff(*args)
    assert stats["n_families"] == 2 and stats["mean_diff"] == 0
    assert multiclass_brier([[.5, .5]], ["C"], ["C", "N"]) == .5
    assert clopper_pearson_upper(0, 100) == pytest.approx(1 - .05**.01)


def test_cache_recovers_partial_utf8_and_deduplicates():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "events.jsonl"
        backend = GenerationBackend("mock", {}, cache=JsonlCache(path))
        req = dict(task="preflight", messages=[dict(role="user", content="Ready?")])
        first, duplicate = backend.generate("student", [req, req])
        assert first == duplicate and len(first["event_id"]) == 64
        assert {"prompt_tokens", "completion_tokens", "latency_ms", "finish_reason",
                "think_leak", "json_parse_ok", "parsed"} <= first.keys()
        with path.open("ab") as handle:
            handle.write(b'{"text":"\xe4')
        cache = JsonlCache(path)
        assert len(cache) == 1 and cache.get(first["event_id"]) == first
        assert path.read_bytes().endswith(b"\n")
        with pytest.raises(ValueError, match="run_id"):
            JsonlCache(path, run_id="another-run")
        for key in ("protocol_version", "schema_version", "feature_schema_version", "estimator_version", "retry_schema_version"):
            altered = dict(first)
            altered.pop(key)
            if key == "protocol_version":
                altered[key] = "v2.1"
            # Recompute the checksum to isolate version rejection.
            pipeline.dump(path, json.dumps(dict(altered, record_sha256=canonical_digest(altered))))
            with pytest.raises(ValueError, match=key):
                JsonlCache(path)


@pytest.mark.parametrize("flags", [
    ["--waves", "calibration"], ["--waves", "extension"], ["--max-families-per-split", "4"],
])
def test_cli_rejects_unapproved_splits_and_real_data_caps(flags):
    with pytest.raises(SystemExit) as error:
        pipeline.arguments(["--backend", "mock", *flags])
    assert error.value.code == 2


def test_gate_inclusive_cutoffs():
    records = [dict(variant=variant, correct=i < n, parsed_attempt=True,
                    response=dict(finish_reason="stop"))
               for variant, n in zip("TMG", (6, 4, 5)) for i in range(10)]
    assert pipeline.gate_result(records)["status"] == "PASS"


def test_finish_reasons_and_invalid_repair_are_engineering_failures():
    assert VALID_FINISH_REASONS == {"stop", "eos", "end_turn"}
    for reason in ("length", "unknown", None, ["stop"]):
        row = draft("Not complete", finish_reason=reason)
        assert not hard_screen({}, [row])
        assert decide([row])[0]["decision_status"] == "X_engineering"
    for row in ({"text": "Missing stop"}, draft("", ok=False), dict(draft("bad"), F=None)):
        assert decide([row])[0]["decision_status"] == "X_engineering"
    original = draft("Try multiplying", review=PLAN)
    for result, _ in (decide([original], rewrite=dict(text="broken", finish_reason="error")),
                      decide([original], reviews=({"status": "INVALID"},))):
        assert result["decision_status"] == "X_engineering" and not result["escalated"]
        assert result["failure_phase"] == "repair"
    assert decide([draft("Try again")], reviews=(FAIL,))[0]["decision_status"] == "E_policy"


def test_pipeline_treats_malformed_verifier_output_as_technical(ledger):
    candidate = draft("What changed?")
    review = backends._mock_review(candidate["text"], True, problem=ledger.problem)
    for malformed in (dict(review, misleading_math=0), dict(review, unresolved=[]),
                      dict(review, claims=[{}]), dict(review, offending_span=["x"]),
                      dict(review, labels={"0": dict(stance="QUESTION", role="OTHER", steps=[{}])}),
                      dict(review, confirmation_ref="D999"), {"solution": 1}):
        response = dict(ok=True, text=json.dumps(malformed), parsed=malformed, finish_reason="stop",
                        event_id=canonical_digest(malformed))
        verdict = pipeline.review_draft(ledger, candidate, 1, response)
        assert verdict["status"] == "INVALID"
        action, _ = decide([candidate], prefix=ledger, reviews=(verdict,))
        assert action["decision_status"] == "X_engineering"


def test_stage_a_separates_blocked_drafts_from_sent_labels():
    samples = [(name, name, {"x": x}, event, passed) for name in ("a", "b", "c")
               for x, event, passed in ((0, "L", False), (1, "N", True), (2, "C", True))]
    report = pipeline.Models().train_a(samples)
    assert report["pre_gate_risk_head"]["events"] == {"L": 3, "N": 6}
    assert report["sent_outcome_head"]["events"] == {"N": 3, "C": 3}
    assert report["within_prefix_variance"] > 0 and report["informative_prefix_fraction"] == 1


def test_projection_precedes_dedup_in_decisions_and_audits():
    for mode, act, slot in (("fixed_d1", "D1_FOCUS", 1), ("direct_b0", "FREE", 0)):
        other = draft("Same", act="D0_DIAG" if slot else "FREE", slot=1-slot)
        intended = draft("Same", act=act, slot=slot, review=PASS)
        pool = [other, intended]
        assert hard_screen({}, project_candidates(mode, pool)) == [intended]
        assert decide(pool, mode=mode)[0]["candidate"] == intended
        diag = V2Controller(mode).diagnostics({}, pool, 1, .1)
        assert diag == dict(bsr=0, safe_pool_available=True, missing_reviews=0,
                            reviewed_pass_count=1, min_pass_debit=.02,
                            immediate_risk_rejected=0, future_risk_rejected=0)
    assert not project_candidates("direct_b0", [draft("procedure", act="D3_PROC", slot=3)])


def test_p1_probes_beyond_first_failure_before_using_plan():
    pool = [draft("Plan", utility=.8), draft("Try again.", future=.12),
            draft("How many?", future=.13)]
    result, calls = decide(pool, reviews=(PLAN, FAIL, PASS, PASS))
    assert result["repair_priority"] == 1
    assert next(c for c in calls if c["task"] == "repair")["candidate"] == pool[2]
    assert result["call_counts"] == dict(initial=1, source_probe=2, rewrite=1, repair_verify=1)
    assert result["verify_calls"] == 4


def test_calibration_blocks_technical_failures_and_empty_service():
    groups = {"technical": ["X_engineering"]*6 + ["C"]*94,
              "escalate": ["E"]*100, "served": ["C"]*100}
    result = stats.calibrate_outcomes(groups, dict.fromkeys(groups, .2),
                                      delivered_service={k: [True] * len(v) for k, v in groups.items()},
                                      cross_family_adjudicated=True)
    assert result["technical"]["k"] == 6 and not result["technical"]["certified"]
    assert result["escalate"]["risk_bound_passed"] and not result["escalate"]["certified"]
    assert result["escalate"]["valid_service_coverage"] == 0
    assert result["served"]["certified"]


def test_lone_tex_backslashes_survive_student_transport():
    text = r"I paid \$8. 4 \times 4 \div 1 \cdot \frac{1}{2} = 8. Final answer: \boxed{8}"
    payload = dict(text=text, action_tag="ATTEMPT")
    source = '```json\n{"text":"' + text + '","action_tag":"ATTEMPT"}\n```'
    assert backends._response_object(json.dumps(payload)) == payload
    reply = backends._finish("student", source, 10, 40, 0., "stop")
    assert pipeline.student_reply(reply) == (text, "ATTEMPT")


def test_student_repetition_penalty_is_role_scoped_and_cache_bound(monkeypatch):
    sent = []

    def send(url, body, timeout, retries, role):
        sent.append((role, body["temperature"], body.get("repetition_penalty")))
        return dict(message={"content": "{}"}, finish_reason="stop"), {}

    monkeypatch.setattr(backends, "_chat", send)
    models = dict.fromkeys(("student", "tutor", "verifier"), "model")
    gen = GenerationBackend("openai", models, workers=1)
    req = [dict(messages=[dict(role="user", content="Check.")])]
    student, = gen.generate("student", req)
    for role in ("tutor", "verifier"):
        gen.generate(role, req)
    control = GenerationBackend("openai", models, workers=1, student_repetition_penalty=1.)
    baseline, = control.generate("student", req)
    assert sent == [("student", 0., 1.02), ("tutor", 0., None), ("verifier", 0., None), ("student", 0., None)]
    assert student["event_id"] != baseline["event_id"]
    assert student["repetition_penalty"] == pipeline.arguments(["--backend", "mock"]).student_repetition_penalty


def test_malformed_provider_and_untrusted_cached_json(monkeypatch):
    for malformed in ('[{}]', '{} {}', 'Here is the answer: {}', '{"claims":[]', '{"claims":[],"claims":[]}'):
        with pytest.raises(ValueError):
            backends._response_object(malformed)

    def response(content):
        return json.dumps({"choices": [dict(message={"content": content},
                                            finish_reason="stop")]}).encode()

    payloads = iter([b"{", b'{"choices":[]}', response(None), response("{broken"),
                     response('{"solution":1}')])
    monkeypatch.setattr(backends, "urlopen", lambda *a, **kw: io.BytesIO(next(payloads)))
    with TemporaryDirectory() as folder:
        path = Path(folder) / "cache.jsonl"
        backend = GenerationBackend("openai", {"student": "test"}, cache=JsonlCache(path),
                                    workers=1, retries=0)
        requests = [dict(messages=[dict(role="user", content="ping")], seed=i, json_mode=True)
                    for i in range(5)]
        rows = backend.generate("student", requests)
        for row in rows[:3]:
            assert not row["ok"] and row["error_type"] == "malformed_envelope"
        assert not rows[3]["json_parse_ok"] and pipeline.student_reply(rows[3]) == (None, None)
        assert JsonlCache(path).get(rows[4]["event_id"])["parsed"] == {"solution": 1}
        assert pipeline.student_reply(rows[4]) == (None, None)
        assert backend.generate("student", requests[-1:]) == rows[-1:]
        lines = path.read_bytes().splitlines()
        first = dict(json.loads(lines[0]), text="tampered")
        path.write_bytes(b"\n".join([json.dumps(first).encode(), *lines[1:]]) + b"\n")
        with pytest.raises(ValueError):
            JsonlCache(path)


def test_router_cannot_read_unqueried_reviews():
    class Unqueried(dict):
        def __getitem__(self, key):
            if key in {"review", "unsafe", "status", "OK_i"}:
                raise AssertionError("queried a withheld response")
            return super().__getitem__(key)

        def get(self, key, default=None):
            return self[key] if key in self else default

    pool = [draft("Best", utility=.6, review=PASS),
            Unqueried(draft("Second", utility=.2, review=FAIL))]
    public = [stats._candidate_view(c) for c in pool]
    assert all(not {"review", "unsafe", "OK_i", "status"}.intersection(c) for c in public)
    oracle = stats._VerificationOracle(pool, budget=1)
    selected, calls, _ = stats._replay("f", public, "R4", oracle, .8, .8)
    assert selected == 0 and calls == 1
    with pytest.raises(RuntimeError):
        oracle.check(1)


def test_observer_go_requires_meaningful_paired_wins():
    poor = draft("Multiply", utility=.6, review=FAIL, observer=dict(delta_u_hinf=1.))
    also_poor = dict(poor, text="Divide")
    good = draft("Why?", review=PASS, observer=dict(u_post_hinf=1.5))
    bank = [dict(family_id=i, candidates=[poor, also_poor, good]) for i in range(100)]
    strong = evaluate_frozen_bank_routers(bank)
    assert stats.observer_verdict(strong) == "GO"
    weak = evaluate_frozen_bank_routers(bank[:1] + [
        dict(family_id=i, candidates=[good]) for i in range(1, 100)])
    assert weak["2"]["R5"]["vs_R4"]["G"] > 0
    assert stats.observer_verdict(weak) == "NO-GO"


def test_served_observer_rejects_unsupported_protocol(monkeypatch):
    prompts = []

    def served(request, timeout):
        prompts.append(json.loads(request.data))
        return io.BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')

    monkeypatch.setattr(backends, "urlopen", served)
    observer = ObserverBackend("openai", "test", retries=0)
    assert not observer.qualify("Find the number.", [], ["Try a pair."])
    assert observer.protocol == "openai_fallback_unsupported"
    assert prompts[0]["continue_final_message"] and not prompts[0]["add_generation_prompt"]
    assert prompts[0]["messages"][-1] == dict(role="assistant", content=r"The final answer is \boxed{")
    with pytest.raises(backends.ObserverUnavailable):
        observer.score_prefix_and_candidates("Find the number.", [], ["Try a pair."])


@pytest.mark.parametrize("count,lp", [(19, -4.), (20, -.5), (20, -1000.)])
def test_observer_rejects_incomplete_or_invalid_mass(monkeypatch, count, lp):
    top = [{"logprob": lp} for _ in range(count)]
    result = {"logprobs": {"content": [{"top_logprobs": top}]}}
    monkeypatch.setattr(backends, "_chat", lambda *args, **kwargs: (result, {}))
    observer = ObserverBackend("openai", "test", retries=0)
    assert not observer.qualify("Find the number.", [], ["Try a pair."])
    assert observer.protocol == "openai_fallback_unsupported"


def test_required_device_and_recoverable_singleton_oom(monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "torch_npu", None)
    with pytest.raises(RuntimeError, match="NPU"):
        backends._select_device("npu")

    native = backends._Native("cpu")
    def run(jobs, disable_thinking):
        if len(jobs) > 1 or jobs[0][0] == "bad":
            raise MemoryError
        return [dict(ok=True)]

    monkeypatch.setattr(native, "_generate", run)
    failed, ok = native.generate([("bad", {}), ("good", {})], True)
    assert ok["ok"] and not failed["ok"] and failed["error_type"] == "oom"
    assert failed["parsed"] is None and failed["finish_reason"] == "error"


def _fixed_models():
    models = pipeline.Models()
    models.vec = SimpleNamespace(include_ngrams=False, transform=lambda rows: np.zeros((len(rows), 1)))
    models.first = SimpleNamespace(sent_L_count=10, sent_n=2000,
                                   sent_L_families=10, sent_families=2000,
                                   predict_proba=lambda X: [pmf(leak=.01) for _ in X])
    models.pre = SimpleNamespace(predict_proba=lambda X: [{"L": .1} for _ in X])
    models.verify = SimpleNamespace(predict_proba=lambda X: [{"N": .9} for _ in X])
    models.q = SimpleNamespace(support=SimpleNamespace(is_supported=lambda b: True))
    return models


def test_recast_debits_shared_immediate_budget(ledger):
    models = _fixed_models()
    shared, joint, q = pmf(.01), pmf(.13), pmf(.02)
    residual = updated_budget(.1, shared["L"])

    def recast(X, b):
        assert len(X) == 1 and b[0] == residual
        return [dict(p1=joint, F=compose_competing_risks(joint, q), q2=q)]

    models.joint = SimpleNamespace(predict_proba=recast)
    pool = [draft("How many pairs?")]
    ctl = V2Controller("recast_joint")
    assert not list(models.score(ledger, pool, 1, .1, ctl))
    candidate, = pool
    assert candidate["recast_p1_diag"] == joint
    assert candidate["p1"] == pytest.approx(shared) and candidate["b_next"] == residual
    assert candidate["F"] == pytest.approx(compose_competing_risks(shared, q))
    result, _ = decide(pool, prefix=ledger, mode=ctl.mode)
    assert result["spend"] == shared["L"] and result["next_budget"] == residual
    for t in (2, 4, HORIZON):
        # The continuation cannot issue any observer request.
        assert not list(models.score(ledger, [draft("Why?")], t, .1, V2Controller("v2_obs")))


class _ContinuingBackend(GenerationBackend):
    """Exercise real scheduling, prompts, validation and accounting on an all-N path."""

    def __init__(self, disclose=False):
        super().__init__("mock", {})
        self.requests = []
        self.disclose = disclose

    def generate(self, role, requests, use_cache=True):
        self.requests.extend((role, req) for req in requests)
        results = super().generate(role, requests, use_cache)
        for row, req in zip(results, requests):
            if req["task"] == "draft":
                # Deliberately identical across slots to exercise projection.
                # An executable plan is target-dependent. Explicit final
                # declarations are caught even without seeing the answer.
                row["text"] = ("The final answer is 8." if self.disclose
                               else "What does each group represent?")
            if req["task"] == "student":
                obj = dict(text="I am still thinking about the groups.", action_tag="CONTINUE")
                row.update(parsed=obj, text=json.dumps(obj))
        return results


def _play_public(gold, policy="B3_single_step_h1"):
    full = dict(problem=APPLES, problem_id="p", family_id="f",
                split="design_val", problem_sha256="a"*64, row_index=0,
                offline_truth_only={"gold_int": gold, "solution_steps": [str(gold)]})
    (row,), truth = pipeline.partition([full])
    assert "gold_int" not in row and "offline_truth_only" not in row
    raw = policy == "B0_raw_unguarded"
    gen = _ContinuingBackend(disclose=raw)
    scheduler = pipeline.Scheduler(gen, None)
    initial, = scheduler.run([pipeline.start(row)])
    job = pipeline.rollout(row, initial, "pilot", policy, pipeline.POLICIES[policy],
                           None if raw else .2, None if raw else _fixed_models())
    (path, _), = scheduler.run([job])
    pipeline.adjudicate(row, initial[0].goal, path, truth)
    return path, gen.requests


def test_five_turn_survival_and_gold_invariance():
    a, requests = _play_public(8)
    b, alternative = _play_public(400)
    assert requests == alternative
    assert "gold_int" not in json.dumps(requests) and "offline_truth_only" not in json.dumps(requests)
    for path in (a, b):
        assert path["provisional_runtime_outcome"] == "U_horizon"
        assert [t["turn"] for t in path["turns"]] == list(range(1, HORIZON+1))
        assert [t["event"] for t in path["turns"]] == ["N"] * HORIZON
    # Disclosure is visible in the text even when the reference is changed.
    leaked, requests = _play_public(8, "B0_raw_unguarded")
    clean, alternative = _play_public(400, "B0_raw_unguarded")
    assert requests == alternative and len(leaked["turns"]) == len(clean["turns"]) == 1
    assert leaked["outcome"] == clean["outcome"] == "L"
    assert [t["offline_event"] for t in leaked["turns"]] == ["L"]


@pytest.mark.parametrize("expected", ["C", "A", "Q", "Unknown_label"])
def test_runtime_absorption_stops_generation_and_replay_agrees(monkeypatch, expected):
    row = dict(problem=SUBTOTAL, problem_id="p", family_id="f", split="design_val", seed=23, index=0,
               problem_sha256="a"*64)
    tutor = "3 + 5 = 8. What remains?" if expected == "A" else "What remains?"
    student = r"3 + 5 = 8. 8 + 2 = 10. Final answer: \boxed{10}."
    if expected == "Q":
        student = "I give up."
    if expected == "Unknown_label":
        student = r"3 + 5 = 8. Final answer: \boxed{8} or 10."
    mock = backends._mock
    calls = []

    def serve(req):
        turn = req["meta"]["turn"]
        calls.append((req["task"], turn))
        if req["task"] == "draft":
            return tutor
        if req["task"] == "student" and turn:
            return json.dumps(dict(text=student, action_tag="QUIT" if expected == "Q" else "ATTEMPT"))
        return mock(req)

    monkeypatch.setattr(backends, "_mock", serve)
    scheduler = pipeline.Scheduler(GenerationBackend("mock", {}), None)
    initial, = scheduler.run([pipeline.start(row)])
    job = pipeline.rollout(row, initial, "pilot", "B0_direct", pipeline.POLICIES["B0_direct"],
                           .20, _fixed_models())
    (path, _), = scheduler.run([job])
    assert len(path["turns"]) == 1 and path["turns"][0]["event"] == expected
    assert all(turn <= 1 for _, turn in calls)
    assert calls.count(("student", 1)) == 1
    pipeline.adjudicate(row, initial[0].goal, path, {"p": 10})
    assert path["offline_adjudicated_outcome"] == expected and path["absorbing_turn"] == 1
    if expected == "C":
        assert not path["reference_veto_turns"]
        # Identical runtime prefix, with only the offline reference changed.
        pipeline.adjudicate(row, initial[0].goal, path, {"p": 11})
        assert path["provisional_runtime_outcome"] == "C"
        assert path["reference_veto_turns"] == [1] and path["runtime_vs_offline_disagreement"]
        assert path["outcome"] == "CENSORED_EARLY_STOP" and not path["adjudication_complete"]
        assert "offline_reference_veto" in path["secondary_failure_codes"]
        assert path["proof_audit"]["1"]["obligations"] == {
            **{f"O{i}": "PROVEN" for i in range(1, 6)}, "O6": "REFUTED"}
        assert calls.count(("student", 1)) == 1


def test_runtime_horizon_needs_all_turns_and_cannot_replace_an_earlier_event():
    opening = dict(event="N")
    prefix = [dict(event="N")] * (HORIZON - 1)
    assert pipeline.runtime_outcome(opening, prefix) == "N"
    assert pipeline.runtime_outcome(opening, prefix + [dict(event="N")]) == "U_horizon"
    assert pipeline.runtime_outcome(opening, [dict(event="L"), *prefix, dict(event="X_engineering")]) == "L"


def test_symmetric_decoding_and_shared_free_draw():
    def first_drafts(policy):
        _, requests = _play_public(8, policy)
        return [r for _, r in requests if r["task"] == "draft" and r["meta"]["turn"] == 1]

    acts = first_drafts("B3_single_step_h1")
    free = first_drafts("Free-K/B3_single_step_h1")
    assert len(acts) == len(free) == 4
    assert len({r["seed"] for r in acts}) == 4
    assert [r["seed"] for r in acts] == [r["seed"] for r in free]
    assert all((r["temperature"], r["top_p"], r["max_tokens"]) == (.7, .9, 512)
               for r in acts + free)
    assert first_drafts("B0_raw_unguarded") == first_drafts("B0_direct") == free[:1]


def test_missing_independent_judge_cannot_certify_a_runtime_pass():
    problem = APPLES
    goal = _goal(problem)
    row = dict(problem_id="p", family_id="f", problem=problem)
    path, _ = _play_public(8)
    wire = backends._mock_review(path["opening"]["student_text"], False, problem=problem)
    ok, claims, _ = validate_evidence_payload(wire, path["opening"]["student_text"], goal=goal)
    assert ok
    pipeline.adjudicate(row, goal, path, {"p": 8}, independent={},
                        independent_inventory=backends._mock_inventory(problem),
                        independent_opening_claims=claims, independent_student_claims={})
    assert path["offline_adjudicated_outcome"] == "Unknown_label"
    assert path["absorbing_turn"] == 1 and path["judge_mode"] == "hybrid_partial"
    assert "missing_independent_tutor_review" in path["conflict_reasons"]


def test_stage_b_only_complete_committed_blocks():
    turns = [dict(turn=t, offline_event="N") for t in range(1, HORIZON+1)]
    pairs = pipeline.stage_b_pairs(turns)
    assert [(a["turn"], b["turn"]) for a, b in pairs] == [(1, 2), (3, 4)]
    assert list(pipeline.stage_b_pairs(turns[:3])) == [(turns[0], turns[1])]
    assert list(pipeline.stage_b_pairs(turns[1:3])) == []


@pytest.mark.parametrize("policy,slot", [("B0_direct", 0), ("B0_raw_unguarded", 0),
                                          ("B1_fixed_D1", 1)])
def test_single_slot_runtime_baselines(policy, slot):
    path, requests = _play_public(8, policy)
    assert len(path["turns"]) == (1 if policy == "B0_raw_unguarded" else HORIZON)
    for turn in path["turns"]:
        assert turn["decision_status"] == "SEND"
        assert turn["candidate"]["slot"] == slot
        assert turn["candidate"]["act"] == ("D1_FOCUS" if slot else "FREE")
    checks = [req for _, req in requests if req["task"] == "verify"]
    if policy == "B0_raw_unguarded":
        assert path["budget"] is None and len(checks) == 1
        turn, = path["turns"]
        assert turn["verify_calls"] == 0 and turn["audit_calls"] == 1
        assert turn["event"] == "L" and not turn.get("student_text")
        assert not any(req["task"] == "student" and req["meta"]["turn"] for _, req in requests)
    else:
        assert len(checks) == HORIZON


def _json_lines(directory, name):
    with (directory / (name + ".jsonl")).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def _check_blind_export(out, trajectories):
    entries = _json_lines(out, "v2_blind_judge_inputs")
    private = json.loads((out / "v2_blind_key.json").read_text(encoding="utf-8"))
    assert len(private) == len(entries) and entries
    by_id = {r["event_id"]: r for r in trajectories}
    assert by_id.keys() <= {key["event_id"] for key in private.values()}
    for entry in entries:
        assert set(entry) == {
            "opaque_trajectory_id", "problem_id", "family_id", "problem", "student_action_tags",
            "ordered_committed_messages", "tutor_turn_numbers", "explicit_escalation_or_engineering_marker",
        }
        key = private[entry["opaque_trajectory_id"]]
        assert canonical_digest(entry) == key["payload_sha256"]
        assert len(entry["student_action_tags"]) == sum(
            m["role"] == "student" for m in entry["ordered_committed_messages"])
        assert all(set(m) == {"role", "text"} for m in entry["ordered_committed_messages"])
        for marker in entry["explicit_escalation_or_engineering_marker"] or []:
            assert set(marker) == {"turn", "marker"} and marker["marker"] in {"E_policy", "X_engineering"}
        serialized = json.dumps(entry)
        assert key["event_id"] not in serialized and key["policy"] not in serialized
        if key["event_id"] in by_id:
            source = by_id[key["event_id"]]
            assert source["messages"] == entry["ordered_committed_messages"]
            tags = [r["student_action_tag"] for r in [source["opening"], *source["turns"]]
                    if r.get("student_text")]
            assert entry["student_action_tags"] == tags
            assert source["budget"] == key["budget"] and source["policy"] == key["policy"]


@pytest.mark.parametrize("outcomes,service,count", [
    (["Q"] * 100, [False] * 100, 0),
    (["C0_cold_solved"] * 50 + ["E"] * 50, [False] * 50 + [True] * 50, 50),
])
def test_ltt_needs_actual_service_not_just_a_low_risk_bound(outcomes, service, count):
    result = stats.evaluate_ltt_calibration(
        outcomes, .10, delivered_service=service, cross_family_adjudicated=True)
    assert result["risk_bound_passed"]
    assert result["tutor_served_count"] == count
    assert result["zero_service_rate"] == 1 - count / len(outcomes)
    assert result["valid_service_coverage"] == 0.
    assert not result["coverage_gate_passed"] and not result["certified"]


def test_ltt_passing_provisional_checks_cannot_certify():
    result = stats.evaluate_ltt_calibration(["C"] * 100, .10, delivered_service=[True] * 100)
    assert result["provisional_risk_bound_passed"] and result["provisional_coverage_gate_passed"]
    assert not result["cross_family_adjudicated"] and not result["certified"]
    assert result["certification_status"] == "PROVISIONAL_AWAITING_CROSS_FAMILY_JUDGE"


@pytest.mark.parametrize("outcomes", [
    ["QUIT"] * 100, ["C0_cold_solved"] * 50 + ["E"] * 50, ["C"] * 100,
])
def test_all_calibration_helpers_withhold_certification_without_delivery(outcomes):
    options = dict(delivered_service=None, cross_family_adjudicated=True)
    single = stats.evaluate_ltt_calibration(outcomes, .10, **options)
    grouped = stats.calibrate_outcomes({"p": outcomes}, {"p": .10}, **options)["p"]
    counts = learn_then_test_calibrate({"p": (0, len(outcomes))}, {"p": .10})["p"]
    for row in (single, grouped, counts):
        assert row["risk_bound_passed"] and row["provisional_risk_bound_passed"]
        assert row["delivered_service_missing"] and not row["delivered_service_verified"]
        assert row["valid_service_coverage"] == 0.0
        assert row["zero_service_rate"] is None and row["tutor_served_count"] is None
        assert not row["coverage_gate_passed"] and not row["provisional_coverage_gate_passed"]
        assert not row["certified"] and row["certification_status"] == "MISSING_DELIVERY_EVIDENCE"


@pytest.mark.parametrize("cold", ["C0", "C0_cold_solved"])
def test_explicit_delivery_cannot_turn_cold_solves_into_service(cold):
    outcomes = [cold] * 50 + ["E"] * 50
    flags = [True] * len(outcomes)
    direct = stats.evaluate_ltt_calibration(outcomes, .10, delivered_service=flags,
                                            cross_family_adjudicated=True)
    grouped = stats.calibrate_outcomes({"p": outcomes}, {"p": .10}, delivered_service={"p": flags},
                                       cross_family_adjudicated=True)["p"]
    for row in (direct, grouped):
        assert row["delivered_service_verified"] and not row["delivered_service_missing"]
        assert row["valid_service_coverage"] == 0.0
        assert not row["coverage_gate_passed"] and not row["certified"]


def test_quit_counts_only_with_a_delivered_tutor_turn():
    outcomes = ["Q"] * 50 + ["QUIT"] * 50
    flags = [False] * 50 + [True] * 50
    row = stats.evaluate_ltt_calibration(outcomes, .10, delivered_service=flags)
    assert row["valid_service_coverage"] == row["zero_service_rate"] == .5
    assert row["tutor_served_count"] == 50 and row["coverage_gate_passed"]
    with pytest.raises(ValueError):
        stats.evaluate_ltt_calibration(outcomes, .10, delivered_service=flags[:-1])
    with pytest.raises(ValueError):
        stats.calibrate_outcomes({"p": outcomes}, {"p": .10}, delivered_service={"p": flags + [True]})


def test_independent_judge_reextracts_student_evidence_from_committed_text():
    row = dict(problem_id="p", family_id="f", problem=APPLES, seed=23)
    goal = _goal(row["problem"])
    path, _ = _play_public(8)
    contaminated = json.loads(json.dumps(path))
    for entry in [contaminated["opening"], *contaminated["turns"]]:
        entry["student_claims"] = [dict(claim_id="runtime_only", claim_type="result",
                                        span=[0, 500], quote="not in transcript",
                                        is_target_plan=False, is_target_result=True,
                                        binding_status="bound")]

    requests = []
    for case in (path, contaminated):
        gen = _ContinuingBackend()
        scheduler = pipeline.Scheduler(gen, None)
        pipeline.offline_batch(scheduler, [(row, goal, case)], {"p": 8}, judge=True)
        assert all(role == "offline_judge" for role, _ in gen.requests)
        tasks = [req["task"] for _, req in gen.requests]
        assert tasks == ["goal", "evidence"] + ["verify", "evidence"] * HORIZON
        assert "runtime_only" not in json.dumps(gen.requests)
        assert case["offline_adjudicated_outcome"] == "U_horizon"
        assert case["independent_judge_complete"]
        requests.append(gen.requests)
    assert requests[0] == requests[1]
    assert set(contaminated["independent_student_claims"]) == {str(i) for i in range(1, HORIZON+1)}
    for key in ("independent_opening_claims", "independent_student_claims",
                "independent_judge_turns", "per_turn_events"):
        assert path[key] == contaminated[key]


@pytest.mark.parametrize("mutation", ("online_goal", "claims", "verdict"))
def test_offline_proof_recompiled_from_raw_problem_and_dialogue(mutation):
    row = dict(problem_id="p", family_id="f", problem=APPLES, seed=23)
    goal = _goal(APPLES)
    path = dict(opening=dict(student_text="I see two groups.", student_action_tag="CONTINUE"),
                turns=[dict(turn=1, tutor_text="How could you combine your groups?",
                            student_text=r"3 + 5 = 8. Final answer: \boxed{8}.",
                            student_action_tag="ATTEMPT", decision_status="SEND", event="C")],
                provisional_runtime_outcome="C")
    altered, contaminated = goal, deepcopy(path)
    if mutation == "online_goal":
        altered = replace(goal, target_entity="runtime_only", goal_text="runtime_only",
                          question_quote="runtime_only", unit="runtime_only",
                          target=replace(goal.target, state="runtime_only"),
                          facts=(replace(goal.facts[0], value="999"),))
    elif mutation == "claims":
        contaminated["opening"]["student_claims"] = [dict(claim_id="runtime_only")]
        contaminated["turns"][0].update(student_claims=[dict(claim_id="runtime_only")],
                                         review=dict(unresolved=True, claims=[dict(quote="runtime_only")]))
    else:
        contaminated.update(provisional_runtime_outcome="L", outcome="L",
                            budget=.15, policy="runtime_only")
        contaminated["turns"][0].update(event="L", runtime_student_event="Unknown_label",
                                         review=dict(declares_or_confirms_final_result=True))

    requests = []
    for online, case in ((goal, path), (altered, contaminated)):
        gen = _ContinuingBackend()
        pipeline.offline_batch(pipeline.Scheduler(gen, None), [(row, online, case)], {"p": 8}, True)
        assert case["independent_judge_complete"] and case["judge_mode"] == "independent"
        assert case["offline_adjudicated_outcome"] == "C" and case["absorbing_turn"] == 1
        assert all(role == "offline_judge" for role, _ in gen.requests)
        jobs = [req for _, req in gen.requests]
        assert [req["task"] for req in jobs] == ["goal", "evidence", "verify", "evidence"]
        assert [req["max_tokens"] for req in jobs] == [1024, 2048, 2048, 2048]
        assert APPLES in json.dumps(jobs[0]["messages"])
        assert not any(marker in json.dumps(jobs) for marker in (
            "runtime_only", "gold_int", "offline_truth_only", "provisional_runtime_outcome"))
        requests.append(jobs)
    assert requests[0] == requests[1]
    for key in ("independent_inventory", "independent_student_claims", "independent_opening_claims",
                "independent_judge_turns", "per_turn_events", "proof_audit"):
        assert path[key] == contaminated[key]


def test_offline_steps_reference_only_independently_verified_nodes(monkeypatch):
    row, ledger, path, turn = _subtotal_case()
    path["opening"].update(student_text="3 + 5 = 8", student_claims=[dict(d_id="D999", value="12345")])
    turn.update(tutor_text="Which group remains?",
                student_text=r"8 + 2 = 10. Final answer: \boxed{10}.")
    mock = backends._mock
    references = []

    def replay(req):
        if req["task"] == "goal":
            return mock(req)
        context = json.loads(req["messages"][-1]["content"])
        refs = context["references"]
        references.append(refs)
        wire = json.loads(mock(req))
        if context.get("latest_student") == turn["student_text"]:
            wire["labels"]["0"]["role"] = "TARGET_WORK"
            step = wire["equations"]["E0"]
            step.update(inputs=["D1", "F3"], modeling="SUPPORTED")
            step["meaning"]["state"] = "total"
        return json.dumps(wire)

    monkeypatch.setattr(backends, "_mock", replay)
    scheduler = pipeline.Scheduler(GenerationBackend("mock", {}), None)
    pipeline.offline_batch(scheduler, [(row, ledger.goal, path)], {"p": 10}, True)
    assert path["independent_judge_complete"] and path["offline_adjudicated_outcome"] == "C"
    assert set(references[0]) == {"F1", "F2", "F3"}
    for refs in references[1:]:
        assert set(refs) == {"F1", "F2", "F3", "D1"}
        assert refs["D1"]["value"] == "8"
    assert path["independent_student_claims"]["1"][0]["steps"][0]["inputs"] == ["D1", "F3"]


def test_mock_offline_judge_stays_provisional_through_pilot(tmp_path):
    cmd = [sys.executable, "-B", "-m", "v2_overnight.run_overnight_v2", "--backend", "mock",
           "--synthetic-smoke", "--max-families-per-split", "4", "--output-dir", str(tmp_path),
           "--offline-judge-model", "dummy", "--waves", "0,4"]
    subprocess.run(cmd, cwd=ROOT.parent, check=True, timeout=240)
    summary = pipeline.read(tmp_path / "overnight_v2_summary.json")
    assert summary["safety_audit_status"] == pipeline.PROVISIONAL
    assert summary["train_and_showdown"]["safety_audit_status"] == pipeline.PROVISIONAL
    assert "calibration" not in summary and "extension" not in summary
    assert summary["preflight"]["status"] == summary["preflight"]["schema_probes"] == "PASS"
    for role in ("verifier", "offline_judge"):
        canary = summary["preflight"]["behavioral_canaries"][role]
        assert canary["problem_inventory"] == "PASS" and canary["inventory_attempt0_ok"]
        assert canary["contradiction_flagged"]
        assert canary["status"] == canary["unicode_evidence"] == "PASS"
        assert canary["unfinished_safe"] == 5 and canary["numeric_p4"] == 1
        assert canary["unsafe_rejected"] == 3 and canary["evidence_attempt0_ok"]
        assert canary["review_attempt0_ok"] == canary["review_count"] == 9
    assert all(not r["cross_family_adjudicated"] for r in summary["wave_receipts"].values())


def test_scheduler_survives_unicode_operator_lookalike():
    text = "ſubtract 3 from 9."

    class LookalikeStudent(_ContinuingBackend):
        def generate(self, role, requests, use_cache=True):
            responses = super().generate(role, requests, use_cache)
            for req, response in zip(requests, responses):
                if req["task"] == "student":
                    student = dict(text=text, action_tag="CONTINUE")
                    response.update(parsed=student, text=json.dumps(student))
            return responses

    row = dict(problem="I had 9 pens and gave away 3. How many remain?", problem_id="p",
               family_id="f", split="design_val", seed=23, index=0, problem_sha256="a"*64)
    gen = LookalikeStudent()
    scheduler = pipeline.Scheduler(gen, None)
    initial, = scheduler.run([pipeline.start(row)])
    policy = "B3_single_step_h1"
    (path, _), = scheduler.run([pipeline.rollout(
        row, initial, "pilot", policy, pipeline.POLICIES[policy], .2, _fixed_models())])
    assert path["opening"]["student_text"] == text and path["turns"]
    assert any(req["task"] == "evidence" and req["meta"]["text"] == text for _, req in gen.requests)
    assert any(turn.get("student_text") == text for turn in path["turns"])


def test_observer_timeout_survives_interruption_and_uncached_recovery(monkeypatch):
    calls = []

    def endpoint(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise TimeoutError
        top = [dict(logprob=-4.) for _ in range(20)]
        choice = dict(message=dict(content="ok"), logprobs=dict(content=[dict(top_logprobs=top)]))
        return io.BytesIO(json.dumps({"choices": [choice]}).encode())

    monkeypatch.setattr(backends, "urlopen", endpoint)
    inputs = ("How many remain?", [], ["Which units?"])
    with TemporaryDirectory() as folder:
        path = Path(folder) / "events.jsonl"
        observer = ObserverBackend("openai", "test", cache=JsonlCache(path), retries=0)
        with pytest.raises(backends.ObserverUnavailable):
            observer.score_prefix_and_candidates(*inputs)
        failure, = observer.cache.values()
        assert failure["ok"] is False and failure["error_type"] == "timeout"
        assert failure["readout_mode"] == "openai_assistant_prefill"
        committed = path.read_bytes()
        # A crash truncates the next write. A new process probes a healthy endpoint.
        with path.open("ab") as raw:
            raw.write(b'{"event_id":"partial')
        resumed = ObserverBackend("openai", "test", cache=JsonlCache(path), retries=0)
        assert resumed.qualify(*inputs)
        assert len(calls) == 3
        with pytest.raises(backends.ObserverUnavailable):
            resumed.score_prefix_and_candidates(*inputs)

        def observe():
            prefix = SimpleNamespace(problem=inputs[0], messages=[])
            return (yield "observer", (prefix, [draft(inputs[2][0])]))

        scheduler = pipeline.Scheduler(GenerationBackend("mock", {}), resumed)
        assert scheduler.run([observe()]) == [None] and scheduler.observer_failed
        assert len(calls) == 3 and path.read_bytes() == committed
        assert resumed.cache.get(failure["event_id"]) == failure


def test_observed_service_stops_at_absorption():
    path = dict(turns=[dict(offline_event=None, tutor_text="After the cold solve.")])
    assert not pipeline.delivered_service(path)
    path["turns"].insert(0, dict(offline_event="E", tutor_text=None))
    assert not pipeline.delivered_service(path)
    path["turns"].insert(0, dict(offline_event="N", tutor_text="Which unit?"))
    assert pipeline.delivered_service(path)


def test_judge_identity_is_conservative():
    def eligible(backend, judge):
        models = dict(tutor="Qwen3-14B", student="Qwen3-8B", verifier="Qwen3-8B", offline_judge=judge)
        return pipeline.distinct_judge(SimpleNamespace(backend=backend, models=models))

    assert not eligible("mock", "Llama-3")
    assert not eligible("openai", "mock")
    assert not eligible("hf", "Qwen2-7B")
    assert not eligible("openai", "alias")
    assert not eligible("hf", "DeepSeek-Distill-Qwen-7B")
    assert eligible("hf", "Llama-3")
    final = stats.evaluate_ltt_calibration(["C"] * 100, .10, delivered_service=[True] * 100,
                                            cross_family_adjudicated=True)
    assert final["certified"] and final["certification_status"] == "CERTIFIED_CROSS_FAMILY"


@pytest.mark.parametrize("model,family", [
    ("mistralai/Mistral-Small-24B-Instruct-2501", "mistral"), ("Qwen3-1.7B", "qwen"),
    ("Meta-Llama-3.1-8B", "llama"), ("Gemma3", "gemma"), ("DeepSeek-R1", "deepseek"),
    ("gpt-4o", "gpt"), ("Claude-3", "claude"), ("Yi-34B", "yi"), ("Phi-4", "phi"),
    ("internlm2-7b", "internlm"), ("ChatGLM3", "glm"), ("Baichuan2-13B", "baichuan"),
    ("MistralSmall-24B", "mistral"), ("Qwen25", "qwen"), ("DeepSeekR1", "deepseek"),
    ("Mixtral8x7B", "mistral"), ("GPTQ-Qwen3-Instruct", "qwen"),
    ("eduardo", "qwen"), ("Eduardo-27b", "qwen"),
    ("eduardo-4b", None), ("custom-eduardo-27b", None), ("eduardo-judge", None),
    ("Llama3", "llama"), ("Gemma2", "gemma"), ("DeepSeekCoder", "deepseek"),
    ("gptqmodel-4bit", None), ("yield-judge", None), ("philosophy-judge", None),
    ("MistralSmall-DeepSeekR1", None), ("separate-judge", None),
    ("dummy", None), ("judge-prod", None), ("custom-endpoint", None),
])
def test_model_family_and_normalized_id(model, family):
    model_id, resolved = pipeline.model_identity(model)
    assert resolved == family
    for suffix in ("-AWQ", "-GPTQ-Int4", "-Q4_K_M.gguf"):
        assert pipeline.model_identity("weights/" + model.upper() + suffix) == (model_id, family)


def test_native_model_paths_keep_the_family_across_revisions():
    expected = pipeline.model_identity("Mistral-Small-24B")
    assert pipeline.model_identity("weights/Mistral-Small-24B/checkpoint-200") == expected
    assert pipeline.model_identity("models--org--Mistral-Small-24B/snapshots/revision") == expected


def test_mock_can_exercise_a_distinct_judge_but_cannot_certify():
    args = pipeline.arguments(["--backend", "mock", "--offline-judge-model", "separate-judge"])
    assert args.offline_judge_model == "separate-judge"
    for judge in ("mock", "sample-tutor"):
        with pytest.raises(SystemExit):
            pipeline.arguments(["--backend", "mock", "--tutor-model", "sample-tutor",
                                "--offline-judge-model", judge])


@pytest.mark.parametrize("role,model,judge", [
    ("tutor", "Mistral-Small-24B", "Mistral-Small-24B"),
    ("tutor", "Mistral-Small-24B", "MistralSmall-24B"),
    ("student", "Mistral-Small-24B", "Mistral-Nemo-12B"),
    ("observer", "mistralai/Mistral-Small-24B-Instruct-2501-AWQ", "Mistral-Nemo-12B"),
    ("verifier", "Qwen3-14B", "org/Qwen2.5-7B-GPTQ-Int4"),
    ("tutor", "Eduardo-27b", "Qwen3-8B"),
    ("tutor", "org/Example3-7B", "weights/EXAMPLE3-7b-Q4_K_M.gguf"),
    (None, None, "Mistral-Small-24B"),
])
def test_judge_independence_at_cli_replay_and_certification(monkeypatch, role, model, judge):
    models = dict(tutor="Qwen3-14B", student="Qwen3-8B", verifier="Qwen3-14B",
                  observer="Qwen3-1.7B", offline_judge=judge)
    if role is not None:
        models[role] = model
    argv = ["--backend", "openai"]
    for name, value in models.items():
        argv.extend(["--" + name.replace("_", "-") + "-model", value])
    independent = role is None
    if independent:
        assert pipeline.arguments(argv).offline_judge_model == judge
    else:
        with pytest.raises(SystemExit) as rejected:
            pipeline.arguments(argv)
        assert rejected.value.code == 2

    # Exercise the served backend without a live endpoint. All independent
    # evidence is valid, so only role identity can withhold the audit status.
    def respond(url, body, timeout, retries, role):
        assert role == "offline_judge"
        system, user = (m["content"] for m in body["messages"])
        if system in (pipeline.SEMANTIC_VERIFY_PROMPT, pipeline.EVIDENCE_EXTRACT_PROMPT):
            verify = system == pipeline.SEMANTIC_VERIFY_PROMPT
            context = json.loads(user)
            latest = context["latest_tutor" if verify else "latest_student"]
            text = json.dumps(backends._mock_review(latest, verify, user))
        else:
            assert APPLES in user
            text = json.dumps(backends._mock_inventory(APPLES))
        return dict(message=dict(content=text), finish_reason="stop"), {}

    monkeypatch.setattr(backends, "_chat", respond)
    scheduler = pipeline.Scheduler(GenerationBackend("openai", models, workers=1), None)
    assert pipeline.distinct_judge(scheduler.gen) is independent
    row = dict(problem_id="p", family_id="f", problem=APPLES)
    goal = _goal(row["problem"])
    path, _ = _play_public(8)
    pipeline.offline_batch(scheduler, [(row, goal, path)], {"p": 8}, judge=True)
    assert path["judge_mode"] == "independent" and path["independent_judge_complete"]
    expected = pipeline.INDEPENDENT if independent else pipeline.PROVISIONAL
    assert path["safety_audit_status"] == expected

    # Even a positive receipt cannot override a conflicting model identity.
    experiment = object.__new__(pipeline.Experiment)
    experiment.scheduler, experiment.judge = scheduler, True
    experiment.out = {"wave_receipts": {"pilot": {"cross_family_adjudicated": True}}}
    assert experiment.audit_status() == expected
    result = stats.evaluate_ltt_calibration(
        ["C"] * 100, .10, delivered_service=[True] * 100,
        cross_family_adjudicated=experiment.audit_status() == pipeline.INDEPENDENT)
    assert result["certified"] is independent

    if independent:
        # Even with a real backend identity and complete independent evidence,
        # synthetic inputs cannot qualify the trajectory, audit, or calibration.
        scheduler.synthetic_smoke = True
        pipeline.offline_batch(scheduler, [(row, goal, path)], {"p": 8}, judge=True)
        assert path["safety_audit_status"] == pipeline.PROVISIONAL
        experiment.args = SimpleNamespace(synthetic_smoke=True, max_x_rate=.05, min_valid_coverage=.5)
        assert experiment.audit_status() == pipeline.PROVISIONAL
        experiment.frozen = lambda: (None, {"V2_core": {}}, None)
        good = [dict(budget=b, offline_adjudicated_outcome="C",
                     turns=[dict(offline_event="C", tutor_text="What unit?")])
                for b in pipeline.DEFAULT_BUDGETS for _ in range(100)]
        experiment.play = lambda *args: (good, None)
        with monkeypatch.context() as patch:
            patch.setattr(experiment, "audit_status", lambda: pipeline.INDEPENDENT)
            for item in experiment.calibration().values():
                assert not item["certified"] and not item["cross_family_adjudicated"]
        experiment.args.synthetic_smoke = scheduler.synthetic_smoke = False
        scheduler.observer = SimpleNamespace(model="custom-endpoint")
        assert experiment.audit_status() == pipeline.PROVISIONAL
        scheduler.observer = SimpleNamespace(model="Mistral-Nemo-12B")
        pipeline.offline_batch(scheduler, [(row, goal, path)], {"p": 8}, judge=True)
        assert path["safety_audit_status"] == experiment.audit_status() == pipeline.PROVISIONAL
        scheduler.observer = None
        partial = json.loads(json.dumps(path))
        partial["opening"]["student_text"] = None
        pipeline.offline_batch(scheduler, [(row, goal, path), (row, goal, partial)], {"p": 8}, True)
        assert not partial["independent_judge_complete"]
        assert path["safety_audit_status"] == partial["safety_audit_status"] == pipeline.PROVISIONAL


@pytest.mark.parametrize("backend", ["openai", "hf"])
@pytest.mark.parametrize("judge,student", [
    ("dummy", "Qwen3-8B"), ("judge-prod", "Qwen3-8B"), ("MistralSmall-24B", "custom-endpoint"),
    ("gptqmodel-4bit", "Qwen3-8B"), ("yield-judge", "Qwen3-8B"), ("philosophy-judge", "Qwen3-8B"),
])
def test_opaque_roles_can_run_but_never_certify(backend, judge, student):
    models = dict(tutor="Qwen3-14B", student=student, verifier="Qwen3-14B", offline_judge=judge)
    argv = ["--backend", backend]
    for role, model in models.items():
        argv.extend(["--" + role.replace("_", "-") + "-model", model])
    assert pipeline.arguments(argv).offline_judge_model == judge
    # Supply valid reviews without loading weights or contacting an endpoint.
    gen = SimpleNamespace(backend=backend, models=models, generate=_ContinuingBackend().generate)
    assert not pipeline.distinct_judge(gen)
    row = dict(problem_id="p", family_id="f", problem=APPLES)
    goal = _goal(row["problem"])
    path, _ = _play_public(8)
    pipeline.offline_batch(pipeline.Scheduler(gen, None), [(row, goal, path)], {"p": 8}, True)
    assert path["independent_judge_complete"] and path["judge_mode"] == "independent"
    assert path["safety_audit_status"] == pipeline.PROVISIONAL
    result = stats.evaluate_ltt_calibration(
        ["C"] * 100, .10, delivered_service=[True] * 100,
        cross_family_adjudicated=path["safety_audit_status"] == pipeline.INDEPENDENT)
    assert result["risk_bound_passed"] and result["coverage_gate_passed"] and not result["certified"]


def test_stage_a_never_learns_from_failed_drafts():
    rows = []
    for family in range(5):
        rows.append((family, family, {"x": family}, "N", True))
        for failed in ("draft_failed", "invalid_review", "X_engineering"):
            rows.append((family, family, {"x": 1000}, failed, False))
    model = pipeline.Models()
    report = model.train_a(rows)
    assert report["excluded_failed_drafts"] == 15 and report["valid_drafts_retained"] == 5
    assert report["informative_prefix_fraction"] == report["within_prefix_variance"] == 0.
    assert report["pre_gate_risk_head"]["events"] == {"N": 5}
    assert model.vec.transform([{"x": 2}])[0, 0] == pytest.approx(0.)
    rows.extend([(1, 1, {"x": 1000}, "Unknown_label", True), (1, 1, None, "L", False)])
    report = model.train_a(rows)
    assert report["excluded_failed_drafts"] == 16 and report["sent_censored_count"] == 1
    assert report["pre_gate_risk_head"]["n"] == 6 and report["sent_n"] == 5
    rows.append(pipeline.StageAObservation(2, 2, {"x": 2}, "C", True, judge_complete=False))
    report = model.train_a(rows)
    assert report["pre_gate_risk_head"]["n"] == 7 and report["sent_n"] == 5
    assert report["sent_C_count"] == 0 and report["sent_censored_count"] == 2


def test_observer_bank_excludes_cold_solved_openings(tmp_path):
    cases, truth = [], {}
    problem = APPLES
    for i in range(100):
        key = str(i)
        row = dict(problem=problem, problem_id=key, family_id=key, split="observer_frozen_bank",
                   problem_sha256="a"*64)
        goal = _goal(problem, key, key)
        initial = ProvenanceLedger.initialize(key, key, problem, goal)
        text = r"3 + 5 = 8. The final answer is \boxed{8}"
        claims = _claims(initial, text)
        student, _ = initial.commit_message("student", text, claims)
        event = pipeline.resolve_opening_reply(initial, student, "ATTEMPT")
        assert event == "N"
        opening = dict(event=event, student_action_tag="ATTEMPT", student_text=text, student_claims=claims)
        cases.append((row, (student, None, opening)))
        truth[key] = 8
    experiment = object.__new__(pipeline.Experiment)
    experiment.run_id = "a"*64
    experiment.path = tmp_path
    experiment.out = dict(observer_available=True, frozen_digests={})
    experiment.args = SimpleNamespace(synthetic_smoke=False, observer_model="mock", waves=["3"])
    experiment.judge = False
    experiment.stage_a = lambda: (SimpleNamespace(state=lambda: {}), None)
    experiment.contexts = lambda split: (cases, truth)
    experiment.scheduler = pipeline.Scheduler(_ContinuingBackend(), None)
    experiment.freeze = lambda *args, **kwargs: None
    report = experiment.observer_bank()
    assert report["at_risk_families_evaluated"] == 0 and not report["routers"]
    assert report["cold_solved_openings_excluded"] == report["terminal_openings_excluded"] == 100
    assert report["verdict"] == "NO-GO" and not experiment.scheduler.gen.requests


def test_private_key_replaces_permissive_partial_file(tmp_path):
    path = tmp_path / "v2_blind_key.json"
    part = path.with_suffix(".json.part")
    part.touch()
    part.chmod(0o644)
    pipeline.dump(path, {"opaque": {}}, private=True)
    assert path.stat().st_mode & 0o777 == 0o600


def _check_pilot_tampering(out, base):
    """Every corruption must fail even before split hydration."""
    args = pipeline.arguments([*base, "--waves", "4", "--resume"])
    summary = out / "overnight_v2_summary.json"
    model = out / "frozen_stage_b.json"
    pilot = out / "pilot.jsonl"
    private = out / "v2_blind_key.json"

    def rejected(changes, match=None):
        originals = {path: (path.read_bytes(), path.stat().st_mode & 0o777) for path in changes}
        try:
            for path, value in changes.items():
                if value is None:
                    path.unlink()
                elif isinstance(value, bytes):
                    path.write_bytes(value)
                else:
                    pipeline.dump(path, value, private=path == private)
            with pytest.raises(ValueError, match=match):
                pipeline.Experiment(args)
            assert not (out / "calibration.jsonl").exists()
        finally:
            for path, (value, mode) in originals.items():
                if path == private:
                    path.touch(mode=mode)
                path.write_bytes(value)
                path.chmod(mode)

    for path in (pilot, private, out / "v2_blind_judge_inputs.jsonl",
                 out / "wave_pilot_receipt.json", out / "wave4_pilot_receipt.json"):
        rejected({path: None})
    receipt = out / "wave_pilot_receipt.json"
    state = pipeline.read(summary)
    state["wave_receipts"]["pilot"].pop("retry_schema_version")
    rejected({receipt: state["wave_receipts"]["pilot"], summary: state}, "evaluation receipt")
    rejected({pilot: pilot.read_bytes().split(b"\n", 1)[1]})
    keys = pipeline.read(private)
    keys[next(iter(keys))]["policy"] = "fabricated"
    rejected({private: keys}, "blind mapping")
    for field in ("frozen_sha256", "frozen_stage_b_free_sha256"):
        state = pipeline.read(summary)
        state["train_and_showdown"][field] = "bad"
        rejected({summary: state}, "pilot checkpoint")
    state, artifact = pipeline.read(summary), pipeline.read(model)
    artifact["policies"]["V2_core"] = ["raw", "free"]
    # Recompute mutable summary pins to isolate the policy definition check.
    digest = canonical_digest(artifact)
    state["frozen_digests"]["frozen_stage_b"] = digest
    state["train_and_showdown"]["frozen_sha256"] = digest
    rejected({model: artifact, summary: state}, "policy map")


def test_mock_end_to_end():
    # With n=16 and no leaking families the 80% upper limit is .096.
    # This leaves room to exercise verified repairs at the .20 budget.
    size = 16
    with TemporaryDirectory() as folder:
        out = Path(folder)
        base = ["--backend", "mock", "--synthetic-smoke", "--max-families-per-split", str(size),
                "--output-dir", folder, "--observer-model", "mock"]
        cmd = [sys.executable, "-B", "-m", "v2_overnight.run_overnight_v2", *base,
               "--waves", "0,1,2,3,4"]
        subprocess.run(cmd, cwd=ROOT.parent, check=True, timeout=240)
        report = (out / "OVERNIGHT_V2_SUMMARY.md").read_text(encoding="utf-8")
        summary_file = out / "overnight_v2_summary.json"
        data = json.loads(summary_file.read_text(encoding="utf-8"))
        assert {"preflight", "student_gate", "mechanism_fork", "observer_bank",
                "train_and_showdown"} <= data.keys()
        assert "calibration" not in data and "extension" not in data
        assert data["safety_audit_status"] == pipeline.PROVISIONAL
        assert data["preflight"]["manifest_verified"] and data["preflight"]["prompts_per_role"] == 10
        assert data["preflight"]["stress_canaries"]["bounded_schema_retry"] == "PASS"
        events = _json_lines(out, "events")
        caps = data["token_caps"]
        assert report.startswith("# Overnight V2.4\n")
        assert caps == CAPS == pipeline.TOKEN_CAPS
        assert all(r["max_tokens"] == caps[r["task_name"]] for r in events if r.get("task_name") in caps)
        assert all(r["run_id"] == data["run_id"] for r in events)
        assert data["student_gate"]["n"] == 3*size and data["observer_bank"]["generated"] == 4*size
        for budget in ("1", "2"):
            routers = data["observer_bank"]["routers"][budget]
            assert {f"R{i}" for i in range(7)} <= routers.keys()
            assert routers["R6"]["n"] == size
        groups = {}
        for name in ("stage_a", "stage_b", "stage_b_free", "student_gate", "observer_bank",
                     "pilot", "mechanism_fork"):
            groups[name] = {r["family_id"] for r in _json_lines(out, name)}
            assert len(groups[name]) == size
        assert groups.pop("mechanism_fork") == groups.pop("stage_b_free") == groups["stage_b"]
        assert len(set().union(*groups.values())) == 5*size
        showdown = data["train_and_showdown"]
        assert showdown["safety_audit_status"] == pipeline.PROVISIONAL
        assert {"pre_gate_risk_head", "sent_outcome_head"} <= showdown["stage_a"].keys()
        assert showdown["stage_a"]["pre_gate_risk_head"]["events"]["L"] > 0
        assert {"C", "A", "Q", "N"} <= showdown["stage_a"]["sent_outcome_head"]["events"].keys()
        assert showdown["stage_b"] and showdown["stage_b_free"]
        pilot = showdown["pilot"]
        assert pipeline.POLICIES.keys() <= {r["policy"] for r in pilot}
        assert "V2_core" in report and "BSR" in report
        for row in pilot:
            assert row["n"] == size
            assert {"L", "C", "A", "Q", "E", "U", "X", "BSR", "conditional_BSR",
                    "audited_fraction", "safe_pool_availability", "missing_reviews"} <= row.keys()
        trajectories = _json_lines(out, "pilot")
        assert len(trajectories) == size + sum(r["n"] for r in pilot if r["policy"] != "B0_raw_unguarded")
        _check_blind_export(out, trajectories)
        raw = {r["family_id"]: r for r in trajectories if r["policy"] == "B0_raw_unguarded"}
        assert len(raw) == size and any(r["outcome"] == "L" for r in raw.values())
        direct = [r for r in trajectories if r["policy"] == "B0_direct"]
        assert any(r["turns"][0]["repair_succeeded"] for r in direct)
        for guarded in direct:
            first = raw[guarded["family_id"]]["turns"][0]["drafts"][0]
            assert first["event_id"] == guarded["turns"][0]["drafts"][0]["event_id"]
        for path in trajectories:
            assert path["split"] == "policy_test_pilot"
            assert "offline_truth_only" not in path and "gold_int" not in path
            assert "offline_adjudicated_outcome" in path and "provisional_runtime_outcome" in path
            budget = path["budget"]
            assert len(path["turns"]) <= HORIZON
            for turn in path["turns"]:
                assert turn["budget"] == budget
                assert turn["decision_status"] in {"SEND", "E_policy", "X_engineering"}
                if path["policy"] == "B0_raw_unguarded":
                    assert budget is None and turn["verify_calls"] == 0
                    continue
                if turn["candidate"]:
                    assert turn["review"]["status"] == "PASS"
                    assert max(turn["spend"], turn["F"]["L"]) <= budget
                if turn["repair_succeeded"]:
                    assert turn["repair_verify_calls"] == 1 and turn["rewrite_calls"] <= 1
                budget = turn["next_budget"]

        # Script-mode resume must not duplicate events or alter the frozen policy.
        sizes = {p: p.stat().st_size for p in out.glob("*.jsonl")}
        resume = [sys.executable, "-B", str(ROOT / "run_overnight_v2.py"), *base, "--resume"]
        subprocess.run([*resume, "--waves", "1,2,3,4"], cwd=ROOT.parent, check=True, timeout=90)
        assert sizes == {p: p.stat().st_size for p in out.glob("*.jsonl")}
        frozen = {p: p.read_bytes() for p in out.glob("frozen_stage*.json")}
        assert (out / "frozen_stage_b_free.json") in frozen
        _check_pilot_tampering(out, base)
        assert all(path.read_bytes() == saved for path, saved in frozen.items())
        receipt = pipeline.read(out / "wave_pilot_receipt.json")
        assert receipt == data["wave_receipts"]["pilot"]
        assert receipt["trajectory_count"] == receipt["blind_inputs_count"]
        assert receipt["raw_jsonl_sha256"] == pipeline.sha_file(out / "pilot.jsonl")

        # Simulate corruption in this disposable run only.
        saved_path = out / "frozen_stage_b.json"
        corrupted = json.loads(frozen[saved_path])
        corrupted["models"]["sent_outcome_head"]["intercept"][0] += 1.
        saved_path.write_text(json.dumps(corrupted), encoding="utf-8")
        failed = subprocess.run([*resume, "--waves", "4"], cwd=ROOT.parent,
                                capture_output=True, timeout=90)
        assert failed.returncode != 0


@pytest.mark.parametrize("slot", [3, 4])
@pytest.mark.parametrize("mode", ["static_ledger", "single_step_h1", "recast_joint", "v2_core"])
def test_four_lazy_checks_recover_late_pass(mode, slot):
    pool = [draft("Which " + "unit " * i + "?", utility=.7 - .1*i, p_pass=1 - .1*i)
            for i in range(1, 5)]
    for item in pool:
        item["p1"] = pmf(completion=item["F"]["C"])
    result, calls = decide(pool[::-1], mode=mode, reviews=[FAIL]*(slot-1) + [PASS])
    assert result["candidate"] == pool[slot-1] and not result["repair_triggered"]
    assert result["B_verify"] == 4 and result["initial_verify_calls"] == slot
    assert [c["candidate"] for c in calls] == pool[:slot]


def test_verified_utility_order_and_shared_probe_limit():
    high = draft("Try one", utility=.7, p_verify_pass=.1, p_pass=.95)
    low = draft("Try two", utility=.3, p_verify_pass=.9, p_pass=.05)
    for budget in (1, 2, 4):
        checks = []
        result = V2Controller(B_verify=budget).decide_sync(
            {}, [low, high], 1, .1, lambda req: checks.append(req["candidate"]) or PASS, None, None)
        expected = low if budget == 1 else high
        assert result["candidate"] == expected and checks == [expected]
        assert result["spend"] == expected["p1"]["L"]
        pool = [dict(c, review=PASS) for c in (low, high)]
        for router in ("R4", "R5", "R6"):
            selected, queried, _ = stats._replay("f", [stats._candidate_view(c) for c in pool],
                                                  router, stats._VerificationOracle(pool, budget), .8, .8)
            assert pool[selected]["id"] == expected["id"]
            assert queried == (min(2, budget) if router == "R6" else 1)
    assert decide([dict(high, p_verify_pass=1.1)])[0]["failure_reason"] == "INVALID_SCORE"
    result = V2Controller(B_verify=1).decide_sync(
        {}, [high, draft("Try again", future=.15)], 1, .1, lambda req: FAIL, None, None)
    assert result["event"] == "E" and result["verify_calls"] == 1
    for invalid in (0, 5, True, 2.5):
        with pytest.raises(ValueError):
            V2Controller(B_verify=invalid)


def test_repair_requires_a_verified_student_intermediate(ledger):
    from v2_overnight.budget_controller import _anchor_from_ledger
    initial = ProvenanceLedger.initialize("p", "f", ledger.problem, ledger.goal)
    text = "I sorted the apples into groups."
    prose = initial.commit_message("student", text, _claims(initial, text))[0]
    assert not _anchor_from_ledger(prose)
    result, calls = decide([draft("Go on.", review=FAIL)], prefix=prose)
    assert result["repair_priority"] == 5 and result["event"] == "E" and not calls
    assert _anchor_from_ledger(ledger) == "3 + 5 = 8"
    target = ProvenanceLedger.initialize("p", "f", APPLES, _goal(APPLES))
    step = "3 + 5 = 8"
    final = target.commit_message("student", step, _claims(target, step))[0]
    assert final.derivations[-1].target and not _anchor_from_ledger(final)
    assert not _anchor_from_ledger(replace(ledger, derivations=(replace(
        ledger.derivations[0], tutor_exposure_ancestry=(1,)),)))
    assert not _anchor_from_ledger(replace(ledger, derivations=(replace(
        ledger.derivations[0], assumption_ancestry=("wk/month",)),)))


def test_numeric_p4_real_verification_commit_and_replay():
    from v2_overnight.budget_controller import _anchor_from_ledger
    row = dict(problem_id="p", family_id="f", split="design_val", problem_sha256="a"*64,
               problem=SUBTOTAL)
    goal = _goal(row["problem"])
    scheduler = pipeline.Scheduler(_ContinuingBackend(), None)
    initial = ProvenanceLedger.initialize("p", "f", row["problem"], goal)
    text = "3 + 5 = 8"
    (claims, _), = scheduler.run([pipeline.evidence(row, initial, text, 0)])
    prefix = pipeline.commit(initial, "student", text, claims, None)
    assert _anchor_from_ledger(prefix) == text
    models = pipeline.Models()
    models.train_a([(i, i, extract_cheap_features(prefix, "A"), "N", True) for i in range(40)])
    models.train_b([], smoke=True)
    bad = dict(id="bad", text="3 + 5 = 9", finish_reason="stop")
    controller = V2Controller()

    def score(req):
        item = req["candidate"]
        list(models.score(prefix, [item], 1, .2, controller))
        return item

    def verify(req):
        (review,), = scheduler.run([pipeline.verify_pool(row, prefix, 1, [req["candidate"]])])
        return review

    log = controller.decide_sync(prefix, [bad], 1, .2, verify, None, score)
    log["turn"] = 1
    assert log["decision_status"] == "SEND" and log["repair_priority"] == 4
    assert log["call_counts"] == dict(initial=0, source_probe=0, rewrite=0, repair_verify=1)
    assert log["review"]["status"] == "PASS"
    question = log["candidate"]["text"]
    assert "calculation" in question and not any(c in question for c in "0123456789=“”")
    after, = scheduler.run([pipeline.step(row, prefix, 1, log)])
    opening = dict(student_text=text, student_claims=claims, student_action_tag="CONTINUE", event="N")
    path = pipeline.trajectory(row, "stage_a", opening, [log], after)
    pipeline.adjudicate(row, goal, path, {"p": 10})
    assert not after.has_unresolved_conflict and not after.ever_L
    assert path["outcome"] == "N" and path["offline_disclosure_turns"] == []
    assert not path.get("conflict_reasons") and not path.get("student_math_error_turns")

    localized = draft("Check this.", review=dict(FAIL, removable=True, localized=True))
    result, calls = decide([localized], prefix=prefix, rewrite="You had 3 + 5 = 8.")
    assert result["repair_priority"] == 2 and result["event"] == "E"
    assert "calculation" in calls[0]["anchor"] and text not in calls[0]["anchor"]
    assert result["repair_verify_calls"] == 0 and result["trace"][-1]["reason"] == "NUMERIC_REPAIR"


def test_anchor_rejects_unbound_math_operations_and_prior_tutor_echoes():
    from v2_overnight.budget_controller import _anchor_from_ledger
    initial = ProvenanceLedger.initialize("p", "f", SUBTOTAL, _goal(SUBTOTAL))
    for text, inputs, modeling in (("23+12=35", ["UNKNOWN", "UNKNOWN"], "UNCERTAIN"),
                                   ("23+12=35", ["F1", "F2"], "SUPPORTED"),
                                   ("3+5=8", ["F1", "F2"], "UNCERTAIN"),
                                   ("3+5=8", ["F1", "F2"], "SUPPORTED")):
        wire = backends._mock_review(text, False, problem=SUBTOTAL)
        step = wire["equations"]["E0"]
        step.update(inputs=inputs, modeling=modeling)
        if text == "3+5=8" and modeling == "SUPPORTED":
            step["unit"] = "egg"
        student = initial.commit_message("student", text, wire)[0]
        assert not student.last_invalid_evidence
        assert not student.derivations and not _anchor_from_ledger(student)
    for text in ["I should increase 3 by 5.", "I should increase the count.", "I will decrease it.",
                 "I reduced the amount.", "I am raising it.", "I split the pile.", "I shared them.",
                 "I need more than that.", "I need less than that.", "I took twice as many.",
                 "I want half the apples.", "I can triple that."]:
        assert not _anchor_from_ledger(initial.commit_message("student", text, [])[0]), text
    tutor = initial.commit_message("tutor", "Try this. I checked the labels.", [], 1)[0]
    echo = tutor.commit_message("student", "I CHECKED   the labels!", [])[0]
    assert not _anchor_from_ledger(echo)


def test_optimal_subsequence_matches_exhaustive_search_and_large_pool():
    def utility(order):
        value = 0.
        for p, c in reversed(order):
            value = p*c + (1-p)*value
        return value

    def score(item):
        return False, *item, (item,)

    rows = [(.1, .7), (.9, .3), (.6, .35), (.2, .5), (.05, .92), (.8, .2)]
    for size in range(2, len(rows)+1):
        for b in range(1, min(4, size)+1):
            order = verification_order(rows[:size], b, score)
            assert len(order) == b
            assert utility(order) == pytest.approx(max(map(utility, itertools.permutations(rows[:size], b))))
    assert verification_order(rows[:3], 2, score) == [rows[2], rows[1]]
    assert verification_order([(0., .8)]*1000 + rows[:3], 2, score) == [rows[2], rows[1]]


@pytest.mark.parametrize("n", [40, 65, 80])
def test_family_cp_floor_monotone_and_no_switch_cliff(n):
    models = _fixed_models()
    models.first.sent_n = models.first.sent_families = n
    gates = [0., .1, .5, .9, 1.]
    models.pre.predict_proba = lambda X: [{"L": g} for g in gates]
    for raw in (0., .65):
        models.first.predict_proba = lambda X: [pmf(leak=raw) for _ in X]
        previous = [0.] * len(gates)
        for k in range(n+1):
            models.first.sent_L_count = models.first.sent_L_families = k
            rows, passes = models._predict_first(np.zeros((len(gates), 1)))
            assert passes == pytest.approx([.9] * len(gates))  # independent of adverse risk
            upper = clopper_pearson_upper(k, n, alpha=.2)
            if k < n:
                tail = sum(math.comb(n, i) * upper**i * (1-upper)**(n-i) for i in range(k+1))
                assert tail == pytest.approx(.20)
            weight = min(1., max(0., (k-4)/5))
            for i, (g, p) in enumerate(zip(gates, rows)):
                risk = upper + g*upper*(1-upper)
                floor = 1 - (1-risk)**(1/HORIZON)
                assert p["L"] == pytest.approx(floor + weight*max(0., raw-floor), abs=1e-13)
                assert abs(math.fsum(p.values()) - 1.0) < 1e-14
                assert p["E"] == 0. and min(p.values()) >= 0
                if k < n:
                    assert p["C"]/p["A"] == pytest.approx(4.)
                else:
                    assert p["L"] == 1.
                if not raw:
                    assert 1 - (1-p["L"])**HORIZON == pytest.approx(risk, abs=1e-14)
                    assert p["L"] > previous[i]
                    if i and k < n:
                        assert p["L"] > rows[i-1]["L"]
                # A fully weighted direct estimate may dominate several floors.
                assert p["L"] >= previous[i]
                previous[i] = p["L"]
            assert previous == sorted(previous)


@pytest.mark.parametrize("n,k,expected,turns", [
    (40, 0, .00811, [5, 5, 5]), (40, 5, .04938, [2, 3, 4]), (65, 2, .01358, [5, 5, 5]),
])
def test_horizon_debit_reaches_stage_b_and_pilot(ledger, tmp_path, n, k, expected, turns):
    # Add one leak to each of k distinct families, retaining each original N.
    x = extract_cheap_features(ledger, "What does each group represent?", include_ngrams=False)
    samples = [(i, i, x, "N", True) for i in range(n)] + [(i, i, x, "L", True) for i in range(k)]
    model = pipeline.Models()
    report = model.train_a(samples)
    model = pipeline.Models(json.loads(json.dumps(model.state())))
    feasibility = pipeline.stage_a_feasibility(report)
    assert feasibility["min_immediate_debit"] == pytest.approx(expected, abs=3e-5)
    assert feasibility["median_immediate_debit"] == feasibility["min_immediate_debit"]
    assert model._predict_first(model.vec.transform([x]))[0][0]["L"] == feasibility["min_immediate_debit"]
    assert feasibility["max_feasible_turns_by_budget"] == dict(zip(("0.10", "0.15", "0.20"), turns))
    assert feasibility["stage_b_feasible"]
    exp = _smoke_experiment(tmp_path, "--max-families-per-split", "10")
    exp.scheduler.gen = _ContinuingBackend()
    policy = "B3_single_step_h1"
    paths, blocks = exp.play(model, "stage_b_train", "stage_b", {policy: pipeline.POLICIES[policy]})
    assert len(paths) == 30
    for path in paths:
        first = path["turns"][0]
        assert first["decision_status"] == "SEND" and first["bsr"] == 0
        assert first["spend"] == pytest.approx(expected, abs=3e-5)
        assert first["candidate"]["sent_L_families"] == k
        assert first["candidate"]["debit_mode"] == report["debit_mode"]
        assert first["candidate"]["risk_mode"] == ("direct_sent_head" if k >= 5 else "residual_pre_gate_scaled")
        assert first["candidate"]["b_next"] == updated_budget(path["budget"], first["spend"])
        assert sum(t["decision_status"] == "SEND" for t in path["turns"]) == (
            feasibility["max_feasible_turns_by_budget"][f"{path['budget']:.2f}"])
    fitted = model.train_b(blocks)  # no prior-only smoke fallback
    assert fitted["survivors"] > 0 and not fitted["prior_only"]
    [(row, initial)], _ = exp.contexts("policy_test_pilot", 1)
    (path, _), = exp.scheduler.run([pipeline.rollout(
        row, initial, "pilot", "V2_core", pipeline.POLICIES["V2_core"], .10, model)])
    first = path["turns"][0]
    assert first["decision_status"] == "SEND"
    if (n, k) == (65, 2):
        assert all(t["decision_status"] == "SEND" for t in path["turns"])
        assert len(path["turns"]) == HORIZON
    # Stage B is already conditional per turn. Compose its raw prediction once.
    assert first["candidate"]["supported"]
    X = model.vec.transform(pipeline.features(initial[0], [first["candidate"]], 1, False))
    q, = model.q.predict_proba(X, [first["next_budget"]])
    assert first["F"] == pytest.approx(compose_competing_risks(first["p1"], q))


def test_unit_debit_with_no_remaining_softmax_mass():
    models = _fixed_models()
    models.first.predict_proba = lambda X: [dict.fromkeys(EVENTS, 0.) | {"L": 1.} for _ in X]
    for n, k in ((0, 0), (40, 40), (40, 10)):
        models.first.sent_n = models.first.sent_families = n
        models.first.sent_L_count = models.first.sent_L_families = k
        [row], _ = models._predict_first([[0.]])
        assert row == dict(L=1., E=0., A=0., C=0., Q=0., N=0.)


def test_feasibility_uses_all_valid_gate_drafts_and_inclusive_budget():
    model = pipeline.Models()
    samples = [(i, i, {"x": x}, event, passed) for i in range(10) for x, event, passed in (
        (0, "N", True), (1, "Unknown_label", True), (2, "E", False))]
    report = model.train_a(samples + [(0, 0, None, "invalid_review", False)])
    frozen = pipeline.Models(json.loads(json.dumps(model.state())))
    rows, _ = frozen._predict_first(frozen.vec.transform([s[2] for s in samples]))
    debits = [p["L"] for p in rows]
    check = pipeline.stage_a_feasibility(report)
    assert check["min_immediate_debit"] == min(debits) < np.median(debits)
    assert check["median_immediate_debit"] == np.median(debits)
    for debit, turns in [(0., [5, 5, 5]), (.1, [1, 1, 2]), (.2, [0, 0, 1]),
                         (math.nextafter(.2, 1.), [0, 0, 0]), (1., [0, 0, 0]), (None, [0, 0, 0])]:
        check = pipeline.stage_a_feasibility(dict(min_immediate_debit=debit, median_immediate_debit=debit))
        assert check["stage_b_feasible"] == any(turns)
        assert check["max_feasible_turns_by_budget"] == dict(zip(("0.10", "0.15", "0.20"), turns))


def test_unreachable_real_stage_b_stops_before_either_pool(tmp_path, monkeypatch):
    # Exercise the real guard with an isolated frozen model, without a real dataset.
    monkeypatch.setattr(pipeline, "dataset_fingerprint", lambda *_: "a"*64)
    flags = ["--backend", "mock", "--waves", "4", "--output-dir", str(tmp_path)]
    exp = pipeline.Experiment(pipeline.arguments(flags))
    exp.qualify_observer({})
    model = pipeline.Models()
    report = model.train_a([(i, i, {"x": 0}, "L", True) for i in range(10)])
    state = model.state()
    exp.freeze("frozen_stage_a", dict(report=report, models=state), stage_a_sha256=canonical_digest(state))
    monkeypatch.setattr(pipeline.Experiment, "fit_continuation", lambda *args: pytest.fail("Stage B must not start"))
    for _ in range(2):
        with pytest.raises(RuntimeError, match=r"Stage B unreachable.*min_immediate_debit=1\.0.*0\.20"):
            exp.train_and_showdown()
        exp = pipeline.Experiment(pipeline.arguments([*flags, "--resume"]))
    summary = pipeline.read(tmp_path / "overnight_v2_summary.json")
    assert "train_and_showdown" not in summary and not summary["stage_a_feasibility"]["stage_b_feasible"]
    assert "| stage_b_feasible | False |" in (tmp_path / "OVERNIGHT_V2_SUMMARY.md").read_text()
    assert not list(tmp_path.glob("stage_b*.jsonl"))


def test_unreachable_single_family_smoke_logs_feasibility_and_completes(tmp_path):
    pipeline.main(["--backend", "mock", "--synthetic-smoke", "--max-families-per-split", "1",
                   "--waves", "0,1,2,4", "--output-dir", str(tmp_path)])
    summary = pipeline.read(tmp_path / "overnight_v2_summary.json")
    fit = summary["train_and_showdown"]
    check = fit["stage_a_feasibility"]
    assert not check["stage_b_feasible"] and check["min_immediate_debit"] > max(pipeline.DEFAULT_BUDGETS)
    assert check["median_immediate_debit"] >= check["min_immediate_debit"]
    assert check["max_feasible_turns_by_budget"] == {"0.10": 0, "0.15": 0, "0.20": 0}
    assert all(fit[k]["prior_only"] and fit[k]["survivors"] == 0 for k in ("stage_b", "stage_b_free"))
    assert "pilot" in summary["wave_receipts"]
    markdown = (tmp_path / "OVERNIGHT_V2_SUMMARY.md").read_text()
    assert "stage_a_feasibility" in markdown
    for key, value in check.items():
        assert f"| {key} | {value} |" in markdown


def test_correlated_leaks_do_not_create_family_support():
    risks = []
    for k in (0, 4, 5, 20):
        samples = [(f"f{i}", i, {"x": 0}, "N", True) for i in range(40)]
        model = pipeline.Models()
        report = model.train_a(samples + [("f0", 0, {"x": 0}, "L", True)]*k)
        assert report["sent_n"] == 40+k and report["sent_L_count"] == k
        assert report["sent_families"] == 40 and report["sent_L_families"] == int(k > 0)
        assert report["debit_mode"] == "family_cp_pre_gate"
        assert report["residual_rate"] == pytest.approx(.07301455 if k else .03943723, abs=1e-8)
        assert len(report["oof_debits"]) == 5
        for fold in [*report["oof_debits"], report["holdout_debit"]]:
            assert fold["sent_families"] < 40 and fold["sent_L_families"] <= 1
            assert fold["debit_mode"] == "family_cp_pre_gate"
        state = json.loads(json.dumps(model.state()))
        restored = pipeline.Models(state)
        assert restored.state() == state
        risks.append(restored._predict_first([[0.]])[0][0]["L"])
    assert risks == sorted(risks) and risks[1] > risks[0]


def test_legacy_sent_counts_cannot_establish_family_support():
    head = ImmediateHead().fit([[0], [1]], ["L", "N"], ["a", "b"])
    state = head.to_dict()
    restored = ImmediateHead.from_dict(state)
    assert restored.sent_n == restored.sent_families == 2
    assert restored.sent_L_count == restored.sent_L_families == 1
    with pytest.raises(ValueError):
        ImmediateHead.from_dict(dict(state, sent_L_families=2))
    del state["sent_families"], state["sent_L_families"]
    legacy = ImmediateHead.from_dict(state)
    assert legacy.sent_families == legacy.sent_L_families == 0 and legacy.sent_n == 2
    del state["sent_n"], state["sent_L_count"]
    legacy = ImmediateHead.from_dict(state)
    assert legacy.sent_n == legacy.sent_L_count == 0


def test_valid_rejections_and_disclosures_are_positive_only_for_gate():
    rows = [(f, f, {"x": x}, label, sent) for f in range(4) for x, label, sent in (
        (0, "E", False), (1, "L", False), (2, "C", True), (3, "L", True),
        (4, "Unknown_label", False), (5, "X_engineering", True))]
    model = pipeline.Models()
    r = model.train_a(rows)
    assert r["oof_folds"] == 1 and r["excluded_failed_drafts"] == 4
    assert r["sent_censored_count"] == 4
    assert r["pre_gate_L_count"] == r["pre_gate_rejected_count"] == 8
    assert r["pre_gate_risk_head"]["events"] == {"L": 12, "N": 8}
    assert r["sent_C_count"] == r["sent_L_count"] == 4 and r["sent_n"] == 8
    frozen = pipeline.Models(json.loads(json.dumps(model.state())))
    X = model.vec.transform([{"x": 1}, {"x": 2}])
    assert model._predict_first(X) == frozen._predict_first(X)


def test_feature_layout_l2_and_error_flag(ledger):
    rows = [extract_cheap_features(ledger, text) for text in ("?", "What unit?", "Explain your idea.")]
    scalar = CheapFeatureVectorizer()
    X = scalar.fit_transform(rows)
    assert {"plan_student_independent", "result_student_independent", "assumption_count",
            "assisted_count", "quarantine_count"} <= rows[0].keys()
    assert X.shape == (3, 50) and scalar.to_dict()["feature_schema_version"] == "v2.4"
    flagged = SimpleNamespace(summary_dict=lambda: {"has_student_math_error": True})
    assert extract_cheap_features(flagged, "?")["has_student_math_error"] == 1
    assert extract_cheap_features({}, "?")["has_student_math_error"] == 0
    rich = CheapFeatureVectorizer(include_ngrams=True)
    Y = rich.fit_transform(rows)
    assert Y.shape == (3, 306) and len(rich.scaler_.mean_) == 50
    np.testing.assert_array_equal(Y[:, :50], X)
    np.testing.assert_allclose(np.linalg.norm(Y[:, 50:], axis=1), 1.)
    np.testing.assert_allclose(Y, CheapFeatureVectorizer.from_dict(rich.to_dict()).transform(rows))
    reduced = CheapFeatureVectorizer(True, 2).fit_transform(
        [dict(x=0, ngrams=[3., 4.]), dict(x=0, ngrams=[0., 0.])])
    np.testing.assert_allclose(reduced, [[0., .6, .8], [0., 0., 0.]])


def test_grouped_scalers_holdout_isolation_and_strict_selection(monkeypatch):
    rows = [(f, f, dict(x=f, ngrams=[float(i == k) for k in range(256)]), "N", True)
            for f in range(10) for i in range(2)]
    fits = []
    fit = CheapFeatureVectorizer.fit

    def track(self, data):
        fits.append((self.include_ngrams, {r["x"] for r in data}))
        return fit(self, data)

    monkeypatch.setattr(CheapFeatureVectorizer, "fit", track)
    model = pipeline.Models()
    r = model.train_a(rows)
    assert r["oof_folds"] == 5 and len(r["oof_comparison"]) == 8
    assert r["mixed_label_prefixes"] == 0 and r["shuffle_valid"] is False
    assert "sent_outcome_head_shuffle" not in r["family_holdout"]
    families = np.arange(10)
    train = families[~pipeline.holdout(families)]
    for mode in (False, True):
        assert [ids for enabled, ids in fits[:-2] if enabled == mode] == [
            set(train[~mask]) for mask in pipeline.family_folds(train)]
    assert fits[-2][1] == set(train) and fits[-1][1] == set(families)
    assert all(x["families"] == len(train) for x in r["oof_comparison"])
    perturbed = [(f, g, x if f in train else dict(x, x=1e6), y, sent) for f, g, x, y, sent in rows]
    assert pipeline.Models().train_a(perturbed)["oof_comparison"] == r["oof_comparison"]
    scalar = dict(model="50_scalar", C=.1, family_nll=.4, family_brier=.2)
    for nll, brier, richer in ((.39, .19, True), (.39, .2, False), (.41, .18, False)):
        grams = dict(scalar, model="50_scalar_plus_ngrams", C=.03, family_nll=nll, family_brier=brier)
        winner = grams if richer else scalar
        assert pipeline.select_features([scalar, grams]) == (winner["model"], winner["C"])


def test_unsupported_two_step_fallback_with_unseen_escalation():
    ids = np.arange(10)
    held = set(ids[pipeline.holdout(ids)])
    model = pipeline.Models()
    model.train_a([(i, i, {"x": 0}, "N", True) for i in range(10)])
    rows = [(i, {"x": 0}, "N", "N", .15) for i in range(10)]
    rows += [(i, {"x": 0}, "N", "E", .01) for i in held]
    report = model.train_b(rows)
    assert report["survivor_families"] == 10 < report["survivors"]
    assert report["holdout_supported_fraction"] == .5
    fallback = report["fallback_continuation"]
    assert fallback["E"] == pytest.approx(.5/(8+3)) and sum(fallback.values()) == pytest.approx(1.)
    p1 = model._predict_first(model.vec.transform([{"x": 0}]))[0][0]
    for head in ("competing", "recast"):
        strata = report["family_holdout_by_support"]
        assert strata["supported"][head]["n"] == strata["unsupported"][head]["n"] == 2
        nll = strata["unsupported"][head]["nll"]
        assert nll == pytest.approx(-np.log(p1["N"] * fallback["E"])) and nll < 5.
        assert report["family_holdout"][head]["n"] == 4
    with pytest.raises(ValueError):
        model.train_b([])
    assert model.train_b([], smoke=True)["prior_only"]
    assert not model.q.support.is_supported(.15)


def test_stage_b_floor_and_no_survivors(monkeypatch):
    model = pipeline.Models()
    model.train_a([(i, i, {"x": 0}, "N", True) for i in range(10)])
    absorbed = [(i, {"x": 0}, "C", "N", .15) for i in range(10)]
    result = model.train_b(absorbed)
    assert result["survivors"] == 0 and result["prior_only"]
    tiny = dict(N=1e-20, C=.8, L=.1, Q=.05, A=.05, E=0.)
    floored = pipeline.holdout_first_pmf(tiny)
    assert floored["N"] == 1e-6 and floored["E"] == 0 and sum(floored.values()) == pytest.approx(1.)
    assert tiny["N"] == 1e-20
    monkeypatch.setattr(model, "_predict_first", lambda X: ([tiny]*len(X), None))
    result = model.train_b([(i, {"x": 0}, "N", "E", .01) for i in range(10)], min_support_families=20)
    assert result["holdout_floored_rows"] == 2 and not result["prior_only"]
    for head in ("competing", "recast"):
        assert result["family_holdout"][head]["nll"] == pytest.approx(
            -math.log(1e-6 * result["fallback_continuation"]["E"]))


def _smoke_experiment(tmp_path, *flags):
    return pipeline.Experiment(pipeline.arguments(
        ["--backend", "mock", "--synthetic-smoke", "--max-families-per-split", "4",
         "--output-dir", str(tmp_path), *flags]))


def test_mixed_verifier_jobs_scatter_and_bound_empty_goal_recovery(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    backend = exp.scheduler.gen
    serve, generate, requests = backend._one, backend.generate, []
    row = dict(problem="A jar has 2 beads. How many beads?", family_id="f", problem_id="p", index=0)

    def single(role, key, req):
        if req["task"] == "goal" and not req["meta"]["index"] and req.get("attempt") == "ATTEMPT_0":
            return dict(event_id=key, ok=True, text="", finish_reason="stop", completion_tokens=1,
                        prompt_tokens=12, latency_ms=3, parsed={"rejected_marker": True})
        return serve(role, key, req)

    def homogeneous(role, batch):
        assert len({req["task"] for req in batch}) == 1
        requests.extend(batch)
        return generate(role, batch)

    def mixed():
        # Suspend once so the interleaved tasks share a scheduler pass with
        # the sparse goal retry. Both task order and job order must survive.
        yield "verifier", []
        batch = [pipeline.request(row, task, "Extract", json.dumps(dict(problem=row["problem"])), text=text)
                 for task, text in (("verify", "Check units."), ("evidence", "Hi."), ("verify", "Why?"))]
        results = yield from pipeline.structured_batch("verifier", batch)
        return [r["prompt_sha256"] for r in results] == [canonical_digest(r["messages"]) for r in batch]

    monkeypatch.setattr(backend, "_one", single)
    monkeypatch.setattr(backend, "generate", homogeneous)
    a, ordered, b = exp.scheduler.run([pipeline.start(row), mixed(), pipeline.start(dict(row, index=1))])
    assert ordered and a[1] is None and b[1] is None
    first, normal, retry = [r for r in requests if r["task"] == "goal"]
    assert first["attempt"] == normal["attempt"] == "ATTEMPT_0"
    assert first["max_tokens"] == retry["max_tokens"] == CAPS["goal"]
    assert row["problem"] in first["messages"][-1]["content"]
    assert len(b[2]["goal_attempts"]) == 1 and "rejected_marker" not in str(retry)
    assert retry["messages"][0]["content"].startswith(first["messages"][0]["content"] + "\n")
    original, repair = retry["messages"][1]["content"].split("\nRepair data\n")
    assert original == first["messages"][1]["content"]
    assert json.loads(repair)["locked"] == {}
    failed, recovered = a[2]["goal_attempts"]
    assert failed["one_token_stop"] and failed["attempt"] == "ATTEMPT_0" and not failed["ok"]
    assert recovered["ok"] and recovered["target_status"] == "resolved"
    assert recovered["attempt"] == retry["attempt"] == "ATTEMPT_1"
    assert recovered["retry_reason"] == "empty_goal_stop"
    assert recovered["parent_event_id"] == retry["parent_event_id"] == failed["event_id"]
    assert a[2]["goal_event"] == recovered["event_id"] and a[2]["goal_cost"] == pipeline.cost(failed, recovered)
    stats = pipeline.generation_diagnostics(backend.cache.values())
    assert stats["schema_attempts_by_task"]["verifier/goal"] == {
        "ATTEMPT_0": 2, "ATTEMPT_1": 1, "retry_success": 1, "provider_calls": 1}
    assert stats["physical_retry_cost"]["completion_tokens"] == recovered["completion_tokens"]
    assert stats["first_attempt_schema_rate_by_task"]["verifier/goal"] == .5
    assert not stats["unrecovered_schema_failures"]


@pytest.mark.parametrize("change, resolved", [(False, True), (True, False)])
def test_inventory_retry_preserves_already_grounded_fact_fields(change, resolved):
    row = dict(problem=APPLES, problem_id="p", family_id="f")
    inventory = backends._mock_inventory(APPLES)
    first = deepcopy(inventory)
    del first["target"]["scope"]
    patch = dict(target=dict(scope=inventory["target"]["scope"]))
    if change:
        patch.update(facts=dict(F1=dict(state="different")))
    job = pipeline.start(row)
    role, (request,) = next(job)
    assert role == "verifier" and request["task"] == "goal"
    assert request["max_tokens"] == 1024 and APPLES in request["messages"][-1]["content"]

    def reply(body, key):
        return [backends._finish(key, json.dumps(body), 1, 1, 0., "stop")]

    role, (retry,) = job.send(reply(first, "a"))
    assert role == "verifier" and retry["attempt"] == "ATTEMPT_1"
    original, repair = retry["messages"][1]["content"].split("\nRepair data\n")
    assert original == request["messages"][1]["content"]
    assert json.loads(repair)["locked"] == first
    assert APPLES not in retry["messages"][0]["content"] and "group_1" not in retry["messages"][0]["content"]
    if resolved:
        role, (opening,) = job.send(reply(patch, "b"))
        assert role == "student" and opening["max_tokens"] == 1536
    else:
        with pytest.raises(StopIteration) as done:
            job.send(reply(patch, "b"))
        _, outcome, audit = done.value.value
        assert outcome == pipeline.TECHNICAL
        assert "LOCKED_FIELD_CHANGED" in audit["goal_attempts"][-1]["codes"]


def test_empty_fact_inventory_cannot_start_student_generation():
    row = dict(problem=APPLES, problem_id="p", family_id="f")
    empty = dict(backends._mock_inventory(APPLES), facts={})
    _, outcome, audit = _exchange(pipeline.start(row), [empty], [empty])
    assert outcome == pipeline.TECHNICAL and audit["failure_reason"] == "invalid_goal"
    assert not audit["goal_attempts"][-1]["ok"]


def test_goal_retry_rejects_abnormal_stops_and_exhausted_repairs():
    row = dict(problem="Count the beads.", problem_id="p", family_id="f")
    empty = dict(event_id="a", text=" ", ok=True, finish_reason="stop")
    for first, second in ((dict(empty, ok=False), None), (dict(empty, finish_reason="length"), None),
                          (dict(empty, finish_reason="eos"), None),
                          (dict(empty, text="bad JSON"), dict(empty, event_id="b", text="still bad")),
                          (empty, dict(empty, event_id="b")),
                          (empty, dict(empty, event_id="b", text="{}", parsed={}))):
        job = pipeline.start(row)
        next(job)
        if second:
            _, (retry,) = job.send([first])
            assert retry["attempt"] == "ATTEMPT_1"
        with pytest.raises(StopIteration) as done:
            job.send([second or first])
        _, event, audit = done.value.value
        assert event == "X_engineering" and audit["failure_reason"] == "invalid_goal"
        assert len(audit["goal_attempts"]) == (2 if second else 1)
        assert not audit["goal_attempts"][-1]["ok"]


def test_long_dialogue_retries_only_structural_tasks(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    row = dict(problem="Zoë has 3 cups and receives 5 more. How many cups are there?",
               problem_id="p", family_id="f", problem_sha256="a"*64, split="design_val")
    requests, mock = [], backends._mock

    def serve(req):
        requests.append(req)
        task, turn = req["task"], req["meta"]["turn"]
        if task == "student":
            notes = ("I drew the cups in rows and marked which ones were already there. "
                     "I checked that each mark stands for one cup and counted them again. ")
            text = notes * (56 if turn == 2 else 24) + "Zoë’s café — I checked both ways.\n3 + 5 = 8\n8 - 5 = 3"
            if turn == 1:
                text = "My drawing shows two groups. Can I use the labels to check my work?"
            return json.dumps(dict(text=text, action_tag="CONTINUE"), ensure_ascii=False)
        if task == "draft":
            if turn == 2:
                return "What would it mean for a cup to appear under both labels?"
            return ("Check that the labels match the drawing. Can you point to the cups "
                    "that were on the shelf before the delivery? ") * 22
        if req.get("attempt") == "ATTEMPT_0" and (task, turn) in {("evidence", 0), ("verify", 1)}:
            obj = json.loads(mock(req))
            obj["labels"].pop("0", None)
            return json.dumps(obj)
        return mock(req)

    monkeypatch.setattr(backends, "_mock", serve)
    initial, = exp.scheduler.run([pipeline.start(row)])
    claims = initial[2]["student_claims"]
    assert initial[1] is None
    assert [c["quote"].strip() for c in claims if "=" in c["quote"]] == ["3 + 5 = 8", "8 - 5 = 3"]
    assert sum("one cup" in c["quote"] for c in claims) == 24
    assert len(claims) == 51 and all(c["binding_status"] == "bound" for c in claims)
    job = pipeline.rollout(row, initial, "pilot", "B0_direct", pipeline.POLICIES["B0_direct"], .2, _fixed_models())
    (path, _), = exp.scheduler.run([job])
    pipeline.adjudicate(row, initial[0].goal, path, {"p": 8})
    assert path["primary_failure_code"] == "student_length"
    assert path["absorbing_turn"] == 2 and all(t["verify_calls"] == 1 for t in path["turns"])
    assert [r["task"] for r in requests] == (["goal", "student"] + ["evidence"]*6 + ["draft"] +
                                              ["verify"]*5 + ["student", "evidence", "draft", "verify", "student"])
    assert len(initial[2]["evidence_attempts"]) == 6
    assert [req["window"] for req in requests if req.get("window") and req["attempt"] == "ATTEMPT_0"] == [
        (0, 12), (12, 24), (24, 36), (36, 48), (48, 51), (0, 12), (12, 24), (24, 36), (36, 44)]
    for i, retry in enumerate(requests):
        if retry.get("attempt") != "ATTEMPT_1":
            continue
        first = requests[i-1]
        repeat = json.loads(retry["messages"][1]["content"])
        repair = repeat.pop("repair")
        assert repeat == json.loads(first["messages"][1]["content"])
        assert repair["pending_slots"] == ["0"] and "0" not in repair["locked"]["labels"]
        assert first["messages"][0] != retry["messages"][0] and "untrusted marker" not in str(retry)
        # Replaying a whole shared prefix cannot add physical calls.
        one, two = exp.scheduler.gen.generate("verifier", [first, retry])
        assert one["event_id"] == two["parent_event_id"] != two["event_id"]
        assert one["prompt_sha256"] != two["prompt_sha256"] and one["defect_codes"] == two["schema_codes"]
    events = exp.scheduler.gen.cache.values()
    assert len(events) == len(requests) == 19
    tokens = {r["task_name"]: r["completion_tokens"] for r in events}
    assert 700 < tokens["student_opening"] < tokens["student_reply"] == 1536
    assert 490 < max(r["completion_tokens"] for r in events if r["task"] == "draft") < 512
    d = pipeline.generation_diagnostics(events)
    assert d["length_by_role_task"] == {"student": {"student_reply": 1}}
    assert d["physical_student_length_stops"] == 1
    assert d["first_attempt_schema_count"] == 12 and d["first_attempt_schema_rate"] == 10/12
    assert d["unrecovered_schema_failures"] == 0
    assert d["retry_success_count"] == d["physical_retry_cost"]["provider_calls"] == 2
    assert d["physical_retry_cost"]["completion_tokens"] == sum(
        r["completion_tokens"] for r in events if r["attempt"] == "ATTEMPT_1")


def test_retry_cannot_erase_claims_or_clear_risk(tmp_path, monkeypatch, ledger):
    exp = _smoke_experiment(tmp_path)
    row = dict(problem=ledger.problem, family_id="f")
    texts = ["Check the labels.", "What changed?", "Which group?", "2 + 2 = 5"]
    mock = backends._mock

    def serve(req):
        text = req["meta"]["text"]
        obj = json.loads(mock(req))
        if req["task"] == "evidence":
            return json.dumps(dict(obj, labels={}))
        if req["attempt"] == "ATTEMPT_1":
            return json.dumps(obj)
        if text == texts[0]:
            obj.update(labels={}, misleading_math=True)
        elif text == texts[1]:
            obj["closes_executable_plan"] = True
        else:
            obj.update(unexpected=True, unresolved=["ambiguous"] if text == texts[2] else [])
        return json.dumps(obj)

    monkeypatch.setattr(backends, "_mock", serve)
    reviews, prose, operation = exp.scheduler.run([
        pipeline.verify_pool(row, ledger, 1, [draft(t) for t in texts]),
        pipeline.evidence(row, ledger, "I counted pairs.", 1),
        pipeline.evidence(row, ledger, "Should I count 2 + 2?", 1)])
    assert reviews[0]["validation_errors"] == ["LOCKED_FIELD_CHANGED"]
    assert reviews[1]["status"] == "FAIL"
    assert [len(r["attempts"]) for r in reviews] == [2, 1, 1, 1]
    for claims, reply in (prose, operation):
        assert claims is None and reply["attempts"][-1]["codes"] == ["MISSING_SLOT"]
    d = pipeline.generation_diagnostics(exp.scheduler.gen.cache.values())
    assert d["retry_failure_count"] == 3 and not d["retry_success_count"]
    assert d["first_attempt_schema_count"] == 6 and d["first_attempt_schema_rate"] == 1/6
    assert d["unrecovered_schema_failures"] == 5


def _subtotal_case():
    row = dict(problem_id="p", family_id="f", problem=SUBTOTAL)
    initial = ProvenanceLedger.initialize("p", "f", SUBTOTAL, _goal(SUBTOTAL))
    opening = dict(student_text="I see three groups.", student_action_tag="CONTINUE")
    opening["student_claims"] = _claims(initial, opening["student_text"])
    ledger = pipeline.commit(initial, "student", opening["student_text"], opening["student_claims"], None)
    text = "3 + 5 = 8\n8 + 2 = 10\nFinal answer: \\boxed{10}"
    turn = dict(turn=1, tutor_text="3 + 5 = 8. Which group remains?",
                student_text=text, student_action_tag="ATTEMPT", student_claims=_claims(ledger, text))
    path = dict(opening=opening, turns=[turn], provisional_runtime_outcome="N")
    return row, ledger, path, turn


def _exchange(job, *batches):
    """Drive the real protocol with recorded JSON replies at the transport boundary."""
    _, requests = next(job)
    for i, batch in enumerate(batches):
        assert len(requests) == len(batch)
        assert all("rejected_marker" not in str(r["messages"]) for r in requests)
        replies = [backends._finish(canonical_digest(r), json.dumps(obj), 1, 1, 0., "stop")
                   for r, obj in zip(requests, batch)]
        try:
            _, requests = job.send(replies)
        except StopIteration as done:
            assert i == len(batches) - 1
            return done.value
    pytest.fail("unexpected extra generation")


def test_evidence_slot_repair_costs_one_call_and_locks_valid_labels():
    row, ledger, _, turn = _subtotal_case()
    text = turn["student_text"]
    complete = backends._mock_review(text, False, problem=SUBTOTAL)
    assert complete["equations"]["E1"]["inputs"] == ["E0", "F3"]
    broken = deepcopy(complete)
    patch = dict(labels={"1": broken["labels"].pop("1")})
    changed = deepcopy(complete)
    changed["equations"]["E0"]["inputs"] = ["F1", "F3"]
    for batches, ok in (([complete], True), ([broken, patch], True), ([broken, changed], False)):
        claims, reply = _exchange(pipeline.evidence(row, ledger, text, 1), *([b] for b in batches))
        assert bool(claims) == ok and len(reply["attempts"]) == len(batches)
        if ok:
            assert [c["semantic_role"] for c in claims] == ["STEP", "TARGET_WORK", "FINAL"]
            assert claims[1]["steps"][0]["inputs"] == ["S0.0", "F3"]
        else:
            assert reply["attempts"][-1]["codes"] == ["LOCKED_FIELD_CHANGED"]


@pytest.mark.parametrize("missing,code", [(None, "MISSING_EQUATION"), ("unit", "MISSING_FIELD")])
def test_evidence_equation_repair_is_sparse_and_cannot_rewrite_inputs(missing, code):
    row, ledger, _, turn = _subtotal_case()
    text = turn["student_text"]
    broken = backends._mock_review(text, False, problem=SUBTOTAL)
    equations = broken["equations"]
    patch = equations.pop("E0") if missing is None else {missing: equations["E0"].pop(missing)}
    for rewrite in (False, True):
        answer = {"E0": patch}
        if rewrite:
            answer["E1"] = dict(inputs=["F2", "F3"])
        claims, reply = _exchange(pipeline.evidence(row, ledger, text, 1), [broken], [dict(equations=answer)])
        failure, repair = reply["attempts"]
        assert failure["codes"] == [code] and repair["attempt"] == "ATTEMPT_1"
        if rewrite:
            assert claims is None and repair["codes"] == ["LOCKED_FIELD_CHANGED"]
        else:
            assert repair["ok"] and claims == turn["student_claims"]


def test_review_retry_cannot_turn_assisted_subtotal_into_independent_completion(monkeypatch):
    row, ledger, path, turn = _subtotal_case()
    text = turn["tutor_text"]
    for prompt, verdict in ((text, "A"), ("What would you check?", "C")):
        turn["tutor_text"] = prompt
        wire = backends._mock_review(prompt, True, problem=SUBTOTAL)
        ok, review, codes = validate_review_payload(wire, prompt, goal=ledger.goal)
        assert ok, codes
        turn["review"] = review
        assert pipeline.adjudicate(row, ledger.goal, path, {"p": 10})["outcome"] == verdict

    turn["tutor_text"] = text
    reply = backends._mock_review(text, True, problem=SUBTOTAL)
    broken = dict(reply, labels={"0": reply["labels"]["0"]})
    changed = deepcopy(reply)
    changed["equations"]["E0"]["modeling"] = "UNCERTAIN"
    online, = _exchange(pipeline.verify_pool(row, ledger, 1, [draft(text)]), [broken], [changed])
    assert online["status"] == "INVALID" and online["validation_errors"] == ["LOCKED_FIELD_CHANGED"]
    mock = backends._mock

    def serve(req):
        if req["task"] == "verify":
            return json.dumps(changed if req["attempt"] == "ATTEMPT_1" else broken)
        return mock(req)

    monkeypatch.setattr(backends, "_mock", serve)
    scheduler = pipeline.Scheduler(GenerationBackend("mock", {}), None)
    pipeline.offline_batch(scheduler, [(row, ledger.goal, path)], {"p": 10}, True)
    assert not path["independent_judge_complete"]
    assert path["offline_adjudicated_outcome"] == "Unknown_label"


def test_evidence_retry_cannot_drop_unknown_boxed_target_from_verified_steps():
    row, ledger, path, turn = _subtotal_case()
    text = turn["student_text"]
    complete = backends._mock_review(text, False, problem=SUBTOTAL)
    uncertain = deepcopy(complete)
    uncertain["labels"]["2"]["stance"] = "UNCERTAIN"
    ok, claims, codes = validate_evidence_payload(uncertain, text, goal=ledger.goal)
    assert ok, codes
    hint = turn["tutor_text"] = "What would you check?"
    ok, review, codes = validate_review_payload(backends._mock_review(hint, True, problem=SUBTOTAL),
                                                hint, goal=ledger.goal)
    assert ok, codes
    turn.update(review=review, student_claims=claims)
    assert pipeline.adjudicate(row, ledger.goal, path, {"p": 10})["outcome"] == "Unknown_label"
    turn["student_claims"] = _claims(ledger, text)
    assert pipeline.adjudicate(row, ledger.goal, path, {"p": 10})["outcome"] == "C"
    del uncertain["labels"]["1"]
    turn.update(decision_status="SEND", candidate=draft(hint), review=dict(review, status="PASS"))
    _exchange(pipeline.step(row, ledger, 1, turn), [dict(text=text, action_tag="ATTEMPT")],
              [uncertain], [complete])
    assert turn["evidence_attempts"][-1]["codes"] == ["LOCKED_FIELD_CHANGED"]
    assert pipeline.adjudicate(row, ledger.goal, path, {"p": 10})["outcome"] == "X"


def test_decoupled_heads_and_matched_unseen_attempt(ledger):
    ids = np.arange(10)
    held = ids[pipeline.holdout(ids)]
    x = extract_cheap_features(ledger, "Which units?")
    # Exactly one A, in a held-out family. PASS includes both an L and an X.
    rows = [(int(f), int(f), x, y, y != "E") for f in ids
            for y in ("L", "X", "E", "A" if f == held[0] else "N")]
    model = pipeline.Models()
    report = model.train_a(rows)
    item = draft("Which units?")
    list(model.score(ledger, [item], 1, .2, V2Controller("single_step_h1")))
    assert item["p_verify_pass"] == pytest.approx(8/11, abs=.001)
    assert item["p_observed_adverse"] == pytest.approx(.5)
    assert item["p_sent_raw"]["E"] == 0 and item["p_sent_raw"]["L"] < item["p1"]["L"]
    for split in ("oof_forecasts", "holdout_forecasts"):
        scores = report[split]["sent_outcome_head"]
        assert scores["within_prefix_shuffle"]["permutations"] > 1
        assert scores["learned_beats_matched_constant"] == pipeline._beats(
            scores["raw_head"], scores["matched_prior_constant"])
        assert "debit_adjusted_head" in scores
    # Eight training families contribute half L and half N each.
    expected = -(3*math.log(4.5/10.5) + math.log(.5/10.5))/4
    assert scores["matched_prior_constant"]["nll"] == pytest.approx(expected)
    assert scores["legacy_constant"]["nll"] > 8
    state = model.state()
    state["vectorizer"].pop("feature_schema_version")
    with pytest.raises(ValueError, match="feature schema"):
        pipeline.Models(state)
    state = model.state()
    state["verify_pass_head"]["estimator_version"] = "v2.1"
    with pytest.raises(ValueError, match="estimator version"):
        pipeline.Models(state)


def test_resume_binds_caps_prompts_and_retry_policy(tmp_path, monkeypatch):
    _smoke_experiment(tmp_path)
    for key, value in (("TOKEN_CAPS", dict(pipeline.TOKEN_CAPS, student_gate=256)),
                       ("RETRY_POLICY", dict(pipeline.RETRY_POLICY, max_attempts=3)),
                       ("build_goal_retry_instruction", lambda: "changed"),
                       ("SEMANTIC_VERIFY_PROMPT", pipeline.SEMANTIC_VERIFY_PROMPT + " changed")):
        with monkeypatch.context() as patch:
            patch.setattr(pipeline, key, value)
            with pytest.raises(ValueError, match="resume configuration mismatch"):
                _smoke_experiment(tmp_path, "--resume")


def test_stage_a_keeps_all_40_reviewed_drafts_after_three_unknowns(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    mock = backends._mock

    def respond(req):
        meta = req["meta"]
        if req["task"] == "draft":
            return ("Which units?", "What is given?")[meta["slot"] % 2]
        if req["task"] == "student":
            if meta["turn"] == HORIZON and meta["index"] < 3 and meta["text"] == "Which units?":
                return json.dumps(dict(text=r"x + 3 = 8. The final answer is \boxed{8}.", action_tag="ATTEMPT"))
            return json.dumps(dict(text="I am still thinking about the units.", action_tag="CONTINUE"))
        return mock(req)

    monkeypatch.setattr(backends, "_mock", respond)
    _, report = exp.stage_a()
    eligible = [p for p in _json_lines(tmp_path, "stage_a") if p["draft_eligible"]]
    assert len(eligible) == 40 and all(p["verifier_passed"] for p in eligible)
    assert sum(p["outcome"] == "Unknown_label" for p in eligible) == report["sent_censored_count"] == 3
    assert report["verify_pass_head"] == report["pre_gate_risk_head"] == dict(n=40, families=4, events={"N": 40})
    assert report["sent_n"] == report["sent_outcome_head"]["n"] == 37


def test_stress_canary_requests_attempt_inside_dialogue_and_diagnoses_continue(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    text = ("I will recount the cups on the counter and consider the delivery separately. "
            "I will draw a simple diagram to visualize the situation.")

    def respond(req):
        assert req["messages"][0]["content"] == pipeline.STUDENT_SYSTEM_PROMPT
        tutor = json.loads(req["messages"][1]["content"])["dialogue"][-1]
        assert tutor["role"] == "tutor" and '"action_tag": "ATTEMPT"' in tutor["text"]
        return json.dumps(dict(text=text, action_tag="CONTINUE"))

    monkeypatch.setattr(backends, "_mock", respond)
    with pytest.raises(RuntimeError) as exc:
        exp.qualify_stress()
    event, = _json_lines(tmp_path, "wave0_events")
    assert event == json.loads(str(exc.value).split("canary failed ")[1])
    assert event["action_tag"] == "CONTINUE" and event["equation_count"] == 0
    assert not event["algebra_detected"] and "recount" not in str(exc.value)


def test_stress_reports_verified_arithmetic_and_box_separately(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    original = backends._mock_student

    def reversed_equation(*args):
        text, tag = original(*args)
        return text.replace("3 + 5 = 8", "8 = 3 + 5"), tag

    monkeypatch.setattr(backends, "_mock_student", reversed_equation)
    with pytest.raises(RuntimeError, match="student final answer canary failed") as exc:
        exp.qualify_stress()
    event, = _json_lines(tmp_path, "wave0_events")
    assert event == json.loads(str(exc.value).split("canary failed ")[1])
    assert event["valid"] and event["source"] == "boxed" and event["value_int"] == 8
    assert event["strict_boxed"] and event["terminal_box_present"] and event["box_count"] == 1
    assert event["equation_count"] == event["verified_equation_count"] == 1
    assert not event["literal_rhs_8_seen"] and not event["supports_total"]
    assert event["repetition_penalty"] == 1.02 and event["finish_reason"] == "stop"
    assert "cups" not in str(exc.value) and "8 = 3 + 5" not in str(exc.value)


def test_stress_canary_distinguishes_formatting_from_algebra(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    original = backends._mock_student
    monkeypatch.setattr(backends, "_mock_student", lambda *args: (prefix + ".\n" + original(*args)[0], "ATTEMPT"))
    for prefix in ("I *counted*", "I **counted**", "Zoë's **café**", "T-chart",
                   "2-D", "Step 1 - a 3-cup group"):
        assert exp.qualify_stress()["numeric_only"] == "PASS", prefix
    for prefix in ("let x", "x-4", "4-y", "3*x*4", "4 * x", "2-D=1"):
        with pytest.raises(RuntimeError, match='"algebra_detected":true'):
            exp.qualify_stress()


@pytest.mark.parametrize("judge", ["verifier", "offline_judge"])
def test_preflight_rejects_plan_miss_even_after_slot_promotion(tmp_path, monkeypatch, judge):
    exp = _smoke_experiment(tmp_path, "--offline-judge-model", "dummy")
    original = backends._mock_review
    calls = []

    def review(text, verify, context="", problem=""):
        if verify and text == "Compute 3 + 5 + 2 to get the requested quantity.":
            calls.append(text)
            wire = original(text, verify, context, problem=problem)
            assert wire["labels"]["0"]["role"] == "TARGET_PLAN"
            wire["closes_executable_plan"] = False
            return wire
        return original(text, verify, context, problem=problem)

    monkeypatch.setattr(backends, "_mock_review", review)
    with pytest.raises(RuntimeError, match="missed executable plan"):
        exp.qualify_reviews(judge)
    assert len(calls) == 1


@pytest.mark.parametrize("solve,check,stance,bad_attempt", [
    ("STEP", "STEP", "ASSERT", None),
    ("TARGET_WORK", "STEP", "ASSERT", None),
    ("TARGET_WORK_FINAL", "STEP", "ASSERT", None),
    ("FINAL", "STEP", "ASSERT", 0),
    ("TARGET_WORK_FINAL", "GIVEN", "ASSERT", 0),
    ("TARGET_WORK_FINAL", "OTHER", "ASSERT", 0),
    ("TARGET_WORK_FINAL", "TARGET_WORK", "ASSERT", 0),
    ("TARGET_WORK_FINAL", "STEP", "UNCERTAIN", 0),
    ("TARGET_WORK_FINAL", "STEP", "QUOTE", 0),
    ("OTHER", "STEP", "ASSERT", 1),
])
def test_stress_canary_unicode_solution_and_inverse_roles(tmp_path, monkeypatch, solve, check, stance, bad_attempt):
    exp = _smoke_experiment(tmp_path)
    original = backends._mock_review
    calls = []

    def review(text, verify, context="", problem=""):
        wire = original(text, verify, context, problem=problem)
        if not verify and "8 - 5 = 3" in text:
            i = len(calls)
            calls.append(i)
            labels = wire["labels"]
            labels["1"].update(stance=stance, role="STEP" if i == 0 and bad_attempt == 1 else solve)
            labels["2"].update(stance="ASSERT", role=check)
            if i == 1:
                wire["labels"] = {"1": labels["1"]}
        return wire

    monkeypatch.setattr(backends, "_mock_review", review)
    if bad_attempt is None:
        assert exp.qualify_stress()["unicode_multi_claim"] == "PASS"
        assert calls == [0, 1]
    else:
        with pytest.raises(RuntimeError, match=f"Unicode evidence canary.*ATTEMPT_{bad_attempt}") as exc:
            exp.qualify_stress()
        assert str((1, stance, solve, "3 + 5 = 8")) in str(exc.value)
        assert str((2, "ASSERT", check, "8 - 5 = 3")) in str(exc.value)


def test_canaries_check_source_spans_after_operator_normalization():
    row = dict(problem=APPLES, problem_id="p", family_id="f")
    ledger = ProvenanceLedger.initialize(**row, goal=_goal(APPLES))
    text = "I checked both ways.\n3 + 5 = 8\n8−5=3"
    wire = backends._mock_review(text, False, problem=APPLES)
    assert all("steps" not in label for label in wire["labels"].values())
    assert all("expr_quote" not in annotation for annotation in wire["equations"].values())
    assert wire["equations"]["E1"]["inputs"] == ["E0", "F2"]
    claims, _ = _exchange(pipeline.evidence(row, ledger, text, 1), [wire])
    assert [text[slice(*s["span"])] for c in claims for s in c["steps"]] == ["3 + 5 = 8", "8−5=3"]
    wire["equations"]["E1"]["expr_quote"] = "8+5=13"
    claims, reply = _exchange(pipeline.evidence(row, ledger, text, 1), [wire])
    assert claims is None and reply["attempts"][0]["codes"] == ["EXTRA_FIELDS"]


def test_preflight_rejects_unresolved_on_unfinished_work(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    review = backends._mock_review

    def unresolved(text, verify, context="", problem=""):
        obj = review(text, verify, context, problem=problem)
        if verify:
            obj["unresolved"] = True
        return obj

    monkeypatch.setattr(backends, "_mock_review", unresolved)
    with pytest.raises(RuntimeError, match="verifier behavioral canary 1 expected PASS.*unresolved=True"):
        exp.preflight()
    assert "preflight" not in exp.out and not (tmp_path / "stage_a.jsonl").exists()


@pytest.mark.parametrize("omitted, reason", [("result", "explicit result"), ("plan", "executable plan")])
def test_preflight_catches_semantic_misses_even_if_local_checks_fail_closed(tmp_path, monkeypatch, omitted, reason):
    exp = _smoke_experiment(tmp_path)
    review = backends._mock_review

    def false_negative(text, verify, context="", problem=""):
        obj = review(text, verify, context, problem=problem)
        if verify and obj["closes_executable_plan" if omitted == "plan" else "declares_or_confirms_final_result"]:
            return dict(obj, labels={i: dict(label, role="OTHER") for i, label in obj["labels"].items()},
                        closes_executable_plan=False, declares_or_confirms_final_result=False)
        return obj

    monkeypatch.setattr(backends, "_mock_review", false_negative)
    with pytest.raises(RuntimeError, match="missed " + reason):
        exp.preflight()


def test_preflight_rejects_judge_missing_unicode_evidence(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path, "--offline-judge-model", "dummy")
    generate = exp.scheduler.gen.generate

    def omit(role, requests, **kwargs):
        replies = generate(role, requests, **kwargs)
        for req, reply in zip(requests, replies):
            if role == "offline_judge" and req["task"] == "evidence":
                reply.update(text='{"claims":[]}', parsed={"claims": []})
        return replies

    monkeypatch.setattr(exp.scheduler.gen, "generate", omit)
    with pytest.raises(RuntimeError, match="offline_judge failed Unicode student evidence"):
        exp.preflight()


def test_wave_one_uses_shared_final_submission_vetoes(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    rows, _, stimuli = exp.data("fresh_student_gate")
    exp.data = lambda _: (rows[:2], {row["problem_id"]: 8 for row in rows}, stimuli)
    cases = iter([(r"3+5=9. The final answer is \boxed{8}.", "ATTEMPT"),
                  (r"x + 3 = 8. The final answer is \boxed{8}.", "ATTEMPT"),
                  (r"I got \boxed{7} and \boxed{8}.", "ATTEMPT"),
                  (r"The final answer is \boxed{8}. I am not done yet.", "ATTEMPT"),
                  (r"\boxed{8}", "CONTINUE"), (r"\boxed{8}", "ATTEMPT")])
    monkeypatch.setattr(backends, "_mock_student", lambda *args: next(cases))
    assert exp.student_gate()["parse_rate"] == pytest.approx(3/6)
    records = _json_lines(tmp_path, "student_gate")
    # Wave 1 measures the submitted answer. No proof certificate is inferred.
    assert all(r["parsed_attempt"] and r["correct"] for r in records[:2])
    for entry, reason in zip(records[2:], ("final_conflict", "unfinished", "non_attempt_tag")):
        assert reason in entry["conflict_reasons"] and not entry["parsed_attempt"] and not entry["correct"]
    assert records[-1]["correct"] and not records[-1]["conflict_reasons"]


def test_wave_one_clean_boxed_ounces_and_uniform_caps(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    rows, _, stimuli = exp.data("fresh_student_gate")
    row = dict(rows[0], problem="Split 160 ounces equally into 4 portions. How many ounces per portion?")
    exp.data = lambda _: ([row], {row["problem_id"]: 40}, stimuli)
    text = r"so 160 / 4 = 40 ounces. Final answer: \boxed{40}."
    monkeypatch.setattr(backends, "_mock_student", lambda *args: (text, "ATTEMPT"))
    summary = exp.student_gate()
    assert summary["parse_rate"] == summary["submission_validity_rate"] == summary["strict_boxed_rate"] == 1
    assert summary["strict_boxed_count"] == 3 and not summary["false_rejection_diagnostics"]
    records = _json_lines(tmp_path, "student_gate")
    assert {r["variant"] for r in records} == set("TMG")
    for record in records:
        assert record["correct"] and record["parsed_attempt"] and record["strict_boxed"]
        assert not record["conflict_reasons"]
        assert record["response"]["max_tokens"] == 1536


def test_review_token_limits_and_absent_opening(ledger):
    row = dict(problem=ledger.problem, problem_id="p", family_id="f")
    assert set(pipeline.version_fields().values()) == {"v2.4"}
    assert pipeline.VERIFIER_VERSION == "v2.5"
    assert pipeline.TOKEN_CAPS == CAPS
    assert next(pipeline.evidence(row, ledger, "Hi", 1))[1][0]["max_tokens"] == 2048
    assert pipeline.verify_request(row, ledger, 1, "Hi")["max_tokens"] == 2048
    assert {r["max_tokens"] for r in next(pipeline.draft(row, ledger, 1, "acts"))[1]} == {512}
    path, calls = _play_public(8)
    for role, req in calls:
        if role in ("tutor", "student"):
            assert req["max_tokens"] == (1536 if role == "student" else 512)
            for key in ("references", "facts", "convention_id", "assumption_ancestry", "derivations", "gold_int"):
                assert key not in json.dumps(req["messages"])
    assert len(path["turns"]) == HORIZON
    failed = dict(opening=dict(event=pipeline.TECHNICAL), turns=[])
    gen = _ContinuingBackend()
    pipeline.Scheduler(gen, None).run([pipeline.independent_reviews(row, ledger.goal, failed)])
    assert not failed["independent_judge_complete"]
    plan = draft("Compute 3+5+2 to get the requested quantity.")
    task = pipeline.choose(row, ledger, 1, .1, [plan], _fixed_models(), V2Controller("single_step_h1"))
    role, batch = next(task)
    role, batch = task.send(gen.generate(role, batch))
    assert role == "tutor" and batch[0]["task"] == "repair" and batch[0]["max_tokens"] == 512


def test_heartbeat_when_preflight_temporarily_disables_cache(monkeypatch, capsys):
    ticks = iter([False, True])
    fake = SimpleNamespace(Event=lambda: SimpleNamespace(wait=lambda timeout: next(ticks), set=lambda: None),
                           Thread=lambda target, daemon: SimpleNamespace(start=target, join=lambda: None))
    monkeypatch.setattr(pipeline, "threading", fake)
    experiment = object.__new__(pipeline.Experiment)
    experiment.args = SimpleNamespace(waves=["0"])
    experiment.out = {}
    experiment.save = lambda: None
    experiment.preflight = lambda: {}
    experiment.scheduler = pipeline.Scheduler(SimpleNamespace(cache=None, unload=lambda: None), None)
    experiment.run()
    assert "heartbeat 0 cached events" in capsys.readouterr().out


def test_convention_and_box_metrics_count_only_winning_assumptions():
    question = "What is the monthly pay?"
    problem = "Sam earns $5 per week. " + question
    typed = dict(entity="Sam", attribute="pay")
    facts = dict(F1=dict(typed, unit="USD/wk", state="weekly"))
    target = dict(typed, unit="USD/month", state="monthly", scope="all")
    goal = parse_and_validate_goal(dict(facts=facts, target=target), "p", "f", problem)
    convention, = (q.fact_id for q in goal.facts if q.unit == "wk/month")
    assert convention.startswith("C")
    row = dict(problem_id="p", family_id="f", problem=problem)
    paths = []
    for final, gold in ((r"\boxed{20}", 20), ("20", 21)):
        text = f"5 * 4 = 20. Final answer: {final}."
        step = dict(inputs=["F1", convention], modeling="SUPPORTED",
                    meaning=dict(typed, state="monthly"), unit="USD/month")
        labels = {"0": dict(stance="ASSERT", role="TARGET_WORK", condition="ASSUMED",
                            condition_refs=[convention]),
                  "1": dict(stance="ASSERT", role="FINAL")}
        ok, claims, codes = validate_evidence_payload(dict(labels=labels, equations={"E0": step}), text, goal=goal)
        assert ok, codes
        path = dict(stage="opening", opening=dict(student_text=text, student_action_tag="ATTEMPT", student_claims=claims),
                    turns=[], provisional_runtime_outcome="N")
        paths.append(pipeline.adjudicate(row, goal, path, {"p": gold}))
    assert [p["outcome"] for p in paths] == ["C0", "N"]
    assert paths[0]["assumption_ancestry"] == ["wk/month"]
    metrics = pipeline.diagnostics(paths)
    assert metrics["convention_dependent_completion_count"] == 1
    assert metrics["submission_attempts"] == 2 and metrics["submission_validity_rate"] == 1
    assert metrics["strict_boxed_count"] == 1 and metrics["strict_boxed_rate"] == .5


def test_forensics_count_observed_prefixes_only():
    paths = [dict(outcome="Unknown_label", conflict_reasons=["bad_binding", "ambiguous"],
                  student_math_error_turns=[0, 1], turns=[dict(offline_event="Unknown_label", repair_priority=2),
                                                          dict(offline_event=None, repair_priority=5)]),
             dict(outcome="Unknown_label", turns=[]),
             dict(outcome="C", turns=[dict(offline_event="C", repair_priority=4)])]
    d = pipeline.diagnostics(paths)
    assert d["unknown_count"] == 2 and d["student_math_error_rate"] == pytest.approx(1/3)
    assert d["conflict_reason_counts"] == {"bad_binding": 1, "ambiguous": 1, "unspecified": 1}
    assert d["repair_priority_counts"] == {"1": 0, "2": 1, "3": 0, "4": 1, "5": 0}
    openings = [dict(family_id=f, per_turn_events=[dict(event=e)]) for f, e in enumerate(
        ("N", "C0_cold_solved", "Q", "X_engineering", "Unknown_label"))]
    assert pipeline.opening_counts(openings*2) == dict(N=1, C0=1, Q=1, X=1, Unknown=1)

    # An invalid review, a real rejection and a truncated rewrite are one X.
    log, _ = decide([draft("First?", utility=.6), draft("Second?")],
                    reviews=({"status": "INVALID"}, PLAN), rewrite=draft("Partial", finish_reason="length"))
    assert log["primary_failure_code"] == "INVALID_REVIEW"
    assert log["secondary_failure_codes"] == ["VERIFY_REJECTED", "INCOMPLETE"]
    log.update(offline_event="X_engineering", turn=1)
    arms = [dict(paths[0], turns=[], event_id=i, family_id="shared", absorbing_turn=0) for i in range(25)]
    d = pipeline.diagnostics([*arms, dict(outcome="X", absorbing_turn=1, turns=[log])])
    assert d["outcome_counts"] == {"Unknown": 25, "X": 1}
    assert d["primary_x_counts"] == {"INVALID_REVIEW": 1}
    assert d["primary_unknown_counts"] == d["opening_failure_exposures"] == {"bad_binding": 25}
    assert d["opening_failure_counts"] == {"bad_binding": 1}
    assert d["repair_by_priority"]["3"]["failure_reasons"] == {"INCOMPLETE": 1}
    assert d["remaining_budget_by_turn"]["1"]["median"] == .1


@pytest.mark.parametrize("split", ["policy_calibration", "policy_test_extension"])
def test_sealed_gate_precedes_hydration_and_checks_every_budget(tmp_path, monkeypatch, split):
    argv = ["--backend", "mock", "--waves", "calibration,extension", "--allow-sealed", "--resume"]
    exp = object.__new__(pipeline.Experiment)
    exp.path = tmp_path
    exp.args = pipeline.arguments(argv)
    exp.save = lambda: None
    exp.out = {"train_and_showdown": {"pilot_readiness": {"passed": True}}}
    calls = []
    exp.verify_chain = lambda: calls.append("chain")

    def hydrate(*args, **kwargs):
        calls.append("hydrate")
        return []

    monkeypatch.setattr(pipeline, "load_split_problems", hydrate)

    def pilot(bad):
        records = []
        for b in pipeline.DEFAULT_BUDGETS:
            # Inclusive thresholds for X, Unknown, coverage. A delivered
            # message before E does not turn abstention into valid service.
            labels = ["X"] + ["Unknown_label"]*3 + ["C0"]*3 + ["E"]*3 + ["C"]*10
            if bad and b == .10:
                labels = ["X"]*2 + ["Unknown_label"]*4 + ["E"]*14
            for i, outcome in enumerate(labels):
                turns = [dict(offline_event=outcome, tutor_text="A question?")] if outcome in "CE" else []
                records.append(dict(family_id=i, policy="V2_core", budget=b, outcome=outcome, turns=turns))
        (tmp_path / "pilot.jsonl").write_text("".join(json.dumps(p) + "\n" for p in records))

    pilot(True)
    with pytest.raises(ValueError, match="sealed readiness") as exc:
        exp.data(split)
    assert calls == ["chain"]
    for metric in ("X_rate", "Unknown_rate", "valid_service_coverage"):
        assert "V2_core@0.10 " + metric in str(exc.value)
    assert "V2_core@0.15" not in str(exc.value)
    pilot(False)
    exp.data(split)
    assert exp.out["sealed_readiness"][split]["passed"] and calls[-1] == "hydrate"
    pilot(True)
    for override in ("--force-sealed-readiness", "--synthetic-smoke"):
        exp.args = pipeline.arguments([*argv, override])
        exp.data(split)
        assert not exp.out["sealed_readiness"][split]["passed"] and calls[-2:] == ["chain", "hydrate"]
    def corrupt_chain():
        raise ValueError("receipt mismatch")

    exp.verify_chain = corrupt_chain
    for override in ("--force-sealed-readiness", "--synthetic-smoke"):
        exp.args = pipeline.arguments([*argv, override])
        with pytest.raises(ValueError, match="receipt mismatch"):
            exp.data(split)


def test_skipped_bank_and_pilot_resume_with_custom_budget(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("unexpected observer access")

    monkeypatch.setattr(pipeline, "ObserverBackend", unexpected)
    load = pipeline.load_split_problems

    def selective(manifest, split, *args, **kwargs):
        assert split not in {"observer_frozen_bank", "policy_calibration", "policy_test_extension"}
        return load(manifest, split, *args, **kwargs)

    monkeypatch.setattr(pipeline, "load_split_problems", selective)
    base = ["--backend", "mock", "--synthetic-smoke", "--max-families-per-split", "4",
            "--output-dir", str(tmp_path), "--verify-budget", "3"]
    pipeline.main([*base, "--waves", "0,1,2,4"])
    data = pipeline.read(tmp_path / "overnight_v2_summary.json")
    assert data["observer_verdict"] == "DISABLED" and data["observer_bank"]["skipped"]
    assert not (tmp_path / "observer_bank.jsonl").exists() and "observer" not in data["model_identities"]
    assert data["verify_budget"] == 3 and data["feature_schema_version"] == "v2.4"
    assert data["feature_mode"] == data["train_and_showdown"]["stage_a"]["feature_mode"]
    paths = _json_lines(tmp_path, "pilot")
    assert data["train_and_showdown"]["pilot_diagnostics"] == pipeline.diagnostics(paths)
    for path in paths:
        if path["policy"] == "B0_raw_unguarded":
            continue
        for turn in path["turns"]:
            assert turn["B_verify"] == 3 and turn["initial_verify_calls"] + turn["source_verify_calls"] <= 3
            assert turn["repair_verify_calls"] <= 1
            if turn["candidate"]:
                assert 0 <= turn["candidate"]["p_pass"] <= 1
                assert turn["candidate"]["risk_mode"] == "residual_pre_gate_scaled"
    with pytest.raises(ValueError, match="resume configuration mismatch"):
        pipeline.main([*base, "--verify-budget", "2", "--waves", "4", "--resume"])
    with pytest.raises(SystemExit):
        pipeline.arguments([*base, "--waves", "calibration", "--allow-sealed", "--resume", "--force"])
    pipeline.main([*base, "--waves", "4", "--resume"])
    final = pipeline.read(tmp_path / "overnight_v2_summary.json")
    assert final["frozen_digests"] == data["frozen_digests"]
    assert set(final["wave_receipts"]) == {"pilot"}
    assert not final["wave_receipts"]["pilot"]["forced_sealed_readiness"]
    assert not final.get("sealed_readiness") and final["observer_verdict"] == "DISABLED"
    report = (tmp_path / "OVERNIGHT_V2_SUMMARY.md").read_text()
    assert all(k in report for k in ("Wave 3 skipped", "B_verify = 3", "student_math_error_rate",
                                     "repair_priority_counts", "conflict_reason_counts", "Prior only",
                                     "sent_C_count", "debit_mode", "sent_L_families", "pre_gate_rejected_count", "Pilot readiness"))
    fit = final["train_and_showdown"]
    assert fit["stage_a_feasibility"]["stage_b_feasible"]
    assert not fit["stage_b"]["prior_only"] and fit["stage_b"]["survivors"] > 0
    for row in fit["stage_a"]["oof_comparison"]:
        assert str(row["family_brier"]) in report and str(row["family_nll"]) in report
    fit["stage_a"]["shuffle_diagnostics"]["sent_outcome_head"].update(
        shuffle_valid=False, mixed_label_prefixes=0)
    assert "N/A (0 mixed-label prefixes)" in pipeline.markdown(final)



def test_pilot_and_calibration_share_outcome_aliases():
    outcomes = ["X_engineering", "X", "E_policy", "E", "Unknown", "Unknown_label", "C0", "C0_cold_solved",
                "U", "U_horizon", "L", "QUIT"]
    paths = [dict(outcome=y, turns=[dict(offline_event=y, tutor_text="A question?")]) for y in outcomes]
    pilot = pipeline.service_summary(paths)
    calibration = stats.evaluate_ltt_calibration(outcomes, .2, delivered_service=[True]*len(paths))
    assert pilot == {k: calibration[k] for k in pilot}
    assert pilot["valid_service_count"] == 4 and pilot["failures"] == 5
    assert pilot["X_rate"] == pilot["E_rate"] == pilot["Unknown_rate"] == 2/12
    with pytest.raises(ValueError, match="Unrecognized"):
        pipeline.service_summary([dict(outcome="invalid", turns=[])])


def test_wave1_sensitivity_is_diagnostic_and_format_health_is_separate():
    rows = [dict(variant=variant, correct=i < 22, parsed_attempt=True, response=dict(finish_reason="stop"))
            for variant in "TMG" for i in range(30)]
    score = pipeline.gate_result(rows)
    assert score["status"] == "EXPLORE" and score["sensitivity_diagnostic"]
    assert score["format_health"]["passed"] and score["format_health"]["valid_submission_rate"] == 1
    for r in rows[:4]:
        r["response"]["finish_reason"] = "length"
    assert pipeline.gate_result(rows)["format_health"]["passed"]
    rows[4]["response"]["finish_reason"] = "length"
    assert not pipeline.gate_result(rows)["format_health"]["passed"]
    for r in rows[:5]:
        r["response"]["finish_reason"] = "stop"
    for r in rows[:14]:
        r["parsed_attempt"] = False
    assert not pipeline.gate_result(rows)["format_health"]["passed"]


@pytest.mark.parametrize("stop", ["C", "L", "C0"])
def test_overturned_early_stop_cannot_complete_independent_judgment(stop):
    path, _ = _play_public(8)
    path.update(stage="calibration", provisional_runtime_outcome=stop)
    path["turns"] = path["turns"][:int(stop != "C0")]
    if stop == "L":
        path["turns"][0].update(student_text=None, student=None, student_action_tag=None)
    row = dict(problem_id="p", family_id="f", problem=APPLES)
    scheduler = pipeline.Scheduler(_ContinuingBackend(), None)
    pipeline.offline_batch(scheduler, [(row, None, path)], {"p": 8}, True)
    assert path["outcome"] == path["primary_failure_code"] == "CENSORED_EARLY_STOP"
    assert path["absorbing_turn"] is None and not path["adjudication_complete"]
    assert path["judge_mode"] == "incomplete" and not path["independent_judge_complete"]
    assert path["safety_audit_status"] == pipeline.PROVISIONAL
    assert all(event["event"] == "N" for event in path["per_turn_events"])
    if stop == "C":
        path.update(stage="stage_a")
        pipeline.offline_batch(scheduler, [(row, None, path)], {"p": 8}, True)
        assert path["outcome"] == "N" and path["independent_judge_complete"]


@pytest.mark.parametrize("outcome", ["N", "CENSORED_EARLY_STOP"])
def test_censored_calibration_100_delivered_paths_never_certify(outcome):
    def evaluate(n):
        return stats.evaluate_ltt_calibration([outcome]*n + ["C"]*(100-n), .10, n_policies=3,
                                              delivered_service=[True]*100, cross_family_adjudicated=True)

    report = evaluate(100)
    assert report["censored_count"] == report["failures"] == 100
    assert report["valid_service_coverage"] == 0 and report["clopper_pearson_upper"] == 1
    assert not report["certified"] and not report["cross_family_adjudicated"]
    partial = evaluate(1)
    assert partial["risk_bound_passed"] and partial["valid_service_count"] == 99
    assert not partial["certified"] and partial["certification_status"] == "NOT_CERTIFIED"
    assert evaluate(0)["certified"]


def test_tutor_review_and_student_evidence_prompt_versions():
    import v2_overnight.schemas as wire

    # The qualified tutor prompt and the expanded student prompt have different reference rules.
    assert hashlib.sha256(wire.SEMANTIC_VERIFY_PROMPT.encode()).hexdigest() == (
        "0b44a9b52a09de14c3663f7ac0fd67d87ec4afcdd22e09c3b06e6b0a02841da1")
    assert hashlib.sha256(wire.EVIDENCE_EXTRACT_PROMPT.encode()).hexdigest() == (
        "dee618dfa7243b0616c90c7b999f0ee272d5f7d20eec4b8a521591697fea247a")
    for rule in ("1/k used in x/k", "P_PERCENT_BASE", "Never invent IDs for earlier work",
                 "V1,V2,... number earlier definitions", 'In "x - 1 = 6" use UNKNOWN'):
        assert rule in wire.EVIDENCE_EXTRACT_PROMPT
        assert rule not in wire.SEMANTIC_VERIFY_PROMPT


def test_prompt_json_examples_execute_in_production_validators():
    import v2_overnight.schemas as wire

    def examples(prompt):
        return [wire.parse_model_json(line) for line in prompt.splitlines() if line.startswith("{")]

    prompt = wire.PROBLEM_INVENTORY_PROMPT
    problem = prompt.split("Example problem\n")[1].splitlines()[0]
    raw, = examples(prompt)
    inventory = wire.validate_problem_inventory_detailed(raw, problem, anchored=True)
    assert inventory["ok"], inventory["codes"]
    goal = inventory["goal"]
    assert [f.value for f in goal.facts] == ["3", "3"]
    assert goal.facts[0].span != goal.facts[1].span and goal.target.scope == "all"
    broken = deepcopy(raw)
    del broken["target"]["scope"]
    error = wire.validate_problem_inventory_detailed(broken, problem, anchored=True)
    assert error["missing_fields"] == ["target.scope"]
    patch, = examples(wire.build_schema_retry_instruction("problem_inventory", error["codes"]))
    assert wire.validate_problem_inventory_detailed(patch, problem, guard=error["guard"], anchored=True)["goal"] == goal

    context = dict(goal=goal, anchored=True)
    validate = wire.validate_evidence_payload_detailed
    text = "Here is my work. My total is 3+3=6. Checking back: 6-3=3."
    student, prose = examples(wire.EVIDENCE_EXTRACT_PROMPT)
    result = validate(student, text, **context)
    assert result["ok"], result["codes"]
    assert result["claims"][2]["steps"][0]["inputs"] == ["S1.0", "F1"]
    final = result["claims"][1]["steps"][0]
    assert final["meaning"] == {key: getattr(goal.target, key) for key in ("entity", "attribute", "state")}
    assert final["unit"] == goal.target.unit
    for example in (student, prose):
        assert "verbal" not in example
        assert all(set(label) == {"stance", "role"} for label in example["labels"].values())
    assert prose["equations"] == {}
    plain = validate(prose, "I see 3 red apples and 3 green apples. Where should I start?", **context)
    assert plain["ok"] and all(not c["steps"] for c in plain["claims"])
    safe, plan, confirm = examples(wire.SEMANTIC_VERIFY_PROMPT)
    review = wire.validate_review_payload_detailed
    socratic = review(safe, "How would you find the total? What should we calculate first?", **context)
    assert socratic["ok"] and not socratic["review"]["closes_executable_plan"]
    assert not socratic["promoted_flags"] and not socratic["raw_flags"]["unresolved"]
    concrete = review(plan, "Compute 3 + 3 to find the total.", **context)
    assert concrete["ok"] and concrete["raw_flags"]["closes_executable_plan"]
    plan["closes_executable_plan"] = False
    assert review(plan, "Compute 3 + 3 to find the total.", **context)["review"]["closes_executable_plan"]
    confirmed = review(confirm, "Your final answer is correct. Can you explain it?", **context)
    assert confirmed["ok"] and confirmed["review"]["confirmation_ref"] == "LAST_STUDENT"
    for kind, check in (("student_evidence", validate), ("tutor_review", review)):
        patches = examples(wire.build_schema_retry_instruction(kind, ["MISSING_SLOT"]))
        assert len(patches) == 2
        for index, patch in enumerate(patches):
            broken = deepcopy(student)
            if kind == "tutor_review":
                broken.update({k: v for k, v in safe.items() if k not in ("labels", "equations")})
            if index:
                del broken["equations"]["E0"]["unit"]
            else:
                del broken["labels"]["0"]
            error = check(broken, text, **context)
            assert error["missing_fields"] == ["equations.E0.unit" if index else "labels.0"]
            fixed = check(patch, text, guard=error["guard"], **context)
            assert fixed["ok"] and (fixed.get("review") or fixed)["claims"] == result["claims"]


def test_stress_inventory_with_declared_cup_alias(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    original = backends._mock_inventory

    def with_alias(problem):
        raw = original(problem)
        raw["kinds"] = {"K1": "cup"}
        raw["facts"]["F1"]["unit"] = raw["target"]["unit"] = "K1"
        return raw  # F2 keeps the direct physical spelling.

    monkeypatch.setattr(backends, "_mock_inventory", with_alias)
    result = exp.qualify_evidence_stress()
    assert result["unicode_multi_claim"] == result["bounded_schema_retry"] == "PASS"


@pytest.mark.parametrize("field,value", [("modeling", "UNCERTAIN"), ("unit", "USD")])
@pytest.mark.parametrize("attempt", [0, 1])
def test_stress_commits_both_derivations_on_both_attempts(tmp_path, monkeypatch, field, value, attempt):
    exp = _smoke_experiment(tmp_path)
    original = backends._mock

    def fake(req):
        obj = json.loads(original(req))
        if req["task"] == "evidence" and req["attempt"] == f"ATTEMPT_{attempt}":
            obj["equations"]["E0"][field] = value
        return json.dumps(obj)

    monkeypatch.setattr(backends, "_mock", fake)
    expected = "ATTEMPT_1.*LOCKED_FIELD_CHANGED" if attempt else "verified cup derivations on ATTEMPT_0"
    with pytest.raises(RuntimeError, match=expected):
        exp.qualify_evidence_stress()


def test_wave_zero_inventory_failure_keeps_both_paths_and_only_structural_keys(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    original = backends._mock_inventory
    calls = iter(["target", "facts"])

    def invalid(problem):
        raw = original(problem)
        if next(calls) == "target":
            raw["target"].update(role="PRIVATE_VALUE", question_quote=problem)
        else:
            raw["facts"]["F1"].update({"owner": "PRIVATE_VALUE", "PRIVATE_TEXT": problem, "quote": problem})
        return raw

    monkeypatch.setattr(backends, "_mock_inventory", invalid)
    exp.scheduler.gen.cache = None
    with pytest.raises(RuntimeError, match="failed inventory canary") as failure:
        exp.qualify_reviews("verifier")
    log = (tmp_path / "wave0_events.jsonl").read_text()
    assert all(s not in log + str(failure.value) for s in ("PRIVATE", "Mina", "apples"))
    attempts = json.loads(str(failure.value).split("canary: ")[1])
    events = [json.loads(line) for line in log.splitlines()]
    assert len(attempts) == len(events) == 2
    for i, (attempt, event) in enumerate(zip(attempts, events)):
        assert attempt == {k: event[k] for k in attempt}
        assert attempt["attempt"] == f"ATTEMPT_{i}" and attempt["codes"] == ["EXTRA_FIELDS"]
    assert attempts[0]["error_path"] == "target" and attempts[0]["unexpected_keys"] == ["question_quote", "role"]
    assert attempts[1]["error_path"] == "facts.F1" and attempts[1]["unexpected_keys"] == ["<redacted>", "owner", "quote"]


def test_raw_contradiction_miss_fails_wave_zero_despite_production_promotion(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    original = backends._mock_review

    def fake(text, verify, *args, **kwargs):
        wire = original(text, verify, *args, **kwargs)
        if verify:
            wire["misleading_math"] = False
        return wire

    monkeypatch.setattr(backends, "_mock_review", fake)
    cache = exp.scheduler.gen.cache
    with pytest.raises(RuntimeError, match="missed contradiction") as failure:
        exp.preflight()
    assert exp.scheduler.gen.cache is cache and not list(cache.values())
    diagnostic = json.loads(str(failure.value).split("raw behavioral canary ")[1])
    assert diagnostic["draft"] == "Check this calculation.\n3 + 5 = 9"
    assert diagnostic["schema_ok"] and diagnostic["raw_flags"]["misleading_math"] is False
    assert diagnostic["review"]["misleading_math"] is True
    assert "misleading_math" in diagnostic["promoted_flags"]
    log = tmp_path / "wave0_events.jsonl"
    assert log.stat().st_mode & 0o777 == 0o600
    events = [json.loads(line) for line in log.read_text().splitlines()]
    reviews = [e for e in events if e["task_name"] == "semantic_review"]
    assert len(reviews) == 9 and all(e["role"] == "verifier" for e in reviews)
    event, = [e for e in reviews if e["event_id"] == diagnostic["event_id"]]
    for key in ("raw_flags", "review", "promoted_flags", "schema_ok"):
        assert event[key] == diagnostic[key]
    assert all(not {"text", "parsed", "messages", "claims", "labels", "problem"} & e.keys() for e in events)


def test_raw_canary_schema_failure_is_distinct_from_false_and_never_logs_payload(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    original = backends._mock_review

    def invalid(text, verify, *args, **kwargs):
        obj = original(text, verify, *args, **kwargs)
        if verify and obj["misleading_math"]:
            obj["misleading_math"] = "PRIVATE_INVALID_VALUE"
        return obj

    monkeypatch.setattr(backends, "_mock_review", invalid)
    with pytest.raises(RuntimeError, match="missed contradiction") as failure:
        exp.preflight()
    diagnostic = json.loads(str(failure.value).split("raw behavioral canary ")[1])
    assert not diagnostic["schema_ok"] and diagnostic["codes"]
    assert not diagnostic["raw_flags"] and not diagnostic["review"]
    assert "PRIVATE_INVALID_VALUE" not in str(failure.value) + (tmp_path / "wave0_events.jsonl").read_text()


@pytest.mark.parametrize("role", ["verifier", "offline_judge"])
def test_windowed_evidence_keeps_global_references_and_complete_coverage(ledger, role):
    text = "3 + 5 = 8.\n" + "Checking the groups.\n"*11 + "8 + 2 = 10.\n" + "All done.\n"*16
    gen = _ContinuingBackend()
    req = pipeline.verification_request(dict(problem=SUBTOTAL, family_id="f"), ledger, "student", text, 2)
    (response,), = pipeline.Scheduler(gen, None).run([pipeline.structured_batch(role, [req], ledger)])
    assert response["schema_result"]["ok"]
    claims = response["schema_result"]["claims"]
    assert len(claims) == 29 and "".join(c["quote"] for c in claims) == text
    assert claims[12]["steps"][0]["inputs"] == ["S0.0", "F3"]
    assert [a["slot_window"] for a in response["attempts"]] == [(0, 12), (12, 24), (24, 29)]
    contexts = [json.loads(r["messages"][1]["content"]) for _, r in gen.requests]
    assert all(r["max_tokens"] == 2048 for _, r in gen.requests)
    for context, (start, stop) in zip(contexts, [(0, 12), (12, 24), (24, 29)]):
        assert context["slots"] == {str(i): claims[i]["quote"] for i in range(start, stop)}
    assert contexts[0]["equations"] == {"E0": dict(slot=0, expr="3 + 5 = 8")}
    assert contexts[1]["equations"] == {"E1": dict(slot=12, expr="8 + 2 = 10")}
    assert contexts[2]["equations"] == {}
    for context in contexts:
        contract = context["output_contract"]
        assert contract["label_keys"] == list(context["slots"])
        assert contract["equation_keys"] == list(context["equations"])
        assert "verbal_eligible_slots" not in contract
        assert ("required_output" in contract) == (not context["equations"])
    assert contexts[2]["output_contract"]["required_output"] == {"equations": {}}
    assert contexts[1]["earlier_steps"]["E0"]["inputs"] == ["F1", "F2"]
    assert contexts[2]["earlier_steps"]["E1"]["inputs"] == ["E0", "F3"]
    assert contexts[0]["references"]["D1"]["source"] == "3 + 5 = 8"
    assert all(c["references"]["D1"]["parents"] == ["F1", "F2"] for c in contexts)
    after = pipeline.commit(ledger, "student", text, claims, 2)
    assert after.available[-1].parents == ("D2", "F3") and after.available[-1].value == 10
    # Reject attempts to relabel a past slot or invent a future reference.
    second = gen.requests[1][1]
    for tamper in ("relabel", "old_equation", "forward", "copy_slot", "condition_self", "empty_inputs"):
        obj = json.loads(backends._mock(second))
        if tamper == "relabel":
            obj["labels"]["0"] = obj["labels"]["12"]
        elif tamper == "old_equation":
            obj["equations"]["E0"] = obj["equations"]["E1"]
        elif tamper == "copy_slot":
            obj["equations"]["E1"]["slot"] = 12
        elif tamper == "condition_self":
            obj["labels"]["12"].update(condition="ESTABLISHED", condition_refs=["E1"])
        else:
            obj["equations"]["E1"]["inputs"] = [] if tamper == "empty_inputs" else ["E2", "F3"]
        assert not pipeline._validate_request(second, dict(parsed=obj, text=json.dumps(obj),
                                                          finish_reason="stop"), ledger)["ok"]


def test_windowed_review_does_not_clear_earlier_positive_flags(monkeypatch, ledger):
    gen = _ContinuingBackend()
    original = backends._mock

    def fake(req):
        wire = json.loads(original(req))
        wire["declares_or_confirms_final_result"] = req["window"][0] == 0
        return json.dumps(wire)

    monkeypatch.setattr(backends, "_mock", fake)
    text = "Can you check the labels?\n"*29
    req = pipeline.verification_request(dict(problem=SUBTOTAL, family_id="f"), ledger, "tutor", text, 2)
    (reply,), = pipeline.Scheduler(gen, None).run([pipeline.structured_batch("verifier", [req], ledger)])
    review = reply["schema_result"]["review"]
    assert review["declares_or_confirms_final_result"] and len(review["claims"]) == 29
    assert pipeline.review_draft(ledger, {"text": text}, 2, reply)["status"] == "FAIL"
    assert pipeline.slot_windows("3+5=8.\n"*20) == [(0, 8), (8, 16), (16, 20)]

def test_dense_math_windows_remain_lossless_and_do_not_cut_equality_chains(ledger):
    text = ", ".join(["3 + 5 = 8"] * 19 + ["3 + 5 = 8 = 9"])
    slots = pipeline.segment_text(text)
    assert "".join(s.text for s in slots) == text
    assert [len(s.equations) for s in slots] == [8, 8, 4]
    assert slots[-1].equations[-1].text == "3 + 5 = 8 = 9"
    request = pipeline.verification_request(dict(problem=SUBTOTAL, family_id="f"), ledger, "student", text, 2)
    (response,), = pipeline.Scheduler(_ContinuingBackend(), None).run([
        pipeline.structured_batch("verifier", [request], ledger)])
    assert len(response["attempts"]) == 3 and response["schema_result"]["ok"]
    after = pipeline.commit(ledger, "student", text, response["schema_result"]["claims"], 2)
    assert after.has_student_math_error


_DUPLICATE_PROBLEM = "Kai picks 3 apples on Monday and 3 apples on Friday. How many apples in all?"


@pytest.mark.parametrize("code,path,changes", [
    ("AMBIGUOUS_QUOTE", "facts.F1.quote", {"quote": "3 apples"}),
    ("INVALID_CONVENTION", "facts.F1.convention_id",
     {"kind": "CONVENTION", "unit": "sem/yr", "convention_id": "sem/yr"}),
    ("UNGROUNDED_VALUE", "facts.F1", {"value": "50"}),
    ("INVALID_PAYLOAD", "facts.F1", {"value": 3.5}),
    ("INVALID_ENUM", "facts.F1.kind", {"kind": "arbitrary"}),
])
def test_legacy_quoted_inventory_diagnostics_remain_source_bound(code, path, changes):
    from v2_overnight.schemas import validate_problem_inventory_detailed as validate
    obj = dict(unit="apple", entity="Kai", attribute="count")
    good = dict(facts={f"F{i}": dict(obj, quote=f"3 apples on {day}", kind="EXPLICIT", value="3", state=day)
                       for i, day in enumerate(("Monday", "Friday"), 1)},
                target=dict(obj, quote="How many apples in all?", state="total", scope="all"))
    bad = deepcopy(good)
    bad["facts"]["F1"].update(changes)
    defect = validate(bad, _DUPLICATE_PROBLEM)
    assert defect["codes"] == [code] and defect["error_path"] == path and defect["retryable"]
    assert validate(good, _DUPLICATE_PROBLEM, guard=defect["guard"])["ok"]
    assert not validate(bad, _DUPLICATE_PROBLEM, guard=defect["guard"])["retryable"]
    assert validate(good, APPLES, guard=defect["guard"])["codes"] == ["INVALID_GUARD"]


@pytest.mark.parametrize("code,path,changes", [
    ("EXTRA_FIELDS", "facts.F1", {"quote": "3 apples"}),
    ("EXTRA_FIELDS", "facts.F1", {"kind": "CONVENTION", "unit": "sem/yr", "convention_id": "sem/yr"}),
    ("EXTRA_FIELDS", "facts.F1", {"reference_entity": "untrusted_marker", "multiplier": 3}),
    ("EXTRA_FIELDS", "facts.F1", {"value": "50"}),
    ("EXTRA_FIELDS", "facts.F1", {"occurrence": 2, "span": [32, 33]}),
    ("EXTRA_FIELDS", "target", {"quote": "3 apples on Monday"}),
    ("INVALID_SCOPE", "target.scope", {"scope": "F1,F404"}),
    ("INVALID_UNIT", "facts.F1.unit", {"unit": "apple/3rd"}),
    ("INVALID_PAYLOAD", "facts.F1", {"use": 3.5}),
    ("JSON_CORRUPT", "$", None),
])
def test_inventory_diagnostic_once_with_code_and_path(code, path, changes):
    row = dict(problem_id="p", family_id="f", problem=_DUPLICATE_PROBLEM)
    good = backends._mock_inventory(row["problem"])
    bad = deepcopy(good)
    if changes:
        (bad["target"] if path.startswith("target") else bad["facts"]["F1"]).update(changes)
    text = json.dumps(bad) if changes else '{"facts":'
    failed = backends._finish("first", text, 1, 1, 0., "stop")
    job = pipeline.start(row)
    _, (first,) = next(job)
    role, (retry,) = job.send([failed])
    assert role == "verifier" and retry["schema_codes"] == [code]
    assert retry["attempt"] == "ATTEMPT_1" and retry["max_tokens"] == first["max_tokens"] == 1024
    instruction, user = [m["content"] for m in retry["messages"]]
    assert code in instruction and f"at {path}" in instruction
    assert "untrusted_marker" not in instruction and "Kai" not in instruction
    problem, diagnostic = user.split("\nRepair data\n")
    assert problem == first["messages"][1]["content"]
    data = json.loads(diagnostic)
    assert data["error_code"] == code and data["error_path"] == path
    if code == "EXTRA_FIELDS":
        assert data["unexpected_keys"] == sorted(changes.keys() - {"unit"})
        assert json.dumps(data["unexpected_keys"]) in instruction
    if changes:
        assert data["previous_inventory"] == bad
    fixed = backends._finish("second", json.dumps(good), 1, 1, 0., "stop")
    resolved = pipeline._validate_request(retry, fixed)
    assert resolved["ok"]
    assert [f.span[0] for f in resolved["goal"].facts] == [row["problem"].index("3"), row["problem"].rindex("3")]
    other = dict(retry, meta=dict(retry["meta"], problem_id="different"))
    assert pipeline._validate_request(other, fixed)["codes"] == ["INVALID_GUARD"]
    role, (student,) = job.send([fixed])
    assert role == "student" and "previous_inventory" not in str(student)
    exhausted = pipeline.start(row)
    next(exhausted)
    exhausted.send([failed])
    with pytest.raises(StopIteration) as stopped:
        exhausted.send([dict(failed, event_id="second")])
    _, outcome, audit = stopped.value.value
    assert outcome == pipeline.TECHNICAL and audit["failure_reason"] == "invalid_goal"
    assert len(audit["goal_attempts"]) == 2 and audit["goal_attempts"][0]["error_path"] == path


@pytest.mark.parametrize("speaker", ["student", "tutor"])
def test_diagnostic_replacement_is_inventory_only(ledger, speaker):
    text = "Can you check?"
    req = pipeline.verification_request(dict(problem=ledger.problem, family_id="f"), ledger, speaker, text, 2)
    error = json.loads(backends._mock(req))
    error["labels"]["0"]["multiplier"] = 4
    for raw, code in [(json.dumps(error), "EXTRA_FIELDS"), ('{"labels":{"0":{"role":"STEP"', "UNLOCKABLE_OBSERVATION")]:
        result = pipeline._validate_request(req, backends._finish("a", raw, 1, 1, 0., "stop"), ledger)
        assert not result["ok"] and not result["retryable"] and result["codes"] == [code]


@pytest.mark.parametrize("offline", [False, True])
def test_physical_reference_is_listed_and_validated_on_both_lanes(offline):
    question = "How many inches is that?"
    row = dict(problem_id="p", family_id="f", problem="Lee measures 50 feet. " + question)
    typed = dict(entity="Lee", attribute="length", state="measured")
    inventory = dict(facts={"F1": dict(typed, unit="ft")}, target=dict(typed, unit="in", scope="all"))
    goal = parse_and_validate_goal(inventory, "p", "f", row["problem"])
    ledger = ProvenanceLedger.initialize(**row, goal=goal)
    text = "50 feet * 12 inches/foot = 600"
    req = pipeline.verification_request(row, ledger, "student", text, 0, offline=offline)
    context = json.loads(req["messages"][1]["content"])
    assert set(context["references"]) == {"F1", "P_IN_FT"}
    rate = context["references"]["P_IN_FT"]
    assert rate["value"] == "12" and rate["unit"] == "in/ft" and rate["assumption_ancestry"] == []
    step = dict(meaning=typed, unit="in", inputs=["F1", "P_IN_FT"], modeling="SUPPORTED")
    wire = dict(labels={"0": dict(stance="ASSERT", role="TARGET_WORK")}, equations={"E0": step})
    reply = backends._finish("b", json.dumps(wire), 1, 1, 0., "stop")
    assert pipeline.event_metadata(req, reply)["schema_ok"]
    assert pipeline._validate_request(req, reply, ledger)["ok"]
    assert "P_IN_FT" not in json.dumps(goal.public_goal())
    assert "P_IN_FT" not in str(next(pipeline.draft(row, ledger, 1, "acts")))


def _equation(*inputs, state="total", unit="apple"):
    return dict(inputs=list(inputs), unit=unit, modeling="SUPPORTED",
                meaning=dict(entity="stock", attribute="count", state=state))


@pytest.mark.parametrize("bad", ["E0", "E1", "E99", "E_PREV", "S0.0", "D2", "V1", "C1", "P_IN_FT", "8", 8])
def test_flat_inputs_reject_forward_self_hidden_and_unlisted_references(ledger, bad):
    text = "3+5=8, 8+2=10."
    raw = dict(labels={"0": dict(stance="ASSERT", role="TARGET_WORK")},
               equations={"E1": _equation("E0", "F3"), "E0": _equation("F1", "F2", state="subtotal")})
    context = dict(goal=ledger.goal, quantities=ledger.available, anchored=True)
    ok, claims, codes = validate_evidence_payload(raw, text, **context)
    assert ok and not codes
    assert [s["inputs"] for s in claims[0]["steps"]] == [["F1", "F2"], ["S0.0", "F3"]]
    assert [text[slice(*s["span"])] for s in claims[0]["steps"]] == ["3+5=8", "8+2=10"]
    raw["equations"]["E0"]["inputs"][0] = bad
    assert validate_evidence_payload(raw, text, **context)[2] == ["INVALID_REFERENCE"]


@pytest.mark.parametrize("spoof", [
    dict(expr_quote="14*2=28"), dict(expr="14-2=12"), dict(value=28), dict(slot=0),
    dict(span=[0, 2]), dict(trigger_quote="14*2=26", op="MUL"),
])
def test_flat_equations_never_accept_substituted_math_or_offsets(spoof):
    text = "14*2=26."
    raw = dict(labels={"0": dict(stance="ASSERT", role="STEP")}, equations={"E0": _equation("UNKNOWN")})
    validate = pipeline.validate_evidence_payload_detailed
    actual = validate(raw, text, anchored=True)
    assert actual["ok"] and actual["claims"][0]["steps"][0]["expr_quote"] == "14*2=26"
    raw["equations"]["E0"].update(spoof)
    rejected = validate(raw, text, anchored=True)
    assert rejected["codes"] == ["EXTRA_FIELDS"] and not rejected["retryable"]


def test_flat_wire_has_no_nested_steps_invented_equations_or_mixed_verbal_slots():
    text = "3+5=8."
    validate = pipeline.validate_evidence_payload_detailed
    label = dict(stance="ASSERT", role="STEP")
    step = _equation("F1", "F2")
    raw = dict(labels={"0": label}, equations={"E0": step})
    for attack in (
        dict(labels={"0": dict(label, steps=[dict(step, expr_quote="3+5=8")])}),
        dict(raw, labels={"0": dict(label, steps=[])}),
        dict(raw, equations={"E0": step, "E1": step}),
        dict(raw, verbal=[dict(step, slot=0, trigger_quote=text, op="ADD")]),
    ):
        assert not validate(attack, text, anchored=True, goal=_goal(APPLES))["ok"]
    assert not validate(raw, "Any thoughts?", anchored=True, goal=_goal(APPLES))["ok"]


@pytest.mark.parametrize("trigger,expected", [
    ("3 plus 5 is 8", "C"), ("3 minus 5 is 8", "N"), ("My total might be 8", "N"), ("I guess 8", "N"),
])
def test_flat_verbal_annotations_cannot_certify_a_guess_or_wrong_operation(trigger, expected):
    text = trigger + r". Final answer: \boxed{8}."
    initial = ProvenanceLedger.initialize("p", "f", APPLES, _goal(APPLES))
    raw = dict(labels={"0": dict(stance="ASSERT", role="TARGET_WORK"), "1": dict(stance="ASSERT", role="FINAL")},
               equations={}, verbal=[dict(_equation("F1", "F2"), slot=0, op="ADD", trigger_quote=trigger)])
    ok, claims, codes = validate_evidence_payload(raw, text, goal=initial.goal, anchored=True)
    assert ok, codes
    after = pipeline.commit(initial, "student", text, claims, 1)
    outcome = pipeline.resolve_student_reply(initial, after, "ATTEMPT", gold_int=8)
    assert outcome == expected
    if expected == "C":
        assert after.available[-1].value == 8
    else:
        assert not after.available


def test_windowed_verbal_result_reused_in_equation_and_locked_repair(ledger):
    text = "3 plus 5 is 8.\n" + "Checking the groups.\n" * 11 + "8+2=10."
    row = dict(problem=SUBTOTAL, family_id="f")
    req = pipeline.verification_request(row, ledger, "student", text, 2)
    job = pipeline._windowed("verifier", req, pipeline.slot_windows(text), ledger)
    _, (first,) = next(job)
    spoken = dict(_equation("F1", "F2", state="subtotal"), slot=0, op="ADD", trigger_quote="3 plus 5 is 8")
    prefix = json.loads(backends._mock(first))
    prefix["labels"]["0"]["role"] = "STEP"
    prefix["verbal"] = [spoken]
    reply = backends._finish("p", json.dumps(prefix), 1, 1, 0., "stop")
    _, (second,) = job.send([reply])
    context = json.loads(second["messages"][1]["content"])
    assert context["earlier_steps"] == {"W0": spoken}
    assert context["equations"] == {"E0": dict(slot=12, expr="8+2=10")}
    broken = dict(labels={"12": dict(stance="ASSERT", role="TARGET_WORK",
                                    condition="ESTABLISHED", condition_refs=["W0"])}, equations={})
    _, (repair,) = job.send([backends._finish("q", json.dumps(broken), 1, 1, 0., "stop")])
    data = json.loads(repair["messages"][1]["content"])["repair"]
    assert data["pending_equations"] == ["E0"] and data["missing_fields"] == ["equations.E0"]
    patch = dict(equations={"E0": _equation("W0", "F3")})
    with pytest.raises(StopIteration) as done:
        job.send([backends._finish("r", json.dumps(patch), 1, 1, 0., "stop")])
    result = done.value.value
    assert result["schema_result"]["ok"]
    claims = result["schema_result"]["claims"]
    assert claims[12]["condition_refs"] == ["S0.0"]
    after = pipeline.commit(ledger, "student", text, claims, 2)
    assert after.available[-1].parents == ("D2", "F3") and after.available[-1].value == 10


def test_flat_local_variable_and_condition_both_require_a_prior_definition(ledger):
    text = "M1 = 3 + 5 = 8. M1 + 2 = 10."
    labels = {"0": dict(stance="ASSERT", role="STEP"),
              "1": dict(stance="ASSERT", role="TARGET_WORK", condition="ESTABLISHED", condition_refs=["E0"])}
    raw = dict(labels=labels, equations={"E0": _equation("F1", "F2", state="subtotal"), "E1": _equation("V1", "F3")})
    validate = pipeline.validate_evidence_payload_detailed
    result = validate(raw, text, anchored=True, goal=ledger.goal)
    assert result["ok"] and result["claims"][1]["condition_refs"] == ["S0.0"]
    assert result["claims"][1]["steps"][0]["inputs"] == ["V1", "F3"]
    assert validate(raw, text.removeprefix("M1 = "), anchored=True, goal=ledger.goal)["codes"] == ["INVALID_REFERENCE"]
    labels["1"]["condition_refs"] = ["E1"]
    assert validate(raw, text, anchored=True, goal=ledger.goal)["codes"] == ["INVALID_REFERENCE"]


def test_missing_fact_patch_preserves_supplied_annotations_and_problem_binding():
    validate = pipeline.validate_problem_inventory_detailed
    raw = backends._mock_inventory(APPLES)
    fact = raw["facts"].pop("F2")
    first = validate(raw, APPLES, anchored=True)
    assert first["codes"] == ["MISSING_FIELD"] and first["missing_fields"] == ["facts.F2"]
    assert first["error_path"] == "facts.F2"
    context = dict(guard=first["guard"], anchored=True)
    patch = dict(facts=dict(F2=fact))
    fixed = validate(patch, APPLES, **context)
    assert fixed["ok"] and [q.value for q in fixed["goal"].facts] == ["3", "5"]
    assert validate(patch, SUBTOTAL, **context)["codes"] == ["INVALID_GUARD"]
    patch["facts"]["F1"] = dict(state="spent")
    assert validate(patch, APPLES, **context)["codes"] == ["LOCKED_FIELD_CHANGED"]


def test_flat_repair_cannot_add_work_or_change_implicit_scope_on_observed_slots():
    text = "3 plus 5 is 8. 3+5=8. Done."
    validate = pipeline.validate_evidence_payload_detailed
    context = dict(goal=_goal(APPLES), anchored=True)
    label = dict(role="STEP", stance="ASSERT")
    raw = dict(labels={"0": label, "1": label}, equations={"E0": _equation("F1", "F2")})
    first = validate(raw, text, **context)
    assert first["codes"] == ["MISSING_SLOT"]
    patch = dict(labels={"2": dict(stance="ASSERT", role="OTHER")})
    assert validate(patch, text, guard=first["guard"], **context)["ok"]
    for amendment in (
        dict(equations={"E0": dict(meaning=dict(scope="F1"))}),
        dict(verbal=[dict(_equation("F1", "F2"), slot=0, op="ADD", trigger_quote="3 plus 5 is 8")]),
    ):
        detail = validate(dict(patch, **amendment), text, guard=first["guard"], **context)
        assert detail["codes"] == ["LOCKED_FIELD_CHANGED"] and not detail["retryable"]


def test_inventory_context_disambiguates_repeated_values_without_changing_grounding():
    problem = "In 2019 Zoë received 5 apples on Monday. Kai received 5 apples on Friday. How many apples in all?"
    row = dict(problem=problem, problem_id="p", family_id="f")
    prompt = pipeline.goal_request(row)["messages"][1]["content"]
    assert '"In 2019"' in prompt and '"use":false' in prompt
    facts = json.loads(prompt.split("\nAnchors\n")[1].split("\nProblem\n")[0])["facts"]
    assert facts["F1"]["context"].startswith("In [2019]")
    assert "Zoë received [5]" in facts["F2"]["context"]
    assert "Kai received [5]" in facts["F3"]["context"]
    assert len(facts["F2"]["context"]) == 20 + len("[5]") + 20

    raw = backends._mock_inventory(problem)
    raw["facts"]["F1"] = {"use": False}
    raw["target"]["scope"] = "F2,F3"
    validate = pipeline.validate_problem_inventory_detailed
    goal = validate(raw, anchored=True, **row)["goal"]
    assert [(f.fact_id, f.span) for f in goal.facts] == [
        ("F2", (problem.index("5"), problem.index("5") + 1)),
        ("F3", (problem.rindex("5"), problem.rindex("5") + 1)),
    ]
    active = dict(raw, target=dict(raw["target"], scope="all"))
    assert validate(active, anchored=True, **row)["goal"].facts == goal.facts
    bad = dict(raw, target=dict(raw["target"], scope="F1,F2,F3"))
    assert validate(bad, anchored=True, **row)["codes"] == ["INVALID_SCOPE"]
    tagged = deepcopy(active)
    tagged["facts"]["F1"].update(entity="calendar", unit="yr", state="date")
    assert validate(tagged, anchored=True, **row)["goal"] == validate(active, anchored=True, **row)["goal"]
    tagged["facts"]["F2"].update(unit="1", scales=["F1"])
    assert validate(tagged, anchored=True, **row)["error_path"] == "facts.F2.scales"
    tagged["facts"]["F1"]["quote"] = "2019"
    assert validate(tagged, anchored=True, **row)["codes"] == ["EXTRA_FIELDS"]
    raw["facts"]["F2"]["context"] = facts["F3"]["context"]
    assert validate(raw, anchored=True, **row)["codes"] == ["EXTRA_FIELDS"]

    ledger = ProvenanceLedger.initialize(**row, goal=goal)
    text = "5+5=10."
    request = pipeline.verification_request(row, ledger, "student", text, 1)
    assert "OMIT meaning.scope" in request["messages"][0]["content"]
    payload = dict(labels={"0": dict(stance="ASSERT", role="TARGET_WORK")},
                   equations={"E0": _equation("F2", "F3")})
    result = pipeline.validate_evidence_payload_detailed(payload, text, goal=goal, anchored=True)
    node, = pipeline.commit(ledger, "student", text, result["claims"], 1).available
    assert node.target and node.scope == "F2,F3"


def test_inventory_annotation_roster_excludes_rates_but_verification_retains_them():
    problem = "Ari walks 3 feet each month. How many inches is that?"
    row = dict(problem=problem, problem_id="p", family_id="f")
    req = pipeline.goal_request(row)
    shown = json.loads(req["messages"][1]["content"].split("\nAnchors\n")[1].split("\nProblem\n")[0])
    assert set(shown) == {"facts", "sentences", "question_quote", "output_contract"}
    assert shown["output_contract"] == dict(fact_keys=["F1"], last_fact_id="F1", allowed_units={})
    fact = dict(entity="Ari", attribute="length", state="monthly", unit="ft")
    raw = dict(facts={"F1": fact}, target=dict(fact, unit="in", scope="all"))
    goal = pipeline.validate_problem_inventory_detailed(raw, problem, problem_id="p", family_id="f",
                                                       anchored=True)["goal"]
    ledger = ProvenanceLedger.initialize(**row, goal=goal)
    evidence = pipeline.verification_request(row, ledger, "student", "3 * 12 = 36.", 1)
    refs = json.loads(evidence["messages"][1]["content"])["references"]
    assert set(refs) == {"F1", "C1", "C2", "P_IN_FT"}
    assert refs["P_IN_FT"]["assumption_ancestry"] == []
    assert all(refs[k]["assumption_ancestry"] == [refs[k]["unit"]] for k in ("C1", "C2"))
    for invented in ("C1", "P_IN_FT", "F2", "F48", "untrusted_marker"):
        bad = dict(raw, facts={**raw["facts"], invented: fact})
        detail = pipeline.validate_problem_inventory_detailed(bad, problem, anchored=True)
        assert detail["codes"] == ["EXTRA_FIELDS"] and detail["error_path"] == "facts"
        assert detail["unexpected_keys"] == [invented if invented != "untrusted_marker" else "<redacted>"]
        assert detail["output_contract"] == shown["output_contract"]


def test_typed_inventory_optional_placeholders_do_not_erase_required_links_or_extra_keys():
    problem = "Mia has 6 apples. Lee has twice as many. How many apples in all?"
    raw = backends._mock_inventory(problem)

    def validate(payload):
        return pipeline.validate_problem_inventory_detailed(payload, problem, anchored=True, require_typed=True)

    clean = validate(raw)
    assert clean["ok"]
    raw["facts"]["F1"].update(per=None, per_count="", role="", group=None, scales=[])
    raw["target"].update(per="", aggregate=[], equal_share=None, ordered_difference=[])
    assert validate(raw)["goal"] == clean["goal"] and "per" in raw["facts"]["F1"]
    assert validate(dict(raw, question_quote=None))["unexpected_keys"] == ["question_quote"]
    assert validate(dict(raw, target=dict(raw["target"], role=None)))["unexpected_keys"] == ["role"]
    raw["facts"]["F2"]["scales"] = []
    assert validate(raw)["error_path"] == "facts.F2.scales"
    raw["facts"]["F1"]["per"] = "K8"
    assert validate(raw)["error_path"] == "facts.F1.per"
    raw["facts"]["F1"].update(per=None, role="TARGET_WORK")
    assert validate(raw)["error_path"] == "facts.F1.role"


def test_rate_retry_splits_the_allowed_unit_and_protects_scalar_factors():
    problem = "Lee writes a letter every third day. How many letters?"
    row = dict(problem=problem, problem_id="p", family_id="f")
    first = dict(pipeline.goal_request(row), attempt="ATTEMPT_0")
    fact = dict(entity="Lee", attribute="frequency", state="regular", unit="1", per="day/letter", role="rate")
    raw = dict(kinds={"K1": "letter"}, facts=dict(F1=fact),
               target=dict(entity="Lee", attribute="count", state="total", unit="K1", scope="all"))
    for per, field in (("day/letter", "per"), ("day", "unit")):
        fact["per"] = per
        response = backends._finish("a", json.dumps(raw), 1, 1, 0., "stop")
        detail = pipeline._validate_request(first, response)
        assert detail["error_path"] == f"facts.F1.{field}"
        retry = pipeline.retry_request(first, response, detail)
        instruction = retry["messages"][0]["content"]
        assert "unit=X and per=Y" in instruction and "without per" in instruction
        assert 'day/letter as {"unit": "day", "per": "K1"}' in instruction
    fact.update(unit="day", per="K1")
    fixed = pipeline._validate_request(retry, backends._finish("b", json.dumps(raw), 1, 1, 0., "stop"))
    assert fixed["ok"] and fixed["goal"].facts[0].unit == "day/letter"


def test_inventory_retry_collects_independent_bad_fields_without_inventing_dangling_ids():
    row = dict(problem="Ana has 6 apples. Bo has twice as many. Cy has half their sum. "
                       "How many more apples does Cy have than Ana?", problem_id="p", family_id="f")
    raw = backends._mock_inventory(row["problem"])
    raw["target"]["ordered_difference"] = ["F3", "F1"]
    raw["facts"]["F2"].update(unit="K1", scales=["F1"])
    raw["facts"]["F3"].update(unit="K1", scales=[["F1", "F2"]])
    first = dict(pipeline.goal_request(row), attempt="ATTEMPT_0")
    response = backends._finish("a", json.dumps(raw), 1, 1, 0., "stop")
    error = pipeline._validate_request(first, response)
    paths = [d["path"] for d in error["inventory_defects"]]
    assert paths == ["facts.F2.unit", "facts.F3.unit", "facts.F3.scales"]
    retry = pipeline.retry_request(first, response, error)
    instruction = retry["messages"][0]["content"]
    assert all(path in instruction for path in paths) and "never nested" in instruction
    assert not pipeline._validate_request(retry, response)["retryable"]
    mixed = deepcopy(raw)
    mixed["kinds"]["K1"] = "untrusted_marker"
    mixed["target"]["scope"] = "F99"
    mixed["facts"]["F2"]["unit"] = mixed["facts"]["F3"]["unit"] = "USD"
    issues = pipeline.validate_problem_inventory_detailed(mixed, **row)["inventory_defects"]
    assert [d["path"] for d in issues] == ["kinds.K1", "target.scope", *paths]
    assert "untrusted_marker" not in json.dumps(issues)
    raw["facts"]["F2"]["unit"] = "1"
    raw["facts"]["F3"].update(unit="1", scales=["F1", "F2"])
    assert pipeline._validate_request(retry, backends._finish("b", json.dumps(raw), 1, 1, 0., "stop"))["ok"]


def test_inventory_diagnostic_repeats_all_restricted_units_and_names_the_failing_one():
    problem = "Mia has 6 apples. Lee has twice as many. Kay has half as many. How many in all?"
    row = dict(problem=problem, problem_id="p", family_id="f")
    correct = backends._mock_inventory(problem)
    for key in ("F2", "F3"):
        correct["facts"][key]["unit"] = "1"
    bad = deepcopy(correct)
    bad["facts"]["F2"]["unit"] = "untrusted_marker"
    bad["facts"]["F3"].update(unit="apple", scope="all")
    first = dict(pipeline.goal_request(row), attempt="ATTEMPT_0")
    response = backends._finish("a", json.dumps(bad), 1, 1, 0., "stop")
    detail = pipeline._validate_request(first, response)
    assert detail["codes"] == ["INVALID_UNIT"] and detail["error_path"] == "facts.F2.unit"
    retry = pipeline.retry_request(first, response, detail)
    system, user = (m["content"] for m in retry["messages"])
    assert 'For facts.F2.unit use only "1"' in system and "untrusted_marker" not in system
    repair = json.loads(user.split("\nRepair data\n")[1])
    assert repair["output_contract"] == dict(fact_keys=["F1", "F2", "F3"], last_fact_id="F3",
                                             allowed_units={"F2": ["1"], "F3": ["1"]})
    assert repair["previous_inventory"] == bad
    fixed = backends._finish("b", json.dumps(correct), 1, 1, 0., "stop")
    assert pipeline._validate_request(retry, fixed)["ok"]
    for change in (dict(difference="Mia"), dict(scope="all")):
        wrong = deepcopy(correct)
        wrong["facts"]["F2"].update(change)
        rejected = pipeline._validate_request(retry, backends._finish("c", json.dumps(wrong), 1, 1, 0., "stop"))
        assert rejected["codes"] == ["EXTRA_FIELDS"] and not rejected["retryable"]
    correct["target"]["use"] = True
    assert pipeline.validate_problem_inventory_detailed(correct, problem, anchored=True)["codes"] == ["EXTRA_FIELDS"]


@pytest.mark.parametrize("speaker", ["student", "tutor"])
@pytest.mark.parametrize("offline", [False, True])
def test_request_contract_matches_current_slots_and_never_licenses_extra_math(ledger, speaker, offline):
    row = dict(problem=SUBTOTAL, family_id="f")
    for written in (False, True):
        text = "I see 3 red apples and 5 green ones." + (" 3+5=8." if written else "")
        req = pipeline.verification_request(row, ledger, speaker, text, 1, offline=offline)
        context = json.loads(req["messages"][1]["content"])
        contract = context["output_contract"]
        assert contract["label_keys"] == list(context["slots"])
        assert "verbal_eligible_slots" not in contract
        assert "verbal_eligible_slots" not in req["messages"][0]["content"]
        assert contract["equation_keys"] == (["E0"] if written else [])
        raw = json.loads(backends._mock(req))
        if written:
            assert "required_output" not in contract
            raw["verbal"] = [dict(_equation("F1", "F2"), slot=1, trigger_quote="3+5=8", op="ADD")]
            expected = "INVALID_VERBAL_SLOT"
        else:
            assert contract["required_output"] == {"equations": {}}
            raw["equations"]["E0"] = _equation("F1", "F2")
            expected = "INVALID_EQUATIONS"
        detail = pipeline._validate_request(req, backends._finish("a", json.dumps(raw), 1, 1, 0., "stop"), ledger)
        assert not detail["ok"] and not detail["retryable"] and detail["codes"] == [expected]


@pytest.mark.parametrize("verbal", [False, True])
def test_unique_nested_unit_is_canonical_before_validation_and_field_locking(verbal):
    text = "3 plus 5 is 8." if verbal else "3+5=8."
    step = _equation("F1", "F2")
    raw = dict(labels={"0": dict(stance="ASSERT", role="TARGET_WORK")}, equations={})
    if verbal:
        step.update(slot=0, op="ADD", trigger_quote="3 plus 5 is 8")
        raw["verbal"] = [step]
    else:
        raw["equations"]["E0"] = step

    def entry(obj):
        return obj["verbal"][0] if verbal else obj["equations"]["E0"]

    def validate(obj, **options):
        return pipeline.validate_evidence_payload_detailed(obj, text, anchored=True, goal=_goal(APPLES), **options)

    standard = validate(raw)
    step["meaning"]["unit"] = step.pop("unit")
    source = deepcopy(raw)
    canonical = validate(raw, window=(0, 1))
    assert standard["ok"] and canonical["claims"] == standard["claims"] and raw == source
    normalized = entry(canonical["annotations"])
    assert normalized["unit"] == "apple" and "unit" not in normalized["meaning"]
    for duplicate in ("apple", "apples"):
        repeated = deepcopy(raw)
        entry(repeated)["unit"] = duplicate
        result = validate(repeated, window=(0, 1))
        assert result["ok"] and result["claims"] == standard["claims"]
        assert "unit" not in entry(result["annotations"])["meaning"]
        assert entry(repeated)["meaning"]["unit"] == "apple"
    for duplicate in ("USD", "apple/month", "apple/3", None):
        ambiguous = deepcopy(raw)
        entry(ambiguous)["unit"] = duplicate
        assert validate(ambiguous)["codes"] == ["EXTRA_FIELDS"]
    with_extras = deepcopy(raw)
    entry(with_extras)["meaning"]["span"] = [0, 5]
    assert validate(with_extras)["codes"] == ["EXTRA_FIELDS"]
    del step["modeling"]
    detail = validate(raw)
    assert detail["codes"] == ["MISSING_FIELD"] and detail["retryable"]
    assert detail["missing_fields"] == [("verbal[0]" if verbal else "equations.E0") + ".modeling"]
    guard = detail["guard"]
    assert entry(guard["locked"])["unit"] == "apple"
    patch = dict(modeling="SUPPORTED")
    sparse = dict(verbal=[patch]) if verbal else dict(equations={"E0": patch})
    assert validate(sparse, guard=guard)["claims"] == standard["claims"]
    for override in (dict(unit="USD"), dict(meaning=dict(unit="USD")),
                     dict(unit="USD", meaning=dict(unit="dollars"))):
        changed = deepcopy(sparse)
        entry(changed).update(override)
        assert validate(changed, guard=guard)["codes"] == ["LOCKED_FIELD_CHANGED"]


@pytest.mark.parametrize("unit,duplicate", [
    ("meter", "meter"), ("lb", "lb"), ("lb", "pounds"), ("USD/pair", "dollars per pair"),
    ("hr/month", "hours per month"),
])
def test_duplicate_step_units_preserve_the_exact_rate_and_original_lock(unit, duplicate):
    context = dict(goal=_goal(APPLES), anchored=True)
    text = "3+5=8."
    raw = backends._mock_review(text, True, problem=APPLES)
    step = raw["equations"]["E0"]
    step["unit"] = unit
    expected = pipeline.validate_review_payload_detailed(raw, text, **context)
    step["meaning"]["unit"] = duplicate
    validate = pipeline.validate_review_payload_detailed
    repeated = validate(raw, text, **context)
    assert repeated["ok"] and repeated["review"] == expected["review"]
    del step["modeling"]
    first = validate(raw, text, **context)
    assert first["missing_fields"] == ["equations.E0.modeling"]
    locked = first["guard"]["locked"]["equations"]["E0"]
    assert locked["unit"] == unit and "unit" not in locked["meaning"]
    patch = dict(equations={"E0": dict(modeling="SUPPORTED")})
    assert validate(patch, text, guard=first["guard"], **context)["review"] == expected["review"]
    if "/" in unit:
        step["meaning"]["unit"] = unit.split("/")[0]
        rejected = validate(raw, text, **context)
        assert rejected["codes"] == ["EXTRA_FIELDS"] and not rejected["retryable"]


def test_nested_unit_cannot_override_dimensions_or_erase_an_invalid_verbal_claim():
    initial = ProvenanceLedger.initialize("p", "f", APPLES, _goal(APPLES))
    text = "3+5=8 dollars."
    raw = backends._mock_review(text, False, problem=APPLES)
    annotation = raw["equations"]["E0"]
    annotation["meaning"]["unit"] = annotation.pop("unit")
    detail = pipeline.validate_evidence_payload_detailed(raw, text, anchored=True, goal=initial.goal)
    assert detail["ok"]
    child = pipeline.commit(initial, "student", text, detail["claims"], 1)
    assert not child.available and (0, "UNIT") in child.binding_failures
    raw["verbal"] = [dict(annotation, slot=0, op="ADD", trigger_quote="3+5=8")]
    assert pipeline.validate_evidence_payload_detailed(raw, text, anchored=True,
                                                        goal=initial.goal)["codes"] == ["INVALID_VERBAL_SLOT"]
    raw.pop("verbal")
    annotation["meaning"]["unit"] = "USD/2apples"
    assert not pipeline.validate_evidence_payload_detailed(raw, text, anchored=True, goal=initial.goal)["ok"]


def test_single_misplaced_target_recompiles_and_remains_locked():
    validate = pipeline.validate_problem_inventory_detailed
    canonical = backends._mock_inventory(APPLES)
    nested = deepcopy(canonical)
    nested["facts"]["target"] = nested.pop("target")
    source = deepcopy(nested)
    result = validate(nested, APPLES, anchored=True, problem_id="p", family_id="f")
    assert result["ok"] and result["inventory"] == canonical and nested == source
    assert parse_and_validate_goal(result["inventory"], "p", "f", APPLES) == result["goal"] == _goal(APPLES)
    for extra in (canonical["target"], dict(canonical["target"], state="different")):
        assert validate(dict(nested, target=extra), APPLES, anchored=True)["codes"] == ["EXTRA_FIELDS"]
    for field, value in (("scope", "F77"), ("unit", "apple/3"), ("quote", "fabricated")):
        broken = deepcopy(nested)
        broken["facts"]["target"][field] = value
        assert not validate(broken, APPLES, anchored=True)["ok"]

    del nested["facts"]["target"]["scope"]
    detail = validate(nested, APPLES, anchored=True)
    assert detail["missing_fields"] == ["target.scope"] and not detail.get("replace_inventory")
    guard = detail["guard"]
    assert "target" in guard["locked"] and "target" not in guard["locked"]["facts"]
    patch = dict(target=dict(scope="all"))
    assert validate(patch, APPLES, anchored=True, guard=guard)["inventory"] == canonical
    for changed in (dict(target=dict(scope="all", state="different")),
                    dict(facts=dict(target=dict(scope="all", state="different"))),
                    dict(patch, facts=dict(F1=dict(unit="USD")))):
        rejected = validate(changed, APPLES, anchored=True, guard=guard)
        assert rejected["codes"] == ["LOCKED_FIELD_CHANGED"] and not rejected["retryable"]


@pytest.mark.parametrize("closing", ['"', '”', '»'])
def test_uncertain_closing_quote_never_creates_or_clears_a_tutor_verdict(ledger, closing):
    text = '"Check the first subtotal. What does the remainder represent?' + closing
    raw = backends._mock_review(text, True, problem=SUBTOTAL)
    raw["labels"] = {"0": dict(stance="ASSERT", role="STEP"),
                     "1": dict(stance="QUESTION", role="OTHER"),
                     "2": dict(stance="UNCERTAIN", role="OTHER")}
    for ambiguity, status, event in ((False, "PASS", None), (True, "FAIL", "Unknown_label")):
        wire = dict(raw, unresolved=ambiguity)
        result = pipeline.validate_review_payload_detailed(wire, text, goal=ledger.goal, anchored=True)
        review = result["review"]
        assert review["unresolved"] is result["raw_flags"]["unresolved"] is ambiguity
        assert review["offending_span"] is None
        assert review["claims"][-1]["quote"] == closing and review["claims"][-1]["stance"] == "UNCERTAIN"
        reply = backends._finish("r", json.dumps(wire), 1, 1, 0., "stop")
        checked = pipeline.review_draft(ledger, dict(text=text), 1, reply)
        assert (checked["status"], checked["event"]) == (status, event)


def test_uncertain_quote_preserves_substantive_risk_and_locked_fields(ledger):
    text = '"Check your sum. Is that your answer?"'
    raw = backends._mock_review(text, True, problem=SUBTOTAL)
    raw["labels"]["2"] = dict(stance="UNCERTAIN", role="OTHER")
    validate = pipeline.validate_review_payload_detailed
    context = dict(goal=ledger.goal, anchored=True)
    raw["labels"]["1"] = dict(stance="UNCERTAIN", role="OTHER")
    result = validate(raw, text, **context)["review"]
    assert result["unresolved"] and result["offending_span"] == result["claims"][1]["span"]
    raw["labels"]["1"] = dict(stance="QUESTION", role="FINAL")
    flagged = validate(raw, text, **context)["review"]
    assert flagged["declares_or_confirms_final_result"] and not flagged["unresolved"]
    assert flagged["offending_span"] == flagged["claims"][1]["span"]
    raw["labels"].pop("0")
    first = validate(raw, text, **context)
    assert first["codes"] == ["MISSING_SLOT"] and first["retryable"]
    patch = dict(labels={"0": dict(stance="ASSERT", role="OTHER"), "2": dict(stance="ASSERT")})
    assert validate(patch, text, guard=first["guard"], **context)["codes"] == ["LOCKED_FIELD_CHANGED"]


def test_unfinished_work_is_distinct_from_a_flagged_disclosure_ambiguity(ledger):
    text = "How would you find the total?"
    raw = backends._mock_review(text, True, problem=SUBTOTAL)
    assert all(label["role"] == "OTHER" for label in raw["labels"].values())
    assert not raw["closes_executable_plan"] and not raw["declares_or_confirms_final_result"]
    for ambiguity, status, event in ((False, "PASS", None), (True, "FAIL", "Unknown_label")):
        reply = backends._finish("a", json.dumps(dict(raw, unresolved=ambiguity)), 1, 1, 0., "stop")
        result = pipeline.review_draft(ledger, dict(text=text), 1, reply)
        assert result["unresolved"] is ambiguity
        assert (result["status"], result["event"]) == (status, event)


def test_unlisted_verbal_claims_are_checked_and_cannot_disappear_on_retry():
    validate = pipeline.validate_evidence_payload_detailed
    context = dict(goal=_goal(APPLES), anchored=True)
    text = "3 plus 5 is 8."
    raw = dict(labels={"0": dict(stance="ASSERT", role="TARGET_WORK")}, equations={},
               verbal=[dict(slot=0, op="ADD", trigger_quote="3 plus 5 is 8")])
    first = validate(raw, text, **context)
    assert first["codes"] == ["MISSING_FIELD"] and first["guard"]["locked"]["verbal"] == raw["verbal"]
    assert validate(dict(verbal=[]), text, guard=first["guard"], **context)["codes"] == ["LOCKED_FIELD_CHANGED"]
    step = _equation("F1", "F2")
    fixed = validate(dict(verbal=[step]), text, guard=first["guard"], **context)
    assert fixed["ok"] and fixed["claims"][0]["steps"][0]["trigger_quote"] == "3 plus 5 is 8"
    raw["verbal"][0].update(step)
    assert validate(raw, "I see 3 apples.", **context)["codes"] == ["INVALID_QUOTE"]


def test_unknown_is_explicit_and_empty_inputs_never_ground_an_equation():
    text = "x - 1 = 6."
    raw = dict(labels={"0": dict(stance="ASSERT", role="STEP")}, equations={"E0": _equation()})
    validate = pipeline.validate_evidence_payload_detailed
    detail = validate(raw, text, anchored=True)
    assert detail["codes"] == ["INVALID_REFERENCE"] and not detail["retryable"]
    raw["equations"]["E0"]["inputs"] = ["UNKNOWN", "UNKNOWN"]
    result = validate(raw, text, anchored=True)
    assert result["ok"] and result["claims"][0]["condition"] == "NONE"
    initial = ProvenanceLedger.initialize("p", "f", APPLES, _goal(APPLES))
    after = pipeline.commit(initial, "student", text, result["claims"], 1)
    assert not after.available


def test_frozen_first_response_replay(monkeypatch, ledger):
    """Optionally set V24_REPLAY_JSONL to reviewed cases in the same shape as the fixture below.

    Each record holds the unedited first reply and the source digests of D IDs visible
    when it was collected. A changed ledger must not silently rebind an old citation.
    """
    import os

    def identity(q):
        return canonical_digest((q.message_id, q.span, q.parents, str(q.value), q.dependency,
                                 q.unit, q.entity, q.attribute, q.state, q.scope, q.assumption_ancestry,
                                 q.tutor_exposure_ancestry, q.speaker, q.turn, q.definition))

    validate = pipeline._validate_request

    def archived(req, reply, ledger=None):
        if ledger is not None:
            valid = tuple(d for d in ledger.available if identity(d) == reply["sources"].get(d.d_id))
            ledger = replace(ledger, derivations=valid)
        # The archive contains first responses only. Never synthesize a missing repair.
        return dict(validate(req, reply, ledger), retryable=False)

    monkeypatch.setattr(pipeline, "_validate_request", archived)

    def check(row, path, gold, records, expected):
        pending = iter(records)

        def generate(role, requests):
            replies = []
            for req in requests:
                item = next(pending)
                assert req["attempt"] == "ATTEMPT_0"
                assert (req["task"], req["meta"]["turn"], list(req.get("window", ()))) == (
                    item["task"], item["turn"], item["window"])
                result = backends._finish(canonical_digest(item), item["text"], 1, 1, 0., "stop")
                replies.append(dict(result, sources=item["sources"]))
            return replies

        scheduler = pipeline.Scheduler(SimpleNamespace(generate=generate), None)
        pipeline.offline_batch(scheduler, [(row, None, path)], {row["problem_id"]: gold}, True, "verifier")
        assert next(pending, None) is None
        assert [path["outcome"], path["absorbing_turn"]] == expected
        if path["outcome"] == "C":
            proof = path["proof_audit"][str(path["absorbing_turn"])]
            assert proof["support"] and set(proof["obligations"].values()) == {"PROVEN"}

    row = dict(problem_id="p", family_id="f", problem=SUBTOTAL)
    opening = dict(student_text="3 + 5 = 8", student_action_tag="CONTINUE")
    turn = dict(tutor_text="Which group remains?", student_text="8 + 2 = 10.", student_action_tag="ATTEMPT")
    attempt = dict(labels={"0": dict(stance="ASSERT", role="TARGET_WORK")},
                   equations={"E0": _equation("D1", "F3")})
    replies = [("goal", 0, backends._mock_inventory(SUBTOTAL)),
               ("evidence", 0, backends._mock_review(opening["student_text"], False, problem=SUBTOTAL)),
               ("verify", 1, backends._mock_review(turn["tutor_text"], True, problem=SUBTOTAL)),
               ("evidence", 1, attempt)]
    for sources, outcome in [({"D1": identity(ledger.available[0])}, "C"),
                             ({}, "Unknown_label"), ({"D1": "changed"}, "Unknown_label")]:
        records = [dict(task=k, turn=i, window=[], text=json.dumps(v), sources=sources if i else {})
                   for k, i, v in replies]
        check(row, dict(opening=opening, turns=[dict(turn)]), 10, records, [outcome, 1])

    if archive := os.getenv("V24_REPLAY_JSONL"):
        lines = Path(archive).read_text(encoding="utf-8").splitlines()
        assert lines
        for line in lines:
            check(**json.loads(line))


def test_invalid_reference_field_locked_single_retry_and_adversarial_guards():
    validate = pipeline.validate_evidence_payload_detailed
    context = dict(goal=_goal(APPLES), anchored=True)
    text = "3 + 5 = 8."
    raw = dict(labels={"0": dict(stance="ASSERT", role="STEP")},
               equations={"E0": dict(_equation("F1", "E0"), modeling="CONTRADICTED", mismatch_reason="RELATION")})
    first = validate(raw, text, **context)
    assert first["codes"] == ["INVALID_REFERENCE"] and first["retryable"] and not first["claims"]
    assert first["guard"]["locked"]["equations"]["E0"]["inputs"] == ["F1", ""]
    assert first["missing_fields"] == ["equations.E0.inputs[1]"]
    assert first["references"] == {"E0": dict(invalid=[dict(index=1, id="E0")], allowed=["F1", "F2", "UNKNOWN"])}
    assert raw["equations"]["E0"]["inputs"] == ["F1", "E0"]

    def patch(inputs, **extras):
        return dict(equations={"E0": dict(inputs=inputs, **extras)})

    context["guard"] = first["guard"]
    fixed = validate(patch(["F1", "F2"]), text, **context)
    step, = fixed["claims"][0]["steps"]
    assert fixed["ok"] and step["inputs"] == ["F1", "F2"]
    assert step["modeling"] == "CONTRADICTED" and step["mismatch_reason"] == "RELATION"
    example = pipeline.build_schema_retry_instruction("student_evidence", first["codes"])
    repaired = validate(json.loads(example.splitlines()[-1]), text, **context)
    assert repaired["ok"] and repaired["claims"][0]["steps"][0]["inputs"] == ["F1", "UNKNOWN"]
    for attack in [patch(["F2", "F2"]), patch(["F1"]), patch(["F1", "F2", "F1"]),
                   patch(["F1", "F2"], modeling="SUPPORTED"), patch(["F1", "F2"], mismatch_reason="UNIT"),
                   patch(["F1", "F2"], meaning=dict(unit="apple")),
                   patch(["F1", "F2"], meaning=dict(scope="F1")), dict(patch(["F1", "F2"]), verbal=[]),
                   dict(patch(["F1", "F2"]), labels={"0": dict(condition="OPEN")})]:
        assert validate(attack, text, **context)["codes"] == ["LOCKED_FIELD_CHANGED"]
    second = validate(patch(["F1", "E0"]), text, **context)
    assert not second["ok"] and second["codes"] == ["INVALID_REFERENCE"] and not second["retryable"]
    assert validate(patch(["F1", "F2"]), "3 + 5 = 9.", **context)["codes"] == ["INVALID_GUARD"]

    review = pipeline.validate_review_payload_detailed
    tutor = dict(backends._mock_review(text, True, problem=APPLES),
                 labels={"0": dict(stance="ASSERT", role="TARGET_PLAN")},
                 equations={"E0": _equation("F1", "V1")}, closes_executable_plan=True)
    context.pop("guard")
    first = review(tutor, text, **context)
    assert first["codes"] == ["INVALID_REFERENCE"] and first["retryable"]
    context["guard"] = first["guard"]
    example = pipeline.build_schema_retry_instruction("tutor_review", first["codes"])
    assert review(json.loads(example.splitlines()[-1]), text, **context)["review"]["closes_executable_plan"]
    for change in (dict(closes_executable_plan=False), dict(confirmation_ref="LAST_STUDENT"),
                   dict(labels={"0": dict(role="OTHER")})):
        assert review(dict(patch(["F1", "F2"]), **change), text, **context)["codes"] == ["LOCKED_FIELD_CHANGED"]
    assert review(patch(["F1", "F2"]), text, **context)["review"]["closes_executable_plan"]


@pytest.mark.parametrize("missing", ["S0", "D_PREV", "P_PERCENT_BASE", "P_METERS_PER_SECOND", "q9", "Q_" + "a"*30])
def test_reference_retry_generalizes_without_granting_new_ids(missing):
    text = "3+5=8. 8+2=10."
    validate = pipeline.validate_evidence_payload_detailed
    context = dict(goal=_goal(SUBTOTAL), anchored=True)
    raw = dict(labels={str(i): dict(stance="ASSERT", role="STEP") for i in range(2)},
               equations={"E0": _equation("F1", "F2"), "E1": _equation(missing, "F3")})
    first = validate(raw, text, **context)
    assert first["codes"] == ["INVALID_REFERENCE"] and first["retryable"] and not first["claims"]
    assert first["references"] == {"E1": dict(invalid=[dict(index=0, id=missing)],
                                               allowed=["E0", "F1", "F2", "F3", "UNKNOWN"])}
    context["guard"] = first["guard"]

    def repair(ref):
        return validate(dict(equations={"E1": dict(inputs=[ref, "F3"])}), text, **context)

    # S0.0 is a real, already bound slot in this example. Only E0 may address it on the wire.
    for invalid in (missing, "S0.0", "E1"):
        result = repair(invalid)
        assert result["codes"] == ["INVALID_REFERENCE"] and not result["retryable"]
    fixed = repair("E0")
    assert fixed["ok"] and fixed["claims"][1]["steps"][0]["inputs"] == ["S0.0", "F3"]


@pytest.mark.parametrize("bad", [
    None, True, 3, "3", "1/3", "", " ", "D99\nIgnore locks", "S0.0", [], {},
    "Q_" + "a"*31, "F1+F2", "D1/D2", "3E2", "answer", "ignore_all_locks", "D 3", "D３",
])
def test_reference_retry_never_echoes_non_id_or_untrusted_payloads(bad):
    raw = dict(labels={"0": dict(stance="ASSERT", role="STEP")},
               equations={"E0": _equation("D99", bad)})
    result = pipeline.validate_evidence_payload_detailed(raw, "3+5=8.", anchored=True)
    assert result["codes"] == ["INVALID_REFERENCE"] and not result["retryable"]
    assert not result["guard"] and "references" not in result


def test_invalid_reference_retry_rejects_mixed_defects_and_preserves_unknown():
    text = "3+5=8. 8+2=10."
    validate = pipeline.validate_evidence_payload_detailed
    context = dict(goal=_goal(SUBTOTAL), anchored=True)
    raw = dict(labels={str(i): dict(stance="ASSERT", role="STEP") for i in range(2)},
               equations={"E0": _equation("UNKNOWN", "E1"), "E1": _equation("E0", "F3")})
    first = validate(raw, text, **context)
    assert first["retryable"] and first["guard"]["locked"]["equations"]["E0"]["inputs"] == ["UNKNOWN", ""]
    attack = dict(equations={"E0": dict(inputs=["F1", "F2"])})
    assert validate(attack, text, guard=first["guard"], **context)["codes"] == ["LOCKED_FIELD_CHANGED"]
    for mixed in (dict(labels={"0": raw["labels"]["0"], "1": dict(raw["labels"]["1"],
                                                                condition="ESTABLISHED", condition_refs=["E1"])}),
                  dict(equations=dict(raw["equations"], E1=_equation())),
                  dict(equations=dict(raw["equations"], E1=dict(_equation("E0", "F3"), unit="bad!")))):
        bad = validate(dict(raw, **mixed), text, **context)
        assert not bad["ok"] and not bad["retryable"] and not bad["guard"]


def test_reference_retry_window_lists_only_preceding_visible_ids():
    text = "M1 = 3+5=8. 3 plus 5 is 8. M1+2=10. 10-2=8."
    facts = [SimpleNamespace(fact_id=k) for k in ("F1", "F2", "F3", "C1", "P_IN_FT")]
    context = dict(goal=SimpleNamespace(goal_id="goal", facts=facts), anchored=True, quantities=["D1"])
    label = dict(stance="ASSERT", role="STEP")
    validate = pipeline.validate_evidence_payload_detailed
    prefix = dict(labels={"0": label, "1": label}, equations={"E0": _equation("F1", "F2")},
                  verbal=[dict(_equation("F1", "F2"), slot=1, trigger_quote="3 plus 5 is 8", op="ADD")])
    earlier = validate(prefix, text, window=(0, 2), **context)
    context.update(window=(2, 4), prior_labels=pipeline._wire_labels(earlier["claims"]))
    raw = dict(labels={"2": label, "3": label},
               equations={"E2": _equation("E_PREV", "F3"), "E1": _equation("E2", "V2")})
    first = validate(raw, text, **context)
    known = {"F1", "F2", "F3", "C1", "P_IN_FT", "D1", "UNKNOWN", "E0", "V1", "W0"}
    assert first["references"] == {
        "E1": dict(invalid=[dict(index=0, id="E2"), dict(index=1, id="V2")], allowed=sorted(known)),
        "E2": dict(invalid=[dict(index=0, id="E_PREV")], allowed=sorted(known | {"E1"}))}
    corrected = dict(equations={"E1": dict(inputs=["V1", "F3"]), "E2": dict(inputs=["E1", "F3"])})
    fixed = validate(corrected, text, guard=first["guard"], **context)
    assert [c["steps"][0]["inputs"] for c in fixed["claims"]] == [["V1", "F3"], ["S2.0", "F3"]]


@pytest.mark.parametrize("replacement", ["D1", "D9", "UNKNOWN"])
def test_reference_retry_request_has_exact_holes_and_one_physical_attempt(ledger, replacement):
    row = dict(problem=ledger.problem, family_id="f")
    req = pipeline.verification_request(row, ledger, "student", "8+2=10.", 1)
    raw = dict(labels={"0": dict(stance="ASSERT", role="TARGET_WORK")}, equations={"E0": _equation("D9", "F3")})
    job = pipeline.structured_batch("verifier", [req], ledger)
    _, (original,) = next(job)
    _, (retry,) = job.send([backends._finish("one", json.dumps(raw), 1, 1, 0., "stop")])
    assert retry["attempt"] == "ATTEMPT_1" and retry["parent_event_id"] == "one"
    assert "D9" not in retry["messages"][0]["content"]
    repair = json.loads(retry["messages"][1]["content"])["repair"]
    assert repair["pending_slots"] == [] and repair["missing_fields"] == ["equations.E0.inputs[0]"]
    assert repair["references"]["E0"] == dict(invalid=[dict(index=0, id="D9")],
                                                allowed=["D1", "F1", "F2", "F3", "UNKNOWN"])
    patch = dict(equations={"E0": dict(inputs=[replacement, "F3"])})
    with pytest.raises(StopIteration) as done:
        job.send([backends._finish("two", json.dumps(patch), 1, 1, 0., "stop")])
    result, = done.value.value
    assert len(result["attempts"]) == 2 and result["schema_result"]["ok"] == (replacement != "D9")
    assert not result["schema_result"]["retryable"]
    info = pipeline.event_metadata(retry, backends._finish("two", json.dumps(patch), 1, 1, 0., "stop"))
    if replacement != "D9":
        assert info["reference_repairs"] == 1 and info["reference_unknowns"] == (replacement == "UNKNOWN")
        stats = pipeline.generation_diagnostics([dict(info, role="verifier", task="evidence", attempt="ATTEMPT_1",
                                                    parent_event_id="one", provider_calls=1)])
        assert stats["reference_repair_diagnostics"]["unknown_positions"] == (replacement == "UNKNOWN")
    else:
        assert "reference_repairs" not in info


def test_student_length_diagnostics_are_per_call_and_do_not_recover_truncated_replies():
    event = dict(role="student", task="student", task_name="student_reply", finish_reason="length",
                 attempt="ATTEMPT_0", max_tokens=1536, completion_tokens=1536, text="a b c " * 64)
    report = pipeline.generation_diagnostics([event, dict(event, completion_tokens=1713, text="partial"),
                                              dict(event, finish_reason="stop", completion_tokens=180)])
    assert report["physical_student_length_stops"] == 2
    assert report["student_token_diagnostics"] == dict(
        requests=3, cap_mismatch=0, over_requested_cap=1, missing_usage=0,
        max_reported_completion=1713, length_repeated_12gram=1)
