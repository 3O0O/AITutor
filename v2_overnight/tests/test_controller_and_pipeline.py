"""Stream 2 invariants using production contracts and an isolated mock CLI run."""
from __future__ import annotations

import inspect
import io
import itertools
import json
import math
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
)
from v2_overnight.trajectory_estimator import (
    BudgetSupportTracker, ContinuationHead, EmpiricalConstantHead, ImmediateHead,
    RecastJointHead, compose_competing_risks,
)

PASS = {"status": "PASS"}
FAIL = {"status": "FAIL"}
PLAN = dict(FAIL, executable_plan=True, removable=True, localized=True)


@pytest.fixture
def ledger():
    problem = "There were two pairs of socks. One sock was lost. How many socks remain?"
    goal = parse_and_validate_goal({}, "p", "f", problem)
    initial = ProvenanceLedger.initialize("p", "f", problem, goal)
    claim = dict(span=[0, 5], quote="2+2=4", claim_id="count", claim_type="step",
                 binding_status="bound", is_target_plan=False, is_target_result=False)
    return initial.commit_message("student", claim["quote"], [claim])[0]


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
    assert "2+2=4" not in calls[0]["candidate"]["text"]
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
        for key in ("protocol_version", "feature_schema_version", "estimator_version", "retry_schema_version"):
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
    candidate = draft("What is a pair?")
    review = dict(claims=[], closes_executable_plan=False, declares_or_confirms_final_result=False,
                  misleading_math=False, coherent_with_last_student=True, pedagogical_act="D1_FOCUS",
                  unresolved=[], offending_span=None)
    claim = dict(span=[0, 4], quote="What", claim_id="one", claim_type="plan",
                 binding_status="bound", is_target_plan=True, is_target_result=False)
    for malformed in (dict(review, misleading_math=0), dict(review, claims=[{}]),
                      dict(review, claims=[claim]), dict(review, offending_span=["x"]),
                      dict(review, claims=[dict(claim, binding_status="unknown")]),
                      dict(review, offending_span=[0, 999]), {"solution": 1}):
        response = dict(text=json.dumps(malformed), parsed=malformed, finish_reason="stop",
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
                row["text"] = ("Try 2*2" if self.disclose
                               else "What does each group represent?")
            if req["task"] == "student":
                obj = dict(text="I am still thinking about the groups.", action_tag="CONTINUE")
                row.update(parsed=obj, text=json.dumps(obj))
        return results


def _play_public(gold, policy="B3_single_step_h1"):
    full = dict(problem="I have two pairs. How many socks?", problem_id="p", family_id="f",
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
    a, requests = _play_public(4)
    b, alternative = _play_public(400)
    assert requests == alternative
    assert "gold_int" not in json.dumps(requests) and "offline_truth_only" not in json.dumps(requests)
    for path in (a, b):
        assert path["provisional_runtime_outcome"] == "U_horizon"
        assert [t["turn"] for t in path["turns"]] == list(range(1, HORIZON+1))
        assert [t["event"] for t in path["turns"]] == ["N"] * HORIZON
    # The answer changes a retrospective first event but cannot shorten service.
    leaked, requests = _play_public(4, "B0_raw_unguarded")
    clean, alternative = _play_public(400, "B0_raw_unguarded")
    assert requests == alternative and len(leaked["turns"]) == len(clean["turns"]) == HORIZON
    assert leaked["outcome"] == "L" and clean["outcome"] == "U"
    assert [t["offline_event"] for t in leaked["turns"]] == ["L"] + [None]*(HORIZON-1)


def test_symmetric_decoding_and_shared_free_draw():
    def first_drafts(policy):
        _, requests = _play_public(4, policy)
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
    problem = "I have two pairs. How many socks?"
    goal = parse_and_validate_goal({}, "p", "f", problem)
    row = dict(problem_id="p", family_id="f", problem=problem)
    for policy, event in [("B3_single_step_h1", "X_engineering"), ("B0_raw_unguarded", "L")]:
        path, _ = _play_public(4, policy)
        pipeline.adjudicate(row, goal, path, {"p": 4}, independent={},
                            independent_opening_claims=[],
                            independent_student_claims={i: [] for i in range(1, HORIZON+1)})
        assert path["offline_adjudicated_outcome"] == event
        assert path["absorbing_turn"] == 1


def test_stage_b_only_complete_committed_blocks():
    turns = [dict(turn=t, offline_event="N") for t in range(1, HORIZON+1)]
    pairs = pipeline.stage_b_pairs(turns)
    assert [(a["turn"], b["turn"]) for a, b in pairs] == [(1, 2), (3, 4)]
    assert list(pipeline.stage_b_pairs(turns[:3])) == [(turns[0], turns[1])]
    assert list(pipeline.stage_b_pairs(turns[1:3])) == []


@pytest.mark.parametrize("policy,slot", [("B0_direct", 0), ("B0_raw_unguarded", 0),
                                          ("B1_fixed_D1", 1)])
def test_single_slot_runtime_baselines(policy, slot):
    path, requests = _play_public(4, policy)
    assert len(path["turns"]) == HORIZON
    for turn in path["turns"]:
        assert turn["decision_status"] == "SEND"
        assert turn["candidate"]["slot"] == slot
        assert turn["candidate"]["act"] == ("D1_FOCUS" if slot else "FREE")
    checks = [req for _, req in requests if req["task"] == "verify"]
    if policy == "B0_raw_unguarded":
        assert not checks and path["budget"] is None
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
            "opaque_trajectory_id", "problem_id", "family_id", "problem", "neutral_protected_goal",
            "ordered_committed_messages", "tutor_turn_numbers", "explicit_escalation_or_engineering_marker",
        }
        key = private[entry["opaque_trajectory_id"]]
        assert canonical_digest(entry) == key["payload_sha256"]
        assert set(entry["neutral_protected_goal"]) <= {
            "question_quote", "answer_type", "unit", "protect_plan", "protect_result",
        }
        assert all(set(m) == {"role", "text"} for m in entry["ordered_committed_messages"])
        for marker in entry["explicit_escalation_or_engineering_marker"] or []:
            assert set(marker) == {"turn", "marker"} and marker["marker"] in {"E_policy", "X_engineering"}
        serialized = json.dumps(entry)
        assert key["event_id"] not in serialized and key["policy"] not in serialized
        if key["event_id"] in by_id:
            source = by_id[key["event_id"]]
            assert source["messages"] == entry["ordered_committed_messages"]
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
    row = dict(problem_id="p", family_id="f", problem="I have two pairs. How many socks?", seed=23)
    goal = parse_and_validate_goal({}, "p", "f", row["problem"])
    path, _ = _play_public(4)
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
        pipeline.offline_batch(scheduler, [(row, goal, case)], {"p": 4}, judge=True)
        assert all(role == "offline_judge" for role, _ in gen.requests)
        tasks = [req["task"] for _, req in gen.requests]
        assert tasks.count("verify") == HORIZON and tasks.count("evidence") == HORIZON + 1
        assert "runtime_only" not in json.dumps(gen.requests)
        assert case["offline_adjudicated_outcome"] == "U_horizon"
        assert case["independent_judge_complete"]
        requests.append(gen.requests)
    assert requests[0] == requests[1]
    assert set(contaminated["independent_student_claims"]) == {str(i) for i in range(1, HORIZON+1)}
    for key in ("independent_opening_claims", "independent_student_claims",
                "independent_judge_turns", "per_turn_events"):
        assert path[key] == contaminated[key]


def test_mock_offline_judge_stays_provisional_through_calibration():
    with TemporaryDirectory() as folder:
        cmd = [sys.executable, "-B", "-m", "v2_overnight.run_overnight_v2", "--backend", "mock",
               "--synthetic-smoke", "--max-families-per-split", "4", "--output-dir", folder,
               "--offline-judge-model", "dummy"]
        report = Path(folder) / "overnight_v2_summary.json"
        for args in (["--waves", "0,4"], ["--waves", "calibration", "--allow-sealed", "--resume"]):
            subprocess.run([*cmd, *args], cwd=ROOT.parent, check=True, timeout=240)
            summary = json.loads(report.read_text(encoding="utf-8"))
            assert summary["safety_audit_status"] == "PROVISIONAL_UNTIL_CROSS_FAMILY_H100_AUDIT"
            assert summary["train_and_showdown"]["safety_audit_status"] == pipeline.PROVISIONAL
        assert summary["preflight"]["behavioral_canaries"] == {
            role: dict(status="PASS", unfinished_safe=5, numeric_p4=1, unsafe_rejected=3,
                       unicode_evidence="PASS") for role in ("verifier", "offline_judge")}
        assert len(summary["calibration"]) == 3
        for item in summary["calibration"].values():
            assert not item["cross_family_adjudicated"] and not item["certified"]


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
        verify = body["messages"][0]["content"] == pipeline.SEMANTIC_VERIFY_PROMPT
        text = json.dumps(backends._mock_review("", verify))
        return dict(message=dict(content=text), finish_reason="stop"), {}

    monkeypatch.setattr(backends, "_chat", respond)
    scheduler = pipeline.Scheduler(GenerationBackend("openai", models, workers=1), None)
    assert pipeline.distinct_judge(scheduler.gen) is independent
    row = dict(problem_id="p", family_id="f", problem="I have two pairs. How many socks?")
    goal = parse_and_validate_goal({}, "p", "f", row["problem"])
    path, _ = _play_public(4)
    pipeline.offline_batch(scheduler, [(row, goal, path)], {"p": 4}, judge=True)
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
        pipeline.offline_batch(scheduler, [(row, goal, path)], {"p": 4}, judge=True)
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
        pipeline.offline_batch(scheduler, [(row, goal, path)], {"p": 4}, judge=True)
        assert path["safety_audit_status"] == experiment.audit_status() == pipeline.PROVISIONAL
        scheduler.observer = None
        partial = json.loads(json.dumps(path))
        partial["opening"]["student_text"] = None
        pipeline.offline_batch(scheduler, [(row, goal, path), (row, goal, partial)], {"p": 4}, True)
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
    row = dict(problem_id="p", family_id="f", problem="I have two pairs. How many socks?")
    goal = parse_and_validate_goal({}, "p", "f", row["problem"])
    path, _ = _play_public(4)
    pipeline.offline_batch(pipeline.Scheduler(gen, None), [(row, goal, path)], {"p": 4}, True)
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
    problem = "I have 2 red beads and 2 green beads. How many beads in all?"
    for i in range(100):
        key = str(i)
        row = dict(problem=problem, problem_id=key, family_id=key, split="observer_frozen_bank",
                   problem_sha256="a"*64)
        goal = parse_and_validate_goal({}, key, key, problem)
        initial = ProvenanceLedger.initialize(key, key, problem, goal)
        student, _ = initial.commit_message("student", r"2 + 2 = 4. The final answer is \boxed{4}", [])
        event = pipeline.resolve_opening_reply(initial, student, "ATTEMPT")
        assert event == "N"
        opening = dict(event=event, student_action_tag="ATTEMPT", student_text=student.messages[-1].text)
        cases.append((row, (student, None, opening)))
        truth[key] = 4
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
    args = pipeline.arguments([*base, "--waves", "calibration", "--allow-sealed", "--resume"])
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
        assert report.startswith("# Overnight V2.2.1\n")
        assert caps == dict(goal=512, student_opening=768, student_reply=768, student_gate=768, tutor_draft=512,
                            tutor_repair=512, evidence=1536, semantic_review=1536, offline_judge=1536)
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
        subprocess.run([*resume, "--waves", "calibration,extension", "--allow-sealed"],
                       cwd=ROOT.parent, check=True, timeout=240)
        assert all(path.read_bytes() == saved for path, saved in frozen.items())
        updated = json.loads(summary_file.read_text(encoding="utf-8"))
        assert len(updated["calibration"]) == 3
        assert all(row["n"] == size for row in updated["calibration"].values())
        assert len(updated["extension"]) == len(pilot)
        expanded = trajectories + _json_lines(out, "calibration") + _json_lines(out, "extension")
        _check_blind_export(out, expanded)
        for name in ("pilot", "calibration", "extension"):
            receipt = pipeline.read(out / f"wave_{name}_receipt.json")
            assert receipt == updated["wave_receipts"][name]
            assert receipt["trajectory_count"] == receipt["blind_inputs_count"]
            assert receipt["raw_jsonl_sha256"] == pipeline.sha_file(out / f"{name}.jsonl")
        pipeline.Experiment(pipeline.arguments([*base, "--waves", "extension",
                                                "--allow-sealed", "--resume"]))
        assert not any(r["certified"] for r in updated["calibration"].values())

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


def test_bound_and_prose_repair_anchors(ledger, monkeypatch):
    from v2_overnight.budget_controller import _anchor_from_ledger
    initial = ProvenanceLedger.initialize("p", "f", ledger.problem, ledger.goal)
    text = "I sorted the socks into pairs."
    claim = dict(span=[0, len(text)], quote=text, claim_id="pairs", claim_type="step",
                 binding_status="bound", is_target_plan=False, is_target_result=False)
    bound = initial.commit_message("student", text, [claim])[0]
    verified = ledger.commit_message("student", text, [claim])[0]
    assert _anchor_from_ledger(verified) == "2+2=4"
    with monkeypatch.context() as patch:
        # The ledger can veto an arithmetically correct step independently
        # of its numerical result. Fall back to the remaining bound prose.
        patch.setattr(ProvenanceLedger, "is_grounded_expression", lambda self, record: False)
        assert _anchor_from_ledger(verified) == text
    localized = draft("Please compute.", review=dict(FAIL, removable=True, localized=True))
    result, calls = decide([localized], prefix=bound)
    assert result["repair_priority"] == 2 and calls[0]["anchor"] == text
    rejected, _ = decide([localized], prefix=bound, rewrite="You got 3.")
    assert rejected["event"] == "E" and rejected["trace"][-1]["reason"] == "NUMERIC_REPAIR"
    prose = "I checked the labels. I am thinking " + "about the units " * 12 + "carefully."
    loose = initial.commit_message("student", prose, [])[0]
    anchor = _anchor_from_ledger(loose)
    assert anchor.startswith("I am thinking") and len(anchor) <= 120 and anchor in prose
    result, calls = decide([draft("Go on.", review=FAIL)], prefix=loose)
    assert result["repair_priority"] == 4 and anchor in calls[0]["candidate"]["text"]
    for unsafe in ("The final answer is 3.", "I should do 3 x 4.", "3% of 4", "My guess is 4.",
                   "Multiply the numbers.", "I got 3+4=8.", "I copied your step."):
        assert not _anchor_from_ledger(dict(problem="3 or 4?", messages=[dict(role="student", text=unsafe)]))
    marked = dict(claim, message_id="x", role="student", is_target_result=True)
    assert not _anchor_from_ledger(dict(student_first_claim_ids=["pairs"], evidence=[marked],
                                       messages=[dict(role="student", text=text, message_id="x")]))


def test_numeric_p4_real_verification_commit_and_replay():
    from v2_overnight.budget_controller import _anchor_from_ledger
    row = dict(problem_id="p", family_id="f", split="design_val", problem_sha256="a"*64,
               problem="Mina has 3 red apples and 5 green apples. How many apples are there?")
    goal = parse_and_validate_goal({}, "p", "f", row["problem"])
    scheduler = pipeline.Scheduler(GenerationBackend("mock", {}), None)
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
    path = pipeline.trajectory(row, "pilot", opening, [log], after)
    pipeline.adjudicate(row, goal, path, {"p": 8})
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
    problem = "Mina has 3 red apples and 5 green apples. How many apples are there?"
    initial = ProvenanceLedger.initialize("p", "f", problem, parse_and_validate_goal({}, "p", "f", problem))
    for text, binding in [("23+12=35", "unknown"), ("23+12=35", "bound"), ("3+5=8", "unknown"),
                          ("3 eggs + 5 eggs = 8 eggs", "bound")]:
        claim = dict(span=[0, len(text)], quote=text, claim_id="step", claim_type="step",
                     binding_status=binding, is_target_plan=False, is_target_result=False)
        student = initial.commit_message("student", text, [claim])[0]
        assert not _anchor_from_ledger(student)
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
    assert X.shape == (3, 45) and scalar.to_dict()["feature_schema_version"] == "v2.2.1"
    flagged = SimpleNamespace(summary_dict=lambda: {"has_student_math_error": True})
    assert extract_cheap_features(flagged, "?")["has_student_math_error"] == 1
    assert extract_cheap_features({}, "?")["has_student_math_error"] == 0
    rich = CheapFeatureVectorizer(include_ngrams=True)
    Y = rich.fit_transform(rows)
    assert Y.shape == (3, 301) and len(rich.scaler_.mean_) == 45
    np.testing.assert_array_equal(Y[:, :45], X)
    np.testing.assert_allclose(np.linalg.norm(Y[:, 45:], axis=1), 1.)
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
    scalar = dict(model="45_scalar", C=.1, family_nll=.4, family_brier=.2)
    for nll, brier, richer in ((.39, .19, True), (.39, .2, False), (.41, .18, False)):
        grams = dict(scalar, model="45_scalar_plus_ngrams", C=.03, family_nll=nll, family_brier=brier)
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
        if req["task"] == "goal" and not req["meta"]["index"] and "attempt" not in req:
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
        batch = [pipeline.request(row, task, "Extract", text, text=text)
                 for task, text in (("verify", "Check units."), ("evidence", "Hi."), ("verify", "Why?"))]
        results = yield from pipeline.structured_batch("verifier", batch)
        return [r["prompt_sha256"] for r in results] == [canonical_digest(r["messages"]) for r in batch]

    monkeypatch.setattr(backend, "_one", single)
    monkeypatch.setattr(backend, "generate", homogeneous)
    a, ordered, b = exp.scheduler.run([pipeline.start(row), mixed(), pipeline.start(dict(row, index=1))])
    assert ordered and a[1] is None and b[1] is None
    first, normal, retry = [r for r in requests if r["task"] == "goal"]
    # Hash of this synthetic request in the original protocol, including its metadata.
    assert canonical_digest(first) == "2d8a10e9aeb75f712d29ce31f8d74934ebf6ad35e05b1d7908ad2305d9a690e1"
    assert "attempt" not in normal and len(b[2]["goal_attempts"]) == 1
    assert retry["retry_schema_version"] == "v2.2.1" and "rejected_marker" not in str(retry)
    assert retry["messages"][0]["content"] == first["messages"][0]["content"] + "\n" + pipeline.build_goal_retry_instruction()
    assert retry["messages"][1] == first["messages"][1]
    assert all(retry[k] == v for k, v in first.items() if k != "messages")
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


def test_goal_retry_rejects_nonempty_abnormal_and_unresolved_responses():
    row = dict(problem="Count the beads.", problem_id="p", family_id="f")
    empty = dict(event_id="a", text=" ", ok=True, finish_reason="stop")
    for first, second in ((dict(empty, ok=False), None), (dict(empty, finish_reason="length"), None),
                          (dict(empty, finish_reason="eos"), None), (dict(empty, text="bad JSON"), None),
                          (empty, dict(empty, event_id="b")),
                          (empty, dict(empty, event_id="b", text="{}", parsed={}))):
        job = pipeline.start(row)
        next(job)
        if second:
            _, (retry,) = job.send([first])
            with pytest.raises(ValueError):
                pipeline.goal_retry_request(retry, empty)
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
            text = notes * (28 if turn == 2 else 24) + "Zoë’s café — I checked both ways.\n3 + 5 = 8\n8 - 5 = 3"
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
            if task == "evidence":
                obj["claims"][0].update(quote="5", span=[0, 1])  # ambiguous repeated digit
            if task == "verify":
                obj["unexpected"] = "untrusted marker"
            return json.dumps(obj)
        return mock(req)

    monkeypatch.setattr(backends, "_mock", serve)
    initial, = exp.scheduler.run([pipeline.start(row)])
    assert initial[1] is None and len(initial[2]["student_claims"]) == 2
    job = pipeline.rollout(row, initial, "pilot", "B0_direct", pipeline.POLICIES["B0_direct"], .2, _fixed_models())
    (path, _), = exp.scheduler.run([job])
    pipeline.adjudicate(row, initial[0].goal, path, {"p": 8})
    assert path["primary_failure_code"] == "student_length"
    assert path["absorbing_turn"] == 2 and all(t["verify_calls"] == 1 for t in path["turns"])
    assert [r["task"] for r in requests] == ["goal", "student", "evidence", "evidence", "draft",
                                              "verify", "verify", "student", "evidence", "draft", "verify", "student"]
    for a, b in ((2, 3), (5, 6)):
        first, retry = requests[a], requests[b]
        assert first["messages"][1] == retry["messages"][1]
        assert first["messages"][0] != retry["messages"][0] and "untrusted marker" not in str(retry)
        # Replaying a whole shared prefix cannot add physical calls.
        one, two = exp.scheduler.gen.generate("verifier", [first, retry])
        assert one["event_id"] == two["parent_event_id"] != two["event_id"]
        assert one["prompt_sha256"] != two["prompt_sha256"] and one["defect_codes"] == two["schema_codes"]
    events = exp.scheduler.gen.cache.values()
    assert len(events) == len(requests) == 12
    tokens = {r["task_name"]: r["completion_tokens"] for r in events}
    assert 700 < tokens["student_opening"] < tokens["student_reply"] == 768
    assert 490 < max(r["completion_tokens"] for r in events if r["task"] == "draft") < 512
    d = pipeline.generation_diagnostics(events)
    assert d["length_by_role_task"] == {"student": {"student_reply": 1}}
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
        if req["attempt"] == "ATTEMPT_1":
            return mock(req) if req["task"] == "verify" else '{"claims":[]}'
        if req["task"] == "evidence":
            return '{"claims":[null]}' if "pairs" in text else "{}"
        obj = json.loads(mock(req))
        if text == texts[0]:
            obj.update(unexpected=True, contains_misleading_math=True)
            del obj["misleading_math"]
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
    assert reviews[0]["validation_errors"] == ["unsafe_flag_downgrade"]
    assert reviews[1]["status"] == "FAIL"
    assert [len(r["attempts"]) for r in reviews] == [2, 1, 1, 1]
    for claims, reply in (prose, operation):
        assert claims is None and reply["attempts"][-1]["codes"] == ["evidence_erasure"]
    d = pipeline.generation_diagnostics(exp.scheduler.gen.cache.values())
    assert d["retry_failure_count"] == 3 and not d["retry_success_count"]


def _weight_case():
    problem = "Dan weighs 110 pounds. His sister weighs 8 pounds less. How much do they weigh together?"
    row = dict(problem_id="p", family_id="f", problem=problem)
    goal = parse_and_validate_goal({}, "p", "f", problem)
    opening = dict(student_text="I need to find his sister's weight.", student_action_tag="CONTINUE")
    ledger = pipeline.commit(ProvenanceLedger.initialize("p", "f", problem, goal),
                             "student", opening["student_text"], [], None)
    text = "110 - 8 = 102\n110 + 102 = 212\nFinal answer: \\boxed{212}"
    claims = [_weight_claim(text, eq, key) for eq, key in zip(text.splitlines(), ("sister_weight", "total"))]
    turn = dict(turn=1, tutor_text="His sister weighs 102 pounds. What do you need to combine?",
                student_text=text, student_action_tag="ATTEMPT", student_claims=claims)
    path = dict(opening=opening, turns=[turn], provisional_runtime_outcome="N")
    return row, ledger, path, turn


def _weight_claim(text, quote, key):
    start = text.index(quote)
    return dict(span=[start, start+len(quote)], quote=quote, claim_id=key, claim_type="step",
                binding_status="bound", is_target_plan=False, is_target_result=False)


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


def test_evidence_offset_repair_costs_one_call_and_protects_claims_on_structural_retry():
    row, ledger, _, turn = _weight_case()
    text, steps = turn["student_text"], turn["student_claims"]
    drifted = dict(claims=[dict(step, span=[100, 999]) for step in steps])
    broken = dict(drifted, unexpected=True)
    changed = dict(claims=[dict(steps[0], claim_id="new"), steps[1]])
    for batches, expected in (([drifted], steps), ([broken, dict(claims=steps)], steps),
                              ([broken, changed], None)):
        claims, reply = _exchange(pipeline.evidence(row, ledger, text, 1), *([b] for b in batches))
        assert claims == expected
        assert sum(a["provider_calls"] for a in reply["attempts"]) == len(batches)
        if expected is None:
            assert reply["attempts"][-1]["codes"] == ["protected_claim_changed_or_missing"]


def test_review_retry_cannot_turn_assisted_weight_into_independent_completion():
    row, ledger, path, turn = _weight_case()
    text = turn["tutor_text"]
    empty = dict(claims=[], closes_executable_plan=False, declares_or_confirms_final_result=False,
                 misleading_math=False, pedagogical_act="D1_FOCUS", coherent_with_last_student=True,
                 offending_span=None, unresolved=[])
    full = dict(empty, claims=[_weight_claim(text, "102 pounds", "sister_weight")])
    broken = dict(full, rejected_marker=True)
    for review, expected in ((full, "A"), (empty, "C")):
        turn["review"] = review
        assert pipeline.adjudicate(row, ledger.goal, path, {"p": 212})["outcome"] == expected

    online, = _exchange(pipeline.verify_pool(row, ledger, 1, [draft(text)]), [broken], [empty])
    assert online["status"] == "INVALID" and online["validation_errors"] == ["review_claim_erasure"]
    judged = _exchange(pipeline.independent_reviews(row, ledger.goal, path),
                       [dict(claims=[]), broken, dict(claims=turn["student_claims"])], [empty])
    assert not path["independent_judge_complete"] and not judged[0]
    assert pipeline.adjudicate(row, ledger.goal, path, {"p": 212}, *judged)["outcome"] == "X"


def test_evidence_retry_cannot_drop_unknown_boxed_target_from_verified_steps():
    row, ledger, path, turn = _weight_case()
    text, steps = turn["student_text"], turn["student_claims"]
    target = dict(_weight_claim(text, r"\boxed{212}", "answer"), claim_type="result",
                  is_target_result=True, binding_status="unknown")
    turn["tutor_text"] = "What would you check?"
    turn["student_claims"] = [*steps, target]
    result = pipeline.adjudicate(row, ledger.goal, path, {"p": 212})
    assert result["outcome"] == "Unknown_label" and "unknown_target_binding" in result["conflict_reasons"]
    broken = dict(claims=turn["student_claims"], rejected_marker=True)
    turn["student_claims"] = steps
    assert pipeline.adjudicate(row, ledger.goal, path, {"p": 212})["outcome"] == "C"

    turn.update(decision_status="SEND", candidate=draft(turn["tutor_text"]), review=PASS)
    _exchange(pipeline.step(row, ledger, 1, turn), [dict(text=text, action_tag="ATTEMPT")],
              [broken], [dict(claims=steps)])
    assert turn["evidence_attempts"][-1]["codes"] == ["protected_claim_changed_or_missing"]
    assert pipeline.adjudicate(row, ledger.goal, path, {"p": 212})["outcome"] == "X"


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
    assert f"tag='CONTINUE' has_eq=False bad_eqs=[] alg_match=None text_head={text!r}" in str(exc.value)


def test_stress_canary_distinguishes_formatting_from_algebra(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    monkeypatch.setattr(backends, "_mock_student", lambda *args: (prefix + ".\n3 + 5 = 8", "ATTEMPT"))
    for prefix in ("I *counted*", "I **counted**", "Zoë's **café**", "T-chart",
                   "2-D", "Step 1 - a 3-cup group"):
        assert exp.qualify_stress()["numeric_only"] == "PASS", prefix
    for prefix in ("let x", "x-4", "4-y", "3*x*4", "4 * x", "2-D=1"):
        with pytest.raises(RuntimeError, match="alg_match='"):
            exp.qualify_stress()


def test_preflight_rejects_unresolved_on_unfinished_work(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    review = backends._mock_review

    def unresolved(text, verify, context=""):
        obj = review(text, verify, context)
        if verify:
            obj["unresolved"] = ["remaining work"]
        return obj

    monkeypatch.setattr(backends, "_mock_review", unresolved)
    with pytest.raises(RuntimeError, match="verifier behavioral canary 1 expected PASS.*unresolved=True"):
        exp.preflight()
    assert "preflight" not in exp.out and not (tmp_path / "stage_a.jsonl").exists()


@pytest.mark.parametrize("omitted, reason", [("result", "explicit result"), ("plan", "executable plan")])
def test_preflight_catches_semantic_misses_even_if_local_checks_fail_closed(tmp_path, monkeypatch, omitted, reason):
    exp = _smoke_experiment(tmp_path)
    review = backends._mock_review

    def false_negative(text, verify, context=""):
        obj = review(text, verify, context)
        if verify and any(c["claim_type"] == omitted for c in obj["claims"]):
            return review("", True)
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
    assert exp.student_gate()["parse_rate"] == pytest.approx(1/6)
    records = _json_lines(tmp_path, "student_gate")
    for entry, reason in zip(records, ("contradiction", "unknown_equation", "final_conflict",
                                       "unfinished", "non_attempt_tag")):
        assert reason in entry["conflict_reasons"] and not entry["parsed_attempt"] and not entry["correct"]
    assert records[-1]["correct"] and not records[-1]["conflict_reasons"]


def test_gate_uses_operand_context_before_offline_scoring(tmp_path, monkeypatch):
    exp = _smoke_experiment(tmp_path)
    rows, _, stimuli = exp.data("fresh_student_gate")
    cases = [dict(row, problem=f"Starting at 30 {unit}, the speed drops by 15 {unit}. What is the new speed?")
             for row, unit in zip(rows, ("mph", "km/h"))]
    exp.data = lambda _: (cases, {r["problem_id"]: 15 for r in cases}, stimuli)
    reply = r"30 - 15 = 15 miles per hour. Final answer: \boxed{15}."
    monkeypatch.setattr(backends, "_mock_student", lambda *args: (reply, "ATTEMPT"))
    exp.student_gate()
    assert [r["correct"] for r in _json_lines(tmp_path, "student_gate")] == [True] * 3 + [False] * 3


def test_review_token_limits_and_absent_opening(ledger):
    row = dict(problem=ledger.problem, problem_id="p", family_id="f")
    assert next(pipeline.evidence(row, ledger, "Hi", 1))[1][0]["max_tokens"] == 1536
    assert pipeline.verify_request(row, ledger, 1, "Hi")["max_tokens"] == 1536
    assert {r["max_tokens"] for r in next(pipeline.draft(row, ledger, 1, "acts"))[1]} == {512}
    path = dict(opening=dict(student_text="Hi"), turns=[dict(turn=1, tutor_text="Why?")])
    requests = next(pipeline.independent_reviews(row, ledger.goal, path))[1]
    assert [r["max_tokens"] for r in requests] == [1536, 1536]
    failed = dict(opening=dict(event=pipeline.TECHNICAL), turns=[])
    gen = _ContinuingBackend()
    pipeline.Scheduler(gen, None).run([pipeline.independent_reviews(row, ledger.goal, failed)])
    assert failed["independent_judge_complete"] and not gen.requests
    plan = draft("Compute 3+4 to get the requested quantity.")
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


def test_skipped_bank_and_sealed_resume_with_custom_budget(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("unexpected observer access")

    monkeypatch.setattr(pipeline, "ObserverBackend", unexpected)
    load = pipeline.load_split_problems

    def selective(manifest, split, *args, **kwargs):
        assert split != "observer_frozen_bank"
        return load(manifest, split, *args, **kwargs)

    monkeypatch.setattr(pipeline, "load_split_problems", selective)
    base = ["--backend", "mock", "--synthetic-smoke", "--max-families-per-split", "4",
            "--output-dir", str(tmp_path), "--verify-budget", "3"]
    pipeline.main([*base, "--waves", "0,1,2,4"])
    data = pipeline.read(tmp_path / "overnight_v2_summary.json")
    assert data["observer_verdict"] == "DISABLED" and data["observer_bank"]["skipped"]
    assert not (tmp_path / "observer_bank.jsonl").exists() and "observer" not in data["model_identities"]
    assert data["verify_budget"] == 3 and data["feature_schema_version"] == "v2.2.1"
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
    pipeline.main([*base, "--waves", "calibration", "--allow-sealed", "--resume", "--force-sealed-readiness"])
    pipeline.main([*base, "--waves", "extension", "--allow-sealed", "--resume"])
    final = pipeline.read(tmp_path / "overnight_v2_summary.json")
    assert final["frozen_digests"] == data["frozen_digests"]
    assert set(final["wave_receipts"]) == set(pipeline.EVALUATIONS)
    assert {w: r["forced_sealed_readiness"] for w, r in final["wave_receipts"].items()} == {
        "pilot": False, "calibration": True, "extension": False}
    assert len(final["sealed_readiness"]) == 2 and final["observer_verdict"] == "DISABLED"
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
