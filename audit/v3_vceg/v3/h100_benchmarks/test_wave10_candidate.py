import importlib.util
import json
from pathlib import Path
import pytest
from test_wave9_candidate import program,transport,InvalidModelReply
from test_wave6_candidate import _graph,context,build_ledger

H=Path(__file__).resolve().parent
def load(name):
    spec=importlib.util.spec_from_file_location("test10_"+name,H/"wave10_candidate"/(name+".py"))
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod

@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(H/"wave5_candidate"))
    monkeypatch.syspath_prepend(str(H/"wave10_candidate"))
    return load("wave9_compiler")

@pytest.mark.parametrize("kind,expr,requested,mode,expected",[
    ("exact","x+4",[],"optimize",["x+4"]),("exact","x+4",["x-4"],"count_tuples",["x-4"]),
    ("count","count",[],"equations",["count"]),("count","ignored",["count"],"optimize",["count"])])
def test_schema_projection(api,kind,expr,requested,mode,expected):
    w=program("1+2");w.update(objective=dict(kind=kind,expr=expr),mode=mode,requested=requested)
    r=api.parse_wire(json.dumps(w))
    assert r["objective"]["expr"] is None and r["requested"]==expected
    assert r["mode"]==("expression" if kind=="exact" else "count_tuples")

@pytest.mark.parametrize("alias,want",[
    ("integer","int"),("Z","int"),("float","real"),("R","real"),("boolean","bool"),
    ("positive integer","pos_int"),("pos_real","real"),("positive real","real")])
def test_domain(api,alias,want):
    w=program("x+1");w.update(variables=[dict(name="x",domain=alias)],constraints=["x > 0"])
    assert api.parse_wire(json.dumps(w))["variables"][0]["domain"]==want

def test_preserve_positive_feasible_set(api):
    w=program("x+1");w["variables"]=[dict(name="x",domain="pos_real")]
    with pytest.raises(ValueError):api.parse_wire(json.dumps(w),"it is not true that x > 0")
    out=api.parse_wire(json.dumps(w),"Constraints: x > 0; x < 5")
    assert out["constraints"]==["x > 0"] and out["variables"][0]["domain"]=="real"

@pytest.mark.parametrize("bad,error",[
    ("4s+1","invalid decimal literal"),("m+2","undeclared symbol"),("Mod(3.5,2)","integer"),
    (r"\q","escape")])
def test_isolated_native_repair(api,bad,error):
    w=program(bad)
    raw=json.dumps(w)[len(api.PREFIX):]
    if bad==r"\q":raw=raw.replace(r"\\q",r"\q")
    good=json.dumps(program("4*3+1"))[len(api.PREFIX):]
    c,t=transport(api,["FIRST_SPEC"],[raw,good])
    packet=dict(stem="PRIVATE_ORIGINAL_STEM",compiler_feedback="OTHER_INFO")
    with pytest.raises(InvalidModelReply):c.ask("target/primary",packet,384)
    diagnostic=t.log[-1]["wire_error"]
    assert error in diagnostic
    assert c.ask("target/primary/repair_1",packet,384)["requested"]==["4*3+1"]
    body=t.engine.prompts[-1][1]["content"]
    assert diagnostic in body and "FIRST_SPEC" in body and packet["stem"] not in body and "OTHER_INFO" not in body
    with pytest.raises(InvalidModelReply):c.ask("target/primary/repair_2",packet,384)

def test_unambiguous_escape_repair(api):
    text=json.dumps(program(r"\frac{6}{2}+1"))
    bad=text.replace(r"\\frac",r"\frac")
    assert api.parse_wire(api.json_escapes(bad))==api.parse_wire(text)
    assert api.json_escapes(text)==text

def test_signed_regrouping_and_history(api):
    english=load("english_edit")
    stem="A hall expects 50 guests and 40 guests. There are 10 bags and 20 bags. How many more bags will it need?"
    expr=["(50+40)-(10+20)","50-10+40-20"]
    def run(expressions,history):
        ctx=context([_graph(program(e),stem,bool(i)) for i,e in enumerate(expressions)],stem)
        ledger=build_ledger(learner_id="L",target_qid="fresh",target_stem=stem,cached_b="Excellent work!")
        out=english.write_english_candidate(None,ledger,ctx,history)
        if out["decision"]=="edit":assert english.verify_chain(ledger.cached_b,out["hint"],ledger,out["edit_receipt"],ctx)
        return out
    res=run(expr,[])
    assert res["decision"]=="edit",res
    assert any("regrouping" in p for p in res["attempts"][-1]["step_proofs"])
    assert run(expr,["We have 90 guests and 30 bags."])["decision"]=="abstain"
    assert run([expr[0],"50-10-40+20"],[])["decision"]=="abstain"
