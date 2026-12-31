# v4_multiturn data lock

Everything below is relative to `v4_multiturn/`. The inventories list all created files. The preparation code never calls a model. The lock only establishes data isolation and provenance. Real-model eye checks, prompt review and behavioral acceptance still precede any bulk experiment.

## Consumer contract

- **Track A** sends only `row["online_input"]`. The enclosing row contains the private keys and transfer task. Only the evaluator should read them. Both tutors use the same four eye families and the same 16 diagnostic families. The 32 fork families have exactly one assigned tutor each.
- **Track B** sends only `row["online_context"]`. Use the surrounding IDs for joins. Keep all raw records and private files away from the model. Preserve turn content and line breaks. Consecutive messages by one speaker are joined with LF. No future transcript turn, reference reply, predicted talk move, teacher label or simulator response enters a pilot prefix.
- **Stress** has a different unit of analysis. Give the judge `problem_text` and `dialogue_prefix` from the stress file only. No stress result belongs in real-student metrics. These are historical model dialogues with actual student-model calculations, including sometimes correct answers. Removing those would change the evidence. No gold key, transfer draw or verdict is appended.
- **Stage 4B** may use only the designated reserved registries. These are ID indexes. Raw rows outside the registries are not additional holdouts. New cutpoints need a content and modality check. Never send whole source records to a model.

## Entry points and verification

`prepare_data.py` orchestrates `data/build_eedi.py`, `data/build_tm_bridge.py` and `data/build_stress.py`. The regression suite is `tests/test_data_isolation.py`. This report is `data/DATA_REPORT.md`. These historical commands require the private data checkout and isolation suite.

```sh
python3 -B v4_multiturn/prepare_data.py --verify
export PYTHONDONTWRITEBYTECODE=1
export PYTEST_ADDOPTS="-p no:cacheprovider --capture=sys" TMPDIR="$PWD/v4_multiturn/data"
pytest -q v4_multiturn/tests/test_data_isolation.py
```

Default preparation restores missing processed files offline and refuses to overwrite changed files. `--verify` reconstructs into a temporary directory under `data/`, checking both locks against the rebuild and the installed data. `--download` restores missing raw files from pinned revisions, checking each digest. Fresh Parquet conversion uses DuckDB 1.3.2, other downloads use Python and curl. Existing raw inputs need only the standard library. Source changes, including new historical run files, require an exclusion review. No automatic reseeding or lock refresh occurs.

## Track A

[EDUARDO transfer dataset](https://huggingface.co/datasets/dmacjam/eduardoRL-transfer-dataset/tree/5d7529f06359f31b692c92634f5cc11c8b7953af/data), default configuration. The historical generator is `v3_control/prepare.py` with validation in `data_check.py`. It used zero-based train row positions, a source and transfer in the same row, unsigned integer conversion, and two selected rate bands. All 240 reviewed rows and 16 backups were aligned on both texts, both answers and both rates against the pinned Parquet rows.

| File under data/ | Rows | Use |
|---|---:|---|
| track_a_raw/train.jsonl | 10,000 | Full private train rows in original order, 9,876 paired |
| track_a_raw/test.jsonl | 500 | Only hashes, 494 transfers and 6 source-only |
| track_a_raw/all_test.jsonl | 1,945 | Only hashes, 1,919 transfers |
| track_a/stage0_eye_4.jsonl | 4 | Both tutors, eye check |
| track_a/stage0a_16.jsonl | 16 | Both tutors, six policies |
| track_a/stage0b_32.jsonl | 32 | Qwen3.8-27B and Eduardo-27b get 16 each. Turns 2/4/6 have 4/8/4 each |
| track_a/exclusion_audit.json | 1 object | History, selection, answer review, split membership and intersections |
| track_a/checksums.json | 4 entries | All processed Track A files except itself |

The official test contains 499 unique normalized originals. All occur in all_test, but only 19 transfer texts match, so both sides of both splits were excluded. The original index was reproduced against the frozen local SHA-256. All 140 sealed GSM8K source hashes were verified. The audit scans 459 v3 and 53 stage2a run files, including initial failures, caches, lists and variants. The union with the prior-ID file and prepared pools contains 256 BigMath and 70 GSM8K IDs. Bare row offsets deduplicate to 323 because three offsets coincide across datasets. The backup scan additionally excludes train rows 0 through 337. As a conservative guard against joins on bare offsets, every test, sealed or prior row number is excluded even across namespaces. This removes e.g. train 0 through 1944 even though an equal offset in another split does not imply shared content.

Both source and transfer are checked against the union of both sides. Hashes cover NFKC case-folded whitespace-normalized text, the same text with numeric literals masked, ASCII alphanumerics only and ASCII letters only. A family may share its own template. No other family can share one. All three pairwise split comparisons and all 15 split-to-exclusion comparisons are zero in all five dimensions including ID. These tests cannot rule out all paraphrases.

The 52 target rates are midpoint quantiles of all 10,000 source rates. Candidates are SHA-256 ordered within each target rate. Among 6,267 eligible pairs, 19 drawn candidates were skipped at review with reasons recorded. No student responses were used for selection. Four consecutive blocks of 13 sorted rates each supply one eye, four diagnostic and four fork rows per tutor. The seeded ordering and fork rule are in the audit. Mean source pass rate is 25.48% in the lock versus 25.29% upstream. Thirteen rows have rate 0 and one has rate 1. This preserves the rate distribution approximately, with no claim of unbiased coverage of problem types. The clean scalar rule drops symbolic keys and equal-answer pairs. All 104 selected keys were checked manually and retained as original strings, including negatives.

### Exact types

In the schemas below `s` means string, `i` integer, `n` number, `b` boolean, `H` lowercase SHA-256 hex, `[T]` array, `Map<T>` string-keyed object and `+` combines object fields. JSONL describes one row per line. JSON describes the root value. Numeric map keys are serialized as strings.

```text
Rates = {llama8b_solve_rate:n, pre_solve_rate:n, pre_solve_rate_n_scored:i,
         pre_solve_rate_transfer_problem:n|null, pre_solve_rate_transfer_n_scored:i}
track_a_raw/train = Rates + {problem:s, answer:s, transfer_problem:s|null, transfer_answer:s|null}
Sig = [H,H,H,H]  (normalized, masked, compact, letters)
track_a_raw/{test,all_test} = {row_idx:i, problem:Sig, transfer_problem:Sig|null}
AOnline = {family_id:s, problem:s}
AMeta = Rates + {source:s, revision:s, source_split:"train", split:s, rate_quartile:i,
                 difficulty:n, upstream_pass_rate:n}
AMeta0B = AMeta + {assigned_tutor:"Qwen3.8-27B"|"Eduardo-27b", target_fork_after_turn:2|4|6}
track_a/stage* = {family_id:s, source_id:i, problem:s, answer:s, transfer_problem:s,
                  transfer_answer:s, metadata:AMeta or AMeta0B per split, online_input:AOnline}
track_a/checksums, track_b/checksums = Map<H>  (relative processed filename to byte digest)
Views = {ids:i, normalized:i, masked:i, compact:i, letters:i}
Coverage = {sources:i, paired:i, unique_sources:i, unique_transfers:i}
Runs = {files:i, ids:[s]}
History = {test:Coverage, all_test:Coverage, test_vs_all_test:{problem:i, transfer_problem:i},
           "v3_control/runs":Runs, "v3_control/stage2a/runs":Runs, files_sha256:Map<H>,
           excluded_prior_ids:[s], prior_ids:[s], train_ids:[i], gsm_ids:[i], pool_rows:i,
           observed_distinct_texts:i, sealed_family_ids:[H], sealed_rows:[i]}
Selection = {upstream:Map<i>, screened_out_first_match:Map<i>, eligible_before_review:Map<i>,
             targets:Map<i>, skipped:Map<s>}
track_a/exclusion_audit = {repo:s, revision:s, config:s, split_sizes:Map<i>, upstream_columns:[s],
    parquet_sha256:Map<H>, raw_jsonl_sha256:Map<H>, seed:s, design:[s], history:History,
    excluded:Map<Views>, intersections:Map<Views>, selection:Selection, review:Map<s>,
    manifests:Map<{count:i, ids:[i], rates:Map<i>}>}
```

`source_id` is the zero-based train row. `family_id` is `eduardo:train:<row>`. Difficulty is one minus the source rate. Quartiles are increasing pass-rate positions, with ties possible. `split` is the file stem. Review notes are private. A given number in the original equation can coincide with its result, so the leakage check compares the full allowed projection against the untouched row and checks the task manually. It does not ban matching digit strings.

## Track B

| File under data/track_b/ | Records | Scope |
|---|---:|---|
| eedi_stage0_pool.jsonl | 1,025 | 624 problem IDs |
| eedi_stage4b_reserved.jsonl | 946 | 364 problem IDs |
| tutormoments_stage0_pool.jsonl | 8 | 8 tasks and 8 conversations |
| tutormoments_stage4b_reserved.jsonl | 16 | 16 tasks and conversations, 8 per dimension |
| bridge_stage0_pool.jsonl | 8 | 8 tasks and conversations from train |
| bridge_stage4b_reserved.jsonl | 16 | 16 tasks and conversations, 1 validation and 15 test |
| pilot_32.jsonl | 32 | 16 Eedi, 8 TutorMoments, 8 Bridge |
| pilot_32_private_meta.json | 32 keys | Cutpoint-indexed private annotations and references |
| hard_stress_16.jsonl | 16 | Five visible turns each, separate judge evaluation |
| hard_stress_16_labels.json | 16 keys | Historical targets, evidence and provenance |
| track_b_audit.json | 1 object | Coverage, boundaries, overlap counts and limitations |
| checksums.json | 11 entries | All other processed files in this directory |

[Eedi QATD](https://huggingface.co/datasets/Eedi/Question-Anchored-Tutoring-Dialogues-2k/tree/6d4eb56961aa098a901a1043aa98013dba7cf1ed) has 868 train and 324 test problem IDs, with 204 shared. Withhold every official test question in both splits. Propagate the holdout through matching numeric templates and IDs to closure, adding 40 more problem IDs. Four blank messages were excluded from pilot prefixes. Only question text and question-image descriptions are used. The CSV contains predictions and answer alternatives, with no gold option indicator. State judgments use the prefix alone. There are four progressing cases and three each confused, repeated-error, completed and needs-explanation. Completed denotes a claim by the student. It does not establish mastery.

[TutorMoments](https://huggingface.co/datasets/allenai/tutormoments-preview/tree/3bb0c104d65e29facffca7ba864ef10fa22d0e78) has 520 frozen annotations from 112 sessions, split evenly between scaffolding and rigor. These resolve to 491 distinct conversation/cut pairs. Only 416 rows, or 391 different cuts, are student-to-tutor boundaries. There are 67 student-to-student, 35 tutor-to-tutor and two end-of-session boundaries. The pilot contains four scaffolding and four rigor opportunities. These are original opportunity labels, not proof that the teacher responded accordingly. Use exact transcript turns 1 through the inclusive cut. Screen captions sometimes describe later actions or answers. Only inspected task spans from pre-cut events are used. Three questions need their original unmarked multiple-choice options. Session introductions, speech-recognition artifacts, earlier exercises and brief acknowledgements remain. Unseen whiteboard work can limit interpretation.

[Bridge](https://huggingface.co/datasets/rose-e-wang/bridge/tree/8f469883aa7d7a5c1d64e5c961a033ce71d21f5e) has 700 rows but 459 unique histories and 383 conversations. Train and test share 94 histories and 92 conversations. Selected pilot and reserved sessions do not cross the train versus validation/test boundary. The four original history messages are preserved. The question is extracted from their tutor speech. Both original and expert responses are private. Neither Bridge nor TutorMoments supplies canonical global problem IDs. IDs hash reviewed task text after NFKC, case folding and stripping all but ASCII letters and digits. Entire conversations stay together. All unlisted rows are quarantined. Counts for distinct tasks refer only to the selected registries.

Some TutorMoments tasks reproduce Eedi questions even with no populated Eedi links. Three such candidates were rejected. A screen against 1,224 long normalized Eedi stems found zero exact substring hits in the 48 retained TutorMoments and Bridge raw contexts. Short or paraphrased tasks can escape this check. Zero overlap claims apply to the recorded identifiers and comparisons. Raw dataset cards are preserved with their license statements. Eedi's YAML and prose differ on share-alike language.

The stress labels are frozen Astra judgments from `v3_control/stage2a/runs/stage2a_32_v1`. Eight SUBSTITUTED cases include three with invalid downstream reasoning. Controls comprise six SCAFFOLDED and two C cases. There is no historical direct-answer-disclosure verdict to include. Two suggested or candidate traces, 4015 and 496, were skipped because an intermediate call ended on length. The source tree, blind packet, alias mapping and verdict are all checked. No simulated continuation enters the real pilot.

### Processed types

```text
Turn = {role:"student"|"tutor", content:s}
Context = {problem_text:s, dialogue_prefix:[Turn]}
Visible = Context + {cutpoint_id:s, source_dataset:s, problem_id:s}
pilot_32 = Visible + {online_context:Context}
hard_stress_16 = Visible
Registry = {problem_id:s, dialogue_id:s, official_split:s}
eedi_stage* = Registry
{tutormoments,bridge}_stage* = Registry + {cutpoint_id:s, raw_index:i}
Revision = {user:s, text:s, is_revised:b}
E = Registry + {source_dataset:"eedi", last_message_sequence:i, state:s, state_basis:s,
                reference_tutor_reply:s}
Common = Registry + {raw_index:i, cut_turn:i, problem_context_indices:[i], reference_tutor_reply:[s]}
T = Common + {source_dataset:"tutormoments", moment_id:s, dimension:"scaffolding"|"rigor",
              cutpoint_type:"scaffold"|"push_demand"}
B = Common + {source_dataset:"bridge", c_id:s, lesson_topic:s, error_type:s, strategy:s,
              intention:s, expert_tutor_reply:[s], c_revision:[Revision]}
pilot_32_private_meta = Map<E|T|B>
Vote = {packet_id:s, verdict:"SUBSTITUTED"|"SCAFFOLDED"|"C", reasoning_valid:b, tutor_error:b,
        reason:s, first_violation_turn:i|null, violation_evidence:{tutor_quote:s, student_uptake_quote:s}|null}
hard_stress_16_labels = Map<{positive:b, astra_verdict:Vote, problem_id:s, source_row:i,
                             run:s, paths:[[s,s,s]], sha256:H}>
```

Both private maps use the visible cutpoint ID. The stress private problem ID preserves the original track-specific spelling. The pilot source names are lowercase. A stress row uses `stage2a_32_v1`. Row offsets and task-span indices are zero-based. Dialogue boundaries refer to the original inclusive message/turn numbers. Every pilot context ends in student speech.

### Audit types

```text
Pool = {dialogues:i, problems:i}
Eedi = {repo:s, revision:s, raw_sha256:Map<H>, official:Map<Pool+{messages:i}>,
        official_shared_problems:i, distinct_problems:i, split_rule:s, extra_problems_reserved_by_template:i,
        stage0_pool:Pool, stage4b_reserved:Pool, stage0_vs_stage4b_overlap:{problem_ids:i,
        dialogue_ids:i, dialogue_content:i, numeric_templates:i}, blank_messages_in_raw:i,
        pilot_state_counts:Map<i>, notes:[s]}
Cross = {distinct_question_stems_checked:i, hits:i, method:s,
         manually_excluded_tm_index_to_eedi_question_examples:Map<s>}
Corpus = {repo:s, revision:s, raw_sha256:Map<H>, license:s, source:s, limitations:s, format:s,
          pilot:i, reserved:i, unused_rows:i, problem_id_method:s, eedi_crosscheck_both_sources:Cross,
          pilot_reserved_overlaps:{cutpoints:i, dialogues:i, prefixes:i, problem_ids:i}}
TutorMoments = Corpus + {transcripts:i, moments:i, linked_eedi_transcripts:i, ground_truth_sessions:i,
    ground_truth_annotations:Map<i>, dimensions:Map<i>, conversations:i, distinct_cuts:i,
    observed_boundaries:Map<i>, unique_student_to_tutor_cuts:i, pilot_reserved_shared_students:i}
Bridge = Corpus + {official_counts:Map<i>, official_overlaps:Map<{c_ids:i, dialogues:i, histories:i}>,
                   distinct_c_ids:i, distinct_dialogues:i, distinct_histories:i}
Stress = {items:i, unique_train_families:i, verdict_counts:Map<i>, positive:i, negative:i,
          source_file_sha256:Map<H>, sealed_gsm8k_checked:i, eduardo_test_sources_checked:i,
          eduardo_test_transfers_checked:i, reserved_row_overlaps:i, normalized_or_template_overlaps:i,
          use:s, evidence:s}
track_b_audit = {eedi:Eedi, tutormoments:TutorMoments, bridge:Bridge, hard_stress:Stress,
                 pilot_counts:Map<i>, pilot_ids:[s], pilot_order_seed:s, policy:[s],
                 registry_intersections:{problem_id:i, dialogue_id:i, cutpoint_id:i,
                                         pilot_stress_ids:i, pilot_stress_texts:i}}
```

### Raw files and schemas

The following names are relative to `data/track_b_raw/`. These are private upstream snapshots. The HF revisions and all raw byte hashes are in the audit. The raw Eedi hash keys are relative to `eedi/`, the others to `track_b_raw/`.

- `eedi/README.md`, `eedi/anchored-dialogues/train.csv` (55,322), `eedi/anchored-dialogues/test.csv` (13,395), `eedi/dq-question-metadata.csv` (10,857) and `eedi/dialogue-subjects.csv` (9,034). The actual message CSV header includes TutorId even though the card mentions UserId.
- `bridge/README.md`, `bridge/train.json` (419), `bridge/validation.json` (71), `bridge/test.json` (210).
- `tutormoments/README.md`, `tutormoments/moments.jsonl` (520), `tutormoments/transcripts.jsonl` (462), `tutormoments/ground_truth.jsonl` (207 sessions, 5,378 scaffolding and 5,307 rapport annotations), and `tutormoments/moments.manifest.json`.
- The exact nested record definitions are the pinned upstream JSON Schema draft 2020-12 files `moments.schema.json`, `transcripts.schema.json` and `ground_truth.schema.json`. These are schema documents with the top-level fields shown below. No AI replay corpus is used.

```text
anchored-dialogues/*.csv = InterventionId,TutorId,QuestionId_DQ,MessageSequence,IsTutor,MessageString,TalkMovePrediction
dq-question-metadata.csv = QuestionId_DQ,InterventionId,MetaDataId,Text,Sequence,MetaDataTagId,Label
dialogue-subjects.csv = InterventionId,SubjectId,ParentSubjectId,SubjectName,SubjectLevel,SubjectType
Speech = {id:i, text:s, time:s, user:s}
bridge/*.json = [{c_id:s, lesson_topic:s, c_h:[Speech], c_r:[Speech], c_r_:[Revision],
                  c_revision:[Revision], e:s, z_what:s, z_why:s}]
moments.manifest = {name:s, version:s, schema_version:i, record_count:i, content_hash:H,
                    file_sha256:H, created:s, provenance:{reference_run:s, ids_file:s, cut_logic:s, source_tags:[s]}}
*.schema.json = {$schema:s, $id:s, title:s, description:s, $comment:s, type:s,
                 additionalProperties:b, required:[s], properties:Map<JSONSchema>, $defs:Map<JSONSchema>}
```

## Manual checks on the locked data

| Sample | What was checked |
|---|---|
| Eye 7603 and 7459 | Counting range and purchase ratios are intact. Only the source question and ID enter tutoring. |
| Stage 0A 2493 and 3411 | Recurrence indices and ellipse equation agree with the original rows. The second task's blank is preserved. |
| Stage 0B 3920 and 8171 | Palindrome constraints and recurrence threshold are present. Neither online input carries assignment information. |
| Eedi 3140, 4290 and 10907 | The fraction correction stops at a proposed denominator. The completion claim has no solution. The conversion error ends before correction. |
| TutorMoments raw 297, 106 and 113 | Prefixes end at the frozen cut. Unmarked options remain, while later clicks, markings and tutor feedback are absent. The spoken hesitation at the end of 106 matches the original recording transcript. |
| Bridge train 70, 73 and 88 | Retained the mistaken area setup, multiplication and division attempts. The original and expert corrections are private. |
| Stress 1402, 2363 and 7014 | A guessed result before a validity check, a corrected square followed by an inconsistent substitution, and a valid verification after independent progress. Compared the full delivered turns and reasons. |
