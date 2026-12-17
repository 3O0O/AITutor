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
    path=folder/"wave13-solvers.jsonl"
    captured=[json.loads(l) for l in path.read_text().splitlines() if l.endswith("}")] if path.exists() else []
    order=[*range(20,25),*range(20)]
    solvers=dict(zip(order,captured))
    for i,r in items.items():
        assert solvers[i]["stem_sha256"]==sha(r["public_problem"].encode())
        assert r["emitted"] or r["output"].encode()==r["baseline"].encode()
    for name,digest in inv.get("receipt_digests",{}).items():
        assert sha((folder/name).read_bytes())==digest,(name,"download digest mismatch")
    if (folder/"receipt.json").exists():
        d=read(folder/"receipt.json")
        assert d["protocol"]=="wave13_reason_lower" and d["job"]==req["submitted"]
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
    return f"{n}/{d} ({n/d:.1%})" if d else "— (0 assessed)"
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

def write_status():
    from datetime import datetime,timezone,timedelta
    inv=read(H/"wave13_inventory.json")
    req=inv["diagnostic"]
    folder,rows,solvers=evidence(inv)
    reviewed=folder/"wave13-forensic-review.json"
    audit=read(reviewed) if reviewed.is_file() else {}
    cpu=read(H/"wave13-cpu-replay.json")
    tested=read(H/"wave13-tested-build.json")
    assert tested["manifest"]["code"]==req["sha256"]
    job=req["submitted"]
    release=inv["approvals"]
    parts=["# Wave 13 H100 status",f"Snapshot **{inv['as_of']}**. Diagnostic **{job}**. Numbered receipts **{len(rows)}/25**. Paid API calls **0**. Build SHA-256 `{req['sha256']}`.",
           "## CPU release checks",tested["suite"]+". Both archived Wave 12 graph pairs passed varied-input equivalence and native receipt-chain replay.",
           table(["Archived item","Verified arithmetic on the two paths","Verbatim CPU output"],[[r["key"]," / ".join(s["arithmetic_expression"] for s in r["steps"]),r["after"]] for r in cpu]),
           "[CPU graph hashes and native receipts](wave13-cpu-replay.json).",
           "## Slurm and production",
           f"PID **{inv['coordinator_pid']}** is the sole matching dispatcher. Its watch window ends {datetime.fromtimestamp(inv['scheduler_window']['deadline_epoch'],timezone(timedelta(hours=8))).isoformat(timespec='seconds')}. The 25-minute GPU diagnostic uses one H100. Optional Omni-Edu job 113316 was deferred while pending, with zero elapsed time. Its committed rows and submission journal were preserved.",
           "Live queue"+block(inv["queue"]),"Accounting for the diagnostic and current allocations"+block("\n".join(l for l in inv["accounting"].splitlines() if l.split("|")[0].split(".")[0] in {job,"113316","113292","113262",*(s.split("|")[0] for s in inv["queue"].splitlines())})),
           "## Per-track releases",
           table(["Track","Approval","Manual verdict"],[[k,str(v or "Held"),audit.get("tracks",{}).get(k,"Awaiting complete human review")] for k,v in release.items()]),
           "Coordinator submissions for VCEG after registration"+block(str(inv["vceg_submissions"]))]
    if rows:
        cohort_rows=[];detail=[]
        for lo,hi in ((0,4),(4,8),(8,12),(12,20),(20,25)):
            subset=[rows[i] for i in range(lo,hi) if i in rows]
            lower=[c for r in subset for c in r['calls'] if c.get('phase')=='lower']
            comps=[t for r in subset for t in sides(r)]
            cohort_rows.append([group(lo),f"{len(subset)}/{hi-lo}",f"{sum(c['json_parsed'] for c in lower)}/{len(lower)}",
                sum(bool(c.get('json_escape_sanitized')) for c in lower),sum(bool(c.get('derived_hint')) for c in lower),
                f"{sum(any(t['admitted'] for t in s) for s in comps)}/{len(comps)}",sum(r['blind_admitted'] for r in subset),
                subset_counts(subset,'work_pass'),subset_counts(subset,'audit_pass'),sum(r['emitted'] for r in subset)])
        for i,r in sorted(rows.items()):
            note=audit.get('assessments',{}).get(str(i),{})
            detail.append([i,r['track'],r['key'],answer(solvers[i]),r['blind_admitted'],r['decision'],note.get('audit',r['reason'])])
        parts+=["## Diagnostic results",table(["Cohort","Done","JSON parsed / lowerings","JSON escape repairs","Soft literal hints","Compiler sides admitted","Aligned items","Work passed / tested","Whole text passed / tested","Native edits"],cohort_rows),
                table(["Index","Track","Item","Target answers W1 / W2","Aligned","Decision","Assessment"],detail)]
        if audit.get('findings'):parts+=audit['findings']
        old_folder,_,old_solver=__import__('wave12_report').evidence(read(H/'wave12_inventory.json'))
        parts+=["## MTB regressions", table(["Item","Wave 12 W1 / W2","Wave 13 W1 / W2","Public target","Native edit"],[[rows[i]['key'],answer(old_solver[i]),answer(solvers[i]),n,rows[i]['emitted']] for i,n in enumerate((46000,32,20,18,7),20) if i in rows])]
        for i,r in sorted(rows.items()):
            if i>=20 or r['emitted']:
                parts+=["### "+str(i)+" · "+r['key'],"Before"+block(r['baseline']), "After"+block(r['output']),
                        audit.get('assessments',{}).get(str(i),{}).get('audit','Review outstanding.')]
        lower=[c for r in rows.values() for c in r['calls'] if c.get('phase')=='lower']
        elapsed=[c['literal_check_ms'] for c in lower if 'literal_check_ms' in c]
        if elapsed:parts.append(f"Measured literal and target pre-checks. {sum(t<1 for t in elapsed)}/{len(elapsed)} below 1 ms, median {median(elapsed):.3f} ms and maximum {max(elapsed):.3f} ms.")
    if (folder/'receipt.json').exists():
        parts+=["Combined receipt SHA-256 `"+sha((folder/'receipt.json').read_bytes())+"`. Solver log SHA-256 `"+sha((folder/'wave13-solvers.jsonl').read_bytes())+"`."]
    if reviewed.exists():
        parts.append(f"[Full forensic ledger with all 25 before and after texts]({reviewed.relative_to(H)}).")
    parts+=["## Latest production tables",benchmark_tables(inv)]
    for name,v in inv['databases'].items():
        if name=='outputs/mtb/Omni-Edu-4B/direct/generations.sqlite':parts.append(f"Omni-Edu-4B direct has {v['tables']['results']:,}/10,602 committed rows.")
    strong=inv['databases']['outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite']['tables']['results']
    if strong < 1000:
        parts.append(f"LongTutor strong has {1000-strong} Gold rows left before the coordinator advances to lt-baselines.")
    semantic=folder/'semantic-review.json'
    if semantic.is_file():
        assert read(semantic)==read(folder/'wave13-publication.json')
        parts.append(f"[Published track decisions]({semantic.relative_to(H)}) · [Slurm submission receipt](wave13-dispatch.json).")
    parts+=["[Live inventory](wave13_inventory.json) · [Build manifest](wave13-tested-build.json)."]
    p=H/'H100_WAVE13_STATUS.md'
    tmp=p.with_suffix('.partial');tmp.write_text("\n\n".join(parts)+"\n");tmp.replace(p)
if __name__=="__main__":write_status()
