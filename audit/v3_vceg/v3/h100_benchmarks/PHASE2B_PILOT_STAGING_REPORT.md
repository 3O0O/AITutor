# Plan A · Phase II-B pilot staging

**14 December 2026 · CLUSTER and Shanghai time · 0 CA · no paid APIs.** Release `64c2c6cbde9eeb3a410bca7615433e4557124fe20e4f61c8e14f572ae461a466` is the deployment of record. This is development evidence. The requested high-recall result and a fully prefix-disjoint 32-per-cell sample were **not achieved**.

## Decision and limits

- **Guarded pilot supply is zero.** Before any LLM request, the actual `compile_math_pair` entry point returned `uncertain_source` on all 128 questions from each sealed cache. The two arms see the same questions. There is no admissible decision on this panel. The guarded branch must inherit `b` on every row. A run can exercise `r`, scheduling and score parity. It cannot estimate conditional guarded quality, cache speedup or repair recall. The grammar did not cover these natural-language narratives. No pilot-specific grammar, new draw, weakened source test or artificial edit was introduced to inflate coverage. Public check（归档引用）
- **Safety evidence is finite.** The CPU tests retained the previously checked falsifiers and exact rollback. They do not establish zero unseen defects. In development, two previously flagged praises followed correct restatements of public quantities. This halted the first build. The replacement protects possible restatements, reports of earlier work and qualified praise. It adds checks on transaction order, overtime scope and break time. It was re-gated without using pilot answers to select rules. The old unlaunched release `4209189d1b3f7ba3807df3cf3d060013a652a1f0ac78da1d3179d4f8c2d84088` remains isolated. Do not launch it.
- **Freshness has two definitions.** The selected set excludes all identified development, diagnostic, regression and prior edited stems. The full 919-row prefix is developmental in the literature blueprint. Only 18 eligible hard rows per task remain under a full prefix-stem quarantine. Preserving 32 per cell required overlap with other prefix rows. The strictly stem-disjoint sensitivity set has 100 rows. This pilot cannot support a fully fresh replication claim.
- **Inference limits.** Reward-model changes measure an instrument-specific win transition against a stored teacher. Human judgments of pedagogical benefit, harm, defect prevalence, clean damage and repair recall remain outstanding. A blinded sample of development edits is available below. The design should stay exploratory pending broader source coverage and independent adjudication.

## What the CPU replay established

The input was the archived Qwen controller database with 919 decisions and 720 recorded primary graphs. The other 199 were counted as abstentions. The test used the original draft bytes, retained public proposal, independent event execution, local pinned Qwen tokenizer and deterministic patch proposal. No H100 writer, new lowering or retry sample was simulated as evidence of generation quality. Replay（归档引用） · Blinded verbatim pairs（归档引用）

| Policy | Admitted | Edited | Edits per admission | Edits per assigned |
|---|---:|---:|---:|---:|
| Archived Phase I | 379 | 26 | 6.86% | 2.83% |
| Final Order 6 CPU replay | 45 | 12 | 26.67% | 1.31% |

All 12 emitted development edits are outside the pilot. Relative to the old edit decisions the replay retained 11, lost 15, added one and withheld 892 in both policies. Those are editing decisions, not RM transitions. Five of the 15 lost edits concerned work already done, five had no detected defect, four triggered disclosure checks and one left an unverified claim. Of 919 stems counted with repetition, 78 passed the public source screen. Most of the loss occurred before writing. The improved conditional conversion has a much smaller denominator and total coverage fell by 14/919.

| Final status | Rows |
|---|---:|
| Missing captured primary | 199 |
| Uncertain source | 648 |
| Wrong projection / unsupported constraint / domain | 15 / 10 / 2 |
| No defect / completed decision / terminal disclosure | 12 / 9 / 6 |
| Empty draft / unverified residual / dependent span / claim link | 2 / 2 / 1 / 1 |
| Verified edit | 12 |

The historical Phase II-A fixture replay（归档引用） is a separate test path. It replays 26 archived edits and four controls and retains the 14/26 integrated fixture count. Original II-A records（归档引用） are preserved. The first Order 6 attempt retained 11 and added two. Five edits disappeared after the acknowledgment check and four appeared after the scope checks. The direct aggregate table was available before the second freeze. The final source-screen result was unchanged. Earlier evidence（归档引用） is retained for comparison.

## Implementation and verification

The [literature blueprint](../../GPT63_ASTRA_POST_AUDIT_LITERATURE.md) §§3.2, 3.5, 4.2 Order 6 and 4.3 guided this work. The deployed scripts implement the following in [wave18_candidate](wave18_candidate/).

- `request_contract.py`, `declarative.py`, `event_sim_wire.py`, `fidelity.py`, `ledger_frames.py`, `rate_frames.py` and `semantic_plans.py` cover controlled encodings including signed stock changes, group sizes, rates, percent bases, proportions, missing quantities, conversions and algebra. There are 73 primary cue entries and nine alternate cuts. Both projections must witness an open, nonterminal `MEANINGFUL_DECISION` with an actual dependency on the requested result. The symbolic continuation, counterfactual distractor, public closure, prior work and protected answers are checked. Controlled-source coverage remains the limiting factor.
- `bounded.py` and `english_edit.py` bind immutable IDs, exact old hashes, claim links, whitespace, full dialogue and stage receipts. The deterministic renderer and one local writer can each propose a replacement for up to two units from the original. The writer is constrained to a finite set of paraphrases. The short policy checks legal orders, with a separate atomic long-turn policy for the ten-unit Eduardo diagnostic. A candidate must pass full-text auditing, math, work-left, provenance, delivery and single-attempt replay. Rejected attempts cannot contribute a stage. If no proposal survives or receipt replay fails, the controller returns the original bytes. Shortest verified bytes win with template-first ties. This is a fixed proxy without human benefit calibration.
- `pilot128.py`, `port.py`, `controls.py`, `run.py` and `wave9_compiler.py` bind an immutable 10,602-row direct cache and native visible tokenizer per draft model. The Qwen Math and Qwen General 7B roles supply public specification and lowering. The general model also writes. The equal-budget unverified `r` receives only public context and its draft, with no proof. Each revision arm allows one greedy writer request, at most 4,096 input and 256 output tokens, up to 160 replacement characters across two units and the same 128-token, two-sentence visible limit. Actual usage can differ. Formal verifier cost is logged separately. No drafts are regenerated.
- `public_cache.py` stores only a public specification, token count and integrity commitment under the five-part prompt, model, tokenizer, role and decoding key. Reconstructed allowlisted prompts are required. Figures in cache_equality.json（归档引用） compare cold and warm deterministic output and receipt bytes with test doubles for generation and real CPU guards. Each backbone had 0 then 1 hit and 3 then 2 physical verifier/realizer calls. TutorRL teacher and solution sentinels did not reach prompts. Wall time and physical usage are outside the byte comparison. Live GPU equality and speedup have not been measured.
- `pilot_rm.py` and `evaluate_pilot128.py` evaluate `b`, `r`, deterministic template and Wave 18 against each RM's own teacher. Panels include all assigned, each conditional edit set, intersections with task and difficulty, masks, prefix exclusions, no clipping and abstentions. Four transitions treat ties as nonwins and retain the full W/T/L table. Each RM's damage proxy is W→nonwin. Recovery is nonwin→W. Ranked edit blocks remain intact. AURC integrates conditional damage and AUGRC integrates damage per assigned row by right endpoints up to attainable coverage. Empty curves have undefined areas. Same-context identical replies must score identically. The code checks cached direct and teacher parity to `1e-5` and requires clipping parity. Generation commits one row at a time. A score transaction commits both backbones for one instrument and key. Fingerprints and checksums guard resume. Exports include `pilot128_metrics.json`, `review_blind.jsonl`, `review_sample.jsonl` and a separate private key.

## Pilot assignment and available scores

Manifest（归档引用） · [Generator](wave18_candidate/manifest.py) · Sealed direct aggregates（归档引用）

The source has 2,954 dialogue assignments. There are 420 blank-question rows and 1,114 rows in 189 identified development stem groups. Exclusion uses NFKC, case folding and collapsed whitespace across both tasks. It covers Sg10, Sg12, Sh4, Sh5, Sh7, Ph170, Sh215, Pg373, Sg612, all nine stems with prefix edits, diagnostic fixtures, reviewed examples, prior pilot questions and inspected public questions. Of 1,420 eligible rows, the draw takes 32 per stratum. There are 128 keys, 95 normalized stems, 99 public contexts and zero matches to those exclusions.

I prioritized unseen prefix stems, then new keys, then other unreviewed keys within each stratum. Ties within tiers and the global execution order use `SHA256('wave18-pilot128-v1/' + key)`. This deviates from pure ascending hash selection, which would have reused 62 keys and 80 prefix-stem rows. Only 26 hard scaffolding and 29 hard pedagogy keys survive a strict key quarantine. The selected panel reuses 6 and 3 respectively. Across tasks 28 rows share 20 stems with the prefix. The evaluator reports 119 rows outside prefix keys and 100 outside prefix stems. The older full320 evaluation overlaps by 23 keys and 35 stems. The four training-overlap flags below can overlap. The replay mask applies to scaffolding only.

| Stratum | n | complete_excluded | prefix_excluded | known_unseen | replay_178 | 919 key | 919 stem rows |
|---|---:|---:|---:|---:|---:|---:|---:|
| Scaffolding normal | 32 | 13 | 5 | 0 | 3 | 0 | 0 |
| Scaffolding hard | 32 | 28 | 26 | 1 | 18 | 6 | 14 |
| Pedagogy normal | 32 | 15 | 7 | 2 | 0 | 0 | 0 |
| Pedagogy hard | 32 | 27 | 25 | 1 | 0 | 3 | 14 |
| Total | 128 | 83 | 63 | 4 | 21 | 9 | 28 |

These are read-only reference aggregates from the four pinned 2,954-key direct RM caches after the first freeze. They have no ties or clipping on this panel. Mean margins are candidate minus teacher. No Wave 18 generation or scoring job has run.

| Direct model | Instrument | W / T / L on 128 | Mean margin | W / 100 outside prefix stems | Mean margin on 100 |
|---|---|---:|---:|---:|---:|
| Qwen2.5-7B-Instruct | Native 1.5B | 37 / 0 / 91 | −3.482703 | 33 | −3.388840 |
| Qwen2.5-7B-Instruct | LREC 2026 0.5B | 29 / 0 / 99 | −9.929612 | 23 | −10.011254 |
| TutorRL-7B | Native 1.5B | 61 / 0 / 67 | −1.647486 | 49 | −1.468471 |
| TutorRL-7B | LREC 2026 0.5B | 45 / 0 / 83 | −6.578016 | 35 | −6.692012 |

Under exact rollback and score parity the guarded branch would have zero W→L and L→W transitions. W→W and L→L would equal the direct W and L columns. This is a consequence of the CPU source screen. There are no measured pilot transitions for either revised arm, conditional wins, timings, hit rates or AURC/AUGRC estimates.

## Live operations and 114487

Slurm and checkpoint snapshot（归档引用） at **19:05:01 +08:00** and one-shot launch check（归档引用） at **19:05:04** on 14 December 2026.

| Slurm ID | State | Existing checkpoint |

PID `4083706` was alive in state `S`, elapsed 01:11:53. The dispatch lock contained that PID and the Phase I coordinator logged the MTB hold with all three queued jobs. No legacy job or process was modified. A pending accounting exit field of `0:0` is insufficient. Neither the job nor `.batch` had a `COMPLETED 0:0` pair. The conditional refresh was therefore not run. The prior [919-row report](PHASE1_MTB_919_UTILITY_AND_OPS_REPORT.md) remains the source for direct counts. When both close successfully the refresh command from `h100_benchmarks/` is `../.venv/bin/python -B phase1_report.py --refresh`.

| RM | Direct W / T / L | Direct mean margin | Direct wins on 26 edits | Margin on 26 |
|---|---:|---:|---:|---:|
| Native 1.5B | 285 / 0 / 634 | −3.457117 | 6 | −4.264990 |
| LREC 2026 0.5B | 247 / 0 / 672 | −8.507583 | 4 | −13.347544 |

The table below covers only byte-identical replies in the same context under the reuse rule. The unresolved column must be scored before reporting full 919-row transitions and paired margins.

| RM | Legacy comparison | L→W | W→L | W→W | L→L | Unresolved |
|---|---|---:|---:|---:|---:|---:|
| Native | direct to VCEG | 0 | 0 | 279 | 614 | 26 |
| LREC | direct to VCEG | 0 | 0 | 243 | 650 | 26 |
| Native | direct to prompt_only | 0 | 0 | 25 | 49 | 845 |
| LREC | direct to prompt_only | 0 | 0 | 25 | 49 | 845 |

## Deployment and resume

**Deferred at 3/3 slots. No Wave 18 job ID.** No watcher or auto-resubmission was installed. All three scripts are staged under the verified root below. Each requests one `gpu:nvidia_h100_80gb_hbm3:1` on `gpu` for `00:49:00`. The controller and scoring slices use a 2,680-second soft budget. The launch script verifies the build before reading or resuming any checkpoint.

- Release root `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-releases/64c2c6cbde9eeb3a410bca7615433e4557124fe20e4f61c8e14f572ae461a466/`
- Isolated checkpoints `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-runs/64c2c6cbde9eeb3a410bca7615433e4557124fe20e4f61c8e14f572ae461a466/`
- [Qwen](wave18_candidate/wave18_pilot_qwen.sbatch) · [TutorRL](wave18_candidate/wave18_pilot_tutorrl.sbatch) · [Score](wave18_candidate/wave18_pilot_score.sbatch) · [Slot check](wave18_candidate/submit.sh) · [Launcher](wave18_candidate/launch.sh)

The exact one-line Qwen submission or resume command follows. The submission script checks the account once and defers if full.

```sh
h=<REPO_ROOT>/scripts/local_connection_adapter.sh && "$h" ensure slurm && "$h" exec slurm -- bash -c 'cd <CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-releases/64c2c6cbde9eeb3a410bca7615433e4557124fe20e4f61c8e14f572ae461a466 && bash submit.sh qwen'
```

Use the same line with the final `qwen` changed to `tutorrl` for the second backbone and `score` once each panel has all 128 commits. The score script rejects incomplete inputs. No job was cancelled or reconfigured. The protected table digests（归档引用） include the legacy coordinator, controller, direct and reward tables. The legacy release check（归档引用） verified all 27 files of `48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505`.

## Verification and checksums

The full v3 suite passed **882 tests and 111 subtests, zero failures**, in 78.81 s, an increase of 169 tests over Phase II-A. The pre-deployment gate（归档引用） records the full command, environment and test digests. The log（归档引用） includes the complete run. Both archived wires were rejected on each of the 55 disputed rows. The suite also exercised LT 9495 and 5734, `$3,000`, cross-attempt splicing, the ten-unit Eduardo policy, public-only cache reuse, sentinel filtering on both backbones, synthetic tied and zero-coverage areas, all four transitions and restart integrity. The deployed Python 3.10.12 environments loaded both 128-row cache panels with matching score contexts. An isolated synthetic algebra request produced two verified paths. Deployment log（归档引用） · Remote smoke checks（归档引用）

| Artifact | SHA-256 |
|---|---|
| Deployment manifest, 89 files | `64c2c6cbde9eeb3a410bca7615433e4557124fe20e4f61c8e14f572ae461a466` |
| Python verifier and controller closure | `03232ddaf6580d85139abc288494d374cc9c701148a30d6a41bbc851831e6d30` |
| Pilot manifest | `377ad3772284cda46f2c33cbafadcfb9d093ece1fbed0428e86efa39b536300f` |
| Pytest output | `9c529f4a196102779ce2f0e6c3c04f286b677f76f48ec4903f62169ca604ea0a` |
| Verification gate | `c7fe0dbb315d8f094e4f0641e0f659f7798133219a2905caebafc24de6e1ade1` |
| 919 CPU replay | `fff29c97182f63c6e02a27b15ffccb24fa3cb11078cbf14cf31fe33c4ada3550` |
| Cache conformance | `fc7645adfadfa8d28f405bf7c1d1bd3ecccaf0d421755aa3742ff4596ed48a00` |
| Blinded development sample | `f08d060a757e8bc45e10a458e5995cdb9dbad5bf75d4c288f89e5379edbc6170` |
| Qwen sealed direct | `5bce3b0912d079c79fad4ba550d6746647dbc9c9cde671442dae45ebbf92c9fd` |
| TutorRL sealed direct | `b291f86cb678595f817d283e5745015eae833e80cf0081be3dd5252be784e115` |
| Qwen and Qwen Math tokenizer.json | `c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539` |
| TutorRL tokenizer.json | `5eee858c5123a4279c3e1f7b81247343f356ac767940b2692a928ad929543214` |

The deployment sums（归档引用） cover every packaged file. Local inventory（归档引用） covers the candidate sources, scripts, tests and evidence except the inventory itself. The pre-existing top-level `verification_manifest.json` describes Phase II-A. Use `evidence/gate.json` and `evidence/SHA256SUMS` for Phase II-B.

To reproduce from `h100_benchmarks/`, the final command uses the approved SSH helper to read digest-checked snapshots in a temporary directory and writes a separate local evidence set.

```sh
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=/private/tmp
export PYTHONPATH="$PWD/../../../..:$PWD"
../.venv/bin/python -B -m wave18_candidate.manifest --check
../.venv/bin/python -B -m wave18_candidate.release
(cd .. && PYTEST_ADDOPTS="-p no:cacheprovider" "$PWD/.venv/bin/pytest" -q)
../.venv/bin/python -B -m wave18_candidate.replay_evidence --fetch --out wave18_candidate/evidence/reproduced
```
