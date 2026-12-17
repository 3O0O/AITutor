# 零 GPU 轨迹研究的复现入口

在本目录运行 `bash reproduce.sh` 即可。仅需 Python 3.9+ 标准库。无需联网、模型、集群或新的标注。

- `allowed.jsonl.gz` 为本次从已运行的评测目录投影得到的对话、终测统计与 Cold 记录。未导出隐藏题、隐藏答案、终测模型文本。原题答案仅有三个已曝光现场面板，保存在 sealed/source_answers.json。guide_slots.json 仅含槽回退数、分歧与长度。pull.sh、pull_gold.sh、pull_guide.sh 及对应 *_ro.py 记录只读来源，不属于本地复算。不要在盲评时给读者这些文件。
- 依赖原项目相对路径下的 option1 三个 live_summary 及 mtb_step1_sealed 下既有报告。只读。common.py 建立源题和题族索引。历史 Edu 未完成的 238 道题仅有对话，绝不作零分补值。未读取受保护七题的题面、答案或分数。历史账本使用 seek 跳过受保护行，SQLite 只按许可索引在 immutable 模式投影。现场 1,416 条命中逐源与已有结果核对。
- discover.py 生成发现盲包。独立阅读原始引文在 blind/d*.tsv。taxonomy.md 是看到开放编码后冻结的结构化判定说明。validation.py 为首批分层抽样，extend.py 补齐两个现场面板，holdout.py 为独立历史和 fast 复核。complete.py 补足所有尚未判读的不同文本。各轮冻结清单为 freeze.json、expand_freeze.json、replication_freeze.json、finish_freeze.json。不要在常规复算中重建冻结材料。盲包只有随机编号与原始 S/T 文本，自然语言可含风格线索。读者分线程独立，未向其提供分数、键、臂或题解。同一盲包内同索引最多一次。原始盲评是数据，脚本精确复算统计，无法保证重做主观标注得到相同结果。
- metrics.py 定义效应。quant.py 汇总对照与历史交叉表。split.py 给出固定记录下 8 对 8 的精确超几何及配对差分分布。checks.py 卷积到整组，复核回退、重复文本和 Cold 对照。screens.py 生成全量机械特征与 ledger.json。join.py 验证 SHA、每个轮次的逐字引文、枚举和连接。semantic.py 输出首批与扩展语义、抽样权重及复读一致性。deeper.py 拆解同题变化和实际可见通道。census.py 为全量盲审。crosscheck.py 核对两位导师在相同题上的错误处理。section5.py 和 tables.py 导出中文数字表。assemble.py 将正文与表格和结尾拼成报告，常规复算不重写报告。verify.py 调用 reconcile.py 核对关键数值、表格、文字拼接和归档散列。manifest.json 可用于核对输入与结果。
- 数据字典中，F=W 表示盲读发现原题末态错解，终测 W 表示格式可判但未命中，二者不可混用。Z=0 仅表示整段对话未出现原题正确最终结果。A 是实质沿用或明确认可，可包括学生复述导师所犯的错。负差表示该特征为真时迁移更差。paired 表中两位状态码顺序始终是基准臂、实验臂，H/M/W 是后减前。split 表的同题首半差为正表示候选臂好于 N。概率只对已经保存的固定轨迹和固定 16 抽成立。
