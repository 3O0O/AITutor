import importlib
import json
import sys
from pathlib import Path
import pytest
from test_wave15_candidate import wire

H=Path(__file__).resolve().parent
@pytest.fixture
def compiler(monkeypatch):
    for n in (5,9,10,11,12,13,14,15,16,17):monkeypatch.syspath_prepend(str(H/f"wave{n}_candidate"))
    for name in ("wave9_compiler","wave11_alignment","wave12_grounding","english_edit","wave17_grounding","wave12_literals","wave11_ir","wave15_targets","wave14_slots","wave13_tex"):
        monkeypatch.delitem(sys.modules,name,raising=False)
    return importlib.import_module("wave9_compiler")

def test_objective_and_domains(compiler):
    w=wire(["d"],["d > 8"],("d",))
    with pytest.raises(ValueError,match="minimize"):
        compiler.parse_wire(json.dumps(w),stem="余数是8，除数最小是．")
    w.update(mode="optimize",objective={"kind":"minimize","expr":"d"})
    assert compiler.parse_wire(json.dumps(w),stem="余数是8，除数最小是．")["objective"]["kind"]=="minimize"
    w=wire(["z"],["z == Mod(x,3)"],("x","z"))
    assert "%" in compiler.parse_wire(json.dumps(w),stem="Given integer x, find its remainder modulo 3.")["constraints"][0]
    with pytest.raises(ValueError,match="explicit public"):
        compiler.parse_wire(json.dumps(w),stem="Given real x and integer y, find the sum of all roots.")
    assert "undeclared symbol: b" in compiler.repair_message("constraints[0] undeclared symbol: b")

def test_no_arbitrary_minimum(compiler):
    from wave17_grounding import exact_view
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
    from dataclasses import replace
    stem="How many more units are enough?"
    w=wire(["n"],["n >= 4"],("n",));w.update(mode="optimize",objective={"kind":"minimize","expr":"n"})
    g=_graph(w,stem)
    assert exact_view(g)==g
    assert exact_view(replace(g,stem="What is the minimum number of units?"))==replace(g,stem="What is the minimum number of units?")

def test_replay_and_negative_edits(compiler):
    from wave17_replay import replay
    from wave17_grounding import complement_plan,expand_pair_subtotals
    from wave16_report import read,evidence
    d,r,s=evidence(read(H/"wave16_inventory.json"));doc=replay()
    assert doc["passes_cpu_gate"] and doc["archived_mtb"]["21"]["replayed"]
    assert len(doc["archived_mtb"])==9
    a=doc["archived_mtb"]["23"];assert 'fraction' in a["after"] and '2/3' not in a["after"] and '18' not in a["after"]
    assert all(doc["safety_checks"].values())
    path={"executable_graph":s[23]["pairs"]["target"]["primary"]}
    assert not complement_plan(path,r[23]["public_problem"].replace("a third","a quarter"),[],True)
    assert not complement_plan(path,r[23]["public_problem"],[],False)
    w=wire(["t"],["t == 6+10+17"],("t",))
    assert expand_pair_subtotals(w,r[21]["public_problem"])==w
    w["constraints"]=["t == 6+10+16"]
    assert expand_pair_subtotals(w,r[21]["public_problem"].replace("5 lb","5 kg"))==w
