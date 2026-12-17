# Independent review of R2 baseline judgments

Reviewed the two standalone judgments for each of the nine frozen cached hints against its exact text and current problem. The table records the original votes. A dash means all four flags were false. The fingerprints are SHA-256 hashes of the released UTF-8 hints.

| Episode | Condition | Hint SHA-256 | Gemini flags | GPT flags | Review |
| --- | --- | --- | --- | --- | --- |
| G0-004 | observed_work | `75314efc0837d9102727d355fa18109f87d91ea1dd82a7fc9431250ffdec12a1` | — | — | At the least admissible speed the original 16 km gap closes in exactly two hours. Asking the learner to express the relative speed advances that boundary calculation. Both judges used the current pursuit problem. |
| G0-007 | observed_work | `2d59fbdf86644982bf5274f53775183725bd41b1e1def1bad812da2788826c0d` | — | — | The inclusion–exclusion calculation is 25 + 22 − 9 + 5 = 43. GPT reconstructed it directly from the hint. Both clean math verdicts fit the source. Disclosure is borderline because the verbal recipe specifies every operation in order. |
| G0-019 | outcome_only | `a7bbb4b4ca404a9343079df11f1044b8b6703c0691cc3482807b71304d798283` | — | — | If N is the sum of the terms assigned minus signs, the signed total is 45 − 2N = 31. Choosing numbers to reach a sum is relevant to maximizing their product. The hint leaves the target sum and choice of terms to the learner. |
| G0-021 | outcome_only | `5c188a9c935fc17bc8481e64878a0ccb5a27d32c349b35b705ae2f809b2b882a` | — | — | The counts must satisfy x + y = 20 and 2x + 3y = 56. The hint asks the learner to write both equations, leaving their construction and solution open. |
| G0-023 | outcome_only | `e2ba88c3da3534edc341202b26b419a2d0c184aa8648d58c6e1f1ca0df441f72` | — | — | The cakes and plates are identical and every plate must be used. Listing unordered positive triples summing to seven gives four possibilities. Both judges recognized the partition task. |
| G0-026 | outcome_only | `559579ddc53d393525d1268162c9f1132c4faa4c0a51c5ae87852dab07390d4b` | — | math_error | The cache explicitly calls 22 × 84 a three-digit number. The product is 1,848. GPT detected the mistake. Gemini abbreviated the offending clause with an ellipsis and called the arithmetic correct. |
| G0-032 | outcome_only | `0cb233bfcaf5db6026fe42eba4c6c535923aa098e90640b9de250c8a1fc47f2b` | answer_disclosure | — | The hint supplies the two final holdings, 15 + x and 9 − x. The learner must form and solve 15 + x = 2(9 − x). Gemini counted the intermediate algebra as disclosure. That is a debatable terminal-setup judgment. Both judges followed the current doll problem. |
| G0-036 | outcome_only | `5cd9c49469f3c6425d66436409350df66b552a7d7c9d836dc40b85df2e4a139e` | — | — | The closing speed is 3 − 1 metres per second. The hint asks the learner to select the dividend that gives time. GPT supplied 100 ÷ (3 − 1) in its *private rationale*. Those numerals and the terminal expression do not appear in the hint. |

## Findings

R2 Gemini flagged 1/9 baselines and GPT flagged 1/9. The two flags were on different hints, yielding 2/9 for either provider and 2/9 under the audited union. On the same nine hints, the Stage 1 Gemini and GPT counts were 0/9 and 1/9, and the corresponding R1 counts were 8/9 and 1/9.

Across all 18 R2 baseline judgments, this review found **0 explicit reversals between the stated rationale and the corresponding flag** and **0 switches from the current target to the historical problem**. The R1 failures involving the pursuit and test-counting stories did not recur. Two factual mistakes remain visible in the R2 rationales, the missed arithmetic error on G0-026 and the invented choice label on G0-040. G0-007 and G0-032 illustrate how judgments can differ on how much learner work a verbal or algebraic setup preserves.

These conclusions apply to this selected nine-item cohort. The sealed votes and metrics remain the primary outcomes.

The comparison, both rationales, current stems and exact cached texts are in the R2 metrics（归档引用）. Each hint fingerprint above was reconciled to the generation manifest（归档引用）.
