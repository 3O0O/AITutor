"""116521 only. Verify a sealed but ineligible probe by digest, never inspect any exam output."""
from pull import *
import math
os.chdir(ROOT)
home=ROOT/'results/probe'
q=ROOT/'custody'/'ineligible_116521'
def run(fetch):
 if fetch:
  q.mkdir()
  for path in ('results.sha256','probe_metrics.json','run_record.json','outputs/b00.json'):
   dest=q/Path(path).name
   with dest.open('xb')as out:subprocess.run(SSH+[f'cd {SERVER}/probe && cat '+path],stdout=out,check=True)
 for line in (q/'results.sha256').read_text().splitlines():
  h,n=line.split('  ')
  assert n in ('probe_metrics.json','run_record.json','outputs/b00.json')
  assert digest(q/Path(n).name)==h
 assert digest(q/'b00.json')=='e75d2c9d6ae44ae1b4c2d7c06a9cb2b7126473ed4baab9626ef7f39308c2c549'
 assert json.loads((q/'run_record.json').read_bytes())==dict(stage='probe',job='116521',bundle=digest(home/'stage.sha256'))
 r=json.loads((q/'probe_metrics.json').read_bytes())
 assert set(r)=={'closed','elapsed_block_s','n','peak_mib','sha256','tokens','truncated'}
 assert r['n']==960 and r['sha256']==digest(q/'b00.json')
 acc=[v.split('|')for v in (home/'accounting.psv').read_text().splitlines()]
 assert acc[0][:4]==['116521','TIMEOUT','0:0','241']and acc[1][:4]==['116521.batch','COMPLETED','0:0','241']
 sys.path.insert(0,str(ROOT.parent/'route1_preflight/experiment'))
 from probe import audit_run,throughput
 a=audit_run(ROOT/'results/teach','teach')['seconds'];b=int(acc[0][3])
 assert a==610
 try:throughput(ROOT/'results/teach',home)
 except AssertionError:pass
 else:raise AssertionError('ineligible job must be rejected')
 s=r['elapsed_block_s'];over=b-s
 projected=math.ceil(max(0,over)+7*s*1.10+30);lim=(2100-a-b)//60*60
 assert projected>lim and not (ROOT/'logs/remaining.job').exists()
 return dict(sacct_gate='STOP_TIMEOUT',eligible=False,scientific_decision='NOT_EVALUABLE',scored=False,actual_gpu_seconds=a+b,probe=r,tokens_per_second=r['tokens']/s,conditional_forecast=projected,conditional_limit=lim,overage_seconds=projected-lim,registered_seconds_left=2120-a-b,conditional_ratio=projected/lim)
if __name__=='__main__':print(json.dumps(run(sys.argv[1:]==['fetch']),indent=2))
