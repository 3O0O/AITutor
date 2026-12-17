"""Single fail-closed CPU test entry point. No writes to assignments or experiment outcomes."""
from common import *
import sys, prepare, splits, run, unittest, argparse, subprocess, collections, re

HERE=Path(__file__).resolve().parent

class Persisted(unittest.TestCase):
    def test_readonly_design_reconstruction(self):
        for name,obj in data.items():
            self.assertEqual(read(name),json.loads(wire(obj)),name)
        self.assertEqual(read('summary/design.json'),json.loads(wire(stats)))
        self.assertEqual(read('summary/splits.json')['canonical_sha256'],splits.PINS)
    def test_public_only_worker(self):
        script="""import run,sys
sys.addaudithook(run.quarantine)
b,t,p,l=run.projection()
assert (len(b),len(t),len(p))==(360,90,64)
assert not run.deny and not set(('oracle','scorer','splits','prepare','probes'))&set(sys.modules)
"""
        subprocess.run([sys.executable,'-B','-c',script],cwd=HERE,check=True)
    def test_persisted_grammar_layout(self):
        l=read('public/layout.json')
        q=read('summary/layout.json')
        self.assertTrue(q['cpu_grammar'])
        self.assertEqual(q['sha256'],digest(l))
        self.assertEqual(q['token_prefix_checks_per_model'],8)
        for k,n in [('mechanism',360),('interface',64)]:
            self.assertEqual([b['ix'] for b in l[k]],chunks(list(range(n))))
        from forecast import estimate
        self.assertGreater(estimate(run.schedule(l,90),[],0,[],0)['remaining_upper_s'],0)

def flatten(t):
    if isinstance(t,unittest.TestSuite):
        for item in t:yield from flatten(item)
    else:yield t.id()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--remote',action='store_true')
    remote=parser.parse_args().remote
    if not __debug__ or sys.flags.optimize:raise RuntimeError('assertions required')
    assert not os. environ.get('CUDA_VISIBLE_DEVICES')
    assert remote==('WAVE1' in os. environ)
    if remote:
        assert OUT==splits.RUN and HERE==ROOT/'option1-code/wave1_v2'
        assert not (OUT/'job.id').exists() and not (OUT/'submission').exists()
    for f in HERE.iterdir():
        assert f.is_file() and not f.is_symlink() and re.fullmatch(r'[A-Za-z0-9_]+\.(?:py|sh|sbatch)',f.name),f
        if f.suffix=='.py':compile(f.read_text(),str(f),'exec')
        else:subprocess.run(['bash','-n',str(f)],check=True)
    data,stats,_=prepare.design()
    suite=unittest.defaultTestLoader.discover(str(HERE),'test_*.py')
    if remote:suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Persisted))
    names=list(flatten(suite))
    groups=collections.Counter(s.split('.')[0] for s in names)
    assert all(groups[k]>=n for k,n in dict(test_watchdog=17,test_controller=19,test_oracle=15,
            test_packets=6,test_splits=8+remote).items()),groups
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not (result.wasSuccessful() and len(set(names))==len(names)==result.testsRun and not result.skipped and
            not result.expectedFailures and not result.unexpectedSuccesses):raise SystemExit(1)
    receipt=dict(passed=True,failed=0,errors=0,skips=0,tests=len(names),groups=groups,names=names,remote=remote,
          source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in HERE.iterdir()},
          solver_removal=dict(unchanged_per_rule=360,Recognize_wrong_rejected=180,Elicit_wrong_rejected=315),
          design=stats,split_pins=splits.PINS,probes=stats['probes'])
    if remote:save('summary/preflight.json',receipt)
    else:
        path=HERE.parent/'wave1_v2_summary/local_preflight.json'
        path.write_text(wire(receipt)+'\n')
    print('PASS',len(names),dict(groups),'design',wire(stats))
