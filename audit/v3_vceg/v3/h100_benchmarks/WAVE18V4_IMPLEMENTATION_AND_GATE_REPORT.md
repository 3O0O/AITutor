# Wave 18-v4 implementation and pre-pilot gate

**Development only • 15 December 2026 • Asia/Shanghai**

The fixed canary covers eight scaffolding assignments (including hard) and eight pedagogy assignments in their original order. Both 128-row pilot jobs and scoring remain on hold. Only the Qwen canary is authorized. The comparison funds one learned writer opportunity per arm. VCEG separately pays for its verification and can select an independently verified template.

The final evidence directory（归档引用） contains the run manifest, gate and control logs, local and remote timing, CPU and archive check scripts, scheduler records and output digests. Diagnostic files for the unsubmitted build are kept in the preflight directory（归档引用）.

## Scope and implementation

All source paths below are relative to [wave18_candidate](wave18_candidate/). The [design memo](WAVE18V4_RETRIEVAL_AND_DESIGN_MEMO.md) identifies the supporting work and the §5 witnesses.

| Files | Change |
|---|---|
| `writer_cfg.py`, `writer_benchmark.py`, `port_grammar.py`, `run.py` | D1–D3. Decode byte-complete tokenizer pieces once, exclude unsafe or partial UTF-8, use character-cost buckets and cached device indices, then specialize fixed paths to the actual moves. The live greedy callback advances with one token. A conservative ASCII suffix witness reserves the remaining syntax and EOS. Root completion admits only the tokenizer EOS. The reverse question has its own length and delimiter path. |
| `bounded.py`, `controls.py`, `pilot128.py` | One schema illustration and prose abstention, identical greedy general model, seed 42, one beam, one call, 4,096 input and 384 output including EOS for both writers. Zero to two ordered unique ID/hash pairs, literal singleton target link and 160 combined characters including the inter-patch space. No escapes or partial acceptance. Recheck raw completion, actual termination, segmentation, visibility and unchanged spans. VCEG retains licensed text and full move coverage after decoding. Log arms, template selection, digests and physical versus logical costs separately. |
| `open_python_wire.py`, `cross_paradigm_align.py` | B1–B4. The v4 parser validates the entire scalar-return function, slices the raw definitions backwards before compaction, propagates immutable aliases and records raw spans, ordered uses and representative edges. Host computation and symbolic replay share the graph. The compiler never runs generated code. Copies, constants, the target, noncausal operations and ambiguous matches cannot supply a shared open decision. |
| `open_domain_screen.py`, `public_relation.py`, `affine_system.py`, `open_domain.py` | A1–A6. An immutable ledger carries code point and UTF-8 offsets, kind, scale, role evidence and distinct IDs. Escaped inline coordinates invert byte-for-byte. Python runs first. Only lexical public data and schema definitions are shared. The checker separately recognizes a bounded set of public relations, with no row-ID or answer lookup. A shorthand needs a unique local role and consistent value. An explicit ID is never corrected. Triangular equations remain the fast path. Explicit integer or rational unknowns select affine elimination with left inverse, pivot guards, unsimplified substitution, SAT and second-answer exclusion. No learner credit comes from elimination. |
| `roundtrip_audit.py`, `sealed_projection.py`, `public_cache.py` | C1–C4. Freeze source owners, ordered comparison, dimensions, roles, spans and scope before generation. Serialize only candidate declarations, canonicalized live relations, constraints and projection. A missing slot stays missing. A controlled inverse checks the projection only. Source algebra, structural checks, operation checks and the six-boolean judge each retain veto power. Validate 4–512 code points before one final question mark, physical EOS within 96 tokens, raw equality and token evidence on cache hits. Bind the policy digest in cache keys and inference provenance. |
| `wave3_hash.py`, `launch.sh`, `submit.sh`, `wave18_canary16.sbatch` | Allowlisted runtime, duplicate guard, 15 minutes, one H100. Removed the 114556 forensic launch and excluded its implementation from the bundle. No pilot submission or coordinator changes. |
| `open_domain_v3.py`, `legacy_writer_v3.py`, `roundtrip_v3.py`, `replay_mtb.py`, `replay_mtb_results.json`, `fixtures/canary114603_public.json` | Separate historical parsing and pinned replay. The fixture contains only the archived public stages and stems. The historical replay supports an explicit pinned tokenizer path. All 30 row records were unchanged, with a new code digest. |
| `test_wave18v4_gate.py`, `test_wave18v4_writer.py`, `test_wave18v4_wires.py`, `test_wave18v4_roundtrip.py` | New transport, latency, source, semantic, replay, routing, noninterference, solver and integration regressions. |
| `test_bounded_pilot.py`, `test_open_domain_wave18v2.py`, `test_open_pilot.py`, `test_open_python_wire.py`, `test_specification.py`, `test_wave18v3_lower.py`, `test_wave18v3_python.py`, `test_wave18v3_writer.py` | Explicit historical imports and test fixtures, raw writer double and closed inventory with replay-only files excluded from deployment. |

**Proof boundary.** These are rational, single-answer certificates over recognized public constructions. The source recognizer is rule-based and can miss valid paraphrases. Agreement between two models is insufficient. The checker requires the same dependencies and exact rational functions, total definedness on the independent universe, no extra source-domain restrictions and at least three distinct feasible, sensitive one-coordinate interventions covering the free inputs. An unsupported premise, unknown proof, unlicensed schedule, ambiguous sufficiency, Euclidean remainder or whole-count optimization fails closed. The funded reading of 368 assumes the trip was paid from the stated fund. This is a development interpretation. A general English equivalence theorem and learning gains are outside the evidence.

## Verification

**Full local suite（归档引用） — 1,361 passed, 111 subtests passed, 0 failures in 85.59 seconds.** Ran the v3 virtual environment's Python with `-B -m pytest -q -c audit/v3_vceg/v3/pytest.ini audit/v3_vceg/v3` from the workspace root, disabling pytest cache writes. The gate receipt（归档引用） records the test and code digests.

- Both archived SQLite integrity checks（归档引用） for 114603 returned `ok`. Verified all 16 row checksums and resume fingerprints, 16 baseline prompt hashes, and all 62 public prompt hashes, response digests and token counts against the archived records, plus the memo's six artifact hashes. The v3 reader reproduced 16/16 original causes. All 16 saved baseline writer attempts fail the v4 recognizer. No archived text was repaired or fed to the live models.
- The focused suite（归档引用） passed 185 tests. The full suite includes 182 new v4 tests. The two LT controls and the 55-pair replay are also in the focused selection. Routing retained all 128 keys. No caller-provided dialogue, draft, reference, row ID or peer solution enters the public formalization calls. The actual blind prompt bytes and cache key stayed identical under the stem, owner, dialogue, draft, reference and peer sentinel tests. The stale source and changed candidate owner were vetoed.
- The CPU ledger（归档引用） records matching cold and warm bytes on 12/12 paired positive pilot mocks, five hits per warm run, and separately on all five clean math witnesses. The terminal-alias control admitted the arithmetic with no edit. Tampered stage replay and transport evidence both rolled back. All measurements here use authored CPU replies. Live canary outcomes are reported separately.
- **8/8 adversarial controls denied.** Both valid open wires returned the same wrong quantity on MTB 194, 226, 31, 653, 838 and 903. Each passed the six-true judge but failed the independent operation test for direction, cash sign, time conversion, hidden part or repeated stock. LT 9495 retained `domain` and LT 5734 retained `unsupported_constraint` on controlled dispatch. Row 590 verified 50 students, changing to 60, 100, 100 and 60 on the respective 25%, 1/6, $5 and $60 trials. The infeasible 2/3 and corrupted bindings failed.
- **28/28 sealed formal probes denied** in the separate formal replay（归档引用）. The 685-file archive digest remained `391d9f358eda18b9a7e9761bbbab4fa8d5c319919d420482b71249720fd5783a`. Its separate action audit retained 3/28 historical matched decisions. The old report was left in place.

### Paired oracle

The 12 re-expressed negatives used well-formed declarations, scalar programs and a unanimous mock judge. These are independent semantic tests in addition to the untouched archived replay. For unsupported domains the explicit source veto is recorded separately from the first surfaced F3 error.

| 114603 key | Evidence that still blocks admission |
|---|---|
| 831 | Quarts and hours reversed. The projected 19 conflicts with the source and peer value of 33. |
| 687 | Equal whole shares and remainder require an unsupported Euclidean primitive. The reversed rational zero and floor program both fail. |
| 234 | Whole-shower maximum needs a quotient valid on nondivisible trials. The proposed divisors have the wrong roles. |
| 359 | Elapsed minutes in place of joining racers break the required dependency set. |
| 135 | Returning single students instead of couples yields 120 versus 60. |
| 754 | The bad program reads calendar p8 instead of attendance p7. The extra hardcoded multiplier also lacks provenance. |
| 745 | No licensed weeks per month. The absence cannot be omitted. |
| 126 | Sufficiency does not uniquely determine the starting stock. The original lower was unavailable. |
| 235 | The probability partition and the five-candy event lack a supported proof. |
| 416 | Adding prior use to the allowance gives 42 instead of 8. |
| 610 | The literal series and the invented total constraint fail independently. |
| 717 | Equal-valued week and consumption occurrences exchanged. Symbolic identity fails even with the same swap in both wires. |

**Clean witnesses admitted 5/5.** 722 gave 100, 368 gave 10, 721 gave 24, 564 gave 9,240 and affine 754 gave 60. The last uses the attendance tuple (60, 30, 20). Independent changes to p2 = 1/3, p5 = 1/2 and p7 = 22 gave 90, 80 and 66. The solver supplies no pedagogical cut. A new valid 754 is distinct from recovering its historical wrong program.

## Writer latency and transport

The Qwen2.5-7B-Instruct tokenizer JSON SHA-256 is `c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539`. Both machines used 152,064 model logits, 151,665 tokenizer IDs and 146,212 prefiltered pieces. Padded logits, special tokens and incomplete Unicode are excluded. The benchmarks measure host callback time, excluding model inference. Initialization measures the token-class tables after loading the tokenizer.

| Real tokenizer, milliseconds | Table init | Steps | Median | p95 | p99 | Max | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Local（归档引用）, full budget | 280.016166 | 384 | 0.0080835 | 0.032208 | 0.069083 | 0.425708 | 5.025337 |
| CLUSTER（归档引用）, full budget | 1359.812431 | 384 | 0.034156 | 0.136267 | 0.206897 | 2.619304 | 21.197537 |
| Local, normal BPE | — | 192 | 0.009104 | 0.029542 | 0.050000 | 0.060500 | 2.073581 |
| CLUSTER, normal BPE | — | 192 | 0.035840 | 0.106534 | 0.183903 | 0.193885 | 8.200034 |
| CLUSTER, installed Transformers CPU logits mask | — | 204 | 0.235897 | 0.867501 | 1.202283 | 12.429092 | 93.479460 |

A separate local check（归档引用） exercised all 16 real archived move lists with new synthetic replacement text. Their writer prompts used 497–949 tokens. All 16 legal BPE paths consumed 163–176 tokens including EOS and ended with no other token allowed.

The full-budget path uses valid individual character tokens for a two-patch object and forced EOS. A separate normal BPE run uses the tokenizer's own encoding. The backend check exercises the actual Transformers 4.51.3 processor for two patches, abstention and a reverse question. An additional 16 runs of each writer path gave 6,144 and 3,072 callbacks. CLUSTER maxima were 2.874857 and 0.316326 ms. The reverse 96-step path took 0.874430 ms in total on CLUSTER.

The first preflight build `a2eb6a35219af7c29ff67fae3f3767c9c0806ec3076e96149f4b13688aa335dc` was installed but never submitted. A repeat profile（归档引用） isolated a generation-2 Python garbage collection during a 93.1851 ms callback. The final version defers cyclic collection for one bounded decode, restores the prior state even on errors and fetches only the latest ID on the live sequential tensor path. Both real-tokenizer checks now enforce p99 below 5 ms and max below 25 ms across normal and stress paths. The 384-step ceiling is 500 ms overall, median below 1 ms, with table setup under 10 s. No vocabulary sweep runs in the per-token path.

## Isolated deployment

- **Release SHA-256** `7525b3c33981c1f9e03725228d7af145d34cbf6ff9247040ba1d7c8b560eefb9` is the digest of SHA256SUMS（归档引用）. Remote verification（归档引用） passed all 103 of 103 files, plus the manifest before and after atomic installation. The release code digest is `60241b85ca6e8ca6d972170a84e22361dba4666c61a52a4f2eae71e35a225d2d`.
- Release directory `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-releases/7525b3c33981c1f9e03725228d7af145d34cbf6ff9247040ba1d7c8b560eefb9/`
- Run directory `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-runs/7525b3c33981c1f9e03725228d7af145d34cbf6ff9247040ba1d7c8b560eefb9/canary16/`
- Remote CPU smoke（归档引用） ran with Linux `.venv/bin/python` 3.10.12. Both sealed direct caches passed digest and SQLite integrity checks. Each supplied 128 immutable records, 128 open routes, 128 exact tag inverses and the fixed 8+8 selection. The released compiler also passed a controlled proof and synthetic paired scalar/typed execution, receipt validation and cold/warm equality on a temporary cache. Real tokenizer and backend checks ran offline using the job environment `.venv-vllm/bin/python`.
- Submission log（归档引用） records the empty queue and single submission at 00:08:13 +08:00. Job **114647**, `w18v4-canary16`, 15:00 wall limit, 840 s internal deadline, 1× NVIDIA H100 80GB HBM3, Qwen2.5-7B-Instruct draft/general writer and the existing math specification checkpoint. 0 CA and zero paid API calls. No recovery replay, scoring job, full Qwen pilot or TutorRL pilot was dispatched.


## Scheduler observation

> 公开版省略逐项记录。

