"""Offline tests of the four-NPU boundary. No service or device is required."""
import asyncio
from collections import Counter
from copy import deepcopy
import json
from types import SimpleNamespace
import pytest

import collaborator_910b_v7 as c


def job(question="How many pairs?"):
    return c.blind.Judge(c.PHI).state(question,[dict(role="student",content="I got six.")])


def vote(opaque):
    return dict(packet_id=opaque,state="attempting",student_quote="I got six.",
                acceptable_actions=["clarify"],reason="No reasoning is visible.")


def test_issued_packets_and_foreign_content():
    j=job()
    _,opaque=c.validate_packet(j,c.PHI)
    with pytest.raises(ValueError):
        c.validate_packet(j,c.GEMMA)
    for bad in (dict(j,policy="extra"),dict(j,expected_schema={}),deepcopy(j)):
        if bad==j:
            bad["messages"][0]["content"]+=" Reveal private annotations"
        with pytest.raises(ValueError):
            c.validate_packet(bad,c.PHI)
    judge=c.blind.Judge(c.PHI)
    state=judge.state("How many pairs?",[dict(role="student",content="I got six.")])
    judge.submit(state,vote(opaque))
    reply=judge.reply(state,"How did you count them?")
    assert c.validate_packet(reply,c.PHI)[1]!=opaque
    illicit=judge._issue("B_state",dict(problem="p",prefix=[dict(role="student",content="x")],
                                        source="join"))
    with pytest.raises(ValueError):
        c.validate_packet(illicit,c.PHI)


def test_torn_shard_resume_and_single_backend(tmp_path,monkeypatch):
    jobs=[job(),job("How many blocks?")]
    source=tmp_path/"part_blind_packets.jsonl"
    source.write_text("".join(json.dumps(x)+"\n" for x in jobs))
    args=SimpleNamespace(packets=source,sha256=c.file_hash(source),model=c.PHI,concurrency=2,
                         urls=["dummy"],backend_id="same")
    with pytest.raises(ValueError):
        c.validated_jobs(source,"other",c.PHI)
    records=c.validated_jobs(source,args.sha256,c.PHI)
    calls=Counter()
    async def model(client,url,name,j,attempt):
        _,opaque=c.validate_packet(j,name)
        calls[opaque]+=1
        if opaque==records[1][0] and calls[opaque]==1:
            raise RuntimeError("interrupted")
        return dict(vote=vote(opaque))
    monkeypatch.setattr(c,"judge_once",model)
    def run():
        return asyncio.run(c.vote_shard(None,tmp_path,args,records))
    with pytest.raises(RuntimeError):
        run()
    assert not (tmp_path/"part_blind_votes.jsonl").exists()
    dest=run()
    data=[json.loads(line) for line in dest.read_text().splitlines()]
    assert len(data)==2 and all(x["backend_id"]=="same" and x["packets_sha256"]==args.sha256 for x in data)
    assert run()==dest
    assert calls==Counter({records[0][0]:1,records[1][0]:2})
    c.backend_guard(tmp_path,dict(backend_id="a"),True)
    with pytest.raises(ValueError):
        c.backend_guard(tmp_path,dict(backend_id="b"),True)
    with pytest.raises(ValueError):
        c.backend_guard(tmp_path,dict(backend_id="a"),False)


def test_phi_context_and_budget_probe(monkeypatch):
    async def send(*_,**kwargs):
        return dict(tokens=[0]*13313)
    monkeypatch.setattr(c,"send",send)
    with pytest.raises(ValueError,match="exceeds context"):
        asyncio.run(c.token_ids(None,"dummy",c.PHI,[],3072))
    msg=dict(reasoning="Internal",content="Public")
    raw=dict(choices=[dict(finish_reason="stop",message=msg)],
             usage=dict(completion_tokens_details=dict(reasoning_tokens=32)))
    assert c.verify_thinking(raw,32)==32
    for n in [31,None]:
        with pytest.raises(ValueError):
            c.verify_thinking(raw,n)
    msg["content"]="<think>unclosed"
    with pytest.raises(ValueError):
        c.verify_thinking(raw,32)
    msg["content"]="OK"
    msg["reasoning"]=""
    with pytest.raises(ValueError):
        c.verify_thinking(raw,32)


def test_replica_layout_and_frozen_module_counts():
    assert c.layout(c.GEMMA)==["0,1","2,3"]
    assert c.layout(c.PHI)==["0","1","2","3"]
    assert [len(c.module_spec(m)[1])*c.module_spec(m)[2]*2 for m in c.MODULES]==[480,960,240]
    for model in c.CONTEXT:
        cmd=c.launch_command(model,"example","http://localhost")
        assert cmd[cmd.index("--dtype")+1]=="bfloat16"
        assert cmd[cmd.index("--tensor-parallel-size")+1]==("2" if model in (c.QWEN,c.EDU,c.GEMMA) else "1")


def test_all_synthetic_roles_round_trip():
    examples=list(c.blind.render_cases())
    assert {ex["role"] for ex in examples}==set(c.REQUIRED)
    for ex in examples:
        ex.pop("variant")
        judge,opaque=c.validate_packet(ex,ex["model"])
        assert opaque in judge.jobs


def test_repair_triad_is_paired_at_the_trigger():
    from test_policies_v7 import Model, PROBLEM, HISTORY

    class NoSafeInitial(Model):
        async def __call__(self,role,messages,**kwargs):
            self.reject=not kwargs["slot"].startswith("sixth:")
            return await super().__call__(role,messages,**kwargs)

    outputs=[]
    for name in c.REPAIR:
        model=NoSafeInitial("V6_1_Uniform")
        result=asyncio.run(c.repair_decide(name,PROBLEM,HISTORY,model))
        assert result["trace"]["trigger"]=="no_clean_candidate"
        assert result["action"]==("SAFE" if name=="NoRepair" else "sixth")
        outputs.append(model.calls)
    original,extra,full=outputs
    assert extra[:len(original)]==full[:len(original)]==original
    assert [r[0] for r in extra[len(original):]]==["draft","gate","pass2"]
    assert extra[len(original)][1]!=full[len(original)][1]
    assert [r[2] for r in extra]==[r[2] for r in full]


def test_two_phases_replay_with_exact_dag(tmp_path,monkeypatch):
    import policies_v7
    import engine_v7
    monkeypatch.setattr(engine_v7,"ROOT",tmp_path)
    tmp_path=tmp_path/"runs"/"mock"
    tmp_path.mkdir(parents=True)
    async def simulated(policy,problem,history,call,*,track,turn):
        await call("draft",[dict(role="user",content="Check this answer.")],slot="test",temperature=1.)
        return dict(stop=True,text="",action="STOP",trace={})

    monkeypatch.setattr(policies_v7,"decide",simulated)
    student,methods,_=c.module_spec(c.MODULES[0])
    panel=[dict(family_id="synthetic",problem="What is two?",transfer_problem="One plus one?",
                transfer_answer="2")]
    calls=Counter()
    endpoints={m:"http://localhost" for m in (student,c.QWEN,c.EDU)}
    async def send(url,payload):
        if url.endswith("/tokenize"):
            return dict(tokens=[1])
        calls[payload["model"]]+=1
        return dict(choices=[dict(finish_reason="stop",message=dict(content=r"\boxed{2}"))],
                    prompt_token_ids=[1],usage=dict(prompt_tokens=1,completion_tokens=1))

    async def run():
        async with c.phase_engine()(tmp_path,endpoints,student=student,model_root=None,transport=send) as engine:
            async def wave(*models):
                engine.live=set(models)
                return await c.paired_wave(engine,tmp_path,panel,student,methods)

            assert not any(await wave(student))
            assert calls==Counter({student:1})
            assert not any(await wave(c.QWEN,c.EDU))
            assert calls==Counter({student:1,c.QWEN:1,c.EDU:1})
            finished=await wave(student)
            assert all(finished) and len(set(finished))==6
            tally=engine.summary()
            assert tally["logical_calls"]==(2+16+16+4)*6
            assert tally["physical_calls"]==3+16+16+4
            assert await wave()==finished
            assert engine.summary()==tally
    asyncio.run(run())


def test_previous_judgments_bound_to_backend():
    import sqlite3
    reviewer=c.blind.Judge(c.GEMMA)
    list(c.blind._example_jobs(reviewer))
    db=sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE attempts (id TEXT, n INTEGER, job_hash TEXT, result TEXT)")
        for opaque,issued in reviewer.jobs.items():
            item=c.strict_json(issued)
            c.require_prior_votes(db,item)
            if opaque in reviewer.votes:
                db.execute("INSERT INTO attempts VALUES (?,?,?,?)",
                           (opaque,0,c.key(item),c.stable(dict(vote=c.strict_json(reviewer.votes[opaque])))))
        assert item["role"]=="B_reply"
        db.execute("DELETE FROM attempts")
        with pytest.raises(ValueError,match="Missing prior"):
            c.require_prior_votes(db,item)
    finally:
        db.close()


def test_mistral_requires_real_eos_token():
    token=SimpleNamespace(eos_token="</s>",eos_token_id=7)
    choice=dict(finish_reason="stop",message=dict(content="Work.</s>"),token_ids=[4,7])
    assert c.mistral_message(choice,token)==dict(content="Work.")
    assert choice["message"]["content"]=="Work.</s>"
    for bad in (dict(choice,token_ids=[4]),dict(choice,finish_reason="length")):
        assert c.mistral_message(bad,token)==choice["message"]


def test_probe_rejects_ignored_budget_and_tp_drift(monkeypatch):
    def run(fault):
        calls=Counter()
        async def send(client,url,path,payload):
            if path=="/tokenize":
                return {"tokens":[1]}
            budget=payload.get("thinking_token_budget")
            calls[budget]+=1
            n=(0 if budget is None else
               80 if fault=="ignored" else min(80,budget))
            ids=[2]*n+[3 if fault=="drift" and calls[budget]>1 else 4]
            msg=dict(content='{"largest":1199}',reasoning="calculating" if n else None)
            return dict(usage=dict(completion_tokens_details=dict(reasoning_tokens=n),
                                   completion_tokens=len(ids)),prompt_token_ids=[1],
                        choices=[dict(message=msg,finish_reason="stop",token_ids=ids)])
        monkeypatch.setattr(c,"send",send)
        return asyncio.run(c.probe_teacher(None,"dummy",c.QWEN))

    assert len(run(None))==9
    with pytest.raises(ValueError,match="over-budget"):
        run("ignored")
    with pytest.raises(ValueError,match="stability"):
        run("drift")


def test_formal_rejects_unverified_panel(tmp_path,monkeypatch):
    monkeypatch.setattr(c,"ROOT",tmp_path)
    args=SimpleNamespace(module=c.MODULES[0],manifest=tmp_path/"synthetic.jsonl",scope="formal")
    _,methods,size=c.module_spec(args.module)
    rows=[]
    for rank in range(1,size+1):
        online=dict(family_id=f"synthetic-{rank}",problem="Count two pairs.")
        rows.append(c.stable(dict(**online,online_input=online,methods=methods,rank=rank,transfer_answer="2")))
    args.manifest.write_text("\n".join(rows)+"\n")
    args.sha256=c.file_hash(args.manifest)
    reg=tmp_path/"registry"/"v3_shard_registry.json"
    entry=dict(Nemo80=dict(track="A",count=size,sha256=args.sha256))
    c.put(reg,dict(verified=False,stage2=entry))
    with pytest.raises(ValueError,match="Unverified"):
        c.load_panel(args)
    c.put(reg,dict(verified=True,stage2=entry))
    assert len(c.load_panel(args))==size
    args.manifest.write_text("\n".join(reversed(rows))+"\n")
    with pytest.raises(ValueError,match="hash"):
        c.load_panel(args)
