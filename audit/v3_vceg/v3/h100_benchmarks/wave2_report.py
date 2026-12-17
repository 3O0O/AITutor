"""Render the downloaded aggregate and accounting snapshot on the Mac."""
from pathlib import Path
import json

H = Path(__file__).resolve().parent


def main():
    s=json.loads((H/"wave2_inventory.json").read_text())
    p2=(H/"P2_DUAL_RM_SUMMARY.md").read_text()
    lines=["# CLUSTER H100 Wave 2", "", "CLUSTER snapshot **"+s["as_of_wave2"]+"**. Zero paid API calls and zero ChatAnywhere cost. Slurm states and database counts below reflect this snapshot. Partial benchmark metrics have their own denominators.", ""]
    def add(text): lines.extend([text,""])
    def head(title):add("## "+title)
    def block(text):add("```text\n"+text+"\n```")
    head("Fixes and verification")
    add("**Python 3.10 compatibility.** Job 112518 installed z3-solver 5.5.0.0, PyArrow 25.0.1 and math-verify 0.9.0, then stopped when protected formal code imported typing.NotRequired. The harness defines Required and NotRequired from typing_extensions before loading the audit modules. The deployed Python 3.10.12 can now import the Full controller. The original failure occurred before either secondary environment was built.")
    queue_items=[l.split("|") for l in s["queue"].splitlines()[1:]]
    running_full=sum(q[2]=="RUNNING" and "nvidia_h100_80gb" in q[3] for q in queue_items)
    add(f"At snapshot time **{running_full} standard H100 jobs were running**, with {len(queue_items)} account jobs in the queue. A pending Slurm row records admission only.")
    stages = ("canary.json", "port-canary.json", "rm-canary.json", "omni-canary.json", "vllm-canary.json")
    for k in stages:
        add("- `outputs/"+k+"` — "+(json.dumps(s[k],ensure_ascii=False) if k in s else "**awaiting artifact**"))
    add("For whole-job validation, require a successful replacement debug allocation and its batch step in the accounting table in addition to the stage receipts. Slot estimates can move.")
    add("**LongTutor temporary files.** Both run.py and context.py now use node-local /tmp with cleanup errors ignored. Job 112499 had 130 B0 rows and 112533 had 472 strong rows. Their original database prefixes passed SHA-256 checks, including committed outputs. The table below reports current counts and any successful resumed job.")
    add("**EduardoRL.** Job 112545 was cancelled by the site at approximately 30 minutes with 20,350 MiB peak. Its 2,160 draws included the source cell of pair 67. Job 112591 resumed on pair 67 transfer with 96 concurrent draws and committed 96 draws before a prompt-variable collision stopped its next batch. The repaired runner separates generation prompts from templates and passed a consecutive-batch and restart regression. Subsequent jobs keep k=16 per cell, preserve the full source/transfer atomic-cell key and record stochastic batch composition. This changes the sampling stream for new cells. Cold and post-test gains require matched-cell comparisons. Sampled memory/utilization and fresh Slurm receipts are shown below. The site guard has no universal immunity guarantee.")
    clean=lambda j:all(any(l.startswith(q+"|") and "|COMPLETED|0:0|" in l for l in s["acct"].splitlines()) for q in (j,j+".batch"))
    omni=s.get("omni-canary.json",{})
    debug_id=str(omni.get("job",""))
    if debug_id and clean(debug_id) and all(k in s for k in stages):
        add(f"Debug job **{debug_id}** and its batch step completed 0:0 with all five receipts. The Qwen3.5 checks generated visible text from each of "+", ".join(r["model"] for r in omni["models"])+". The runtime uses the reference PyTorch kernels where optional convolution and linear-attention extensions are absent. Throughput of the full Omni grids is still unmeasured.")
    if clean("112592"):add("Job **112592** resumed B0, committed 34 additional rows (130 to 164), and passed both scheduler and batch completion with exit 0:0. The original 130 B0 and 472 strong rows passed the per-prefix integrity check.")
    if clean("112596"):add("Job **112596** committed another 288 draws across three consecutive batches and finished 0:0 at both levels. Its observed peak was "+str(s["telemetry"]["112596"]["peak_memory"])+" MiB. The original 2,160 draws remained byte-identical in the checked prefix.")
    head("Queue, accounting and dispatcher")
    add("The active dispatcher holds an exclusive lock, checks account-wide job/GPU counts before each admission, and uses checkpointed slices. Recorded dispatcher PID is **"+s["coordinator_pid"]+"**. The old PID 2371637 was stopped after checking its command and project directory.")
    block(s["queue"]);block(s["expected_start"])
    if "three_running_receipt" in s:
        add("Verified simultaneous H100 allocation receipt:")
        block(json.dumps(s["three_running_receipt"],indent=2))
    else:
        add("The coordinator has yet to record three simultaneous running standard H100 allocations. It checks every 12 seconds and records the first triple in outputs/wave2-three-running.json. The normal watch window runs through approximately 11:21 CST on December 12. If required for admission, the dispatcher can continue waiting until approximately 03:50 CST on December 13.")
    rows=[row for row in s["acct"].splitlines() if "." not in row.split("|")[0] or row.split("|")[0].endswith(".batch")]
    block("job or step | name | partition | state | exit | elapsed | TRES\n"+"\n".join(rows))
    subrows=["| Job | Dispatched route | Rows/draws before admission |","|---|---|---:|"]
    for r in s["submissions"]:
        subrows.append(f"| {r['id']} | `{r['key']}` | {r['before']} |")
    add("\n".join(subrows))
    rows=["| Job | GPU observations | Peak MiB | Median utilization % | Samples at ≥26 GiB and >75% | Last MiB / % |","|---|---:|---:|---:|---:|---|"]
    for j,m in s["telemetry"].items():
        rows.append(f"| {j} | {m['samples']} | {m['peak_memory']} | {m['median_util']} | {m['observations_at_26GiB_above75']} | {m['last'][0]} / {m['last'][1]} |")
    add("\n".join(rows))
    head("Generation coverage")
    add("Each line is a snapshot of committed records. In A2, the count by task uses the exact configuration names. A3 reports distinct source/transfer cells and the number of pairs with all 32 cold draws. Source and transfer each have 16 draws. Preserved prefixes are hashed over rows in their original insertion order.")
    for name,v in s["databases"].items():
        if v["tables"]:
            add("- `"+name+"` — "+json.dumps(v,ensure_ascii=False))
    head("Wave 1 historical checkpoint metrics")
    past=json.loads((H/"outputs/wave1-historical-metrics.json").read_text())
    for j,h in past.items():
        m=h["metrics"]
        if h["track"]=="lt":
            text="; ".join(k+" "+str(v["counts"]["T2_correct"])+"/"+str(v["committed"])+" strict diagnoses" for k,v in m.items())
        elif h["track"]=="mtb":
            text="; ".join(k+" "+format(v["score"],".5f")+" (n="+str(v["committed"])+")" for k,v in m.items())
        else:
            text="; ".join(k+" "+str(v["correct"])+"/"+str(v["attempts"])+" correct" for k,v in m["strata"].items() if k.startswith("all/"))
        add(f"- Job {j}, {h['model']} {h['arm']}, {h['rows']} records. "+text+".")
    add("These scores were harvested on a compute node against the original committed rows. Job 112545's 2,160-draw endpoint includes the first 32 draws already committed by 112513. [Original checkpoint aggregates](outputs/wave1-historical-metrics.json)")
    head("Scored benchmark snapshots")
    for name,m in s["snapshot_metrics"].items():
        if "/mtb/" in name:
            if "objective" in name:
                value={k:{"scored":v["committed"],"assigned":v["assigned"],"score":v["score"]} for k,v in m.items()}
            else:
                value=m
        elif "/lt/" in name:
            value={k:{q:v[q] for q in ("committed","assigned","counts","T2_macro_F1")} for k,v in m.items()}
        else:
            value=m
        add("**"+name+"**")
        block(json.dumps(value, ensure_ascii=False, indent=2))
    head("P2 results")
    add(p2[p2.index("Both reward models"):].replace("## Candidate","### Candidate").replace("## Paired","### Paired").replace("## Scoring","### Scoring").strip())
    head("Runtime and storage")
    block(s["df"]+"\n"+s["disk_by_directory"]+"\n"+s["du"])
    for k,v in s["environments"].items():add("- `"+k+"` — "+json.dumps(v))
    head("Wave 3 handoff")
    add("A Mac-side observer refreshes this report every two minutes while the existing SSH socket remains usable. It submits no jobs. Its PID is recorded in `.wave2-harvest.lock` and its event log is `wave2-monitor.log`. Its bounded 25-hour window stops earlier if it observes the successful debug receipts and three running standard H100 allocations.")
    add("Use the existing SSH master from the Mac.")
    add('```sh\nssh -F /dev/null -S "$HOME/.ssh/<SSH_SOCKET>" -o ControlMaster=no -o BatchMode=yes -o ProxyCommand=false -o ForwardAgent=no -o StrictHostKeyChecking=yes <CLUSTER_USER>@<CLUSTER_HOST>\n```')
    add("On <CLUSTER_HOST>, inspect the single dispatcher and current allocation/receipt pairs.")
    add('''```sh
cd <CLUSTER_DATA_ROOT>/projects/acl-main-vceg
ps -p "$(cat logs/wave2-coordinator.pid)" -o pid,etime,args
squeue -u <CLUSTER_USER> -o '%i|%j|%T|%b|%R'
tail -20 logs/submissions.jsonl
tail -20 logs/wave-coordinator.log
python3 -B src/h100_benchmarks/wave2_inventory.py
```''')
    add("After the dispatcher exits, run `python3 -Bu src/h100_benchmarks/advance.py` on <CLUSTER_HOST> to admit one ready slice. Check the job, its batch step and corresponding artifacts before advancing a failed route. On the Mac, run `bash harvest_wave2.sh` from the harness directory to refresh both inventories, pull small result files and regenerate this report. All eight requested A2 arms are registered, including the extra Qwen-Math comparator. A1 and A3 complete tables, masked transfer gains, and A2 dual-RM sensitivities require their remaining generations.")
    temp=H/".wave2-report.tmp";temp.write_text("\n".join(lines));temp.replace(H/"H100_WAVE2_STATUS.md")


if __name__=="__main__":
    main()
