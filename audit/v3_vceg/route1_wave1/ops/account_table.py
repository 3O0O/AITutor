"""Plain-language accounting table rebuilt from post-job receipts."""
import ledger
m=ledger.ledger()
def hours(s):return f'{s/3600:.6f}'
print('## 账本与复算\n')
print('|作业|用途|分区|主记录|.batch|单卡秒|\n|---|---|---|---|---|---:|')
names={'teach':'64 族课堂','probe':'首个探针','jrm':'PRM 载入拦截','jrm2':'PRM 与两套旧 RM','jqwen':'J1、J4 接口','jmfull':'J2 接口','jllama':'Llama 接口','fqwen':'J1、J4 正式检验','R1-probe':'整卡探针','R1-remaining':'余下 56 族'}
for j in m['jobs']:
 print('|{id}|{label}|{partition}|{mainstatus}|{batchstatus}|{seconds}|'.format(label=names[j['stage']],mainstatus=' '.join(j['main']),batchstatus=' '.join(j['batch']),**j))
s=m['seconds']
print()
print('116515、116527 仅在等待状态撤回，均为 0 秒，无 .batch。主作业取 sacct ElapsedRaw × 1，debug 的 MIG 也按一张完整 H100 保守扣除。所有失败计入，.batch 不重复计。')
print()
print(f"发现 {s['T1']}/2,120 秒（{hours(s['T1'])} H100-h），接口 {s['jury']}/900 秒（{hours(s['jury'])} H100-h），正式检验 {s['formal']} 秒。合计 **{m['total_seconds']}/4,320 秒，{hours(m['total_seconds'])} H100-h**。从 6.7214 扣除后剩 **{m['remaining_h']:.6f} H100-h**。")
print()
print('在 [route1_wave1](route1_wave1/README.md) 执行 `bash reproduce.sh`，无网络、无提交。可核对[全账本](route1_wave1/results/ledger.json)、[版本与输入锁](route1_wave1/protocol/)和[交付清单](route1_wave1/SHA256SUMS)。')
