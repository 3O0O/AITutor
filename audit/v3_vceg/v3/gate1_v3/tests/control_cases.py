"""Hand-authored counterfactual probes on the registered public tasks. Tests only."""
from dataclasses import replace

from audit.v3_vceg.v3.formal_v3 import (
    ConstraintNode, DomainInvariant, ObjectiveSpec, SolutionGraph, SolutionStep, SymbolSpec)
from audit.v3_vceg.v3.formal_v3.tests.test_transfer import factor_graph, graph, signed, vehicles
from audit.v3_vceg.v3.formal_v3.transfer_verify_v3 import FactorWitness, TransferProposal


def signed_case():
    anchor, target = signed(36, 0), signed(45, 31, True)
    bindings = {"allpos": "total", "goal": "goal", "neg": "negative"}
    proposal = TransferProposal("signed_balance", "balance", "balance", ("balance", "choose", "multiply"),
                                tuple(SymbolSpec(v, "integer") for v in bindings.values()), (), bindings, bindings)
    return anchor, target, proposal


def vehicles_case():
    anchor, target = vehicles(12, 29), vehicles(20, 56)
    # The old stem asks for apples (price 3), then pears (price 2).
    anchor = replace(anchor, requested_slots=anchor.requested_slots[::-1],
                     solution=replace(anchor.solution, requested_outputs=("high", "low")))
    bindings = {"n": "count", "a": "unit", "baseline": "cost"}
    proposal = TransferProposal("assume_one_type", "imagine", "imagine", ("imagine", "replace", "second", "first"),
                                tuple(SymbolSpec(v, "integer") for v in bindings.values()), (), bindings, bindings)
    return anchor, target, proposal


def factor_case(factor, quotients):
    old = ("38", "34", "2*14")
    anchor = factor_graph("12*38+12*34+24*14", 12, old)
    target = factor_graph("22*84+42*156", factor, quotients)
    proposal = TransferProposal("factor", "rewrite", "rewrite", ("rewrite",),
                                anchor_factor=FactorWitness(12, old), target_factor=FactorWitness(factor, quotients))
    return anchor, target, proposal


def pursuit_case():
    def symbols(names):
        return tuple(SymbolSpec(x, "rational", lower=1 if x == "time" else None) for x in names.split())
    source = SolutionStep("compare", "relative_speed", "fast-slow", "relative")
    finish = SolutionStep("distance", "distance", "relative*time", "gap")
    anchor = graph(symbols("fast slow relative time gap"), ["fast==160", "slow==140", "time==5",
                   "relative==fast-slow", "gap==relative*time"], ["gap"], [source, finish])
    need = SolutionStep("compare", "relative_speed", "gap/time", "relative")
    bound = SolutionStep("boundary", "minimize", "speed >= slow+relative", "speed")
    target = graph(symbols("slow relative time gap speed"), ["gap==16", "time==2", "slow==12",
                   "relative==gap/time", bound.expression], ["speed"], [need, bound],
                   objective=ObjectiveSpec("minimize", "speed"))
    target = replace(target, invariants=(DomainInvariant("goal", "least feasible speed"),))
    proposal = TransferProposal("relative_speed", "compare", "compare", ("compare", "boundary"),
                                symbols("f s t d"), ("t>0",),
                                {"fast": "f", "slow": "s", "relative": "d"},
                                {"gap": "(f-s)*t", "time": "t", "relative": "d"},
                                changed_conditions={"goal": "least feasible speed"})
    return anchor, target, proposal


def overlap_case():
    def region_graph(a, b, both, outside=None):
        steps = [SolutionStep("join", "deduplicate", "a+b-both", "union")]
        names = ["a", "b", "both", "union"]
        cons = [f"a=={a}", f"b=={b}", f"both=={both}", "union==a+b-both"]
        if outside is not None:
            steps.append(SolutionStep("all", "add_outside", "union+outside", "total"))
            names += ["outside", "total"]
            cons += [f"outside=={outside}", "total==union+outside"]
        return graph([SymbolSpec(k, "integer", 0) for k in names], cons, [steps[-1].output], steps)
    anchor, target = region_graph(74, 92, 46), region_graph(25, 22, 9, 5)
    target = replace(target, invariants=(DomainInvariant("includes_neither", True),))
    bindings = {k: k for k in ("a", "b", "both", "union")}
    proposal = TransferProposal("deduplicate", "join", "join", ("join", "all"),
                                tuple(SymbolSpec(v, "integer") for v in bindings), (), bindings, bindings,
                                changed_conditions={"includes_neither": True})
    return anchor, target, proposal
