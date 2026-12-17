# 02:53 CST，权重存储兼容修复


保持严格无多、缺或错配键，增加一个等形状存储层接收未使用的 lm_head.weight，明确不调用、不与输入嵌入绑权。保留 use_cache=False、全参数加载、head、精度、提示、所有标签定义和判据。另开 jrm2 重试，空结果旧作业只计费。前锁 judge.1.sha256、collector.1.sha256 的原码保存在 protocol/rm.1.py 和 protocol/collector.1.py。
