import importlib
import json
import sys
import pytest
from test_wave13_candidate import H, program, transport, InvalidModelReply

@pytest.fixture
def modules(monkeypatch):
    for n in (5,9,10,11,12,13,14):
        monkeypatch.syspath_prepend(str(H/f"wave{n}_candidate"))
    for n in ("wave12_grounding","wave9_compiler","wave12_literals","wave14_slots","wave11_ir"):
        monkeypatch.delitem(sys.modules,n,raising=False)
    return tuple(importlib.import_module(n) for n in ("wave9_compiler","wave12_literals","wave14_slots"))

def test_archived_proofs(modules):
    from wave14_replay import replay
    assert len(replay())==6

def test_direct_literal_only(modules):
    _,lit,_=modules
    w=program('x');w.update(constraints=['5 == x'])
    with pytest.raises(ValueError,match='given quantity'):lit.check(w,'5 remain; how many originally?')
    w['constraints']=['x == 20 * 3 - 15 - 25']
    lit.check(w,'20 birds take 3 each, then 15 and 25')

def test_soft_fallback(modules):
    api,_,_=modules
    w=program("90-20");first=json.dumps(w)[len(api.PREFIX):]
    for second,structural in (('not JSON',True),(json.dumps(program('x'))[len(api.PREFIX):],True),(first,False)):
        compiler,_=transport(api,['50 plus 40 minus 20'],[first,second])
        p={'stem':'50 and 40 arrive, 20 leave'}
        with pytest.raises(InvalidModelReply):compiler.ask('target/primary',p,384)
        assert compiler.ask('target/primary/repair_1',p,384)['requested']==w['requested']
        if not structural:
            assert compiler.ask('target/primary/repair_2',dict(p,compiler_feedback='solver UNKNOWN'),384)['requested']==w['requested']
        assert len([r for r in compiler.transport.log if r.get('phase')=='lower'])==2

def test_public_slots(modules):
    _,_,slots=modules
    for stem in ('有（  ）个和___个','有( )个和（ ）个','判断奇数还是偶数。（1）3+2（2）6*2'):
        with pytest.raises(ValueError,match='2 answer slots'):slots.check_public_slots(stem,1)
        slots.check_public_slots(stem,2)
    with pytest.raises(ValueError,match='categorical'):slots.check_public_slots('把小数点向移动位，变为．',1)
    slots.check_public_slots('向右移动2位，结果是（ ）。',1)
