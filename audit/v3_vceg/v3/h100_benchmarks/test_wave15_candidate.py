import importlib
import json
from pathlib import Path
import sys
import pytest

H=Path(__file__).resolve().parent

@pytest.fixture
def candidate(monkeypatch):
    for n in (5,9,10,11,12,13,14,15):
        monkeypatch.syspath_prepend(str(H/f"wave{n}_candidate"))
    for name in ("wave9_compiler","wave12_literals","wave12_grounding","wave11_alignment",
                 "wave15_coordinates","wave15_scope","wave15_targets","english_edit","wave11_ir","wave14_slots"):
        monkeypatch.delitem(sys.modules,name,raising=False)
    return importlib.import_module('wave9_compiler')

def wire(req,constraints,variables=('x',)):
    return dict(reason="model public quantities",mode="equations",
                objective=dict(kind="exact",expr=None),requested=req,constraints=constraints,
                variables=[dict(name=n,domain="int",lb=None,ub=None) for n in variables])

def test_target_shapes_and_retry_feedback(candidate):
    from wave15_targets import check_projection,is_scalar_question
    stem="There are 5 left. How many were there originally?"
    for req in ('x/3-1','x + 0','x == 5','other'):
        with pytest.raises(ValueError):
            candidate.parse_wire(json.dumps(wire([req],['x/3-1 == 5'])),stem=stem)
    check_projection(wire(['x'],['x/3-1 == 5']),stem,{5})
    with pytest.raises(ValueError,match="given quantity"):
        check_projection(wire(['x'],['5 == x','x == 2+3']),stem,{5})
    with pytest.raises(ValueError,match="scalar"):
        check_projection(wire(['x','y'],[],('x','y')),stem,{5})
    with pytest.raises(ValueError,match="given quantity"):
        check_projection(wire(['v'],['v == x/3-1','x/3-1 == 5'],('v','x')),stem,{5})
    assert not is_scalar_question("How many did each of the stores sell, respectively?")
    assert is_scalar_question("Each of the stores opened at noon. How many opened today?")

def test_extremum_alias(candidate):
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
    from audit.v3_vceg.v3.formal_v3.sandbox_solver import solve_graph
    stem="If x > 0, the maximum value of 1-x-16/x is ____."
    w=wire(['value'],['x > 0','value == 1-x-16/x'],('x','value'))
    for v in w['variables']:v['domain']='real'
    w.update(mode='optimize',objective={'kind':'maximize','expr':'value'})
    raw=candidate.parse_wire(json.dumps(w),stem=stem)
    result=solve_graph(_graph(raw,stem),timeout_ms=2000)
    assert result.status=='VERIFIED' and list(result.answers)==[-7],result

def test_contextual_literals(candidate):
    from wave12_literals import check,DerivedConstant,magnitudes
    for stem,expr,warn in [('20 chickens need 3 cups; 15 and 25 are served','60 - 40',True),
                           ('A day has 24 hours','60',False),
                           ('余数为8，商为4，除数最小是？','9',True),
                           ('余数为8，另给9，商为4','9',False)]:
        w=wire(['v'],['v == '+expr],('v',))
        if warn:
            with pytest.raises(DerivedConstant):check(w,stem)
        else:
            assert (60 in magnitudes(stem)[1]) if expr=='60' else 9 in magnitudes(stem)[0]
    with pytest.raises(DerivedConstant,match="40, 60"):
        check(wire(['x'],['x == 60 - 40']),"20 chickens get 3 cups. First 15 cups, then 25 cups.")
    check(wire(['x'],['x > 8']),'余数为8，商为4',retry=True)

def test_coordinates(candidate):
    from dataclasses import replace
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph,_renamed
    from wave15_coordinates import matched_graphs,coordinate_keys
    from wave12_grounding import varied_alignment
    text="A has 4 items and B has 32 items. How many remain?"
    w=wire(['z'],['a == 4','b == 32','z == b - a'],('a','b','z'))
    g=_graph(w,text)
    right=_renamed(g,{'a':'otherA','b':'otherB','z':'out'})
    right=replace(right,symbols=right.symbols[::-1])
    assert matched_graphs(g,right,text)
    assert varied_alignment(g,right,text)['status']=='UNSAT'
    assert coordinate_keys(g,text+" Another box has 4 items.") is None

def test_archived_and_change_control(candidate):
    from wave15_replay import replay
    doc=replay();r=doc['items']
    assert doc['launch_checks']['wrong_targets_rejected']
    assert r['20']['replayed'] and 'down payment' in r['20']['after']
    assert r['8']['roles']['target']['variation']['status']=='UNSAT'
    assert r['8']['empty_work']['remaining_decisions']==0 and r['8']['after']==r['8']['before']
    assert r['14']['roles']['target']['positive_remainder_counterexample']['status']=='SAT'
    assert r['14']['roles']['anchor']['variation']['status']=='UNSAT'
    assert doc["repaired_lowering_5734"]["target"]["status"]=="VERIFIED"
    assert doc["repaired_lowering_5734"]["transfer"]["status"]=="UNKNOWN"
    assert doc['launch_checks']['universal_and_partial_anchors_rejected'] and doc['passes_cpu_gate']

def test_positive_remainder_is_not_a_fixed_remainder(candidate):
    from wave12_grounding import varied_alignment
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
    w=wire(['d'],['d > 8'],('d',))
    w.update(mode='optimize',objective=dict(kind='minimize',expr='d'))
    stem="In integer division the positive remainder is 8. What is the smallest divisor?"
    g=_graph(w,stem)
    result=varied_alignment(g,g,stem)
    assert result['status']=='UNSAT' and result['parameter_domain']==['given0 >= 1']

def test_sourced_or_real_lower_bound_preserved(candidate):
    from wave15_targets import symbolic_remainder_bounds
    from wave12_literals import magnitudes
    stem="The positive remainder is 8. What is the smallest divisor?"
    for domain,source,bound in [('real',stem,9),('int',stem+" A separate requirement is 9.",9),('int',stem,10)]:
        w=wire(['d'],['8 < d'],('d',));w['variables'][0].update(lb=bound,domain=domain)
        new,edits=symbolic_remainder_bounds(w,source,magnitudes(source)[0])
        assert not edits and new==w
