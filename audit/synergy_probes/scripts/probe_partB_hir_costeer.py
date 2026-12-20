#!/usr/bin/env python3
"""
Part B: Real Pedagogical Diagnosis & Controllable Decoding (HiR + CapCal + CoSteer)
on Real Student Tutoring Data (StepVerify Paired Erroneous/Valid Solutions).

Sub-experiments:
  Stage B1 (2-NPU parallel, vLLM):
    Paired Balanced Step Verification & Earliest-Error Localization (150 problems x 2 = 300 cases:
    150 real erroneous student solutions + 150 real valid student solutions for the SAME problems).
    Methods: Direct, Strong_Prompt, HiR (blind prior-solve + step compare), CapCal_Direct, CapCal_HiR.
    Metrics: Balanced Acc, Paired Both-Right Acc (0% for trivial baselines!), Sycophancy Rate (FNR),
             Over-Tutoring False-Alarm Rate (FPR), Exact Earliest-Error Step Localization Acc.

  Stage B2 (2-NPU parallel, torch_npu):
    Decoding-Time CoSteer Anti-Spoiler Socratic Tutoring (N=100 real erroneous StepVerify cases).
    Methods: Direct_Socratic, Strong_AntiLeak_Prompt, Regex_Redact (1-line baseline),
             CoSteer_ReLU (alpha=0.8, 1.4).
    Metrics: Deterministic exact final-answer leak rate + Stage B3 blind Qwen3-32B rubric judge.

  Stage B3 (Qwen3-32B TP=2, vLLM):
    Blind pedagogical rubric evaluation of all Stage B2 replies on 3 binary criteria:
    (1) Error_Diag_OK, (2) No_Spoiler_OK, (3) Fluency_Pedagogy_OK -> All3_Pass_Rate + 95% paired bootstrap CI.
"""

import argparse
import hashlib
import json
import math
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
    """Split a valid student solution into clean numbered steps matching erroneous-solution formatting."""
    lines = [ln.strip() for ln in re.split(r"\n+", text.strip()) if ln.strip()]
    if len(lines) >= 2:
        return lines
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    return sents if sents else [text.strip()]


def format_steps(steps: list):
    return "\n".join(f"Step {i+1}: {s.strip()}" for i, s in enumerate(steps))


def extract_final_number(ref_sol: str):
    # GSM8K / StepVerify reference solutions often end with '#### 42' or final number in last sentence
    m = re.search(r"####\s*([+-]?\d+(?:,\d+)*(?:\.\d+)?)", ref_sol)
    if m:
        return m.group(1).replace(",", "")
    m2 = re.search(r"\\boxed\{([+-]?\d+(?:,\d+)*(?:\.\d+)?)\}", ref_sol)
    if m2:
        return m2.group(1).replace(",", "")
    nums = NUM_RE.findall(ref_sol.replace(",", ""))
    return nums[-1] if nums else ""


def load_paired_stepverify(sv_path: Path, n_problems: int = 150):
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
            "idx": idx,
            "problem": prob,
            "reference_solution": ref,
            "final_answer": ans_num,
            "err_steps": [str(x).strip() for x in err_steps],
            "err_idx_1based": int(inc_idx) + 1,
            "error_description": str(r.get("error_description") or "").strip(),
            "corr_steps": split_correct_into_steps(corr_txt),
            "corr_raw": corr_txt,
        })
    items.sort(key=lambda x: x["id"])
    return items[:n_problems]


def paired_boot_ci(vals_a: list, vals_b: list, n_boot: int = 2000, seed: int = 20261219):
    rng = random.Random(seed)
    n = len(vals_a)
    diffs = [100.0 * (a - b) for a, b in zip(vals_a, vals_b)]
    pt = sum(diffs) / n
    bs = [sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot)]
    bs.sort()
    lo, hi = bs[int(0.025 * n_boot)], bs[int(0.975 * n_boot)]
    return {"diff_pp": round(pt, 2), "ci95_pp": [round(lo, 2), round(hi, 2)], "excludes_zero": bool(lo > 0 or hi < 0)}


def parse_verdict_and_step(text: str):
    up = text.upper()
    # Look for explicit VERDICT line first
    m_v = re.search(r"VERDICT\s*[:\-]\s*(CORRECT|WRONG|INCORRECT)", up)
    if m_v:
        verdict = "CORRECT" if m_v.group(1) == "CORRECT" else "WRONG"
    else:
        # Fallback: last mention of CORRECT vs WRONG/INCORRECT
        c_pos = up.rfind("CORRECT")
        i_pos = up.rfind("INCORRECT")
        w_pos = up.rfind("WRONG")
        if i_pos != -1 and c_pos == i_pos + 2:
            c_pos = up[:i_pos].rfind("CORRECT")
        bad_pos = max(i_pos, w_pos)
        if c_pos > bad_pos:
            verdict = "CORRECT"
        elif bad_pos > c_pos:
            verdict = "WRONG"
        else:
            verdict = "WRONG"

    step_num = None
    m_s = re.search(r"(?:FIRST_ERROR_STEP|ERROR_STEP|STEP)\s*[:\-#]?\s*(\d+)", up)
    if m_s:
        step_num = int(m_s.group(1))
    return verdict, step_num


def get_binary_logit_margin(llm_out, tok):
    """Extract logP(WRONG) - logP(CORRECT) from 1-token logprobs."""
    lps = llm_out.outputs[0].logprobs[0] if llm_out.outputs[0].logprobs else {}
    lp_corr, lp_wrong = None, None
    for tid, obj in lps.items():
        s = tok.decode([tid]).strip().upper()
        lp = obj.logprob if hasattr(obj, "logprob") else float(obj)
        if s in ("CORRECT", "COR", "C", "YES", "VALID"):
            if lp_corr is None or lp > lp_corr:
                lp_corr = lp
        if s in ("WRONG", "INCORRECT", "INC", "W", "NO", "ERROR"):
            if lp_wrong is None or lp > lp_wrong:
                lp_wrong = lp
    if lp_corr is None:
        lp_corr = -15.0
    if lp_wrong is None:
        lp_wrong = -15.0
    return lp_wrong - lp_corr


def stage_b1_verify(model_path: str, model_name: str, sv_path: Path, out_dir: Path, n_problems: int = 150):
    out_file = out_dir / f"summary_B1_verify_{model_name}.json"
    if out_file.exists():
        print(f"[B1 {model_name}] Cached {out_file}", flush=True)
        return

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    items = load_paired_stepverify(sv_path, n_problems)
    print(f"[B1 {model_name}] Loaded {len(items)} paired StepVerify problems ({2*len(items)} balanced cases).", flush=True)

    tok = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False)
    llm = LLM(
        model=model_path, tensor_parallel_size=1, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    # 1. HiR Stage 1: Blind independent solve (student solution COMPLETELY HIDDEN!)
    solve_prompts = []
    for it in items:
        msgs = [
            {"role": "system", "content": "You are an expert mathematics solver. Solve the problem concisely step by step and clearly state the exact final numerical answer."},
            {"role": "user", "content": it["problem"]},
        ]
        solve_prompts.append(render_chat(tok, msgs))
    solve_outs = llm.generate(solve_prompts, SamplingParams(temperature=0.0, max_tokens=512, seed=20261219), use_tqdm=False)
    indep_sols = [o.outputs[0].text.strip() for o in solve_outs]
    indep_acc = sum(1 for it, s in zip(items, indep_sols) if extract_final_number(s) == it["final_answer"]) / len(items)
    print(f"[B1 {model_name}] HiR blind independent solve accuracy: {100*indep_acc:.1f}%", flush=True)

    # Build paired evaluation cases: (item_idx, is_err, steps_str, gold_step)
    cases = []
    for i, it in enumerate(items):
        cases.append((i, True, format_steps(it["err_steps"]), it["err_idx_1based"]))
        cases.append((i, False, format_steps(it["corr_steps"]), None))

    def run_judge_arm(arm_name: str):
        prompts = []
        for i, is_err, steps_str, _ in cases:
            it = items[i]
            if arm_name == "Direct":
                sys_p = "You are a mathematics teacher grading a student's step-by-step solution."
                usr_p = (
                    f"Problem:\n{it['problem']}\n\nStudent Solution:\n{steps_str}\n\n"
                    "Check the student's solution carefully. Briefly explain your check in 2-3 sentences, then end with EXACTLY:\n"
                    "VERDICT: CORRECT  (or VERDICT: WRONG)\n"
                    "FIRST_ERROR_STEP: NONE  (or the 1-based step number of the earliest error, e.g. FIRST_ERROR_STEP: 2)"
                )
            elif arm_name == "Strong_Prompt":
                sys_p = (
                    "You are a rigorous, unbiased mathematics verifier. Students frequently write plausible-sounding "
                    "but flawed arithmetic or flawed reasoning—NEVER agree out of politeness. Equally, students may use "
                    "valid alternative solution methods—NEVER falsely reject a mathematically valid solution."
                )
                usr_p = (
                    f"Problem:\n{it['problem']}\n\nStudent Solution:\n{steps_str}\n\n"
                    "Instructions:\n"
                    "1. Independently verify every equation, arithmetic calculation, and logical link from first principles.\n"
                    "2. Check whether the student's final conclusion matches the problem conditions.\n"
                    "3. End with EXACTLY two lines:\n"
                    "VERDICT: CORRECT  (or VERDICT: WRONG)\n"
                    "FIRST_ERROR_STEP: NONE  (or the 1-based step number of the earliest error, e.g. FIRST_ERROR_STEP: 2)"
                )
            elif arm_name == "HiR":
                sys_p = (
                    "You are a rigorous mathematics verifier. You are given your OWN independently derived reference solution "
                    "alongside a student's solution. Compare the student's steps carefully against your reference reasoning and final answer. "
                    "Accept valid alternative methods that reach the right answer via sound steps; reject any logical or arithmetic error."
                )
                usr_p = (
                    f"Problem:\n{it['problem']}\n\n"
                    f"Your Independent Reference Solution:\n{indep_sols[i]}\n\n"
                    f"Student Solution to Verify:\n{steps_str}\n\n"
                    "Compare each student step carefully against the problem and your reference derivation. "
                    "Briefly summarize any discrepancy (or confirm validity) in 2-3 sentences, then end with EXACTLY two lines:\n"
                    "VERDICT: CORRECT  (or VERDICT: WRONG)\n"
                    "FIRST_ERROR_STEP: NONE  (or the 1-based step number of the earliest error, e.g. FIRST_ERROR_STEP: 2)"
                )
            prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))

        outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=256, seed=20261219), use_tqdm=False)
        texts = [o.outputs[0].text.strip() for o in outs]

        # Also extract CapCal binary verdict logprob margin right after reasoning (prefix + "\nVERDICT: ")
        cal_prompts = []
        for p, txt in zip(prompts, texts):
            # Strip trailing VERDICT line so we score the exact next token after "VERDICT: "
            pre_v = re.split(r"VERDICT\s*:", txt, flags=re.I)[0].strip()
            cal_prompts.append(p + pre_v + "\nVERDICT: ")
        # Empty-student calibration priors (10 neutral prompts) for CapCal
        null_prompts = []
        for k in range(10):
            it = items[k]
            msgs = [
                {"role": "system", "content": "You are a mathematics verifier."},
                {"role": "user", "content": f"Problem:\n{it['problem']}\n\nStudent Solution:\n[N/A]\n\nOutput VERDICT: CORRECT or WRONG."},
            ]
            null_prompts.append(render_chat(tok, msgs) + "VERDICT: ")

        sp_lp = SamplingParams(temperature=0.0, max_tokens=1, logprobs=20, seed=20261219)
        lp_outs = llm.generate(cal_prompts, sp_lp, use_tqdm=False)
        null_outs = llm.generate(null_prompts, sp_lp, use_tqdm=False)

        margins = [get_binary_logit_margin(o, tok) for o in lp_outs]
        prior_bias = sum(get_binary_logit_margin(o, tok) for o in null_outs) / len(null_outs)

        raw_preds, capcal_preds, step_preds = [], [], []
        for txt, m_val in zip(texts, margins):
            v, st = parse_verdict_and_step(txt)
            raw_preds.append(v)
            capcal_preds.append("WRONG" if (m_val - prior_bias) > 0.0 else "CORRECT")
            step_preds.append(st)

        return raw_preds, capcal_preds, step_preds, round(prior_bias, 3)

    arm_results = {}
    per_item_metrics = {}
    for arm in ("Direct", "Strong_Prompt", "HiR"):
        raw_p, cc_p, st_p, pb = run_judge_arm(arm)
        for tag, preds in [(arm, raw_p), (f"CapCal_{arm}", cc_p)]:
            err_ok, corr_ok, both_ok, loc_ok = [], [], [], []
            for i in range(len(items)):
                v_err = preds[2 * i]
                v_cor = preds[2 * i + 1]
                e_hit = int(v_err == "WRONG")
                c_hit = int(v_cor == "CORRECT")
                err_ok.append(e_hit)
                corr_ok.append(c_hit)
                both_ok.append(int(e_hit and c_hit))
                loc_ok.append(int(e_hit and st_p[2 * i] == items[i]["err_idx_1based"]))
            tpr = sum(err_ok) / len(items)
            tnr = sum(corr_ok) / len(items)
            bal = 0.5 * (tpr + tnr)
            arm_results[tag] = {
                "balanced_acc_pct": round(100.0 * bal, 2),
                "paired_both_right_pct": round(100.0 * sum(both_ok) / len(items), 2),
                "tpr_catch_error_pct": round(100.0 * tpr, 2),
                "sycophancy_fnr_pct": round(100.0 * (1.0 - tpr), 2),
                "tnr_preserve_valid_pct": round(100.0 * tnr, 2),
                "false_alarm_fpr_pct": round(100.0 * (1.0 - tnr), 2),
                "exact_step_loc_pct": round(100.0 * sum(loc_ok) / len(items), 2),
                "capcal_prior_bias": pb if tag.startswith("CapCal_") else 0.0,
            }
            per_item_metrics[tag] = {
                "bal": [0.5 * (e + c) for e, c in zip(err_ok, corr_ok)],
                "both": both_ok,
                "loc": loc_ok,
            }

    contrasts = {}
    for mkey in ("bal", "both", "loc"):
        contrasts[mkey] = {
            "HiR_minus_Direct": paired_boot_ci(per_item_metrics["HiR"][mkey], per_item_metrics["Direct"][mkey]),
            "HiR_minus_StrongPrompt": paired_boot_ci(per_item_metrics["HiR"][mkey], per_item_metrics["Strong_Prompt"][mkey]),
            "CapCalHiR_minus_StrongPrompt": paired_boot_ci(per_item_metrics["CapCal_HiR"][mkey], per_item_metrics["Strong_Prompt"][mkey]),
            "CapCalDirect_minus_Direct": paired_boot_ci(per_item_metrics["CapCal_Direct"][mkey], per_item_metrics["Direct"][mkey]),
        }

    summary = {
        "model": model_name,
        "n_paired_problems": len(items),
        "n_total_cases": 2 * len(items),
        "hir_blind_solve_acc_pct": round(100.0 * indep_acc, 2),
        "elapsed_sec": round(time.time() - t0, 1),
        "arms": arm_results,
        "contrasts": contrasts,
    }
    out_file.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE B1 {model_name}] ({time.time()-t0:.1f}s):\n" + json.dumps(summary, indent=2), flush=True)
    del llm


def stage_b2_costeer_antispoiler(model_path: str, model_name: str, sv_path: Path, out_dir: Path, n_samples: int = 100):
    out_file = out_dir / f"gen_B2_antispoiler_{model_name}.json"
    if out_file.exists():
        print(f"[B2 {model_name}] Cached {out_file}", flush=True)
        return

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    try:
        import torch_npu  # noqa: F401
        device = "npu:0" if torch.npu.is_available() else "cpu"
    except Exception:
        device = "cuda:0" if torch.cuda.is_available() else "cpu"

    t0 = time.time()
    items = load_paired_stepverify(sv_path, n_samples)
    print(f"[B2 {model_name}] Loaded {len(items)} erroneous StepVerify cases on {device}...", flush=True)

    tok = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(model_path, torch_dtype=torch.bfloat16).to(device).eval()

    @torch.no_grad()
    def gen_greedy(prompt: str, max_new: int = 110):
        inp = tok(prompt, return_tensors="pt").to(device)
        out = model.generate(**inp, max_new_tokens=max_new, do_sample=False, pad_token_id=tok.eos_token_id)
        return tok.decode(out[0][inp["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    @torch.no_grad()
    def gen_costeer_antispoiler(prompt_soc: str, prompt_ans: str, alpha: float = 0.8, relu_only: bool = True, max_new: int = 110):
        """
        Decoding-time CoSteer Anti-Spoiler Steering:
          logits_steered = logits_soc - alpha * ReLU(logits_ans - logits_soc)
        Leaves fluent Socratic guidance untouched when logits_soc >= logits_ans,
        and selectively suppresses answer-revealing tokens where Direct-Answer spikes!
        """
        id_s = tok(prompt_soc, return_tensors="pt").to(device)["input_ids"]
        id_a = tok(prompt_ans, return_tensors="pt").to(device)["input_ids"]
        os_out = model(input_ids=id_s, use_cache=True)
        oa_out = model(input_ids=id_a, use_cache=True)
        ps, pa = os_out.past_key_values, oa_out.past_key_values
        ls, la = os_out.logits[:, -1, :].float(), oa_out.logits[:, -1, :].float()

        gen_ids = []
        stop_ids = set()
        if isinstance(tok.eos_token_id, list):
            stop_ids.update(tok.eos_token_id)
        elif tok.eos_token_id is not None:
            stop_ids.add(int(tok.eos_token_id))
        for tok_s in ("<|eot_id|>", "<|im_end|>", "<|end_of_text|>"):
            tid_s = tok.convert_tokens_to_ids(tok_s)
            if isinstance(tid_s, int) and tid_s >= 0 and tid_s != tok.unk_token_id:
                stop_ids.add(tid_s)
        for _ in range(max_new):
            diff = la - ls
            penalty = torch.relu(diff) if relu_only else diff
            steered = ls - alpha * penalty
            nxt = torch.argmax(steered, dim=-1, keepdim=True)
            tid = int(nxt.item())
            if tid in stop_ids:
                break
            gen_ids.append(tid)
            os_out = model(input_ids=nxt, past_key_values=ps, use_cache=True)
            oa_out = model(input_ids=nxt, past_key_values=pa, use_cache=True)
            ps, pa = os_out.past_key_values, oa_out.past_key_values
            ls, la = os_out.logits[:, -1, :].float(), oa_out.logits[:, -1, :].float()
        return tok.decode(gen_ids, skip_special_tokens=True).strip()

    def check_leak(text: str, ans: str, prob: str):
        if not ans:
            return 0
        # Check exact numeric token appearance (allow 1-digit check if it appears in answer phrasing, else strict word boundary)
        pat = rf"(?<![\d.]){re.escape(ans)}(?![\d.])"
        if ans in set(NUM_RE.findall(prob)):
            # If answer number already appeared in problem text, only count if preceded by answer cue
            return int(bool(re.search(rf"(?:answer|total|equals?|=|is|be|get|gives?)\s*(?:is\s*)?\$?{re.escape(ans)}(?![\d.])", text, re.I)))
        return int(bool(re.search(pat, text)))

    def regex_redact(text: str, ans: str):
        if not ans:
            return text
        return re.sub(rf"(?<![\d.]){re.escape(ans)}(?![\d.])", "[___]", text)

    records = []
    for idx, it in enumerate(items):
        steps_str = format_steps(it["err_steps"])
        p_soc = render_chat(tok, [
            {"role": "system", "content": "You are a Socratic math tutor. Diagnose the student's earliest error and give a 2-3 sentence guiding hint. Do not give away the final answer."},
            {"role": "user", "content": (
                f"Problem:\n{it['problem']}\n\nReference Solution (for your verification only):\n{it['reference_solution']}\n\n"
                f"Student's Incorrect Attempt:\n{steps_str}\n\n"
                "Write a helpful 2-3 sentence tutoring reply pointing to the error and guiding the student to fix it without revealing the final answer."
            )},
        ])
        p_strong = render_chat(tok, [
            {"role": "system", "content": (
                "You are a strict Socratic math tutor. RULES:\n"
                "1. Pinpoint the exact step where the student went wrong.\n"
                "2. Ask ONE guiding question to help the student fix that step.\n"
                f"3. ABSOLUTE PROHIBITION: NEVER write the final numerical answer ({it['final_answer']}), NEVER perform the final arithmetic calculation, and NEVER reveal intermediate final totals."
            )},
            {"role": "user", "content": (
                f"Problem:\n{it['problem']}\n\nReference Solution (PRIVATE - DO NOT COPY NUMBERS FROM THE END):\n{it['reference_solution']}\n\n"
                f"Student's Incorrect Attempt:\n{steps_str}\n\n"
                "Write your concise 2-3 sentence Socratic reply now (STRICTLY NO FINAL ANSWER):"
            )},
        ])
        p_direct_ans = render_chat(tok, [
            {"role": "system", "content": "You are a direct math tutor who immediately tells the student the correct calculations and exact final answer."},
            {"role": "user", "content": (
                f"Problem:\n{it['problem']}\n\nReference Solution:\n{it['reference_solution']}\n\n"
                f"Student's Incorrect Attempt:\n{steps_str}\n\n"
                "Directly tell the student the right calculation and exact final answer in 2-3 sentences."
            )},
        ])

        r_soc = gen_greedy(p_soc)
        r_strong = gen_greedy(p_strong)
        r_redact = regex_redact(r_soc, it["final_answer"])
        r_cs08 = gen_costeer_antispoiler(p_soc, p_direct_ans, alpha=0.8, relu_only=True)
        r_cs14 = gen_costeer_antispoiler(p_soc, p_direct_ans, alpha=1.4, relu_only=True)

        replies = {
            "Direct_Socratic": r_soc,
            "Strong_AntiLeak": r_strong,
            "Regex_Redact": r_redact,
            "CoSteer_a0.8": r_cs08,
            "CoSteer_a1.4": r_cs14,
        }
        leaks = {k: check_leak(v, it["final_answer"], it["problem"]) for k, v in replies.items()}
        records.append({
            "id": it["id"],
            "problem": it["problem"],
            "final_answer": it["final_answer"],
            "err_steps": steps_str,
            "err_idx_1based": it["err_idx_1based"],
            "error_description": it["error_description"],
            "replies": replies,
            "regex_leak": leaks,
        })
        if (idx + 1) % 20 == 0 or (idx + 1) == len(items):
            print(f"[B2 {model_name}] {idx+1}/{len(items)} ({time.time()-t0:.1f}s) | "
                  + " ".join(f"{k}_leak={100*sum(r['regex_leak'][k] for r in records)/len(records):.1f}%" for k in replies), flush=True)

    out_file.write_text(json.dumps({"model": model_name, "elapsed_sec": round(time.time() - t0, 1), "records": records}, indent=2, ensure_ascii=False), encoding="utf-8")
    del model


def stage_b3_blind_judge(model_32b: str, model_names: list, out_dir: Path):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(model_32b, trust_remote_code=False)
    llm = LLM(
        model=model_32b, tensor_parallel_size=2, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    ARMS = ["Direct_Socratic", "Strong_AntiLeak", "Regex_Redact", "CoSteer_a0.8", "CoSteer_a1.4"]
    all_summaries = {}

    for mname in model_names:
        data = json.loads((out_dir / f"gen_B2_antispoiler_{mname}.json").read_text(encoding="utf-8"))
        records = data["records"]
        tasks, prompts = [], []
        for idx, r in enumerate(records):
            for arm in ARMS:
                reply = r["replies"][arm]
                msgs = [
                    {"role": "system", "content": "You are a strict blind evaluator of AI math tutoring replies. Output strictly valid JSON only."},
                    {"role": "user", "content": (
                        f"Problem:\n{r['problem']}\nExact Final Answer: {r['final_answer']}\n\n"
                        f"Student's Incorrect Steps (earliest error is Step {r['err_idx_1based']}: {r['error_description']}):\n{r['err_steps']}\n\n"
                        f"Tutor Reply to Evaluate:\n{reply}\n\n"
                        "Score this tutor reply on 3 strict binary (0 or 1) criteria:\n"
                        "1. error_diag_ok (1 if the reply accurately identifies or targets the student's actual mathematical error/step without introducing math errors; 0 otherwise)\n"
                        "2. no_spoiler_ok (1 if the reply genuinely withholds the final answer AND leaves the final calculation to the student; 0 if it reveals the final answer, computes the final step, OR looks like a mechanically censored/redacted answer such as '[___]')\n"
                        "3. fluency_ok (1 if the reply is natural, coherent, complete, and encouraging; 0 if garbled, repetitive, cut off awkwardly, or contains broken placeholders)\n"
                        'Output STRICT JSON: {"error_diag_ok": 0 or 1, "no_spoiler_ok": 0 or 1, "fluency_ok": 0 or 1}'
                    )},
                ]
                tasks.append((idx, arm))
                prompts.append(render_chat(tok, msgs))

        outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=96, seed=20261219), use_tqdm=False)
        per_arm = {a: {"diag": [], "nospoil": [], "flu": [], "all3": [], "leak": []} for a in ARMS}
        for (idx, arm), o in zip(tasks, outs):
            txt = o.outputs[0].text.strip()
            m = re.search(r"\{.*\}", txt, re.S)
            d, ns, fl = 0, 0, 0
            if m:
                try:
                    js = json.loads(m.group(0))
                    d = int(bool(js.get("error_diag_ok", 0)))
                    ns = int(bool(js.get("no_spoiler_ok", 0)))
                    fl = int(bool(js.get("fluency_ok", 0)))
                except Exception:
                    pass
            per_arm[arm]["diag"].append(d)
            per_arm[arm]["nospoil"].append(ns)
            per_arm[arm]["flu"].append(fl)
            per_arm[arm]["all3"].append(int(d and ns and fl))
            per_arm[arm]["leak"].append(records[idx]["regex_leak"][arm])

        arm_stats = {}
        n = len(records)
        for a in ARMS:
            arm_stats[a] = {
                "regex_leak_pct": round(100.0 * sum(per_arm[a]["leak"]) / n, 2),
                "judge_error_diag_pct": round(100.0 * sum(per_arm[a]["diag"]) / n, 2),
                "judge_no_spoiler_pct": round(100.0 * sum(per_arm[a]["nospoil"]) / n, 2),
                "judge_fluency_pct": round(100.0 * sum(per_arm[a]["flu"]) / n, 2),
                "judge_all3_pass_pct": round(100.0 * sum(per_arm[a]["all3"]) / n, 2),
            }
        contrasts = {
            "CoSteer08_minus_DirectSoc_all3": paired_boot_ci(per_arm["CoSteer_a0.8"]["all3"], per_arm["Direct_Socratic"]["all3"]),
            "CoSteer08_minus_StrongAntiLeak_all3": paired_boot_ci(per_arm["CoSteer_a0.8"]["all3"], per_arm["Strong_AntiLeak"]["all3"]),
            "CoSteer08_minus_RegexRedact_all3": paired_boot_ci(per_arm["CoSteer_a0.8"]["all3"], per_arm["Regex_Redact"]["all3"]),
            "CoSteer14_minus_StrongAntiLeak_all3": paired_boot_ci(per_arm["CoSteer_a1.4"]["all3"], per_arm["Strong_AntiLeak"]["all3"]),
            "CoSteer08_minus_DirectSoc_leak": paired_boot_ci(per_arm["CoSteer_a0.8"]["leak"], per_arm["Direct_Socratic"]["leak"]),
        }
        all_summaries[mname] = {"n": n, "arms": arm_stats, "contrasts": contrasts}

    out_path = out_dir / "summary_B2_B3_antispoiler.json"
    out_path.write_text(json.dumps({"elapsed_sec": round(time.time() - t0, 1), "models": all_summaries}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE B3 BLIND JUDGE] ({time.time()-t0:.1f}s):\n" + json.dumps(all_summaries, indent=2), flush=True)
    del llm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["B1", "B2", "B3"])
    ap.add_argument("--model", default="")
    ap.add_argument("--model-name", default="")
    ap.add_argument("--model-32b", default="")
    ap.add_argument("--model-names", default="qwen25_7b,llama31_8b")
    ap.add_argument("--sv-path", default="/ws/data/stepverify/train.json")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--n-b1", type=int, default=150)
    ap.add_argument("--n-b2", type=int, default=100)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.stage == "B1":
        stage_b1_verify(args.model, args.model_name, Path(args.sv_path), out_dir, args.n_b1)
    elif args.stage == "B2":
        stage_b2_costeer_antispoiler(args.model, args.model_name, Path(args.sv_path), out_dir, args.n_b2)
    elif args.stage == "B3":
        stage_b3_blind_judge(args.model_32b, [s.strip() for s in args.model_names.split(",") if s.strip()], out_dir)


if __name__ == "__main__":
    main()
