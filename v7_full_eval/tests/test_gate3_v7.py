import asyncio
import json
from collections import Counter
import pytest
import protocol_v7 as p
from engine_v7 import GenerationError
from gate3_benchmark import validate, digest, describe
from eye_v7 import panel
from telemetry_v7 import metrics,summarize

def test_dev_only(monkeypatch):
    import eye_v7
    monkeypatch.setattr(eye_v7, 'rows', lambda p: [{} for _ in range(4 if 'eye' in str(p) else 32)])
    jobs=list(panel())
    assert len({(t,i) for t,i,*_ in jobs})==8
    assert len({(t,i,m) for t,i,u,m,x in jobs})==len(jobs)
    assert {m for t,i,u,m,x in jobs}==set(p.methods(1))
    assert {m for t,i,u,m,x in jobs if t=='A'}==set(p.methods(41))

def test_exhaustion():
    class Engine:
        def bind(self,**params):
            async def call(role,messages,**kw):
                raise GenerationError(dict(key='k',role=role,error='truncated',attempt=2,finish_reason='length'))
            return call
    row=dict(problem='problem',dialogue=[dict(role='student',content='attempt')],
             policy='Native',tutor=p.QWEN,family='f',decisions=[{}])
    result=asyncio.run(p.transfer(Engine(),row,'post',12))
    assert sum(x['k'] for x in result.values())==36
    assert all(x['accuracy']==0 for x in result.values())
    assert all(d['exhausted'] and d['truncated'] for x in result.values() for d in x['draws'])

def test_telemetry():
    def sample(i):
        return dict(offset_s=i,counters=metrics(f"""
vllm:prompt_tokens_total{{engine="0"}} {100*i}
vllm:prompt_tokens_by_source_total{{engine="0",source="local_compute"}} {64*i}
vllm:prefix_cache_queries_total{{engine="0"}} {100*i}
vllm:prefix_cache_hits_total{{engine="0"}} {36*i}
vllm:generation_tokens_total{{engine="0"}} {200*i}
vllm:num_preemptions_total{{engine="0"}} {3*i}
vllm:time_to_first_token_seconds_count{{engine="0"}} {2*i}
vllm:time_to_first_token_seconds_sum{{engine="0"}} {4*i}
"""),gpu={},errors=[])
    s=summarize([sample(3),sample(5)],2)
    assert (s['prefill_tps'],s['decode_tps'],s['apc_rate'],s['preemptions'],s['mean_ttft_s'])==(64,200,.36,6,2)
    assert s['gpu_mem_mib_max'] is None
    assert summarize([sample(3),sample(1)],2)['counter_resets']

def test_no_modified_replay():
    jobs=[dict(payload=dict(model=p.EDU,max_tokens=10240))]
    work=dict(model=p.EDU, jobs=jobs,sha256=digest(jobs))
    validate(work,'edu')
    jobs[0]['payload']['max_tokens']=4192
    with pytest.raises(ValueError):
        validate(work,'edu')
    work['sha256']=digest(jobs)
    with pytest.raises(ValueError):
        validate(work,'edu')
