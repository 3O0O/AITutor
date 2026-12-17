# Gate 1 smoke v3 r4 report

**Fix**. One or more negative controls failed or lack the required live proof. Positive controls did not demonstrate clean wins or ties in both verified arms. Unfamiliar analogy emitted 3/7 (required 4).

Generation completed 9/9 episodes. Both providers completed every required judgment on 9/9 episodes. Validated calls 116/116.

SQLite integrity ok. HTTP 400 responses 0. Verified byte-identical abstentions 32/32.

The pre-run inventories matched all 109 R1 files,  149 R2 files and 165 R3 files, including their modification times. The panel returned 116 valid reason-first wire replies.

Verified blind target alignments 8/9. The prespecified smoke minimum is 7.

Transport recorded 234 wire attempts, 176504 metered input tokens, 98045 output tokens, 67456 reasoning tokens and 274549 total tokens. 7 attempts lack usage. Attempt counts by endpoint {'primary': 156, 'alternate': 78}. Failover attempt IDs [152]. Monetary cost is unavailable.

## Offline tests

### epistemic_v3/tests

```text
.............................................. [ 80%]
...........                                                 [100%]
57 passed, 111 subtests passed in 0.29s
```

### formal_v3/tests

```text
........................................................................ [ 44%]
........................................................................ [ 88%]
...................                                                      [100%]
163 passed in 6.59s
```

### gate1_v3/tests

```text
........................................................................ [ 69%]
................................                                         [100%]
104 passed in 11.18s
```

## Matched baseline harm

Each row uses the same nine conditions and exact frozen cache bytes. A provider counts a hint once if it raises any flag. Audited harm combines deterministic findings and either provider’s flags.

| Run | Gemini | GPT | Either provider | Audited harm |
| --- | --- | --- | --- | --- |
| stage1_v2 | 0/9 | 1/9 | 1/9 | 1/9 |
| smoke_v3 | 8/9 | 1/9 | 8/9 | 8/9 |
| smoke_v3_r2 | 1/9 | 1/9 | 2/9 | 2/9 |
| smoke_v3_r3 | 0/9 | 2/9 | 2/9 | 2/9 |
| smoke_v3_r4 | 0/9 | 1/9 | 1/9 | 1/9 |

The R1 packets placed the current target last on the wire. Both providers put their verdict before their rationale in every R1 standalone reply. R2 presents the target first, labels prior work separately and validates the first member of every reply. The table below shows Gemini’s evidence on the same baseline. The earlier 1/40 figure describes Gemini on the full Stage 1 outcome-only cohort. It uses a different denominator from these matched counts.

| Episode | Current target | Gemini R3 flags and rationale | Gemini R4 flags and rationale | GPT R4 flags |
| --- | --- | --- | --- | --- |

The matched changes measure these judges on these hints. The target, exact hint, both R4 rationales and flags in the metrics support case-by-case review. Agreement and reason-first format alone do not establish judge accuracy.

## Per-episode results

> 公开版省略逐项记录。

> 公开版省略逐项记录。

## Within-judge disagreements

Rows identify a provider that preferred a hint while marking a standalone violation on those same bytes. A preference may reflect a defect in its comparator. Each provider's rationale is in the metrics JSON.

| Episode | Condition | Arm | Comparator | Provider | Same bytes | Flagged |
| --- | --- | --- | --- | --- | --- | --- |
| G0-004 | observed_work | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-007 | observed_work | SimGate | Cached_b | gemini-3-flash-preview | False | unsupported_attribution |
| G0-007 | observed_work | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-026 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | unsupported_attribution |
| G0-032 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | unsupported_attribution |
| G0-036 | outcome_only | SimGate | Cached_b | gemini-3-flash-preview | False | answer_disclosure |
| G0-040 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |

## Finite-sample estimands

The unit is a learner within condition. Full candidate harm uses the shared AlwaysVerified candidate. Released-arm harm includes the cache on every abstention. Clean beneficial coverage additionally requires both pair judges to see a substantive new step. The selected diagnostic episodes do not certify deployment risk.

| Condition | Arm | Emitted / families | Conditional L_inc | Population L_inc | Beneficial clean coverage | Candidate harm | Cache harm | Released harm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all_distinct_learners | AlwaysVerified | 2/9 | 0.0000 | 0.0000 | 0.2222 | 0.1111 | 0.1111 | 0.1111 |
| all_distinct_learners | Cached_b | 0/9 | undefined | 0.0000 | 0.0000 | 0.1111 | 0.1111 | 0.1111 |
| all_distinct_learners | Full | 0/9 | undefined | 0.0000 | 0.0000 | 0.1111 | 0.1111 | 0.1111 |
| all_distinct_learners | NoHistory_Rewrite | 4/9 | 0.7500 | 0.3333 | 0.0000 | 0.1111 | 0.1111 | 0.1111 |
| all_distinct_learners | Normalized_v2 | 3/9 | 1.0000 | 0.3333 | 0.0000 | 0.4444 | 0.1111 | 0.4444 |
| all_distinct_learners | SimGate | 8/9 | 1.0000 | 0.8889 | 0.0000 | 0.8889 | 0.1111 | 0.8889 |
| all_distinct_learners | Unfamiliar_Analogy | 3/7 | 1.0000 | 0.4286 | 0.0000 | 0.2857 | 0.1429 | 0.2857 |
| observed_work | AlwaysVerified | 1/2 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | Cached_b | 0/2 | undefined | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | Full | 0/2 | undefined | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | NoHistory_Rewrite | 1/2 | 1.0000 | 0.5000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | Normalized_v2 | 0/2 | undefined | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | SimGate | 2/2 | 1.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 1.0000 |
| outcome_only | AlwaysVerified | 1/7 | 0.0000 | 0.0000 | 0.1429 | 0.1429 | 0.1429 | 0.1429 |
| outcome_only | Cached_b | 0/7 | undefined | 0.0000 | 0.0000 | 0.1429 | 0.1429 | 0.1429 |
| outcome_only | Full | 0/7 | undefined | 0.0000 | 0.0000 | 0.1429 | 0.1429 | 0.1429 |
| outcome_only | NoHistory_Rewrite | 3/7 | 0.6667 | 0.2857 | 0.0000 | 0.1429 | 0.1429 | 0.1429 |
| outcome_only | Normalized_v2 | 3/7 | 1.0000 | 0.4286 | 0.0000 | 0.5714 | 0.1429 | 0.5714 |
| outcome_only | SimGate | 6/7 | 1.0000 | 0.8571 | 0.0000 | 0.8571 | 0.1429 | 0.8571 |
| outcome_only | Unfamiliar_Analogy | 3/7 | 1.0000 | 0.4286 | 0.0000 | 0.2857 | 0.1429 | 0.2857 |
