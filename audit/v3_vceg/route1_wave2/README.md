# Route 1 · Wave 2 本地复算

在本目录执行 `bash reproduce.sh`。只需本机 Python 3（本次为 3.9 系列）、Bash 和 shasum。复算不调用 SSH、Slurm 或 GPU。程序在本目录建临时子目录，重算后以字节比较核对既有表，退出时清理临时表。不要直接执行 ops 中的部署与监控入口。它们是执行留档，运行权限与预算限于本波。

- [判决书](../ROUTE1_WAVE2_REPORT.md) 和 [机器裁决](results/discovery_status.json)。只有 full_release（归档引用） 存在且输入、谱系、双状态和全部 7,680 个位置通过，程序才读发现键。
- [登记](WAVE2_AMENDMENT.md) 与 [签名清单](protocol/)。队列技术增补仅覆盖小模型裁判作业。无已启动作业被撤回或复跑。诊断只沿用 W1 已有的 J1/J4 原票。
- 账本（归档引用）、原始 sacct（归档引用）、队列状态（归档引用）。单卡主记录秒数累加，MIG 按整卡。SSH 主连接的 online 与 watch_running 见 logs/guard.final.json。
- [发现表](stats/scored/REPORT.md)、判分逐行（归档引用）、完整统计（归档引用）、[六序分摊](results/attribution.json)、[事后样本内检查](results/diagnose.json)。
- [七套裁判诊断](results/matrix.md)、[配对与部分识别](results/paired.md)、[拆分](results/details.md)、首末标记（归档引用）、[辅助检查](results/mechanism.json)。interim 仅是 Mistral 取回前的六套中间快照，禁止与最终 results 加总。
- 原始输入、打分器和回传在 results/{probe,s1,s2,jrm,jllama,jmistral}/。custody 存各作业目录的部署包及输出压缩包，waiting 只保留零秒撤单材料。重复封存用于校验，不再计入样本。judge 中是冻结代码。stats 下为纯本地统计程序。
- 复算依赖同级 route1_preflight 中的实验代码、frozen/discovery/b00 至 b07 与独立 truth_frozen/keys.json，以及 route1_wave1 中的已锁教学输入及 116517 课堂、J1/J4、统计脚本、接口与账本。需保留相对路径。不要运行上游整库扫描。本清单只散列本波资产及本波报告，授权依赖由 protocol/*.sha256 和代码中的清单逐项验证。
- [第二波计分说明](stats/matrix_notes.md) 区分聚合单位及口径。两套解析不是两次独立试验。缺席者不能从条件准确率推断。所有新增系统的资格保持不变。
