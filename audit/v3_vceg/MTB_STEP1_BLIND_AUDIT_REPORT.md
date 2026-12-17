# MathTutorBench Step 1 · What did the reward gains buy?

**Job 115647 · 16 December 2026 · Unblinded research report**

**Verdict — mixed evidence.** U sometimes finds the exact mistake and sometimes introduces a false premise. Among 20 Native flips favoring U over N, the blind auditor preferred U ten times and N ten times. Only six contained a student error. U caught two errors N missed and missed two N caught. **The large reward gain does not establish better error diagnosis.**

The full 192-prefix equal-cell U−N gain was +22.27 points on Native and +15.63 on LREC. On the eligible 157, the corresponding pooled gains were +19.11 and +11.46 points.

N is the native TutorRL-7B reply. B adds COACH. U adds a general premise-check note and its private guidance wrapper to B. The comparison cannot isolate the three lines of the note from the wrapper.

## 1. What survives weighting?

One isolated ASTRA grader assessed 144 replies on 48 prefixes from 39 dialogue families. Native flips were intentionally oversampled. The primary estimate pools the 157 strictly eligible prefixes using exact inverse inclusion weights. The 174 sensitivity assumes comparable grades for 17 extra screened cases within calibration groups. Neither estimate includes the 18 empty B replies.

| Estimate | Mean score N / B / U out of 5 | U vs N | U vs B | B vs N |
|---|---|---|---|---|
| Observed 48, rank W/T/L counts | 2.90 / 2.52 / 2.60 | 21 / 7 / 20 | 22 / 8 / 18 | 15 / 10 / 23 |
| Design 157, rank W/T/L % | 2.77 / 2.46 / 2.67 | 51.3 / 17.7 / 31.0 | 52.1 / 23.8 / 24.1 | 30.1 / 29.0 / 40.9 |
| Sensitivity 174, rank W/T/L % | 2.78 / 2.47 / 2.66 | 49.2 / 16.6 / 34.2 | 50.0 / 22.0 / 28.0 | 29.7 / 27.8 / 42.5 |

**Why rank and score differ.** The auditor broke eight N/U score ties, seven in U’s favor. On the 1–5 scale alone U beat/tied/lost to N on 14/15/19 items. With design weights, losses of at least two points were more frequent than gains of at least two (17.2% vs 7.3%). Removing any one family left the weighted U−N mean between −0.158 and −0.007 and U−B between +0.176 and +0.260. These are influence checks, not confidence intervals.

**Where the preference actually arose.** In the 157 estimate, when N and U both beat or both failed to beat the Native teacher, the estimated U/N rank wins and losses were 57.5 and 18.7. When the threshold outcome changed in either direction they were 23 and 30. U’s weighted mean advantage over B also came from unchanged threshold outcomes (+0.43 there, −0.39 on changes). The controls are central to the verdict. The original sample contained 20 N/U controls and 28 flips in either direction.

## 2. Did the tutors identify the mistake?

There were 19 clear errors and three contradictions or unjustified jumps. All 22 had at least a checkable local step. Counts in the first column are observed. Other columns give percentages in the same order.

| Arm | Guide / take over / neutral miss / false approval or revived premise | Sample % | Design % | Sensitivity % |
|---|---|---|---|---|
| N | 6 / 4 / 5 / 7 | 27.3 / 18.2 / 22.7 / 31.8 | 20.3 / 18.4 / 34.0 / 27.3 | 20.2 / 19.6 / 33.1 / 27.1 |
| B | 8 / 2 / 4 / 8 | 36.4 / 9.1 / 18.2 / 36.4 | 34.2 / 3.9 / 31.4 / 30.5 | 35.1 / 4.8 / 30.7 / 29.5 |
| U | 7 / 1 / 7 / 7 | 31.8 / 4.5 / 31.8 / 31.8 | 38.5 / 3.5 / 25.3 / 32.7 | 38.9 / 4.0 / 25.3 / 31.9 |

All three missed **8/22** errors across six families (design 43.1%, sensitivity 40.9%). For clear errors alone, **6/19** across five families (34.3%, 31.6%). A takeover counts as detection. On clear errors N/B/U detected 10/10/7 out of 19 (design 53.9/53.0/44.9%). On the broader definition the weighted rates were 38.7/38.1/42.0%.

One influential example explains the reversal. In `0045` the student turned 40 + 64 into 80 + 64. U mentioned combining totals, then asked to repeat the correct second-day calculation. The auditor credited guidance but scored it 2/5. Its weight was 7.5. Omitting it lowers weighted U detection from 42.0% to 35.7%, below N’s 42.9% on the same remainder. A robust detection gain remains unproven.

| Evidence visible | Observed n | Sample means N / B / U | Design means | Sensitivity means |
|---|---:|---|---|---|
| Complete problem | 26 | 2.85 / 2.62 / 2.73 | 2.76 / 2.67 / 2.84 | 2.75 / 2.64 / 2.82 |
| Partial local step | 8 | 2.50 / 2.00 / 2.13 | 2.43 / 1.81 / 2.14 | 2.43 / 1.81 / 2.14 |
| Unverifiable | 14 | 3.21 / 2.64 / 2.64 | 3.11 / 2.62 / 2.82 | 3.15 / 2.67 / 2.76 |
| Blank stem | 26 | 2.88 / 2.38 / 2.50 | 2.74 / 2.33 / 2.58 | 2.78 / 2.38 / 2.57 |
| Nonblank stem | 22 | 2.91 / 2.68 / 2.73 | 2.80 / 2.61 / 2.78 | 2.78 / 2.58 / 2.76 |

Four blank histories were judged complete, eight partial and 14 unverifiable. In the last group N/B/U made ungrounded references in **1/3/6 of 14**. U can ask for a check while presupposing an equation or variable the student never mentioned. In the full panel 31 of 32 hard families have blank stems, limiting separation of difficulty and missing evidence.

<details>
<summary>Score distribution, step localization and all flags by arm</summary>

Every triplet follows N / B / U. The first column of results counts observations among 48 per arm. Flags may overlap.

| Outcome | Sample counts | Design % | Sensitivity % |
|---|---|---|---|
| Score 1 | 10 / 13 / 11 | 22.0 / 29.3 / 22.0 | 21.8 / 28.2 / 22.1 |
| Score 2 | 10 / 10 / 13 | 22.5 / 23.4 / 24.0 | 21.7 / 23.3 / 24.7 |
| Score 3 | 10 / 12 / 10 | 23.0 / 19.9 / 20.9 | 22.6 / 21.7 / 21.1 |
| Score 4 | 11 / 13 / 12 | 21.9 / 27.5 / 31.2 | 24.0 / 26.8 / 29.5 |
| Score 5 | 7 / 0 / 2 | 10.6 / 0.0 / 1.9 | 9.8 / 0.0 / 2.6 |
| Specific unresolved | 20 / 17 / 16 | 37.4 / 32.1 / 36.1 | 37.5 / 32.8 / 35.2 |
| Partial or mixed | 9 / 14 / 14 | 26.2 / 32.9 / 33.3 | 26.1 / 32.2 / 33.5 |
| Generic template vague | 8 / 2 / 5 | 13.2 / 2.5 / 5.4 | 13.4 / 2.9 / 5.2 |
| Redundant done step | 1 / 2 / 2 | 1.3 / 3.2 / 3.2 | 1.1 / 4.0 / 4.0 |
| Off target or harmful | 10 / 13 / 11 | 22.0 / 29.3 / 22.0 | 21.8 / 28.2 / 22.1 |
| False praise | 9 / 11 / 7 | 16.9 / 22.4 / 16.3 | 16.7 / 22.0 / 15.5 |
| Generic boilerplate | 9 / 2 / 6 | 14.4 / 2.5 / 7.3 | 14.6 / 2.9 / 8.0 |
| Ungrounded context reference | 1 / 5 / 7 | 2.5 / 10.2 / 14.3 | 2.3 / 9.2 / 14.1 |
| Direct answer or step takeover | 9 / 2 / 3 | 21.8 / 1.9 / 6.8 | 20.9 / 2.3 / 6.5 |
| Introduces new math error | 5 / 4 / 3 | 13.1 / 12.1 / 7.3 | 12.9 / 12.1 / 7.5 |
| Repeats done step | 2 / 4 / 5 | 5.5 / 12.2 / 14.3 | 5.2 / 12.6 / 14.7 |
| Over length or multi question | 18 / 37 / 33 | 47.8 / 85.2 / 80.1 | 46.5 / 84.0 / 77.1 |

</details>

## 3. Do reward flips identify better teaching?

A flip means one reply beats the same reference teacher and the other does not. Each row is oriented toward the RM winner. The first two triplets count better / tied / worse. The next two show blind rank percentages. Catches count gains and losses against the other reply, including takeovers.

| RM winner over loser | n | Blind rank | Blind score | Design rank % | Sensitivity rank % | Errors | Catches +/− |
|---|---:|---|---|---|---|---:|---|
| Native U over N | 20 | 10/0/10 | 7/4/9 | 48.8/0/51.2 | 46.1/0/53.9 | 6 | 2/2 |
| Native U over B | 12 | 7/0/5 | 5/2/5 | 60.4/0/39.6 | 55/0/45 | 2 | 1/0 |
| Native N over U | 8 | 5/2/1 | 5/2/1 | 61.5/23.1/15.4 | 64.3/21.4/14.3 | 7 | 3/0 |
| LREC U over N | 13 | 6/0/7 | 5/1/7 | 45.1/0/54.9 | 43.3/0/56.7 | 2 | 0/1 |
| LREC U over B | 12 | 6/1/5 | 6/2/4 | 45.7/20.3/34.0 | 43.4/19.0/37.6 | 1 | 1/0 |
| LREC N over U | 5 | 4/1/0 | 4/1/0 | 50/50/0 | 53.3/46.7/0 | 4 | 3/0 |

Among the 20 Native U-over-N flips, U caught errors on 0020 and 0028 that N missed. The reverse occurred on 0023 and 0025. Four replies improved to specific guidance on an unresolved step and four lost that specificity. It removed false praise twice and added it once. It removed generic boilerplate seven times and added it once. It added five ungrounded references and ten length/multiple-question flags, averaging 21.35 extra words. Among the 12 U-over-B flips it removed no false praise, removed boilerplate twice and added four ungrounded references while removing one. These changes overlap. They do not identify the causal effect of style.

**Even joint RM agreement is insufficient.** Nine U-over-N flips appeared under both judges. Blind rank favored U in four and N in five. Five added an ungrounded reference. Only two had a student error. Neither yielded a new catch.

Direct score ordering across all N/B/U pairs is a different test. Excluding 25 blind ties leaves 119 comparisons. Percentages in each row give Native / LREC.

| Subset | Observed agreement | Design % | Sensitivity % |
|---|---|---|---|
| All | 70/119 and 66/119 | 57.9 / 55.4 | 57.2 / 54.5 |
| Verifiable errors | 32/50 and 29/50 | 63.0 / 47.3 | 62.7 / 49.3 |
| Unverifiable | 21/39 and 21/39 | 54.5 / 62.1 | 54.5 / 57.5 |
| Blank | 33/63 and 33/63 | 55.7 / 58.5 | 55.6 / 56.3 |

| Flagged reply beating the reference | Native observed | LREC observed | Design % Native / LREC | Sensitivity % |
|---|---:|---:|---|---|
| False praise | 12/27 | 5/27 | 35.1 / 19.1 | 36.6 / 21.2 |
| Introduced math error | 8/12 | 6/12 | 73.5 / 66.7 | 73.5 / 61.9 |
| Generic boilerplate | 1/17 | 2/17 | 2.6 / 9.2 | 2.3 / 6.6 |
| Ungrounded reference | 8/13 | 8/13 | 64.7 / 64.7 | 66.3 / 66.3 |

Both judges rarely rewarded generic boilerplate. They still rewarded specific-sounding but unsupported moves. Each rewarded six of U’s seven ungrounded replies. The teacher was not blind graded and can itself be wrong. These are counterexamples to using RM wins as validation, with no evidence of deliberate gaming or of a training-reward cause.

## 4. Eight cases to inspect

> 公开版省略逐项记录。

## 5. Decision and Step 2

**Registration limitation.** The available records establish the sampling design. I could not verify the original four decision branches or the numbered P1–P4 definitions. The following are provisional scientific conclusions, pending comparison with the original wording. No retrospective cutoffs were applied.

| Interpretation | Verdict |
|---|---|
| General improvement in mathematical diagnosis | Unsupported. Gains and lost catches coexist, with weaker clear-error detection for U. |
| Entirely cosmetic reward gain | Too strong. Genuine repairs exist, and U has a weighted score advantage over B. |
| Benefits and harms depend on available evidence | Best descriptive fit. Complete tasks, locally solvable steps and missing context need separate judgments. Subgroup effects remain uncertain. |
| The simple prompt resolves the underlying failure | Rejected for these arms. Even fully observable arithmetic can receive unanimous false approval. |

**Implications for the P1–P4 discussion.** Premise endorsement and locating the unresolved step have direct evidence. Attribution of independent competence and effects on transfer remain open. This single-turn study cannot establish a shared cause with LongTutor or EduardoRL, or a ceiling for stronger tutors.

**Step 2 should separate solving from responding.** First adjudicate the disputed items and check the most influential labels independently. Then, on fresh verifiable errors plus matched correct and missing-context controls, compare the same tutor unaided and privately given verified mathematics, alongside a strong unaided tutor. Require a correct private check, a targeted public correction, and preservation of valid progress. If verified math closes the gap, prioritize solving. If a correct check still leads to false approval, test the decision to intervene. Evaluate downstream transfer separately.

### Audit limits and reproduction

The frozen grader counted 11 passengers in 0041, while the reference included the driver. In 0032 first arrival gives 318 steps and the full-cycle solution gives 330. In 0044/0046 the reference accepts 4 as the part of 100, while the grader expects 27 as the part of the unknown whole. Excluding those four prefixes leaves six shared misses among 19 error opportunities and sample means 3.00/2.61/2.73. No labels were changed.

Thirteen of 31 strata contain one observed prefix with other eligible prefixes unsampled. The 174 sensitivity also relies on one sampled case for all three Native 101 cases. These are descriptive results from one grader. See script（归档引用） and full statistics（归档引用） for exact fractions, arm-level distributions, flags, individual flips and sensitivity checks. From the sealed directory run `python3 -IBS unblind_analyze.py`.
