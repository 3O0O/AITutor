"""Remote lightweight checks after sacct closes. Do not move any raw records off CLUSTER."""
import json
from hashlib import sha256
from pathlib import Path
from collections import Counter
from statistics import mean
from lt_b import DIM, validate, lines, read, save, sha, OUT as r, SUM as s


def check_lt():
    results=read(s/"lt_json.json")
    frame=read(s/"lt_visibility.json")
    gold={(x["case"],x["window"]):x for x in frame}
    assert len(gold)==64
    cases=Counter()
    endings=Counter()
    for j,row in enumerate(lines(r/"lt_json_raw.jsonl")):
        x=row["meta"]
        assert x==results["records"][j]
        before=gold.pop((x["case"],x["window"]))
        assert all(x[k]==v for k,v in before.items())
        assert x["visible"]==x["window"] and x["output_sha"]==sha(row["text"])
        assert x["input_tokens"]+x["output_tokens"]<=32768
        try:
            valid=validate(row["text"])
        except Exception:
            valid=False
        assert valid==x["valid"]
        cases[str(x["window"])+"/"+str(x["prior"] or "clean")+"/"+("ok" if valid else "bad")]+=1
        endings["eos" if x["ended"] else "no_eos"]+=1
    assert not gold
    answers=read(s/"lt_judge.json")
    pairs=read(r/"stage0_packets/sealed_keys/lt_t3_24pairs_key.json")["pairs"]
    match={(x["pair"],arm):x[arm]["text_sha256"] for x in pairs for arm in "AB"}
    judged=read(r/"lt_judge_prompts.json")
    assert len(match)==len(judged)==len(answers["records"])==48
    totals=[]
    for i,item in enumerate(lines(r/"lt_judge_raw.jsonl")):
        x=item["meta"]
        assert x==answers["records"][i]
        assert x["prompt_sha"]==judged[i]["prompt_sha"]
        assert x["output_sha"]==sha(item["text"])
        assert x["text_sha"]==match.pop((x["pair"],x["arm"]))
        scores=json.loads(item["text"])
        assert all(scores[k]==x[k] and 1<=x[k]<=5 for k in DIM)
        assert x["mean"]==mean(x[k] for k in DIM)
        totals.append(x["mean"])
    assert not match and len(totals)==48
    return dict(cases=cases,endings=endings,judge_joins=len(totals),mean=mean(totals))


def check_edu():
    out={}
    for t in ("E","TR"):
        b=read(s/("edu_timing_"+t+".json"))
        assert b["complete"]
        prefixes=read(r/("edu_prefix_"+t+".json"))
        for rate in (25,100):
            tag=t+"_"+str(rate)
            profile=b["profiles"][str(rate)]
            traces=read(r/("edu_trace_"+tag+".json"))
            turns=read(r/("edu_turns_"+tag+".json"))
            assert [sha(x) for x in traces["plans"]]==traces["plan_digests"]
            assert len(set(traces["retries"]))==profile["retries"]==16*rate//100
            assert len(turns)==len(prefixes)==16
            for i,d in enumerate(turns):
                h=prefixes[i]["turns"]
                assert d["turns"][:len(h)]==h and d["idx"]==prefixes[i]["idx"]
                assert len(d["turns"])-len(h) in (1,2)
                assert traces["delivered_sha256"][i] in {sha(d["turns"][len(h)]["content"]),sha(traces["draft"][i])} or i in traces["retries"]
            assert all(row["cap"]==cap for row,cap in [(profile["ops"][k],n) for k,n in
                (("draft",4192),("regen",4192),("student",500),("plan",192),("audit",64),("reaudit",64))])
            out[tag]=profile["n"]
    n=0
    post={}
    for group in ("cold","TR_sealed","TR_25","TR_100","E_sealed","E_25","E_100"):
        summary=b["posts"][group]
        rows=list(lines(r/("edu_draws_"+group+".jsonl")))
        assert len(rows)==summary["draws"]==96
        n+=len(rows)
        seen=set()
        cells=set()
        for idx,k,d,x in rows:
            assert (idx,k,d) not in seen and 0<=d<16 and x["draw"]==d
            assert x["batch_cells"][x["batch_position"]]==[idx,k]
            seen.add((idx,k,d))
            cells.add((idx,k,x["prompt_sha256"]))
            assert 0<=x["output_tokens"]<=800
        assert len(cells)==6 and len({x[2] for x in cells})==6
        assert sum(row[3]["output_tokens"]==800 for row in rows)==summary["cap800"]
        post[group]=len(rows)
    return dict(profile_turns=out,draws=n,groups=post)


def main():
    job=(r/"job.id").read_text().strip()
    assert job==(r/"complete").read_text().strip()
    receipts={x[0]:x for x in (line.split("|") for line in (s/"accounting.psv").read_text().splitlines())}
    assert all(receipts[k][2:4]==["COMPLETED","0:0"] for k in (job,job+".batch"))
    gpu=read(s/"gpu.json")
    assert gpu["job"]==job and all(v["rc"]==0 for v in gpu["tasks"].values())
    assert set(gpu["phases"])==set("ABC")
    assert read(s/"mtb_verified.json")["slurm_job"]==job
    elapsed=int(receipts[job][4])
    assert elapsed>=gpu["total"]["wall_s"]-1 and elapsed<=9900
    summary=dict(job=job,allocated_seconds=elapsed,h100_hours=elapsed/3600,
        hash_of_input_manifest=sha256((r/"frozen.sha256").read_bytes()).hexdigest(),lt=check_lt(),edu=check_edu())
    save(s/"verified.json",summary)
    print(json.dumps(summary))


if __name__=="__main__":
    main()
