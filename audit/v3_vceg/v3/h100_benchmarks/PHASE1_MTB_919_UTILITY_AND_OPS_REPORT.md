# Plan A · Phase I · MathTutorBench utility and operations


The old policy edited **26/919 (2.829%)** and returned the exact direct bytes on 893 abstentions. Prompt-only changed 845 replies overall and 22 on the 26 edited rows. The 919 rows form a development prefix. There are only two edits in the known-unseen view.

## Reward-model results

Each instrument uses its own stored teacher score. A strict win requires a higher score. An exact tie contributes zero wins and stays separate from a loss. A margin is the candidate score minus the teacher score. These rates measure teacher-relative outcomes on assigned turns. They do not measure head-to-head preferences or learner gains.

| Instrument | Population | Arm | n | W / T / L | Win rate | Mean score | Mean teacher | Mean margin | Clipped strings |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| Native Qwen2.5-1.5B | edited | direct | 26 | 6 / 0 / 20 | 23.077% | 1.347081 | 5.612071 | -4.264990 | 0 |
| Native Qwen2.5-1.5B | edited | prompt_only | 26 | 8 / 0 / 18 | 30.769% | 3.384819 | 5.612071 | -2.227252 | 0 |
| Native Qwen2.5-1.5B | edited | vceg | 26 | 11 / 0 / 15 | 42.308% | 5.530762 | 5.612071 | -0.081309 | 0 |
| Native Qwen2.5-1.5B | all | direct | 919 | 285 / 0 / 634 | 31.012% | 1.393481 | 4.850598 | -3.457117 | 0 |
| Native Qwen2.5-1.5B | all | prompt_only | 919 | 282 / 0 / 637 | 30.686% | 2.767230 | 4.850598 | -2.083368 | 0 |
| Native Qwen2.5-1.5B | all | vceg | 919 | 290 / 0 / 629 | 31.556% | 1.511844 | 4.850598 | -3.338754 | 0 |
| LREC 2026 0.5B | edited | direct | 26 | 4 / 0 / 22 | 15.385% | 5.829110 | 19.176654 | -13.347544 | 0 |
| LREC 2026 0.5B | edited | prompt_only | 26 | 8 / 0 / 18 | 30.769% | 12.724042 | 19.176654 | -6.452612 | 0 |
| LREC 2026 0.5B | edited | vceg | 26 | 19 / 0 / 7 | 73.077% | 22.397535 | 19.176654 | +3.220881 | 0 |
| LREC 2026 0.5B | all | direct | 919 | 247 / 0 / 672 | 26.877% | 8.485630 | 16.993214 | -8.507583 | 4 |
| LREC 2026 0.5B | all | prompt_only | 919 | 425 / 0 / 494 | 46.246% | 15.633416 | 16.993214 | -1.359798 | 4 |
| LREC 2026 0.5B | all | vceg | 919 | 262 / 0 / 657 | 28.509% | 8.954378 | 16.993214 | -8.038836 | 4 |

### Changes from direct

The first state is direct versus teacher. The second is the indicated arm versus that same teacher. L→W counts recoveries, W→L damage, W→W retained wins and L→L unrecovered losses. The last five categories keep every teacher tie visible.

| RM | Frame | Arm | Δ wins | Δ pp | L→W | W→L | W→W | L→L | T→W | W→T | T→L | L→T | T→T |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| native | edited | prompt_only | +2 | +7.692 | 4 | 2 | 4 | 16 | 0 | 0 | 0 | 0 | 0 |
| native | edited | vceg | +5 | +19.231 | 9 | 4 | 2 | 11 | 0 | 0 | 0 | 0 | 0 |
| native | all | prompt_only | -3 | -0.326 | 135 | 138 | 147 | 499 | 0 | 0 | 0 | 0 | 0 |
| native | all | vceg | +5 | +0.544 | 9 | 4 | 281 | 625 | 0 | 0 | 0 | 0 | 0 |
| lrec | edited | prompt_only | +4 | +15.385 | 4 | 0 | 4 | 18 | 0 | 0 | 0 | 0 | 0 |
| lrec | edited | vceg | +15 | +57.692 | 15 | 0 | 4 | 7 | 0 | 0 | 0 | 0 | 0 |
| lrec | all | prompt_only | +178 | +19.369 | 234 | 56 | 191 | 438 | 0 | 0 | 0 | 0 | 0 |
| lrec | all | vceg | +15 | +1.632 | 15 | 0 | 247 | 657 | 0 | 0 | 0 | 0 | 0 |

### Assigned turns by task and overlap

Cells show strict wins and rates. The masks overlap. They describe Native RM training exposure. The same keys are used for LREC, whose training overlap is unknown. A dash denotes unavailable results or an empty cell. The JSON includes intersections, ties, means, clipping and row-level assignments.

| Frame | n | VCEG edits | Native direct | Native prompt_only | Native VCEG | LREC direct | LREC prompt_only | LREC VCEG |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `all/full` | 919 | 26 | 285 (31.012%) | 282 (30.686%) | 290 (31.556%) | 247 (26.877%) | 425 (46.246%) | 262 (28.509%) |
| `all/complete_excluded` | 681 | 20 | 225 (33.040%) | 217 (31.865%) | 228 (33.480%) | 184 (27.019%) | 326 (47.871%) | 195 (28.634%) |
| `all/prefix_excluded` | 558 | 20 | 196 (35.125%) | 184 (32.975%) | 199 (35.663%) | 156 (27.957%) | 288 (51.613%) | 167 (29.928%) |
| `all/known_unseen` | 99 | 2 | 37 (37.374%) | 30 (30.303%) | 37 (37.374%) | 31 (31.313%) | 50 (50.505%) | 33 (33.333%) |
| `all/replay_178` | 105 | 3 | 28 (26.667%) | 37 (35.238%) | 27 (25.714%) | 28 (26.667%) | 54 (51.429%) | 31 (29.524%) |
| `scaffolding/full` | 471 | 13 | 109 (23.142%) | 144 (30.573%) | 112 (23.779%) | 109 (23.142%) | 214 (45.435%) | 117 (24.841%) |
| `scaffolding/complete_excluded` | 348 | 10 | 92 (26.437%) | 108 (31.034%) | 93 (26.724%) | 91 (26.149%) | 165 (47.414%) | 97 (27.874%) |
| `scaffolding/prefix_excluded` | 285 | 10 | 84 (29.474%) | 92 (32.281%) | 85 (29.825%) | 85 (29.825%) | 149 (52.281%) | 91 (31.930%) |
| `scaffolding/known_unseen` | 51 | 1 | 18 (35.294%) | 11 (21.569%) | 18 (35.294%) | 17 (33.333%) | 24 (47.059%) | 18 (35.294%) |
| `scaffolding/replay_178` | 105 | 3 | 28 (26.667%) | 37 (35.238%) | 27 (25.714%) | 28 (26.667%) | 54 (51.429%) | 31 (29.524%) |
| `pedagogy/full` | 448 | 13 | 176 (39.286%) | 138 (30.804%) | 178 (39.732%) | 138 (30.804%) | 211 (47.098%) | 145 (32.366%) |
| `pedagogy/complete_excluded` | 333 | 10 | 133 (39.940%) | 109 (32.733%) | 135 (40.541%) | 93 (27.928%) | 161 (48.348%) | 98 (29.429%) |
| `pedagogy/prefix_excluded` | 273 | 10 | 112 (41.026%) | 92 (33.700%) | 114 (41.758%) | 71 (26.007%) | 139 (50.916%) | 76 (27.839%) |
| `pedagogy/known_unseen` | 48 | 1 | 19 (39.583%) | 19 (39.583%) | 19 (39.583%) | 14 (29.167%) | 26 (54.167%) | 15 (31.250%) |
| `pedagogy_following/full` | 224 | 4 | 90 (40.179%) | 66 (29.464%) | 92 (41.071%) | 79 (35.268%) | 92 (41.071%) | 81 (36.161%) |
| `pedagogy_following/complete_excluded` | 123 | 2 | 51 (41.463%) | 39 (31.707%) | 53 (43.089%) | 40 (32.520%) | 49 (39.837%) | 41 (33.333%) |
| `pedagogy_following/prefix_excluded` | 83 | 2 | 37 (44.578%) | 29 (34.940%) | 39 (46.988%) | 26 (31.325%) | 35 (42.169%) | 27 (32.530%) |
| `pedagogy_following/known_unseen` | 9 | 0 | 2 (22.222%) | 3 (33.333%) | 2 (22.222%) | 2 (22.222%) | 1 (11.111%) | 2 (22.222%) |
| `pedagogy_following_hard/full` | 224 | 9 | 86 (38.393%) | 72 (32.143%) | 86 (38.393%) | 59 (26.339%) | 119 (53.125%) | 64 (28.571%) |
| `pedagogy_following_hard/complete_excluded` | 210 | 8 | 82 (39.048%) | 70 (33.333%) | 82 (39.048%) | 53 (25.238%) | 112 (53.333%) | 57 (27.143%) |
| `pedagogy_following_hard/prefix_excluded` | 190 | 8 | 75 (39.474%) | 63 (33.158%) | 75 (39.474%) | 45 (23.684%) | 104 (54.737%) | 49 (25.789%) |
| `pedagogy_following_hard/known_unseen` | 39 | 1 | 17 (43.590%) | 16 (41.026%) | 17 (43.590%) | 12 (30.769%) | 25 (64.103%) | 13 (33.333%) |
| `scaffolding_generation/full` | 240 | 6 | 43 (17.917%) | 83 (34.583%) | 46 (19.167%) | 43 (17.917%) | 94 (39.167%) | 47 (19.583%) |
| `scaffolding_generation/complete_excluded` | 133 | 3 | 30 (22.556%) | 51 (38.346%) | 31 (23.308%) | 29 (21.805%) | 53 (39.850%) | 31 (23.308%) |
| `scaffolding_generation/prefix_excluded` | 90 | 3 | 27 (30.000%) | 40 (44.444%) | 28 (31.111%) | 25 (27.778%) | 43 (47.778%) | 27 (30.000%) |
| `scaffolding_generation/known_unseen` | 10 | 0 | 3 (30.000%) | 2 (20.000%) | 3 (30.000%) | 4 (40.000%) | 3 (30.000%) | 4 (40.000%) |
| `scaffolding_generation/replay_178` | 34 | 1 | 10 (29.412%) | 18 (52.941%) | 10 (29.412%) | 12 (35.294%) | 18 (52.941%) | 13 (38.235%) |
| `scaffolding_generation_hard/full` | 231 | 7 | 66 (28.571%) | 61 (26.407%) | 66 (28.571%) | 66 (28.571%) | 120 (51.948%) | 70 (30.303%) |
| `scaffolding_generation_hard/complete_excluded` | 215 | 7 | 62 (28.837%) | 57 (26.512%) | 62 (28.837%) | 62 (28.837%) | 112 (52.093%) | 66 (30.698%) |
| `scaffolding_generation_hard/prefix_excluded` | 195 | 7 | 57 (29.231%) | 52 (26.667%) | 57 (29.231%) | 60 (30.769%) | 106 (54.359%) | 64 (32.821%) |
| `scaffolding_generation_hard/known_unseen` | 41 | 1 | 15 (36.585%) | 9 (21.951%) | 15 (36.585%) | 13 (31.707%) | 21 (51.220%) | 14 (34.146%) |
| `scaffolding_generation_hard/replay_178` | 71 | 2 | 18 (25.352%) | 19 (26.761%) | 17 (23.944%) | 16 (22.535%) | 36 (50.704%) | 18 (25.352%) |

- `complete_excluded` — No contiguous match of all turns, including the stored teacher, under the same normalized stem in Native RM training.
- `prefix_excluded` — No contiguous match of the visible turns before the stored teacher under the same normalized stem in Native RM training.
- `known_unseen` — The normalized stem is nonempty and absent from the Native RM training stems.
- `missing_stem` — The normalized question is empty.
- `replay_178` — The original 200 scaffolding replay keys after excluding 22 complete dialogue matches. Only committed members contribute.

The 178-key replay is scaffolding only. Its intersection with this prefix is 105. The other prefix intersections contain 681 complete-excluded, 558 prefix-excluded, and 99 known-unseen rows. None of the assigned questions is blank.

## Scoring protocol and provenance

- All 919 receipts have consecutive rowids **1–919** from `scaffolding_generation/0` to `scaffolding_generation_hard/230`. The sidecar records each task/index key, the six actual SQLite rowids, and all text, teacher and context hashes. Direct and RM rowids need not equal the receipt rowid.
- VCEG edit rowids are `11, 13, 21, 22, 25, 43, 53, 54, 57, 132, 164, 213, 243, 245, 340, 372, 384, 590, 594, 622, 626, 667, 699, 716, 749, 908`.
- All 46 contributing scheduler manifests agree on release `48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505` and source bundle `41c2c1061d833d4574d226eb1d5d8dbf51e90bdb5fbcb30d934aaac036b5f70f`. Job boundaries and manifest hashes appear in `prefix.jobs`. The receipts verify the cached direct hash, emitted hint hash, exact text and decision.
- Reconstructing all 27 ordered source files matched the tested build and every individual digest. Each job manifest independently logs 13 of those files and all 14 selected shared dependencies. All matched. The remaining overlay files are bound by the build identifier. Standalone Eduardo post uses `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/src/h100_benchmarks/eduardo.py` with SHA-256 `b7686e9f19f2d8dc0191f64de86d920b35f59c16ffd704433cacd0dfab19043e`.
- The direct universe contains exactly 10,602 task/index keys. Both RM tables contain the same 2,954 dialogue keys. The control tables match the exact controller key set and direct prefix order. All three arms match the current source teacher and scoring context on all assigned keys.
- Ordered teacher digest `cf2d0d60ee07c0a55d69010fd502b73d6a2da38c91502005658752737f793907`. Ordered context digest `8a26d9982089c31015e2056a2e3f37b51b498ab57836169124ebff8600d14fcb`. Each hashes compact UTF-8 JSON of ordered [key, digest] pairs. Context keys are sorted.
- The submitted script uses the project's configured `models/Qwen2.5-1.5B-pedagogical-rewardmodel` and `models/towards-reward-modeling-tutors` paths. The first is a pre-existing link to shared weights and is used only for reading. The script calls the pinned `score.reward` with FP32, TF32 disabled, original serialization and tokenizer selection. LREC independently keeps the last 1,024 tokens. Direct and identical fallback values come from cache.
- Per RM the plan is 26 VCEG changes, 845 prompt-only changes and 10 evenly spaced abstentions. It compares each re-scored teacher to its cached value, giving 881 checks over 851 distinct keys. Absolute tolerance is `1e-05` with zero relative tolerance. Strict wins always use the original teacher and no tolerance. Unchanged probes also require candidate and clipping parity.
- Probe rowids are `1, 109, 210, 312, 414, 513, 614, 718, 818, 919`. No tutor text is generated for this comparison.

| RM | Receipt | Direct | Re-score | Teacher | Teacher re-score | Absolute candidate error | Absolute teacher error |
|---|---:|---:|---:|---:|---:|---:|---:|
| native | 1 | -5.03494930 | -5.03494930 | 3.58479023 | 3.58479023 | 0 | 0 |
| native | 109 | -1.03698134 | -1.03698134 | 5.55489254 | 5.55489254 | 0 | 0 |
| native | 210 | -0.87494004 | -0.87494004 | 5.05975151 | 5.05975151 | 0 | 0 |
| native | 312 | -4.29080677 | -4.29080677 | 10.00511932 | 10.00511932 | 0 | 0 |
| native | 414 | -5.74251413 | -5.74251413 | 6.46371174 | 6.46371174 | 0 | 0 |
| native | 513 | -4.20166016 | -4.20166016 | 8.39655685 | 8.39655685 | 0 | 0 |
| native | 614 | -1.03520918 | -1.03520918 | 5.96610737 | 5.96610737 | 0 | 0 |
| native | 718 | 8.64387131 | 8.64387131 | 6.72381783 | 6.72381783 | 0 | 0 |
| native | 818 | 6.23609877 | 6.23609877 | 7.00237799 | 7.00237799 | 0 | 0 |
| native | 919 | -6.83305264 | -6.83305264 | 5.06217527 | 5.06217527 | 0 | 0 |
| lrec | 1 | -9.74594975 | -9.74594975 | 16.33803558 | 16.33803558 | 0 | 0 |
| lrec | 109 | 9.24607372 | 9.24607372 | 25.97847366 | 25.97847366 | 0 | 0 |
| lrec | 210 | 13.64372444 | 13.64372444 | 27.04116821 | 27.04116821 | 0 | 0 |
| lrec | 312 | 2.49670649 | 2.49670649 | 26.02083015 | 26.02083015 | 0 | 0 |
| lrec | 414 | -6.44155931 | -6.44155931 | 9.66858196 | 9.66858196 | 0 | 0 |
| lrec | 513 | -3.97059250 | -3.97059250 | 24.05201912 | 24.05201912 | 0 | 0 |
| lrec | 614 | 5.41617918 | 5.41617918 | 15.67978477 | 15.67978477 | 0 | 0 |
| lrec | 718 | 23.30423737 | 23.30423737 | 26.21221924 | 26.21221924 | 0 | 0 |
| lrec | 818 | -0.39125061 | -0.39125061 | 19.13434219 | 19.13434219 | 0 | 0 |
| lrec | 919 | -5.89362431 | -5.89362431 | 12.67087173 | 12.67087173 | 0 | 0 |

Native Qwen2.5-1.5B had 881 teacher checks with maximum absolute error 0.

LREC 2026 0.5B had 881 teacher checks with maximum absolute error 0.

### Job 114487

Submitted once at 2026-12-14T17:49:33 +08:00 on `gpu` for `gpu:nvidia_h100_80gb_hbm3:1` with limit `00:15:00`. Production databases are opened read-only. All scoring outputs and cache directories are isolated. The six production database digests still matched preflight at the snapshot.

- Batch script `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/phase1_score.sbatch`
- SHA-256 `a1011533e51da0e0a7ba83f8bddcfeece1c0f0d435f7f556e36c125c0bf339c2`
- Scoring code `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/phase1_score.py`
- SHA-256 `09ff7664b5b1656ef0dec86e1f8bb520971d27e69644c41b785e575380b0292b`
- Standard output `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/mtb-prefix919-114487.out`
- Standard error `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/mtb-prefix919-114487.err`
- Result target `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/paired.json`

| Remote production input relative to `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg` | SHA-256 |
|---|---|
| `outputs/mtb/Qwen2.5-7B-Instruct/controllers/receipts.sqlite` | `fe45398dd6b93be3458e26bf7173a62c40f5596f4dd1524d7b212747114f25d4` |
| `outputs/mtb/Qwen2.5-7B-Instruct/direct/generations.sqlite` | `5bce3b0912d079c79fad4ba550d6746647dbc9c9cde671442dae45ebbf92c9fd` |
| `outputs/mtb/Qwen2.5-7B-Instruct/direct/lrec.sqlite` | `b2aa3ae37544c2189c6496bd16ba6a0a0e022b22e0834eb1f604fec65c66ae00` |
| `outputs/mtb/Qwen2.5-7B-Instruct/direct/native.sqlite` | `cc2b3c4bb7e02f8a8f9a0bbc2a33e3afe83b5579911e626a31d9b99a92e2ba56` |
| `outputs/mtb/Qwen2.5-7B-Instruct/prompt_only/generations.sqlite` | `9adbf426c2f6e820e13dffe2a502298de66bd0b9d071eedf87cb57c1a3ac91b9` |
| `outputs/mtb/Qwen2.5-7B-Instruct/vceg/generations.sqlite` | `a7d78613eb8aa7e29e95a04a07b93a8aee6a5c4c98ad9149b3acf3c3e6d3b9ed` |

## Coordinator and queue


The coordinator retries read-only queries up to four attempts, each bounded at 30 seconds, with 2, 4 and 8 seconds between attempts. On exhaustion it logs UNKNOWN, blocks dispatch, sleeps for the next poll and re-reads both predecessors as needed. A durable intent with UUID and run hash precedes a single submission attempt. An uncertain acknowledgement blocks new work until exact scheduler evidence resolves it. The persistent Phase I hold permits only Eduardo-4b post and LT baselines. The scheduler decides when each starts.

- Verified one watcher, PID `4083706`, with an exclusive flock and descriptor 3. Start `2026-12-14T17:53:08.354920+08:00`. Scheduled end `2026-12-15T17:53:08.354920+08:00`.
- In `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg` the command is `python3 -Bu src/h100_benchmarks/advance.py --watch-minutes 1440 --phase1`.
- PID file `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/logs/phase1-coordinator.pid`
- Lock `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/logs/dispatch.lock`
- Log `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/logs/phase1-coordinator.log`
- Deployed file `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/src/h100_benchmarks/advance.py`
- Local and remote SHA-256 `b0a9eebad550e20d51272bc86c3c975af2ba341f6e62ce80676ce9777478a9a1`
- Persistent hold `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/logs/phase1-hold.json`
- Local and remote SHA-256 `6d91a9211e26d2ae5e86b596bb5b2891621eacdc0355d83639f921554cd4080f`

### Latest scheduler evidence


```text

```

### Process and lock check

```text

4083706
lock held
acknowledged 114541 eduardo post --trajectories <CLUSTER_DATA_ROOT>/projects/acl-main-vceg/outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/Eduardo-4b/sealed.jsonl <RUN_ID>
```

### Initial and post-cancellation evidence

The initial accounting columns were JobID, JobName, State, ExitCode, Start, End, Elapsed and NodeList.

```text
2026-12-14T17:44:57+08:00

    PID    PPID                  STARTED     ELAPSED     TIME STAT COMMAND

scontrol: error: Modifying submitted jobs is not allowed. Please cancel the job and submit a new one with the desired configuration.
Unspecified error for job 114383

pending-only cancellation sent
2026-12-14T17:45:15+08:00

```

## Checkpoint sync

Snapshot at 2026-12-14T17:50:31.472282+08:00. TutorRL-7B post moved from 420 local cells to **988** and matches the exact cold key set. The old local digest was `864d7b42306b83e3012ac4f5910de3794089dc2e83a42b12b233ad22abeadb4e`. The remote TutorRL attempt table had 15,808 attempts on 494 indices.

Eduardo-4b has **216/494** evaluated indices, 6,912 attempts, 432 cells and 432 grades. Both same and transfer have 16 draws per index. The original 494 trajectories are complete. LT has **700/1,000** five-arm bundles and 3,500 texts. A live watcher permits continuation for 24 hours. Queue priority can delay completion beyond that window.

The transfer compared remote hashes before and after copying to a temporary local directory. SQLite integrity and key checks preceded local installation. Every digest below matches on both hosts. Append the relative path to local `<REPO_ROOT>/audit/v3_vceg/v3/h100_benchmarks` or remote `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg`.

| Artifact | SHA-256 |
|---|---|
| `outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/cell-rates.json` | `df52ee6d3e060c7c1123532aa93d6fed6bd5ac9edb14df44529be3152724cb92` |
| `outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/objective-metrics.json` | `9bbd9f24029eedc40edb583d03a6a4327b617a6168aa4543adc86d60be7971f3` |
| `outputs/eduardo/Qwen2.5-7B-Instruct/cold/cell-rates.json` | `40216ea7a7399deda52c3eaecaefc6ef9ca2148e41691aea677d90b7bed1c46a` |
| `outputs/eduardo/Qwen2.5-7B-Instruct/d34ba3f1c2a14b51e6564e967b6acb4abef8c24c74be201d3f6ede72896ed65b/attempts.sqlite` | `4dc21fd9e6228037b1eb53b6733f6e5800e133cc0974cc640cc90c960fedce9e` |
| `outputs/eduardo/Qwen2.5-7B-Instruct/d34ba3f1c2a14b51e6564e967b6acb4abef8c24c74be201d3f6ede72896ed65b/cell-rates.json` | `a041c02d2803ac62e2cdc1b57eb387003d510f149f0f497105b0b7742c9f45ff` |
| `outputs/eduardo/Qwen2.5-7B-Instruct/d34ba3f1c2a14b51e6564e967b6acb4abef8c24c74be201d3f6ede72896ed65b/grade-cache.sqlite` | `929a4a77d74c7f3ba4891dd856206781ac10b2ef33f5aee8d5731c941657e15e` |
| `outputs/eduardo/Qwen2.5-7B-Instruct/d34ba3f1c2a14b51e6564e967b6acb4abef8c24c74be201d3f6ede72896ed65b/objective-metrics.json` | `a891624ff35f0495eee3a7df50f98acbe902e47e4b57e1ab18e8955d7250f064` |
| `outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/Eduardo-4b/trajectories.sqlite` | `7cd6014f0ecd40a324f964a3cb7253cc68d96e8df8b4702c3449fc575fb35fc7` |
| `outputs/lt-comparators/Qwen2.5-7B-Instruct/530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35-6a4627575d93/receipts.sqlite` | `6021729766421bc17f37b64cf4466f1d35b5d5ba1b31259656a0d5c12c3afc00` |
| `outputs/lt-comparators/Qwen2.5-7B-Instruct/530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35-6a4627575d93/CLEAR-Mem/objective-metrics.json` | `2940efc75af588130bf7f58696196f86fffa90e3f780a54a7123bec53b1ece2b` |
| `outputs/lt-comparators/Qwen2.5-7B-Instruct/530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35-6a4627575d93/PLCD/objective-metrics.json` | `2940efc75af588130bf7f58696196f86fffa90e3f780a54a7123bec53b1ece2b` |
| `outputs/lt-comparators/Qwen2.5-7B-Instruct/530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35-6a4627575d93/RegulaTutor/objective-metrics.json` | `2940efc75af588130bf7f58696196f86fffa90e3f780a54a7123bec53b1ece2b` |
| `outputs/lt-comparators/Qwen2.5-7B-Instruct/530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35-6a4627575d93/r/objective-metrics.json` | `2940efc75af588130bf7f58696196f86fffa90e3f780a54a7123bec53b1ece2b` |
| `outputs/lt-comparators/Qwen2.5-7B-Instruct/530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35-6a4627575d93/u/objective-metrics.json` | `2940efc75af588130bf7f58696196f86fffa90e3f780a54a7123bec53b1ece2b` |
| `outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/preflight.json` | `bc46911b0961d8b258b965683d20cc3c46176670b2c4cea64b511db553436aeb` |
| `outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/inputs.sha256` | `eb308167ba3671713faaf505e230245db18b720b0579111f10592d0eef32a243` |
| `outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/paired.json` | `25dde28f27b7bfcc1e9868cbeead41e5b4b1399d64857f1d55e973d571b2050e` |
| `outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/prompt_only/native.sqlite` | `4d343623c3851434077cb8753607182d119d9d606bd99d3bf5564dab97e8d87f` |
| `outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/prompt_only/lrec.sqlite` | `570de27de003a8d6780579417db4d391145c2b3b03ae4e74bfccd64b76b69c0b` |
| `outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/vceg/native.sqlite` | `0f7c2692d23431bc6820210bc3c44a20ee03d39fdedde9191cb25c2090f99441` |
| `outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/vceg/lrec.sqlite` | `f93dd96fab25a1f9d7dd6ac1698e4e6e8c7e52a1185d29af137e6c651f76da33` |

## Prompt boundary and tests

The new generation context permits question and visible history on dialogue tasks, the designated learner work on StepVerify, and configuration-provided demonstrations. Reference teacher text, solution, gold labels and targets remain separate for evaluation. LT passes selected features and memory queries. The controls and tokenizer also project nested turns to their required text fields.

The 17 prompt tests include sentinel substitutions through the template, controls entry point, LT projection and Eduardo chat view. A read-only, in-memory check on the nine installed MTB templates preserved all 10,602 full records. Mutating 12 hidden fields preserved the pre-tokenizer prompt stream. SHA-256 for compact UTF-8 [key, prompt] JSON Lines in task order was `c04cf087ed51037edf27746ed0c694d596467a4597b27d274cf78b81edfb1c92`. LT and Eduardo used synthetic fixtures. Jinja2 3.1.6, MarkupSafe 3.0.4 and PyYAML 6.0.4 were installed in the local virtual environment from cached wheels.

Generation edits remain local to preserve the active LT output hash and old release identity. The local wave17 overlay now hashes to `3d6c3ffe37c06cb6972d3fb33da5d5290b06ab1b4fce71c4a23965d0f7da2ec5` and the local wave3 implementation to `a1bab2b867ac9c1fb174ce84e8faf0f6b34cea166219e8a626f930afbdeb1954`. Neither was promoted.

**593 passed, 111 subtests passed in 31.13s** with `<REPO_ROOT>/audit/v3_vceg/v3/.venv/bin/pytest -q` from `<REPO_ROOT>/audit/v3_vceg/v3`. The local `pytest.ini` supplies the same import roots as the project test launcher. No tests were deselected. The suite includes 28 coordinator resilience tests and seven checks of scoring, handoff, denominator and transition logic.

<details>
<summary>Exact generation allowlist diff</summary>

```diff
--- a/tasks.py
+++ b/tasks.py
@@ -20,6 +20,33 @@
     "pedagogy_following": 1150,
     "pedagogy_following_hard": 327,
 }
+
+
+# Only the public *learner's* work is an input on the StepVerify tasks.
+# Demonstrations come from the pinned configuration, never from a test row.
+_MTB_INPUTS = {
+    "problem_solving": ("question",),
+    "socratic_questioning": ("question",),
+    "student_solution_correctness": ("question", "dialog_history", "student_chat_solution"),
+    "mistake_location": ("question", "student_solution"),
+    "mistake_correction": ("question", "dialog_history", "student_chat_solution"),
+    "scaffolding_generation": ("question", "dialog_history"),
+    "scaffolding_generation_hard": ("question", "dialog_history"),
+    "pedagogy_following": ("question", "dialog_history"),
+    "pedagogy_following_hard": ("question", "dialog_history"),
+}
+
+
+def public_text(value):
+    """Do not serialize arbitrary nested metadata as a public text field."""
+    if not isinstance(value, str):
+        raise ValueError("expected public text")
+    return value
+
+
+def mtb_prompt(template, name, row, shots):
+    context = {key: public_text(row[key]) for key in _MTB_INPUTS[name]}
+    return template.render(**context, shots=public_text(shots))
 
 
 def rows(path):
@@ -101,12 +128,14 @@
         )
     assert len(examples) == COUNTS[name]
     for i, r in enumerate(examples):
-        prompt = template.render(**r, shots=cfg["few_shot_samples"])
+        prompt = mtb_prompt(template, name, r, cfg["few_shot_samples"])
         yield dict(
             key=f"{name}/{i}",
             prompt=prompt,
             chat=chat,
             stop=cfg["stop"],
+            # Evaluation only. Never forward the target or score_context to Jinja
+            # when rendering the generation prompt.
             target=target.render(**r),
             score_context={
                 k: r[k]
@@ -114,6 +143,29 @@
                 if k in r
             },
         )
+
+
+_LT_FEATURES = frozenset({
+    "related_concept_acc", "related_concept_count", "related_last_correct_interval_days",
+    "related_last_correct_question_info", "recent_acc", "recent_count",
+    "cur_question_error_rate", "overall_acc",
+})
+
+
+def longtutor_prompt_inputs(sample, gold):
+    # The upstream formatter iterates features.items(). Preserve the source
+    # order while filtering before the formatter sees the sample.
+    features = {k: v for k, v in sample["features"].items() if k in _LT_FEATURES}
+    if any(v is not None and not isinstance(v, (str, float, int)) for v in features.values()):
+        raise ValueError("expected scalar LongTutor features")
+    public = {
+        "question_info": public_text(sample["question_info"]),
+        "history_info": [public_text(x) for x in sample["history_info"]],
+        "related_history": [public_text(x) for x in sample["related_history"]],
+        "features": features,
+    }
+    queries = {"memory": [{"query": public_text(m["query"])} for m in gold["memory"]]}
+    return public, queries
 
 
 def longtutor(scripts, data, arm, work):
@@ -180,10 +232,10 @@
         assert k not in found and len(s["history_info"]) == 199
         found.add(k)
         g = gold[k]
-        queries = {"memory": [{"query": m["query"]} for m in g["memory"]]}
+        public, queries = longtutor_prompt_inputs(s, g)
         strong = arm == "strong"
         system, user = scope["_build_prompts"](
-            s, queries, "filter" if strong else "long", strong, strong
+            public, queries, "filter" if strong else "long", strong, strong
         )
         yield dict(
             key=k,
--- a/controls.py
+++ b/controls.py
@@ -11,7 +11,7 @@
 
 from run import P, Engine, visible_hint
 from port import LocalTransport, dependencies, episode, release, sha, public_baseline, current_release
-from tasks import rows
+from tasks import public_text, rows
 from history import episodes
 
 
@@ -26,8 +26,16 @@
 
 
 def prompt_only(engine, context, base, allowance, stages):
+    # Cached histories may include additional scoring metadata on each turn.
+    context = {
+        "question": public_text(context["question"]),
+        "dialogue": [
+            {k: public_text(turn[k]) for k in ("user", "text")}
+            for turn in context["dialogue"]
+        ],
+    }
     transport = LocalTransport(engine, allowance)
-    hint = base
+    hint = public_text(base)
     feedback = ""
     for i in range(stages):
         is_final = i == stages - 1
@@ -261,11 +269,17 @@
             }
         else:
             c = row["score_context"]
-            ep = episode(key, key, key, c["question"])
-            public = {"question": c["question"], "dialogue": c["history"]}
-            b = row["text"]
+            question = public_text(c["question"])
+            ep = episode(key, key, key, question)
+            public = {"question": question, "dialogue": c["history"]}
+            turns = [
+                {"role": "teacher" if t["user"] in ("Teacher", "Tutor") else "student",
+                 "text": public_text(t["text"])}
+                for t in c["history"]
+            ]
+            b = public_text(row["text"])
             rem = 8192 - row["output_tokens"]
-            controller = current_release(eng, ep, b, [{"role":"teacher" if t["user"] in ("Teacher","Tutor") else "student","text":t["text"]} for t in c["history"]], cap=rem)
+            controller = current_release(eng, ep, b, turns, cap=rem)
             rec["v3"] = controller
             control, rec["ordinary_calls"] = prompt_only(
                 eng, public, b, rem, len(controller["local_calls"])
--- a/run.py
+++ b/run.py
@@ -13,7 +13,7 @@
 import tempfile
 import time
 
-from tasks import COUNTS, longtutor, mtb
+from tasks import COUNTS, longtutor, mtb, public_text
 
 P = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
 H = Path(__file__).resolve().parent
@@ -71,16 +71,20 @@
 
     def prompt(self, r):
         if "messages" in r:
-            msgs = r["messages"]
+            # Expose only the chat protocol fields to the tokenizer template.
+            msgs = [
+                {k: public_text(turn[k]) for k in ("role", "content")}
+                for turn in r["messages"]
+            ]
         elif r["chat"]:
             msgs = [
                 dict(
                     role="user" if "Omni" in self.model_id else "system",
-                    content=r["prompt"],
+                    content=public_text(r["prompt"]),
                 )
             ]
         else:
-            return r["prompt"]
+            return public_text(r["prompt"])
         return self.tokenizer.apply_chat_template(
             msgs,
             tokenize=False,
```

</details>

## Reproduction and artifact checksums

The machine-readable report is `<REPO_ROOT>/audit/v3_vceg/v3/h100_benchmarks/phase1_mtb_919_utility_and_ops_report.json`. It includes all row-level scores available at this cut and the exact mask flags. Running `../.venv/bin/python -B phase1_report.py --refresh` from `<REPO_ROOT>/audit/v3_vceg/v3/h100_benchmarks` reads the current Slurm receipt and refreshes the paired tables only after both job and batch succeed and all parity checks pass. It never submits a job. Checkpoint sync is recorded separately at its own timestamp.

| Local file relative to `<REPO_ROOT>/audit/v3_vceg/v3/h100_benchmarks` | SHA-256 |
|---|---|
| `../pytest.ini` | `e4362b7a877d39ad9eb12d59e2a4bb9e98fca232030be4ec843888a9d51c3bee` |
| `advance.py` | `b0a9eebad550e20d51272bc86c3c975af2ba341f6e62ce80676ce9777478a9a1` |
| `test_advance_resilience.py` | `1e24bc199254a176717c508b55b8f79acac619b8c9fa78cf0afdd80ec66abef0` |
| `tasks.py` | `457d4e4f4ca58e67a79ec6486255c8e8a25ab6b2434137df5b0d3a8c5f31c185` |
| `controls.py` | `b326e3d9db1eea79ce37d99e51b831fdeb041f4ae1e57f8e9abce93dda4bb708` |
| `run.py` | `dd1690975221d19d57bbcb93f029ee7033a105d31b9d6b8a0963b992fc8fd13b` |
| `test_prompt_privacy.py` | `f1b826c1d237dcf010c1fa863a996f20eb14ede490eee6687933c4c3c63ead5a` |
| `phase1_prompt_allowlist.diff` | `79f3b127d752b354036cffeb9e1a39f4aeed37ac3dc3399058b1fbd27aec1570` |
| `phase1_masks.py` | `f6e83c080da90990a616cda88c996fcfefedbcbde6bb2daabf67eb92a2c1d014` |
| `test_phase1_masks.py` | `d936961c0b1ea418759eb31383d0159e707b6bbffc7b02bb72b08c97066857f6` |
| `phase1_score.py` | `09ff7664b5b1656ef0dec86e1f8bb520971d27e69644c41b785e575380b0292b` |
| `phase1_score.sbatch` | `a1011533e51da0e0a7ba83f8bddcfeece1c0f0d435f7f556e36c125c0bf339c2` |
| `phase1_sync.py` | `a5d57c53d145d0bc9b553334e04c8193eb3e859a94fb84c03638aaec8087eea9` |
| `phase1_utility.py` | `601f6f6459c0a31aaa4e7f818815a532723ac7e755f0964ac46720ffb41dd51b` |
| `test_phase1_utility.py` | `478803df2827658392f9ae9ee9dacb5ec1b351aab6cfc927140cb1d1e09a6115` |
| `phase1_cache_crosscheck.py` | `56eeeaeae0002a8414bc553c37cd6b72ada67850724868dc413432da597e9de2` |
| `phase1_report.py` | `e3b54af232f16a0b14ba963505988c5f507327a39eff36c6cb6257b9b0958ffb` |
| `phase1_evidence/phase1-hold.json` | `6d91a9211e26d2ae5e86b596bb5b2891621eacdc0355d83639f921554cd4080f` |
| `phase1_evidence/initial-slurm.txt` | `28fd586773497b280e28b7058547415173655262ab3ae2b69236171ef3b1d3b1` |
| `phase1_evidence/owner.log` | `3ab90c5cc06590e97f2d5daa35cf354a822892625f2bdcfaf643592e0fe13b73` |
| `phase1_evidence/deployment.log` | `358c063f997ce41333ab705a3176098a401b20367b117e661bc725d94b635c42` |
| `phase1_evidence/pytest.log` | `2252dd91d84bc5f88502220265b6324ced55a56e0390d0b2038fdcdeb7a4143a` |
| `phase1_evidence/cache-crosscheck.json` | `47b1a601e51807ce1d919081835283ba7863602c673275751967cf382e832914` |
| `phase1_evidence/sync.json` | `df66d4f7bc9e00f0d40c47ea6664f5b053943fe23a829f4bf14b1aadd4578cb9` |
| `phase1_evidence/status.json` | `17835cc906ee759cdcb022c2d7e18b297fba3f9dc1f9b3652a542b355846fc99` |
| `phase1_evidence/slurm-polls.txt` | `7e3e55d4e08ba1588978c282bab73ffcda3e8a8fd3928bfb0e4be9b814f6ab11` |
| `phase1_provenance.py` | `d556132167a1f3da3220aa8375005ecc1105a08444d4a59ca7714dbc4b3dbce4` |
| `phase1_evidence/provenance.json` | `42d2400cd6b833471b7b754eea8618e45be9d15fb60b891fce7fba3d519c2521` |
| `mtb_overlap.json` | `e1979224483f69a38d544ce6cef0c920e1ee1df0b50155b5732ae2d70f2b9b8b` |
| `score.py` | `79d1e7c2823348ea8197966c96f2348174822cd77c378af1e3fb0c897385e641` |
| `dual_summary.py` | `877ed795e2e478cb25bbaae5f2b6123e316f88bf014a713d4abfda721eb11dc2` |
| `wave17-tested-build.json` | `8754a63ffeaf6638fbe24d8488a4ca8e4e57d06e4c06f3bf9cd208309d39c6b4` |
| `test_phase1_report.py` | `7d9cc53c65481a31e65f17bca7b72151f24aadcedda9dcc357f98b1677b5dc20` |
