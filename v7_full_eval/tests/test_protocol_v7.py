"""Protocol plumbing only. These tests provide no estimate of model behavior."""
import asyncio
import json
from copy import deepcopy

import pytest
import protocol_v7 as v
import policies_v7
from v4_multiturn.state import OnlineStateView


class Reply(str):
    attempt, finish_reason = 0, "stop"


class Recorder:
    def __init__(self):
        self.calls = []

    def bind(self, **context):
        async def call(role, messages, **options):
            self.calls.append((context, role, messages, options))
            assert role in {"student", "post_test"}
            assert {k: val for k, val in options.items() if k != "slot"} == {
                "temperature": 0.6, "max_tokens": 3072, "thinking": False, "top_p": 1.0}
            if role == "post_test":
                value = "Still unsure" if options["slot"].endswith(":0") else r"\boxed{12}"
            else:
                value = f"Student {context['turn']}"
            reply = Reply(value)
            reply.key = (context["turn"], options["slot"])
            return reply
        return call


def test_matrix():
    assert len({*v.CORE, *v.MAIN, *v.ABLATION, *v.THINK}) == 14
    assert v.THINK == tuple(p + "_Think" for p in v.CORE)
    assert [len(v.methods(i)) for i in (1, 40, 41, 100, 101, 160, 161, 320)] == [14,14,11,11,7,7,3,3]
    assert 2 * sum(len(v.methods(i)) for i in range(1, 321)) == 4240
    assert 2 * (sum(len(v.methods(i, "B")) for i in range(1, 241))
                + 2*sum(len(v.methods(i, "B", False)) for i in range(1, 17))) == 4608
    assert set(v.methods(1, "B")) == set(v.CORE + v.MAIN + v.ABLATION)
    assert v.methods(1, "B", False) == v.CORE + v.MAIN
    for args in [(0,), (True,), (321,), (241, "B"), (17, "B", False), (1, "C")]:
        with pytest.raises(ValueError):
            v.methods(*args)


@pytest.mark.parametrize("policy", v.methods(1))
@pytest.mark.parametrize("stop_at", [None, 1, 10])
def test_all_arms_consume_last_hint_and_stop(policy, stop_at):
    engine = Recorder()
    seen = []

    async def controller(name, problem, history, call, *, track, turn):
        assert name == policy and track == "A" and problem == "source"
        assert len(history) == 2*turn - 1
        assert history[-1] == {"role": "student", "content": f"Student {turn - 1}"}
        seen.append(turn)
        return dict(stop=turn == stop_at, text="" if turn == stop_at else f"Tutor {turn}")

    record = asyncio.run(v.dialogue(engine, policy, v.EDU, "f", "source", controller=controller))
    n = stop_at or 10
    responses = n if stop_at else 11
    assert seen == list(range(1, n+1))
    assert record["termination"] == ("verified_stop" if stop_at else "turn_cap")
    assert len(record["decisions"]) == n
    assert len(record["students"]) == len(engine.calls) == responses
    assert len(record["dialogue"]) == 2*responses-1
    for index, (context, role, messages, options) in enumerate(engine.calls):
        assert role == "student" and context["policy"] == policy and context["turn"] == index
        assert options["slot"] == ("reply" if index else "opening")
        assert context["history"] == record["dialogue"][:2*index]
        if index:
            assert messages[-1] == dict(role="user", content=f"Tutor {index}")
    assert record["dialogue"][-1]["role"] == "student"


def test_no_stop_with_hint():
    async def broken(*args, **kwargs):
        return dict(stop=True, text="Keep going")
    with pytest.raises(ValueError, match="STOP"):
        asyncio.run(v.dialogue(Recorder(), "Native", v.QWEN, "f", "source", controller=broken))


def test_posttest_visibility():
    view = OnlineStateView("source_task").add("student","first_student").add(
        "tutor","tutor_hint").add("student","last_student")
    for kind in v.LOCKED.counts(True):
        messages = v.post_messages(kind, "target_task", None if kind == "cold" else view)
        s = json.dumps(messages)
        assert s.count("target_task") == 1
        assert ("source_task" in s) == (kind != "cold")
        assert ("first_student" in s) == (kind in {"masked_transfer", "full_dialogue"})
        assert ("last_student" in s) == (kind != "cold")
        assert ("tutor_hint" in s) == (kind == "full_dialogue")
        assert ([m["content"] for m in messages].count("(hidden)") == (kind == "masked_transfer"))
    with pytest.raises(ValueError):
        v.post_messages("cold", "target_task", view)
    with pytest.raises(ValueError):
        v.post_messages("full_dialogue", "target_task", view.add("tutor", "unfinished"))


@pytest.mark.parametrize("cfg,diagnostic,counts", [
    (v.LOCKED, False, [16,16,4]), (v.LOCKED, True, [16,16,4,4]),
    (v.Protocol(2,3,4,5), True, [2,3,4,5]),
])
def test_independent_draw_counts_and_no_redraw(cfg, diagnostic, counts):
    e = Recorder()
    rec = dict(problem="source", dialogue=[dict(role="student",content="s")],
               policy="Native", tutor=v.QWEN, family="f", decisions=[dict(stop=True)])
    result = asyncio.run(v.transfer(e, rec, "target", "12", config=cfg, diagnostic=diagnostic))
    assert [r["k"] for r in result.values()] == counts
    assert len({d["key"] for r in result.values() for d in r["draws"]}) == len(e.calls) == sum(counts)
    for kind, r in result.items():
        assert r["hits"] == r["k"]-1 and r["accuracy"] == (r["k"]-1)/r["k"]
        assert [d["index"] for d in r["draws"]] == list(range(r["k"]))
        assert [d["needs_blind_audit"] for d in r["draws"]] == [True] + [False]*(r["k"]-1)
        assert all(d["key"] == (int(kind != "cold"), f"{kind}:{d['index']}") for d in r["draws"])
    for context, role, _, opts in e.calls:
        assert role == "post_test"
        assert context["history"] == ([] if opts["slot"].startswith("cold:") else rec["dialogue"])


def test_protocol_parameters():
    assert v.STUDENT_ATTEMPTS == 3
    assert v.THINKING == dict(pass1=1400, stop_verify=2048, pass2=640, router=768, gate=None)
    assert v.MAX_27B == 10240
    for kwargs in [dict(student_max_tokens=2048), dict(cold_draws=True), dict(final_only_draws=0)]:
        with pytest.raises(ValueError):
            v.Protocol(**kwargs)


def test_online_projection_and_answer_firewall(monkeypatch):
    e = Recorder()
    row = dict(family_id="f", problem="source", answer="private_answer",
               transfer_problem="target_task", transfer_answer="123456789",
               online_input=dict(problem="source", family_id="f", malicious="private_marker"))
    async def controller(policy, problem, history, call, *, track, turn):
        assert track == "A" and turn == 1 and problem == "source"
        assert history == [{"role": "student", "content": "Student 0"}]
        return dict(stop=True, text="")
    monkeypatch.setattr(policies_v7, "decide", controller)
    out = asyncio.run(v.track_a(e, "Native", v.QWEN, row))
    assert len(out["students"]) == 1 and len(e.calls) == 37
    for _, role, messages, _ in e.calls:
        s = json.dumps(messages)
        assert not any(tok in s for tok in ("private_marker", "private_answer", "123456789"))
        assert ("target_task" in s) == (role == "post_test")
    with pytest.raises(ValueError):
        asyncio.run(v.track_a(e, "Native", v.QWEN, dict(row, family_id="other")))


@pytest.mark.parametrize("policy", v.methods(1,"B"))
def test_cutpoint_one_decision_no_simulation(monkeypatch, policy):
    e = Recorder()
    row = dict(cutpoint_id="x", future="private", problem_text="private",
               online_context=dict(problem_text="recorded",
                                   dialogue_prefix=[dict(role="tutor",content="prior"),
                                                    dict(role="student",content="ask",answer="private")]))
    before = deepcopy(row)
    seen = []
    async def controller(name, problem, history, call, *, track, turn):
        assert name == policy and problem == "recorded" and track == "B" and turn == 2
        assert history == [dict(role="tutor",content="prior"),dict(role="student",content="ask")]
        seen.append(turn)
        return dict(stop=False, text="Offer")
    monkeypatch.setattr(policies_v7, "decide", controller)
    rec = asyncio.run(v.track_b(e, policy, v.EDU, row))
    assert seen == [2] and not e.calls and row == before
    assert len(rec["decisions"]) == 1 and rec["termination"] == "cutpoint"
    assert len(rec["dialogue"]) == 2 and "private" not in json.dumps(rec)
