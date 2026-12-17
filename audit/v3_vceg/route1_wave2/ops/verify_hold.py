"""Technical closure only. No reference keys, H/M/W, or prospective scoring on partial data."""
from flow import *
def status():
 reg();assert not(W/'logs/full_release.json').exists()and not(W/'stats/scored').exists()
 rec=get(W/'results/ledger.json')
 costs=[r for r in rec['jobs']if r['group']=='T1']
 assert costs
 got=[v['stage']for v in costs if v['ok']]
 passed=0;th=None
 if 'probe'in got:
  th=get(W/'logs/probe_gate.json')
  t,h=verify('probe',['b00'],480)
  assert t==th['p']and h==th['probe_sha']and th['metrics']==get(W/'results/probe/probe_metrics.json')
  assert th['s']==th['metrics']['elapsed_block_s']and all(th[k]==v for k,v in plan(t,th['s'],th['three_free']).items())
  passed=960
  if th['passed']:
   for n,blocks in th['blocks'].items():
    if n in got:
     verify(n,blocks,th['wall_s'][n]);passed+=960*len(blocks)
  else:assert len(costs)==1
 assert passed<7680
 return dict(status='NOT_EVALUABLE',authorization_for_confirmation=False,teach=116517,rooms=512,expected=7680,technically_complete=passed,admitted=0,scored=0,
             reason='probe_incomplete' if th is None else 'cost_projection' if not th['passed'] else 'missing_full_panel',
             excluded=[116521,116541],throttle=th,receipts=costs,
             L=None,P=None,margin_L=None,margin_P=None,G4=None,J=None,cells=None,HMW=None)
if __name__=='__main__':
 obj=status();p=W/'results/discovery_status.json'
 if sys.argv[1:]==['record']:store(p,obj)
 else:assert not sys.argv[1:] and get(p)==obj
