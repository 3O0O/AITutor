import importlib.util
import json
from pathlib import Path

import pytest
from test_wave6_candidate import context, build_ledger
from test_wave9_candidate import _graph, program, transport, InvalidModelReply

H=Path(__file__).resolve().parent

@pytest.fixture
def load11(monkeypatch):
    for folder in ("wave5_candidate","wave10_candidate","wave11_candidate"):
        monkeypatch.syspath_prepend(str(H/folder))
    def load(name):
        spec=importlib.util.spec_from_file_location("tested11_"+name,H/"wave11_candidate"/(name+".py"))
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return load


def test_native_numeric_domain_proof(load11):
    api=load11("wave11_alignment")
    stem="There are 15 red pencils and 5 blue pencils. How many pencils are there?"
    def make(name,domain,expr):
        w=program(name)
        w.update(mode="equations",variables=[dict(name=name,domain=domain)],constraints=[name+" == "+expr])
        return _graph(w,stem,False)
    left=make("x","int","15+5")
    right=make("y","real","15+5")
    original=api.native._align(left,right,stem)
    assert original["status"]=="REFUTED"
    actual=api.compare(left,right,stem,original)
    assert actual["status"]=="VERIFIED" and actual["numeric_coordinate_proof"]["verified"]["status"]=="VERIFIED"
    unequal=make("y","real","15+5.5")
    assert api.compare(left,unequal,stem,api.native._align(left,unequal,stem))["status"]!="VERIFIED"
    assert not api.same_slots([True],[1]) and not api.same_slots([20],[20,20])
    assert api.same_slots(["1/2"],["0.5"])


@pytest.mark.parametrize("domain,base,op",[("positive integer","int",">"),("positive int","int",">"),("nonnegative integer","int",">="),("whole","int",">="),("positive real","real",">"),("nonnegative real","real",">=")])
def test_signed_aliases(load11,domain,base,op):
    api=load11("wave9_compiler")
    w=program("x");w.update(variables=[dict(name="x",domain=domain)],mode="equations")
    expected="x "+op+" 0"
    for constraints in ([],[expected]):
        w["constraints"]=constraints
        ir=api.parse_wire(json.dumps(w))
        assert ir["variables"][0]["domain"]==base and ir["constraints"]==[expected]


@pytest.mark.parametrize("expr",["x==2","x<2","x>=2","x!=1","True","flag","flag+1"])
def test_numeric_slots(load11,expr):
    api=load11("wave9_compiler")
    w=program(expr);w["variables"]=[dict(name="x",domain="int"),dict(name="flag",domain="bool")]
    with pytest.raises(ValueError,match="requested must be numeric"):
        api.validate_expressions(api.parse_wire(json.dumps(w)))


@pytest.mark.parametrize("error,repair",[("solver UNKNOWN: underconstrained: multiple feasible assignments","UNDERCONSTRAINED"),
    ("count_tuples counts full assignments","count_tuples"),("undeclared symbol: n","undeclared symbol: n"),
    ("mod requires integer arguments","Variables inside Mod"),(r"Invalid \escape: line 1 column 8","ZERO backslashes")])
def test_feedback_only_to_own_lowerer(load11,error,repair):
    api=load11("wave9_compiler");tail=json.dumps(program("8/2"))[len(api.PREFIX):]
    c,t=transport(api,["own specification"],[tail,tail])
    packet=dict(stem="original problem")
    c.ask("target/primary",packet,384)
    c.ask("target/primary/repair_1",dict(packet,compiler_feedback=error,student="private dialogue"),384)
    body=t.engine.prompts[-1][1]["content"]
    assert repair in body and "own specification" in body and packet["stem"] not in body and "private dialogue" not in body
    with pytest.raises(InvalidModelReply):c.ask("target/primary/repair_2",packet,384)


def test_lossless_arithmetic_escapes(load11):
    api=load11("wave9_compiler")
    w=program(r"4\cdot\frac{3}{2}");raw=json.dumps(w)
    for blob in (raw,raw.replace(chr(92)*2,chr(92))):
        ir=api.parse_wire(api.json_escapes(blob));assert ir["requested"]==["4*((3)/(2))"]
    with pytest.raises(ValueError):api.parse_wire(api.json_escapes(raw.replace(r"cdot","unrelated")))


def test_allocation_rewrite_and_replay(load11):
    editor=load11("english_edit")
    r=json.loads((H/"outputs/wave6-diagnostics/113070/03.json").read_bytes())
    stem=r["public_problem"]
    hist=[t["text"] for t in r["visible_turns"]]
    ctx=context([_graph(program(expr),stem,bool(i)) for i,expr in enumerate(("(50+40)-(10+20)","50-10+40-20"))],stem)
    ledger=build_ledger(learner_id="learner",target_qid="sample",cached_b=r["baseline"],target_stem=stem)
    result=editor.write_english_candidate(None,ledger,ctx,hist)
    assert result["decision"]=="edit" and "proposed batch" in result["hint"],result
    assert not editor.PRAISE.search(result["hint"]) and "60" not in result["hint"]
    assert result["whole_text_audit"]["passed"] and editor.verify_chain(r["baseline"],result["hint"],ledger,result["edit_receipt"],ctx)
    assert not editor.verify_chain(r["baseline"],result["hint"]+" 60.",ledger,result["edit_receipt"],ctx)
    alloc=load11("wave11_decision")
    assert not alloc.allocation_check(ctx,stem,["90 dollars and 30 seconds"])
    assert not alloc.allocation_check(ctx,stem.replace("to have one","to have two"),hist)
