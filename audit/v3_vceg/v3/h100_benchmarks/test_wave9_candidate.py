"""Exercise the real role adapter with recorded model boundaries and native graphs."""
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import json
import sys

import pytest
from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply

H=Path(__file__).resolve().parent
@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(H/"wave5_candidate"))
    spec=importlib.util.spec_from_file_location("wave9_compiler_under_test",H/"wave9_candidate/wave9_compiler.py")
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def program(expr):
    return dict(reason="given quantities",mode="expression",variables=[],constraints=[],
                objective=dict(kind="exact",expr=None),requested=[expr])

class Engine:
    def __init__(self,name,replies):
        self.model_id=name
        self.replies=iter(replies)
        self.prompts=[]
        self.window=4096
        self.tokenizer=SimpleNamespace(encode=lambda text,**kw:text.split())
    def prompt(self,record):
        self.prompts.append(record["messages"])
        return "\n".join(m["content"] for m in record["messages"])
    def generate(self,prompts,cap,stops,max_time):
        assert 0<cap<=384 and max_time<=12
        return [dict(text=next(self.replies),input_tokens=100,output_tokens=20)]

def transport(api, math, general):
    engine=Engine(api.GENERAL,general)
    engine.blind_compiler=Engine(api.MATH,math)
    t=SimpleNamespace(engine=engine,log=[],input_cap=131072,cap=8192)
    return api.BlindCompiler(t),t

def test_public_only_and_independent(api):
    tail=json.dumps(program("8/2"))[len(api.PREFIX):]
    compiler,t=transport(api,["PRIVATE_WIRE_ONE"],[tail,"PRIVATE_WIRE_TWO",tail])
    packet=dict(stem="Share eight equally between two.",options={},compiler_feedback="SECRET_1",
                teacher="SECRET_2",student="SECRET_3",reference_answer="SECRET_4")
    for side in ("primary","independent"):
        wire=compiler.ask("target/"+side,packet,800)
        assert _graph(wire,packet["stem"],side=="independent")
    g=t.engine.prompts
    assert "PRIVATE_WIRE_ONE" in g[0][1]["content"]
    assert all("PRIVATE_WIRE_ONE" not in str(prompt) for prompt in g[1:])
    assert "PRIVATE_WIRE_TWO" in g[2][1]["content"]
    assert "SECRET" not in str(g+t.engine.blind_compiler.prompts)
    assert [(c["model"],c["phase"]) for c in t.log]==[(api.MATH,"spec"),(api.GENERAL,"lower"),(api.GENERAL,"spec"),(api.GENERAL,"lower")]

def test_lowering_retries_once_without_rederiving(api):
    comp,t=transport(api,["spec"],["broken","still broken"])
    for suffix in ("","/repair_1","/repair_2"):
        with pytest.raises(InvalidModelReply):comp.ask("target/primary"+suffix,dict(stem="A stem",options={}),4096)
    assert len(t.engine.blind_compiler.prompts)==1 and len(t.engine.prompts)==2
    assert [r["json_parsed"] for r in t.log if r["phase"]=="lower"]==[False,False]

@pytest.mark.parametrize("reason",["public_marker","model_declines"])
def test_missing_figure(api,reason):
    c,t=transport(api,["UNAVAILABLE_DIAGRAM"],[])
    stem="As shown in question_1-image_0" if reason=="public_marker" else "Look at the supplied drawing."
    for suffix in ("","/repair_1","/repair_2"):
        with pytest.raises(InvalidModelReply):c.ask("target/primary"+suffix,dict(stem=stem),384)
    assert not t.engine.prompts
    assert len(t.engine.blind_compiler.prompts)==(reason=="model_declines")

def test_fraction_and_congruence(api):
    p=program(r"\frac{6}{\frac{3}{2}}")
    w=api.parse_wire(json.dumps(p))
    assert _graph(w,"Six divided by three halves.",False)
    p.update(mode="equations",constraints=[r"x \equiv 1 \pmod{3}","x==4"],
             variables=[dict(name="x",domain="int",lb=None,ub=None)],requested=["x"])
    w=api.parse_wire(json.dumps(p))
    assert "%" in w["constraints"][0] and _graph(w,"An integer equals 4 and has remainder 1 modulo 3.",False)
    p["variables"][0]["domain"]="real"
    with pytest.raises(ValueError):api.parse_wire(json.dumps(p))

def test_extra_field_or_duplicate_rejected(api):
    with pytest.raises(ValueError):api.parse_wire(json.dumps(dict(program("2+3"),answer=5)))
    with pytest.raises(ValueError):api.parse_wire('{"reason":"a","reason":"b"}')
