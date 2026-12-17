# Speedup 1 + 2 launch report

**14 December 2026 · Asia/Shanghai · 0 CA**  

## Queue and coordinator

**Live cut at 2026-12-14T20:36:13+08:00**. The following output is from `squeue -h -u <CLUSTER_USER> -o '%i|%j|%T|%M|%l|%r'`.

```text

```

All three jobs remained pending for priority during the short watch. No pilot rows or canary outcome were available at the cut. See the submission receipts（归档引用）, short watch（归档引用）, final queue and accounting（归档引用） and Slurm paths, lock and checksums（归档引用）. Queue occupancy counts pending requests. No throughput multiplier or reduction in queue time has been measured.

The single coordinator is **PID 667633**. It runs `python3 -Bu src/h100_benchmarks/advance.py --watch-minutes 1440 --phase1` from the project root. Its 24-hour window runs from 14 December 20:33:16 to 15 December 20:33:16. The PID in `logs/phase1-coordinator.pid` matches `logs/dispatch.lock`, and a second nonblocking lock attempt failed. The new log is `logs/speedup-1-2-coordinator.log`.

The initial poll found PID 4083706. I verified the command, owner, lock and absence of an outstanding submission before sending SIGTERM and confirming exit. Under exclusive lock on the same inode, `8523593488`, I atomically installed the Mac-authored hold（归档引用） at `logs/phase1-hold.json`. Its `all legacy dispatch` mode blocks all legacy submissions, including LT, Eduardo, Omni-Edu-4B and old-policy MTB. The watcher reads the queue and leaves the Wave 18 arms to their separate submission script. The file persists past the watch window. Resumption of legacy work requires an explicit policy change. There is no automatic Wave 18 resubmission or scoring in this watcher.

### Job disposition

| Job | Observed before action | Verified outcome |


### Preserved checkpoints

SQLite integrity checks and byte-for-byte SHA-256 comparisons matched across five databases before（归档引用） and after（归档引用） submission. These receipts give the exact relative database paths and digests. Reads used immutable read-only connections after checking for sidecars.

| Track | Verified committed data |
|---|---|
| LT baselines | 715/1,000 complete bundles, 3,575 texts across five arms |
| Eduardo-4b | 252/494 post items, 8,064 attempts across both conditions and 16 draws per condition, 504 graded cells, 494 trajectories |
| MTB | 919 consecutive controller receipts, rowids 1–919 |

Eduardo had advanced from 231 to 252 by the time the hold took effect. The earlier Phase I snapshot is historical. The counts above come from the live checkpoint check.

## Slice configuration and NFS isolation

| Script | Job or scope | Slurm time | Soft budget | Writable panel |
|---|---|---|---|---|
| `wave18_canary16.sbatch` | 114556 · 16 Qwen rows | 00:15:00 | 840 s | `canary16/` |
| `wave18_pilot_qwen.sbatch` | 114557 · 128 Qwen rows | 00:55:00 | 3,000 s | `qwen/` |
| `wave18_pilot_tutorrl.sbatch` | 114558 · 128 TutorRL rows | 00:55:00 | 3,000 s | `tutorrl/` |
| `wave18_pilot_score.sbatch` | After both full panels | 00:15:00 | 840 s | `score/` |
| `wave.sbatch` | Future LT, Eduardo, MTB, controls and rollouts | 00:55:00 | At most 3,000 s | Existing production checkpoints |

The previous pilot scripts requested 49 minutes and 2,680 seconds of compute. The canary retained its 15 minutes. The previous score file actually requested 49 minutes and was corrected to 15. [advance.py](advance.py) now passes both `--time=00:55:00` and `--time-min=00:55:00` to [wave.sbatch](wave.sbatch). Production sets `WAVE_DEADLINE=min(now+3000, Slurm end−300)`. The prior production cap was 41 minutes and Eduardo had a 15-minute override. The resume check recognizes only the pinned old-to-new launcher and timing change, with all other recorded run fields identical. Separate RM and diagnostic launchers were left unchanged. A longer minimum allocation can change backfill eligibility.

The [launcher](wave18_candidate/launch.sh) passes a separate `--out` to each [runner](wave18_candidate/pilot128.py). The run root is `wave18-runs/0150208e71c44a8217144564c0a6240e583656458e8d9d562b9c59338fa037df/`. Slurm reports distinct stdout and stderr parents with three distinct non-symlink directory inodes. The verified write paths beneath that root are

| Panel | Directory inode | Row database | Public cache |
|---|---:|---|---|
| Canary | 7046645518 | `canary16/Qwen2.5-7B-Instruct.sqlite` | `canary16/public_specs.sqlite` |
| Qwen | 7063531531 | `qwen/Qwen2.5-7B-Instruct.sqlite` | `qwen/public_specs.sqlite` |
| TutorRL | 7723019527 | `tutorrl/TutorRL-7B.sqlite` | `tutorrl/public_specs.sqlite` |

Each directory also owns its locks, SQLite sidecars, `inference.json`, home, HF, XDG, CUDA, Torch, Triton, Inductor and temporary caches. The shared direct databases under `outputs/mtb/<model>/direct/` open with `mode=ro&immutable=1`. The [scorer](wave18_candidate/pilot_rm.py) checks both panels' pins and writes `score/pilot128_scores.sqlite`. Only submission bookkeeping is shared under a submit lock. [Local tests](wave18_candidate/test_canary16.py) exercised the actual shell path selection, separate databases, interruption, resume and score inputs. This verifies disjoint write targets without claiming a completed parallel GPU run.

## Local and remote evidence

- **1,065 passed, 111 subtests passed, 0 failed**, exit 0 in 76.61 s. From `<REPO_ROOT>` I ran the full configured v3 benchmark suite with `audit/v3_vceg/v3/.venv/bin/python -B -m pytest -q -c audit/v3_vceg/v3/pytest.ini audit/v3_vceg/v3`. The test log（归档引用） and build gate（归档引用） record the result. This scope covers the prior 1,053-test gate. Unrelated sibling suites that explicitly write outside the project were excluded.
- The pinned local tokenizer reproduced all 30 replay cases with only the source digest changed. CPU fixtures yielded 12 positive edits and eight rejections. The CLUSTER smoke check（归档引用） verified 128 pinned inputs per backbone and the 8+8 canary selection. Synthetic verification is separate from real model outcomes.
- CLUSTER project root is `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg`. All code edits were local. The helper ran `ensure slurm` before SSH. The release log（归档引用） confirms `sha256sum -c` on the manifest and all **96/96** allowlisted files at `wave18-releases/0150208e71c44a8217144564c0a6240e583656458e8d9d562b9c59338fa037df/`. The manifest SHA-256 is the release directory name.
- A separate deployment（归档引用） staged only the two production files, checked their predecessors and verified the installed bytes under the dispatch lock. The hold and both scripts passed a second checksum verification alongside the release.

| Project path | SHA-256 |
|---|---|
| `src/h100_benchmarks/advance.py` | `f5099080b4af87192b11763e2a94482a3121cfd3e99a307a23a82c17dd525e1d` |
| `src/h100_benchmarks/wave.sbatch` | `867b230b550fab956a2bb53c4c6f48bc6909ebab7c3e6c180b6c9a2dbdeaad7f` |
| `logs/phase1-hold.json` | `b38f427a02208b6b2730373cf0c42189970df741cb5b377f3f2dcd98c6b80e4d` |

## Job 114487 · 919-row Dual-RM results

Both accounting rows were `COMPLETED 0:0` on the initial check. At 20:27:25 the local `../.venv/bin/python -B phase1_report.py --refresh` validated all 919 paired rows and both reward instruments. The [Phase I report](PHASE1_MTB_919_UTILITY_AND_OPS_REPORT.md) and row-level sidecar（归档引用） capture that pre-handoff snapshot.

A win means a strictly higher score than the same stored teacher on the assigned turn. There were no ties. This is an old-policy development prefix with 26 edits (2.829%) and 893 unchanged replies. The results do not estimate Wave 18 performance. The Native instrument recorded no clipped strings. LREC recorded four per full arm.

| Instrument | Rows | Direct wins | Prompt-only wins | VCEG wins |
|---|---:|---:|---:|---:|
| Native Qwen2.5-1.5B | 919 | 285/919 (31.012%) | 282/919 (30.686%) | 290/919 (31.556%) |
| LREC 2026 0.5B | 919 | 247/919 (26.877%) | 425/919 (46.246%) | 262/919 (28.509%) |
| Native Qwen2.5-1.5B | 26 | 6/26 (23.077%) | 8/26 (30.769%) | 11/26 (42.308%) |
| LREC 2026 0.5B | 26 | 4/26 (15.385%) | 8/26 (30.769%) | 19/26 (73.077%) |

### Paired transitions from direct

L→W counts recovered losses, W→L lost wins, W→W retained wins and L→L retained losses. Percentage-point changes use the unrounded counts. The 26-row subset is selected by whether the old VCEG policy edited the draft.

| Instrument | Rows | Comparison arm | L→W | W→L | W→W | L→L | Δ wins | Δ pp |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| Native Qwen2.5-1.5B | 919 | Prompt-only | 135 | 138 | 147 | 499 | -3 | -0.326 |
| Native Qwen2.5-1.5B | 919 | VCEG | 9 | 4 | 281 | 625 | +5 | +0.544 |
| LREC 2026 0.5B | 919 | Prompt-only | 234 | 56 | 191 | 438 | +178 | +19.369 |
| LREC 2026 0.5B | 919 | VCEG | 15 | 0 | 247 | 657 | +15 | +1.632 |
| Native Qwen2.5-1.5B | 26 | Prompt-only | 4 | 2 | 4 | 16 | +2 | +7.692 |
| Native Qwen2.5-1.5B | 26 | VCEG | 9 | 4 | 2 | 11 | +5 | +19.231 |
| LREC 2026 0.5B | 26 | Prompt-only | 4 | 0 | 4 | 18 | +4 | +15.385 |
| LREC 2026 0.5B | 26 | VCEG | 15 | 0 | 4 | 7 | +15 | +57.692 |
