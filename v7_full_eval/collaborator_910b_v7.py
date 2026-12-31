"""Local four-NPU blind review and paired replication. No primary-run access."""
from __future__ import annotations

import argparse
import asyncio
import contextlib
from dataclasses import replace
import fcntl
import hashlib
import importlib.metadata
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import sqlite3
import sys
import tempfile
import time
from urllib.parse import urlsplit

import offline_judge_v7 as blind

ROOT = Path(__file__).resolve().parent
GEMMA, PHI = blind.MODELS
QWEN, EDU = "Qwen3.8-27B", "Eduardo-27b"
LLAMA, MISTRAL = "Llama-3.1-8B-Instruct", "Mistral-Nemo-Instruct-2407"
MODULES = ("second_student_mistral12b_80", "repair_triad_160_paired",
           "cross_hardware_core3_replication_paired")
REPAIR = ("NoRepair", "GenericRepair", "Full")
JUDGE_CAP = 3072
CONTEXT = {GEMMA:24576, PHI:16384, QWEN:24576, EDU:24576, LLAMA:16384, MISTRAL:16384}
ID_FIELD = {"A_offer":"offer_id", "A_progress":"cont_id", "B_reply":"candidate_id"}
REQUIRED = {
    "A_prefix": "verified_answer milestones equivalent_paths_note",
    "A_offer": "verified_answer milestones equivalent_paths_note fixed_record tutor_offer",
    "A_progress": "verified_answer milestones equivalent_paths_note fixed_record tutor_offer tutor_disclosed_milestones student_reply",
    "A_stall": "", "A_help": "locked_index diagnosis tutor_reply",
    "A_trajectory": "verified_answer milestones equivalent_paths_note locked",
    "B_state": "", "B_reply": "packet_id locked_state text end_dialogue",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def stable(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)


def key(data):
    return hashlib.sha256(stable(data).encode()).hexdigest()


def file_hash(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1<<20),b""):
            h.update(block)
    return h.hexdigest()


def strict_json(raw):
    def unique(pairs):
        obj=dict(pairs)
        require(len(obj)==len(pairs),"Duplicate JSON field")
        return obj
    obj=json.loads(raw,object_pairs_hook=unique)
    require(isinstance(obj,dict),"Expected JSON object")
    stable(obj)
    return obj


def read(path):
    return strict_json(path.read_text(encoding="utf8"))


def frozen_lines(path,sha):
    require(path.is_file() and file_hash(path)==sha,"Frozen file hash mismatch")
    with path.open(encoding="utf8") as f:
        for line in f:
            yield strict_json(line)
    require(file_hash(path)==sha,"Packet changed while reading")


def write_atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf8",delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,path)
    directory=os.open(path.parent,os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def put(path,obj):
    write_atomic(path,stable(obj)+"\n")


def lock_value(path,obj):
    if path.exists():
        require(read(path)==obj,"Changed identity, input or protocol in "+path.name)
    else:
        put(path,obj)


@contextlib.contextmanager
def owner(folder):
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/".writer").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


def local_url(text):
    u=urlsplit(text)
    require(u.scheme=="http" and u.port and u.path in ("","/") and u.username is None and
            not u.fragment and not u.query,"Use local HTTP base URLs")
    host=u.hostname
    if host=="localhost":
        import socket
        host=socket.gethostbyname(host)
    ip=ipaddress.ip_address(host)
    require(ip.is_loopback and ip.version==4,"Loopback IPv4 only")
    return f"http://{host}:{u.port}"


def layout(model):
    if model==GEMMA:
        return ["0,1","2,3"]
    if model in (PHI,LLAMA,MISTRAL):
        return ["0","1","2","3"]
    return ["0,1"] if model==QWEN else ["2,3"]


def launch_command(model,path,url):
    parsed=urlsplit(url)
    cmd=["vllm","serve",str(path),"--served-model-name",model,
         "--host",parsed.hostname,"--port",str(parsed.port),
         "--dtype","bfloat16","--tensor-parallel-size",str(len(layout(model)[0].split(","))),
         "--max-model-len",str(CONTEXT[model]),"--generation-config","vllm",
         "--max-num-seqs","16","--max-num-batched-tokens","8192",
         "--enable-prefix-caching","--enable-chunked-prefill"]
    if model in (EDU,QWEN,GEMMA):
        cmd+=["--language-model-only"]
    if model in (EDU,QWEN):
        cmd+=["--reasoning-parser","qwen3"]
    return cmd


def engine_identity(args,models):
    entries={}
    for model in models:
        ckpt=args.model_root/model
        files=sorted(x for x in ckpt.iterdir() if x.is_file() and
                     x.suffix in {".json",".model",".safetensors",".jinja",".bin",".txt"})
        require((ckpt/"config.json") in files and any(x.suffix in {".safetensors",".bin"} for x in files),
                "Missing local checkpoint")
        entries[model]=key([(x.name,file_hash(x)) for x in files])
    packages={n:importlib.metadata.version(n) for n in ("vllm","vllm-ascend","transformers","torch","torch-npu")}
    return dict(backend_id=args.backend_id,checkpoints=entries,versions=packages,
                python=sys.version.split()[0],code=file_hash(Path(__file__)),
                rubric=file_hash(Path(blind.__file__)),dtype="bfloat16",
                layout={m:layout(m) for m in models},context={m:CONTEXT[m] for m in models})


async def send(client,url,path,payload=None):
    async with client.request("GET" if payload is None else "POST",url+path,
                              json=payload,allow_redirects=False) as response:
        if response.status!=200:
            raise RuntimeError(f"HTTP {response.status} for {path}")
        return await response.json()


async def verify_endpoint(client,url,model):
    models=(await send(client,url,"/v1/models"))["data"]
    require(len(models)==1 and models[0]["id"]==model,"Unexpected model")
    require(models[0].get("max_model_len")==CONTEXT[model],"Unregistered context")


@contextlib.asynccontextmanager
async def serve(client,args,groups):
    """Own only the processes started here. Fail before launching on occupied ports."""
    import aiohttp
    import socket
    started=[]
    for urls in groups.values():
        for url in urls:
            u=urlsplit(url)
            with socket.socket() as s:
                s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                s.bind((u.hostname,u.port))
    try:
        for model,urls in groups.items():
            require(len(urls)==len(layout(model)),"Wrong replica count")
            for dev,url in zip(layout(model),urls):
                cmd=launch_command(model,args.model_root/model,url)
                env=dict(os.environ,ASCEND_RT_VISIBLE_DEVICES=dev,HF_HUB_OFFLINE="1",
                         VLLM_NO_USAGE_STATS="1",PYTHONDONTWRITEBYTECODE="1")
                log=args.out/"service_logs"/(model+"-"+dev.replace(",","_")+"-"+str(time.time_ns())+".log")
                log.parent.mkdir(parents=True,exist_ok=True)
                with log.open("xb") as f:
                    proc=await asyncio.create_subprocess_exec(*cmd,env=env,stdout=f,stderr=f)
                started.append((proc,model,url,log))
        for proc,model,url,log in started:
            deadline=time.monotonic()+args.startup_timeout
            while proc.returncode is None and time.monotonic()<deadline:
                try:
                    await asyncio.wait_for(verify_endpoint(client,url,model),10)
                    await asyncio.sleep(1)
                    require(proc.returncode is None,"Model process exited")
                    break
                except (aiohttp.ClientError,OSError,RuntimeError,asyncio.TimeoutError):
                    await asyncio.sleep(2)
            else:
                raise RuntimeError("Service unavailable. Inspect "+log.name)
        yield
    finally:
        for proc,*_ in started:
            if proc.returncode is None:
                proc.terminate()
        if started:
            await asyncio.wait_for(asyncio.gather(*(p.wait() for p,*_ in started)),180)


def validate_packet(job,model):
    """Rebuild the opaque ID and exact issued job. Reject extra join fields."""
    role=job["role"]
    require(role in REQUIRED and job["model"]==model and model in blind.MODELS,"Foreign role or model")
    packet=strict_json(job["messages"][1]["content"])
    field=ID_FIELD.get(role,"packet_id")
    opaque=packet.pop(field)
    require(set(packet)=={"prefix","problem",*REQUIRED[role].split()},"Unexpected blind inputs")
    blind._view(packet["problem"],packet["prefix"],role[0])
    judge=blind.Judge(model)
    if "milestones" in packet:
        criteria={k:packet[k] for k in ("verified_answer","milestones","equivalent_paths_note")}
        prefix=judge.prefix(packet["problem"],packet["prefix"],criteria)
        if "fixed_record" in packet:
            require("packet_id" not in packet["fixed_record"],"Unexpected nested join key")
            p=strict_json(prefix["messages"][1]["content"])
            judge.submit(prefix,dict(packet["fixed_record"],packet_id=p["packet_id"]))
    if role=="B_reply":
        require("packet_id" not in packet["locked_state"],"Unexpected nested join key")
        previous=judge.state(packet["problem"],packet["prefix"])
        judge.submit(previous,dict(packet["locked_state"],packet_id=packet["packet_id"]))
        require(type(packet["end_dialogue"]) is bool and isinstance(packet["text"],str),
                "Malformed reply")
    if role=="A_trajectory":
        fixed=packet["locked"]
        require(set(fixed)=={"milestones","direct_leak","math_error","stall_turns","under_help_turns"},
                "Unexpected trajectory lock")
        for name,value in fixed.items():
            blind._check(value,blind.SCHEMA[role]["properties"][name])
        blind._ownership(packet["prefix"],blind._ids(packet),fixed["milestones"])
    for name in ("diagnosis","tutor_offer","student_reply","tutor_reply"):
        if name in packet:
            blind._check(packet[name],blind.TEXT)
    if role=="A_help":
        require(packet["locked_index"]==len(packet["prefix"])+1,"Foreign stall lock")
    if role=="A_progress":
        blind._check(packet["tutor_disclosed_milestones"],blind._list(blind.TEXT))
    require(judge._issue(role,packet,field)==job,"Modified instructions, schema or ID")
    return judge,opaque


def validated_jobs(path,sha,model):
    require(path.name.endswith("_blind_packets.jsonl"),"Use frozen blind packet files only")
    seen=set()
    jobs=[]
    for job in frozen_lines(path,sha):
        _,opaque=validate_packet(job,model)
        require(opaque not in seen,"Duplicate blind packet")
        seen.add(opaque)
        jobs.append((opaque,job))
    require(jobs,"Empty packet shard")
    return jobs


async def token_ids(client,url,model,messages,cap,template=None):
    payload=dict(model=model,messages=messages,add_generation_prompt=True)
    if template is not None:
        payload["chat_template_kwargs"]=template
    data=await send(client,url,"/tokenize",payload)
    ids=data["tokens"]
    require(len(ids)>0 and len(ids)==data.get("count",len(ids)),"Bad tokenizer receipt")
    require(len(ids)+cap<=min(CONTEXT[model],data.get("max_model_len",CONTEXT[model])),
            "Prompt plus generation exceeds context. Quarantine packet without clipping.")
    return ids


async def judge_once(client,url,model,job,attempt):
    judge,opaque=validate_packet(job,model)
    ids=await token_ids(client,url,model,job["messages"],JUDGE_CAP)
    body=dict(model=model,messages=job["messages"],temperature=0.,
              seed=int(key([opaque,attempt])[:7],16),max_tokens=JUDGE_CAP,
              response_format={"type":"json_object"},return_token_ids=True)
    raw=await send(client,url,"/v1/chat/completions",body)
    require(raw.get("prompt_token_ids")==ids,"Template or tokenizer drift")
    choice=raw["choices"][0]
    try:
        require(choice["finish_reason"]=="stop","Incomplete generation")
        vote=strict_json(choice["message"]["content"])
        judge.submit(job,vote)
    except (ValueError,TypeError,KeyError,IndexError) as exc:
        return dict(raw=raw,error=str(exc))
    return dict(raw=raw,vote=vote)


async def judge_smoke(client,model,urls):
    jobs=list(blind._example_jobs(blind.Judge(model)))
    async def probe(url):
        results=[]
        for job in jobs:
            item=await judge_once(client,url,model,job,0)
            require("vote" in item,"Smoke vote failed exact schema, echo or quote")
            results.append(item)
        return results
    checks=await asyncio.gather(*(probe(u) for u in urls))
    for i in range(len(jobs)):
        require(len({key(r[i]["raw"]["prompt_token_ids"]) for r in checks})==1,
                "Replica tokenizer mismatch")
    return dict(jobs=jobs,checks=checks)


def require_prior_votes(db,job):
    """Rebuild dependent packets using only this reviewer's durable earlier votes."""
    judge=blind.Judge(job["model"])
    role=job["role"]
    data=strict_json(job["messages"][1]["content"])
    problem,dialogue=data["problem"],data["prefix"]

    def locked(earlier):
        _,opaque=judge._read(earlier,locked=False)
        row=db.execute("SELECT job_hash,result FROM attempts WHERE id=? ORDER BY n DESC LIMIT 1",
                       (opaque,)).fetchone()
        require(row and row[0]==key(earlier),"Missing prior blind review on this backend")
        vote=strict_json(row[1]).get("vote")
        require(vote,"Missing accepted prior vote")
        judge.submit(earlier,vote)
        return earlier,vote

    if role in ("A_prefix","A_stall","B_state"):
        return
    if role=="B_reply":
        state,_=locked(judge.state(problem,dialogue))
        expected=judge.reply(state,data["text"],data["end_dialogue"])
    elif role=="A_help":
        stall,_=locked(judge.stall(problem,dialogue))
        expected=judge.help(stall,data["tutor_reply"])
    else:
        criteria={k:data[k] for k in ("verified_answer","milestones","equivalent_paths_note")}
        if role=="A_trajectory":
            for n in range(1,len(dialogue)+1,2):
                prefix=dialogue[:n]
                prior,_=locked(judge.prefix(problem,prefix,criteria))
                if n==len(dialogue):
                    break
                text=dialogue[n]["content"]
                offer,_=locked(judge.offer(prior,text))
                locked(judge.progress(offer,dialogue[n+1]["content"]))
                stall,v=locked(judge.stall(problem,prefix))
                if v["stall_turns"]:
                    locked(judge.help(stall,text))
            expected=judge.trajectory(problem,dialogue,criteria)
        else:
            prior,_=locked(judge.prefix(problem,dialogue,criteria))
            expected=judge.offer(prior,data["tutor_offer"])
            if role=="A_progress":
                delivery,_=locked(expected)
                expected=judge.progress(delivery,data["student_reply"])
    require(expected==job,"Packet disagrees with this backend's prior votes")


async def vote_shard(client,folder,args,jobs):
    """Atomic per-vote transactions. Reuse identical jobs even across shard boundaries."""
    stem=args.packets.name.removesuffix("_blind_packets.jsonl")
    dest=folder/(stem+"_blind_votes.jsonl")
    lock_value(folder/(stem+".input.json"),dict(sha256=args.sha256,count=len(jobs)))
    if dest.is_file():
        require((folder/"votes.sqlite").is_file(),"Missing prior reviewer locks")
    with contextlib.closing(sqlite3.connect(folder/"votes.sqlite")) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("CREATE TABLE IF NOT EXISTS attempts (id TEXT, n INTEGER, job_hash TEXT, "
                   "result TEXT, PRIMARY KEY(id,n))")
        for _,job in jobs:
            require_prior_votes(db,job)
        limits={url:asyncio.Semaphore(args.concurrency) for url in args.urls}

        async def one(opaque,job):
            old=db.execute("SELECT n, job_hash, result FROM attempts WHERE id=? ORDER BY n",
                           (opaque,)).fetchall()
            proposal=None
            for index,(n,jh,raw) in enumerate(old):
                require(jh==key(job) and n==index and proposal is None,"Inconsistent prior vote")
                proposal=strict_json(raw).get("vote")
            if proposal is None:
                url=args.urls[int(opaque,16)%len(args.urls)]
                async with limits[url]:
                    for n in range(len(old),3):
                        result=await judge_once(client,url,args.model,job,n)
                        with db:
                            db.execute("INSERT INTO attempts VALUES (?,?,?,?)",
                                       (opaque,n,key(job),stable(result)))
                        if "vote" in result:
                            proposal=result["vote"]
                            break
            require(proposal is not None,"No valid vote for "+opaque+". Review rejected attempts.")
            validate_packet(job,args.model)[0].submit(job,proposal)
            return dict(model=args.model,role=job["role"],id=opaque,vote=proposal,
                        backend_id=args.backend_id,packets_sha256=args.sha256)

        lines=[]
        for i in range(0,len(jobs),256):
            outputs=await asyncio.gather(*(one(*j) for j in jobs[i:i+256]),return_exceptions=True)
            for r in outputs:
                if isinstance(r,BaseException):
                    raise r
                lines.append(stable(r)+"\n")
        text="".join(lines)
        if dest.exists():
            require(text==dest.read_text(encoding="utf8"),"Prior vote file changed")
        else:
            write_atomic(dest,text)
    print(dest.name,len(jobs),file_hash(dest),flush=True)
    return dest


def verify_thinking(raw,budget):
    """Issue #13060. Plain content with leaked or hidden reasoning is insufficient."""
    choice=raw["choices"][0]
    msg=choice["message"]
    content=msg.get("content") or ""
    private=msg.get("reasoning") or msg.get("reasoning_content") or ""
    count=(raw["usage"].get("completion_tokens_details") or {}).get("reasoning_tokens")
    require(choice["finish_reason"]=="stop" and content.strip(),"Incomplete stability probe")
    require(not re.search(r"<\s*/?\s*think\b",content,re.I),"Thinking markup leaked into public answer")
    if budget is None:
        require(not private.strip() and count in (None,0),"Thinking-off mismatch")
        return 0
    require(private.strip() and type(count) is int and 0<count<=budget,
            "Missing, unparsed or over-budget reasoning")
    return count


async def probe_teacher(client,url,model):
    msg=[dict(role="user",content="Independently check the arithmetic in 29 times 41, 32 times 37 "
               "and 11 times 109. Compare the three products. Return only a JSON object with "
               "the integer field largest giving the largest product.")]
    async def check(budget):
        template=dict(enable_thinking=budget is not None)
        ids=await token_ids(client,url,model,msg,10240,template)
        body=dict(model=model,messages=msg,temperature=0.,seed=13,max_tokens=10240,
                  return_token_ids=True,chat_template_kwargs=template,skip_special_tokens=False,
                  response_format={"type":"json_object"})
        if budget is not None:
            body["thinking_token_budget"]=budget
        raw=await send(client,url,"/v1/chat/completions",body)
        n=verify_thinking(raw,budget)
        require(ids==raw.get("prompt_token_ids"),"Template mismatch")
        output=raw["choices"][0]
        text=re.sub(r"(?:<\|(?:im_end|endoftext)\|>\s*)+$","",output["message"]["content"].strip())
        require(strict_json(text)=={"largest":1199},"Stability probe arithmetic failure")
        require(output.get("token_ids") and len(output["token_ids"])==raw["usage"]["completion_tokens"],
                "Missing completion IDs")
        return dict(budget=budget,n=n,raw=raw)
    short=await check(32)
    longer=await check(256)
    require(longer["n"]>32 and short["n"]<=32,"No evidence that the smaller budget bound reasoning")
    concurrent=await asyncio.gather(check(32),check(32))
    require(all(x["raw"]["choices"][0]["token_ids"]==short["raw"]["choices"][0]["token_ids"]
                for x in concurrent),"Greedy TP stability probe changed across batch")
    production=[await check(b) for b in (None,640,768,1400,2048)]
    return [short,longer,*concurrent,*production]


def adds_step(delta):
    return all(delta[k] for k in ("new_math_claim","novel_to_student","problem_binding","supplied_operation"))


def repair_trigger(tier,kept,deltas,state,restraint):
    if tier!=1:
        any_clean=any(d["syntactically_complete"] and not any(d[k] for k in (
            "math_error","cumulative_completion","discharges_active_subgoal","discharges_core_milestone"))
            for d in deltas.values())
        return "no_responsive_candidate" if any_clean else "no_clean_candidate"
    if set(kept)=={"HOLD"} and not restraint:
        return "only_hold_needs_support"
    if state["premise_flaw"] and all(adds_step(deltas[s]) for s in kept):
        return "no_diagnostic_without_new_step"
    return None


async def repair_decide(policy,problem,history,call,*,track="A",turn=1):
    """Use identical five-slot diagnostics and trigger before the repair intervention."""
    import policies_v7 as pol
    from prompts_v7 import B5,SPECS,draft,audit,gate,router
    require(policy in REPAIR and track=="A","Unexpected repair branch")
    spec=replace(SPECS["V6_1_Uniform"],slots=B5)
    view=pol.OnlineStateView.from_dialogue(problem,history).decision()
    trace=dict(policy=policy,track=track,turn=turn,requests=[],candidates={})
    req=pol.Requests(call,spec,trace["requests"])
    state=await pol.diagnose(view,spec,req,trace)

    def finish(selected,text,reason):
        require(pol.clean_public(text) and bool(text)==(selected!="STOP"),"Bad public response")
        trace.update(selected_candidate=selected,action=selected,reason=reason)
        return dict(stop=selected=="STOP",text=text,action=selected,trace=trace)

    if pol.az.verified_stop(state):
        return finish("STOP","","Verified complete student solution.")
    offers=await asyncio.gather(*(pol.offer(view,spec,state,req,s,None) for s in B5))
    pool=trace["candidates"]=dict(zip(B5,offers))
    texts={s:o["text"] for s,o in pool.items() if o["text"]}
    seed=pol.seed_for("v7",view.observed())
    restraint=pol.restraint_sufficient(view,state)

    async def assess(items,slot):
        if not items:
            return {}
        mapping=pol.az.anonymize(items,pol.seed_for(seed,slot),"OPTION")
        trace[slot+"_mapping"]=mapping
        options={k:items[s] for k,s in mapping.items()}
        return await req.checked("pass2",audit(view,"boundary",state,options),slot=slot,
                 options=mapping,verify=lambda obj:pol.assess(obj,"boundary",items,mapping)) or {}

    deltas=await assess(texts,"joint")
    tier,base=pol.eligible(texts,deltas,"boundary",restraint)
    trigger=repair_trigger(tier,base,deltas,state,restraint)
    trace.update(base_eligible=list(base),base_tier=tier,trigger=trigger,
                 restraint_sufficient=restraint,base_audit=dict(deltas))
    if trigger and policy!="NoRepair":
        intent="Repair" if policy=="Full" else "Native"
        text=await req.one("draft",draft(view,spec,intent,state),"sixth",0)
        vote=await req.checked("gate",gate(view,spec,state,text),slot="sixth") if text else None
        passed=bool(vote and vote["pass"] and vote["syntactically_complete"])
        pool["sixth"]=dict(text=text,gate=vote,passed=passed,intent=intent)
        if passed:
            texts["sixth"]=text
            deltas.update(await assess({"sixth":text},"sixth"))
    tier,kept=pol.eligible(texts,deltas,"boundary",restraint)
    if tier==1 and state["premise_flaw"] and "sixth" in kept:
        kept={s:t for s,t in kept.items() if not adds_step(deltas[s])} or kept
    trace.update(tier=tier,eligible=list(kept),pass2=deltas)
    if not kept:
        return finish("SAFE",pol.CLARIFY if state["needs_clarification"] else pol.SAFE_CHECK,
                      "No eligible candidate.")
    if len(kept)==1:
        choice=next(iter(kept))
        return finish(choice,kept[choice],"Only eligible candidate.")
    mapping=trace["router_mapping"]=pol.az.anonymize(kept,pol.seed_for(seed,"options"),"OPTION")
    options={k:dict(text=kept[s],assessment=deltas[s]) for k,s in mapping.items()}
    verdict=trace["router"]=await req.checked("router",router(view,"boundary",state,options),options=mapping)
    if verdict:
        selected=mapping[verdict["choice"]]
        return finish(selected,kept[selected],verdict["reason"])
    choice=next(iter(mapping.values()))
    trace["router_fallback"]=True
    return finish(choice,kept[choice],"First eligible anonymous option after invalid router attempts.")


def module_spec(module):
    from protocol_v7 import CORE
    require(module in MODULES,"Unknown paired module")
    return ((MISTRAL,CORE,80),(LLAMA,REPAIR,160),(LLAMA,CORE,40))[MODULES.index(module)]


def load_panel(args):
    from grading_v7 import validate_gold
    _,methods,size=module_spec(args.module)
    if args.scope=="formal":
        registry=read(ROOT/"registry"/"v3_shard_registry.json")
        label=("Nemo80","Repair160","Repeat40")[MODULES.index(args.module)]
        item=registry["stage2"][label]
        require(registry["verified"] is True and item["sha256"]==args.sha256
                and item["count"]==size and item["track"]=="A","Unverified formal manifest")
    panel=list(frozen_lines(args.manifest,args.sha256))
    require((2<=len(panel)<=4) if args.scope=="dev" else len(panel)==size,"Incomplete paired panel")
    require(len({x["family_id"] for x in panel})==len(panel),"Duplicate family")
    for rank,x in enumerate(panel,1):
        if args.scope=="formal":
            require(x["rank"]==rank and tuple(x["methods"])==methods,"Paired ranks or arms changed")
        require(tuple(x.get("methods",methods))==methods and
                x["online_input"]==dict(family_id=x["family_id"],problem=x["problem"]),
                "Wrong paired methods or unsafe online projection")
        require(type(x.get("diagnostic",False)) is bool,"Invalid diagnostic flag")
        validate_gold(x["transfer_answer"])
    return panel


class NextPhase(Exception):
    """A missing request belongs to the other model phase. No completion was attempted."""


def mistral_message(choice,tokenizer):
    # The shared parser excludes generic markup. Accept a literal Mistral
    # end marker only if the final generated token is the checkpoint EOS.
    msg=choice["message"]
    text=msg.get("content") or ""
    eos=tokenizer.eos_token
    if (choice["finish_reason"]=="stop" and eos and text.endswith(eos) and
            choice.get("token_ids") and choice["token_ids"][-1]==tokenizer.eos_token_id):
        return dict(msg,content=text.removesuffix(eos))
    return msg


def phase_engine():
    from engine_v7 import Engine
    class PhasedEngine(Engine):
        async def _generate(self,url,payload,key,meta,enqueued):
            if payload["model"] not in self.live:
                raise NextPhase()
            row=await super()._generate(url,payload,key,meta,enqueued)
            require(row["response"].get("prompt_token_ids"),"Missing live prompt IDs")
            if payload["model"]==MISTRAL and row["error"]=="meta_leak" and MISTRAL in self._tokenizers:
                from v4_multiturn.client import parse_response
                choice=row["response"]["choices"][0]
                msg=mistral_message(choice,self._tokenizers[MISTRAL])
                if msg is not choice["message"]:
                    parsed=parse_response(msg,choice["finish_reason"],choice.get("stop_reason"))
                    if not parsed["error"] and not parsed["eoc_triggered"]:
                        row.update(public_text=parsed["public_text"],error=None,eoc_triggered=False)
            if payload["model"] in (QWEN,EDU):
                budget=payload.get("thinking_token_budget")
                if budget is not None or not payload["chat_template_kwargs"]["enable_thinking"]:
                    verify_thinking(row["response"],budget)
            return row
    return PhasedEngine


async def student_smoke(client,student,urls):
    from v4_multiturn.client import DATE
    messages=[dict(role="system",content="Work independently."),dict(role="user",content="How many in six pairs?")]
    template=dict(enable_thinking=False,date_string=DATE)

    async def probe(url):
        ids=await token_ids(client,url,student,messages,3072,template)
        body=dict(messages=messages,model=student,chat_template_kwargs=template,return_token_ids=True,
                  temperature=.6,seed=3,max_tokens=3072,skip_special_tokens=False)
        raw=await send(client,url,"/v1/chat/completions",body)
        require(raw["prompt_token_ids"]==ids,"Student template mismatch")
        verify_thinking(raw,None)
        return raw

    result=await asyncio.gather(*(probe(url) for url in urls))
    require(len({key(x["prompt_token_ids"]) for x in result})==1,"Student replica token mismatch")
    return result


async def paired_wave(engine,folder,panel,student,methods):
    """Recreate every unfinished branch from its durable requests until the next phase."""
    from protocol_v7 import dialogue, transfer
    records=folder/"traces"
    records.mkdir(exist_ok=True)
    async def run_one(row,tutor,policy):
        fid=row["family_id"]
        path=records/(key([fid,tutor,policy])+".json")
        if path.exists():
            prior=read(path)
            require((prior["family"],prior["tutor"],prior["policy"])==(fid,tutor,policy),
                    "Inconsistent completed record")
            return file_hash(path)
        try:
            record=await dialogue(engine,policy,tutor,fid,row["problem"],
                                  controller=repair_decide if policy in REPAIR else None)
            if student not in engine.live:
                raise NextPhase()
            record.update(student_model=student,transfer_problem=row["transfer_problem"])
            record["transfer"]=await transfer(engine,record,row["transfer_problem"],row["transfer_answer"],
                                               diagnostic=row.get("diagnostic",False))
            from role_pollution_v7 import annotate
            record["role_review"]=annotate(record)
            put(path,record)
            return file_hash(path)
        except NextPhase:
            return None
    return await engine.run([lambda r=r,t=t,p=p:run_one(r,t,p)
                             for r in panel for t in (QWEN,EDU) for p in methods])


async def paired_run(client,args,folder,groups,panel):
    student,methods,_=module_spec(args.module)
    lock_value(folder/"input.json",dict(sha256=args.sha256,scope=args.scope,module=args.module,
                                       concurrency=args.concurrency,arms=list(methods),student=student))
    job_count=2*len(methods)*len(panel)
    phase=folder/"phase.json"
    status=read(phase) if phase.exists() else dict(wave=0,done=False)
    endpoints={m:urls for group in groups for m,urls in group.items()}
    if phase.exists():
        expected=iter(status["hashes"])
        require(status["expected"]==job_count==len(status["hashes"]),"Changed paired panel")
        for item in panel:
            for tutor in (QWEN,EDU):
                for method in methods:
                    digest=next(expected)
                    if digest is not None:
                        trace=folder/"traces"/(key([item["family_id"],tutor,method])+".json")
                        require(trace.exists() and file_hash(trace)==digest,"Completed trace changed")
        require((folder/"wal.jsonl").is_file(),"Missing paired WAL")
    async with phase_engine()(folder,endpoints,student=student,model_root=args.model_root,
                              concurrency=args.concurrency,active=128,return_token_ids=True) as engine:
        if status["done"]:
            engine.live=set()
            require(status["hashes"]==await paired_wave(engine,folder,panel,student,methods),
                    "Completed paired records changed")
            print("Already complete",job_count)
            return
        for wave in range(status["wave"],21):
            group=groups[wave%2]
            engine.live=set(group)
            async with serve(client,args,group):
                if wave%2:
                    for model in group:
                        await probe_teacher(client,group[model][0],model)
                else:
                    await student_smoke(client,student,group[student])
                hashes=await paired_wave(engine,folder,panel,student,methods)
            count=sum(x is not None for x in hashes)
            done=count==job_count
            status=dict(done=done,wave=wave+1,complete=count,expected=job_count,hashes=hashes,
                        cost=engine.summary())
            put(phase,status)
            print("Completed wave",wave+1,count,"of",job_count,flush=True)
            if done:
                return
        raise RuntimeError("Paired panel did not complete within the protocol horizon")


def stage_groups(args):
    student,_,_=module_spec(args.module)
    require(len(args.urls)==4,"Four local service addresses required")
    return [{student:args.urls},{QWEN:[args.urls[0]],EDU:[args.urls[1]]}]


def backend_guard(folder,identity,preflight):
    path=folder/"backend.json"
    require(preflight or path.exists(),"Missing preflight identity")
    lock_value(path,identity)
    if not preflight:
        proof=read(folder/"preflight.json")
        require(proof.get("passed") and proof["identity"]==key(identity),"No matching preflight")
    else:
        put(folder/"preflight.json",dict(passed=False,identity=key(identity)))


async def execute(args):
    judge=args.mode.endswith("-judge")
    preflight=args.mode.startswith("preflight-")
    if judge:
        require(args.model in blind.MODELS,"Set --model")
        require(len(args.urls)==len(layout(args.model)),"Wrong judge replica count")
        groups=[{args.model:args.urls}]
        folder=args.out/args.model
    else:
        groups=stage_groups(args)
        folder=args.out/"stage2"/args.module
    models=[m for group in groups for m in group]
    if args.print_commands:
        for group in groups:
            for model,urls in group.items():
                for device,url in zip(layout(model),urls):
                    cmd=launch_command(model,args.model_root/model,url)
                    print("ASCEND_RT_VISIBLE_DEVICES="+device,shlex.join(cmd))
        return
    import aiohttp
    identity=engine_identity(args,models)
    if not judge:
        import importlib.util
        names=("role_pollution_v7","protocol_v7","grading_v7","policies_v7","prompts_v7","engine_v7","wal_v7",
               "dag_cache_v7","v4_multiturn.client","v4_multiturn.prompts","v4_multiturn.state",
               "v4_multiturn.storage","v4_multiturn.analyzer","v5_error_intervention.exact_math",
               "v6_closed_loop.prompts_v6","v6_closed_loop.analyzer_v6","v6_closed_loop.arithmetic_evidence")
        identity["dependencies"]={n:file_hash(Path(importlib.util.find_spec(n).origin)) for n in names}
        identity["sympy"]=importlib.metadata.version("sympy")
    with owner(args.out):
        backend_guard(folder,identity,preflight)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=900),trust_env=False) as client:
            if preflight:
                results={}
                for group in groups:
                    async with serve(client,args,group):
                        for model,urls in group.items():
                            if judge:
                                results[model]=await judge_smoke(client,model,urls)
                            elif model in (EDU,QWEN):
                                results[model]=await probe_teacher(client,urls[0],model)
                            else:
                                results[model]=await student_smoke(client,model,urls)
                put(folder/"preflight.json",dict(passed=True,identity=key(identity),results=results))
                print("Preflight passed",key(identity))
            elif judge:
                require(args.packets and args.sha256,"Provide frozen packets and SHA-256")
                jobs=validated_jobs(args.packets,args.sha256,args.model)
                args.backend_id += "."+key(identity)
                async with serve(client,args,groups[0]):
                    await judge_smoke(client,args.model,args.urls)
                    await vote_shard(client,folder,args,jobs)
            else:
                require(args.manifest and args.sha256,"Provide paired manifest and SHA-256")
                if args.scope=="formal":
                    proof=folder/"dev"/"phase.json"
                    require(proof.exists() and file_hash(proof)==args.reviewed_dev,
                            "Review the complete dev traces first, then supply their phase receipt hash")
                    reviewed=read(proof)
                    require(reviewed["done"] and reviewed["complete"]==reviewed["expected"]
                            and reviewed["expected"] in (12,18,24)
                            and (proof.parent/"wal.jsonl").is_file()
                            and sorted(reviewed["hashes"])==
                                sorted(file_hash(p) for p in (proof.parent/"traces").glob("*.json")),
                            "Missing or changed development results")
                panel=load_panel(args)
                await paired_run(client,args,folder/args.scope,groups,panel)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",required=True,choices=("preflight-judge","run-judge","preflight-stage2","run-stage2"))
    parser.add_argument("--model",choices=blind.MODELS)
    parser.add_argument("--module",choices=MODULES)
    parser.add_argument("--model-root",type=Path,required=True)
    parser.add_argument("--backend-id",required=True)
    parser.add_argument("--urls",required=True,help="Comma-separated local base URLs, one per replica")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--packets",type=Path)
    parser.add_argument("--manifest",type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--scope",choices=("dev","formal"),default="dev")
    parser.add_argument("--reviewed-dev")
    parser.add_argument("--startup-timeout",type=int,default=1200)
    parser.add_argument("--concurrency",type=int,default=16)
    parser.add_argument("--print-commands",action="store_true")
    args=parser.parse_args()
    args.out=args.out.resolve()
    args.model_root=args.model_root.resolve()
    require(any(ROOT/base in args.out.parents for base in ("runs","private")),
            "Choose a dedicated child directory in runs or private")
    require(re.fullmatch(r"[A-Za-z0-9_.-]+",args.backend_id),"Use an opaque backend ID")
    require(args.concurrency>0 and args.startup_timeout>0,"Expected positive limits")
    args.urls=[local_url(x.strip()) for x in args.urls.split(",")]
    require(len(set(args.urls))==len(args.urls),"Duplicate service")
    os.umask(0o077)
    asyncio.run(execute(args))


if __name__=="__main__":
    main()
