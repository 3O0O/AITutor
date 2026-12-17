# Wave 18-v5 open-domain purity and H100 canary

15 December 2026 · Asia/Shanghai · Development evaluation


The offline gate passed. The five novel problems use authored responses. Three further controls replay genuine 114647 math generation with compact metadata and authored reverse questions and judge replies. These results measure compiler admission under specified inputs. They do not estimate live model accuracy or benchmark-wide coverage.

## Release and scheduler record

| Item | Verified value |
|---|---|
| Release SHA-256 | `b953c078e2660047ed55e79a2e5995ea6a9609c46aea6b93a0aceced09a03b89` |
| Code SHA-256 | `79783a88e9aeaf7a74c1a298b80c8ffce228242fa2529bb69b50d8f9d47985b2` |
| Assignment manifest SHA-256 | `377ad3772284cda46f2c33cbafadcfb9d093ece1fbed0428e86efa39b536300f` |
| Remote file verification | 102/102 files and two successful checks of the manifest digest |
| CPU smoke | Linux Python 3.10.12, both sealed input caches, 128 immutable rows, open routes and tag inversions per cache, fixed 8+8 assignment, paired writer, scalar proof, F3 and cold/warm equality |
| Job | 114674, one H100 80 GB HBM3, four CPUs, 64 GiB, 15:00 wall limit, 840 s internal budget |
| Model | Qwen2.5-7B-Instruct for the draft panel and writer, Qwen2.5-Math-7B-Instruct for public specification, greedy single beam, seed 42 |
| Scope | 0 CA, offline execution, no pilot, scoring, coordinator or recovery dispatch |

The new hash-specific release and run paths were both absent at preflight. The project's CLUSTER helper verified a staged, allowlisted payload before atomic installation. The publisher and the single-submit wrapper independently verified SHA-256. The wrapper created one submission receipt under the new run hash. No prior run or release was used for output.

- Release directory `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-releases/b953c078e2660047ed55e79a2e5995ea6a9609c46aea6b93a0aceced09a03b89/`
- Output directory `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-runs/b953c078e2660047ed55e79a2e5995ea6a9609c46aea6b93a0aceced09a03b89/canary16/`
- remote_preflight.log（归档引用） · deploy.log（归档引用） · remote_smoke.log（归档引用） · submission.log（归档引用） · slurm_job.txt（归档引用） · monitor.log（归档引用）

## What changed and what is proved

### Purity

The source scan covered 63 non-test Python files including all 56 shipped Wave 18 modules. It found **zero** listed benchmark signatures, closed vocabulary identifiers, literal numbered parameter lookups in the five checker files or occurrences of the five novel labels. The scan normalizes underscores and whitespace. It skips test, fixture and historical evidence directories and also checks the local replay files. This is a finite scan accompanied by source review. It cannot prove the absence of every possible form of overfitting.

The hand-coded story-to-equation catalogue and name-driven literal repairs were removed. Legacy controlled-English benchmark recognizers and their dependent checks now live in an explicit test-only fixture. The payload excludes that fixture, archived back-translation code and test doubles. The six MTB adversaries and Row 590 take the open route without the fixture. The two LT cases use the controlled Euclidean solver. The v4 regression tests were migrated to the compact schema and explicit occurrence IDs, replacing obsolete assertions about noun tables, variable-name repairs and ground-truth formulas. Separate tests reject unbound shorthand, shared poles and invented inequalities. The 128-row eligibility file is byte-identical to its pinned baseline. The noun `bracelets` occurred in an old controlled list before its removal. All five problem texts are new and all five nouns are absent from the final runtime. This is a test of vocabulary independence, with no claim about pretraining exposure.

### Blind projection

The lowerer requests targets, live equations, a requested coordinate and constraints. Optional sorts select bounded affine elimination. Compact slots carry opaque owner IDs, ordered comparands, scope and optional mathematical intent. The reverse boundary excludes the input table and replaces variable names with canonical coordinates. Atoms are ASCII snake case, up to 32 characters and four nonempty parts. Digits are restricted to a public calendar coordinate in scope. Six literal true booleans are mandatory. The inverse checks the projection, including owner identity, only after a single printable question, physical EOS within 96 tokens, 4–512 characters before the final question mark and no period immediately before it.

### Proof boundary

Wire 2 uses the existing independent Python AST, SSA and backward slice. Both wires must cover the required occurrences, match as rational functions, pass Z3 pole and uniqueness checks, and agree on at least three distinct answer-sensitive single-coordinate perturbations covering the free inputs. Structural constants are exactly `(0, 1, 2, 7, 10, 12, 24, 60, 100, 1000)`. Generic vetoes independently check direction, operands, signs, units, complement roles, repeated factors and unsupported domains. A correlated mistranslation can still escape checks. Lexical evidence cannot supply an independent English-to-algebra theorem. The receipt explicitly records `source_totality=false` and `wire_identity_on_feasible_domain` on these natural-language cases. Checks for shared poles run before candidate bounds or integer restrictions. The recorded strict positive-balance guard on 368 remains in effect, so that replay makes no assertion about a zero balance.

## Local verification

**1,458 passed, 111 subtests passed, zero failures** in 82.21 seconds. The focused selection passed 277 tests. pytest.log（归档引用） · controls.log（归档引用） · gate.json（归档引用）

```sh
cd <REPO_ROOT>/audit/v3_vceg/v3
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short
```

### Admission, cache and noninterference

**5/5 new problems and 3/3 cleaned 114647 wire pairs admitted.** Each traversed screening, reversible tagging, both independent prompts, sealed back-translation, all six judge checks, symbolic alignment and perturbations through the paired admission entry point.

| Problem | Computation | Target | Sensitive trials | Warm hits |
|---|---|---:|---:|---:|
| drones | Linear budget | 270 | 3 | 5/5 |
| lanterns | Weekly rate | 175 | 3 | 5/5 |
| bracelets | Percentage discount | 120 | 3 | 5/5 |
| kayaks | Multistep inventory | 33 | 4 | 5/5 |
| origami_cranes | Simultaneous affine prices | 36 | 3 | 5/5 |
| 368 | Recorded fund balance | 10 | 4 | 5/5 |
| 564 | Recorded weekly use | 9,240 | 3 | 5/5 |
| 416 | Recorded remaining allowance | 8 | 3 | 5/5 |

The simultaneous system yielded prices 36 and 22. Each intervention changed exactly one occurrence and produced matching changed targets. All eight cold and warm core payloads were byte-identical, with 40/40 warm cache hits. Five earlier positive math controls and 12 paired receipt controls separately passed cold/warm equality. Sentinel changes to public prose, dialogue, student, draft, reference, peer, plan and variable names preserved the blind prompt bytes and all five cache-key fields. Missing, stale or swapped owner bindings and corrupted transport evidence failed closed.

The two saved 114647 SQLite databases passed integrity checks. All 16 row hashes, the nine Python, specification and lowering generations used here and the ten writer outputs matched the original evidence. All three recorded lowerings lost only their obsolete input table plus the slot changes below. The equations, requested coordinates, constraints and Python computations are unchanged.

- **368** kept `money`, `dollars`, `remaining`, the original owner and the strict inequality. The actual question says “how much is left” and the stem supplies the currency.
- **564** kept `used_each_week`, `weekly` and its owner. The unsupported optional operation `usage` was omitted.
- **416** kept `after_eating`, omitted the optional `comparison` intent and supplied the missing query owner `e24b6bef2`. Both the empty and swapped owner variants were denied.

The back-questions and unanimous evaluator replies for these tests were authored. No recorded v4 admission is being reclassified. See cpu.log（归档引用）, cpu.json（归档引用） and [the public replay tests](wave18_candidate/test_wave18v5_open_domain_purity.py).

### Preserved bad traces and adversarial checks

**12/12 actual 114603 failures denied and 12/12 independent semantic reconstructions denied.** Verbatim failures can reflect obsolete encodings. Eleven additional variants changed only target declarations and scalar return shape, leaving the arithmetic intact. Row 126 had no usable lowering. The last column records independent, well-formed negative controls with an affirmative judge, so the result does not rest on malformed archived output. On 717 the exact archived swapped scalar peer also failed against a corrected first wire despite equal observed values. 114603.log（归档引用） · cpu.json（归档引用）

| Row | Original replay diagnostic | Semantic veto |
|---|---|---|
| 831 | F3: missing unit or role | actual targets disagree with source or peer |
| 687 | F3: missing unit or role | Euclidean remainder outside rational fragment |
| 234 | F3: missing unit or role | whole-count optimization outside rational fragment |
| 359 | F3: missing unit or role | missing, inactive or spurious occurrence dependency |
| 135 | unlicensed structural constant | actual targets disagree with source or peer |
| 754 | unlicensed structural constant | missing, inactive or spurious occurrence dependency |
| 745 | unlicensed structural constant | no fixed conversion in calendar schedule |
| 126 | lowering unavailable | sufficiency does not determine an equality |
| 235 | unlicensed structural constant | unsupported probability measure |
| 416 | unlicensed structural constant | actual targets disagree with source or peer |
| 610 | unjustified constraint | unlicensed structural constant |
| 717 | unlicensed structural constant | different symbolic target functions |

**8/8 independent falsifiers denied.** On the six MTB controls both valid programs agreed on the same wrong result and all six judge booleans were true. The operation audit alone failed in each case. The two LT denials were checked on the generic integer-division path.

| Case | Veto |
|---|---|
| MTB 194 and 226 | Subtraction returned one inventory. The explicitly held quantity was on the wrong side of the requested comparison. |
| MTB 31 | Increasing required spending cash by one did not increase the target. |
| MTB 653 | No live division of the seconds contribution by 60. |
| MTB 838 | Total substituted for the hidden complement. |
| MTB 903 | The same stock factor appeared twice under multiplication. |
| LT 9495 | A strictly positive remainder must stay below the varied divisor. |
| LT 5734 | The proposed optimizer fixed an unstated dividend. |

**Row 590 passed** with a target of 50 and four independent intervention results of 60, 100, 100 and 60. A nonintegral subset and swapped monetary occurrences failed. A separate sealed formal replay rejected **28/28** probes. All 685 archive file hashes stayed fixed, with digest `391d9f358eda18b9a7e9761bbbab4fa8d5c319919d420482b71249720fd5783a`. The separate 3/28 retained historical action count concerns action matching. Archived controlled replay matched 30/30 historical records using its explicit test fixture. That comparison contributes no current admissions. formal.log（归档引用） · formal_probes.md（归档引用） · historical_replay.json（归档引用）

### Symmetric sentence grammar and timing

The same mask applies to both writers. Sentence-ending punctuation forces text closure. A period between ASCII digits permits a decimal continuation. Both within-token and cross-token boundaries are checked. Balanced evidence quotes retain a completion path. All ten actual two-sentence responses were blocked at the first illegal BPE token, with matching original prompt hashes. Tests also cover `3.5`, merged decimal pieces, ellipses, question and exclamation boundaries, bounded segmentation, both arms and EOS. The generator keeps `min_length=0`, clears `min_new_tokens` and preserves greedy decoding. Both constrained paths passed the generation-option regression. A live stderr check requires the job to start.

Real Qwen2.5-7B-Instruct tokenizer SHA-256 `c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539`. The tokenizer has 151,665 IDs, 146,212 screened pieces and 152,064 model logits. The measurements below are milliseconds of CPU callback or CPU logits-mask time on CLUSTER. They exclude model inference.

| Run | 384 median | 384 p99 | 384 total | 192 BPE median | 192 BPE total | HF mask median | HF mask p99 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.0341475 | 0.211128 | 22.339858 | 0.0437395 | 10.628457 | 0.3040955 | 29.263879 |
| 2 | 0.0269155 | 0.168082 | 16.791182 | 0.0308430 | 7.793608 | 0.2426435 | 5.141189 |
| 3 | 0.0352045 | 0.305126 | 23.164369 | 0.0316980 | 7.578480 | 0.2030915 | 0.815777 |

All three writer medians were below 1 ms. **Run 1 failed the separate 25 ms CPU logits-mask p99 guard** at 29.263879 ms. Runs 2 and 3 used CPU affinity `taskset -c 30` on the same host with the same payload, tokenizer, input and limits. Both complete runs exited successfully before submission. They also passed 6,144 full-budget and 3,072 normal BPE stress callbacks per run. The initial tail spike remains visible. No timing guard was relaxed. The benchmark used the job environment with `--require-backend --replay-stdin` and the writer fixture on standard input. The CPU benchmark loaded the pinned tokenizer offline without running model inference.

remote_benchmark_1.log（归档引用） · remote_benchmark_2.log（归档引用） · remote_benchmark_3.log（归档引用） · benchmark_status.log（归档引用） · local_tokenizer.json（归档引用）

## File inventory

Paths below are relative to [wave18_candidate](wave18_candidate/). changes.json（归档引用） compares release and test hashes against the previous v4 receipt. The archived `roundtrip_v3.py` remains local and is excluded from the payload. Frozen artifacts and prior release and run directories were left intact.

- Modified production files and dispatch scripts (24) include `bounded.py`, `cross_paradigm_align.py`, `declarative.py`, `english_edit.py`, `event_sim_wire.py`, `fidelity.py`, `ledger_frames.py`, `model_json.py`, `open_domain.py`, `open_domain_screen.py`, `public_relation.py`, `rate_frames.py`, `request_contract.py`, `roundtrip_audit.py`, `run.py`, `sealed_projection.py`, `semantic_plans.py`, `submit.sh`, `wave11_decision.py`, `wave17_grounding.py`, `wave18_canary16.sbatch`, `wave3_hash.py`, `writer_benchmark.py`, `writer_cfg.py`.
- Modified regression tests include `test_bounded_pilot.py`, `test_open_domain_wave18v2.py`, `test_release_integrity.py`, `test_semantic_families.py`, `test_specification.py`, `test_wave18v3_writer.py`, `test_wave18v4_gate.py`, `test_wave18v4_roundtrip.py`, `test_wave18v4_wires.py`, `test_wave18v4_writer.py`.
- New tests and fixtures include `test_wave18v5_open_domain_purity.py`, `test_wave18v5_writer.py`, `fixtures/canary114647_public.json`, `fixtures/canary114647_writer.json`, `fixtures/controlled_replay.py`.
- New report at `audit/v3_vceg/v3/h100_benchmarks/WAVE18V5_OPEN_DOMAIN_PURITY_REPORT.md`.
- New evidence directory（归档引用） with file checksums（归档引用） covers `114603.log`, `SHA256SUMS`, `benchmark_status.log`, `changes.json`, `check_cpu.py`, `controls.log`, `cpu.json`, `cpu.log`, `deploy.log`, `formal.log`, `formal_probes.md`, `gate.json`, `historical_replay.json`, `local_tokenizer.json`, `monitor.log`, `pytest.exit`, `pytest.log`, `remote_benchmark_1.log`, `remote_benchmark_2.log`, `remote_benchmark_3.log`, `remote_load.log`, `remote_preflight.log`, `remote_smoke.log`, `remote_smoke.py`, `slurm_job.txt`, `submission.log`.
