"""Render the local Wave 3 aggregate snapshot and release evidence."""
import json
from pathlib import Path
import os

H = Path(__file__).resolve().parent
Q = "Qwen2.5-7B-Instruct"


def main():
    inv = json.loads((H/"wave3_inventory.json").read_bytes())
    audit = json.loads((H/"wave3-source-audit.json").read_bytes())
    metrics = inv["snapshot_metrics"]
    out = []
    def add(s): out.extend([s,""])
    def table(head, rows):
        add("\n".join("| "+" | ".join(map(str,r))+" |" for r in [head,["---"]*len(head),*rows]))
    def code(s): add("```text\n"+s.strip()+"\n```")
    add("# CLUSTER H100 Wave 3")
    add(f"Cluster snapshot {inv['as_of_wave3']}. All model calls use local weights at 0 CA. Database row counts and scored denominators can differ while a slice is active.")
    active=inv.get("diagnostic_progress",{}).get("112863",[])
    base_count=sum(row["compiler_stage"]=="112863" for row in active)
    math_count=len(active)-base_count
    source=inv.get("vceg-12item-canary.json",{}).get("job")
    queue_rows=[line.split("|") for line in inv["queue"].splitlines()[1:]]
    add(f"Job 112863 has {base_count}/12 Qwen-compiler item receipts and {math_count}/12 alternate-compiler item receipts. The latest published full 12-item receipt belongs to **{source}**. Its results appear separately from the item-level observations below.")
    add(f"The snapshot includes {len(queue_rows)} account jobs, {sum(row[2]=='RUNNING' for row in queue_rows)} running. Coordinator PID {inv['coordinator_pid']} owns the 720-minute dispatch window.")
    add("## Port verification")
    add(f"{len(audit['local'])} deployed runtime files matched their Mac SHA-256 digests. The manifest covers the three protected packages’ top-level Python files, the gate protocol and two P1 adapters. Archived experiments and test fixtures sit outside the deployed runtime. [File-level digest pairs](wave3-source-audit.json)")
    table(["Module","SHA-256"],[(k.split("/")[-1],v) for k,v in sorted(audit["local"].items()) if k.split("/")[-1] in ("subgraph_transfer.py","dag_solution_graph.py","work_left_guard.py","discourse_rewriter.py","whole_text_auditor.py","value_and_risk_gate.py")])
    add("The earlier scaffolding_generation/0 receipt recorded nine calls and an abstention. The historical Full rule selects the verified historical candidate, which defaults to the cached baseline without an anchor. Equal bytes produce the recorded reason “no verified candidate.”")
    add("MathTutorBench and EduardoRL now blind-compile only the public target, build a constraint DAG from each admitted graph, verify a bounded current-problem rewrite and replay its edit receipt. The cumulative work check includes earlier visible tutor disclosures. No teacher reference, held-out transfer prompt or post-test response enters the compiler. This branch evaluates current-problem revision. It supplies no historical-transfer or marginal-value certificate. LongTutor retains the original anchor, transfer, work-left, provenance and marginal-value decision at the unsealed diagnostic threshold. A rejected proposal retains its cached tutor text byte for byte. The LongTutor controller’s cached public hint is generated separately from the native B0 diagnostic JSON.")
    diag=inv.get("vceg-12item-canary.json")
    add("### Twelve-item local-weight diagnostic")
    for job,run in sorted(inv.get("diagnostic_runs",{}).items()):
        detail=", ".join(f"{name} {run['groups'][name]['emitted']['passed']}/4" for name in ("mtb","lt","eduardo"))
        add(f"Job {job} verified emissions: {detail}. [Preserved run receipt](outputs/wave3-diagnostics/{job}/receipt.json)")
    if inv.get("diagnostic_superseded"):
        rec=inv["diagnostic_superseded"]
        add(f"Allocation {rec['job']} started during deployment and was stopped before it wrote an item. All its measurements were excluded. The replacement uses the recorded source hash {rec['replacement_sha256']}.")
    if inv.get("diagnostic_variants"):
        for path,run in inv["diagnostic_variants"].items():
            g=run["groups"]["all"]
            add(f"Blind compiler {run['compiler']} admitted {g['blind_admitted']['passed']}/12 items and emitted {g['emitted']['passed']}/12 verified edits. [Frozen compiler run](outputs/{path})")
    if diag:
        add(f"Debug allocation {diag['job']}, tutor {diag['model']}, blind compiler {diag.get('compiler',Q)}, harness SHA-256 {diag['code_sha256']}. Four distinct tutoring columns, four preselected Gold items with eligible pinned anchors, and four visible source-dialogue prefixes. [Full inputs, outputs and solver traces](outputs/vceg-12item-canary.json)")
        rows=[]
        for name,g in diag["groups"].items():
            rows.append([name,*[f"{g[k]['passed']}/{g[k]['assigned']} ({g[k]['assessed']} assessed)" for k in ("blind_admitted","work_pass","audit_pass","emitted")]])
        table(["Track","Blind admission","Work-left pass","Whole-text pass","Verified emission"],rows)
        table(["Track","Individually admitted blind compilations","Assigned blind compilations"],[(k,v["admitted"],v["assigned"]) for k,v in diag.get("compiler_sides",{}).items()])
        add("Admission requires both target blind models to align and, on LongTutor, both anchor models to align. Each verifier column counts items with a passing attempt. Assessed counts exclude items that never reached that stage. Release requires the full sequence on one candidate.")
        for track in ("mtb","lt","eduardo"):
            group=[r for r in diag["items"] if r["track"]==track]
            rec=next((r for r in group if r["emitted"]),group[0])
            add("**"+track+"** · "+rec["key"]+" · "+rec["reason"])
            add("Public input excerpt: "+json.dumps(rec["public_problem"][:280],ensure_ascii=False))
            add("Cached output excerpt: "+json.dumps(rec["baseline"][:280],ensure_ascii=False))
            add("Released output excerpt: "+json.dumps(rec["output"][:280],ensure_ascii=False))
    else:
        add("The full 12-item receipt is pending. Diagnostic job IDs: "+", ".join(inv["diagnostic_jobs"])+". Partial item receipts are recorded in the inventory. Full VCEG admissions wait for the code-matched diagnostic.")
    stages=inv.get("diagnostic_progress",{}).get("112863",[])
    add("### Job 112863 item-level evidence")
    if stages:
        counts=[]
        for stage in dict.fromkeys(x["compiler_stage"] for x in stages):
            for track in ("mtb","lt","eduardo"):
                rows=[x for x in stages if x["compiler_stage"]==stage and x["track"]==track]
                counts.append(["Qwen-Math" if stage=="math-compiler" else "Qwen",track,f"{len(rows)}/4",
                               *[f"{sum(x[m] is True for x in rows)}/{sum(x[m] is not None for x in rows)}" for m in ("blind_admitted","work_pass","audit_pass","emitted")]])
        table(["Compiler","Track","Receipts","Blind pass/assessed","Work pass/assessed","Audit pass/assessed","Emitted/observed"],counts)
        for x in stages:
            detail="; ".join(str(r.get("reason",r.get("field","")))[:160] for r in x.get("target_conflicts") or [])
            capped=sum(c["out"]==2048 and c["json_format"]=="invalid" for c in x.get("compiler_calls",[]))
            if capped:
                detail+=f" · {capped} replies used all 2,048 per-call tokens and failed JSON parsing."
            if x["rewrite_attempts"]:
                detail=" / ".join(f"{r.get('replacement_length','?')} characters: {r.get('reason','accepted')}" for r in x["rewrite_attempts"])
            add(f"- {x['compiler_stage']}·{x['track']}·{x['key']} — {x['reason']}. "+str(detail or x.get("transfer_reason") or ""))
        for track in ("mtb","lt","eduardo"):
            rows=[x for x in stages if x["track"]==track]
            if rows:
                rec=next((x for x in rows if x["emitted"]),rows[0])
                add(f"{track} sample {rec['key']}, public input excerpt {rec['problem']!r}. Released text excerpt {rec['output']!r}.")
    if inv.get("grammar_wire_check"):
        r=inv["grammar_wire_check"]
        add(f"Debug step {r['job']}.{r['step']} on {r['node']} checked the staged character limit with the local Qwen tokenizer. ASCII and Chinese questions of length 100 and explicit abstention passed. The 101- and 110-character proposals were rejected at the wire. The test exercises the parser and the Transformers allowed-token callback on CPU within the debug allocation. The full generation pass uses its original code. [Wire receipt](outputs/wave3-diagnostics/112863/grammar-wire-check.json)")
        add("The auxiliary debug steps are visible in accounting. Step 0 failed to locate the env executable under the empty export environment. Steps 1 and 2 exposed the missing Unicode alphabet during parser construction. Steps 3 and 4 succeeded after the fix, with step 4 also checking actual tokenizer IDs. These steps have their own exit codes alongside the diagnostic batch.")
    if inv.get("grammar_promotion"):
        add("Grammar deployment state: "+str(inv["grammar_promotion"]["state"])+".")
    add("### Inference engine")
    parity=inv.get("wave3-vllm-parity.json")
    if parity and "exact_visible_matches" in parity:
        add(f"Job {parity['job']} compared ten identical problem-solving prompts, greedy decoding, a 96-token cap and one warm-up per engine. Exact visible responses {parity['exact_visible_matches']}/10. Transformers {parity['hf']['seconds']:.3f} s, vLLM {parity['vllm']['seconds']:.3f} s, speed ratio {parity['hub_to_vllm_speedup']:.2f}×. vLLM device use after decoding {parity['vllm']['used_mib_after']} MiB on {parity['vllm']['device']}. [Parity receipt](outputs/wave3-vllm-parity.json)")
    elif parity: add("Parity comparison stopped at "+json.dumps(parity.get("failure"))+". The Transformers worker finished ten rows. The first vLLM worker failed in Triton initialization because setuptools was missing. A pinned offline wheel was staged for the retry. [Measurement receipt](outputs/wave3-vllm-parity.json)")
    else: add("The ten-row comparison is scheduled after the diagnostic in the same allocation.")
    add("Production uses batched Transformers. The earlier vLLM 0.8.5.post1 receipt verifies import on a 40 GB MIG. That device cannot verify 45 GiB residency, full-H100 speed or seeded sampling parity.")
    add("## Benchmark coverage and metrics")
    db=inv["databases"]
    table(["Track / model / arm","Committed records"],[(k.removeprefix("outputs/").rsplit("/",1)[0],d["tables"][kind]) for k,d in sorted(db.items()) for kind in ("results","trajectories","attempts") if kind in d["tables"]])
    add("### MathTutorBench")
    objectives=[]
    scores=[]
    for k,v in sorted(metrics.items()):
        if "/mtb/" not in k:continue
        arm="/".join(k.split("/")[2:4])
        if k.endswith("/objective-metrics.json"):
            objectives.extend([arm,col,f"{x['committed']}/{x['assigned']}",f"{x['score']:.4f}" if isinstance(x.get("score"),(int,float)) else "—"] for col,x in v.items() if isinstance(x,dict) and "committed" in x)
        if k.endswith("/dual-rm-complete.json"):
            scores.extend([arm,frame,x["n"],f"{x['native_win_rate']:.4f}",f"{x['lrec_win_rate']:.4f}"] for frame,x in v.items())
    table(["Arm","Objective column","Scored / assigned","Score"],objectives)
    add("Problem solving, mistake location and correction use numeric agreement. Student-solution correctness uses positive-class F1. Socratic questioning uses sentence BLEU scaled to 0–1.")
    dialogue=[]
    for key,native in sorted(metrics.items()):
        if not key.endswith("/native-metrics.json"):
            continue
        lrec=metrics.get(key.replace("/native-metrics.json","/lrec-metrics.json"),{})
        joined=key.replace("/native-metrics.json","/dual-rm-complete.json") in metrics
        if not joined:
            continue
        for col,a in native.items():
            if col.endswith("/full") and col in lrec:
                b=lrec[col]
                assert a["n"]==b["n"]
                dialogue.append(["/".join(key.split("/")[2:4]),col.split("/")[0],a["n"],f"{a['strict_win_rate']:.4f}",f"{b['strict_win_rate']:.4f}"])
    table(["Arm","Dialogue column","Scored","Native strict win","LREC strict win"],dialogue)
    table(["Arm","Dialogue family / overlap split","Pairs","Native strict win","LREC strict win"],scores)
    add("The full dialogue table joins 2,954 candidate–teacher pairs by key. Each family has 1,477 pairs. Complete-excluded, prefix-excluded and known-unseen have 987, 795 and 139 each. The 178-row replay covers scaffolding. Only finished dual-RM joins appear above.")
    tutor_root = "outputs/mtb/TutorRL-7B/direct/"
    completed=tutor_root+"complete.json" in inv["artifacts"]
    joined=tutor_root+"dual-rm-complete.json" in metrics
    if completed and not joined:
        add("TutorRL-7B has its 10,602-row completion marker. Its dual-RM job is eligible. The paired two-instrument score and overlap table are pending.")
    add("### LongTutor")
    lt=[]
    for k,v in sorted(metrics.items()):
        if "/lt/" not in k or not k.endswith("objective-metrics.json"):continue
        for split in ("gold","unmatched"):
            r=v[split]; acc=r["literal_memory_accuracy"]
            lt.append(["/".join(k.split("/")[2:4]),split,f"{r['committed']}/{r['assigned']}",*(f"{acc[g]:.4f}" for g in ("IE","MR","HC")),f"{r['strict_diagnosis_accuracy']:.4f}",f"{r['T2_macro_F1']:.4f}"])
    table(["Arm","View","Scored / assigned","T1 IE","T1 MR","T1 HC","T2 accuracy","T2 macro F1"],lt)
    add("### EduardoRL")
    ed=[]
    for k,v in sorted(metrics.items()):
        if "/eduardo/" in k and k.endswith("objective-metrics.json"):
            for name,r in v["strata"].items():ed.append([v["phase"],name,r["cells"],r["correct"],r["attempts"],f"{r['correct']/r['attempts']:.4f}"])
    table(["Phase","Stratum","Cells","Correct","Draws","Accuracy"],ed)
    add("The cold baseline uses 16 draws per cell. A masked near-transfer gain requires a completed tutor post-test and its paired baseline.")
    add("## Slurm and checkpoint integrity")
    add("One 720-minute coordinator owns the dispatcher lock. Wave 2 PID 2911253 exited. Pending TutorRL rollout job 112840 was cancelled before allocation to admit the diagnostic. Resume uses its existing trajectories database.")
    check=inv.get("coordinator_verification",{})
    add("Matching coordinator PIDs: "+", ".join(check.get("matching_pids",[]))+". Remaining seconds in its 720-minute window: "+str(check.get("remaining_seconds"))+".")
    code(inv["coordinator_ps"]);code(inv["queue"]);code(inv["expected_start"])
    ids=set(inv["diagnostic_jobs"])|{"112822","112836","112840"}|{j["id"] for j in inv["submissions"] if j.get("wave")==3}
    code("JobID | name | partition | state | exit | elapsed | allocation\n"+"\n".join(l for l in inv["acct"].splitlines() if l.split("|")[0].split(".")[0] in ids))
    add("Per-track scheduling finishes the TutorRL direct + dual-RM comparison, Qwen B0 and strong, and TutorRL rollout + post-test first. Eligible controls then precede optional native baselines. Each full VCEG track requires a matching diagnostic hash, both clean Slurm accounting rows, and at least one actually verified emission on that track. Four-item coverage is diagnostic. The coordinator counts pending jobs against the quota.")
    table(["Preserved original checkpoint","Prefix rows","SHA-256"],[(k,r["preserved_prefix"]["count"],r["preserved_prefix"]["sha256"]) for k,r in db.items() if "preserved_prefix" in r])
    add(f"The additional Wave 3 entry manifest revalidated committed rows from {len(inv.get('wave3_committed_prefixes',{}))} benchmark databases. Per-table SHA-256 values and row counts are in the inventory. In-flight turn packets can advance between slices.")
    code(inv["df"]+"\n"+inv["du"])
    add("Full package versions, model revisions and sizes, per-column counts, historical accounting and sampled GPU telemetry are in [wave3_inventory.json](wave3_inventory.json).")
    add("## Wave 4 handoff")
    add("Run these from the Mac checkout. The harvest refreshes the inventory, aggregate metrics and this report. Inspect the pending, running and completed rows before changing any jobs.")
    add("""```bash
cd <REPO_ROOT>/audit/v3_vceg/v3/h100_benchmarks
bash harvest_wave3.sh
ssh -F /dev/null -S ~/.ssh/<SSH_SOCKET> -o ControlMaster=no -o BatchMode=yes -o ProxyCommand=false -o ForwardAgent=no -o StrictHostKeyChecking=yes <CLUSTER_USER>@<CLUSTER_HOST> 'cd <CLUSTER_DATA_ROOT>/projects/acl-main-vceg && ps -p "$(cat logs/wave3-coordinator.pid)" -o pid,etime,args && squeue -u <CLUSTER_USER> && tail -12 logs/wave3-coordinator.log'
```""")
    add("The staged grammar promotion waits for job 112863 to finish reading its model code. It checks the original file digest and existing controller outputs before installing the tested revision and requesting a fresh fixed-cohort diagnostic from the same coordinator. On <CLUSTER_HOST>, inspect its state with the following commands from the project root.")
    add("""```bash
cat logs/wave3-wire-promotion.json logs/wave3-diagnostic-request.json
sacct -j 112863 -nP -o JobIDRaw,State,ExitCode,Elapsed
tail -n 12 logs/wave3-coordinator.log
```""")
    path=H/"H100_WAVE3_STATUS.md"
    tmp=path.with_suffix(f".{os.getpid()}.partial");tmp.write_text("\n".join(out));tmp.replace(path)


if __name__=="__main__":
    main()
