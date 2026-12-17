"""Counterfactual proofs vary parameters. Instance fixtures bind the actual private steps."""
from dataclasses import replace
import json
from pathlib import Path

import pytest

from audit.v3_vceg.v3.formal_v3.frozen_graph import lower_frozen
from audit.v3_vceg.v3.formal_v3.frozen_transfer import replay_frozen_transfer
from audit.v3_vceg.v3.formal_v3.ir import (
    ConstraintNode, DomainInvariant, ExecutableProblemGraph, ObjectiveSpec, RequestedSlot,
    SolutionGraph, SolutionStep, SymbolSpec, canonical_hash)
from audit.v3_vceg.v3.formal_v3.transfer_verify_v3 import (
    FactorWitness, PartitionAdaptation, TransferProposal, verify_transfer_v3)


def graph(symbols, cons, slots, steps, outputs=None, objective=None):
    return ExecutableProblemGraph(tuple(symbols), tuple(map(ConstraintNode, cons)),
                                  tuple(RequestedSlot(x, x) for x in slots),
                                  objective or ObjectiveSpec(), solution=SolutionGraph(
                                      tuple(steps), tuple(outputs or slots)))


def fixture(n):
    path = Path(__file__).resolve().parents[3] / "gate1_stage1_v2/checkpoints/outcome_only"
    return json.loads((path / f"G0-{n:03}.jsonl").read_text())


def simple(expression, n=4):
    s = SolutionStep("apply", "affine", expression, "y")
    return graph([SymbolSpec(k, "integer") for k in ("x", "y")],
                 [f"x == {n}", f"y == ({expression})"], ["y"], [s])


def map_affine():
    b = {"x": "u", "y": "v"}
    return TransferProposal("affine", "apply", "apply", ("apply",),
                            (SymbolSpec("u", "integer"), SymbolSpec("v", "integer")), (), b, b)


def test_same_answer_is_not_operation_equivalence():
    c = verify_transfer_v3(simple("2*x"), simple("x+4"), map_affine())
    assert c.status == "REFUTED" and c.reason == "forward counterexample"
    assert c.counterexample["v"] == 2*c.counterexample["u"] != c.counterexample["u"]+4


def test_verified_varied_transfer_hash_and_direction():
    c = verify_transfer_v3(simple("2*x"), simple("x+x", 17), map_affine())
    assert c.status == "VERIFIED", c.reason
    data = c.to_dict()
    assert data.pop("sha256") == canonical_hash(data)
    assert {o["name"] for o in c.obligations} >= {"forward counterexample", "reverse counterexample"}
    # apply directly produces the requested y. Its algebraic relation is
    # still proved, but this terminal can never license a residual decision.
    assert c.unfinished_target_operation is None


@pytest.mark.parametrize("change", [
    {"domain": ("u > 0", "u < 0")}, {"domain": ("u == 4",)},
    {"domain": ("v == u+u",)}, {"domain": ("u > 99",)},
    {"target_bindings": {"x": "v", "y": "v"}},
])
def test_vacuous_or_inapplicable_domain_is_not_proof(change):
    g = simple("x+x")
    assert verify_transfer_v3(g, g, replace(map_affine(), **change)).status != "VERIFIED"


def test_timeout_or_unknown_operator_fails_closed():
    g, p = simple("2*x"), map_affine()
    assert verify_transfer_v3(g, g, p, timeout_ms=0).status == "UNKNOWN"
    p = replace(p, anchor_bindings={"x": "__import__('os')", "y": "v"})
    assert verify_transfer_v3(g, g, p).status == "UNKNOWN"


@pytest.mark.parametrize("n", [13, 32, 40])
def test_frozen_transfer_refutations(n):
    c = replay_frozen_transfer(fixture(n))
    assert c.status == "REFUTED" and c.counterexample
    if n == 32:
        assert c.counterexample["final_holding_xiaomin"] == 16
        assert c.counterexample["x"] == 1 and "requested blank" in c.reason


def factor_graph(original, factor, quotients):
    step = SolutionStep("rewrite", "factor", f"{factor}*({' + '.join(quotients)})", "value")
    return graph([SymbolSpec("value", "integer")], [f"value == {original}"], ["value"], [step])


@pytest.mark.parametrize("factor, qs", [(42, ("2*22", "156")), (6, ("22*14", "7*156")),
                                        (2, ("11*84", "21*156"))])
def test_026_factor_rewrites(factor, qs):
    aq = ("38", "34", "2*14")
    a = factor_graph("12*38+12*34+24*14", 12, aq)
    t = factor_graph("22*84+42*156", factor, qs)
    p = TransferProposal("factor", "rewrite", "rewrite", ("rewrite",),
                         anchor_factor=FactorWitness(12, aq), target_factor=FactorWitness(factor, qs))
    c = verify_transfer_v3(a, t, p)
    assert c.status == "VERIFIED", c.reason
    assert any("distributive identity" in o["name"] for o in c.obligations)
    # Compensating quotient errors have precisely the same final answer.
    bad_q = (f"{qs[0]}+1", f"{qs[1]}-1")
    bad_t = factor_graph("22*84+42*156", factor, bad_q)
    bad = verify_transfer_v3(a, bad_t, replace(p, target_factor=FactorWitness(factor, bad_q)))
    assert bad.status == "REFUTED" and "addend" in bad.reason


def signed(total, goal, optimization=False):
    named = [SymbolSpec("allpos", "integer", 0, 80, role="positive_total"),
             SymbolSpec("goal", "integer", 0, 80, role="signed_total"),
             SymbolSpec("neg", "integer", 0, 80, role="negative_sum")]
    cons = [f"allpos == {total}", f"goal == {goal}", "allpos - 2*neg == goal"]
    steps = [SolutionStep("balance", "signed_balance", cons[-1], "neg")]
    if not optimization:
        return graph(named, cons, ["neg"], steps)
    named += [SymbolSpec("chosen", "finite_set", values=tuple(range(1, 9))),
              SymbolSpec("product", "integer", 1, 40320)]
    cons += ["sum(chosen) == neg", "product == prod(chosen)"]
    steps += [SolutionStep("choose", "maximize", "sum(chosen) == neg", "chosen"),
              SolutionStep("multiply", "multiply", "prod(chosen)", "product")]
    return graph(named, cons, ["product"], steps, objective=ObjectiveSpec("maximize", "prod(chosen)"))


def test_019_signed_balance_then_proven_subset_optimum():
    a, t = signed(36, 0), signed(45, 31, True)
    b = {"allpos": "total", "goal": "g", "neg": "out"}
    p = TransferProposal("signed_balance", "balance", "balance", ("balance", "choose", "multiply"),
                         tuple(SymbolSpec(x, "integer") for x in b.values()), (), b, b)
    c = verify_transfer_v3(a, t, p)
    assert c.status == "VERIFIED", c.reason
    wrong = replace(t.solution.steps[0], expression="neg == 7")
    t = replace(t, solution=replace(t.solution, steps=(wrong, *t.solution.steps[1:])))
    assert verify_transfer_v3(a, t, p).status != "VERIFIED"


def vehicles(count, observed, base=2, other=3):
    roles = {"n": "count", "a": "base_rate", "b": "other_rate", "baseline": "baseline_total",
             "diff": "increment", "w": "observed", "high": "second_count", "low": "first_count"}
    syms = [SymbolSpec(k, "integer", 0, role=v) for k,v in roles.items()]
    cons = [f"n == {count}", f"w == {observed}", f"a == {base}", f"b == {other}",
            "baseline == n*a", "diff == b-a", "high*diff == w-baseline", "low == n-high"]
    steps = [SolutionStep("imagine", "assume_one_type", "n*a", "baseline"),
             SolutionStep("replace", "replacement_increment", "b-a", "diff"),
             SolutionStep("second", "replace_until_total", "high*diff == w-baseline", "high"),
             SolutionStep("first", "complement", "n-high", "low")]
    # Nonzero replacement increment is a semantic precondition of this path.
    syms = [replace(s, lower=1) if s.name == "diff" else s for s in syms]
    return graph(syms, cons, ["low", "high"], steps)


def test_021_vehicle_counterfactual_numeral_licensing_and_ordered_slots():
    a, t = vehicles(12, 29), vehicles(20, 56)
    b = {"n": "count", "a": "unit", "baseline": "cost"}
    p = TransferProposal("assume_one_type", "imagine", "imagine", ("imagine","replace","second","first"),
                         tuple(SymbolSpec(x, "integer") for x in b.values()), (), b, b)
    c = verify_transfer_v3(a, t, p)
    assert c.status == "VERIFIED", c.reason
    assert c.licensed_witness_numerals == ["2", "3"] and "assume" in c.unfinished_target_operation["operation"]
    assert verify_transfer_v3(a, t, replace(p, operation="linear_solve")).status == "REFUTED"
    assert verify_transfer_v3(a, t, replace(p, path=("imagine","second","first"))).status == "REFUTED"
    swapped = replace(t, solution=replace(t.solution, requested_outputs=("high", "low")))
    assert verify_transfer_v3(a, swapped, p).status == "REFUTED"


def test_023_changed_arity_order_and_nonempty_parts():
    row = fixture(23)
    def parts(spec):
        g = lower_frozen(spec)
        return replace(g, solution=SolutionGraph((SolutionStep("partition", "count_parts", "count", "count"),),
                                                 ("count",)))
    a, t = parts(row["anchor"]["anchor_spec"]), parts(row["baseline"]["initial_primary"]["spec"])
    p = TransferProposal("count_parts", "partition", "partition", ("partition",),
                         partition=PartitionAdaptation(3, False),
                         changed_conditions={"containers_distinguishable":False})
    result = verify_transfer_v3(a, t, p)
    assert result.status == "VERIFIED", result.reason
    for wrong in [PartitionAdaptation(4, False), PartitionAdaptation(3, True), PartitionAdaptation(3, False, 0)]:
        c = verify_transfer_v3(a, t, replace(p, partition=wrong))
        assert c.status == "REFUTED" and c.counterexample, c.reason


def holding(total, prior=None):
    symbols = [SymbolSpec("total", "integer", 0), SymbolSpec("ratio", "integer", 1),
               SymbolSpec("final", "integer", 0)]
    cons = [f"total == {total}", "ratio == 2", "final*(1+ratio) == total*ratio"]
    steps = [SolutionStep("ratio", "split_by_ratio", cons[-1], "final")]
    outputs = ["final"]
    if prior is not None:
        symbols += [SymbolSpec("prior", "integer", 0), SymbolSpec("change", "integer", 0)]
        cons += [f"prior == {prior}", "change == final - prior"]
        steps += [SolutionStep("difference", "recover_change", "final - prior", "change")]
        outputs = ["change"]
    return graph(symbols, cons, outputs, steps)


def test_032_complete_final_minus_initial():
    a, t = holding(531), holding(24, 15)
    bindings = {"total":"sum_input", "ratio":"ratio_input", "final":"y"}
    syms = (SymbolSpec("sum_input","integer",0), SymbolSpec("ratio_input","integer",1),
            SymbolSpec("y","integer",0))
    p = TransferProposal("split_by_ratio", "ratio", "ratio", ("ratio","difference"),
                         syms, (), bindings, bindings)
    c = verify_transfer_v3(a,t,p)
    assert c.status == "VERIFIED", c.reason
    assert verify_transfer_v3(a,t,replace(p, path=("ratio",))).status == "REFUTED"


def test_032_direct_implicit_equation():
    def direct(a,b,r):
        symbols = [SymbolSpec(k,"integer",0) for k in ("mine","hers","delta","ratio")]
        cons = [f"mine == {a}",f"hers == {b}",f"ratio == {r}", "mine+delta == ratio*(hers-delta)"]
        return graph(symbols,cons,["delta"],[SolutionStep("solve","direct_transfer",cons[-1],"delta")])
    a,t = direct(5,7,2),direct(15,9,2)
    b = {x:x for x in ("mine","hers","delta","ratio")}
    p = TransferProposal("direct_transfer","solve","solve",("solve",),
                         tuple(SymbolSpec(x,"integer",0) for x in b),(),b,b)
    c = verify_transfer_v3(a,t,p)
    assert c.status == "VERIFIED", c.reason


def test_bidirectional_distinguishes_subrelation_from_equivalence():
    p = map_affine()
    a, t = simple("2*x"), simple("2*x")
    narrower = replace(a.solution.steps[0], expression="y == 2*x and x >= 0")
    a = replace(a, solution=replace(a.solution, steps=(narrower,)))
    forward = verify_transfer_v3(a, t, replace(p, direction="forward"))
    assert forward.status == "VERIFIED", forward.reason
    reverse = verify_transfer_v3(a, t, p)
    assert reverse.status == "REFUTED" and reverse.reason == "reverse counterexample"
    assert reverse.counterexample["u"] < 0


def test_algebraically_dead_path_edge_cannot_license_a_transfer():
    a = simple("x+x")
    t = graph(a.symbols + (SymbolSpec("answer", "integer"),),
              ["x == 4", "y == x+x", "answer == 17"], ["answer"],
              [a.solution.steps[0], SolutionStep("finish","project","17 + y - y","answer")])
    c = verify_transfer_v3(a, t, replace(map_affine(), path=("apply","finish")))
    assert c.status == "REFUTED" and "dependency" in c.reason


def test_unrelated_proven_operation_on_anchor_does_not_license_history():
    t = simple("2*x")
    aux = SolutionStep("compute", "other_task", "x+1", "answer")
    a = graph(t.symbols + (SymbolSpec("answer", "integer"),), ["x == 4", "y == x+x", "answer == x+1"],
              ["answer"], [t.solution.steps[0], aux])
    c = verify_transfer_v3(a, t, map_affine())
    assert c.status == "REFUTED", c.reason


def test_input_guard_with_unbound_output_is_not_an_operation():
    g = graph([SymbolSpec("x", "integer"), SymbolSpec("y", "integer", 8, 8)],
              ["x == 4"], ["y"], [SolutionStep("apply", "affine", "x >= 0 and y == y", "y")])
    c = verify_transfer_v3(g, g, map_affine())
    assert c.status == "REFUTED" and "variation" in c.reason
