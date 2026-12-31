"""Dev-only paired load replay, one process on the relevant serving host.

prepare uses a completed, reviewed eye WAL. sweep starts fresh sequential
vLLM services for ONE checkpoint on its own card. Explicit stop/start, no
wildcard termination. The last service stays up for inspection.
"""
from __future__ import annotations
import argparse
import asyncio
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import importlib.metadata
import json
import random
import time
from statistics import mean

from dag_cache_v7 import digest
from engine_v7 import Engine
from eye_v7 import ROOT, OUT, save
from inspect_eye_v7 import read
from serve_v7 import MODELS, SERVICES, start, stop, identity, request
from telemetry_v7 import Telemetry
from v4_multiturn.client import parse_response
from wal_v7 import WAL, _unpack

SIZES = {'qwen': (16,32,48,64), 'edu': (16,32,48,64), 'llama': (64,128,256)}
ART=ROOT/'runs/dev'
REPORT=ROOT/'private/reports'
WORK=ROOT/'private/replay'
KEYS=('key','family','turn','track','slot','role','policy','attempt','prefix','payload')
def prepare():
    """Freeze a systematic sample of actual first requests, preserving sibling groups."""
    physical,logical,errors=read()
    checked=json.loads((REPORT/'eye_checks.json').read_text())
    if checked['summary']['physical_calls']!=len(physical) or checked['summary']['failed']:
        raise ValueError('Incomplete eye check')
    WORK.mkdir(exist_ok=True)
    mult=Counter(r['key'] for r in logical)
    for service,(model,port) in MODELS.items():
        rng=random.Random(320160100)
        groups=defaultdict(list)
        for r in physical.values():
            if r['payload']['model']!=model or r['attempt']:
                continue
            group=(r['family'],r['prefix'],r['role'],r['slot'].split(':')[0] if r['role']=='post_test' else None)
            groups[group].append(dict({k:r[k] for k in KEYS},copies=mult[r['key']],
                                prompt_hash=r['prompt_ids_sha256'],
                                output_hash=digest(r['response']['choices'][0]['token_ids'])))
        bundles=list(groups.values())
        rng.shuffle(bundles)
        # Stratify by role to retain both expensive analysis and fast gate calls.
        byrole=defaultdict(list)
        for b in bundles:
            byrole[b[0]['role']].extend(b)
        n=sum(map(len,byrole.values()))
        k=min(n,256 if service=='llama' else 96)
        quota={r:int(k*len(items)/n) for r,items in byrole.items()}
        remainders=sorted(byrole,key=lambda r:k*len(byrole[r])/n-quota[r],reverse=True)
        for r in remainders[:k-sum(quota.values())]:
            quota[r]+=1
        selected=[]
        for b in bundles:
            role=b[0]['role']
            keep=b[:quota[role]]
            quota[role]-=len(keep)
            selected.extend(keep)
        if len({r['key'] for r in selected})!=k or len({r['family'] for r in selected})<2:
            raise ValueError('insufficient workload diversity')
        workload=dict(model=model, jobs=selected, sha256=digest(selected))
        path=WORK/f'replay_{service}.json'
        if path.is_file() and json.loads(path.read_text())!=workload:
            raise ValueError('workload changed')
        save(path,workload)
        print(service,k,'of',n,len({x['family'] for x in selected}),'prefixes',len({x['prefix'] for x in selected}),
              Counter(x['role'] for x in selected),workload['sha256'])

def validate(work, service):
    if work['model']!=MODELS[service][0] or digest(work['jobs'])!=work['sha256']:
        raise ValueError('Replay identity mismatch')
    for job in work['jobs']:
        p=job['payload']
        if p['model']!=work['model'] or p['max_tokens']!=(3072 if service=='llama' else 10240):
            raise ValueError('Model or budget mismatch')

def ensure(service, seqs):
    path=SERVICES/(service+'.json')
    if path.exists() and identity(json.loads(path.read_text())['pid']):
        stop(service)
    return start(service,seqs,.90,8192)

def describe(rows,meta,monitor,prior):
    # Measured replay includes each fixed physical node once. Standalone
    # logical workload duplicates its observed cost for all consumers.
    count=len(rows)
    counters=monitor.summary()
    total=sum(r['tokens'] for r in rows)
    prompt=sum(r['usage']['prompt_tokens'] for r in rows)
    generated=total-prompt
    cached=sum(r['cached_tokens'] or 0 for r in rows)
    details=sum(r['cached_tokens'] is not None for r in rows)
    ref=prior or {r['key']:r['output_hash'] for r in meta['jobs']}
    elapsed=counters['elapsed_s']
    out=dict(physical_calls=count,physical_tokens=total,
             logical_calls=sum(r['copies'] for r in rows),
             logical_tokens=sum(r['tokens']*r['copies'] for r in rows),
             client_prompt_tokens=prompt,client_decode_tokens=generated,
             cache_details=details,client_cached=cached,
             client_prompt_tps=prompt/elapsed,client_decode_tps=generated/elapsed,
             unique_prompts=len({r['prompt_ids_sha256'] for r in rows}),
             families=len({r['family'] for r in rows}),roles=Counter(r['role'] for r in rows),
             length=sum(r['finish_reason']=='length' for r in rows),
             invalid=sum(bool(r['error']) for r in rows),
             retries=sum(r['transport_retries'] for r in rows),
             mean_latency_s=mean(r['latency_s'] for r in rows),
             prompt_ids_equal=sum(r['prompt_ids_sha256']==r['prompt_hash']==digest(r['response'].get('prompt_token_ids'))
                                  and r['error']!='tokenizer_mismatch' for r in rows),
             output_ids_equal=sum(digest(r['response']['choices'][0]['token_ids'])==ref[r['key']] for r in rows),
             output_reference='first sweep point' if prior else 'eye',
             malformed_json=sum(r['malformed_json'] for r in rows),
             structured=sum('response_format' in r['payload'] for r in rows),
             **counters)
    out['server_request_delta']=None if counters.get('requests') is None else counters['requests']-count
    out['server_decode_delta']=None if counters.get('decode_tokens') is None else counters['decode_tokens']-generated
    out['server_prompt_delta']=None if counters.get('prompt_tokens') is None else counters['prompt_tokens']-prompt
    out['dag_call_saving']=1-count/out['logical_calls']
    out['dag_token_saving']=1-total/out['logical_tokens']
    out['usage_hit_rate']=cached/prompt if details==count else None
    return out

def hashes(rows):
    return {r['key']:digest(r['response']['choices'][0]['token_ids']) for r in rows}

async def replay(service, seqs, info, work, dest, prior):
    model,port=MODELS[service]
    url=f'http://localhost:{port}'
    n=len(work['jobs'])
    if info['seqs']!=seqs or not identity(info['pid']):
        raise ValueError('unexpected server config')
    dest.mkdir(exist_ok=False, parents=True)
    net=Engine(dest/'http',{model:url},return_token_ids=True,concurrency=max(n,128),timeout=1500.)
    async with net, WAL(dest/'requests.jsonl') as wal:
        # Preload the tokenizer before the measurement. No generation warmup
        # from the workload. First-use kernels are deliberately included.
        for j in work['jobs']:
            p=j['payload']
            ids=await net._local(model,p['messages'],p['chat_template_kwargs'])
            if digest(ids)!=j['prompt_hash']:
                raise ValueError(f'local template mismatch at {j["key"]}')
        async def one(job):
            meta={k:v for k,v in job.items() if k!='payload'}
            row=await net._generate(url,job['payload'],job['key'],meta,time.monotonic())
            malformed=False
            if 'response_format' in job['payload']:
                try:
                    malformed=type(json.loads(row['public_text']))!=dict
                except ValueError:
                    malformed=True
            event=dict(row,**meta,malformed_json=malformed)
            await wal.append(event)
            return event
        async with Telemetry(url) as monitor:
            results=await asyncio.gather(*(one(j) for j in work['jobs']))
        summary=describe(results,work,monitor,prior)
    summary.update(service=service,seqs=seqs,model=model,server=info,workload=work['sha256'],
                   vllm=importlib.metadata.version('vllm'),transformers=importlib.metadata.version('transformers'))
    save(dest/'samples.json',monitor.samples)
    save(dest/'hashes.json',hashes(results))
    save(dest/'summary.json',summary)
    return summary

def sweep(service, *, output=REPORT):
    work=json.loads((WORK/f'replay_{service}.json').read_text())
    validate(work,service)
    prior=None
    for seqs in SIZES[service]:
        base=output/f'{service}_{seqs}'
        complete=base/'summary.json'
        if complete.is_file():
            result=json.loads(complete.read_text())
            if result['workload']!=work['sha256']:
                raise ValueError('Mismatched saved workload')
        else:
            # A partially observed timing window cannot be spliced with a new one.
            # Retain it, including raw calls. Resume at the first missing sweep point.
            if base.exists():
                base.rename(ART/f'incomplete-{service}-{seqs}-{time.time_ns()}')
            print(time.ctime(),'starting',service,seqs,flush=True)
            info=ensure(service,seqs)
            result=asyncio.run(replay(service,seqs,info,work,base,prior))
        print(json.dumps(result),flush=True)
        if result['prompt_ids_equal']!=result['physical_calls']:
            raise ValueError('input mismatch')
        if prior is None:
            prior=json.loads((base/'hashes.json').read_text())

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['prepare','sweep'])
    parser.add_argument('--service',choices=list(SIZES))
    args=parser.parse_args()
    if args.mode=='prepare':
        prepare()
    elif args.service:
        sweep(args.service)
    else:
        parser.error('Specify one local service')
