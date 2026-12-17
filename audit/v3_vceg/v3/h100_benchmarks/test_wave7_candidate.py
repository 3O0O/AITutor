import json
from pathlib import Path
import pytest

from test_wave6_candidate import context, edit, build_ledger, _graph
from wave7_grounding import amounts, extended_plans, compatible, Quantity

@pytest.mark.parametrize(("expr","stem","op"),[
    ("(11+7)*2","A farm has 11 hens in one pen and 7 hens in another. Each hen lays 2 eggs. How many eggs are laid?","sum"),
    ("(11-7)*2","A farm has 11 hens in one pen and 7 hens in another. Each hen lays 2 eggs. How many more eggs does the first pen yield?","difference"),
    ("6*4-3","A store has 6 crates. Each crate contains 4 bottles. Then 3 bottles break. How many bottles remain?","product"),
    ("24/6+2","A store has 24 bottles. Each crate holds 6 bottles. Another delivery adds 2 filled crates. How many crates are there?","quotient"),
])
def test_native_intermediate_operations(expr,stem,op):
    wire=dict(reason="public quantities",mode="expression",variables=[],constraints=[],requested=[expr],objective=dict(kind="exact",expr=None))
    ctx=context([_graph(wire,stem,i) for i in (False,True)],stem)
    ledger=build_ledger(learner_id="unit",target_qid="problem",target_stem=stem,cached_b="Excellent work!")
    out=edit.write_english_candidate(None,ledger,ctx,[])
    assert out["decision"]=="edit",out
    assert out["attempts"][-1]["step_proofs"][0]["operation"]==op
    assert edit.verify_chain(ledger.cached_b,out["hint"],ledger,out["edit_receipt"],ctx)
    assert not edit.verify_chain(ledger.cached_b,out["hint"]+"!",ledger,out["edit_receipt"],ctx)

def test_fraction_scales_only_its_named_quantity():
    from fractions import Fraction
    f=amounts("There are 24 bottles. The listed share is 2/3 of the bottles.")
    ratio,=f[Fraction(2,3)]
    amount,=f[24]
    assert compatible("product",ratio,amount)
    assert compatible("quotient",amount,ratio)
    assert not compatible("product",ratio,Quantity(24,"person","24 people"))
    assert not compatible("product",Quantity(6,"crate","6 crates"),Quantity(4,"bottle","4 bottles"))
    assert not compatible("sum",Quantity(3,"cup of water","3 cups of water"),Quantity(4,"cup of oil","4 cups of oil"))

def test_fractional_divisor_intermediate():
    stem="The crate contains 24 bottles, which is 2/3 of the bottles in the original shipment. Another 5 bottles arrive. How many bottles are there in total?"
    wire=dict(reason="public shipment share",mode="expression",variables=[],constraints=[],requested=["24/(2/3)+5"],objective=dict(kind="exact",expr=None))
    ctx=context([_graph(wire,stem,i) for i in (False,True)],stem)
    choices=extended_plans(ctx,stem,[])
    assert any(x["operation"]=="quotient" for x in choices.values()),choices

def test_constraint_check_requires_actual_positive_summand_and_taint():
    from test_wave6_candidate import CASES,GRAPHS,ExecutableProblemGraph
    k="scaffolding_generation/10";stem=CASES[k]["public_question"]
    ctx=context([ExecutableProblemGraph.from_dict(g) for g in GRAPHS[k].values()],stem)
    hist=[t["text"] for t in json.loads(Path(__file__).with_name("wave6_regression_context.json").read_bytes())[k]]
    yes=extended_plans(ctx,stem,hist,True)
    assert ("constraint","down payment") in yes
    assert ("constraint","down payment") not in extended_plans(ctx,stem,hist,False)
    assert not any(v["operation"]=="scope_check" for v in extended_plans(ctx,stem.replace("including","excluding"),hist,True))
