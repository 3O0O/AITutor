"""Compare numeric singletons without equating truth values or discarding relation checks."""
from dataclasses import replace
from fractions import Fraction

from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph
from audit.v3_vceg.v3.gate1_v3 import flat_math_v3 as native
from audit.v3_vceg.v3.gate1_v3.pedagogy_r3 import attach_pedagogy


def same_slots(left, right):
    if len(left) != len(right):
        return False
    for x, y in zip(left, right):
        if type(x) is bool or type(y) is bool:
            if type(x) is not type(y) or x != y:
                return False
        else:
            try:
                if Fraction(str(x)) != Fraction(str(y)):
                    return False
            except (ValueError, ZeroDivisionError):
                return False
    return True


def compare(left, right, stem, original):
    if left.objective.sense != "exact" or right.objective.sense != "exact":
        return original
    results = [original.get(k+"_result") or {} for k in ("primary","independent")]
    if any(r.get("status")!="VERIFIED" for r in results):
        return original
    answers = [r["answers"] for r in results]
    if not same_slots(*answers):
        if original["status"]=="VERIFIED":
            return dict(original,status="REFUTED",conflicts=[dict(field="typed_ordered_answers",primary=answers[0],independent=answers[1])])
        return original
    conflicts = original.get("conflicts",[])
    if len(answers[0])!=1 or type(answers[0][0]) is bool or len(conflicts)!=1:
        return original
    conflict = conflicts[0]
    if conflict.get("field")!="coordinate_sort" or {conflict["primary"],conflict["independent"]}!={"real","integer"}:
        return original
    # Only the output coordinate may be lifted. Reprove uniqueness on the
    # larger real domain and rerun the native parameterized relation checks.
    graphs=[]
    for g,name in zip((left,right),conflict["coordinates"]):
        if len(g.requested_slots)!=1 or g.requested_slots[0].expression!=name:
            return original
        graphs.append(replace(g,symbols=tuple(replace(s,domain="real") if s.name==name else s for s in g.symbols)))
    proof=native._align(*graphs,stem)
    if proof["status"]!="VERIFIED" or any(not same_slots(proof[k+"_result"]["answers"],answers[i])
                                          for i,k in enumerate(("primary","independent"))):
        return original
    return dict(original,status="VERIFIED",conflicts=[],numeric_coordinate_proof=dict(
        original_sorts=conflict,real_graph_sha256=[g.sha256 for g in graphs],verified=proof))


def compile_math_pair(ask, stage, stem, options=None):
    pair=native.compile_pair(ask,stage,stem,options)
    if pair["primary"] and pair["independent"]:
        graphs=[ExecutableProblemGraph.from_dict(pair[k]) for k in ("primary","independent")]
        pair["alignment"]=compare(*graphs,stem,pair["alignment"])
        shortfall=None
        if pair["alignment"]["status"]!="VERIFIED":
            from wave17_grounding import shortfall_alignment
            try:
                shortfall=shortfall_alignment(*graphs,pair["alignment"])
            except (TypeError,ValueError,SyntaxError,ArithmeticError,RecursionError):
                shortfall=None
            if shortfall is not None:pair["alignment"]=shortfall
        if pair["alignment"]["status"]!="VERIFIED":
            from wave15_coordinates import matched_graphs
            try:
                bound=matched_graphs(*graphs,stem)
            except (TypeError,ValueError,SyntaxError):
                bound=None
            if bound and any(a!=b for a,b in bound[2].items()):
                proof=native._align(bound[0],bound[1],stem)
                if proof["status"]=="VERIFIED" and all(same_slots(
                    (pair["alignment"].get(side+"_result") or {}).get("answers",[]),
                    proof[side+"_result"]["answers"]) for side in ("primary","independent")):
                    pair["alignment"]=dict(proof,public_coordinate_renaming=bound[2])
        if pair["alignment"]["status"]=="VERIFIED":
            from wave12_grounding import varied_alignment
            check=shortfall["wave12_perturbation"] if shortfall else varied_alignment(*graphs,stem)
            pair["alignment"]["wave12_perturbation"]=check
            if check["status"]!="UNSAT":
                pair["alignment"].update(status="REFUTED" if check["status"]=="SAT" else "UNKNOWN",
                                         conflicts=[dict(field="wave12_varied_inputs",proof=check)])
    return attach_pedagogy(None,stage,pair)
