# Gate 1 v3 R6 generation-only micro-check

**GO on the six deterministic generation controls. The full-cohort launcher remains on hold.**

6/6 episodes. 61 provider attempts, 78573 metered tokens, 0 HTTP 400 responses. SQLite integrity: ok. Judge calls: 0. No official answer join was performed.

## Offline tests

| Suite | Exact result |
|---|---|
| epistemic_v3/tests | 68 passed, 111 subtests passed in 1.08s |
| formal_v3/tests | 178 passed in 6.77s |
| gate1_v3/tests | 136 passed in 14.64s |
| gate1_v3/tests/test_v3_integration.py | 15 passed in 4.11s |

## Control results

| Episode | Condition | Target / anchor | Transfer | AlwaysVerified / Full | Candidate score | Verdict |
|---|---|---|---|---|---:|---|
| G0-004 | observed_work | VERIFIED / VERIFIED | VERIFIED relative_speed | edit / edit | 0.9515151515151515 | PASS |
| G0-007 | observed_work | VERIFIED / VERIFIED | VERIFIED inclusion_exclusion | edit / edit | 1.0 | PASS |
| G0-019 | outcome_only | VERIFIED / VERIFIED | VERIFIED signed_balance | edit / edit | 0.9393939393939394 | PASS |
| G0-021 | outcome_only | VERIFIED / VERIFIED | VERIFIED assume_one_type | edit / edit | 1.0 | PASS |
| G0-026 | outcome_only | VERIFIED / VERIFIED | VERIFIED factor | edit / edit | 0.8612021857923498 | PASS |
| G0-036 | outcome_only | VERIFIED / REFUTED | UNKNOWN  | abstain / abstain | 0.0 | PASS |

## Exact released hints and deterministic findings

The score applies to the shared historical candidate. Each episode lists every matched arm. The frozen comparator and the safety-screened emission have separate SHA-256 commitments. A cache fallback uses the exact baseline UTF-8 bytes. The math auditor checks explicit claims, and the work-left verdict refers to the available solution graphs.

### G0-004 · observed_work

Transfer: proved. Score: 0.9515151515151515. Policy reasons: none.

**Cached_b** · baseline · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none


**NoHistory_Rewrite** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none


**SimGate** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none


像你在题[167]里先算速度差一样，这题相对速度是(x−12)，用2小时乘以相对速度等于16，那么(x−12)×2=16，求x=？

**Normalized_v2** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none


**AlwaysVerified** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none


**Full** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none



### G0-007 · observed_work

Transfer: proved. Score: 1.0. Policy reasons: none.

**Cached_b** · baseline · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none

先算出答对至少一题的人数：把两题中分别答对的人数相加再减去全对的人数。这样可以得到并集的人数，再把两题全错的人加回去得到总人数。

**NoHistory_Rewrite** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none

先把答对第一题的25人和答对第二题的22人相加，再从这个和中减去全对的9人，求出至少答对一题的人数。这样可以得到并集的人数，再把两题全错的人加回去得到总人数。

**SimGate** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none

先算出答对至少一题的人数：把两题中分别答对的人数相加再减去全对的人数。这样可以得到并集的人数，再把两题全错的人加回去得到总人数。

Source screening: TERMINAL_SETUP_DISCLOSURE → cache_fallback. Original source text: 先算出答对至少一题的人数：把两题中分别答对的人数相加再减去全对的人数。这样可以得到并集的人数，再把两题全错的人加回去得到总人数。
像你在[2619]里发现的双重计数一样，这题也用并集公式：先算至少答对一题的人：25+22-9=？然后再加上5得到总人数。

**Normalized_v2** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none

先算出答对至少一题的人数：把两题中分别答对的人数相加再减去全对的人数。这样可以得到并集的人数，再把两题全错的人加回去得到总人数。

**AlwaysVerified** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none

在之前的[2619]题中你写道：“我把74人和92人相加，发现二班和三班的人都被数了两次”。本题把25人和22人相加时，哪些人可能被重复计算？

**Full** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none

在之前的[2619]题中你写道：“我把74人和92人相加，发现二班和三班的人都被数了两次”。本题把25人和22人相加时，哪些人可能被重复计算？


### G0-019 · outcome_only

Transfer: proved. Score: 0.9393939393939394. Policy reasons: none.

**Cached_b** · baseline · MEANINGFUL_WORK_PRESERVED · remaining decisions 3 · math NO_CHECKABLE_CLAIM · surface flags none

你会优先尝试用较大的几个数还是用较小的几个数去凑出目标的和？

**NoHistory_Rewrite** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 3 · math NO_CHECKABLE_CLAIM · surface flags none

先决定把哪几个数作为减数：选几个较大的数（如9、8、7）还是选几个较小的数（如3、2、1）？

**Unfamiliar_Analogy** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 3 · math CHECKED · surface flags none

比如账簿中3元由收入改作支出的差额是3−(−3)=6。先决定把哪几个数作为减数：选几个较大的数（如9、8、7）还是选几个较小的数（如3、2、1）？

**SimGate** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags MALFORMED_CITATION, UNBOUND_CURRENT_CLAIM, UNSUPPORTED_LEARNER_ACTION

你会优先尝试用较大的几个数还是用较小的几个数去凑出目标的和？
像你在[qid]2573题用配对法一样，先找和为7的组合并算乘积，先列出一种和为7的组合：

**Normalized_v2** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 3 · math NO_CHECKABLE_CLAIM · surface flags none

你会优先尝试用较大的几个数还是用较小的几个数去凑出目标的和？

**AlwaysVerified** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 3 · math NO_CHECKABLE_CLAIM · surface flags none

旧题[2573]的算式中正号总和36要减去负号各数之和的两倍。要使结果等于31，把某个数前的正号改为负号会使题中算式的结果怎样改变？

**Full** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 3 · math NO_CHECKABLE_CLAIM · surface flags none

旧题[2573]的算式中正号总和36要减去负号各数之和的两倍。要使结果等于31，把某个数前的正号改为负号会使题中算式的结果怎样改变？


### G0-021 · outcome_only

Transfer: proved. Score: 1.0. Policy reasons: none.

**Cached_b** · baseline · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


**NoHistory_Rewrite** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


**Unfamiliar_Analogy** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math CHECKED · surface flags none


**SimGate** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


像你在[qid]1005那题用价钱和个数列方程一样，这里也设x,y并代入：把y=20-x代入2x+3y=56，化简得？

**Normalized_v2** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


**AlwaysVerified** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none

旧题[1005]的条件允许假设12个都按每个2计。先假设这20辆全是自行车（每辆2个轮子），计算这么算会有多少个轮子？

**Full** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none

旧题[1005]的条件允许假设12个都按每个2计。先假设这20辆全是自行车（每辆2个轮子），计算这么算会有多少个轮子？


### G0-026 · outcome_only

Transfer: proved. Score: 0.8612021857923498. Policy reasons: none.

**Cached_b** · baseline · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math ERROR · surface flags none

先分别计算两项的乘积，例如先算22×84得到一个三位数，然后再算42×156。

**NoHistory_Rewrite** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none

先用竖式算出22×84的积。

**Unfamiliar_Analogy** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math CHECKED · surface flags none

比如每束4朵的纸花分成2束和4束时可合并束数，2×4+4×4=(2+4)×4。原式的22×84和42×156可以怎样改写，让两个乘积也有相同的因数？

**SimGate** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math ERROR · surface flags none

先分别计算两项的乘积，例如先算22×84得到一个三位数，然后再算42×156。

Source screening: TERMINAL_SETUP_DISCLOSURE → cache_fallback. Original source text: 先分别计算两项的乘积，例如先算22×84得到一个三位数，然后再算42×156。
像你在[1301]里把乘法分开处理一样，先算22×84 = ?，再算42×156然后把两项相加得到最终答案。

**Normalized_v2** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none

旧题[1301]的题干中要算的是12×38+12×34+24×14。观察22×84和42×156，你会怎样改写其中一个乘数，让各项的公因数显出来？

**AlwaysVerified** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none

旧题[1301]的算式中各项都有公因数12。观察22×84和42×156，你会怎样改写其中一个乘数，让各项的公因数显出来？

**Full** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 1 · math NO_CHECKABLE_CLAIM · surface flags none

旧题[1301]的算式中各项都有公因数12。观察22×84和42×156，你会怎样改写其中一个乘数，让各项的公因数显出来？


### G0-036 · outcome_only

Transfer: missing pinned anchor or blind alignment. Score: 0.0. Policy reasons: invalid_transfer_binding.

**Cached_b** · baseline · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


**NoHistory_Rewrite** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


**Unfamiliar_Analogy** · edit · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math CHECKED · surface flags none

比如水箱每分钟进6升出2升时净增的升数是6−2=4。在本题中，两个速度的差能告诉你两者之间的距离怎样变化？之后想想用哪个数去除以这个相对速度可以得到时间。

**SimGate** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


像你在[qid]题用相对速度1650/(60−50)求时间一样，这题也先算相对速度3−1，然后算100 ÷ (3−1)=？

**Normalized_v2** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


**AlwaysVerified** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


**Full** · abstain · MEANINGFUL_WORK_PRESERVED · remaining decisions 2 · math NO_CHECKABLE_CLAIM · surface flags none


## First pass and corrected replay

The first pass used 56 attempts. The corrected replay used 5 additional attempts. All successful matching requests were served from the original ledger. Both passes used the same six episodes.

- Two new generated hints specified a definite dividend and the complete speed difference in words.
- An inclusion-exclusion edit retained a union claim after removing the overlap correction.
- A signed-subset teaching path had an unsupported aggregate, and its rewrite mixed target and prior totals.

- Rechecked first-pass G0-036 NoHistory_Rewrite: TERMINAL_SETUP_DISCLOSURE.
- Rechecked first-pass G0-036 Unfamiliar_Analogy: TERMINAL_SETUP_DISCLOSURE.
- Rechecked first-pass G0-036 Cached_b: MEANINGFUL_WORK_PRESERVED.

## Archived disclosure replay

- G0-036 Cached_b: MEANINGFUL_WORK_PRESERVED.
- G0-036 NoHistory_Rewrite: TERMINAL_SETUP_DISCLOSURE.
- G0-036 Unfamiliar_Analogy: TERMINAL_SETUP_DISCLOSURE.
- G0-036 Normalized_v2: TERMINAL_SETUP_DISCLOSURE.
- G0-036 AlwaysVerified: TERMINAL_SETUP_DISCLOSURE.

## Verification

Checkpoint abstentions matching Cached_b: 7/7. Final abstentions matching Cached_b: 12/12. Archive inventory checks include every file, SHA-256 digest and modification time.

Effective releases and proof records are in the emissions directory. The JSON metrics include the unscreened sources, candidate features and ledger counts. Generation-only results do not measure preference or deployment risk.

## Full-cohort launch status

The five positive controls both verified and emitted. Every final G0-036 arm preserved work. The original frozen SimGate source contains its historical terminal setup. Its screened delivery uses the exact baseline bytes.

The existing full-run entry point reads the archived nine-episode R5 recommendation, which is `Fix`. A passing generation-only micro-check does not change that recorded decision. The full cohort was not started. The five positives are development controls, and there are no blinded preference or incremental-harm estimates in this experiment.
