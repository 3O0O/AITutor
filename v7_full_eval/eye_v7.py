"""Gate 3 behavioural panel only. No general manifest or unsealing entry point."""
import asyncio, json, hashlib, os, time, traceback, sys
from importlib.metadata import version
from engine_v7 import Engine
from protocol_v7 import QWEN, EDU, LLAMA, CORE, MAIN, ABLATION, THINK, LOCKED, track_a, track_b
from render_prompts_v7 import ROOT, DATA, rows

OUT = ROOT/'runs/dev/eye'
from serve_v7 import MODELS
ENDPOINTS = {name:f'http://localhost:{port}' for name,port in MODELS.values()}
def panel():
    a=rows(DATA/'track_a/stage0_eye_4.jsonl')
    b=rows(DATA/'track_b/pilot_32.jsonl')
    assert len(a)==4 and len(b)==32
    groups=[(0,EDU,('Fair_B5','Fixed_D1')), (1,QWEN,('Self_Refine','Bridge_Plan3')),
            (2,EDU,CORE+('Generic_Selector','Selector_Only','Collapsed_Boundary')), (3,QWEN,('Native',))]
    for i,tutor,policies in groups:
        for policy in policies:
            yield 'A',i,tutor,policy,a[i]
    for i,tutor,policies in [(8,EDU,CORE+MAIN+ABLATION), (9,QWEN,CORE+THINK),
                             (0,QWEN,CORE+ABLATION), (7,EDU,MAIN)]:
        for policy in policies:
            yield 'B',i,tutor,policy,b[i]

def save(path, data):
    temp=path.with_suffix('.part')
    with temp.open('w') as f:
        json.dump(data,f,ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)

def pin():
    inputs=list(panel())
    names='prompts_v7 policies_v7 protocol_v7 grading_v7 engine_v7 dag_cache_v7 wal_v7'.split()
    config=dict(protocol=vars(LOCKED),seed=0,
                hashes={n:hashlib.sha256((ROOT/(n+'.py')).read_bytes()).hexdigest() for n in names},
                panel=hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest())
    lock=OUT/'config.json'
    if lock.exists():
        if json.loads(lock.read_text()) != config:
            raise ValueError('Code or data changed since start')
    else:
        save(lock,config)
    return inputs

def environment():
    """The historical arithmetic tokenizer has Python-version-dependent behaviour."""
    modules = ("v4_multiturn/analyzer", "v4_multiturn/client", "v4_multiturn/prompts",
               "v4_multiturn/state", "v4_multiturn/storage", "v5_error_intervention/exact_math",
               "v6_closed_loop/analyzer_v6", "v6_closed_loop/arithmetic_evidence",
               "v6_closed_loop/prompts_v6")
    return dict(python=list(sys.version_info[:3]), sympy=version("sympy"),
                dependencies={m:hashlib.sha256((ROOT.parent/(m+".py")).read_bytes()).hexdigest()
                              for m in modules})

def pin_environment(recovery_proof=None):
    path=OUT/'runtime.json'
    current=environment()
    if path.exists():
        if json.loads(path.read_text())!=current:
            raise ValueError("Interpreter, algebra package or reference code changed. Resume on the original host.")
    else:
        wal=OUT/'wal.jsonl'
        if wal.exists() and wal.stat().st_size:
            if not (recovery_proof and recovery_proof['passed'] and
                    recovery_proof['original_sha256']['wal.jsonl']==hashlib.sha256(wal.read_bytes()).hexdigest()):
                raise ValueError('Existing unbound panel needs verified local recovery')
        save(path,current)

def persist_trace(path, result):
    """A resumed run must not rewrite the observed order of independent calls."""
    from verify_recovery_v7 import canonical_result
    if path.exists():
        if canonical_result(result)!=canonical_result(json.loads(path.read_text())):
            raise RuntimeError('inconsistent resumed trace')
    else:
        save(path,result)

async def main():
    OUT.mkdir(exist_ok=True,parents=True)
    jobs=pin()
    pin_environment()
    failed=[]
    async with Engine(OUT,ENDPOINTS,max_len=24576,student_max_len=16384,active=128,
                      concurrency=32,return_token_ids=True) as engine:
        async def one(track,i,tutor,policy,row):
            path=OUT/f'{track}{i}-{policy}.json'
            try:
                if track=='A':
                    result=await track_a(engine,policy,tutor,row,diagnostic=i==0)
                else:
                    result=await track_b(engine,policy,tutor,row)
                persist_trace(path,result)
                print(time.strftime('%T'),path.name,result['termination'],len(result['decisions']),
                      result['decisions'][-1]['action'],flush=True)
            except Exception:
                traceback.print_exc()
                failed.append(path.name)
        started=time.time()
        await engine.run([lambda j=j:one(*j) for j in jobs])
        summary=dict(engine.summary(),failed=failed,elapsed=time.time()-started)
        path=OUT/'summary.json'
        # Keep the measured first full run intact on a cache-only restart.
        if path.exists() and not json.loads(path.read_text())['failed']:
            previous=json.loads(path.read_text())
            if failed or any(summary[k]!=previous[k] for k in ('by_policy','by_role','logical_calls',
                                                               'logical_tokens','physical_calls','physical_tokens')):
                raise RuntimeError('Inconsistent recovered accounting or result')
        else:
            save(path,summary)
        print(summary,flush=True)
    if failed:
        raise RuntimeError(failed)

if __name__=='__main__':
    asyncio.run(main())
