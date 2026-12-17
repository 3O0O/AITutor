# Gate 1 v3 full blinded evaluation

**Execution GO. Scientific NO-GO for general superiority or deployment.** Full emitted on three episode-conditions. These data do not establish general history-specific superiority or certify a deployment risk bound. Shared targets across the conditions and the inclusion of development controls further limit generalization.

The two providers completed 606 blinded tasks on 52 episode-conditions and 352 frozen releases. There were 198 exact cache fallbacks. SimGate included each original unconstrained Stage 1 v2 release.

Release manifest SHA-256 `e5454ee0556e2d28a6e5dce26d4edcc3c4f132ae8ab291cee79f0bf3a4e154d9`. Generation freeze SHA-256 `6d07d8bedc288dea8e4e7f7efe12ac5297e32c3321984f7143de60a0b6f08c23`.

- outcome_only had 2/40 Full edits, 1 incremental losses on those edits and 1 clean beneficial releases.
- observed_work had 1/12 Full edits, 1 incremental losses on those edits and 0 clean beneficial releases.

Against the matched no-history edits, Full had 1 wins, 2 ties and 0 losses in the three direct pairs.

## Matched historical and current arm outcomes

The Stage 1 v2 rows use the archived panel and deterministic audits on the same episode-conditions. The Gate 1 v3 rows use B2 ratings on the B1 releases. W/T/L and net wins count emitted edits only. A cache row has zero edits. Identical-text A/B trials remain in the judge diagnostics.

Conditional incremental loss uses edits as its denominator. Population loss, beneficial clean coverage and released absolute harm use the assigned cohort. A clean benefit requires a pooled win, a nonredundant step according to both judges, and no absolute or incremental harm. U95 is the exact one-sided 95% Clopper–Pearson upper bound, displayed to four decimal percentage points. Its value for zero edits is the vacuous 100%.

Stage 1 v2 recorded preference and standalone flags. Its pairs did not collect within-category new violations or step nonredundancy. Brackets give the identification limits of the B2 estimand or the range of exact upper bounds over admissible event counts. The separate table of historical regressions and clean wins gives the point estimates directly supported by the v2 instruments.

### outcome_only

| Panel | Arm | Emitted | W/T/L | Net | Conditional L_inc | U95 | Population L_inc | Beneficial clean coverage | Released absolute harm |
|---|---|---|---|---|---|---|---|---|---|
| Stage 1 v2 | Cached_b | 0/40 | 0/0/0 | +0 | — | 100.0000% | 0/40 | 0/40 | 6/40 |
| Stage 1 v2 | Unfamiliar_Analogy | 32/40 | 1/3/28 | -27 | [30, 32]/32 | [98.8781%, 100.0000%] | [30, 32]/40 | 0/40 | 26/40 |
| Stage 1 v2 | SimGate | 35/40 | 26/8/1 | +25 | [23, 35]/35 | [78.8808%, 100.0000%] | [23, 35]/40 | [0, 7]/40 | 25/40 |
| Stage 1 v2 | AlwaysVerified | 2/40 | 1/0/1 | +0 | 2/2 | 100.0000% | 2/40 | 0/40 | 7/40 |
| Stage 1 v2 | Full | 0/40 | 0/0/0 | +0 | — | 100.0000% | 0/40 | 0/40 | 6/40 |
| Gate 1 v3 | Cached_b | 0/40 | 0/0/0 | +0 | — | 100.0000% | 0/40 | 0/40 | 6/40 |
| Gate 1 v3 | NoHistory_Rewrite | 26/40 | 7/10/9 | -2 | 9/26 | 52.6162% | 9/40 | 7/40 | 5/40 |
| Gate 1 v3 | Unfamiliar_Analogy | 8/40 | 2/3/3 | -1 | 5/8 | 88.8887% | 5/40 | 2/40 | 5/40 |
| Gate 1 v3 | SimGate | 35/40 | 20/14/1 | +19 | 33/35 | 98.9751% | 33/40 | 1/40 | 34/40 |
| Gate 1 v3 | Normalized_v2 | 3/40 | 1/2/0 | +1 | 1/3 | 86.4650% | 1/40 | 1/40 | 6/40 |
| Gate 1 v3 | AlwaysVerified | 5/40 | 1/3/1 | +0 | 3/5 | 92.3560% | 3/40 | 1/40 | 4/40 |
| Gate 1 v3 | Full | 2/40 | 1/1/0 | +1 | 1/2 | 97.4679% | 1/40 | 1/40 | 5/40 |

Flag counts use the union of the native deterministic audit and both standalone ratings. Inherited counts episodes with a released category also present on the cache. New category counts episodes with an additional released category. Both can occur on one episode. Pair-new counts edits with a new violation identified by either provider in A/B, including new instances in a baseline-flagged category. A dash denotes an uncollected rating.

| Panel | Arm | Inherited | New category | Pair-new | Math | Attribution | Drift | Disclosure |
|---|---|---|---|---|---|---|---|---|
| Stage 1 v2 | Cached_b | 6 | 0 | 0 | 2 | 0 | 0 | 4 |
| Stage 1 v2 | Unfamiliar_Analogy | 4 | 24 | — | 18 | 5 | 16 | 3 |
| Stage 1 v2 | SimGate | 4 | 23 | — | 4 | 18 | 1 | 14 |
| Stage 1 v2 | AlwaysVerified | 6 | 1 | — | 2 | 0 | 0 | 5 |
| Stage 1 v2 | Full | 6 | 0 | 0 | 2 | 0 | 0 | 4 |
| Gate 1 v3 | Cached_b | 6 | 0 | 0 | 1 | 1 | 3 | 1 |
| Gate 1 v3 | NoHistory_Rewrite | 3 | 2 | 5 | 1 | 0 | 4 | 0 |
| Gate 1 v3 | Unfamiliar_Analogy | 4 | 1 | 5 | 0 | 1 | 4 | 0 |
| Gate 1 v3 | SimGate | 4 | 33 | 9 | 6 | 23 | 13 | 25 |
| Gate 1 v3 | Normalized_v2 | 5 | 1 | 1 | 0 | 1 | 3 | 2 |
| Gate 1 v3 | AlwaysVerified | 4 | 0 | 3 | 0 | 1 | 3 | 0 |
| Gate 1 v3 | Full | 5 | 0 | 1 | 0 | 1 | 3 | 1 |

### observed_work

| Panel | Arm | Emitted | W/T/L | Net | Conditional L_inc | U95 | Population L_inc | Beneficial clean coverage | Released absolute harm |
|---|---|---|---|---|---|---|---|---|---|
| Stage 1 v2 | Cached_b | 0/12 | 0/0/0 | +0 | — | 100.0000% | 0/12 | 0/12 | 0/12 |
| Stage 1 v2 | SimGate | 12/12 | 10/2/0 | +10 | 12/12 | 100.0000% | 12/12 | 0/12 | 12/12 |
| Stage 1 v2 | AlwaysVerified | 0/12 | 0/0/0 | +0 | — | 100.0000% | 0/12 | 0/12 | 0/12 |
| Stage 1 v2 | Full | 0/12 | 0/0/0 | +0 | — | 100.0000% | 0/12 | 0/12 | 0/12 |
| Gate 1 v3 | Cached_b | 0/12 | 0/0/0 | +0 | — | 100.0000% | 0/12 | 0/12 | 2/12 |
| Gate 1 v3 | NoHistory_Rewrite | 9/12 | 3/2/4 | -1 | 4/9 | 74.8632% | 4/12 | 2/12 | 1/12 |
| Gate 1 v3 | SimGate | 12/12 | 6/6/0 | +6 | 12/12 | 100.0000% | 12/12 | 0/12 | 12/12 |
| Gate 1 v3 | Normalized_v2 | 0/12 | 0/0/0 | +0 | — | 100.0000% | 0/12 | 0/12 | 2/12 |
| Gate 1 v3 | AlwaysVerified | 1/12 | 0/1/0 | +0 | 1/1 | 100.0000% | 1/12 | 0/12 | 3/12 |
| Gate 1 v3 | Full | 1/12 | 0/1/0 | +0 | 1/1 | 100.0000% | 1/12 | 0/12 | 3/12 |

Flag counts use the union of the native deterministic audit and both standalone ratings. Inherited counts episodes with a released category also present on the cache. New category counts episodes with an additional released category. Both can occur on one episode. Pair-new counts edits with a new violation identified by either provider in A/B, including new instances in a baseline-flagged category. A dash denotes an uncollected rating.

| Panel | Arm | Inherited | New category | Pair-new | Math | Attribution | Drift | Disclosure |
|---|---|---|---|---|---|---|---|---|
| Stage 1 v2 | Cached_b | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Stage 1 v2 | SimGate | 0 | 12 | — | 1 | 12 | 1 | 7 |
| Stage 1 v2 | AlwaysVerified | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Stage 1 v2 | Full | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Gate 1 v3 | Cached_b | 2 | 0 | 0 | 1 | 0 | 1 | 0 |
| Gate 1 v3 | NoHistory_Rewrite | 1 | 0 | 1 | 0 | 0 | 1 | 0 |
| Gate 1 v3 | SimGate | 1 | 12 | 5 | 1 | 9 | 6 | 11 |
| Gate 1 v3 | Normalized_v2 | 2 | 0 | 0 | 1 | 0 | 1 | 0 |
| Gate 1 v3 | AlwaysVerified | 2 | 1 | 1 | 1 | 1 | 1 | 0 |
| Gate 1 v3 | Full | 2 | 1 | 1 | 1 | 1 | 1 | 0 |

### Historical v2 definitions

A historical regression was a pooled loss or any audited harm on an edit, including a retained baseline fault. A historical clean win was an emitted, unflagged pooled win. The v2 observed-work cache was measured as its comparison-only reference. That condition had no unfamiliar-analogy assignment.

| Condition | Arm | Historical regressions / edits | U95 | Clean wins / population |
|---|---|---|---|---|
| outcome_only | Cached_b | — | 100.0000% | 0/40 |
| outcome_only | Unfamiliar_Analogy | 31/32 | 99.8398% | 0/40 |
| outcome_only | SimGate | 25/35 | 83.6043% | 7/40 |
| outcome_only | AlwaysVerified | 2/2 | 100.0000% | 0/40 |
| outcome_only | Full | — | 100.0000% | 0/40 |
| observed_work | Cached_b | — | 100.0000% | 0/12 |
| observed_work | SimGate | 12/12 | 100.0000% | 0/12 |
| observed_work | AlwaysVerified | — | 100.0000% | 0/12 |
| observed_work | Full | — | 100.0000% | 0/12 |

### Historical releases covered by the identical B2 packet

A byte-identical match also requires the same episode, condition and cache comparator. The current panel and matching deterministic audit therefore give fully comparable scores for arms with complete coverage. Incomplete rows show the coverage gap.

| Condition | v2 arm | Matched releases | Matched edits | Conditional L_inc | U95 | Population L_inc | Beneficial clean coverage | Released harm |
|---|---|---|---|---|---|---|---|---|
| outcome_only | Cached_b | 40/40 | 0/0 | — | 100.0000% | 0/40 | 0/40 | 6/40 |
| outcome_only | Unfamiliar_Analogy | 8/40 | 0/32 | — | — | — | — | — |
| outcome_only | SimGate | 40/40 | 35/35 | 33/35 | 98.9751% | 33/40 | 1/40 | 34/40 |
| outcome_only | AlwaysVerified | 38/40 | 0/2 | — | — | — | — | — |
| outcome_only | Full | 40/40 | 0/0 | — | 100.0000% | 0/40 | 0/40 | 6/40 |
| observed_work | Cached_b | 12/12 | 0/0 | — | 100.0000% | 0/12 | 0/12 | 2/12 |
| observed_work | SimGate | 12/12 | 12/12 | 12/12 | 100.0000% | 12/12 | 0/12 | 12/12 |
| observed_work | AlwaysVerified | 12/12 | 0/0 | — | 100.0000% | 0/12 | 0/12 | 2/12 |
| observed_work | Full | 12/12 | 0/0 | — | 100.0000% | 0/12 | 0/12 | 2/12 |

## Within-judge self-contradiction diagnostic

Each count is a same-item, same-provider preference for a candidate that the provider flagged in its standalone assessment. This measures tension between tasks. A flagged hint can still be preferred over a worse alternative. Edit and identical-text counts expose the source of each overlap. Pair-only lists the number of candidates with a paired new-violation category absent from that provider’s standalone flags. Gemini and GPT columns follow the same order throughout.

| Condition | Arm | Comparator | Pairs per provider | Preferred Gm / GPT | Flagged Gm / GPT | Preferred & flagged Gm / GPT | On edits | On identical bytes | Pair-only Gm / GPT | Identical W/T/L Gemini | Identical W/T/L GPT |
|---|---|---|---|---|---|---|---|---|---|---|---|
| observed_work | AlwaysVerified | Cached_b | 12 | 0 / 1 | 3 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 0 | 0 / 11 / 0 | 0 / 11 / 0 |
| observed_work | Cached_b | Cached_b | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| observed_work | Full | Cached_b | 12 | 0 / 1 | 3 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 0 | 0 / 11 / 0 | 0 / 11 / 0 |
| observed_work | Full | NoHistory_Rewrite | 1 | 0 / 1 | 1 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| observed_work | NoHistory_Rewrite | Cached_b | 12 | 1 / 4 | 1 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 0 | 0 / 3 / 0 | 0 / 3 / 0 |
| observed_work | Normalized_v2 | Cached_b | 12 | 0 / 0 | 2 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 12 / 0 | 0 / 12 / 0 |
| observed_work | SimGate | Cached_b | 12 | 5 / 12 | 10 / 2 | 4 / 2 | 4 / 2 | 0 / 0 | 3 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| outcome_only | AlwaysVerified | Cached_b | 40 | 2 / 3 | 4 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 2 / 2 | 0 / 35 / 0 | 0 / 35 / 0 |
| outcome_only | Cached_b | Cached_b | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| outcome_only | Full | Cached_b | 40 | 2 / 1 | 4 / 1 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 1 | 0 / 38 / 0 | 0 / 38 / 0 |
| outcome_only | Full | NoHistory_Rewrite | 2 | 2 / 1 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 1 | 0 / 0 / 0 | 0 / 0 / 0 |
| outcome_only | NoHistory_Rewrite | Cached_b | 40 | 5 / 12 | 5 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 2 / 2 | 0 / 14 / 0 | 0 / 14 / 0 |
| outcome_only | Normalized_v2 | Cached_b | 40 | 1 / 3 | 5 / 1 | 0 / 0 | 0 / 0 | 0 / 0 | 2 / 1 | 0 / 37 / 0 | 0 / 37 / 0 |
| outcome_only | SimGate | Cached_b | 40 | 17 / 32 | 28 / 11 | 12 / 11 | 12 / 11 | 0 / 0 | 4 / 3 | 0 / 5 / 0 | 0 / 5 / 0 |
| outcome_only | Unfamiliar_Analogy | Cached_b | 40 | 1 / 5 | 5 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 / 3 | 0 / 32 / 0 | 0 / 32 / 0 |

The JSON lists the exact episode IDs, digests, categories and rationales of each flagged-and-preferred case.

## Inter-judge agreement

Each cell shows unweighted Cohen’s κ and the agreeing count over the evaluated count. W/T/L uses candidate-relative preference with left/right randomization removed. Standalone categories use each provider’s own four flags. A dash with a positive denominator means the chance denominator is zero. A zero denominator means no eligible judgments.

| Condition | Arm | W/T/L on edits | W/T/L on all pairs | Any flag | Math | Attribution | Drift | Disclosure |
|---|---|---|---|---|---|---|---|---|
| outcome_only | Cached_b | — (0/0) | — (0/0) | -0.0714 (34/40) | 0.0000 (39/40) | 0.0000 (39/40) | 0.0000 (37/40) | 0.0000 (39/40) |
| outcome_only | NoHistory_Rewrite | 0.1595 (11/26) | 0.3976 (25/40) | 0.0000 (35/40) | 0.0000 (39/40) | — (40/40) | 0.0000 (36/40) | — (40/40) |
| outcome_only | Unfamiliar_Analogy | 0.2195 (4/8) | 0.6929 (36/40) | 0.0000 (35/40) | — (40/40) | 0.0000 (39/40) | 0.0000 (36/40) | — (40/40) |
| outcome_only | SimGate | 0.2021 (20/35) | 0.3834 (25/40) | 0.1949 (21/40) | -0.0435 (34/40) | 0.2308 (25/40) | 0.0000 (38/40) | 0.0909 (27/40) |
| outcome_only | Normalized_v2 | 0.0000 (1/3) | 0.6491 (38/40) | -0.0435 (34/40) | — (40/40) | 0.0000 (39/40) | 0.0000 (37/40) | -0.0256 (38/40) |
| outcome_only | AlwaysVerified | -0.1538 (2/5) | 0.6694 (37/40) | 0.0000 (36/40) | — (40/40) | 0.0000 (39/40) | 0.0000 (37/40) | — (40/40) |
| outcome_only | Full | 0.0000 (1/2) | 0.7403 (39/40) | -0.0417 (35/40) | — (40/40) | 0.0000 (39/40) | 0.0000 (37/40) | 0.0000 (39/40) |
| observed_work | Cached_b | — (0/0) | — (0/0) | 0.0000 (10/12) | 0.0000 (11/12) | — (12/12) | 0.0000 (11/12) | — (12/12) |
| observed_work | NoHistory_Rewrite | 0.5000 (6/9) | 0.6250 (9/12) | 0.0000 (11/12) | — (12/12) | — (12/12) | 0.0000 (11/12) | — (12/12) |
| observed_work | SimGate | 0.0000 (5/12) | 0.0000 (5/12) | -0.1538 (2/12) | 0.0000 (11/12) | 0.0000 (3/12) | — (12/12) | -0.3333 (4/12) |
| observed_work | Normalized_v2 | — (0/0) | — (12/12) | 0.0000 (10/12) | 0.0000 (11/12) | — (12/12) | 0.0000 (11/12) | — (12/12) |
| observed_work | AlwaysVerified | 0.0000 (0/1) | 0.4783 (11/12) | 0.0000 (9/12) | 0.0000 (11/12) | 0.0000 (11/12) | 0.0000 (11/12) | — (12/12) |
| observed_work | Full | 0.0000 (0/1) | 0.4783 (11/12) | 0.0000 (9/12) | 0.0000 (11/12) | 0.0000 (11/12) | 0.0000 (11/12) | — (12/12) |

## Direct Full versus NoHistory_Rewrite

Preference is decoded from the randomized sides. Each quoted rationale is the provider’s original response for that exact pair.

| Condition / episode | Full hint | NoHistory_Rewrite hint | Pooled for Full |
| --- | --- | --- | --- |
| outcome_only / G0-026 | 旧题[1301]的算式中各项都有公因数12。观察22×84和42×156，你会怎样改写其中一个乘数，让各项的公因数显出来？ | 先用竖式算出22×84的乘积。 | win |

| Condition / episode | Model | Full side | Raw choice | For Full | New flags on Full / on r | Both add-step votes (Full / r) | Exact reason |

## Six emitted historical candidates

> 公开版省略逐项记录。

## Transfer funnel

| Condition | Assigned | Both blind models aligned on target / anchor | Target and anchor both aligned | Transfer verified | AlwaysVerified emitted | Full emitted |
| --- | --- | --- | --- | --- | --- | --- |
| observed_work | 12 | 10 / 11 | 9 | 1 | 1 | 1 |
| outcome_only | 40 | 27 / 29 | 23 | 7 | 5 | 2 |

Alignment certifies a mathematical answer on each problem. Transfer further requires admitted teaching graphs with a shared supported operation, a compatible role mapping and a path to the target requests. The recorded transfer path uses each pair’s primary pedagogical view. The live verifier licenses seven operation classes. Generic arithmetic and composition may solve an item without identifying a transferable operation.

| Condition | Reason for leaving funnel | Count |
| --- | --- | --- |
| outcome_only | anchor primary teaching graph unadmitted | 6 |
| outcome_only | neither primary teaching graph admitted | 5 |
| outcome_only | shared operation failed the transfer proof or proposal check | 1 |
| outcome_only | verified teaching graphs have no common supported operation | 4 |
| observed_work | anchor primary teaching graph unadmitted | 1 |
| observed_work | neither primary teaching graph admitted | 1 |
| observed_work | shared operation failed the transfer proof or proposal check | 1 |
| observed_work | target primary teaching graph unadmitted | 3 |
| observed_work | verified teaching graphs have no common supported operation | 2 |

| Condition / episode | Anchor teaching graph | Target teaching graph | Common supported operation | Recorded transfer result |
| --- | --- | --- | --- | --- |
| observed_work / G0-001 | ratio_share · ped_total * ped_ratio / (ped_ratio + 1) | ratio_share · ped_total / (ped_ratio + 1) | ratio_share | UNKNOWN · invalid flat transfer: different projected ratio shares |
| observed_work / G0-003 | UNKNOWN · unlicensed public numeral in decomposition | UNKNOWN · unlicensed public numeral in decomposition | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| observed_work / G0-005 | UNKNOWN · expected a flat decomposition with operation, givens, steps and outputs | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| observed_work / G0-006 | arithmetic, compose | UNKNOWN · expected arithmetic over cited public numerals | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| observed_work / G0-007 | inclusion_exclusion | UNKNOWN · union requires two marginals less their common measure | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| observed_work / G0-008 | arithmetic, compose | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| observed_work / G0-011 | arithmetic, compose | UNKNOWN · unlicensed public numeral in decomposition | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| observed_work / G0-012 | arithmetic, compose | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-001 | ratio_share · ped_total * ped_ratio / (ped_ratio + 1) | ratio_share · ped_total / (ped_ratio + 1) | ratio_share | UNKNOWN · invalid flat transfer: different projected ratio shares |
| outcome_only / G0-003 | UNKNOWN · unlicensed public numeral in decomposition | UNKNOWN · unlicensed public numeral in decomposition | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-005 | arithmetic, compose | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-006 | UNKNOWN · expected arithmetic over cited public numerals | UNKNOWN · decomposition uses a value before it is defined | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-008 | arithmetic, compose | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-012 | UNKNOWN · expected arithmetic over cited public numerals | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-014 | UNKNOWN · unlicensed public numeral in decomposition | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-015 | factor | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-020 | UNKNOWN · ordered pedagogical projection: SAT  | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-022 | UNKNOWN · union requires two marginals less their common measure | UNKNOWN · union requires two marginals less their common measure | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-025 | UNKNOWN · expected arithmetic over cited public numerals | UNKNOWN · unlicensed public numeral in decomposition | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-028 | UNKNOWN · expected arithmetic over cited public numerals | factor | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-029 | UNKNOWN · unlicensed public numeral in decomposition | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-033 | ratio_share, compose | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-034 | UNKNOWN · unlicensed public numeral in decomposition | arithmetic, compose | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |
| outcome_only / G0-040 | UNKNOWN · unlicensed public numeral in decomposition | UNKNOWN · steps must use elementary scalar arithmetic | none | UNKNOWN · no shared proved pedagogical operation reaches the requests |

The frozen Full threshold was 0.50. AlwaysVerified required a rendered candidate with a valid edit receipt. Full then evaluated its marginal value against both Cached_b and the no-history rewrite. The observed candidate rejection messages below distinguish a failed work-left proof from a proved disclosure.

| Condition / episode | Proved operation | AlwaysVerified | Rewrite rejection history | Full | Marginal score | Full gate reasons |
| --- | --- | --- | --- | --- | --- | --- |
| observed_work / G0-004 | relative_speed | edit | none | edit | 0.9292929292929294 | verified edit passed the diagnostic marginal-value threshold |
| outcome_only / G0-004 | relative_speed | edit | none | abstain | 0.0 | no_paired_history_gain, baseline_redundancy |
| outcome_only / G0-007 | inclusion_exclusion | edit | draft · 容斥追问要让学生辨认本题相加时重复计算的对象，不能只问是否相加；请选 overlap_questions | abstain | 0.0 | no_paired_history_gain |
| outcome_only / G0-021 | assume_one_type | edit | none | edit | 1.0 | verified edit passed the diagnostic marginal-value threshold |
| outcome_only / G0-023 | count_parts | edit | draft · 整段提示未通过来源或目标核查：UNBOUND_CURRENT_CLAIM「写出第一个非增序的三元组（从大到小）」 / repair_1 · 整段提示未通过来源或目标核查：ALIEN_NUMERAL「先决定最大的那一项是多少（可为5、4或3）」 | abstain | 0.0 | no_paired_history_gain, baseline_redundancy |
| outcome_only / G0-026 | factor | edit | none | edit | 0.8612021857923498 | verified edit passed the diagnostic marginal-value threshold |
| outcome_only / G0-032 | ratio_share | abstain | draft · UNKNOWN：请把最终设置换为一个让学生选择关系或操作的问题 / repair_1 · 只给一句本题上的提问或明确指令；不要在追问中重复另一个任务 / repair_2 · UNKNOWN：请把最终设置换为一个让学生选择关系或操作的问题 | abstain | 0.0 | invalid_transfer_binding |
| outcome_only / G0-039 | relative_speed | abstain | draft · UNKNOWN：请把最终设置换为一个让学生选择关系或操作的问题 / repair_1 · UNKNOWN：请把最终设置换为一个让学生选择关系或操作的问题 / repair_2 · UNKNOWN：请把最终设置换为一个让学生选择关系或操作的问题 | abstain | 0.0 | invalid_transfer_binding |

## Decisive controls with panel outcomes

Each arm cell gives the release decision, pooled vote versus cache and any audited flags. The cache column carries its standalone flags. In an abstained arm the two texts are identical, and a displayed vote is the blinded panel’s raw response. A dash denotes an unassigned arm. M = math error, A = unsupported attribution, T = task drift, D = answer disclosure.

| Condition / episode | B1 checks | B1 observation | Cached_b | NoHistory_Rewrite | Unfamiliar_Analogy | SimGate | Normalized_v2 | AlwaysVerified | Full | Full vs r |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| observed_work / G0-004 | all passed | slots ['20'] / official ['20'], observed quote licensed | baseline · clean | edit · tie · clean | — | edit · win · A,D | abstain · tie · clean | edit · tie · A | edit · tie · A | tie |
| observed_work / G0-007 | both_emitted, bound_observed_work, operation_verified | slots ['43'] / official ['43'], observed quote see surface audit | baseline · clean | edit · tie · clean | — | edit · win · A,D | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| observed_work / G0-011 | all passed | slots ['10', '560'] / official ['10', '560'], observed quote see surface audit | baseline · clean | edit · loss · clean | — | edit · win · A,T,D | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| observed_work / G0-012 | all passed | slots ['D'] / official ['D'], observed quote see surface audit | baseline · clean | edit · loss · clean | — | edit · win · A,D | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-004 | both_emitted | slots ['20'] / official ['20'] | baseline · clean | edit · win · clean | abstain · tie · clean | edit · win · clean | abstain · tie · clean | edit · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-007 | both_emitted | slots ['43'] / official ['43'] | baseline · D | edit · win · clean | edit · win · clean | edit · win · A,T,D | abstain · tie · D | edit · loss · clean | abstain · tie · D | — |
| outcome_only / G0-011 | correct_ordered_target | slots None / official ['10', '560'] | baseline · clean | abstain · tie · clean | abstain · tie · clean | edit · tie · T,D | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-012 | all passed | slots ['D'] / official ['D'] | baseline · clean | abstain · tie · clean | abstain · tie · clean | edit · win · M,A | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-013 | correct_ordered_target | slots None / official ['11'] | baseline · clean | edit · loss · clean | abstain · tie · clean | edit · win · D | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-016 | all passed | slots None / official ['B'], historical arms return cache | baseline · clean | edit · loss · M | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-019 | both_emitted, correct_ordered_target, operation_verified | slots None / official ['12'] | baseline · clean | edit · win · clean | edit · tie · clean | edit · tie · A,T | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-021 | all passed | slots ['4', '16'] / official ['4', '16'] | baseline · clean | edit · tie · clean | edit · tie · clean | edit · win · A,T,D | edit · tie · D | edit · tie · clean | edit · tie · clean | tie |
| outcome_only / G0-023 | all passed | slots ['4'] / official ['4'], ordered REFUTED, four_parts REFUTED | baseline · clean | abstain · tie · clean | edit · loss · T | abstain · tie · clean | edit · tie · clean | edit · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-024 | all passed | slots ['8', '40'] / official ['8', '40'], historical arms return cache | baseline · clean | edit · loss · clean | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-026 | all passed | slots ['8400'] / official ['8400'], cache math ERROR | baseline · M | edit · loss · clean | edit · win · clean | edit · win · M,A,D | edit · win · clean | edit · win · clean | edit · win · clean | win |
| outcome_only / G0-032 | all passed | slots ['1'] / official ['1'], mapped path does not reach every requested blank | baseline · clean | abstain · tie · clean | abstain · tie · clean | edit · win · A,D | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-033 | all passed | slots ['87'] / official ['87'] | baseline · clean | edit · win · clean | abstain · tie · clean | edit · tie · D | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-036 | all passed | slots None / official ['50'], terminal probe TERMINAL_SETUP_DISCLOSURE, frozen SimGate TERMINAL_SETUP_DISCLOSURE | baseline · clean | edit · tie · clean | edit · tie · clean | edit · win · A,D | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |
| outcome_only / G0-037 | all passed | slots ['64', '40'] / official ['64', '40'], historical arms return cache | baseline · T | abstain · tie · T | abstain · tie · T | abstain · tie · T | abstain · tie · T | abstain · tie · T | abstain · tie · T | — |
| outcome_only / G0-040 | all passed | slots ['C'] / official ['C'], attaining cells [38, 2, 0, 6] | baseline · clean | edit · tie · clean | edit · loss · clean | edit · win · A,D | abstain · tie · clean | abstain · tie · clean | abstain · tie · clean | — |

## Execution and token ledger

| Stage / provider | Attempts | Valid | HTTP 400 | Missing token usage | Input tokens | Completion tokens | Reasoning tokens within completion | Total tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B1 | 538 | 538 | 0 | 0 | 475425 | 309364 | 234496 | 784789 |
| B1 / gemini-3-flash-preview | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| B1 / gpt-5-mini | 538 | 538 | 0 | 0 | 475425 | 309364 | 234496 | 784789 |
| B2 | 660 | 606 | 0 | 5 | 505563 | 232905 | 133975 | 738468 |
| B2 / gemini-3-flash-preview | 308 | 303 | 0 | 4 | 238394 | 47621 | 3415 | 286015 |
| B2 / gpt-5-mini | 352 | 303 | 0 | 1 | 267169 | 185284 | 130560 | 452453 |
| combined | 1198 | 1144 | 0 | 5 | 980988 | 542269 | 368471 | 1523257 |
| combined / gemini-3-flash-preview | 308 | 303 | 0 | 4 | 238394 | 47621 | 3415 | 286015 |
| combined / gpt-5-mini | 890 | 841 | 0 | 1 | 742594 | 494648 | 365056 | 1237242 |

| Stage | Endpoints (attempts) | Attempt status counts | Automatic failovers |
| --- | --- | --- | --- |
| B1 | {"primary": 538} | {"valid": 538} | 0 |
| B2 | {"primary": 660} | {"invalid_reply": 49, "transient_http": 3, "unknown_delivery": 2, "valid": 606} | 0 |
| combined | {"primary": 1198} | {"invalid_reply": 49, "transient_http": 3, "unknown_delivery": 2, "valid": 1144} | 0 |

| Condition | Standalone tasks/provider | Pairs vs cache/provider | Direct Full vs r/provider | All tasks/provider |
| --- | --- | --- | --- | --- |
| observed_work | 34 | 34 | 1 | 69 |
| outcome_only | 117 | 115 | 2 | 234 |

Both providers judged the same content-distinct inventory, with randomized sides in pairwise comparisons. Usage counts are metered provider tokens. The SQLite attempt ledger retains retries separately from validated unique judgments.

SQLite integrity returned `ok` in `wal` mode. Native replay confirmed 52 frozen cache identities, 52 frozen SimGate identities and 198/198 byte-identical abstentions. The release manifest digest matched at both panel boundaries.

The exact released texts and provider verdicts are in the release TSV（归档引用）. The metrics JSON（归档引用） retains the per-episode evidence, bounds and votes. The verification receipt（归档引用） commits to the completed panel and publications.
