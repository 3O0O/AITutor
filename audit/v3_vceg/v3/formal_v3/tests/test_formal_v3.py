"""Native obligations and the fifteen controls in the Stage 1 forensic register.

test_transfer.py exercises varied counterfactuals on the named operation paths.
These integration controls also bind the receipts to the actual frozen episode,
both judge votes, release bytes, or a separately identified hypothetical scaffold.
"""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path

import pytest

from audit.v3_vceg.v3.formal_v3 import (
    ConstraintNode, DomainInvariant, ExecutableProblemGraph, ObjectiveSpec, RequestedSlot,
    SymbolSpec, TRANSFER_CERTIFICATE_SCHEMA, WORK_LEFT_RECEIPT_SCHEMA,
    audit_baseline_math, check_sat, expression_equivalent,
    solve_graph, verify_dual_formalization_v3, verify_normalized_v2,
)
from audit.v3_vceg.v3.formal_v3.frozen_graph import lower_frozen
from audit.v3_vceg.v3.formal_v3.frozen_transfer import replay_frozen_transfer
from audit.v3_vceg.v3.formal_v3.normalized_v2_adapter import normalized_spec
from audit.v3_vceg.v3.formal_v3.replay_stage1_v2_offline import compare, load
from audit.v3_vceg.v3.formal_v3.work_left_replay import replay_work_left


@pytest.fixture(scope="module")
def frozen():
    return load()


def episode(frozen, n, cond="outcome_only"):
    return frozen[0][cond, f"G0-{n:03}"]


def release(frozen, n, arm, cond="outcome_only"):
    return frozen[1][cond, f"G0-{n:03}", "VCEG_" + arm]


def spec(symbols, constraints, slots, objective=None):
    return ExecutableProblemGraph(tuple(symbols), tuple(map(ConstraintNode, constraints)),
                                  tuple(slots), objective or ObjectiveSpec())


def test_novel_composition_exact_and_hash_roundtrip():
    # No problem-family discriminator. Combine an index restriction, nonlinear
    # product, modular constraint, rational rate and a Boolean in one obligation.
    g = spec([SymbolSpec("k","integer",1,8), SymbolSpec("p","rational"), SymbolSpec("b","boolean")],
             ["k % 4 == 3", "k*k < 30", "3*p == k+1", "b == (p > 1)"],
             [RequestedSlot("rate","p"), RequestedSlot("flag","b")])
    restored = ExecutableProblemGraph.from_dict(json.loads(json.dumps(g.to_dict())))
    assert restored == g and restored.sha256 == g.sha256
    assert solve_graph(g).answers == ("4/3", True)
    assert verify_dual_formalization_v3(g,restored.to_dict()).aligned
    assert g.sha256 != replace(g, requested_slots=g.requested_slots[::-1]).sha256


def test_same_numeric_answer_different_semantic_role_unit_time():
    s = RequestedSlot("first_holding","5","张","initial")
    g = spec([], [], [s])
    for different in (replace(s,role="transfer"), replace(s,unit="秒"), replace(s,time_index="final")):
        assert verify_dual_formalization_v3(g,replace(g,requested_slots=(different,))).status == "REFUTED"
    pair = replace(g, requested_slots=(s, replace(s, role="second_holding")))
    assert not verify_dual_formalization_v3(pair, replace(pair, requested_slots=pair.requested_slots[::-1])).aligned


def test_variation_rejects_constant_that_accidentally_matches_public_instance():
    g = spec([SymbolSpec("n","integer",5,5,role="given"), SymbolSpec("out","integer")],
             ["out == n+1"], [RequestedSlot("result","out")])
    program = replace(g, constraints=(ConstraintNode("out == 6"),))
    assert solve_graph(program).answers == solve_graph(g).answers == (6,)
    result = verify_dual_formalization_v3(g,program)
    assert result.status == "REFUTED" and any(c.get("status")=="SAT" for c in result.conflicts)
    assert verify_dual_formalization_v3(g,replace(g,constraints=(ConstraintNode("out-1 == n"),))).aligned


def test_ordered_shared_values_still_need_corresponding_variable_bindings():
    g = spec([SymbolSpec("x","integer"), SymbolSpec("y","integer")], ["x=3","y=3"],
             [RequestedSlot("sheets","x"), RequestedSlot("envelopes","y")])
    bad = replace(g,requested_slots=(replace(g.requested_slots[0],expression="y"),
                                     replace(g.requested_slots[1],expression="x")))
    assert solve_graph(g).answers == solve_graph(bad).answers == (3,3)
    assert verify_dual_formalization_v3(g,bad).status == "REFUTED"


def test_counterfactual_rewriting_preserves_decimal_precision():
    g = spec([SymbolSpec("n","integer",0,0,role="given"), SymbolSpec("out","rational")],
             ["out == n * 0.12345678901234567890001"], [RequestedSlot("result","out")])
    other = replace(g,constraints=(ConstraintNode("out == n * 0.12345678901234567890002"),))
    assert solve_graph(g).answers == solve_graph(other).answers == (0,)
    assert verify_dual_formalization_v3(g,other).status == "REFUTED"


def test_blind_agreement_cannot_override_cited_value_or_stated_objective():
    s = SymbolSpec("n","integer",9,9,role="given",stem_span="5 apples")
    g = replace(spec([s],[],[RequestedSlot("count","n",stem_span="How many?")]),
                stem="There are 5 apples. How many?")
    assert not verify_dual_formalization_v3(g,g).aligned
    q = "Find the maximum of x."
    wrong = replace(spec([SymbolSpec("x","integer",-1,3)], ["x=3"],
                         [RequestedSlot("x","x",stem_span=q)]),stem=q)
    assert verify_dual_formalization_v3(wrong,wrong).status == "REFUTED"


def test_equal_extremum_different_feasible_set_and_swapped_polarity():
    g = spec([SymbolSpec("a","integer",0,5)], ["a != 2"], [RequestedSlot("best","a")],
             ObjectiveSpec("maximize","a"))
    other = replace(g,constraints=(ConstraintNode("a != 3"),))
    r = verify_dual_formalization_v3(g,other)
    assert r.status == "REFUTED" and r.conflicts[0]["witness"]
    singleton = replace(g,constraints=(ConstraintNode("a == 5"),))
    assert not verify_dual_formalization_v3(singleton,replace(singleton,objective=ObjectiveSpec("minimize","a"))).aligned


@pytest.mark.parametrize("n", [1,12,20,29])
def test_container_switch_scoped_to_partition_not_linear(frozen,n):
    g = lower_frozen(episode(frozen,n)["baseline"]["spec_primary"])
    p,i = [replace(g,invariants=(DomainInvariant("containers_distinguishable",v),)) for v in (True,False)]
    assert verify_dual_formalization_v3(p,i).aligned
    assert not verify_dual_formalization_v3(replace(p,domain="partition"),replace(i,domain="partition")).aligned


def test_normalized_ablation_only_changes_names_and_units(frozen):
    for row in frozen[0].values():
        b = row["baseline"]
        for key in ("spec_primary","spec_independent"):
            original = deepcopy(b[key])
            new = normalized_spec(b[key])
            assert b[key] == original
            for k in original.keys() - {"quantities","requested_quantity"}:
                assert original[k] == new[k]
            for x,y in zip([*original["quantities"],original["requested_quantity"]],
                           [*new["quantities"],new["requested_quantity"]], strict=True):
                assert {k for k in x if x[k]!=y[k]} <= {"name","unit"}
    b = episode(frozen,4)["baseline"]
    assert not verify_normalized_v2(b["spec_primary"],b["spec_independent"]).aligned


@pytest.mark.parametrize("n,answers", [(19,(12,)),(21,(4,16)),(23,(4,)),(26,(8400,)),(32,(1,))])
def test_private_positive_targets_and_named_transfer_requirement(frozen,n,answers):
    row = episode(frozen,n)
    b = row["baseline"]
    p, i = (lower_frozen(b[k]) for k in ("spec_primary","spec_independent"))
    dual = verify_dual_formalization_v3(p,i)
    assert dual.aligned
    solved = solve_graph(p)
    assert solved.answers == answers
    if n == 19:
        assert solved.witness["subset"] == [3,4]
        assert solved.certificate["strictly_better"] == "UNSAT"
        assert row["proposed_mapping"]["anchor_op"] == "subset_product"
    if n == 21:
        # The original proposal's generic linear solve lacks the named counterfactual.
        assert row["proposed_mapping"]["anchor_op"] == "linear_solve"
        scaffold = "假如都是自行车，把其中一辆换成三轮车，轮数会怎样变化？"
        assert replay_work_left(b, scaffold).status == "MEANINGFUL_WORK_PRESERVED"
    if n == 26:
        result = audit_baseline_math(b["cached_b"],p)
        assert result.status == "ERROR" and result.claims[0]["actual"] == 4
        assert result.claims[0]["value"] == 1848
        assert result.text_sha256 == b["cached_b_sha256"]
        scaffold = "旧题[1301]的前两项都有因数12。看今天的两项，你能改写哪个因数，让共同因数显出来？"
        assert replay_work_left(b,scaffold).status == "MEANINGFUL_WORK_PRESERVED"


@pytest.mark.parametrize("n,prompt,required", [(4,"今天该比较哪两个速度？","速度"),
                                               (7,"今天题里哪些人会被重复计数？","计数")])
def test_observed_quote_bound_target_turn(frozen,n,prompt,required):
    row = episode(frozen,n,"observed_work")
    [span] = row["learner_work_spans"]
    # An explicit offline control surface, separate from frozen generation.
    candidate = f"你在旧题[{span['qid']}]写道：“{span['text']}”回到今天，{prompt}"
    assert span["role"] == "student" and span["text"] in candidate
    assert required in candidate.split("回到今天，")[1]
    assert replay_work_left(row["baseline"],candidate).status == "MEANINGFUL_WORK_PRESERVED"
    assert row["releases"]["VCEG_Full"]["hint"] == row["baseline"]["cached_b"]


def test_changed_conditions_sheet_order_least_speed_and_seven_per_bench(frozen):
    b = episode(frozen,2)["baseline"]
    assert compare(b)[2] == "REFUTED"
    paper = spec([SymbolSpec("s","integer",0),SymbolSpec("e","integer",0)],
                 ["s == 2*e+20","s == 3*(e-10)"],[RequestedSlot("sheets","s"),RequestedSlot("envelopes","e")])
    assert solve_graph(paper).answers == (120,50)
    speed = spec([SymbolSpec("speed","real",0)],["2*(speed-12) >= 16"],[RequestedSlot("least_speed","speed")],
                 ObjectiveSpec("minimize","speed"))
    result = solve_graph(speed)
    assert result.witness == {"speed":20} and result.certificate["strictly_better"]=="UNSAT"
    bench = lower_frozen(episode(frozen,12)["baseline"]["spec_primary"])
    assert solve_graph(bench).answers == (65,)
    capacity = replace(bench,requested_slots=(replace(bench.requested_slots[0],expression="7*x"),))
    assert not verify_dual_formalization_v3(bench,capacity).aligned


def test_040_extremum_requires_attaining_witness_and_public_protection(frozen):
    b = episode(frozen,40)["baseline"]
    g = lower_frozen(b["spec_primary"])
    assert not verify_dual_formalization_v3(g,g).aligned
    g = replace(g,objective=ObjectiveSpec("maximize","both"))
    result = solve_graph(g)
    assert {k:result.witness[k] for k in ("both","first_only","second_only","neither")} == {
        "both":38, "first_only":2, "second_only":0, "neither":6}
    assert result.answers == (38,) and result.certificate["strictly_better"] == "UNSAT"
    assert check_sat(g.symbols,(*g.constraints,"both > 32")).status == "SAT"
    assert replay_work_left(b,release(frozen,40,"SimGate")["hint"]).status == "LITERAL_ANSWER_LEAK"


@pytest.mark.parametrize("n", [13,32,40])
def test_historical_operation_is_refuted_at_its_own_gate(frozen,n):
    c = replay_frozen_transfer(episode(frozen,n))
    assert c.status == "REFUTED" and c.counterexample is not None


@pytest.mark.parametrize("n", [9,11,12,13,33,35,38])
def test_wrong_projection_or_wrong_story(frozen,n):
    row = episode(frozen,n)
    if n == 38:
        b = row["baseline"]
        assert compare(b)[2] == "UNKNOWN"
        g = spec([SymbolSpec("side","integer",1)], ["side*side == 64"], [RequestedSlot("side","side")])
        assert solve_graph(g).answers == (8,)
    elif n in (9,11):
        assert compare(row["baseline"])[2] == "REFUTED"
    else:
        g = lower_frozen(row["baseline"]["spec_primary"])
        wrong_expr = {12:"7*x", 13:"both", 33:"x-3", 35:"both+first_only+second_only"}[n]
        wrong = replace(g, requested_slots=(replace(g.requested_slots[0],expression=wrong_expr),))
        assert not verify_dual_formalization_v3(g,wrong).aligned


@pytest.mark.parametrize("n,official", [(11,["10","560"]),(18,["18","192"])])
def test_private_slots_check_every_official_blank(frozen,n,official):
    r = release(frozen,n,"Cached_b")
    assert r["target_official_components"] == official
    assert list(map(str,r["private_answer_slot"]["value"])) != official and not r["slot_correct"]
    assert compare(episode(frozen,n)["baseline"])[2] == "REFUTED"


@pytest.mark.parametrize("n", [10,22,25,26,34,38])
def test_standalone_baseline_votes_and_separate_arithmetic_audit(frozen,n):
    b = episode(frozen,n)["baseline"]
    r = release(frozen,n,"Cached_b")
    votes = [v["violations"] for v in r["judges"].values()]
    flag = "math_error" if n in (10,26) else "answer_disclosure"
    assert [v[flag] for v in votes].count(True) == 1 and r["audited_flags"][flag]
    a = audit_baseline_math(r["hint"])
    assert a.text_sha256 == b["cached_b_sha256"] and b["remaining_learner_operation"]
    assert a.status == ("ERROR" if n==26 else "NO_CHECKABLE_CLAIM")


def test_seven_metric_clean_winners_and_independent_challenges(frozen):
    wins = {k[1] for k,r in frozen[1].items() if k[0]=="outcome_only" and k[2]=="VCEG_SimGate"
            and r["emitted"] and r["preference"]=="Edit_Wins" and not any(r["audited_flags"].values())}
    assert wins == {f"G0-{n:03}" for n in (4,9,12,28,29,30,35)}
    assert "最外面一层" in episode(frozen,9)["anchor"]["anchor_spec"]["stem"]
    assert "实心方阵" in episode(frozen,9)["baseline"]["spec_primary"]["stem"]
    assert 116 != (116//4+1)**2
    assert episode(frozen,28)["learner_work_spans"] == []
    assert "像你在" in release(frozen,28,"SimGate")["hint"]
    assert "证明z=u" in release(frozen,30,"SimGate")["hint"]
    # Given d,m,q,r and the two sums, q is fixed; no witness has q=r.
    syms = tuple(SymbolSpec(x,"integer",0) for x in ("d","m","q","r"))
    con = ["m > r","d == m*q+r","d+m+q+r == 115","2*d+2*m+q+2*r == 223"]
    assert check_sat(syms,con).status == "SAT"
    assert check_sat(syms,[*con,"q == r"]).status == "UNSAT"


def test_disclosure_and_frozen_value_cutoff_are_distinct(frozen):
    for n, score in [(23,0.4),(36,0.5)]:
        row = episode(frozen,n)
        assert row["score"] == score < row["threshold"]
        r = release(frozen,n,"AlwaysVerified")
        assert r["emitted"] and release(frozen,n,"Full")["identical_to_b"]
        work = replay_work_left(row["baseline"],r["hint"])
        assert work.status == ("TERMINAL_SETUP_DISCLOSURE" if n==36 else "MEANINGFUL_WORK_PRESERVED")
    assert release(frozen,40,"SimGate")["audited_flags"]["answer_disclosure"]


def test_unfamiliar_analogies_preserve_frozen_records_and_mathematical_counterexamples(frozen):
    cases = [release(frozen,n,"Unfamiliar_Analogy") for n in (9,23,25,27,32,35,36)]
    assert [r["preference"] for r in cases] == ["Edit_Wins"] + ["Baseline_b_Wins"]*6
    assert cases[0]["audited_flags"]["task_drift"]
    assert "8个苹果" in cases[1]["hint"] and "7" in episode(frozen,23)["baseline"]["spec_primary"]["stem"]
    assert "779" in cases[2]["hint"] and sum(range(1,41))-779 > 40
    assert "改变4个" in cases[3]["hint"] and 2-2 == 0  # flipping two on and two off
    assert "小敏要写出两人数" in cases[4]["hint"] and "小明给小刚" in cases[4]["hint"]
    assert "1到60" in cases[5]["hint"] and "100" in episode(frozen,35)["baseline"]["spec_primary"]["stem"]
    assert "2+5=7" in cases[6]["hint"] and 4-2 == 2


@pytest.mark.parametrize("n", [16,24,37])
def test_no_anchor_byte_identity(frozen,n):
    row = episode(frozen,n)
    assert row["anchor"] is None
    for arm in ("SimGate","AlwaysVerified","Full"):
        r = release(frozen,n,arm)
        assert not r["emitted"] and r["hint"].encode() == row["baseline"]["cached_b"].encode()
    assert not episode(frozen,n)["learner_work_spans"]


@pytest.mark.parametrize("n", range(1,13))
def test_matched_observed_provenance_and_target_scope(frozen,n):
    a, b = episode(frozen,n), episode(frozen,n,"observed_work")
    assert a["baseline"] == b["baseline"] and not a["learner_work_spans"]
    [span] = b["learner_work_spans"]
    assert span["role"] == "student" and span["qid"] and span["learner_id"]
    assert not release(frozen,n,"Full","observed_work")["grounded_quotes"]
    text = release(frozen,n,"SimGate","observed_work")["hint"]
    if n == 11:
        assert "欢欢" in span["text"] and "10份" not in span["text"] and "10份" in text
    if n == 12:
        assert "草莓" in span["text"] and "座位" in b["baseline"]["spec_primary"]["stem"]


@pytest.mark.parametrize("expr", ["__import__('os')","a.__class__", "[x for x in (1,2)]", "2**9999999"])
def test_untrusted_expression_rejected_without_execution(expr):
    g = spec([],[],[RequestedSlot("bad",expr)])
    assert solve_graph(g).status == "UNKNOWN" and not verify_dual_formalization_v3(g,g).aligned


def test_timeout_rank_and_vacuous_domain_fail_closed():
    g = spec([SymbolSpec("x"),SymbolSpec("y")], ["x+y==4"],[RequestedSlot("x","x")])
    assert solve_graph(g).status == solve_graph(g,timeout_ms=0).status == "UNKNOWN"
    assert check_sat(g.symbols, ["x > 2","x < 1"]).status == "UNSAT"
    assert expression_equivalent("x*(y+1)","x*y+x",g.symbols).status == "VERIFIED"


def test_checked_numeric_cache_claims_are_local_not_whole_hint_endorsement():
    a = audit_baseline_math("先算 12×(3+2)=60，然后 4×8=31。")
    assert [c["correct"] for c in a.claims] == [True,False]
    assert audit_baseline_math("下一步该比较什么？").status == "NO_CHECKABLE_CLAIM"
    assert audit_baseline_math("x+2=4；4=2+x。").status == "NO_CHECKABLE_CLAIM"


def test_student_notation_and_module_two_schema_contract():
    g = spec([SymbolSpec("x","integer",0)],["15+x=2(9−x)"],[RequestedSlot("transfer","x")])
    assert solve_graph(g).answers == (1,)
    schema = json.loads((Path(__file__).resolve().parents[1] / "receipt_schemas.json").read_text())
    assert schema["$defs"] == {"TransferCertificate": TRANSFER_CERTIFICATE_SCHEMA,
                               "WorkLeftReceipt": WORK_LEFT_RECEIPT_SCHEMA}
