import pytest
from report_gate3_v7 import hours, select

def point(**kw):
    defaults=dict(seqs=16,elapsed_s=100.,physical_calls=96,cache_details=96,
                  prompt_ids_equal=96,counter_resets=[],gpu_util_pct_mean=94.,
                  prefill_tps=345.,kv_max=.4,mean_ttft_s=5.,preemptions=0,retries=0,
                  server_request_delta=0,server_decode_delta=0,server_prompt_delta=0,
                  length=0,invalid=0,malformed_json=0,rejected_by_controller=0,telemetry_errors=0)
    return dict(defaults,**kw)

@pytest.mark.parametrize('issue',[
    dict(length=1,invalid=1),dict(invalid=1),dict(malformed_json=2),dict(rejected_by_controller=1)])
def test_capacity_is_not_qualification(issue):
    r=point(**issue)
    assert select([r]) is None
    assert select([r],strict=False)==r
    assert select([r,point(seqs=32,elapsed_s=110)])['seqs']==32

@pytest.mark.parametrize('issue',[dict(mean_ttft_s=None),dict(preemptions=2),dict(counter_resets=['generation']),
    dict(retries=1),dict(cache_details=95),dict(prompt_ids_equal=95),dict(server_request_delta=-1),
    dict(server_decode_delta=None),dict(server_prompt_delta=1),dict(telemetry_errors=1)])
def test_missing_or_inconsistent_telemetry(issue):
    assert select([point(**issue)],strict=False) is None

def test_smaller_close_point():
    faster=point(elapsed_s=100,seqs=64)
    assert select([point(elapsed_s=105,seqs=48),faster])['seqs']==48
    assert select([point(elapsed_s=106,seqs=48),faster])['seqs']==64

def test_role_overlap():
    result=hours(3600*600,3600*800,.2,
        {'qwen':100,'replica/qwen':200,'edu':60,'llama':400})
    assert result==dict(draft=1,analysis=2.4,pair=1,student=2,total=5.4,serial=8.4)
