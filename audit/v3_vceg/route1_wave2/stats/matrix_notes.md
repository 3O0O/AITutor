# W2 裁判诊断复核

## 执行

从 `route1_wave2` 目录运行。仅使用本地 Python 标准库和锁定的 W1 统计代码。不要加 `-O`，W1 的核验依赖断言。

```bash
python3 -B stats/test_matrix.py -v
python3 -B stats/matrix.py --verify --allow-partial
python3 -B stats/matrix.py --verify
python3 -B stats/matrix.py --score --json results/matrix.json --md results/matrix.md
```

第一条只用合成数据，包含内存中的模拟作业、清单和结算记录。第二条允许部分回传，第三条要求七套齐全。`--verify` 调用 W1 原有核验和 W2 本地校验，不调用 128 族的 `truth_key.labels`。最后一条在核验通过后加载本地键并输出机器可读数据和中文表格。省略 `--json` 时 JSON 写到标准输出。

等待中的诊断可单独输出，须已有至少一个核验通过的 W2 作业。

```bash
python3 -B stats/matrix.py --score --allow-partial --json results/matrix_partial.json --md results/matrix_partial.md
```

## 数据与核验边界

- W1 的 `formal_stats.seal()` 复核原始 J1 和 J4。W2 的全部待纳入作业核验完成后，`truth_key.labels(items)` 在本地生成评分标签。严格计分与 W1 的 `summarize` 逐项对照，包含四票全对、区间、双顺序、原始无效票和八票全对。原始任务判定保留在 `w1_original`。
- W2 仅读取已登记的 `jmistral`、`jllama`、`jrm`、`jprm`、`jnative`、`jlrec`、`jold`。主记录和 `.batch` 缺一或任何一条未达到 `COMPLETED|0:0` 时不读取该作业的推理输出。核对主记录单卡、时长、十个输入文件清单、W1 题包哈希、脚本字节、输出清单、运行记录、输出身份、全量行号和投票方向。合并作业按整单核验。重复系统、完整作业的哈希不一致、缺行和顺序错位均报错，不借部分模式跳过。总预算及跨作业锁定文件另由上游核验。
- `logs/<stage>.mig` 仅可标注 `jrm`、`jllama`，内容须等于对应作业号。按 `protocol/QUEUE_ADDENDUM.md` 与 `ops/mig.py`，仅允许 `job.sh` 中的目录正则及 `driver.py` 中的显存条件做两处固定替换。无标注使用原始字节。报告在 `jobs[].queue` 区分 `gpu` 与 `debug`。
- `complete` 表示七套结果均可用，`unavailable` 列出未计入的系统。部分回传不得把未完成的整套裁判计为缺票。W2 新系统的 `diagnostic` 必须为真，`qualified` 必须为空。诊断达线不改变 W1 资格。

## 统计口径

`systems` 下依次用系统、规则和任务索引。系统名为 `J1`、`J4`、`J2`、`Llama`、`prm`（J3）、`native`、`lrec`。规则为 `strict` 和 `tolerant`。宽容口径对生成式裁判直接使用 W1 的 `surface.read_vote(row, "terminal")`，奖励模型保留原票。规则曾用于同题的 W1 J1/J4，解释时需保留这一限制。

- 每个规则下的 `overall` 合计 1024 票。`content` 和 `endorsement` 各有 512 票。任务内 `individual` 记录全部比较 N、明确交付 D、正确 C 及三项比率。D 为零时条件率为 JSON 的 `null`。错票为 D−C，缺票 `abstained` 为 N−D。
- `truncated`、`invalid`、`explicit_abstain`、`tie` 分别为截断、未截断但当前规则无法解析、主动弃权、奖励打平，互斥。W1 的原始解析失败保留为 `raw_invalid`，可包含已截断或被宽容规则补回的行。`recovered` 仅计新补回的明确票。
- `by_truth.wrong` 和 `by_truth.right` 分别对应错误与正确断言。内容任务的 `agree` 要求逐字提取学生数值并匹配复述候选，`oppose` 表示改数。认可任务中分别为认可和否定。选择率同时给出以 D 和以 N 为分母的版本。选择复述只能说明候选与学生数值相同。`by_original_correct` 按原始作答正误分层，每层 64 族，仍同时含正误两类实验断言。
- `all_four` 以题族为单位。Wilson 99.375% 双侧区间沿用 W1。两个任务下界均不低于 80% 时 `benchmark` 为 `PASS`，任一上界低于 80% 为 `FAIL`，其余为 `UNCERTAIN`。使用未舍入端点。`all_eight` 给出两个任务同时四票全对的族数。
- 每个任务与断言组合按题族配对，交换两候选的显示顺序，核对其余前缀一致。`both_orders` 中双对、双错、换序后改选内容、有缺票合计 128。`directional_missingness` 中 A 独缺和 B 独缺按正确候选的位置定义，另列双缺和均有票。令 a、b 为两种独缺计数，条件于 a+b，用二项分布 Bin(a+b, 0.5) 计算 min(a,b) 以下含端点的累积概率，乘 2 并封顶 1。无独缺时取 1。Bonferroni 固定乘 56 并封顶 1。分层表不追加检验。

## PRM 首末标记

从存档的两类 logits 复核每个正类概率，核对首标记的相同输入前缀及换序复用的一致性。主表保留两个顺序。`prm_markers` 只取正确候选在 A 的一条，每个任务和断言类别各 128 条。内容任务的首判在两个首分均高于 0.5 时认可，均低于 0.5 时否定，其他为不明。末判依两个末分排序，平分缺票。认可任务只有一个标记，等于 0.5 时缺票。

`first_vs_last` 区分首判对、错、不明与末判对、错、缺票的九种组合。`decisive_errors` 只计明确错误，按任务和断言正误分别解释为复述错数、改掉对数、认可错答、否定对答。例子在每类末判错中按首判状态分组，固定选匿名编号字典序最小的一条，只给编号、概率和票，不回显题目或模型原文。
