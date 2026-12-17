"""Read-only mechanical projections of the frozen set/affine transfer proposals.

The v2 wire format contains operation names and output bindings, not v3 graph
paths. This converter handles only its region projections and affine observables.
No official answers, solver statuses, or episode identifiers participate.
"""
from dataclasses import replace

from audit.v3_vceg.formal.spec import MathSpec, set_requested_role
from .frozen_graph import MissingModel, _affine, lower_frozen
from .ir import ConstraintNode, DomainInvariant, RequestedSlot, SolutionGraph, SolutionStep, SymbolSpec
from .transfer_verify_v3 import TransferProposal, verify_transfer_v3


_REGIONS = {"intersection": "both", "a_only": "first_only", "b_only": "second_only",
            "union": "both + first_only + second_only", "neither": "neither"}


def _extend(graph, steps, expression):
    extra = [SymbolSpec(s.output, "integer") for s in steps]
    definitions = [ConstraintNode(f"{s.output} == ({s.expression})") for s in steps]
    return replace(graph, symbols=(*graph.symbols, *extra), constraints=(*graph.constraints, *definitions),
                   requested_slots=(RequestedSlot("requested", expression),),
                   solution=SolutionGraph(tuple(steps), (expression,)))


def replay_frozen_transfer(row):
    a_raw = row["anchor"]["anchor_spec"]
    t_raw = row["baseline"]["initial_primary"]["spec"]
    proposal = row["proposed_mapping"]
    a, t = lower_frozen(a_raw), lower_frozen(t_raw)
    op = proposal["anchor_op"]
    changes = {}
    for change in proposal["changed_conditions"]:
        field = change["field"]
        if field != "total_conserved" or change["using"] != op:
            raise MissingModel("unsupported declared adaptation for this projection")
        origin, destination = (s["structural_traits"].get(field) for s in (a_raw, t_raw))
        if (origin, destination) != (change["from"], change["to"]):
            raise MissingModel("frozen adaptation disagrees with declared stock flow")
        # The proposed transfer makes the before/after stock-flow distinction
        # material even when the anchor was expressed as an affine system.
        def bind(graph, value):
            inv = tuple(i for i in graph.invariants if i.name != field)
            return replace(graph, invariants=(*inv, DomainInvariant(field, value, graph.domain)))
        a, t = bind(a, origin), bind(t, destination)
        changes[field] = destination
    path = (proposal["target_subgoal"], *proposal["remaining_steps_to_requested"])
    if any(step["op"] != op for step in path):
        raise MissingModel("mixed operation lowering is unsupported")
    if op == "set_regions" and not proposal["changed_conditions"] and len(path) == 1:
        role = set_requested_role(MathSpec.from_dict(a_raw))
        anchor = SolutionStep("anchor", op, _REGIONS[role], "result")
        target = SolutionStep("target", op, _REGIONS[path[0]["output"]], "result")
        ar = _extend(a, (anchor,), "result")
        tr = _extend(t, (target,), "result" if t.requested_slots[0].role == path[0]["output"]
                     else t.requested_slots[0].expression)
        def bindings(step):
            return {n: n for n in ["both", "first_only", "second_only", "neither", "result"]
                    if n == "result" or n in step.expression.split(" + ")}
        ab, tb = bindings(anchor), bindings(target)
        params = tuple(SymbolSpec(n, "integer", 0) for n in sorted(set(ab) | set(tb)))
    elif op == "linear_solve":
        a_aff = a_raw["executable_model"]["expressions"]
        t_aff = t_raw["executable_model"]["expressions"]
        ar_name = a_raw["requested_quantity"]["name"]
        tr_name = t_raw["requested_quantity"]["name"]
        anchor = SolutionStep("anchor", op, _affine(a_aff[ar_name]), ar_name)
        target_steps = tuple(SolutionStep(f"step{i+1}", op, _affine(t_aff[s["output"]]), s["output"])
                             for i, s in enumerate(path))
        target = target_steps[0]
        ar, tr = _extend(a, (anchor,), ar_name), _extend(t, target_steps, tr_name)
        # Lift the shared affine holding to a varied coordinate v. This grants
        # the proposed local change before checking the rest of its actual path.
        def affine_binding(aff, out):
            nonzero = [(v, c) for v, c in aff["coefficients"].items() if c != 0]
            if len(nonzero) != 1 or nonzero[0][1] != 1:
                raise MissingModel("expected unit-coefficient affine holding")
            return {nonzero[0][0]: f"v - ({aff.get('constant', 0)})", out: "result"}
        ab, tb = affine_binding(a_aff[ar_name], ar_name), affine_binding(t_aff[target.output], target.output)
        params = (SymbolSpec("v", "integer"), SymbolSpec("result", "integer"))
    else:
        raise MissingModel("frozen transfer operation has no projection in this replay")
    p = TransferProposal(op, anchor.id, target.id, tuple(s.id for s in tr.solution.steps),
                         params, (), ab, tb, changed_conditions=changes)
    return verify_transfer_v3(ar, tr, p)
