"""Exact, bounded execution through the public IR and proof interfaces."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from time import monotonic

import pytest

from audit.v3_vceg.v3.formal_v3.ir import (
    ConstraintNode, DomainInvariant, ExecutableProblemGraph, ObjectiveSpec, RequestedSlot,
    SolutionGraph, SolutionStep, SymbolSpec, active_invariants, canonical_hash, canonical_unit,
)
from audit.v3_vceg.v3.formal_v3.sandbox_solver import check_sat, expression_equivalent, solve_graph


def graph(symbols=(), conditions=(), slots=("0",), objective=None):
    return ExecutableProblemGraph(tuple(symbols), tuple(map(ConstraintNode, conditions)),
                                  tuple(RequestedSlot(f"blank_{i}", e) for i, e in enumerate(slots)),
                                  objective or ObjectiveSpec())


def test_roundtrip_includes_solution_graph_and_preserves_slot_order():
    path = SolutionGraph((SolutionStep("restore", "subtract", "final-start", "delta",
                                       ("final", "start"), True, ("相减",)),), ("delta",))
    g = replace(graph([SymbolSpec("delta", role="moved", time_index="after_transfer")],
                      ["delta==1"], ["delta", "delta+2"]), solution=path,
                invariants=(DomainInvariant("containers_distinguishable", False, "partition"),))
    assert ExecutableProblemGraph.from_dict(json.loads(json.dumps(g.to_dict()))) == g
    assert g.sha256 == canonical_hash(g.to_dict())
    assert g.sha256 != replace(g, requested_slots=g.requested_slots[::-1]).sha256
    assert not active_invariants(g)
    assert active_invariants(replace(g, domain="partition")) == {"containers_distinguishable": False}


@pytest.mark.parametrize(("unit", "span", "other"), [
    ("个座位", "空出10个座位", "个"), ("张", "多4张", ""),
    ("粒/人", "每人分5粒", "粒"), ("千米/小时", "", "km/时"),
])
def test_unit_normalization(unit, span, other):
    assert canonical_unit(unit, span=span) == canonical_unit(other, span=span)


def test_unrelated_classifiers_and_nonrate_units_remain_distinct():
    assert canonical_unit("盆") != canonical_unit("个")
    assert canonical_unit("粒", span="还剩5粒") != canonical_unit("粒/人")
    assert canonical_unit("km") != canonical_unit("m")


@pytest.mark.parametrize("bad", [
    "unknown_name + 1", "x.__class__", "f(x)", "open('ignored')", "x[0]", "[x for x in y]",
    "(lambda y: y)(5)", "__import__('math').sqrt(4)", "True + 1", "2**99999", "12 # hidden",
    "*".join(["x"] * 130), "9" * 3000, "((x**12)**12)**12", "x<<4",
])
def test_unsupported_and_malformed_math_is_unknown(bad):
    result = solve_graph(graph([SymbolSpec("x", lower=1, upper=1)], slots=[bad]))
    assert result.status == "UNKNOWN"
    assert not result.answers


def test_malformed_and_duplicate_structural_identifiers():
    s = SymbolSpec("x", "integer", 1, 1)
    base = graph([s], slots=["x"])
    step = SolutionStep("repeat", "arithmetic", "1", "x")
    for malformed in [
        replace(base, symbols=(s, s)), replace(base, symbols=(replace(s, name="a-b"),)),
        replace(base, requested_slots=(base.requested_slots[0],) * 2),
        replace(base, requested_slots=(RequestedSlot("", "x"),)),
        replace(base, solution=SolutionGraph((step, step))),
        replace(base, constraints=(None,)), replace(base, objective="maximize"),
        {"symbols": "x", "requested_slots": []}, {"unexpected": "field"},
    ]:
        assert solve_graph(malformed).status == "UNKNOWN"
    times = replace(base, requested_slots=(RequestedSlot("holding", "x", time_index="initial"),
                                          RequestedSlot("holding", "x+2", time_index="final")))
    assert solve_graph(times).answers == (1, 3)


def test_count_and_extrema_certificates():
    syms = [SymbolSpec("s", "finite_set", values=tuple(range(1, 9)))]
    g = graph(syms, ["45-2*sum(s)==31"], ["prod(s)"], ObjectiveSpec("maximize", "prod(s)"))
    result = solve_graph(g)
    assert result.status == "VERIFIED" and result.witness == {"s": [3, 4]}
    assert result.answers == (12,)
    assert result.certificate["strictly_better"] == "UNSAT"
    assert result.certificate["visited"] == 256
    parts = [SymbolSpec(k, "integer", 1, 7) for k in "abc"]
    g = graph(parts + [SymbolSpec("given", "rational", "1/3", "1/3")],
              ["a+b+c==7", "a<=b<=c"], ["count"], ObjectiveSpec("count"))
    result = solve_graph(g)
    assert result.answers == (4,)
    assert result.certificate == {"backend": "enumeration", "proof": "exhaustion",
                                  "visited": 343, "feasible": 4}


@pytest.mark.parametrize("backend", ["z3", "enumeration"])
def test_backend_exact_domain_semantics(backend):
    symbols = [SymbolSpec("u", "integer", -2, 2), SymbolSpec("s", "finite_set", values=(-1, 0, 1)),
               SymbolSpec("flag", "boolean"), SymbolSpec("one", "rational", "1/9", "1/9")]
    result = solve_graph(graph(symbols, ["u % -3 == 1", "u<0", "card(s)==1", "u+1 in s", "flag"],
                               ["u", "s", "flag", "one/3", "(-7) % (-3)"]), backend=backend)
    assert result.status == "VERIFIED"
    assert result.answers == (-2, [-1], True, "1/27", 2)
    json.dumps(result.to_dict())


@pytest.mark.parametrize("backend", ["z3", "enumeration"])
def test_zero_division_and_defined_conditional_branches(backend):
    x = SymbolSpec("x", "integer", 0, 2)
    assert solve_graph(graph([x], ["x==0"], ["1/x"]), backend=backend).status == "UNKNOWN"
    assert solve_graph(graph([x], ["x==0"], ["1%x"]), backend=backend).status == "UNKNOWN"
    result = solve_graph(graph([x], ["1/x == 1/2", "x != 0"], ["x"]), backend=backend)
    assert result.answers == (2,)
    result = solve_graph(graph([x], ["x==0"], ["ite(x!=0,1/x,3)"]), backend=backend)
    assert result.answers == (3,)


def test_exact_rational_and_real_semantics():
    assert check_sat([SymbolSpec("x", "rational")], ["x*x==2"]).status == "UNKNOWN"
    algebraic = solve_graph(graph([SymbolSpec("x", "real", 0)], ["x*x==2"], ["x"]))
    assert algebraic.status == "VERIFIED" and "algebraic_real" in algebraic.answers[0]
    assert check_sat([SymbolSpec("x", "integer")], ["x*x==2"]).status == "UNSAT"
    assert solve_graph(graph(slots=["0.1+0.2", "22*84+42*156"])).answers == ("3/10", 8400)


@pytest.mark.parametrize("condition", ["x < 1", "True"])
def test_no_attaining_maximum_is_unknown(condition):
    g = graph([SymbolSpec("x", "real")], [condition], ["x"], ObjectiveSpec("maximize", "x"))
    assert solve_graph(g).status == "UNKNOWN"


def test_underconstrained_and_tied_extra_slots_are_unknown():
    symbols = (SymbolSpec("x", "integer", 0, 3), SymbolSpec("y", "integer", 0, 1))
    assert solve_graph(graph(symbols, ["x==1"], ["x"])).status == "UNKNOWN"
    g = graph(symbols, [], ["x", "y"], ObjectiveSpec("maximize", "x"))
    for backend in ("z3", "enumeration"):
        assert solve_graph(g, backend=backend).status == "UNKNOWN"


def test_smt_optimality_and_model_for_conserved_regions():
    both, a, b, neither = [SymbolSpec(s, "integer", lower=0) for s in
                           ("both", "first_only", "second_only", "neither")]
    g = graph([both, a, b, neither], ["both+first_only==40", "both+second_only==38",
                                      "both+first_only+second_only+neither==46"],
              ["both"], ObjectiveSpec("maximize", "both"))
    result = solve_graph(g)
    assert result.answers == (38,)
    assert result.witness == {"both": 38, "first_only": 2, "second_only": 0, "neither": 6}
    assert result.certificate["strictly_better"] == "UNSAT"
    assert check_sat(g.symbols, [*g.constraints, "both>38"]).status == "UNSAT"


def test_symbolic_identities_and_exact_refutations():
    syms = (SymbolSpec("x"), SymbolSpec("y"))
    yes = expression_equivalent("(x+y)**2", "x**2 + 2*x*y + y**2", syms)
    assert yes.status == "VERIFIED" and yes.certificate["backend"] == "sympy"
    no = expression_equivalent("x-y", "y-x", syms)
    assert no.status == "REFUTED" and no.witness["x"] != no.witness["y"]
    assert expression_equivalent("x/x", "1", syms).status == "UNKNOWN"
    assert expression_equivalent("x*x", "x", (SymbolSpec("x", "integer", 3, 2),)).status == "UNKNOWN"


def test_obligation_deadline_including_symbolic_work():
    start = monotonic()
    # Expanding a seventh power of a many-term sum would be prohibitively expensive.
    names = tuple("abcdefghijklm")
    syms = tuple(SymbolSpec(x) for x in names)
    assert expression_equivalent("(" + "+".join(names) + ")**7", "0", syms, timeout_ms=1).status == "UNKNOWN"
    assert monotonic() - start < 2
    assert solve_graph(graph(), timeout_ms=0).status == "UNKNOWN"


def test_concurrent_queries_use_independent_backend_contexts():
    def query(_):
        return solve_graph(graph([SymbolSpec("x")], ["3*x==1"], ["x"]), timeout_ms=7000).to_dict()
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(query, range(3)))
    assert all(r == results[0] for r in results)
    assert results[0]["status"] == "VERIFIED" and results[0]["answers"] == ["1/3"]


@pytest.mark.parametrize("backend", ["z3", "enumeration"])
def test_composed_set_operations(backend):
    s = SymbolSpec("s", "finite_set", values=(-1, 2, 5))
    g = graph([s], ["s >= {-1}", "s & {5} == set()", "card(s)==2"], ["s", "sum(s - {-1})"])
    assert solve_graph(g, backend=backend).answers == ([-1, 2], 2)
