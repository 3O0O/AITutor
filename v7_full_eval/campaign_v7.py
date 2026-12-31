"""Stage 1. One durable coordinator owns complete paired panels."""
from __future__ import annotations
import argparse
import asyncio
from collections import Counter
from contextlib import closing
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time
import traceback

from engine_v7 import GenerationError
from dag_cache_v7 import digest
from peer_v7 import HERE, RUNS, check_runtime, shutdown_if_marked, pack
from protocol_v7 import (EDU, QWEN, LOCKED, STUDENT, methods, post_messages,
                         dialogue, transfer, track_b, validate_gold)
from role_pollution_v7 import annotate
from wave_v7 import WaveEngine

ORDER = ("S1","S2","S3","S4","TB1","TB2","TB3","TB4","S5","S6","S7","S8")
TUTORS = (QWEN, EDU)
CHAIN = ("PENDING","LEASED","RUNNING","VALIDATED","COMMITTED")
PRIVATE = HERE/"private"
REGISTRY = HERE/"registry/v3_shard_registry.json"
OUT = RUNS/"stage1"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path, value, *, frozen=False):
    data=pack(value)
    if frozen and path.exists():
        require(json.loads(path.read_bytes())==value,"Frozen content changed: "+path.name)
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".part")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fd=os.open(path.parent,os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def uid(row):
    return row.get("family_id") or row["cutpoint_id"]


def load_panels(reg, private):
    require(reg["verified"] is True, "Historical exclusions incomplete")
    audit=reg["audit"]
    require("pending" not in audit and len(audit.get("gsm_fingerprints_sha256") or "")==64,
            "Missing complete GSM proof")
    sizes=audit["track_a"]["historical_sizes"]["sealed_140"]
    require(all(sizes.get(key)==140 for key in ("ids","normalized","masked","compact","letters")),
            "Incomplete protected family coverage")
    return validate_structure(reg, private)


def validate_structure(reg, private):
    """Check coordinates and projected bytes independently of release authority."""
    require(all(not n for n in reg["cross_track_overlap"].values()),"Cross-track collision")
    require(not any(n for group in reg["audit"]["track_a"]["overlap"].values()
                    for n in group.values()),"Historical collision")
    result, identities, problems = {},set(),set()
    totals={"A":0,"B":0}
    for shard in ORDER:
        spec=reg["shards"][shard]
        track="B" if shard.startswith("TB") else "A"
        path=private/"shards"/(shard+".jsonl")
        require(spec["stage"]==1 and spec["track"]==track and spec["file"]=="shards/"+path.name
                and sha(path)==spec["sha256"],"Shard manifest drift: "+shard)
        rows=[json.loads(line) for line in path.read_bytes().splitlines()]
        require(len(rows)==spec["count"]==len(spec["indices"]),"Count drift")
        require(Counter(m for row in rows for m in row["methods"])==spec["arms"],"Arm drift")

        for j,row in enumerate(rows):
            key=uid(row)
            require(key and key not in identities,"Duplicate family")
            identities.add(key)
            rank=row["rank"]
            if track=="A":
                require(len(rows)==40 and rank==(int(shard[1:])-1)*40+j+1 and
                        row["source_id"]==spec["indices"][j]==reg["panels"]["A320"][rank-1],
                        "Rank or identity drift")
                require(row["online_input"]==dict(problem=row["problem"],family_id=key) and
                        row["diagnostic"]==(rank<=80),"Projection drift")
                validate_gold(row["transfer_answer"])
            else:
                prefix=row["online_context"]["dialogue_prefix"]
                src=row["source_dataset"]
                pid=(src,row["problem_id"])
                require(pid not in problems and prefix[-1]["role"]=="student" and
                        row["online_context"]["problem_text"].strip() and
                        all(t["content"].strip() for t in prefix),"Invalid cutpoint")
                problems.add(pid)
                require(spec["indices"][j]==dict(source=src,index=reg["panels"][src][rank-1]),
                        "Cutpoint assignment changed")
            require(tuple(row["methods"])==methods(rank,track,row.get("source_dataset")=="eedi"),
                    "Wrong nested policy assignment")
            totals[track]+=len(row["methods"])*2
        result[shard]=rows
    require(totals["A"]==4240 and totals["B"]==14*len(problems)+800==reg["totals"]["B_stage1_replies"],
            "Missing paired jobs")
    return result


class Ledger:
    """Store transition history and leases under a process-wide writer lock."""
    def __init__(self,path,panels):
        self.db=sqlite3.connect(path)
        self.db.execute("pragma journal_mode=WAL")
        self.db.execute("pragma synchronous=FULL")
        self.db.execute("create table if not exists units(shard, family, state, checksum, primary key(shard,family))")
        self.db.execute("create table if not exists events(stamp, shard, family, state, pid)")
        with self.db:
            for s,rows in panels.items():
                for row in rows:
                    k=uid(row)
                    created=self.db.execute("insert or ignore into units values(?,?,?,NULL)",(s,k,CHAIN[0]))
                    if created.rowcount:
                        self.event(s,k,CHAIN[0])

    def close(self):
        self.db.close()

    def event(self,s,k,state):
        self.db.execute("insert into events values(?,?,?,?,?)",(time.time(),s,k,state,os.getpid()))

    def get(self,s,k):
        return self.db.execute("select state,checksum from units where shard=? and family=?",(s,k)).fetchone()


    def advance(self,s,k,state,checksum=None):
        previous,old=self.get(s,k)
        require(CHAIN.index(state)==CHAIN.index(previous)+1,"Invalid state transition")
        if state=="VALIDATED":
            require(checksum and len(checksum)==64,"Missing evidence")
        if state=="COMMITTED":
            require(checksum==old,"Evidence drift")
        with self.db:
            changed=self.db.execute("update units set state=?,checksum=? where shard=? and family=? and state=?",
                                    (state,checksum,s,k,previous))
            require(changed.rowcount==1,"Lost lease")
            self.event(s,k,state)

    def claim(self,s,k,path):
        state,known=self.get(s,k)
        if state in CHAIN[3:]:
            require(known==sha(path),"Prior evidence corrupted")
            if state=="VALIDATED":
                self.advance(s,k,"COMMITTED",known)
            return False
        for nxt in CHAIN[CHAIN.index(state)+1:3]:
            self.advance(s,k,nxt)
        return True


def validate_family(row, records):
    expected={(m,t) for t in TUTORS for m in row["methods"]}
    require(len(records)==len(expected) and {(r["policy"],r["tutor"]) for r in records}==expected,
            "Incomplete paired block")
    for r in records:
        require(r["family"]==uid(row),"Wrong family")
        if "cutpoint_id" in row:
            require(r["track"]=="B" and len(r["decisions"])==1 and r["termination"]=="cutpoint",
                    "Missing classroom decision")
            continue
        ds=r["decisions"]
        stopped=r["termination"]=="verified_stop"
        require(0<len(ds)<=10 and not any(d["stop"] for d in ds[:-1]) and
                ds[-1]["stop"]==stopped and (stopped or (len(ds)==10 and r["termination"]=="turn_cap")),
                "Invalid stop")
        n=len(ds)+int(not stopped)
        require(len(r["students"])==n and len(r["dialogue"])==2*n-1 and
                r["dialogue"][-1]["role"]=="student","Missing final reply")
        counts=LOCKED.counts(row["diagnostic"])
        require(set(r["transfer"])==set(counts),"Wrong test panel")
        for key,k in counts.items():
            group=r["transfer"][key]
            require(k==group["k"]==len(group["draws"]) and
                    [d["index"] for d in group["draws"]]==list(range(k)),"Missing draw")
    if "family_id" in row:
        require(len({r["students"][0]["key"] for r in records})==1,"Opening diverged")
        require(len({digest(r["transfer"]["cold"]) for r in records})==1,"Cold diverged")


async def prime_cold(engine,row):
    """Issue exactly the slots the first trajectory would request later."""
    call=engine.bind(family=uid(row),tutor=TUTORS[0],policy=row["methods"][0],track="A",history=[],turn=0)
    messages=post_messages("cold",row["transfer_problem"])
    async def draw(i):
        try:
            await call("post_test",messages,slot=f"cold:{i}",**STUDENT)
        except GenerationError:
            # The transfer aggregator retains these exhausted slots at zero.
            pass
    await asyncio.gather(*(draw(i) for i in range(LOCKED.cold_draws)))


async def heartbeat(eng,s,dest):
    while True:
        summary=eng.summary()
        totals={k:v for k,v in summary.items() if not k.startswith("by_")}
        atomic(dest,dict(shard=s,pid=os.getpid(),updated=time.time(),**eng.status(),**totals))
        print(s,totals["physical_calls"],totals["logical_calls"],eng.status(),flush=True)
        await asyncio.sleep(15)


async def shard(s,rows,ledger,criteria, *, engine_factory=WaveEngine, root=OUT):
    from blind_v7 import export
    dest=root/s
    dest.mkdir(exist_ok=True,parents=True)
    def evidence(row):
        return dest/"families"/(digest(uid(row))+".json")
    pending=[row for row in rows if ledger.claim(s,uid(row),evidence(row))]
    is_a=s.startswith("S")
    if pending:
        problems=[]
        async with engine_factory(dest) as eng:
            pulse=asyncio.create_task(heartbeat(eng,s,root/"progress.json"))
            try:
                async def teach(row,policy,tutor):
                    """Only projected fields cross the online model boundary."""
                    try:
                        if is_a:
                            view=row["online_input"]
                            r=await dialogue(eng,policy,tutor,uid(row),view["problem"])
                        else:
                            r=await track_b(eng,policy,tutor,row)
                        return r
                    except (GenerationError,ValueError) as exc:
                        problems.append(dict(key=digest([uid(row),policy,tutor]),reason=str(exc)))
                        return None

                specs=[(row,m,t) for row in pending for t in TUTORS for m in row["methods"]]
                jobs=[lambda cfg=cfg:teach(*cfg) for cfg in specs]
                if is_a:
                    jobs += [lambda r=r:prime_cold(eng,r) for r in pending]
                # Dialogue and cold tasks start together. Finish post-tests in
                # one student residency after all tutoring work in this shard.
                result=await eng.run(jobs)
                grouped={uid(r):[] for r in pending}
                for (row,_,_),r in zip(specs,result):
                    if r is not None:
                        grouped[uid(row)].append(r)

                limits=asyncio.Semaphore(24)
                async def finish(row,r):
                    if is_a:
                        async with limits:
                            r["transfer_problem"]=row["transfer_problem"]
                            try:
                                r["transfer"]=await transfer(eng,r,row["transfer_problem"],
                                                             row["transfer_answer"],diagnostic=row["diagnostic"])
                            except (GenerationError,ValueError) as exc:
                                problems.append(dict(key=digest([uid(row),r["policy"],r["tutor"]]),reason=str(exc)))
                                return
                    r["role_review"]=annotate(r)

                async def commit(row):
                    k=uid(row)
                    records=grouped[k]
                    await asyncio.gather(*(finish(row,r) for r in records))
                    if len(records)!=2*len(row["methods"]) or is_a and any("transfer" not in r for r in records):
                        return
                    validate_family(row,records)
                    path=evidence(row)
                    atomic(path,records)
                    checksum=sha(path)
                    ledger.advance(s,k,"VALIDATED",checksum)
                    ledger.advance(s,k,"COMMITTED",checksum)
                await asyncio.gather(*(commit(row) for row in pending))
                if problems:
                    atomic(dest/"quarantine.json",problems)
                    return False
            finally:
                pulse.cancel()
                await asyncio.gather(pulse,return_exceptions=True)
                atomic(dest/"usage.json",dict(eng.summary(),scheduler=eng.status()))
    records=[]
    for row in rows:
        require(ledger.get(s,uid(row))==("COMMITTED",sha(evidence(row))),"Uncommitted family")
        batch=json.loads(evidence(row).read_bytes())
        validate_family(row,batch)
        records.extend(batch)
    export(s,records,root/"judge_export",criteria=criteria)
    hashes={uid(row):sha(evidence(row)) for row in rows}
    atomic(dest/"complete.json",dict(count=len(records),sha256=digest(hashes)),frozen=True)
    return True


def source_lock():
    names="campaign peer wave engine protocol prompts policies grading dag_cache wal role_pollution offline_judge blind"
    files=[HERE/(k+"_v7.py") for k in names.split()]
    files.extend([HERE/"serve_v7.py",HERE/"rendered_prompts_v7.md",REGISTRY])
    for folder,names in (("v4_multiturn","analyzer client prompts state storage"),
                         ("v5_error_intervention","exact_math"),
                         ("v6_closed_loop","analyzer_v6 arithmetic_evidence prompts_v6")):
        files.extend(HERE.parent/folder/(n+".py") for n in names.split())
    return {str(p.relative_to(HERE.parent)):sha(p) for p in files}


def custody(path, panels, registry_hash):
    """No silent replacement of the human review required by the locked plan."""
    data=json.loads(path.read_bytes())
    require(data["registry_sha256"]==registry_hash,"Review belongs to another registry")
    if data.get("timing_amendment")=="generate_under_embargo":
        require(data.get("approval_reference","").strip() and data.get("analysis_embargo") is True,
                "Missing recorded timing amendment")
        return None
    from offline_judge_v7 import Judge, MODELS
    judge=Judge(MODELS[0])
    criteria=data["criteria"]
    required={uid(r) for s in ORDER if s.startswith("S") for r in panels[s]}
    require(set(criteria)==required,"Incomplete milestone coverage")
    reviews=data["reviews"]
    require(len(reviews)==2 and len({r["reviewer"] for r in reviews if r["reviewer"].strip()})==2
            and all(r["confirmed"] is True and r["criteria_digest"]==digest(criteria) for r in reviews),
            "Two independent milestone confirmations required")
    for item in criteria.values():
        judge.prefix("Review", [dict(role="student",content="Check")],item)
    return criteria


def admission():
    runtime=check_runtime()
    reg=json.loads(REGISTRY.read_bytes())
    panels=load_panels(reg,PRIVATE)
    evidence=PRIVATE/"review.json"
    criteria=custody(evidence,panels,sha(REGISTRY))
    approval=json.loads((PRIVATE/"smoke_review.json").read_bytes())
    require(approval["passed"] is True and approval["uncapped_native"] is True and
            approval["prompts"]==sha(HERE/"rendered_prompts_v7.md") and approval["reviewed"] is True,
            "Review the actual development decisions first")
    require(set(approval["code"])=={name+"_v7.py" for name in (
        "smoke","peer","wave","serve","engine","grading","policies","protocol","prompts","wal","dag_cache")},
        "Incomplete smoke receipt")
    for name,h in approval["code"].items():
        require(sha(HERE/name)==h,"Smoke-tested code changed")
    lock=dict(runtime=runtime,sources=source_lock(),review=sha(evidence),smoke=approval,order=list(ORDER))
    return panels,criteria,lock


async def run(panels,criteria,lock):
    atomic(OUT/"lock.json",lock,frozen=True)
    missing=[]
    with closing(Ledger(OUT/"ledger.sqlite",panels)) as ledger:
        for s in ORDER:
            require(source_lock()==lock["sources"],"Code changed during campaign")
            require(shutil.disk_usage(OUT).free>6*1024**3,"Insufficient storage")
            print("start",s,time.time(),flush=True)
            if not await shard(s,panels[s],ledger,criteria):
                missing.append(s)
            print("end",s,time.time(),flush=True)
    require(not missing,"Incomplete paired blocks in "+",".join(missing))
    atomic(OUT/"completed.json",dict(shards=list(ORDER),registry=sha(REGISTRY)),frozen=True)
    import aiohttp
    from peer_v7 import Peer
    async with aiohttp.ClientSession() as client:
        print(await Peer(client).exchange("complete",{}),flush=True)
    print("shutdown requested",shutdown_if_marked(),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--run",action="store_true",help="Run all Stage 1 shards, otherwise verify only")
    args=parser.parse_args()
    os.umask(0o077)
    panels,criteria,lock=admission()
    print("validated",len(panels),digest(lock),flush=True)
    if not args.run:
        return
    OUT.mkdir(exist_ok=True,parents=True)
    with (OUT/"owner").open("a") as owner:
        fcntl.flock(owner,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for attempt in range(6):
            try:
                asyncio.run(run(panels,criteria,lock))
                return
            except (OSError,asyncio.TimeoutError,RuntimeError):
                traceback.print_exc()
                if attempt==5:
                    raise
                time.sleep(min(300,30*2**attempt))


if __name__=="__main__":
    main()
