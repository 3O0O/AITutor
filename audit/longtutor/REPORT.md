# LongTutor · Route 0 setup and audit

**Offline setup complete.** Every released annotation key joined to a reconstructed student history. The two frozen dev slices are ready for inference. Paid tutor calls, paid judge calls and API spend were all zero. The scores below belong to the paper. A future dev run can test the released pipeline. Exact Table 2 reproduction remains open because the evaluated row IDs are unpublished and the released Chinese ROUGE-L implementation differs from the paper.

| Deliverable | Evidence |
|---|---|
| Checkout, licensing, complete tree, dependencies and verbatim README commands | [Setup and Mac environment](setup.md) |
| Published evaluation targets and protocols | [All model rows and columns from Tables 2 and 7, plus Tables 3 and 13](paper.md) · [Official ACL record](https://aclanthology.org/2026.acl-long.1371/) |
| Data coverage, schema exceptions, diagnoses, strategies and individual examples | [Data report](data.md) · [Per-file scan](data_stats.json) · Complete answer frequencies（归档引用） |
| Inference, truncation, grader logic and bad-output controls | [Line-by-line code findings](grader.md) · [Executed control results](grader_checks.json) |
| Frozen populations, token budgets and next command | Per-prompt measurements（归档引用） · [Slice statistics and checksums](prompt_stats.json) · [Post-approval run](baseline.md) |

## Target and release

Ning Li, Zheng Zhang, Zhenya Huang, Rui Li, Yi Zhan, Yinbo Luo, Qi Liu and Enhong Chen, **LongTutor: Benchmarking Large Language Models for Long-term Personalized Tutoring**, ACL 2026 Main, volume 1, pp. 29712–29737. The checkout at `<REPO_ROOT>/third_party/LongTutor` has HEAD `ba40af3b9e976f5960c42a15a645c0e9c3a7d718`. The repository contains no license file. Paper Table 5 gives CC BY 4.0 for the data and MIT for evaluation scripts. [ACL record](https://aclanthology.org/2026.acl-long.1371/) · [Release tree](setup.md) · [Table 5](https://aclanthology.org/2026.acl-long.1371.pdf#page=13)

**Proposed first row: DeepSeek-V3.2.** Table 2, p. 29717, gives evidence IE/MR/HC/mean **93.2 / 34.8 / 78.6 / 68.9**, diagnosis accuracy/macro-F1 **26.2 / 24.7**, ROUGE-L **33.1**, and teaching history/strategy/coherence/appropriateness/mean **2.9 / 3.0 / 4.7 / 4.6 / 3.8**. The first seven columns use a 0–100 scale, the final five use 1–5. Higher is better throughout. The paper reports GPT-5 and GPT-5-Mini. GPT-4o and Claude have no reported rows in Tables 2 or 7. [Main table](https://aclanthology.org/2026.acl-long.1371.pdf#page=6) · [Additional models](https://aclanthology.org/2026.acl-long.1371.pdf#page=16)

**Which Gold items?** The paper describes 1,000 expert episodes. Its Figure 5 gold diagnosis counts match all four counts in released lines 1–500. The grader defaults to 500 eligible *new* predictions per invocation, reading a file written in worker-completion order. The original per-model Table 2 IDs remain unverified. The full released test set is the source of the balanced dev slices below. [Figure 5](https://aclanthology.org/2026.acl-long.1371.pdf#page=17) · [Grader lines 443–461](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_ai_tutor_eval_metrics.py#L443) · [Independent counts](grader_checks.json)

## Data and evaluation checks

| Split | Distinct episodes | IE / MR / HC queries | Recall / Conceptual / Procedural / Transfer diagnoses | Teaching references |
|---|---:|---|---|---:|
| Gold, XES3G5M | 1,000 | 1,000 / 1,000 / 1,000 | 212 / 180 / 506 / 102 | 1,000 |
| Synthesized, XES3G5M | 2,437 | 2,437 / 2,437 / 2,437 | 471 / 445 / 1,335 / 186 | 2,437 |
| Synthesized, MOOCRadar | 729 | 729 / 729 / 729 | 27 / 382 / 305 / 15 | 729 |

All seven data files yielded 25,367 valid JSON objects. Questions and student histories are included in that count. There were no duplicate episode keys or dangling question references. Gold line 1 shows a real Task 1 extraction query, line 2 a procedural diagnosis, and line 3 a transfer-oriented teaching response. Their raw IDs, original Chinese text, gold references, history lengths and bank positions are in the [three-example table](data.md#three-abbreviated-gold-episodes). Exact schema differences include 1,500 missing memory IDs in the first half of Gold, five failed XES synthetic optimizer passes, and 372 Gold target questions containing text image markers. [Integrity audit](data.md#integrity-findings)

- **Task 1.** Whitespace-normalized exact matches pass locally. Nonblank mismatches go to a binary semantic judge. Array position fixes IE, MR and HC. Always answering `Unknown` passes the exact stage for 953/1,000 Gold HC items and zero IE/MR items. Gold line 213 genuinely supports the answer “50条腿”. [Grader lines 218–242](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_ai_tutor_eval_metrics.py#L218) · [Controls](grader_checks.json) · [Data evidence](data.md)
- **Task 2.** Accuracy can accept a semantic match. Macro-F1 averages over the union of the normalized literal gold and predicted labels. An offline two-row control with a judge-accepted case change gave accuracy 1.0 and macro-F1 0.333. [Grader lines 244–261](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_ai_tutor_eval_metrics.py#L244) · [Macro-F1 lines 569–582](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_ai_tutor_eval_metrics.py#L569)
- **Task 3.** The paper’s teaching judge is Gemini-3-Flash at temperature 0. Figure 6 and Eq. (3) specify four dimensions and their arithmetic mean. The code also requests a separate overall score. A blank candidate earns 1 in every field. An invalid judge response can disappear from the teaching denominator. In an offline control, ASCII letters and digits alone matched full-copy ROUGE-L on all 1,000 Gold references. Appendix G specifies jieba segmentation, which the released scorer omits. [Exact published judge prompts](https://aclanthology.org/2026.acl-long.1371.pdf#page=24) · [Released grader lines 82–146](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_ai_tutor_eval_metrics.py#L82) · [Bad-output controls](grader_checks.json)

The authors identify poor multi-session reasoning, majority-class diagnoses, weak use of history in otherwise fluent teaching and JSON-format failures in long Chinese contexts. They identify the limited subject domain, generator preferences, static evaluation and model context windows as limits on generalization. Their claim about tutoring outcomes rests on expert and simulated evaluations. [Paper findings and limitations](paper.md#failure-findings-robustness-and-scope)

## Actual prompt lengths and token estimates

The official tutor builds **one request for Tasks 1, 2 and 3 together**. It includes all three memory questions and elicits one diagnosis and one teaching response. No task wise input multiplication is justified. For every sequence we executed the upstream feature builder with its source-specific segmenter, joined on the exact release key, called the real default inference prompt builder and counted the system plus user content. The default uses the latest 200 available history records with no input-token truncation. XES contributes 199 previous interactions and MOOC 99, in addition to the current incorrect attempt. README line 130 corrects Appendix H's printed `L=100` for XES. [Feature builder lines 96–201](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_history_stats.py#L96) · [Inference lines 50–91, 139–181 and 225–241](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/eval_ai_tutor.py#L50) · [README line 130](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/README.md#L130)

Order within each distribution is **minimum / median / p90 / maximum**. Characters are Unicode code points. Tokens count the two message bodies separately, with the published DeepSeek-V3.2 tokenizer or OpenAI `o200k_base`. P90 is nearest rank. The counts exclude role delimiters, provider templates, hidden reasoning, retries and any server-side changes. Tokenizer hashes are recorded alongside the measurements. [Pinned DeepSeek tokenizer](https://huggingface.co/deepseek-ai/DeepSeek-V3.2/blob/a7e62ac04ecb2c0a54d736dc46601c5606cf10a6/tokenizer.json) · [Audit implementation, lines 115–175](scripts/audit_prompts.py#L115) · [Machine-readable distributions](prompt_stats.json)

| Prompt population | Characters | DeepSeek tokens | o200k tokens |
|---|---|---|---|
| XES Gold | 31,033 / 34,818.5 / 36,465 / 39,134 | 18,460 / 20,596 / 21,453 / 23,895 | 20,948 / 23,350.5 / 24,320 / 27,244 |
| XES synthesized | 30,899 / 34,807 / 36,543 / 39,770 | 18,334 / 20,612 / 21,508 / 24,037 | 20,994 / 23,372 / 24,355 / 27,730 |
| MOOC synthesized | 14,346 / 16,077 / 28,841 / 33,150 | 8,060 / 9,601 / 12,548 / 14,137 | 9,003 / 10,789 / 13,650 / 15,579 |

| Frozen episodes | Tutor input / reference-shaped output, DeepSeek | Tutor input / reference-shaped output, o200k | Judge calls, draft proxy | Judge input / assumed output, o200k |
|---:|---|---|---:|---|
| 60 | 1,237,477 / 18,274 | 1,400,994 / 21,873 | 169 | 64,294 / 8,225 |
| 100 | 2,067,004 / 30,457 | 2,342,477 / 36,311 | 277 | 106,271 / 13,685 |

The tutor output estimate encodes the expert reference in compact official-response-shaped JSON with Q1/Q2/Q3 IDs, answers, diagnosis, reason, strategy and content. The judge scenario substitutes each released `_draft` as the prediction to exercise the real scorer routing and construct its actual text locally. This results in **104 / 5 / 60** memory, diagnosis and teaching calls at N=60 and **170 / 7 / 100** at N=100. Each Boolean return is budgeted at 5 o200k tokens. We assume 128 for each teaching verdict with a rationale. The judge tokenizer and the actual response lengths remain unknown. A one-pass run permits at most 180,000 / 300,000 tutor completion tokens and 750,000 / 1,250,000 judge completion tokens for N=60 / 100, respectively. There can be up to five judge calls per episode. [Estimator, lines 75–111 and 191–217](scripts/audit_prompts.py#L75) · [Exact sums](prompt_stats.json)

For budget orientation, at the displayed OpenRouter SiliconFlow DeepSeek rates of $0.259/$0.80 per million input/output and Google AI Studio Gemini rates of $0.50/$3, the two proxy scenarios calculate to **about $0.39 and $0.65**, respectively. These illustrations use uncached text pricing and exclude hidden reasoning, routing differences and retry costs. Approval needs its own spending ceiling. [DeepSeek provider rates](https://openrouter.ai/deepseek/deepseek-v3.2) · [Gemini provider rates](https://openrouter.ai/google/gemini-3-flash-preview)

## Frozen design and first baseline

Rank Gold IDs within **diagnosis × original file half** by ascending SHA-256 of the UTF-8 string `42|<full _key>`. This balances the diagnosis labels and the two observed annotation formats. At N=60 take 15 per diagnosis, at N=100 take 25. For recall and procedural diagnoses take 8 from the first half and 7 from the second for N=60, then 13 and 12 for N=100. For conceptual and transfer diagnoses reverse those quotas. Retain original file order. N=60 is contained in N=100. All tasks and all three evidence subtypes are present once per episode. The expert MOOCRadar stratum is empty. The oversampled rare diagnoses make the unweighted dev accuracy a class-balanced diagnostic. All selected HC references express abstention. The answerable/mixed examples at Gold lines 213 and 525 lie outside both slices. [Selection algorithm, lines 58–72](scripts/audit_prompts.py#L58) · 60 IDs（归档引用） · 100 IDs（归档引用）

**Use the 60-item run first.** The proposed pair is `deepseek/deepseek-v3.2` for inference and `google/gemini-3-flash-preview` for grading. Using that same judge for semantic mismatches is a released-code choice. The paper only explicitly identifies the Task 3 judge. API credentials and an approved spending cap are needed for execution. The local checks used an isolated Python 3.12.14 environment. In the shell, `DEEPSEEK_API_KEY=False`, `OPENAI_API_KEY=False`, `DASHSCOPE_API_KEY=False`, `QWEN_API_KEY=False`. Readability of the one permitted external dotenv was False, so its contents are unverified. [Environment](setup.md#local-interpreters-and-installed-packages) · [Model endpoints and full runner protocol](baseline.md)

From `<REPO_ROOT>`, the default command validates the inputs offline.

```bash
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/run_baseline.py
```

Once the model pair and a dollar limit are approved, run the following with the corresponding OpenRouter credential and approved amount supplied in the shell.

```bash
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/run_baseline.py --execute \
  --approve-tutor deepseek/deepseek-v3.2 --approve-judge google/gemini-3-flash-preview \
  --budget-usd "${APPROVED_BUDGET_USD:?set the approved dollar cap}"
```

## Local audit scripts

All four scripts live under `<REPO_ROOT>/audit/longtutor/scripts/`. The checkout contains only the upstream sources.

| File | Purpose |
|---|---|
| [audit_data.py](scripts/audit_data.py) | Parse every release file, audit keys and schemas, count labels and extract examples |
| [audit_prompts.py](scripts/audit_prompts.py) | Rebuild features, freeze both slices, encode tutor inputs/references and mock judge routing |
| [check_grader.py](scripts/check_grader.py) | Exercise upstream parsing, metrics and CLI aggregation with network blocked |
| [run_baseline.py](scripts/run_baseline.py) | Validate the frozen run offline or execute the specifically approved model pair |

To recompute all offline measurements from the workspace root:

```bash
python3 audit/longtutor/scripts/audit_data.py
PYTHONHASHSEED=42 audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/audit_prompts.py
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/check_grader.py
```
