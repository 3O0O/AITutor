"""Adversarial public-only tests for the new route, including both-wrong projections."""
from dataclasses import replace
from fractions import Fraction
import json
from types import SimpleNamespace

import pytest

from .fixtures.controlled_replay import historical_controlled

from . import manifest
from .cross_paradigm_align import Equations,align
from .open_domain_v3 import compile_open
from .open_domain_screen import pilot_screen, route, screen, stem_numbers_with_spans
from .open_python_wire import v3_compile_python as compile_python
from .port import LocalTransport
from .roundtrip_v3 import JUDGMENTS, audit
from .test_open_pilot import Case, EngineDouble, GENERAL, MATH, python_reply
from .test_specification import BAD, GOOD, SOLVERS, graph, problem
from .wave11_alignment import compile_math_pair


def example(stem,equations,back="What is the total number of marbles?",entity="marbles",unit="items",
            role="total",python=None):
    params=stem_numbers_with_spans(stem)
    return Case("", " ".join(p["value"] for p in params),0,entity,unit,role,"Proposed relations",
                equations,python or equations,back)


def run_case(stem,case):
    prompts=[]
    tr=LocalTransport(EngineDouble(GENERAL,case,prompts))
    tr.math_engine=EngineDouble(MATH,case,prompts)
    return compile_open(stem,tr),prompts


def lower(case):
    return dict(equations=case.equations.split("; "),constraints=[],
                requested=case.equations.split("; ")[-1].split()[0],
                target_unit=case.unit,target_entity=case.entity,target_role=case.role)


def program(case):
    return compile_python(python_reply(case),tuple("p"+str(i) for i in range(len(case.params.split()))))


@pytest.mark.parametrize("stem,cause",[
    ("", "empty_stem"),(" \n", "empty_stem"),("看下图，算一算。","missing_media"),
    ("See the figure below for its width.", "missing_media"),
    ("How many items are shown in the table?", "missing_media"),
    ("Refer to the attached image.", "missing_media"),
    ("The chart shows sales by day.", "missing_media"),
    ("有余数，余数是0。", "violates_positive_remainder")])
def test_input_only_rejects(stem,cause):
    assert route(stem)["reason"]==cause
    if cause=="missing_media":
        assert route(stem,media_available=True)["eligible"]


def test_no_closed_template_or_magnitude_gate():
    for text in ("How much does this table cost?", "小艺用6支蓝笔和8支红笔装了2盒，平均每盒几支？",
                 "The parade was three quarters over when the band arrived. How much was left?",
                 "Each figure skater has two pairs of skates. How many for all the teams?"):
        assert route(text)["route"]=="open_domain"
    assert screen("在有余数的除法中，商是（ ），余数是（ ）。")["obligations"]==["r > 0"]
    stem="Four marbles are shared. Write the quotient ___ and remainder ___."
    assert screen(stem)["arity"]==2
    result,_=run_case(stem,example(stem,"total = p0 * 2"))
    assert result["alignment"]["cause"]=="wrong_projection"
    assert "arity" in result["alignment"]["diagnostic"]


def test_actual_128_dispatch_reaches_blind_generation(monkeypatch):
    data=manifest.dialogues(manifest.HERE.parents[4]/"third_party/MathTutorBench/datasets")
    calls=[]
    class Probe(EngineDouble):
        def generate(self,prompts,*args,**kwargs):
            calls.append(json.loads(prompts[0])["messages"][1]["content"])
            raise ValueError("deliberately stopped at first generation")
    for row in manifest.load_manifest()["rows"]:
        stem=data[row["key"]]["problem"]
        tr=LocalTransport(Probe(GENERAL,None,[]))
        out=compile_math_pair(None,"target",stem,open_transport=tr)
        assert out["request_contract"]["family"]=="open_domain"
        assert out["alignment"]["diagnostic"]=="deliberately stopped at first generation"
        assert json.loads(calls[-1].split("Public data:\n")[-1])["problem"]==stem
    assert len(calls)==128 and pilot_screen()["counts"]=={"open_domain":128}


# Algebraically solve the archived bad systems for the wrong quantity. A
# second mock independently returns the SAME wrong projection, and the
# model-based role judge deliberately votes true on all six checks.
WRONG = {
    "194":("katrina = p3 / p2; amanda = p1 * katrina - p0",22,"marbles","items","inventory",
           "How many marbles does Amanda have?"),
    "31":("required_cash = p0 - p3; cards = required_cash / (p1 * (1 - p2))",50,"cards","items","initial",
          "How many cards did he start with?"),
    "653":("area = p0 * p1; swath_area = p2 * p1; swaths = area / swath_area; total_length = swaths * p1",
           6600,"plot","feet","length","How many feet does Bob till across the plot?"),
    "838":("fish = p1 / (p0 / 100)",60,"goldfish","fish","total","How many goldfish are in the pond in total?"),
    "903":("volume = p1 * p2; remaining_coffee = volume * (1 - p0 / 100) * p1",100,
           "coffee","ounces","remaining","How many ounces of coffee remained after shrinking?")
}
WRONG["226"]=WRONG["194"]


@pytest.mark.parametrize("row",sorted(WRONG))
def test_correlated_wrong_models_vetoed_by_open_audit(row, historical_controlled):
    stem=BAD[row]["stem"]
    eq,bad,entity,unit,role,back=WRONG[row]
    case=example(stem,eq,back,entity,unit,role)
    values={p["id"]:Fraction(p["value"]) for p in stem_numbers_with_spans(stem)}
    system=Equations(lower(case),values)
    assert system.solve(values)[system.output]==bad==program(case).run(values)["target"]
    out,prompts=run_case(stem,case)
    assert out["alignment"]["status"]=="REFUTED" and out["f3_status"]=="reject",out
    assert "F3:" in out["alignment"]["diagnostic"]
    blind,=[json.loads(body) for stage,_,_,body in prompts if stage=="OPEN_BACK"]
    assert blind=={"equations":eq.split("; "),"requested":system.output}
    assert stem not in json.dumps(blind)
    # Preserve exact, unmodified archived graphs on the controlled route.
    for side in ("primary","independent"):
        bad_graph=graph(BAD[row][side])
        denied=compile_math_pair(lambda *_:bad_graph,"target",stem,open_transport=object())
        assert denied["alignment"]["status"]!="VERIFIED"


@pytest.mark.parametrize("index,case,cause",[(18,23,"domain"),(14,19,"unsupported_constraint")])
def test_public_lt_denials_survive_dispatch(index,case,cause):
    stem=problem(index)
    original=graph(SOLVERS[case]["primary"])
    assert stem==original.stem and route(stem)["route"]=="controlled"
    denied=compile_math_pair(lambda *_:original,"target",stem,open_transport=object())
    assert denied["alignment"]["cause"]==cause


def test_occurrence_sensitive_card_value_and_currency():
    stem=GOOD["590"]["stem"]
    params=stem_numbers_with_spans(stem)
    assert [p["text"] for p in params]==["30%","1/3","10","50"]
    assert [p["kind"] for p in params]==["percentage","fraction","currency","currency"]
    assert all(stem[slice(*p["span"])]==p["text"] and p["id"]==f"p{i}" for i,p in enumerate(params))
    case=example(stem,"gift_cards = p3 / p2; responses = gift_cards / p1; students = responses * 100 / p0",
                 "How many students were in the class?","students","students","total")
    receipt,_=align(stem,lower(case),program(case))
    assert receipt["target"]=="50"
    assert len(receipt["parameter_domain"])==4 and receipt["actual_unique"]
    assert set(p["occurrence"] for p in receipt["perturbations"])=={"p0","p1","p2","p3"}
    for trial in receipt["perturbations"]:
        assert [k for k,x in trial["inputs"].items() if receipt["actual_inputs"][k]!=x]==[trial["occurrence"]]
        assert trial["target"]==trial["python_target"]!="50"


@pytest.mark.parametrize("equations",[
    "target = 100", "target = False", "target = p0 - p0 + 1",
    "target = p0 / p0", "target = p0 + p1 # untrusted commentary",
    "target = bogus + p0", "target = p0 ** 999", "copy = p0 * p1; target = p1 + 1"])
def test_tautologies_unbound_unused_and_nonformal_text_rejected(equations):
    stem="A team has 8 red marbles and 4 blue marbles. How many marbles are there in total?"
    result,_=run_case(stem,example(stem,equations))
    assert result["alignment"]["status"]!="VERIFIED"


def test_empty_infeasible_singleton_and_pole_fail_closed():
    stem="She put 6 marbles with 8 more. How many marbles in total?"
    c=example(stem,"total = p0 + p1")
    with pytest.raises(ValueError,match="empty"):
        align("No digits here",lower(c),program(c))
    for clause in ("p0 < 0","p0 < 7","False"):
        invalid=dict(lower(c),constraints=[clause,"p0 > 5","p1 > 7","p1 < 9"])
        with pytest.raises((ValueError,ArithmeticError)):
            align(stem,invalid,program(c))
    # A cancelled factor creates a hole not hit by any selected perturbation.
    pole=replace(c,python="total = (p0 + p1) * (p0 - p1) / (p0 - p1)")
    with pytest.raises(ValueError,match="pole"):
        align(stem,lower(c),program(pole))


def test_judge_veto_and_added_comparison():
    stem="Ana has 4 red marbles and 7 blue marbles. How many red marbles does Ana have?"
    c=example(stem,"reds = p0 + p1","How many red marbles does Ana have?")
    yes=dict.fromkeys(JUDGMENTS,True)
    for field in yes:
        with pytest.raises(ValueError,match="evaluator"):
            audit(stem,lower(c),c.back,dict(yes,**{field:False}))
    for bad in ("How many blue marbles does Ana have?", "How many more red marbles does Sam have than Ana?",
                "How many marbles does Ana have in total?", "How many red marbles? How many blue?"):
        with pytest.raises(ValueError,match="F3"):
            audit(stem,lower(c),bad,yes)


def test_counterfactual_numeric_parity_never_implies_role_parity():
    stem="There were 12 fish, and 50% swam away. How many fish remained?"
    case=example(stem,"departed = p0 * p1 / 100; remaining = p0 - departed",
                 "How many fish remained?","fish","fish","remaining",python="gone = p0 * p1 / 100")
    with pytest.raises(ValueError,match="perturbed"):
        align(stem,lower(case),program(case))


def test_word_fraction_and_signed_occurrences():
    stem="Two-thirds of eighteen, four-fifths of $3,000 and −12."
    params=stem_numbers_with_spans(stem)
    assert [p["value"] for p in params]==["2/3","18","4/5","3000","-12"]
    assert all(stem[slice(*p["span"])]==p["text"] for p in params)


@pytest.fixture(autouse=True)
def archived_open_policy(monkeypatch):
    # Preserve the v2/v3 prompt, trace-return and two-field reverse packet assertions.
    from . import open_domain, open_domain_v3
    monkeypatch.setattr(open_domain, 'compile_open', open_domain_v3.compile_open)
