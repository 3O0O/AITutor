"""Bind a development receipt to this package and its local verifier dependencies."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = (
    "open_domain_screen.py", "open_python_wire.py", "roundtrip_audit.py", "cross_paradigm_align.py",
    "open_domain.py", "open_decision.py", "model_json.py", "writer_cfg.py", "writer_benchmark.py",
    "public_relation.py", "sealed_projection.py", "affine_system.py",
    "rate_frames.py", "ledger_frames.py", "bounded.py", "public_cache.py", "pilot128.py", "manifest.py", "semantic_plans.py",
    "pilot_rm.py", "evaluate_pilot128.py", "release.py",
    "__init__.py", "slot_schema.py", "request_contract.py", "declarative.py",
    "event_sim_wire.py", "fidelity.py", "feasibility.py", "port.py", "english_edit.py",
    "port_grammar.py", "controls.py", "rollout.py", "wave3_diagnostic.py", "run.py",
    "history.py", "tasks.py", "wave3_hash.py", "eduardo.py", "wave5_wire.py",
    "wave5_cohort.py", "wave7_grounding.py", "wave9_compiler.py", "wave11_ir.py",
    "wave11_alignment.py", "wave11_decision.py", "wave10_grouping.py", "wave12_literals.py",
    "wave12_grounding.py", "wave13_tex.py", "wave14_slots.py", "wave15_targets.py",
    "wave15_coordinates.py", "wave15_scope.py", "wave17_grounding.py",
)
CORE = {
    "formal_v3": ("__init__", "dag_solution_graph", "dual_align_v3", "ir", "sandbox_solver",
                  "subgraph_transfer", "transfer_verify_v3", "work_left_guard", "normalized_v2_adapter",
                  "verbal_setup", "work_left_replay"),
    "epistemic_v3": ("__init__", "discourse_rewriter", "whole_text_auditor", "evidence_ledger", "value_and_risk_gate"),
    "gate1_v3": ("__init__", "compiler_admission", "compiler_contracts", "factor_grounding",
                 "analogy_r3", "formal_gen_v3", "overlap_instruction", "pedagogy_flow",
                 "run_io", "transport_v3", "bridge", "flat_math_v3", "pedagogy_r3", "projection_v3", "rewrite_gen_v3"),
    "p1_supply_24": ("p1_arms", "p1_context"),
}


def manifest():
    paths = [ROOT / name for name in FILES]
    v3 = ROOT.parents[1]
    paths.extend(v3 / package / (file + '.py') for package, files in CORE.items() for file in files)
    return {str(p.relative_to(v3)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def code_hash():
    return hashlib.sha256(json.dumps(manifest(), sort_keys=True, separators=(',', ':')).encode()).hexdigest()
