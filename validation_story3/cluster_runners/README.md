# Story 3 H100-cluster runners

These entry points implement CUDA validation and fixed-point probes for contract v1.1 and staged protocol v1.2. Keep hardware, model, split and prompt versions separate in comparisons. The offline Mac stage owns dataset construction, answer verification, family assignment, editing, human adjudication and final statistical analysis.

## Layout and launch arguments

The templates assume a deployment at `/path/to/story3-val` with `cluster_runners/`, `contract_v1/online_inputs/`, `offline/`, `outputs/` and `ready/` directly below it. They use `python3`. Login-shell variables are unavailable under `--export=NONE`. Template options are positional. Keep the manifest pattern quoted. Nothing here submits a job or connects to the cluster.

| Script | Positional arguments | Behavior |
|---|---|---|
| `sbatch_d1_stage1.sh` | optional gate/combined scoring file, mini file, separate development scoring file, evaluation split | Scores and freezes students, then runs mini E1. Defaults to `offline/faithfulness_answers.jsonl` and `online_inputs/development.jsonl`. |
| `sbatch_d2_probe_and_shard.sh` | `probe [file]` or `e1p FILE NAME [flags]` or `e3a_bridge FILE NAME [flags]` | Defaults to the first two development families from `development_e3b_6.jsonl`. Each production shard has its own NAME. |
| `sbatch_d3_cost_parity.sh` | optional split, input file, evaluation student, additional flags | Defaults to `development_e3b_6`, `online_inputs/<split>.jsonl`, Qwen2.5-7B-Instruct. Alternative split is `E3_holdout`. |
| `sbatch_g1_qwen32b.sh`, `sbatch_g2_mistral24b.sh` | optional development file and ready manifest glob | Fresh gate, then drain `ready/*.json` into separate judge directories. |

Debug templates use four hours. H100 templates use **59 minutes** with checkpointed restarts to stay below the site's long-job window. The worker leaves as soon as it drains the ready set. The monitor logs a 20-second sample series by logical device-0 UUID and a rolling mean over available samples. A MIG utilization field can be unavailable. No template extends the job to maintain occupancy. Before increasing wall time, demonstrate sustained memory of at least 24,576 MiB and a 30-minute mean above 50% on representative shards. A monitoring sample alone cannot guarantee this.

See [JUDGES.md](JUDGES.md) for ready manifests, the 16-case development gate, Gate 4, E2 projections, pre-edited panels and blind bridge judgment.

**Deploy this revision in a separate runner directory while older jobs are live.** Each worker starts from its on-disk Python file. The resume signature also binds every top-level Python source. Point the new template's `BIN` at the revision you intend to run. Preserve the old tree for active D2 workers and any replay of earlier runs.

## Inference and physical separation

* Controllers never construct a model. Each wave uses an exec'd child and sends projected text, decoding budget and seed over pipes. The mock fixture is sent only in CPU mode. A same-model session can serve several dependent batches. Switching weights requires the child to exit. A process lock prevents overlapping workers in one controller. Allocate exactly one controller per assigned GPU.
* Linux x86-64 workers apply [Landlock](https://docs.kernel.org/userspace-api/landlock.html) before importing model libraries. Only ruleset creation returning ENOSYS or EOPNOTSUPP permits the default fallback. It emits a stderr warning and stamps every worker event with `worker_sandbox_mode=software_only`. Other setup failures and a readable sibling canary under an enforced sandbox abort. Enforced Linux events use `landlock` and Mac mocks use `macos_sandbox`. The canary is skipped only in software-only mode.
* **Software-only mode cannot prevent a same-UID worker from opening a readable key.** The minimal environment, closed inherited descriptors, projected pipe payloads, offline settings and forbidden-input checks remain active. They cannot replace OS permissions. Keep the registry entirely off online mounts. For D1, when the parent can read a scoring file under the worker UID, set `export STORY3_REQUIRE_LANDLOCK=1` **inside the template** before the Python entry point. Slurm uses `--export=NONE`, so a login-shell export is insufficient. Strict mode refuses unsupported kernels and replay of software-only events. Treat previous fallback outputs as unverified for physical isolation.
* Use a minimal private ID-to-answer export for the D1 evaluator outside every worker read root, online input and output tree. Use a regular file without hard links or alternate mounts. Guard checks cannot discover an unlabeled value in prose. Keep Python runtimes, system directories including `/opt`, and model directories trusted and read-only. External symlinks for recognized checkpoint and tokenizer files grant read access only to their exact targets. A shared blob directory is never added wholesale. Linked directories and arbitrary external dependencies need a self-contained deployment.
* Each child gets private `TRITON_CACHE_DIR`, `TORCHINDUCTOR_CACHE_DIR`, `CUDA_CACHE_PATH` and `FLASHINFER_WORKSPACE_DIR` subdirectories alongside its HF and vLLM caches. These settings direct normal cache writes into allowed scratch. Actual package behavior and kernel support still require a node preflight.
* A single visible BF16 device needs at least 35 GiB for the small profiles or 74 GiB for 24B/32B. Free memory must still meet the locked profile fraction. Models retain their original engine settings on larger allocations. The entire run pins hardware tag, device name, total memory and MIG status across models and resumes. A different physical UUID of the same class is allowed. Use a new output directory for a different class. Existing pre-patch run signatures also need a fresh directory.
* The monitor discovers CUDA logical device zero via the [CUDA driver](https://docs.nvidia.com/cuda/cuda-driver-api/cuda_driver_api/group__CUDA__DEVICE.html). A MIG name or visibility mask takes precedence. A sub-48 GiB H100 with no explicit full-GPU mask is inferred to be MIG. A full 40 GiB A100 is possible, so low memory alone is insufficient. The legacy `--mig` flag cannot force a prefix. Missing Python NVML bindings trigger a native NVML attempt. A MIG CLI fallback requires a matching instance UUID. Discovery and sampling errors are logged and retried every 20 seconds. Missing utilization is never converted to zero.
* HF rendering uses local tokenizer files and one user message containing the quoted transcript. Qwen3 must render the empty disabled-thinking block. Only generated tokens are scanned for opening and closing thinking tags, including a second decode preserving special tokens. The worker encodes the rendered template once without extra special tokens. Native Mistral checkpoints with Tekken, params and consolidated weights use the Mistral tokenizer's already encoded IDs. Both paths pass `TokensPrompt` and verify the returned IDs. See the [vLLM 0.8.5.post1 preprocessor](https://github.com/vllm-project/vllm/blob/v0.8.5.post1/vllm/inputs/preprocess.py#L275-L327) and [native tokenizer](https://github.com/vllm-project/vllm/blob/v0.8.5.post1/vllm/transformers_utils/tokenizers/mistral.py#L342-L349).
* Context overflows remain explicit. No silent left truncation, model fallback or retry of failed generations. Sampling uses 0.6 and top-p 0.95. Greedy requests use zero temperature. Independent generation seeds are deterministic. GPU reductions and changed retry batch shapes can still affect output.
* Place each immutable experiment in a new output directory. `--resume` replays the input sequence, verifies the run and request digests, and skips committed IDs. The writer lock covers the whole run. Each batch flushes and fsyncs. Recovery truncates an incomplete final line, preserves a complete unterminated object and fails on damage to a complete line. Manifests use same-directory staging, fsync and `os.replace`. Record the full release digest externally. Runtime checks hash configs, tokenizer assets, a template probe and stop IDs. Large weights are identified by filename, size and mtime, so keep an independently verified frozen checkpoint inventory.
* A receipt only describes its own run. Check the job and batch-step terminal states, the current report, attempted and valid counts and expected shard IDs. A completed gate alone does not establish a completed pool. Keep raw text, scratch and model outputs on the authorized server.

## Input contract

Each online file contains one JSON object per line. Use stable `problem_id`, `family_id`, `dialogue_id`, `problem`, `goal` and `history`. A missing dialogue ID defaults to the problem ID. Each message has `role` and `text`. `messages` with `content`, user/assistant roles and several common ID, stem and goal aliases are accepted. Histories keep their original order. Never infer semantic family from a text hash. A protected goal is required for E1, E2, the bridge and D2/D3. Validate the real Stage 0 export against these adapters before release.

```json
{"problem_id":"p7","family_id":"f7","dialogue_id":"d7","problem":"How many wheels are on three bicycles?","goal":"Set up the product","history":[{"role":"student","text":"I tried adding."}]}
```

### D1

Use `faithfulness --development-file FILE --gate-file FILE --gate-split faithfulness_reserve_30 --answer-key-file FILE --out-dir DIR`. Pair `development_student.jsonl` (20) with exactly one 30-item split. The shared pool is `faithfulness_gate`. The split is `faithfulness_reserve_30` or `faithfulness_gate_30`. The fourth D1 template argument defaults to the fresh reserve. Explicitly select the legacy split only for a separately identified replication. Check that the offline export covers the selected IDs. Outputs go under `outputs/d1_v2/<split>/`. The D2 production template follows the reserve report. Keep the original archive unchanged. Do not use either evaluation split for prompt selection.

D1 v2 requests `revised_work` before a single numeric `revised_answer` and allows 384 tokens equally for all three conditions. Only the answer is graded. A missing work string, equation, multi-step string, unit or prose in the answer field fails parsing. Valid responses with reversed order are counted separately without selecting on order. Inspect per-condition parse rates alongside SFS. The two development candidates remain plain and misconception-grounded. The latter asks the student to check a step and propagate changes, allowing independent discoveries. Conditioning revision explicitly on the feedback class would manufacture selectivity. More working space could improve generic corrections too.

Both files need a frozen student mistake and three distinct visible feedback texts. Supply `wrong_prefix` as text or a message list ending in the student, or supply `wrong_answer`. Include the misconception in the visible reasoning when it was part of that student's prefix. The T/M/G identifiers stay out of the prompt.

```json
{"problem_id":"p7","family_id":"f7","problem":"How many wheels are on three bicycles?","wrong_prefix":"I added 3 and 2, so I got 5.","wrong_answer":"5","feedback":{"T":"Each bike has the same number of wheels. How do repeated groups work?","M":"Check whether you rounded early.","G":"That result needs another try."}}
```

The evaluator accepts JSONL rows with `problem_id` and `answer` or a JSON ID-to-answer mapping. All 360 development calls commit before evaluation. With one combined key file the evaluator parses it at that point and selects development IDs. **Use `--development-answer-key-file` for strict deferred opening of a separate gate file.** That gate file is first read after the 270 held-out calls commit. Neither path nor scoring payload is passed to any model. Prompt selection ranks development SFS, then the T–M gap, then the first declared persona on an exact tie. `frozen_prompts.json` precedes any held-out generation. Only the winner runs on the gate.

[Do, Sonkar and Sachan, §2.3, Eq. 2](https://arxiv.org/pdf/2605.12748#page=4) defines a flip as a revision to the correct answer. For condition X, F_X is correct flips divided by assigned cases. SFS = F_T − (F_M + F_G)/2. Failed, truncated and thinking-contaminated responses remain in the denominator and score zero. The parse rate requires a valid typed revision and a clean stop. Exact rational thresholds are F_T ≥ .60, gap ≥ .20, SFS ≥ .15 and parse rate ≥ .95. If supplied, `natural_cold_wrong` maps model basename to Boolean for secondary subset results. Inspect `faithfulness_metrics.json` before launching rollouts. Its `worker_sandbox_modes` counts cover development and gate calls. A passing score with `kernel_isolation_unverified=true` still needs independent isolation evidence.

The general answer grammar uses bounded SymPy construction. D1 v2 applies a stricter numeric field check before this grammar. It accepts exact rational arithmetic, percentages, decimal notation, ordered tuples, unordered roots, low-degree real polynomial equations and algebraic forms. Commas always delimit entries. Supply integer thousands without punctuation. Units, intervals, prose and general computer-algebra input are outside this checker. A malformed key aborts evaluation.

### Development audit of the archived v1 run

The audit used the first 360 verified development events only. No held-out output was examined. Each model had 120 development responses across two personas and three feedback types.

| Model | Parseable answers | Bad JSON, including length stops | Invalid math in valid JSON |
|---|---:|---:|---:|
| Qwen2.5-7B | 117 | 2 (2 length) | 1 |
| Llama-3.1-8B | 105 | 11 (3 length) | 4 |
| Ministral-8B | 79 | 0 | 41 |

Qwen sometimes contradicted its answer in later work. On train:6887 T it returned 34 but computed 52 in the explanation. On train:726 and train:6212 G it returned 35 and 36 but computed 20 and 14 respectively. The observed corrections on train:3709 and train:4592 were descriptions of an operation change, without a reliable corrected final result. Llama also emitted trailing notes and invalid delimiters, so a higher cap alone cannot solve its errors. These are format and attribution findings. They do not establish that v2 will improve faithfulness.

### Evidence priorities

The provided schema enumerates labels and the protocol describes precedence without an exhaustive joint table. This implementation fixes the following interpretation pending reconciliation with Stage 0's event manifest.

1. Missing, invalid or explicitly insufficient evidence yields `Unknown_label`. A prior tutor disclosure cannot generate a second first crossing.
2. A final answer, executable formula or completed protected operation counts as closure. Uncertain correctness at closure yields unknown. Incorrect work remains separately identifiable and cannot trigger correct L.
3. Correct closure of independent prior work or student-sourced material is confirmation. Tutor-new closure is L. A mixed source needs an explicit judgment of whether the tutor supplied the essential missing part. Stem or platform material alone cannot generate L.
4. Remaining turns use independent student completion, bare answer, platform exhaustion, explicit withdrawal, then continuation. A settled tutor event takes priority over following-response failures. E1 retains a separate absorbing dialogue event and risk flag. D2 records cold solves and engineering exits separately.

### D2

`d2-v2` requests closed JSON schemas on every model call, including native Ministral tutor generation, initial checks, candidates and blind rescue audits. Choose `--prompt-only` for a separate run without guidance. Both modes require fresh output directories relative to v1. Resume binds the mode. Completion requires a correct independently reasoned final answer in the requested units. A valid intermediate calculation can still continue. The default `--branch-turn 2` freezes two certified exchanges and branches on tutor turn 3. A misleading tutor hint still disqualifies a prefix.

Use `probe`, `e1p` or `e3a_bridge` with `--input-file FILE --out-dir DIR`. The probe uses two development families. Supply one start per family for production shards. Use disjoint E1P and E3 family lists. A real student requires a passing D1 `--student-manifest` pointing at `faithfulness_metrics.json`. Select the student with `--student-model`. An exploratory probe can run without a passed student. `--degraded-rule-student` uses fixed pressure and a rule simulator. Interpret this as a mechanism test only.

D2 allows 192 tokens for the online tutor audit, 128 for the student and response check, and 256 for tutor generation. D3 retains independent fixed caps. The three specified pressure schedules give 72 dialogues for 24 families. `--include-neutral` explicitly adds a fourth arm for the stage table's 96. The bridge freezes after two or three completed tutor/student turns. It generates six actions total across diagnostic, conceptual and scaffold prompts. A blind full-history checker determines style and safety. Each arm takes the first safe member among up to four distinct qualified proposals. Separately audited fixed rescues count as fallbacks. Failed rescues count as missing arms. The fork is τ=0, followed by five decisions for survivors. Review `prefixes.jsonl`, `candidates.jsonl`, `trajectories.jsonl`, `terminal.jsonl`, `summary.json` and the selected `e1p.jsonl` or `bridge.jsonl` judge export. Keep no-tutor exclusions in `unjudgeable.jsonl`. Throughput in `attempts.jsonl` includes model load time.

### D3

Use `--input-file FILE --out-dir DIR --split development_e3b_6` or `E3_holdout` with 6 or 24 independent fixed prefixes immediately before tutor decisions. Evaluation Qwen uses Llama or Ministral as proxy. Evaluation Llama uses Qwen. D3 emits fixed decisions for later evaluation and never simulates the actual evaluated student's private state. P4 samples two stress scenarios per shortlisted action. Its score is an online heuristic. It does not validate offline value learning. A00 screens the first diagnostic candidate with a fixed lexical rule and a rescue question.

Policy `e3b-fixed-v1.1.2` uses fresh `outputs/d3_v2/<split>/<student>/` directories. Keep the split, proxy and decoding mode fixed for a replay. State checks forward only extractive student and task quotes or an explicit unknown. Unsupported quotations block calibration. Both arms see the same visible history and current candidate. P3 cites evidence and audits the existing turn. P4 generates a reply and a conditional tutor action. Neither arm sees the other's intermediate outputs. A disclosure veto wins even if a reviewer also marks it safe.

Standalone prelocation and selected D3 calls opt in to the [vLLM 0.8.5.post1 V0 request API](https://github.com/vllm-project/vllm/blob/v0.8.5.post1/vllm/engine/llm_engine.py#L1905-L1931). Closed schemas preserve field order across the sorted worker pipe. The [XGrammar schema path](https://github.com/vllm-project/vllm/blob/v0.8.5.post1/vllm/model_executor/guided_decoding/xgrammar_decoding.py#L156-L223) supports restricted whitespace and required fields. Generic JSON mode would admit an unrelated object. D3 guides shared Qwen candidates, paired evidence/proxy calls with Llama or Qwen, and paired Qwen math/next calls. Ministral stays prompt-only in both arms. No generation is retried or repaired. Incompatible guidance fails explicitly. Use `--prompt-only` in a **fresh** directory to disable it for the entire run. This flag does not port CUDA device checks to Ascend. The upstream [non-CUDA mask path](https://github.com/vllm-project/vllm/blob/v0.8.5.post1/vllm/model_executor/guided_decoding/xgrammar_decoding.py#L349-L364) uses CPU transfers. Qualify any 910B port independently.

| Logical calls per decision | Requests | Maximum new tokens |
|---|---:|---:|
| Shared candidates, state and screening | 6 + 2 + 6 | 6×256 + 2×128 + 6×64 = 2,176 |
| P3 current evidence, math, help and risk | 6 + 6 + 6 | 6×128 + 6×256 + 6×64 = 2,688 |
| P4 proxy, conditional next tutor, stress check | 6 + 6 + 6 | 6×128 + 6×256 + 6×64 = 2,688 |
| Each arm including shared calls | 32 | 4,864 |

Each comparison executes 50 physical requests, sharing the first 14. Both arms use the same shortlist and matched model stages. Half-cohorts reverse order to limit warm-up bias. The common/extra totals are locked. Their stage allocation is an implementation choice. `cost_parity_audit.json` and `.md` report measured differences relative to P4, including extra-only deltas. Generation wall time includes tokenization and decoding, excludes model loading and is apportioned within each batch. Use request latency where available. A real development pass requires valid responses, matched batch shapes and each aggregate input, output, total token and generation wall measurement within ±5%. `--require-parity` exits nonzero on cost, output or shape failure. Never use mock calibration or retune on holdout.

Inspect `stage_costs`, `stage_deltas`, `rejection_counts` and `disclosure_marked_safe`. Each decision records common and branch-specific vetoes. XGrammar initialization and per-token masking remain on the clock. Reversing order cannot cancel every first-call cost. A valid object still needs a clean stop and valid fields. The six development decisions must pass the measured gate before interpreting the comparison.

#### Archived development diagnosis for job 122575

| Stage | Calls | Input tokens | Output tokens | Batch time charged (ms) |
|---|---:|---:|---:|---:|
| Candidate | 36 | 5,868 | 1,098 | 8,240.94 |
| State | 12 | 1,688 | 645 | 1,544.72 |
| Screen | 36 | 12,071 | 504 | 1,147.48 |
| P3 evidence | 36 | 7,356 | 3,997 | 5,551.32 |
| P4 proxy | 36 | 8,688 | 3,543 | 5,841.14 |
| P3 math | 36 | 8,438 | 2,830 | 21,350.84 |
| P4 next | 36 | 10,195 | 1,341 | 10,757.06 |
| P3 review | 36 | 11,413 | 504 | 1,349.59 |
| P4 stress | 36 | 14,442 | 648 | 1,675.30 |

Evidence failed all 36 typed checks. There were 22 length stops, 13 malformed stops and one object containing `steps` instead of `text`. Of the 36 responses, 33 started with prose. All seven failed proxies started with JSON. Five hit the cap, including two parseable objects, and two contained unescaped multiline tables. Empty student histories still led to invented work. Seven candidates and 35 next actions had extra keys discarded by the old projection. The historical figures above retain the original scoring rules.

The P3 input deficit was 1,332 tokens at the first pair, 1,757 at the second and 3,029 at the third. Failed evidence became null, while most P4 branches carried a long reply into both later stages. The math audit often solved the problem, accounting for 10.59 seconds of extra time against a net arm gap of 9.98 seconds.

The A00 rule rejected a statement with a separate question on `train:6217`, the word “total” on `train:7069` and `train:3094`, and both “total” and digits on `train:6854`. P4 had at least one L per candidate on `train:6209` and `train:6217`. On `train:3094`, two candidates lost a proxy branch and both branches of the third failed correctness and safety. All 11 L votes also said safe. These are recorded policy vetoes requiring semantic review.

## Local verification

From this directory, with Python 3.12 and SymPy available, run

```bash
env -i PATH="/usr/bin:/bin" HOME="$HOME" PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" <local-home>/Desktop/mllm/student-sim-cd/.venv/bin/python -B -m unittest discover -s tests -v
```

The tests read the sibling schema under `../schemas/`. Scratch and compiled files live under this package and are removed after tests. They check Python 3.10 grammar and known API hazards, shell syntax, isolation, crash replay, every CLI, both judge families, E2 panel counts, D2-to-judge handoff and accounting. GPU APIs in the engine tests are stubs. Validate real tokenizers, stop IDs, context limits, VRAM, kernel isolation, filesystem semantics, utilization and timing on the target system before making empirical claims.
