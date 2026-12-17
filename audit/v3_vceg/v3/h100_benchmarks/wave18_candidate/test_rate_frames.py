"""Synthetic rate controls independent of all assigned and historical stems."""
import pytest

from .event_sim_wire import ground
from .request_contract import extract_request
from .test_semantic_families import compiled, discover
from .english_edit import _guards, native
from . import port

CASES = [
    ('shift_pay','Eva earns $17 per hour. She works 6 hours each day for 5 days. How much will she earn in total?', '17*6*5',510),
    ('shift_pay','Joe makes $14 an hour and works 3 hours a day. How much money will Joe make in 6 days?', '14*(3*6)',252),
    ('weekly_pay','Lena is paid $15/hour. She works 6 hours per day, 4 days a week. How much will Lena earn in 3 weeks?', '15*6*4*3',1080),
    ('shift_output','A machine produces 23 parts per hour. It runs 6 hours a day for 4 days. How many parts will it produce?', '23*(6*4)',552),
    ('weekly_output','Lou bakes 12 muffins a day, 5 days a week. How many muffins will Lou bake in 4 weeks?', '12*5*4',240),
    ('daily_output','Kay reads 13 pages every day. How many pages will she read in 3 weeks?', '13*7*3',273),
    ('scaled_output','A printer prints 72 pages in 3 minutes. At the same rate, how many pages can it print in 5 minutes?', '72/3*5',120),
    ('scaled_output','Pia packs 36 boxes in 4 hours. How many boxes can she pack in 9 hours at the same rate?', '36/4*9',81),
    ('nested_load','There are 4 boxes. Each box contains 7 bags. Each bag holds 5 marbles. How many marbles are there in total?', '4*7*5',140),
    ('nested_load','Ava has 9 baskets with 6 bags each. Each bag has 5 apples. How many apples does Ava have?', '9*(6*5)',270),
    ('shift_pay','Iris earns 16 dollars per hour. If she works 6 hours each day for 4 days, how much will she earn?', '16*6*4',384),
]


@pytest.mark.parametrize('family,stem,formula,value',CASES)
def test_rate_lowering(family,stem,formula,value):
    source = extract_request(stem)
    events = ground(stem)
    assert source.family == family and source.slots == events.slots
    assert [v.name for v in events.inputs] != [v.role for v in source.occurrences]
    domain = 'real' if family.endswith('_pay') else 'int'
    pair = compiled(stem,'x == '+formula,domain)
    a = pair['alignment']
    assert a['status']=='VERIFIED',a
    assert a['primary_result']['answers']==a['independent_result']['answers']==[value]
    paths,plans = discover(pair,stem)
    context = dict(paths[0],public_stem=stem,additional_paths=paths[1:],dialogue=[])
    ledger = port.dependencies().build_ledger(learner_id='test',target_qid='test',target_stem=stem,cached_b='Correct!')
    for cue in (*plans[0]['terms'],*plans[0]['variants']):
        assert len(_guards(plans,paths[:2],stem,[],cue)) == 2
        links = (native.ClaimLink(0,len(cue),'target'),)
        audit = native.audit_whole_text(cue,ledger,claim_links=links,work_context=context,local_span_policy=True)
        assert audit['passed'], cue


@pytest.mark.parametrize('index,old,new',[
    (0,'She works','Tina works'),(0,'6 hours','25 hours'),(0,'she earn','he earn'),
    (1,'in 6 days','in 6 months'),(2,'4 days','8 days'),(3,'parts will','plates will'),
    (4,'bake in','sell in'),(5,'every day','each weekday'),(6,'At the same rate, ',''),
    (6,'5 minutes','5 hours'),(8,'Each bag','Each box'),(9,'bags each','bags'),
])
def test_bad_bindings_unsupported(index,old,new):
    family,stem,formula,_ = CASES[index]
    assert old in stem
    assert compiled(stem.replace(old,new),'x == '+formula,
                    'real' if family.endswith('_pay') else 'int')['alignment']['status']!='VERIFIED'


@pytest.mark.parametrize('index,wrong',[(0,'17*6'),(2,'15*6*7*3'),(3,'23+6*4'),(4,'12*7*4'),
                                         (5,'13*5*3'),(6,'72/5*3'),(8,'4*7*7')])
def test_wrong_projection(index,wrong):
    family,stem,_,_ = CASES[index]
    assert compiled(stem,'x == '+wrong,'real' if family.endswith('_pay') else 'int')['alignment']['status']!='VERIFIED'
