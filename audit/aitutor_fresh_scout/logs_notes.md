# 长期学习日志复核附录（2026-12-17）

## 判定与可复核读数

**换目标方案 Stop，保留数据资源。** 同一个学生重做几项过去求过提示的练习，导师只有一次主动检查机会，按将来失分风险排序，会不会优先选出本来就会用提示的练习，漏掉日后没有点提示却重复尝试的练习？承认重复尝试也可能是有效探索。只评估两种可观测事件的排序冲突，不能推断学生需要干预、干预会改善学习、平台没有提示以外的其他帮助。

[Junyi 官方卡](https://www.kaggle.com/datasets/junyiacademy/learning-activity-public-dataset-by-junyi-academy)｜[许可元数据](https://www.kaggle.com/api/v1/datasets/view/junyiacademy/learning-activity-public-dataset-by-junyi-academy)｜[ZIP](https://www.kaggle.com/api/v1/datasets/download/junyiacademy/learning-activity-public-dataset-by-junyi-academy)。CC BY-NC-SA 4.0，实下 SHA256 `d3272a56b3657d19e94f9c4b3c00b7d6b83694c9e9969237d8903ada86d3e7d9`。解压后三个 CSV，在独立临时目录用 Python 3.9、duckdb==1.4.5 执行 [junyi_probe.py](junyi_probe.py)，查看[读数](junyi_probe.txt)。本地留存 J.db 含散列键，勿分发。以下为一次探索性统计，已看结果的切片只作开发用途。

- 2018–19 学年全量 16,217,311 行，72,758 个 uuid（用户表也为 72,758，卡写 72,630），1,326 个 ucid（内容表有 1,330，含中文练习名），25,785 个 upid。失分行 4,804,753 中 3,703,240 伴随提示，约 77.1%。不能推断提示导致失分。时间戳只有每小时四个刻度，不能按文件顺序排同刻度内先后。每个练习内部的序号另行核验，见下。
- 按学生、练习、日期汇总。每项按前次练习日末桶至回访日首桶相距 24h–30d，前次练习日有提示筛选，按同一学生同一回访日取至少两项。候选清单由事实回访重建，部署仅限事先给定清单场景，不能声称预测将回访哪项。全样本 70,575 组、16,156 人、217,788 项。回访首桶任一行 `total_attempt_cnt>1 AND NOT is_hint_used` 为 Z，另一行可有提示。首桶任一行 `is_correct=False` 为 Y。
- 参照库取 DuckDB hash(uuid) 偶数且回访早于 2019-02-01，开发取奇数且此日以后含当日。开发 15,458 组、4,539 人、45,350 项。每组只选一个，平分并列，各组等权，包括全阴性。先验为按练习或按前次日行为四维箱（题量封顶 5、提示行数和无提示多尝试行数各封顶 2、失分率乘 3 下取整）分别计数，加 20 个伪观测，Z 与 Y 先验均值 0.15、0.50。两个查表值相乘作排序，同特征换目标。各读数列顺序见脚本末段。
  
| 规则 | 命中 Z | 命中 Y |
|---|---:|---:|
| 随机期望 |20.06%|56.19%|
| 前次日失分率 |21.40%|62.54%|
| 前次日无提示多尝试率 |23.44%|57.60%|
| 练习 Z 先验 |24.12%|58.76%|
| 两表 Y（s6） |22.40%|63.98%|
| 两表 Z（s5） |24.78%|59.15%|
| 练习 Z 先验 ×（0.1 + 前次日无提示多尝试率）（s7） |24.89%|58.61%|
| 后见 Z 最大值 |42.31%|—|

s5 对 s6 的 Z 差 +2.39 pp，人聚类正态近似 95% CI [1.82, 2.95]。收紧为整个首桶无提示且有多尝试，9.39% 对 8.03%。后见上界比 s7 高 17.42 pp，但可达差距未知。**最尖锐反证**为限定整组各项首桶未来题量一样，仅 3,066 组，s5 9.51% 对 s6 8.87%，差 +0.64 pp，CI [−0.07, 1.35]，后见仅 15.39%。这是事后敏感性分析，未来题量不可入模，结果提示可能只是多做几道更容易观察到事件。若前次日各项完全没有无提示多尝试，9,489 组，s5 15.73% 对 s6 14.68%。说明高上界不能证明大块增益可实现。

开发例 `03fac0526ac6`，被乘数或乘数未知与毫米综合练习，前次日各 4、9 条，提示 1、5 条，未用提示的多尝试 1、0 条。回访各 4 条，前者出现 Z 且无提示，后者用了提示未出现 Z。两项 Y 都命中。s6 选后者，s5 选前者。由脚本按条件查找，非随机案例。

### 固定每项只有一次机会（追加核验，建议主指标）

[第三方字段说明](https://pomingchen.rbind.io/blog/eda-on-log-problem-dataset/)把 `problem_number` 解释为该学生在这个练习遇到的题序，`exercise_problem_repeat_session` 为某道具体题遇到的次数，不宜用后者排练习内部题序。用原数据交叉查证，2,865,684 个学生×练习×日中，只有 2 个日组有重复题号，最小题号所在时间与最早桶不一致 0 次，当天最小题号不高于上次最大题号 0 次。要求当日题号全唯一、最小号在首桶、跨日严格增加。仍为 15,458 个开发组。首题的 `is_hint_used` 与 `total_attempt_cnt` 均为该题整条记录的汇总，不能断言学生尝试的动机。

1. **首题实测。** 将 Y 和 Z 同时改成该练习回访当日最小题号那一题上的事件，按同一统计方法重新建表。命中首题 Z 的概率依次为随机 7.345%、按历史失分率 7.453%、按前次日未用提示多尝试率 8.660%、s5 8.776%、s6 7.625%、s7 9.035%，后见 18.528%。s5−s6 为 +1.15 pp，人聚类 95% CI [0.76, 1.54]，而首题 Y 为 37.87% 对 43.72%。s7 距后见上界 9.493 pp，仅可解释为候选池容许的最大差距。限定前次日每项既有提示又有无提示多尝试，剩 3,891 组，随机 12.41%、s7 14.61%、上界 27.06%；前次日每项只有提示、从未无提示多尝试时，9,489 组，随机 5.02%、s7 5.56%、上界 12.21%。主表例 `03fac0526ac6` 在首题上也成立。
2. **每项首桶均匀抽一题。** 用首桶内无提示多尝试的行占比作为解析期望，直接复用原首桶模型的选择，随机 6.420%、s5 7.973%、s6 7.096%、s7 8.116%，后见选最高比例 14.658%。此后见指标只能选练习，不能指定随机抽中的题。脚本每条策略的输出为组数、命中 Z 百分比、命中 Y 百分比、均匀一题的期望百分比、平均首桶题量；`zv` 为按比例选择的后见上界。配对行依次为学生数、组数、s5−s6 的 Z 差及人聚类标准误、两者各自 Z、Y、该桶全程无提示且 Z、后见 Z。
3. 固定机会后已有差距仍为正，但没有达到下文拟定的 2 pp、1 pp 门槛。把首题放主位，整组等题量改为敏感性核验。所有分析均为探索，切勿把事后写的阈值说成预注册。只靠查表换目标建议停止；若要复核，在另一时间与用户划分上先跑 CPU 即可。

## 最近反证

- [Not all who avoid help are lost: The relations between help avoidance and performance in a digital learning platform](https://doi.org/10.1016/j.cedpsych.2026.102505)，Contemporary Educational Psychology 87，2026.12，摘要与 Highlights。ASSISTments 中基于阈值的避免求助量度与远期成绩关联弱，策略性坚持可与更高分相关。直接否掉“重复尝试就是该帮”。
- [Examining Variation in How Guided AI Tutors Resolve Student Impasses](https://arxiv.org/abs/2609.38346)，2026.12.14 v2，摘要。1,260 真实化学辅导会话、20,462 学生轮、6,630 困境轮，分析已发生困境中的导师应对。本问题限定跨日回访之前的清单排序。
- [HelpCoach: Scaffolding Targeted AI Help-Seeking During Problem-Solving](https://arxiv.org/abs/2609.28918)，2026.09，40 名大学生 Web 编程学习，辅助学生主动提出更具体的请求。未覆盖无平台提示重复尝试的跨日选项。
- [SQGKT: Student-question interaction graph-based knowledge tracing](https://doi.org/10.1016/j.eswa.2025.129175)，Expert Systems with Applications，DOI 2025，已经联合建模能力、尝试和提示，加入特征没有创新性。
- [Temporal Smoothness Doubly Robust Learning for Debiased Knowledge Tracing](https://ijcai.org/proceedings/2026/415)，IJCAI 2026 主会，明确处理选择性观测。行为日志上恢复全部未练习项目效应不可声称。
- [A Causal Framework for Estimating Heterogeneous Effects of On-Demand Tutoring](https://educationaldatamining.org/edm2026/proceedings/2026.EDM.full-papers.85/index.html)，EDM 2026。来自 Eedi 试验治疗组的实际按需人工辅导，估计即时影响并有安慰剂检验。不能将每次求助视作随机分配。

## 只值得先做的证伪

用前述记录未用于开发对比的偶数学生后期回访，重建时间隔离的早期奇数参照。先在每人每日选择候选的条件下，按首题评分，至少 3,000 组，附按实际未来首桶等题量分层构造的配对，另以首桶均匀抽一道的解析期望 `无提示多尝试条数 / 桶题量` 全集复核。等题量只供评分方构造敏感性测试。CPU 对照包括 s1–s7、与目标相同的历史相似人 kNN、最近 3 个练习日的指数衰减无提示多尝试率。若固定机会后 s5−s6 的 Z 命中差不足 2 pp、95% 人聚类区间跨 0，或全量均匀一题差不足 1 pp，停止该机制。样本太少则不判。过关才跑 Qwen3-32B 同信息直接挑选与分两步先分提示、再算 Z 的比较，输入截至前日的中文练习名、近三练习日的题量/提示/无提示多尝试/失分率、时间间隔、两表先验。互换练习间个人记录保留练习先验作破坏性对照。随机 3,000 组×2 臂，每次 800 输入、32 输出，至多 480 万输入、19.2 万输出，假设 150 输入与 20 输出 token/s 分时约 12 小时，本地无 API 支出。比全部直接 Z 对照最好者还高至少 2 pp 且学生聚类 CI 下界大于 0，交换个人历史后优势至少减半，才考虑以分离求助倾向和错误风险为机制。当前不建议训练。即使过关，主会主观机会低（约 10%），需另有平台重复和更远期真实结果证明检查的教育价值。

### 补跑结果

写下以上 CPU 门槛后，已用同平台互补分组实测。复核时把脚本参照库 `u%2=0` 及评估集 `u%2=1` 对调，日期不变，只看 `Outcome first` 的 h>0 部分。[互补组结果](junyi_complement.txt)显示 4,332 名学生共 14,716 组，s5、s6 首题 Z 命中分别 9.246%、7.739%，差 +1.507 pp，人聚类近似 95% CI [1.10, 1.92]，低于 2 pp。s7 为 9.210%。首题模型选中练习的首桶均匀抽一题命中期望为 7.895%、6.971%，差 +0.924 pp，也低于 1 pp。此前全样本聚合已可见，不能作独立盲测。**执行 Stop**，不再为这种目标替换跑 LLM。未来若有独立干预证据或跨平台更强机制才另论。

## 其他复核入口

- [ASSISTments 2009–10 官方修正版](https://sites.google.com/site/assistmentsdata/home/2009-2010-assistment-data/skill-builder-data-2009-2010)，有一行一技能和技能合并版，引用要求明确，通用再许可未确认。[DBE-KT22 Table 1](https://arxiv.org/pdf/2208.12651#page=5) 对 2009–10 列 4,217 人、346,860 条、26,688 题，不能直接拿作所有版本分母。该表 Junyi 2015 为 247,606 人、25,925,992 次、722 练习，与本实验版本不同。
- [DBE-KT22](https://doi.org/10.26193/6DZWOH)，同表 1,361 人、167,222 次、212 题、98 知识点。[DataCite API](https://api.datacite.org/dois/10.26193/6DZWOH) 标 openAccess + custom terms，要求引用，ADA 端本次未连通，不计即取开放授权。
- [EdNet](https://github.com/riiid/ednet) 官方 README，CC BY-NC 4.0，Santa 784,309 人、131,441,538 交互、13,169 题、1,021 讲座。KT1–4 粒度互相包含，不能相加。KT2 下载短链实测跳到 Drive，未下整包。
- [FoundationalASSIST](https://huggingface.co/datasets/ASSISTments/FoundationalASSIST)，1,722,169 次、5,000 人、3,395 题，CC BY-NC 4.0 加审批、地区和责任使用条件，不能假定可用。卡列旧版缺 70 万行和任务 5/6 匹配代码潜在问题。0 分可含索助后答对。
- [Duolingo HLR](https://github.com/duolingo/halflife-regression) 的 [Dataverse](https://doi.org/10.7910/DVN/N8XJME) 约 1,300 万练习词条记录，[元数据](https://dataverse.harvard.edu/api/datasets/:persistentId?persistentId=doi:10.7910/DVN/N8XJME) 数据许可 CC BY-NC 4.0，代码 MIT。[直下](https://dataverse.harvard.edu/api/access/datafile/3091087) 已读首 50 万行，整包超时。按词条会话汇总，未提供逐字原答。已有 [Revisiting Half-Life Regression for Explainable and Personalized Spaced Repetition in Duolingo](https://proceedings.mlr.press/v339/ilidio26a.html)，2026 PMLR workshop。
- [Duolingo SLAM](https://sharedtask.duolingo.com/2018)，英语、西语、法语，超过 6,000 人和 700 万词。[Dataverse v4 元数据](https://dataverse.harvard.edu/api/datasets/:persistentId?persistentId=doi:10.7910/DVN/8SWHNO)，CC BY-NC 4.0，需要提交 guestbook，匿名下载返回 400。
- [CausalEdu](https://github.com/Eedi/CausalEdu)，Eedi × Microsoft，有 A/B 聚合效应和专家构念关系。实际[文件清单](https://github.com/Eedi/CausalEdu/tree/master/data)包含构念实验 ATE、训练记录及先修关系，仓库顶层未见独立许可，不能默认有逐人反事实或放行。
