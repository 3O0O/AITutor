"""Render only observations from this release's numbered receipts and Slurm records."""
import hashlib
import json
from statistics import median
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
    path=folder/"wave11-solvers.jsonl"
    captured=[json.loads(l) for l in path.read_text().splitlines() if l.endswith("}")] if path.exists() else []
    order=[*range(20,25),*range(20)]
    solvers=dict(zip(order,captured))
    for i,r in items.items():
        assert solvers[i]["stem_sha256"]==sha(r["public_problem"].encode())
        assert r["emitted"] or r["output"].encode()==r["baseline"].encode()
    if (folder/"receipt.json").exists():
        d=read(folder/"receipt.json")
        assert d["protocol"]=="wave11_reason_lower" and d["job"]==req["submitted"]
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
def compiler_comparison(current):
    old=H/"outputs/wave6-diagnostics/113053/receipt.json"
    if not old.is_file() or len(current)!=25:return []
    former=read(old)
    previous=former["items"]+former["supplemental_items"]+former["regression_items"]
    assert [(r["track"],r["key"]) for r in previous]==[(current[i]["track"],current[i]["key"]) for i in range(25)]
    result=[]
    w10=read(H/"outputs/wave6-diagnostics/113070/receipt.json")
    for label,rows in (("Wave 9 · 113053",previous),("Wave 10 · 113070",w10["items"]+w10["supplemental_items"]+w10["regression_items"]),("Wave 11",list(current.values()))):
        calls=[c for r in rows for c in r["calls"] if c.get("phase")=="lower"]
        native=[attempts for r in rows for attempts in sides(r)]
        result.append([label,metric(sum(c["json_parsed"] for c in calls),len(calls)),
            sum("/repair_" in c["stage"] for c in calls),
            metric(sum(any(t["admitted"] for t in a) for a in native),len(native)),
            metric(sum(r["blind_admitted"] for r in rows),len(rows)),sum(r["emitted"] for r in rows)])
    return ["## Change on the same 25 items",table(["Build","Parsed lowering calls","Repair calls","Admitted compiler sides","Aligned items","Emitted edits"],result)]

def main():
    inv=read(H/"wave11_inventory.json");req=inv["diagnostic"]
    folder,items,solvers=evidence(inv)
    doc=folder/"receipt.json"
    review=read(folder/"semantic-review.json") if (folder/"semantic-review.json").exists() else {}
    ledger=read(folder/"wave11-forensic-review.json") if (folder/"wave11-forensic-review.json").exists() else {}
    reviewed_tracks=review.get("tracks") or ledger.get("tracks",{})
    build=read(H/"wave11-tested-build.json")
    assert build["manifest"]["code"]==req["sha256"]
    parts=["# Wave 11 H100 verification",f"Snapshot {inv['as_of']}. Paid API cost **0 CA**. "
           f"Job **{req.get('submitted','awaiting a slot')}**. Numbered receipts **{len(items)}/25**. "
           f"Candidate SHA-256 `{req['sha256']}`. Local suite: {build['suite']}.",
           "Wire 1 uses Qwen2.5-Math-7B-Instruct for its specification. Wire 2 uses Qwen2.5-7B-Instruct independently. "
           "Both lowerers use Qwen2.5-7B-Instruct. Initial lowering receives the public problem and that wire’s specification. A repair receives only that specification and its validator feedback. "
           "Each side can lower at most twice. Each generation has a 384-token maximum and a 12-second generation budget. "
           "The five regressions ran first and retained their canonical indices 20–24. "
           f"Pinned cohort `{req['pinned']}`. Diagram-free supplement `{req['supplemental']}`."]
    dispatch=H/"wave11-dispatch.json"
    if dispatch.is_file():
        attestation=read(dispatch)
        assert attestation["candidate"]==req["sha256"] and attestation["job"]==req.get("submitted")
        parts.append("The existing coordinator submitted through its diagnostic launcher. After Slurm copied the script, the previous launcher was restored and its bytes checked. Slurm’s stored script matched the dedicated Wave 11 GPU script. [Submission hashes](wave11-dispatch.json)")
    if doc.is_file():parts.append(f"Combined receipt SHA-256 `{sha(doc.read_bytes())}`. Solver sidecar SHA-256 `{sha((folder/'wave11-solvers.jsonl').read_bytes())}`.")
    parts+=["## Release decisions",table(["Track","Production","Human review"],[[t,"Open" if val else "Held",reviewed_tracks.get(t,"Pending human review")] for t,val in inv["approvals"].items()]),
            "VCEG submissions since the request: "+str(inv["vceg_submissions"])]
    if ledger:parts.extend(ledger.get("findings",[]))
    if reviewed_tracks:
        rel=folder.relative_to(H)
        parts.append(f"[Native diagnostic receipt]({rel}/receipt.json) · [Solver answers]({rel}/wave11-solvers.jsonl) · "
                     f"[25 item assessments and output hashes]({rel}/wave11-forensic-review.json)")
        if review:parts.append(f"[Published review]({rel}/semantic-review.json)")
    if items:
        tests=[]
        for i in sorted(items):
            for role,packet in solvers[i]["pairs"].items():
                proof=packet["alignment"].get("numeric_coordinate_proof")
                if proof:
                    tests.append([i,items[i]["key"],role,proof["original_sorts"]["coordinates"],
                                  proof["verified"]["status"],proof["verified"]["primary_result"]["answers"]])
        parts+=["## Mixed-sort evidence","Each accepted integer/real comparison requires exact scalar equality and a second native verification over the shared real domain, including the native public-parameter checks."]
        if tests:parts.append(table(["Index","Item","Graph","Coordinates","Normalized proof","Ordered answers"],tests))
        else:parts.append("No item in the harvested receipts used the mixed-sort exception.")
    if (folder/"wave11-sort-replay.json").is_file():
        parts.append(f"[Independent CPU replay of mixed-sort cases]({folder.relative_to(H)}/wave11-sort-replay.json)")
    groups=[];line_items=[]
    for lo,hi in ((0,4),(4,8),(8,12),(12,20),(20,25)):
        rows=[items[i] for i in range(lo,hi) if i in items]
        calls=[c for r in rows for c in r["calls"] if c.get("phase")=="lower"]
        side=[v for r in rows for v in sides(r)]
        groups.append([group(lo),f"{len(rows)}/{hi-lo}",metric(sum(c["json_parsed"] for c in calls),len(calls)),
                      metric(sum(c["flat_ir"] for c in calls),len(calls)),metric(sum(c.get("native_validated",False) for c in calls),len(calls)),metric(sum(any(t["admitted"] for t in v) for v in side),len(side)),
                      subset_counts(rows,"blind_admitted"),subset_counts(rows,"work_pass"),subset_counts(rows,"audit_pass"),sum(r["emitted"] for r in rows)])
        for i in range(lo,hi):
            if i not in items:continue
            r=items[i];low=[c for c in r["calls"] if c.get("phase")=="lower"]
            line_items.append([i,r["track"],r["key"],metric(sum(c["json_parsed"] for c in low),len(low)),
                               metric(sum(any(t["admitted"] for t in side) for side in sides(r)),len(sides(r))),r["blind_admitted"],
                               r["work_pass"] if r["work_pass"] is not None else "—",r["audit_pass"] if r["audit_pass"] is not None else "—",r["emitted"],reasons(r)])
    parts+=["## Cohort results","JSON percentages count stage-2 model calls, including retries. Compiler admissions count distinct native sides. Work and audit denominators include only items evaluated by that verifier. The frozen native trace also labels a refused third lowering or an unavailable specification as “invalid model JSON object”. Only logged lowering calls enter the JSON parse denominator.",
           table(["Cohort","Done","JSON parsed","Six-field IR","Native expression check","Compiler sides admitted","Aligned","Work","Audit","Edits"],groups),
           table(["Index","Track","Key","JSON parsed","Compiler sides","Aligned","Work","Audit","Edit","Outcome"],line_items)]
    parts.extend(compiler_comparison(items))
    comparison=[]
    from wave9_report import evidence as previous_evidence
    _,previous_items,previous_solvers=previous_evidence(read(H/"wave9_inventory.json"))
    from wave10_report import evidence as wave10_evidence
    _,wave10_items,wave10_solvers=wave10_evidence(read(H/"wave10_inventory.json"))
    archive=read(H/"outputs/quarantine-wave4/wave7-local-edit-replay.json")["items"]
    for i,old in enumerate(archive,20):
        r=items.get(i)
        if r:
            assert r["key"]==old["key"] and sha(r["baseline"].encode())==sha(old["baseline"].encode())
            a,b=answer(solvers[i])
        else:a=b="unmeasured"
        assert previous_items[i]["key"]==old["key"]
        comparison.append([old["key"],old["answers"]["primary"],*answer(previous_solvers[i]),*answer(wave10_solvers[i]),a,b,old["human_review"]["public_answer"],r["blind_admitted"] if r else "—",r["emitted"] if r else "—"])
    parts+=["## Five MTB regressions",table(["Item","Wave 4 both","Wave 9 Wire 1","Wave 9 Wire 2","Wave 10 Wire 1","Wave 10 Wire 2","Wave 11 Wire 1","Wave 11 Wire 2","Public target","Aligned","Edit"],comparison)]
    for i,r in sorted(items.items()):
        if i<20 and not r["emitted"]:continue
        label=group(i)+"/"+r["key"]
        parts += ["### "+label,"Before · `"+sha(r["baseline"].encode())+"`"+block(r["baseline"]),
                  "After · `"+sha(r["output"].encode())+"`"+block(r["output"]),ledger.get("assessments",{}).get(str(i),{}).get("audit","Audit pending.")]
    if ledger.get("assessments"):
        parts+=["## Audit of unchanged outputs","Each row below links a manual reading of the problem and response to the SHA-256 of the byte-identical fallback. The five regression responses are quoted above."]
        other=[]
        for i,r in sorted(items.items()):
            if r["emitted"] or i>=20:continue
            note=ledger["assessments"].get(str(i))
            if note:other.append([i,r["key"],note["audit"],note["output_sha256"]])
        if other:parts.append(table(["Index","Item","Assessment","Baseline and output SHA-256"],other))
    phases=[]
    for role in ("primary","independent"):
        for phase in ("spec","lower"):
            calls=[c for r in items.values() for c in r["calls"] if c.get("phase")==phase and c.get("wire")==role]
            if calls:phases.append([role,phase,calls[0]["model"],len(calls),max(c["out"] for c in calls),f"{max(c['seconds'] for c in calls):.3f}",sum(c["seconds"]>12 for c in calls)])
    parts+=["## Bounded generation",table(["Wire","Stage","Local model","Calls","Max output tokens","Max seconds","Calls >12 seconds"],phases),
           "## Production benchmarks",benchmark_tables(inv)]
    n=inv["databases"].get("outputs/mtb/Omni-Edu-4B/direct/generations.sqlite",{}).get("tables",{}).get("results",0)
    validation=[c["validation_ms"] for r in items.values() for c in r["calls"] if "validation_ms" in c]
    if validation:
        parts.insert(parts.index("## Production benchmarks"),f"Native expression and declaration check across {len(validation)} lowering attempts: median {median(validation):.3f} ms, maximum {max(validation):.3f} ms, and {sum(v < 1 for v in validation)}/{len(validation)} below 1 ms. This timing excludes model generation and the later full solver check.")
    parts+= [f"Omni-Edu-4B direct has {n:,}/10,602 committed MathTutorBench rows.","## Slurm",
             f"Sole coordinator PID **{inv['coordinator_pid']}**. Remaining watch window {inv['coordinator_verification']['remaining_seconds']//60} minutes.",
             table(["Live job","Coordinator task"],[[line.split("|")[0],inv["active_tasks"].get(line.split("|")[0]) or "Wave 11 diagnostic"] for line in inv["queue"].splitlines()]),
             "Queue"+block(inv["queue"]),"Scheduler start estimates"+block(inv["expected"]),"Accounting (job, partition, state, exit, elapsed, limit)"+block(inv["accounting"]),
             "Refresh with `bash harvest_wave11.sh`. [Inventory](wave11_inventory.json) · [Tested build](wave11-tested-build.json)"]
    path=H/"H100_WAVE11_STATUS.md";tmp=path.with_suffix(".partial");tmp.write_text("\n\n".join(parts)+"\n");tmp.replace(path)
if __name__=="__main__":main()
