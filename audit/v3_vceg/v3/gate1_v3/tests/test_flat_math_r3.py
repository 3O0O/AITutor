"""Live wire contracts with generated small public problems and no network."""
from copy import deepcopy

import pytest

from audit.v3_vceg.v3.formal_v3.sandbox_solver import solve_graph
from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph, compile_pair


def model(mode, variables, constraints, requested, kind="exact", obj=None):
    return {"reason":"Model stated quantities and preserve request order.",
            "mode":mode, "variables":[{"name":n,"domain":d,"lb":l,"ub":u} for n,d,l,u in variables],
            "constraints":constraints,"objective":{"kind":kind,"expr":obj},"requested":requested}


def test_equations_preserve_order_and_math_is_independent_of_pedagogy():
    m=model("equations",[("r","pos_int",None,None),("s","nonneg_int",None,None)],
            ["r+s==10","3*r + 2*s==24"],["s","r"])
    g=_graph(m,"There are ten objects. How many of each?",False)
    assert not g.solution.steps and not g.solution.requested_outputs
    assert solve_graph(g).answers==(6,4)
    assert [s.role for s in g.requested_slots]==["blank_1","blank_2"]


def test_exact_expression_rationals_nonlinear_and_unconstrained_slots():
    m=model("expression",[],[],["(5+7)/8","(3+1)**2"])
    assert solve_graph(_graph(m,"Evaluate both expressions.")).answers==("3/2",16)
    m=model("equations",[("x","real",0,None)],["x*x==9"],["x"])
    assert solve_graph(_graph(m,"Find its nonnegative root.")).answers==(3,)
    m["variables"][0]["lb"]=None
    assert "underconstrained" in solve_graph(_graph(m,"Find its root.")).reason


def test_optimize_overlap_includes_attaining_witness_and_strict_bound():
    vs=[(name,"nonneg_int",None,None) for name in ["both","first_only","second_only","neither"]]
    m=model("optimize",vs,["both+first_only==11","both+second_only==8",
                   "both+first_only+second_only+neither==16"],["both"],"maximize","both")
    g=_graph(m,"Find the maximum overlap.")
    res=solve_graph(g)
    assert res.status=="VERIFIED" and res.answers==(8,)
    assert res.witness=={"both":8,"first_only":3,"second_only":0,"neither":5}
    assert res.certificate["strictly_better"]=="UNSAT" and res.certificate["graph_sha256"]==g.sha256


def test_bool_subset_optimize_uses_checked_boolean_indicator_arithmetic():
    vs=[("b2","bool",0,1),("b3","bool",None,None),("b5","bool",None,None)]
    obj="(1+b2)*(1+2*b3)*(1+4*b5)"
    m=model("optimize",vs,["2*b2+3*b3+5*b5==5"],[obj],"maximize",obj)
    res=solve_graph(_graph(m,"Find the maximum product."))
    assert res.status=="VERIFIED" and res.answers==(6,) and res.witness=={"b2":True,"b3":True,"b5":False}
    assert res.certificate["strictly_better"]=="UNSAT"
    m["variables"][0]["ub"]=0
    assert solve_graph(_graph(m,"Find the maximum product.")).answers==(5,)


def test_integral_real_and_unattained_optimization():
    m=model("optimize",[("v","real",None,None)],["4*(v-7)>=10"],["v"],"minimize","v")
    r=solve_graph(_graph(m,"Find the minimum speed."))
    assert r.answers==("19/2",) and r.witness=={"v":"19/2"} and r.certificate["strictly_better"]=="UNSAT"
    m["constraints"]=["4*(v-7)>10"]
    assert solve_graph(_graph(m,"Find the minimum speed.")).status=="UNKNOWN"


def test_count_tuples_preserves_multiplicity_and_recovers_proved_finite_bounds():
    vs=[("a","pos_int",None,None),("b","pos_int",None,None),("c","pos_int",None,None)]
    m=model("count_tuples",vs,["a+b+c==7","a>=b","b>=c"],["count"],"count")
    r=solve_graph(_graph(m,"Count the distinct decompositions."))
    assert r.answers==(4,) and r.certificate["proof"]=="exhaustion"
    m["constraints"]=["a+b+c==7"]
    assert solve_graph(_graph(m,"Count the labelled decompositions.")).answers==(15,)


def test_blind_single_side_diagnostics_repair_never_includes_peer_or_private_reason():
    valid=model("equations",[("v","real",None,None)],["v*2==14"],["v"])
    primary=deepcopy(valid);primary["reason"]="primary-private-marker"
    primary["constraints"]=["v + ** 2==4"]
    undetermined=deepcopy(valid);undetermined["constraints"]=["v>=0"]
    calls=[]
    def ask(stage,system,packet):
        calls.append((stage,system,packet))
        if stage=="target/primary":
            return primary
        if stage=="target/primary/repair_1":
            return undetermined
        return valid
    result=compile_pair(ask,"target","Find the value of v.")
    assert result["alignment"]["status"]=="VERIFIED"
    assert [c[0] for c in calls]==["target/primary","target/primary/repair_1","target/primary/repair_2","target/independent"]
    assert "SyntaxError" in calls[1][2]["compiler_feedback"] and "underconstrained" in calls[2][2]["compiler_feedback"]
    assert calls[0][2]==calls[-1][2] and "primary-private-marker" not in str(calls)
    assert calls[0][1]!=calls[-1][1] and all("Return one JSON object." in p for _,p,_ in calls)


def test_general_coordinate_bijection_is_proved_and_changed_feasible_set_fails():
    left=model("optimize",[("left","int",0,5),("right","int",0,5)],
               ["left+right<=5"],["left"],"maximize","left")
    right=model("optimize",[("b","int",0,5),("a","int",0,5)],
                ["a+b<=5"],["a"],"maximize","a")
    def run():
        return compile_pair(lambda stage,*args: left if "primary" in stage else right,"target","Find the maximum.")
    ok=run()["alignment"]
    assert ok["status"]=="VERIFIED" and ok["primary_result"]["witness"]["left"]==5
    right["constraints"].append("b<=4")
    bad=run()["alignment"]
    assert bad["primary_result"]["answers"]==bad["independent_result"]["answers"]==[5] and bad["status"]!="VERIFIED"


def test_malformed_pedagogical_wire_and_ambiguous_count_rejected():
    m=model("count_tuples",[("a","int",0,6),("b","int",0,2)],[],["a"],"count")
    with pytest.raises(ValueError,match="full assignments"):
        _graph(m,"Count tuples.")
    m["solution"]={"steps":[]}
    with pytest.raises(ValueError,match="exactly"):
        _graph(m,"Count tuples.")


def test_math_only_auxiliary_definition_preserves_full_feasible_relation_and_bounds():
    base=model("optimize",[("x","int",0,7)],["x>=1"],["x"],"minimize","x")
    aux=model("optimize",[("x","int",0,7),("sub","int",2,None)],["sub==x+1"],["x"],"minimize","x")
    def compare():
        return compile_pair(lambda stage,*a:base if "primary" in stage else aux,"target","Find the minimum.")
    res=compare()
    assert res["alignment"]["status"]=="VERIFIED" and res["primary"]["solution"]["steps"]==[]
    assert res["alignment"]["coordinate_proof"]["independent_definitions"][0]["retained_bounds"]
    aux["variables"][-1]["ub"]=6
    res=compare()["alignment"]
    assert res["primary_result"]["answers"]==res["independent_result"]["answers"]==[1] and res["status"]!="VERIFIED"


def test_cannot_assert_a_precomputed_answer_as_a_singleton():
    m=model("equations",[("coins","nonneg_int",None,None)],["coins==91"],["coins"])
    with pytest.raises(ValueError,match="uncited result"):
        _graph(m,"Count coins in 7 bags of 13.")
    assert solve_graph(_graph(m,"A bag contains exactly 91 coins. How many coins are there?")).answers==(91,)


def test_sum_equations_can_eliminate_disjoint_auxiliaries_with_witness_kept():
    four=model("optimize",[(n,"nonneg_int",None,None) for n in ("both","a","b","o")],
            ["both+a==11","both+b==8","a+b+both+o==16"],["both"],"maximize","both")
    one=model("optimize",[("intersection","int",3,8)],[],["intersection"],"maximize","intersection")
    r=compile_pair(lambda stage,*a:four if "primary" in stage else one,"target","Find maximum overlap.")
    assert r["alignment"]["status"]=="VERIFIED",r["alignment"]
    assert r["alignment"]["primary_result"]["witness"]=={"both":8,"a":3,"b":0,"o":5}


def test_anonymous_unordered_tuple_can_reverse_representation_but_not_drop_order():
    vs=[("part_1","pos_int",1,6),("part_2","pos_int",1,6)]
    a=model("count_tuples",vs,["part_1+part_2==7","part_1<=part_2"],["count"],"count")
    b=deepcopy(a);b["constraints"][-1]="part_1>=part_2"
    def run(stem):
        return compile_pair(lambda stage,*args:a if "primary" in stage else b,"target",stem)["alignment"]["status"]
    assert run("Count unordered decompositions.")=="VERIFIED"
    assert run("Count the labelled outcomes.")!="VERIFIED"
    b["constraints"].pop()
    assert run("Count unordered decompositions.")=="REFUTED"


def test_closed_source_operand_identity_accepts_distribution_and_rejects_coincidence():
    good=model("expression",[],[],["6*(4+7)"])
    assert solve_graph(_graph(good,"计算：$$6\\times4+6\\times7=$$.")).answers==(66,)
    wrong=model("expression",[],[],["2*6"])
    with pytest.raises(ValueError,match="public operands"):
        _graph(wrong,"Evaluate 3*4.")


def test_exact_slot_domains_and_public_parameter_relation_can_disagree_at_equal_answers():
    a=model("equations",[("v","real",None,None)],["2*v==10"],["v"])
    b=model("equations",[("u","int",None,None)],["2*u==10"],["u"])
    def align():
        return compile_pair(lambda s,*args:a if "primary" in s else b,"target",
                            "The public magnitudes are 2, 3, 10 and 15. Determine the requested rate.")["alignment"]
    assert align()["status"]=="REFUTED"
    b["variables"][0]["domain"]="real"
    b["constraints"]=["u==10/2"]
    assert align()["status"]=="VERIFIED"
    b["constraints"]=["3*u==15"]
    r=align()
    assert r["status"]=="REFUTED" and r["primary_result"]["answers"]==r["independent_result"]["answers"]==[5]
