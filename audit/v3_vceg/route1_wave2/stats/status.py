"""Only after independently validated full scoring."""
from pathlib import Path
import json,sys
W=Path(__file__).resolve().parents[1]
check=json.loads((W/'logs/full_release.json').read_text());assert check['passed']
summary=json.loads((W/'stats/scored/report_gate.json').read_text())
q=json.loads((W/'stats/scored/decision.json').read_text())['result']
assert summary['lineage']['seconds']==check['seconds'] and q['advance']==all(q['gates'].values())
obj=dict(status='GO' if q['advance']else 'STOP',authorization_for_confirmation=q['advance'],wave2_confirmation_executed=False,expected=7680,scored=7680,excluded=[116521,116541],
         teach=116517,rooms=512,choices=summary['choices'],gates=q['gates'],valid=q['valid'],N0_H=q['N0_H'],N0_M=q['N0_M'],source='stats/scored/report_gate.json',tables='stats/scored/discovery.json')
p=W/'results/discovery_status.json'
if sys.argv[1:]==['record']:
 with p.open('x')as f:json.dump(obj,f,ensure_ascii=False,indent=2)
else:assert json.loads(p.read_text())==obj
print(obj['status'],obj['authorization_for_confirmation'])
