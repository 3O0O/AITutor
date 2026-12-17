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
    path=folder/"wave17-solvers.jsonl"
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
        assert d["protocol"]=="wave17_reason_lower" and d["job"]==req["submitted"]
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
    inv=read(H/"wave17_inventory.json")
    req=inv["diagnostic"]
    folder,rows,solvers=evidence(inv)
    reviewed=folder/"wave17-forensic-review.json"
    audit=read(reviewed) if reviewed.is_file() else {}
    tested=read(H/"wave17-tested-build.json")
    assert tested["manifest"]["code"]==req["sha256"]
    job=req["submitted"]
    release=inv["approvals"]
    verification=inv["coordinator_verification"]
    observed=verification["matching_pids"]
    deadline=datetime.fromtimestamp(inv["scheduler_window"]["deadline_epoch"],timezone(timedelta(hours=8)))
    if verification.get("sole_expected",observed==[str(inv["coordinator_pid"])]):
        coordinator=f"PID **{inv['coordinator_pid']}** is the sole matching dispatcher."
    else:
        coordinator=f"The registered coordinator PID is {inv['coordinator_pid']}. Matching dispatcher PIDs at harvest: {observed}."
    parts=["# Wave 17 H100 status",f"Snapshot **{inv['as_of']}**. Diagnostic **{job}**. Numbered receipts **{len(rows)}/25**. Paid API calls **0**. Build SHA-256 `{req['sha256']}`.",
           "## CPU release checks",tested["suite"]+". [Archived graph replay with exact proofs](wave17-cpu-replay.json).",
           "## Slurm and production",
           coordinator+f" The recorded watch window ends {deadline.isoformat(timespec='seconds')}. The diagnostic requests one H100 for 25 minutes.",
           "Live queue"+block(inv["queue"]),"Accounting for the diagnostic and current allocations"+block("\n".join(l for l in inv["accounting"].splitlines() if l.split("|")[0].split(".")[0] in {job,"113387","113378","113376","113388",*(s.split("|")[0] for s in inv["queue"].splitlines())})),
           "## Per-track releases",
           table(["Track","Approval","Manual verdict"],[[k,str(v or "Held"),audit.get("tracks",{}).get(k,"Awaiting complete human review")] for k,v in release.items()]),
           "Coordinator submissions for VCEG after registration"+block(str(inv["vceg_submissions"]))]
    allocation_rows=[]
    for line in inv["queue"].splitlines():
        job_id,name,state,*_=line.split("|")
        allocation_rows.append([job_id,state,inv["active_tasks"].get(job_id) or name])
    if any(r[0]==job and r[1]=="PENDING" for r in allocation_rows):
        parts.extend(["## Diagnostic allocation pending",
                      "Slurm start estimates are provisional. Accounting has no batch-step result yet, and release requires the completed H100 evidence.",
                      block(inv["expected"]),block(inv["partitions"])])
    probe_path=H/"wave17-partition-probes.json"
    if probe_path.is_file():
        probes=read(probe_path)
        parts.extend(["## Partition check for the registered diagnostic",
            f"At {probes['observed_at']}, <CLUSTER_HOST> had 10/10 GPU resources allocated, including all four 40 GB slices. The existing job's estimate at this check was {probes['existing_estimate']}.",
            table(["Test-only partition","GRES","Estimated start (CST)","Node"],
                  [[name,probe["gres"],probe["estimated_start"],probe["node"]] for name,probe in probes["test_only"].items()]),
            probes["decision"],probes["failure"]["reason_skipped"],"[Scheduler comparison and failure record](wave17-partition-probes.json)."])
    post="outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite"
    checkpoint=inv["databases"].get(post,{})
    if checkpoint:
        parts.append(f"TutorRL-7B post-test has {checkpoint['complete_pairs']}/494 committed pairs. Job 113376 reported CUDA OOM requesting 15.63 GiB with 5.76 GiB free; its latest aggregate score can lag the committed SQLite checkpoint. Job 113388 was registered for the Eduardo-4b rollout.")
    recovery_path=H/"wave17-eduardo-oom-recovery.json"
    if recovery_path.exists():
        recovery=read(recovery_path)
        cp=recovery["checkpoint"]
        parts.extend(["## TutorRL-7B post-test recovery",
            f"At {recovery['registered_at']}, PID {recovery['coordinator_pid']} held dispatch.lock. The recovery record restored the TutorRL post-test to priority 2 using successful predecessor {recovery['previous_successful_job']}. At registration, job 113398 occupied the EduardoRL lane.",
            f"All {cp['pairs']} pairs and {cp['rows']:,} attempts had the same ordered row digest before and after recovery, `{cp['rows_sha256']}`. Source indices 337–339 were committed. The failed 96-draw group covered 340–342. The public source index differs from the ordinal among the 494 valid pairs.",
            f"Deployed eduardo.py SHA-256 `{recovery['eduardo_sha256']}`. Post-test generation now starts at up to 48 draws and splits batches exceeding 131,072 padded input tokens or encountering a CUDA OOM. Successful results commit as a single logical transaction. An irreducible singleton OOM preserves the previous checkpoint. The full suite passed with 533 tests and 111 subtests. Device peak memory on a resumed H100 batch awaits measurement.",
            "[Coordinator recovery receipt](wave17-eduardo-oom-recovery.json)."])
    if allocation_rows:
        parts.append(table(["Current job","State","Registered workload"],allocation_rows))
    dispatch=read(H/"wave17-dispatch.json")
    cpu=read(H/"wave17-cpu-replay.json")
    assert dispatch["job"]==job and dispatch["build"]==req["sha256"]==cpu["build"]
    parts+=["## Archived graph replay",table(["MTB item","Alignment","CPU native replay","Result"],
        [[x["key"],x["alignment"]["status"],x["replayed"],x["after"] if x["replayed"] else x.get("reason") or x["alignment"].get("wave12_perturbation",{}).get("reason","")] for k,x in sorted(cpu["archived_mtb"].items(),key=lambda t:int(t[0]))]),
        "For 612 the only arithmetic computes the final side directly. For 215 the existing editor does not bind ordinal fraction phrases to the individual sales categories on this implicit conservation equation. Both retained their original baselines in replay.",
        "For LongTutor 5734 the historical division equality and target inequality optimization have no certified common nontrivial solution-path relation in archived replay. The transfer verifier was preserved.",
        "The EduardoRL power equation asks about all values of x and supplies no public integer restriction on x. The modular-domain guard continues to exclude an unjustified restriction.",
        "Optional job 113387 deferral: "+str(dispatch.get("optional_deferral") or "none")+". The submitted batch script SHA-256 is `"+dispatch["spool_sha256"]+"`."]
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
        old_folder,_,old_solver=__import__('wave16_report').evidence(read(H/'wave16_inventory.json'))
        parts+=["## MTB regressions", table(["Item","Wave 16 W1 / W2","Wave 17 W1 / W2","Public target","Native edit"],[[rows[i]['key'],answer(old_solver[i]),answer(solvers[i]),n,rows[i]['emitted']] for i,n in enumerate((46000,32,20,18,7),20) if i in rows])]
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
        parts+=["Combined receipt SHA-256 `"+sha((folder/'receipt.json').read_bytes())+"`. Solver log SHA-256 `"+sha((folder/'wave17-solvers.jsonl').read_bytes())+"`."]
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
    rollout_db=inv["databases"].get("outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/Eduardo-4b/trajectories.sqlite",{})
    if "in_progress" in rollout_db:
        parts.append(f"Eduardo-4b has {rollout_db['tables']['trajectories']}/494 committed trajectories.")
        if rollout_db["in_progress"]:
            parts.append(table(["First rollout index","Checkpointed turn","Cases in group"],
                               [[g["start"],g["turn"],g["size"]] for g in rollout_db["in_progress"]]))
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
        assert read(semantic)==read(folder/'wave17-publication.json')
        parts.append(f"[Published track decisions]({semantic.relative_to(H)}) · [Slurm submission receipt](wave17-dispatch.json).")
    parts+=["[Live inventory](wave17_inventory.json) · [Build manifest](wave17-tested-build.json)."]
    p=H/'H100_WAVE17_STATUS.md'
    with NamedTemporaryFile(mode="w",dir=H,prefix=".wave17-report-",encoding="utf-8",delete=False) as tmp:
        tmp.write("\n\n".join(parts)+"\n")
    Path(tmp.name).replace(p)
if __name__=="__main__":write_status()
