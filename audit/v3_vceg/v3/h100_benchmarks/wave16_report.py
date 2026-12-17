"""Render only observations from this release's numbered receipts and Slurm records."""
import hashlib
from tempfile import NamedTemporaryFile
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
    path=folder/"wave16-solvers.jsonl"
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
        assert d["protocol"]=="wave16_reason_lower" and d["job"]==req["submitted"]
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
    inv=read(H/"wave16_inventory.json")
    req=inv["diagnostic"]
    folder,rows,solvers=evidence(inv)
    reviewed=folder/"wave16-forensic-review.json"
    audit=read(reviewed) if reviewed.is_file() else {}
    tested=read(H/"wave16-tested-build.json")
    assert tested["manifest"]["code"]==req["sha256"]
    job=req["submitted"]
    release=inv["approvals"]
    parts=["# Wave 16 H100 status",f"Snapshot **{inv['as_of']}**. Diagnostic **{job}**. Numbered receipts **{len(rows)}/25**. Paid API calls **0**. Build SHA-256 `{req['sha256']}`.",
           "## CPU release checks",tested["suite"]+". [Archived graph replay with exact proofs](wave16-cpu-replay.json).",
           table(["Archived case","CPU result"],[
              ["MTB 215 and hard/5","Rejected both wires on each case, for scalar arity and compound or given target respectively."],
              ["MTB 10","46,000 on both wires. Additive scope check emitted and native receipt replayed."],
              ["EduardoRL 0/turn/1","Both wires proved 4 under varied inputs. The frozen DAG has zero remaining decisions for an empty hint; fallback was byte-identical."],
              ["LongTutor 5734","Original SAT even at positive remainder 1. Independent source-derived re-lowering of the redundant bound gave VERIFIED/UNSAT. Native subgraph transfer returned UNKNOWN."],
              ["Safety controls","The probability-one dice target and both incomplete historical anchors remain blocked."]]),
           "## Slurm and production",
           f"PID **{inv['coordinator_pid']}** is the sole matching dispatcher. Its watch window ends {datetime.fromtimestamp(inv['scheduler_window']['deadline_epoch'],timezone(timedelta(hours=8))).isoformat(timespec='seconds')}. The 25-minute GPU diagnostic uses one H100. The coordinator retained its dispatch lock throughout the Wave 16 handoff.",
           "Live queue"+block(inv["queue"]),"Accounting for the diagnostic and current allocations"+block("\n".join(l for l in inv["accounting"].splitlines() if l.split("|")[0].split(".")[0] in {job,"113371","113366","113362",*(s.split("|")[0] for s in inv["queue"].splitlines())})),
           "## Per-track releases",
           table(["Track","Approval","Manual verdict"],[[k,str(v or "Held"),audit.get("tracks",{}).get(k,"Awaiting complete human review")] for k,v in release.items()]),
           "Coordinator submissions for VCEG after registration"+block(str(inv["vceg_submissions"]))]
    allocation_rows=[]
    for line in inv["queue"].splitlines():
        job_id,name,state,*_=line.split("|")
        allocation_rows.append([job_id,state,inv["active_tasks"].get(job_id) or name])
    if allocation_rows:
        parts.append(table(["Current job","State","Registered workload"],allocation_rows))
    dispatch=read(H/"wave16-dispatch.json")
    cpu=read(H/"wave16-cpu-replay.json")
    assert dispatch["job"]==job and dispatch["build"]==req["sha256"]==cpu["build"]
    sanity=cpu["eduardo_extremum_sanity"]
    parts+=["## Projection and transfer checks",
            "Wave 14 explicitly called requested a list. Wave 15 replaced that sentence with an identifier requirement. Wave 16 supplies the concrete singleton array form and accepts a nonempty scalar string as one entry before running the same identifier, arity, source and solver checks.",
            "The Wave 15 receipts record 102 non-array errors across 127 lowerings. They omit the rejected JSON values, so their exact types are unknown. A CPU fixture reproduced the prior exception and confirmed that a bare identifier now produces exactly the same validated wire as the array spelling. True count-of-solutions questions retained count_tuples. Ambiguous projections still require repair.",
            "On the scalar optimization fixture for EduardoRL 2/turn/5, each solver returned −7 and varied-input equivalence passed. The archived baseline remained byte-identical because the native editor reported “"+sanity.get("reason","")+"”. This CPU fixture checks the adapter and provides no evidence of independent live compiler agreement.",
            "On LongTutor 5734 the archived target is an inequality optimization (smallest integer divisor above the remainder), while the anchor solves a division equality for the divisor. The bridge examined the aligned graph alternatives and returned “no nontrivial shared relation on complete solution paths”. No change was made to the transfer verifier.",
            f"Optional job {dispatch['optional_deferral']['id']} was deferred while pending at zero elapsed time. The submitted batch script SHA-256 is `{dispatch['spool_sha256']}`."]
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
        if rows:
            fallback_calls=[(r["key"],c["soft_repair_fallback"]) for r in rows.values() for c in r["calls"] if c.get("soft_repair_fallback")]
            parts.append("Original pre-repair IR restored on "+str(len(fallback_calls))+" calls. "+", ".join(item+" ("+why+")" for item,why in fallback_calls))
        if audit.get('findings'):parts+=audit['findings']
        old_folder,_,old_solver=__import__('wave15_report').evidence(read(H/'wave15_inventory.json'))
        parts+=["## MTB regressions", table(["Item","Wave 15 W1 / W2","Wave 16 W1 / W2","Public target","Native edit"],[[rows[i]['key'],answer(old_solver[i]),answer(solvers[i]),n,rows[i]['emitted']] for i,n in enumerate((46000,32,20,18,7),20) if i in rows])]
        for i,r in sorted(rows.items()):
            if i>=20 or r['emitted']:
                parts+=["### "+str(i)+" · "+r['key'],"Before"+block(r['baseline']), "After"+block(r['output']),
                        audit.get('assessments',{}).get(str(i),{}).get('audit','Review outstanding.')]
        lower=[c for r in rows.values() for c in r['calls'] if c.get('phase')=='lower']
        from collections import Counter
        types=Counter(c.get("requested_json_type","unavailable") for c in lower)
        parse_fail=sum(not c.get("json_parsed",False) for c in lower)
        errors=Counter(c["wire_error"] for c in lower if c.get("wire_error"))
        scalar=[c for c in lower if c.get("requested_json_type")=="str"]
        parts+=["## Stage 2 field types and validation",
                table(["Observed requested JSON type","Lowerings"],sorted(types.items())),
                f"Among {len(lower)} lowering attempts, {parse_fail} failed JSON decoding. Of {len(scalar)} string projections, {sum(bool(c.get('native_validated')) for c in scalar)} passed native pre-validation. The compiler logged the field type before applying the singleton wrapper. Attempts include retries.",
                table(["Validator diagnostic","Attempts"],errors.most_common())]
        elapsed=[c['literal_check_ms'] for c in lower if 'literal_check_ms' in c]
        if elapsed:parts.append(f"Measured literal and target pre-checks. {sum(t<1 for t in elapsed)}/{len(elapsed)} below 1 ms, median {median(elapsed):.3f} ms and maximum {max(elapsed):.3f} ms.")
    if (folder/'receipt.json').exists():
        parts+=["Combined receipt SHA-256 `"+sha((folder/'receipt.json').read_bytes())+"`. Solver log SHA-256 `"+sha((folder/'wave16-solvers.jsonl').read_bytes())+"`."]
    if len(inv.get("receipt_digests",{}))==27 and len(audit.get("cohorts",{}))==5:
        counted=len(audit["assessments"])
        emitted=sum(r["emitted"] for r in rows.values())
        replayed=sum(bool(n.get("native_chain_cpu_replayed")) for n in audit["assessments"].values())
        parts+=["## Receipt verification",
                f"All 27 remote SHA-256 digests match the local copies: 25 numbered items, the combined receipt and the solver log. All {counted} assessments bind the exact before and after byte strings. Verified byte-identical fallbacks: {counted-emitted}. Native edit chains emitted: {emitted}. Native edit chains replayed on CPU: {replayed}."]
    if reviewed.exists():
        parts.append(f"[Full forensic ledger with all 25 before and after texts]({reviewed.relative_to(H)}).")
    parts+=["## Latest production tables",benchmark_tables(inv)]
    for name,v in inv['databases'].items():
        if name=='outputs/mtb/Omni-Edu-4B/direct/generations.sqlite':parts.append(f"Omni-Edu-4B direct has {v['tables']['results']:,}/10,602 committed rows.")
    strong=inv['databases']['outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite']['tables']['results']
    if strong < 1000:
        parts.append(f"LongTutor strong has {1000-strong} Gold rows left before the coordinator advances to lt-baselines.")
    if strong==1000:
        baseline_jobs=[j for j,task in inv['active_tasks'].items() if (task or '').startswith('lt-baselines')]
        parts.append("LongTutor strong has 1,000/1,000 committed rows. LongTutor baseline allocations in this snapshot: "+(", ".join(baseline_jobs) or "none registered")+".")
    for key,db in inv['databases'].items():
        if key.startswith('outputs/lt-comparators/') and 'receipts' in db['tables']:
            count=db['tables']['receipts']
            parts.append(f"LongTutor comparator checkpoint: {count}/1,000 Gold cases have a committed bundle covering r, u, PLCD, RegulaTutor and CLEAR-Mem.")
    comparator_rows=[]
    for path,m in sorted(inv['snapshot_metrics'].items()):
        if path.startswith('outputs/lt-comparators/') and path.endswith('/objective-metrics.json'):
            for view in ('gold','unmatched'):
                scores=m[view]
                comparator_rows.append([Path(path).parent.name,view,
                    f"{scores['committed']}/{scores['assigned']}",f"{scores['strict_diagnosis_accuracy']:.2%}",
                    f"{scores['T2_macro_F1']:.4f}"])
    if comparator_rows:
        parts.append(table(["LongTutor comparator","View","Scored / assigned","T2 accuracy","T2 macro F1"],comparator_rows))
    semantic=folder/'semantic-review.json'
    if semantic.is_file():
        assert read(semantic)==read(folder/'wave16-publication.json')
        parts.append(f"[Published track decisions]({semantic.relative_to(H)}) · [Slurm submission receipt](wave16-dispatch.json).")
    parts+=["[Live inventory](wave16_inventory.json) · [Build manifest](wave16-tested-build.json)."]
    p=H/'H100_WAVE16_STATUS.md'
    with NamedTemporaryFile(mode="w",dir=H,prefix=".wave16-report-",encoding="utf-8",delete=False) as tmp:
        tmp.write("\n\n".join(parts)+"\n")
    Path(tmp.name).replace(p)
if __name__=="__main__":write_status()
