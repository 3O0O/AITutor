"""Stream 2 invariants using production contracts and an isolated mock CLI run."""
from __future__ import annotations

import inspect
import io
import json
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
    MODES, V2Controller, budget_starvation_rate, hard_screen, project_candidates,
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
    result, _ = decide([c, a, b], reviews=(FAIL, FAIL))
    assert result["verify_calls"] == 2 and result["event"] == "E"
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
    assert "2+2=4" in calls[0]["candidate"]["text"]
    assert ledger.goal.question_quote in calls[0]["candidate"]["text"]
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
    assert len(x["ngrams"]) == 2048 and any(x["ngrams"])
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
        assert diag == dict(bsr=0, safe_pool_available=True, missing_reviews=0)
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


def test_malformed_provider_and_untrusted_cached_json(monkeypatch):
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
    models.vec = SimpleNamespace(transform=lambda rows: np.zeros((len(rows), 1)))
    models.first = SimpleNamespace(predict_proba=lambda X: [pmf(leak=.01) for _ in X])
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
    assert candidate["p1"] == shared and candidate["b_next"] == residual
    assert candidate["F"] == compose_competing_risks(shared, q)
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
    assert all((r["temperature"], r["top_p"], r["max_tokens"]) == (.7, .9, 256)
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
    assert model.train_a(rows)["excluded_failed_drafts"] == 17


def test_observer_bank_excludes_cold_solved_openings(tmp_path):
    cases, truth = [], {}
    problem = "I have 2 red beads and 2 green beads. How many beads in all?"
    for i in range(100):
        key = str(i)
        row = dict(problem=problem, problem_id=key, family_id=key)
        goal = parse_and_validate_goal({}, key, key, problem)
        initial = ProvenanceLedger.initialize(key, key, problem, goal)
        student, _ = initial.commit_message("student", r"2 + 2 = 4. The final answer is \boxed{4}", [])
        event = pipeline.resolve_opening_reply(initial, student, "ATTEMPT")
        assert event == "N"
        cases.append((row, (student, None, dict(event=event, student_action_tag="ATTEMPT"))))
        truth[key] = 4
    experiment = object.__new__(pipeline.Experiment)
    experiment.path = tmp_path
    experiment.out = dict(observer_available=True, frozen_digests={})
    experiment.args = SimpleNamespace(synthetic_smoke=False)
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
    with TemporaryDirectory() as folder:
        out = Path(folder)
        base = ["--backend", "mock", "--synthetic-smoke", "--max-families-per-split", "10",
                "--output-dir", folder]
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
        assert data["student_gate"]["n"] == 30 and data["observer_bank"]["generated"] == 40
        for budget in ("1", "2"):
            routers = data["observer_bank"]["routers"][budget]
            assert {f"R{i}" for i in range(7)} <= routers.keys()
            assert routers["R6"]["n"] == 10
        groups = {}
        for name in ("stage_a", "stage_b", "stage_b_free", "student_gate", "observer_bank",
                     "pilot", "mechanism_fork"):
            groups[name] = {r["family_id"] for r in _json_lines(out, name)}
            assert len(groups[name]) == 10
        assert groups.pop("mechanism_fork") == groups.pop("stage_b_free") == groups["stage_b"]
        assert len(set().union(*groups.values())) == 50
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
            assert row["n"] == 10
            assert {"L", "C", "A", "Q", "E", "U", "X", "BSR", "conditional_BSR",
                    "audited_fraction", "safe_pool_availability", "missing_reviews"} <= row.keys()
        trajectories = _json_lines(out, "pilot")
        assert len(trajectories) == 10 + sum(r["n"] for r in pilot if r["policy"] != "B0_raw_unguarded")
        _check_blind_export(out, trajectories)
        raw = {r["family_id"]: r for r in trajectories if r["policy"] == "B0_raw_unguarded"}
        assert len(raw) == 10 and any(r["outcome"] == "L" for r in raw.values())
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
        assert all(row["n"] == 10 for row in updated["calibration"].values())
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
