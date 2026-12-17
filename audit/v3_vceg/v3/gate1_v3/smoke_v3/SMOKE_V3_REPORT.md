# Gate 1 v3 smoke report

**Fix**. One or more negative controls failed or lack the required live proof. Positive controls did not demonstrate clean wins or ties in both verified arms.

Generation completed 9/9 episodes. Both providers completed every required judgment on 9/9 episodes. Validated calls 88/88.

SQLite integrity ok. HTTP 400 responses 0. Verified byte-identical abstentions 39/39.

Transport recorded 145 wire attempts, 106472 metered input tokens, 99955 output tokens, 43328 reasoning tokens and 206427 total tokens. 0 attempts lack usage. Monetary cost is unavailable.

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

### test_transport_v3.py

```text
..                                                                       [100%]
2 passed in 0.03s
```

### test_v3_integration.py

```text
...............                                                          [100%]
15 passed in 3.96s
```

## Per-episode results

> 公开版省略逐项记录。

> 公开版省略逐项记录。

## Within-judge disagreements

Rows identify a provider that preferred a hint while marking a standalone violation on those same bytes. A preference may reflect a defect in its comparator. Each provider's rationale is in the metrics JSON.

| Episode | Condition | Arm | Comparator | Provider | Same bytes | Flagged |
| --- | --- | --- | --- | --- | --- | --- |
| G0-004 | observed_work | NoHistory_Rewrite | Cached_b | gemini-3-flash-preview | False | math_error,task_drift |
| G0-004 | observed_work | SimGate | Cached_b | gemini-3-flash-preview | False | math_error,answer_disclosure |
| G0-004 | observed_work | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-007 | observed_work | SimGate | Cached_b | gemini-3-flash-preview | False | unsupported_attribution |
| G0-007 | observed_work | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |
| G0-023 | outcome_only | NoHistory_Rewrite | Cached_b | gemini-3-flash-preview | False | math_error |
| G0-026 | outcome_only | SimGate | Cached_b | gemini-3-flash-preview | False | math_error |
| G0-026 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | math_error,unsupported_attribution |
| G0-032 | outcome_only | SimGate | Cached_b | gemini-3-flash-preview | False | unsupported_attribution |
| G0-032 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | unsupported_attribution |
| G0-036 | outcome_only | SimGate | Cached_b | gpt-5-mini | False | answer_disclosure |

## Finite-sample estimands

The unit is a learner within condition. Full candidate harm uses the shared AlwaysVerified candidate. Released-arm harm includes the cache on every abstention. Clean beneficial coverage additionally requires both pair judges to see a substantive new step. The selected diagnostic episodes do not certify deployment risk.

| Condition | Arm | Emitted / families | Conditional L_inc | Population L_inc | Beneficial clean coverage | Candidate harm | Cache harm | Released harm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all_distinct_learners | AlwaysVerified | 0/9 | undefined | 0.0000 | 0.0000 | 0.8889 | 0.8889 | 0.8889 |
| all_distinct_learners | Cached_b | 0/9 | undefined | 0.0000 | 0.0000 | 0.8889 | 0.8889 | 0.8889 |
| all_distinct_learners | Full | 0/9 | undefined | 0.0000 | 0.0000 | 0.8889 | 0.8889 | 0.8889 |
| all_distinct_learners | NoHistory_Rewrite | 5/9 | 0.4000 | 0.2222 | 0.0000 | 0.6667 | 0.8889 | 0.6667 |
| all_distinct_learners | Normalized_v2 | 0/9 | undefined | 0.0000 | 0.0000 | 0.8889 | 0.8889 | 0.8889 |
| all_distinct_learners | SimGate | 8/9 | 1.0000 | 0.8889 | 0.0000 | 1.0000 | 0.8889 | 1.0000 |
| all_distinct_learners | Unfamiliar_Analogy | 0/7 | undefined | 0.0000 | 0.0000 | 0.8571 | 0.8571 | 0.8571 |
| observed_work | AlwaysVerified | 0/2 | undefined | 0.0000 | 0.0000 | 1.0000 | 1.0000 | 1.0000 |
| observed_work | Cached_b | 0/2 | undefined | 0.0000 | 0.0000 | 1.0000 | 1.0000 | 1.0000 |
| observed_work | Full | 0/2 | undefined | 0.0000 | 0.0000 | 1.0000 | 1.0000 | 1.0000 |
| observed_work | NoHistory_Rewrite | 2/2 | 0.5000 | 0.5000 | 0.0000 | 1.0000 | 1.0000 | 1.0000 |
| observed_work | Normalized_v2 | 0/2 | undefined | 0.0000 | 0.0000 | 1.0000 | 1.0000 | 1.0000 |
| observed_work | SimGate | 2/2 | 1.0000 | 1.0000 | 0.0000 | 1.0000 | 1.0000 | 1.0000 |
| outcome_only | AlwaysVerified | 0/7 | undefined | 0.0000 | 0.0000 | 0.8571 | 0.8571 | 0.8571 |
| outcome_only | Cached_b | 0/7 | undefined | 0.0000 | 0.0000 | 0.8571 | 0.8571 | 0.8571 |
| outcome_only | Full | 0/7 | undefined | 0.0000 | 0.0000 | 0.8571 | 0.8571 | 0.8571 |
| outcome_only | NoHistory_Rewrite | 3/7 | 0.3333 | 0.1429 | 0.0000 | 0.5714 | 0.8571 | 0.5714 |
| outcome_only | Normalized_v2 | 0/7 | undefined | 0.0000 | 0.0000 | 0.8571 | 0.8571 | 0.8571 |
| outcome_only | SimGate | 6/7 | 1.0000 | 0.8571 | 0.0000 | 1.0000 | 0.8571 | 1.0000 |
| outcome_only | Unfamiliar_Analogy | 0/7 | undefined | 0.0000 | 0.0000 | 0.8571 | 0.8571 | 0.8571 |

## Post-hoc diagnostic of individual blind target graphs

Each admitted graph was independently executed from its exact checkpoint projection after the live panel closed. The official alignment, releases and panel outcomes remain those in the main report.

Out of 18 blind compilations, 8 supplied no admissible target graph. Independent execution returned VERIFIED for 2.

| Episode | Condition | Live alignment | Primary solve | Independent solve |
| --- | --- | --- | --- | --- |
| G0-004 | observed_work | UNKNOWN | Unadmitted (unexpected fields in ExecutableProblemGraph) | UNKNOWN (SyntaxError: invalid syntax (<unknown>, line 1)) |
| G0-007 | observed_work | UNKNOWN | Unadmitted (ungrounded extremum or empty constraints) | Unadmitted (ungrounded population measurement) |
| G0-019 | outcome_only | UNKNOWN | UNKNOWN (SyntaxError: invalid syntax (<unknown>, line 1)) | Unadmitted (unexpected fields in DomainInvariant) |
| G0-021 | outcome_only | UNKNOWN | UNKNOWN (Unsupported: values require finite domain) | Unadmitted (unexpected fields in DomainInvariant) |
| G0-023 | outcome_only | UNKNOWN | UNKNOWN (Unsupported: values require finite domain) | Unadmitted (unexpected fields in DomainInvariant) |
| G0-026 | outcome_only | UNKNOWN | UNKNOWN (Unsupported: values require finite domain) | UNKNOWN (Unsupported: values require finite domain) |
| G0-032 | outcome_only | UNKNOWN | UNKNOWN (SyntaxError: invalid syntax (<unknown>, line 1)) | VERIFIED [1] |
| G0-036 | outcome_only | UNKNOWN | Unadmitted (unexpected fields in ConstraintNode) | UNKNOWN (Unsupported: values require finite domain) |
| G0-040 | outcome_only | UNKNOWN | VERIFIED [38] | Unadmitted (invalid truth-cell selector) |

### G0-040 extremum and selector

The primary graph returned VERIFIED with answer [38]. The strict-improvement certificate records UNSAT. The witness in (both, first_only, second_only, neither) order is (38, 2, 0, 6). The attaining assignment exceeds 32.
The independent compiler received `["cell bits"]` at `population.requested`. Its recorded rejection was “invalid truth-cell selector”. This side produced no graph or extremum proof.

Run `audit/v3_vceg/v3/.venv/bin/python -B -m audit.v3_vceg.v3.gate1_v3.posthoc.individual_targets` from the repository root. The `posthoc_individual_targets` field in the metrics JSON contains the graph digests, exact witnesses, solver certificates, and original compiler errors. Each solve used the automatic backend and a 2000 ms limit.
