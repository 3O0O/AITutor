"""Final report from sealed tables and reviewed findings."""
from pathlib import Path
import json
W=Path(__file__).resolve().parents[1]
def get(s):return json.loads((W/s).read_bytes())
def text(s):return (W/s).read_text().strip()
z=get('results/ledger.json');q=get('results/discovery_status.json')
assert get('results/jury_receipt.json')['complete']
print('# 路线 1 · Wave 2 发现与裁判判决\n')
print('2026-12-17，上海时间。authorization_for_confirmation = '+str(q['authorization_for_confirmation']).lower()+'。192 族本波未解封。\n')
for f in ['verdict.md','report_design.md','discovery_readout.md']:print(text(f)+'\n')
if q['status']!='NOT_EVALUABLE':
 print('\n'.join(('#'+l if l.startswith('#')else l)for l in text('stats/scored/REPORT.md').replace('(../../WAVE2_AMENDMENT.md)','(route1_wave2/WAVE2_AMENDMENT.md)').replace('(../../../route1_wave1/','(route1_wave1/').replace('(discovery.json)','(route1_wave2/stats/scored/discovery.json)').splitlines())+'\n')
 print('[发现详细统计](route1_wave2/stats/scored/discovery.json) · [计算程序](route1_wave2/stats/decision_w2.py) · [统计约定](route1_wave1/stats/METHODS.md)\n')
print(text('results/report_judges.md')+'\n')
print("""## 计费、预注册与隔离

|作业|用途|分区|主记录|.batch|H100 秒|
|---|---|---|---|---|---:|""")
names={'queued-jrm':'等卡撤回','jrm':'PRM、Native、LREC','jllama':'Llama','jmistral':'Mistral','probe':'发现 b00','s1':'发现 b01–04','s2':'发现 b05–07'}
for j in z['jobs']:
 def status(u):return ('已撤回 '+u[1] if u[0].startswith('CANCELLED by')else ' '.join(u))if u else '无（未启动）'
 print('|'+'|'.join([j['id'],names[j['stage']],j['partition'],status(j['main']),status(j['batch']),str(j['seconds'])])+'|')
print()
print(f"按主作业 ElapsedRaw 单卡全额扣，.batch 只核验。W2 发现 {z['seconds']['T1']}/2,520 秒，裁判 {z['seconds']['jury']}/1,980 秒，合计 **{z['wave2_seconds']}/4,500 秒，{z['wave2_h100h']:.6f} H100-h**。W1 的 1,951 秒含失败成本。两波合计 {z['combined_seconds']} 秒，从 6.7214 H100-h 扣除后剩 **{z['remaining_h100h']:.6f} H100-h**，未用四舍五入的波间余额再扣。峰值并发 {z['peak']}。\n")
print(text('report_footer.md'))
