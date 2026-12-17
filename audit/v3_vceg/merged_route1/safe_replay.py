"""Release-compatible safe subset. Deliberately never call either full-manifest entry point.
Run with Python 3.12.14 -IB. Process-isolated unit cases, no shell, no remote commands."""
import sys,hashlib,json,os,unittest,runpy,subprocess,tempfile,io,pathlib,shlex
from pathlib import Path
here=Path(__file__).resolve().parent
d=here/'gain_validation_v4'
archive=json.loads((here/'logs/archive.json').read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify():
 man={}
 for tag in ['V4','V3']:
  catalog={q:h for h,q in (s.split('  ',1) for s in (d/(tag+'.sha256')).read_text().splitlines())}
  skipped=[]
  for q,h in catalog.items():
   if q in archive['blocked_from_working_copy']:
    assert archive['blocked_from_working_copy'][q]==h and not (d/q).exists();skipped.append(q)
   else:assert archive['regular'][q]==h and sha(d/q)==h
  man[tag]=dict(verified=len(catalog)-len(skipped),original=len(catalog),excluded=skipped)
 for q,h in archive['regular'].items():
  assert (d/q).resolve()==d/q and sha(d/q)==h
 present=[(d/q).exists() for q in archive['opaque']]
 assert all(present) or not any(present)
 for q,z in archive['opaque'].items():
  if not any(present):continue
  p=d/q;assert p.is_file() and not p.is_symlink() and p.stat().st_size==z['bytes'] and p.stat().st_mode&0o777==0
 return man
EX={
'checks/stage1.py':'test_archive',
'upstream/test_replicate.py':'test_input_and_grid test_archived',
'selection/test_selection.py':'test_overlap_and_reference',
'selection/test_train.py':'*',
'selection/test_stress.py':'test_support_and_common_sample_on_panels',
'score_audit/test_audit.py':'test_cohort_results',
'cluster_null/test_analyze.py':'Archive',
'paired_gate/test_gate.py':'test_unfiltered_equivalence test_both_eligible_equivalence test_fixed_gate test_three_bound',
'size_only/test_size.py':'test_full_results',
'allocation/test_precision.py':'test_base',
'interactive/test_interactive.py':'test_rebuilt_exact_document test_68_cohorts',
'cluster/test_resume.py':'test_pack test_missing_session',
}
def child(path,mode,other):
 os.chdir(d)
 assert path in archive['regular'] and path.endswith('.py')
 def guard(event,args):
  if event in ['socket.connect','socket.getaddrinfo','subprocess.Popen','os.system','os.posix_spawn']:raise RuntimeError(event)
  if event=='open' and isinstance(args[0],(str,bytes)):
   f=Path(os.fsdecode(args[0])).resolve()
   if f.is_relative_to(d):
    rel=str(f.relative_to(d))
    if rel not in archive['regular'] or args[2]&(os.O_WRONLY|os.O_RDWR|os.O_CREAT):raise PermissionError(rel)
   if str(f).startswith(('/tmp/secsa-gain-validation','/private/tmp/secsa-gain-validation')) or 'final_gate' in f.parts or '.ssh' in f.parts:raise RuntimeError('forbidden access')
 sys.addaudithook(guard)
 sys.path.insert(0,str((d/path).parent));sys.argv=[path,*other]
 if mode=='script':runpy.run_path(str(d/path),run_name='__main__');return
 import importlib.util
 sp=importlib.util.spec_from_file_location('safecheck',str(d/path))
 mod=importlib.util.module_from_spec(sp);sys.modules['safecheck']=mod;sp.loader.exec_module(mod)
 def leaves(s):
  for x in s:
   if isinstance(x,unittest.TestSuite):yield from leaves(x)
   else:yield x
 keep=[];exc=[]
 for case in leaves(unittest.defaultTestLoader.loadTestsFromModule(mod)):
  omit=EX.get(path,'').split()
  if '*' in omit or case._testMethodName in omit or case.__class__.__name__ in omit:exc.append(case.id())
  else:keep.append(case)
 stream=io.StringIO();out=unittest.TextTestRunner(stream=stream,verbosity=1).run(unittest.TestSuite(keep))
 if not out.wasSuccessful() or out.skipped:raise RuntimeError(stream.getvalue())
 print(json.dumps(dict(passed=out.testsRun,withheld=exc)))
def main():
 import numpy
 assert __debug__ and sys.version_info[:2]==(3,12) and numpy.__version__=='2.3.5'
 tests=['checks/stage1.py']+sorted(q for q in archive['regular'] if '/test_' in q and q.endswith('.py') and not q.endswith('test_engine.py'))
 jobs=['replication/decision.py --counts replication/example.csv','replication/joint.py --counts replication/joint_example.csv',
 'paired_gate/gain.py paired_gate/example.csv --pair-randomization',
 'estimate/estimate.py --counts estimate/example.csv','estimate/estimate.py','replication/paired.py','replication/decision.py',
 'replication/fft_check.py','replication/power.py','replication/joint.py','labels/audit.py','rerank/discover.py','rerank/validate.py','rerank/explain.py']
 r={'python':sys.version.split()[0],'numpy':numpy.__version__,'hashes':verify(),'suite':{},'rechecks':[]}
 print(r['hashes'],flush=True)
 with tempfile.TemporaryDirectory(dir=here) as td:
  for path in tests+jobs:
   mode='unit' if path in tests else 'script'
   res=subprocess.run([sys.executable,'-IB',str(Path(__file__).resolve()),'--one',mode,*shlex.split(path)],cwd=d,env={'HOME':td,'TMPDIR':td,'LANG':'en_US.UTF-8','PATH':os.defpath,'OPENBLAS_NUM_THREADS':'1'},capture_output=True,text=True)
   if res.returncode:raise RuntimeError((path,res.stderr[-1050:]))
   if mode=='unit':r['suite'][path]=json.loads(res.stdout.splitlines()[-1])
   else:r['rechecks'].append(path)
   print('OK',path,r['suite'].get(path,{}).get('passed',''),flush=True)
 assert r['hashes']==verify()
 r.update(passed=sum(z['passed'] for z in r['suite'].values()),withheld=sum(len(z['withheld'])for z in r['suite'].values()))
 assert r['passed']+r['withheld']==124
 f=here/'logs/replay.json'
 if f.exists():assert r==json.loads(f.read_text())
 else:f.write_text(json.dumps(r,ensure_ascii=False,indent=2))
 print(r['passed'],'executed,',r['withheld'],'withheld,',len(jobs),'offline checks')
if __name__=='__main__':
 if len(sys.argv)>1:child(sys.argv[3],sys.argv[2],sys.argv[4:])
 else:main()
