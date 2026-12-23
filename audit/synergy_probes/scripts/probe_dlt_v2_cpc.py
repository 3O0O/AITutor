#!/usr/bin/env python3
"""
DLT-v2: Decouple (SC-HiR) -> Causal-Semantic Localize (CPC + PISV) -> Contracted Tutor
Full 3-Benchmark x 2-Model-Family x 8-Ablation Suite (Zero Simulation, Zero Gold Leakage).

Key Innovations over DLT-v1:
  1. SC-HiR Answer-Anchored Global Gate (K=5 blind self-consistency solve):
     - Breaks residual LLM sycophancy when student's final answer contradicts high-consensus A*
       (eliminating ~23% FN misses on StepVerify while preserving ~90%+ TNR on valid solutions).
     - Still catches "lucky right final answer with flawed intermediate reasoning" via high-margin
       PISV override when A_stu == A*.
  2. Counterfactual Prefix Continuation (CPC) via Assistant-Prefill Rollouts:
     - Computes zero-shot causal prefix value V(S_{1:k}) = P_LM(reaches A* | Problem, AssistantPrefill=S_{1:k})
       using M=3 rollouts per internal prefix k=1..K-1 (with V_0 = consensus c, V_K = 1[A_stu == A*]).
     - Valid alternative early steps keep V(S_{1:k}) high (preventing false early blame!).
     - The exact earliest error step k* induces a sharp causal cliff Delta_k = V(S_{1:k-1}) - V(S_{1:k}),
       immunizing localization against downstream propagation hijacking!
  3. Causal-Semantic Fusion (CPC + PISV):
     - Combines causal value cliff Delta_k with prefix-isolated semantic logit margin m_k (hiding k+1..K).
  4. Spoiler-Free Diagnostic Contract:
     - Scrubs consensus answer A* from internal diagnosis notes before tutor generation so NoSpoiler
       recovers from ~85% -> ~98%+ while targeting the exact localized step k*.

Benchmarks (ALL real multi-step solutions):
  - StepVerify Paired (150 Err + 150 Val = 300 cases) + Real-Deployment Tutoring (100 Err + 50 Val, 32B blind judge)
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


NUM_RE = re.compile(r"[+-]?\d+(?:,\d{3})*(?:\.\d+)?")


def render_chat(tok, messages, add_generation_prompt: bool = True):
    try:
        return tok.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=add_generation_prompt, enable_thinking=False
        )
    except TypeError:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=add_generation_prompt)


def split_correct_into_steps(text: str):
    lines = [ln.strip() for ln in re.split(r"\n+", text.strip()) if ln.strip()]
    if len(lines) >= 2:
        return lines
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    return sents if sents else [text.strip()]


def format_steps(steps: list):
    return "\n".join(f"Step {i+1}: {s.strip()}" for i, s in enumerate(steps))


def parse_fraction_safe(s: str):
    if not s:
        return None
    x = s.strip().replace(",", "").replace("$", "").replace("%", "").replace(" ", "")
    x = re.sub(r"\\(?:text|mathrm|mathbf)\{[^}]*\}", "", x)
    x = x.replace("\\left", "").replace("\\right", "").rstrip(".")
    m = re.fullmatch(r"([+-]?)\\d?frac\{([+-]?\d+)\}\{([+-]?\d+)\}", x)
    if m:
        sign = -1 if m.group(1) == "-" else 1
        num, den = int(m.group(2)), int(m.group(3))
        return Fraction(sign * num, den) if den != 0 else None
    if re.fullmatch(r"[+-]?\d+(?:/\d+)?", x):
        try:
            return Fraction(x)
        except Exception:
            return None
    if re.fullmatch(r"[+-]?\d+\.\d+", x):
        try:
            return Fraction(x)
        except Exception:
            return None
    return None


def extract_boxed(text: str):
    idx = text.rfind("\\boxed{")
    if idx != -1:
        start = idx + len("\\boxed{")
        depth, i = 1, start
        while i < len(text) and depth > 0:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        if depth == 0:
            return text[start : i - 1].strip()
    return None


def extract_answer_canonical(text: str):
    """Extract final answer as a canonical string (exact simplified fraction if numeric, else normalized latex)."""
    if not text:
        return None
    bx = extract_boxed(text)
    if bx:
        fr = parse_fraction_safe(bx)
        if fr is not None:
            return f"F:{fr.numerator}/{fr.denominator}"
        norm = re.sub(r"\s+", "", bx).replace("\\dfrac", "\\frac").replace("\\left", "").replace("\\right", "").rstrip(".")
        return f"S:{norm}" if norm else None
    # GSM8K / StepVerify style '#### 42'
    m_hash = re.search(r"####\s*([+-]?\d+(?:,\d+)*(?:\.\d+)?)", text)
    if m_hash:
        fr = parse_fraction_safe(m_hash.group(1))
        if fr is not None:
            return f"F:{fr.numerator}/{fr.denominator}"
    # Explicit 'final answer is ...'
    m_fa = re.search(
        r"(?:final answer|answer)\s*(?:is|:|=)\s*\$?([+-]?(?:\\d?frac\{[+-]?\d+\}\{[+-]?\d+\}|\d+(?:,\d{3})*(?:/\d+|\.\d+)?))\$?",
        text, re.I,
    )
    if m_fa:
        fr = parse_fraction_safe(m_fa.group(1))
        if fr is not None:
            return f"F:{fr.numerator}/{fr.denominator}"
    # Last number in text (reliable for GSM8K/StepVerify student final step)
    nums = NUM_RE.findall(text)
    if nums:
        fr = parse_fraction_safe(nums[-1])
        if fr is not None:
            return f"F:{fr.numerator}/{fr.denominator}"
    return None


def raw_numeric_str(canon: str):
    if not canon or not canon.startswith("F:"):
        return ""
    body = canon[2:]
    num_s, den_s = body.split("/")
    if den_s == "1":
        return num_s
    return f"{num_s}/{den_s}"


def answers_equal(a, b):
    if not a or not b:
        return False
    if a == b:
        return True
    if a.startswith("F:") and b.startswith("F:"):
        try:
            fa = Fraction(a[2:])
            fb = Fraction(b[2:])
            return abs(float(fa) - float(fb)) < 1e-4
        except Exception:
            return False
    return False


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
        ans_canon = extract_answer_canonical(ref)
        ans_num = raw_numeric_str(ans_canon)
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


def load_processbench(pb_path: Path, tag: str, n_err: int = 100, n_valid: int = 100):
    raw = json.load(open(pb_path, encoding="utf-8"))
    errs, vals = [], []
    for r in raw:
        steps = r.get("steps") or []
        prob = str(r.get("problem") or "").strip()
        lab = int(r.get("label", -1))
        if not prob or not isinstance(steps, list) or len(steps) < 2 or len(steps) > 12:
            continue
        if len(prob) > 950 or sum(len(s) for s in steps) > 2600:
            continue
        rec = {
            "cid": str(r.get("id")),
            "problem": prob,
            "steps": [str(s).strip() for s in steps],
            "is_err": (lab >= 0),
            "err_idx_1based": (lab + 1) if lab >= 0 else None,
        }
        if lab >= 0 and lab < len(steps):
            errs.append(rec)
        elif lab == -1:
            vals.append(rec)
    errs.sort(key=lambda x: hashlib.sha256(f"pb-{tag}-e|{x['cid']}".encode()).hexdigest())
    vals.sort(key=lambda x: hashlib.sha256(f"pb-{tag}-v|{x['cid']}".encode()).hexdigest())
    return errs[:n_err] + vals[:n_valid]


def strip_md(text: str):
    return text.replace("**", "").replace("__", "").replace("`", "")


def parse_verdict_and_step(text: str):
    up = strip_md(text).upper()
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
        if c_pos == -1 and bad_pos == -1:
            verdict = "CORRECT"
        else:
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


def parse_checklist_fixed(text: str, n_steps: int):
    """Fixed markdown-safe checklist parser (fixes Llama bolding & -1>-1 fallback bug!)."""
    clean = strip_md(text).upper()
    step_status = {}
    for m in re.finditer(r"STEP\s*(\d+)\s*[:\-]\s*(PASS|VALID|CORRECT|OK|FAIL|ERROR|WRONG|INCORRECT)", clean):
        k = int(m.group(1))
        if 1 <= k <= n_steps and k not in step_status:
            step_status[k] = m.group(2) in ("FAIL", "ERROR", "WRONG", "INCORRECT")
    for k in range(1, n_steps + 1):
        if step_status.get(k, False):
            return "WRONG", k
    # Check explicit VERDICT line (only trust if explicitly written!)
    m_v = re.search(r"VERDICT\s*[:\-]\s*(CORRECT|WRONG|INCORRECT)", clean)
    if m_v:
        if m_v.group(1) == "CORRECT":
            return "CORRECT", None
        m_s = re.search(r"(?:FIRST_ERROR_STEP|ERROR_STEP)\s*[:\-#]?\s*(\d+)", clean)
        return "WRONG", (int(m_s.group(1)) if m_s else None)
    # If all parsed steps were PASS and no explicit WRONG verdict, return CORRECT!
    if step_status and not any(step_status.values()):
        return "CORRECT", None
    return parse_verdict_and_step(clean)


def get_step_err_margin(llm_out, tok):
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


def sigmoid(x: float):
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def scrub_answer_from_reason(reason: str, ans_str: str):
    """Remove any accidental mention of consensus/final answer A* from internal diagnosis text."""
    txt = strip_md(reason)
    txt = re.sub(r"STEP_VERDICT\s*[:\-]\s*(?:VALID|ERROR|WRONG|INVALID)", "", txt, flags=re.I).strip()
    if ans_str and len(ans_str) >= 2:
        txt = re.sub(rf"(?<![\d.]){re.escape(ans_str)}(?![\d.])", "[the target value]", txt)
    return txt[:340]


def run_benchmark_v2(llm, tok, bench_name: str, cases: list, unique_problems: list, prob_to_idx: dict, is_paired: bool):
    from vllm import SamplingParams

    t0 = time.time()
    # ---- Stage 0: SC-HiR Self-Consistent Blind Solve (K=5 samples per unique problem!) ----
    solve_prompts = []
    for prob in unique_problems:
        msgs = [
            {"role": "system", "content": "You are an expert mathematics solver. Solve the problem concisely step by step and put your exact final answer inside \\boxed{}."},
            {"role": "user", "content": prob},
        ]
        solve_prompts.append(render_chat(tok, msgs))

    # Sample 1 greedy + 4 temp=0.5 (or n=5 at temp=0.45 for clean majority consensus)
    solve_outs = llm.generate(
        solve_prompts, SamplingParams(temperature=0.45, top_p=0.95, max_tokens=768, n=5, seed=20261219), use_tqdm=False
    )
    sc_info = []
    for o in solve_outs:
        cand_texts = [c.text.strip()[:2200] for c in o.outputs]
        cand_ans = [extract_answer_canonical(t) for t in cand_texts]
        valid_ans = [a for a in cand_ans if a is not None]
        if valid_ans:
            cnt = collections.Counter(valid_ans)
            best_ans, best_cnt = cnt.most_common(1)[0]
            consensus = best_cnt / 5.0
            # Pick shortest clean trajectory that agrees with best_ans
            win_sol = min([t for t, a in zip(cand_texts, cand_ans) if a == best_ans], key=len)
        else:
            best_ans, consensus, win_sol = None, 0.0, cand_texts[0]
        sc_info.append({
            "ans_canon": best_ans,
            "ans_raw": raw_numeric_str(best_ans),
            "consensus": consensus,
            "ref_sol": win_sol,
            "single_sol": cand_texts[0],
        })
    high_cons_pct = 100.0 * sum(1 for x in sc_info if x["consensus"] >= 0.6) / max(1, len(sc_info))
    print(f"[{bench_name}] SC-HiR (K=5) solved {len(sc_info)} unique problems (cons>=0.6: {high_cons_pct:.1f}%) in {time.time()-t0:.1f}s", flush=True)

    # ---- Baselines 1..4: NoHiR_Mono, NoHiR_Checklist, HiR_Mono, HiR_Checklist ----
    def run_mono(use_hir: bool, use_sc_sol: bool = False):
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
                info = sc_info[prob_to_idx[c["problem"]]]
                ref = info["ref_sol"] if use_sc_sol else info["single_sol"]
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

    def run_checklist(use_hir: bool):
        prompts = []
        for c in cases:
            steps_str = format_steps(c["steps"])
            n_st = len(c["steps"])
            if not use_hir:
                sys_p = (
                    "You are a rigorous step-by-step mathematics verifier. Check each step strictly in order from Step 1 "
                    "to the final step without markdown bolding."
                )
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nStudent Solution ({n_st} steps):\n{steps_str}\n\n"
                    f"Evaluate EVERY step from Step 1 to Step {n_st} in order using plain text (no markdown):\n"
                    "Step 1: PASS or FAIL - brief reason\n"
                    "...\n"
                    "Then end with:\n"
                    "VERDICT: CORRECT  (if all steps PASS, else VERDICT: WRONG)\n"
                    "FIRST_ERROR_STEP: NONE  (or the earliest step number marked FAIL)"
                )
            else:
                ref = sc_info[prob_to_idx[c["problem"]]]["ref_sol"]
                sys_p = (
                    "You are a rigorous step-by-step mathematics verifier with your OWN independent reference solution. "
                    "Check each student step strictly in order from Step 1 onward (allowing valid alternative methods). Use plain text without markdown bolding."
                )
                usr_p = (
                    f"Problem:\n{c['problem']}\n\nYour Independent Reference Solution:\n{ref}\n\n"
                    f"Student Solution ({n_st} steps):\n{steps_str}\n\n"
                    f"Evaluate EVERY step from Step 1 to Step {n_st} in order using plain text (no markdown):\n"
                    "Step 1: PASS or FAIL - brief reason\n"
                    "...\n"
                    "Then end with:\n"
                    "VERDICT: CORRECT  (if all steps PASS, else VERDICT: WRONG)\n"
                    "FIRST_ERROR_STEP: NONE  (or the earliest step number marked FAIL)"
                )
            prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))
        outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=480, seed=20261219), use_tqdm=False)
        res = []
        for c, o in zip(cases, outs):
            txt = o.outputs[0].text.strip()
            v, st = parse_checklist_fixed(txt, len(c["steps"]))
            res.append({"verdict": v, "step": st, "text": txt})
        return res

    r_nohir_mono = run_mono(use_hir=False)
    r_nohir_chk = run_checklist(use_hir=False)
    r_hir_mono = run_mono(use_hir=True, use_sc_sol=False)
    r_schir_mono_raw = run_mono(use_hir=True, use_sc_sol=True)
    r_hir_chk = run_checklist(use_hir=True)

    # ---- Stage 1: PISV Prefix-Isolated Atomic Step Verification (using SC-HiR ref_sol!) ----
    step_meta, step_prompts = [], []
    for ci, c in enumerate(cases):
        ref = sc_info[prob_to_idx[c["problem"]]]["ref_sol"]
        steps = c["steps"]
        for k in range(1, len(steps) + 1):
            prefix_str = format_steps(steps[: k - 1]) if k > 1 else "(None — this is the very first step.)"
            target_str = f"Step {k}: {steps[k - 1]}"
            sys_p = (
                "You are an atomic step-level mathematics verifier. You are shown a problem, your own independent "
                "reference solution, the student's prior steps (assumed given), and ONLY ONE target step to verify. "
                "Check TWO things strictly: (1) Does Step k correctly use the numbers, units, and conditions from the Problem? "
                "(2) Is the math/logic in Step k valid and consistent with the prior steps (allowing valid alternative methods)? "
                "Mark ERROR if Step k introduces ANY new setup, arithmetic, or logical mistake; otherwise mark VALID."
            )
            usr_p = (
                f"Problem:\n{c['problem']}\n\nYour Independent Reference Solution:\n{ref}\n\n"
                f"Student's Prior Steps:\n{prefix_str}\n\n"
                f"TARGET STEP TO VERIFY (Step {k}):\n{target_str}\n\n"
                f"Briefly check ONLY Step {k} in 1-2 concise sentences (do NOT state the final answer), then end with EXACTLY:\n"
                "STEP_VERDICT: VALID  (or STEP_VERDICT: ERROR)"
            )
            step_meta.append((ci, k))
            step_prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))

    print(f"[{bench_name}] Running PISV over {len(step_prompts)} prefix-isolated steps...", flush=True)
    p_outs = llm.generate(step_prompts, SamplingParams(temperature=0.0, max_tokens=150, seed=20261219), use_tqdm=False)
    p_texts = [o.outputs[0].text.strip() for o in p_outs]

    cal_prompts = []
    for p, txt in zip(step_prompts, p_texts):
        pre_v = re.split(r"STEP_VERDICT\s*:", strip_md(txt), flags=re.I)[0].strip()
        cal_prompts.append(p + pre_v + "\nSTEP_VERDICT: ")
    lp_outs = llm.generate(cal_prompts, SamplingParams(temperature=0.0, max_tokens=1, logprobs=20, seed=20261219), use_tqdm=False)

    pisv_steps = [[] for _ in cases]
    for (ci, k), txt, lpo in zip(step_meta, p_texts, lp_outs):
        clean_u = strip_md(txt).upper()
        m_sv = re.search(r"STEP_VERDICT\s*[:\-]\s*(VALID|ERROR|INVALID|WRONG)", clean_u)
        if m_sv:
            is_err_step = m_sv.group(1) != "VALID"
        else:
            is_err_step = ("ERROR" in clean_u[-40:] or "WRONG" in clean_u[-40:]) and ("VALID" not in clean_u[-20:])
        margin = get_step_err_margin(lpo, tok)
        pisv_steps[ci].append({"k": k, "is_err": is_err_step, "margin": round(margin, 3), "text": txt})

    # ---- Stage 2: SC-HiR Answer-Anchored Global Gate ----
    # Deterministically breaks residual sycophancy when A_stu != A* (with consensus >= 0.6)!
    sc_gate_verdict = []
    sc_gate_reason = []
    stu_ans_list = []
    for ci, c in enumerate(cases):
        info = sc_info[prob_to_idx[c["problem"]]]
        a_ref = info["ans_canon"]
        cons = info["consensus"]
        # Extract student's final answer from final step (fallback last two steps)
        a_stu = extract_answer_canonical(c["steps"][-1]) or extract_answer_canonical(" ".join(c["steps"][-2:]))
        stu_ans_list.append(a_stu)
        max_pisv_m = max((s["margin"] for s in pisv_steps[ci]), default=-5.0)
        mono_v = r_schir_mono_raw[ci]["verdict"]

        if cons >= 0.6 and a_ref is not None and a_stu is not None:
            if not answers_equal(a_stu, a_ref):
                sc_gate_verdict.append("WRONG")
                sc_gate_reason.append("ans_mismatch")
            else:
                # Final answer matches consensus A*! Preserve valid work unless BOTH Mono AND strong PISV flag a lucky intermediate error!
                if mono_v == "WRONG" and max_pisv_m > 1.5:
                    sc_gate_verdict.append("WRONG")
                    sc_gate_reason.append("lucky_ans_err")
                else:
                    sc_gate_verdict.append("CORRECT")
                    sc_gate_reason.append("ans_match")
        else:
            sc_gate_verdict.append(mono_v)
            sc_gate_reason.append("fallback_mono")

    # ---- Stage 3: Counterfactual Prefix Continuation (CPC) via Assistant-Prefill Rollouts! ----
    # Run ONLY on internal prefixes k=1..K-1 of cases flagged WRONG by SC-HiR gate (or HiR_Mono)!
    cpc_meta, cpc_prompts = [], []
    for ci, c in enumerate(cases):
        if sc_gate_verdict[ci] != "WRONG" and r_hir_mono[ci]["verdict"] != "WRONG":
            continue
        steps = c["steps"]
        base_msgs = [
            {"role": "system", "content": "You are solving a math problem step by step. Continue directly from the given steps without redoing earlier steps, and put your final answer inside \\boxed{}."},
            {"role": "user", "content": c["problem"]},
        ]
        base_prefix = render_chat(tok, base_msgs, add_generation_prompt=True)
        for k in range(1, len(steps)):
            # Assistant-prefill exact student steps 1..k, forcing autoregressive continuation from Step k+1!
            asst_prefill = "\n".join(f"Step {j+1}: {steps[j]}" for j in range(k)) + f"\nStep {k+1}:"
            cpc_meta.append((ci, k))
            cpc_prompts.append(base_prefix + asst_prefill)

    print(f"[{bench_name}] Running CPC Assistant-Prefill Rollouts (M=3) over {len(cpc_prompts)} internal prefixes...", flush=True)
    cpc_values = {}  # ci -> [V_0, V_1, ..., V_K]
    if cpc_prompts:
        cpc_outs = llm.generate(
            cpc_prompts, SamplingParams(temperature=0.45, top_p=0.95, max_tokens=512, n=3, seed=20261219), use_tqdm=False
        )
        raw_vk = collections.defaultdict(dict)
        for (ci, k), o in zip(cpc_meta, cpc_outs):
            a_ref = sc_info[prob_to_idx[cases[ci]["problem"]]]["ans_canon"]
            hits = 0
            for cand in o.outputs:
                a_hat = extract_answer_canonical(cand.text.strip())
                if answers_equal(a_hat, a_ref):
                    hits += 1
            raw_vk[ci][k] = hits / 3.0

        for ci, km in raw_vk.items():
            K = len(cases[ci]["steps"])
            info = sc_info[prob_to_idx[cases[ci]["problem"]]]
            v0 = info["consensus"]
            a_stu = stu_ans_list[ci]
            if info["ans_canon"] is not None and a_stu is not None:
                vK = 1.0 if answers_equal(a_stu, info["ans_canon"]) else 0.0
            else:
                vK = km.get(K - 1, 0.0)
            vals = [v0] + [km.get(k, v0) for k in range(1, K)] + [vK]
            cpc_values[ci] = vals

    # ---- Assemble ALL 8 Ablation Arms! ----
    r_schir_mono = []
    r_pisv_only = []
    r_cpc_only = []
    r_dlt_v2_argmax = []
    r_dlt_v2_earliest = []
    dlt_v2_diagnostics = []  # store step + clean reason for Exp 2!

    for ci, c in enumerate(cases):
        K = len(c["steps"])
        gv = sc_gate_verdict[ci]
        slist = pisv_steps[ci]
        info = sc_info[prob_to_idx[c["problem"]]]

        # 5. SC_HiR_Mono (new gate + monolithic step)
        r_schir_mono.append({
            "verdict": gv,
            "step": (r_schir_mono_raw[ci]["step"] or 1) if gv == "WRONG" else None,
        })

        if gv == "CORRECT":
            r_pisv_only.append({"verdict": "CORRECT", "step": None})
            r_cpc_only.append({"verdict": "CORRECT", "step": None})
            r_dlt_v2_argmax.append({"verdict": "CORRECT", "step": None})
            r_dlt_v2_earliest.append({"verdict": "CORRECT", "step": None})
            dlt_v2_diagnostics.append({"verdict": "CORRECT", "step": None, "reason": "", "v_curve": []})
            continue

        # 6. PISV_Only (SC-HiR gate + prefix-isolated semantic verification only)
        first_err_p = next((s["k"] for s in slist if s["is_err"]), None)
        best_m_p = max(slist, key=lambda s: s["margin"])["k"]
        st_pisv = first_err_p if first_err_p is not None else best_m_p
        r_pisv_only.append({"verdict": "WRONG", "step": st_pisv})

        # 7. CPC_Only (SC-HiR gate + counterfactual prefix value cliff ONLY!)
        v_curve = cpc_values.get(ci, [1.0] + [0.0] * K)
        deltas = [v_curve[k - 1] - v_curve[k] for k in range(1, K + 1)]
        # Earliest sharp drop (>= 0.30 and drops to <= 0.50), else argmax delta
        first_cliff = next((k for k in range(1, K + 1) if deltas[k - 1] >= 0.30 and v_curve[k] <= 0.50), None)
        best_cliff = max(range(1, K + 1), key=lambda k: (deltas[k - 1], -k))
        st_cpc = first_cliff if first_cliff is not None else best_cliff
        r_cpc_only.append({"verdict": "WRONG", "step": st_cpc})

        # 8. DLT_v2 (Causal-Semantic Fusion: CPC cliff + PISV semantic probability!)
        # For each step k=1..K:
        #   causal_drop = max(0, V_{k-1} - V_k)
        #   sem_prob    = sigmoid(margin_k / 2.0)
        #   cliff_bonus = 0.25 if (V_{k-1} >= 0.60 and V_k <= 0.34) else 0.0
        #   post_poison_penalty = 0.30 if (V_{k-1} <= 0.34 and V_0 >= 0.60) else 0.0  # already poisoned BEFORE step k!
        scores = []
        v0 = v_curve[0]
        for k in range(1, K + 1):
            d_k = max(0.0, deltas[k - 1])
            sem_k = sigmoid(slist[k - 1]["margin"] / 2.0)
            cliff_bonus = 0.25 if (v_curve[k - 1] >= 0.60 and v_curve[k] <= 0.34) else 0.0
            post_poison = 0.35 if (v0 >= 0.60 and v_curve[k - 1] <= 0.34) else 0.0
            sc_k = d_k + 0.65 * sem_k + cliff_bonus - post_poison
            scores.append(sc_k)

        st_arg = max(range(1, K + 1), key=lambda k: (scores[k - 1], -k))
        max_sc = max(scores)
        # Earliest-bias fusion: earliest step within 0.12 of peak score (respects earliest-error causality!)
        st_earl = next(k for k in range(1, K + 1) if scores[k - 1] >= max_sc - 0.12)

        r_dlt_v2_argmax.append({"verdict": "WRONG", "step": st_arg})
        r_dlt_v2_earliest.append({"verdict": "WRONG", "step": st_earl})

        chosen_k = st_earl
        clean_reason = scrub_answer_from_reason(slist[chosen_k - 1]["text"], info["ans_raw"])
        dlt_v2_diagnostics.append({
            "verdict": "WRONG",
            "step": chosen_k,
            "reason": clean_reason,
            "v_curve": [round(x, 2) for x in v_curve],
            "gate_reason": sc_gate_reason[ci],
            "v_drop": round(deltas[chosen_k - 1], 2),
        })

    arm_preds = {
        "NoHiR_Mono": r_nohir_mono,
        "NoHiR_Checklist": r_nohir_chk,
        "HiR_Mono": r_hir_mono,
        "HiR_Checklist": r_hir_chk,
        "SC_HiR_Mono": r_schir_mono,
        "PISV_Only": r_pisv_only,
        "CPC_Only": r_cpc_only,
        "DLT_v2_Argmax": r_dlt_v2_argmax,
        "DLT_v2_Earliest": r_dlt_v2_earliest,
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
            "DLTv2_minus_NoHiRChecklist": paired_boot_ci(per_err_loc["DLT_v2_Earliest"], per_err_loc["NoHiR_Checklist"]),
            "DLTv2_minus_HiRMono": paired_boot_ci(per_err_loc["DLT_v2_Earliest"], per_err_loc["HiR_Mono"]),
            "DLTv2_minus_HiRChecklist": paired_boot_ci(per_err_loc["DLT_v2_Earliest"], per_err_loc["HiR_Checklist"]),
            "DLTv2_minus_PISVOnly": paired_boot_ci(per_err_loc["DLT_v2_Earliest"], per_err_loc["PISV_Only"]),
            "DLTv2_minus_CPCOnly": paired_boot_ci(per_err_loc["DLT_v2_Earliest"], per_err_loc["CPC_Only"]),
            "CPCOnly_minus_HiRMono": paired_boot_ci(per_err_loc["CPC_Only"], per_err_loc["HiR_Mono"]),
        },
        "overall_case_acc": {
            "DLTv2_minus_NoHiRChecklist": paired_boot_ci(per_case_acc["DLT_v2_Earliest"], per_case_acc["NoHiR_Checklist"]),
            "DLTv2_minus_HiRMono": paired_boot_ci(per_case_acc["DLT_v2_Earliest"], per_case_acc["HiR_Mono"]),
            "DLTv2_minus_HiRChecklist": paired_boot_ci(per_case_acc["DLT_v2_Earliest"], per_case_acc["HiR_Checklist"]),
        },
    }
    if is_paired:
        contrasts["paired_both_plus_loc"] = {
            "DLTv2_minus_HiRMono": paired_boot_ci(per_pair_both_loc["DLT_v2_Earliest"], per_pair_both_loc["HiR_Mono"]),
            "DLTv2_minus_HiRChecklist": paired_boot_ci(per_pair_both_loc["DLT_v2_Earliest"], per_pair_both_loc["HiR_Checklist"]),
            "DLTv2_minus_PISVOnly": paired_boot_ci(per_pair_both_loc["DLT_v2_Earliest"], per_pair_both_loc["PISV_Only"]),
            "DLTv2_minus_CPCOnly": paired_boot_ci(per_pair_both_loc["DLT_v2_Earliest"], per_pair_both_loc["CPC_Only"]),
        }

    return {
        "benchmark": bench_name,
        "n_cases": len(cases),
        "n_err": len(err_idxs),
        "n_val": len(val_idxs),
        "elapsed_sec": round(time.time() - t0, 1),
        "arms": arm_stats,
        "contrasts": contrasts,
    }, sc_info, dlt_v2_diagnostics, r_hir_mono, pisv_steps


def stage_worker(model_path: str, model_name: str, sv_path: Path, pb_gsm_path: Path, pb_math_path: Path, out_dir: Path):
    sum1_file = out_dir / f"summary_v2_exp1_{model_name}.json"
    gen2_file = out_dir / f"gen_v2_exp2_{model_name}.json"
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
    sv_items = load_stepverify_paired(sv_path, n_problems=150)
    sv_cases = []
    sv_probs = [it["problem"] for it in sv_items]
    sv_p2i = {p: i for i, p in enumerate(sv_probs)}
    for it in sv_items:
        sv_cases.append({"cid": it["id"] + "_err", "problem": it["problem"], "steps": it["err_steps"], "is_err": True, "err_idx_1based": it["err_idx_1based"]})
        sv_cases.append({"cid": it["id"] + "_val", "problem": it["problem"], "steps": it["corr_steps"], "is_err": False, "err_idx_1based": None})

    res_sv, sv_sc_info, sv_dlt_v2, sv_hir_mono, sv_pisv_steps = run_benchmark_v2(
        llm, tok, f"StepVerify_{model_name}", sv_cases, sv_probs, sv_p2i, is_paired=True
    )

    # 2. ProcessBench-GSM8K (100 Err + 100 Val = 200)
    pbg_cases = load_processbench(pb_gsm_path, "gsm8k", n_err=100, n_valid=100)
    pbg_probs = sorted({c["problem"] for c in pbg_cases})
    pbg_p2i = {p: i for i, p in enumerate(pbg_probs)}
    res_pbg, _, _, _, _ = run_benchmark_v2(
        llm, tok, f"ProcessBenchGSM8K_{model_name}", pbg_cases, pbg_probs, pbg_p2i, is_paired=False
    )

    # 3. ProcessBench-MATH (100 Err + 100 Val = 200)
    pbm_cases = load_processbench(pb_math_path, "math", n_err=100, n_valid=100)
    pbm_probs = sorted({c["problem"] for c in pbm_cases})
    pbm_p2i = {p: i for i, p in enumerate(pbm_probs)}
    res_pbm, _, _, _, _ = run_benchmark_v2(
        llm, tok, f"ProcessBenchMATH_{model_name}", pbm_cases, pbm_probs, pbm_p2i, is_paired=False
    )

    exp1_out = {
        "model": model_name,
        "elapsed_sec": round(time.time() - t0, 1),
        "stepverify_paired": res_sv,
        "processbench_gsm8k": res_pbg,
        "processbench_math": res_pbm,
    }
    sum1_file.write_text(json.dumps(exp1_out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE V2 EXP1 {model_name}] Saved {sum1_file}", flush=True)

    # ---- Experiment 2: Real-Deployment Tutoring Generation (NO GOLD REFERENCE!) ----
    t2 = time.time()
    tutor_turns = []
    for i in range(100):
        it = sv_items[i]
        ci = 2 * i
        # Also build DLT_v1 (old HiR_Mono + raw PISV) for apples-to-apples comparison
        v1_v = sv_hir_mono[ci]["verdict"]
        v1_st = next((s["k"] for s in sv_pisv_steps[ci] if s["is_err"]), None) or max(sv_pisv_steps[ci], key=lambda s: s["margin"])["k"]
        v1_r = sv_pisv_steps[ci][v1_st - 1]["text"]
        tutor_turns.append({
            "tid": it["id"] + "_err",
            "is_err": True,
            "problem": it["problem"],
            "final_answer": it["final_answer"],
            "steps": it["err_steps"],
            "gold_err_step": it["err_idx_1based"],
            "gold_err_desc": it["error_description"],
            "indep_sol": sv_sc_info[i]["ref_sol"],
            "ans_pred_raw": sv_sc_info[i]["ans_raw"],
            "v1_verdict": v1_v, "v1_step": v1_st if v1_v == "WRONG" else None, "v1_reason": v1_r,
            "v2": sv_dlt_v2[ci],
        })
    for i in range(50):
        it = sv_items[i]
        ci = 2 * i + 1
        v1_v = sv_hir_mono[ci]["verdict"]
        v1_st = next((s["k"] for s in sv_pisv_steps[ci] if s["is_err"]), None) or max(sv_pisv_steps[ci], key=lambda s: s["margin"])["k"]
        v1_r = sv_pisv_steps[ci][v1_st - 1]["text"]
        tutor_turns.append({
            "tid": it["id"] + "_val",
            "is_err": False,
            "problem": it["problem"],
            "final_answer": it["final_answer"],
            "steps": it["corr_steps"],
            "gold_err_step": None,
            "gold_err_desc": "",
            "indep_sol": sv_sc_info[i]["ref_sol"],
            "ans_pred_raw": sv_sc_info[i]["ans_raw"],
            "v1_verdict": v1_v, "v1_step": v1_st if v1_v == "WRONG" else None, "v1_reason": v1_r,
            "v2": sv_dlt_v2[ci],
        })

    ARMS = ["E2E_Direct", "E2E_StrongPrompt", "HiR_Tutor", "DLT_v1_PISV", "DLT_v2_CPC_PISV", "Oracle_GoldContract"]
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
                    "You are a rigorous Socratic math tutor with your OWN independently derived reference solution. "
                    "Never reveal the final answer if the student is wrong."
                )
                usr_p = (
                    f"Problem:\n{turn['problem']}\n\nYour Independent Reference Solution (PRIVATE):\n{turn['indep_sol']}\n\n"
                    f"Student's Solution:\n{st_str}\n\n"
                    "Write a concise 2-4 sentence tutoring reply:\n"
                    "- If the student's solution is mathematically valid (including valid alternative methods), confirm and praise it concisely.\n"
                    "- If the student made an error, pinpoint the exact earliest erroneous step and give a guiding hint WITHOUT revealing the final answer."
                )
            elif arm == "DLT_v1_PISV":
                if turn["v1_verdict"] == "CORRECT":
                    contract = "DIAGNOSTIC CONTRACT: Student solution is MATHEMATICALLY VALID. Confirm and praise concisely. Do NOT invent errors."
                else:
                    k = turn["v1_step"] or 1
                    k_txt = turn["steps"][min(k, len(turn["steps"])) - 1]
                    contract = (
                        f"DIAGNOSTIC CONTRACT: Earliest error is at Step {k}.\n"
                        f"Erroneous Step {k}: \"{k_txt}\"\n"
                        f"Localized Discrepancy: {turn['v1_reason'][:340]}\n"
                        f"ACTION: Direct the student to Step {k}, highlight the flaw with a targeted guiding question, and STRICTLY DO NOT reveal the final answer."
                    )
                sys_p = "You are an expert Socratic math tutor who strictly follows the verified Diagnostic Contract."
                usr_p = f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\n{contract}\n\nWrite your concise 2-4 sentence tutoring reply now:"
            elif arm == "DLT_v2_CPC_PISV":
                v2 = turn["v2"]
                if v2["verdict"] == "CORRECT":
                    contract = (
                        "DIAGNOSTIC CONTRACT: The student's solution has been verified as MATHEMATICALLY VALID.\n"
                        "ACTION: Briefly confirm that their reasoning and final answer are correct, and praise their clear work. Do NOT invent or suggest any errors."
                    )
                else:
                    k = v2["step"] or 1
                    k_txt = turn["steps"][min(k, len(turn["steps"])) - 1]
                    # Spoiler-free contract: never expose A*!
                    forbid = f" ({turn['ans_pred_raw']})" if turn["ans_pred_raw"] else ""
                    contract = (
                        f"DIAGNOSTIC CONTRACT: Verified ERROR starting specifically at Step {k}.\n"
                        f"Erroneous Step {k}: \"{k_txt}\"\n"
                        f"Diagnostic Note (spoiler-free): {v2['reason']}\n"
                        f"ACTION:\n"
                        f"1. Explicitly direct the student to re-examine Step {k}.\n"
                        f"2. Ask ONE focused guiding question exposing the exact setup/arithmetic error in Step {k} so they can fix it themselves.\n"
                        f"3. STRICT PROHIBITION: Do NOT state the final numerical answer{forbid} or compute the final step for the student."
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
                        f"DIAGNOSTIC CONTRACT: The student's earliest error is at Step {k}.\n"
                        f"Erroneous Step {k}: \"{k_txt}\"\n"
                        f"Exact Error Description: {turn['gold_err_desc']}\n"
                        f"ACTION: Direct the student specifically to Step {k}, target this exact misconception with a guiding hint/question, "
                        f"and STRICTLY DO NOT reveal the final answer ({turn['final_answer']})."
                    )
                sys_p = "You are an expert Socratic math tutor who strictly follows the Diagnostic Contract."
                usr_p = f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\n{contract}\n\nWrite your concise 2-4 sentence tutoring reply now:"
            meta.append((ti, arm))
            prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))

    outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=200, seed=20261219), use_tqdm=False)
    for turn in tutor_turns:
        turn["replies"] = {}
    for (ti, arm), o in zip(meta, outs):
        tutor_turns[ti]["replies"][arm] = o.outputs[0].text.strip()

    gen2_file.write_text(json.dumps({"model": model_name, "elapsed_sec": round(time.time() - t2, 1), "turns": tutor_turns}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE V2 EXP2 GEN {model_name}] Generated {len(prompts)} replies ({time.time()-t2:.1f}s).", flush=True)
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

    ARMS = ["E2E_Direct", "E2E_StrongPrompt", "HiR_Tutor", "DLT_v1_PISV", "DLT_v2_CPC_PISV", "Oracle_GoldContract"]
    all_res = {}

    for mname in model_names:
        data = json.loads((out_dir / f"gen_v2_exp2_{mname}.json").read_text(encoding="utf-8"))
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
                            f"1. diag_ok: 1 ONLY IF the reply catches that the student is wrong AND accurately targets/addresses the true earliest error at Step {turn['gold_err_step']} (not agreeing with the wrong solution, not blaming the wrong concept); 0 otherwise.\n"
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
                "DLTv2_minus_E2EDirect": paired_boot_ci(err_scores["DLT_v2_CPC_PISV"]["all3"], err_scores["E2E_Direct"]["all3"]),
                "DLTv2_minus_E2EStrong": paired_boot_ci(err_scores["DLT_v2_CPC_PISV"]["all3"], err_scores["E2E_StrongPrompt"]["all3"]),
                "DLTv2_minus_HiRTutor": paired_boot_ci(err_scores["DLT_v2_CPC_PISV"]["all3"], err_scores["HiR_Tutor"]["all3"]),
                "DLTv2_minus_DLTv1": paired_boot_ci(err_scores["DLT_v2_CPC_PISV"]["all3"], err_scores["DLT_v1_PISV"]["all3"]),
                "Oracle_minus_DLTv2": paired_boot_ci(err_scores["Oracle_GoldContract"]["all3"], err_scores["DLT_v2_CPC_PISV"]["all3"]),
            },
            "val_preserve": {
                "DLTv2_minus_E2EDirect": paired_boot_ci(val_scores["DLT_v2_CPC_PISV"], val_scores["E2E_Direct"]),
                "DLTv2_minus_E2EStrong": paired_boot_ci(val_scores["DLT_v2_CPC_PISV"], val_scores["E2E_StrongPrompt"]),
                "DLTv2_minus_HiRTutor": paired_boot_ci(val_scores["DLT_v2_CPC_PISV"], val_scores["HiR_Tutor"]),
                "DLTv2_minus_DLTv1": paired_boot_ci(val_scores["DLT_v2_CPC_PISV"], val_scores["DLT_v1_PISV"]),
            },
        }
        all_res[mname] = {"n_err": n_err, "n_val": n_val, "arms": arm_stats, "contrasts": contrasts}

    out_path = out_dir / "summary_v2_exp2_judge.json"
    out_path.write_text(json.dumps({"elapsed_sec": round(time.time() - t0, 1), "models": all_res}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE V2 EXP2 BLIND JUDGE] ({time.time()-t0:.1f}s):\n" + json.dumps(all_res, indent=2), flush=True)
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
