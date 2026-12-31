#!/usr/bin/env python3
"""Check the proposed Git snapshot, including unchanged tracked files, before push."""
import argparse
import hashlib
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
# Whole historical trees are immutable. Compare Git tree IDs without traversing
# these archives. A checkout built just from the release paths may omit them.
ARCHIVES = {
    "audit": "cbf9126cbbdbe2add6a086c1b89b7ed0df02d48f",
    "option1": "96f326542d951a4793114e5a49b0ae279246c7e3",
}
APPROVED = frozenset("""
.gitignore
README.md
knowledge_base/long_horizon_aitutor/01_benchmarks_and_datasets.md
knowledge_base/long_horizon_aitutor/02_rivals_and_ts_methods.md
knowledge_base/long_horizon_aitutor/03_workspace_experiments_autopsy.md
knowledge_base/long_horizon_aitutor/04_raw_failure_cases.md
knowledge_base/long_horizon_aitutor/05_route_comparison_ready.md
knowledge_base/long_horizon_aitutor/06_story3_validation_protocol.md
knowledge_base/long_horizon_aitutor/07_novelty_and_collision_audit.md
knowledge_base/long_horizon_aitutor/INDEX.md
paper/figures/build_fig1_method.py
paper/figures/fig1_m2_method/build_fig1_ccfa.py
paper/figures/fig1_m2_method/edges.csv
paper/figures/fig1_m2_method/fig1_m2_method.pdf
paper/figures/fig1_m2_method/fig1_m2_method.svg
paper/figures/fig1_m2_method/manifest.json
paper/figures/fig1_method_architecture.pdf
paper/figures/fig1_method_architecture.png
requirements-fig5.txt
validation_story3/README_COLLABORATOR_910B.md
validation_story3/analysis/README.md
validation_story3/analysis/analyze_e1_cif.py
validation_story3/analysis/analyze_e2_onion.py
validation_story3/analysis/analyze_e3a_bridge_and_d3.py
validation_story3/analysis/analyze_stage1_d1.py
validation_story3/analysis/build_teacher_blind_packet.py
validation_story3/analysis/common.py
validation_story3/analysis/localize_teacher_packet_zh.py
validation_story3/analysis/plotting.py
validation_story3/analysis/teacher_packet.html
validation_story3/analysis/teacher_packet_zh.html
validation_story3/cluster_runners/JUDGES.md
validation_story3/cluster_runners/README.md
validation_story3/cluster_runners/common_vllm.py
validation_story3/cluster_runners/e1.py
validation_story3/cluster_runners/e2.py
validation_story3/cluster_runners/gpu_uuid_monitor.py
validation_story3/cluster_runners/math_answers.py
validation_story3/cluster_runners/run_d1_faithfulness_and_mini_e1.py
validation_story3/cluster_runners/run_d2_rollouts.py
validation_story3/cluster_runners/run_d3_cost_parity.py
validation_story3/cluster_runners/run_e1_prelocator.py
validation_story3/cluster_runners/run_h100_judge_worker.py
validation_story3/cluster_runners/sbatch_d1_stage1.sh
validation_story3/cluster_runners/sbatch_d2_probe_and_shard.sh
validation_story3/cluster_runners/sbatch_d3_cost_parity.sh
validation_story3/cluster_runners/sbatch_g1_qwen32b.sh
validation_story3/cluster_runners/sbatch_g2_mistral24b.sh
validation_story3/cluster_runners/tests/__init__.py
validation_story3/cluster_runners/tests/test_d2.py
validation_story3/cluster_runners/tests/test_d3.py
validation_story3/cluster_runners/tests/test_engine.py
validation_story3/cluster_runners/tests/test_judge_v2.py
validation_story3/cluster_runners/tests/test_judges.py
validation_story3/cluster_runners/tests/test_monitor.py
validation_story3/cluster_runners/tests/test_prelocator.py
validation_story3/cluster_runners/tests/test_runners_unit.py
validation_story3/cluster_runners/tests/test_sandbox.py
validation_story3/cluster_runners/tests/test_stage1_v2.py
validation_story3/contract_v1/cohort_manifest.json
validation_story3/contract_v1/decision_matrix.json
validation_story3/contract_v1/event_and_label_schema.json
validation_story3/contract_v1/runtime_and_final_judge_matrix.json
validation_story3/contract_v1/simulator_faithfulness_gate.json
validation_story3/contract_v1/teacher_annotation_rubric.json
validation_story3/reports/OVERNIGHT_REPORT_20261223.md
validation_story3/reports/figures/fig1_e1_cif.png
validation_story3/reports/figures/fig2_e2_onion.png
validation_story3/reports/figures/fig2_e2_onion_auto.png
validation_story3/requirements-analysis.txt
validation_story3/schemas/companion_manifest.schema.json
validation_story3/schemas/contract_v1_schema.json
validation_story3/scripts/check_release_allowlist.py
validation_story3/scripts/day0_910b_preflight.py
validation_story3/scripts/generate_synthetic_companion.py
validation_story3/scripts/validate_companion_inputs.py
validation_story3/tests/test_analysis_suite.py
validation_story3/tests/test_companion_inputs.py
validation_story3/tests/test_day0_preflight.py
v2_overnight/PROJECT_OVERVIEW_AND_MONITORING_GUIDE.md
v2_overnight/README_OVERNIGHT_V2.md
v2_overnight/__init__.py
v2_overnight/backends.py
v2_overnight/budget_controller.py
v2_overnight/calibration_and_stats.py
v2_overnight/event_resolver.py
v2_overnight/features.py
v2_overnight/goal_spec.py
v2_overnight/launch_overnight_910b.sh
v2_overnight/manifests/manifest_v2_500.json
v2_overnight/math_verifier.py
v2_overnight/math_core.py
v2_overnight/segments.py
v2_overnight/submission.py
v2_overnight/tests/test_v23_acceptance.py
v2_overnight/prepare_manifest.py
v2_overnight/provenance_ledger.py
v2_overnight/run_overnight_v2.py
v2_overnight/schemas.py
v2_overnight/tests/test_controller_and_pipeline.py
v2_overnight/tests/test_core_invariants.py
v2_overnight/trajectory_estimator.py
AGENTS.md
COLLABORATOR_METHOD_GUIDE_V6_1.md
HANDOFF_2026_12_31.md
v4_multiturn/ENGINE.md
v4_multiturn/__init__.py
v4_multiturn/analyzer.py
v4_multiturn/audit_v4.py
v4_multiturn/client.py
v4_multiturn/controller.py
v4_multiturn/data/DATA_REPORT.md
v4_multiturn/data/build_eedi.py
v4_multiturn/data/build_stress.py
v4_multiturn/data/build_tm_bridge.py
v4_multiturn/data/validation_v42/build.py
v4_multiturn/data/validation_v42/rubric_v2.md
v4_multiturn/grading.py
v4_multiturn/policies.py
v4_multiturn/prepare_data.py
v4_multiturn/prompts.py
v4_multiturn/render_prompts.py
v4_multiturn/rendered_prompts_v42.md
v4_multiturn/reports/weak_probe_screen_REPORT.md
v4_multiturn/rollout.py
v4_multiturn/runs/validation_v42/scripts/eval_val32.py
v4_multiturn/serve_v4_router.py
v4_multiturn/state.py
v4_multiturn/storage.py
v4_multiturn/tests/test_grading.py
v4_multiturn/tests/test_v4_engine.py
v4_multiturn/track_b_runner.py
v5_error_intervention/README.md
v5_error_intervention/b5_router.py
v5_error_intervention/blind_eval.py
v5_error_intervention/build_benchmark.py
v5_error_intervention/cases.py
v5_error_intervention/exact_math.py
v5_error_intervention/policies.py
v5_error_intervention/prompts.py
v5_error_intervention/render_prompts.py
v5_error_intervention/rendered_prompts_v5.md
v5_error_intervention/runner.py
v5_error_intervention/tests/fixture_v5.py
v5_error_intervention/tests/test_v5_engine.py
v5_error_intervention/verifier.py
v6_closed_loop/README.md
v6_closed_loop/__init__.py
v6_closed_loop/analyzer_v6.py
v6_closed_loop/arithmetic_evidence.py
v6_closed_loop/common.py
v6_closed_loop/diagnostics_v61.py
v6_closed_loop/eval_v6.py
v6_closed_loop/legacy/__init__.py
v6_closed_loop/legacy/analyzer_v6.py
v6_closed_loop/legacy/policies_v6.py
v6_closed_loop/legacy/prompts_v6.py
v6_closed_loop/policies_v6.py
v6_closed_loop/prompt_examples.json
v6_closed_loop/prompts_v6.py
v6_closed_loop/render_prompts_v6.py
v6_closed_loop/rendered_prompts_v6.md
v6_closed_loop/rendered_prompts_vanilla_bo5.md
v6_closed_loop/reports/rubric_stage1_track_b.md
v6_closed_loop/reports/rubric_stage2_track_b.md
v6_closed_loop/reports/rubric_v2_track_a.md
v6_closed_loop/reports/sanity_check_4_v61_comparison.md
v6_closed_loop/reports/step2_track_a_edu8_scoreboard.md
v6_closed_loop/reports/step2_track_a_edu8_summary.json
v6_closed_loop/reports/step2_track_a_qwen8_scoreboard.md
v6_closed_loop/reports/step2_track_a_qwen8_summary.json
v6_closed_loop/reports/step2_track_b_eedi32_scoreboard.md
v6_closed_loop/reports/step2_track_b_eedi32_summary.json
v6_closed_loop/rollout_v6.py
v6_closed_loop/sanity_check_4.py
v6_closed_loop/slice_check_5.py
v6_closed_loop/step1_report_v61.md
v6_closed_loop/step2_eval.py
v6_closed_loop/step2_runner.py
v6_closed_loop/tests/__init__.py
v6_closed_loop/tests/public_fixtures.py
v6_closed_loop/tests/quote_examples.json
v6_closed_loop/tests/test_eval_v6.py
v6_closed_loop/tests/test_hold_repair.py
v6_closed_loop/tests/test_parallel_v2.py
v6_closed_loop/tests/test_rollout_v6.py
v6_closed_loop/tests/test_sanity_v61.py
v6_closed_loop/tests/test_step2_runner.py
v6_closed_loop/tests/test_track_b_v6.py
v6_closed_loop/tests/test_v61_policy.py
v6_closed_loop/tests/test_v6_closed_loop.py
v6_closed_loop/track_b_v6.py
ccfa-workfiles/experiments/full-scale-protocol/peer_verbatim_experiment_design.md
ccfa-workfiles/literature/pedagogical-closed-loop-audit/novelty_and_collision_audit.md
ccfa-workfiles/paper-blueprint/after-the-hint/PAPER_STORY_AND_FIGURES.md
ccfa-workfiles/paper-blueprint/after-the-hint/plot_fig1.py
ccfa-workfiles/sync/EXPERIMENT_LEDGER.json
ccfa-workfiles/sync/EXPERIMENT_TO_PAPER.md
ccfa-workfiles/sync/PAPER_TO_EXPERIMENT.md
docs/handoff_2026-12-31/01_sample_size_variance_audit_N_vs_K.md
docs/handoff_2026-12-31/02_staged_blueprint_maximal_reference.md
docs/handoff_2026-12-31/03_FINAL_LOCKED_PLAN_V3_pyramid_320_160_100_and_acceleration.md
verify_public.py
v7_full_eval/COLLABORATOR_910B_RUNBOOK_V7.md
v7_full_eval/README.md
v7_full_eval/audit_v7.py
v7_full_eval/blind_v7.py
v7_full_eval/boundary_probe_v7.py
v7_full_eval/campaign_v7.py
v7_full_eval/collaborator_910b_v7.py
v7_full_eval/dag_cache_v7.py
v7_full_eval/engine_v7.py
v7_full_eval/eye_v7.py
v7_full_eval/gate3_benchmark.py
v7_full_eval/grading_v7.py
v7_full_eval/inspect_eye_v7.py
v7_full_eval/offline_judge_v7.py
v7_full_eval/parity_v7.py
v7_full_eval/peer_v7.py
v7_full_eval/policies_v7.py
v7_full_eval/prepare_shards_v7.py
v7_full_eval/prompts_v7.py
v7_full_eval/protocol_v7.py
v7_full_eval/pytest.ini
v7_full_eval/registry/dev_protocol.json
v7_full_eval/registry/prompt_index.json
v7_full_eval/registry/v3_shard_registry.json
v7_full_eval/render_prompts_v7.py
v7_full_eval/rendered_prompts_v7.md
v7_full_eval/replay_grading_v7.py
v7_full_eval/report_gate3_v7.py
v7_full_eval/reports/V7_910B3_PREFLIGHT_RECEIPT_20270101.md
v7_full_eval/reports/v7_910b3_preflight_summary.json
v7_full_eval/review_v7.py
v7_full_eval/role_pollution_v7.py
v7_full_eval/serve_v7.py
v7_full_eval/serving_receipt_v7.py
v7_full_eval/smoke_v7.py
v7_full_eval/sweep_host_v7.py
v7_full_eval/telemetry_v7.py
v7_full_eval/tests/test_blind_v7.py
v7_full_eval/tests/test_campaign_v7.py
v7_full_eval/tests/test_collaborator_v7.py
v7_full_eval/tests/test_engine_v7.py
v7_full_eval/tests/test_gate3_v7.py
v7_full_eval/tests/test_grading_v7.py
v7_full_eval/tests/test_live_contract_v7.py
v7_full_eval/tests/test_offline_judge_v7.py
v7_full_eval/tests/test_policies_v7.py
v7_full_eval/tests/test_protocol_v7.py
v7_full_eval/tests/test_report_v7.py
v7_full_eval/tests/test_shards_v7.py
v7_full_eval/verify_recovery_v7.py
v7_full_eval/verify_sweep_v7.py
v7_full_eval/wal_v7.py
v7_full_eval/wave_v7.py
""".split())
# Existing non-text artwork cannot be replaced with arbitrary binary payloads.
ART = {
    "paper/figures/fig1_m2_method/fig1_m2_method.pdf": "df7646da0c62ed4a9829c73981cf9821146c1ee83a7f1f8302f7d29eb0e3ab3e",
    "paper/figures/fig1_m2_method/fig1_m2_method.svg": "26721d426253018763d7bdb59633faba4981c7fe7c9e2a00c485292381deb389",
    "paper/figures/fig1_method_architecture.pdf": "95cd2c3e6d18a65eb3670080640ef1d0d31843aad9d1fa2ff6194ce87b528f94",
    "paper/figures/fig1_method_architecture.png": "c5acde36c53e1730e4f31f36ee671d4744877e637ab8025e4588b7fe118c1fa7",
    "validation_story3/reports/figures/fig1_e1_cif.png": "1ef85b6cb13b00b93f86b4680a4bb414210b1a1cd7d6bfe9bbce673156c653b1",
    "validation_story3/reports/figures/fig2_e2_onion.png": "1961189271e9ab9ce240a2f7b56ae9e364020c379857f3098cca822acf14a93a",
    "validation_story3/reports/figures/fig2_e2_onion_auto.png": "bb18e422995d459cbf4dfa795c177104235b897b1cb8ce1602a40a74b2443ad7"
}
SENSITIVE = re.compile(
    r"z{2}m|/U[s]ers/|b[d]aa|/data/share[_]weight|(?<!\d)122(?:[5-8]\d\d|9[0-8]\d|99[0-2])(?!\d)"
    r"|\b(?:api[_-]?key|access[_-]?token|password|passwd|secret)\s*=\s*[\w+/.-]{8,}\s*$"
    r"|[-]{5}BEGIN [^-\n]*PRIVATE KEY|(?:ssh-(?:rsa|ed25519)|ecdsa-sha2-\S+)\s+AAAA"
    r"|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\b(?:sk-|gh[pousr]_|github_pat_|(?-i:hf_)|xox[baprs]-)[\w-]{20,}"
    r"|\b(?:api[_-]?key|secret|password|passwd|access[_-]?token|private[_-]?key)[\"']?\s*[:=]\s*"
    r"[\"'][^\s\"'{}$]{6,}[\"']|\bBearer\s+[A-Za-z0-9_.-]{12,}|://[^/\s:@]+:[^\s/@]+@",
    re.I | re.M,
)
ADDRESS = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])|(?<!\w)(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?!\w)", re.I)
LEDGER = re.compile(r'^\s*\{.*"(?:dialogue_id|event_id|student_id|family_id|participant_id|prompt_hash|sealed_truth)"\s*:', re.M)


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def has_records(name, text):
    for line in text.splitlines():
        if not LEDGER.search(line):
            continue
        if name.endswith(".py"):
            # Allow source expressions such as dict comprehensions in synthetic tests.
            try:
                json.loads(line.strip().rstrip(","))
            except ValueError:
                continue
        return True
    return False


def check_text(name, data):
    text = data.decode("utf8")
    if name == "v2_overnight/manifests/manifest_v2_500.json":
        expected = (
            "6ee05cb4502309a34c62cbe889d876ebb"
            "23420d68066a91e940c0fffaf6924f2"
        )
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Unreviewed V2 manifest")
        digest = json.loads(text)["items"][337]["problem_sha256"]
        text = text.replace(digest, "0" * 64, 1)
    if "\0" in text or SENSITIVE.search(text) or has_records(name, text):
        raise ValueError("Sensitive content or embedded ledger in " + name)
    for match in ADDRESS.finditer(text):
        if match.group() == ":" * 2 and text[match.end():].startswith("-"):
            continue  # Python reverse slice
        try:
            ipaddress.ip_address(match.group())
        except ValueError:
            continue
        raise ValueError("Network address in " + name)
    if name.endswith(".json"):
        doc = json.loads(text)
        if not isinstance(doc, dict):
            raise ValueError("Expected a schema or projected contract in " + name)
    placeholders = ["__PAGES__", "__PRESENTATION__", "__ID__", "__RUBRIC__", "__FIELDS__", "__SCHEDULE__"]
    if name.endswith("_zh.html"):
        placeholders.append("__ZH__")
    if name.endswith(".html") and (any(key not in text for key in placeholders) or re.search(
            r'<(?:script|img|iframe|link)\b[^>]*\b(?:src|href)\s*=', text, re.I)):
        raise ValueError("Expected an offline template in " + name)


def entries(tree, recursive=False):
    args = ["ls-tree", "-z"]
    if recursive:
        args.append("-r")
    for row in git(*args, tree).split(b"\0"):
        if row:
            meta, path = row.split(b"\t", 1)
            mode, kind, oid = meta.decode().split()
            yield path.decode(), mode, kind, oid


def snapshot(tree):
    files = {}
    archives = set()
    for root, mode, kind, oid in entries(tree):
        if root in ARCHIVES:
            archives.add(root)
            if kind != "tree" or oid != ARCHIVES[root]:
                raise ValueError("Changed historical tree")
        elif kind == "tree" and root in {"knowledge_base", "paper", "validation_story3", "v2_overnight",
                                        "v4_multiturn", "v5_error_intervention", "v6_closed_loop", "ccfa-workfiles", "docs", "v7_full_eval"}:
            for sub, mode, kind, blob in entries(oid, recursive=True):
                files[root + "/" + sub] = (mode, kind, blob)
        else:
            files[root] = (mode, kind, oid)
    if archives and archives != ARCHIVES.keys():
        raise ValueError("Partial archive in Git snapshot")
    if set(files) != APPROVED:
        raise ValueError(f"Unexpected tracked files: {len(files.keys() - APPROVED)}, "
                         f"missing required files: {sorted(APPROVED - files.keys())}")
    return files


def check():
    # Inspect the proposed release (including unchanged tracked files).
    files = snapshot(git("write-tree").decode().strip())
    for name, (mode, kind, oid) in sorted(files.items()):
        if mode not in ("100644", "100755") or kind != "blob":
            raise ValueError("Link or non-file in release: " + name)
        path = ROOT / name
        if path.is_symlink() or any((ROOT / p).is_symlink() for p in Path(name).parents):
            raise ValueError("Symlink in release path")
        data = git("cat-file", "blob", oid)
        if not data.strip() or not path.is_file() or path.read_bytes() != data:
            raise ValueError("Empty, missing or unstaged content: " + name)
        if name in ART:
            if hashlib.sha256(data).hexdigest() != ART[name]:
                raise ValueError("Unreviewed artwork: " + name)
        else:
            check_text(name, data)
    subprocess.run([sys.executable, "-B", str(ROOT / "verify_public.py")], check=True)
    print(f"Allowlist PASS | {len(files)} reviewed paths | 6 contracts | 2 teacher templates | no leak matches")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        check()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit("Allowlist FAIL | " + str(exc))
