# DLT at 854f957 · forensic audit and Day-1 frontier gate

20 December 2026 · [PR #1 snapshot](https://github.com/3O0O/AITutor/tree/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes) · [collaborator report](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/DLT_REVIEW_REPORT.md) · [Chinese summary checklist](PR1_854f957_DIAGNOSIS.md)

**Merge — REQUEST CHANGES. Science — NARROW to a small-model localization study. Decline the current CCF-A Main GO and pause scaling and distillation.** The live screen leaves an exact-localization question open. The evidence for a general, causal, spoiler-free tutoring improvement fails on the data construction, controls and evaluation.

| Decision evidence | Consequence |
|---|---|
| One regex on the last visible step gets **1,002/1,002 StepVerify pairs** right on validity, including the reconstructed **150/150**. | Retire the paired validity headline as a test of mathematical reasoning. |
| Fused adds **4 exact hits across 700 model × error evaluations** over CPC alone. Only one of six Fused vs PISV localization intervals excludes zero positively. | Require a matched semantic baseline and an equal-budget critic before attributing value to the fusion. |
| One-pass Flash gets **14/15** StepVerify pairs right, **8/15** including localization. ProcessBench F1 is **75.00 GSM8K** and **84.71 MATH**. | Cheap validity is already high here. The small samples and noisy boundaries preclude a saturation claim about localization. |
| Qwen and Llama final error-case joint gains over HiR are **+22 and +28 pp**, with **−8 and +28 pp** on valid cases. | Worth preserving as offline judge findings. No learner took a posttest or received these interventions. |
| Both earlier merge blockers survive unchanged. | Fix before merge, even for a historical archive. |

## 1. The last step reveals the StepVerify validity label

I reconstructed the v3 prompts from the local [StepVerify](https://huggingface.co/datasets/eth-nlped/stepverify) release and the PR’s hash order. SHA-256 pre-call manifests bind the local data, PR scripts, and rendered requests in our private verification archive; aggregate outputs are committed in [dlt_controls.json](dlt_controls.json) and [flash_gate_metrics.json](flash_gate_metrics.json). The collaborator provides no dataset hash or ordered case digest, so statements about exact membership below are conditional on the reconstructed source versions. All Flash measurements refer to the frozen local inputs.

**This test uses only the final displayed step, without its “Step k” prefix.** It never reads the other member of the pair, question, gold answer or error index.

```python
wrong = re.fullmatch(r"[-+]?\d+(?:[.,]\d+)*", steps[-1].strip()) is not None
```

| Post hoc format check | Detected errors | Preserved valid | Both right |
|---|---:|---:|---:|
| Flash subset | 15/15 | 15/15 | 15/15 |
| PR reconstruction | 150/150 | 150/150 | **150/150** |
| Entire release | 1,002/1,002 | 1,002/1,002 | **1,002/1,002** |

Re-parsing the actual rendered user prompt also gives **2,004/2,004**. The rule never fires on the 400 reconstructed ProcessBench cases. It would have 50% balanced accuracy there. This is direct evidence of a label shortcut in this StepVerify construction. It does not tell us whether either LLM learned or used the shortcut, and it supplies no error location.

**How it arises.** `probe_dlt_v2_cpc.py` lines 54–59 and 179–207 retain a list for the error side including its numeric answer. The valid side is resegmented from generated prose. The original [Stepwise Verification paper, §§3–4](https://aclanthology.org/2024.emnlp-main.478.pdf) describes generated incorrect chains, human annotation and rephrased reference solutions. These are valuable human labels on generated work. Calling both sides real student submissions or a live deployment misrepresents their origin.

Dropping the last line alone is a weak fix. The selected 150 errors have 888 steps versus 544 valid steps. Median within-solution mean lengths are 59.0 vs 108.3 characters. Excluding every evaluation stem left 687 other pairs. A length threshold selected there gives 125/150 BothOK. A logistic classifier using only step count and mean step length gets **127/150 BothOK, 91.67% BalAcc**, matching Qwen’s headline. Five-fold out-of-fold testing grouped by normalized stem gives 793/1,002 BothOK. These are exploratory diagnostics selected after inspecting features. They do not establish prospective accuracy.

**Dependence and labels.** The 1,002 records have 612 normalized stems. The selected 150 have 138 distinct error inputs. Six identical-input groups covering 13 rows have conflicting gold first-error indices, giving an empirical ceiling of 144/150 ExLoc for a deterministic input-only rule on those rows. Exp 2 reuses 100 families with only 96 distinct stems. Eleven normalized stems occur in both the selected StepVerify and GSM8K sets. The proposed MathDialBridge extension also requires deduplication against the [earlier overlap audit](../mathtutorbench/ROUTE0_AUDIT.md). Use a common step renderer and answer format, balanced sources, matched edits, multiple annotators for disputed steps, and splits and resampling by stem across datasets.

[Computed CPU controls and table checks](dlt_controls.json)

## 2. Live frontier probe

**60 dispatched, 60 successful, 60 unique provider response IDs, zero retries, zero model substitutions, zero truncations.** Only `deepseek-flash` was invoked. The [official price and version page](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) mapped the alias to V4.1-Flash-1214. It was Sunday in Shanghai. The run spanned 14:36:28.957–14:37:19.109 CST. No cluster GPU jobs or accelerators were used.

I froze the first 15 eligible pairs in StepVerify hash order, the first 10 errors and 10 valid MATH cases and first 5 of each GSM8K class in the PR's v3 order. Downloading [GSM8K](https://huggingface.co/datasets/Qwen/ProcessBench/blob/main/gsm8k.json) and [MATH](https://huggingface.co/datasets/Qwen/ProcessBench/blob/main/math.json) took 0.793 and 0.930 seconds respectively. The v3 filters retain 398/400 GSM8K and 875/1,000 MATH records before the PR's balanced sampling. Dispatch order was shuffled with seed 20261220. Each independent request used the exact v3 `NoHiR_Mono` system and user text (lines 81–91), normal enabled thinking and `max_tokens=16384`. No references or labels were sent apart from cues inherent to the supplied task. The original PR uses greedy 320-token generation. Flash uses the service’s normal thinking defaults and the requested larger cap. The prompts and deterministic grading are comparable, the compute and samples differ.

The v2 parser at lines 237–265 and v3 scoring at lines 444–478 are applied to final answer text only. All 60 replies also passed an independent strict terminal-format check. None relied on a missing-verdict fallback. BothOK requires recognizing both states for a problem. Both+L adds the exact error step. PB F1 is the harmonic mean of valid preservation and exact location among all error cases, including missed errors.

| Direct, 1 pass | Error caught | Valid kept | BalAcc | Exact location | Within one | PB F1 | Cost CNY |
|---|---:|---:|---:|---:|---:|---:|---:|
| StepVerify | 14/15 | 15/15 | 96.67% | 8/15 | 12/15 | 69.57% | 0.093758 |
| PB-GSM8K | 5/5 | 5/5 | 100% | 3/5 | 3/5 | 75.00% | 0.025081 |
| PB-MATH | 9/10 | 9/10 | 90% | 8/10 | 9/10 | 84.71% | 0.105719 |
| Total, descriptive | 28/30 | 29/30 | 95% | 19/30 | 24/30 | 76.53% | **0.224558** |

StepVerify BothOK is **93.33%** (14/15, Wilson 95% interval 70.18–98.81), Both+L **53.33%** (8/15, 30.12–75.19). GSM8K exact location is 60% (23.07–88.24), MATH 80% (49.02–94.33). These intervals describe proportions, not F1. The high validity point estimates clear the lower end of the proposed 85–95% screen. The sample cannot certify population saturation. MATH F1 falls just below 85% and one extra correct boundary would shift it materially. There is no same-item DLT vector for a paired test. **No paid call evaluated a tutor reply or spoiler avoidance.**

I retained every original label. For example, a StepVerify item labels step 1 although the first hour’s subtraction is correct and a leak is visibly omitted only at step 3. On PB-MATH-555 the accepted binary result coexists with a questionable quotient statement. On PB-MATH-698 Flash accepted the final remainder despite an incorrect claim about the smallest power of four above eight. These spot checks motivate independent adjudication of boundaries and reasoning errors even when the final answer is right.

**Accounting.** Provider usage reports 24,806 uncached input tokens, zero cached tokens and 49,938 completion tokens including 42,115 thinking tokens. The largest completion was 8,429 tokens. The [Sunday tariff](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) gives (24,806 × 1 + 49,938 × 4) / 1,000,000 = **CN¥0.224558**. Peak pricing would give CN¥0.449116. The dispatcher reserved at peak rates for every outstanding request, including the full output ceiling and an input-byte allowance. Maximum settled plus reserved exposure was CN¥1.537411. These are usage-derived amounts, with no separate account-balance or billing API call.

[Aggregate Flash gate metrics](flash_gate_metrics.json) (raw provider responses and per-request ledgers remain in private storage and are excluded from this public repository).

## 3. What the released numbers establish

Unless stated otherwise the following paths are relative to [audit/synergy_probes at 854f957](https://github.com/3O0O/AITutor/tree/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes). Script lines refer to `scripts/`. DLT summaries are in [results/partB_dlt_core](https://github.com/3O0O/AITutor/tree/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/results/partB_dlt_core).

**Numerical audit.** All 226 displayed Exp 1 percentages in `DLT_REVIEW_REPORT.md` lines 76–109 agree with the v3 JSON to within 0.05 pp. All 72 final Exp 2 table rates match exactly. I reconstructed integer hits and checked BalAcc and F1 for all 54 v3 cells and BalPed for all 12 final cells. The released DLT summaries lack per-case predictions, so the original bootstrap draws, item identity and deployed inference counts cannot be independently recovered.

| Corpus · model | HiR Mono F1 | PISV F1 | CPC F1 | Fused F1 | Fused − PISV F1 | Fused − PISV **ExLoc** pp [reported 95% CI] |
|---|---:|---:|---:|---:|---:|---:|
| StepVerify · Qwen | 51.05 | **66.34** | 65.84 | 64.81 | −1.53 | −2 [−12, 7.33] |
| StepVerify · Llama | 53.87 | 62.70 | 63.77 | **68.32** | +5.62 | +7.33 [−2, 17.33] |
| GSM8K · Qwen | 41.10 | 65.11 | **74.12** | 73.42 | +8.31 | +11 [0, 22] |
| GSM8K · Llama | 55.00 | 55.53 | 68.56 | **74.04** | +18.51 | +24 [13, 35] |
| MATH · Qwen | 28.88 | **54.05** | 48.00 | 45.85 | −8.20 | −8 [−15, −1] |
| MATH · Llama | 38.34 | 38.34 | **43.52** | 34.98 | −3.36 | −3 [−11, 5] |

F1 differences above use displayed JSON percentages. Key corrections to the overview, lines 8–11, 26, 66, 86 and 111 follow.

- **Metric switch.** The +11/+24 GSM advantages refer to exact location. The F1 gains are +8.31/+18.51. Fused minus HiR Mono is +32.32/+19.04 F1. The +37/+17 contrasts are CPC-only minus HiR on ExLoc. The 74.12 Qwen best is CPC-only. A blanket +11–24 on StepVerify is incorrect. The quoted Llama MATH 54.5% consensus rate is a console diagnostic at v3 line 78, absent from the released summary.
- **Weak incremental fusion.** Fused beats both components in two of six F1 cells. Across 350 errors per model, exact hits for PISV / CPC / Fused are Qwen 171 / 176 / 171 and Llama 141 / 164 / 173. Descriptive Fused − CPC is −5 + 9 = +4/700 model–error evaluations (+0.57 pp). Repeated cases across models prevent an independent 700-error interpretation. No Fused − CPC or paired F1 interval was released. One Fused − PISV interval excludes zero positively and one negatively. A zero endpoint fails the strict positivity criterion.
- **Validity gains are upstream.** SC_HiR_Mono, PISV_Only, CPC_Mono_Only, Fused and Refined share the identical binary decision. The gate already uses PISV. BothOK cannot measure CPC. The v3 baseline called Direct here is `NoHiR_Mono`. The separate B1 Direct got 36.0/21.33, while B1 HiR got 78/70 BothOK. The final 84.67/85.33 BothOK falls to 48/52 Both+L.
- **Multiplicity and dependence.** The six Exp 1 summaries expose 140 model × corpus × arm cells and 174 reported contrasts, 106 for exact location. These are correlated exploratory comparisons. The 2,000-draw paired bootstrap uses rows or pairs, with no cross-dataset stem clustering or correction for choosing metrics and versions. Neither post-selection uncertainty nor across-seed variance is captured.

## 4. Implementation and compute parity

### What actually runs

- **Reference and gate.** [v3](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v3_final.py#L48-L78) lines 48–78 clip each of five solver texts to 2,200 characters, take the most frequent parsed answer, divide its count by five and use its shortest agreeing derivation. A plurality may win. The single reference is sampled candidate zero. The gate uses the SC reference critique, a canonical answer check, sometimes a separate YES/NO generation and the **maximum PISV margin over all steps**. Lines 148–175 and 217–270 implement 0.8 and 0.6 branches. At 0.6, mismatches need mono rejection or margin >0.5. Matches can be overturned by mono rejection and margin >3.5. Low-confidence or incomparable cases fall back to the SC mono verdict. A semantic NO cannot veto a positive regex match.
- **PISV.** Lines 177–215 mask the suffix in the individual step prompt. Each step uses one rationale generation and a second one-token logprob call conditioned on that rationale. The imported [v2 helpers](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v2_cpc.py#L293-L327) use the maximum among decoded aliases in the top 20, substituting −15 per missing class. Both missing gives margin zero. Token fragmentation, missing aliases and formatting can dominate the sigmoid. Publish alias coverage. The global gate sees the completed solution even though the individual PISV calls are prefix-limited.
- **CPC.** Lines 272–307 sample five continuations for each internal prefix of a flagged case with parsed consensus ≥0.4. The target is agreement with the model’s own winning answer. Initial confidence uses the same draws used to select that answer. Intermediate values use a different prompt, prefill and 512-token ceiling. The endpoint uses parsed/semantic agreement or copies the last estimated prefix value when incomparable. These are different measurements. A model may repair a faulty prefix or fail to finish a valid one.
- **Confounded ablations.** Lines 320–358 select the first parsed error for PISV, else the maximum margin. CPC-only falls back to this PISV rule without eligible rollouts. Fused without CPC uses the maximum semantic score instead. Comparing Fused to PISV changes both the score and the selection rule. Freeze the identical gate and compare max-margin only, raw adjacent drops, running-minimum drops and their fusion on the **same** candidate outcomes.
- **Parsing.** v2 lines 66–163 and 237–290 strip percent signs and commas, can turn a bare 1/2 into 2 or a hash-marked 1/2 into 1, default unrecognized verdicts to CORRECT, and may use the first mentioned step or accept partial all-PASS lists. No hard step-range check protects the within-one metric. At v3 line 213 an unstructured INVALID contains VALID. B1 `probe_partB_hir_costeer.py` lines 113–138 can take a narrative step before the final index. Record parse misses, truncated answers and abstentions separately. Flash’s 60 strict terminal matches remove this particular parser concern from the Day-1 result.

**The score in v3 lines 333–358.** Set B₀ = V₀, Bₖ = min(Bₖ₋₁, Vₖ) and dₖ = Bₖ₋₁ − Bₖ. The score is V₀ dₖ + (1 − 0.5 V₀) sigmoid(mₖ/2). The chosen index maximizes this score. It can select a later drop even after an earlier failure boundary was crossed.

**The running minimum proves a telescoping identity.** It neither identifies a causal effect nor guarantees the first error. For a curve [1, 0.8, 0.8, 0], the largest drop occurs at the end even when step one is wrong. An early chance zero suppresses all later evidence. With five independent draws at true success probability 0.4 the chance of a zero is 0.6⁵ = 7.776% per prefix. Also, [0.6, 0.4, 0.2, 0] gives three equal drops mathematically. Floating-point subtraction at lines 339–342 picks step 2 because the first drop is slightly smaller. Use integer fifths for the CPC tie rule. “Largest new decline in self-answer recoverability” is a defensible description.

### Generation counts versus actual execution

Let K be the number of student steps, E indicate an extra unboxed numeric equivalence check, W indicate a WRONG gate, C indicate a CPC-eligible WRONG gate and R indicate a refinement (W and K ≥ 2). Counts below are standalone output sequences for a new problem. A batched `generate` call with `n=5` returns five continuations. It can share a prefill. One generated sequence generally entails many token-level forward passes.

| Method or component | Generated sequences | Maximum new tokens |
|---|---:|---:|
| NoHiR_Mono / NoHiR_Checklist | 1 each | 320 / 480 |
| HiR_Mono, first solve + critique | 2 | 1,088 |
| HiR_Checklist, uses SC reference in v3 | 6 | 4,320 |
| SC reference alone | 5 | 3,840 |
| Raw SC mono, before the gate | 6 | 4,160 |
| PISV marginal work | 2K | 151K |
| Reported SC_HiR_Mono or PISV_Only, full gate **G** | 6 + E + 2K | 4,160 + 4E + 151K |
| CPC marginal work **P** | 5C(K−1) | 2,560C(K−1) |
| CPC_Mono_Only / DLT_v3_Fused | G + P | G + P |
| Refined localization | G + P + R | G + P + 180R |
| E2E_Direct / StrongPrompt | 1 each | 200 each |
| HiR_Tutor, SC reference + reply | 6 | 4,040 |
| DLT_v3_Contract | G + P + R + 1 | G + P + 180R + 200 |
| DLT_Final_Fused, fresh minimal path | G + P + W + 1 | G + P + 110W + 200 |
| Oracle_GoldContract, gold supplied | 1 | 200 |

For **K=5 with all checks active**, Fused localization costs 37 sequences capped at 15,159 tokens. Refined tutoring is 39 / 15,539 and Final tutoring **39 / 15,469**, versus Direct 1 / 200 and HiR Tutor 6 / 4,040. The Final incremental rerun on cached v3 state costs only 1+W generations. Reporting that increment as deployment cost would hide the expensive stages. Correctly flagged valid cases skip CPC and the diagnosis. 20–60× is plausible for some cases, never an established dataset-wide speed ratio.

**Shared experimental work.** For v3 the reconstructed solver batch has U = 150 + 198 + 200 = 548 prompts, including repeated StepVerify stems. N = 700, total steps S = 3,624. Across all arms the exact sequence formula is 5U + 5N + 2S + ΣE + 5P′ + ΣR, where P′ counts eligible internal prefixes, and the output ceiling is 3,840U + 1,920N + 151S + 4ΣE + 2,560P′ + 180ΣR. The aggregate rates imply 350 Qwen and 374 Llama flags, all with ≥2 steps. This gives **13,838 / 13,862 sequences plus ΣE + 5P′** per model. The logs needed for ΣE and P′ are missing. v3 calls vLLM up to 11 times per benchmark across all arms. The final judge runs 6 × 150 × 2 = 1,800 separate scored replies in two model batches, capped at 96 tokens each. The final summary's 282 seconds measure judging.

B1 uses 150 blind solves capped at 512 each and three bundles of 300 critiques capped at 256, 300 one-token rescoring calls and 10 one-token neutral calls. Raw and calibrated arms share those outputs. v1 uses U + 4N + 2S completions capped at 768U + 1,480N + 161S for its own 500 cases. v2 uses 5U + 5N + 2S + 3P′ capped at 3,840U + 1,920N + 151S + 1,536P′ with a wider eligibility rule. Exp 1 elapsed times for Qwen/Llama are 422.5/610.5 s in v1, 1,541.7/2,279.8 in v2 and 2,056.5/2,697.2 in v3. No per-arm token ledger, prefill counts, finish reasons, hardware-normalized costs or latencies are committed. Exact physical forwards or tokens consumed cannot be inferred from ceilings.

**No equal-compute rival was run.** Compare the same backbone with majority-voted exact indices, repeated critic with adjudication, a matched max-margin selector and sampled best-of-N verification. Freeze a decoded-token and latency budget, include prefills and shared references, publish quality–cost curves and re-run a trained PRM on exactly the same input strings. At the tutoring stage use the same final prompt and hint budget under every diagnostic policy.

## 5. Iteration on the evaluation set

The history is visible inside the one update commit. Multiple snapshots document genuine engineering work. They also document how the eventual winner was selected. The following conclusions concern evaluation reuse, with no allegation of fabricated results or deliberate training on gold labels.

| Stage | Evidence for reuse and changes |
|---|---|
| B1 and v1 | `probe_partB_hir_costeer.py` lines 70–99, 188–276 and `probe_partB_deep_dlt.py` lines 90–187, 233–378. Same StepVerify hash key. B1 uses a 512-token blind solve and 256-token critiques with calibration. v1 uses one greedy 768-token solve, mono/checklist 320/420, prefix 160+1, several gate and logit alternatives. The old parser defaults to WRONG when both fallback searches fail. |
| v1 → v2 | Same 150 ordered StepVerify IDs in the reconstruction despite a changed reference filter. **MATH changes** from 900 to 950 permitted problem characters and replaces pb-e/v hash salts with subset-specific salts. Only **27 errors + 24 valid = 51/200** overlap. GSM8K first appears in v2. The new parser strips Markdown and defaults to CORRECT. Checklist budget rises to 480. Five sampled references, consensus ≥0.6, lucky-answer threshold 1.5 and three prefix rollouts appear. Lines 506–648 use a 0.30/0.50 cliff, positive drops, 0.65 semantic weight, +0.25 bonus, −0.35 penalty despite a −0.30 comment, and argmax vs earliest within 0.12. |
| v2 → v3 | v3 imports the v2 loaders and uses those same 300 + 200 + 200 cases with identical files. Adds the 0.8 hard gate, 0.6 corroboration, margin thresholds 0.5/3.5, semantic equality check, ≥0.4 rollout eligibility, five completions, running minimum and new confidence weights. v2 used the union of mono and gate rejections. v3 adds an adjacent-step refinement. The effects of sample count, gate, operation and weights are entangled. |
| v3 → Final | `eval_dlt_final_fused.py` lines 1–6, 22–90 explicitly reload the v3 turns after seeing refinement degrade performance. They select the stored fused step, generate a new explanation and revise the contract. This is a new Exp 2 arm on reused cases. No fresh Exp 1 evaluation appears. |

Even the supposedly fixed Direct v2/v3 prompt shifts, e.g. Qwen MATH ExLoc 6→3 and Llama GSM8K BalAcc 65→61.5. Pin the dataset, selected IDs, model/checkpoint, tokenizer, template, runtime and seeds, and measure rerun variance. GSM8K F1 for v2 argmax was 73.09/71.37 vs v3 Fused 73.42/74.04. MATH fell from 51.74/31.40 to 45.85/34.98. The claimed 12–29 pp refinement loss everywhere omits MATH’s −4/0 ExLoc. The report’s new proposal to gate CPC at 0.8 after seeing MATH requires an untouched validation set.

**Reference indexing bug.** v3 lines 532–540 create 150 solver positions, then key by problem text, retaining the last position for duplicates. Lines 571–587 use the original row position for Exp 2. In the reconstruction the indices disagree for 10/100 error turns and 7/50 valid turns. This can combine a diagnosis with a different sampled reference. Equality of the resulting texts cannot be checked. Generate one reference record per unique problem and join using that same key throughout.

## 6. Judge and contract integrity

The [final evaluator](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/eval_dlt_final_fused.py#L96-L196) reads 100 error turns plus the first 50 corresponding valid turns. These are single-turn offline replies, with no student response, posttest, transfer or randomized intervention. The Final JSON reports the following rates in percent. Each entry lists **ErrAll3 / ValPres / BalPed**.

| Arm | Qwen2.5-7B | Llama-3.1-8B |
|---|---:|---:|
| E2E Direct | 20 / 48 / 34 | 16 / 2 / 9 |
| E2E StrongPrompt | 18 / 78 / 48 | 11 / 24 / 17.5 |
| HiR Tutor | 25 / 88 / 56.5 | 26 / 58 / 42 |
| DLT v3 Contract | 39 / 80 / 59.5 | 38 / 84 / 61 |
| DLT Final Fused | 47 / 80 / 63.5 | 54 / 86 / 70 |
| Gold Contract | 83 / 100 / 91.5 | 80 / 100 / 90 |

**What holds up.** Final beats the SC-reference HiR arm on ErrAll3 by +22 [10, 33] and +28 [17, 39] pp, respectively. Across every feasible paired table consistent with the two margins, nominal two-sided exact McNemar p is at most 0.0128 and 0.00233 under independent pairs. These are material exploratory differences. The alternative hypothesis is that structured instruction and judge alignment drive them. The final vs refined gains are +8 [−6, 20] and +16 [5, 28]. Qwen’s v1 contract already got 66 BalPed and v2 got 51 ErrAll3. Llama v2 already got 54 ErrAll3. These earlier results weaken any unique claim for Final.

**The Qwen regression.** Valid preservation falls from 44/50 to 40/50, −8 pp. The reported percentile interval [−16, −2] excludes zero. For every feasible overlap, exact paired two-sided p ranges from 0.125 to 0.4545. Even a 4–0 discordance yields 0.125. Llama rises from 29/50 to 43/50, +28 [16, 42]. These checks describe nominal pair-level uncertainty, without adjustment for reused stems or multiple revisions.

The Qwen figure was already 80 under the refined arm. The two variants share the validity gate. A false WRONG decision forces a fault-seeking contract even on valid work. Qwen’s v3 StepVerify TNR is 86% on all 150 valid cases, so this is plausible. The aggregates cannot separate gate mistakes, judge/JSON failures and generation mistakes on the specific first 50. The net loss of four does not identify four particular causal failures. Release a paired gate × true label × judge × parse-status contingency table. Equal class weighting gives +7 BalPed over HiR, without a released paired interval. Holding conditional rates fixed, Qwen’s advantage changes sign below 26.67% erroneous submissions. A hypothetical perfect always-affirm response scores 50 on this rubric by construction.

**Gold exposure and bias.**

1. I found no explicit gold answer or gold error prompt in the ordinary tutor arms. The trusted turn file nevertheless co-locates gold metadata with predicted fields. Oracle deliberately receives gold. Calling the full experiment gold-free elides label-based selection and judging. The judge gets the true class, answer, first error and description for errors. Arm names are hidden. The label and treatment style are visible.
2. Final lines 34–86 tell the explainer a mistake is verified, reinsert the predicted numeric answer into the prohibition and demand the exact step and one guiding question. v2 lines 320–326 leave single-digit values and some punctuation-adjacent answers unsanitized. The predicted answer may be wrong. A 97–100% no-spoiler judgment on error cases cannot guarantee a spoiler-free contract. Numeric blocking also misses equivalent forms and hints that finish the computation.
3. The judge’s location criterion rewards exactly the output encouraged by the contract. HiR and Strong do request the first error, so favoritism is a risk to test. v3 removed v2 Strong’s explicit step-number and independent-verification directions. For 11 of the 12 final model–arm rows, ErrDiag equals ErrAll3. Valid cases receive only one affirmation criterion. No independent evaluation verifies that a learner can act on the hint.
4. Lines 148–164 greedily extract JSON. Malformed outputs become zeros and strings such as `"0"` and `"false"` become ones via `bool`. Require strict typed fields and report failures. v3 and Final intend to reuse old replies, yet Qwen HiR ErrAll3 changes 26→25, refined 40→39 and Strong fluency 66→67. Preserve blinded response hashes and judge-input hashes to distinguish rejudging variance from cache or model drift. The model path is a CLI input without a checkpoint receipt.
5. Test fixed contracts with predicted vs shifted or shuffled steps, a generic step-only template, hidden step numerals, identical output length, and a common SC answer gate. Blind expert raters to method, randomize response order, validate a second judge against them, record paired BalPed uncertainty with stem clustering and score hint usefulness separately from location. A claim about student benefit requires an actual learner outcome.

## 7. Prior-art collisions and remaining novelty

I searched ACL Anthology, EMNLP, NeurIPS, ICLR/OpenReview, ICML/PMLR and arXiv through **20 December 2026**, including full-text literature searches on process rewards, prefix rollouts, first-error localization, self-reference, confidence gating and tutoring. I checked the primary texts below, including older anchors. This is a targeted overlap audit. Later December releases, unindexed work and alternate titles can change priority. Preprints and technical reports are identified separately from conference proceedings.

### CPC and the verifier

| Earlier work and inspected location | Overlap and distinction |
|---|---|
| [Math-Shepherd, ACL 2024](https://aclanthology.org/2024.acl-long.510.pdf), completion and estimation, p. 4. [OmegaPRM, 2024](https://arxiv.org/pdf/2406.06592), binary search, pp. 4–5 | Sampling continuations to score prefix potential and locating a first failure with MC search are established. OmegaPRM searches to build supervision. DLT scores all eligible internal prefixes against its own answer during inference. |
| [Rewarding Progress, ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/hash/98711dea460bdefe0e651ca23ec98ba2-Abstract-Conference.html), process advantage. [GenPRM, 2025](https://arxiv.org/pdf/2504.00891), §§3.2.2, 4.4, Eq. 10 and Table 3 | A change in future correctness after adding a step already defines process progress. GenPRM compares successive MC values, considers ratios and differences, and sets later values to zero once the first MC zero occurs. **This is the closest verified precedent for the rebound argument.** DLT ignores upward rebounds and counts only new record lows before selecting the largest decrement. GenPRM uses that evidence for labels and a trained reasoning verifier. |
| [DuaShepherd, 2025](https://arxiv.org/pdf/2506.17533), §3 and ProcessBench experiments. [PURE, NeurIPS 2025](https://papers.nips.cc/paper_files/paper/2025/hash/be91eb86eb74efc055cff83e953f86ce-Abstract-Conference.html) | Combining local correctness with step potential already has an explicit trained counterpart. PURE uses minimum **future** reward for credit assignment. DLT ranks decreases of a **past** running minimum. These functionals differ. |
| [Qwen PRM study, 2025](https://arxiv.org/pdf/2501.07301), §3 and Table 7. [SCAN, 2025](https://arxiv.org/pdf/2509.16548), pp. 1–3 | The completion policy can overrate a wrong but recoverable step and underrate a valid hard prefix. A running minimum cannot remove this mismatch. The chosen self-answer adds a second possible error. |
| [ThinkPRM, 2025](https://arxiv.org/abs/2504.16828), method. [Dyve, 2025](https://arxiv.org/pdf/2502.11157), description of stepwise verification. [Temporal Consistency, EMNLP Findings 2025](https://aclanthology.org/2025.findings-emnlp.1205.pdf), §3 and Tables 1–2 | Generative step rationales, prefix judgments, short vs deliberative verification and repeated test-time localization are established. Temporal Consistency supplies a particularly relevant training-free comparison, with majority-vote, debate and iterative rejudgment controls. |
| [Unsupervised Process Reward Models, May 2026](https://arxiv.org/abs/2605.10158), abstract and approach. [TIPS, September 2026](https://arxiv.org/pdf/2609.36641), Table 1 and §4.2. [Adversarial Training for PRMs, ICML 2026](https://proceedings.mlr.press/v306/juneja26a.html) | Recent training methods cover joint first-error scoring without answer verification, outcome-supervised generative process labeling and deliberately difficult negatives. TIPS reports 85.2 average ProcessBench F1 for a trained 4B thinking model. Training-free deployment and robustness to matched wrong steps would need separate evidence. |
| [Verifiable Counterfactual Supervision, May 2026](https://arxiv.org/abs/2605.02395). [VeriFree, 2025](https://arxiv.org/abs/2505.21493) | The former explicitly injects errors and recomputes downstream states to get controlled counterfactual labels. DLT conditions on observed prefixes. VeriFree optimizes reference-answer probability with RL. It is adjacent to answer conditioning, a different objective from first-error localization. I could not verify a unique primary paper under the exact name **MiP-PRM** after exact-name, variant and full-text searches. It should stay uncited pending a stable identifier. |

**The comparator that changes the bar.** [ProcessBench, ACL 2025, Appendix F Table 5](https://aclanthology.org/2025.acl-long.50.pdf) already uses eight-sample majority-voted open critics. It reports Qwen2.5-7B-Instruct 36.5/36.6 and Llama-3.1-8B-Instruct 10.9/5.1 F1 on GSM8K/MATH. Even more relevant, [Qwen2.5-Math-PRM-7B](https://huggingface.co/Qwen/Qwen2.5-Math-PRM-7B) reports **82.4/77.6** on the full splits ([Table 7](https://arxiv.org/pdf/2501.07301#page=10)). These are external context. The PR uses filtered, balanced 200-case slices, its own prompt, and distinct backbones. A cross-paper ratio against an official critic cannot establish a head-to-head win. Re-run the trained verifier on the exact frozen cases and calibrate any rejection threshold elsewhere.

### SC-HiR, PISV and contracted tutoring

- [MT-Bench, §3.4](https://arxiv.org/pdf/2306.05685) generated a judge’s answer independently to reduce contamination from the candidate. [Self-consistency](https://arxiv.org/abs/2203.11171) supplies answer aggregation. The public [Selective Self-Reference technical report, p. 1](https://lemma-public-asset.analemma.ai/online/fars/live/live_live_20260213/idea_e11df180-9086-47d2-88bd-a728b72754aa/main.pdf) also describes five-sample agreement gating for a judge. Treat that as a technical lead with weaker provenance. The identifiable [HiR paper, EMNLP Findings 2026](https://aclanthology.org/2026.findings-emnlp.1927/) contrasts hierarchical and coarse-only memory for long-term QA. Cite the DLT reference gate as an adaptation and clarify the intended citation.
- **The architectural overlap is direct.** [Stepwise Verification and Remediation, EMNLP 2024, §§3–4](https://aclanthology.org/2024.emnlp-main.478.pdf) uses supplied or model-generated reference solutions, iterative per-step verification, first errors and descriptions to condition tutor responses. [Bridge, NAACL 2024](https://aclanthology.org/2024.naacl-long.120/) structures error, strategy and intention ahead of a response. The broad verify → localize → tutor pipeline predates this PR.
- [SocraticLM, NeurIPS 2024](https://proceedings.neurips.cc/paper_files/paper/2024/hash/9bae399d1f34b8650351c1bd3692aeae-Abstract-Conference.html), [MathTutorBench, EMNLP 2025](https://aclanthology.org/2025.emnlp-main.11/), and [TutorRL, 2025, answer-leakage objective](https://arxiv.org/pdf/2505.15607) establish Socratic scaffolding, separate pedagogy assessment and answer withholding. [ScaffoldLM, ACL 2026](https://aclanthology.org/2026.acl-long.325/) explicitly plans and assesses tutoring steps. [Math mistake remediation rewards, March 2026](https://arxiv.org/abs/2603.24375) cover location, targetedness, scaffolding and clarity using preference evidence.
- Recent work raises the validation bar. [A preregistered judge audit, July 2026](https://arxiv.org/pdf/2607.28128) finds some tutor orderings depend on the judge. [Scaffolded error correction, November 2026](https://arxiv.org/pdf/2611.20061) tests actual practice and posttest outcomes. A single model’s rubric score cannot support that inference.

**Narrow residual novelty.** I found no verified exact duplicate of using a modal self-answer at inference, taking the largest decrement of the prefix running minimum, weighting it by solver agreement and adding the specified sigmoid margin to lock a tutoring step. Priority of that exact combination remains open. Its estimated incremental benefit over a matched CPC selector is currently small and inconsistent. The defensible hypothesis is about when recoverability helps an inexpensive verifier localize an error under fixed compute. A claim of causal localization, first verifier-guided tutoring, guaranteed spoiler avoidance or demonstrated learning is unsupported.

## 8. Merge safety and the stopped directions

**Read-only scope.** I audited `origin/pr/1` = `854f9573295c730ae401cdac29d926bd5304de7f` against `903ffd6` and `53b003b`. The update touches 30 files (+14,491/−29), adding 28 and modifying only the probe README and verifier. All 44 files (+19,282 from main) are regular files under `audit/synergy_probes/`. Both offline verifiers exited successfully in an independent temporary archive. The root verifier still reports Route 1 Narrow. Git whitespace checks, 15 Python parses, shell syntax and all 26 JSON structure checks passed.

**Two blocking findings remain.**

1. `probe3b_longtutor_costeer.py:62` still includes the actual pseudonymous event in a comment. Replace it with invented fields and values. Do not repeat the event in public reviews.
2. `probe3a_pymeta_sandbox.py:231–255` still exposes the host root read-only and directly launches the host interpreter when bubblewrap is missing. The historical STOP decision leaves this executable hazard in place. Remove the execution path or substitute a fail-closed minimal-runtime, seccomp and live-probe isolation setup. Never run this historical script on raw submissions as shipped.

No additional clear credentials, private home paths or raw learner examples appeared in the new files. All newly committed summaries appeared aggregate. This is a content review, without a guarantee of licensing clearance. Scripts such as `probe_partB_hir_costeer.py:465–479`, v3 lines 568–646 and Final lines 88–91 produce detailed records on rerun. Keep these in restricted output directories outside the public tree, forbid raw files in release checks and add dataset versions, model licenses and redistribution terms. Update the stale README inventory and inconsistent counts of stopped directions.

**The verifier’s success is too broad a claim.** The probe verifier reads 15/26 JSON files. It skips both ProgFeed model summaries, both B1 summaries, v1/v2 Exp 1 and Exp 2 and the v3 judge summary. Line 27 hardcodes the independent PyMETA result. Lines 34 and 60–80 check selected signs, sample counts and orderings. Lines 46–47 select HiR variants producing Qwen 11.72/81.25 while README line 88 displays 13.28/88.28. Lines 93–110 check BothOK and GSM thresholds, print the stronger non-fused MATH arm and trust ErrAll3 significance flags. They do not verify all tables, the harmful valid contrast, input versions or uncertainty. Python optimization disables the assertions. Replace them with explicit failures and a table-to-field map including metric, sample, arm, numerator, denominator, sign and baseline.

### STOP sanity checks

| Direction | Evidence and limit |
|---|---|
| StudentBench | STOP is reasonable. The 1,139/1,000 counts and omnibus p = 0.4988/0.3908 are present. The initial form bug and global residualization at `probe_dir2_sb_routing.py:152–176,222–225` weaken +3.75 pp. `audit_d2_falsify.py:70–79,111–177,191–217` fixes aspects of these, but uses pooled arm frequencies and unrestricted permutations across waves. The advertised strict +0.25/−1.03 and p = .413/.617 are console-only. The original 2,000-permutation omnibus cannot verify the later 200-permutation routing test. No reliable uplift is established. |
| MATH-500 | STOP the current synthetic transfer story. 92.5/90% cold, −1.875/0 pp Active vs Flawed Active in closed_800 and Llama 49.36 vs 33.97% on the strict 13-family slice agree. Active − Full is −15.38 [−35.90, 3.21]. Qwen1.5B has just 8 strict families. `probe_dir1_2x2_causal.py:105–112,258,288,368,395,419–452` and `probe_partA_true_struggle.py:341,429,460–505` omit Flaw_Full, change budgets and reuse prompts/seeds. Missing boxed output does not prove truncation. The 82.14/33.33 classroom figures use all 14/12 families. Neither a full factorial causal effect nor general copying behavior is identified. |
| Anti-spoiler, ProgFeed and PyMETA | B2/B3 Direct 5/4% regex leakage and 41/29% diagnosis range support stopping a narrow steering probe. Those prompts know the response is wrong and use a gold reference. The new ProgFeed lab/step claims lack committed adjusted results. Keep the earlier cautious STOP. The PyMETA +4.72 pp applies to the blind run’s matched pool and compiler. Preserve that limitation. |

## 9. Decision and feedback for LesterLv

**Credit to retain.** Thank you for accepting the PyMETA stop, exposing intermediate and negative experiments, separating validity from exact location, retaining the difficult MATH results and publishing the adverse valid-case contrast. The Llama GSM8K and error-response gains merit a focused comparison.

**Request changes before merge.** Remove the event, close the unsafe replay path, lock down rerun outputs, add source and checkpoint receipts, fix reference indexing and strict parsing, publish the missing adjusted summaries, and make verification check the full claim matrix. Reclassify existing runs as exploratory development. Correct the metric switches, replace the StepVerify validity headline with the format control, and label Exp 2 as a gold-informed offline judge evaluation. A corrected archival PR is valuable independently of whether DLT advances.

**Single next research gate, if retained.** Freeze a new, stem-disjoint, style-matched error-localization set with independently checked first-error boundaries and valid alternatives. Start with a blinded replay of the same model under one measured token/latency budget. Compare the frozen Fused selector against max-margin PISV, raw and running-min CPC, a vote over independent critiques, and Qwen2.5-Math-PRM-7B with thresholds calibrated elsewhere. Use one fixed reference and gate for component contrasts. Score exact first error, valid preservation, PB F1, abstentions and cost. Bootstrap problem families and select the strongest comparator within each resample. A suggested prospective decision rule is at least +5 pp exact localization, a positive paired lower bound and no loss in valid preservation on each claimed backbone. This is a proposed new criterion. The current screen measured Direct only. Stop if an inexpensive control matches the gain. Defer tutor training, model scaling and distillation pending that result.
