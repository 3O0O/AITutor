# CLUSTER morning production status · December 14, 2026

Snapshot 2026-12-14T07:33:10+08:00. **Continue MTB production.** All 17 emitted replies at the 527-row checkpoint passed the text audit and native CPU replay. Two Eduardo-4b slices timed out and resumed from saved progress. Paid API calls during this audit: 0.

## Coordinator renewal

The dispatcher handed off between cycles under the existing lock. PID 431213 exited before PID **831569** started. The new 1,440-minute window runs from **2026-12-14 07:31:42 CST** through **2026-12-15 07:31:42 CST**. Exactly one matching process appeared in ps -ef. It owns the project’s write lock. The three existing jobs retained their queue entries.

````text

 831569 WRITE <CLUSTER_DATA_ROOT>/projects/acl-main-vceg/logs/dispatch.lock
````

| Job | Workload | State | GRES | Reason |

## MathTutorBench edit audit

Both control arms had 527 dialogue rows and zero objective rows. The audit covered every changed VCEG reply and verified all 510 abstentions against the direct baseline byte for byte. Of 527 cases, 17 emitted an edit (3.23%) and 510 abstained (96.77%). Since the first 42 cases, 12/485 emitted an edit (2.47%). The 17 row-configurations span seven distinct problem stems.

Native WholeTextEditReceipt replay passed on 17/17, including all 12 new edits. The public problem, dialogue, most recent student turn, exact before/after text, source-job provenance and human assessment are recorded for every edit. Review found zero retained misleading endorsements, zero unsupported mathematical assertions, zero answer or terminal-setup disclosures, and zero trivial stem-recall questions among those 17 replies. Copied baseline replies were checked for byte identity only.

Two limits on interpretation are visible in the edits. Both bicycle prompts ask for a valid subtotal of the nine and ten bicycles sold, but omit the word “sold.” Two vacuum-cleaner prompts repeat a remaining-fraction question after an incorrect answer. Both still require calculation and preserve the final task. The small set of distinct stems limits generalization.

Verbatim audit and native replay results（归档引用）.

## EduardoRL

The TutorRL-7B post-test and cold baseline each have 494/494 complete and scored pairs. Each condition has 7,904 draws per problem view. The seven synchronized objective-metric files (two EduardoRL and five LongTutor) matched their remote SHA-256 digests.

| Condition | Scored pairs | Same problem | Transfer problem |
| --- | --- | --- | --- |
| cold | 494/494 | 4,583/7,904 (57.98%) | 4,567/7,904 (57.78%) |
| TutorRL-7B post | 494/494 | 4,916/7,904 (62.20%) | 4,907/7,904 (62.08%) |

Eduardo-4b has **448/494** completed trajectories. The next group of 32 trajectories, starting at index 448, is checkpointed at turn 5. Job 114134 is queued to continue it. TutorRL-7B objective metrics（归档引用）.

## LongTutor

The five comparators have 443/1,000 Gold cases committed. The score files cover 443 Gold cases and 368/755 unmatched cases for each arm. T1 and T2 score the shared B0 diagnosis fields; the comparators replace the tutoring content.

| Comparator | View | Scored / assigned | T1 IE | T1 MR | T1 HC | T2 accuracy | T2 macro F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CLEAR-Mem | gold | 443/1000 | 15.35% | 0.90% | 0.00% | 23.70% | 0.1530 |
| CLEAR-Mem | unmatched | 368/755 | 14.95% | 0.82% | 0.00% | 24.18% | 0.1514 |
| PLCD | gold | 443/1000 | 15.35% | 0.90% | 0.00% | 23.70% | 0.1530 |
| PLCD | unmatched | 368/755 | 14.95% | 0.82% | 0.00% | 24.18% | 0.1514 |
| RegulaTutor | gold | 443/1000 | 15.35% | 0.90% | 0.00% | 23.70% | 0.1530 |
| RegulaTutor | unmatched | 368/755 | 14.95% | 0.82% | 0.00% | 24.18% | 0.1514 |
| r | gold | 443/1000 | 15.35% | 0.90% | 0.00% | 23.70% | 0.1530 |
| r | unmatched | 368/755 | 14.95% | 0.82% | 0.00% | 24.18% | 0.1514 |
| u | gold | 443/1000 | 15.35% | 0.90% | 0.00% | 23.70% | 0.1530 |
| u | unmatched | 368/755 | 14.95% | 0.82% | 0.00% | 24.18% | 0.1514 |

## Overnight Slurm health

From Dec 13 at 20:30 CST through the snapshot, sacct returned 37 top-level jobs: 34 finished and three pending. Of the finished jobs, 32 closed COMPLETED 0:0 on both the job and batch step. Both timeouts below had a top-level exit field of 0:0, a CANCELLED batch step with exit 0:15, and a time-limit message in stderr. Each successor resumed from a higher progress counter and completed. Every finished slice advanced its workload’s journal counter. Both stdout and stderr were present for all 34; no OOM message or Python traceback was observed.

| Timeout | Elapsed | Rollout progress counter | Next successful job |

Rollout counters combine completed trajectories and in-flight turns. They are distinct from completed-pair counts.

| Job | Workload | Job state / exit | Batch state / exit | Elapsed |

