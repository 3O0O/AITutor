"""Rebuild the Phase I report locally. --refresh reads Slurm and pulls validated job outputs only."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile

from phase1_masks import DEFINITIONS, load_masks
from phase1_score import ARMS, RMS, TOL, require
from phase1_sync import AUDIT, E, H, R, fetch, hashes, remote, sha
from phase1_utility import LABELS, analyze, outcome, validate_pairs

JOB = "114487"
WATCHER = 4083706
MARKDOWN = H / "PHASE1_MTB_919_UTILITY_AND_OPS_REPORT.md"
SIDECAR = H / "phase1_mtb_919_utility_and_ops_report.json"
SCRIPT = R / AUDIT / "phase1_score.sbatch"
RM = {"native": "Native Qwen2.5-1.5B", "lrec": "LREC 2026 0.5B"}
FILES = [
    "../pytest.ini", "advance.py", "test_advance_resilience.py", "tasks.py", "controls.py",
    "run.py", "test_prompt_privacy.py", "phase1_prompt_allowlist.diff", "phase1_masks.py",
    "test_phase1_masks.py", "phase1_score.py", "phase1_score.sbatch", "phase1_sync.py",
    "phase1_utility.py", "test_phase1_utility.py", "phase1_cache_crosscheck.py", "phase1_report.py",
    "phase1_evidence/phase1-hold.json", "phase1_evidence/initial-slurm.txt",
    "phase1_evidence/owner.log", "phase1_evidence/deployment.log", "phase1_evidence/pytest.log",
    "phase1_evidence/cache-crosscheck.json", "phase1_evidence/sync.json",
    "phase1_evidence/status.json", "phase1_evidence/slurm-polls.txt",
    "phase1_provenance.py", "phase1_evidence/provenance.json", "mtb_overlap.json",
    "score.py", "dual_summary.py", "wave17-tested-build.json",
    "test_phase1_report.py",
]
ACCOUNT = "JobID,JobName,State,ExitCode,Submit,Start,End,Elapsed,NodeList"
POLL = E / "slurm-polls.txt"
STATE = E / "status.json"
ROOT = H / AUDIT


def read(path):
    return json.loads(path.read_bytes())


def dump(path, doc):
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    tmp.replace(path)


def snapshot(plan):
    data = remote("bash", "-c", """
set -eu
date -Is
squeue -u <CLUSTER_USER>
echo ===
sacct -j 114380,114382,114383,114487 -nP -o """ + ACCOUNT + """
echo ===
ps -ef | awk '/[a]dvance[.]py/ && $8 ~ /python/ {print}'
cat logs/dispatch.lock
if flock -n logs/dispatch.lock true; then echo 'lock free'; else echo 'lock held'; fi
tail -n 6 logs/phase1-coordinator.log
""").decode()
    queue, accounting, owner = data.split("===\n")
    at, queue = queue.split("\n", 1)
    jobs = {}
    for line in accounting.splitlines():
        cols = line.split("|")
        require(len(cols) == len(ACCOUNT.split(",")) and cols[0] not in jobs, "malformed accounting")
        jobs[cols[0]] = dict(zip(ACCOUNT.split(","), cols))
    require({"114380", "114382", "114383", JOB} <= jobs.keys(), "missing job")
    paths = [Path(k) for k in plan["files"]]
    paths.extend([Path("src/h100_benchmarks/advance.py"), Path("logs/phase1-hold.json"),
                  *(AUDIT / f for f in ("phase1_score.py", "phase1_score.sbatch", "preflight.json"))])
    actual = hashes(paths)
    for p, digest in actual.items():
        if str(p) in plan["files"]:
            expected = plan["files"][str(p)]
        else:
            local = E / p.name if p.name == "phase1-hold.json" else ROOT / p.name if p.name == "preflight.json" else H / p.name
            expected = sha(local)
        require(digest == expected, f"source drift {p}")
    result = dict(at=at, squeue=queue, sacct=accounting, fields=ACCOUNT, jobs=jobs, watcher=owner,
                  remote_sha256={str(R / k): v for k, v in actual.items()})
    dump(STATE, result)
    return result


def collect(plan, refresh):
    status = snapshot(plan) if refresh else read(STATE)
    jobs = status["jobs"]
    completed = all(jobs.get(j, {}).get("State") == "COMPLETED" and jobs[j]["ExitCode"] == "0:0"
                    for j in (JOB, JOB + ".batch"))
    if not completed:
        return status, None, []
    paths = [AUDIT / "paired.json", *(AUDIT / a / (rm + ".sqlite") for a in ARMS[1:] for rm in RMS)]
    if refresh:
        with tempfile.TemporaryDirectory(dir=E) as tmp:
            stage = Path(tmp)
            fetch(paths, stage)
            validate_pairs(plan, stage / AUDIT, JOB)
            for p in paths:
                dest = H / p
                require(dest.resolve() == dest, "symlink destination")
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    require(sha(stage / p) == sha(dest), "local result conflict")
                else:
                    os.replace(stage / p, dest)
    payload = validate_pairs(plan, ROOT, JOB)
    files = [dict(local=str(H/p), remote=str(R/p), sha256=sha(H/p)) for p in paths]
    return status, payload, files


def identical_outcomes(rows):
    """Count known same-text endpoints without estimating any changed reply."""
    out = {}
    for rm in RMS:
        for group in ("edited", "all"):
            for arm in ARMS[1:]:
                selected = [r for r in rows if group == "all" or r["changed"]["vceg"]]
                same = [r["cached"][rm] for r in selected if not r["changed"][arm]]
                labels = [outcome(v["direct"], v["teacher"]) for v in same]
                out["/".join((rm, group, arm))] = {
                    "identical": len(same), "changed": len(selected)-len(same),
                    **{k+"->"+k: labels.count(k) for k in ("W","T","L")}}
    return out


def build(refresh):
    plan = read(ROOT / "preflight.json")
    status, payload, files = collect(plan, refresh)
    state = status["jobs"][JOB]
    rows = payload["rows"] if payload else plan["rows"]
    stats = analyze(rows, payload is not None)
    masks = load_masks()
    for r in rows:
        r["masks"] = masks[r["key"]]
    def ids(pred):
        return [r["rowids"]["receipt"] for r in rows if pred(r)]
    sync = read(E / "sync.json")
    initial = read(E / "sync-initial.json") if (E / "sync-initial.json").exists() else sync
    for f in sync["files"]:
        require(sha(Path(f["local"])) == f["local_sha256"] == f["remote_sha256"], f["local"])
    tests = (E / "pytest.log").read_text().splitlines()[-1].strip("= ")
    require(re.fullmatch(r"\d+ passed(, \d+ subtests passed)? in [\d.]+s", tests), "pytest not green")
    deployment = (E / "deployment.log").read_text()
    match = re.search(r"coordinator (\d+) start_epoch ([\d.]+) end_epoch ([\d.]+) phase1 True", deployment)
    require(match and int(match[1]) == WATCHER and float(match[3]) - float(match[2]) == 86400, "watch")
    start, end = (datetime.fromtimestamp(float(match[i])).astimezone().isoformat() for i in (2, 3))
    verified = (E / "owner.log").read_text()
    require("exclusive flock confirmed" in verified and "PID lock descriptor ['3']" in verified, "lock")
    watcher = dict(pid=WATCHER, previous_pid=831569, previous_pid_present=False, previous_watchers=0,
                   command="python3 -Bu src/h100_benchmarks/advance.py --watch-minutes 1440 --phase1",
                   cwd=str(R), start=start, end=end, minutes=1440, initial_verified_processes=1,
                   initial_lock_held=True, verification=verified, lock=str(R/"logs/dispatch.lock"),
                   pidfile=str(R/"logs/phase1-coordinator.pid"), log=str(R/"logs/phase1-coordinator.log"),
                   hold=str(R/"logs/phase1-hold.json"), policy=read(E/"phase1-hold.json"),
                   remote=str(R/"src/h100_benchmarks/advance.py"),
                   sha256=sha(H/"advance.py"), hold_sha256=sha(E/"phase1-hold.json"))
    require(watcher["sha256"] in deployment and watcher["hold_sha256"] in deployment, "deployment identity")
    polls = POLL.read_text().strip().split("\n\n")
    scoring = dict(id=JOB, state=state["State"], batch=status["jobs"].get(JOB+".batch"), script=str(SCRIPT),
                   submitted=state["Submit"], time="00:15:00", partition="gpu",
                   gres="gpu:nvidia_h100_80gb_hbm3:1", root=str(R/AUDIT),
                   stdout=str(SCRIPT.parent / ("mtb-prefix919-"+JOB+".out")),
                   stderr=str(SCRIPT.parent / ("mtb-prefix919-"+JOB+".err")),
                   script_sha256=sha(H/"phase1_score.sbatch"), source_sha256=sha(H/"phase1_score.py"),
                   preflight_sha256=sha(ROOT/"preflight.json"), result_files=files,
                   tolerance=TOL, sanity_ids=ids(lambda r:r["key"] in plan["sanity"]),
                   expected_teacher_checks=sum(plan["changed"].values())+len(plan["sanity"]),
                   distinct_selected=len(ids(lambda r:any(r["changed"].values()) or r["key"] in plan["sanity"])),
                   checked_results={k:v for k,v in payload.items() if k!="rows"} if payload else None)
    prefix = {k:v for k,v in plan.items() if k!="rows"}
    prefix.update(first_key=rows[0]["key"], last_key=rows[-1]["key"],
                  receipt_rowids=ids(lambda r:True), edited_rowids=ids(lambda r:r["changed"]["vceg"]),
                  prompt_only_changed_rowids=ids(lambda r:r["changed"]["prompt_only"]),
                  abstention_rowids=ids(lambda r:not r["changed"]["vceg"]),
                  historical_cache_context_digest_available=False)
    proof = read(E/"provenance.json")
    require(proof["script_sha256"] == sha(H/"phase1_provenance.py")
            and proof["verified_job_manifests"] == len(plan["jobs"])
            and proof["old"]["code"] == plan["release"]
            and len(set(proof["prompt_streams"].values())) == 1, "release proof mismatch")
    for name in proof["changes"]:
        require(proof["local"]["files"][name] == sha(H/name), "stale prompt proof")
    prompts = dict(diff=(H/"phase1_prompt_allowlist.diff").read_text(), sentinel="test_prompt_privacy.py",
                   installed_mtb_rows=proof["unique_keys"], templates=len(proof["configs"]),
                   mutated_fields=len(proof["mutations"]), mutation_keys=proof["mutations"],
                   old_new_and_mutated_prompt_sha256=proof["prompt_streams"]["original"],
                   installed_scope="Pre-tokenizer MTB via in-memory Python 3.10.12, Jinja2 3.1.6, PyYAML 6.0.3. LT and Eduardo synthetic tests.",
                   local_dependencies="Cached wheels only, Jinja2 3.1.6, PyYAML 6.0.4, MarkupSafe 3.0.4",
                   local_wave17_overlay=proof["local"]["code"],
                   local_wave3_hash=proof["local_wave3"],
                   deployed_to_generation=False)
    return dict(phase="Plan A Phase I", paid_api_ca=0, local_root=str(H), remote_root=str(R),
                snapshot=status, coordinator=watcher, scoring=scoring, prefix=prefix,
                slurm_initial=(E/"initial-slurm.txt").read_text(), polls=polls,
                actions={"114380":"Preserved Eduardo-4b post", "114382":"Preserved LT baselines",
                         "114383":"scontrol hold denied by cluster policy. Confirmed PENDING at 0:00 and cancelled only while pending. No rows lost.",
                         JOB:"Submitted once. No automatic retry."},
                sync=sync, tutor_initial=initial["files"][0], prompts=prompts, tests=tests,
                pytest_command=str(H.parent/".venv/bin/pytest")+" -q", pytest_cwd=str(H.parent),
                release_evidence=proof,
                cache_crosscheck=read(E/"cache-crosscheck.json"), masks=DEFINITIONS,
                paired=payload is not None, stats=stats, rows=rows,
                identical_text_only=identical_outcomes(rows),
                artifact_sha256={str((H/f).resolve()):sha(H/f) for f in FILES})


def pct(value):
    return "—" if value is None else f"{100*value:.3f}%"


def render(d):
    p, j, c, sync = (d[k] for k in ("prefix", "scoring", "coordinator", "sync"))
    stats, paired, snap = d["stats"], d["paired"], d["snapshot"]
    counts = sync["counts"]
    at = datetime.fromisoformat(snap["at"])
    submitted = datetime.fromisoformat(j["submitted"]).replace(tzinfo=at.tzinfo)
    elapsed = int((at-submitted).total_seconds())
    wait = (f"Pending for {elapsed//60} min {elapsed%60} s at the snapshot. "
            "The accepted job remains queued." if j["state"] == "PENDING"
            else "Both the job and its batch step must finish successfully before paired analysis.")
    state = ("Both the allocation and batch step completed with exit 0:0. "
             "The candidate and teacher parity checks passed on both instruments."
             if paired else wait + " Paired estimates, transitions and sanity-check results are unavailable.")
    result = []
    add = result.append
    add(f"""# Plan A · Phase I · MathTutorBench utility and operations

**Cut at {snap['at']} · 0 CA · 919 committed dialogues.** One H100 scoring job, `{JOB}`, is **{j['state']}**. {state}

The old policy edited **{p['changed']['vceg']}/{p['n']} ({p['changed']['vceg']/p['n']:.3%})** and returned the exact direct bytes on {p['abstentions']} abstentions. Prompt-only changed {p['changed']['prompt_only']} replies overall and 22 on the 26 edited rows. The 919 rows form a development prefix. There are only two edits in the known-unseen view.

## Reward-model results

Each instrument uses its own stored teacher score. A strict win requires a higher score. An exact tie contributes zero wins and stays separate from a loss. A margin is the candidate score minus the teacher score. These rates measure teacher-relative outcomes on assigned turns. They do not measure head-to-head preferences or learner gains.
""")
    if not paired:
        add("Only the direct cache has measured results at this cut. Exact fallback bounds the all-assigned VCEG change between −6 and +20 wins on Native and between −4 and +22 on LREC.\n")
    add("| Instrument | Population | Arm | n | W / T / L | Win rate | Mean score | Mean teacher | Mean margin | Clipped strings |\n|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for rm in RMS:
        for frame in ("edited/full", "all/full"):
            s = stats[rm][frame]
            for arm, a in s["arms"].items():
                add(f"| {RM[rm]} | {frame.split('/')[0]} | {arm} | {s['n']} | {a['win']} / {a['tie']} / {a['loss']} | {pct(a['win_rate'])} | {a['mean_score']:.6f} | {s['mean_teacher']:.6f} | {a['mean_margin']:+.6f} | {a['clipped_strings']} |")
    if paired:
        add("\n### Changes from direct\n")
        add("The first state is direct versus teacher. The second is the indicated arm versus that same teacher. L→W counts recoveries, W→L damage, W→W retained wins and L→L unrecovered losses. The last five categories keep every teacher tie visible.\n")
        add("| RM | Frame | Arm | Δ wins | Δ pp | "+" | ".join(k.replace("->", "→") for k in LABELS)+" |\n|---|---|---|"+"---:|"*11)
        for rm in RMS:
            for frame in ("edited/full", "all/full"):
                for arm, t in stats[rm][frame]["transitions"].items():
                    add(f"| {rm} | {frame.split('/')[0]} | {arm} | {t['delta_wins']:+d} | {t['delta_pp']:+.3f} | "+" | ".join(str(t["counts"][k]) for k in LABELS)+" |")
    else:
        add("\n### What the identical replies already establish\n")
        add("These are direct-cache counts restricted to byte-identical replies under the reuse rule. They exclude every changed reply. The ten numerical parity probes and the complete transition tables still require the GPU run.\n")
        add("| RM | Frame | Arm | Identical | W→W | L→L | T→T | Awaiting changed scores |\n|---|---|---|---:|---:|---:|---:|---:|")
        for key, t in d["identical_text_only"].items():
            add("| "+" | ".join(key.split("/"))+f" | {t['identical']} | {t['W->W']} | {t['L->L']} | {t['T->T']} | {t['changed']} |")
    add("\n### Assigned turns by task and overlap\n")
    add("Cells show strict wins and rates. The masks overlap. They describe Native RM training exposure. The same keys are used for LREC, whose training overlap is unknown. A dash denotes unavailable results or an empty cell. The JSON includes intersections, ties, means, clipping and row-level assignments.\n")
    add("| Frame | n | VCEG edits | Native direct | Native prompt_only | Native VCEG | LREC direct | LREC prompt_only | LREC VCEG |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for frame, s in stats["native"].items():
        if frame.startswith("edited/") or frame.endswith(("missing_stem", "nonempty_stem")):
            continue
        cells = []
        for rm in RMS:
            for a in ARMS:
                info = stats[rm][frame]["arms"].get(a)
                cells.append(f"{info['win']} ({pct(info['win_rate'])})" if info and s["n"] else "—")
        add(f"| `{frame}` | {s['n']} | {s['changed']['vceg']} | "+" | ".join(cells)+" |")
    add("")
    for key, definition in DEFINITIONS.items():
        add(f"- `{key}` — {definition}")
    add(f"""
The 178-key replay is scaffolding only. Its intersection with this prefix is 105. The other prefix intersections contain 681 complete-excluded, 558 prefix-excluded, and 99 known-unseen rows. None of the assigned questions is blank.

## Scoring protocol and provenance

- All {p['n']} receipts have consecutive rowids **1–{p['n']}** from `{p['first_key']}` to `{p['last_key']}`. The sidecar records each task/index key, the six actual SQLite rowids, and all text, teacher and context hashes. Direct and RM rowids need not equal the receipt rowid.
- VCEG edit rowids are `{', '.join(map(str,p['edited_rowids']))}`.
- All {len(p['jobs'])} contributing scheduler manifests agree on release `{p['release']}` and source bundle `{p['bundle']}`. Job boundaries and manifest hashes appear in `prefix.jobs`. The receipts verify the cached direct hash, emitted hint hash, exact text and decision.
- Reconstructing all 27 ordered source files matched the tested build and every individual digest. Each job manifest independently logs 13 of those files and all 14 selected shared dependencies. All matched. The remaining overlay files are bound by the build identifier. Standalone Eduardo post uses `{R}/src/h100_benchmarks/eduardo.py` with SHA-256 `{d['release_evidence']['standalone_eduardo']}`.
- The direct universe contains exactly {p['direct_keys']:,} task/index keys. Both RM tables contain the same {p['cached_keys']:,} dialogue keys. The control tables match the exact controller key set and direct prefix order. All three arms match the current source teacher and scoring context on all assigned keys.
- Ordered teacher digest `{p['teacher_digest']}`. Ordered context digest `{p['context_digest']}`. Each hashes compact UTF-8 JSON of ordered [key, digest] pairs. Context keys are sorted.
- **Evidence limit.** Both original score tables contain only `key, a, b, clipped`. A historical teacher or context digest cannot be recovered from them. Recomputing all 490 published numeric fields across 59 frames gave exact agreement. Historical direct RM job `112655` and `112655.batch` both completed 0:0. The inherited prompt digest identifies the base generation only.
- The submitted script uses the project's configured `models/Qwen2.5-1.5B-pedagogical-rewardmodel` and `models/towards-reward-modeling-tutors` paths. The first is a pre-existing link to shared weights and is used only for reading. The script calls the pinned `score.reward` with FP32, TF32 disabled, original serialization and tokenizer selection. LREC independently keeps the last 1,024 tokens. Direct and identical fallback values come from cache.
- Per RM the plan is 26 VCEG changes, 845 prompt-only changes and 10 evenly spaced abstentions. It compares each re-scored teacher to its cached value, giving {j['expected_teacher_checks']} checks over {j['distinct_selected']} distinct keys. Absolute tolerance is `{j['tolerance']}` with zero relative tolerance. Strict wins always use the original teacher and no tolerance. Unchanged probes also require candidate and clipping parity.
- Probe rowids are `{', '.join(map(str,j['sanity_ids']))}`. No tutor text is generated for this comparison.
""")
    if paired:
        add("| RM | Receipt | Direct | Re-score | Teacher | Teacher re-score | Absolute candidate error | Absolute teacher error |\n|---|---:|---:|---:|---:|---:|---:|---:|")
        for rm in RMS:
            checks = j["checked_results"]["checks"][rm]
            for z in checks["sanity"]:
                add(f"| {rm} | {z['rowid']} | {z['direct']:.8f} | {z['candidate']:.8f} | {z['teacher']:.8f} | {z['rescored_teacher']:.8f} | {z['candidate_abs_error']:.3g} | {z['teacher_abs_error']:.3g} |")
        for rm in RMS:
            checks = j["checked_results"]["checks"][rm]
            add(f"\n{RM[rm]} had {checks['teacher_checks']} teacher checks with maximum absolute error {checks['max_teacher_abs_error']:.3g}.")
    add(f"""
### Job {JOB}

Submitted once at {j['submitted']} +08:00 on `gpu` for `{j['gres']}` with limit `{j['time']}`. Production databases are opened read-only. All scoring outputs and cache directories are isolated. The six production database digests still matched preflight at the snapshot.

- Batch script `{SCRIPT}`
- SHA-256 `{j['script_sha256']}`
- Scoring code `{R/AUDIT/'phase1_score.py'}`
- SHA-256 `{j['source_sha256']}`
- Standard output `{j['stdout']}`
- Standard error `{j['stderr']}`
- Result target `{R/AUDIT/'paired.json'}`

| Remote production input relative to `{R}` | SHA-256 |
|---|---|""")
    for name, digest in p["files"].items():
        add(f"| `{name}` | `{digest}` |")
    add(f"""
## Coordinator and queue

The earlier PID `831569` was absent and the initial process scan found no watcher. Slurm rejected `scontrol hold 114383` because this cluster forbids modifying submitted jobs. A second check confirmed the exact job name, user, PENDING state and 0:00 elapsed. The fallback `scancel --state=PENDING --user=<CLUSTER_USER> --name=mtb-vceg-wave1 114383` cancelled the waiting job with no allocation. The 919 receipts remain intact. Jobs `114380` and `114382` were left in place.

The coordinator retries read-only queries up to four attempts, each bounded at 30 seconds, with 2, 4 and 8 seconds between attempts. On exhaustion it logs UNKNOWN, blocks dispatch, sleeps for the next poll and re-reads both predecessors as needed. A durable intent with UUID and run hash precedes a single submission attempt. An uncertain acknowledgement blocks new work until exact scheduler evidence resolves it. The persistent Phase I hold permits only Eduardo-4b post and LT baselines. The scheduler decides when each starts.

- Verified one watcher, PID `{WATCHER}`, with an exclusive flock and descriptor 3. Start `{c['start']}`. Scheduled end `{c['end']}`.
- In `{R}` the command is `{c['command']}`.
- PID file `{c['pidfile']}`
- Lock `{c['lock']}`
- Log `{c['log']}`
- Deployed file `{c['remote']}`
- Local and remote SHA-256 `{c['sha256']}`
- Persistent hold `{c['hold']}`
- Local and remote SHA-256 `{c['hold_sha256']}`

### Latest scheduler evidence

`squeue -u <CLUSTER_USER>` and `sacct -j 114380,114382,114383,114487 -nP -o {ACCOUNT}` at {snap['at']}. Pending exit codes are provisional. The sidecar includes {len(d['polls'])} poll snapshots.

```text
{snap['squeue'].rstrip()}
{snap['sacct'].rstrip()}
```

### Process and lock check

```text
{snap['watcher'].rstrip()}
```

### Initial and post-cancellation evidence

The initial accounting columns were JobID, JobName, State, ExitCode, Start, End, Elapsed and NodeList.

```text
{d['slurm_initial'].rstrip()}
```

## Checkpoint sync

Snapshot at {sync['at']}. TutorRL-7B post moved from {d['tutor_initial']['before_keys']} local cells to **{counts['tutor_cells']}** and matches the exact cold key set. The old local digest was `{d['tutor_initial']['before_sha256']}`. The remote TutorRL attempt table had 15,808 attempts on 494 indices.

Eduardo-4b has **{counts['eduardo_indices']}/494** evaluated indices, {counts['eduardo_attempts']:,} attempts, {counts['eduardo_cells']} cells and {counts['grade_keys']} grades. Both same and transfer have 16 draws per index. The original 494 trajectories are complete. LT has **{counts['lt_bundles']}/1,000** five-arm bundles and {counts['lt_texts']:,} texts. A live watcher permits continuation for 24 hours. Queue priority can delay completion beyond that window.

The transfer compared remote hashes before and after copying to a temporary local directory. SQLite integrity and key checks preceded local installation. Every digest below matches on both hosts. Append the relative path to local `{H}` or remote `{R}`.

| Artifact | SHA-256 |
|---|---|""")
    for f in sync["files"]:
        add(f"| `{Path(f['local']).relative_to(H)}` | `{f['local_sha256']}` |")
    for f in j["result_files"]:
        add(f"| `{Path(f['local']).relative_to(H)}` | `{f['sha256']}` |")
    add(f"""
## Prompt boundary and tests

The new generation context permits question and visible history on dialogue tasks, the designated learner work on StepVerify, and configuration-provided demonstrations. Reference teacher text, solution, gold labels and targets remain separate for evaluation. LT passes selected features and memory queries. The controls and tokenizer also project nested turns to their required text fields.

The 17 prompt tests include sentinel substitutions through the template, controls entry point, LT projection and Eduardo chat view. A read-only, in-memory check on the nine installed MTB templates preserved all 10,602 full records. Mutating 12 hidden fields preserved the pre-tokenizer prompt stream. SHA-256 for compact UTF-8 [key, prompt] JSON Lines in task order was `{d['prompts']['old_new_and_mutated_prompt_sha256']}`. LT and Eduardo used synthetic fixtures. Jinja2 3.1.6, MarkupSafe 3.0.4 and PyYAML 6.0.4 were installed in the local virtual environment from cached wheels.

Generation edits remain local to preserve the active LT output hash and old release identity. The local wave17 overlay now hashes to `{d['prompts']['local_wave17_overlay']}` and the local wave3 implementation to `{d['prompts']['local_wave3_hash']}`. Neither was promoted.

**{d['tests']}** with `{d['pytest_command']}` from `{d['pytest_cwd']}`. The local `pytest.ini` supplies the same import roots as the project test launcher. No tests were deselected. The suite includes 28 coordinator resilience tests and seven checks of scoring, handoff, denominator and transition logic.

<details>
<summary>Exact generation allowlist diff</summary>

```diff
{d['prompts']['diff'].rstrip()}
```

</details>

## Reproduction and artifact checksums

The machine-readable report is `{SIDECAR}`. It includes all row-level scores available at this cut and the exact mask flags. Running `../.venv/bin/python -B phase1_report.py --refresh` from `{H}` reads the current Slurm receipt and refreshes the paired tables only after both job and batch succeed and all parity checks pass. It never submits a job. Checkpoint sync is recorded separately at its own timestamp.

| Local file relative to `{H}` | SHA-256 |
|---|---|""")
    for path, value in d["artifact_sha256"].items():
        add(f"| `{os.path.relpath(path, H)}` | `{value}` |")
    return "\n".join(result) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    data = build(args.refresh)
    markdown = render(data)
    dump(SIDECAR, data)
    tmp = MARKDOWN.with_suffix(".partial")
    tmp.write_text(markdown)
    tmp.replace(MARKDOWN)
    inventory = dict(data["artifact_sha256"])
    inventory.update({f["local"]:f["local_sha256"] for f in data["sync"]["files"]})
    inventory.update({f["local"]:f["sha256"] for f in data["scoring"]["result_files"]})
    inventory.update({str(path):sha(path) for path in (MARKDOWN, SIDECAR)})
    (E/"phase1_verified.sha256").write_text("".join(
        f"{value}  {name}\n" for name,value in sorted(inventory.items())))
    print(data["snapshot"]["at"], data["scoring"]["state"], "paired", data["paired"])
    for path in (MARKDOWN, SIDECAR):
        print(sha(path), path)


if __name__ == "__main__":
    main()
