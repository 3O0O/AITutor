"""Rebuild Wave 1 reported quantities locally. No SSH, queue submission or model loads."""
from pathlib import Path
import hashlib,json,os,sys
import continuity,ledger,quarantine,qualify
W=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(W/'stats'))
import interface_patterns,marker_audit
os.chdir(W)
def get(f):return json.loads(Path(f).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def verify_file(manifest,subs=None):
 subs=subs or {}
 for line in Path(manifest).read_text().splitlines():
  h,n=line.split('  ',1)
  assert sha(subs.get(n,n))==h,(manifest,n)
def models():
 shared=Path('inventory/shared.sha256').read_text().splitlines()
 ok=Path('logs/shared.check').read_text().splitlines()
 assert len(shared)==len(ok)==32 and [s[66:]+': OK'for s in shared]==ok
 assert get('logs/t1_weightcheck.log')['verified_files']==7
 res={}
 for tag,n in [('prm',4),('mistral',10)]:
  d=get('inventory/'+tag+'.json')
  data=get('inventory/'+tag+'.verified.json')
  sources={a['rfilename']:a for a in d['files']}
  selected=[(k,h,b)for k,h,b in data if k.endswith('.safetensors')]
  assert len({v[0] for v in selected})==len(selected)==n
  for k,h,b in selected:
   assert b==sources[k]['size']and h==sources[k]['lfs']['sha256']
  assert Path('inventory/'+tag+'.sha256').read_text().splitlines()==[h+'  '+k for k,h,b in sorted(data)]
  res[tag]={'upstream_commit':d['revision'],'verified_shards':n,'bytes':sum(b for k,h,b in selected)}
 return res
def locks():
 for f in ['v1','stats','judge','collector','eligibility','exploratory']:
  verify_file('protocol/'+f+'.sha256')
 verify_file('protocol/judge.1.sha256',{'judge/rm/run.py':'protocol/rm.1.py','judge/modelrun.py':'protocol/modelrun.2.py'})
 for version in ('1','2'):
  verify_file('protocol/collector.'+version+'.sha256',{'stats/check_judges.py':'protocol/collector.'+version+'.py'})
 verify_file('protocol/judge.2.sha256',{'judge/modelrun.py':'protocol/modelrun.2.py','protocol/collector.sha256':'protocol/collector.2.sha256'})
 assert [sha(p)for p in ('protocol/judge.1.sha256','protocol/stats.sha256','protocol/v1.sha256','protocol/judge.2.sha256','protocol/judge.sha256')]==[l.split()[0]for l in Path('logs/locks.txt').read_text().splitlines()]
def replay(final):
 locks()
 assert get('logs/probe_stop.json')==quarantine.run(False)
 assert get('results/continuity.json')==dict(teach=continuity.inspect(),planning=continuity.curve())
 data=qualify.run()
 key=get(qualify.P/'interfaces/key.json')
 _,panel=qualify.c.panel(qualify.P/'interfaces/items')
 desc=interface_patterns.split(data,key,panel)
 assert get('results/markers.json')==marker_audit.check()
 for k,v in get('results/patterns_before_llms.json').items():assert desc[k]==v
 for k,v in get('results/qualification_before_llms.json')['systems'].items():
  if v['eligible'] is not None:assert data['systems'][k]==v
 res=dict(report='Wave 1 offline',verified_on_disk=models(),discovery='NOT_EVALUABLE',systems={n:v.get('correct')for n,v in data['systems'].items()})
 if final:
  assert data==get('results/qualification.json')and desc==get('results/patterns.json')
  costs=ledger.ledger();assert costs==get('results/ledger.json')
  res['seconds']=costs['seconds']
  verify_file('SHA256SUMS')
 return res
if __name__=='__main__':print(json.dumps(replay(sys.argv[1:]!=['--partial']),indent=1))
