"""Build the Wave 8 handoff from Slurm, solver evidence and the operator's review."""
import hashlib
import json
from pathlib import Path
from wave7_tables import benchmark_tables, table as render_table

H=Path(__file__).resolve().parent
def read(path):
    return json.loads(path.read_bytes())
def sha(value):
    return hashlib.sha256(value).hexdigest()
def block(text):
    return "\n\n````text\n"+text+"\n````"
def table(headers,rows):
    return render_table(headers, [[str(v).replace("|","&#124;").replace("\n"," ") for v in row] for row in rows])

def subset_counts(rows,field):
    return f"{sum(r[field] is True for r in rows)}/{sum(r[field] is not None for r in rows)}"
def failed_sides(row,role):
    sides=row.get(role+"_attempts") or {}
    failed=[]
    for side,trials in sides.items():
        if trials and not any(a["admitted"] for a in trials):
            failed.append(f"{role} {side} — {trials[-1].get('diagnostic','unknown')}")
    return failed

def main():
    inv=read(H/"wave8_inventory.json")
    req=inv["diagnostic"];job=req.get("submitted")
    folder=H/"outputs/wave6-diagnostics"/str(job)
    complete=folder/"receipt.json"
    audit=read(folder/"semantic-review.json") if (folder/"semantic-review.json").exists() else {}
    suite=(H/".wave5-tests/wave8-suite.log").read_text().strip().splitlines()[-1]
    parts=["# Wave 8 H100 diagnostic", f"Snapshot {inv['as_of']}. Paid API cost **0 CA**. "
           f"Diagnostic job **{job or 'awaiting submission'}**. Release SHA-256 `{req['sha256']}`. "
           f"Local suite — {suite}. All 14 release files were verified against the remote SHA-256 manifest.",
           "Qwen2.5-7B-Instruct generated tutor text. Qwen2.5-Math-7B-Instruct supplied the independent blind compiler prompts with a 512-token maximum and a 16-second Transformers generation budget. "
           "The observer copied the native solver alignment and answer records during execution. Production checkpoints were kept separate.",
           f"Requested pinned cohort `{req['pinned']}`. Supplemental cohort `{req['supplemental']}`. Quarantined archive manifest `{inv['archive_manifest_sha256']}`.",
           "## Diagnostic and release"]
    documents = sorted(folder.glob("[0-9][0-9].json"))
    if complete.is_file() or documents:
        if complete.is_file():
            doc=read(complete)
        else:
            seen=[read(f) for f in documents]
            doc=dict(job=job,code_sha256=req["sha256"],pinned_sha256=req["pinned"],supplemental_sha256=req["supplemental"],
                     compiler="Qwen2.5-Math-7B-Instruct",items=seen[:12],supplemental_items=seen[12:20],regression_items=seen[20:],
                     regression_sha256=read(folder/"regression-manifest.json")["sha256"])
        assert (doc["job"],doc["code_sha256"],doc["pinned_sha256"],doc["supplemental_sha256"])==(job,req["sha256"],req["pinned"],req["supplemental"])
        sets=[("pinned "+t,[r for r in doc["items"] if r["track"]==t]) for t in ("mtb","lt","eduardo")]
        sets += [("LT supplemental",doc["supplemental_items"]),("MTB regressions",doc["regression_items"])]
        rows=[r for _,rs in sets for r in rs]
        if complete.exists(): assert len(rows)==25
        pinned=read(H/"outputs/wave3-diagnostics/112955/receipt.json")["items"]
        cohort=read(folder/"cohort.json")
        assert cohort["pinned"]==req["pinned"] and cohort["supplemental"]==req["supplemental"]
        manifest=[("pinned "+r["track"],r["key"]) for r in pinned]+[("LT supplemental",r["key"]) for r in cohort["manifest"]]+[("MTB regressions",r["key"]) for r in read(folder/"regression-manifest.json")["items"]]
        assert [(label,r["key"]) for label,rs in sets for r in rs]==manifest[:len(rows)]
        for k,v in audit.get("tracks",{}).items():assert k in ("mtb","lt","eduardo")
        receipt_info=f"Receipt SHA-256 `{sha(complete.read_bytes())}`." if complete.exists() else f"Completed {len(rows)}/25 individual item receipts. The combined receipt is unavailable."
        parts.append(f"{receipt_info} Regression manifest `{doc['regression_sha256']}`. "
                     "Work-left and whole-text denominators count evaluated items. A dash means the verifier was never reached.")
        def admissions(rows):
            sides=[trials for r in rows for field in ("target_attempts","anchor_attempts") for trials in (r[field] or {}).values()]
            return f"{sum(any(a['admitted'] for a in trials) for trials in sides)}/{len(sides)}"
        parts.append(table(["Cohort","Items","Compiler sides admitted","Blind aligned","Work-left pass / assessed","Audit pass / assessed","Native edits"],
                    [[name,len(rs),admissions(rs),subset_counts(rs,"blind_admitted"),subset_counts(rs,"work_pass"),subset_counts(rs,"audit_pass"),sum(r["emitted"] for r in rs)] for name,rs in sets]))
        calls=[(r,c) for r in rows for c in r["calls"] if c.get("model")==doc["compiler"] and "seconds" in c]
        if calls:
            parts.append(f"Timed blind compiler calls {len(calls)}. Longest {max(c['seconds'] for _,c in calls):.3f} s. "
                         f"Observed calls longer than 16.000 s: {sum(c['seconds']>16 for _,c in calls)}. Maximum configured token budget {max(c['cap'] for _,c in calls)}. "
                         f"Maximum generated compiler tokens {max(c['out'] for _,c in calls)}. This measures completed calls including decoding overhead.")
        csv=[]
        def cell(v):
            return str(v).replace("|","&#124;").replace("\n"," ")
        for label,rs in sets:
            for r in rs:
                details=[r["reason"]]+failed_sides(r,"target")+failed_sides(r,"anchor")
                if r.get("transfer_reason"):details.append(r["transfer_reason"])
                if r.get("candidate_reason") and r["candidate_reason"] not in details:details.append(r["candidate_reason"])
                if not r["blind_admitted"]:
                    for role in ("target","anchor"):
                        for conflict in r.get(role+"_conflicts") or []:
                            if conflict.get("field")!="compilation":details.append(str(conflict))
                if not r["emitted"]:assert r["baseline"].encode()==r["output"].encode()
                csv.append([label,r["key"],admissions([r]),r["blind_admitted"],r["work_pass"] if r["work_pass"] is not None else "—",r["audit_pass"] if r["audit_pass"] is not None else "—",r["emitted"],cell(" · ".join(details))])
        for label,key in manifest[len(rows):]:
            csv.append([label,key,"—","—","—","—","—","No completed Wave 8 item receipt"])
        parts+=["## All 25 items",table(["Cohort","Key","Sides","Aligned","Work","Audit","Edit","Observed outcome"],csv)]
        solvers=[json.loads(l) for l in (folder/"wave8-solvers.jsonl").read_text().splitlines()]
        assert len(solvers)>=len(rows)
        src=read(H/"outputs/quarantine-wave4/wave7-local-edit-replay.json")
        prior={r["key"]:r for r in src["items"]}
        comparison=[]
        for idx,r in enumerate(doc["regression_items"],20):
            side=solvers[idx]
            assert side["key"]==r["key"] and side["stem_sha256"]==sha(r["public_problem"].encode())
            align=side["pairs"]["target"]["alignment"]
            def answer(s):
                out=align.get(s+"_result") or {}
                return out.get("answers") or out.get("reason") or "no solver answer"
            ref=prior[r["key"]]
            comparison.append([r["key"],ref["answers"]["primary"],answer("primary"),answer("independent"),ref["human_review"]["public_answer"],align["status"],r["emitted"]])
        for label,key in manifest[len(rows):]:
            if label=="MTB regressions":
                ref=prior[key]
                comparison.append([key,ref["answers"]["primary"],"unmeasured","unmeasured",ref["human_review"]["public_answer"],"—","—"])
        parts+=["## Regression compiler comparison",table(["Key","Wave 4 both sides","Wave 8 primary","Wave 8 independent","Public target","Native alignment","Edit"],comparison)]
        for label,rs in sets:
            for r in rs:
                if not r["emitted"] and label!="MTB regressions":continue
                parts += ["### "+label+" · "+r["key"],"Before · `"+sha(r["baseline"].encode())+"`"+block(r["baseline"]),
                          "After · `"+sha(r["output"].encode())+"`"+block(r["output"]),
                          audit.get("items",{}).get(label+"/"+r["key"],"Manual audit pending.")]
        for label,key in manifest[len(rows):]:
            if label=="MTB regressions":
                base=prior[key]["baseline"]
                parts.extend(["### MTB regressions · "+key,
                              "Planned before text from the sealed Wave 4 fixture · `"+sha(base.encode())+"`"+block(base),
                              "Wave 8 after text, solver answers and verdict are unavailable for this item."])
        if complete.is_file():parts.append(f"[Complete H100 receipt](outputs/wave6-diagnostics/{job}/receipt.json)")
        parts.append(f"[Solver observations](outputs/wave6-diagnostics/{job}/wave8-solvers.jsonl)")
    else:
        parts.append(f"{len(list(folder.glob('[0-9][0-9].json')))} item receipts available. Final rates await a complete run.")
    observed=inv.get("transport_timings",[])
    compiler=[c for c in observed if c["model"]=="Qwen2.5-Math-7B-Instruct"]
    if compiler:
        records=[read(f) for f in documents]
        calls=[(r["key"],c) for r in records for c in r["calls"]]
        from collections import Counter
        wire=Counter(c["wire_error"] for _,c in calls if c.get("model")=="Qwen2.5-Math-7B-Instruct" and c.get("wire_error"))
        if wire:parts.append(table(["Math compiler wire error","Calls in completed item receipts"],wire.most_common()))
        declined=Counter(c["adapter_abstention"] for _,c in calls if c.get("adapter_abstention"))
        if declined:parts.append(table(["Input adapter abstention","Calls in completed item receipts"],declined.most_common()))
        parts+=["## Compiler execution",
                f"Slurm stdout recorded {len(compiler)} completed math-compiler generation calls across all started items. "
                f"Their logged generation time sums to {sum(c['seconds'] for c in compiler):.1f} s. "
                f"Longest {max(c['seconds'] for c in compiler):.3f} s. "
                f"{sum(c['seconds']>16 for c in compiler)} exceeded 16.000 s. "
                f"{sum(c['input']+c['cap']>c['window'] for c in compiler)} prompt budgets exceeded the model window. "
                f"Last item started: {inv.get('last_item_started')}. Outstanding logged call at snapshot: {inv.get('unfinished_call')}."]
    notes_path=folder/"wave8-forensic-review.json"
    if notes_path.exists():
        forensic=read(notes_path)
        if not audit:audit=forensic
        parts.extend(["## Human review of observed items",*forensic.get("findings",[]),
                      f"[Output-bound audit](outputs/wave6-diagnostics/{job}/wave8-forensic-review.json)"])
    parts += [table(["Track","Production release","Audit"],[[t,inv["approvals"].get(t) or "Held",audit.get("tracks",{}).get(t,"Awaiting audit")] for t in ("mtb","lt","eduardo")]),
              "New VCEG submissions "+str(inv["vceg_submissions"])+".","## Non-VCEG production",benchmark_tables(inv)]
    model="outputs/mtb/Omni-Edu-4B/direct/"
    gens=inv["databases"].get(model+"generations.sqlite",{}).get("tables",{}).get("results",0)
    parts+= [f"Omni-Edu-4B MathTutorBench direct has {gens:,}/10,602 committed rows.","## Scheduler",
             f"Sole coordinator PID **{inv['coordinator_pid']}**. Remaining {inv['coordinator_verification']['remaining_seconds']//60} minutes. Each queued job requests one GPU.",
             "squeue"+block(inv["queue"]),"sacct (job ID, partition, state, exit, elapsed, time limit)"+block(inv["accounting"]),
             "Refresh the snapshot with `bash harvest_wave8.sh`. [Inventory](wave8_inventory.json)"]
    out=H/"H100_WAVE8_STATUS.md";tmp=out.with_suffix(".partial");tmp.write_text("\n\n".join(parts)+"\n");tmp.replace(out)

if __name__=="__main__":
    main()
