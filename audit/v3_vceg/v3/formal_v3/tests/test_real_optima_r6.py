from dataclasses import replace

from audit.v3_vceg.v3.formal_v3 import (
    ConstraintNode, ExecutableProblemGraph, ObjectiveSpec, RequestedSlot, SymbolSpec,
    verify_dual_formalization_v3,
)


def minimum(name, constraints):
    stem = "A rate is large enough to clear the gap before the deadline. Find the rate."
    return ExecutableProblemGraph(symbols=(SymbolSpec(name, "real", 0),),
        constraints=tuple(ConstraintNode(c) for c in constraints),
        objective=ObjectiveSpec("minimize", name),
        requested_slots=(RequestedSlot("rate", name, stem_span=stem),), stem=stem)


def test_continuous_objective_projection_from_distinct_rate_models():
    a = minimum("speed", ["speed>5", "18/(speed-5)<=3"])
    b = minimum("v", ["3*(v-5)>=18"])
    result = verify_dual_formalization_v3(a,b)
    assert result.aligned
    for side in (result.primary_result, result.independent_result):
        assert side["answers"] == [11] and side["witness"]
        assert side["certificate"]["strictly_better"] == "UNSAT"


def test_continuous_alignment_requires_attainment_polarity_and_equal_value():
    a = minimum("x", ["x>=11"])
    assert not verify_dual_formalization_v3(a, minimum("y", ["y>11"])).aligned
    assert not verify_dual_formalization_v3(a, minimum("y", ["y>=12"])).aligned
    b = minimum("y", ["y<=11"])
    assert not verify_dual_formalization_v3(a, replace(b,objective=ObjectiveSpec("maximize","y"))).aligned
