"""Cost and resume contracts against a tiny in-memory response corpus."""
import asyncio
from gate3_benchmark import describe
from dag_cache_v7 import digest

def test_replay_costs_separate():
    class Monitor:
        def summary(self):
            return dict(elapsed_s=2)
    def record(i,copies):
        return dict(key=str(i),copies=copies,role='gate',family='a',tokens=130,usage=dict(prompt_tokens=100,completion_tokens=30),
                    payload={'response_format':{'type':'json_object'}},cached_tokens=20,latency_s=1,transport_retries=0,
                    error=None,finish_reason='stop',prompt_ids_sha256=digest([1]),prompt_hash=digest([1]),malformed_json=False,
                    response=dict(prompt_token_ids=[1],choices=[dict(token_ids=[i])]),output_hash=digest([i]))
    records=[record(1,3),record(2,1)]
    report=describe(records,dict(jobs=records),Monitor(),None)
    assert report['logical_calls']==4 and report['logical_tokens']==520
    assert report['physical_calls']==2 and report['physical_tokens']==260
    assert report['client_decode_tps']==30 and report['usage_hit_rate']==.2
    assert report['output_ids_equal']==report['prompt_ids_equal']==2
    assert describe(records,dict(jobs=records),Monitor(),{'1':digest([1]),'2':digest([3])})['output_ids_equal']==1
    records[1]['response'].pop('prompt_token_ids')
    assert describe(records,dict(jobs=records),Monitor(),None)['prompt_ids_equal']==1

def test_resume_preserves_recorded_interleaving(tmp_path):
    import json
    import pytest
    from eye_v7 import persist_trace
    def trace(order):
        requests=[dict(role='gate' if s.endswith('g') else 'draft',slot=s[0]+':'+s[1:]) for s in order]
        return dict(decisions=[dict(trace=dict(requests=requests))])
    path=tmp_path/'observation.json'
    original=trace(['a0','b0','b0g','a0g'])
    persist_trace(path,original)
    persist_trace(path,trace(['a0','a0g','b0','b0g']))
    assert json.loads(path.read_text())==original
    for changed in (trace(['a0g','a0','b0','b0g']), trace(['a0','b0','a0g']),dict(original,other=True)):
        with pytest.raises(RuntimeError):
            persist_trace(path,changed)
    assert json.loads(path.read_text())==original

def test_runtime_guard(tmp_path,monkeypatch):
    import eye_v7 as eye
    import pytest
    monkeypatch.setattr(eye,'OUT',tmp_path)
    eye.pin_environment()
    eye.pin_environment()
    monkeypatch.setattr(eye,'environment',lambda: dict(python=[3,8,0]))
    with pytest.raises(ValueError):
        eye.pin_environment()
