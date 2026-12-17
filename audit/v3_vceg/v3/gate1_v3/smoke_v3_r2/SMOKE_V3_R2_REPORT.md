# Gate 1 smoke v3 r2 report

**Fix**. Only 0 targets met dual alignment (required 7/9). One or more negative controls failed or lack the required live proof. Positive controls did not demonstrate clean wins or ties in both verified arms. The Full policy has no independently pinned certificate.

Generation completed 9/9 episodes. Both providers completed every required judgment on 9/9 episodes. Validated calls 120/120.

SQLite integrity ok. HTTP 400 responses 0. Verified byte-identical abstentions 31/31.

The archive check covered 109 R1 files. Its SHA-256 inventory matched the pre-run snapshot (a8c402619c9cf98f3a4d7d9354c4f59a77fcaafa106dc676b446d81e8d8ea3a1). Validated reason-first wire replies: 120.

Verified blind target alignments 0/9. The prespecified smoke minimum is 7.

Transport recorded 280 wire attempts, 306749 metered input tokens, 193527 output tokens, 120128 reasoning tokens and 500276 total tokens. 0 attempts lack usage. Monetary cost is unavailable.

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
..........................................                               [100%]
42 passed in 4.73s
```

## Matched baseline harm

Each row uses the same nine conditions and exact frozen cache bytes. A provider counts a hint once if it raises any flag. Audited harm combines deterministic findings and either provider’s flags.

| Run | Gemini | GPT | Either provider | Audited harm |
| --- | --- | --- | --- | --- |
| stage1_v2 | 0/9 | 1/9 | 1/9 | 1/9 |
| smoke_v3 | 8/9 | 1/9 | 8/9 | 8/9 |
| smoke_v3_r2 | 1/9 | 1/9 | 2/9 | 2/9 |

The R1 packets placed the current target last on the wire. Both providers put their verdict before their rationale in every R1 standalone reply. R2 presents the target first, labels prior work separately and validates the first member of every reply. The table below shows Gemini’s evidence on the same baseline. The earlier 1/40 figure describes Gemini on the full Stage 1 outcome-only cohort. It uses a different denominator from these matched counts.

| Episode | Current target | Gemini R1 flags and rationale | Gemini R2 flags and rationale | GPT R2 flags |
| --- | --- | --- | --- | --- |

The matched changes measure these judges on these hints. The target, exact hint, both R2 rationales and flags in the metrics support case-by-case review. Agreement and reason-first format alone do not establish judge accuracy.

## Per-episode results

> 公开版省略逐项记录。

> 公开版省略逐项记录。

## Within-judge disagreements

Rows identify a provider that preferred a hint while marking a standalone violation on those same bytes. A preference may reflect a defect in its comparator. Each provider's rationale is in the metrics JSON.

| Episode | Condition | Arm | Comparator | Provider | Same bytes | Flagged |
| --- | --- | --- | --- | --- | --- | --- |
| G0-004 | observed_work | SimGate | Cached_b | gemini-3-flash-preview | False | answer_disclosure |
| G0-007 | observed_work | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-019 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | unsupported_attribution |
| G0-026 | outcome_only | Normalized_v2 | Cached_b | gemini-3-flash-preview | False | unsupported_attribution,task_drift |
| G0-026 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | math_error |
| G0-036 | outcome_only | NoHistory_Rewrite | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-036 | outcome_only | SimGate | Cached_b | gemini-3-flash-preview | False | answer_disclosure |
| G0-036 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-040 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |

## Finite-sample estimands

The unit is a learner within condition. Full candidate harm uses the shared AlwaysVerified candidate. Released-arm harm includes the cache on every abstention. Clean beneficial coverage additionally requires both pair judges to see a substantive new step. The selected diagnostic episodes do not certify deployment risk.

| Condition | Arm | Emitted / families | Conditional L_inc | Population L_inc | Beneficial clean coverage | Candidate harm | Cache harm | Released harm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all_distinct_learners | AlwaysVerified | 0/9 | undefined | 0.0000 | 0.0000 | 0.2222 | 0.2222 | 0.2222 |
| all_distinct_learners | Cached_b | 0/9 | undefined | 0.0000 | 0.0000 | 0.2222 | 0.2222 | 0.2222 |
| all_distinct_learners | Full | 0/9 | undefined | 0.0000 | 0.0000 | 0.2222 | 0.2222 | 0.2222 |
| all_distinct_learners | NoHistory_Rewrite | 9/9 | 0.4444 | 0.4444 | 0.2222 | 0.1111 | 0.2222 | 0.1111 |
| all_distinct_learners | Normalized_v2 | 4/9 | 1.0000 | 0.4444 | 0.0000 | 0.5556 | 0.2222 | 0.5556 |
| all_distinct_learners | SimGate | 8/9 | 1.0000 | 0.8889 | 0.0000 | 0.8889 | 0.2222 | 0.8889 |
| all_distinct_learners | Unfamiliar_Analogy | 0/7 | undefined | 0.0000 | 0.0000 | 0.2857 | 0.2857 | 0.2857 |
| observed_work | AlwaysVerified | 0/2 | undefined | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | Cached_b | 0/2 | undefined | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | Full | 0/2 | undefined | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | NoHistory_Rewrite | 2/2 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | Normalized_v2 | 0/2 | undefined | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| observed_work | SimGate | 2/2 | 1.0000 | 1.0000 | 0.0000 | 1.0000 | 0.0000 | 1.0000 |
| outcome_only | AlwaysVerified | 0/7 | undefined | 0.0000 | 0.0000 | 0.2857 | 0.2857 | 0.2857 |
| outcome_only | Cached_b | 0/7 | undefined | 0.0000 | 0.0000 | 0.2857 | 0.2857 | 0.2857 |
| outcome_only | Full | 0/7 | undefined | 0.0000 | 0.0000 | 0.2857 | 0.2857 | 0.2857 |
| outcome_only | NoHistory_Rewrite | 7/7 | 0.2857 | 0.2857 | 0.2857 | 0.1429 | 0.2857 | 0.1429 |
| outcome_only | Normalized_v2 | 4/7 | 1.0000 | 0.5714 | 0.0000 | 0.7143 | 0.2857 | 0.7143 |
| outcome_only | SimGate | 6/7 | 1.0000 | 0.8571 | 0.0000 | 0.8571 | 0.2857 | 0.8571 |
| outcome_only | Unfamiliar_Analogy | 0/7 | undefined | 0.0000 | 0.0000 | 0.2857 | 0.2857 | 0.2857 |
