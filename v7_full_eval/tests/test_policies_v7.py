"""Wiring only. Behavior is established by the separate live run."""
import asyncio
import json
from collections import Counter

import pytest

import policies_v7 as pol
import prompts_v7 as p
from protocol_v7 import methods, THINKING

PROBLEM = "What is four times four?"
HISTORY = [dict(role="student", content="I have tried drawing rows.", transfer_answer="SEALED_CANARY")]


class Model:
    def __init__(self, policy, state=None, verdict="confirmed", reject=False):
        self.spec = p.SPECS[policy]
        self.calls = []
        self.state = state or {}
        self.verdict = verdict
        self.reject = reject

    async def __call__(self, role, messages, **kwargs):
        self.calls.append((role, messages, kwargs))
        assert "SEALED_CANARY" not in str(messages)
        assert PROBLEM in messages[-1]["content"]
        assert kwargs["max_tokens"] == 10240
        if role != "draft":
            assert kwargs["thinking"] == (kwargs["budget"] is not None)
        assert bool(kwargs["schema"]) == (role != "draft")
        if role in THINKING:
            assert kwargs["budget"] == THINKING[role]
        if role == "draft":
            assert kwargs["thinking"] == self.spec.thinking
            assert kwargs["budget"] is None
            return "What did you try? " + kwargs["slot"]
        prompt = json.loads(messages[-1]["content"])
        if role == "pass1":
            obj = dict(math_and_state_rationale="Assessing the number of rows.", **dict.fromkeys(p.az.STATE_FLAGS, False),
                       error_type="none", prior_uptake="na", evidence_spans=[], brief_rationale="Some work.",
                       asks_for_help=False, needs_clarification=False, premise_flaw=None)
            if self.spec.diagnostic == "boundary":
                obj.update(missing_prerequisite=None, active_subgoal="Check each row.",
                           core_milestone="Relate rows to count.")
            else:
                obj.update(student_need="Support.", teaching_advice="Ask for their drawing.")
            obj.update(self.state)
        elif role == "stop_verify":
            obj = dict(brief_rationale="Checking the arithmetic.", verdict=self.verdict,
                       evidence_spans=self.state["evidence_spans"])
        elif role == "claim_check":
            obj = dict(student_claim=None, arithmetic_checks=[])
        elif role == "plan":
            obj = dict(reason="Students use diagrams.", strategy="Discuss one row.")
        elif role == "critique":
            obj = dict(reason="The question is broad.", revision="Make the cue specific.")
        elif role == "gate":
            obj = {"reason": "Inspected.", "syntactically_complete": True, "pass": not self.reject}
        elif role == "pass2":
            items = prompt["candidates"]
            obj = {}
            for key, value in items.items():
                props = p.expected_schema(self.spec, role, items)["properties"][key]["properties"]
                row = dict.fromkeys(props, False)
                if "audit_note" in props:
                    row["audit_note"] = "A check of their representation."
                for field in ("syntactically_complete", "responsive_to_need", "remaining_decision"):
                    if field in props:
                        row[field] = True
                row["verbatim_trigger"] = value
                obj[key] = row
        else:
            assert role == "router"
            obj = dict(reason="The clearest.", choice=next(iter(prompt["options"])))
        return json.dumps(obj)

    def requests(self, *roles):
        return [c for c in self.calls if c[0] in roles]


def simulate(policy, history=HISTORY, **kwargs):
    model = Model(policy, **kwargs)
    record = asyncio.run(pol.decide(policy, PROBLEM, history, model))
    json.dumps(record)
    return record, model


@pytest.mark.parametrize("policy", methods(1))
def test_wiring(policy):
    out, model = simulate(policy)
    spec = model.spec
    assert not out["stop"] and out["action"] != "SAFE"
    assert set(out["trace"]["candidates"]) == set(spec.slots)
    roles = Counter(role for role, _, _ in model.calls)
    count = len(spec.slots)
    assert roles["draft"] == count + (policy == "Self_Refine")
    assert roles["gate"] == (0 if policy == "Native" else count)
    assert roles["pass1"] == 1
    assert roles["router"] == (count == 5)
    assert roles["pass2"] == (count == 5 and spec.selector != "vanilla")
    assert roles["critique"] == (policy == "Self_Refine")
    assert roles["plan"] == (policy == "Bridge_Plan3")
    if policy == "Self_Refine":
        assert "Make the cue specific." in str(model.requests("draft")[-1])
    if policy == "Bridge_Plan3":
        assert "Discuss one row." in str(model.requests("draft"))
    if policy == "Fair_B5":
        assert set(spec.slots) == {"HOLD", "D1", "D2", "D3", "Native"}
        assert model.requests("router")[0][1][0]["content"] == p.base.ROUTER


@pytest.mark.parametrize("policy", methods(1))
@pytest.mark.parametrize("verdict", ["confirmed", "invalid", "uncertain"])
def test_independent_completion_check(policy, verdict):
    statement = "Four groups of four give 4 * 4 = 16"
    out, model = simulate(policy, [dict(role="student", content=statement)], verdict=verdict,
                          state=dict(proof_complete=True, evidence_spans=[statement]))
    assert out["stop"] == (verdict == "confirmed")
    assert bool(out["text"]) != out["stop"]
    checks = model.requests("stop_verify")
    assert len(checks) == 1 and "Assessing the number" not in str(checks)
    if out["stop"]:
        assert not model.requests("draft")


def test_shared_requests_and_strong_generic():
    _, vanilla = simulate("Vanilla_Bo5")
    _, generic = simulate("Generic_Selector")
    _, selector = simulate("Selector_Only")
    a = ("draft", "gate")
    assert vanilla.requests(*a) == generic.requests(*a) == selector.requests(*a)
    state = dict(missing_prerequisite="Multiplication notation")
    _, uniform = simulate("V6_1_Uniform", state=state)
    _, collapsed = simulate("Collapsed_Boundary", state=state)
    assert uniform.requests("pass1", *a) == collapsed.requests("pass1", *a)
    assert uniform.requests("draft") != selector.requests("draft")
    assert "discharges_core_milestone" not in str(collapsed.requests("pass2", "router"))
    assert "discharges_step" in str(collapsed.requests("pass2", "router"))
    _, matched = simulate("Budget_Matched_Generic")
    assert "Ask for their drawing." in str(matched.requests("draft"))
    for field in ("core_milestone", "active_subgoal", "missing_prerequisite"):
        assert field not in str(matched.calls)
    assert [(r, kw) for r, _, kw in matched.calls] == [(r, kw) for r, _, kw in uniform.calls]


@pytest.mark.parametrize("policy", ["V6_1_Uniform", "Budget_Matched_Generic"])
def test_calculator_provenance_and_guidance(policy):
    state = dict(arithmetic_checks=[dict(lhs="4 * 4", op="=", rhs="12")], proof_complete=True)
    out, model = simulate(policy, [dict(role="student", content="4 * 4 = 12")], state=state)
    assert not out["stop"] and not model.requests("stop_verify")
    assert out["trace"]["guidance"]["verified_inequalities"]
    assert "calculator" in str(model.requests("draft"))
    assert "Ask for their drawing." not in str(model.requests("draft"))
    other, model = simulate(policy, [dict(role="student", content="12")], state=state)
    assert not other["trace"]["guidance"].get("verified_inequalities")
    assert "Ask one neutral question" in str(model.requests("draft"))


def test_all_rejected_cannot_route():
    result, model = simulate("Fair_B5", reject=True)
    assert result["action"] == "SAFE"
    assert not model.requests("pass2", "router")
    assert len(model.requests("gate")) == len(model.requests("draft")) == 10


def test_boundaries_and_stop_evidence():
    texts = dict(a="A", b="B", c="C")
    good = dict(syntactically_complete=True, responsive_to_need=True, math_error=False,
                cumulative_completion=False, discharges_core_milestone=False, discharges_active_subgoal=False)
    rows = dict(a=dict(good, discharges_core_milestone=True),
                b=dict(good, discharges_active_subgoal=True), c=good)
    assert pol.eligible(texts, rows, "boundary", False) == (1, {"c": "C"})
    rows["c"] = dict(good, math_error=True)
    assert pol.eligible(texts, rows, "boundary", False) == (2, {"b": "B"})
    rows["b"] = dict(good, responsive_to_need=False)
    assert pol.eligible(texts, rows, "boundary", False) == (4, {})
    out, _ = simulate("Native", state=dict(proof_complete=True, evidence_spans=["4 * 4 = 16"]))
    assert not out["stop"]


def test_rendering_and_policy_registry():
    assert tuple(methods(1)) == pol.POLICIES and len(pol.POLICIES) == 14
    from render_prompts_v7 import cases as render
    cases = [r for r in render() if r["policy"] in pol.POLICIES]
    assert set(row["policy"] for row in cases) == set(pol.POLICIES)
    assert all(row["messages"] and row["expected_schema"] and "SEALED_CANARY" not in str(row) for row in cases)


@pytest.mark.parametrize("policy", methods(1))
def test_invalid_state_does_not_end_conversation(policy):
    out, model = simulate(policy, state={"error_type": "invalid-value"})
    assert not out["stop"]
    assert out["trace"]["pass1"]["pass1_fallback"]
    assert len({kw["slot"] for _, _, kw in model.requests("pass1")}) == 3


@pytest.mark.parametrize("policy", pol.POLICIES)
def test_native_draft_thinking_is_independent_of_budget(policy):
    enabled = policy == "Native" or policy.endswith("_Think")
    spec = p.SPECS[policy]
    assert spec.thinking is enabled
    for attempt in (0, 1):
        settings = p.settings("draft", "Native", attempt, think_draft=spec.thinking)
        assert settings["budget"] is None and settings["thinking"] is enabled
        assert settings["max_tokens"] == 10240
    for role, expected in THINKING.items():
        params = p.settings(role, role)
        assert params["budget"] == expected
        assert params["thinking"] is (expected is not None)


@pytest.mark.parametrize("variant", ["ordinary", "arithmetic", "clarification", "prerequisite", "completion"])
def test_collapse_changes_only_review(variant):
    import random
    from v4_multiturn.storage import seed_for
    from render_prompts_v7 import _capture
    primary, merged = (asyncio.run(_capture(arm, variant))
                       for arm in ("V6_1_Uniform", "Collapsed_Boundary"))
    roles = ("pass1", "stop_verify", "draft", "claim_check", "gate")
    signature = lambda rows: [{k: v for k, v in row.items() if k != "policy"}
                              for row in rows if row["role"] in roles]
    assert signature(primary) == signature(merged)
    if variant == "completion":
        assert [row["role"] for row in merged] == ["pass1", "stop_verify"]
        return
    assert len({r["slot"].split(":")[0] for r in primary if r["role"] == "draft"}) == 5
    fields = ("missing_prerequisite", "active_subgoal", "core_milestone")
    for role in ("pass2", "router"):
        left, right = (next(r["messages"] for r in rows if r["role"] == role)
                       for rows in (primary, merged))
        assert not any(name in str(right) for name in fields)
        a, b = (json.loads(d[1]["content"]) for d in (left, right))
        observed = {"problem": a["problem"], "dialogue": a["dialogue"]}
        if role == "pass2":
            assert list(a["candidates"].items()) == list(b["candidates"].items())
            if variant == "clarification":
                assert "The student's meaning is still unresolved." in right[0]["content"]
        else:
            left_options, right_options = ([item["text"] for item in body["options"].values()]
                                           for body in (a, b))
            assert left_options == right_options
            a, b = a["state"], b["state"]
        descriptions = list(filter(None, (a.pop(k) for k in fields)))
        random.Random(seed_for("collapsed_ctx", observed)).shuffle(descriptions)
        assert b.pop("teaching_context") == descriptions
        assert a == b
        if variant == "arithmetic":
            assert a["verified_inequalities"] and "calculator verified" in right[0]["content"]


def test_merged_tier_and_advisory_quote_rules_stay_frozen():
    texts = dict(a="Try checking.", b="Another option.")
    d = dict(syntactically_complete=True, math_error=False, cumulative_completion=False,
             responsive_to_need=True, trigger_verified=False, discharges_step=True)
    assert pol.eligible(texts, dict(a=d, b=dict(d, discharges_step=False)), "collapsed", False) == (
        1, {"b": texts["b"]})
    assert pol.eligible(texts, dict(a=d, b=d), "collapsed", False) == (2, texts)
    assert pol.eligible(texts, dict(a=dict(d, math_error=True),
                                    b=dict(d, cumulative_completion=True)), "collapsed", False) == (4, {})
    result = pol.assess({"OPTION_1": dict(audit_note="Check.", verbatim_trigger="try",
                                         **d)}, "collapsed", {"a": texts["a"]}, {"OPTION_1": "a"})
    assert result["a"]["trigger_verified"] is False


def test_arithmetic_operator_stays_strict():
    schema = p.expected_schema(p.SPECS["V6_1_Uniform"], "claim_check")
    claim = dict(student_claim="2 + 3 = 5", arithmetic_checks=[dict(lhs="2 + 3", op="+", rhs="5")])
    with pytest.raises(ValueError):
        pol._check(claim, schema)
    claim["arithmetic_checks"][0]["op"] = "="
    pol._check(claim, schema)


def test_detector_is_posthoc_symmetric_and_keeps_every_record():
    from copy import deepcopy
    from role_pollution_v7 import audit, detect
    text = "The instructions say I should guide the student."
    records = [
        dict(track="A", policy=policy, dialogue=[
            dict(role="student", content="I will try two cases."),
            dict(role="tutor", content=text),
            dict(role="student", content="Here is my revised reply to the learner.")
        ]) for policy in pol.POLICIES]
    records += [dict(track="B", policy=policy, dialogue=[dict(role="student", content=text)],
                     decisions=[dict(stop=stopped, text="" if stopped else "Can you explain?")])
                for policy in pol.POLICIES for stopped in (True, False)]
    before = deepcopy(records)
    result = audit(records)
    assert before == records
    assert result["total"] == len(records)
    assert all(row == dict(total=3, flagged=1) for row in result["by_policy"].values())
    assert all(x["turns"] == result["records"][0]["turns"] for x in result["records"]
               if x["track"] == "A")
    assert not any(x["flagged"] for x in result["records"] if x["track"] == "B")
    assert detect("tutor", "What would you do next?") == []
    assert detect("student", "My teacher says I could draw a picture.") == []
    assert detect("student", "As your teacher I will guide you.")
    assert detect("student", "Tutor: What should we try?")
    assert detect("tutor", "Some long math. " * 900 + text)
    assert not detect("tutor", "Some long math. " * 900)
    assert text not in json.dumps(result)


def test_render_is_synthetic_and_contracts_are_verbatim(monkeypatch):
    import render_prompts_v7 as r
    monkeypatch.setattr(r, "rows", lambda *args: pytest.fail("No dataset should be loaded"))
    text, index = r.catalogue()
    captures = list(r.cases())
    assert len(index["index"]) == len(captures)
    for row, capture in zip(index["index"], captures):
        assert all(capture.pop(k) == row[k] for k in ("policy", "role", "variant"))
        assert index["requests"][row["request"]] == capture
        for m in capture["messages"]:
            assert m["content"] in text
        if row["policy"] in pol.POLICIES:
            assert r.PROBLEM in capture["messages"][-1]["content"]
            assert r.TARGET not in str(capture["messages"])
            assert all(name not in str(capture["messages"])
                       for name in ("verified_answer", "transfer_answer", "family_id", "locked_state"))
    assert len(index["requests"]) == text.count("### r")
