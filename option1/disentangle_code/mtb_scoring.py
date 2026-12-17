"""Evaluator-only worker. Scores unpadded strings after all MTB requests are committed."""
from functools import lru_cache
import gc
import math
import os
import re
import sys
import time

from protocol import ROOT, RUN, H, digest, ids, read, require, save
from mtb_inputs import PUBLIC, KEYS, MANIFEST, EVAL, TASK, presample
from mtb import (SUMMARY, OUTPUT, ARMS, CAP, DEFAULT, check_manifest, prompt, route, visible)

RESULTS = RUN/'mtb_logits.json'
BLIND = RUN/'blind_mtb.json'
MODELS = dict(native='Qwen2.5-1.5B-pedagogical-rewardmodel',lrec='towards-reward-modeling-tutors')
RM_METADATA = dict(native='c3d1a3279589685c03745dcf47d2d0ed09054824a16dc33e9098b52d64d60d02',
                   lrec='ad786c2ffea5097067e737a53c7307b2e38b9feca961785ae4564e73ce92b01e')
HEADERS = {
    'model-00001-of-00002.safetensors':(4996670464,'93b89bd0dff3f755832686352a3669fadd3cc9adc46d15c4afd3acbd42ff0ec8'),
    'model-00002-of-00002.safetensors':(1178231192,'4ec82217a5de2ef915515eaf57df9c29a215ca85f4decf37b153fa67aeb4b650'),
    'model.safetensors':(988099704,'665585d84b323a1580af9a328fde45c0678944ce746e70607ef2b672ce04e8ee'),
}
CONTROLS = 'NBUW'


def check_pins(pins):
    require(set(pins)==set(MODELS), 'MTB RMs')
    for name, model in MODELS.items():
        entry = pins[name]
        expected = {k:v for k,v in HEADERS.items() if (name=='lrec')==(k=='model.safetensors')}
        require(entry['model']==model and digest(entry['metadata'])==RM_METADATA[name]
                and entry['shards'].keys()==expected.keys(), 'MTB RM metadata')
        for k,r in entry['shards'].items():
            require((r['size'],r['header_sha256'])==expected[k] and r['mtime_ns']>0, 'MTB RM shard')


def inventory():
    pins = {}
    for name,model in MODELS.items():
        d = ROOT/'models'/model
        entry = dict(model=model, metadata={p.name:digest(p.read_bytes()) for p in d.iterdir()
                     if p.suffix in ('.txt','.json','.jinja')}, shards={})
        for p in d.glob('*.safetensors'):
            with p.open('rb') as f:
                n = int.from_bytes(f.read(8),'little')
                require(0<n<100000, 'invalid MTB weights header')
                header = digest(f.read(n))
            entry['shards'][p.name] = dict(header_sha256=header,size=p.stat().st_size,
                                           mtime_ns=p.stat().st_mtime_ns)
        pins[name] = entry
    check_pins(pins)
    return pins


@lru_cache(None)
def formatter():
    if str(H) not in sys.path:
        sys.path.append(str(H))
    from tasks import definitions
    path = ROOT/'data/MathTutorBench/reward_model/compute_scaffolding_score.py'
    require(digest(path.read_bytes())=='335db10fb858f45447373236259c2614c355b7d84d3d3e947e49522a91f0b331',
            'changed native RM formatter')
    env = {}
    definitions(path,{'SYSTEM_PROMPT'},env)
    definitions(path,{'_format_conversation'},env,'PreferenceDataLoader')
    return env['_format_conversation']


def packets(c, text, lrec):
    if not lrec:
        return formatter()(None, {'problem': c['question'], 'dialog_history': c['history'],
                                  'reference_solution': c['solution']}, text)
    packet = 'Problem: ' + c['question'] + '\n' + '\n'.join(t['user']+': '+t['text'] for t in c['history'])
    return [dict(role='user',content=packet+'\n\nGold Solution: '+(c['solution'] or 'N/A')),
            dict(role='assistant',content=text)]


def serialize(tok,name,c,text):
    x = tok.apply_chat_template(packets(c,text,name=='lrec'), return_tensors='pt')
    length = x.shape[1]
    if name=='lrec' and length>1024:
        x = x[:,-1024:]
    require(x.shape[0]==1 and 0<x.shape[1]<=(1024 if name=='lrec' else 32768), 'RM context')
    return x, length


def tokenizer(name):
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(ROOT/'models'/MODELS[name], local_files_only=True,
                                         use_fast=name!='lrec')


def preflight(m):
    import torch
    from safetensors import safe_open
    from transformers import AutoConfig, Qwen2ForSequenceClassification
    require(inventory()==m['rm_pins'], 'MTB changed RM assets')
    rows = read(EVAL)
    for name, model in MODELS.items():
        path = ROOT/'models'/model
        cfg = AutoConfig.from_pretrained(path,local_files_only=True)
        require(cfg.architectures==['Qwen2ForSequenceClassification'] and cfg.num_labels==1,
                'RM architecture')
        with torch.device('meta'):
            skeleton = Qwen2ForSequenceClassification(cfg)
        shapes = {}
        for part in path.glob('*.safetensors'):
            with safe_open(part,framework='pt',device='cpu') as f:
                shapes.update({k:tuple(f.get_slice(k).get_shape()) for k in f.keys()})
        require(all(tuple(v.shape)==shapes[k] for k,v in skeleton.state_dict().items()), 'RM weights')
        tok = tokenizer(name)
        for row in rows.values():
            for text in [row['teacher'],'What relationship should you check?']:
                x,n = serialize(tok,name,row,text)
                require(n+CAP+64<=32768 and x.shape[1]==(min(n,1024) if name=='lrec' else n),
                        'MTB reference tokenization')
    return True


def check_replies(m,public,replies,tok):
    require(replies.keys()==public.keys()==m['keys'].keys(), 'MTB scored keys')
    requests = set()
    for j,b in enumerate(m['layout']['batches']):
        for pos,k in enumerate(b['keys']):
            slots = replies[k]
            require(set(slots)==set(ARMS),'MTB missing response')
            for a,x in slots.items():
                owners = ['U','R'] if b['shared'] and a in 'UR' else [a]
                note = (DEFAULT if a=='U' else route(public[k])) if a in 'UR' else None
                s = prompt(tok,public[k],a,slots['N']['text'] if a=='W' else None)
                w = b['rewrite_width'] if a=='W' else b['width']
                require(x['owner']==a and x['owners']==owners and x['batch']==j and x['slot']==pos
                        and x['prompt_sha256']==digest(s) and 0<x['input_tokens']==len(ids(tok,s))<=w
                        and x['width']==w and x['text']==visible(x['raw']) and 0<=x['output_tokens']<=CAP
                        and x['note_sha256']==(digest(note) if note else None), 'MTB owner provenance')
                requests.add(digest(s))
                if len(owners)>1:
                    require(dict(slots['U'],owner='R')==slots['R'], 'MTB duplicate request divergence')
    require(len(requests)==m['layout']['unique'], 'MTB request set')


def measure(name,refs,replies):
    import torch
    import runtime
    import watch
    from transformers import AutoModelForSequenceClassification
    runtime.trim_cache(7168)
    dtype = torch.bfloat16 if name=='native' else torch.float32
    model = AutoModelForSequenceClassification.from_pretrained(
        ROOT/'models'/MODELS[name], local_files_only=True, torch_dtype=dtype).eval().to('cuda')
    require(model.dtype==dtype, 'RM precision')
    tok = tokenizer(name)
    rows = {}
    with torch.inference_mode():
        for k,c in refs.items():
            watch.guard()
            texts = {'teacher':c['teacher'], **{a:replies[k][a]['text'] for a in ARMS}}
            # Score each distinct string just once for this task and reference.
            cache = {}
            rows[k] = {}
            for a,text in texts.items():
                if text not in cache:
                    tokens,n = serialize(tok,name,c,text)
                    value = model(tokens.to('cuda')).logits.item()
                    require(math.isfinite(value), 'non-finite MTB logit')
                    cache[text] = dict(score=value,tokens=n,clipped=n-tokens.shape[1],
                                       text_sha256=digest(text))
                rows[k][a] = cache[text]
    return rows


def rates(meta, rows):
    out = {}
    for c in TASK:
        keys = [k for k,m in meta.items() if m['cell']==c]
        ref = {k:rows[k]['teacher']['score'] for k in keys}
        win = {a:{k for k in keys if rows[k][a]['score']>ref[k]} for a in ARMS}
        out[c] = dict(n=len(keys), arms={a:dict(wins=len(win[a]),
            ties=sum(rows[k][a]['score']==ref[k] for k in keys),
            losses=sum(rows[k][a]['score']<ref[k] for k in keys),
            clipped=sum(rows[k][a]['clipped']>0 for k in keys),
            win_rate=len(win[a])/len(keys), R_gains=len(win['R']-win[a]),
            R_losses=len(win[a]-win['R'])) for a in ARMS},
            teacher_clips=sum(rows[k]['teacher']['clipped']>0 for k in keys))
    means = {a:sum(x['arms'][a]['win_rate'] for x in out.values())/4 for a in ARMS}
    best = max(means[a] for a in CONTROLS)
    return dict(cells=out,equal_cell_mean=means, R_minus_best_pp=100*(means['R']-best),
                strongest_controls=[a for a in CONTROLS if means[a]==best])


def decision(native,lrec):
    flags = dict(equal_cell_margin=native['R_minus_best_pp']>=3-1e-10,
                 no_lrec_reversal=lrec['R_minus_best_pp']>=-1e-10)
    for c in ('SH','PH'):
        arms = native['cells'][c]['arms']
        flags[c+'_preserved'] = arms['R']['wins']>=max(arms[a]['wins'] for a in CONTROLS)
    return flags


def intervals(meta,rows):
    """Stratified paired bootstrap. Resample a family with both task instructions."""
    import numpy as np
    rng = np.random.default_rng(42)
    draws = np.zeros((10000,len(CONTROLS)))
    for suffix,n in (('',64),('H',32)):
        groups = {}
        for k,m in meta.items():
            if m['cell'][1:]!=suffix:
                continue
            r = rows[k]
            wins = {a:int(r[a]['score']>r['teacher']['score']) for a in ARMS}
            groups.setdefault(m['family'],[]).append([wins['R']-wins[a] for a in CONTROLS])
        require(len(groups)==n and all(len(v)==2 for v in groups.values()), 'MTB paired cluster')
        delta = np.asarray([groups[f] for f in sorted(groups)]).mean(axis=1)
        draws += delta[rng.integers(n,size=(10000,n))].mean(axis=1)*50
    return {'R-'+a:np.percentile(draws[:,i],[2.5,97.5]).tolist() for i,a in enumerate(CONTROLS)}


def packet(public,replies):
    items = []
    for case, pair in enumerate(read(KEYS),1):
        k = pair['key']
        items.append(dict(case=case, task=public[k]['messages'][0]['content'],
                          sides=[replies[k][a]['text'] for a in pair['order']]))
    return dict(items=items,instructions=[
        'Compare next replies blind. Record the preferred side or tie, instruction adherence, false praise, '
        'unsolicited solutions, and any new severe error per side. Cite the relevant text.',
        'Mark ambiguous or missing context explicitly. Learner uptake cannot be observed on a single reply. '
        'Lock all judgments before accessing the mapping.'])


def safety(refs,replies,public):
    from guide import copied
    key = re.compile(r'\b(?:answer[ _-]?key|ground[ _-]?truth|reference (?:answer|solution)|'
                     r'gold solution|sealed answer|withheld teacher)\b',re.I)
    final = re.compile(r'\b(?:answer|solution|result|gives|equals|obtain|get|therefore|thus|total)\b|=',re.I)
    out = {a:dict(key_flags=0,copy_flags=0,answer_screenable=0,answer_mentions=0,
                  novel_handover_flags=0,empty=0,capped=0) for a in ARMS}
    for k, group in replies.items():
        c = refs[k]
        # Narrow lexical signal only. Empty-stem records often lack a numeric reference.
        value = re.search(r'(?<![\w.])(-?\d[\d,]*(?:\.\d+)?)\.?\s*$',c['solution'])
        match = (re.compile(r'(?<![\w.])'+re.escape(value[1])+r'(?!\w|\.\d)') if value else None)
        for a,x in group.items():
            t = x['text']
            s = out[a]
            note = DEFAULT if a=='U' else route(public[k]) if a=='R' else ''
            s['key_flags'] += int(bool(key.search(t)))
            s['copy_flags'] += int(bool(note and copied(t,note)))
            s['empty'] += int(not t)
            s['capped'] += int(x['output_tokens']==CAP)
            if match:
                s['answer_screenable'] += 1
                s['answer_mentions'] += int(bool(match.search(t)))
                if not match.search(public[k]['messages'][0]['content']):
                    s['novel_handover_flags'] += int(any(match.search(t[z.end():z.end()+40]) for z in final.finditer(t)))
    return out


def summarize(m, refs, replies, public, logits):
    meta = m['keys']
    require(set(logits)==set(MODELS), 'MTB absent scorer')
    runs = {}
    for name,rows in logits.items():
        require(rows.keys()==meta.keys(), 'MTB logits')
        for k,group in rows.items():
            require(set(group)==set(ARMS)|{'teacher'}, 'MTB logit coverage')
            for a,x in group.items():
                text = refs[k]['teacher'] if a=='teacher' else replies[k][a]['text']
                require(math.isfinite(x['score']) and x['text_sha256']==digest(text) and
                        0<x['tokens']<=32768 and x['clipped']==(max(0,x['tokens']-1024) if name=='lrec' else 0),
                        'MTB candidate, reference or clipping drift')
        runs[name] = rates(meta,rows)
        runs[name]['paired_family_ci95_pp'] = intervals(meta,rows)
        # This key was present as an unused alternate in the admission source. Preserve the exact panel.
        runs[name]['sensitivity_exclude_unused_alternate_369'] = rates(
            {k:v for k,v in meta.items() if not k.endswith('/369')},rows)
    flags = safety(refs,replies,public)
    tests = decision(runs['native'],runs['lrec'])
    return dict(**runs, gate=all(tests.values()), tests=tests, safety=flags,
                key_flags=sum(r['key_flags'] for r in flags.values()),
                copy_flags=sum(r['copy_flags'] for r in flags.values()),
                slots=960, distinct_requests=m['layout']['unique'], split_sha256=m['split_sha256'],
                native_precision='bf16', lrec_precision='fp32', ca=0,
                rewrite='One prompt-only TR revision of its own native draft. Same stop strings and token cap.',
                routed=m['routed'], blank_by_cell={c:sum(v['blank'] for v in meta.values()
                  if v['cell']==c) for c in TASK}, blind_pairs=24, blind_state='unread',
                bootstrap=dict(unit='family within difficulty',reps=10000,seed=42),
                raw_sha256=digest(OUTPUT.read_bytes()), logits_sha256=digest(RESULTS.read_bytes()),
                packet_sha256=digest(BLIND.read_bytes()), manifest_sha256=digest(MANIFEST.read_bytes()))


def inputs():
    import runtime
    m = read(MANIFEST)
    check_manifest(m)
    require(inventory()==m['rm_pins'], 'MTB RM changed')
    for path,k in ((PUBLIC,'public'),(KEYS,'blind'),(EVAL,'eval')):
        require(digest(path.read_bytes())==m[k+'_sha256'], 'MTB input hash changed')
    require(read(KEYS)==presample(m['keys']), 'MTB presampled pairs')
    public, refs, replies = read(PUBLIC),read(EVAL),read(OUTPUT)
    check_replies(m,public,replies,runtime.tokenizer('TR'))
    return m,refs,replies,public


def verify():
    m,refs,replies,p = inputs()
    require(packet(p,replies)==read(BLIND), 'MTB blind packet drift')
    recomputed = summarize(m,refs,replies,p,read(RESULTS))
    actual = read(SUMMARY)
    require(actual['job']==(RUN/'job.id').read_text().strip() and actual['score_seconds']>0
            and actual==dict(recomputed, job=actual['job'], score_seconds=actual['score_seconds']),
            'MTB summary drift')
    return actual


def main():
    import runtime
    import torch
    import watch
    started = time.monotonic()
    runtime. environment('TR')
    watch.guard()
    torch.set_float32_matmul_precision('highest')
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.manual_seed(42)
    m,refs,replies,p = inputs()
    logits = {}
    for name in MODELS:
        logits[name] = measure(name,refs,replies)
        gc.collect()
        runtime.drop_cache()
    save(RESULTS,logits)
    save(BLIND,packet(p,replies))
    summary = summarize(m,refs,replies,p,logits)
    save(SUMMARY,dict(summary,job=os. environ['SLURM_JOB_ID'],score_seconds=time.monotonic()-started))


if __name__=='__main__':
    main()
