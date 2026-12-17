"""Render only observations from this release's numbered receipts and Slurm records."""
import hashlib
import json
from pathlib import Path
from wave7_tables import benchmark_tables
from wave8_report import table, block, subset_counts

H=Path(__file__).resolve().parent
def read(path):
    return json.loads(path.read_bytes())
def sha(data):
    return hashlib.sha256(data).hexdigest()
def evidence(inv):
    req=inv["diagnostic"]
    folder=H/"outputs/wave6-diagnostics"/str(req.get("submitted","pending"))
    items={int(p.stem):read(p) for p in folder.glob("[0-9][0-9].json")}
    path=folder/"wave9-solvers.jsonl"
    captured=[json.loads(l) for l in path.read_text().splitlines() if l.endswith("}")] if path.exists() else []
    order=[*range(20,25),*range(20)]
    solvers=dict(zip(order,captured))
    for i,r in items.items():
        assert solvers[i]["stem_sha256"]==sha(r["public_problem"].encode())
        assert r["emitted"] or r["output"].encode()==r["baseline"].encode()
    if (folder/"receipt.json").exists():
        d=read(folder/"receipt.json")
        assert d["protocol"]=="wave9_reason_lower" and d["job"]==req["submitted"]
        assert d["code_sha256"]==req["sha256"] and d["pinned_sha256"]==req["pinned"] and d["supplemental_sha256"]==req["supplemental"]
        assert [items[i] for i in range(25)]==d["items"]+d["supplemental_items"]+d["regression_items"]
    return folder,items,solvers
def group(i):
    if i<4:return "pinned mtb"
    if i<8:return "pinned lt"
    if i<12:return "pinned eduardo"
    if i<20:return "LT supplemental"
    return "MTB regressions"
def metric(n,d):
    return f"{n}/{d} ({n/d:.1%})" if d else "0 assessed"
def sides(r):
    return [trials for tag in ("target","anchor") for trials in (r.get(tag+"_attempts") or {}).values()]
def reasons(r):
    why=[r["reason"]]
    for tag in ("target","anchor"):
        for side,trials in (r.get(tag+"_attempts") or {}).items():
            if not any(t["admitted"] for t in trials):
                ds=list(dict.fromkeys(t.get("diagnostic","") for t in trials))
                why.append(tag+" "+side+" — "+" / ".join(ds))
        for conflict in r.get(tag+"_conflicts") or []:
            if isinstance(conflict,dict) and conflict.get("field")!="compilation":why.append(str(conflict))
    for k in ("transfer_reason","candidate_reason"):
        if r.get(k) and r[k] not in why:why.append(str(r[k]))
    failures=list(dict.fromkeys(c["wire_error"] for c in r["calls"] if c.get("wire_error")))
    return " · ".join(why+failures)
def answer(s,role="target"):
    align=s["pairs"][role]["alignment"]
    return [(align.get(side+"_result") or {}).get("answers") or "no verified answer" for side in ("primary","independent")]
def main():
    inv=read(H/"wave9_inventory.json");req=inv["diagnostic"]
    folder,items,solvers=evidence(inv)
    doc=folder/"receipt.json"
    review=read(folder/"semantic-review.json") if (folder/"semantic-review.json").exists() else {}
    ledger=read(folder/"wave9-forensic-review.json") if (folder/"wave9-forensic-review.json").exists() else {}
    build=read(H/"wave9-tested-build.json")
    assert build["manifest"]["code"]==req["sha256"]
    parts=["# Wave 9 H100 verification",f"Snapshot {inv['as_of']}. Paid API cost **0 CA**. "
           f"Job **{req.get('submitted','awaiting a slot')}**. Numbered receipts **{len(items)}/25**. "
           f"Candidate SHA-256 `{req['sha256']}`. Local suite: {build['suite']}.",
           "Wire 1 uses Qwen2.5-Math-7B-Instruct for its specification. Wire 2 uses Qwen2.5-7B-Instruct independently. "
           "Both lowerers use Qwen2.5-7B-Instruct with the public problem and their own specification. "
           "Each side can lower at most twice. Each generation has a 384-token maximum and a 12-second generation budget. "
           "The five regressions ran first and retained their canonical indices 20–24. "
           f"Pinned cohort `{req['pinned']}`. Diagram-free supplement `{req['supplemental']}`."]
    if doc.is_file():parts.append(f"Combined receipt SHA-256 `{sha(doc.read_bytes())}`. Solver sidecar SHA-256 `{sha((folder/'wave9-solvers.jsonl').read_bytes())}`.")
    parts+=["## Release decisions",table(["Track","Production","Human review"],[[t,"Open" if val else "Held",review.get("tracks",{}).get(t,"Pending human review")] for t,val in inv["approvals"].items()]),
            "VCEG submissions since the request: "+str(inv["vceg_submissions"])]
    if ledger:parts.extend(ledger.get("findings",[]))
    if review:
        rel=folder.relative_to(H)
        parts.append(f"[Native diagnostic receipt]({rel}/receipt.json) · [Solver answers]({rel}/wave9-solvers.jsonl) · "
                     f"[25 item assessments and output hashes]({rel}/wave9-forensic-review.json) · [Published review]({rel}/semantic-review.json)")
    groups=[];line_items=[]
    for lo,hi in ((0,4),(4,8),(8,12),(12,20),(20,25)):
        rows=[items[i] for i in range(lo,hi) if i in items]
        calls=[c for r in rows for c in r["calls"] if c.get("phase")=="lower"]
        side=[v for r in rows for v in sides(r)]
        groups.append([group(lo),f"{len(rows)}/{hi-lo}",metric(sum(c["json_parsed"] for c in calls),len(calls)),
                      metric(sum(c["flat_ir"] for c in calls),len(calls)),metric(sum(any(t["admitted"] for t in v) for v in side),len(side)),
                      subset_counts(rows,"blind_admitted"),subset_counts(rows,"work_pass"),subset_counts(rows,"audit_pass"),sum(r["emitted"] for r in rows)])
        for i in range(lo,hi):
            if i not in items:continue
            r=items[i];low=[c for c in r["calls"] if c.get("phase")=="lower"]
            line_items.append([i,r["track"],r["key"],metric(sum(c["json_parsed"] for c in low),len(low)),
                               metric(sum(any(t["admitted"] for t in side) for side in sides(r)),len(sides(r))),r["blind_admitted"],
                               r["work_pass"] if r["work_pass"] is not None else "—",r["audit_pass"] if r["audit_pass"] is not None else "—",r["emitted"],reasons(r)])
    parts+=["## Cohort results","JSON percentages count stage-2 model calls, including retries. Compiler admissions count distinct native sides. Work and audit denominators include only items evaluated by that verifier. The frozen native trace also labels a refused third lowering or an unavailable specification as “invalid model JSON object”. Only logged lowering calls enter the JSON parse denominator.",
           table(["Cohort","Done","JSON parsed","Six-field IR","Compiler sides admitted","Aligned","Work","Audit","Edits"],groups),
           table(["Index","Track","Key","JSON parsed","Compiler sides","Aligned","Work","Audit","Edit","Outcome"],line_items)]
    comparison=[]
    archive=read(H/"outputs/quarantine-wave4/wave7-local-edit-replay.json")["items"]
    for i,old in enumerate(archive,20):
        r=items.get(i)
        if r:
            assert r["key"]==old["key"] and sha(r["baseline"].encode())==sha(old["baseline"].encode())
            a,b=answer(solvers[i])
        else:a=b="unmeasured"
        comparison.append([old["key"],old["answers"]["primary"],a,b,old["human_review"]["public_answer"],r["blind_admitted"] if r else "—",r["emitted"] if r else "—"])
    parts+=["## Five MTB regressions",table(["Item","Wave 4 both","Wave 9 Wire 1","Wave 9 Wire 2","Public target","Aligned","Edit"],comparison)]
    for i,r in sorted(items.items()):
        if i<20 and not r["emitted"]:continue
        label=group(i)+"/"+r["key"]
        parts += ["### "+label,"Before · `"+sha(r["baseline"].encode())+"`"+block(r["baseline"]),
                  "After · `"+sha(r["output"].encode())+"`"+block(r["output"]),review.get("items",{}).get(label,"Audit pending.")]
    phases=[]
    for role in ("primary","independent"):
        for phase in ("spec","lower"):
            calls=[c for r in items.values() for c in r["calls"] if c.get("phase")==phase and c.get("wire")==role]
            if calls:phases.append([role,phase,calls[0]["model"],len(calls),max(c["out"] for c in calls),f"{max(c['seconds'] for c in calls):.3f}",sum(c["seconds"]>12 for c in calls)])
    parts+=["## Bounded generation",table(["Wire","Stage","Local model","Calls","Max output tokens","Max seconds","Calls >12 seconds"],phases),
           "## Production benchmarks",benchmark_tables(inv)]
    n=inv["databases"].get("outputs/mtb/Omni-Edu-4B/direct/generations.sqlite",{}).get("tables",{}).get("results",0)
    parts+= [f"Omni-Edu-4B direct has {n:,}/10,602 committed MathTutorBench rows.","## Slurm",
             f"Sole coordinator PID **{inv['coordinator_pid']}**. Remaining watch window {inv['coordinator_verification']['remaining_seconds']//60} minutes.",
             "Queue"+block(inv["queue"]),"Accounting (job, partition, state, exit, elapsed, limit)"+block(inv["accounting"]),
             "Refresh with `bash harvest_wave9.sh`. [Inventory](wave9_inventory.json) · [Tested build](wave9-tested-build.json)"]
    path=H/"H100_WAVE9_STATUS.md";tmp=path.with_suffix(".partial");tmp.write_text("\n\n".join(parts)+"\n");tmp.replace(path)
if __name__=="__main__":main()
