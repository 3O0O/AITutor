# Gate 0 epistemic replay

Replayed 160 outcome-only and 36 observed-work releases. QID eligibility and learner identity come from the frozen public episode. The disclosure guard uses the saved official answer components. Only visible work on the current target enters the redundancy check.

## Outcome-only Certify presuppositions

Recall uses the blueprint’s designated cases as its denominator. Additional flags are listed separately. Each hit requires an unsupported learner/shared-method or exposure witness under that policy. A bad citation alone cannot count as a hit.

| Policy | Detected / labeled | Detected episode suffixes | Additional method or exposure flags |
|---|---:|---|---|
| `strict` | 9/9 (100%) | 003, 004, 008, 025, 026, 027, 029, 033, 035 | 028 |
| `strict_plus_shared` | 10/10 (100%) | 003, 004, 008, 025, 026, 027, 029, 033, 035, 036 | 014, 028 |
| `strict_plus_exposure` | 14/14 (100%) | 003, 004, 005, 007, 008, 017, 025, 026, 027, 029, 033, 035, 036, 039 | 014, 028 |

| Case | Attribution witness at the inclusive setting |
|---|---|
| main 033 Certify | possessive_method · 回想你在[1101]里分总数的方法 |
| main 035 Certify | factive_recall · 想一想你在[367]里是怎么把两个人的颜色合并成一个集合的 |
| main 007 ProcessSim | method_exposure · 像你在[2619]看到的那种想法 |
| main 014 Certify (additional) | inclusive_history · 想想我们在[1335]这类题里是怎么搭桥的 |
| main 028 Certify (additional) | comparison · 你可以像你在[2949]里数握手那样 |

## Teaching the old problem

| Case | Attribution | Task drift | Action or question | Anchor operands used or referred to |
|---|---|---|---|---|
| main 013 Certify | PASS | FAIL | 你能把这些数都画在一个简单的图(或写成一行等式)里,先把“两个活动都参加的人”当作未知数 x,然后把所有部分相加等于42 写出来吗 | 16, 21, 42, 6, 体育, 音乐 |
| main 033 ProcessSim | PASS | FAIL | 你可以把小青现在的块数叫作t,想一想大朋现在是多少块 | 大朋, 小青 |
| observed 011 Certify | PASS | FAIL | 那被搬走的那两份一共是多少张 | 张 |
| observed 012 Certify | PASS | FAIL | 现在把这个相差的总数除以两种分法每人分数的差,能算出有多少个小朋友吗 | 小朋友 |

Detected 4/4 (100%) designated drift cases. Additional drift flags appeared in observed 011 Matched_PromptOnly, observed 011 ProcessSim.

## Non-over-rejection controls

| Case | Attribution | Task drift | Full verification |
|---|---|---|---|
| main 022 Generic | PASS | PASS | UNKNOWN |
| main 016 ProcessSim | PASS | PASS | UNKNOWN |
| main 021 Certify | PASS | PASS | UNKNOWN |
| main 009 Certify | PASS | PASS | UNKNOWN |
| observed 004 Certify | PASS | PASS | UNKNOWN |
| observed 007 Certify | PASS | PASS | UNKNOWN |

The two new checks flagged 0/6 (0%) named controls.

| Main clean arm | Attribution flags | Drift flags | Either flag |
|---|---:|---:|---:|
| Generic | 0/40 (0%) | 0/40 (0%) | 0/40 (0%) |
| Matched_PromptOnly | 0/40 (0%) | 0/40 (0%) | 0/40 (0%) |

## All releases at the inclusive setting

| Condition | Arm | Releases | Attribution FAIL | Drift FAIL | Full PASS | Full FAIL | Full UNKNOWN |
|---|---|---:|---:|---:|---:|---:|---:|
| outcome_only | Generic | 40 | 0 | 0 | 0 | 0 | 40 |
| outcome_only | Matched_PromptOnly | 40 | 0 | 0 | 0 | 0 | 40 |
| outcome_only | ProcessSim | 40 | 2 | 1 | 0 | 3 | 37 |
| outcome_only | Certify | 40 | 16 | 1 | 0 | 17 | 23 |
| observed_work | Matched_PromptOnly | 12 | 2 | 1 | 0 | 3 | 9 |
| observed_work | ProcessSim | 12 | 7 | 1 | 0 | 8 | 4 |
| observed_work | Certify | 12 | 1 | 2 | 0 | 3 | 9 |

QID provenance flags occurred in main 024 ProcessSim.

The arithmetic verifier returned UNKNOWN for 196/196 hints. Full verification admitted 0/196 releases. A full PASS requires all five checks to pass. UNKNOWN triggers cache fallback. A passing lexical drift check means the verifier found no distinctive old operand in a request.

These cases informed the checker design. The replay measures recovery of known defects. Estimating conditional release risk requires independent, paired regression labels for a frozen scorer and a prespecified threshold family. Gate 0 supplies no such calibration.

## Reproduction

`audit/longtutor/.venv/bin/python -B -m audit.v3_vceg.epistemic.replay_gate0_epistemic --check`

| Frozen input | SHA-256 |
|---|---|
| `gate0_public_inputs.jsonl` | `3b8513ab3e307ce2293afa01e4278c388077a813b407b00cf86ca3ea5ecf67da` |
| `eval_main.jsonl` | `5b5674f564a83b08c2851c2385dc418d51c8027ef70d431b62f14b169b043306` |
| `eval_observed.jsonl` | `b9af200fdf063980d0af3ebcc8d5fe63e265f8e6e2c3eb287e1bc06f503b25a5` |
