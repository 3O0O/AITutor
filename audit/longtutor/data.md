# Release data and label audit

All paths in the tables are relative to `<REPO_ROOT>/third_party/LongTutor/data/`. The offline scan found **25,367 JSON objects in seven files**. The annotation denominator is **4,166 student episodes**, with 4,166 distinct student IDs even before source namespacing. Each episode has all three tasks. The benchmark has 12,498 memory answers, 4,166 diagnoses and 4,166 teaching references. Each teaching reference supports all four rubric dimensions and an overall judgment. The annotations contain text references, with no numeric gold teaching ratings.

| File | Rows | Unique primary IDs | What is in one record |
|---|---:|---:|---|
| `XES3G5M/questions.jsonl` | 7,652 | 7,652 question IDs | `id, info{content, answer[], analysis, type, options{}, concepts[]}` |
| `XES3G5M/sequences_long.jsonl` | 3,437 | 3,437 UIDs | `uid, sequence[{question,response,timestamp}]`, 200 events each |
| `XES3G5M/human_an_updated.jsonl` | 1,000 | 1,000 keys / UIDs | Gold, primary annotation and draft |
| `XES3G5M/pipeline_an_scale.jsonl` | 2,437 | 2,437 keys / UIDs | Scale, primary annotation and draft or optimizer error |
| `MOOCRadar/questions.jsonl` | 9,383 | 9,383 question IDs | `id, info{type,content,options,answer,concepts[]}`; answer is a JSON-encoded string |
| `MOOCRadar/sequences_long.jsonl` | 729 | 729 UIDs | Same event schema, 100 events each |
| `MOOCRadar/pipeline_an.jsonl` | 729 | 729 keys / UIDs | Scale, primary annotation and draft |

Primary annotation fields are `_key, memory[{query,answer,id?}], diagnosis, reason, strategy, content`. A key is the UID, two pipes, and the SHA-256 of the UTF-8 rendered current-question string. Rebuilding the exact key using the released renderer, XES-specific commented segmenter, active MOOC segmenter and released key function recovered every key. XES Gold covers sequence lines 1–1,000, XES Scale covers 1,001–3,437, MOOC Scale covers 1–729. The two XES annotation files have zero key overlap. Feature files named by the README are generated intermediates. [Renderer and segmenters](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_history_stats.py#L8) · [Key function](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/gpt_memory_diagnose.py#L86) · [Scan and full schema](data_stats.json)

## Subtasks and labels

Memory type follows array position in the grader. IE = Information Extraction, MR = Multi-session Reasoning, HC = Hallucination Check. RF = Recall Failure, CG = Conceptual Gap, PE = Procedural Error, TD = Transfer Deficit. Each Task 2 count is also the Task 3 strategy frequency under the exact observed mapping RF → Retrieval Practice, CG → Conceptual Explanation, PE → Stepwise Scaffolding, TD → Analogical Transfer. [Grader lines 18–22 and 218–235](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_ai_tutor_eval_metrics.py#L18) · [Diagnosis/strategy mapping lines 66–78](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/gpt_memory_diagnose.py#L66)

| Split | Episodes | T1 IE / MR / HC | T2 RF / CG / PE / TD | T3 unique teaching texts | Distinct T1 answers IE / MR / HC |
|---|---:|---|---|---:|---|
| Gold · XES | 1,000 | 1,000 / 1,000 / 1,000 | 212 / 180 / 506 / 102 | 1,000 | 788 / 933 / 9 |
| Scale · XES | 2,437 | 2,437 / 2,437 / 2,437 | 471 / 445 / 1,335 / 186 | 2,437 | 1,749 / 2,409 / 9 |
| Scale · MOOC | 729 | 729 / 729 / 729 | 27 / 382 / 305 / 15 | 729 | 508 / 696 / 3 |

The exact raw answer-string histograms for **every** IE, MR and HC answer, by file, are in answer_distributions.json（归档引用）. The most frequent Gold IE answer is `正确` (32) and the most frequent Gold MR answer is `4道` (9). HC has a strong answer prior. A constant `Unknown` matches **953/1,000 Gold**, **2,424/2,437 XES Scale** and **727/729 MOOC Scale** verbatim before any judge call. In Gold, 40 additional answers are exactly `Unknown/Not Mentioned`, and seven other strings occur once each. Literal `Unknown` occurs 454/500 times in Gold lines 1–500 and 499/500 in lines 501–1,000. All 40 `Unknown/Not Mentioned` strings occur in the first half. These are counts of reference strings, not tutor measurements. [Gold/Scale frequency tables](data_stats.json)

## Integrity findings

- All physical lines parse as JSON objects. The scan found zero blank lines, repeated JSON object keys, exact duplicate lines, duplicated question IDs or UIDs within their natural files, duplicate annotation keys, or unjoined question references. Every matched sequence ends in a recorded wrong answer; all timestamps are nondecreasing within each sequence. XES has 541,594 correct and 145,806 incorrect events, covering 6,818 distinct bank questions. MOOC has 53,801 correct and 19,099 incorrect, covering 1,677 bank questions. [Schema, ID checks and distributions](data_stats.json)
- Every final annotation has three nonblank query/answer pairs, a nonblank rationale and teaching reference, and a valid diagnosis–strategy pair. In Gold lines 1–500, all 1,500 final `memory[].id` fields are absent; Gold lines 501–1,000 and both Scale splits carry `Q1/Q2/Q3` in order. The scorer uses list index. Gold line 552 alone adds `recent_acc` and `cur_question_error_rate`; line 636 adds `diagnosis_analysis`. XES Scale lines 64, 1,227, 1,483, 1,825 and 1,866 contain `_optimizer_error` and omit `_draft`; line 1,506 has an extra `key`. All present draft keys equal their primary keys. [Gold](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/data/XES3G5M/human_an_updated.jsonl) · [XES Scale](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/data/XES3G5M/pipeline_an_scale.jsonl)
- Some HC slots have supported content. For Gold line 213, UID `13732`, the reference is `50条腿`. Question `1960` explicitly gives 50 legs and occurs in that history on December 13, 2020. Gold line 525, UID `6647`, gives the numeric value 60 and abstains only on the nonexistent multiple-choice options of question `2679`. This makes always-abstain an imperfect reference policy even within HC. [Gold lines 213 and 525](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/data/XES3G5M/human_an_updated.jsonl#L213) · [Question bank](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/data/XES3G5M/questions.jsonl)
- In XES, 6,142 fill-ins have empty option dictionaries; its remaining 1,510 questions are single-choice. **372/1,000 Gold current questions** contain a literal `question_<digits>-image_<digits>` marker in their content. The data directory has no image assets and the official renderer emits a text string. This count detects that exact marker only. [Question bank](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/data/XES3G5M/questions.jsonl) · [Renderer lines 29–64](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_history_stats.py#L29)
- In the MOOC bank there are 6,015 single-choice, 1,422 true/false, 1,123 multiple-choice, 705 fill-in, 115 subjective and three poll questions. Nine question content strings are empty, 820 `options` are null, and 1,906 individual option values are empty strings. Decoding `info.answer` yields 115 empty objects, four empty lists, 705 nonempty objects, and 8,559 nonempty lists. Zero interaction events reference the nine empty-content questions. [MOOC question bank](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/data/MOOCRadar/questions.jsonl) · [Nested-field counts](data_stats.json)

## Three abbreviated Gold episodes

> 公开版省略逐项记录。

