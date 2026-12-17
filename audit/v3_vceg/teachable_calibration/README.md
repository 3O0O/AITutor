# 可教区间校准 · 复算指南

在此目录执行 `bash reproduce.sh`。复算只使用 Python 3.9+ 标准库和本目录中的冻结输入、已保存的课堂及原生判分。完整性清单还涵盖上一级的判决书。遇到漏题、摘要不符或决策不一致时脚本会停止。不调用 GPU，不联网，不读旧混合分区。

## 冻结和题源

- PREREG.md、register.sha 记录主设计与开发数据。isolate.py 仅用于首次截取开发前缀，旧脚本生成的 split、lessons、gold、exam 均按开发在前落盘。打开二进制无缓冲句柄，逐字节读到第 32 个值即退出，课堂题、答案及变式的每个键当场与开发白名单比对。没有对混合文件做全量哈希或反序列化。复算禁止重新运行该脚本。
- anchors.py 在已有环境只读四个 MATH 训练分区的题面与等级，按哈希取 136 个技能锚，见 blind/anchors.jsonl。每条均有原分区 SHA、行号。32 个锚的序号已写入预注册。blind/lessons.tsv 和 exams/transfer.tsv 由两个独立模型上下文分别根据锚撰写。后者给两道变式、各自答案及解题依据。不要将 exams、blind/qc*、评分文件或原始样本交给导师。
- blindset.py 为初次盲核制作打乱顺序、无答案的题组三元组，三名隔离模型审读者各负责一个互斥分片。blind/verify*.tsv 为三份原始复算与技能判断，每族一位。mk_hard.py 重建并检查筛选记录 exams/drop.json、课堂与甲乙分配。每一条执行数据的题面、动作和答案均落在 inputs 或 exams 中。原始难度评级只属于锚。
- logs/easy.sha 和 logs/hard.sha 为两组上传清单，所含提示文件直接复用前一轮留存的不带样本的提示模板。对应 .lock 为提交前本地封存时间。logs/design.sha 包含盲核材料与全体输入，早于难题推理。运行中另存 CHECKS.md、logs/scoring.lock，与主判决分开。时钟分别为本机 UTC 与集群北京时间。

## 部署与运行

- code/ 和 inputs/models.json 保存推理、环境、模型路径、权重分片大小及配置和 tokenizer 哈希。固定 vLLM BF16，GPU 数为 1。远端初次执行目录为 <CLUSTER_DATA_ROOT>/projects/acl-calib-20261217-0013 下的 easy、hard。为保护原始结果，勿重复运行 submit.sh、shorter_slot.sh 或 capture.sh。
- submit.sh 初次提交两份短任务和一个 11 分钟任务。集群不允许修改已提交的 wall time。shorter_slot.sh 只针对本轮尚未分卡的 H7 初次申请，核对本人、目录、作业名和 PENDING 后取消，改报 7 分钟以争取空档。原单未启动、没有 batch，见 logs/cancelled.psv。成功作业逐一从 logs/sacct.psv 复核主作业和 batch，按主作业 elapsed 秒计费。列定义见 capture.sh。
- 评测器 code/grade.py 依赖服务器上已有 eduardo_score.grader 和 math_verify。归档后的统计不需要这些依赖。raw 各配置保存 cold、class、final、score 四类记录。C 是原题独立冷答，N0 是变式无课堂，R 是自查，G 是引导，W 是示范。记录由 k、m、r、a 联合索引，m 为变式序号，r 为同变式重复。指标 closed、natural800、natural 分别指统一收尾、自然 800、自然 1600。命中 H、无可判末框 M、有框未命中 W 互斥。

## 统计

analyze.py 对每个题族用配对差做重抽，同一配置同一口径下所有对照使用相同抽样索引。为节约运行时间，在 16 位不进位的槽内同时累加若干对照，verify.py 另以逐项求和复核主要区间。cells.json 保存每族每臂每口径 8 个 H/M/W 标签，前四个属于甲，后四个属于乙。statistics.json 保存原始计数、差值、置信区间、成对转移、动作选择空间与全部判据。checks.json 为敏感性补查。原生数学等价评分是主口径，严格数值核查只覆盖末框内可直接读出的数字。manifest.json 包含所有定稿文件的摘要，不包括自身。

### 本轮运行例外与补查


登记时的 accounting.py 只接受主作业和 batch 同时成功的普通情形，其原始文件保留。看到状态异常后，在读分和计算结论前增加 operational.py，单独处理这一个已完整写出且独立复验通过的异常，按实际主作业秒数计费。该脚本调用 verify.py 检查输出清单、逐抽覆盖、输入哈希、封存顺序、种子和长度。判据、统计代码、数据与预算均未修改。logs/queue_adjustment.txt 仅记录未修改成功的原始申请参数。

tables.py 生成 tables.md。format_probe.py 为解盲后的额外口径核查，取主预算输出末 180 字符中去除逗号后的最后一个带符号十进制数字，与整数键比较。它可能误读单位、分母、无关数字，不能替代原生答案框或人工正确性判定。
