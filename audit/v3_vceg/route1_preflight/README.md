# Route 1 Stage 0

**HOLD。只完成建库、静态盘点与离线测试。** [PI 放行表](../ROUTE1_PREFLIGHT_STATUS.md) · [预注册](PREREG.md) · [数据边界与版本履历](DATA_AUDIT.md) · 盘点（归档引用） · 输入摘要（归档引用）

## 本机离线复算

在本目录运行 `bash reproduce.sh`。默认采用本机已有的 Python 3.12 运行时，可用 ROUTE1_PYTHON 指定兼容 Python。常规核验只用标准库和随附的 macOS arm64 tokenizers 0.21.4。其他平台须用兼容原生库，不能在封存包内覆盖依赖后再做原始清单验证。复算不连接 CLUSTER、不导入推理引擎、不提交作业、不调用模型或执行远端盘点脚本。全目录校验在首尾各一次。测试只在 logs 下创建自动清理的临时模拟目录。不要把复算日志重定向到已封存的目录内。

- tools/manifest.py 校验全部文件与清单。SHA256SUMS 另覆盖 manifest.json，自身摘要列在外部报告。tools/contracts.py 复核输入索引、布局、语法和本地公开模型身份。INPUTS.sha256 含实验代码和布局摘要，后者再覆盖 32 组实际输入和键。
- tools/freeze_v0.py → freeze_pre.py → cross_pre.py → freeze_math.py → cross.py 复算争议、版本、数学键、共性结构和分区。tools/interfaces.py、freeze_truth.py、endcheck.py、token_audit.py 复算接口、答题链、校验位和 PRM 输入长度。once 在已有文件不同的情况下拒绝覆盖。
- math、editor、replacement、blind、judges、review_history 是证据，不能被部署脚本递归打包。各代理的演算草稿只是记录，不是自动运行入口。只使用 frozen 下的新分区、truth_frozen 下的过程组与 interfaces 下的校验组。不要把含键的父目录发给盲评。
- cpu 是本机建库阶段的一次性模拟器，非正式学生。cpu/collect_cpu.py 没有列入复算。它用 NumPy 2.3.5、onnxruntime 1.22.1、CPUExecutionProvider 和基于公开版本锁定的 Q4 权重。原始输出为权威记录。inventory 内的远端读取器仅记录盘点方法。inventory/prm_meta 中的公开代码是静态文本，禁止未经审查改为自动执行。

## 第一笔作业的本地准备

本目录没有 RELEASE.json，不生成签批，也不提供自动远端执行入口。experiment 中的工具按三阶段分包。以下描述供后续另批，当前不运行、不上传。

1. 先完成强裁判和 PRM 获取、校验、接口验收及书面授权。每次批准必须绑定清单摘要和可用预算。未来只在新空目录工作。experiment/weights_check.py 用于获批后再次只读核对三种正式权重的完整 SHA。worker 运行时复核配置、尺寸、tensor header SHA。若缓存变化，重新登记。
2. package.py 的 teach 仅打包 64 族原题与示范，冷答、A、B、两轮课堂分进程执行。probe 在教学封存后通过 --completed 接收教学目录，仅发 b00 的学生历史与 α。remaining 再以 --probe-root 绑定 b00 探针，只发 b01–b07。每阶段要求空目的地，产出 stage.sha256 和本阶段独立作业脚本。任何其他文件、答案、β 和确认集不得出现在包中。模板里有集群路径、单卡、目录、授权、时限、散列和作业 ID 防误启检查。授权文件需后续人工签批流程提供，布尔闸门不能替代外部权限控制。
4. 只有全部三段完整后才能在本机调用 decision.py，依次给 teach、probe、remaining 和新的结果文件路径。返回有理数分数、各臂 H/M/W、分设计计数、赢家与停止条件。输出的 advance 只决定是否提出新申请，不授权确认。test_offline.py 与 test_guards.py 中的构造值只验证程序，不能用于科学推论。
5. 研究队列只在发现段可行后再决定是否投入确认。接口验收若需 GPU，必须先单独列账。冻结材料不含真实的 J1–J4 施测结果、自然导师候选或确认阶段提交脚本。
