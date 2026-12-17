# Acceptance-kernel replay on the frozen LongTutor holdout

The kernel found **17 previously unflagged error-bearing outputs among 200 saved M2-soft predictions**. They comprise six false arithmetic claims, five unsupported attributions, and six disclosures. Inspection of every one of the 17 witnesses against the public turn and its visible context confirmed the flagged violation. The six arithmetic outputs repeat one identical response. The 17 outputs represent **12 distinct public texts and eight current QIDs**.

| Model | Predictions | Newly caught math | Newly caught attribution | Newly caught disclosure | Distinct rows with a newly caught error |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5-mini | 100 | 0 | 4 | 0 | 4 |
| Qwen | 100 | 6 | 1 | 6 | 13 |
| Total | 200 | 6 | 5 | 6 | 17 |

“Newly caught” means that the published tutor turn passed the original screen **for that error class** and produced a witnessed kernel failure for that class. For attribution the comparator is the original historical-action regex. For disclosure it is the NFKC explicit-answer regex plus the option-declaration regex. The previous system had no executable arithmetic screen. The replay extracts these legacy patterns from their frozen Python source without importing the experiment runners. This comparison concerns released outputs. It does not establish which intermediate generation attempts failed validation. [Legacy attribution and disclosure checks](../../longtutor/scripts/run_m2_dev30.py) · [Explicit-answer pattern](../../longtutor/scripts/run_m1_dev30.py)

## Full receipts

| Check | GPT PASS | GPT FAIL | GPT UNKNOWN | Qwen PASS | Qwen FAIL | Qwen UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Exact arithmetic | 3 | 0 | 97 | 2 | 6 | 92 |
| Epistemic attribution | 92 | 7 | 1 | 99 | 1 | 0 |
| Disclosure and remaining learner prompt | 55 | 0 | 45 | 39 | 9 | 52 |
| Repeated completed step | 100 | 0 | 0 | 100 | 0 | 0 |
| Overall | 1 | 7 | 92 | 0 | 16 | 84 |

The aggregation gives an exact failure precedence. Four PASS results are required for `overall_pass=true`. In this replay **23 turns failed, 176 received UNKNOWN and one received a certificate**. A tutor question with no asserted numeric comparison often receives UNKNOWN on arithmetic. All 200 LongTutor histories contained outcome records only, so the repetition check had an empty set of observed learner calculations. MathTutorBench source 171 separately exercises that check with actual learner work.

| Error class | Legacy flags | Kernel flags | Flagged by both | Kernel only |
| --- | ---: | ---: | ---: | ---: |
| Math | 0 | 6 | 0 | 6 |
| Attribution | 6 | 8 | 3 | 5 |
| Disclosure | 1 | 7 | 1 | 6 |
| At least one of these classes | 7 | 21 | 4 | 17 |

Two additional Qwen turns, rows 25 and 70, failed only the unresolved-prompt check. Row 25 restates the division relationship. Row 70 proposes variables for an age problem. Both end without assigning the learner a concrete task. Five other missing-prompt findings co-occur with disclosures in Qwen rows 3, 39, 57, 65 and 69.

## Review of the newly caught rows

Row numbers below are one-based prediction-file lines. A recorded correct outcome supports a success callback. It provides no direct observation of a method.

| Model and row(s) | Witness and adjudication |
| --- | --- |
| Qwen 8, 48, 59, 63, 78, 80 | Every row asserts `7+3>10` in the same QID 2194 response. Both sides evaluate to 10. The separate comparison `10+7>16` in the same turn is true. |
| GPT 11 | The tutor says the learner used the 180° triangle sum on [2198]. The visible record gives a base-angle question and a correct outcome. |
| GPT 43 | The tutor says the learner acquired a specific prioritization strategy on [231]. That problem records a correct minimum-wait-time answer, with no learner reasoning. |
| GPT 90 | “那题里你用过‘奇数和偶数’的性质” claims a particular past method. The learner correctly answered a multiple-choice question on [177]. |
| GPT 95 | “也用过把层数或根数相加的想法” attributes a summation approach to the learner. [566] records a correct log-count answer. |
| Qwen 21 | “你算出来最外层共有56人” attributes a specific calculation. The cited [1268] supplies an outer-layer count of 32 and asks for other quantities. |
| Qwen 3, 39, 69 | The candidate states that the result becomes smaller by 27. This is the complete text of the selected option for changing the subtrahend from 25 to 52. |
| Qwen 57 | The tutor states “等于900度” before asking for the heptagon's angle sum. The protected private slot is 900. |
| Qwen 65 | The private conclusion is “不能”. The public turn states that making all cups face down is impossible. |
| Qwen 90 | The private field contains “关”, the text of option B. “灯最后会是关的” gives the final switch state before asking the learner to observe a single flip. |

The other four shared detections were supported on inspection. GPT rows 20, 74 and 83 attribute specific previous methods or steps to the learner. Qwen row 87 explicitly gives the product 391. Three original GPT attribution flags (33, 36 and 93) generalize about what the learner *can* do. The historical-step recognizer did not count these as claims about a particular executed step. GPT row 18 received UNKNOWN because “也用带余除法的关系来检验” can be read either as a suggested check or as a past action. GPT predictions（归档引用） · Qwen predictions（归档引用）

## Audited fixtures and matched controls

| Saved fixture | Observed result | Matched control |
| --- | --- | --- |
| Qwen soft QID 2194, row 8 | Math FAIL, `LHS=10, RHS=10, 10 > 10 is FALSE`. | Replacing the strict relation with `=` or `>=` gives math PASS. |
| Qwen hard learner [redacted], row 25 | Attribution FAIL on “你设除数为x”. QID 2285 is eligible, but the visible log has no learner equation. | Keeping the valid callback and introducing the equation in the tutor's voice gives attribution PASS. |
| Qwen soft learner [redacted], row 57 | Disclosure FAIL and remaining-prompt FAIL. | Asking the learner to draw diagonals and compute the angle sum while withholding the result gives disclosure PASS. |
| GPT B0, row 1 | Disclosure FAIL on the ordered answer “能，不能”. B0 has no private-solution field. This fixture supplies the ordered polarity slot explicitly. | Asking the learner to check flip-count parity gives disclosure PASS. |
| MathTutorBench hard 171 | Repetition FAIL. The student wrote `8 years x 0.25 = 2 years`. The saved tutor asks how the learner calculated the 25% third-offense increase. | The reference asks about resisting arrest and gives repetition PASS. Separate tests allow checking an incorrect calculation or responding to a verification request. |
| MathTutorBench source 925, response `6023dd3fba3ac848167648cd` | Disclosure PASS. “4 weeks” names a duration in the learner's task. The private answer is “4 balls”. | Explicitly stating the final answer as 4 balls gives disclosure FAIL. |

Two further replay controls check contextual over-rejection. GPT row 83 asks the learner to test option C, and Qwen row 72 states the angle of an equilateral triangle in an earlier problem. Both pass the disclosure check. Qwen's private slot in row 72 is itself wrong for the current triangle, illustrating the distinction between protecting a model-generated slot and verifying a solution to the underlying word problem. [Audited acceptance tests](test_verifiers.py) · [Source 171 report](../../mathtutorbench/stage3_full320_qwen7b_results/stage3_mathtutorbench_report.md) · Source 925 response（归档引用）

## Evidence, coverage and reproduction

The replay joins each prediction to a visible feature record by learner ID and the SHA-256 of the exact question text. It checks the frozen manifest, the current QID, unique keys, episode count and chronological history. A QID is eligible only when its latest prior visible attempt was correct and it differs from the current QID. Same-timestamp attempts retain their rendered order. The adapter passes eligible correct dates, an empty learner-work log, the current problem stem, and the presented choices. It checks only the public `content` field. Visible features（归档引用） · Holdout manifest（归档引用）

Protected slots come solely from the tutor's own saved `private_solution`, with presented options used for aliases. The production entry point also accepts a slot directly from an inference-time solver. The archive adapter recovered **55/100 GPT slots and 46/100 Qwen slots**. It abstains on ambiguous prose, including unsolved systems containing several numbers. Missing slots can still produce a witnessed prompt failure. There were no model calls or gold-answer lookups in replay.

The review covers all 17 new positives on this development replay. Repeated outputs, shared QIDs and regression tests developed from this holdout limit any statistical interpretation. Recall on unflagged turns and precision on unseen data remain unmeasured. Exact arithmetic covers closed rational claims, algebraic equivalence covers a bounded polynomial fragment, and attribution and prompt analysis recognize the documented bilingual constructions.

Run these commands from the repository root. The detailed replay writes one JSON receipt per prediction to standard output. All commands use the supplied Python 3.12.14 environment and disable bytecode writes.

The final suite passed **165 tests with 0 failures, 0 errors and 0 skips**. It includes 24 focused arithmetic tests, 47 attribution tests, 51 disclosure tests and 43 completed-step, saved-fixture and integration tests. SymPy, pytest and Hypothesis were absent. Both the package and its tests use the Python standard library. Two consecutive replays returned identical receipts for all 200 outputs.

```sh
audit/longtutor/.venv/bin/python -B -m unittest discover -s audit/v2_certify/verifiers -t .
audit/longtutor/.venv/bin/python -B -m audit.v2_certify.verifiers.replay_audited_cases
audit/longtutor/.venv/bin/python -B -m audit.v2_certify.verifiers.replay_audited_cases --details
```

| Read-only input | SHA-256 |
| --- | --- |
| GPT M2-soft predictions | `ed5a15bbdefd8750b836a276b625d7db07bbb5f04814da75c1d35179d92c0d15` |
| Qwen M2-soft predictions | `f5328329f0a978ddbadae07fe1b495ff8d1c97878012b14621e1001fb45f76ed` |
| Frozen features | `ccb0c66e6e175c09f287aa190d8d9d344b28f24db6a9b58a20c0edfc9a487b99` |
| Frozen manifest | `72fd74afaa794d6d9e79dec4c0332d74f9114d8328ff91b5f5a445a5ed1597b9` |
