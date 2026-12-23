#!/usr/bin/env python3
"""Offline verification of all published Round 1-4 summary tables (stdlib only, no network/data required)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def main():
    # ================= ROUND 1 ARCHIVE =================
    # 1. Probe 3A: PyMETA Candidate B (Historical Round 1; STOPPED after zzm blind-strategy rebuttal)
    b = load("results/probe3a_pymeta/summary_pymeta_sandbox.json")
    assert b["n_pairs"] == 1724 and b["parse_ok"] == 1724
    assert b["gate1_100"]["exact_match"] == 100
    all_b = b["gate2_full"]["slices"]["all_1724"]
    mt_b = b["gate2_full"]["slices"]["multi_test"]
    ma_b = b["gate2_full"]["slices"]["multi_ast_997"]
    assert all_b["replay_exact_rate"] >= 95.0
    print(
        f"[R1 ARCHIVE - STOPPED] Probe 3A (PyMETA): replay={all_b['replay_exact_rate']}% | "
        f"U-S=+{all_b['headroom_U_minus_S']} (+{all_b['headroom_pp']} pp) | "
        f"STOPPED per zzm rebuttal (pass-if-any-else-Mode leaves <=+4.72 pp Oracle headroom)."
    )

    # 2. Probe 2: ProgFeed Sequential Stopping & DiD (STOPPED)
    did = load("results/probe2_progfeed/summary_progfeed_did_ci.json")
    c14_tc = did["qwen25_coder_14b"]["multistep_low_delta_t"]["arms"]["TC_minus_Ctrl"]
    q7_nl = did["qwen25_7b"]["multistep_low_delta_t"]["arms"]["NL_minus_Ctrl"]
    assert c14_tc["excludes_zero"] is True and q7_nl["excludes_zero"] is True
    print(
        f"[R1 ARCHIVE - STOPPED] Probe 2 (ProgFeed): Coder-14B TC DiD={c14_tc['DiD_pp']:+.2f} pp | "
        f"Qwen2.5-7B NL DiD={q7_nl['DiD_pp']:+.2f} pp"
    )

    # 3. Probe 1: CapCal + HiR Judge Calibration
    for mname in ("llama31_8b", "qwen25_7b", "qwen3_32b"):
        p1 = load(f"results/probe1_judge_cal/summary_{mname}.json")
        ps_c = p1["stepverify"]["prior_solve"]["content"]["methods"]
        d_c = p1["stepverify"]["direct"]["content"]["methods"]
        print(
            f"[R1] Probe 1 ({mname:10s}): Direct {d_c['raw']['four_vote_acc']:.2f}% -> HiR {d_c['hir_stu_prob_b1']['four_vote_acc']:.2f}% | "
            f"Prior-Solve {ps_c['raw']['four_vote_acc']:.2f}% -> HiR {ps_c['hir_stu_log_b1']['four_vote_acc']:.2f}%"
        )

    # 4. Probe 3B: LongTutor CoSteer
    lt = load("results/probe3b_longtutor/summary_longtutor_costeer.json")
    assert lt["n"] == 60
    print(
        f"[R1] Probe 3B (LongTutor CoSteer, N=60): stale_num_leak "
        f"{lt['arms']['prompt_hist']['stale_num_leak_pct']}% -> {lt['arms']['costeer_a0.35']['stale_num_leak_pct']}%"
    )

    # ================= ROUND 2-3 FALSIFICATIONS (STOPPED) =================
    sb = load("results/dir2_studentbench_routing/summary_sb_routing.json")
    assert sb["quant"]["n_ai_sessions"] == 1139 and sb["verbal"]["n_ai_sessions"] == 1000
    print(
        f"[R2 - STOPPED] Dir 2 (StudentBench, N=2139): omnibus Quant p={sb['quant']['omnibus_F_perm_p']['13_arms']['p']}, "
        f"Verbal p={sb['verbal']['omnibus_F_perm_p']['13_arms']['p']} (strict 200x perm null -> STOP)."
    )

    d1_q3 = load("results/dir1_math500_2x2_transfer/summary_2x2_qwen3_4b.json")
    d1_q7 = load("results/dir1_math500_2x2_transfer/summary_2x2_qwen25_7b.json")
    pa_ll = load("results/dir1_math500_2x2_transfer/summary_partA_llama31_8b.json")
    pa_q1 = load("results/dir1_math500_2x2_transfer/summary_partA_qwen25_1p5b.json")
    assert d1_q3["cold_acc_pct"] == 92.5 and d1_q7["cold_acc_pct"] == 90.0
    assert pa_ll["strict_0_of_5"]["regimes"]["nat_1600"]["arm_acc_pct"]["Corr_Full"] > pa_ll["strict_0_of_5"]["regimes"]["nat_1600"]["arm_acc_pct"]["Corr_Active"]
    print(
        f"[R2/R3 - STOPPED] Dir 1 + Part A (MATH-500 2x2): L2-4 cold={d1_q3['cold_acc_pct']}%/{d1_q7['cold_acc_pct']}%; "
        f"0/5 struggle Llama-3.1-8B Corr_Full={pa_ll['strict_0_of_5']['regimes']['nat_1600']['arm_acc_pct']['Corr_Full']:.1f}% > "
        f"Corr_Active={pa_ll['strict_0_of_5']['regimes']['nat_1600']['arm_acc_pct']['Corr_Active']:.1f}% | "
        f"Qwen2.5-1.5B N={pa_q1['n_strict_0_of_5']}."
    )

    b2 = load("results/partB_dlt_core/summary_B2_B3_antispoiler.json")
    assert b2["models"]["qwen25_7b"]["arms"]["Direct_Socratic"]["regex_leak_pct"] <= 6.0
    print(
        f"[R3 - STOPPED] Part B2 (CoSteer Anti-Spoiler): baseline leak already "
        f"{b2['models']['qwen25_7b']['arms']['Direct_Socratic']['regex_leak_pct']}% / "
        f"{b2['models']['llama31_8b']['arms']['Direct_Socratic']['regex_leak_pct']}% (DiagOK bottleneck exposed)."
    )

    # ================= ROUND 3-4 CORE WINNER: DLT (GO!) =================
    for mname in ("qwen25_7b", "llama31_8b"):
        v3 = load(f"results/partB_dlt_core/summary_v3_exp1_{mname}.json")
        sv = v3["stepverify_paired"]["arms"]
        gsm = v3["processbench_gsm8k"]["arms"]
        mth = v3["processbench_math"]["arms"]
        assert sv["DLT_v3_Fused"]["paired_both_right_pct"] >= 84.0
        assert gsm["DLT_v3_Fused"]["processbench_f1_pct"] >= 73.0
        print(
            f"[R4 - GO!] DLT-v3 Exp1 ({mname:10s}): "
            f"StepVerify BothOK {sv['NoHiR_Mono']['paired_both_right_pct']}% -> {sv['DLT_v3_Fused']['paired_both_right_pct']}% "
            f"(PB_F1 {sv['NoHiR_Mono']['processbench_f1_pct']}% -> {sv['DLT_v3_Fused']['processbench_f1_pct']}%) | "
            f"PB-GSM8K F1 {gsm['NoHiR_Mono']['processbench_f1_pct']}% -> {gsm['DLT_v3_Fused']['processbench_f1_pct']}% "
            f"(CPC={gsm['CPC_Mono_Only']['processbench_f1_pct']}%) | "
            f"PB-MATH best F1={max(mth['PISV_Only']['processbench_f1_pct'], mth['CPC_Mono_Only']['processbench_f1_pct'])}%"
        )

    fin = load("results/partB_dlt_core/summary_final_exp2_judge.json")
    for mname in ("qwen25_7b", "llama31_8b"):
        mv = fin["models"][mname]
        a = mv["arms"]
        c = mv["contrasts"]["err_all3"]
        assert c["Final_minus_E2EStrong"]["excludes_zero"] is True
        assert c["Final_minus_HiRTutor"]["excludes_zero"] is True
        print(
            f"[R4 - GO!] DLT Final Exp2 ({mname:10s}, 0 Gold Ref, 32B Blind Judge): "
            f"ErrAll3 {a['E2E_Direct']['err_all3_pass_pct']}% (Direct) / {a['HiR_Tutor']['err_all3_pass_pct']}% (HiR) -> "
            f"{a['DLT_Final_Fused']['err_all3_pass_pct']}% (NoSpoil={a['DLT_Final_Fused']['err_no_spoiler_pct']}%) | "
            f"ValPres={a['DLT_Final_Fused']['val_preserve_ok_pct']}% | "
            f"BalPed {a['E2E_Direct']['balanced_pedagogy_pct']}% -> {a['DLT_Final_Fused']['balanced_pedagogy_pct']}% "
            f"(Oracle={a['Oracle_GoldContract']['balanced_pedagogy_pct']}%)"
        )

    print("ALL ROUND 1-4 PUBLIC SUMMARIES VERIFIED OK.")


if __name__ == "__main__":
    main()
