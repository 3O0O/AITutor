"""Scalar compilation, source-domain refinement and simultaneous relation regressions."""
from dataclasses import replace
from fractions import Fraction
import json

import pytest

from . import manifest, open_python_wire as py
from .cross_paradigm_align import Equations, _source_checks, _source_value, align
from .open_domain_screen import mention_ledger, tagged_stem
from .public_relation import literal_binder, resolve
from .test_specification import GOOD


def program(body, names=("p0", "p1", "p2"), *, lift=None):
    return py.compile_python(f"def solve({', '.join(names)}):\n    " + body.replace("; ", "\n    "),
                             names, lift=lift)


def wire(eqs, **extra):
    return dict(dict(target_unit="items", target_entity="items", target_role="total", slots={},
                     requested=eqs.split("; ")[-1].split("=")[0].strip(),
                     equations=eqs.split("; "), constraints=[]), **extra)


def pair(stem, eqs, body, *, source=None, **extra):
    mentions = mention_ledger(stem)
    if source is None:
        source = resolve(stem, mentions)
    p = program(body, tuple(m.id for m in mentions), lift=literal_binder({"scope":"public",**source}, mentions))
    return align(stem, wire(eqs, **extra), p, source=source)


def test_prompt_independent_scalar_only():
    stem = "How many years from 2004 to 2006?"
    params = [dict(vars(m), secret="SECRET", formula="PEER", student="STUDENT")
              for m in mention_ledger(stem)]
    text = py.python_prompt(tagged_stem(stem), params)
    assert "def solve(p0, p1):" in text and "return balance" in text and "2004⟦p0⟧" in text
    assert not any(word in text for word in ("steps", "SECRET", "PEER", "STUDENT"))
    with pytest.raises(ValueError, match="scalar return"):
        program("a=p0+p1; return {'target':a,'steps':[]}")


def test_exact_raw_alias_spans_order_multiplicity_and_terminal_cut():
    p = program("a=p1; b=a; c=b/p0; d=c; out=c+d+p2; answer=out; return answer")
    assert p.expressions == {"c": "p1 / p0", "out": "c + c + p2"}
    assert [o.representative for o in p.origins] == ["p1", "p1", "c", "c", "out", "out"]
    assert p.origins[1].uses == (("a", (3, 6, 3, 7)),)
    assert p.origins[4].edges == ("c", "c", "p2")
    assert p.origins[4].source == "c+d+p2"
    assert p.returned[:2] == ("answer", "out")
    actual = dict(p0=3, p1=2, p2=5)
    trace = p.run(actual)
    assert trace["target"] == Fraction(19, 3)
    assert [s["inputs"] for s in trace["steps"]] == [["p1", "p0"], ["c", "p2"]]
    assert trace["steps"][-1]["is_terminal"] is True
    assert p.probe(actual, "c", 1) == 7  # both aliases observe the cut
    for name in ("a", "b", "d", "out", "answer", "p0"):
        with pytest.raises(ValueError, match="proper ancestor"):
            p.probe(actual, name, 42)
    with pytest.raises(ValueError, match="undefined"):
        p.run(dict(actual, p0=0))
    with pytest.raises(ValueError, match="rational size"):
        p.run(dict(actual, p2=2**256))


@pytest.mark.parametrize("body, reason", [
    ("a=p1; c=p1+p2; return c", "ancestry"),
    ("a=p1; b=a; c=a+p2; return c", "ancestry"),
    ("a=p1/p0; c=p1+p2; return c", "ancestry"),
    ("a=p1; b=a; return b", "no live arithmetic"),
    ("a=b+p0; b=p1; return b", "unbound"),
    ("a=p0+a; return a", "unbound"),
    ("p3=p0+p1; return p3", "reserved"),
    ("a=p1; a=a+p0; return a", "reserved"),
    ("a=p1; b=a+p0; return a", "last assignment"),
    ("a=p0+p1; return a+p2", "scalar return"),
    ("a=p0+p1; return a; b=a+p2", "scalar return"),
    ("a=p0*3; return a", "ungrounded"),
    ("a=p0*2; return a", "ungrounded"),
    ("a=p0//p1; return a", "scalar expression"),
    ("a=p0%p1; return a", "scalar expression"),
    ("a=p0**p1; return a", "scalar expression"),
    ("a=p0 if p1 else p2; return a", "scalar expression"),
    ("a=sum([p0,p1]); return a", "scalar expression"),
    ("a=Fraction(p0,p1); return a", "scalar expression"),
    ("a=p0.numerator; return a", "scalar expression"),
    ("a=[x for x in p0]; return a", "scalar expression"),
    ("a=eval('p0+p1'); return a", "scalar expression"),
    ("import os; a=p0+p1; return a", "straight-line"),
    ("while p0: p1 += p2; return p1", "straight-line"),
    ("a=" + "-"*34 + "p1; return a", "too deep"),
    ("a=p1;" + " "*6200 + "return a", "size limit"),
])
def test_scalar_refusals(body, reason):
    with pytest.raises(ValueError, match=reason):
        program(body)


def test_assignment_cap_bad_time_and_synthetic_terminal(monkeypatch):
    body = "a0=p0; " + "".join(f"a{i}=a{i-1}; " for i in range(1, 32))
    with pytest.raises(ValueError, match="scalar return"):
        program(body+"total=a31+p1; return total")
    p = program("a=p0+p1; result=a; return result")
    ticks = iter([0, 40_000_000])
    monkeypatch.setattr(py, "monotonic_ns", lambda: next(ticks))
    with pytest.raises(ValueError, match="budget exhausted"):
        p.run(dict(p0=1,p1=2,p2=3))


def test_permuted_steps_independent_cuts_and_ambiguous_operands():
    x = program("a=p0+p1; b=p1*p2; y=b-a; return y")
    y = program("b=p1*p2; a=p0+p1; y=b-a; return y")
    values = dict(p0=4,p1=3,p2=8)
    assert x.run(values)["target"] == y.run(values)["target"] == 17
    for target in ("a","b"):
        assert x.probe(values,target,9) == y.probe(values,target,9)


def test_no_alias_or_terminal_credit():
    data = dict(expression="p0+p1", required=["p0","p1"])
    receipt, paths = pair("Given 4 and 6?", "subtotal=p0+p1; answer=subtotal",
                          "a=p0; b=p1; total=a+b; result=total; return result", source=data)
    assert receipt["target"] == "10" and not receipt["shared_decisions"]
    assert all(not p["cuts"] for p in paths)
    assert len(receipt["trace"]) == 1 and receipt["trace"][0]["is_terminal"]


@pytest.mark.parametrize("hole_left,hole_right", [(True,False), (False,True), (True,True)])
def test_uncancelled_poles_against_source_and_peer(hole_left, hole_right):
    def side(hole):
        return "total=(p0+p1)*(p0-p1)/(p0-p1)" if hole else "total=p0+p1"
    with pytest.raises(ValueError, match="pole"):
        pair("Given 6 and 8?", side(hole_left), side(hole_right)+"; return total",
             source=dict(expression="p0+p1", required=["p0","p1"]))


@pytest.mark.parametrize("stem,unit", [("Rate 1/3 of 8?",1), ("Rate 20% of 8?",100)])
def test_endpoints_and_side_condition_holes(stem, unit):
    source=dict(expression="p1*p0",required=["p0","p1"],constants=[unit])
    term=f"y=p1*p0*({unit}-p0)/({unit}-p0)"
    with pytest.raises(ValueError,match="pole"):
        pair(stem,term,term+"; return y",source=source)
    with pytest.raises(ValueError,match="shrinks source domain"):
        pair(stem,"y=p1*p0","y=p0*p1; return y",source=source,constraints=[f"p0 < {unit}"])


def test_independent_dependency_coverage_and_invariance():
    stem = "Given 15 and 8 plus an irrelevant 4?"
    source=dict(expression="p0+p1", required=["p0","p1"])
    for left,right in [("y=p0+p1","y=p0+p1+p2-p2"),("y=p0+p1+p2-p2","y=p0+p1")]:
        with pytest.raises(ValueError,match="occurrence dependency"):
            pair(stem,left,right+"; return y",source=source)
    receipt,_=pair(stem,"y=p0+p1","y=p0+p1; return y",source=source)
    assert receipt["invariant_nonoperands"]==["p2"] and len(receipt["perturbations"])>=3
    with pytest.raises(ValueError, match="source proof"):
        align(stem,wire("y=p0+p1"),program("y=p0+p1; return y"))


def test_590_coherent_occurrences_legal_trials_and_bad_fraction():
    stem=GOOD["590"]["stem"]
    equations="cards=p3/p2; responses=cards/p1; students=responses*100/p0"
    body="gifts=p3/p2; replies=gifts/p1; total=replies/(p0/100); return total"
    receipt, _=pair(stem, equations, body)
    assert receipt["target"]=="50" and receipt["bidirectional_projection"]
    assert {(r["occurrence"],r["inputs"][r["occurrence"]],r["target"])
            for r in receipt["perturbations"]} >= {
                ("p0","25","60"),("p1","1/6","100"),("p2","5","100"),("p3","60","60")}
    assert all(sum(a!=r["inputs"][k] for k,a in receipt["actual_inputs"].items())==1
               and r["target"]==r["python_target"] and r["unique"] for r in receipt["perturbations"])
    ledger=mention_ledger(stem)
    with pytest.raises(ArithmeticError,match="integer domain"):
        pair(stem.replace("1/3","2/3"), equations, body)
    with pytest.raises(ValueError, match="corrupt"):
        tagged_stem(stem,(replace(ledger[0],id="p1"),*ledger[1:]))


PUBLIC = json.loads((manifest.HERE / "fixtures/canary114556.json").read_text())
KIDS = PUBLIC[manifest.key("Pg754")]["stem"]
AFFINE = "kids_2005=p2*kids_2004; kids_2006=p5*kids_2005; kids_2006=p7"
SORTS = dict(kids_2004="integer", kids_2005="integer", kids_2006="integer")
CALC = "later=p7; middle=later/p5; earlier=middle/p2; return earlier"


def test_affine_projection_checked_all_years_and_no_artificial_step():
    receipt, paths = pair(KIDS,AFFINE,CALC,requested="kids_2004",unknowns=SORTS,
                          constraints=["kids_2005 >= 0"])
    assert receipt["witness"]==dict(kids_2004="60",kids_2005="30",kids_2006="20")
    assert receipt["dependencies"]==["p2","p5","p7"] and receipt["target"]=="60"
    assert not receipt["shared_decisions"] and len(paths)==2 and all(not p["cuts"] for p in paths)
    cert=receipt["elimination"]
    assert cert["bidirectional"] and len(cert["left_inverse"])==len(cert["pivots"])==3
    assert cert["original_relations"]==AFFINE.split("; ")
    assert {(r["occurrence"],r["inputs"][r["occurrence"]],r["target"])
            for r in receipt["perturbations"]} >= {
                ("p2","1/3","90"),("p5","1/2","80"),("p7","22","66")}
    values={m.id:Fraction(m.value) for m in mention_ledger(KIDS)}
    system=Equations(wire(AFFINE,requested="kids_2004",unknowns=SORTS),values)
    with pytest.raises(ArithmeticError,match="pivot"):
        system.solve(dict(values,p5=Fraction(0)))
    with pytest.raises(ArithmeticError,match="nonintegral"):
        system.solve(dict(values,p7=Fraction(21)))
    with pytest.raises(ValueError,match="nonunique"):
        system.prove_unique(values,61)


@pytest.mark.parametrize("eqs", [
    "y=x*x; z=p0*y; z=p1", "y=p0/x; z=p0*y; z=p1", "y=x*p0; y=p1",
    "y=x; x=y; z=p1", "y=x*p0; z=p0*y; z=p1; y=p1",
    "y=x*p0; z=p0*y; z=p1; x=p1**p0",
])
def test_reject_nonaffine_under_and_overdetermined(eqs):
    values=dict(p0=Fraction(2),p1=Fraction(4))
    with pytest.raises((ValueError,ArithmeticError)):
        s=Equations(wire(eqs,unknowns=dict(x="rational",y="rational",z="rational"),
                         requested="x"),values)
        s.solve(values)
        s.prove_elimination(tuple(values))


def test_no_overdetermined_shortcut_or_projection_only_pivot():
    # Correct at (6, 2) but not after a one-coordinate variation.
    source=dict(required=["p0","p1"],expression="p0+p1",constants=[2])
    sorts=dict(x="integer")
    with pytest.raises(ValueError,match="symbolic"):
        pair("Given 6 and 2?","x=p0+p1; x=p1*2*2","y=p0+p1; return y",
             source=source,unknowns=sorts)
    with pytest.raises(ValueError,match="pivot"):
        pair("Given 6 and 2?","(p0-p1)*x=(p0-p1)*(p0+p1)","y=p0+p1; return y",
             source=source,unknowns=sorts,requested="x")


def test_typed_structural_leaf_does_not_supply_work():
    stem=PUBLIC[manifest.key("Pg721")]["stem"]
    equations="num_women=1; cost=p1*num_women+p0*p2; result=cost*p3/100"
    body="women=1; children=p0; cost=p1*women+children*p2; tip=cost*p3/100; return tip"
    receipt, paths=pair(stem,equations,body)
    assert receipt["target"]=="24"
    assert all(s["id"] not in ("women","children") for s in receipt["trace"])
    assert not paths[0]["solution_graph"]["steps"][0]["meaningful"]
    assert all(r["primary"]!="num_women" for r in receipt["shared_decisions"])
    with pytest.raises(ValueError,match="precomputed"):
        pair(stem,equations.replace("num_women=1","num_women=1+1"),body)


def test_no_credit_for_symbolically_constant_cut():
    # A cut changes the downstream answer, yet p0/p0 never depends on p0.
    source=dict(required=["p0","p1"],expression="p0+p1")
    eq="one=p0/p0; y=(p0+p1)*one"
    receipt,_=pair("Given 5 and 8?",eq,eq+"; return y",source=source)
    assert not receipt["shared_decisions"]


def test_source_licenses_zero_even_when_actual_is_positive():
    source=dict(expression="p0+p1",required=["p0","p1"],nonnegative=["p1"])
    term="answer=(p0+p1)*p1/p1"
    with pytest.raises(ValueError,match="pole"):
        pair("Cash of 3 and 8?",term,term+"; return answer",source=source)


def test_no_credit_for_domain_holes_or_false_source_coordinate():
    source=dict(expression="p0+p1",required=["p0","p1"])
    with pytest.raises(ValueError,match="unjustified"):
        pair("Given 2 and 4 ignoring 7?", "y=p0+p1", "y=p0+p1; return y",
             source=source,constraints=["p2>0"])


def test_balanced_affine_system_with_linear_combinations():
    values=dict(p0=Fraction(18),p1=Fraction(4))
    system=Equations(wire("a+b=p0; a-b=p1", requested="a",unknowns=dict(a="integer",b="integer")),values)
    assert system.solve(values)==dict(a=11,b=7)
    system.prove_elimination(tuple(values))
    system.prove_unique(values,11)
