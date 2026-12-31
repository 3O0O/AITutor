"""Exercise durable transitions, model exclusivity and actual protocol dispatch offline."""
import asyncio
from contextlib import closing
import json
import pytest

import campaign_v7 as c
import blind_v7
import peer_v7
import wave_v7
from engine_v7 import Engine


def test_wal_state_recovery(tmp_path):
    path=tmp_path/"state.db"
    evidence=tmp_path/"evidence"
    panels=dict(S1=[dict(family_id="a")])
    with closing(c.Ledger(path,panels)) as ledger:
        with pytest.raises(ValueError):
            ledger.advance("S1","a","COMMITTED")
        assert ledger.claim("S1","a",evidence)
        assert ledger.get("S1","a")[0]=="RUNNING"
        evidence.write_bytes(b"example")
        ledger.advance("S1","a","VALIDATED",c.sha(evidence))
    with closing(c.Ledger(path,panels)) as ledger:
        assert not ledger.claim("S1","a",evidence)
        assert ledger.get("S1","a")[0]=="COMMITTED"
        assert tuple(x[0] for x in ledger.db.execute("select state from events order by rowid"))==c.CHAIN
        evidence.write_bytes(b"drift")
        with pytest.raises(ValueError):
            ledger.claim("S1","a",evidence)


def test_custody(tmp_path):
    with pytest.raises(ValueError):
        c.load_panels(dict(verified=False),tmp_path)
    f=tmp_path/"review"
    panels={s:[dict(family_id="f")] for s in c.ORDER}
    criteria=dict(f=dict(verified_answer="6",milestones=[dict(id="M",criterion="Find three pairs.")],
                         equivalent_paths_note="Allow addition."))
    review=dict(confirmed=True,criteria_digest=c.digest(criteria))
    data=dict(registry_sha256="a",reviews=[dict(review,reviewer=x) for x in ("x","y")],criteria=criteria)
    c.atomic(f,data)
    assert c.custody(f,panels,"a")==criteria
    with pytest.raises(ValueError):
        c.custody(f,panels,"drift")
    data["reviews"][1]["reviewer"]="x"
    c.atomic(f,data)
    with pytest.raises(ValueError):
        c.custody(f,panels,"a")
    c.atomic(f,dict(registry_sha256="a",timing_amendment="generate_under_embargo",
                    approval_reference="test",analysis_embargo=True))
    assert c.custody(f,panels,"a") is None


def test_version_and_threshold(monkeypatch):
    monkeypatch.setattr(peer_v7,"version",lambda k:"wrong")
    with pytest.raises(RuntimeError):
        peer_v7.check_runtime()
    choose=wave_v7.choose
    waits=dict(llama=0,qwen=300,edu=0)
    assert choose(1,"edu","qwen",waits,77999,False,300)=="edu"
    assert choose(1,"edu","qwen",waits,78000,False,300)=="qwen"
    assert choose(1,"edu","qwen",waits,99999,True,300)=="edu"
    assert choose(1,"qwen","qwen",dict(waits,edu=100),98000,False,300)=="edu"
    assert choose(0,"qwen","qwen",dict(waits,llama=300),98000,False,300)=="llama"
    assert peer_v7.PROFILES["qwen"]==peer_v7.PROFILES["edu"]==(48,.90,8192,24576)
    assert peer_v7.PROFILES["llama"]==(256,.90,8192,16384)


def test_uncapped_native_request(tmp_path,monkeypatch):
    import engine_v7
    import prompts_v7
    monkeypatch.setattr(engine_v7,"ROOT",tmp_path)
    observed=[]
    async def transport(url,payload):
        if url.endswith("/tokenize"):
            return dict(tokens=[1])
        observed.append(payload)
        return dict(choices=[dict(finish_reason="stop",message=dict(content="test"))],
                    usage=dict(prompt_tokens=1,completion_tokens=1))
    async def go():
        async with Engine(tmp_path/"runs"/"probe",{c.QWEN:"http://localhost"},transport=transport,
                          model_root=None) as eng:
            for name,spec in prompts_v7.SPECS.items():
                bound=eng.bind(policy=name,family=name,history=[],turn=1,tutor=c.QWEN,track="A")
                await bound("draft",[],**prompts_v7.settings("draft","test",think_draft=spec.thinking))
    asyncio.run(go())
    assert len(observed)==14
    for policy,body in zip(prompts_v7.SPECS,observed):
        assert body["chat_template_kwargs"]["enable_thinking"]==(policy=="Native" or policy.endswith("_Think"))
        assert "thinking_token_budget" not in body and body["max_tokens"]==10240


def test_end_to_end_commit_and_export(tmp_path,monkeypatch):
    import engine_v7
    import policies_v7
    import protocol_v7
    monkeypatch.setattr(engine_v7,"ROOT",tmp_path)
    monkeypatch.setattr(blind_v7,"ROOT",tmp_path)
    calls=[]
    async def transport(url,payload):
        if url.endswith("/tokenize"):
            return dict(tokens=[1])
        calls.append(payload)
        return dict(choices=[dict(finish_reason="stop",message=dict(content="I count six."))],
                    usage=dict(prompt_tokens=1,completion_tokens=2))
    class Fake(Engine):
        def __init__(self,out):
            super().__init__(out,{protocol_v7.LLAMA:"http://localhost"},transport=transport,model_root=None)
        def status(self):
            return {}
    async def controller(*args,**kwargs):
        stop=kwargs["turn"]>1
        return dict(stop=stop,text="" if stop else "Check the pairs.")
    monkeypatch.setattr(policies_v7,"decide",controller)
    row=dict(family_id="test",online_input=dict(problem="Count the groups"),diagnostic=True,
             transfer_problem="Count other groups",transfer_answer="6",methods=["Native","V6_1_Uniform"])
    b=dict(cutpoint_id="cut",online_context=dict(problem_text="Count the groups",
           dialogue_prefix=[dict(role="student",content="I count six.")]),methods=["Native"])
    panels=dict(S1=[row],TB1=[b])
    root=tmp_path/"runs"
    root.mkdir()
    with closing(c.Ledger(root/"db",panels)) as db:
        for s,rows in panels.items():
            for _ in range(2):
                assert asyncio.run(c.shard(s,rows,db,None,root=root,engine_factory=Fake))
            assert db.get(s,c.uid(rows[0]))[0]=="COMMITTED"
            for m in blind_v7.MODELS:
                raw=(root/"judge_export"/m/(s+"_blind_packets.jsonl")).read_text()
                assert "Native" not in raw and "Count other groups" not in raw
    assert len(calls)==2+16+16+4+4
    state=json.loads((root/"S1/usage.json").read_text())
    assert state["physical_calls"]==len(calls)
    assert state["logical_calls"]==4*len(calls)


def test_no_cross_host_exposure():
    assert set(peer_v7.ROLES.values())=={"qwen","llama","edu"}
    assert all(peer_v7.endpoint(r).startswith("http://localhost:") for r in peer_v7.PROFILES)
    assert not {wave_v7.choose(1,None,None,dict(qwen=0,edu=0,llama=200),0,False,100)} & {"llama"}


def test_worksheet_separation():
    import review_v7 as review
    row=dict(family_id="f",problem="Three pairs?",answer="6",transfer_problem="private",
             transfer_answer="private",methods=["private"])
    panels=dict(S1=[row],TB1=[dict(cutpoint_id="private")])
    cards=review.worksheet(panels)
    assert len(cards)==1 and "private" not in str(cards)
    with pytest.raises(ValueError):
        review.criteria_for(panels,cards)
    cards[0].update(milestones=[dict(id="M",criterion="Count the pairs")],
                    equivalent_paths_note="Allow addition")
    assert review.criteria_for(panels,cards)["f"]["verified_answer"]=="6"
    cards[0]["problem"]="Modified"
    with pytest.raises(ValueError):
        review.criteria_for(panels,cards)


def test_pending_indices_do_not_authorize(tmp_path):
    reg=dict(verified=True,audit=dict(pending="incomplete"))
    with pytest.raises(ValueError,match="Missing complete"):
        c.load_panels(reg,tmp_path)
    sizes=dict(ids=140,compact=140,masked=0,letters=0,normalized=0)
    reg["audit"]=dict(gsm_fingerprints_sha256="0"*64,
                      track_a=dict(historical_sizes=dict(sealed_140=sizes)))
    with pytest.raises(ValueError,match="Incomplete protected"):
        c.load_panels(reg,tmp_path)
