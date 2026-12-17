"""No remote actions. Recheck frozen jobs and recoveries from local evidence."""
import sys,json,hashlib,os
from pathlib import Path
import replay,ledger,recovery
sys.path.insert(0,str(replay.W/'stats'))
import formal_stats
W=replay.W
os.chdir(W)
def get(p):return replay.get(p)
def main():
 meta=replay.replay(False)
 import stop_audit
 assert stop_audit.check()==get('results/discovery_status.json')
 for n in ('recovery','repair_controller','formal_inputs','truth','qualified','scoring','after_results','before_key'):
  replay.verify_file('protocol/'+n+'.sha256')
 replay.verify_file('protocol/truth.1.sha256',{'judge/formal/run.py':'protocol/formal.1.py'})
 costs=ledger.ledger()
 assert costs==get('results/ledger.json') and meta['systems']=={k:d.get('correct')for k,d in get('results/qualification.json')['systems'].items()}
 assert get('results/qualification.json')==replay.qualify.run()
 _,panel=replay.qualify.c.panel(replay.qualify.P/'interfaces/items')
 assert replay.interface_patterns.split(get('results/qualification.json'),get(replay.qualify.P/'interfaces/key.json'),panel)==get('results/patterns.json')
 assert costs['seconds']['jury']==289
 if Path('results/formal.json').exists():
  items,v=formal_stats.seal()
  from truth_key import labels
  import surface,order_pairs,tool_target
  assert tool_target.check()==get('results/tool_target.json')
  assert surface.run()==get('results/surface.json')
  assert order_pairs.test()==get('results/order_pairs.json')
  assert formal_stats.summarize(items,v,labels(items))==get('results/formal.json')
  meta['formal']={a:[d[t]['hits'] for t in ['endorsement','content']]for a,d in get('results/formal.json')['primary'].items()}
 initial=meta.pop('discovery')
 meta['recovery']='not eligible'
 if Path('recovery/logs/recovery_gate.json').is_file():
  g=get('recovery/logs/recovery_gate.json')
  assert g==recovery.evaluate()
  meta['recovery']=dict(passed=g['passed'],budget_cap=g['registered_limit'],projected=g['original_successful_chain']['projection'])
 if Path('recovery/draft_next/HANDOFF.json').is_file():
  h=get('recovery/draft_next/HANDOFF.json')
  assert h['status']=='NOT_SUBMITTED'and not Path('recovery/logs/remaining.job').exists()
  assert h['maximum_seconds']==g['registered_limit'] and g['passed']
  pre=Path('recovery/draft_next/remaining')
  assert not (pre/'RELEASE.json').exists() and replay.sha(pre/'stage.sha256')==h['payload']
  for line in (pre/'stage.sha256').read_text().splitlines():
   a,n=line.split('  ',1);assert replay.sha(pre/n)==a
 if Path('results/decision.json').is_file():
  assert recovery.verified_complete()
  import decision
  from discovery import analyze
  d,rows=decision.statistics(recovery.T,recovery.R/'probe',recovery.R/'remaining')
  assert get('results/decision.json')==dict(result=d,rows=rows)
  obs=get('results/diagnostic.json'); obs.pop('sha256')
  assert obs==analyze(get('results/decision.json'),get('inventory/roster64.json'))
  meta['discovery']=d['advance']
 else:
  assert not any(x['stage']=='R1-remaining' and x['ok']for x in costs['jobs'])
  meta['discovery']=initial
 meta['billed_seconds']=costs['seconds'];meta['balance_h']=costs['remaining_h']
 replay.verify_file('SHA256SUMS')
 print(json.dumps(meta,indent=1))
if __name__=='__main__':main()
