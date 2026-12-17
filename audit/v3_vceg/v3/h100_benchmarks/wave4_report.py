"""Generate the Wave 4 handoff using receipts belonging to the requested job."""
import json
import hashlib
from pathlib import Path

H=Path(__file__).resolve().parent
r=json.loads((H/"wave4_inventory.json").read_bytes())
out=[]
def add(s):out.extend([s,""])
def table(headers,rows):
    add("\n".join("| "+" | ".join(map(str,row))+" |" for row in [headers,["---"]*len(headers),*rows]))
def block(s):add("```text\n"+s.rstrip()+"\n```")
job=r["desired_job"]
folder=H/"outputs/wave3-diagnostics"/job
f=folder/"receipt.json"
diag=json.loads(f.read_bytes()) if f.is_file() else {}
items=diag.get("items",[])
assert not diag or diag["job"]==job
acct=r["wave4_accounting"].splitlines()
states={a[0]:(a[3],a[4]) for line in acct if len(a:=line.split("|"))>=5}
clean=all(states.get(j)==("COMPLETED","0:0") for j in (job,job+".batch"))
groups=("mtb","lt","eduardo")
def item_reason(row):
    if row["emitted"]:
        return row["reason"]
    if row["blind_admitted"]:
        return row.get("candidate_reason") or row["reason"]
    visual=next((c["adapter_abstention"] for c in row["calls"] if c.get("adapter_abstention")),None)
    if visual:
        return visual
    for field in ("target_attempts","anchor_attempts"):
        for side in (row.get(field) or {}).values():
            if side and not side[-1]["admitted"]:
                return side[-1]["diagnostic"]
    for field in ("target_conflicts","anchor_conflicts"):
        if row.get(field):
            return json.dumps(row[field],ensure_ascii=False)
    return row.get("transfer_reason") or row["reason"]


add("# Wave 4 H100 verification")
add(f"Snapshot {r['as_of_wave4']}. All generation and reward scoring used local weights at **0 CA**. Canary **{job}** and its batch step both closed with COMPLETED 0:0." if clean else f"Snapshot {r['as_of_wave4']}. Canary {job} accounting is incomplete.")
add("Track-specific VCEG release decisions: "+", ".join(f"{track} **{'open' if passed else 'held'}**" for track,passed in r["track_release"].items())+".")
add("## Diagnostic and production release")
add(f"The fixed cohort has four items per track. Compiler **{diag.get('compiler','pending')}**. Receipt hash `{diag.get('code_sha256','pending')}`. Deployed hash `{r['deployed_hash']}`.")
if "harness_parity" in r:
    parity=r["harness_parity"]
    add(f"Deployment SHA-256 comparison covered {parity['checked']} local scripts and templates. Mismatches: {parity['mismatched']}. [Per-file remote hashes](wave4_inventory.json)")
if items:
    def cohort_entry(x):
        return {k:x[k] for k in ("track","key","public_problem","pinned_anchor","visible_turns")}
    original=H/"outputs/wave3-diagnostics/112863"
    cohort=[cohort_entry(x) for x in items]
    assert len(items)==12 and cohort==[cohort_entry(json.loads((original/f"{i:02d}.json").read_bytes())) for i in range(12)]
    digest=hashlib.sha256(json.dumps(cohort,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    for item in items:
        if not item["emitted"]:
            assert item["output"].encode()==item["baseline"].encode()
            continue
        receipt=item["edit_receipt"]
        for field,source in (("cached_b_sha256","baseline"),("candidate_sha256","output")):
            assert receipt[field]==hashlib.sha256(item[source].encode()).hexdigest()
        assert item["audit_receipt"]["passed"] and not item["audit_receipt"]["findings"]
        assert item["work_receipt"]["status"]=="MEANINGFUL_WORK_PRESERVED"
        if item["track"]=="lt":assert item["transfer_status"]=="VERIFIED"
    add(f"The ordered public inputs, dialogue prefixes and pinned anchors match job 112863. Cohort SHA-256 `{digest}`.")
    table(["Track","Assigned","Compiler sides admitted / assigned","Blind alignment","Work-left passed / assessed","Whole-text passed / assessed","Verified edits"],[
        [g,len(rows),f"{diag['compiler_sides'][g]['admitted']}/{diag['compiler_sides'][g]['assigned']}",sum(x["blind_admitted"] for x in rows),*(f"{sum(x[k] is True for x in rows)}/{sum(x[k] is not None for x in rows)}" for k in ("work_pass","audit_pass")),sum(x["emitted"] for x in rows)]
        for g in groups for rows in [[x for x in items if x["track"]==g]]])
    add("Work and whole-text columns count items on which a verifier ran. An edit requires every release check on the final text. A declined edit preserves every byte of the cached baseline.")
    table(["Track","Item","Target / anchor alignment","Final decision","First failing check or last diagnostic"],[
        [x["track"],x["key"].replace("|","&#124;"),f"{x['target_admitted']} / {x['anchor_admitted']}",x["decision"],
         str(item_reason(x)).replace("|","&#124;").replace("\n"," ")[:340]] for x in items])
    for g in groups:
        group=[x for x in items if x["track"]==g];x=next((x for x in group if x["emitted"]),next((x for x in group if x["blind_admitted"]),group[0]))
        add(f"### {g} · {x['key']}")
        add("Verbatim baseline");block(x["baseline"])
        if x["emitted"]:
            add("Verbatim verified edit");block(x["output"])
            add("Edit receipt SHA-256 `"+str(x["edit_receipt"]["receipt_sha256"])+"`.")
        else:
            assert x["baseline"]==x["output"]
            add("The released text was byte-identical to the baseline above. This track produced no verified edit.")
replay_path = folder / "lt04-solver-replay.json"
if replay_path.is_file():
    replay = json.loads(replay_path.read_bytes())
    assert replay["source_sha256"] == hashlib.sha256((folder / "04.json").read_bytes()).hexdigest()
    assert len(replay["sides"]) == 4
    add(f"On the all-text LongTutor pair (04), a CPU replay on {replay['platform']} (allocation {replay.get('allocation') or 'local'}) reproduced all four native compiler traces, including the one admitted anchor graph hash. The target equation A − B = (A − 6) − (B + 6) + 3 reduces to 0 = −9. The independent target wire declared x and used undeclared A and B. The primary anchor incorrectly constrained the final difference to be nonpositive. This pair stopped before historical transfer. [Native solver replay](" + str(replay_path.relative_to(H)) + ")")
if job == "112955":
    add("LongTutor 05 had diagram-only target choices, 06 lacked the anchor diagram, and 07 depended on route diagrams. The fixed cohort was preserved. EduardoRL 08–10 exhausted blind compilation with invalid model JSON. Item 11 included a modulo operation on a non-integer argument. None reached the English editor in this run.")
if diag:
    add("[Full diagnostic receipt](outputs/wave3-diagnostics/"+job+"/receipt.json)")
for j,run in r.get("diagnostic_runs",{}).items():
    if j.isdigit() and 112931<=int(j)<int(job):
        a=run["groups"]["all"]
        add(f"Earlier Wave 4 job {j} admitted {a['blind_admitted']['passed']}/12 items and emitted {a['emitted']['passed']}/12 edits. Its separately archived result uses hash `{run['code_sha256']}`.")
add("## Investigation of job 112863")
add("The original worker completed the first 12-row Qwen pass and loaded the alternate model shards, then spent over 35 minutes without writing the first Qwen-Math item. The worker occupied approximately one CPU core. The original log ended before an individual generation or verifier call reported its duration. Admin cancelled the job and terminated its waiting promoter after checking process identity. The old harness already subtracted prompt length from the 4,096-token context. It allowed up to 2,048 new tokens per call and had no generation deadline.")
add("The production adapter now bounds compiler output at 512 tokens, caps input plus output at the model window, applies a generation time limit and avoids the recursive grammar callback. It records per-call budgets and wall time. Native blind alignment, work-left checks, source audit and edit-receipt replay remain mandatory. English target edits have a single English question or directive. Chinese historical edits require the original transfer certificate and value gate. Missing public diagrams can trigger an abstention.")
for j,t in r["diagnostic_timings"].items():
    if t["calls"]:
        add(f"Job {j} recorded {t['calls']} timed calls, longest {t['max_seconds']:.2f} s. Minimum unused context after reserving the output budget was {-t['max_budget_overshoot']} tokens.")
add("A CPU-only check rebuilt the archived tokenizer callback and traversed a common initial JSON prefix in 8.27–12.32 s across four workers. This rules out an unconditional stall on that prefix. The original process left no stack trace establishing a unique cause.")
for file in sorted((H/"outputs/wave3-diagnostics").glob("*/legacy-first-call.log")):
    log=file.read_text(errors="replace")
    outcome=file.with_suffix(".exit")
    add("Archived first-item compiler replay in job "+file.parent.name+" had exit code "+(outcome.read_text().strip() if outcome.is_file() else "pending")+". [Replay trace]("+str(file.relative_to(H))+")")
    matches=[x for x in log.splitlines() if x.startswith(("legacy_model_ready","legacy_call_start","legacy_call_end","legacy_alignment","legacy_compiler_seconds"))]
    if matches:block("\n".join(matches))
    if file.parent.name=="112945" and "legacy_call_end target/primary 91.980" in log:
        add("The archived first Qwen-Math call reproduced the expensive path on <CLUSTER_HOST>. A 1,169-token prompt generated all 2,048 allowed tokens in 91.98 seconds and still returned invalid JSON. The first repair started immediately. The bounded replay expired during that repair. Eight stack samples captured the prefix-logits mask, Qwen forward pass, model internals and the character parser. The combined 3,217 tokens fit the 4,096-token window. This establishes slow constrained decoding and blind retries on the replay. There is insufficient telemetry to assign the entire original 35-minute silent interval to one function.")
add("A separate CPU step inside job 112931 exercised the English adapter with a synthetic two-warehouse problem. Both a question and an imperative passed work-left, whole-text and receipt replay. A retrospective attribution abstained. These three smoke cases are excluded from the benchmark counts.")
add("On original MTB item 215, one draft reached replay, a second failed attribution and a third exceeded the old 100-character cap. Eduardo item 0/turn/1 failed the one-sentence surface test on all three drafts. Ten individually admitted LongTutor sides did not certify a target–anchor pair. Three of four pinned pairs reference diagrams. The fourth contains two different change-of-quantity problems.")
add("On MTB 215 the visible student calculation equates 1 − 1/3 − 1/4 with 1/12. The old baseline endorsed that calculation. The adapter now also rejects retained, unverified correctness endorsements when issuing a changed English reply.")
add("MathTutorBench uses the committed direct reply for its before text. LongTutor uses its public-target cached tutor text. EduardoRL uses the local tutor reply generated at the fixed dialogue prefix. The three selections are development diagnostics.")
add("## Completed and partial benchmarks")
metrics=r["snapshot_metrics"]
root="outputs/mtb/TutorRL-7B/direct/"
joined=metrics.get(root+"dual-rm-complete.json",{})
if joined:
    add("TutorRL-7B MathTutorBench dialogue rows. Rates use strict candidate-over-teacher wins.")
    table(["Family / split","Rows","Native 1.5B wins","LREC 0.5B wins"],[[k,v["n"],f"{v['native_win']} ({v['native_win_rate']:.2%})",f"{v['lrec_win']} ({v['lrec_win_rate']:.2%})"] for k,v in joined.items()])
obj=metrics.get(root+"objective-metrics.json",{})
if obj:table(["TutorRL-7B objective column","Rows","Score"],[[k,v["committed"],f"{v['score']:.4f}"] for k,v in obj.items()])
db=r["databases"]
table(["LongTutor model / arm","View","Scored / assigned","T1 IE / MR / HC","T2 accuracy","T2 macro F1"],
      [["/".join(k.split("/")[2:4]),name,f"{d['committed']}/{d['assigned']}"," / ".join(f"{d['literal_memory_accuracy'][a]:.4f}" for a in ("IE","MR","HC")),f"{d['strict_diagnosis_accuracy']:.4f}",f"{d['T2_macro_F1']:.4f}"] for k,v in sorted(metrics.items()) if "/lt/" in k and k.endswith("objective-metrics.json") for name in ("gold","unmatched") for d in [v[name]]])
add("Rows above use the latest scored files. The checkpoint can contain later generations. The unmatched view has 755 assigned rows.")
table(["Live checkpoint","Committed"],[[k.removeprefix("outputs/"),v.get("complete_pairs",next(iter(v["tables"].values()),0))] for k,v in db.items() if "/lt/" in k and k.endswith("generations.sqlite") or "/eduardo/" in k and k.endswith(("trajectories.sqlite","attempts.sqlite"))])
table(["EduardoRL phase","View","Scored pairs","Correct / draws","Accuracy"],
      [[("TutorRL-7B post" if v["phase"]=="f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1" else v["phase"]),name,d["cells"],f"{d['correct']}/{d['attempts']}",f"{d['correct']/d['attempts']:.2%}"] for k,v in metrics.items() if "/eduardo/" in k and k.endswith("objective-metrics.json") for name,d in v["strata"].items() if name in ("all/same","all/transfer") and d["attempts"]])
add("## Slurm and Wave 5 handoff")
from datetime import datetime,timezone,timedelta
window=r.get("coordinator_window",{})
remaining=r["coordinator_verification"]["remaining_seconds"]
end=datetime.fromtimestamp(window["deadline_epoch"],timezone(timedelta(hours=8))).isoformat() if window else "unavailable"
add(f"Coordinator PID **{r['coordinator_pid']}**. Matching PIDs {r['coordinator_verification']['matching_pids']}. The 720-minute window has {remaining//3600} h {(remaining%3600)//60} min remaining and ends {end}.")

block(r["queue"])
live={line.split("|")[0] for line in r["queue"].splitlines()[1:]}
ids=live|{"112953","112863","112928","112931","112945","112950",job}|{v["job"] for v in r.get("deferred_pending",[])}|{v["id"] for v in r["dispatches"]}
block("\n".join(l for l in acct if l.split("|")[0] in ids|{j+".batch" for j in ids}|{"112953.0","112956.0"}))
add("Head-to-head submissions in the journal: "+(", ".join(x["id"]+" "+x["key"] for x in r["dispatches"]) or "none")+". MTB controls also require the completed direct and TutorRL dual-RM predecessors. LT controls require both B0 and strong completion markers. Each track resumes its existing committed SQLite rows.")
add("Pending jobs have no batch-step allocation yet. The most recent B0 slice (112953) completed with 0:0 on both the job and batch step. An auxiliary CPU solver replay attempt in step 112953.0 exited 1. The corrected replay matched every recorded solver attempt on both the Mac and a CPU-only step of Slurm job 112956.")
add("The coordinator evaluates each track using all 12 fixed-cohort rows, the deployed code hash, both accounting records, and the requested track’s verified emissions.")
add("LT baselines have a separate resumable task, `lt-baselines Qwen2.5-7B-Instruct`. After B0 and strong finish, it writes r, u, PLCD, RegulaTutor and CLEAR-Mem in `outputs/lt-comparators/`. The budget-matched u control uses the native historical candidate internally as its length reference. Only the five comparator arms are exported. A Linux smoke test exercised persistence, interruption and resume for all five outputs. The benchmark run still requires the two predecessor completion markers.")
add("LongTutor prerequisites: "+", ".join(a+" "+("complete" if ok else "incomplete") for a,ok in r["longtutor_predecessors"].items())+".")
for row in r.get("deferred_pending",[]):
    add(f"Optional job {row['job']} ({row['key']}) was deferred while pending with zero elapsed allocation. The coordinator retains it as eligible for later scheduling.")
prefix=r["wave3_committed_prefixes"]
add(f"Read-only prefix verification covered {sum(t['count'] for rows in prefix.values() for t in rows.values()):,} committed rows across {len(prefix)} databases. [Inventory and digests](wave4_inventory.json)")
add("From the local harness directory, refresh all aggregates and this report with `bash harvest_wave4.sh`. Query the current queue and both accounting steps from the Mac with the following command.")
block("ssh -F /dev/null -S ~/.ssh/<SSH_SOCKET> -o ControlMaster=no -o BatchMode=yes -o StrictHostKeyChecking=yes -o ProxyCommand=false -o ForwardAgent=no <CLUSTER_USER>@<CLUSTER_HOST> 'cd <CLUSTER_DATA_ROOT>/projects/acl-main-vceg && squeue -u <CLUSTER_USER> && sacct -j "+job+" -o JobID,State,ExitCode,Elapsed && tail -12 logs/wave4-coordinator.log'")
add("For a further adapter change, test the same twelve public items and retain this receipt as a separate run. The existing coordinator reads `logs/wave3-diagnostic-request.json` under its dispatcher lock and serializes submissions against the account quota. Preserve the fixed cohort and the per-track release checks.")
add("After testing and deploying a new adapter, run the following from the project directory on <CLUSTER_HOST>. It requests one fresh diagnostic from the existing coordinator. The hash check prevents accidentally resubmitting the same build with these instructions.")
block("""python3 -B - <<'PYTHON'
from pathlib import Path
import json, sys, time
sys.path.insert(0, "src/h100_benchmarks")
from wave3_hash import code_hash
p = Path("logs/wave3-diagnostic-request.json")
old = json.loads(p.read_bytes())
assert old.get("submitted") and old["sha256"] != code_hash()
doc = dict(campaign=4, sha256=code_hash(), predecessor=old["submitted"], epoch=time.time())
tmp = p.with_suffix(".partial")
tmp.write_text(json.dumps(doc))
tmp.replace(p)
PYTHON""")
dest=H/"H100_WAVE4_STATUS.md";tmp=dest.with_suffix(".partial");tmp.write_text("\n".join(out));tmp.replace(dest)
