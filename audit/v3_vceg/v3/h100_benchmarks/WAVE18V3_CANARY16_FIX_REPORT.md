# Wave 18-v3 canary gate and job 114556 autopsy

14 December 2026 · Asia/Shanghai · H100 · local weights · 0 CA

**Submitted, awaiting allocation.** Slurm showed **PENDING (Priority)** at 22:26:15 +08:00, 181 seconds after the first check at 22:23:14. No node was assigned. Monitoring ended at the requested cutoff. The queued job remains in place. No Qwen or TutorRL pilot, scoring job or automatic resubmission was started.

**Decision.** The local and deployment gates passed. The real-model gate remains open. There are no v3 H100 rows, finish codes, warning counts, metrics or edits to audit at this snapshot. The v2 public outputs establish several formatting defects alongside real model mistakes. They do not establish that v3 solves those tasks or that either writer now produces valid edits.


| Deployment | Verified value |
|---|---|
| Release SHA-256（归档引用） | `d715fd6b1aa781a82411d5e67df29100848a8c0c7378214bfcfdf4b1d537acde` |
| Code fingerprint | `dfa9903771d54092cc1e93463595f1e067fdbba47bd34d0488303fdc9625f797` |
| Remote release | `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-releases/d715fd6b1aa781a82411d5e67df29100848a8c0c7378214bfcfdf4b1d537acde/` |
| Run | `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-runs/d715fd6b1aa781a82411d5e67df29100848a8c0c7378214bfcfdf4b1d537acde/canary16/` |
| Submission（归档引用） and polls（归档引用） | Only `114603` · `w18v3-canary16` · 00:15:00 · one H100 80 GB · Qwen2.5-7B-Instruct · 8 scaffolding and 8 pedagogy assignments |
| Local release gate | 1,179 tests and 111 subtests passed, 8/8 named refusals plus row 590, 28/28 formal probes, byte-equivalent warm replays |

## 114556 on H100

The Slurm and model observations（归档引用） confirm `COMPLETED 0:0` in 05:23 on 14 December 2026. The 16 row timers sum to 188.35 seconds. Model loading, file checks and other job overhead are outside those timers. The release was `0150208e71c44a8217144564c0a6240e583656458e8d9d562b9c59338fa037df`.


**Observed outcome.** All 16 committed. None admitted. Neither arm changed a draft. The recorded causes were 14 `malformed_encoding`, one `unbound_symbol` and one `unsupported_constraint`. F3 attempted one audit, rejected it and skipped 15. The production order was Python generation, spec generation, lowering, Wire 1 validation, blind back-question, judge, F3 vetoes, Python compilation, paired alignment, then the editor. The independent baseline ran first on the original draft.

**How to read the ledger.** Counts are generated tokens. The old engine did not persist finish codes. A star marks hitting the ceiling, not an observed EOS code. Nine capped specs retokenize to 320 and 717 to 319 with an open display. The six shorter specs all have a boxed result and retokenize to one below their recorded count, consistent with EOS. The evidence gives **10/16 at 320**, correcting the initial estimate of eleven. The same count convention applies to Python and judge. Each `{}` consumed two tokens and failed with “expected structured slots”. “Alias” means the sandbox rejected an uncomputed or constant step. All Python diagnostics here come from separate local execution of the recorded text through the original interpreter. No generated code was passed to Python exec.

**On every one of the 16 rows**, paired alignment, paired perturbations, decision validation, VCEG template selection and VCEG writer were never reached. Every dash in the F3 column means both back and judge were skipped. Every r cell is exactly one general-model call at cap 256, `JSONDecodeError` → `malformed_patch`, rank zero and the original draft restored. There were no attempts in the VCEG edit ledgers.

| Assignment | Math spec and endpoint | Lower and first original failure | Python and independent diagnosis | F3 back / judge | r tokens |

### What replay changes

**368.** The blind reply was “What quantity does the remaining_fund represent in terms of units and context?” The six literal booleans were true. A blank line and `Explanation:` followed the object, ending at the Unit bullet. The decoder failed at line 10 column 1, character 114. The strict new decoder recovers the vote. The existing structural check independently rejects the missing owner. The lowerer used `p0*p2 + p3 - p1*p2` instead of the Python program's `p0 + p1*p2 - p3*p2`. Calling alignment in isolation also rejects the 907 versus 10 discrepancy before perturbation. A positive judge cannot establish validity.

**754.** The outer prose was the first failure. Once the object is visible the unsupported constant is caught. The public occurrence for two-thirds is p5. No value was substituted or replaced by the parser. Replaying all old outputs yields twelve malformed empty objects, one unbound input, two unsupported constraints and one F3 projection veto. Admissions stay at zero.

**Wire 2.** Fifteen programs were syntactically complete. Two passed the exact sandbox. The other first failures split into eight uncomputed or constant steps, two nonstructural literals, one trace value, one trace dependency, one step count and one truncation. Thirteen programs contained 34 direct aliases, and five used floor division eight times. The two executable programs changed their exact target on all independently enumerated alternatives, 53/53 for 368 (14, 11, 14, 14) and 47/47 for 564 (17, 15, 15). These 100 single-wire evaluations cannot count toward paired verification. Sensitivity alone does not catch the unit error on 564.

The cancelled 114557 snapshot now reads **69 committed rows** via the read-only row table, with 68 malformed r patches and one policy-scope skip. The public cache contains 68 distinct Python prompts, 67 specs and 67 lowerings, including 45 empty objects, 34 specs at 320, and nine judges at 96. Six logical calls were hits. A cache row count is not a committed assignment count. These observations are supplementary, and no cancelled job was resumed.

## Mechanical causes and changes

All runtime references below are relative to [wave18_candidate](wave18_candidate/). The v2 ledger（归档引用） gives the exact system and user strings, including every full derivation and code listing. Each public request had one system and one user turn. Both used the tokenizer chat template with generation prompt enabled and thinking disabled. Each line break below represents a literal newline.

```text
<|im_start|>system
{instruction}<|im_end|>
<|im_start|>user
{canonical user body}<|im_end|>
<|im_start|>assistant
```

The old lower system message was exactly

```text
OPEN_LOWER. Lower this public specification to ONE JSON object only. Exact format
{"target_entity":"apples","target_unit":"apples","target_role":"remaining","equations":["sold_apples = p0 * p1","remaining_apples = p2 - sold_apples"],"requested":"remaining_apples","constraints":[]}
Use one named equation for each intermediate calculation and one for the requested
result, in dependency order. Choose descriptive ASCII snake_case names including the
owner, role and unit. Each RHS uses ONLY previous names, listed occurrence IDs, + - * /
and parentheses. Keep percentage points as pN / 100. Do NOT substitute given values.
The only literals allowed are justified structural constants 0,1,2,7,10,12,24,60,100,1000.
Use constraints only for necessary bounds like "balance >= 0". The last LHS is requested.
Preserve every premise, signed comparison, domain and unit. Return {} if uncertain.
```

**Lowering.** The user message was the compact, sorted JSON serialization of parameters, problem and specification. There was no assistant prefill, grammar callback, stop string or automatic truncation of the prompt. Greedy generation had a 480-token ceiling. Both model configurations list EOS IDs 151645 and 151643. The pinned tokenizer encodes `{}` as 6257 and `{}<|im_end|>` as 6257, 151645. Every lower count is its retokenized length plus one. The instruction explicitly offered a cheap empty response that fails the required six-field schema. All six shorter specs and six capped specs triggered it. The data rule out the output ceiling as the cause of these two-token replies. They cannot isolate the model's internal reason for choosing the fallback.

[open_domain.py](wave18_candidate/open_domain.py) removes the empty-object instruction, gives a complete unrelated example, specifies occurrence mapping even when the spec used numbers, keeps every subgoal connected and names explicit abstention for underdetermined or unrepresentable problems. Empty objects are still rejected. No generated equation was repaired. The lower cap stays 480.

**Math specification.** The old role requested a short symbolic specification but elicited worked numerical LaTeX. [open_domain.py](wave18_candidate/open_domain.py) asks for a compact ASCII target, occurrence map and unevaluated equations with a worked format example. The ceiling rises from 320 to 640. The old stage consumed 4,891 generated tokens and about 73.9 seconds. At the old median throughput, 320 extra tokens on all 16 could cost roughly 77 seconds. This is a sensitivity estimate for one stage. Full-panel throughput is unmeasured. The existing 840-second canary and 3,000-second pilot soft limits, resume behavior and aggregate public budget are unchanged.

**F3 and model JSON.** [roundtrip_audit.py](wave18_candidate/roundtrip_audit.py) asks for a natural question about the encoded quantity, prohibits meta-questions and requires independent boolean decisions without commentary. Back remains plain text with a 96-token ceiling. Judge rises from 96 to 160. Decoding actually occurs in [open_domain.py](wave18_candidate/open_domain.py). [model_json.py](wave18_candidate/model_json.py) uses an anchored JSON decoder, an optional known lead-in, one complete optional fence and restricted prose outside it. It rejects duplicate keys at any depth, nonfinite values including overflow, invalid escapes, lone surrogates, malformed or extra containers, dangling fences, JSON comments, standalone scalar continuations and explicit conflicting boolean footers. It never searches for a later good substring. Braces and escapes inside strings pass through the JSON decoder intact. Unknown wrappers fail closed.

The same decoder serves [pilot128.py](wave18_candidate/pilot128.py) for both writers, [controls.py](wave18_candidate/controls.py) for baseline model objects, [port_grammar.py](wave18_candidate/port_grammar.py) for local legacy edits and [wave9_compiler.py](wave18_candidate/wave9_compiler.py) for the controlled compiler. Legacy local generation in [port.py](wave18_candidate/port.py) keeps the suffix visible instead of stopping at the next fence, and allows 256 tokens for current rewrites, up from 144. The active model transports no longer strip JSONC comments or apply the legacy TeX escape repair. The uncalled historical utilities, strict remote API transport, manifest, SQLite, telemetry, dataset and evaluator readers do not accept conversational wrappers. The pilot uses no remote API.

**Equal writer opportunity.** The 114556 call log stores a SHA-256 of the stripped visible text, model, prompt hash, counts, exception and timing. It contains no raw writer response. Neither public cache nor stdout contains one. All calls finished below 256 tokens, so a cap increase alone cannot explain or fix those failures. Both arms use [bounded.py](wave18_candidate/bounded.py) and the same one-call greedy [LocalWriter](wave18_candidate/pilot128.py). The new prompt requests compact single-line JSON, plain text, exact IDs, full hashes, target links and the existing 160-character total. Both ceilings are now 384 with 4,096 input tokens. A two-patch 153-character formatting stress example with real hashes can exceed 256. The actual scope and replacement budgets are unchanged. Decoded control characters, including accidental TeX escapes, now fail explicitly. Both writers retain the raw and visible replies and finish code in private row telemetry, never in the public cache.

The baseline still sees only its own visible problem, history and draft moves. A valid empty patch is an abstention. VCEG separately requires every ordered move and exact allowed text. A template, a redundant writer proposal, a verified writer release and an unchanged draft are distinct outcomes. Every accepted VCEG candidate still goes through the audit, chain, work-left, text and receipt checks. On 114556 no VCEG writer was invoked, so the pre-release positive writer regression uses a synthetic envelope around a verified test proposal.

**Recovery protocol.** All 16 old writer prompt hashes were reproduced using the public histories with the final teacher turn excluded and the original drafts. [forensic_writer.py](wave18_candidate/forensic_writer.py) is enabled only by the canary invocation in [launch.sh](wave18_candidate/launch.sh). After all 16 paired rows and costs have been committed, it uses any remaining slice time to regenerate the old 256-token calls on those same inputs. These additional diagnostic calls have a separate ledger and cannot affect either arm, the cache or selection. Only exact old prompt hash, response hash and token-count matches count as recovered visible bytes. Leading or trailing whitespace discarded by v2 cannot be authenticated. There is no second Slurm submission.

**Python.** [open_python_wire.py](wave18_candidate/open_python_wire.py) specifies one computed assignment per trace step, exact direct dependencies, variable-valued step fields, terminal discipline and the common rational operators. It prohibits aliases, hardcoded values, floor or modulo shortcuts and approximation of true remainder problems. [open_domain.py](wave18_candidate/open_domain.py) raises the ceiling from 768 to 896. The interpreter still evaluates whitelisted ASTs with exact Fraction arithmetic, resource bounds and the existing dependency proofs. No code execution fallback, trace synthesis or rewriting of floor division was added.

**Greedy generation.** The general checkpoint defaults to sampling with temperature 0.7, top-p 0.8 and top-k 20. The old call overrode only the sampling flag, triggering 69 matching stderr lines. [run.py](wave18_candidate/run.py) sets the neutral Transformers defaults 1.0, 1.0 and 50 on greedy calls with one beam and sampling disabled. It retains the checkpoint repetition penalty and EOS list. No warning filter or seed change was introduced. EOS is recorded before removing padding. [public_cache.py](wave18_candidate/public_cache.py) reports cold finishes and labels hits as cache reads without changing stored commitments or the deterministic formal core.

## Soundness and verification

The Python request is constructed first from the stem and numbered occurrences alone. Neither peer response, private turn, reference solution nor writer output enters it. Spec sees only the public problem and occurrences, lower sees those plus spec, and blind back sees exactly equations and requested. F3 still requires exactly six literal true values as well as every structural and operation veto. No solver, domain or proof criteria changed. [cross_paradigm_align.py](wave18_candidate/cross_paradigm_align.py) still requires exact actual equality and uniqueness, at least three distinct sensitive feasible single-occurrence changes, coverage of dependencies, symbolic equality and symmetric poles. [open_decision.py](wave18_candidate/open_decision.py) still excludes terminal outputs, requires proper ancestors on every route and honors the causal intervention and residual-work gates. No archive, scheduler coordinator or earlier release was modified. A lack of formal support for some questions remains an abstention. No methodological change was used to raise coverage.

| Local evidence | Verified result |
|---|---|
| Gate（归档引用） and full suite（归档引用） | 1,179 passed, 111 subtests passed, zero failures in 74.27 seconds. The pre-existing test digests match the prior release. The first attempt（归档引用） had one new mock missing input_tokens. Repairing that mock gave 40/40 focused transport passes before the full rerun. |
| CPU integration（归档引用） | 12/12 authored positives admitted and edited with both proposal sources exercised, 48 paired perturbations, no automated audit findings, five hits per warm record and none cold. All 12 canonical core and receipt pairs byte-identical. |
| [Real v2 replay](wave18_candidate/test_wave18v3_lower.py) | 16/16 byte-equal cold/warm formal records, 50/50 cached public generations replayed, zero admissions. Byte equality refers to deterministic records, excluding wall time and hit flags. |
| [Falsifiers](wave18_candidate/test_open_domain_wave18v2.py) | 8/8 denials, plus the separate row 590 positive occurrence test. MTB 194 and 226 ordered comparison, 31 spending sign, 653 unit, 838 entity or slot, 903 duplicated stock. LT 9495 domain and 5734 unsupported constraint. Row 590 retained 50 with independent sensitive changes to all four occurrences. |
| Sealed formal rerun（归档引用） | 28/28 rejected, zero false admissions on those named probes, 128 representation checks, sealed archive digest `391d9f358eda18b9a7e9761bbbab4fa8d5c319919d420482b71249720fd5783a`. The V2 replay report was redirected to new evidence. |
| Pinned replay（归档引用） | All 30 records match the previous replay except for the top-level code fingerprint. 26 archived chains, four controls and 14 integrated edits. |
| [New tests](wave18_candidate/test_wave18v3_transport.py) | Additional [Python](wave18_candidate/test_wave18v3_python.py), [lower](wave18_candidate/test_wave18v3_lower.py) and [writer](wave18_candidate/test_wave18v3_writer.py) tests together with the transport tests add 114 pre-release cases. |

The local interpreter was `<REPO_ROOT>/audit/v3_vceg/v3/.venv/bin/python`. The gate（归档引用） records the command, environment, digests and exit code. The deployment workflow used [wave3_hash.py](wave18_candidate/wave3_hash.py) to include both new runtime modules in the allowlist, the unchanged release publisher, [submit.sh](wave18_candidate/submit.sh) for the queue and single-submit guard, and [wave18_canary16.sbatch](wave18_candidate/wave18_canary16.sbatch) for the new name. Both remote paths were unused before publication. The deployment log（归档引用） and independent remote check（归档引用） show the manifest and 98 files verified. The remote CPU smoke used synthetic responses with real verification and both sealed input panels read-only. No full pilot was launched.

## Remaining evidence and limits

The v2 r writer is the one missing raw-output source. I checked the row payloads, public cache, stdout, summary and inference record. The 16 prompt and response digests and exact token counts can be audited, but **zero of the 16 original writer texts were retained**. No verbatim old response or specific escape, fence or prose explanation can be claimed yet. The recovery checker（归档引用） requires all 16 canary keys in order and matching old hashes and input/output counts, then verifies the original decode failure and tests the new parser and patch path. It has no input yet. The pre-release writer tests use real drafts, hashes and telemetry with explicitly synthetic output envelopes. The only observed real 114556 wrapper recoveries were lower 754 and judge 368.

The release gate tested mechanical behavior, preservation of rejection paths and deterministic offline replay. H100 completion, paired acceptance, edit quality, fairness on new real model outputs and end-to-end runtime still require the submitted canary. The 16 examples now serve as development diagnostics. No scientific redesign was required for the changes made. Remainder formalization, ambiguity in the problem text and incorrect choices of occurrences have no parser-level remedy. They remain subject to the existing vetoes.

### Changed files

The SHA256SUMS comparison against 0150208e found 17 runtime entries added or changed and none removed. All paths below are in `wave18_candidate/`.

- Public prompts, generation and cache — `open_domain.py`, `open_python_wire.py`, `roundtrip_audit.py`, `run.py`, `public_cache.py`.
- Parsing and editing — `model_json.py`, `bounded.py`, `controls.py`, `pilot128.py`, `port.py`, `port_grammar.py`, `wave9_compiler.py`.
- Recovery and release — `forensic_writer.py`, `wave3_hash.py`, `launch.sh`, `submit.sh`, `wave18_canary16.sbatch`.
- Local-only fixtures and evidence — `fixtures/canary114556.json`, `test_wave18v3_lower.py`, `test_wave18v3_python.py`, `test_wave18v3_transport.py`, `test_wave18v3_writer.py`, `replay_mtb_results.json`, and the new build evidence directory（归档引用）.

