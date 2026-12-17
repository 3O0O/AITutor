# CLUSTER H100 Wave 1 status and handoff

Verified on `<CLUSTER_HOST>` at **2026-12-12T01:48:43.498471+08:00**. Cost was **0 ChatAnywhere calls and 0 paid API spend**. The Qwen MathTutorBench direct and LongTutor B0 allocations were generating on H100s. A 32-attempt EduardoRL cold slice finished. Slurm had accepted the debug canary and was waiting for a MIG allocation. The remaining arms, dual-RM grid and masked transfer outcomes are outstanding.

## Deployment and storage

Project root: `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg`. Immediate directories: `data/`, `logs/`, `models/`, `outputs/`, `scripts/`, `src/`. Runners and sbatch files are under `src/h100_benchmarks/`. The deployed modules are `src/{formal_v3,epistemic_v3,gate1_v3}/`, `src/audit/{v2_certify,v3_vceg}/`, `src/p1_public_adapter/` and `src/longtutor_scripts/`. Aggregate files were copied back under the local `outputs/` subtree. Raw model responses, SQLite databases, datasets and model weights remain on CLUSTER.

Directories under `data/` are `CLEAR-Mem-f59369fa02bf9e3027d9d57daa72e10c49328367/`, `EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc/`, `LongTutor/`, `MathTutorBench/`, `Omni-Edu/`, `Towards_Reward_Modeling_for_Tutors-49790a1af59885056d24e9a0bb7eab5c1b7886c7/`, `eduardoRL-transfer-dataset/`, `masks/`, `math-wheels/`, `mathtutorbench/`, `omni-wheels/`, `vllm-wheels/`, `wheels/`.

```text
Filesystem      Size  Used Avail Use% Mounted on
nexdata_p300s   500G  184G  317G  37% /data
4.6G	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/data
253K	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/logs
66G	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/models
243M	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/outputs
55M	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/scripts
2.0M	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/src
70G	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg
Disk quotas for user <CLUSTER_USER> (learner [redacted]): 
     Filesystem   space   quota   limit   grace   files   quota   limit   grace
/dev/mapper/vg_data-lv_data
                     0K   3072G   5120G               1       0       0
```

Preflight reported `500G 115G 386G 23% /data` and an empty account queue. The final snapshot has 317G available against a 100 GiB reserve. The three cache links do not duplicate their targets in project disk usage.

## Verified Hugging Face models

Each directory contains a readable configuration, tokenizer and all indexed safetensors shards. Validation matched the last tensor offset to each shard's file size and checked the download revision of the required files. Bytes are top-level files excluding HF cache metadata.

| Model directory | Source | Exact revision | Shards | Bytes |
|---|---|---|---:|---:|
| Eduardo-4b | project download | `d5366af839f51c2ebc0de49554b9f362ea0191c4` | 1 | 10,370,023,577 |
| Omni-Edu-4B | project download | `bf842b196ea0f91fe98b5464878b78e0c690fdea` | 1 | 9,098,684,918 |
| Omni-Edu-9B | project download | `7fda599d16f5c7aff770e2869450684c8e4d72f0` | 1 | 18,839,786,829 |
| Qwen2.5-1.5B-pedagogical-rewardmodel | stage3 link | `b1cf3e323398713e10ed88a4dbfa27f4a8f3b8dc` | 2 | 6,190,811,729 |
| Qwen2.5-7B-Instruct | stage3 link | `a09a35458c702b33eeacc393d103063234e8bc28` | 4 | 15,242,807,311 |
| Qwen2.5-Math-7B-Instruct | stage3 link | `ef9926d75ab1d54532f6a30dd5e760355eb9aa4d` | 4 | 15,242,805,910 |
| TutorRL-7B | project download | `db2b934bb6894d801842f24d4dda5ece5a7f1072` | 4 | 15,247,180,691 |
| TutorRL-7B-think | project download | `a53badf2cc2b126ce50bc3e1527366ee44c6f691` | 4 | 15,247,181,861 |
| towards-reward-modeling-tutors | project download | `565fc06c1d04817a845efa8055ef2ec654665bdc` | 1 | 993,164,747 |

Link targets are the same-named directories under `<CLUSTER_DATA_ROOT>/projects/secsa-stage3/models/`, used read-only. The row-level inventory has the resolved paths. The anonymous Llama-3.1-8B-Instruct config request returned HTTP 403. A3 uses Qwen as student.

## Linux environments, wheels and validation

The production slices use `<CLUSTER_DATA_ROOT>/projects/local_project/.venv/bin/python` read-only with bytecode writes disabled. Python 3.10.12, torch 2.6.0+cu124, Transformers 4.51.3 and SymPy 1.13.1 were verified. vLLM, z3-solver and PyArrow are absent from this interpreter. The deployed fallback used DuckDB for the transfer Parquet. The cache project has no `secsa-stage3/.venv`.


| Offline wheel directory | Wheels | Exact bytes |
|---|---:|---:|
| data/math-wheels | 5 | 7,219,030 |
| data/omni-wheels | 35 | 60,413,133 |
| data/vllm-wheels | 157 | 3,918,457,362 |
| data/wheels | 11 | 116,201,686 |

All four wheel sets passed offline pip dependency resolution in a dry run on <CLUSTER_HOST>. The staged artifacts include pip 25.3, PyArrow 25.0.1, z3-solver 5.5.0.0, Transformers 5.20.2 for Qwen3.5, and vLLM 0.8.5.post1. Runtime imports and generation in the project environments require the debug allocation.

The Linux wheel-tag and archive CRC check passed for all 208 wheels. See `outputs/wheel-verification.json`.

The final one-way deployment passed SHA-256 comparison for all harness Python, shell and sbatch files plus the three manifests. Ubuntu Python 3.10.12 compiled all 20 deployed Python files in memory. Local checks included the Python 3.10 grammar, bash syntax for all seven shell/Slurm scripts, round-robin batching, dialogue length extraction and role-wise masking. Earlier formal and epistemic regressions passed 112 tests and 111 subtests. Replay matched all 15 frozen r/u/Full hint hashes over five development fixtures.

The Qwen-Math 7B tokenizer check covered every one of the 10,602 MathTutorBench row-configs. All fit its 4,096-token window with the configured generation allowance. The longest input was 918 tokens. Per-column results are in `outputs/qwen-math-context.json`.

## Scheduler and GPU evidence

> 公开版省略逐项记录。

## Measured benchmark outputs

**A2, MathTutorBench.** Qwen direct scored **642/752 (85.37%)** on its ordered GSM8K prefix (752/1,319 assigned). No complete 10,602-row arm or paired dual-RM table is available. The nine columns enumerate 10,602 row-configs per arm. Full-dialogue, visible-prefix and known-unseen sensitivity masks retain 987, 795 and 139. The frozen 200-dialogue replay retains 178 after 22 full matches. Both instruments request FP32 with TF32 disabled and compare candidate strictly greater than the held-back teacher.

**A1, LongTutor.** Qwen B0 partial objectives, per committed row. IE, MR and HC are the three literal memory matches. T2 is strict diagnosis accuracy. The JSON files contain fixed-label F1 and the confusion tables.

| View | Scored / assigned | IE | MR | HC | T2 correct | Schema passed | T2 macro F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| gold | 108/1000 | 17 | 1 | 0 | 22 | 74 | 0.1339 |
| unmatched | 92/755 | 12 | 1 | 0 | 17 | 64 | 0.1113 |
| exposed | 16/245 | 5 | 0 | 0 | 5 | 10 | 0.2475 |

Matching the 69,999-row pinned Omni-Edu training stream against XES yielded the exact 755-key SHA-256 `2fbb9b16bfbcfe6a5f1c7c393a1edea54bd318a5ffcce7b4cc23374ac9982540`. The strata reuse Gold predictions. All 1,000 B0 and all 1,000 strong prompts fit Qwen's 32,768-token window with 3,000 tokens reserved. Maximum inputs were 28,702 and 15,919 respectively. T3 responses stay on CLUSTER for later grading.


## Interpretation and implementation decisions

Both active generation jobs started before the final deployment. Their in-flight slices retain their original iteration order. Subsequent slices use checksum-verified code, interleave MathTutorBench columns and can process committed direct/B0 rows for controls once their canary passes. Prompt hashes are checked on resume. Outputs from shared question-only branches and the shared LongTutor diagnosis head must be identified as such. Mask correctness, baseline fixture parity, and the submitted schedule do not establish treatment efficacy.

MathTutorBench has no independently identified prior learner problem in this adapter. The historical Full edit path can abstain to the baseline. There is no measured distinct-intervention effect. Live port, dual-RM and Qwen3.5 checks each have a separate receipt. CLEAR-Mem's pinned public admission/use code ran under local Python 3.12 on XES evidence (1,000 packets). RegulaTutor uses a two-pass reconstruction. The A3 student uses temperature 0.6 and top-p 0.95. The public release supplies no seeded opener, so the converter uses the upstream middle-turn opening template. [RegulaTutor, Appendix A](https://arxiv.org/html/2610.13399v1)

## Wave 2 handoff

The <CLUSTER_HOST> dispatcher was reloaded with the verified incremental scheduler at 01:44:01 CST, PID **2371637**. Its 372-minute window ends at approximately **07:56 CST**. Its file lock prevents a second coordinator. It checks the user queue before admission, records accepted submissions in `logs/submissions.jsonl`, and verifies previous job/batch completion and checkpoint progress before resuming a slice. The journal at this snapshot contains 112498, 112499 and 112513. The debug canary was submitted separately.

From the Mac, enter the existing master session:

```sh

```

On <CLUSTER_HOST>, inspect all known jobs, their batch steps, the dispatcher and the runtime receipts. The inventory command includes later submissions from the journal automatically.

```sh
cd <CLUSTER_DATA_ROOT>/projects/acl-main-vceg
ps -p 2371637 -o pid,etime,args
cat logs/submissions.jsonl
tail -20 logs/wave-coordinator.log
jobs=$(python3 -B -c 'import json; print(",".join(dict.fromkeys(["112483","112496","112497","112514","112518"]+[json.loads(l)["id"] for l in open("logs/submissions.jsonl")])))')
find outputs -maxdepth 1 -name '*canary.json' -print
find outputs -name '*-metrics.json' -o -name 'dual-rm-complete.json'
python3 -B src/h100_benchmarks/inventory.py 112483 112496 112497 112514 112518
```


```sh
cd <CLUSTER_DATA_ROOT>/projects/acl-main-vceg
python3 -B src/h100_benchmarks/advance.py
```

## Complete local file manifest

All paths below are relative to `audit/v3_vceg/v3/h100_benchmarks/`. Small copied outputs reproduce the aggregate metrics embedded in `wave1_inventory.json`.

```text
H100_WAVE1_STATUS.md
advance.py
bootstrap.sh
canary.py
canary.sbatch
check_omni.py
check_port.py
clear-source.zip
context.py
controls.py
deploy.log
deploy.sh
dialogue_canary.py
dual_summary.py
eduardo.py
eduardo_score.py
extra_env.sh
fetch.py
gold755.py
history.py
inventory.py
mtb_overlap.json
outputs/context.json
outputs/eduardo/Qwen2.5-7B-Instruct/cold/cell-rates.json
outputs/eduardo/Qwen2.5-7B-Instruct/cold/objective-metrics.json
outputs/lt/Qwen2.5-7B-Instruct/B0/objective-metrics.json
outputs/mtb/Qwen2.5-7B-Instruct/direct/objective-metrics.json
outputs/qwen-math-context.json
outputs/wheel-verification.json
overlap.py
port.py
port_replay.json
rm.sbatch
rollout.py
run.py
score.py
setup_env.sh
source_sha256.json
tasks.py
verification.log
wave.sbatch
wave1_inventory.json
```
