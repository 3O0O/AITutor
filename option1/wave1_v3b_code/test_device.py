"""Pure CPU checks. The optional offline-host test exercises the actual HF forward hooks."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import logging
import sys
import warnings
from contextlib import contextmanager
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from common import digest,Q,TR,OUT
import engine as e
import forecast as f
import watchdog as w

SAVED=dict(do_sample=True,temperature=.7,top_p=.8,top_k=20,repetition_penalty=1.05)


@contextmanager
def capture_defaults():
    messages=[]
    class Sink(logging.Handler):
        def emit(self,record):messages.append(record.getMessage())
    logger=logging.getLogger('transformers.generation.utils')
    handler=Sink()
    before=logger.level
    logger.setLevel(logging.WARNING)
    logger.addHandler(handler)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            yield messages
            messages.extend(str(x.message) for x in caught)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(before)


def verify_fields(test,cfg):
    test.assertIs(cfg.do_sample,False)
    test.assertEqual(cfg.num_beams,1)
    test.assertIs(cfg.use_cache,True)
    test.assertEqual(cfg.repetition_penalty,1.0)
    test.assertIsNone(cfg.temperature)
    test.assertIsNone(cfg.top_p)
    test.assertIsNone(cfg.top_k)
    test.assertEqual((cfg.pad_token_id,cfg.bos_token_id,cfg.eos_token_id),(e.PAD,e.PAD,[e.EOS,e.PAD]))


class SimulatedDefaults:
    """CPU-only reproduction of the Transformers 4.51 default-value merge."""
    defaults=dict(do_sample=False,temperature=1.,top_p=1.,top_k=50,repetition_penalty=1.)
    def __init__(self):self.generation_config=SimpleNamespace(**SAVED)
    def _prepare_generation_config(self,cfg,use_model_defaults=None):
        out=copy.deepcopy(cfg)
        if use_model_defaults is not False:
            for k,v in self.defaults.items():
                model_value=getattr(self.generation_config,k)
                if getattr(cfg,k)==v and model_value!=v:
                    warnings.warn('default values have been modified')
                    setattr(out,k,model_value)
        return out,{}
    def _prepare_special_tokens(self,*args,**kwargs):pass
    def _get_logits_processor(self,generation_config,logits_processor,**kwargs):
        c=generation_config
        return list(logits_processor)+(['sampler'] if c.do_sample else [])+(
            ['penalty'] if c.repetition_penalty!=1 else [])


class GreedyRegression(unittest.TestCase):
    def test_sampled_defaults_reset_and_resolved(self):
        model=SimulatedDefaults()
        with capture_defaults() as old:
            legacy,_=model._prepare_generation_config(SimpleNamespace(**model.defaults))
        self.assertTrue(legacy.do_sample and legacy.repetition_penalty==1.05 and old)
        with patch.dict(sys.modules,transformers=SimpleNamespace(GenerationConfig=SimpleNamespace)),capture_defaults() as log:
            e.reset_greedy(model)
            verify_fields(self,model.generation_config)
            for mask in ([],[object()]):
                cfg=e.checked_greedy(model,64,8,mask)
                verify_fields(self,cfg)
                self.assertEqual(model._get_logits_processor(cfg,mask),mask)
                verify_fields(self,model._prepare_generation_config(cfg)[0])
        self.assertFalse(any('default values have been modified' in msg for msg in log))

    def test_fail_closed_on_processor_or_config_drift(self):
        model=SimulatedDefaults()
        with patch.dict(sys.modules,transformers=SimpleNamespace(GenerationConfig=SimpleNamespace)):
            e.reset_greedy(model)
            with patch.object(model,'_get_logits_processor',return_value=['penalty']):
                with self.assertRaisesRegex(RuntimeError,'processor'):e.checked_greedy(model,64,8,[])
            for k,v in dict(SAVED,num_beams=2).items():
                changed=e.greedy_config(max_new_tokens=8)
                setattr(changed,k,v)
                with patch.object(model,'_prepare_generation_config',return_value=(changed,{})):
                    with self.assertRaisesRegex(RuntimeError,'non-greedy'):e.checked_greedy(model,64,8,[])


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
        root=OUT if os.getenv('WAVE1') else Path(__file__).resolve().parent.parent/'wave1_v3b_summary'
        directory=tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        self.now=123*f.TICK
        self.origin=self.now
        self.clock=f.Clock(self.root,self.origin,'42',lambda:self.now)
        self.clock.phase('load')

    def advance(self,seconds=1):self.now+=int(seconds*f.TICK)

    def test_caps_and_release(self):
        self.assertEqual(sum(f.CAPS.values()),3105)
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
           dict(name='release',start_ns=self.origin+(f.LIMIT-40)*f.TICK)]
        with self.assertRaises(TimeoutError):w.check(h,self.origin+f.LIMIT*f.TICK)

    def test_resume_never_resets_budget(self):
        self.clock.begin('preparation',2.)
        self.clock.committed('preparation')
        self.advance(f.CAPS["load"]-20)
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
        def test_real_hub_greedy_both_saved_sampling_configs(self):
            import torch
            from transformers import Qwen2Config,Qwen2ForCausalLM,GenerationConfig
            from common import ROOT
            from grammar import Grammar
            model=Qwen2ForCausalLM(Qwen2Config(hidden_size=16,intermediate_size=32,num_hidden_layers=1,
                num_attention_heads=2,num_key_value_heads=2,vocab_size=151936,
                use_sliding_window=False,sliding_window=None)).eval()
            for name in (Q,TR):
                saved=json.loads((ROOT/'models'/name/'generation_config.json').read_bytes())
                self.assertEqual({k:saved[k] for k in SAVED},SAVED)
                model.generation_config=GenerationConfig(**{k:saved[k] for k in SAVED})
                tok=e.tokenizer(name)
                original=model._get_logits_processor
                with capture_defaults() as log:
                    e.reset_greedy(model)
                    verify_fields(self,model.generation_config)
                    for mask in ([],[Grammar(tok,[[['A','B']]],4)]):
                        cfg=e.checked_greedy(model,3,4,mask)
                        verify_fields(self,cfg)
                        verify_fields(self,model._prepare_generation_config(cfg)[0])
                        seen=[]
                        def audit(*args,**kwargs):
                            verify_fields(self,kwargs['generation_config'])
                            result=original(*args,**kwargs)
                            seen.append(list(result))
                            return result
                        ids=torch.tensor([[10,11,12]])
                        with patch.object(model,'_get_logits_processor',side_effect=audit),torch.inference_mode():
                            model.generate(input_ids=ids,attention_mask=torch.ones_like(ids),generation_config=cfg,
                                 use_model_defaults=False,logits_processor=mask)
                        self.assertEqual(seen,[mask])
                self.assertFalse(any('default values have been modified' in s for s in log),log)

        def test_cpu_qwen_forward_hooks_both_tokenizers(self):
            import torch
            from torch.nn.attention import sdpa_kernel, SDPBackend
            from transformers import Qwen2ForCausalLM,Qwen2Config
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
                e.reset_greedy(model)
                processors=[Grammar(tok,forced,4)]
                cfg=e.checked_greedy(model,64,4,processors)
                frames=[];trace=set()
                hook=model.register_forward_pre_hook(e.capture(frames),with_kwargs=True)
                try:
                    with torch.inference_mode(),sdpa_kernel([SDPBackend.MATH]),e.kernel_probe(trace):
                        out=model.generate(**batch,generation_config=cfg,use_model_defaults=False,logits_processor=processors,
                                           output_logits=True,return_dict_in_generate=True)
                finally:hook.remove()
                row=e.describe(tok,batch,frames,out,trace,spec['owners'],'math',out.logits)
                e.check_call(dict(**spec,expected_real=expected,**row))
                self.assertEqual(len(frames),2)
                self.assertEqual(frames[1]['used'],64)

