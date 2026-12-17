"""Fail-closed local or CLUSTER preflight. Full remote replay requires actual split data."""
from common import *
import unittest,sys,argparse,subprocess,re,collections
import prepare,engine,extract,controller,forecast
from grammar import Grammar,prefixes

def sources():
    pins={}
    for f in HERE.iterdir():
        if f.is_symlink() or not f.is_file() or not re.fullmatch(r'[A-Za-z0-9_]+\.(?:py|sh|sbatch)',f.name):
            raise ValueError('unexpected deployment member')
        if f.suffix=='.py':compile(f.read_bytes(),str(f),'exec')
        else:subprocess.run(['bash','-n',str(f)],check=True)
        pins[f.name]=digest(f.read_bytes())
    return pins
class Freeze(unittest.TestCase):
    def test_sbatch(self):
        opts=[s.replace('#SBATCH ','') for s in (HERE/'screen.sbatch').read_text().splitlines() if s.startswith('#SBATCH')]
        expected='--partition=gpu --qos=gpu_queue --gres=gpu:nvidia_h100_80gb_hbm3:1 --ntasks=1 --cpus-per-task=4 --mem=65536M --time=00:51:45 --no-requeue --export=NONE --job-name=opt1-s1-screen-v3b'
        self.assertEqual(len(opts),14)
        self.assertTrue(set(expected.split())<=set(opts))
        self.assertEqual(sum(forecast.CAPS.values()),3105)
    def test_independent_reader(self):
        self.assertEqual([meta[k]['source_only_agreement'] for k in ('main','dev')],[360,72])
    def test_no_public_duplicates(self):
        groups=[set(map(digest,data['public/'+s+'.json'])) for s in ('main','dev')]
        self.assertFalse(groups[0]&groups[1])
    def test_prefix_bytes_and_context(self):
        # A conservative byte bound for the synthetic context and grammar on this host.
        class Bytes:
            def encode(self,s,**kwargs):return list(s.encode())
            def decode(self,t):return bytes(t).decode()
        tok=Bytes()
        self.assertEqual(prefixes(tok),8)
        for p in data['public/main.json']+data['public/dev.json']:
            prompt=len(wire(extract.prompt(p)).encode())+256
            g=Grammar(tok,[extract.schema(p)],2048)
            self.assertLess(prompt+g.maximum,16384)
class Remote(unittest.TestCase):
    def test_replay_every_file(self):
        for k,x in data.items():self.assertEqual(read(k),x,k)
        for k,v in meta.items():self.assertEqual(read('summary/design.json')[k],v,k)
        for n in ('grounded','interface'):
            self.assertEqual(len(read('public/'+n+'.json')),12 if n=='grounded' else 64)
    def test_admission_and_split_pins(self):
        split=read('summary/splits.json');d=read('summary/design.json')
        self.assertEqual(split['key_sha256'],digest(read('sealed/grounded.json')))
        self.assertEqual(split['admission_sha256'],digest(read('public/grounded.json')))
        self.assertEqual(split['interface_sha256'],digest(read('public/interface.json')))
        self.assertEqual(d['admission_pin'],digest([d['dev'],split['admission_sha256'],split['key_sha256']]))
    def test_frozen_layout_and_context(self):
        lay=read('public/layout.json')
        self.assertEqual(lay,read('summary/layout.json'))
        self.assertEqual(lay['caps']['extract'],lay['caps']['reason'])
        self.assertGreater(lay['caps']['extract'],lay['extraction_max'])
        for name in ('main','dev','grounded','interface'):
            pub=read('public/'+name+'.json')
            self.assertEqual([b['ix'] for b in lay[name]],batches(len(pub)))
            for b in lay[name]:
                for k in set(b)-{'ix'}:
                    self.assertEqual(b[k]%64,0);self.assertLessEqual(b[k]+lay['caps'][k],16384)
    def test_worker_public_projection(self):
        code="""import sys,run
sys.addaudithook(run.firewall)
for name in ['dev','grounded','main','interface']:
 for p in run.read('public/'+name+'.json'):run.extract.prompt(p,name in ('grounded','interface'))
assert not set(run.BLOCKED)&set(sys.modules)
"""
        subprocess.run([sys.executable,'-B','-c',code],cwd=HERE,check=True)
    def test_pinned_models(self):
        lines=(OUT/'summary/models.sha256').read_text().splitlines()
        self.assertEqual(len(lines),25)
        for line in lines:
            pin,path=line.split('  ')
            self.assertTrue(path.startswith(('models/'+Q+'/','models/'+TR+'/')))
            self.assertTrue((ROOT/path).is_file())
            if not path.endswith('safetensors'):self.assertEqual(digest((ROOT/path).read_bytes()),pin)
def iter_ids(suite):
    if isinstance(suite,unittest.TestSuite):
        for child in suite:yield from iter_ids(child)
    else:yield suite.id()
def main(remote):
    global data,meta
    if not __debug__ or sys.flags.optimize or bool(os.getenv('WAVE1'))!=remote:raise RuntimeError('invalid environment')
    if remote:
        assert HERE==ROOT/'option1-code/wave1_v3b' and not os.getenv('CUDA_VISIBLE_DEVICES')
        assert not (OUT/'frozen.sha256').exists() and not (OUT/'submission').exists()
    code=sources()
    data,meta=prepare.design()
    suite=unittest.defaultTestLoader.discover(str(HERE),'test_*.py')
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Freeze))
    if remote:suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Remote))
    names=list(iter_ids(suite))
    groups=collections.Counter(s.split('.')[-2] for s in names)
    assert len(set(names))==len(names)>=84+8*remote
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not (result.wasSuccessful() and result.testsRun==len(names) and not result.skipped and
            not result.unexpectedSuccesses and not result.expectedFailures):raise SystemExit(1)
    receipt=dict(tests=len(names),passed=True,failed=0,errors=0,skips=0,groups=groups,names=names,
          controls=meta['controls'],design_sha256=digest(meta),remote=remote,sources=code)
    if remote:
        receipt.update(admission_pin=read('summary/design.json')['admission_pin'],split_pins=read('summary/splits.json')['split_pins'])
        save('summary/preflight.json',receipt)
    else:
        dest=HERE.parent/'wave1_v3b_summary'
        (dest/'local_preflight.json').write_text(wire(receipt)+'\n')
        (dest/'local_design.json').write_text(wire(meta)+'\n')
    print('PASS',result.testsRun,dict(groups),meta['controls'])
if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--remote',action='store_true')
    main(args.parse_args().remote)

