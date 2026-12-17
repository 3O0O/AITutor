from copy import deepcopy

import pytest

from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph, compile_pair
from audit.v3_vceg.v3.formal_v3 import solve_graph


def model(mode, variables, constraints, requested, kind="exact", objective=None):
    return dict(reason="Model the stated quantities.", mode=mode,
                variables=[dict(name=n, domain=d, lb=l, ub=u) for n,d,l,u in variables],
                constraints=constraints, objective=dict(kind=kind, expr=objective), requested=requested)


def test_auxiliary_choices_on_an_extremal_blank_trigger_single_side_repair():
    stem = "Choose a subset of the items. What is the maximum value?"
    correct = model("optimize", [("take_1","int",0,1)], [], ["4*take_1"], "maximize", "4*take_1")
    extra = deepcopy(correct)
    extra["requested"].append("take_1")
    packets = {}
    def ask(stage, system, packet):
        packets[stage] = packet
        return extra if stage == "target/primary" else correct
    res = compile_pair(ask, "target", stem)
    assert res["alignment"]["status"] == "VERIFIED"
    assert res["alignment"]["primary_result"]["answers"] == [4]
    assert "one blank" in packets["target/primary/repair_1"]["compiler_feedback"]
    assert packets["target/primary"] == packets["target/independent"]


def test_blank_count_and_indicator_guards_preserve_genuine_multi_answer_tasks():
    stem = "红笔有支，书有本。请分别填空 （ ） （ ）。"
    m = model("equations", [("x","int",None,None),("y","int",None,None)],
              ["x==3+1", "y==3-1"], ["x","y"])
    assert len(_graph(m,stem).requested_slots) == 2
    m["requested"] = ["x"]
    with pytest.raises(ValueError, match="2 asked blanks"):
        _graph(m, stem)
    m = model("equations", [("choice","bool",None,None)],["choice==True"],["choice"])
    with pytest.raises(ValueError, match="auxiliary indicator"):
        _graph(m, "What is the total cost?")
    with pytest.raises(ValueError, match="auxiliary indicator"):
        _graph(m, "An amount is base + tax. Which total is correct?")
    assert _graph(m,"Which Boolean assignment is requested?").requested_slots[0].expression == "choice"


def test_lower_limit_and_missing_aggregate_feedback_are_local_and_actionable():
    stem = "要在规定时间内完成，速度至少是每小时多少千米？"
    exact = model("equations",[("v","real",0,None)],["3*v>=27"],["v"])
    opt = deepcopy(exact)
    opt.update(mode="optimize", objective={"kind":"minimize","expr":"v"})
    invalid = dict(opt, compiler_feedback="compiler echoed its input")
    packets = {}
    def ask(stage, system, packet):
        packets[stage] = packet
        return invalid if stage.endswith("/primary") else exact if stage.endswith("primary/repair_1") else opt
    result = compile_pair(ask,"target",stem)
    assert result["alignment"]["status"] == "VERIFIED"
    assert "extra input-only fields" in packets["target/primary/repair_1"]["compiler_feedback"]
    assert "requires minimize" in packets["target/primary/repair_2"]["compiler_feedback"]
    total = model("equations",[("x","int",None,None),("y","int",None,None)], ["x+y==7"], ["x+y"])
    simple = model("expression",[],[],["3+4"])
    def aggregate(stage, system, packet):
        packets[stage] = packet
        return total if stage == "anchor/independent" else simple
    result = compile_pair(aggregate, "anchor", "Two groups join a third. Find the total number.")
    assert result["alignment"]["status"] == "VERIFIED"
    assert "replace unresolved individual components" in packets["anchor/independent/repair_1"]["compiler_feedback"]


def test_unobserved_integer_split_projects_to_its_exact_feasible_aggregate():
    m = model("equations", [("p","int",2,8),("q","int",3,10),("total","int",0,None)],
              ["p>=2", "q<=10", "p+q==13", "total==2*p+2*q+1"], ["total"])
    g = _graph(m, "Find the total amount.")
    aggregate, = (s for s in g.symbols if s.name != "total")
    assert (aggregate.lower, aggregate.upper) == (5, 18)
    assert solve_graph(g).answers == (27,)
    m["constraints"][2] = "p+q==4"
    assert solve_graph(_graph(m, "Find the total amount.")).status == "INFEASIBLE"
    m["constraints"][2] = "p+q==13"
    m["requested"] = ["p"]
    assert "underconstrained" in solve_graph(_graph(m, "Find the first amount.")).reason
