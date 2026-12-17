"""Greedy local generation with slot-level diagnostics captured before adjudication."""
import hashlib
import json
import math
import os
import time
from pathlib import Path

import forecast
from common import ROOT, OUT, Q, TR, digest, wire, save

MIB=2**20
SPARE=4096
PAD,EOS=151643,151645
SHORT={Q:'Q',TR:'TR'}


def greedy_config(**limits):
    from transformers import GenerationConfig
    return GenerationConfig(do_sample=False,num_beams=1,use_cache=True,repetition_penalty=1.0,
           temperature=None,top_p=None,top_k=None,pad_token_id=PAD,eos_token_id=[EOS,PAD],
           bos_token_id=PAD,**limits)


def require_greedy(cfg):
    if not (cfg.do_sample is False and cfg.num_beams==1 and cfg.use_cache is True
            and cfg.repetition_penalty==1.0 and cfg.temperature is None
            and cfg.top_p is None and cfg.top_k is None and cfg.pad_token_id==PAD
            and cfg.eos_token_id==[EOS,PAD] and cfg.bos_token_id==PAD):
        raise RuntimeError('non-greedy or unexpected token configuration')


def reset_greedy(model):
    model.generation_config=greedy_config()
    require_greedy(model.generation_config)


def checked_greedy(model,width,cap,processors):
    """Resolve with HF itself. Only the caller's grammar and vacant-slot mask may survive."""
    from copy import deepcopy
    require_greedy(model.generation_config)
    resolved,extra=model._prepare_generation_config(
        greedy_config(max_new_tokens=cap),use_model_defaults=False)
    require_greedy(resolved)
    if extra or resolved.max_new_tokens!=cap:raise RuntimeError('unexpected generation override')
    probe=deepcopy(resolved)
    model._prepare_special_tokens(probe,kwargs_has_attention_mask=True,device='cpu')
    actual=model._get_logits_processor(generation_config=probe,input_ids_seq_length=width,
           encoder_input_ids=None,prefix_allowed_tokens_fn=None,logits_processor=list(processors),
           device='cpu',model_kwargs={})
    if len(actual)!=len(processors) or any(a is not b for a,b in zip(actual,processors)):
        raise RuntimeError('unexpected logits processor')
    return resolved


def tokenizer(name):
    from transformers import AutoTokenizer
    t=AutoTokenizer.from_pretrained(ROOT/'models'/name,local_files_only=True,padding_side='left')
    if (t.pad_token_id,t.eos_token_id)!=(PAD,EOS):raise RuntimeError('unexpected vocabulary')
    return t


def encode(t,messages):
    return t.apply_chat_template(messages,tokenize=True,add_generation_prompt=True)


def make_batch(t,prompts,width):
    import torch
    seqs=[encode(t,p) for p in prompts]
    lengths=list(map(len,seqs))
    if not 1<=len(seqs)<=16 or not 0<min(lengths)<=max(lengths)<=width:
        raise ValueError(('invalid shape',width,lengths))
    ids=torch.tensor([[PAD]*(width-len(s))+s for s in seqs],dtype=torch.long)
    mask=torch.tensor([[0]*(width-k)+[1]*k for k in lengths],dtype=torch.long)
    return dict(input_ids=ids,attention_mask=mask),lengths


def check_room(free_mib,payload_mib=0):
    if not math.isfinite(free_mib) or free_mib-payload_mib<SPARE:
        raise MemoryError('device reserve insufficient')


def sync():
    import torch
    torch.cuda.synchronize()
    return time.monotonic()


def memory():
    import torch
    free,total=torch.cuda.mem_get_info()
    return dict(allocated_peak_mib=torch.cuda.max_memory_allocated()/MIB,
                reserved_peak_mib=torch.cuda.max_memory_reserved()/MIB,
                free_mib=free/MIB,total_mib=total/MIB)


def kernel_probe(trace):
    from torch.utils._python_dispatch import TorchDispatchMode
    class Trace(TorchDispatchMode):
        def __torch_dispatch__(self,func,types,args=(),kwargs=None):
            name=str(func)
            if ('attention' in name or 'softmax' in name or 'bmm.' in name):
                trace.add(name)
            return func(*args,**(kwargs or {}))
    return Trace()


def capture(frames):
    def hook(module,args,kwargs):
        # Real arguments passed by HF on each forward, including the cached decode.
        entry={}
        frames.append(entry)
        for key in ('input_ids','attention_mask','position_ids','cache_position'):
            t=kwargs.get(key)
            entry[key]=t.detach().clone() if t is not None else None
        past=kwargs.get('past_key_values')
        entry['used']=0 if past is None else int(past.get_seq_length())
        if entry['used'] and hasattr(past,'key_cache') and len(past.key_cache):
            entry['kv']=[x[0][:,:,-1,:].detach().clone() for x in (past.key_cache,past.value_cache)]
    return hook


def finite_number(x):
    return x if math.isfinite(x) else None


def describe(t,batch,frames,result,kernel,owners,mode,pre_mask):
    """Collect all observations first. No invariance assertions in the collector."""
    import torch
    ids=batch['input_ids'].tolist()
    masks=batch['attention_mask'].tolist()
    width=len(ids[0])
    generated=result.sequences[:,width:].tolist()
    rows=[]
    for i,owner in enumerate(owners):
        seq=generated[i]
        rows.append(dict(owner=owner,slot=i,input_sha256=digest(ids[i]),mask_sha256=digest(masks[i]),
               real_sha256=digest([x for x,m in zip(ids[i],masks[i]) if m]),
               output_ids=seq,output_sha256=digest(seq),tokens=int(sum(masks[i])),
               steps=[],valid_layout=bool(sum(masks[i]) and masks[i]==sorted(masks[i])
                      and all(x==PAD for x,m in zip(ids[i],masks[i]) if not m))))
    a,b=[t.encode(k,add_special_tokens=False) for k in ('A','B')]
    for k,s in enumerate(pre_mask):
        # The raw model logits precede grammar masking and any EOS handling.
        s=s.float()
        finite=torch.isfinite(s).all(1).tolist()
        ab=s[:,[a[0],b[0]]].tolist()
        top=s.topk(2,dim=1)
        tv,ti=top.values.tolist(),top.indices.tolist()
        f=frames[k] if k<len(frames) else {}
        obs={name:(f[name].tolist() if f.get(name) is not None else []) for name in
             ('attention_mask','input_ids','position_ids','cache_position')}
        def slot(name,i):
            x=obs[name]
            return x[i] if i<len(x) else []
        for i,row in enumerate(rows):
            mask=slot('attention_mask',i)
            sent=slot('input_ids',i)
            pos=slot('position_ids',i)
            cache=obs['cache_position']
            used=f.get('used')
            true_pos=list(range(sum(masks[i]))) if k==0 else [sum(masks[i])+k-1]
            real_pos=pos[-len(true_pos):]
            ok=(sent==(ids[i] if k==0 else generated[i][k-1:k]) and
                mask==masks[i]+[1]*k and len(pos)==len(sent) and real_pos==true_pos and
                used==(0 if k==0 else width+k-1) and
                cache==(list(range(width)) if k==0 else [width+k-1]))
            row['valid_layout'] &= ok
            kv=[hashlib.sha256(q[i].contiguous().view(torch.uint8).cpu().numpy().tobytes()).hexdigest()
                for q in f.get('kv',())]
            bit=dict(forward_ids_sha256=digest(sent),mask_sha256=digest(mask),
                     position_sha256=digest(pos),cache_position_sha256=digest(cache),
                     past_length=used,cache_sha256=digest([used,cache,kv]),kv_fingerprints=kv,
                     finite=bool(finite[i]),margin=finite_number(ab[i][0]-ab[i][1]),
                     a=finite_number(ab[i][0]),b=finite_number(ab[i][1]),
                     top_ids=ti[i],top_scores=list(map(finite_number,tv[i])),
                     choice=generated[i][k] if k<len(generated[i]) else None,layout_ok=ok)
            row['steps'].append(bit)
    for r in rows:
        r.update(position_sha256=digest([x['position_sha256'] for x in r['steps']]),
                 cache_sha256=digest([x['cache_sha256'] for x in r['steps']]))
    return dict(rows=rows,frames=len(frames),width=width,mode=mode,ab=[a,b],
                kernel=sorted(kernel),attention='sdpa',dtype='BF16')


class Engine:
    def __init__(self,name,ledger):
        import torch,transformers
        from transformers import AutoModelForCausalLM
        self.name,self.ledger=name,ledger
        self.key=SHORT[name]
        self.clock=forecast.clock()
        self.diagnostics=None
        self.pending=None
        tag='load.'+self.key
        self.clock.begin(tag,1.)
        if (transformers.__version__!='4.51.3' or torch.cuda.device_count()!=1
            or not torch.cuda.is_bf16_supported() or os. environ.get('HF_HUB_OFFLINE')!='1'):
            raise RuntimeError('wrong offline inference environment')
        loc=ROOT/'models'/name
        files=list(loc.glob('*.safetensors'))
        if not files:raise RuntimeError('missing local weights')
        # Budget at least 17 GiB for each 7B resident, plus the spare threshold.
        required=max(17*1024,math.ceil(sum(p.stat().st_size for p in files)/MIB)+1024)
        before=torch.cuda.mem_get_info()[0]/MIB
        save('summary/memory_'+self.key+'.json',dict(free_mib=before,model_mib=required,spare_mib=SPARE))
        check_room(before,required)
        torch.cuda.reset_peak_memory_stats()
        start=sync()
        self.t=tokenizer(name)
        self.model=AutoModelForCausalLM.from_pretrained(loc,torch_dtype=torch.bfloat16,
                      attn_implementation='sdpa',local_files_only=True).eval().to('cuda:0')
        reset_greedy(self.model)
        self.load=sync()-start
        if self.model.dtype!=torch.bfloat16:raise RuntimeError('wrong dtype')
        self.record(dict(tag=tag,seconds=self.load,forecast_s=1.,width=0,n=0,cap=0,
                    inputs=[],tokens=[],completed=0,free_before_mib=before,**memory()))

    def record(self,row):
        row.update(model=self.name,phase=self.clock.history[-1]['name'],call=len(self.ledger))
        self.ledger.append(row)
        with (OUT/'operations.jsonl').open('a') as stream:
            stream.write(wire(row)+'\n')
            stream.flush()
            os.fsync(stream.fileno())
        check_room(min(row['free_mib'],row['total_mib']-row['reserved_peak_mib']))
        self.clock.committed(row['tag'])

    def persist(self):
        if self.diagnostics is not None:
            save('summary/canary_diag.json',self.diagnostics)

    def gen(self,tag,prompts,width,cap,grammar=None,active=None):
        import torch
        from transformers import StoppingCriteria
        from torch.nn.attention import sdpa_kernel,SDPBackend
        from contextlib import nullcontext
        from grammar import Grammar
        n=len(prompts)
        forecast_s=forecast.project(tag,width,cap,self.ledger,n,self.name)
        self.clock.begin(tag,forecast_s)
        if width+cap>self.model.config.max_position_embeddings:raise ValueError('context limit')
        batch,lengths=make_batch(self.t,prompts,width)
        clock=self.clock
        class Guard(StoppingCriteria):
            def __call__(self,input_ids,scores,**kwargs):
                clock.guard()
                return torch.zeros(input_ids.shape[0],dtype=torch.bool,device=input_ids.device)
        tracing=self.pending is not None
        mode='math' if tracing and self.pending['reference'] else 'production'
        kernels=[SDPBackend.MATH] if mode=='math' else [
                    SDPBackend.FLASH_ATTENTION,SDPBackend.EFFICIENT_ATTENTION,SDPBackend.MATH]
        frames=[];kernels_seen=set()
        processors=[] if grammar is None else [Grammar(self.t,grammar,cap)]
        if active is not None:
            if len(active)!=n or not any(active):raise ValueError('empty active batch')
            if grammar is not None:
                for i,live in enumerate(active):
                    if not live:processors[0].states[i]=[]
            class Vacant:
                def __call__(self,input_ids,scores):
                    scores[~enabled,:]=-float('inf')
                    scores[~enabled,EOS]=0
                    return scores
            enabled=torch.tensor(active,device='cuda:0',dtype=torch.bool)
            processors.append(Vacant())
        cfg=checked_greedy(self.model,width,cap,processors)
        hook=self.model.register_forward_pre_hook(capture(frames),with_kwargs=True) if tracing else None
        torch.cuda.reset_peak_memory_stats()
        try:
            with torch.inference_mode(),sdpa_kernel(kernels), \
                    (kernel_probe(kernels_seen) if tracing else nullcontext()):
                start=sync()
                result=self.model.generate(**{k:v.to('cuda:0') for k,v in batch.items()},
                      generation_config=cfg,use_model_defaults=False,logits_processor=processors,stopping_criteria=[Guard()],
                      output_logits=tracing,return_dict_in_generate=tracing)
                duration=sync()-start
        finally:
            if hook is not None:hook.remove()
        if tracing:
            info=describe(self.t,batch,frames,result,kernels_seen,self.pending['owners'],mode,result.logits)
            self.pending.update(info)
            self.persist()
        seqs=(result.sequences if tracing else result)[:,width:].tolist()
        rows=[]
        for seq in seqs:
            end=next((k for k,val in enumerate(seq) if val in (PAD,EOS)),len(seq))
            text=self.t.decode(seq[:end],skip_special_tokens=False,clean_up_tokenization_spaces=False)
            rows.append(dict(text=text,tokens=end,complete=end<len(seq),token_hash=digest(seq[:end])))
        self.record(dict(tag=tag,seconds=duration,forecast_s=forecast_s,n=n,width=width,cap=cap,
                    prompt_sha=digest(prompts),inputs=lengths,tokens=[r['tokens'] for r in rows],
                    completed=sum(r['complete'] for r in rows),outputs_sha256=digest(seqs),
                    grammar=grammar is not None,active=active if active is not None else [True]*n,
                    greedy_checked=True,added_logits_processors=0,**memory()))
        return rows


TIE_WIDTH=.25  # up to two BF16 bins at logits of magnitude 16..31


def specs(key):
    """Each case includes the treatment, width class, slot map and replay target."""
    cases=[]
    direct=list(range(16))
    perm=[(7*i+5)%16 for i in direct]
    for test in ('binary','free'):
        layouts=['compact','padded','permuted','math']
        if test=='binary':layouts+=['mint']
        for layout in layouts:
            owners=perm if layout=='permuted' else ([0]*16 if layout=='mint' else direct)
            tag='canary.'+key+'.'+test+'.'+layout
            for copy in (False,True):
                cases.append(dict(tag=tag+('.replay' if copy else ''),test=test,layout=layout,
                           owners=owners,reference=layout=='math',replay_of=tag if copy else None))
    cases.append(dict(tag='canary.'+key+'.forced',test='forced',layout='compact',
                 owners=direct,reference=False,replay_of=None))
    return cases


def check_call(call):
    rows=call['rows']
    if (len(rows)!=16 or call['frames']<1 or len(call['kernel'])==0
        or not all(len(a)==1 for a in call['ab'])):
        raise RuntimeError('missing forward or kernel trace')
    a,b=[x[0] for x in call['ab']]
    for slot,row in enumerate(rows):
        seq=row['output_ids']
        steps=row['steps']
        if not (row['slot']==slot and row['owner']==call['owners'][slot] and row['valid_layout']
                and row['real_sha256']==call['expected_real'][slot]
                and len(seq)==call['frames']==len(steps)
                and row['output_sha256']==digest(seq)):
            raise RuntimeError('mask, cache, token or position mismatch')
        if not all(step['layout_ok'] and step['finite'] and step['margin'] is not None
                   and step['choice']==v for step,v in zip(steps,seq)):
            raise RuntimeError('nonfinite or incomplete forward')
        if call['test']=='forced':
            if seq!=[[a,b][slot%2],EOS]:raise RuntimeError('failed forced-token control')
        elif call['test']=='binary':
            delta=steps[0]['margin']
            if seq!=[a if delta>0 else b if delta<0 else min(a,b),EOS]:
                raise RuntimeError('masked choice inconsistent with logits')
        elif call['test']=='free':
            if seq[0] in (PAD,EOS):raise RuntimeError('empty unconstrained decode')
            for event,chosen in zip(steps,seq):
                if chosen not in event['top_ids'] and not (
                        event['top_scores'][0]==event['top_scores'][1]):
                    raise RuntimeError('non-greedy free decoding')
                if chosen in (EOS,PAD):break
        else:raise ValueError('unknown probe')


def sensitivity(reference,trial,test,math_ref):
    """Compare only the first diverging choice with an identical token history."""
    if not reference['real_sha256']==trial['real_sha256']==math_ref['real_sha256']:
        raise RuntimeError('different unpadded input')
    x,y,z=[r['output_ids'] for r in (reference,trial,math_ref)]
    for k,(a,b) in enumerate(zip(x,y)):
        if a==b:
            if a in (PAD,EOS):return None
            continue
        if k>=len(z) or z[:k]!=x[:k] or z[k] not in (a,b):
            raise RuntimeError('reference cannot isolate drift')
        gaps=[]
        for r in (reference,trial,math_ref):
            step=r['steps'][k]
            if test=='binary':
                gap=abs(step['margin'])
            else:
                if set(step['top_ids'])!={a,b}:raise RuntimeError('different greedy alternatives')
                gap=step['top_scores'][0]-step['top_scores'][1]
            if not 0<=gap<=TIE_WIDTH:raise RuntimeError('drift outside measured near tie')
            gaps.append(gap)
        return dict(first=k,choices=[a,b,z[k]],absolute_margins=gaps)
    if len(x)!=len(y):raise RuntimeError('unexplained length drift')


def verify_canary(key,calls):
    expected=specs(key)
    if set(calls)!={s['tag'] for s in expected}:raise RuntimeError('missing canary tag')
    ties=[]
    for spec in expected:
        tag=spec['tag']
        call=calls[tag]
        if any(call[k]!=v for k,v in spec.items()):raise RuntimeError('mislabelled canary')
        check_call(call)
        if spec['replay_of']:
            baseline=calls[spec['replay_of']]
            if any(call[k]!=baseline[k] for k in ('rows','width','kernel','mode')):
                raise RuntimeError('same-layout nonreplay')
        elif spec['test']!='forced':
            prefix='canary.'+key+'.'+spec['test']+'.'
            for row in call['rows']:
                i=row['owner']
                delta=sensitivity(calls[prefix+'compact']['rows'][i],row,spec['test'],
                                  calls[prefix+'math']['rows'][i])
                if delta:ties.append(dict(tag=tag,slot=row['slot'],owner=i,**delta))
    return ties


def canary(eng,worst_width):
    from common import chat,read
    key=eng.key
    # Retain the earlier model's diagnostics when moving on to the next model.
    dest=OUT/'summary/canary_diag.json'
    eng.diagnostics=read('summary/canary_diag.json') if dest.exists() else {}
    calls={}
    record=dict(passed=False,model=eng.name,tags=[],calls=calls,worst_width=worst_width,
                tie_width=TIE_WIDTH)
    eng.diagnostics[key]=record
    eng.persist()
    binary=[chat('Classify whether a word is green. Answer A yes or B no.',term) for term in
            ['mint','violet','grass','a red scarf','a pair of brown shoes','fresh leaves',
             'a bottle of blue ink','green','black','the ocean','lemon','a ripe tomato',
             'gold','a light green fern','snow','an apple painted green']]
    free=[chat('Respond with the single requested capital letter and no explanation.',
               'Repeat only the letter '+('B' if i%2 else 'A')+'.'+' Thank you.'*(i%4)) for i in range(16)]
    status=None
    try:
        for spec in specs(key):
            tag=spec['tag']
            record['tags'].append(tag)
            calls[tag]=dict(spec)
            eng.pending=calls[tag]
            eng.persist()
            prompts=[(free if spec['test']=='free' else binary)[i] for i in spec['owners']]
            ids=[encode(eng.t,p) for p in prompts]
            compact=64*math.ceil(max(map(len,ids))/64)
            width=compact if spec['layout'] in ('compact','math') else worst_width
            eng.pending.update(expected_real=[digest(s) for s in ids],width=width)
            schema=None
            if spec['test']=='binary':schema=[[['A','B']] for _ in prompts]
            if spec['test']=='forced':schema=[[[('A','B')[i%2]]] for i in range(len(prompts))]
            eng.gen(tag,prompts,width,8 if schema is None else 4,grammar=schema)
            # No judgement until the full slot receipt from this call is durable.
            eng.persist()
            check_call(calls[tag])
            if spec['replay_of'] and calls[tag]['rows']!=calls[spec['replay_of']]['rows']:
                raise RuntimeError('same-layout nonreplay')
        ties=verify_canary(key,calls)
        status=dict(passed=True,model=eng.name,tags=record['tags'],isolated_flips=len(ties),
                    peak_mib=max(row['allocated_peak_mib'] for row in eng.ledger if row['tag'] in calls))
        record.update(**status,ties=ties)
    except Exception as exc:
        record['error']=type(exc).__name__
        raise
    finally:
        eng.persist()
        eng.pending=None
        eng.diagnostics=None
    return status

