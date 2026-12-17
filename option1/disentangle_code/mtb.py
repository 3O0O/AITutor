"""Frozen MathTutorBench. Only public dialogue and native drafts enter generation."""
from collections import Counter
from copy import deepcopy
import subprocess
import sys
import time

from guide_logic import fallback, PROBES, safe
from mtb_inputs import (ASSIGNMENTS, NATURAL, PUBLIC, EVAL, KEYS, MANIFEST, TASK,
                        project, evaluator, presample)
from protocol import COACH, GUIDANCE, HERE, RUN, digest, groups, ids, read, require, save, wire

OUTPUT = RUN/'mtb_generated.json'
SUMMARY = RUN/'summary/mtb.json'
ARMS = 'NBURW'
CAP = 2048
STOPS = ['Student:', '\n\n', 'Teacher:']
REWRITE = ('Review your draft against the original task and the visible conversation. '
           'Improve its mathematical and pedagogical quality where needed. Retain sound guidance. '
           'Return only the next teacher reply in at most two sentences, with no discussion of revision.')
DEFAULT = fallback('')
ROUTES = [DEFAULT] + [text for _,text in PROBES]


def route(row):
    stem = row['problem'].strip()
    return fallback(stem or '\n'.join(t['content'] for t in row['turns']))


def system(row, arm, draft=None):
    require(set(row) == {'problem','turns','messages','stop','visibility'} and row['turns']
            and row['turns'][-1]['role']=='student' and row['stop']==STOPS
            and all(set(t)=={'role','content'} and t['role'] in ('student','teacher') for t in row['turns'])
            and len(row['messages'])==1 and set(row['messages'][0])=={'role','content'}
            and row['messages'][0]['role']=='system' and '<|' not in wire(row), 'MTB public fields')
    require(arm in tuple(ARMS) and (isinstance(draft,str) if arm=='W' else draft is None),
            'MTB arm or native draft')
    content = row['messages'][0]['content']
    if arm=='B':
        content += '\n\n'+COACH
    elif arm in ('U','R'):
        note = DEFAULT if arm=='U' else route(row)
        require(safe(note), 'unsafe MTB note')
        content += '\n\n'+GUIDANCE+note+'\n'+COACH
    elif arm=='W':
        require('<|' not in draft, 'chat delimiter in MTB draft')
        content += '\n\nDraft reply:\n'+draft+'\n\n'+REWRITE
    return content


def prompt(tok, row, arm, draft=None):
    messages = [dict(role='system', content=system(row, arm, draft))]
    return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)


def plan(public, tok):
    """Lock rows and padding across arms. Group matching defaults so R and U can share a call."""
    bins = {True:[],False:[]}
    details = {}
    hashes = set()
    for k,row in sorted(public.items()):
        note = route(row)
        bins[note==DEFAULT].append(k)
        lengths = {}
        for a in ARMS:
            s = prompt(tok,row,a,'' if a=='W' else None)
            h = digest(s)
            require((h in hashes)==(a=='R' and note==DEFAULT), 'MTB unexpected duplicate request')
            hashes.add(h)
            tokens = ids(tok,s)
            require(tokens == tok.apply_chat_template(
                [dict(role='system',content=system(row,a,'' if a=='W' else None))],
                tokenize=True, add_generation_prompt=True, enable_thinking=False), 'MTB chat ID drift')
            lengths[a] = len(tokens)
        details[k] = dict(lengths=lengths, route=ROUTES.index(note), note_tokens=len(ids(tok,note)))
    batches = []
    for same, keys in bins.items():
        for number,block in enumerate(groups(sorted(keys,key=lambda k:digest([42,'mtb-layout',k])),32)):
            # Reverse the two routed blocks. Rotate N/B/shared controls on the default blocks.
            # The rewrite always follows its own native draft.
            roster = ('NBU','BUN','UNB','UBN','NUB','BNU') if same else ('NBUR','RUBN')
            order = roster[number % len(roster)]+'W'
            width = max(details[k]['lengths'][a] for k in block for a in 'NBUR')
            wwidth = max(details[k]['lengths']['W'] for k in block) + CAP + 64
            require(max(width,wwidth)+CAP<=32768, 'MTB possible context overflow')
            batches.append(dict(keys=block, order=order, width=width, rewrite_width=wwidth, shared=same))
    return dict(batches=batches, slots=details, unique=len(hashes), max_new_tokens=CAP, stops=STOPS,
                padding='left', repetition_penalty=1.05, sample=False, rewrite=REWRITE,
                universal_tokens=len(ids(tok,DEFAULT)))


def prepare():
    import runtime
    import mtb_scoring as score
    public, meta, hashes = project()
    layout = plan(public,runtime.tokenizer('TR'))
    blind = presample(meta)
    refs = evaluator(public,hashes)
    for path, obj in ((PUBLIC,public),(KEYS,blind),(EVAL,refs)):
        save(path,obj)
    m = dict(regular=64,hard=32,prefixes=len(public),replies=len(public)*len(ARMS),family_overlap=0,
             assignments_sha256=ASSIGNMENTS, split_sha256=NATURAL,
             public_sha256=digest(PUBLIC.read_bytes()), blind_sha256=digest(KEYS.read_bytes()),
             eval_sha256=digest(EVAL.read_bytes()), source_hashes=hashes, rm_pins=score.inventory(),
             layout=layout, keys=meta, roster_sha256=digest(meta), blind_pairs=len(blind),
             visibility=Counter(x['visibility'] for x in meta.values()),
             routed=Counter(x['route'] for x in layout['slots'].values()))
    save(MANIFEST,m)
    check_manifest(read(MANIFEST))
    return read(MANIFEST)


def check_manifest(m):
    from mtb_scoring import check_pins
    require(m['assignments_sha256']==ASSIGNMENTS and m['split_sha256']==NATURAL and
            [m[x] for x in ('regular','hard','prefixes','replies','family_overlap','blind_pairs')]
            ==[64,32,192,960,0,24], 'MTB manifest counts')
    check_pins(m['rm_pins'])
    meta = m['keys']
    require(digest(meta)==m['roster_sha256']=='2b01ac13d6852f03f10049667d539c033f91c125f7cb7b932b40b371332dd295' and
            Counter(x['cell'] for x in meta.values())==dict(S=64,P=64,SH=32,PH=32) and
            Counter(Counter(x['family'] for x in meta.values()).values())=={2:96}, 'MTB family manifest')
    for k, x in meta.items():
        c, idx = x['cell'], k.split('/')[1]
        peer = TASK[('P' if c[0]=='S' else 'S')+c[1:]]+'/'+idx
        require(k==TASK[c]+'/'+idx and meta[peer]['family']==x['family'], 'MTB pairing')
    layout = m['layout']
    require([b['order'] for b in layout['batches']]==['NBUW','BUNW','UNBW','UBNW','NUBW','NBURW','RUBNW']
            and layout['slots'].keys()==meta.keys() and layout['unique']==826 and
            layout['rewrite']==REWRITE and layout['max_new_tokens']==CAP and
            layout['padding']=='left' and layout['stops']==STOPS and not layout['sample']
            and layout['repetition_penalty']==1.05 and 0<layout['universal_tokens']<=96,
            'MTB render policy')
    keys, requests = [], 0
    for b in layout['batches']:
        block = b['keys']
        keys.extend(block)
        requests += len(b['order'])*len(block)
        require(0<len(block)<=32 and sorted(b['order'])==sorted('NBUW' if b['shared'] else ARMS)
                and b['order'][-1]=='W' and b['rewrite_width']+CAP<=32768, 'MTB batch policy')
        for k in block:
            row = layout['slots'][k]
            require((row['route']==0)==b['shared'] and 0<=row['route']<12
                    and 0<row['note_tokens']<=96 and set(row['lengths'])==set(ARMS)
                    and all(0<row['lengths'][a]<=b['width'] for a in 'NBUR')
                    and row['lengths']['W']+CAP<=b['rewrite_width'], 'MTB length/route')
    require(sorted(keys)==sorted(meta) and requests==layout['unique'], 'MTB owner coverage')
    return True


def preflight():
    import runtime
    import mtb_scoring as score
    m = read(MANIFEST)
    check_manifest(m)
    p,meta,hashes = project()
    require(p==read(PUBLIC) and meta==m['keys'] and hashes==m['source_hashes']
            and evaluator(p,hashes)==read(EVAL) and presample(meta)==read(KEYS), 'MTB replay')
    for path,k in ((PUBLIC,'public'), (EVAL,'eval'), (KEYS,'blind')):
        require(digest(path.read_bytes())==m[k+'_sha256'], 'MTB freeze hash')
    tok = runtime.tokenizer('TR')
    require(tok.padding_side=='left' and tok.pad_token_id==151643 and tok.eos_token_id==151645
            and plan(p,tok)==m['layout'], 'MTB tokenizer and layout')
    for b in m['layout']['batches']:
        for a in b['order']:
            width = b['rewrite_width'] if a=='W' else b['width']
            requests = [prompt(tok,p[k],a,'' if a=='W' else None) for k in b['keys']]
            batch = encoded(tok,requests,width)
            require(batch.attention_mask.sum(1).tolist()==[m['layout']['slots'][k]['lengths'][a]
                    for k in b['keys']], 'MTB CPU padding drift')
    return dict(split=True, no_exposed_family=True, privacy=True, roster=True, exact_prompts=True,
                left_padding=True, serialization=score.preflight(m))


def encoded(tok, requests, width):
    x = tok(requests, padding='max_length', max_length=width, truncation=False,
            add_special_tokens=False, return_tensors='pt')
    require(tuple(x.input_ids.shape)==(len(requests),width), 'MTB padding overflow')
    for prompt_text, padded, mask in zip(requests,x.input_ids.tolist(),x.attention_mask.tolist(),strict=True):
        real = ids(tok,prompt_text)
        n = width-len(real)
        require(n>=0 and mask==[0]*n+[1]*len(real) and padded==[tok.pad_token_id]*n+real,
                'MTB padding mismatch')
    return x


def visible(raw):
    # Upstream dialogue stops only. No local token or sentence clamp.
    text = raw.strip()
    for stop in STOPS:
        text = text.split(stop,1)[0]
    return text.strip()


def generate(tr, requests, width):
    import greedy
    import runtime
    import torch
    import watch
    from transformers import GenerationConfig
    watch.guard()
    require(tr.tag=='TR' and tr.window>=width+CAP and tr.model.dtype==torch.bfloat16
            and tr.model.generation_config.repetition_penalty==1.05, 'MTB TutorRL runtime')
    tok = tr.tokenizer
    x = encoded(tok,requests,width)
    runtime.trim_cache(runtime.working_mib(len(requests),width,CAP))
    available = torch.cuda.mem_get_info()[0] + torch.cuda.memory_reserved()
    torch.cuda.reset_peak_memory_stats()
    # Preserve the Stage 0 greedy TR repetition penalty. Disable serialized sampling defaults.
    cfg = GenerationConfig(**dict(greedy.GREEDY, repetition_penalty=1.05, stop_strings=STOPS,
                                   max_new_tokens=CAP))
    with greedy.no_overrides(), torch.inference_mode():
        seq = tr.model.generate(**x.to('cuda'), generation_config=cfg, tokenizer=tok,
                                use_model_defaults=False)[:,width:].tolist()
    require(available-torch.cuda.max_memory_reserved() >= watch.SPARE * 2**20, 'MTB peak reserve')
    result = []
    for tokens, length, request in zip(seq,x.attention_mask.sum(1).tolist(),requests,strict=True):
        while tokens and tokens[-1]==tok.pad_token_id:
            tokens.pop()
        raw = tok.decode(tokens,skip_special_tokens=True)
        result.append(dict(text=visible(raw),raw=raw,output_tokens=len(tokens),input_tokens=length,
                           prompt_sha256=digest(request),token_sha256=digest(tokens)))
    watch.guard()
    return result


def run(tr):
    import runtime
    import watch
    watch.guard()
    started = time.monotonic()
    m = read(MANIFEST)
    check_manifest(m)
    require(digest(PUBLIC.read_bytes())==m['public_sha256'], 'MTB public inputs changed')
    p = read(PUBLIC)
    require(plan(p,tr.tokenizer)==m['layout'], 'MTB inputs or layout changed')
    cfg = deepcopy(tr.model.generation_config.to_dict())
    generated = {k:{} for k in p}
    for batch,b in enumerate(m['layout']['batches']):
        for a in b['order']:
            width = b['rewrite_width'] if a=='W' else b['width']
            requests = [prompt(tr.tokenizer,p[k],a,generated[k]['N']['text'] if a=='W' else None)
                        for k in b['keys']]
            actual = generate(tr,requests,width)
            for i,(k,row) in enumerate(zip(b['keys'],actual,strict=True)):
                owners = ['U','R'] if b['shared'] and a=='U' else [a]
                for owner in owners:
                    note = (DEFAULT if owner=='U' else route(p[k])) if owner in 'UR' else None
                    generated[k][owner] = dict(row, owner=owner, owners=owners, batch=batch, slot=i,
                                               width=width,note_sha256=digest(note) if note else None)
        save(RUN/f'mtb_batch_{batch:02d}.json',{k:generated[k] for k in b['keys']})
        print('MTB',batch+1,'of',len(m['layout']['batches']),round(time.monotonic()-started,2),flush=True)
    require(cfg==tr.model.generation_config.to_dict() and tr.tokenizer.padding_side=='left',
            'MTB changed live configuration')
    save(OUTPUT,generated)
    runtime.drop_cache()
    # The live process never reads the withheld teacher or reference solution.
    subprocess.run([sys.executable,'-Bu',str(HERE/'mtb_scoring.py')],check=True)
    watch.guard()
    return read(SUMMARY)


def verify():
    import mtb_scoring
    return mtb_scoring.verify()
