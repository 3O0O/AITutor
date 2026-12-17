"""Replay once into a temporary directory, compare byte-for-byte."""
from pathlib import Path
import subprocess,tempfile,json,os,sys
W=Path(__file__).resolve().parents[1]
os.chdir(W)
def run(*args):
 return subprocess.check_output([sys.executable,'-B',*map(str,args)])
def assert_same(new,ref):
 assert new.read_bytes()==ref.read_bytes(),str(ref)
def replay(out):
 assert run('ops/ledger.py')==(W/'results/ledger.json').read_bytes()
 print('Verified both sacct rows, limits and ledger.',flush=True)
 mode=[]if json.loads((W/'results/matrix.json').read_bytes())['complete']else['--allow-partial']
 run('stats/matrix.py','--score','--json',out/'matrix.json','--md',out/'matrix.md',*mode)
 run('stats/paired.py',out/'matrix.json',out/'paired')
 run('stats/mechanism.py',out/'matrix.json',out/'mechanism.json')
 run('stats/details.py',out/'matrix.json',out/'details')
 for name in ('details.md','details.json','matrix.json','matrix.md','paired.json','paired.md','mechanism.json'):
  assert_same(out/name,W/'results'/name)
 assert run('stats/prm_cross.py',out/'details.json')==(W/'results/prm_cross.json').read_bytes()
 assert run('stats/report_judges.py')==(W/'results/report_judges.md').read_bytes()
 assert run('ops/assemble.py')==(W.parent/'ROUTE1_WAVE2_REPORT.md').read_bytes()
 print('Replayed all authorized judge and sensitivity tables.',flush=True)
 if (W/'logs/full_release.json').exists():
  run('ops/flow.py','verify')
  run('stats/status.py')
  import decision_w2 as d
  doc,seal=d.release_status()
  decision,gate,lineage,probe=d.frozen_code()
  families,sources,record=d.audit(doc,seal,gate,lineage,probe)
  payload=d.score(families,sources,gate,decision)
  d.publish(payload,record,gate,d.ROSTER,out/'scored')
  for n in ('decision.json','report_gate.json','discovery.json','REPORT.md','SHA256SUMS'):
   assert_same(out/'scored'/n,W/'stats/scored'/n)
  assert run('stats/diagnose.py',out/'scored')==(W/'results/diagnose.json').read_bytes()
  assert run('stats/attribution.py',out/'scored/decision.json')==(W/'results/attribution.json').read_bytes()
  print('All 7,680 discovery records recomputed.',flush=True)
 else:
  assert not (W/'stats/scored').exists() and json.loads((W/'results/discovery_status.json').read_bytes())['authorization_for_confirmation'] is False
  run('ops/verify_hold.py')
  print('Technical hold. No partial discovery scoring.',flush=True)
with tempfile.TemporaryDirectory(prefix='.replay-',dir=W)as t:replay(Path(t))
