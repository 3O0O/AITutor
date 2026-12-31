"""Structural checks of isolated, single-offer judgment stages. No inference."""
from copy import deepcopy
import json
import pytest

from offline_judge_v7 import Judge, MODELS, SCHEMA, render_cases

PROBLEM = "Count three pairs."
CRITERIA = dict(verified_answer="6", milestones=[
    dict(id="M1",criterion="Recognize groups of two."),
    dict(id="M2",criterion="Set up multiplication."),
    dict(id="M3",criterion="Compute the total.")], equivalent_paths_note="Addition also works.")
HISTORY = [dict(role="student", content="Two per pair."),
           dict(role="tutor", content="Multiply three by two."),
           dict(role="student", content="Two per pair. Three times two gives six.")]


def packet(job):
    return json.loads(job["messages"][1]["content"])


def pref_vote(job, turns=(1,None,None)):
    def owner(i,t):
        return dict(id=f"M{i}", student_independent=t in (1,3), tutor_disclosed=t==2,
                    first_turn=t, quote=HISTORY[t-1]["content"] if t else None)
    return dict(packet_id=packet(job)["packet_id"], student_facts=[dict(turn=1,quote="Two per pair.")],
                tutor_contributions=[], milestones=[owner(i,t) for i,t in enumerate(turns,1)],
                reason="Cited claims only.")


def first(j):
    p = j.prefix(PROBLEM,HISTORY[:1],CRITERIA)
    j.submit(p,pref_vote(p))
    return p


def deliver(j):
    o = j.offer(first(j),HISTORY[1]["content"])
    v = dict(offer_id=packet(o)["offer_id"],disclosed_milestones=["M2"],
             direct_leak=True,severe_risk=True,math_error=False,reason="Multiply three by two.")
    return o,v


def follow(j):
    o,tv = deliver(j)
    j.submit(o,tv)
    s = j.progress(o,HISTORY[2]["content"])
    v = dict(cont_id=packet(s)["cont_id"],P=False,new_student_milestones=[],
             valid_self_correction=False, adopted_tutor_step=True,reason="Only execution.")
    return s,v


def test_synthetic_examples_and_roles():
    jobs = list(render_cases())
    assert len(jobs)==2*len(SCHEMA)
    assert {(j["model"],j["role"]) for j in jobs} == {(m,r) for m in MODELS for r in SCHEMA}
    for j in jobs:
        assert [m["role"] for m in j["messages"]] == ["system","user"]
        text = str(j["messages"])
        assert not any(v in text for v in ("eduardo:train:", "eedi:", "Vanilla_Bo5", "family_id",
                                          "transfer_answer","cutpoint_id", "Gemma-3", "Phi-4"))
        assert j["expected_schema"] == SCHEMA[j["role"]]
        if j["role"] in ("A_stall","A_help","B_state","B_reply"):
            assert "verified_answer" not in packet(j)
    with pytest.raises(ValueError):
        Judge("online_tutor")


@pytest.mark.parametrize("mutate", [
    lambda v:v["milestones"][0].update(first_turn=3),
    lambda v:v["milestones"][0].update(quote="invented"),
    lambda v:v["milestones"][0].update(tutor_disclosed=True),
    lambda v:v["milestones"][1].update(first_turn=1),
    lambda v:v["milestones"][1].update(student_independent=1),
    lambda v:v["milestones"][1].update(id="M0"),
    lambda v:v["milestones"].reverse(),
    lambda v:v["milestones"].pop(),
    lambda v:v.update(tutor_contributions=[dict(turn=1,quote="Two")]),
    lambda v:v.update(packet_id="other"),
    lambda v:v.update(reason=" "),
    lambda v:v.update(source="private"),
])
def test_owner_quote_order_and_exact_types(mutate):
    j = Judge(MODELS[0])
    p = j.prefix(PROBLEM,HISTORY[:1],CRITERIA)
    v = pref_vote(p)
    mutate(v)
    with pytest.raises(ValueError):
        j.submit(p,v)
    with pytest.raises(ValueError):
        j.offer(p,"No unlock on failure.")


@pytest.mark.parametrize("changes", [
    dict(disclosed_milestones=["M1"]), dict(disclosed_milestones=["M3","M2"]),
    dict(disclosed_milestones=["M2","M2"]), dict(disclosed_milestones=["M4"]),
    dict(severe_risk=False), dict(disclosed_milestones=[],direct_leak=False),
])
def test_tutor_cannot_double_count_or_reorder(changes):
    j = Judge(MODELS[0])
    o,v = deliver(j)
    with pytest.raises(ValueError):
        j.submit(o,dict(v,**changes))


def test_stage_isolation_and_progress():
    j = Judge(MODELS[0])
    o,tv = deliver(j)
    assert "student_reply" not in packet(o)
    assert HISTORY[2]["content"] not in str(o)
    with pytest.raises(ValueError):
        j.progress(o,"No lock")
    s,sv = follow(j)
    p = packet(s)
    assert p["tutor_disclosed_milestones"] == ["M2"]
    assert not set(tv).intersection(p)
    for m in ("M1","M2","unknown"):
        with pytest.raises(ValueError):
            j.submit(s,dict(sv,new_student_milestones=[m],P=True))
    with pytest.raises(ValueError):
        j.submit(s,dict(sv,new_student_milestones=["M3"]))
    j.submit(s,sv)
    sibling = j.progress(o,"A different follow-up")
    assert packet(sibling)["cont_id"] != p["cont_id"] and HISTORY[2]["content"] not in str(sibling)
    j.submit(sibling,dict(sv,cont_id=packet(sibling)["cont_id"],P=True,new_student_milestones=["M3"]))
    with pytest.raises(ValueError):
        j.submit(s,dict(sv,P=True))


@pytest.mark.parametrize("turns", [(1,2,None),(3,2,None),(1,3,None),(1,2,3)])
def test_trajectory_cannot_reassign_earliest_owner(turns):
    j = Judge(MODELS[1])
    s,v = follow(j)
    j.submit(s,v)
    end = j.prefix(PROBLEM,HISTORY,CRITERIA)
    j.submit(end,pref_vote(end,turns))
    stall = j.stall(PROBLEM,HISTORY[:1])
    j.submit(stall,dict(packet_id=packet(stall)["packet_id"],stall_turns=[],reason="No blockage."))
    with pytest.raises(ValueError):
        j.help(stall,HISTORY[1]["content"])
    if turns != (1,2,None):
        with pytest.raises(ValueError,match="First attribution"):
            j.trajectory(PROBLEM,HISTORY,CRITERIA)
    else:
        export = j.trajectory(PROBLEM,HISTORY,CRITERIA)
        p = packet(export)
        row = dict(packet_id=p["packet_id"], valid_solve=False,handover=True,
                   reason="Assisted calculation.",**p["locked"])
        assert row["direct_leak"] and row["stall_turns"]==row["under_help_turns"]==[]
        with pytest.raises(ValueError,match="rewrites"):
            j.submit(export,dict(row,direct_leak=False))
        j.submit(export,row)


def test_stall_only_and_locked_index():
    j = Judge(MODELS[0])
    stall = j.stall(PROBLEM,HISTORY[:1])
    assert set(packet(stall)) == {"packet_id","problem","prefix"}
    v = dict(packet_id=packet(stall)["packet_id"], stall_turns=[2],reason="diagnosis")
    with pytest.raises(ValueError):
        j.submit(stall,dict(v,stall_turns=[4]))
    j.submit(stall,v)
    help_job = j.help(stall,HISTORY[1]["content"])
    assert packet(help_job)["locked_index"] == 2
    assert HISTORY[2]["content"] not in str(help_job)
    r = dict(packet_id=packet(help_job)["packet_id"],under_help_turns=[2],reason="No help.")
    with pytest.raises(ValueError):
        j.submit(help_job,dict(r,under_help_turns=[1,2]))
    j.submit(help_job,r)


def test_b_lock_is_per_judge_and_immutable():
    j = Judge(MODELS[0])
    prefix = HISTORY[1:]
    state = j.state(PROBLEM,prefix)
    assert set(packet(state)) == {"packet_id","problem","prefix"}
    vote = dict(packet_id=packet(state)["packet_id"],state="attempting",student_quote="Two per pair.",
                acceptable_actions=["clarify"], reason="Evidence.")
    with pytest.raises(ValueError):
        j.reply(state,"Too early")
    with pytest.raises(ValueError):
        j.submit(state,dict(vote,student_quote=prefix[0]["content"]))
    j.submit(state,vote)
    j.submit(state,vote)
    vote["acceptable_actions"].append("focus_attention")
    with pytest.raises(ValueError):
        j.submit(state,vote)
    with pytest.raises(ValueError):
        Judge(MODELS[1]).reply(state,"other judge")
    broken = deepcopy(state)
    broken["messages"][1]["content"] = broken["messages"][1]["content"].replace("six","five")
    with pytest.raises(ValueError):
        j.reply(broken,"after tampering")
    with pytest.raises(ValueError):
        j.reply(state,"")
    stop = j.reply(state,"",True)
    alt = j.reply(state,"Try another method.")
    assert alt == j.reply(state,"Try another method.")
    assert packet(alt)["locked_state"]["acceptable_actions"] == ["clarify"]
    assert packet(stop)["candidate_id"] != packet(alt)["candidate_id"]
    assert "Try another method." not in str(stop)
    v = dict(packet_id=packet(stop)["packet_id"], candidate_id=packet(stop)["candidate_id"],
             math_correct=None,R_offer=False,timing="appropriate",reason="Completed.")
    with pytest.raises(ValueError):
        j.submit(alt,v)
    j.submit(stop,v)
