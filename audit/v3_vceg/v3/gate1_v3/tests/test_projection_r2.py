from dataclasses import replace

from audit.v3_vceg.v3.formal_v3.ir import (
    ConstraintNode, ExecutableProblemGraph, ObjectiveSpec, RequestedSlot, SolutionGraph, SolutionStep, SymbolSpec)
from audit.v3_vceg.v3.gate1_v3.projection_v3 import _eliminate, compare_blind_graphs


def _graphs():
    stem = "Find the minimum x."
    x = SymbolSpec("x", "integer", lower=0, upper=5, role="requested")
    target = ExecutableProblemGraph(symbols=(x,), constraints=(ConstraintNode("x >= 2"),),
            requested_slots=(RequestedSlot("requested", "x", stem_span="minimum x"),),
            objective=ObjectiveSpec("minimize", "x"), stem=stem)
    aux = SymbolSpec("subtotal", "integer", lower=3)
    defined = replace(target, symbols=(x, aux), constraints=(ConstraintNode("subtotal == x + 1"),),
                      solution=SolutionGraph((SolutionStep("increment", "add", "x+1", "subtotal", ("x",)),),("x",)))
    return defined, target


def test_hidden_definition_retains_bounds_and_original_witness():
    left,right = _graphs()
    result = compare_blind_graphs(left,right,stem=left.stem)
    assert result["status"] == "VERIFIED" and result["primary_result"]["witness"]["subtotal"] == 3
    eliminated, = (e for e in result["projection_evidence"]["primary"] if "definition" in e)
    assert eliminated["coordinate"] == "subtotal" and eliminated["retained_bounds"] == ["(x + 1) >= (3)"]
    assert result["projection_evidence"]["original_conflicts"][0]["field"] == "relation"


def test_different_feasible_set_and_cited_coordinates_survive():
    left,right = _graphs()
    narrow = replace(right,constraints=(*right.constraints,ConstraintNode("x < 5")))
    # Same minimum and same requested slot; there is a counterexample at x=5.
    assert compare_blind_graphs(left,narrow,stem=left.stem)["status"] != "VERIFIED"
    labelled = replace(left,symbols=(left.symbols[0],replace(left.symbols[1],role="future_holding")))
    assert _eliminate(labelled) == (labelled, [])
    partial = replace(left,constraints=(ConstraintNode("subtotal == x/2"),))
    assert _eliminate(partial) == (partial, [])


def test_extremum_input_intervals_and_slot_names_have_equivalent_full_relations():
    _, left = _graphs()
    left = replace(left, symbols=(replace(left.symbols[0],role=""),))
    right = replace(left, symbols=(SymbolSpec("v", "integer"),),
                    constraints=(ConstraintNode("v >= 2"), ConstraintNode("v <= 5")),
                    requested_slots=(replace(left.requested_slots[0],expression="v"),),
                    objective=ObjectiveSpec("minimize","v"))
    result = compare_blind_graphs(left,right,stem=left.stem)
    assert result["status"] == "VERIFIED" and result["primary_result"]["witness"]["x"] == 2
    wider = replace(right, constraints=(ConstraintNode("v >= 2"), ConstraintNode("v <= 6")))
    assert compare_blind_graphs(left,wider,stem=left.stem)["status"] != "VERIFIED"
