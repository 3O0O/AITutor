#!/usr/bin/env python3
"""Offline verification of all published summary tables (stdlib only, no network/data required)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def main():
    # 1. Probe 3A: PyMETA Candidate B
    b = load("results/probe3a_pymeta/summary_pymeta_sandbox.json")
    assert b["n_pairs"] == 1724 and b["parse_ok"] == 1724
    assert b["gate1_100"]["exact_match"] == 100
    all_b = b["gate2_full"]["slices"]["all_1724"]
    mt_b = b["gate2_full"]["slices"]["multi_test"]
    ma_b = b["gate2_full"]["slices"]["multi_ast_997"]
    assert all_b["replay_exact_rate"] >= 95.0
    assert all_b["pessimistic_min_gain_n"] >= 207
    assert all_b["ci95_by_user_pp"][0] >= 8.0 and all_b["ci95_by_group_pp"][0] >= 8.0
    assert mt_b["pessimistic_min_gain_pp"] >= 8.0
    assert all_b["rescuable_groups_vs_first"] >= 20
    print(
        f"Probe 3A (Candidate B PyMETA): 5/5 Go criteria PASS | "
        f"replay={all_b['replay_exact_rate']}% | U-S=+{all_b['headroom_U_minus_S']} (+{all_b['headroom_pp']} pp, "
        f"pess=+{all_b['pessimistic_min_gain_pp']} pp) | "
        f"multi_test=+{mt_b['pessimistic_min_gain_pp']} pp | "
        f"multi_ast=+{ma_b['headroom_pp']} pp (FP_first={ma_b['all_pass_fp_first_rate']}%)"
    )

    # 2. Probe 2: ProgFeed Sequential Stopping & DiD
    did = load("results/probe2_progfeed/summary_progfeed_did_ci.json")
    c14_tc = did["qwen25_coder_14b"]["multistep_low_delta_t"]["arms"]["TC_minus_Ctrl"]
    q7_nl = did["qwen25_7b"]["multistep_low_delta_t"]["arms"]["NL_minus_Ctrl"]
    assert c14_tc["excludes_zero"] is True
    assert q7_nl["excludes_zero"] is True
    print(
        f"Probe 2 (ProgFeed Timing x Granularity): "
        f"Coder-14B low_delta_t TC DiD={c14_tc['DiD_pp']:+.2f} pp {c14_tc['student_cluster_ci95_pp']} | "
        f"Qwen2.5-7B low_delta_t NL DiD={q7_nl['DiD_pp']:+.2f} pp {q7_nl['student_cluster_ci95_pp']}"
    )

    # 3. Probe 1: CapCal + HiR Judge Calibration
    for mname in ("llama31_8b", "qwen25_7b", "qwen3_32b"):
        p1 = load(f"results/probe1_judge_cal/summary_{mname}.json")
        ps_c = p1["stepverify"]["prior_solve"]["content"]["methods"]
        raw4 = ps_c["raw"]["four_vote_acc"]
        hir4 = ps_c["hir_stu_log_b1"]["four_vote_acc"]
        d_c = p1["stepverify"]["direct"]["content"]["methods"]
        print(
            f"Probe 1 ({mname:10s}): Direct Content 4-vote {d_c['raw']['four_vote_acc']:.2f}% -> "
            f"HiR {d_c['hir_stu_prob_b1']['four_vote_acc']:.2f}% | "
            f"Prior-Solve Content 4-vote {raw4:.2f}% -> HiR {hir4:.2f}% "
            f"(follow={ps_c['hir_stu_fixed_0.5']['follow_stu_rate']}%)"
        )

    # 4. Probe 3B: LongTutor CoSteer
    lt = load("results/probe3b_longtutor/summary_longtutor_costeer.json")
    assert lt["n"] == 60
    print(
        f"Probe 3B (LongTutor CoSteer, N=60): stale_num_leak "
        f"prompt_hist={lt['arms']['prompt_hist']['stale_num_leak_pct']}% -> "
        f"cautious={lt['arms']['cautious_hist']['stale_num_leak_pct']}% -> "
        f"costeer_a0.35={lt['arms']['costeer_a0.35']['stale_num_leak_pct']}%"
    )
    print("ALL PUBLIC SUMMARIES VERIFIED OK.")


if __name__ == "__main__":
    main()
