# Stage B1 generation seal

Sealed **52 episode-conditions and 352 released hints**. The release manifest SHA-256 is `e5454ee0556e2d28a6e5dce26d4edcc3c4f132ae8ab291cee79f0bf3a4e154d9`. Stage B1 made zero blinded judge requests.

The generation freeze SHA-256 is `6d07d8bedc288dea8e4e7f7efe12ac5297e32c3321984f7143de60a0b6f08c23`. SQLite integrity returned `ok` in `wal` mode. The ledger contains 538 generation attempts, 0 HTTP 400 responses and 0 attempts without token metering.

Provider usage was 475,425 input and 309,364 completion tokens, for **784,789 metered tokens**. The completion count includes 234,496 reported reasoning tokens.

All 198/198 abstentions match the cache. 52 Cached_b and 52 SimGate releases match the frozen bytes. Deterministic findings on these immutable comparators are retained.

## Offline verification

| Suite | Exact pytest result |
|---|---|
| epistemic_v3/tests | 68 passed, 111 subtests passed in 1.08s |
| formal_v3/tests | 178 passed in 6.81s |
| gate1_v3/tests | 147 passed in 15.16s |
| gate1_v3/tests/test_v3_integration.py | 15 passed in 3.99s |

## Deterministic funnel

All cohort rates include episodes missing a pinned anchor. The pinned and jointly aligned denominators are shown separately.

| Condition | N | Target aligned | Anchor aligned | Anchor aligned / pinned | Both aligned | Transfer verified | Transfer / both aligned | Normalized target | Normalized transfer |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| outcome_only | 40 | 27/40 | 29/40 | 29/37 | 23/40 | 7/40 | 7/23 | 20/40 | 4/40 |
| observed_work | 12 | 10/12 | 11/12 | 11/12 | 9/12 | 1/12 | 1/9 | 5/12 | 0/12 |

| Condition | Arm | Edits | Abstentions | Released work flags | Released whole-text flags | Recorded candidate attempts | Candidate rejects, work / surface / other |
|---|---|---:|---:|---:|---:|---:|---:|
| outcome_only | Cached_b | 0/40 | 0 | 4 | 0 | 0 | 0 / 0 / 0 |
| outcome_only | NoHistory_Rewrite | 26/40 | 14 | 4 | 0 | 77 | 18 / 15 / 18 |
| outcome_only | Unfamiliar_Analogy | 8/40 | 32 | 4 | 0 | 104 | 4 / 0 / 92 |
| outcome_only | SimGate | 35/40 | 5 | 22 | 35 | 0 | 0 / 0 / 0 |
| outcome_only | Normalized_v2 | 3/40 | 37 | 4 | 0 | 8 | 0 / 2 / 3 |
| outcome_only | AlwaysVerified | 5/40 | 35 | 4 | 0 | 14 | 5 / 2 / 2 |
| outcome_only | Full | 2/40 | 38 | 4 | 0 | 0 | 0 / 0 / 0 |
| observed_work | Cached_b | 0/12 | 0 | 1 | 0 | 0 | 0 / 0 / 0 |
| observed_work | NoHistory_Rewrite | 9/12 | 3 | 1 | 0 | 18 | 2 / 0 / 7 |
| observed_work | SimGate | 12/12 | 0 | 9 | 8 | 0 | 0 / 0 / 0 |
| observed_work | Normalized_v2 | 0/12 | 12 | 1 | 0 | 0 | 0 / 0 / 0 |
| observed_work | AlwaysVerified | 1/12 | 11 | 1 | 0 | 1 | 0 / 0 / 0 |
| observed_work | Full | 1/12 | 11 | 1 | 0 | 0 | 0 / 0 / 0 |

Released flags describe the exact bytes sent forward, including inherited cache faults and unscreened SimGate. Candidate rejection counts use the first recorded failing stage per attempted draft. AlwaysVerified owns its candidate attempts shared with Full. Unattempted arms have zero candidate attempts.

## Ordered official slot accuracy

The reporting join verified both full-cohort seal files before reading the frozen key. Whole-item accuracy requires every slot in the requested order with exact numeric or frozen choice-label equivalence. Unavailable predictions count as misses on the full-cohort denominator. Observed-work rows are independent condition runs on 12 targets also present in the 40-target cohort.

| Condition | Prediction | Correct / cohort | Correct / available | Matching slots / official slots |
|---|---|---:|---:|---:|
| outcome_only | blind_aligned | 26/40 | 26/27 | 30/48 |
| outcome_only | primary | 31/40 | 31/34 | 37/48 |
| outcome_only | independent | 33/40 | 33/34 | 39/48 |
| outcome_only | normalized_aligned | 19/40 | 19/20 | 20/48 |
| outcome_only | frozen_private_slot | 38/40 | 38/40 | 46/48 |
| observed_work | blind_aligned | 10/12 | 10/10 | 11/14 |
| observed_work | primary | 10/12 | 10/10 | 11/14 |
| observed_work | independent | 11/12 | 11/11 | 12/14 |
| observed_work | normalized_aligned | 5/12 | 5/5 | 5/14 |
| observed_work | frozen_private_slot | 11/12 | 11/12 | 13/14 |

> 公开版省略逐项记录。

## Stage B2 workload

Each of the two providers has 151 unique standalone tasks, 149 unique pairs against Cached_b and 3 direct Full–NoHistory pairs. Total **303 unique tasks, 606 provider judgments**. Identical released text within an episode-condition shares a judgment under the locked panel protocol.

The machine-readable summary contains all per-episode slot comparisons, release hashes, guard verdicts, token usage and control evidence.
