"""Compute deterministic admission on fully sealed models only. Never send the key to the cluster."""
from pathlib import Path
import sys,hashlib,json
W=Path(__file__).resolve().parents[1]
P=W.parent/'route1_preflight'
sys.path.insert(0,str(W/'stats'));sys.path.insert(0,str(P/'experiment'))
import check_judges as c
from interfaces_eval import verify_interface
def run():
 assert c.sha((P/'interfaces/key.json').read_bytes())=='71ec05b82cfb16ffcb1eb277e7de675386a55a16d1b7d5bdcac04abc39132fce'
 out=c.collect(W,P/'interfaces')
 key=json.load(open(P/'interfaces/key.json'))
 for j in out['jobs']:
  if j['status']!='complete':continue
  for role in j['roles']:
   v=c.load((W/'results'/j['stage']/'outputs'/(role+'.json')).read_bytes())
   for arm in c.ARMS[role]:
    a=out['systems'][arm]
    chk=verify_interface(v['votes'].get(arm,v['votes'].get(role)),key)
    assert chk=={k:a[k]for k in ['correct','eligible']}
 return out
if __name__=='__main__':
 a=run()
 if sys.argv[1:]==['--admit-only']:
  print(json.dumps({k:v['eligible']for k,v in a['systems'].items()if v['eligible'] is not None}))
 elif sys.argv[1:]==['--full']:print(json.dumps(a,indent=1))
 else:raise ValueError('provide --admit-only or --full')
