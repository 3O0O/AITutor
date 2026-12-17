"""Validate the two operational stops and all non-allocations, never decode a probe."""
import hashlib,json,sys,tarfile
from pathlib import Path
import ledger,recovery,quarantine
from probe import sacct
from pull import digest
W=ledger.root
def check():
 cost=ledger.ledger()
 stamps={}
 for s in (W/'logs/final_receipts.txt').read_text().splitlines():
  if '|'in s:
   x=s.split('|');assert x[0]not in stamps
   stamps[x[0]]=x[1:]
 for job in cost['jobs']:
  n=job['id'];m,b=stamps[n],stamps[n+'.batch']
  assert m[:2]==job['main']and b[:2]==job['batch'] and int(m[2])==job['seconds']
  assert m[-1]==job['tres']and m[4:6]==[job['start'],job['end']]
  assert m[3]<'00:55:00'
 for n in ['116515','116527']:
  assert stamps[n][0].startswith('CANCELLED')and stamps[n][2]=='0'and not stamps[n][-1]and n+'.batch'not in stamps
 assert {j['id']for j in cost['jobs']}=={'116517','116521','116523','116524','116529','116530','116536','116539','116541'}
 assert cost['seconds']==dict(T1=1118,jury=289,formal=544)
 stop=quarantine.run(False);recovery.verify_initial()
 assert stop['eligible']is False
 for n,dest in [('116521',W/'results/probe'),('116541',W/'recovery/results/probe')]:
  assert stamps[n][0]=='TIMEOUT' and stamps[n][3]=='00:04:00'
  try:sacct(dest/'accounting.psv','probe')
  except AssertionError:pass
  else:raise AssertionError('timeout passed')
  with tarfile.open(W/'custody/probe.tar','r')as a:
   for f in a:
    if not f.isfile():continue
    name=Path(f.name);assert name.parts[0]=='probe' and '..'not in name.parts
    assert digest(dest/name.relative_to('probe'))==hashlib.sha256(a.extractfile(f).read()).hexdigest()
 assert stamps['116541.batch'][:2]==['CANCELLED','0:15']
 assert (W/'logs/final_receipts.txt').read_text().rstrip().endswith('total 0')
 for base in [W,W/'recovery']:
  assert not (base/'logs/remaining.job').exists()and not (base/'results/remaining').exists()
 assert not (W/'results/decision.json').exists()
 return dict(scientific_gate='NOT_EVALUABLE',operational_gate='STOP',reason='no eligible probe',confirmed_unchanged_probe_inputs=True,
  teach_complete=64,probe_distinct_families=8,eligible_probe_families=0,remaining_submitted=0,
  scorable_discovery_panel=0,planned_slots=7680,admitted_slots=0,
  debug=dict(job=116521,seconds=241,raw_sealed=True,eligible=False,forecast=stop['conditional_forecast'],limit=stop['conditional_limit']),
  whole=dict(job=116541,seconds=267,raw_sealed=False,eligible=False,forecast=None),
  T1_seconds=cost['seconds']['T1'],unspent_T1_seconds=2120-cost['seconds']['T1'],
  HMW={a:None for a in ['A','B','C','R','N0']},L=None,P=None,margin_L=None,margin_P=None,G4=None,J=None,N0_range=None,cube=None,
  authorization_for_confirmation=False)
if __name__=='__main__':print(json.dumps(check(),ensure_ascii=False,indent=1))
