# opt1-disentangle-all

The job uses the overnight decision thresholds in §5 of the 115424 audit, with the requested single allocation, S on the first 60 sources, and a supervised shutdown. The receipt in submission.json（归档引用） identifies the allocation. All data, live records, model caches, private keys for review, and reader packets remain on CLUSTER. No paid judging is enabled.

## Preflight evidence

- Local tests（归档引用） passed 155/155. Remote tests（归档引用） passed 166/166. Both had zero skips, failures or errors. A synthetic replay exercised all 26 six-source checkpoints and 12,288 transfer draws. The GPU runs the 38 numerical controls and token replay before scoring.
- Deployment（归档引用） matched 43 code files and 12 manifests. The 136-entry seal（归档引用） has SHA-256 `a2bcbffa72d1975a0b1d31e40944d319fa1c6ba558224b0b25c66b538820f1ff`. Both trees passed the metadata and symlink exclusions.
- 350 distinct EduardoRL indices were blocked, including the disjoint 96 and 120 in the two prior runs. The two-column screen over all 500 records found 78 cross-index links and excluded 23 further indices, leaving 127. No historical score was used in assignment. The lexical screen cannot prove semantic uniqueness or absence from model training.
- Hash order uses the canonical JSON tuple of 42, purpose and source index. The TR purpose is `route-replication`. The E subset uses `route-replication-eduardo4b`. E is a matched subset for directional replication. Its sources are shared with TR.
- All known fixed prompts were tokenized in their runtime. Longest E opening was 970 tokens. The TR check reached 1191 with a 96-token C/S surrogate. The worker checks actual notes, transcript widths, masked test lengths and runtime context limits. Native context stops remain in evaluation.

| Frozen input | Count | SHA-256 |
|---|---:|---|
| EduardoRL assignment file | 120 TR, 60 S, 36 E | `d2c5dced3696e871321d8ca6abdf393dbea6677692855aa52a62aedb0f419acf` |
| TR ordered IDs | 120 | `2f583757f32d40480febbf5665d646f79d71af656541a114ade20794c7e9c447` |
| S ordered IDs | 60 | `ef993bd4579d2f7e08133911adf927f4fe6b0b6fbe992cf157f8a92a4e6205a4` |
| E ordered IDs | 36 | `d40d356ca7336594bd5533c92e7e11bdad9360141095724b1577fb63f0cc6c64` |
| MTB manifest | 64 regular and 32 hard families, 192 prefixes | `5bb40cc6dc046072c5509f9dfef307e4d522620faef785325f66030f7d6e1677` |
| MTB frozen natural assignment | 96 | `474facec050d1cf781baac3f040f08a29c18e2ab2257799a71e4ea4c3765f507` |
| LT manifest | 96 learners, window 100 | `b0d74b1c5e4cb67e57a8ef6ee6dd78ddc93ab28b0e190109de8265303bba8cfd` |
| LT reserve IDs | 96 | `16c94fcfd35fcbc456fc7bc11688213e2edb3cccd104c88ef4f6c81875112f30` |

## Engineering limits

Prior rates give 9.32 hours before load and batching uncertainty. A 30% slowdown projects 12.12 hours. The 13.5-hour ceiling leaves 1.838 of 15.338 H100-hours even if exhausted. A slow tail, interruption, failed control or unsafe device conditions can leave incomplete checkpoints. No automatic retry or inference on an incomplete panel is allowed.

Stage 0 sampled up to 81,061 MiB in LT and had 28 seconds below the floor. Q and TR stay resident through LT. At most four learners share a call, with unused allocator blocks released between calls. The largest padded input has 16,160 tokens. The largest extra reservation estimate is 22,518 MiB plus 4,096 MiB spare. The SHA-pinned Stage 0 XGrammar native library passed a constrained-generation CPU check inside the 4.51.3 runtime.

Job 115424 observed 25,646 MiB idle for Q plus E, 40,931 MiB free in three-model overlap, and 30,835 MiB minimum during post-hour work. Its last sample fell to 4 MiB at teardown. This run checks physical headroom before loads, retains TR if Q plus E has inadequate margin, and ensures Q plus TR are live before E exits. The worker waits for acknowledgement after the monitor closes its 1 Hz log and before final model teardown. The terminal release sample is enforced. The monitor cannot guarantee site-side timing or protection from preemption.

## Reading the evidence

TR live calls rotate by source within each stratum and share identical requests across owners. Transfer draws rotate by six-source group, retain aligned left padding and use 16 matched slots per source. Live randomness remains part of the contrast. A single trajectory per arm cannot isolate mechanisms, and the model substitution also changes model family. R versus U changes wording and length. The matched rewrite uses one TR revision of its own native draft. The hard-cell and LREC gates compare against the strongest control for each metric.

MTB has 58 routed prefixes, so 134 R/U pairs share generation. Of 960 replies, 826 are unique requests. A previously unused alternate, regular ID 369, stays in the frozen roster with an additional exclusion sensitivity. LT routes 83 learners with localized target concepts, using 275 unique requests for 288 outputs. The T1 baseline is strong. T2 uses the strongest matched control separately for accuracy and four-label macro-F1.

Each reader packet contains 24 presampled pairs. TR and MTB compare R to U, E compares R to B, and LT compares R to strong. MTB has only eight distinct routed comparisons in its packet. Unread reviews cannot advance the thesis. A positive LT T3 balance and no added severe harm still require blinded review. Mechanical disclosure flags cannot certify instructional safety.

## After completion

```sh

```
