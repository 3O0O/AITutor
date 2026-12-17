"""Render the Wave 7 handoff from the reviewed CPU receipt and the live inventory."""
from datetime import datetime, timezone, timedelta
from wave7_tables import benchmark_tables
import hashlib
import json
from pathlib import Path
import sys

H = Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_bytes())

def atomic(path, data):
    tmp = path.with_suffix(".partial")
    tmp.write_text(data)
    tmp.replace(path)

def block(value):
    return "\n```text\n" + str(value).rstrip() + "\n```\n"

def main():
    prior = read(H / "wave6_inventory.json")
    remote = read(Path(sys.argv[1]))
    inv = {k: prior[k] for k in ("wave4_request","archive_manifest_sha256","archive_path")}
    inv.update({k:remote.pop(k) for k in ("snapshot_metrics","databases","coordinator_pid","coordinator_verification")})
    tests = (H/".wave5-tests/wave7-suite.log").read_text().strip().splitlines()[-1]
    replay = read(H / "outputs/quarantine-wave4/wave7-local-edit-replay.json")
    assert not replay["passes_cpu_gate"] and "passed" in tests
    for name, sha in remote["scheduler_sha256"].items():
        assert hashlib.sha256((H/name).read_bytes()).hexdigest() == sha
    inv["wave7"] = dict(remote, candidate_sha256=replay["code_sha256"],cpu_gate=False,
                        diagnostic_job=None,tests=tests)
    atomic(H/"wave7_inventory.json",json.dumps(inv,ensure_ascii=False,indent=2)+"\n")
    rows = replay["items"]
    parts = ["# Wave 7 H100 status",f"Snapshot {remote['as_of']}. **The CPU release gate failed.** "
             f"The editor changed {replay['native_edits']}/5 archived replies. "
             f"{replay['clean_verified_edits']}/5 edits have both a clean surface and the correct public target. "
             f"{replay['unsafe_final_outputs']}/5 final replies retain an unsafe baseline. "
             "Wave 7 consumed zero GPU allocations and zero paid API calls.",
             "## CPU replay",
             f"Local candidate SHA-256 `{replay['code_sha256']}`. Full suite result — {tests}. "
             "The two native compiler graphs, original controller baseline hash, recorded alignment, pedagogical routes and conversation history were recovered for each item. "
             "Each emitted sentence passed the native whole-text, arithmetic, cumulative work-left and ordered edit-receipt checks. "
             "The public-target review was attached afterward by output SHA-256. Both reviewed edits are non-disclosing and ask for an intermediate decision.",
             "| Regression | Both archived solvers | Public target | Changed | Whole-target verification |\n|---|---:|---:|---|---|"]
    for row in rows:
        review = row["human_review"]
        parts[-1] += f"\n| {row['key']} | {row['answers']['primary'][0]} | {review['public_answer']} | {row['emitted']} | " + ("Pass" if row["emitted"] and review["matches_public_target"] else "Held") + " |"
    parts.extend(["The typed arithmetic adapter supports addition, subtraction, multiplication, division, explicit rates and source-bound fractions. "
                 "A tainted reply can also trigger a question about a source-stated constraint with one remaining verified decision. "
                 "The three abstentions preserve the original baseline byte for byte. Replacing the editor alone cannot correct four pairs of agreeing compiler graphs that solve a different public target.",
                 "[Verbatim CPU receipt and per-file digests](outputs/quarantine-wave4/wave7-local-edit-replay.json) · [Output-bound audit](wave7_replay_review.json) · [Sealed archive manifest](outputs/quarantine-wave4/archive.json)",
                 "## Verbatim regression audit"])
    for row in rows:
        parts += [f"### {row['key']}", "Before"+block(row["baseline"]), "After"+block(row["output"]),
                  row["human_review"]["audit"] + " Output SHA-256 `"+row["output_sha256"]+"`."]
    parts += ["## H100 diagnostic and releases",
              "The required minimum was three clean CPU edits. The 25-item H100 diagnostic has no Wave 7 submission, job step, GPU measurements or output texts. No track was promoted.",
              "| Planned cohort | Assigned | Assessed on H100 | Production VCEG release |\n|---|---:|---:|---|\n| Pinned MathTutorBench | 4 | 0 | Held |\n| Pinned LongTutor | 4 | 0 | Held |\n| Pinned EduardoRL | 4 | 0 | Held |\n| Supplemental LongTutor | 8 | 0 | Held |\n| Separate MTB regressions | 5 | 0 | Held |",
              "Pinned cohort SHA-256 `"+inv["wave4_request"]["pinned"]+"`. Supplemental cohort SHA-256 `"+inv["wave4_request"]["supplemental"]+"`. "
              "The prior 26 controller rows per output arm remain quarantined. Disk archive manifest SHA-256 `"+inv["archive_manifest_sha256"]+"`.",
              "## Scheduler",
              f"Sole coordinator PID **{inv['coordinator_pid']}**. Process matches {inv['coordinator_verification']['matching_pids']}. "
              f"The old PID was {remote['scheduler_window']['previous_pid']}. "
              f"The original watch window ends {datetime.fromtimestamp(remote['scheduler_window']['deadline_epoch'], timezone(timedelta(hours=8))).isoformat(timespec='seconds')}, "
              f"with {inv['coordinator_verification']['remaining_seconds']//60} minutes left at inventory time.",
              "The deployed scheduler requests a fixed 15 minutes for future EduardoRL jobs. At a full 15 minutes it reserves 225 seconds for checkpointing and scoring. "
              "Job 113026 already had its allocation request. Existing jobs retain their submitted settings. "
              "The observed four-minute timeout was 113020. Its last recorded GPU sample follows."+block(remote["eduardo_prior_gpu_last"]),
              "New EduardoRL allocations from scontrol"+block("\n".join(f"{j}  {' '.join(vals)}" for j,vals in remote["new_eduardo_limits"].items()) or "None in the current queue"),
              "Scheduler-only deployed files"+block("\n".join(f"{v}  {k}" for k,v in remote["scheduler_sha256"].items())),
              "Live Slurm queue (ID, name, state, GPU request, time limit, reason)"+block(remote["queue"]),
              "Job tasks"+block("\n".join(f"{k}  {v}" for k,v in remote["active_tasks"].items() if v)),
              "Slurm accounting (ID, partition, state, exit, elapsed, limit). A pending job has no batch step. Superseded debug job 113011 was cancelled before allocation."+block(remote["accounting"]),
              "Partition availability and scheduler start estimates"+block(remote["partitions"]) + block(remote["expected"])]
    tables=benchmark_tables(inv)
    parts.extend(["## Main benchmark tables",f"Aggregate snapshot {remote['as_of']}. Scored denominators and committed checkpoint counts are reported separately.",tables,
                  "## Handoff","Refresh the live tables from the harness directory with `bash harvest_wave7.sh`. "
                  "Reproduce the CPU decision with `../.venv/bin/python -B replay_wave7.py`. "
                  "The staging command `bash stage_wave7.sh` checks the local file digests and the reviewed CPU gate before opening a remote connection. "
                  "A new evaluation of repaired compiler graphs needs its own provenance and comparison with the sealed five-item replay. "
                  "The existing coordinator continues the non-VCEG benchmark queue. "
                  "[Live inventory](wave7_inventory.json)"])
    atomic(H/"H100_WAVE7_STATUS.md","\n\n".join(parts)+"\n")

if __name__ == "__main__":
    main()
