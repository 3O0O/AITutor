"""Render a handoff tied to actual accounting, source digests and final texts."""
from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
import sys

H=Path(__file__).resolve().parent
r=json.loads(Path(sys.argv[1]).read_bytes())
q=r["wave4_request"]; j=q.get("submitted","pending")
folder=H/"outputs/wave6-diagnostics"/j
doc=json.loads((folder/"receipt.json").read_bytes()) if (folder/"receipt.json").is_file() else {}
audit=json.loads((folder/"semantic-review.json").read_bytes()) if (folder/"semantic-review.json").is_file() else {}
text=[]
def add(s):text.extend([str(s),""])
def table(cols,rows):add("\n".join("| "+" | ".join(map(str,row))+" |" for row in [cols,["---"]*len(cols),*rows]))
def block(s):add("```text\n"+s.rstrip()+"\n```")
def frac(n,d):return f"{n}/{d} ({n/d:.2%})" if d else "0 assessed"
add("# Wave 6 H100 verification")
add(f"Snapshot {r['as_of_wave4']}. API cost **0 CA**. Wave 6 implementation SHA-256 `{q['sha256']}`.")
add("## Quarantine and queue")
add(f"The dispatcher held the Wave 4 controller under dispatch.lock. The archived row counts are {r['archive']['counts']}. All archived files passed SHA-256 verification. Archive manifest SHA-256 `{r['archive_manifest_sha256']}`. Remote directory `{r['archive_path']}`. Both output arms were archived so the next admitted MTB run starts cleanly. The legacy rows are excluded from live tables.")
add("Both debug scripts request generic `--gres=gpu:1`. The site maps this to a 40 GB MIG resource on <CLUSTER_HOST>. Job 112980 and the pending retired-build MTB continuation 113007 were cancelled. The 26 legacy dialogue rows came from completed job 112958.")
add("## Candidate and release decisions")
tests=H/".wave5-tests/wave6-suite.log"
if tests.is_file():add("Local test result: "+tests.read_text().strip().splitlines()[-1]+".")
add("The English editor admits an intermediate sum or difference only when both independently verified DAGs support it, both inputs have matching public quantity phrases, a downstream requested output depends on it, and the native work-left check finds remaining work on the intermediate step. It renders a bounded whole reply. Each changed unit has an independently replayed native WholeTextEditReceipt. The final text also passes the original evidence ledger, arithmetic audit and cumulative work checks. Outside the supported scope, the released bytes are the original baseline.")
table(["Track","Production"],[[k,"Open" if v else "Held"] for k,v in r["approved_tracks"].items()])
add(f"Debug job **{j}**. Item files {r['wave6_progress'].get('completed_items',0)}/25. Pinned public cohort `{q['pinned']}`. Separate 8-item LongTutor cohort `{q['supplemental']}`.")
if doc:
    assert doc["code_sha256"]==q["sha256"] and doc["job"]==j
    sets=[("pinned "+t,[x for x in doc["items"] if x["track"]==t]) for t in ("mtb","lt","eduardo")]+[("LT supplemental",doc["supplemental_items"]),("MTB regressions",doc["regression_items"])]
    table(["Cohort","Assigned","Blind aligned","Work-left passes / assessed","Whole-text passes / assessed","Native edits"],[
          [k,len(xs),sum(x["blind_admitted"] for x in xs),*[frac(sum(x[f] is True for x in xs),sum(x[f] is not None for x in xs)) for f in ("work_pass","audit_pass")],sum(x["emitted"] for x in xs)] for k,xs in sets])
    for k,xs in sets:
        for x in xs:
            if not x["emitted"]: assert x["baseline"].encode()==x["output"].encode()
            if not x["emitted"] and k!="MTB regressions":continue
            add(f"### {k} · {x['key']} · {x['decision']}")
            add("Before");block(x["baseline"]);add("After");block(x["output"])
            add("Native reason: "+x["reason"]+".")
            add("Manual audit: "+audit.get("items",{}).get(k+"/"+x["key"],"pending")+".")
    add(f"Separate regression manifest SHA-256 `{doc['regression_sha256']}`. [Diagnostic receipt](outputs/wave6-diagnostics/{j}/receipt.json)")
    calls=[c for _,xs in sets for x in xs for c in x["calls"] if "seconds" in c]
    if calls:add(f"Timed transport calls {len(calls)}, longest {max(c['seconds'] for c in calls):.2f} seconds. The recorded maximum compiler output budget was {max((c['cap'] for c in calls if c['model']==doc['compiler']),default=0)} tokens.")
else:
    add("There is no completed Wave 6 diagnostic receipt yet. Emission rates and regression verdicts are unmeasured.")
if audit:
    for track,summary in audit["tracks"].items():add(f"**{track}** · {summary}")
replay=H/"outputs/quarantine-wave4/wave6-local-edit-replay.json"
if replay.is_file():
    cases=json.loads(replay.read_bytes())["items"]
    add("CPU replay using the previously accepted Wave 4 graphs for the five regressions produced "+str(sum(x["decision"]=="edit" for x in cases))+"/5 edits. This exercises the editor with archived compiler inputs. Each abstention preserves the original text, which can itself contain false praise or mathematics. A green unit test is insufficient to establish five clean student-visible outputs. [Verbatim CPU replay](outputs/quarantine-wave4/wave6-local-edit-replay.json) · [Sealed archive manifest](outputs/quarantine-wave4/archive.json)")
add("## Main benchmark tables")
metrics=r["snapshot_metrics"]
for model,arm in [("Qwen2.5-7B-Instruct","direct"),("Qwen2.5-Math-7B-Instruct","direct"),("TutorRL-7B","direct"),("Qwen2.5-7B-Instruct","prompt_only"),("Qwen2.5-7B-Instruct","vceg")]:
    root=f"outputs/mtb/{model}/{arm}/"; joined=metrics.get(root+"dual-rm-complete.json",{})
    add(f"**MathTutorBench {model} / {arm}** · "+str(r["databases"].get(root+"generations.sqlite",{}).get("tables",{}).get("results",0))+"/10,602 generation rows.")
    if joined:table(["Family / mask","N","Native RM wins","LREC wins"],[[k,v["n"],frac(v["native_win"],v["n"]),frac(v["lrec_win"],v["n"])] for k,v in joined.items()])
    obj=metrics.get(root+"objective-metrics.json",{})
    if obj:table(["Objective task","Rows","Score"],[[k,v["committed"],round(v["score"],4)] for k,v in obj.items()])
table(["LongTutor model/arm","View","Scored / assigned","T1 IE / MR / HC","T2 accuracy","T2 macro F1"],[
     ["/".join(k.split("/")[2:4]),name,f"{d['committed']}/{d['assigned']}"," / ".join(f"{d['literal_memory_accuracy'][i]:.4f}" for i in ("IE","MR","HC")),
      f"{d['strict_diagnosis_accuracy']:.4f}",f"{d['T2_macro_F1']:.4f}"] for k,v in metrics.items() if "/lt/" in k and k.endswith("objective-metrics.json") for name in ("gold","unmatched") for d in [v[name]]])
table(["EduardoRL","View","Scored pairs / 494","Correct / draws"],[
    [("TutorRL-7B post" if v["phase"]=="f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1" else v["phase"]),k,f"{d['cells']}/494",frac(d["correct"],d["attempts"])]
    for key,v in metrics.items() if "/eduardo/" in key and key.endswith("objective-metrics.json") for k,d in v["strata"].items() if k in ("all/same","all/transfer")])
table(["Live checkpoints","Committed rows or pairs"],[[k,v.get("complete_pairs",next(iter(v["tables"].values()),0))] for k,v in r["databases"].items()
      if ("/lt/" in k and k.endswith("generations.sqlite")) or ("/eduardo/" in k and k.endswith(("attempts.sqlite","trajectories.sqlite")))])
add("## Scheduler and handoff")
end=datetime.fromtimestamp(r["coordinator_window"]["deadline_epoch"],timezone(timedelta(hours=8))).isoformat(timespec="seconds")
add(f"Coordinator PID **{r['coordinator_pid']}**. Matching PIDs {r['coordinator_verification']['matching_pids']}. Remaining {r['coordinator_verification']['remaining_seconds']//60} minutes; deadline {end}.")
block(r["queue"]);block(r["retirement_accounting"]);block(r["wave5_accounting"])
add(f"Admissions dispatched since quarantine: {r['release_job_ids']}. LongTutor comparator baselines follow completed B0 and strong markers independently of VCEG admission.")
if r.get("expected_start"):add("Scheduler estimates");block(r["expected_start"])
add("The MTB gate evaluates all five student-visible regression outputs, including byte-identical fallbacks. It also requires a clean emitted edit on the pinned MTB cohort. LT requires a certified historical transfer. EduardoRL requires a clean emitted English edit. Each decision binds the manually inspected output hashes to the complete diagnostic receipt and both accounting records.")
add("To publish a completed review on <CLUSTER_HOST>, the existing coordinator consumes per-track approval records created by the following command from the project root. The review records a clean/unsafe judgment and output digest for every emission and every regression. A missing review keeps the track held.")
block("python3 -B src/h100_benchmarks/publish_wave6_review.py < reviewed-wave6.json")
add("Refresh once with `bash harvest_wave6.sh`, or monitor until the diagnostic terminates with `bash harvest_wave6.sh --wait`. [Inventory and exact hashes](wave6_inventory.json)")
out=H/"H100_WAVE6_STATUS.md.partial";out.write_text("\n".join(text));out.replace(H/"H100_WAVE6_STATUS.md")
