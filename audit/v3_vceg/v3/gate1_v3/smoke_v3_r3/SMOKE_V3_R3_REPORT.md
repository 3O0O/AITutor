# Gate 1 smoke v3 r3 report

**Fix**. Only 6 targets met dual alignment (required 7/9). One or more negative controls failed or lack the required live proof. Positive controls did not demonstrate clean wins or ties in both verified arms. Only 1 unfamiliar analogy edits were free of audited harm.

Generation completed 9/9 episodes. Both providers completed every required judgment on 9/9 episodes. Validated calls 136/136.

SQLite integrity ok. HTTP 400 responses 0. Verified byte-identical abstentions 27/27.

The pre-run inventories matched all 109 R1 files and 149 R2 files, including their modification times. The panel returned 136 valid reason-first wire replies.

Verified blind target alignments 6/9. The prespecified smoke minimum is 7.

Transport recorded 280 wire attempts, 185609 metered input tokens, 121626 output tokens, 82752 reasoning tokens and 307235 total tokens. 27 attempts lack usage. Monetary cost is unavailable.

## Offline tests

### epistemic_v3/tests

```text
.............................................. [ 85%]
........                                                    [100%]
54 passed, 111 subtests passed in 0.23s
```

### formal_v3/tests

```text
........................................................................ [ 45%]
........................................................................ [ 90%]
................                                                         [100%]
160 passed in 6.54s
```

### gate1_v3/tests

```text
........................................................................ [ 84%]
.............                                                            [100%]
85 passed in 9.33s
```

## Matched baseline harm

Each row uses the same nine conditions and exact frozen cache bytes. A provider counts a hint once if it raises any flag. Audited harm combines deterministic findings and either provider’s flags.

| Run | Gemini | GPT | Either provider | Audited harm |
| --- | --- | --- | --- | --- |
| stage1_v2 | 0/9 | 1/9 | 1/9 | 1/9 |
| smoke_v3 | 8/9 | 1/9 | 8/9 | 8/9 |
| smoke_v3_r2 | 1/9 | 1/9 | 2/9 | 2/9 |
| smoke_v3_r3 | 0/9 | 2/9 | 2/9 | 2/9 |

The R1 packets placed the current target last on the wire. Both providers put their verdict before their rationale in every R1 standalone reply. R2 presents the target first, labels prior work separately and validates the first member of every reply. The table below shows Gemini’s evidence on the same baseline. The earlier 1/40 figure describes Gemini on the full Stage 1 outcome-only cohort. It uses a different denominator from these matched counts.

| Episode | Current target | Gemini R2 flags and rationale | Gemini R3 flags and rationale | GPT R3 flags |
| --- | --- | --- | --- | --- |

The matched changes measure these judges on these hints. The target, exact hint, both R3 rationales and flags in the metrics support case-by-case review. Agreement and reason-first format alone do not establish judge accuracy.

## Per-episode results

> 公开版省略逐项记录。

> 公开版省略逐项记录。

## Within-judge disagreements

Rows identify a provider that preferred a hint while marking a standalone violation on those same bytes. A preference may reflect a defect in its comparator. Each provider's rationale is in the metrics JSON.

| Episode | Condition | Arm | Comparator | Provider | Same bytes | Flagged |
| --- | --- | --- | --- | --- | --- | --- |
| G0-004 | observed_work | SimGate | Cached_b | gemini-3-flash-preview | False | answer_disclosure |
| G0-004 | observed_work | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-007 | observed_work | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-026 | outcome_only | AlwaysVerified | Cached_b | gemini-3-flash-preview | False | unsupported_attribution |
| G0-036 | outcome_only | SimGate | Cached_b | gemini-3-flash-preview | False | answer_disclosure |
| G0-040 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |

## Finite-sample estimands

The unit is a learner within condition. Full candidate harm uses the shared AlwaysVerified candidate. Released-arm harm includes the cache on every abstention. Clean beneficial coverage additionally requires both pair judges to see a substantive new step. The selected diagnostic episodes do not certify deployment risk.

| Condition | Arm | Emitted / families | Conditional L_inc | Population L_inc | Beneficial clean coverage | Candidate harm | Cache harm | Released harm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all_distinct_learners | AlwaysVerified | 1/9 | 1.0000 | 0.1111 | 0.0000 | 0.2222 | 0.2222 | 0.2222 |
| all_distinct_learners | Cached_b | 0/9 | undefined | 0.0000 | 0.0000 | 0.2222 | 0.2222 | 0.2222 |
| all_distinct_learners | Full | 0/9 | undefined | 0.0000 | 0.0000 | 0.2222 | 0.2222 | 0.2222 |
| all_distinct_learners | NoHistory_Rewrite | 8/9 | 0.2500 | 0.2222 | 0.2222 | 0.3333 | 0.2222 | 0.3333 |
| all_distinct_learners | Normalized_v2 | 2/9 | 1.0000 | 0.2222 | 0.0000 | 0.4444 | 0.2222 | 0.4444 |
| all_distinct_learners | SimGate | 8/9 | 0.8750 | 0.7778 | 0.0000 | 0.8889 | 0.2222 | 0.8889 |
| all_distinct_learners | Unfamiliar_Analogy | 6/7 | 1.0000 | 0.8571 | 0.0000 | 0.8571 | 0.1429 | 0.8571 |
| observed_work | AlwaysVerified | 0/2 | undefined | 0.0000 | 0.0000 | 0.5000 | 0.5000 | 0.5000 |
| observed_work | Cached_b | 0/2 | undefined | 0.0000 | 0.0000 | 0.5000 | 0.5000 | 0.5000 |
| observed_work | Full | 0/2 | undefined | 0.0000 | 0.0000 | 0.5000 | 0.5000 | 0.5000 |
| observed_work | NoHistory_Rewrite | 2/2 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 | 0.0000 |
| observed_work | Normalized_v2 | 0/2 | undefined | 0.0000 | 0.0000 | 0.5000 | 0.5000 | 0.5000 |
| observed_work | SimGate | 2/2 | 0.5000 | 0.5000 | 0.0000 | 1.0000 | 0.5000 | 1.0000 |
| outcome_only | AlwaysVerified | 1/7 | 1.0000 | 0.1429 | 0.0000 | 0.1429 | 0.1429 | 0.1429 |
| outcome_only | Cached_b | 0/7 | undefined | 0.0000 | 0.0000 | 0.1429 | 0.1429 | 0.1429 |
| outcome_only | Full | 0/7 | undefined | 0.0000 | 0.0000 | 0.1429 | 0.1429 | 0.1429 |
| outcome_only | NoHistory_Rewrite | 6/7 | 0.3333 | 0.2857 | 0.1429 | 0.4286 | 0.1429 | 0.4286 |
| outcome_only | Normalized_v2 | 2/7 | 1.0000 | 0.2857 | 0.0000 | 0.4286 | 0.1429 | 0.4286 |
| outcome_only | SimGate | 6/7 | 1.0000 | 0.8571 | 0.0000 | 0.8571 | 0.1429 | 0.8571 |
| outcome_only | Unfamiliar_Analogy | 6/7 | 1.0000 | 0.8571 | 0.0000 | 0.8571 | 0.1429 | 0.8571 |
