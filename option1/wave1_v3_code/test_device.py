"""Pure CPU checks. The optional offline-host test exercises the actual HF forward hooks."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from common import digest,Q,TR,OUT
import engine as e
import forecast as f
import watchdog as w


def specimen(spec):
    ids=[32,33]
    rows=[]
    for i,owner in enumerate(spec['owners']):
        token=32+i%2 if spec['test']=='forced' else 32
        seq=[token,e.EOS]
        steps=[dict(choice=x,layout_ok=True,finite=True,margin=.0625,top_scores=[3.,2.94],
                   top_ids=[x,x+1]) for x in seq]
        rows.append(dict(slot=i,owner=owner,steps=steps,real_sha256=digest(owner),
                    valid_layout=True,output_ids=seq,output_sha256=digest(seq)))
    return dict(**spec,rows=rows,frames=2,kernel=['test'],mode='math' if spec['reference'] else 'production',
                ab=[[32],[33]],width=64,expected_real=[r['real_sha256'] for r in rows])


def traces():
    return {s['tag']:specimen(s) for s in e.specs('Q')}


def flip(r,margin=-.05):
    r['output_ids'][0]=33
    r['output_sha256']=digest(r['output_ids'])
    r['steps'][0].update(choice=33,margin=margin)


class CanaryTests(unittest.TestCase):
    def test_tagged_verification_is_order_independent(self):
        log=dict(reversed(list(traces().items())))
        self.assertEqual(e.verify_canary('Q',log),[])
        del log['canary.Q.binary.math']
        with self.assertRaises(RuntimeError):e.verify_canary('Q',log)

    def test_same_slot_nonreplay_is_fatal_even_near_tie(self):
        log=traces()
        flip(log['canary.Q.binary.padded.replay']['rows'][1])
        with self.assertRaisesRegex(RuntimeError,'nonreplay'):e.verify_canary('Q',log)

    def test_mixed_permutation_unpadded_identity(self):
        log=traces()
        y=log['canary.Q.free.permuted']
        y['rows'][2]['real_sha256']=y['expected_real'][2]='changed'
        with self.assertRaisesRegex(RuntimeError,'unpadded'):e.verify_canary('Q',log)

    def test_isolated_cross_slot_flip(self):
        log=traces()
        for suffix in ('','.replay'):
            flip(log['canary.Q.binary.mint'+suffix]['rows'][4])
        ties=e.verify_canary('Q',log)
        self.assertEqual(len(ties),1)
        self.assertEqual(ties[0]['slot'],4)

    def test_reference_margin_veto(self):
        log=traces()
        for suffix in ('','.replay'):
            flip(log['canary.Q.binary.padded'+suffix]['rows'][1])
            log['canary.Q.binary.math'+suffix]['rows'][1]['steps'][0]['margin']=.75
        with self.assertRaisesRegex(RuntimeError,'near tie'):e.verify_canary('Q',log)

    def test_large_margin_drift(self):
        log=traces()
        for suffix in ('','.replay'):
            flip(log['canary.Q.binary.mint'+suffix]['rows'][5],-1.)
        with self.assertRaisesRegex(RuntimeError,'near tie'):e.verify_canary('Q',log)

    def test_nonfinite_position_and_mask(self):
        for defect in ({'finite':False},{'margin':None},{'layout_ok':False}):
            log=traces()
            log['canary.Q.binary.compact']['rows'][0]['steps'][0].update(defect)
            with self.assertRaises(RuntimeError):e.verify_canary('Q',log)
        log=traces()
        log['canary.Q.free.compact']['rows'][0]['valid_layout']=False
        with self.assertRaises(RuntimeError):e.verify_canary('Q',log)

    def test_forced_token_failure(self):
        log=traces()
        flip(log['canary.Q.forced']['rows'][0])
        with self.assertRaisesRegex(RuntimeError,'forced'):e.verify_canary('Q',log)

    def test_free_non_greedy(self):
        log=traces()
        log['canary.Q.free.compact']['rows'][3]['steps'][0]['top_ids']=[16,17]
        with self.assertRaisesRegex(RuntimeError,'greedy'):e.verify_canary('Q',log)

    def test_co_resident_threshold(self):
        e.check_room(17*1024+4096,17*1024)
        with self.assertRaises(MemoryError):e.check_room(17*1024+4095,17*1024)
        with self.assertRaises(MemoryError):e.check_room(4095)


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        root=OUT if os.getenv('WAVE1') else Path(__file__).resolve().parent.parent/'wave1_v3_summary'
        directory=tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        self.now=123*f.TICK
        self.origin=self.now
        self.clock=f.Clock(self.root,self.origin,'42',lambda:self.now)
        self.clock.phase('load')

    def advance(self,seconds=1):self.now+=int(seconds*f.TICK)

    def test_caps_and_release(self):
        self.assertEqual(sum(f.CAPS.values()),3240)
        for name in list(f.PLAN)[1:]:
            self.advance()
            self.clock.phase(name)
        self.clock.finish('complete')
        hist,result=w.progress(self.root,'42',self.origin)
        self.assertEqual(result,'complete')
        self.assertEqual(tuple(w.measure(hist,self.now)),f.PLAN)

    def test_early_rejection(self):
        for phase in ('admission','release'):
            self.advance()
            self.clock.phase(phase)
        with self.assertRaises(RuntimeError):self.clock.finish('complete')
        self.clock.finish('rejected')
        self.assertEqual(w.progress(self.root,'42',self.origin)[1],'rejected')

    def test_skip_rejected(self):
        self.advance()
        with self.assertRaises(RuntimeError):self.clock.phase('mechanism')

    def test_hard_stops_all_phases(self):
        for name,cap in f.CAPS.items():
            h=[dict(name=name,start_ns=self.origin)]
            w.check(h,self.origin+(cap-f.RESERVE)*f.TICK-1)
            with self.assertRaises(TimeoutError):w.check(h,self.origin+(cap-f.RESERVE)*f.TICK)
        h=[dict(name='load',start_ns=self.origin),
           dict(name='release',start_ns=self.origin+3200*f.TICK)]
        with self.assertRaises(TimeoutError):w.check(h,self.origin+3240*f.TICK)

    def test_resume_never_resets_budget(self):
        self.clock.begin('preparation',2.)
        self.clock.committed('preparation')
        self.advance(280)
        resumed=f.Clock(self.root,self.origin,'42',lambda:self.now)
        self.assertEqual(resumed.index,1)
        with self.assertRaises(TimeoutError):resumed.begin('next',8.)
        with self.assertRaises(RuntimeError):f.Clock(self.root,self.origin,'43',lambda:self.now)
        with self.assertRaises(RuntimeError):f.Clock(self.root,self.origin+1,'42',lambda:self.now)

    def test_stop_during_token_and_checkpoint(self):
        self.clock.begin('block',2)
        w.stop(self.root,None,'test')
        with self.assertRaises(InterruptedError):self.clock.guard()
        with self.assertRaises(InterruptedError):f.Clock(self.root,self.origin,'42',lambda:self.now)
        self.assertEqual(json.loads(self.clock.path.read_text())['last_call'],0)

    def test_stale_telemetry(self):
        self.advance(2.501)
        with self.assertRaisesRegex(RuntimeError,'telemetry'):w.check(self.clock.history,self.now,self.origin)

    def test_forecast_repriced_from_admission(self):
        sample=dict(tag='admission.extract',model=Q,tokens=[100]*16,seconds=12.,n=16,width=700)
        first=f.project('extract',768,512,[],16,Q)
        self.assertGreater(f.project('extract',768,512,[sample],16,Q),first)
        self.assertEqual(f.project('extract',768,512,[sample],16,TR),first)
        with self.assertRaises(ValueError):f.project('x',30,1,[],17)

    def test_device_mapping(self):
        line='GPU-xyz, NVIDIA H100 80GB HBM3, 81559, 28000, 75'
        with patch('subprocess.check_output',return_value=line):
            self.assertEqual(w.sample('GPU-xyz')['used'],28000)
            with self.assertRaises(RuntimeError):w.sample('GPU-abc')


if os.getenv('WAVE1'):
    class RemoteDevice(unittest.TestCase):
        def test_cpu_qwen_forward_hooks_both_tokenizers(self):
            import torch
            from torch.nn.attention import sdpa_kernel, SDPBackend
            from transformers import Qwen2ForCausalLM,Qwen2Config,GenerationConfig
            from common import chat
            from grammar import Grammar
            torch.manual_seed(42)
            model=Qwen2ForCausalLM(Qwen2Config(hidden_size=16,intermediate_size=32,num_hidden_layers=1,
                num_attention_heads=2,num_key_value_heads=2,vocab_size=151936,
                use_sliding_window=False,sliding_window=None)).eval()
            for name in (Q,TR):
                tok=e.tokenizer(name)
                spec=e.specs(e.SHORT[name])[-1]
                prompts=[chat('One letter.','A'*(i+1)) for i in range(16)]
                batch,_=e.make_batch(tok,prompts,64)
                expected=[digest(e.encode(tok,p)) for p in prompts]
                forced=[[[('A','B')[i%2]]] for i in range(16)]
                cfg=GenerationConfig(do_sample=False,num_beams=1,use_cache=True,max_new_tokens=4,
                       pad_token_id=e.PAD,eos_token_id=[e.EOS,e.PAD],bos_token_id=e.PAD)
                frames=[];trace=set()
                hook=model.register_forward_pre_hook(e.capture(frames),with_kwargs=True)
                try:
                    with torch.inference_mode(),sdpa_kernel([SDPBackend.MATH]),e.kernel_probe(trace):
                        out=model.generate(**batch,generation_config=cfg,logits_processor=[Grammar(tok,forced,4)],
                                           output_logits=True,return_dict_in_generate=True)
                finally:hook.remove()
                row=e.describe(tok,batch,frames,out,trace,spec['owners'],'math',out.logits)
                e.check_call(dict(**spec,expected_real=expected,**row))
                self.assertEqual(len(frames),2)
                self.assertEqual(frames[1]['used'],64)

