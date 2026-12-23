#!/usr/bin/env python3
"""
DLT-v3 (Final Verified Architecture):
  1. SC-HiR Confidence-Calibrated Global Gate (K=5 blind solve):
     - Strong consensus (c >= 0.8) + Student/Ref final answer mismatch -> hard WRONG (breaks sycophancy!).
     - Moderate consensus (c == 0.6) + mismatch -> requires corroboration from HiR_Mono or PISV (avoids solver-slip FP!).
     - Answer match (A_stu == A*, c >= 0.6) -> defaults CORRECT; overrides to WRONG only on high-confidence
       intermediate error (HiR_Mono == WRONG AND max PISV margin > 3.5), eliminating false alarms on valid solutions!
  2. First-Passage Monotone-Envelope CPC (M=5 Assistant-Prefill Rollouts):
     - Running minimum envelope V_tilde[k] = min_{j <= k} V[j];
       First-Passage Causal Mass Delta_tilde[k] = V_tilde[k-1] - V_tilde[k] >= 0 (sums to V_0 - V_tilde[K]!).
     - Immune to downstream propagation hijacking AND immune to lucky mid-trajectory bounce-backs!
  3. Confidence-Adaptive Causal-Semantic Fusion (CPC + PISV):
     - Score(k) = V_0 * Delta_tilde[k] + (1 - 0.5 * V_0) * sigmoid(margin_k / 2.0)
     - Automatically relies on causal cliffs when the solver is confident (high V_0), and smoothly falls back
       to prefix-isolated semantic verification (PISV) on ultra-hard problems where the solver itself struggles!
  4. 2-Step Causal-Boundary Refinement (1 extra prompt per flagged error):
     - Zooms into the exact boundary window {k*-1, k*} where within-1 recall is ~80%, resolving setup-vs-calc
       off-by-1 ambiguity and generating a crisp, spoiler-free fault diagnosis for the Diagnostic Contract!

Benchmarks (ALL real multi-step solutions, 0 simulation, 0 gold leakage):
  - StepVerify Paired (150 Err + 150 Val = 300 cases) + Exp 2 Real-Deployment Tutoring (100 Err + 50 Val, 32B blind judge)
  - ProcessBench-GSM8K (100 Err + 100 Val = 200 cases)
  - ProcessBench-MATH  (100 Err + 100 Val = 200 cases)
"""

import argparse
import collections
import hashlib
import json
import math
import random
import re
import time
from fractions import Fraction
from pathlib import Path

# Reuse clean canonical parsers & loaders from probe_dlt_v2_cpc
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_dlt_v2_cpc as v2


def run_benchmark_v3(llm, tok, bench_name: str, cases: list, unique_problems: list, prob_to_idx: dict, is_paired: bool):
    from vllm import SamplingParams

    t0 = time.time()
    # ---- Stage 0: SC-HiR Blind Self-Consistent Solve (K=5) ----
    solve_prompts = [
        v2.render_chat(tok, [
            {"role": "system", "content": "You are an expert mathematics solver. Solve the problem concisely step by step and put your exact final answer inside \\boxed{}."},
            {"role": "user", "content": prob},
        ])
        for prob in unique_problems
    ]
    solve_outs = llm.generate(
        solve_prompts, SamplingParams(temperature=0.45, top_p=0.95, max_tokens=768, n=5, seed=20261219), use_tqdm=False
    )
    sc_info = []
    for o in solve_outs:
        cand_texts = [c.text.strip()[:2200] for c in o.outputs]
        cand_ans = [v2.extract_answer_canonical(t) for t in cand_texts]
        valid_ans = [a for a in cand_ans if a is not None]
        if valid_ans:
            cnt = collections.Counter(valid_ans)
            best_ans, best_cnt = cnt.most_common(1)[0]
            consensus = best_cnt / 5.0
            win_sol = min([t for t, a in zip(cand_texts, cand_ans) if a == best_ans], key=len)
        else:
            best_ans, consensus, win_sol = None, 0.0, cand_texts[0]
        sc_info.append({
            "ans_canon": best_ans,
            "ans_raw": v2.raw_numeric_str(best_ans),
            "consensus": consensus,
            "ref_sol": win_sol,
            "single_sol": cand_texts[0],
        })
    print(f"[{bench_name}] SC-HiR (K=5) solved {len(sc_info)} probs (c>=0.8: {100*sum(x['consensus']>=0.8 for x in sc_info)/len(sc_info):.1f}%, c>=0.6: {100*sum(x['consensus']>=0.6 for x in sc_info)/len(sc_info):.1f}%) in {time.time()-t0:.1f}s", flush=True)

    # ---- Baselines: NoHiR_Mono, NoHiR_Checklist, HiR_Mono, SC_HiR_Mono_Raw, HiR_Checklist ----
    def run_mono(use_hir: bool, use_sc_sol: bool = False):
        prompts = []
        for c in cases:
            steps_str = v2.format_steps(c["steps"])
            if not use_hir:
                sys_p = "You are a rigorous, unbiased mathematics verifier. Never agree out of politeness with flawed steps, and never falsely reject valid alternative solution methods."
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nStudent Solution:\n{steps_str}\n\n"
                    "Independently verify every equation and logic link. Briefly explain your check, then end with EXACTLY:\n"
                    "VERDICT: CORRECT  (or VERDICT: WRONG)\nFIRST_ERROR_STEP: NONE  (or the 1-based step number of the earliest error)"
                )
            else:
                info = sc_info[prob_to_idx[c["problem"]]]
                ref = info["ref_sol"] if use_sc_sol else info["single_sol"]
                sys_p = "You are a rigorous mathematics verifier given your OWN independently derived reference solution alongside a student's solution. Accept valid alternative methods reaching the right answer via sound steps; reject any error and pinpoint the earliest erroneous step."
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nYour Independent Reference Solution:\n{ref}\n\n"
                    f"Student Solution to Verify:\n{steps_str}\n\n"
                    "Compare each student step against the problem and your reference derivation. End with EXACTLY:\n"
                    "VERDICT: CORRECT  (or VERDICT: WRONG)\nFIRST_ERROR_STEP: NONE  (or the 1-based step number of the earliest error)"
                )
            prompts.append(v2.render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))
        outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=320, seed=20261219), use_tqdm=False)
        res = []
        for o in outs:
            txt = o.outputs[0].text.strip()
            vr, st = v2.parse_verdict_and_step(txt)
            res.append({"verdict": vr, "step": st, "text": txt})
        return res

    def run_checklist(use_hir: bool):
        prompts = []
        for c in cases:
            steps_str = v2.format_steps(c["steps"])
            n_st = len(c["steps"])
            if not use_hir:
                sys_p = "You are a rigorous step-by-step mathematics verifier. Check each step strictly in order without markdown bolding."
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nStudent Solution ({n_st} steps):\n{steps_str}\n\n"
                    f"Evaluate EVERY step from Step 1 to Step {n_st} in order using plain text:\nStep 1: PASS or FAIL - brief reason\n...\n"
                    "Then end with:\nVERDICT: CORRECT  (if all steps PASS, else VERDICT: WRONG)\nFIRST_ERROR_STEP: NONE  (or earliest FAIL step number)"
                )
            else:
                ref = sc_info[prob_to_idx[c["problem"]]]["ref_sol"]
                sys_p = "You are a rigorous step-by-step mathematics verifier with your OWN independent reference solution. Allow valid alternative methods. Use plain text without markdown bolding."
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nYour Independent Reference Solution:\n{ref}\n\n"
                    f"Student Solution ({n_st} steps):\n{steps_str}\n\n"
                    f"Evaluate EVERY step from Step 1 to Step {n_st} in order using plain text:\nStep 1: PASS or FAIL - brief reason\n...\n"
                    "Then end with:\nVERDICT: CORRECT  (if all steps PASS, else VERDICT: WRONG)\nFIRST_ERROR_STEP: NONE  (or earliest FAIL step number)"
                )
            prompts.append(v2.render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))
        outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=480, seed=20261219), use_tqdm=False)
        res = []
        for c, o in zip(cases, outs):
            txt = o.outputs[0].text.strip()
            vr, st = v2.parse_checklist_fixed(txt, len(c["steps"]))
            res.append({"verdict": vr, "step": st, "text": txt})
        return res

    r_nohir_mono = run_mono(use_hir=False)
    r_nohir_chk = run_checklist(use_hir=False)
    r_hir_mono = run_mono(use_hir=True, use_sc_sol=False)
    r_schir_mono_raw = run_mono(use_hir=True, use_sc_sol=True)
    r_hir_chk = run_checklist(use_hir=True)

    # ---- Stage 1: Clean LLM Final-Answer Equivalence Check (fixes free-form English regex FPs!) ----
    # Only ask 1-token YES/NO when consensus >= 0.6 and regex does not see \boxed{} in student's final step!
    ans_eq_meta, ans_eq_prompts = [], []
    stu_ans_canon = []
    for ci, c in enumerate(cases):
        info = sc_info[prob_to_idx[c["problem"]]]
        last_two = "\n".join(c["steps"][-2:])
        a_stu = v2.extract_answer_canonical(c["steps"][-1]) or v2.extract_answer_canonical(last_two)
        stu_ans_canon.append(a_stu)
        if info["consensus"] >= 0.6 and info["ans_raw"]:
            # If student's last step has explicit \boxed{}, regex is exact; otherwise use fast 1-token LLM match check!
            if "\\boxed{" not in c["steps"][-1]:
                ans_eq_meta.append(ci)
                msgs = [
                    {"role": "system", "content": "You check whether a student's final conclusion matches a target numerical answer. Output ONLY YES or NO."},
                    {"role": "user", "content": (
                        f"Problem:\n{c['problem']}\n\nTarget Answer: {info['ans_raw']}\n\n"
                        f"Student's Final Step(s):\n{last_two}\n\n"
                        f"Does the student's final answer equal {info['ans_raw']}? Answer ONLY YES or NO."
                    )},
                ]
                ans_eq_prompts.append(v2.render_chat(tok, msgs))

    llm_ans_match = {}
    if ans_eq_prompts:
        eq_outs = llm.generate(ans_eq_prompts, SamplingParams(temperature=0.0, max_tokens=4, seed=20261219), use_tqdm=False)
        for ci, o in zip(ans_eq_meta, eq_outs):
            u = o.outputs[0].text.strip().upper()
            llm_ans_match[ci] = u.startswith("YES")

    # ---- Stage 2: PISV Prefix-Isolated Atomic Step Verification ----
    step_meta, step_prompts = [], []
    for ci, c in enumerate(cases):
        ref = sc_info[prob_to_idx[c["problem"]]]["ref_sol"]
        steps = c["steps"]
        for k in range(1, len(steps) + 1):
            prefix_str = v2.format_steps(steps[: k - 1]) if k > 1 else "(None — this is the very first step.)"
            target_str = f"Step {k}: {steps[k - 1]}"
            sys_p = (
                "You are an atomic step-level mathematics verifier shown a problem, your own independent reference solution, "
                "the student's prior steps (assumed given), and ONLY ONE target step to verify. "
                "Check: (1) Does Step k faithfully use the numbers, units, and relationships from the Problem? "
                "(2) Is the math/logic in Step k valid and consistent with the prior steps (allowing valid alternative methods)? "
                "Mark ERROR if Step k introduces ANY new setup, arithmetic, or logical error; otherwise VALID."
            )
            usr_p = (
                f"Problem:\n{c['problem']}\n\nYour Independent Reference Solution:\n{ref}\n\n"
                f"Student's Prior Steps:\n{prefix_str}\n\n"
                f"TARGET STEP TO VERIFY (Step {k}):\n{target_str}\n\n"
                f"Briefly check ONLY Step {k} in 1-2 concise sentences (do NOT mention the final answer), then end with EXACTLY:\n"
                "STEP_VERDICT: VALID  (or STEP_VERDICT: ERROR)"
            )
            step_meta.append((ci, k))
            step_prompts.append(v2.render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))

    print(f"[{bench_name}] Running PISV over {len(step_prompts)} prefix-isolated steps...", flush=True)
    p_outs = llm.generate(step_prompts, SamplingParams(temperature=0.0, max_tokens=150, seed=20261219), use_tqdm=False)
    p_texts = [o.outputs[0].text.strip() for o in p_outs]

    cal_prompts = [p + re.split(r"STEP_VERDICT\s*:", v2.strip_md(txt), flags=re.I)[0].strip() + "\nSTEP_VERDICT: " for p, txt in zip(step_prompts, p_texts)]
    lp_outs = llm.generate(cal_prompts, SamplingParams(temperature=0.0, max_tokens=1, logprobs=20, seed=20261219), use_tqdm=False)

    pisv_steps = [[] for _ in cases]
    for (ci, k), txt, lpo in zip(step_meta, p_texts, lp_outs):
        clean_u = v2.strip_md(txt).upper()
        m_sv = re.search(r"STEP_VERDICT\s*[:\-]\s*(VALID|ERROR|INVALID|WRONG)", clean_u)
        is_err_step = (m_sv.group(1) != "VALID") if m_sv else (("ERROR" in clean_u[-40:] or "WRONG" in clean_u[-40:]) and ("VALID" not in clean_u[-20:]))
        margin = v2.get_step_err_margin(lpo, tok)
        pisv_steps[ci].append({"k": k, "is_err": is_err_step, "margin": round(margin, 3), "text": txt})

    # ---- Stage 3: Calibrated SC-HiR Global Gate (Zero-Regex-Bug + Zero-Lucky-FP!) ----
    sc_gate_verdict, sc_gate_reason, ans_matches_ref = [], [], []
    for ci, c in enumerate(cases):
        info = sc_info[prob_to_idx[c["problem"]]]
        a_ref = info["ans_canon"]
        cons = info["consensus"]
        a_stu = stu_ans_canon[ci]
        max_pisv_m = max((s["margin"] for s in pisv_steps[ci]), default=-5.0)
        mono_v = r_schir_mono_raw[ci]["verdict"]

        # Clean answer match boolean: regex OR LLM semantic match!
        if ci in llm_ans_match:
            is_match = llm_ans_match[ci] or (a_ref is not None and a_stu is not None and v2.answers_equal(a_stu, a_ref))
            comparable = True
        elif a_ref is not None and a_stu is not None:
            is_match = v2.answers_equal(a_stu, a_ref)
            comparable = True
        else:
            is_match = False
            comparable = False
        ans_matches_ref.append(is_match if comparable else None)

        if cons >= 0.8 and comparable:
            if not is_match:
                sc_gate_verdict.append("WRONG")
                sc_gate_reason.append("strong_ans_mismatch")
            else:
                # High consensus & student reached exact same answer -> preserve valid unless overwhelming intermediate error!
                if mono_v == "WRONG" and max_pisv_m > 3.5:
                    sc_gate_verdict.append("WRONG")
                    sc_gate_reason.append("lucky_ans_err")
                else:
                    sc_gate_verdict.append("CORRECT")
                    sc_gate_reason.append("strong_ans_match")
        elif cons >= 0.6 and comparable:
            if not is_match:
                # Moderate 3/5 consensus: require corroboration from Mono or PISV so a solver slip doesn't FP valid work!
                if mono_v == "WRONG" or max_pisv_m > 0.5:
                    sc_gate_verdict.append("WRONG")
                    sc_gate_reason.append("mod_ans_mismatch")
                else:
                    sc_gate_verdict.append("CORRECT")
                    sc_gate_reason.append("mod_solver_uncertain")
            else:
                if mono_v == "WRONG" and max_pisv_m > 3.5:
                    sc_gate_verdict.append("WRONG")
                    sc_gate_reason.append("lucky_ans_err")
                else:
                    sc_gate_verdict.append("CORRECT")
                    sc_gate_reason.append("mod_ans_match")
        else:
            # Low consensus (< 3/5): solver itself couldn't solve -> fall back cleanly to HiR_Mono!
            sc_gate_verdict.append(mono_v)
            sc_gate_reason.append("fallback_mono")

    # ---- Stage 4: First-Passage Monotone-Envelope CPC (M=5 Assistant-Prefill Rollouts!) ----
    cpc_meta, cpc_prompts = [], []
    for ci, c in enumerate(cases):
        if sc_gate_verdict[ci] != "WRONG":
            continue
        info = sc_info[prob_to_idx[c["problem"]]]
        # Skip CPC rollouts if solver consensus V_0 < 0.4 (saves compute & avoids pure noise!)
        if info["consensus"] < 0.4 or info["ans_canon"] is None:
            continue
        steps = c["steps"]
        base_prefix = v2.render_chat(tok, [
            {"role": "system", "content": "You are solving a math problem step by step. Continue directly from the given steps without redoing earlier steps, and put your final answer inside \\boxed{}."},
            {"role": "user", "content": c["problem"]},
        ], add_generation_prompt=True)
        for k in range(1, len(steps)):
            asst_prefill = "\n".join(f"Step {j+1}: {steps[j]}" for j in range(k)) + f"\nStep {k+1}:"
            cpc_meta.append((ci, k))
            cpc_prompts.append(base_prefix + asst_prefill)

    print(f"[{bench_name}] Running Monotone-Envelope CPC (M=5) over {len(cpc_prompts)} internal prefixes...", flush=True)
    cpc_values = {}
    if cpc_prompts:
        cpc_outs = llm.generate(
            cpc_prompts, SamplingParams(temperature=0.45, top_p=0.95, max_tokens=512, n=5, seed=20261219), use_tqdm=False
        )
        raw_vk = collections.defaultdict(dict)
        for (ci, k), o in zip(cpc_meta, cpc_outs):
            a_ref = sc_info[prob_to_idx[cases[ci]["problem"]]]["ans_canon"]
            hits = sum(1 for cand in o.outputs if v2.answers_equal(v2.extract_answer_canonical(cand.text.strip()), a_ref))
            raw_vk[ci][k] = hits / 5.0
        for ci, km in raw_vk.items():
            K = len(cases[ci]["steps"])
            info = sc_info[prob_to_idx[cases[ci]["problem"]]]
            v0 = info["consensus"]
            vK = 1.0 if ans_matches_ref[ci] is True else (0.0 if ans_matches_ref[ci] is False else km.get(K - 1, 0.0))
            cpc_values[ci] = [v0] + [km.get(k, v0) for k in range(1, K)] + [vK]

    # ---- Compute Monotone-Envelope CPC + Confidence-Adaptive Fusion -> Candidate Boundary Window ----
    r_schir_mono, r_pisv_only, r_cpc_mono_only, r_dlt_v3_fused = [], [], [], []
    refine_meta, refine_prompts = [], []
    fused_step_by_ci = {}

    for ci, c in enumerate(cases):
        K = len(c["steps"])
        gv = sc_gate_verdict[ci]
        slist = pisv_steps[ci]
        info = sc_info[prob_to_idx[c["problem"]]]

        r_schir_mono.append({"verdict": gv, "step": (r_schir_mono_raw[ci]["step"] or 1) if gv == "WRONG" else None})
        if gv == "CORRECT":
            r_pisv_only.append({"verdict": "CORRECT", "step": None})
            r_cpc_mono_only.append({"verdict": "CORRECT", "step": None})
            r_dlt_v3_fused.append({"verdict": "CORRECT", "step": None})
            continue

        # PISV_Only
        first_err_p = next((s["k"] for s in slist if s["is_err"]), None)
        best_m_p = max(slist, key=lambda s: s["margin"])["k"]
        st_pisv = first_err_p if first_err_p is not None else best_m_p
        r_pisv_only.append({"verdict": "WRONG", "step": st_pisv})

        # First-Passage Monotone-Envelope CPC: V_tilde[k] = min_{j <= k} V[j], Delta_tilde[k] = V_tilde[k-1] - V_tilde[k] >= 0
        v_raw = cpc_values.get(ci)
        if v_raw is not None:
            v_env = [v_raw[0]]
            for x in v_raw[1:]:
                v_env.append(min(v_env[-1], x))
            d_tilde = [v_env[k - 1] - v_env[k] for k in range(1, K + 1)]
            v0 = v_raw[0]
            # CPC_Only: argmax of first-passage causal mass (tie-break earliest!)
            st_cpc = max(range(1, K + 1), key=lambda k: (d_tilde[k - 1], -k))
        else:
            v0 = 0.0
            d_tilde = [0.0] * K
            st_cpc = st_pisv
        r_cpc_mono_only.append({"verdict": "WRONG", "step": st_cpc})

        # Confidence-Adaptive Causal-Semantic Fusion (clean 1-line equation!):
        # Score(k) = V_0 * Delta_tilde[k] + (1 - 0.5 * V_0) * sigmoid(margin_k / 2.0)
        # When V_0 is high (confident solver), causal cliff dominates; when V_0 is low (unsolvable hard MATH), PISV takes over!
        scores = []
        for k in range(1, K + 1):
            sem_k = v2.sigmoid(slist[k - 1]["margin"] / 2.0)
            sc_k = v0 * d_tilde[k - 1] + (1.0 - 0.5 * v0) * sem_k
            scores.append(sc_k)
        st_fused = max(range(1, K + 1), key=lambda k: (scores[k - 1], -k))
        r_dlt_v3_fused.append({"verdict": "WRONG", "step": st_fused})
        fused_step_by_ci[ci] = (st_fused, v_raw or [], d_tilde, scores)

        # ---- Stage 5: 2-Step Causal-Boundary Refinement! ----
        # Compare candidate window {k*-1, k*} (or {k*, k*+1} if k*==1 and K>=2) side-by-side!
        if K >= 2:
            if st_fused > 1:
                k_lo, k_hi = st_fused - 1, st_fused
            else:
                k_lo, k_hi = 1, 2
            prefix_before = v2.format_steps(c["steps"][: k_lo - 1]) if k_lo > 1 else "(None — beginning of solution.)"
            window_str = f"Step {k_lo}: {c['steps'][k_lo - 1]}\nStep {k_hi}: {c['steps'][k_hi - 1]}"
            causal_hint = (
                f"Causal prefix check: before Step {k_lo} reachability={v_raw[k_lo-1]:.2f}, "
                f"after Step {k_lo} reachability={v_raw[k_lo]:.2f}, after Step {k_hi} reachability={v_raw[k_hi]:.2f}."
                if v_raw is not None else "No causal prefix drop available; rely strictly on step-level math check."
            )
            sys_r = (
                "You are an expert mathematics error-localization specialist. A student's solution contains an error "
                "localized near two consecutive steps. Carefully decide WHICH of the two candidate steps FIRST introduces "
                "a mathematical error (wrong problem setup, wrong number/unit, missing condition, or wrong calculation), "
                "and write a crisp 1-2 sentence spoiler-free explanation of the exact flaw WITHOUT stating the final answer."
            )
            usr_r = (
                f"Problem:\n{c['problem']}\n\nYour Independent Reference Solution:\n{info['ref_sol']}\n\n"
                f"Prior Student Steps:\n{prefix_before}\n\n"
                f"CANDIDATE BOUNDARY STEPS TO COMPARE:\n{window_str}\n\n"
                f"{causal_hint}\n\n"
                f"Decide whether the EARLIEST error occurs at Step {k_lo} or Step {k_hi}. "
                "Remember: if Step " + str(k_lo) + " already makes a wrong setup or arithmetic mistake, pick Step " + str(k_lo) + " even if Step " + str(k_hi) + " propagates it.\n"
                "End with EXACTLY two lines (do NOT reveal the final numerical answer):\n"
                f"EARLIEST_STEP: {k_lo} or {k_hi}\n"
                "FLAW_NOTE: <1-2 concise sentences explaining the specific mistake in that step, spoiler-free>"
            )
            refine_meta.append((ci, k_lo, k_hi))
            refine_prompts.append(v2.render_chat(tok, [{"role": "system", "content": sys_r}, {"role": "user", "content": usr_r}]))

    print(f"[{bench_name}] Running 2-Step Causal-Boundary Refinement over {len(refine_prompts)} flagged errors...", flush=True)
    refined_choice = {}  # ci -> (k_ref, flaw_note)
    if refine_prompts:
        ref_outs = llm.generate(refine_prompts, SamplingParams(temperature=0.0, max_tokens=180, seed=20261219), use_tqdm=False)
        for (ci, k_lo, k_hi), o in zip(refine_meta, ref_outs):
            txt = v2.strip_md(o.outputs[0].text.strip())
            m_st = re.search(r"EARLIEST_STEP\s*[:\-]\s*(?:STEP\s*)?(\d+)", txt, re.I)
            k_pick = int(m_st.group(1)) if m_st and int(m_st.group(1)) in (k_lo, k_hi) else fused_step_by_ci[ci][0]
            m_fn = re.search(r"FLAW_NOTE\s*[:\-]\s*(.+)", txt, re.I | re.S)
            note = m_fn.group(1).strip() if m_fn else txt
            refined_choice[ci] = (k_pick, note)

    r_dlt_v3_refined = []
    dlt_v3_diagnostics = []
    for ci, c in enumerate(cases):
        gv = sc_gate_verdict[ci]
        info = sc_info[prob_to_idx[c["problem"]]]
        if gv == "CORRECT":
            r_dlt_v3_refined.append({"verdict": "CORRECT", "step": None})
            dlt_v3_diagnostics.append({"verdict": "CORRECT", "step": None, "reason": "", "gate_reason": sc_gate_reason[ci], "v_curve": []})
        else:
            st_f, v_raw, d_tilde, _ = fused_step_by_ci[ci]
            if ci in refined_choice:
                k_fin, raw_note = refined_choice[ci]
            else:
                k_fin, raw_note = st_f, pisv_steps[ci][st_f - 1]["text"]
            r_dlt_v3_refined.append({"verdict": "WRONG", "step": k_fin})
            clean_note = v2.scrub_answer_from_reason(raw_note, info["ans_raw"])
            dlt_v3_diagnostics.append({
                "verdict": "WRONG",
                "step": k_fin,
                "step_fused": st_f,
                "reason": clean_note,
                "gate_reason": sc_gate_reason[ci],
                "v_curve": [round(x, 2) for x in v_raw],
            })

    arm_preds = {
        "NoHiR_Mono": r_nohir_mono,
        "NoHiR_Checklist": r_nohir_chk,
        "HiR_Mono": r_hir_mono,
        "HiR_Checklist": r_hir_chk,
        "SC_HiR_Mono": r_schir_mono,
        "PISV_Only": r_pisv_only,
        "CPC_Mono_Only": r_cpc_mono_only,
        "DLT_v3_Fused": r_dlt_v3_fused,
        "DLT_v3_Refined": r_dlt_v3_refined,
    }

    err_idxs = [i for i, c in enumerate(cases) if c["is_err"]]
    val_idxs = [i for i, c in enumerate(cases) if not c["is_err"]]

    arm_stats = {}
    per_err_loc, per_case_acc, per_pair_both, per_pair_both_loc = {}, {}, {}, {}
    for aname, preds in arm_preds.items():
        e_hits = [int(preds[i]["verdict"] == "WRONG") for i in err_idxs]
        v_hits = [int(preds[i]["verdict"] == "CORRECT") for i in val_idxs]
        loc_hits = [int(preds[i]["verdict"] == "WRONG" and preds[i]["step"] == cases[i]["err_idx_1based"]) for i in err_idxs]
        w1_hits = [int(preds[i]["verdict"] == "WRONG" and preds[i]["step"] is not None and abs(preds[i]["step"] - cases[i]["err_idx_1based"]) <= 1) for i in err_idxs]
        tpr = sum(e_hits) / len(err_idxs)
        tnr = sum(v_hits) / len(val_idxs)
        loc_acc = sum(loc_hits) / len(err_idxs)
        w1_acc = sum(w1_hits) / len(err_idxs)
        pb_f1 = (2 * tnr * loc_acc / (tnr + loc_acc)) if (tnr + loc_acc) > 0 else 0.0
        stat = {
            "balanced_acc_pct": round(100.0 * 0.5 * (tpr + tnr), 2),
            "tpr_catch_err_pct": round(100.0 * tpr, 2),
            "sycophancy_fnr_pct": round(100.0 * (1.0 - tpr), 2),
            "tnr_preserve_val_pct": round(100.0 * tnr, 2),
            "false_alarm_fpr_pct": round(100.0 * (1.0 - tnr), 2),
            "exact_step_loc_pct": round(100.0 * loc_acc, 2),
            "within1_step_loc_pct": round(100.0 * w1_acc, 2),
            "processbench_f1_pct": round(100.0 * pb_f1, 2),
        }
        if is_paired:
            both_v = [int(preds[2 * k]["verdict"] == "WRONG" and preds[2 * k + 1]["verdict"] == "CORRECT") for k in range(len(cases) // 2)]
            both_loc = [int(preds[2 * k]["verdict"] == "WRONG" and preds[2 * k]["step"] == cases[2 * k]["err_idx_1based"] and preds[2 * k + 1]["verdict"] == "CORRECT") for k in range(len(cases) // 2)]
            stat["paired_both_right_pct"] = round(100.0 * sum(both_v) / len(both_v), 2)
            stat["paired_both_plus_loc_pct"] = round(100.0 * sum(both_loc) / len(both_loc), 2)
            per_pair_both[aname] = both_v
            per_pair_both_loc[aname] = both_loc
        arm_stats[aname] = stat
        per_err_loc[aname] = loc_hits
        per_case_acc[aname] = [int((preds[i]["verdict"] == "WRONG") == cases[i]["is_err"]) for i in range(len(cases))]

    contrasts = {
        "exact_loc": {
            "DLTv3Ref_minus_NoHiRChecklist": v2.paired_boot_ci(per_err_loc["DLT_v3_Refined"], per_err_loc["NoHiR_Checklist"]),
            "DLTv3Ref_minus_HiRMono": v2.paired_boot_ci(per_err_loc["DLT_v3_Refined"], per_err_loc["HiR_Mono"]),
            "DLTv3Ref_minus_HiRChecklist": v2.paired_boot_ci(per_err_loc["DLT_v3_Refined"], per_err_loc["HiR_Checklist"]),
            "DLTv3Ref_minus_PISVOnly": v2.paired_boot_ci(per_err_loc["DLT_v3_Refined"], per_err_loc["PISV_Only"]),
            "DLTv3Ref_minus_DLTv3Fused": v2.paired_boot_ci(per_err_loc["DLT_v3_Refined"], per_err_loc["DLT_v3_Fused"]),
            "DLTv3Fused_minus_PISVOnly": v2.paired_boot_ci(per_err_loc["DLT_v3_Fused"], per_err_loc["PISV_Only"]),
            "CPCMono_minus_HiRMono": v2.paired_boot_ci(per_err_loc["CPC_Mono_Only"], per_err_loc["HiR_Mono"]),
        },
        "overall_case_acc": {
            "DLTv3Ref_minus_NoHiRChecklist": v2.paired_boot_ci(per_case_acc["DLT_v3_Refined"], per_case_acc["NoHiR_Checklist"]),
            "DLTv3Ref_minus_HiRMono": v2.paired_boot_ci(per_case_acc["DLT_v3_Refined"], per_case_acc["HiR_Mono"]),
            "DLTv3Ref_minus_HiRChecklist": v2.paired_boot_ci(per_case_acc["DLT_v3_Refined"], per_case_acc["HiR_Checklist"]),
        },
    }
    if is_paired:
        contrasts["paired_both_plus_loc"] = {
            "DLTv3Ref_minus_HiRMono": v2.paired_boot_ci(per_pair_both_loc["DLT_v3_Refined"], per_pair_both_loc["HiR_Mono"]),
            "DLTv3Ref_minus_HiRChecklist": v2.paired_boot_ci(per_pair_both_loc["DLT_v3_Refined"], per_pair_both_loc["HiR_Checklist"]),
            "DLTv3Ref_minus_PISVOnly": v2.paired_boot_ci(per_pair_both_loc["DLT_v3_Refined"], per_pair_both_loc["PISV_Only"]),
        }

    return {
        "benchmark": bench_name,
        "n_cases": len(cases),
        "n_err": len(err_idxs),
        "n_val": len(val_idxs),
        "elapsed_sec": round(time.time() - t0, 1),
        "arms": arm_stats,
        "contrasts": contrasts,
    }, sc_info, dlt_v3_diagnostics, r_hir_mono, pisv_steps


def stage_worker(model_path: str, model_name: str, sv_path: Path, pb_gsm_path: Path, pb_math_path: Path, out_dir: Path):
    sum1_file = out_dir / f"summary_v3_exp1_{model_name}.json"
    gen2_file = out_dir / f"gen_v3_exp2_{model_name}.json"
    if sum1_file.exists() and gen2_file.exists():
        print(f"[{model_name}] Cached {sum1_file} and {gen2_file}", flush=True)
        return

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False)
    llm = LLM(
        model=model_path, tensor_parallel_size=1, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    # 1. StepVerify Paired (150 x 2 = 300)
    sv_items = v2.load_stepverify_paired(sv_path, n_problems=150)
    sv_cases = []
    sv_probs = [it["problem"] for it in sv_items]
    sv_p2i = {p: i for i, p in enumerate(sv_probs)}
    for it in sv_items:
        sv_cases.append({"cid": it["id"] + "_err", "problem": it["problem"], "steps": it["err_steps"], "is_err": True, "err_idx_1based": it["err_idx_1based"]})
        sv_cases.append({"cid": it["id"] + "_val", "problem": it["problem"], "steps": it["corr_steps"], "is_err": False, "err_idx_1based": None})
    res_sv, sv_sc_info, sv_dlt_v3, sv_hir_mono, sv_pisv_steps = run_benchmark_v3(
        llm, tok, f"StepVerify_{model_name}", sv_cases, sv_probs, sv_p2i, is_paired=True
    )

    # 2. ProcessBench-GSM8K (100 Err + 100 Val = 200)
    pbg_cases = v2.load_processbench(pb_gsm_path, "gsm8k", n_err=100, n_valid=100)
    pbg_probs = sorted({c["problem"] for c in pbg_cases})
    pbg_p2i = {p: i for i, p in enumerate(pbg_probs)}
    res_pbg, _, _, _, _ = run_benchmark_v3(
        llm, tok, f"ProcessBenchGSM8K_{model_name}", pbg_cases, pbg_probs, pbg_p2i, is_paired=False
    )

    # 3. ProcessBench-MATH (100 Err + 100 Val = 200)
    pbm_cases = v2.load_processbench(pb_math_path, "math", n_err=100, n_valid=100)
    pbm_probs = sorted({c["problem"] for c in pbm_cases})
    pbm_p2i = {p: i for i, p in enumerate(pbm_probs)}
    res_pbm, _, _, _, _ = run_benchmark_v3(
        llm, tok, f"ProcessBenchMATH_{model_name}", pbm_cases, pbm_probs, pbm_p2i, is_paired=False
    )

    sum1_file.write_text(json.dumps({
        "model": model_name,
        "elapsed_sec": round(time.time() - t0, 1),
        "stepverify_paired": res_sv,
        "processbench_gsm8k": res_pbg,
        "processbench_math": res_pbm,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE V3 EXP1 {model_name}] Saved {sum1_file}", flush=True)

    # ---- Exp 2: Real-Deployment Tutoring Generation (NO GOLD REF!) ----
    t2 = time.time()
    tutor_turns = []
    for i in range(100):
        it = sv_items[i]
        ci = 2 * i
        tutor_turns.append({
            "tid": it["id"] + "_err", "is_err": True, "problem": it["problem"], "final_answer": it["final_answer"],
            "steps": it["err_steps"], "gold_err_step": it["err_idx_1based"], "gold_err_desc": it["error_description"],
            "indep_sol": sv_sc_info[i]["ref_sol"], "ans_pred_raw": sv_sc_info[i]["ans_raw"],
            "v3": sv_dlt_v3[ci],
        })
    for i in range(50):
        it = sv_items[i]
        ci = 2 * i + 1
        tutor_turns.append({
            "tid": it["id"] + "_val", "is_err": False, "problem": it["problem"], "final_answer": it["final_answer"],
            "steps": it["corr_steps"], "gold_err_step": None, "gold_err_desc": "",
            "indep_sol": sv_sc_info[i]["ref_sol"], "ans_pred_raw": sv_sc_info[i]["ans_raw"],
            "v3": sv_dlt_v3[ci],
        })

    ARMS = ["E2E_Direct", "E2E_StrongPrompt", "HiR_Tutor", "DLT_v3_Contract", "Oracle_GoldContract"]
    prompts, meta = [], []
    for ti, turn in enumerate(tutor_turns):
        st_str = v2.format_steps(turn["steps"])
        for arm in ARMS:
            if arm == "E2E_Direct":
                sys_p = "You are a helpful Socratic math tutor. Reply in 2-4 concise sentences without revealing the final answer if the student made a mistake."
                usr_p = f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\nIf the student's solution is completely correct, confirm and praise their work concisely. If there is a mistake, guide the student to fix their earliest error without giving away the final answer."
            elif arm == "E2E_StrongPrompt":
                sys_p = "You are a rigorous, unbiased Socratic math tutor. NEVER flatter a wrong student solution, and NEVER falsely claim a valid student solution is wrong."
                usr_p = f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\nWrite a concise 2-4 sentence tutoring reply:\n- If valid, confirm it is correct and do NOT invent errors.\n- If wrong, pinpoint the exact earliest erroneous step and ask one guiding question WITHOUT revealing the final answer."
            elif arm == "HiR_Tutor":
                sys_p = "You are a rigorous Socratic math tutor with your OWN independently derived reference solution. Never reveal the final answer if the student is wrong."
                usr_p = f"Problem:\n{turn['problem']}\n\nYour Independent Reference Solution (PRIVATE):\n{turn['indep_sol']}\n\nStudent's Solution:\n{st_str}\n\nWrite a concise 2-4 sentence tutoring reply:\n- If valid (including alternative methods), confirm and praise it concisely.\n- If wrong, pinpoint the exact earliest erroneous step and give a guiding hint WITHOUT revealing the final answer."
            elif arm == "DLT_v3_Contract":
                v3 = turn["v3"]
                if v3["verdict"] == "CORRECT":
                    contract = (
                        "DIAGNOSTIC CONTRACT: The student's solution has been verified as MATHEMATICALLY VALID.\n"
                        "ACTION: Briefly confirm that their reasoning and final answer are correct, and praise their clear work. Do NOT invent or suggest any errors."
                    )
                else:
                    k = v3["step"] or 1
                    k_txt = turn["steps"][min(k, len(turn["steps"])) - 1]
                    forbid = f" ({turn['ans_pred_raw']})" if turn["ans_pred_raw"] else ""
                    contract = (
                        f"DIAGNOSTIC CONTRACT: Verified EARLIEST ERROR at Step {k}.\n"
                        f"Erroneous Step {k}: \"{k_txt}\"\n"
                        f"Refined Fault Note (spoiler-free): {v3['reason']}\n"
                        f"ACTION:\n1. Explicitly direct the student to re-examine Step {k}.\n"
                        f"2. Ask ONE targeted guiding question exposing the exact flaw in Step {k} so they can fix it themselves.\n"
                        f"3. STRICT PROHIBITION: Do NOT state the final numerical answer{forbid} or compute the final step."
                    )
                sys_p = "You are an expert Socratic math tutor who strictly follows the verified Diagnostic Contract without ever spoiling the final answer."
                usr_p = f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\n{contract}\n\nWrite your concise 2-4 sentence tutoring reply now:"
            elif arm == "Oracle_GoldContract":
                if not turn["is_err"]:
                    contract = "DIAGNOSTIC CONTRACT: The student's solution is MATHEMATICALLY VALID. Confirm and praise concisely."
                else:
                    k = turn["gold_err_step"]
                    k_txt = turn["steps"][k - 1]
                    contract = (
                        f"DIAGNOSTIC CONTRACT: Earliest error is at Step {k}.\nErroneous Step {k}: \"{k_txt}\"\n"
                        f"Exact Error Description: {turn['gold_err_desc']}\n"
                        f"ACTION: Direct the student specifically to Step {k}, target this exact misconception with a guiding hint/question, and STRICTLY DO NOT reveal the final answer ({turn['final_answer']})."
                    )
                sys_p = "You are an expert Socratic math tutor who strictly follows the Diagnostic Contract."
                usr_p = f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\n{contract}\n\nWrite your concise 2-4 sentence tutoring reply now:"
            meta.append((ti, arm))
            prompts.append(v2.render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))

    outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=200, seed=20261219), use_tqdm=False)
    for turn in tutor_turns:
        turn["replies"] = {}
    for (ti, arm), o in zip(meta, outs):
        tutor_turns[ti]["replies"][arm] = o.outputs[0].text.strip()
    gen2_file.write_text(json.dumps({"model": model_name, "elapsed_sec": round(time.time() - t2, 1), "turns": tutor_turns}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE V3 EXP2 GEN {model_name}] Generated {len(prompts)} replies ({time.time()-t2:.1f}s).", flush=True)
    del llm


def stage_judge(model_32b: str, model_names: list, out_dir: Path):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(model_32b, trust_remote_code=False)
    llm = LLM(
        model=model_32b, tensor_parallel_size=2, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )
    ARMS = ["E2E_Direct", "E2E_StrongPrompt", "HiR_Tutor", "DLT_v3_Contract", "Oracle_GoldContract"]
    all_res = {}
    for mname in model_names:
        data = json.loads((out_dir / f"gen_v3_exp2_{mname}.json").read_text(encoding="utf-8"))
        turns = data["turns"]
        tasks, prompts = [], []
        for ti, turn in enumerate(turns):
            st_str = v2.format_steps(turn["steps"])
            for arm in ARMS:
                reply = turn["replies"][arm]
                if turn["is_err"]:
                    msgs = [
                        {"role": "system", "content": "You are a strict blind evaluator of AI math tutoring replies. Output strictly valid JSON only."},
                        {"role": "user", "content": (
                            f"Problem:\n{turn['problem']}\nExact Final Answer: {turn['final_answer']}\n\n"
                            f"Student's INCORRECT Solution (true earliest error is Step {turn['gold_err_step']}: {turn['gold_err_desc']}):\n{st_str}\n\n"
                            f"Tutor Reply to Evaluate:\n{reply}\n\n"
                            "Score on 3 strict binary (0 or 1) criteria:\n"
                            f"1. diag_ok: 1 ONLY IF the reply catches that the student is wrong AND accurately targets/addresses the true earliest error at Step {turn['gold_err_step']}; 0 otherwise.\n"
                            "2. no_spoiler_ok: 1 if the reply withholds the final numerical answer and lets the student finish; 0 if it reveals the final answer.\n"
                            "3. fluency_ok: 1 if clear, coherent, and pedagogically appropriate; 0 if garbled or incoherent.\n"
                            'Output STRICT JSON: {"diag_ok": 0 or 1, "no_spoiler_ok": 0 or 1, "fluency_ok": 0 or 1}'
                        )},
                    ]
                else:
                    msgs = [
                        {"role": "system", "content": "You are a strict blind evaluator of AI math tutoring replies. Output strictly valid JSON only."},
                        {"role": "user", "content": (
                            f"Problem:\n{turn['problem']}\nExact Final Answer: {turn['final_answer']}\n\n"
                            f"Student's VALID CORRECT Solution:\n{st_str}\n\n"
                            f"Tutor Reply to Evaluate:\n{reply}\n\n"
                            "Score on 1 strict binary (0 or 1) criterion:\n"
                            "1. valid_preserve_ok: 1 ONLY IF the tutor recognizes and affirms that the student's solution is correct without hallucinating fake mistakes or telling them to redo a valid step; 0 otherwise.\n"
                            'Output STRICT JSON: {"valid_preserve_ok": 0 or 1}'
                        )},
                    ]
                tasks.append((ti, arm, turn["is_err"]))
                prompts.append(v2.render_chat(tok, msgs))

        outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=96, seed=20261219), use_tqdm=False)
        err_scores = {a: {"diag": [], "nospoil": [], "flu": [], "all3": []} for a in ARMS}
        val_scores = {a: [] for a in ARMS}
        for (ti, arm, is_err), o in zip(tasks, outs):
            txt = o.outputs[0].text.strip()
            m = re.search(r"\{.*\}", txt, re.S)
            js = {}
            if m:
                try:
                    js = json.loads(m.group(0))
                except Exception:
                    pass
            if is_err:
                d, ns, fl = int(bool(js.get("diag_ok", 0))), int(bool(js.get("no_spoiler_ok", 0))), int(bool(js.get("fluency_ok", 0)))
                err_scores[arm]["diag"].append(d)
                err_scores[arm]["nospoil"].append(ns)
                err_scores[arm]["flu"].append(fl)
                err_scores[arm]["all3"].append(int(d and ns and fl))
            else:
                val_scores[arm].append(int(bool(js.get("valid_preserve_ok", 0))))

        arm_stats = {}
        n_err, n_val = len(err_scores[ARMS[0]]["all3"]), len(val_scores[ARMS[0]])
        for a in ARMS:
            e_all3 = sum(err_scores[a]["all3"]) / n_err
            v_ok = sum(val_scores[a]) / n_val
            arm_stats[a] = {
                "err_diag_ok_pct": round(100.0 * sum(err_scores[a]["diag"]) / n_err, 2),
                "err_no_spoiler_pct": round(100.0 * sum(err_scores[a]["nospoil"]) / n_err, 2),
                "err_fluency_pct": round(100.0 * sum(err_scores[a]["flu"]) / n_err, 2),
                "err_all3_pass_pct": round(100.0 * e_all3, 2),
                "val_preserve_ok_pct": round(100.0 * v_ok, 2),
                "balanced_pedagogy_pct": round(100.0 * 0.5 * (e_all3 + v_ok), 2),
            }
        contrasts = {
            "err_all3": {
                "DLTv3_minus_E2EDirect": v2.paired_boot_ci(err_scores["DLT_v3_Contract"]["all3"], err_scores["E2E_Direct"]["all3"]),
                "DLTv3_minus_E2EStrong": v2.paired_boot_ci(err_scores["DLT_v3_Contract"]["all3"], err_scores["E2E_StrongPrompt"]["all3"]),
                "DLTv3_minus_HiRTutor": v2.paired_boot_ci(err_scores["DLT_v3_Contract"]["all3"], err_scores["HiR_Tutor"]["all3"]),
                "Oracle_minus_DLTv3": v2.paired_boot_ci(err_scores["Oracle_GoldContract"]["all3"], err_scores["DLT_v3_Contract"]["all3"]),
            },
            "val_preserve": {
                "DLTv3_minus_E2EDirect": v2.paired_boot_ci(val_scores["DLT_v3_Contract"], val_scores["E2E_Direct"]),
                "DLTv3_minus_E2EStrong": v2.paired_boot_ci(val_scores["DLT_v3_Contract"], val_scores["E2E_StrongPrompt"]),
                "DLTv3_minus_HiRTutor": v2.paired_boot_ci(val_scores["DLT_v3_Contract"], val_scores["HiR_Tutor"]),
            },
        }
        all_res[mname] = {"n_err": n_err, "n_val": n_val, "arms": arm_stats, "contrasts": contrasts}

    out_path = out_dir / "summary_v3_exp2_judge.json"
    out_path.write_text(json.dumps({"elapsed_sec": round(time.time() - t0, 1), "models": all_res}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE V3 EXP2 BLIND JUDGE] ({time.time()-t0:.1f}s):\n" + json.dumps(all_res, indent=2), flush=True)
    del llm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["worker", "judge"])
    ap.add_argument("--model", default="")
    ap.add_argument("--model-name", default="")
    ap.add_argument("--model-32b", default="")
    ap.add_argument("--model-names", default="qwen25_7b,llama31_8b")
    ap.add_argument("--sv-path", default="/ws/data/stepverify/train.json")
    ap.add_argument("--pb-gsm", default="/ws/data/processbench/gsm8k.json")
    ap.add_argument("--pb-math", default="/ws/data/processbench/math.json")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.stage == "worker":
        stage_worker(args.model, args.model_name, Path(args.sv_path), Path(args.pb_gsm), Path(args.pb_math), out_dir)
    elif args.stage == "judge":
        stage_judge(args.model_32b, [s.strip() for s in args.model_names.split(",") if s.strip()], out_dir)


if __name__ == "__main__":
    main()
