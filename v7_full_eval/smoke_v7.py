"""Two real development prefixes, one full tutor decision each, no formal data."""
import asyncio
import hashlib
import json
import os
import random
import time
from v4_multiturn.storage import seed_for
from v4_multiturn.state import OnlineStateView
from protocol_v7 import QWEN, EDU, STUDENT, prompts
from policies_v7 import decide
from wave_v7 import WaveEngine
from peer_v7 import RUNS, HERE
from render_prompts_v7 import DATA, rows
from wal_v7 import _unpack


async def smoke():
    os.umask(0o077)
    started = time.monotonic()
    out=RUNS/("smoke-"+str(time.time_ns()))
    out.mkdir()
    print(out.name,flush=True)
    dev=rows(DATA/"track_a/stage0_eye_4.jsonl")
    specs=[(3,"Native",QWEN),(2,"V6_1_Uniform",EDU),(2,"Collapsed_Boundary",EDU)]
    async with WaveEngine(out) as eng:
        await asyncio.gather(eng.switch(0,"llama"),eng.switch(1,"qwen"))
        def bound(i,policy,tutor,view,turn):
            return eng.bind(family=dev[i]["family_id"],history=view.dialogue,policy=policy,
                            track="A",turn=turn,tutor=tutor)
        async def student(i,p,t,v,n):
            msg=await bound(i,p,t,v,n)("student",prompts.student(v),slot="reply" if n else "opening",**STUDENT)
            return v.add("student",str(msg))
        views=await asyncio.gather(*(student(i,p,t,OnlineStateView(dev[i]["problem"]),0) for i,p,t in specs))
        assert views[1] == views[2]
        await asyncio.gather(eng.switch(0,"qwen"),eng.switch(1,"edu"))
        output=await asyncio.gather(*(decide(p,v.problem,v.dialogue,bound(i,p,t,v,1),track="A",turn=1)
                                      for (i,p,t),v in zip(specs,views)))
        trace=[dict(policy=p,opening=v.dialogue,decision=d) for (_,p,_),v,d in zip(specs,views,output)]
        (out/"trace.json").write_text(json.dumps(trace,ensure_ascii=False))
        def shared(d):
            return {(x["role"],x["slot"]):x["key"] for x in d["trace"]["requests"]
                    if x["role"] in ("pass1","draft","gate")}
        assert shared(output[1])==shared(output[2])
        assert sum(r=="draft" for r,s in shared(output[1]))>=5
        assert output[1]["trace"]["joint_mapping"]==output[2]["trace"]["joint_mapping"]
        assert not any(d["stop"] for d in output)
        # Finish with a real student continuation after the service swap.
        replies=await asyncio.gather(*(student(i,p,t,v.add("tutor",d["text"]),1)
                        for (i,p,t),v,d in zip(specs,views,output)))
        for row,v in zip(trace,replies):
            row["dialogue"]=v.dialogue
        (out/"trace.json").write_text(json.dumps(trace,ensure_ascii=False))
        status=eng.status()
        totals=eng.summary()
    physical=[x for x in map(_unpack,(out/"wal.jsonl").open("rb")) if x["kind"]=="physical"]
    drafts=[x for x in physical if x["policy"]=="Native" and x["role"]=="draft"]
    assert drafts and all(x["payload"]["chat_template_kwargs"]["enable_thinking"] and
                          "thinking_token_budget" not in x["payload"] and x["payload"]["max_tokens"]==10240
                          for x in drafts)
    assert any(x["response"]["choices"][0]["message"].get("reasoning") or
               x["response"]["choices"][0]["message"].get("reasoning_content") for x in drafts)
    merged=[json.loads(x["payload"]["messages"][1]["content"]) for x in physical
            if x["policy"]=="Collapsed_Boundary" and x["role"]=="pass2"]
    plain=next(json.loads(x["payload"]["messages"][1]["content"]) for x in physical
               if x["policy"]=="V6_1_Uniform" and x["role"]=="pass2")
    desc=[plain.pop(k) for k in ("missing_prerequisite","active_subgoal","core_milestone")]
    desc=[s for s in desc if s and s.strip()]
    random.Random(seed_for("collapsed_ctx",views[2].observed())).shuffle(desc)
    assert merged and all(m==dict(plain,teaching_context=desc) for m in merged)
    assert totals["transport_errors"]==totals["invalid"]==0 and not status["link_retries"]
    receipt=dict(status=status,passed=True,uncapped_native=True,shared=len(shared(output[1])),
                 physical=totals["physical_calls"],logical=totals["logical_calls"],
                 elapsed=time.monotonic()-started,trace_sha256=hashlib.sha256((out/"trace.json").read_bytes()).hexdigest(),
                 prompts=hashlib.sha256((HERE/"rendered_prompts_v7.md").read_bytes()).hexdigest())
    (out/"receipt.json").write_text(json.dumps(receipt))
    print(json.dumps(receipt),flush=True)


if __name__=="__main__":
    asyncio.run(smoke())
