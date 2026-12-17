"""Verify frozen artifacts, exact logical call identities, transport attempts and boundary evidence."""
import json
import os
from pathlib import Path
import subprocess
from collections import Counter, defaultdict
from runner import HERE,ROOT,CAP,MODELS,connect,read,save,sha
from run_factorial_judges import EXPORT,jobs
def outside():
    files={}
    for base,dirs,names in os.walk(ROOT):
        dirs[:]=[d for d in dirs if Path(base,d)!=HERE]
        for name in names:
            p=Path(base,name)
            try: s=p.lstat()
            except FileNotFoundError:continue
            files[str(p.relative_to(ROOT))]=[s.st_size,s.st_mtime_ns]
    return files
def verify():
    with connect() as db:
        integrity=db.execute("PRAGMA integrity_check").fetchall()
        attempts=db.execute("SELECT k,state,http,total,usage,reservation,returned FROM attempts ORDER BY id").fetchall()
    counts=Counter()
    revisions=Counter()
    ledger=defaultdict(Counter)
    valid=[]
    unresolved=[]
    rejects=sum(http==400 for _,_,http,*_ in attempts)
    for i,(k,state,http,total,raw,reservation,returned) in enumerate(attempts,1):
        stage=k.split('/')[0]
        row=ledger[stage]
        row["attempts"]+=1
        if total is None:
            unresolved.append(i)
            row["unresolved_reserved"]+=reservation
        elif raw:
            u=json.loads(raw)
            assert total==u["total_tokens"]==u["prompt_tokens"]+u["completion_tokens"]
            for field in ("total_tokens","prompt_tokens","completion_tokens"):row[field]+=u[field]
            for label,inside,field in (("reasoning_tokens","completion_tokens_details","reasoning_tokens"),
                                       ("cached_tokens","prompt_tokens_details","cached_tokens")):
                value=(u.get(inside) or {}).get(field,u.get(field))
                if value is not None:row[label]+=value
                else:row[label+"_unreported_calls"]+=1
            revisions[returned]+=1
        else:assert total==0
        if stage!="gen" and state=="valid":
            valid.append(k)
            counts["/".join(k.split("/")[:2])]+=1
    git=subprocess.run(["git","--no-optional-locks","status","--porcelain=v1","--untracked-files=all","--",".",":(exclude)audit/v3_vceg/v3/p2_factorial/**"],cwd=ROOT,capture_output=True,text=True)
    before=read("outside_before.json")
    after=outside()
    changes=sorted(k for k in before.keys()|after.keys() if before.get(k)!=after.get(k))
    sibling_dirs=("audit/v3_vceg/v3/p1_supply_24/","audit/v3_vceg/v3/h100_benchmarks/")
    outside_other=[path for path in changes if not path.startswith(sibling_dirs)]
    files={n:sha((HERE/n).read_bytes()) for n in ("stimuli_freeze.json",EXPORT,"p2_factorial_metrics.json","P2_FACTORIAL_REPORT.md","P2_CAUSAL_ESTIMANDS.md") if (HERE/n).is_file()}
    expected={j[0] for j in jobs()} if "stimuli_freeze.json" in files else set()
    complete=len(valid)==2240 and set(valid)==expected
    usage=sum(v["total_tokens"] for v in ledger.values())
    reserved=sum(v["unresolved_reserved"] for v in ledger.values())
    stage_states=Counter((k.split("/")[0],state) for k,state,*_ in attempts)
    cohort=read("cohort.json")
    generation_families=sorted({int(k.split("/")[1]) for k,*_ in attempts if k.startswith("gen/")})
    status=dict(generation_families=len(generation_families),selected_families=len(cohort),
                generation_calls=ledger["gen"]["attempts"],generation_repairs=ledger["gen"]["attempts"]-len(generation_families),
                stages_by_status={stage:{state:count for (name,state),count in stage_states.items() if name==stage} for stage in ledger},
                usage_note="The reported total includes cached prompt tokens and hidden reasoning inside completion tokens. Uncertain delivery without usage keeps the full reservation.",
                git_scope_note="The outside metadata snapshot also sees concurrent sibling writes. Git status is unavailable when the tree has no repository metadata.",
                sqlite_integrity=integrity[0][0],logical_judges_complete=complete,valid_judge_counts=counts,
                call_attempts=len(attempts),http_400=rejects,provider_reported_total=usage,unresolved_attempt_ids=unresolved,
                usage_upper_bound=usage+reserved,cap=CAP,stages=ledger,revisions=revisions,sha256=files,
                git_status_exit=git.returncode,git_status=git.stdout if git.returncode==0 else git.stderr.strip(),
                outside_metadata_changes=changes,outside_snapshot_entries=len(before),tests=read("test_receipt.json") if (HERE/"test_receipt.json").is_file() else None)
    status["outside_changes_excluding_concurrent_workstreams"]=outside_other
    status["outside_changes_excluding_concurrent_count"]=len(outside_other)
    status["concurrent_changes_by_directory"]={prefix:sum(p.startswith(prefix) for p in changes) for prefix in sibling_dirs}
    if EXPORT in files:
        rows=[json.loads(line) for line in (HERE/EXPORT).read_text().splitlines()]
        status["h100_export_rows"]=len(rows)
        assert len(rows)==360 and len({(r["rank"],r["C"],r["A"],r["E"]) for r in rows})==360
        for r in rows:
            assert json.loads(r["prompt"])==dict(problem=r["target"],record=r["evidence_panel"])
            assert r["response_cell"]==r["candidate"] and r["response_baseline"]==r["baseline"]
        if (HERE/"judge_protocol.json").exists():
            assert read("judge_protocol.json")["freeze_sha"]==files["stimuli_freeze.json"]
    if "P2_CAUSAL_ESTIMANDS.md" in files:
        metrics=read("p2_factorial_metrics.json")
        assert len(metrics["rows"])==sum(1 for line in (HERE/"P2_FACTORIAL_REPORT.md").read_text().splitlines() if line.startswith(("| gemini-","| gpt-","| pooled |")))-3
        assert (HERE/"P2_CAUSAL_ESTIMANDS.md").read_text().count("\n| ") - 1 == metrics["holm_family"]//3
        status["tested_provider_contrasts"]=metrics["holm_family"]
        status["analysis_rows"]=len(metrics["rows"])
    save("verification_receipt.json",status)
    return status
if __name__=="__main__":
    r=verify()
    print(json.dumps({k:r[k] for k in ("logical_judges_complete","call_attempts","http_400","provider_reported_total","usage_upper_bound")}))
    if not (r["logical_judges_complete"] and r["sqlite_integrity"]=="ok" and r["usage_upper_bound"]<=CAP and len(r["sha256"])==5
            and not r["http_400"] and r["tests"] and r["tests"]["passed"]):raise SystemExit(1)
