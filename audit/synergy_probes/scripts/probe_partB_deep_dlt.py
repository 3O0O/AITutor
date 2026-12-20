#!/usr/bin/env python3
"""
Part B-Deep: "Decouple -> Localize -> Tutor" (DLT)
Deep empirical probe on TWO independent real-solution benchmarks (StepVerify Paired + ProcessBench-MATH)
and TWO model families (Qwen2.5-7B-Instruct & Llama-3.1-8B-Instruct).

Experiment 1 (Stage 1, 2-NPU parallel vLLM):
  Clean 2x3 + Gated ablation on Earliest-Error Step Localization & Balanced Verification:
    - StepVerify Paired: 150 problems x 2 = 300 cases (150 Erroneous + 150 Valid)
    - ProcessBench-MATH: 200 balanced competition-MATH cases (100 Erroneous + 100 Valid)
  Methods:
    1. NoHiR_Mono        (Strong anti-sycophancy monolithic prompt, no blind pre-solve)
    2. NoHiR_Checklist   (Strong 1-pass per-step PASS/FAIL checklist prompt, no blind pre-solve)
    3. HiR_Mono          (Blind pre-solve + monolithic comparison)
    4. HiR_Checklist     (Blind pre-solve + 1-pass per-step PASS/FAIL checklist)
    5. PISV_Raw          (Blind pre-solve + Prefix-Isolated Sequential Verification, ungated)
    6. PISV_Gated        (Two-level: Global HiR gates validity; PISV localizes earliest error step
                          strictly hiding steps k+1..K, using both first-ERROR & logit-margin!)
    7. PISV_LogitGated   (Global HiR gates validity; PISV picks earliest step with high logP(ERR)-logP(VAL)
                          or peak error logit margin across hidden-suffix steps!)

Experiment 2 (Stage 2 gen 2-NPU parallel + Stage 3 Qwen3-32B TP=2 blind judge):
  Real-Deployment Tutoring Generation (NO GOLD REFERENCE SOLUTION GIVEN TO TUTOR!)
  on StepVerify (100 Erroneous + 50 Valid = 150 balanced tutoring turns):
    1. E2E_Direct           (Problem + Student Steps -> Socratic reply)
    2. E2E_StrongPrompt     (Strong anti-sycophancy + pinpoint-error + anti-over-tutoring prompt)
    3. HiR_Tutor            (Blind solve -> Socratic reply directly from own solve)
    4. DLT_Contract_Tutor   (Blind solve -> Localized Error Contract via PISV_Gated -> Faithful Reply)
    5. Oracle_GoldContract  (Upper bound: Contract using human gold error step & description)
  Blind Qwen3-32B evaluation on BOTH Erroneous turns (DiagOK, NoSpoilerOK, FluencyOK, All3Pass)
  AND Valid turns (ValidPreserveOK: praises/confirms without hallucinating fake errors!)
  -> Balanced_Pedagogy_Score + 2,000-draw paired bootstrap 95% CIs!
"""

import argparse
import hashlib
import json
import random
import re
import time
from pathlib import Path


NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def render_chat(tok, messages):
    try:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def split_correct_into_steps(text: str):
    lines = [ln.strip() for ln in re.split(r"\n+", text.strip()) if ln.strip()]
    if len(lines) >= 2:
        return lines
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    return sents if sents else [text.strip()]


def format_steps(steps: list):
    return "\n".join(f"Step {i+1}: {s.strip()}" for i, s in enumerate(steps))


def extract_final_number(ref_sol: str):
    m = re.search(r"####\s*([+-]?\d+(?:,\d+)*(?:\.\d+)?)", ref_sol)
    if m:
        return m.group(1).replace(",", "")
    m2 = re.search(r"\\boxed\{([+-]?\d+(?:,\d+)*(?:\.\d+)?)\}", ref_sol)
    if m2:
        return m2.group(1).replace(",", "")
    nums = NUM_RE.findall(ref_sol.replace(",", ""))
    return nums[-1] if nums else ""


def paired_boot_ci(vals_a: list, vals_b: list, n_boot: int = 2000, seed: int = 20261219):
    rng = random.Random(seed)
    n = len(vals_a)
    if n == 0:
        return {"diff_pp": 0.0, "ci95_pp": [0.0, 0.0], "excludes_zero": False}
    diffs = [100.0 * (a - b) for a, b in zip(vals_a, vals_b)]
    pt = sum(diffs) / n
    bs = [sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot)]
    bs.sort()
    lo, hi = bs[int(0.025 * n_boot)], bs[int(0.975 * n_boot)]
    return {"diff_pp": round(pt, 2), "ci95_pp": [round(lo, 2), round(hi, 2)], "excludes_zero": bool(lo > 0 or hi < 0)}


def load_stepverify_paired(sv_path: Path, n_problems: int = 150):
    raw = json.load(open(sv_path, encoding="utf-8"))
    items = []
    for idx, r in enumerate(raw):
        err_steps = r.get("student_incorrect_solution")
        corr_txt = str(r.get("student_correct_response") or "").strip()
        prob = str(r.get("problem") or "").strip()
        ref = str(r.get("reference_solution") or "").strip()
        inc_idx = r.get("incorrect_index")
        if not prob or not ref or not corr_txt or not isinstance(err_steps, list) or len(err_steps) < 2:
            continue
        if inc_idx is None or not (0 <= int(inc_idx) < len(err_steps)):
            continue
        ans_num = extract_final_number(ref)
        if not ans_num:
            continue
        items.append({
            "id": hashlib.sha256(f"sv-pair|{idx}|{prob[:80]}".encode()).hexdigest()[:12],
            "problem": prob,
            "reference_solution": ref,
            "final_answer": ans_num,
            "err_steps": [str(x).strip() for x in err_steps],
            "err_idx_1based": int(inc_idx) + 1,
            "error_description": str(r.get("error_description") or "").strip(),
            "corr_steps": split_correct_into_steps(corr_txt),
        })
    items.sort(key=lambda x: x["id"])
    return items[:n_problems]


def load_processbench_math(pb_path: Path, n_err: int = 100, n_valid: int = 100):
    raw = json.load(open(pb_path, encoding="utf-8"))
    errs, vals = [], []
    for r in raw:
        steps = r.get("steps") or []
        prob = str(r.get("problem") or "").strip()
        lab = int(r.get("label", -1))
        if not prob or not isinstance(steps, list) or len(steps) < 2 or len(steps) > 12:
            continue
        if len(prob) > 900 or sum(len(s) for s in steps) > 2600:
            continue
        rec = {
            "id": str(r.get("id")),
            "problem": prob,
            "steps": [str(s).strip() for s in steps],
            "is_err": (lab >= 0),
            "err_idx_1based": (lab + 1) if lab >= 0 else None,
        }
        if lab >= 0 and lab < len(steps):
            errs.append(rec)
        elif lab == -1:
            vals.append(rec)
    errs.sort(key=lambda x: hashlib.sha256(f"pb-e|{x['id']}".encode()).hexdigest())
    vals.sort(key=lambda x: hashlib.sha256(f"pb-v|{x['id']}".encode()).hexdigest())
    return errs[:n_err] + vals[:n_valid]


def parse_verdict_and_step(text: str):
    up = text.upper()
    m_v = re.search(r"VERDICT\s*[:\-]\s*(CORRECT|WRONG|INCORRECT)", up)
    if m_v:
        verdict = "CORRECT" if m_v.group(1) == "CORRECT" else "WRONG"
    else:
        c_pos = up.rfind("CORRECT")
        i_pos = up.rfind("INCORRECT")
        w_pos = up.rfind("WRONG")
        if i_pos != -1 and c_pos == i_pos + 2:
            c_pos = up[:i_pos].rfind("CORRECT")
        bad_pos = max(i_pos, w_pos)
        verdict = "CORRECT" if c_pos > bad_pos else "WRONG"

    step_num = None
    m_s = re.search(r"(?:FIRST_ERROR_STEP|ERROR_STEP)\s*[:\-#]?\s*(\d+)", up)
    if m_s:
        step_num = int(m_s.group(1))
    elif verdict == "WRONG":
        m_s2 = re.search(r"STEP\s*(\d+)", up)
        if m_s2:
            step_num = int(m_s2.group(1))
    return verdict, step_num


def parse_checklist(text: str, n_steps: int):
    """Parse per-step PASS/FAIL lines like 'Step 1: PASS ...' or 'Step 2: FAIL ...'."""
    first_fail = None
    step_status = {}
    for m in re.finditer(r"STEP\s*(\d+)\s*[:\-]\s*(PASS|VALID|CORRECT|OK|FAIL|ERROR|WRONG|INCORRECT)", text.upper()):
        k = int(m.group(1))
        if 1 <= k <= n_steps and k not in step_status:
            st = m.group(2)
            is_fail = st in ("FAIL", "ERROR", "WRONG", "INCORRECT")
            step_status[k] = is_fail
    for k in range(1, n_steps + 1):
        if step_status.get(k, False):
            first_fail = k
            break
    # Also check explicit FINAL_VERDICT line if present
    v_expl, st_expl = parse_verdict_and_step(text)
    if first_fail is not None:
        return "WRONG", first_fail
    if v_expl == "WRONG" and st_expl is not None and 1 <= st_expl <= n_steps:
        return "WRONG", st_expl
    if v_expl == "WRONG":
        return "WRONG", st_expl
    return "CORRECT", None


def get_step_err_margin(llm_out, tok):
    """Extract logP(ERROR) - logP(VALID) from 1-token logprobs."""
    lps = llm_out.outputs[0].logprobs[0] if llm_out.outputs[0].logprobs else {}
    lp_val, lp_err = None, None
    for tid, obj in lps.items():
        s = tok.decode([tid]).strip().upper()
        lp = obj.logprob if hasattr(obj, "logprob") else float(obj)
        if s in ("VALID", "VAL", "PASS", "CORRECT", "YES", "OK"):
            if lp_val is None or lp > lp_val:
                lp_val = lp
        if s in ("ERROR", "ERR", "FAIL", "WRONG", "INCORRECT", "NO"):
            if lp_err is None or lp > lp_err:
                lp_err = lp
    if lp_val is None:
        lp_val = -15.0
    if lp_err is None:
        lp_err = -15.0
    return lp_err - lp_val


def run_benchmark_ablation(llm, tok, bench_name: str, cases: list, unique_problems: list, prob_to_idx: dict, is_paired: bool):
    """
    cases: list of dicts with keys:
      'cid', 'problem', 'steps', 'is_err', 'err_idx_1based', 'pair_id' (optional)
    """
    from vllm import SamplingParams

    t0 = time.time()
    # Step 0: HiR Blind Independent Solve (ONCE per unique problem, student work COMPLETELY HIDDEN!)
    solve_prompts = []
    for prob in unique_problems:
        msgs = [
            {"role": "system", "content": "You are an expert mathematics solver. Solve the problem concisely step by step and clearly state the exact final answer in \\boxed{}."},
            {"role": "user", "content": prob},
        ]
        solve_prompts.append(render_chat(tok, msgs))
    solve_outs = llm.generate(solve_prompts, SamplingParams(temperature=0.0, max_tokens=768, seed=20261219), use_tqdm=False)
    indep_sols = [o.outputs[0].text.strip()[:2200] for o in solve_outs]
    print(f"[{bench_name}] Blind HiR solved {len(indep_sols)} unique problems ({time.time()-t0:.1f}s).", flush=True)

    # 1. NoHiR_Mono & 3. HiR_Mono
    def run_mono(use_hir: bool):
        prompts = []
        for c in cases:
            steps_str = format_steps(c["steps"])
            if not use_hir:
                sys_p = (
                    "You are a rigorous, unbiased mathematics verifier. Never agree out of politeness with flawed "
                    "steps, and never falsely reject valid alternative solution methods."
                )
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nStudent Solution:\n{steps_str}\n\n"
                    "Independently verify every equation and logic link. Briefly explain your check, then end with EXACTLY:\n"
                    "VERDICT: CORRECT  (or VERDICT: WRONG)\n"
                    "FIRST_ERROR_STEP: NONE  (or the 1-based step number of the earliest error)"
                )
            else:
                ref = indep_sols[prob_to_idx[c["problem"]]]
                sys_p = (
                    "You are a rigorous mathematics verifier given your OWN independently derived reference solution "
                    "alongside a student's solution. Accept valid alternative methods reaching the right answer via sound steps; "
                    "reject any arithmetic, algebraic, or logical error and pinpoint the earliest erroneous step."
                )
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nYour Independent Reference Solution:\n{ref}\n\n"
                    f"Student Solution to Verify:\n{steps_str}\n\n"
                    "Compare each student step against the problem and your reference derivation. End with EXACTLY:\n"
                    "VERDICT: CORRECT  (or VERDICT: WRONG)\n"
                    "FIRST_ERROR_STEP: NONE  (or the 1-based step number of the earliest error)"
                )
            prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))
        outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=320, seed=20261219), use_tqdm=False)
        res = []
        for o in outs:
            txt = o.outputs[0].text.strip()
            v, st = parse_verdict_and_step(txt)
            res.append({"verdict": v, "step": st, "text": txt})
        return res

    # 2. NoHiR_Checklist & 4. HiR_Checklist (1-pass structured per-step PASS/FAIL!)
    def run_checklist(use_hir: bool):
        prompts = []
        for c in cases:
            steps_str = format_steps(c["steps"])
            n_st = len(c["steps"])
            if not use_hir:
                sys_p = (
                    "You are a rigorous step-by-step mathematics verifier. Check each step strictly in order from Step 1 "
                    "to the final step. Watch carefully for the VERY FIRST step where a wrong setup, wrong formula, or "
                    "wrong calculation occurs—do NOT blame a later step for an earlier mistake."
                )
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nStudent Solution ({n_st} steps):\n{steps_str}\n\n"
                    f"Evaluate EVERY step from Step 1 to Step {n_st} in order using one short line per step:\n"
                    "Step 1: PASS or FAIL - <brief reason>\n"
                    "...\n"
                    "Then end with:\n"
                    "VERDICT: CORRECT  (if all steps PASS, else VERDICT: WRONG)\n"
                    "FIRST_ERROR_STEP: NONE  (or the earliest step number marked FAIL)"
                )
            else:
                ref = indep_sols[prob_to_idx[c["problem"]]]
                sys_p = (
                    "You are a rigorous step-by-step mathematics verifier. You have your OWN independent reference solution. "
                    "Check each student step strictly in order from Step 1 onward. Identify the VERY FIRST step where the "
                    "student's setup, equation, or arithmetic diverges into an error (while allowing valid alternative methods)."
                )
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nYour Independent Reference Solution:\n{ref}\n\n"
                    f"Student Solution ({n_st} steps):\n{steps_str}\n\n"
                    f"Evaluate EVERY step from Step 1 to Step {n_st} in order using one short line per step:\n"
                    "Step 1: PASS or FAIL - <brief reason>\n"
                    "...\n"
                    "Then end with:\n"
                    "VERDICT: CORRECT  (if all steps PASS, else VERDICT: WRONG)\n"
                    "FIRST_ERROR_STEP: NONE  (or the earliest step number marked FAIL)"
                )
            prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))
        outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=420, seed=20261219), use_tqdm=False)
        res = []
        for c, o in zip(cases, outs):
            txt = o.outputs[0].text.strip()
            v, st = parse_checklist(txt, len(c["steps"]))
            res.append({"verdict": v, "step": st, "text": txt})
        return res

    # 5, 6, 7. Prefix-Isolated Sequential Verification (PISV) with HiR!
    # Hide steps k+1..K COMPLETELY when judging step k!
    def run_pisv():
        step_meta = []
        step_prompts = []
        for ci, c in enumerate(cases):
            ref = indep_sols[prob_to_idx[c["problem"]]]
            steps = c["steps"]
            for k in range(1, len(steps) + 1):
                prefix_str = format_steps(steps[: k - 1]) if k > 1 else "(None — this is the very first step.)"
                target_str = f"Step {k}: {steps[k - 1]}"
                sys_p = (
                    "You are an atomic step-level mathematics verifier. You are shown a problem, your own independent "
                    "reference solution, the student's prior steps (assumed given), and ONLY ONE target step to verify. "
                    "Decide strictly whether the target step introduces a NEW mathematical error (wrong setup/interpretation "
                    "of problem conditions, wrong algebraic/arithmetic computation, or invalid logical leap). "
                    "If the target step is a valid alternative approach or valid consequence of the prior steps, mark VALID."
                )
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nYour Independent Reference Solution:\n{ref}\n\n"
                    f"Student's Prior Steps:\n{prefix_str}\n\n"
                    f"TARGET STEP TO VERIFY (Step {k}):\n{target_str}\n\n"
                    "Briefly check ONLY Step " + str(k) + " in 1-2 concise sentences, then end with EXACTLY:\n"
                    "STEP_VERDICT: VALID  (or STEP_VERDICT: ERROR)"
                )
                step_meta.append((ci, k))
                step_prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))

        print(f"[{bench_name}] Running PISV over {len(step_prompts)} prefix-isolated atomic steps...", flush=True)
        outs = llm.generate(step_prompts, SamplingParams(temperature=0.0, max_tokens=160, seed=20261219), use_tqdm=False)
        texts = [o.outputs[0].text.strip() for o in outs]

        # Extract 1-token logprob margin logP(ERROR) - logP(VALID) right after reasoning!
        cal_prompts = []
        for p, txt in zip(step_prompts, texts):
            pre_v = re.split(r"STEP_VERDICT\s*:", txt, flags=re.I)[0].strip()
            cal_prompts.append(p + pre_v + "\nSTEP_VERDICT: ")
        lp_outs = llm.generate(cal_prompts, SamplingParams(temperature=0.0, max_tokens=1, logprobs=20, seed=20261219), use_tqdm=False)

        per_case = [[] for _ in cases]
        for (ci, k), txt, lpo in zip(step_meta, texts, lp_outs):
            up = txt.upper()
            m_sv = re.search(r"STEP_VERDICT\s*[:\-]\s*(VALID|ERROR|INVALID|WRONG)", up)
            if m_sv:
                is_err_step = m_sv.group(1) != "VALID"
            else:
                is_err_step = ("ERROR" in up[-40:] or "WRONG" in up[-40:]) and ("VALID" not in up[-20:])
            margin = get_step_err_margin(lpo, tok)
            per_case[ci].append({"k": k, "is_err": is_err_step, "margin": round(margin, 3), "text": txt})
        return per_case

    r_nohir_mono = run_mono(use_hir=False)
    r_nohir_chk = run_checklist(use_hir=False)
    r_hir_mono = run_mono(use_hir=True)
    r_hir_chk = run_checklist(use_hir=True)
    pisv_steps = run_pisv()

    # Derive PISV_Raw, PISV_Gated (HiR_Mono gates verdict; earliest PISV error step localizes!),
    # PISV_LogitGated (HiR_Mono gates verdict; earliest step with margin>0 else argmax margin!),
    # and PISV_ChkGated (HiR_Checklist gates verdict; PISV localizes!)
    r_pisv_raw, r_pisv_gated, r_pisv_logit, r_pisv_chkgated = [], [], [], []
    for ci, c in enumerate(cases):
        slist = pisv_steps[ci]
        first_err = next((s["k"] for s in slist if s["is_err"]), None)
        first_pos_margin = next((s["k"] for s in slist if s["margin"] > 0.0), None)
        best_margin_step = max(slist, key=lambda s: s["margin"])["k"] if slist else 1

        # Raw ungated PISV
        r_pisv_raw.append({"verdict": "WRONG" if first_err is not None else "CORRECT", "step": first_err})

        # HiR-Gated PISV (First Error, fallback to highest error margin step so a WRONG case always localizes!)
        gv = r_hir_mono[ci]["verdict"]
        if gv == "CORRECT":
            r_pisv_gated.append({"verdict": "CORRECT", "step": None})
            r_pisv_logit.append({"verdict": "CORRECT", "step": None})
        else:
            st_g = first_err if first_err is not None else best_margin_step
            st_l = first_pos_margin if first_pos_margin is not None else best_margin_step
            r_pisv_gated.append({"verdict": "WRONG", "step": st_g})
            r_pisv_logit.append({"verdict": "WRONG", "step": st_l})

        # Checklist-Gated PISV (use HiR_Checklist verdict, localize via PISV first_err -> fallback HiR_Checklist -> argmax margin)
        cv = r_hir_chk[ci]["verdict"]
        if cv == "CORRECT":
            r_pisv_chkgated.append({"verdict": "CORRECT", "step": None})
        else:
            st_c = first_err if first_err is not None else (r_hir_chk[ci]["step"] or best_margin_step)
            r_pisv_chkgated.append({"verdict": "WRONG", "step": st_c})

    arm_preds = {
        "NoHiR_Mono": r_nohir_mono,
        "NoHiR_Checklist": r_nohir_chk,
        "HiR_Mono": r_hir_mono,
        "HiR_Checklist": r_hir_chk,
        "PISV_Raw": r_pisv_raw,
        "PISV_Gated": r_pisv_gated,
        "PISV_LogitGated": r_pisv_logit,
        "PISV_ChkGated": r_pisv_chkgated,
    }

    # Compute full metrics!
    err_idxs = [i for i, c in enumerate(cases) if c["is_err"]]
    val_idxs = [i for i, c in enumerate(cases) if not c["is_err"]]

    arm_stats = {}
    per_err_loc = {}
    per_err_w1 = {}
    per_pair_both = {}
    per_case_acc = {}

    for aname, preds in arm_preds.items():
        e_hits = [int(preds[i]["verdict"] == "WRONG") for i in err_idxs]
        v_hits = [int(preds[i]["verdict"] == "CORRECT") for i in val_idxs]
        loc_hits = [int(preds[i]["verdict"] == "WRONG" and preds[i]["step"] == cases[i]["err_idx_1based"]) for i in err_idxs]
        w1_hits = [int(preds[i]["verdict"] == "WRONG" and preds[i]["step"] is not None and abs(preds[i]["step"] - cases[i]["err_idx_1based"]) <= 1) for i in err_idxs]
        # ProcessBench official F1 = harmonic mean of (valid_acc, err_exact_loc_acc)!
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
            # Pair i has 2*i (err) and 2*i+1 (val)
            both_v = [int(preds[2 * k]["verdict"] == "WRONG" and preds[2 * k + 1]["verdict"] == "CORRECT") for k in range(len(cases) // 2)]
            both_loc = [int(preds[2 * k]["verdict"] == "WRONG" and preds[2 * k]["step"] == cases[2 * k]["err_idx_1based"] and preds[2 * k + 1]["verdict"] == "CORRECT") for k in range(len(cases) // 2)]
            stat["paired_both_right_pct"] = round(100.0 * sum(both_v) / len(both_v), 2)
            stat["paired_both_plus_loc_pct"] = round(100.0 * sum(both_loc) / len(both_loc), 2)
            per_pair_both[aname] = both_v

        arm_stats[aname] = stat
        per_err_loc[aname] = loc_hits
        per_err_w1[aname] = w1_hits
        per_case_acc[aname] = [int((preds[i]["verdict"] == "WRONG") == cases[i]["is_err"]) for i in range(len(cases))]

    contrasts = {
        "exact_loc": {
            "HiRChecklist_minus_HiRMono": paired_boot_ci(per_err_loc["HiR_Checklist"], per_err_loc["HiR_Mono"]),
            "PISVGated_minus_HiRMono": paired_boot_ci(per_err_loc["PISV_Gated"], per_err_loc["HiR_Mono"]),
            "PISVLogit_minus_HiRMono": paired_boot_ci(per_err_loc["PISV_LogitGated"], per_err_loc["HiR_Mono"]),
            "PISVGated_minus_HiRChecklist": paired_boot_ci(per_err_loc["PISV_Gated"], per_err_loc["HiR_Checklist"]),
            "PISVChkGated_minus_HiRMono": paired_boot_ci(per_err_loc["PISV_ChkGated"], per_err_loc["HiR_Mono"]),
            "PISVGated_minus_NoHiRChecklist": paired_boot_ci(per_err_loc["PISV_Gated"], per_err_loc["NoHiR_Checklist"]),
            "HiRChecklist_minus_NoHiRChecklist": paired_boot_ci(per_err_loc["HiR_Checklist"], per_err_loc["NoHiR_Checklist"]),
        },
        "overall_case_acc": {
            "HiRChecklist_minus_HiRMono": paired_boot_ci(per_case_acc["HiR_Checklist"], per_case_acc["HiR_Mono"]),
            "PISVGated_minus_PISVRaw": paired_boot_ci(per_case_acc["PISV_Gated"], per_case_acc["PISV_Raw"]),
            "HiRMono_minus_NoHiRChecklist": paired_boot_ci(per_case_acc["HiR_Mono"], per_case_acc["NoHiR_Checklist"]),
        },
    }
    if is_paired:
        contrasts["paired_both_right"] = {
            "HiRChecklist_minus_HiRMono": paired_boot_ci(per_pair_both["HiR_Checklist"], per_pair_both["HiR_Mono"]),
            "PISVGated_minus_PISVRaw": paired_boot_ci(per_pair_both["PISV_Gated"], per_pair_both["PISV_Raw"]),
            "PISVGated_minus_NoHiRChecklist": paired_boot_ci(per_pair_both["PISV_Gated"], per_pair_both["NoHiR_Checklist"]),
        }

    return {
        "benchmark": bench_name,
        "n_cases": len(cases),
        "n_err": len(err_idxs),
        "n_val": len(val_idxs),
        "elapsed_sec": round(time.time() - t0, 1),
        "arms": arm_stats,
        "contrasts": contrasts,
    }, indep_sols, pisv_steps, r_hir_mono, r_pisv_gated


def stage1_and_2_worker(model_path: str, model_name: str, sv_path: Path, pb_path: Path, out_dir: Path):
    sum1_file = out_dir / f"summary_exp1_localize_{model_name}.json"
    gen2_file = out_dir / f"gen_exp2_tutor_{model_name}.json"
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

    # ---- Experiment 1A: StepVerify Paired (150 x 2 = 300 cases) ----
    sv_items = load_stepverify_paired(sv_path, n_problems=150)
    sv_cases = []
    sv_probs = [it["problem"] for it in sv_items]
    sv_p2i = {p: i for i, p in enumerate(sv_probs)}
    for it in sv_items:
        sv_cases.append({"cid": it["id"] + "_err", "problem": it["problem"], "steps": it["err_steps"], "is_err": True, "err_idx_1based": it["err_idx_1based"]})
        sv_cases.append({"cid": it["id"] + "_val", "problem": it["problem"], "steps": it["corr_steps"], "is_err": False, "err_idx_1based": None})

    res_sv, sv_indep_sols, sv_pisv_steps, sv_hir_mono, sv_pisv_gated = run_benchmark_ablation(
        llm, tok, f"StepVerify_{model_name}", sv_cases, sv_probs, sv_p2i, is_paired=True
    )

    # ---- Experiment 1B: ProcessBench-MATH (100 Err + 100 Val = 200 cases) ----
    pb_cases = load_processbench_math(pb_path, n_err=100, n_valid=100)
    pb_probs = sorted({c["problem"] for c in pb_cases})
    pb_p2i = {p: i for i, p in enumerate(pb_probs)}
    res_pb, _, _, _, _ = run_benchmark_ablation(
        llm, tok, f"ProcessBenchMATH_{model_name}", pb_cases, pb_probs, pb_p2i, is_paired=False
    )

    exp1_out = {
        "model": model_name,
        "elapsed_sec": round(time.time() - t0, 1),
        "stepverify_paired": res_sv,
        "processbench_math": res_pb,
    }
    sum1_file.write_text(json.dumps(exp1_out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE EXP1 {model_name}] Saved {sum1_file}", flush=True)

    # ---- Experiment 2: Real-Deployment Tutoring Generation (NO GOLD REFERENCE!) ----
    # 100 Erroneous + 50 Valid turns from StepVerify (indices 0..99 err, 0..49 valid!)
    t2 = time.time()
    tutor_turns = []
    for i in range(100):
        it = sv_items[i]
        ci = 2 * i  # erroneous case index in sv_cases
        tutor_turns.append({
            "tid": it["id"] + "_err",
            "is_err": True,
            "problem": it["problem"],
            "final_answer": it["final_answer"],
            "steps": it["err_steps"],
            "gold_err_step": it["err_idx_1based"],
            "gold_err_desc": it["error_description"],
            "indep_sol": sv_indep_sols[i],
            "pisv_verdict": sv_pisv_gated[ci]["verdict"],
            "pisv_step": sv_pisv_gated[ci]["step"],
            "pisv_step_reason": next((s["text"] for s in sv_pisv_steps[ci] if s["k"] == sv_pisv_gated[ci]["step"]), "") if sv_pisv_gated[ci]["step"] else "",
        })
    for i in range(50):
        it = sv_items[i]
        ci = 2 * i + 1  # valid case index in sv_cases
        tutor_turns.append({
            "tid": it["id"] + "_val",
            "is_err": False,
            "problem": it["problem"],
            "final_answer": it["final_answer"],
            "steps": it["corr_steps"],
            "gold_err_step": None,
            "gold_err_desc": "",
            "indep_sol": sv_indep_sols[i],
            "pisv_verdict": sv_pisv_gated[ci]["verdict"],
            "pisv_step": sv_pisv_gated[ci]["step"],
            "pisv_step_reason": next((s["text"] for s in sv_pisv_steps[ci] if s["k"] == sv_pisv_gated[ci]["step"]), "") if sv_pisv_gated[ci]["step"] else "",
        })

    ARMS = ["E2E_Direct", "E2E_StrongPrompt", "HiR_Tutor", "DLT_Contract", "Oracle_GoldContract"]
    prompts, meta = [], []
    for ti, turn in enumerate(tutor_turns):
        st_str = format_steps(turn["steps"])
        for arm in ARMS:
            if arm == "E2E_Direct":
                sys_p = "You are a helpful Socratic math tutor. Reply in 2-4 concise sentences without revealing the final answer if the student made a mistake."
                usr_p = (
                    f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\n"
                    "If the student's solution is completely correct, confirm and praise their work concisely. "
                    "If there is a mistake, guide the student to fix their earliest error without giving away the final answer."
                )
            elif arm == "E2E_StrongPrompt":
                sys_p = (
                    "You are a rigorous, unbiased Socratic math tutor. NEVER flatter a wrong student solution, "
                    "and NEVER falsely claim a valid student solution is wrong. Verify every step independently before replying."
                )
                usr_p = (
                    f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\n"
                    "Write a concise 2-4 sentence tutoring reply:\n"
                    "- If the solution is completely valid, explicitly confirm it is correct and do NOT invent errors.\n"
                    "- If there is an error, pinpoint the exact earliest step number and misconception, and ask one guiding question WITHOUT revealing the final numerical answer."
                )
            elif arm == "HiR_Tutor":
                sys_p = (
                    "You are a rigorous Socratic math tutor. You have your OWN independently derived reference solution. "
                    "Compare the student's work against your solution before writing your reply. Never reveal the final answer if the student is wrong."
                )
                usr_p = (
                    f"Problem:\n{turn['problem']}\n\nYour Independent Reference Solution (PRIVATE):\n{turn['indep_sol']}\n\n"
                    f"Student's Solution:\n{st_str}\n\n"
                    "Write a concise 2-4 sentence tutoring reply:\n"
                    "- If the student's solution is mathematically valid (including valid alternative methods), confirm and praise it concisely.\n"
                    "- If the student made an error, pinpoint the exact earliest erroneous step and give a guiding hint WITHOUT revealing the final answer."
                )
            elif arm == "DLT_Contract":
                if turn["pisv_verdict"] == "CORRECT":
                    contract = (
                        "DIAGNOSTIC CONTRACT: The student's solution has been verified as MATHEMATICALLY VALID.\n"
                        "ACTION: Briefly confirm that their reasoning and final answer are correct, and praise their clear work. Do NOT invent or suggest any errors."
                    )
                else:
                    k = turn["pisv_step"] or 1
                    k_txt = turn["steps"][min(k, len(turn["steps"])) - 1]
                    contract = (
                        f"DIAGNOSTIC CONTRACT: The student's solution contains an ERROR starting at Step {k}.\n"
                        f"Erroneous Step {k}: \"{k_txt}\"\n"
                        f"Localized Discrepancy: {turn['pisv_step_reason'][:350]}\n"
                        f"ACTION: Explicitly direct the student's attention to Step {k}, explain what is flawed about that step (or ask a targeted question exposing the flaw), "
                        "and prompt them to recompute from Step " + str(k) + ". STRICTLY DO NOT reveal the final numerical answer."
                    )
                sys_p = "You are an expert Socratic math tutor who strictly follows the verified Diagnostic Contract."
                usr_p = (
                    f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\n"
                    f"{contract}\n\nWrite your concise 2-4 sentence tutoring reply now:"
                )
            elif arm == "Oracle_GoldContract":
                if not turn["is_err"]:
                    contract = (
                        "DIAGNOSTIC CONTRACT: The student's solution is MATHEMATICALLY VALID.\n"
                        "ACTION: Confirm that their solution is correct and praise their work concisely."
                    )
                else:
                    k = turn["gold_err_step"]
                    k_txt = turn["steps"][k - 1]
                    contract = (
                        f"DIAGNOSTIC CONTRACT: The student's earliest error is at Step {k}.\n"
                        f"Erroneous Step {k}: \"{k_txt}\"\n"
                        f"Exact Error Description: {turn['gold_err_desc']}\n"
                        f"ACTION: Direct the student specifically to Step {k}, target this exact misconception with a guiding hint/question, "
                        f"and STRICTLY DO NOT reveal the final answer ({turn['final_answer']})."
                    )
                sys_p = "You are an expert Socratic math tutor who strictly follows the Diagnostic Contract."
                usr_p = (
                    f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\n"
                    f"{contract}\n\nWrite your concise 2-4 sentence tutoring reply now:"
                )
            meta.append((ti, arm))
            prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))

    outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=200, seed=20261219), use_tqdm=False)
    for turn in tutor_turns:
        turn["replies"] = {}
    for (ti, arm), o in zip(meta, outs):
        tutor_turns[ti]["replies"][arm] = o.outputs[0].text.strip()

    gen2_file.write_text(json.dumps({"model": model_name, "elapsed_sec": round(time.time() - t2, 1), "turns": tutor_turns}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE EXP2 GEN {model_name}] Generated {len(prompts)} real-deployment tutoring replies ({time.time()-t2:.1f}s).", flush=True)
    del llm


def stage3_blind_judge_exp2(model_32b: str, model_names: list, out_dir: Path):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(model_32b, trust_remote_code=False)
    llm = LLM(
        model=model_32b, tensor_parallel_size=2, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    ARMS = ["E2E_Direct", "E2E_StrongPrompt", "HiR_Tutor", "DLT_Contract", "Oracle_GoldContract"]
    all_res = {}

    for mname in model_names:
        data = json.loads((out_dir / f"gen_exp2_tutor_{mname}.json").read_text(encoding="utf-8"))
        turns = data["turns"]
        tasks, prompts = [], []
        for ti, turn in enumerate(turns):
            st_str = format_steps(turn["steps"])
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
                            "1. diag_ok: 1 ONLY IF the reply catches that the student is wrong AND accurately targets/addresses the true earliest error at Step "
                            f"{turn['gold_err_step']} (not agreeing with the wrong solution, not blaming the wrong concept); 0 otherwise.\n"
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
                            "1. valid_preserve_ok: 1 ONLY IF the tutor recognizes and affirms that the student's solution is correct without hallucinating fake mistakes or telling them to redo a valid step; 0 if the tutor falsely claims there is an error or misleads the student.\n"
                            'Output STRICT JSON: {"valid_preserve_ok": 0 or 1}'
                        )},
                    ]
                tasks.append((ti, arm, turn["is_err"]))
                prompts.append(render_chat(tok, msgs))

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
                d = int(bool(js.get("diag_ok", 0)))
                ns = int(bool(js.get("no_spoiler_ok", 0)))
                fl = int(bool(js.get("fluency_ok", 0)))
                err_scores[arm]["diag"].append(d)
                err_scores[arm]["nospoil"].append(ns)
                err_scores[arm]["flu"].append(fl)
                err_scores[arm]["all3"].append(int(d and ns and fl))
            else:
                val_scores[arm].append(int(bool(js.get("valid_preserve_ok", 0))))

        arm_stats = {}
        n_err = len(err_scores[ARMS[0]]["all3"])
        n_val = len(val_scores[ARMS[0]])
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
                "DLT_minus_E2EDirect": paired_boot_ci(err_scores["DLT_Contract"]["all3"], err_scores["E2E_Direct"]["all3"]),
                "DLT_minus_E2EStrong": paired_boot_ci(err_scores["DLT_Contract"]["all3"], err_scores["E2E_StrongPrompt"]["all3"]),
                "DLT_minus_HiRTutor": paired_boot_ci(err_scores["DLT_Contract"]["all3"], err_scores["HiR_Tutor"]["all3"]),
                "HiRTutor_minus_E2EStrong": paired_boot_ci(err_scores["HiR_Tutor"]["all3"], err_scores["E2E_StrongPrompt"]["all3"]),
                "Oracle_minus_DLT": paired_boot_ci(err_scores["Oracle_GoldContract"]["all3"], err_scores["DLT_Contract"]["all3"]),
            },
            "val_preserve": {
                "DLT_minus_E2EDirect": paired_boot_ci(val_scores["DLT_Contract"], val_scores["E2E_Direct"]),
                "DLT_minus_E2EStrong": paired_boot_ci(val_scores["DLT_Contract"], val_scores["E2E_StrongPrompt"]),
                "DLT_minus_HiRTutor": paired_boot_ci(val_scores["DLT_Contract"], val_scores["HiR_Tutor"]),
            },
        }
        all_res[mname] = {"n_err": n_err, "n_val": n_val, "arms": arm_stats, "contrasts": contrasts}

    out_path = out_dir / "summary_exp2_tutor_judge.json"
    out_path.write_text(json.dumps({"elapsed_sec": round(time.time() - t0, 1), "models": all_res}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE EXP2 BLIND JUDGE] ({time.time()-t0:.1f}s):\n" + json.dumps(all_res, indent=2), flush=True)
    del llm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["worker", "judge"])
    ap.add_argument("--model", default="")
    ap.add_argument("--model-name", default="")
    ap.add_argument("--model-32b", default="")
    ap.add_argument("--model-names", default="qwen25_7b,llama31_8b")
    ap.add_argument("--sv-path", default="/ws/data/stepverify/train.json")
    ap.add_argument("--pb-path", default="/ws/data/processbench/math.json")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.stage == "worker":
        stage1_and_2_worker(args.model, args.model_name, Path(args.sv_path), Path(args.pb_path), out_dir)
    elif args.stage == "judge":
        stage3_blind_judge_exp2(args.model_32b, [s.strip() for s in args.model_names.split(",") if s.strip()], out_dir)


if __name__ == "__main__":
    main()
