"""Graph-only proof, provenance and release regressions for the offline transfer route."""
from dataclasses import replace
import json
from pathlib import Path

import pytest

from audit.v3_vceg.v3.epistemic_v3.value_and_risk_gate import _example_for_operation
from audit.v3_vceg.v3.formal_v3 import (
    ConstraintNode, ExecutableProblemGraph, RequestedSlot, SolutionGraph, SolutionStep, SymbolSpec,
    TRANSFER_CERTIFICATE_SCHEMA, canonical_hash, check_work_left, verify_transfer_v3,
)
from audit.v3_vceg.v3.formal_v3.dag_solution_graph import synthesize_dag
from audit.v3_vceg.v3.formal_v3.subgraph_transfer import verify_relations
from audit.v3_vceg.v3.gate1_v3.bridge import build_ledger, project_receipts, verify_aligned_subgraph_transfer


def math_graph(slots, *, variables=(), equations=(), stem=""):
    return ExecutableProblemGraph(
        tuple(SymbolSpec(s, "integer") for s in variables), tuple(map(ConstraintNode, equations)),
        tuple(RequestedSlot(f"quantity_{i}", expr) for i, expr in enumerate(slots)), stem=stem)


def committed_pair(g):
    return dict(primary=g.to_dict(), independent=g.to_dict(),
                compilation_attempts={s: [dict(admitted=True, graph_sha256=g.sha256)]
                                      for s in ("primary", "independent")},
                alignment=dict(status="VERIFIED", primary_result=dict(status="VERIFIED"),
                               independent_result=dict(status="VERIFIED")))


def test_same_instance_is_insufficient_counterexample_is_replayable():
    proof = verify_relations("out == 2*x", "out == x+4", ("x", "out"), domain=("x > 0",))
    assert proof.status == "REFUTED"
    w = proof.counterexample
    from fractions import Fraction
    x, y = map(lambda k: Fraction(w[k]), ("x", "out"))
    assert x > 0 and y == 2*x and y != x + 4


@pytest.mark.parametrize("source,target,domain", [
    ("out == x*x", "out == x*x", ("x > 1", "x < 1")),
    ("out == x*x", "out == x*x", ("x == 2",)),
    ("out == x*x", "out == x*x", ("out == x*x",)),
    ("out == out and x > 0", "out == out and x > 0", ()),
    ("out == x-x", "out == x-x", ()),
    ("out == 3", "out == 3", ()),
])
def test_infeasibility_circularity_and_degenerate_substeps_fail(source, target, domain):
    assert verify_relations(source, target, ("x", "out"), domain=domain).status != "VERIFIED"


def test_forward_parameterized_relation_varies():
    p = verify_relations("out == (x+y)*z", "out == x*z+y*z", ("x","y","z","out"))
    assert p.status == "VERIFIED" and p.domain_witness
    assert any("counterexample" in q["name"] and q["status"] == "UNSAT" for q in p.obligations)


def test_discovery_accepts_a_new_composite_without_a_teaching_graph():
    a = math_graph(["(19-7)*(3+2)"], stem="Start at 19, subtract 7; use groups of 3 and 2.")
    t = math_graph(["(31-11)*(8+5)"], stem="Start at 31, subtract 11; use groups of 8 and 5.")
    cert = verify_aligned_subgraph_transfer(committed_pair(a), committed_pair(t))
    assert cert and cert.status == "VERIFIED", cert
    data = cert.to_dict()
    assert data.pop("sha256") == canonical_hash(data)
    assert set(data) <= TRANSFER_CERTIFICATE_SCHEMA["properties"].keys()
    assert cert.anchor_sha256 == a.sha256 and cert.target_sha256 == t.sha256
    assert cert.subgraph["target_outputs"] == list(synthesize_dag(t).terminals)
    assert cert.operation_cues and cert.bridge_cues and all(c in a.stem for c in cert.bridge_cues)
    assert cert.domain_witness and cert.unfinished_target_operation["step_id"] in cert.target_path
    assert verify_transfer_v3(a, t, target_path=tuple(cert.target_path[:-1])).status == "REFUTED"


def test_dual_gate_checks_both_compilation_digests_and_candidate_status():
    g = math_graph(["(6+9)*3"])
    a = committed_pair(g)
    t = committed_pair(g)
    t["independent"]["stem"] = "different statement"
    assert verify_aligned_subgraph_transfer(a, t) is None
    t = committed_pair(g)
    t["alignment"]["independent_result"]["status"] = "UNKNOWN"
    assert verify_aligned_subgraph_transfer(a, t) is None
    assert verify_aligned_subgraph_transfer(None, a) is None


def test_generated_path_ignores_unadmitted_teaching_draft():
    g = math_graph(["(7+4)*5"], stem="There are 7 adults, 4 children and 5 groups.")
    malicious = SolutionStep("shortcut", "answer", "17", "fake")
    altered = replace(g, solution=SolutionGraph((malicious,), ("fake",)))
    dag = synthesize_dag(altered)
    assert dag.solution == synthesize_dag(g).solution
    assert set(dag.public_facts.values()) == {"7", "4", "5"}
    assert {n.kind for n in dag.nodes} >= {"GIVEN","MEANINGFUL_DECISION","TERMINAL_ANSWER"}
    assert all(n.operation != "answer" for n in dag.nodes)
    receipt = check_work_left(dag.solution, dag.public_facts, (), "(7+4)*5",
                              protected_answers=dag.protected_answers)
    assert receipt.blocked


def test_distinct_ordered_outputs_and_joint_dependency_groups():
    g = math_graph(["x", "y"], variables=("x","y"),
                   equations=("x == 2*6", "y == 7+8"), stem="2, 6, 7 and 8.")
    dag = synthesize_dag(g)
    x, y = (dag.nodes_for_origin("constraint", i) for i in range(2))
    with pytest.raises(ValueError):
        dag.certify_reachability(x)
    with pytest.raises(ValueError):
        dag.certify_reachability(x+y)
    path = dag.certify_reachability(x+y, groups=(x,y))
    assert tuple(path["outputs"]) == dag.terminals
    with pytest.raises(ValueError):
        dag.certify_reachability(x+y, groups=(x,y), outputs=dag.terminals[::-1])


@pytest.mark.parametrize("irrelevant", [
    "7+0*(8*9+2)", "7+((8*9+2)-(8*9+2))",
])
def test_cancelled_or_zeroed_substeps_cannot_license_a_terminal(irrelevant):
    a = math_graph(["3*5+1"])
    t = math_graph([irrelevant])
    assert verify_transfer_v3(a,t).status != "VERIFIED"


def test_generic_operation_example_requires_a_mathematical_instance():
    aliases = ["按互斥类别归并"]
    assert _example_for_operation("将3组按互斥类别归并", aliases, symbolic=True)
    assert not _example_for_operation("按互斥类别归并", aliases, symbolic=True)
    assert not _example_for_operation("旧题[345]按互斥类别归并", aliases, symbolic=True)
    assert not _example_for_operation("旧题[345]有3个苹果", aliases, symbolic=True)


def test_projected_work_and_cues_are_bound_to_certificate():
    a = math_graph(["(18+5)*4"], stem="Combine 18 and 5 and repeat 4 times.")
    t = math_graph(["(22+7)*6"], stem="Combine 22 and 7 and repeat 6 times.")
    cert = verify_transfer_v3(a,t)
    assert cert.status == "VERIFIED", cert.reason
    ledger = build_ledger(learner_id="student", target_qid="now", target_stem=t.stem,
                          anchor_qid="then", anchor_stem=a.stem, cached_b="Consider the groups.",
                          transfer=cert)
    dag = synthesize_dag(t, timeout_ms=cert.timeout_ms)
    candidate = "Which quantities belong together?"
    work = check_work_left(dag.solution, dag.public_facts, (), candidate, protected_answers=dag.protected_answers,
                           public_stem=t.stem)
    args = dict(transfer=cert, work=work, cached_b=ledger.cached_b, candidate=candidate,
                no_history_rewrite="Which groups are given?", ledger=ledger, anchor_graph=a, target_graph=t,
                public_stem=t.stem)
    projected, reviewed = project_receipts(**args)
    assert projected["symbolic_relation_proved"] and projected["bridge_cues"] == cert.bridge_cues
    assert reviewed["operation_id"] == cert.operation
    with pytest.raises(ValueError, match="vocabulary"):
        project_receipts(**args, operation_cues=["use an answer"])
    with pytest.raises(ValueError, match="commitment"):
        project_receipts(**{**args, "transfer": {**cert.to_dict(), "operation_cues":["other"]}})


@pytest.mark.parametrize("condition,episode", [
    ("observed_work", "G0-007"), ("outcome_only", "G0-006"), ("outcome_only", "G0-012"),
    ("outcome_only", "G0-023"), ("outcome_only", "G0-032"), ("outcome_only", "G0-033"),
])
def test_sealed_cases_recompute_without_access_to_pedagogical_status(condition, episode):
    folder = Path(__file__).resolve().parents[2] / "gate1_v3/full_v3/checkpoints"
    f = json.loads((folder/condition/(episode+".json")).read_bytes())["formal"]
    a, t = [{key: f[side][key] for key in ("primary","independent","compilation_attempts","alignment")}
            for side in ("anchor","target")]
    cert = verify_aligned_subgraph_transfer(a,t)
    assert cert and cert.status == "VERIFIED", getattr(cert, "reason", None)
    assert cert.domain_witness and cert.subgraph["target_outputs"]
    assert any(q["status"] == "UNSAT" for q in cert.obligations)


def test_place_value_scale_changes_direction():
    a = math_graph(["37*10"], stem="Move the decimal point one place in 37.")
    t = math_graph(["54/100"], stem="Move the decimal point two places in 54.")
    cert = verify_transfer_v3(a,t)
    assert cert.status == "VERIFIED" and cert.operation == "decimal_place_shift"
    assert cert.changed_conditions["place_scale"] and cert.subgraph["target_mapping"]["factor"] == "1/100"


def test_native_strategy_reduction_preserves_signed_objective_and_three_slot_anchor():
    from audit.v3_vceg.v3.formal_v3.ir import ObjectiveSpec
    names = ("s3", "s5", "s7")
    stem = "9 3 5 7 = 8"
    a = math_graph(["s7","s3","s5"], stem=stem,
                   equations=["9+3*s3+5*s5+7*s7==8", *(n+"**2==1" for n in names)])
    a = replace(a, symbols=tuple(SymbolSpec(n,"integer",-1,1) for n in names))
    product = "(1+2*s3)*(1+4*s5)*(1+6*s7)"
    t = math_graph([product], stem=stem, equations=["9+3*(1-2*s3)+5*(1-2*s5)+7*(1-2*s7)==8"])
    t = replace(t, symbols=tuple(SymbolSpec(n,"integer",0,1) for n in names),
                objective=ObjectiveSpec("maximize",product))
    cert = verify_transfer_v3(a,t)
    assert cert.status == "VERIFIED", cert.reason
    assert cert.operation == "signed_balance" and cert.changed_conditions["objective"] == "maximize"
    assert "requested_arity" in cert.changed_conditions
    assert any(q["name"] == "target strategy derived from original graph" for q in cert.obligations)


def test_math_compilation_requires_no_post_alignment_provider_call():
    from audit.v3_vceg.v3.gate1_v3.formal_gen_v3 import compile_math_pair
    calls = []
    def offline_compiler(stage, system, packet):
        assert stage in {"target/primary", "target/independent"}
        calls.append(stage)
        return dict(mode="expression", reason="Multiply the differences.", variables=[], constraints=[],
                    objective=dict(kind="exact",expr=None), requested=["(9-5)*(7-3)"])
    pair = compile_math_pair(offline_compiler,"target","计算：(9-5)×(7-3)。")
    assert calls == ["target/primary","target/independent"]
    assert pair["alignment"]["status"] == "VERIFIED"
    cert = verify_aligned_subgraph_transfer(pair,pair)
    assert cert and cert.status == "VERIFIED"


def test_new_episode_uses_symbolic_work_route_and_replays_native_receipt(monkeypatch):
    from audit.v3_vceg.v3.gate1_v3 import arms_v3
    from audit.v3_vceg.v3.gate1_v3.report_v3 import mutated_transfer
    from audit.v3_vceg.v3.gate1_v3.run_io import frozen_inputs, read, PROTOCOL, HERE
    from audit.v3_vceg.v3.gate1_v3.verify_v3 import verify_release_audits

    key = ("outcome_only","G0-012")
    protocol = read(PROTOCOL)
    public, frozen, items = frozen_inputs(protocol, {key[0]: [key[1]]})
    sealed = read(HERE/"full_v3/checkpoints"/key[0]/(key[1]+".json"))["formal"]
    def compiled(ask, side, stem, options):
        return {k: sealed[side][k] for k in ("primary","independent","alignment","compilation_attempts")}

    class LocalWriter:
        def ask(self, stage, model, system, payload):
            assert "/rewrite/" in stage
            if "checked_instruction" in payload:
                assert "s - 7 * b" not in json.dumps(payload["checked_instruction"])
            return {"abstain":"No local rewrite."}

    monkeypatch.setattr(arms_v3,"compile_math_pair",compiled)
    row = arms_v3.build_episode(public[key[1]],key[0],frozen[key],LocalWriter(),protocol,
                                pipeline_sha256="b"*64)
    assert row["formal"]["transfer"]["status"] == "VERIFIED"
    assert mutated_transfer(row)["status"] == "VERIFIED"
    assert any(p["source"] == "verified_constraint_dag" for p in
               (row["work_context"], *row["work_context"]["additional_paths"]))
    assert verify_release_audits([row], items, frozen)["work_and_math"] == len(row["releases"])
