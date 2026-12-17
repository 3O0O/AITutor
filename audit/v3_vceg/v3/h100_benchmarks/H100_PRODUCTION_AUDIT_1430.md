# CLUSTER afternoon production audit

**Continue MathTutorBench production.** All five edits in the first two slices passed human review and native CPU receipt replay. Job 113594 was left active. The coordinator handoff preserved the queue. Paid API calls during this audit were zero. Snapshot 2026-12-13T14:38:27+08:00.

## Coordinator and allocations

PID 555997 handed off to **431213** between dispatch cycles. The new process owns the existing dispatch lock. Its 18-hour window runs from **2026-12-13 14:31:19 CST** through **2026-12-14 08:31:19 CST**. The three requested jobs were left in place.

Verified process and lock owner

```text

 431213 WRITE <CLUSTER_DATA_ROOT>/projects/acl-main-vceg/logs/dispatch.lock
```

Live queue

| Job | Workload | State | Requested GPUs | Node or reason |

## MathTutorBench controls

The source has exactly 2,954 dialogue cases and 7,648 objective cases. The released controller visits dialogue first. For objective rows it copies the direct response into both control arms and records a shared-native receipt, without model generation. The first two slices processed zero objective cases.

| Slice | Elapsed | Unique dialogue rows | Rows per H100-hour | Emitted | Abstained |

Each committed key had a matching prompt_only result, VCEG result and controller receipt. Across the audited slices, 5/42 VCEG replies changed (11.90%) and 37/42 abstained (88.10%). All 37 fallbacks matched the direct baseline byte for byte. The baseline can itself contain errors or reveal an answer. The zero-defect count below applies to the five edited replies.

At 2026-12-13T14:38:27+08:00 the live controller checkpoint contained 56 dialogue and 0 objective receipts. Total live dialogue decisions were {"abstain":48,"edit":8}. The prompt_only and VCEG arms had 56 and 56 dialogue rows respectively. Human review covers the first 42.

The two measured slices produced 134.2 unique dialogue rows per allocated H100-hour across both arms. That projects to **22.0 H100-hours for all dialogue cases**, or **21.7 hours remaining at the 42-row audit cutoff**. This extrapolation assumes similar problem lengths and edit workload. Queue waits, objective-row copying and reward scoring are outside the estimate.

Both job-start provenance records name release `48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505`. The isolated release manifest passed sha256sum verification. Four edits repeat diagnostic regression items; the bread-sales subtotal is the additional production case.

| Job | Item | Human assessment |

Across the five edits: zero misleading endorsements, zero unsupported mathematical claims, zero answer or terminal-setup leaks, and zero trivial recall questions. The full source problem, learner turn, dialogue, exact before/after bytes, hashes and individual judgments are in the production audit ledger（归档引用）.

## EduardoRL TutorRL-7B post-test

| Run | Complete pairs / 494 | Scored pairs / 494 | Same problem, correct / draws | Transfer problem, correct / draws |
| :--- | :--- | :--- | :--- | :--- |
| cold | 494/494 | 494/494 | 4,583/7,904 (57.98%) | 4,567/7,904 (57.78%) |
| post | 399/494 | 399/494 | 3,988/6,384 (62.47%) | 3,911/6,384 (61.26%) |

SQLite has 12,768 committed post-test draws. The post-test scores use 16 draws per scored pair for each view. The cold scores cover all 494 pairs. The percentages are descriptive comparisons over their displayed denominators.

| Slurm slice | State | Pair range committed¹ | Samples | Peak MiB / GiB | GPU utilization min–max (median) | Caught OOM splits |

¹ Start and end are counts of complete pairs from the submission journal and commit log. Memory and utilization are nvidia-smi samples, including startup and commit boundaries. The sampled peak is a lower bound on the instantaneous peak.

All three job-start records identify the patched eduardo.py, SHA-256 `b7686e9f19f2d8dc0191f64de86d920b35f59c16ffd704433cacd0dfab19043e`. New committed draw records by microbatch size: 24 draws per batch (48 records), 48 draws per batch (1,968 records). No CUDA OOM appeared in these jobs’ logs. Reduced microbatches were exercised on H100; the exception-triggered retry path was verified in the earlier unit test and was not triggered in the observed slices.

## LongTutor comparators

Each committed case contains all five hints. The comparator code preserves the same B0 diagnosis fields and replaces the tutoring content, which explains the identical objective metrics. Gold and unmatched counts below are scored / assigned. IE, MR and HC are the three T1 literal-memory accuracy components.

| Arm | View | Scored / assigned | T1 IE | T1 MR | T1 HC | T2 accuracy | T2 macro F1 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| CLEAR-Mem | gold | 116/1000 | 16.38% | 0.86% | 0.00% | 22.41% | 0.1411 |
| CLEAR-Mem | unmatched | 99/755 | 13.13% | 1.01% | 0.00% | 20.20% | 0.1175 |
| PLCD | gold | 116/1000 | 16.38% | 0.86% | 0.00% | 22.41% | 0.1411 |
| PLCD | unmatched | 99/755 | 13.13% | 1.01% | 0.00% | 20.20% | 0.1175 |
| RegulaTutor | gold | 116/1000 | 16.38% | 0.86% | 0.00% | 22.41% | 0.1411 |
| RegulaTutor | unmatched | 99/755 | 13.13% | 1.01% | 0.00% | 20.20% | 0.1175 |
| r | gold | 116/1000 | 16.38% | 0.86% | 0.00% | 22.41% | 0.1411 |
| r | unmatched | 99/755 | 13.13% | 1.01% | 0.00% | 20.20% | 0.1175 |
| u | gold | 116/1000 | 16.38% | 0.86% | 0.00% | 22.41% | 0.1411 |
| u | unmatched | 99/755 | 13.13% | 1.01% | 0.00% | 20.20% | 0.1175 |

| Slice | Elapsed | Committed cases (all five arms) | Checkpoint after slice | Cases / H100-hour |

Current bundled Gold checkpoint: 116/1,000.

## Slurm accounting

> 公开版省略逐项记录。

