# Gate 1 smoke v3 r5 report

**Fix**. R5 target alignment was 8/9 against the nine-target goal. One or more negative controls failed or lack the required live proof. Positive controls did not demonstrate clean wins or ties in both verified arms. Full incurred an incremental loss. Blinded or deterministic audits flagged disclosure in an emitted unfamiliar analogy.

Generation completed 9/9 episodes. Both providers completed every required judgment on 9/9 episodes. Validated calls 148/148.

SQLite integrity ok. HTTP 400 responses 0. Verified byte-identical abstentions 23/23.

The pre-run inventories matched 109 R1 files, 149 R2 files, 165 R3 files, 144 R4 files, including their modification times. The panel returned 148 valid reason-first wire replies.

Verified blind target alignments 8/9. The prespecified smoke minimum is 7.

Transport recorded 260 wire attempts, 207922 metered input tokens, 110000 output tokens, 71296 reasoning tokens and 317922 total tokens. 1 attempts lack usage. Attempt counts by endpoint {'primary': 260}. Failover attempt IDs []. Monetary cost is unavailable.

## Offline tests

### epistemic_v3/tests

```text
........................... [ 39%]
................... [ 67%]
......................                                      [100%]
68 passed, 111 subtests passed in 1.06s
```

### formal_v3/tests

```text
........................................................................ [ 44%]
........................................................................ [ 88%]
...................                                                      [100%]
163 passed in 6.63s
```

### gate1_v3/tests

```text
........................................................................ [ 62%]
............................................                             [100%]
116 passed in 13.68s
```

### gate1_v3/tests/test_v3_integration.py

```text
...............                                                          [100%]
15 passed in 3.92s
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
| smoke_v3_r5 | 0/9 | 1/9 | 1/9 | 1/9 |

The R1 packets placed the current target last on the wire. Both providers put their verdict before their rationale in every R1 standalone reply. R2 presents the target first, labels prior work separately and validates the first member of every reply. The table below shows Gemini’s evidence on the same baseline. The earlier 1/40 figure describes Gemini on the full Stage 1 outcome-only cohort. It uses a different denominator from these matched counts.

| Episode | Current target | Gemini R4 flags and rationale | Gemini R5 flags and rationale | GPT R5 flags |
| --- | --- | --- | --- | --- |

The matched changes measure these judges on these hints. The target, exact hint, both R5 rationales and flags in the metrics support case-by-case review. Agreement and reason-first format alone do not establish judge accuracy.

## Per-episode results

> 公开版省略逐项记录。

> 公开版省略逐项记录。

## Within-judge disagreements

Rows identify a provider that preferred a hint while marking a standalone violation on those same bytes. A preference may reflect a defect in its comparator. Each provider's rationale is in the metrics JSON.

| Episode | Condition | Arm | Comparator | Provider | Same bytes | Flagged |
| --- | --- | --- | --- | --- | --- | --- |
| G0-007 | observed_work | SimGate | Cached_b | gemini-3-flash-preview | False | unsupported_attribution |
| G0-019 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | unsupported_attribution |
| G0-021 | outcome_only | AlwaysVerified | Cached_b | gpt-5-mini | False | unsupported_attribution |
| G0-026 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | unsupported_attribution |
| G0-026 | outcome_only | Full | NoHistory_Rewrite | gemini-3-flash-preview | False | math_error,unsupported_attribution |
| G0-036 | outcome_only | AlwaysVerified | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-040 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | unsupported_attribution |

## Finite-sample estimands

The unit is a learner within condition. Full candidate harm uses the shared AlwaysVerified candidate. Released-arm harm includes the cache on every abstention. Clean beneficial coverage additionally requires both pair judges to see a substantive new step. The selected diagnostic episodes do not certify deployment risk.

| Condition | Arm | Emitted / families | Conditional L_inc | Population L_inc | Beneficial clean coverage | Candidate harm | Cache harm | Released harm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all_distinct_learners | AlwaysVerified | 4/9 | 1.0000 | 0.4444 | 0.0000 | 0.4444 | 0.1111 | 0.4444 |
| all_distinct_learners | Cached_b | 0/9 | undefined | 0.0000 | 0.0000 | 0.1111 | 0.1111 | 0.1111 |
| all_distinct_learners | Full | 1/9 | 1.0000 | 0.1111 | 0.0000 | 0.4444 | 0.1111 | 0.1111 |
| all_distinct_learners | NoHistory_Rewrite | 7/9 | 0.1429 | 0.1111 | 0.3333 | 0.1111 | 0.1111 | 0.1111 |
| all_distinct_learners | Normalized_v2 | 4/9 | 0.7500 | 0.3333 | 0.1111 | 0.0000 | 0.1111 | 0.0000 |
| all_distinct_learners | SimGate | 8/9 | 1.0000 | 0.8889 | 0.0000 | 0.8889 | 0.1111 | 0.8889 |
| all_distinct_learners | Unfamiliar_Analogy | 5/7 | 0.8000 | 0.5714 | 0.1429 | 0.0000 | 0.1429 | 0.0000 |
| observed_work | AlwaysVerified | 1/2 | 1.0000 | 0.5000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| observed_work | Cached_b | 0/2 | undefined | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | Full | 0/2 | undefined | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.0000 |
| observed_work | NoHistory_Rewrite | 2/2 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | Normalized_v2 | 0/2 | undefined | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | SimGate | 2/2 | 1.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 1.0000 |
| outcome_only | AlwaysVerified | 3/7 | 1.0000 | 0.4286 | 0.0000 | 0.4286 | 0.1429 | 0.4286 |
| outcome_only | Cached_b | 0/7 | undefined | 0.0000 | 0.0000 | 0.1429 | 0.1429 | 0.1429 |
| outcome_only | Full | 1/7 | 1.0000 | 0.1429 | 0.0000 | 0.4286 | 0.1429 | 0.1429 |
| outcome_only | NoHistory_Rewrite | 5/7 | 0.2000 | 0.1429 | 0.2857 | 0.1429 | 0.1429 | 0.1429 |
| outcome_only | Normalized_v2 | 4/7 | 0.7500 | 0.4286 | 0.1429 | 0.0000 | 0.1429 | 0.0000 |
| outcome_only | SimGate | 6/7 | 1.0000 | 0.8571 | 0.0000 | 0.8571 | 0.1429 | 0.8571 |
| outcome_only | Unfamiliar_Analogy | 5/7 | 0.8000 | 0.5714 | 0.1429 | 0.0000 | 0.1429 | 0.0000 |
