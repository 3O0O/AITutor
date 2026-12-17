"""CPU-only suite and independent hash/shape assertions. A failure cannot authorize dispatch."""
import os, unittest, sys, math, time, io, hashlib, collections
from pathlib import Path
from common import *
import controller as ctl
import interface as it

class Integration(unittest.TestCase):
    def test_blinding_and_selection(self):
        private=read('sealed/contracts.json')
        public=read('public/mechanism.json')
        originals=[i for i in range(len(private)) if private[i]['variant']=='original']
        originals.sort(key=lambda i:private[i]['family'])
        scores=read('sealed/trigger.json')
        from random import Random
        self.assertEqual(set(read('sealed/blind.json')['families']),set(Random(42).sample(range(120),32)))
        self.assertEqual(ctl.mask([public[i] for i in originals]),(scores['mask'],scores['scores']))
        selected=[i for i,row in enumerate(private) if row['family'] in scores['mask']]
        self.assertEqual(selected,read('public/schedule.json'))
        self.assertLessEqual(len(selected),90)
        for p in public:
            l,d=[json.loads(ctl.request(p,x)[1]['content']) for x in [True,False]]
            self.assertTrue(l.pop('bindings'));self.assertFalse(d.pop('bindings'))
            self.assertEqual(l,d)
            self.assertEqual(l['history'],p)
            self.assertEqual(ctl.simulate(p),chat(ctl.STUDENT,wire(p)))
            self.assertNotIn('truth',wire(l))
            self.assertNotIn('variant',wire(l))
    def test_frozen_hashes(self):
        summary=read('summary/splits.json')
        for k,h in summary['canonical_sha256'].items():
            self.assertEqual(hashlib.sha256(json.dumps(read(k),ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),h)
        for path,key in [('sealed/contracts.json','contract'),('public/mechanism.json','inputs'),
                         ('public/schedule.json','trigger'),('sealed/blind.json','audit')]:
            self.assertEqual(digest(read(path)),read('summary/design.json')[key+'_sha256'])
    def test_cpu_grammar_generation(self):
        from engine import tokenizer, Grammar, torch, transformers, make_batch, GenerationConfig, Guard
        from test_controller import sample
        from transformers import Qwen2Config, Qwen2ForCausalLM
        t=tokenizer(Q)
        torch.manual_seed(42)
        # Tiny random CPU network exercises generation plumbing only. No experiment weight or row.
        net=Qwen2ForCausalLM(Qwen2Config(hidden_size=16,intermediate_size=32,num_hidden_layers=1,
            num_attention_heads=2,num_key_value_heads=2,vocab_size=151936)).eval()
        cases=[sample(),sample()]
        cases[1]['steps'][0].update(operation='multiply',operand='150,42,7')
        for is_reply in [False,True]:
            gr=Grammar(t,[ctl.slots(p,is_reply) for p in cases],64)
            batch,_=make_batch(t,[chat('test','fixtures'),chat('test','longer fixtures')],64)
            cfg=GenerationConfig(do_sample=False,num_beams=1,use_cache=True,max_new_tokens=64,
                             pad_token_id=151643,eos_token_id=[151645,151643],bos_token_id=151643)
            o=net.generate(**batch,generation_config=cfg,logits_processor=[gr],stopping_criteria=[Guard(None,t,64,False)])
            for row in o[:,64:].tolist():
                self.assertIn(151645,row)
                if not is_reply:ctl.parse_plan(t.decode(row[:row.index(151645)]))
    def test_canary_privacy(self):
        import subprocess
        probe="""import run,sys
assert not run.deny
for x in ['sealed/contracts.json','sealed/blind.json','sealed/interface.json','sealed/trigger.json']:
 try: run.read(x)
 except PermissionError: pass
 else: raise RuntimeError('inference isolation failed')
assert len(run.deny)==4
assert 'oracle' not in sys.modules and 'scorer' not in sys.modules"""
        subprocess.run([sys.executable,'-B','-c',probe],cwd=Path(__file__).parent,check=True)
    def test_interface_isolation(self):
        for p in read('public/interface.json'):
            it.check(p)
            fake=it.freeze(p,'STEP|A|consider a relation|given quantities|quantity')
            self.assertEqual(it.tutor(p),p['messages'])
            for r in it.REASONS:
                self.assertNotIn('UNRELATED_DRAFT',wire(it.tutor(p,fake,r)))
            self.assertIn('UNRELATED_DRAFT',wire(it.audit(p,fake,'UNRELATED_DRAFT')))
    def test_paired_layout(self):
        layout=read('public/layout.json')
        self.assertEqual(read('summary/layout.json')['sha256'],digest(layout))
        for phase,n in [('mechanism',360),('interface',64)]:
            self.assertEqual([b['ix'] for b in layout[phase]],chunks(list(range(n))))

if __name__=='__main__':
    assert __debug__ and not os. environ.get('CUDA_VISIBLE_DEVICES')
    folder=str(Path(__file__).parent)
    suite=unittest.defaultTestLoader.discover(folder,'test_*.py')
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Integration))
    report=io.StringIO()
    result=unittest.TextTestRunner(verbosity=2,stream=report).run(suite)
    ok=result.wasSuccessful() and not result.skipped and not result.expectedFailures
    tests=report.getvalue().splitlines()
    print(report.getvalue(),flush=True)
    save('summary/preflight.json',dict(passed=ok,tests=result.testsRun,failed=len(result.failures),
        errors=len(result.errors),skips=len(result.skipped),cases=[s for s in tests if s.endswith('... ok')]))
    if not ok:sys.exit(1)
