"""Run the public-only Gate 0 experiment. The full manifest seals both conditions."""
import argparse
import concurrent.futures
import fcntl
import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PUBLIC = HERE.parent / "gate0" / "gate0_public_inputs.jsonl"
PUBLIC_SHA = "3b8513ab3e307ce2293afa01e4278c388077a813b407b00cf86ca3ea5ecf67da"
ARMS = ("G0_Generic","G0_Matched_PromptOnly","G0_ProcessSim","G0_Certify")
MAIN = "outcome_only"
OBS = "observed_work"
CHECKPOINT = HERE / "checkpoints"
SEAL = HERE / "generation_freeze.json"
MODEL = "gpt-5-mini"

# First 12 pinned public episodes in file order. Each synthetic treatment was
# written against the pinned stem alone. Two learners share anchor 1066.
# These are source-conditioned experimental inputs, never longitudinal records.
STEPS = {
    "G0-001": ("2293","我画了线段图，把除数画成一段，被除数画成同样长的四段。"),
    "G0-002": ("1066","我把剩下的12个和还差的6个加起来，算两种分法相差多少个草莓。"),
    "G0-003": ("1045","我用13减9，先找出相邻两个数相差多少。"),
    "G0-004": ("167","我用160减140，先算两人每分钟相差多少米。"),
    "G0-005": ("1100","我画了两筐苹果的线段图，甲筐画七份，乙筐画一份。"),
    "G0-006": ("1106","我画了箭头表示给出20个，牛牛少20个，壮壮多20个。"),
    "G0-007": ("2619","我把74人和92人相加，发现二班和三班的人都被数了两次。"),
    "G0-008": ("2426","我用7乘15，先算不包括余数的那一部分。"),
    "G0-009": ("1270","我画了一个正方形，沿着四条边数时标出了重复数的四个角。"),
    "G0-010": ("3396","我把0.00501的小数点向右移三位，得到了5.01。"),
    "G0-011": ("2665","我画了线段图，欢欢画三份，乐乐画一份。"),
    "G0-012": ("1066","我把剩下的12个和还差的6个加起来，算两种分法相差多少个草莓。"),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    with tmp.open("w",encoding="utf8") as out:
        json.dump(value,out,ensure_ascii=False,sort_keys=True,allow_nan=False)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp,path)


def public_rows():
    if sha(PUBLIC) != PUBLIC_SHA:
        raise RuntimeError("Public cohort fingerprint mismatch")
    rows = [json.loads(line) for line in PUBLIC.read_text().splitlines()]
    if len(rows) != 40 or len({r["episode_id"] for r in rows}) != 40:
        raise RuntimeError("Expected 40 distinct frozen episodes")
    first = [r for r in rows if r["pinned_anchor"]][:12]
    if [r["episode_id"] for r in first] != list(STEPS) or any(
            STEPS[r["episode_id"]][0] != r["pinned_anchor"]["qid"] for r in first):
        raise RuntimeError("Synthetic step/pinned anchor mismatch")
    return rows


def spans_for(row):
    qid,work = STEPS[row["episode_id"]]
    return [{"qid":qid,"learner_id":row["uid"],"role":"student","text":work}]


def generation_sources():
    paths = [HERE / name for name in ("run_gate0_probe.py","arms.py","probe_transport.py")]
    paths += sorted(p for p in (HERE.parent / "verifiers").glob("*.py")
                    if not p.name.startswith(("test_","replay_")))
    return {str(p.relative_to(HERE.parent)):sha(p) for p in paths}


def planned(rows, with_observed=True):
    for row in rows:
        for arm in ARMS:
            yield row,arm,MAIN,[]
        if with_observed and row["episode_id"] in STEPS:
            for arm in ARMS[1:]:
                yield row,arm,OBS,spans_for(row)


def checkpoint_path(row,arm,condition):
    return CHECKPOINT / condition / arm / (row["episode_id"]+".jsonl")


def load_record(path,row,arm,condition,spans):
    lines = path.read_text().splitlines()
    if len(lines)!=1:
        raise RuntimeError(f"Invalid checkpoint framing: {path.name}")
    data = json.loads(lines[0])
    if ((data["episode_id"],data["arm"],data["condition"],data["learner_work_spans"])
            != (row["episode_id"],arm,condition,spans) or not data["public_hint"].strip()
            or not data["private_solution"] or not data["private_answer_slot"]):
        raise RuntimeError(f"Invalid checkpoint data: {path.name}")
    return data


def freeze(rows):
    entries = {}
    counts = Counter()
    for row,arm,condition,spans in planned(rows):
        path = checkpoint_path(row,arm,condition)
        load_record(path,row,arm,condition,spans)
        entries[str(path.relative_to(HERE))]=sha(path)
        counts[condition]+=1
    if counts != {MAIN:160,OBS:36}:
        raise RuntimeError("Cannot seal incomplete run")
    atomic_json(SEAL, {"public_sha256":PUBLIC_SHA,"files":entries,"counts":dict(counts),
                       "source_sha256":generation_sources(),"unix_time":time.time()})


def load_frozen():
    """Verify the full seal before returning anything to the post-hoc evaluator."""
    if not SEAL.is_file():
        raise RuntimeError("Evaluation requires a complete generation freeze")
    rows = public_rows()
    manifest = json.loads(SEAL.read_text())
    if manifest["public_sha256"] != PUBLIC_SHA or manifest["source_sha256"] != generation_sources():
        raise RuntimeError("Frozen public input/generation sources changed")
    mains,observed = [],[]
    entries = {}
    for row,arm,condition,spans in planned(rows):
        path = checkpoint_path(row,arm,condition)
        entries[str(path.relative_to(HERE))] = sha(path)
        rec = load_record(path,row,arm,condition,spans)
        (mains if condition==MAIN else observed).append(rec)
    if (manifest["files"] != entries or manifest["counts"]!={MAIN:160,OBS:36}
            or (len(mains),len(observed))!=(160,36)):
        raise RuntimeError("Frozen generation bytes or completeness changed")
    return {r["episode_id"]:r for r in rows}, mains, observed


def restrict_generation_data():
    # The generator may import the frozen verifier/transport code. Its only
    # external episode data file is the public JSONL. Credentials are consumed
    # by the Stage 3 .local-config loader; checkpoints belong to this experiment.
    def audit(event,args):
        if event!="open" or not isinstance(args[0],(str,bytes,os.PathLike)):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        if path.is_relative_to(HERE):
            return
        if path.is_relative_to(REPO) and path != PUBLIC:
            if path.suffix.lower() in (".jsonl",".json",".sqlite3",".db",".csv",".tsv",".md",".parquet"):
                raise PermissionError("Generation may read only the frozen public episode file")
        if args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND) and str(path)!="/dev/null":
            raise PermissionError("Writes must stay in gate0_probe")
    sys.addaudithook(audit)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit",type=int,choices=(2,40),default=40)
    ap.add_argument("--workers",type=int,default=6)
    args=ap.parse_args()
    if args.workers<1:
        ap.error("workers must be positive")
    restrict_generation_data()
    import arms
    from probe_transport import call_model
    rows=public_rows()
    with (HERE/"generation.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if SEAL.exists():
            load_frozen()
            print("Existing 196-output generation freeze verified.",flush=True)
            return
        # Smoke and full jobs share exactly the same prompt, public files and checkpoints.
        protocol = HERE/"generation_protocol.json"
        config = {"sources":generation_sources(),"public_sha256":PUBLIC_SHA,"model":MODEL,"effort":"low",
                  "arms":ARMS,"observed_work":STEPS}
        if protocol.exists() and json.loads(protocol.read_text()) != json.loads(json.dumps(config)):
            raise RuntimeError("Generation protocol changed since checkpoints were started")
        if not protocol.exists():
            atomic_json(protocol,config)
        smoke_receipt=HERE/"smoke_complete.json"
        if args.limit==40 and not smoke_receipt.exists():
            raise RuntimeError("Run --limit 2 before the full cohort")
        jobs = list(planned(rows[:args.limit],with_observed=args.limit==40))
        def work(job):
            row,arm,cond,spans=job
            path=checkpoint_path(row,arm,cond)
            if path.exists():
                return load_record(path,*job)
            eid=row["episode_id"]
            def call(stage,messages,validate,cap):
                return call_model(eid,arm,cond,stage,MODEL,messages,validate,cap)
            start=time.monotonic()
            result=arms.generate(arm,row,spans,call)
            result.update(episode_id=eid,arm=arm,condition=cond,learner_work_spans=spans,
                          item_wall_seconds=time.monotonic()-start)
            atomic_json(path,result)
            return load_record(path,*job)
        # Submit at most one wave ahead to avoid traffic after a fatal provider error.
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            it=iter(jobs)
            pending={pool.submit(work,job) for job in list(jobs)[:args.workers]}
            for _ in range(min(args.workers,len(jobs))):
                next(it)
            done_n=0
            while pending:
                done,pending=concurrent.futures.wait(pending,return_when=concurrent.futures.FIRST_COMPLETED)
                for future in done:
                    record=future.result()
                    done_n+=1
                    print(f"{done_n}/{len(jobs)} {record['episode_id']} {record['arm']} {record['condition']}",flush=True)
                for _ in done:
                    job=next(it,None)
                    if job is not None:
                        pending.add(pool.submit(work,job))
        if args.limit==2:
            atomic_json(smoke_receipt,{"public_sha256":PUBLIC_SHA,"outputs":8,"episodes":[r["episode_id"] for r in rows[:2]],
                "files":{str(checkpoint_path(*j[:3]).relative_to(HERE)):sha(checkpoint_path(*j[:3])) for j in jobs}})
        else:
            freeze(rows)
            load_frozen()
            print("Sealed 160 outcome-only + 36 observed-work checkpoints.",flush=True)


if __name__=="__main__":
    main()
