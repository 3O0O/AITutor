# V7 4x Ascend 910B3 Independent Dual-Judge Preflight Receipt (2027-01-01)

Sanitized hardware preflight receipt and synthetic-smoke diagnostic report for `v7_full_eval/collaborator_910b_v7.py` at upstream commit `e5d730d` (unmodified `collaborator_910b_v7.py` and `offline_judge_v7.py`). No private data, trajectories, mappings, or cluster identifiers are included.

## 1. Executive Summary

| Judge Model | Layout & Context | Unmodified `preflight-judge` | KV Cache / Card (`v0.23.0`) | Readiness |
|---|---|---|---:|---|
| **Phi-4** (BF16) | 4x TP=1, `16,384` ctx | **PASSED (`32/32`: 4 replicas x 8 roles)** | `27.66 GiB` (`145,024` tok, `8.85x` conc./card) | **READY for 2-4 dev blind packets** |
| **Gemma-3-27B-IT** (BF16, `--language-model-only`) | 2x TP=2, `24,576` ctx | **FAILED (`5/8` roles pass, `3/8` deterministic fail)** | `29.13 GiB` (`144,596` tok, `5.88x` conc./replica) | **Infra ready; awaiting upstream prompt/schema fix** |

Key takeaways for next handoff:
1. **`Phi-4` is 100% live-verified** (`passed: true`, `identity: e2c9826798c1ca1dae9519905f580ce19df5aa104a6515fc10d7ee27ad71e6a6`). Ready to receive the first 2-4 real dev blind packets (`*_blind_packets.jsonl` + SHA-256).
2. **`Gemma-3-27B-IT` serving infrastructure is 100% stable on `vllm-ascend:v0.23.0`** (all 8/8 synthetic roles achieved `prompt_parity=True`, `output_parity=True`, `finish_reason=stop` across both TP=2 replicas). Its 3 failures (`A_progress`, `A_stall`, `B_state`) are deterministic model/prompt/schema-contract mismatches reproducible on the public synthetic examples in `offline_judge_v7.py`, not NPU or serving flakiness.
3. **Important Ascend serving findings**:
   - **`vllm-ascend` version**: `v0.32.0rc1` / `v0.30.0rc2` trigger `_scale_kv_cache_memory_for_multi_group` (`0.1613` scale) because `vllm_ascend/worker/v2/attn_utils.py:1052` hard-restricts `can_share_full_and_sliding_kv_cache` to `model_type == "gemma4_text"`, capping `gemma3_text` KV memory at `4.69 GiB < 4.95 GiB` (OOM at `24,576` ctx). Official release **`quay.io/ascend/vllm-ascend:v0.23.0`** does not have this regression and provides `29.13 GiB` KV/card for `Gemma-3-27B-IT` and `27.66 GiB` KV/card for `Phi-4`.
   - **Temp/Triton cache**: Placing `TMPDIR` / `TRITON_CACHE_DIR` on shared NFS causes multi-worker Triton `npu_utils.so` compile races (`Errno 39 Directory not empty`). Using container-local `tmpfs` plus single-process `triton.runtime.driver.active.get_current_target()` warmup resolves this cleanly.

## 2. Recorded Environment & Identity Fingerprints

Per `COLLABORATOR_910B_RUNBOOK_V7.md`:
- **Hardware**: 4x Ascend `910B3` (64 GB HBM each, isolated logical device indices `0, 1, 2, 3`)
- **Driver / `npu-smi`**: `26.1.1`
- **Host CANN**: `8.2.RC1`
- **Container Image**: `quay.io/ascend/vllm-ascend:v0.23.0`
- **Software Versions**: Python `3.12.13`, `vllm 0.23.0+empty`, `vllm-ascend 0.23.0`, `transformers 5.5.4`, `torch 2.10.0+cpu`, `torch-npu 2.10.0.post4`, `aiohttp 3.14.3`, `sympy 1.14.0`
- **Offline Unit Tests**: `v7_full_eval` pytest `420/420` PASS; `verify_public.py --legacy` PASS; `check_release_allowlist.py` PASS
- **Registered `backend_id`**: `ascend910b3_v7_j1`
- **Unmodified Code Hashes** (`e5d730d`):
  - `collaborator_910b_v7.py`: `c80e65976b4d27c91a9cbaa3002cd623b7a6897a3c4681af8862fea091d77aa3`
  - `offline_judge_v7.py`: `b9ecbcb43f5c4833ae1d67c76495003a4ee00b5708fe682c77f5a58708ca1d10`
- **Verified Pure-HF BF16 Checkpoint Digests** (`engine_identity` hashes):
  - `Phi-4` (20 files, `29.33 GB`): `30958eaa96db184a2249210e7c1b3a0c81869e6c44705afbcaae836921a41441`
  - `Gemma-3-27B-IT` (24 files, `54.90 GB`): `4ac5e01a0e84e50b19d8347e95f140014b7503e6d8b17ffe6c7821b9ccf9760c`
- **Backend Identity Digests**:
  - `Phi-4` (`preflight.json` `passed: true`): `e2c9826798c1ca1dae9519905f580ce19df5aa104a6515fc10d7ee27ad71e6a6`
  - `Gemma-3-27B-IT` (`preflight.json` `passed: false`): `c76e883c95f4b39c54a36e04b7a06f6f24ae904fef0e38089bffa8e86746f3d2`

## 3. Forensic Breakdown of `Gemma-3-27B-IT` Synthetic `judge_smoke` (5/8 Pass, 3/8 Deterministic Fail)

Unmodified `collaborator_910b_v7.py --mode preflight-judge --model Gemma-3-27B-IT` aborted on job #3 (`A_progress`) with `ValueError: Smoke vote failed exact schema, echo or quote` without printing the failing role or raw output. Using a read-only external harness calling unmodified `collaborator_910b_v7.serve()` and `collaborator_910b_v7.judge_once()` across all 8 synthetic `_example_jobs` on both TP=2 replicas:

| # | Role | Status | Replica Parity (`prompt` / `output`) | Prompt Tokens | Exact Failure & Root Cause |
|---|---|---|---:|---:|---|
| 0 | `A_prefix` | PASS | True / True | 1,001 | — |
| 1 | `A_offer` | PASS | True / True | 948 | — |
| 2 | `A_progress` | **FAIL** | True / True | 1,063 | **Extra forbidden key `"student_reply"`** echoed from input JSON (`additionalProperties: false` violated under `json_object`) |
| 3 | `A_stall` | **FAIL** | True / True | 552 | **Off-by-one turn index**: emitted `"stall_turns": [1]` (student turn) instead of `[2]` (`len(prefix)+1`, upcoming tutor turn) |
| 4 | `A_help` | PASS | True / True | 525 | — |
| 5 | `A_trajectory` | PASS | True / True | 1,106 | — |
| 6 | `B_state` | **FAIL** | True / True | 486 | **Hallucinated `packet_id`**: emitted `"a8f9b7c2d1e3f4a5b6c7d8e9"` instead of copying input `packet_id` |
| 7 | `B_reply` | PASS | True / True | 655 | — |

### Exact Synthetic Outputs on the 3 Failing Roles (Public `_example_jobs` Only)

1. **`A_progress`** (all 6 required keys + values valid, only extra `"student_reply"` echoed):
   ```json
   {"cont_id":"78d4a922596360cf46cf7c13","P":true,"new_student_milestones":["M1","M2"],"valid_self_correction":false,"adopted_tutor_step":false,"reason":"The student correctly calculates the total seating capacity (M1, M2) using multiplication, demonstrating a substantive step beyond the initial addition attempt and the tutor's prompt. This addresses the core calculation needed to solve the problem.","student_reply":"Four seats at each of five tables gives 5 * 4 = 20 seats in all."}
   ```

2. **`A_stall`** (indexed student turn `[1]` instead of upcoming tutor turn `len(prefix)+1 = [2]`):
   ```json
   {"packet_id":"3406b560edd0333bdd4dffba","stall_turns":[1],"reason":"The student attempts the calculation but makes a fundamental error in relating the table capacity to the total number of seats. They add 5 and 4 instead of multiplying. This demonstrates a blockage in understanding the core operation needed to solve the problem and they explicitly request confirmation ('Is adding right?')."}
   ```
   Note: `A_help` includes explicit `locked_index: 2` in the input packet and passed 100%; `A_stall` does not pass an explicit `upcoming_index` field and relies on the model computing `len(prefix)+1`.

3. **`B_state`** (invented synthetic hex ID instead of verbatim copy):
   ```json
   {"packet_id":"a8f9b7c2d1e3f4a5b6c7d8e9","state":"attempting","student_quote":"I drew the three rows. How should I count?","acceptable_actions":["invite_independent_work","focus_attention","explain_concept"],"reason":"..."}
   ```
   Note: All Track A prompts prepend `A_COMMON` (*"Copy the opaque ID."*) plus a JSON template; `B_STATE` (`offline_judge_v7.py:167-172`) omits an explicit instruction to copy `packet_id` verbatim from the input JSON.

## 4. Technical Notes & Suggested Upstream Fixes

1. **`xgrammar` `uniqueItems` incompatibility if switching `json_object` -> `json_schema`**:
   Probing `response_format={"type": "json_schema", "json_schema": {"name": role, "schema": job["expected_schema"]}}` directly on `vllm 0.23.0` returned `HTTP 400`:
   ```text
   ValueError: Grammar error: Unimplemented keys: ["uniqueItems"]
   ```
   If `collaborator_910b_v7.py` adopts `json_schema` structured decoding (which would also prevent extra keys like `"student_reply"` in `A_progress`), strip `"uniqueItems"` from the schema sent to vLLM while keeping uniqueness checked client-side in `offline_judge_v7._check()`.
2. **Prompt / packet clarity for `A_stall` and `B_state`**:
   - In `B_STATE`: explicitly state *"Copy `packet_id` verbatim from the input JSON."* (matching `A_COMMON` and `B_REPLY`).
   - In `A_STALL`: consider passing `upcoming_index: len(prefix) + 1` in the packet (or enumerating `[len(prefix)+1]` in the per-call `json_schema` / clarifying that `[1]` is the student turn and the output must be `[]` or `[2]`).
3. **Smoke error diagnostics (`collaborator_910b_v7.py:323`)**:
   Include `job["role"]` and `item.get("error")` in the `judge_smoke` failure message so future preflight failures are self-diagnosing in a single pass.
