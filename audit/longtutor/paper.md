# Published targets and protocol

**LongTutor: Benchmarking Large Language Models for Long-term Personalized Tutoring**. Ning Li, Zheng Zhang, Zhenya Huang, Rui Li, Yi Zhan, Yinbo Luo, Qi Liu, and Enhong Chen. *Proceedings of the 64th Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)*, July 2026, San Diego, California, United States, pp. 29712–29737. DOI `10.18653/v1/2026.acl-long.1371`. The ACL record links the camera-ready PDF. The downloaded PDF has SHA-256 `43f8fb3541f345302a8eca5b106748a78f0c8207ddb85c288995efae6d653da8`. The numbers below are the authors' published results. [ACL record](https://aclanthology.org/2026.acl-long.1371/) · [Official PDF](https://aclanthology.org/2026.acl-long.1371.pdf)

## Population and annotation

Table 5 counts **4,166 student interaction sequences**. XES3G5M contributes 3,437 primary-school mathematics sequences. Experts labeled 1,000 for the gold test set and the pipeline labeled 2,437. MOOCRadar contributes 729 university MOOC/STEM sequences, all synthetic-labeled. Silver therefore has 3,166 sequences. Section 3.3 describes filtering XES source logs for length greater than 200 and a span over seven days, randomly selecting the 1,000, using two independent experts, and resolving disagreements with a third. The experts' pre-adjudication diagnosis agreement was κ = 0.90. Section 5.3 compares rankings on the 2,437 XES silver sequences. Table 5 specifies CC BY 4.0 for data and MIT for evaluation scripts. [§3.3](https://aclanthology.org/2026.acl-long.1371.pdf#page=5) · [§5.3](https://aclanthology.org/2026.acl-long.1371.pdf#page=9) · [Table 5, p. 29724](https://aclanthology.org/2026.acl-long.1371.pdf#page=13)

**Cohort ambiguity affects reproduction.** Figure 3's plotted proportions match the full released gold file (212 recall, 180 conceptual, 506 procedural, 102 transfer). Its caption calls transfer dominant, while the plotted second-largest category is recall. Appendix I.2 instead gives gold class counts of 104, 87, 251 and 58, respectively. These sum to 500 and match **exactly** the first 500 gold rows in the release. The released grader defaults to 500 eligible predictions **per invocation**, in prediction-file order. Table 2 labels the cohort as the Golden Set without giving its per-model row IDs. The agreement of counts is evidence about Figure 5's cohort, insufficient to identify all Table 2 runs. [Figure 3 and Table 2, p. 29717](https://aclanthology.org/2026.acl-long.1371.pdf#page=6) · [Appendix I.2, p. 29728](https://aclanthology.org/2026.acl-long.1371.pdf#page=17) · [Gold file](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/data/XES3G5M/human_an_updated.jsonl) · [Grader, lines 309 and 443–461](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_ai_tutor_eval_metrics.py#L309)

## Table 2 and its appendix continuation

Higher is better in every column. IE, MR and HC are semantic-accuracy percentages for single-record **information extraction**, **multi-session reasoning** and **hallucination checks** (abstain on false premises). E-Avg is their mean. Acc and F1 are diagnosis accuracy and macro-F1 on the 0–100 scale. R-L is supplementary ROUGE-L on the 0–100 scale. Hist, Strat, Coher and Appr are mean history utilization, strategy alignment, coherence and appropriateness scores. T-Avg is their mean, on the same 1–5 scale. Published rounding is preserved. Table 2 contains no GPT-4o or Claude row, and neither appears in supplementary Table 7. [§3.2](https://aclanthology.org/2026.acl-long.1371.pdf#page=5) · [Table 2](https://aclanthology.org/2026.acl-long.1371.pdf#page=6) · [Table 7](https://aclanthology.org/2026.acl-long.1371.pdf#page=16)

### Table 2 · Gold main comparison, p. 29717

| Model | IE | MR | HC | E-Avg | Acc | F1 | R-L | Hist | Strat | Coher | Appr | T-Avg |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Gemini-2.5-Pro | 97.0 | 62.8 | 87.0 | 82.3 | 42.0 | 39.7 | 38.1 | 2.8 | 4.0 | 5.0 | 4.9 | 4.2 |
| Gemini-2.5-Flash | 95.6 | 57.8 | 84.4 | 79.3 | 46.2 | 28.1 | 34.8 | 2.3 | 3.6 | 4.9 | 4.7 | 3.9 |
| GPT-5 | 93.4 | 31.2 | 79.0 | 67.9 | 40.0 | 32.2 | 29.4 | 1.4 | 2.4 | 4.5 | 3.9 | 3.1 |
| GPT-5-Mini | 77.0 | 27.8 | 82.2 | 62.3 | 47.4 | 29.4 | 29.3 | 1.2 | 2.1 | 4.4 | 3.7 | 2.9 |
| Llama-3.1-8B-Instruct | 51.6 | 12.2 | 21.0 | 28.3 | 19.0 | 8.0 | 1.9 | 1.0 | 1.0 | 1.2 | 1.2 | 1.1 |
| Llama-4-Scout | 52.0 | 10.6 | 37.2 | 33.3 | 40.0 | 15.1 | 25.0 | 1.0 | 1.4 | 3.3 | 3.0 | 2.2 |
| Qwen2.5-7B-Instruct | 65.4 | 13.2 | 33.2 | 37.3 | 40.8 | 16.6 | 26.2 | 1.0 | 1.6 | 3.1 | 3.0 | 2.2 |
| Qwen3-8B | 78.6 | 16.8 | 35.0 | 43.5 | 34.8 | 16.0 | 25.6 | 1.2 | 1.7 | 3.5 | 3.2 | 2.4 |
| DeepSeek-V3.2 | 93.2 | 34.8 | 78.6 | 68.9 | 26.2 | 24.7 | 33.1 | 2.9 | 3.0 | 4.7 | 4.6 | 3.8 |
| GLM-4.6 | 91.4 | 31.2 | 79.6 | 67.4 | 36.2 | 27.5 | 36.5 | 1.3 | 2.3 | 4.7 | 4.4 | 3.2 |
| EDU-Qwen2.5-7B | 59.6 | 9.3 | 17.7 | 28.9 | 26.6 | 13.1 | 25.3 | 1.0 | 1.4 | 2.4 | 2.3 | 1.8 |
| EduChat-R1-8B | 71.6 | 13.2 | 14.8 | 33.2 | 23.8 | 11.6 | 8.9 | 1.1 | 1.3 | 2.4 | 2.3 | 1.8 |
| EduChat-7B | 49.4 | 7.2 | 17.4 | 24.7 | 49.4 | 13.8 | 11.7 | 1.0 | 1.2 | 2.3 | 2.3 | 1.7 |

### Table 7 · Additional open models, p. 29727

| Model | IE | MR | HC | E-Avg | Acc | F1 | R-L | Hist | Strat | Coher | Appr | T-Avg |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Qwen3-14B | 75.6 | 15.2 | 68.4 | 53.1 | 23.2 | 17.7 | 30.1 | 1.9 | 2.0 | 3.9 | 3.7 | 2.9 |
| Qwen3-32B | 81.8 | 21.2 | 68.4 | 57.1 | 36.2 | 23.6 | 34.4 | 1.6 | 2.2 | 4.5 | 4.2 | 3.1 |
| GLM-4-9B-Chat | 68.8 | 8.2 | 39.6 | 38.9 | 45.4 | 17.8 | 7.6 | 1.0 | 1.3 | 2.3 | 2.1 | 1.7 |
| DeepSeek-V3 | 92.4 | 32.6 | 77.0 | 67.3 | 23.8 | 17.4 | 36.9 | 1.2 | 2.1 | 4.6 | 4.1 | 3.0 |
| InternLM3-8B-Instruct | 22.6 | 4.2 | 9.0 | 11.9 | 27.6 | 13.5 | 13.8 | 1.2 | 1.2 | 2.1 | 2.1 | 1.7 |
| Ministral-3-8B-Instruct | 58.4 | 7.4 | 5.8 | 23.9 | 34.8 | 18.1 | 5.8 | 1.1 | 1.1 | 1.7 | 1.7 | 1.4 |

The Table 2 model groups, in printed order, are closed general (Gemini-2.5-Pro through GPT-5-Mini), open general (Llama-3.1-8B-Instruct through GLM-4.6), and education-specialized (EDU-Qwen2.5-7B through EduChat-7B).

## Metrics, judge and inference

- **Evidence.** Appendix G equation (1) assigns 1 if exact match succeeds or a zero-shot semantic evaluator accepts, otherwise 0. Each subtask reports 100 × accepted / evaluated. Figure 6 supplies task, query, gold answer and prediction, requires factual equivalence without contradictions, ignores phrasing, length and punctuation, and requests a JSON Boolean `match`. The paper identifies no specific model for this semantic check. [Equation (1), p. 29725](https://aclanthology.org/2026.acl-long.1371.pdf#page=14) · [Exact judge prompts, Figure 6, p. 29735](https://aclanthology.org/2026.acl-long.1371.pdf#page=24)
- **Diagnosis.** The model selects one of four states. Acc = 100 × correct / evaluated. Equation (2) gives macro-F1 = 100 × mean over states of 2PR/(P+R), with P and R denoting class precision and recall. Section 3.2 treats this as classification. Table 6 maps recall failure to retrieval practice, conceptual gap to conceptual explanation, procedural error to stepwise scaffolding, and transfer deficit to analogical transfer. [Table 6](https://aclanthology.org/2026.acl-long.1371.pdf#page=13) · [Equation (2)](https://aclanthology.org/2026.acl-long.1371.pdf#page=14)
- **Teaching.** Appendix H names **Gemini-3-Flash**, temperature 0.0, applied separately to each response. Figure 6 compares the candidate with a gold example. The judge evaluates whether past learning supports the current step, whether the intervention targets the diagnosed difficulty, whether the text is logically ordered and fluent, and whether it is concise and accessible at the learner's level. It requests JSON fields `history_score`, `strategy_score`, `coherence_score`, `appropriateness_score`, `overall_score` and `reason`. Each score runs from 1 (very poor) to 5 (excellent). Equation (3) defines the primary reported holistic score by averaging the four dimensions per instance, then averaging over instances. For supplementary ROUGE-L the paper specifies Chinese word segmentation with jieba and the rouge-score package. For the F-measure, P = LCS / candidate length and R = LCS / reference length, with 100 × 2PR/(P+R) in the table. [Appendix G](https://aclanthology.org/2026.acl-long.1371.pdf#page=14) · [Appendix H](https://aclanthology.org/2026.acl-long.1371.pdf#page=15) · [Exact two judge prompts, Figure 6](https://aclanthology.org/2026.acl-long.1371.pdf#page=24)
- **Tutor.** One zero-shot JSON response covers the three tasks. Appendix H specifies temperature 0.0, a 3,000-token maximum generation, and the most recent 100 historical records with problem, knowledge points, timestamp and correctness followed by the current incorrect item. Figure 7 shows the task schema and optional statistical features, diagnostic heuristics and teaching guidelines. The released README explicitly corrects the printed history length to **199 historical records plus the current item**. Model sources in Appendix H include vLLM for locally fitting Hugging Face weights, OpenRouter/SiliconFlow for larger models, and official APIs for proprietary models. [Appendix H, p. 29726](https://aclanthology.org/2026.acl-long.1371.pdf#page=15) · [Exact tutor template, Figure 7, p. 29736](https://aclanthology.org/2026.acl-long.1371.pdf#page=25) · [README, line 130](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/README.md#L130)

## Failure findings, robustness and scope

- **Retrieval versus aggregation.** Gemini-2.5-Pro falls from 97.0 IE to 62.8 MR and Llama-3.1-8B-Instruct from 51.6 to 12.2. The authors also observe fabricated answers to traps and generic teaching despite fluent prose. DeepSeek-V3.2 scores 4.7 for coherence and 2.9 for history use. Education-specific tuning can hurt, as EDU-Qwen2.5-7B trails Qwen2.5-7B-Instruct on E-Avg (28.9 vs 37.3) and T-Avg (1.8 vs 2.2). They attribute some Llama failures to following a complex JSON schema in long Chinese contexts. [§4.2](https://aclanthology.org/2026.acl-long.1371.pdf#page=6) · [Appendix I](https://aclanthology.org/2026.acl-long.1371.pdf#page=15)
- **Diagnosis under class imbalance.** Gemini-2.5-Pro reaches 39.7 macro-F1. EduChat-7B gets 49.4 accuracy but only 13.8 macro-F1. Appendix I.2 reports zero GLM-4.6 recall-failure predictions against 104 gold, and 325 conceptual-gap predictions against 87 gold. It reports 202 DeepSeek transfer-deficit predictions against 58 gold. The prose names DeepSeek-V3 while Figure 5's legend names DeepSeek-V3.2. In Table 14, GPT-5-mini gives procedural guidance on a constrained path-counting item while GPT-5 uses an earlier success to support transfer. [Appendix I.2](https://aclanthology.org/2026.acl-long.1371.pdf#page=17) · [Table 14](https://aclanthology.org/2026.acl-long.1371.pdf#page=19)
- **Judge validity.** On 100 stratified teaching responses, Table 9 reports Spearman ρ / agreement within one point of two human experts as history .91/94%, strategy .86/90%, coherence .78/87%, appropriateness .75/83%, overall .87/92%. Table 8 compares the static score with success within three turns against a fixed GPT-5 student simulator (ρ = .90 across its five models). Table 10 reports teaching 4.6 with gold diagnosis and 3.9 with predicted diagnosis. These validations do not establish real learner gains. [Tables 8–10](https://aclanthology.org/2026.acl-long.1371.pdf#page=16)
- **Limitations stated by the authors.** Primary-school mathematics has verifiable errors, and generalization to subjective subjects is open. Synthetic labels can reflect the generator's teaching preferences. Static snapshots and model context windows limit how much real-time and long-horizon behavior the benchmark measures. Figure 3 notes selection toward higher-performing, long-term active learners. [Limitations, p. 29720](https://aclanthology.org/2026.acl-long.1371.pdf#page=9) · [Figure 3](https://aclanthology.org/2026.acl-long.1371.pdf#page=6)

### Table 3 · Input sensitivity on Gemini-2.5-Flash

Changes are relative to the full baseline. Evidence and diagnosis changes are percentage points, teaching changes are points on the 1–5 scale. [Table 3, p. 29718](https://aclanthology.org/2026.acl-long.1371.pdf#page=7)

| Configuration | Evidence Acc | Δ | Diagnosis F1 | Δ | Teaching score | Δ |
|---|---:|---:|---:|---:|---:|---:|
| Base | 79.3 | — | 28.1 | — | 3.88 | — |
| Short history | 47.3 | −32.0 | 27.0 | −1.1 | 4.00 | +0.12 |
| Filtered history | 87.9 | +8.6 | 32.3 | +4.2 | 3.90 | +0.02 |
| Statistical features | 79.2 | −0.1 | 49.2 | +21.1 | 3.90 | +0.02 |
| Teaching instructions | 78.0 | −1.3 | 28.7 | +0.6 | 4.63 | +0.75 |

### Table 13 · Gold versus XES synthetic, Appendix K

Table 4 reports the corresponding rank correlations (evidence / diagnosis / teaching). Spearman's ρ is 1.00 / 0.90 / 1.00 and Kendall's τ is 1.00 / 0.80 / 1.00. The synthesis pipeline used GPT-5 as generator and Gemini-3-Flash as verifier. In Table 12 that pairing achieved κ = .81 and 87% diagnostic agreement against human labels on 100 cases. [Table 4](https://aclanthology.org/2026.acl-long.1371.pdf#page=9) · [Tables 12–13, p. 29729](https://aclanthology.org/2026.acl-long.1371.pdf#page=18)

| Model | Evidence Gold | Evidence Synth | Diagnosis Gold | Diagnosis Synth | Teaching Gold | Teaching Synth |
|---|---:|---:|---:|---:|---:|---:|
| Gemini-2.5-Pro | 82.3 | 78.9 | 39.7 | 37.0 | 4.18 | 4.18 |
| Gemini-2.5-Flash | 79.3 | 78.0 | 28.1 | 26.3 | 3.88 | 3.85 |
| Qwen3-32B | 57.1 | 54.7 | 23.6 | 21.9 | 3.13 | 3.10 |
| Qwen3-14B | 53.1 | 53.3 | 17.7 | 16.3 | 2.88 | 2.80 |
| Qwen3-8B | 43.5 | 47.6 | 16.0 | 17.8 | 2.40 | 2.40 |
