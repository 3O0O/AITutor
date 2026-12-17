"""Render the Wave 5 handoff from locally harvested evidence."""
import hashlib
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

H=Path(__file__).resolve().parent
R=json.loads(Path(sys.argv[1]).read_bytes())
req=R["wave4_request"]
job=req.get("submitted")
folder=H/"outputs/wave5-diagnostics"/(job or "pending")
diag=json.loads((folder/"receipt.json").read_bytes()) if (folder/"receipt.json").is_file() else {}
canary=json.loads((H/"outputs/wave3-diagnostics/112955/receipt.json").read_bytes())
supp=json.loads((H/"wave5_supplemental_manifest.json").read_bytes())
md=[]
def add(s): md.extend([s,""])
def table(header, rows):
    add("\n".join("| "+" | ".join(map(str,r))+" |" for r in [header,["---"]*len(header),*rows]))
def block(t): add("```text\n"+t.rstrip()+"\n```")
def pct(a,n): return f"{a}/{n} ({a/n:.2%})" if n else "0 assessed"
def example(x):
    add(f"**{x['track']} · {x['key']}**")
    add("Before");block(x["baseline"])
    add("After");block(x["output"])

add("# Wave 5 H100 verification")
add(f"Snapshot {R['as_of_wave4']}. Local open-weight generation and scoring used **0 CA**.")
add("## Production release decisions")
table(["Track","Released build","State"],[
    ["MathTutorBench",R["deployed_hash"],"Open · coordinator accepted job 112958"],
    *[[t,(R["approvals"].get("wave5-release-"+t) or {}).get("sha256","—"),
       "Open" if R["track_release"][t] else "Held"] for t in ("lt","eduardo")]])
add("The 112958 batch script reads the canonical compiler setting at startup, and its controller resumes committed keys without a per-row implementation check. Its source and canonical 112955 diagnostic were kept at the published Wave 4 hash. Future MTB slices use the same build. Wave 5 executes from a separate checksum-verified directory and writes its own receipts.")
add(f"Candidate SHA-256 `{R['candidate_sha256']}`. Compiler Qwen2.5-Math-7B-Instruct, reviewer/editor Qwen2.5-7B-Instruct. Loader uses local files only. Compiler output is capped at 512 tokens, also bounded by the remaining context; generation has a 16 s budget. The 15-minute Slurm allocation bounds the complete diagnostic.")
add("Compiler review of 112955 found missing objective expressions and assignment aliases among the optimization rows, inconsistent or undeclared symbols on the text-only historical pair, and real-domain modulo on the last EduardoRL row. The native parser already normalizes single equality signs. Wave 5 normalizes equality explicitly and accepts an explicitly assigned objective without deriving one. Real domains remain real. The native solver has no exact π constant, so unnecessary radii are discouraged and residual π declines compilation; no decimal approximation is introduced.")
test_log=H/".wave5-tests/results.log"
if test_log.is_file():
    result=[l for l in test_log.read_text().splitlines() if " passed" in l and " in " in l]
    if result: add("Local regression suite (VCEG formal, epistemic, gate1, P2 and H100 harness): "+result[-1]+".")
add("Of six blind calls on each of EduardoRL 08–10, 6/6, 3/6 and 3/6 respectively returned parseable JSON and then failed the tagged compiler-wire conversion. The remaining attempts on 09–10 failed before a goal was recorded. The archived invalid excerpts are capped at 400 characters. On 373, normalization of equality alone cannot fix an undeclared identifier.")
add("## Diagnostic")
add(f"Pinned cohort SHA-256 `{canary.get('pinned_sha256','7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a')}`. Supplemental SHA-256 `{supp['sha256']}`. {supp['rule']} [Public supplemental manifest](wave5_supplemental_manifest.json)")
state=R["wave5_progress"]
add(f"Debug job **{job or 'awaiting a free account slot'}**. Persisted item receipts **{state.get('items',0)}/20**.")
if diag:
    assert job==diag["job"] and R["candidate_sha256"]==diag["code_sha256"] and supp["sha256"]==diag["supplemental_sha256"]
    cohorts=[(t,[x for x in diag["items"] if x["track"]==t]) for t in ("mtb","lt","eduardo")]+[("lt supplemental",diag["supplemental_items"])]
    table(["Cohort","N","Blind alignment","Work-left passed / assessed","Audit passed / assessed","Verified emissions"],[
        [t,len(xs),sum(x["blind_admitted"] for x in xs),
         *[pct(sum(x[k] is True for x in xs),sum(x[k] is not None for x in xs)) for k in ("work_pass","audit_pass")],
         sum(x["emitted"] for x in xs)] for t,xs in cohorts])
    for t,xs in cohorts:
        for x in xs:
            if x["emitted"]: example(x)
            else: assert x["output"]==x["baseline"]
    times=[c for _,xs in cohorts for x in xs for c in x["calls"] if "seconds" in c]
    compiler=[c for c in times if c["model"]==diag["compiler"]]
    add(f"{len(times)} timed calls, {len(compiler)} compiler calls. Longest observed compiler call {max([c['seconds'] for c in compiler],default=0):.2f} s. [All item outputs and receipts](outputs/wave5-diagnostics/{job}/receipt.json)")
else:
    add("Wave 5 rates await the completed 20-item receipt.")
review=folder/"semantic-review.json"
if review.is_file():
    for track,findings in json.loads(review.read_bytes())["tracks"].items():
        add(f"**{track} review.** {findings['summary']}")
    add(f"[Semantic review](outputs/wave5-diagnostics/{job}/semantic-review.json)")
add("The production MTB release came from 112955. Its verified canary edit was:")
example(next(x for x in canary["items"] if x["emitted"]))
add("## MathTutorBench head-to-head")
mtb="outputs/mtb/"
metrics=R["snapshot_metrics"]
arms=[("Qwen2.5-7B-Instruct","direct"),("Qwen2.5-7B-Instruct","prompt_only"),("Qwen2.5-Math-7B-Instruct","direct"),("TutorRL-7B","direct"),("Qwen2.5-7B-Instruct","vceg")]
for model,arm in arms:
    root=f"{mtb}{model}/{arm}/"
    count=R["databases"].get(root+"generations.sqlite",{}).get("tables",{}).get("results",0)
    scores=metrics.get(root+"dual-rm-complete.json",{})
    add(f"**{model} / {arm}** · {count:,}/10,602 generations. "+("Dual RM complete." if scores else "Dual RM awaits complete generation and scoring."))
    if scores:
        table(["Dialogue family / mask","N","Native 1.5B strict wins","LREC 0.5B strict wins"],
              [[k,v["n"],pct(v["native_win"],v["n"]),pct(v["lrec_win"],v["n"])] for k,v in scores.items()])
    objectives=metrics.get(root+"objective-metrics.json",{})
    if objectives:table(["Objective column","N","Score"],[[k,v["committed"],f"{v['score']:.4f}"] for k,v in objectives.items()])
add("The 178-row replay is defined on scaffolding. Rows in the two difficulty configurations follow the published split masks.")
c=R["mtb_controls"];n=c["edits"]+c["abstentions"]
add(f"Production MTB controller committed {c['committed']} rows, including {c['shared_native']} shared native outputs. Among evaluated dialogue rows, edit rate {pct(c['edits'],n)} and abstention rate {pct(c['abstentions'],n)}. The coordinator schedules separate FP32 dual-RM tasks for prompt_only and vceg after each complete marker appears.")
reviewed=H/"wave5_mtb_first_slice_review.json"
if reviewed.is_file():
    add("Manual review of all five accepted edits in job 112958 found two clear mathematical errors or incorrect endorsements. Hard/4 retains ‘3 cups of feed per meal’ where the source gives that allowance per day. Hard/5 explicitly confirms the student’s answer of 36 although the source equations give 18. Two further replies retain misleading praise, and one repeats a given quantity. The edit rate above counts verifier decisions; human review does not support a zero-error claim for this MTB build. [Five verbatim examples and source context](wave5_mtb_first_slice_review.json)")
for v in c["samples"]:
    example(dict(track="MTB production",key=v["key"],baseline=v["direct"],output=v["vceg"]))
add("## LongTutor and EduardoRL")
table(["LongTutor arm","View","Scored / assigned","T1 IE / MR / HC","T2 accuracy","T2 macro F1"],[
    ["/".join(k.split("/")[2:4]),name,f"{d['committed']}/{d['assigned']}",
     " / ".join(f"{d['literal_memory_accuracy'][i]:.4f}" for i in ("IE","MR","HC")),f"{d['strict_diagnosis_accuracy']:.4f}",f"{d['T2_macro_F1']:.4f}"]
    for k,v in sorted(metrics.items()) if "/lt/" in k and k.endswith("objective-metrics.json") for name in ("gold","unmatched") for d in [v[name]]])
table(["EduardoRL phase","View","Scored pairs / 494","Correct / draws"],[
    ["cold" if v["phase"]=="cold" else v["phase"],k,f"{d['cells']}/494",pct(d["correct"],d["attempts"])]
    for key,v in metrics.items() if "/eduardo/" in key and key.endswith("objective-metrics.json") for k,d in v["strata"].items() if k in ("all/same","all/transfer")])
add("The post-test phase identifier is the SHA-256 of the sealed tutor trajectories. TutorRL-7B uses `f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1`.")
table(["Live checkpoint","Committed rows or complete pairs"],[
    [k,v.get("complete_pairs",next(iter(v["tables"].values()),0))] for k,v in R["databases"].items() if
    ("/lt/" in k and k.endswith("generations.sqlite")) or ("/eduardo/" in k and k.endswith(("attempts.sqlite","trajectories.sqlite")))])
add("## Accounting, provenance and Wave 6")
w=R["coordinator_window"]
end=datetime.fromtimestamp(w["deadline_epoch"],timezone(timedelta(hours=8))).isoformat(timespec="seconds")
add(f"Coordinator PID **{R['coordinator_pid']}**. Matching processes {R['coordinator_verification']['matching_pids']}. Remaining window {R['coordinator_verification']['remaining_seconds']//60} minutes, ending {end}. The coordinator gives the diagnostic the first free slot, preserves one production lane per benchmark, and prioritizes core comparisons over optional arms.")
block(R["queue"]);block(R["wave5_accounting"])
add("Each pending job requests one GPU. Slurm creates the batch accounting step when a job starts.")
add("Production VCEG hashes appear above. Direct-arm completion files from earlier waves contain counts, model and arm without a job-time code digest. The inventory records the currently deployed scorer and generator hashes and the artifact SHA-256 for each table. These are snapshot provenance; historical job-time hashes for those legacy tables are unavailable. [Inventory](wave5_inventory.json)")
table(["Component","Snapshot SHA-256"],R["production_files"].items())
provenance=[json.loads(f.read_bytes()) for f in sorted((H/"outputs/wave5-provenance").glob("*.json"))]
if provenance:
    table(["Slurm job","Production task","Job-start source bundle SHA-256"],
          [[d["job"]," ".join(d["command"]),d["source_bundle_sha256"]] for d in provenance])
else:
    add("Subsequent production submissions record job-start source bundles in outputs/wave5-provenance, independently of existing SQLite checkpoints.")
if R.get("expected_start"):
    add("Slurm scheduling estimates at the snapshot")
    block(R["expected_start"])
add("Production continues with batched Transformers. Wave 5 did not change the vLLM environment.")
add("From the Mac harness directory, refresh metrics and accounting for Wave 6.")
block("bash harvest_wave5.sh")
add("The active coordinator owns dispatch.lock. Its existing request and per-track review records control Wave 5 promotion.")
tmp=H/"H100_WAVE5_STATUS.md.partial"
tmp.write_text("\n".join(md))
tmp.replace(H/"H100_WAVE5_STATUS.md")
