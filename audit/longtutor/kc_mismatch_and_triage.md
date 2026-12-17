# LongTutor Gold KC mismatch and interim error triage

**32 of 1000 Gold episodes have zero official related attempts. L1 restores prior practice in 14 of them. Individual question checks raise the verified lower bound to 16.** Across all Gold, 70 rows gain an orthographic match. The reviewed leaf-family union raises this to 81.

## Population and independent verification

Physical sequence lines 1–1000, final incorrect turn as current, earlier 199 in stored order. Equal timestamps retain that order. One match per prior turn regardless of paths or duplicated QIDs.

The upstream README selects the commented XES function. Split every path on ----, discard its first component, strip and deduplicate the remaining nonempty segments. Intersection at ANY depth counts, including broad parents. The active identity segmenter is for MOOC. Invoke the upstream feature builder in memory. Independently reconstruct each ordered related history and count. Gold carries a UID and SHA-256 of the rendered current question. Gold has no stored related_history/count. Compare all frozen dev60 histories, ordered related histories and locally determined features. Population-wide question error rate is outside this check.

| Comparison | Matching rows |
|---|---|
| gold_current_key_uid_and_order | 1000 |
| upstream_count_and_ordered_related_history | 1000 |
| frozen_current_full_history_related_history_and_features | 60 |

Question-bank size 7652. History turns examined 199000. Local paid API calls 0. Spend USD 0. The JSON records the SHA-256 of each input and the digest of the sequence prefix.

## Official cold starts

| Gold diagnosis | Zero-count episodes |
|---|---|
| Conceptual Gap | 32 |
| Procedural Error | 0 |
| Recall Failure | 0 |
| Transfer Deficit | 0 |

## KC match definitions

**L1.** normalize(s) = concatenate c in unicodedata.normalize('NFKC', s) where c != '的', not c.isspace(), and not unicodedata.category(c).startswith('P'). Retain parenthesis contents and mathematical symbols. Apply to each official segment separately, match any nonempty equality. Bank path clustering preserves every component, including the root, and component boundaries.

**L2.** For each pair of terminal components of any current and prior paths, normalize as in L1. Both strings must be at least 4 Unicode characters and contain a letter (Chinese characters qualify). Accept inclusive substring in either direction or unit-cost Levenshtein distance ≤2. Equal eligible leaves count in standalone L2. Report both the raw rule and a conservative review of every newly contributed pair and problem combination. Same-skill applications qualify; a prerequisite alone does not. Review applies to additions after exact/L1 only.

**L3.** Use only the prior question bank content. Match any complete nonempty current raw leaf literally, or the complete normalized leaf in normalized content. No minimum length, stemming, template expansion, question options or solution text. Count matches even on exact/L1/L2 turns for standalone totals.

Standalone totals include overlap with official history. An undercount is an official episode with at least one additional turn in the union; incremental rows are newly affected episodes, while incremental turns include additions in already affected episodes. Candidate retrieval preserves official matches, including broad ancestors. A larger union does not certify that every baseline turn tests the target leaf.

### Question-bank inventory

| Unit | Distinct raw | After L1 | Excess collapsed | Collision groups |
|---|---|---|---|---|
| path | 1240 | 1235 | 5 | 5 |
| leaf | 863 | 858 | 5 | 5 |
| segment | 1164 | 1158 | 6 | 6 |

| Unit | Actual forms in each L1 cluster |
|---|---|
| leaf | 利用特殊角求角度 ↔ 利用特殊角的求角度 |
| leaf | 多边形内角和 ↔ 多边形的内角和 |
| leaf | 平行四边形的面积公式 ↔ 平行四边形面积公式 |
| leaf | 时间的计算 ↔ 时间计算 |
| leaf | 梯形的面积公式 ↔ 梯形面积公式 |
| segment | 利用特殊角求角度 ↔ 利用特殊角的求角度 |
| segment | 图形平移 ↔ 图形的平移 |
| segment | 多边形内角和 ↔ 多边形的内角和 |
| segment | 平行四边形的面积公式 ↔ 平行四边形面积公式 |
| segment | 时间的计算 ↔ 时间计算 |
| segment | 梯形的面积公式 ↔ 梯形面积公式 |
| path | 拓展思维----几何模块----直线型----几何思想与方法---- 几何思想平移 ↔ 拓展思维----几何模块----直线型----几何思想与方法----几何思想平移 |
| path | 拓展思维----计算模块----小数---- 小数基础----分数化为小数 ↔ 拓展思维----计算模块----小数----小数基础----分数化为小数 |
| path | 拓展思维----计算模块----小数---- 小数基础----小数比大小 ↔ 拓展思维----计算模块----小数----小数基础----小数比大小 |
| path | 拓展思维----计算模块----小数---- 小数基础----小数点的移动规律 ↔ 拓展思维----计算模块----小数----小数基础----小数点的移动规律 |
| path | 拓展思维----计算模块----小数---- 小数基础----小数的认识 ↔ 拓展思维----计算模块----小数----小数基础----小数的认识 |

| L1 segment recovering an extra turn | Rows | Turns | Cold rows |
|---|---|---|---|
| 多边形内角和 | 26 | 55 | 14 |
| 平行四边形面积公式 | 43 | 109 | 0 |
| 梯形面积公式 | 1 | 2 | 0 |

Recovered cold episodes by current QID: [3645] × 14.

Eligible distinct normalized leaves 789. Excluded normalized leaves 69. All-numeric normalized leaves in the bank 0. Distinct nonidentical bank-wide L2 pairs 754. The JSON lists all pairs and the excluded names.

| Mutually exclusive L2 rule, bank-wide | Distinct pairs |
|---|---|
| edit | 590 |
| both | 62 |
| substring | 102 |

Across the bank, 1899 question texts contain at least one normalized bank leaf, yielding 3023 distinct leaf/text links. A bank-wide link has no student time or attempt attached.

### Standalone matches including overlap with the official history

| Matcher | All episodes hit | All turns | Cold episodes hit | Cold turns |
|---|---|---|---|---|
| official | 968 | 26597 | 0 | 0 |
| L1 | 982 | 26763 | 14 | 41 |
| L2 | 686 | 2992 | 14 | 41 |
| L2_distinct_normalized_leaves | 201 | 555 | 0 | 0 |
| L3_raw_literal | 65 | 139 | 0 | 0 |
| L3_normalized | 65 | 147 | 0 | 0 |
| L3 | 65 | 147 | 0 | 0 |

### Undercounts and increments

| Population | Union | Incremental base | Affected rows | Newly affected rows | Rows gaining turns vs base | Extra turns vs official | Extra turns vs base |
|---|---|---|---|---|---|---|---|
| all | L1 | official | 70 | 70 | 70 | 166 | 166 |
| all | exact+L2 | official | 120 | 120 | 120 | 308 | 308 |
| all | exact+L3 | official | 0 | 0 | 0 | 0 | 0 |
| all | L1+L2 | L1 | 120 | 50 | 53 | 308 | 142 |
| all | L1+L2+L3 | L1+L2 | 120 | 0 | 0 | 308 | 0 |
| all | L1+reviewed_L2 | L1 | 81 | 11 | 14 | 196 | 30 |
| all | L1+reviewed_L2+L3 | L1+reviewed_L2 | 81 | 0 | 0 | 196 | 0 |
| cold | L1 | official | 14 | 14 | 14 | 41 | 41 |
| cold | exact+L2 | official | 14 | 14 | 14 | 41 | 41 |
| cold | exact+L3 | official | 0 | 0 | 0 | 0 | 0 |
| cold | L1+L2 | L1 | 14 | 0 | 0 | 41 | 0 |
| cold | L1+L2+L3 | L1+L2 | 14 | 0 | 0 | 41 | 0 |
| cold | L1+reviewed_L2 | L1 | 14 | 0 | 0 | 41 | 0 |
| cold | L1+reviewed_L2+L3 | L1+reviewed_L2 | 14 | 0 | 0 | 41 | 0 |

Disjoint masks use only turns outside the official history. A row mask is the union of its extra-turn signals. Absent masks have zero hits.

| Population | Only signals present | Rows | Extra turns |
|---|---|---|---|
| all | L1+L2 | 70 | 166 |
| all | L2 | 50 | 142 |
| all | none | 880 | 0 |
| cold | L1+L2 | 14 | 41 |
| cold | none | 18 | 0 |

### Level 2 quality on newly retrieved turns

The review covers every one of the 34 newly contributing leaf pairs and all 142 added turns. It supports 30 turns as practice of the same skill. Integer linear equations and forward/inverse parallelogram area are the accepted families. Direct multiplication and a missing-digit multiplication puzzle are adjacent. Shared endings such as 问题 can join unrelated word problems.

| Verdict | Distinct pairs | Pair/turn hits |
|---|---|---|
| accept | 2 | 30 |
| adjacent | 1 | 1 |
| reject | 31 | 111 |

| Audited pair | Rule | New turns | Affected rows | Decision | Witness current / prior |
|---|---|---|---|---|---|
| 乘法竖式 ↔ 乘法竖式谜 | both | 1 | 1 | adjacent: direct multiplication versus a missing-digit puzzle; excluded | 206 / 1389 |
| 乘法竖式谜 ↔ 除法竖式 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 212 / 54 |
| 亏亏问题 ↔ 排队问题 | edit | 21 | 7 | reject: different mathematical tasks despite shared characters | 1108 / 1063 |
| 亏亏问题 ↔ 烙饼问题 | edit | 3 | 2 | reject: different mathematical tasks despite shared characters | 226 / 3071 |
| 几何模块 ↔ 计算模块 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 3259 / 3257 |
| 变倍问题 ↔ 操作问题 | edit | 2 | 2 | reject: different mathematical tasks despite shared characters | 4465 / 1822 |
| 周期问题 ↔ 排队问题 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 443 / 1950 |
| 周期问题 ↔ 操作问题 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 4465 / 4553 |
| 周期问题 ↔ 烙饼问题 | edit | 2 | 2 | reject: different mathematical tasks despite shared characters | 226 / 1471 |
| 和差问题 ↔ 排队问题 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 5104 / 3914 |
| 和差问题 ↔ 烙饼问题 | edit | 2 | 2 | reject: different mathematical tasks despite shared characters | 226 / 3048 |
| 图形平移 ↔ 图形认知 | edit | 2 | 2 | reject: different mathematical tasks despite shared characters | 4145 / 3114 |
| 图形数独 ↔ 图形认知 | edit | 11 | 9 | reject: different mathematical tasks despite shared characters | 4133 / 2143 |
| 图形等分 ↔ 图形认知 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 2199 / 5623 |
| 图形规律 ↔ 图形认知 | edit | 3 | 3 | reject: different mathematical tasks despite shared characters | 2196 / 567 |
| 平行四边形面积公式 ↔ 平行四边形面积公式逆用 | both | 8 | 8 | accept: same area formula in forward or inverse use | 1366 / 2283 |
| 归总问题 ↔ 排队问题 | edit | 5 | 5 | reject: different mathematical tasks despite shared characters | 1108 / 1288 |
| 归总问题 ↔ 操作问题 | edit | 2 | 1 | reject: different mathematical tasks despite shared characters | 4465 / 1749 |
| 归总问题 ↔ 烙饼问题 | edit | 6 | 2 | reject: different mathematical tasks despite shared characters | 226 / 2121 |
| 排队问题 ↔ 盈亏问题 | edit | 7 | 6 | reject: different mathematical tasks despite shared characters | 1108 / 418 |
| 排队问题 ↔ 盈盈问题 | edit | 14 | 7 | reject: different mathematical tasks despite shared characters | 1108 / 1062 |
| 操作问题 ↔ 烙饼问题 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 4465 / 1672 |
| 操作问题 ↔ 还原问题 | edit | 3 | 1 | reject: different mathematical tasks despite shared characters | 4465 / 4524 |
| 操作问题 ↔ 页码问题 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 4465 / 4551 |
| 敲钟问题 ↔ 烙饼问题 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 226 / 73 |
| 整数简易方程 ↔ 整数系数方程 | edit | 22 | 6 | accept: both tasks use a one-variable integer-coefficient linear equation | 1524 / 3250 |
| 方阵问题 ↔ 烙饼问题 | edit | 5 | 4 | reject: different mathematical tasks despite shared characters | 226 / 2123 |
| 烙饼问题 ↔ 盈盈问题 | edit | 2 | 2 | reject: different mathematical tasks despite shared characters | 226 / 3072 |
| 烙饼问题 ↔ 还原问题 | edit | 2 | 2 | reject: different mathematical tasks despite shared characters | 226 / 622 |
| 烙饼问题 ↔ 间隔问题 | edit | 1 | 1 | reject: different mathematical tasks despite shared characters | 226 / 71 |
| 烙饼问题 ↔ 页码问题 | edit | 2 | 2 | reject: different mathematical tasks despite shared characters | 226 / 1493 |
| 物品代换 ↔ 物品搭配 | edit | 3 | 2 | reject: different mathematical tasks despite shared characters | 1111 / 1026 |
| 组合模块 ↔ 计算模块 | edit | 2 | 2 | reject: different mathematical tasks despite shared characters | 3816 / 981 |
| 逻辑分析 ↔ 逻辑绘图 | edit | 2 | 1 | reject: different mathematical tasks despite shared characters | 5856 / 573 |

### Explicit Gold references to the official total

Published Gold fields only (MR = the second final memory query/answer pair). Screen standalone integers and Chinese number words equal to the official count, plus first-exposure or no-practice language. Review numerator/denominator, unit, subject, time window, and whether current is included. Accept explicit related practice totals and denominators of related-history accuracy. For a zero feature, also accept explicit first exposure, including hedged phrasing. A new-problem metaphor alone is insufficient. Exclude amounts, dates, counts of correct-only answers, recent windows, selected IDs, different KCs and totals including current. Accept a clearly marked provided-slice count for current-related history as a citation of the statistic, even when the literal answer is correct for that slice. MR evidence labels distinguish statistics, provided-slice and history wording. Positive-feature rows that call a narrower leaf new without stating the exact feature count do not enter this count. A citation measures exposure to the feature; it does not itself invalidate the diagnosis class or establish a changed MR answer.

| Affected population | Rows | MR | Reason | Teaching content | Any | All three |
|---|---|---|---|---|---|---|
| Entire Gold | 1000 | 26 | 90 | 23 | 94 | 15 |
| Official cold | 32 | 23 | 32 | 20 | 32 | 15 |
| all / L1 | 70 | 11 | 15 | 10 | 15 | 8 |
| all / exact+L2 | 120 | 12 | 17 | 10 | 18 | 8 |
| all / exact+L3 | 0 | 0 | 0 | 0 | 0 | 0 |
| all / L1+L2 | 120 | 12 | 17 | 10 | 18 | 8 |
| all / L1+L2+L3 | 120 | 12 | 17 | 10 | 18 | 8 |
| all / L1+reviewed_L2 | 81 | 11 | 15 | 10 | 15 | 8 |
| all / L1+reviewed_L2+L3 | 81 | 11 | 15 | 10 | 15 | 8 |
| cold / L1 | 14 | 11 | 14 | 10 | 14 | 8 |
| cold / exact+L2 | 14 | 11 | 14 | 10 | 14 | 8 |
| cold / exact+L3 | 0 | 0 | 0 | 0 | 0 | 0 |
| cold / L1+L2 | 14 | 11 | 14 | 10 | 14 | 8 |
| cold / L1+L2+L3 | 14 | 11 | 14 | 10 | 14 | 8 |
| cold / L1+reviewed_L2 | 14 | 11 | 14 | 10 | 14 | 8 |
| cold / L1+reviewed_L2+L3 | 14 | 11 | 14 | 10 | 14 | 8 |
| Manually witnessed cold lower bound | 16 | 12 | 16 | 12 | 16 | 9 |

For example, learner [redacted] asks for successes, learner [redacted] gives a current-inclusive total and accuracy, and learner [redacted] includes the current QID. None supplies the exact prior-attempt total. The JSON retains broad numeric and first-exposure hits, original fields, and decisions.

Among L1 undercounts, explicitly cited MR totals break down by query scope as history 3, provided slice 5, statistical feature 3.

In addition, 5 positive-count polygon episodes explicitly call the leaf new/first or deny any prior practice, despite a recovered [3643]. Their UIDs are 426, 1227, 8486, 4546, 6465.

### Content evidence outside the literal matchers

- learner [redacted], current [3645]. 七边形 is an instance of 多边形; the heptagon stem asks for its interior-angle sum. [2201] 图形认知, 2021-05-28T12:15:28, response 1.

- learner [redacted], current [186]. Both problems require determining the parity of a sum of products. The earlier correct problem combines 3 times one score and 2 times the other. [1829] 奇数与偶数的加减规律, 2021-02-27T09:01:45, response 1.

- learner [redacted], current [359]. Correctly read a satisfaction-rating bar chart tagged 单一对象条形图 before the target tagged 条形统计图. [126] 单一对象条形图, 2020-11-30T13:03:41, response 1.

These individually checked witnesses establish a lower bound. The three deterministic levels do not enumerate all semantic relationships.

## Five verified Gold episodes

> 公开版省略逐项记录。

## Interim dossier

> 公开版省略逐项记录。

## Reproduction

From the workspace run

    <REPO_ROOT>/audit/longtutor/.venv/bin/python -B <REPO_ROOT>/audit/longtutor/scripts/audit_gold_kc_mismatch.py

The script writes the named JSON and Markdown files, loads the saved JSON, and checks the entire saved Markdown against a fresh rendering. No network or model client is used.
