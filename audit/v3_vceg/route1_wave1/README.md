# Wave 1 审计索引

在 route1_wave1 目录下执行 `bash reproduce.sh`。Python 3.9+ 标准库，使用相邻 route1_preflight 的冻结程序、白名单输入及正式裁判本地键。不会发出 SSH、Slurm、下载、推理或新写入。只核对归档中的集群 SHA 回执，无法离线重读远端权重。GPU 重跑需要新的批准和新目录。ops/ 下提交、排队和拉取程序是本次执行记录，不是本地复算入口。

## 证据链

- PREREG_AMENDMENT_V1.md 与 protocol/v1.sha256 先于首个作业。调度修改见 protocol/partition.md。初版发现输入只用 b00 至 b07。这一轮没有使用确认样本和旧测试数据。
- results/teach 是 116517。results/probe 留下 116521 的原始输入、日志和超时记录。失败输出放在 custody/ineligible_116521，永不判分。ops/quarantine.py 只读运维摘要和字节摘要。logs/probe_stop.json 的科学判定只描述首轮事件。
- protocol/TECH_RECOVERY.md 记录同一 tar 包的一次性恢复例外。recovery/ 与初次目录分开。ops/recovery.py 在有效作业链之外强制计入旧的 241 秒，实际约束取更紧的值。各步必须分别手动放行。初版脚本不感知后来的恢复，不能用于重新提交或跳过新的预算判据。
- inventory/ 内是上游版本、下载核验和共享权重摘要。logs/shared.check 与 logs/acquire.log 是远端逐片哈希回执。CPU 元数据检查最终以 logs/cpucheck4.log 为准。logs/guard_start.json 等记录链接监护。
- protocol/JUDGE_LOCK.md 与 judge.{1,2}.sha256、judge.sha256 依次对应 116523、116524、后续生成模型。旧锁的原始代码在 protocol/ 保存，详见 PRM_STORAGE_FIX.md 与 STAGING.md。计费包括 116523 的前向前失败。日志记载的 116527 是等待中撤回的 debug 预约，Mistral 唯一推理是 116536。results/j*/outputs 每份包含审查所需原始票据与模型信息。results/qualification.json 是最终 24 项核分，before_llms 是早期三模型快照。
- results/markers.json 是已经有票后追加的描述性审计，不能据此改准入规则。results/patterns.json 中固定首标记极性阈值的上限来自互不相交的正负样本逆序，未重新拟合。ops/qualify.py 调用原接口核分脚本交叉核对。
- protocol/TRUTH_PLAN.md、FORMAL_SCHEMA.md 与 truth.sha256 固定 128 族运行。脚本只将 16 片公开输入按原 truth_input 映射，不给裁判真值键。正式结论以 128 族为单位，同一题的两顺序和两断言必须全对。J1/J4 共享独解，不作为独立模型。未进正式集的系统不得计为正式失败。
- logs/*.psv 与 recovery/logs/*.psv 保存 sacct 作业与 .batch。主记录 ElapsedRaw 乘 GPU 数，MIG 按整卡保守计，不重复计费。results/ledger.json 汇总整波。custody/ 中有原始上行 tar 和回收归档。前期原始控制脚本按当时调度固化，勿直接运行。
- 加粗、票式、顺序与工具输出命中分析属于主结果后的描述性核查。界限见 protocol/AFTER_RESULTS.md、protocol/ORDER_POSTHOC.md。结果与正式判决分开存放。
- 主报告在上一级 ROUTE1_WAVE1_REPORT.md。SHA256SUMS 包含本目录内的所有交付文件和主报告本身，清单不自引用。
