import importlib
import json
from fractions import Fraction
from pathlib import Path
import sys
import pytest
from test_wave9_candidate import program,transport,InvalidModelReply
H=Path(__file__).resolve().parent

@pytest.fixture
def modules(monkeypatch):
    for name in ("wave5_candidate","wave9_candidate","wave10_candidate","wave11_candidate","wave12_candidate","wave13_candidate"):
        monkeypatch.syspath_prepend(str(H/name))
    for name in ("wave9_compiler","wave11_ir","wave12_grounding","wave12_literals","english_edit","wave13_tex"):
        monkeypatch.delitem(sys.modules,name,raising=False)
    return tuple(importlib.import_module(n) for n in ("wave9_compiler","wave12_literals","wave13_tex"))

def test_source(modules):
    _,lit,_=modules
    s,allowed=lit.magnitudes("Square, triangle, week, year, twenty, 10%, 1/5 and 三万零十五, 三分之一, 两, 半")
    assert {4,3,7,365,20,30015,Fraction(1,10),Fraction(1,5),Fraction(1,3),2,Fraction(1,2)}<=s
    assert set(range(13))|{24,30,60,100,360,365}<=allowed
    for stem,expr in [('50 plus 40','90'),('32 minus 4','28')]:
        with pytest.raises(lit.DerivedConstant):lit.check(program(expr),stem)
        lit.check(program(expr),stem,retry=True)
    lit.check(program('37'),"50 and 40")
    lit.check(program('0.1*5'),"5 and ten times and 10%")

def test_retry(modules):
    api,_,_=modules
    tail=json.dumps(program("90-20"))[len(api.PREFIX):]
    c,t=transport(api,["50 plus 40 minus 20"],[tail,tail]);payload={"stem":"50 and 40 arrive, 20 leave"}
    with pytest.raises(InvalidModelReply):c.ask("target/primary",payload,384)
    assert c.ask("target/primary/repair_1",payload,384)["requested"]==["90-20"]
    with pytest.raises(InvalidModelReply):c.ask("target/primary/repair_2",payload,384)

def test_identity_and_cardinality(modules):
    _,lit,_=modules
    w=program("(x / 3 - 1) + 0");w["constraints"]=["(x/3-1)==5"]
    for retry in (False,True):
        with pytest.raises(ValueError,match='given quantity'):lit.check(w,'5 appliances remain. How many originally?',retry=retry)
    w['requested']=['x'];lit.check(w,'5 appliances remain.')
    w=dict(program('count'),mode='count_tuples')
    with pytest.raises(ValueError,match='scalar'):lit.check(w,'There are many possible ways. How many fish in each aquarium?')
    lit.check(w,'How many possible integer pairs satisfy the constraint?')
    assert lit.count_question('共有多少种方法？')

def test_sanitizer(modules):
    _,_,tex=modules
    raw=r'{"reason":"A\div B \geq C; \(x\)","keep":"newline\n tab\t form\f slash\\ quote\""}'
    valid=tex.json_text(raw);assert json.loads(valid)['keep']=='newline\n tab\t form\f slash\\ quote"'
    assert tex.normalize(json.loads(valid)['reason'])=="A/ B >= C; x"
    valid=json.dumps({"math":r"\left(\frac{{16}}{x}\right) \neq y\cdot z"})
    assert tex.json_text(valid)==valid
    assert tex.normalize(json.loads(valid)['math'])=='(((16)/(x))) != y* z'
    with pytest.raises(json.JSONDecodeError):tex.json_text(r'{"reason":"bad\unknown"}')
    with pytest.raises(json.JSONDecodeError):tex.json_text('{"x":')
    for value in (r'{"k":"\frac"}',r'{"k":"\times"}',r'{"k":"\neq"}'):
        assert tex.json_text(value)==value

def test_replay(modules):
    from wave13_replay import replay
    a,b=replay()
    assert 'combined weight' in a['after'] and 'How many cups' in b['after'] and 'What time period' not in b['after']
