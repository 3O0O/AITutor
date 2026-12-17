import importlib
import json
from pathlib import Path

import pytest
from test_wave9_candidate import program, _graph, transport,InvalidModelReply
from test_wave6_candidate import context,build_ledger
from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph

H=Path(__file__).resolve().parent
@pytest.fixture
def api(monkeypatch):
    import sys
    for folder in ("wave5_candidate","wave10_candidate","wave11_candidate","wave12_candidate"):
        monkeypatch.syspath_prepend(str(H/folder))
    for name in ("english_edit","wave9_compiler","wave11_ir","wave12_literals","wave12_grounding"):
        monkeypatch.delitem(sys.modules,name,raising=False)
    return importlib.import_module("wave9_compiler")


@pytest.mark.parametrize("stem,bad,good",[
    ("Each of 20 birds eats three cups daily.","60-15","20*3"),
    ("50 people and 40 guests arrive.","90","50+40"),
    ("The pair of weights is marked 3 lb.","6","2*3"),
    ("There are 5 years of monthly payments.","60","5*12")])
def test_literal_guard(api,stem,bad,good):
    with pytest.raises(ValueError,match="Do not hardcode"):api.check_literals(program(bad),stem)
    api.check_literals(program(good),stem)


def test_request_given_guard(api):
    w=program("start");w["constraints"]=["left==5","start==left"]
    with pytest.raises(ValueError,match="already given"):api.check_literals(w,"There are 5 left; how many were there initially?")
    w["constraints"]=["left==5","start==left*2"]
    api.check_literals(w,"Half are sold and there are 5 left.")


def test_blind_roles(api):
    tail=json.dumps(program("8/2"))[len(api.PREFIX):]
    c,t=transport(api,["spec first private","spec second private"],[tail,tail])
    packet={"stem":"Share 8 among 2.","student":"leak","reference_answer":"leak"}
    for side in ("primary","independent"):c.ask("target/"+side,packet,384)
    m=t.engine.blind_compiler.prompts
    assert "Forward declarative" in m[0][0]["content"] and "Backward functional" in m[1][0]["content"]
    assert m[0][1]==m[1][1] and "spec first private" not in str(m[1])+str(t.engine.prompts[1]) and "leak" not in str(m+t.engine.prompts)
    assert [x["model"] for x in t.log]==[api.MATH,api.GENERAL,api.MATH,api.GENERAL]


def test_targeted_literal_retry(api):
    bad=json.dumps(program("90-20"))[len(api.PREFIX):];good=json.dumps(program("50+40-20"))[len(api.PREFIX):]
    c,t=transport(api,["t = 50+40-20"],[bad,good])
    p={"stem":"50 and 40 arrive, then 20 leave."}
    with pytest.raises(InvalidModelReply):c.ask("target/primary",p,384)
    c.ask("target/primary/repair_1",p,384)
    assert "Do not hardcode pre-computed value 90" in t.engine.prompts[-1][1]["content"]
    with pytest.raises(InvalidModelReply):c.ask("target/primary/repair_2",p,384)


def test_tex(api):
    w=program("a");w.update(mode="equations",variables=[dict(name="a",domain="int")],constraints=[r"a \ge 1",r"a \leq 10",r"a \equiv 1 \pmod{3}"])
    for text in (json.dumps(w),json.dumps(w).replace(chr(92)*2,chr(92))):
        out=api.parse_wire(api.json_escapes(text))
        assert out["constraints"][0].strip()=="a  >= 1".strip() or out["constraints"][0].split()==["a",">=","1"]
        assert "%" in out["constraints"][2]


# Item data and dialogue are the archived Wave 11 bytes. Expressions here
# are hand-authored source-literal regression fixtures, never H100 predictions.
FIXTURES={3:("(50+40)-(10+20)","50-10+40-20"),
    20:("10000+5*12*600","600*12*5+10000"),
    21:("2*3+2*5+2*8","2*(3+5+8)"),
    22:("20*3-(15+25)","3*20-15-25"),
    23:("(5/(1/2)+2)/(1-1/3)","(2+5/(1/2))/(1-1/3)"),
    24:("((32-4)/2)/2","(32-4)/(2*2)")}


def replay(i,graphs):
    from english_edit import write_english_candidate,verify_chain
    r=json.loads((H/f"outputs/wave6-diagnostics/113117/{i:02d}.json").read_bytes());stem=r["public_problem"];base=r["baseline"]
    ctx=context(graphs,stem)
    for path,g in zip((ctx,ctx["additional_paths"][0]),graphs):path["executable_graph"]=g.to_dict()
    ledger=build_ledger(learner_id="cpu",target_qid=r["key"],target_stem=stem,cached_b=base)
    res=write_english_candidate(None,ledger,ctx,[t["text"] for t in r["visible_turns"]])
    if res["decision"]=="edit":
        assert verify_chain(base,res["hint"],ledger,res["edit_receipt"],ctx) and res["whole_text_audit"]["passed"]
        assert res["work_left"]["status"]=="MEANINGFUL_WORK_PRESERVED"
    else:assert base.encode()==res["hint"].encode()
    return res


@pytest.mark.parametrize("i",sorted(FIXTURES))
def test_source_literal_edit(api,i):
    from wave12_grounding import varied_alignment
    stem=json.loads((H/f"outputs/wave6-diagnostics/113117/{i:02d}.json").read_bytes())["public_problem"]
    gs=[_graph(program(expr),stem,bool(j)) for j,expr in enumerate(FIXTURES[i])]
    assert varied_alignment(*gs,stem)["status"]=="UNSAT"
    out=replay(i,gs);assert out["decision"]=="edit",out


def test_varied_rejects_folded_graph(api):
    from wave12_grounding import varied_alignment
    stem="Each of 20 birds needs three cups per day; 15 and 25 cups were given."
    gs=[_graph(program(expr),stem,bool(i)) for i,expr in enumerate(("60-15-25","20*3-15-25"))]
    assert varied_alignment(*gs,stem)["status"]=="SAT"
