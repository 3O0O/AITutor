# Public-data check, distinct from the prospective GPU experiment

Defined after reading the Qwen3.5-4B dataset card and its headline average accuracy, before computing any itemwise gain from that release. This is exploratory. No claim of prospective preregistration.

Use the already frozen 192 MATH-500 IDs, matched to the unmodified stem plus the repository's fixed suffix. Require unique one-to-one matching. All 500 as a sensitivity check. Also include all available AIME 2025, AIME 2026 and HMMT February 2025/2026 rows with 32 marks, reporting each separately. No filtering on model performance. Refuse partial, invalid or unaligned labels.

For each problem split the published 32 marks in their stored order into first and last 16. No instruction separates them. Report raw B−A, the directional Eq. 4 values, their half-sum and the average four-draw regrouping effect as in confirm.py. Quantify variability over questions by percentile bootstrap (10,000 resamples, seed 4262). Also report the exact expectation over all balanced partitions conditional on total correct, plus a deterministic odd/even split, dispersion diagnostic, text repetitions and an arithmetic audit. The symmetric statistic cannot be negative by construction. Compare magnitude, not just sign or significance. Do not infer teacher effects, independent streams or genuine learning. Do not use these results for automatic promotion.

Public source https://huggingface.co/datasets/ChuGyouk/Qwen3.5-4B-nothink-benchmarks/tree/33d12c3bbc8b92500631e048973e474feb7b1fee/data
Each question was generated in one n=32 request. The labels are those of the publisher. These are not the planned fresh Qwen2.5-7B-Instruct draws.
