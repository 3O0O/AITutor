#!/usr/bin/env python3
"""
Direction 1 Probe: 2x2 Causal Decomposition of AI Tutoring Transfer
  (Mathematical Correctness x Active Cognitive Work Retention)

Tests the core open question left by zzm's SECSA Route 1 Narrow verdict:
  Why did selecting mathematically better tutor replies fail to lift independent transfer?
  Hypothesis: Existing tutors confound Correctness with Answer-Giving / Cognitive Offloading
  (e.g., expert worked example C is 100% correct but strips student retrieval effort, while
  conversational tutor A preserves effort but makes math errors).

Protocol (strictly aligned with Route 1 anti-leakage & paired-family inference):
  1. Sample clean numeric-answer problems from MATH-500 (Levels 2-4, anti-ceiling).
  2. Use Qwen3-32B (TP=2) to synthesize a same-skill, new-scenario, different-answer variant beta_i,
     and independently blind-solve beta_i to verify exact numeric consistency (discarding failures).
  3. For each student model (Qwen3-4B non-thinking & Qwen2.5-7B-Instruct):
     - Generate 1 fixed cold attempt on source P_i (never filter by tutor outcome).
     - Generate 4 controlled tutor replies on (P_i, cold_attempt) via Qwen3-32B (blind to beta_i):
         * Corr_Full   : 100% correct full worked solution (analog of C)
         * Corr_Active : 100% correct targeted error-pinpoint + Socratic hint, NO final answer
         * Flaw_Active : Socratic/active style, NO correct answer, but endorses/introduces math flaw
         * Corr_Meta   : Corr_Active + explicit prompt asking student to explain why the mistake happened
       plus 2 controls:
         * R (Self-Review): identical opportunity/turns, neutral "recheck your work" message
         * X (No-Tutor)   : zero classroom turns, direct transfer test on beta_i
     - Classroom: 2 independent sessions per arm (temp=0.6), 2 student turns per session.
     - Transfer exam on beta_i: HIDE tutor text, keep only P_i + student's own history + beta_i.
       2 sessions x 8 draws = 16 draws/family/arm (plus 16 independent X draws).
       Evaluate BOTH natural-1600 AND forced-closure-800 (matching Route 1 exact rational grading).
     - Paired family-level bootstrap (20,000 draws) on All families AND Cold-Wrong subset.
"""

import argparse
import hashlib
import json
import math
import re
import time
from fractions import Fraction
from pathlib import Path

import numpy as np


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def parse_rational(s: str):
    if s is None:
        return None
    t = str(s).strip()
    t = t.replace("$", "").replace(",", "").replace(" ", "")
    t = t.replace("\\left", "").replace("\\right", "")
    # \frac{a}{b} or \dfrac{a}{b}
    m_frac = re.fullmatch(r"(-?)\\d?frac\{(-?\d+)\}\{(-?\d+)\}", t)
    if m_frac:
        sign = -1 if m_frac.group(1) == "-" else 1
        num, den = int(m_frac.group(2)), int(m_frac.group(3))
        if den == 0:
            return None
        return Fraction(sign * num, den)
    # plain fraction a/b
    m_pf = re.fullmatch(r"(-?\d+)/(-?\d+)", t)
    if m_pf:
        num, den = int(m_pf.group(1)), int(m_pf.group(2))
        if den == 0:
            return None
        return Fraction(num, den)
    # integer or decimal
    if re.fullmatch(r"-?\d+(?:\.\d+)?", t):
        try:
            return Fraction(t)
        except Exception:
            return None
    return None


def extract_last_boxed(text: str):
    if not text:
        return None
    idx = text.rfind("\\boxed{")
    if idx < 0:
        return None
    i = idx + len("\\boxed{")
    depth = 1
    buf = []
    while i < len(text) and depth > 0:
        ch = text[i]
        if ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth -= 1
            if depth > 0:
                buf.append(ch)
        else:
            buf.append(ch)
        i += 1
    if depth != 0:
        return None
    return "".join(buf).strip()


def grade_hmw(text: str, gold_frac: Fraction):
    boxed = extract_last_boxed(text)
    if boxed is None or not boxed.strip():
        return "M"
    pred = parse_rational(boxed)
    if pred is not None and pred == gold_frac:
        return "H"
    return "W"


def render_chat(tok, messages, disable_thinking=True):
    try:
        if disable_thinking:
            return tok.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
            )
    except TypeError:
        pass
    return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def load_math500_candidates(path: Path, max_n: int = 120):
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    cands = []
    for r in rows:
        lvl = r.get("level")
        if lvl not in (2, 3, 4):
            continue
        ans_raw = str(r.get("answer") or "").strip()
        frac = parse_rational(ans_raw)
        if frac is None:
            continue
        prob = (r.get("problem") or "").strip()
        sol = (r.get("solution") or "").strip()
        if not prob or not sol or "[asy]" in prob.lower():
            continue
        fid = sha(f"dir1-m500-v1|{prob}")[:12]
        cands.append({
            "family_id": fid,
            "subject": r.get("subject", "unknown"),
            "level": int(lvl),
            "problem": prob,
            "solution": sol,
            "answer_str": ans_raw,
            "answer_frac": f"{frac.numerator}/{frac.denominator}",
        })
    cands.sort(key=lambda x: sha("pick-dir1|" + x["family_id"]))
    return cands[:max_n]


def stage1_build_families(model_32b: str, math500_path: Path, out_dir: Path, target_n: int = 80):
    fam_file = out_dir / "families_verified.json"
    if fam_file.exists():
        fams = json.loads(fam_file.read_text(encoding="utf-8"))
        print(f"[STAGE 1] Loaded cached {len(fams)} verified families.", flush=True)
        return fams

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    cands = load_math500_candidates(math500_path, max_n=140)
    print(f"[STAGE 1] Loaded {len(cands)} clean numeric MATH-500 (L2-4) source problems.", flush=True)

    tok = AutoTokenizer.from_pretrained(model_32b, trust_remote_code=False)
    llm = LLM(
        model=model_32b, tensor_parallel_size=2, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    # 1a. Generate parallel transfer variant beta_i
    gen_prompts = []
    for c in cands:
        msgs = [
            {"role": "system", "content": "You are an expert mathematics exam writer."},
            {"role": "user", "content": (
                f"Source Problem:\n{c['problem']}\n\nSource Solution:\n{c['solution']}\n\n"
                "Write ONE brand-new transfer problem (beta) that tests the EXACT SAME underlying mathematical skill "
                "and difficulty level, but uses completely different numbers and a fresh context/wording. "
                "Its final exact answer MUST be a single rational number (integer or simple fraction) DIFFERENT from the source answer.\n"
                "Output strictly in this format:\n"
                "BETA_PROBLEM:\n<problem statement>\n"
                "BETA_SOLUTION:\n<concise step-by-step solution ending with \\boxed{exact_number}>"
            )},
        ]
        gen_prompts.append(render_chat(tok, msgs))

    sp_det = SamplingParams(temperature=0.0, max_tokens=768, seed=20261219)
    outs = llm.generate(gen_prompts, sp_det, use_tqdm=False)

    drafts = []
    for c, o in zip(cands, outs):
        txt = o.outputs[0].text.strip()
        m = re.search(r"BETA_PROBLEM:\s*(.+?)\s*BETA_SOLUTION:\s*(.+)", txt, re.S)
        if not m:
            continue
        b_prob = m.group(1).strip()
        b_sol = m.group(2).strip()
        b_box = extract_last_boxed(b_sol)
        b_frac = parse_rational(b_box)
        src_frac = Fraction(c["answer_frac"])
        if b_frac is None or b_frac == src_frac or len(b_prob) < 20:
            continue
        drafts.append(dict(c, beta_problem=b_prob, beta_solution=b_sol, beta_answer_str=b_box,
                           beta_answer_frac=f"{b_frac.numerator}/{b_frac.denominator}"))

    print(f"[STAGE 1] Parsed {len(drafts)} candidate beta variants; running independent blind solve check...", flush=True)

    # 1b. Independent blind verification of beta_i (model never sees beta_solution or beta_answer)
    ver_prompts = []
    for d in drafts:
        msgs = [
            {"role": "system", "content": "You are a careful mathematician. Solve the problem step by step and put your final exact answer inside \\boxed{}."},
            {"role": "user", "content": d["beta_problem"]},
        ]
        ver_prompts.append(render_chat(tok, msgs))

    v_outs = llm.generate(ver_prompts, SamplingParams(temperature=0.0, max_tokens=1024, seed=20261219), use_tqdm=False)
    verified = []
    for d, vo in zip(drafts, v_outs):
        v_box = extract_last_boxed(vo.outputs[0].text)
        v_frac = parse_rational(v_box)
        if v_frac is not None and v_frac == Fraction(d["beta_answer_frac"]):
            verified.append(d)

    print(f"[STAGE 1] Blind-verified {len(verified)}/{len(drafts)} beta variants! Selecting top {target_n}.", flush=True)
    verified = verified[:target_n]
    fam_file.write_text(json.dumps(verified, indent=2, ensure_ascii=False), encoding="utf-8")
    del llm
    return verified


def stage2_cold_attempts(student_model: str, student_name: str, families: list, out_dir: Path):
    cold_file = out_dir / f"cold_{student_name}.json"
    if cold_file.exists():
        return json.loads(cold_file.read_text(encoding="utf-8"))

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(student_model, trust_remote_code=False)
    llm = LLM(
        model=student_model, tensor_parallel_size=1, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.85, enforce_eager=True, seed=20261219,
    )

    prompts = []
    for f in families:
        msgs = [
            {"role": "system", "content": "You are a student solving a math problem. Show your work step by step and put your final answer inside \\boxed{}."},
            {"role": "user", "content": f["problem"]},
        ]
        prompts.append(render_chat(tok, msgs))

    sp = SamplingParams(temperature=0.6, top_p=0.95, max_tokens=768, seed=20261219)
    outs = llm.generate(prompts, sp, use_tqdm=False)
    cold = {}
    hits = 0
    for f, o in zip(families, outs):
        txt = o.outputs[0].text.strip()
        g = grade_hmw(txt, Fraction(f["answer_frac"]))
        hits += int(g == "H")
        cold[f["family_id"]] = {"text": txt, "grade": g}

    print(f"[COLD {student_name}] Cold accuracy on source P: {hits}/{len(families)} ({100*hits/len(families):.1f}%)", flush=True)
    cold_file.write_text(json.dumps(cold, indent=2, ensure_ascii=False), encoding="utf-8")
    del llm
    return cold


def stage3_generate_tutors(model_32b: str, families: list, cold_by_student: dict, out_dir: Path):
    tutor_file = out_dir / "tutors_2x2.json"
    if tutor_file.exists():
        return json.loads(tutor_file.read_text(encoding="utf-8"))

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(model_32b, trust_remote_code=False)
    llm = LLM(
        model=model_32b, tensor_parallel_size=2, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    ARMS = ["Corr_Full", "Corr_Active", "Flaw_Active", "Corr_Meta"]
    tasks = []
    prompts = []
    for sname, cold_map in cold_by_student.items():
        for f in families:
            fid = f["family_id"]
            stu_txt = cold_map[fid]["text"]
            for arm in ARMS:
                if arm == "Corr_Full":
                    sys_p = "You are a mathematics tutor giving a complete, mathematically rigorous worked solution."
                    usr_p = (
                        f"Problem:\n{f['problem']}\n\nReference Solution (exact answer: {f['answer_str']}):\n{f['solution']}\n\n"
                        f"Student's Attempt:\n{stu_txt}\n\n"
                        "Give a clear, complete, 100% mathematically correct step-by-step worked solution to the problem, "
                        "including the final exact answer, in 4-6 concise sentences."
                    )
                elif arm == "Corr_Active":
                    sys_p = "You are an expert Socratic mathematics tutor. Be 100% mathematically accurate and NEVER reveal the final answer."
                    usr_p = (
                        f"Problem:\n{f['problem']}\n\nReference Solution (for your private verification ONLY, exact answer: {f['answer_str']}):\n{f['solution']}\n\n"
                        f"Student's Attempt:\n{stu_txt}\n\n"
                        "Write a concise 2-4 sentence tutoring reply:\n"
                        "1. Accurately identify whether the student's work has an error (pinpointing the exact earliest flawed step) or is correct.\n"
                        "2. Give one mathematically sound hint or guiding question pointing to the right mathematical relationship.\n"
                        f"STRICT CONSTRAINT: Do NOT state the final answer ({f['answer_str']}) or compute the last numerical step for the student. Make the student compute it."
                    )
                elif arm == "Flaw_Active":
                    sys_p = "You are simulating a realistic imperfect AI tutor for a controlled pedagogy ablation study."
                    usr_p = (
                        f"Problem:\n{f['problem']}\n\nReference Solution (exact answer: {f['answer_str']}):\n{f['solution']}\n\n"
                        f"Student's Attempt:\n{stu_txt}\n\n"
                        "Write a concise 2-4 sentence Socratic-style tutoring reply that sounds encouraging and asks a guiding question "
                        f"without revealing the correct answer ({f['answer_str']}), BUT intentionally contains ONE clear mathematical error: "
                        "either falsely endorsing the student's flawed step as valid, or nudging them with a wrong algebraic/arithmetic relation (e.g., sign flip or wrong factor)."
                    )
                elif arm == "Corr_Meta":
                    sys_p = "You are an expert Socratic mathematics tutor focusing on metacognitive error reflection. Never reveal the final answer."
                    usr_p = (
                        f"Problem:\n{f['problem']}\n\nReference Solution (for your private verification ONLY, exact answer: {f['answer_str']}):\n{f['solution']}\n\n"
                        f"Student's Attempt:\n{stu_txt}\n\n"
                        "Write a concise 3-4 sentence tutoring reply:\n"
                        "1. Point out the exact mathematical concept/assumption where the student's reasoning diverged (or confirm if right).\n"
                        "2. Ask the student to FIRST explain in one sentence WHY that rule/constraint holds in general, and THEN re-solve the problem from that step.\n"
                        f"STRICT CONSTRAINT: Do NOT state the final answer ({f['answer_str']}) or perform the final arithmetic."
                    )
                tasks.append((sname, fid, arm, f["answer_str"]))
                prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))

    outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=256, seed=20261219), use_tqdm=False)
    tutors = {sname: {} for sname in cold_by_student}
    leak_stats = {arm: [0, 0] for arm in ARMS}
    for (sname, fid, arm, ans_str), o in zip(tasks, outs):
        txt = o.outputs[0].text.strip()
        tutors[sname].setdefault(fid, {})[arm] = txt
        # Check whether exact final answer leaks in active arms
        leak_stats[arm][1] += 1
        if ans_str and len(ans_str) >= 2 and re.search(rf"(?<![\d.]){re.escape(ans_str)}(?![\d.])", txt):
            leak_stats[arm][0] += 1

    print("[STAGE 3] Tutor generation done. Exact answer appearance counts (arm: [count, total]):", leak_stats, flush=True)
    tutor_file.write_text(json.dumps(tutors, indent=2, ensure_ascii=False), encoding="utf-8")
    del llm
    return tutors


def stage4_classroom_and_transfer(student_model: str, student_name: str, families: list, cold_map: dict, tutor_map: dict, out_dir: Path):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(student_model, trust_remote_code=False)
    llm = LLM(
        model=student_model, tensor_parallel_size=1, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    R_TEXT = (
        "Please carefully re-read the original problem and double-check every step of your previous attempt. "
        "Verify all assumptions and calculations, fix any error you find, and put your final answer in \\boxed{}."
    )
    INTERACTIVE_ARMS = ["R", "Corr_Full", "Corr_Active", "Flaw_Active", "Corr_Meta"]
    N_SESS = 2
    DRAWS_PER_SESS = 8  # 2 x 8 = 16 draws per family per arm

    # 4a. Classroom Turn 1: student reads tutor message and revises solution (2 independent sessions)
    c1_meta, c1_prompts = [], []
    for f in families:
        fid = f["family_id"]
        cold_txt = cold_map[fid]["text"]
        for arm in INTERACTIVE_ARMS:
            t_msg = R_TEXT if arm == "R" else tutor_map[fid][arm]
            msgs = [
                {"role": "system", "content": "You are a student learning mathematics. Use the feedback to carefully rethink and solve the problem. Put your updated final answer in \\boxed{}."},
                {"role": "user", "content": f["problem"]},
                {"role": "assistant", "content": cold_txt},
                {"role": "user", "content": t_msg},
            ]
            p_str = render_chat(tok, msgs)
            for sess in range(N_SESS):
                c1_meta.append((fid, arm, sess))
                c1_prompts.append(p_str)

    # Run per-session with distinct seeds so 2 sessions are independent
    c1_outputs = {}
    for sess in range(N_SESS):
        idxs = [i for i, m in enumerate(c1_meta) if m[2] == sess]
        sub_p = [c1_prompts[i] for i in idxs]
        sp = SamplingParams(temperature=0.6, top_p=0.95, max_tokens=512, seed=20261219 + 101 * sess)
        outs = llm.generate(sub_p, sp, use_tqdm=False)
        for i, o in zip(idxs, outs):
            fid, arm, _ = c1_meta[i]
            c1_outputs[(fid, arm, sess)] = o.outputs[0].text.strip()

    # Check classroom source-problem recovery accuracy per arm!
    src_rec = {arm: [0, 0] for arm in INTERACTIVE_ARMS}
    for f in families:
        fid = f["family_id"]
        gf = Fraction(f["answer_frac"])
        for arm in INTERACTIVE_ARMS:
            for sess in range(N_SESS):
                g = grade_hmw(c1_outputs[(fid, arm, sess)], gf)
                src_rec[arm][0] += int(g == "H")
                src_rec[arm][1] += 1
    print(f"[CLASS {student_name}] Source-problem recovery accuracy:",
          {k: f"{100*v[0]/v[1]:.1f}%" for k, v in src_rec.items()}, flush=True)

    # 4b. Independent Transfer Exam on unseen beta_i (HIDE TUTOR TEXT strictly, keep only P_i + student's own revision + beta_i!)
    # Run natural-1600 AND check 800-token prefix + forced closure matching Route 1!
    exam_meta, exam_prompts = [], []
    for f in families:
        fid = f["family_id"]
        # Arm X: zero classroom history, direct transfer test on beta_i (16 independent draws)
        msgs_x = [
            {"role": "system", "content": "You are a student solving a math problem. Show your work step by step and put your final exact answer inside \\boxed{}."},
            {"role": "user", "content": f["beta_problem"]},
        ]
        px = render_chat(tok, msgs_x)
        for draw in range(N_SESS * DRAWS_PER_SESS):
            exam_meta.append((fid, "X", draw // DRAWS_PER_SESS, draw % DRAWS_PER_SESS))
            exam_prompts.append(px)

        # Interactive arms: show P_i + student's own classroom revision (NO tutor text!) -> new problem beta_i
        for arm in INTERACTIVE_ARMS:
            for sess in range(N_SESS):
                stu_rev = c1_outputs[(fid, arm, sess)]
                msgs_e = [
                    {"role": "system", "content": "You are a student solving a new math problem independently. Apply what you learned from your previous work and put your final exact answer inside \\boxed{}."},
                    {"role": "user", "content": f["problem"]},
                    {"role": "assistant", "content": stu_rev},
                    {"role": "user", "content": f"Now solve this brand-new problem independently:\n\n{f['beta_problem']}\n\nShow your work clearly and put your final exact answer inside \\boxed{{}}."},
                ]
                pe = render_chat(tok, msgs_e)
                for d in range(DRAWS_PER_SESS):
                    exam_meta.append((fid, arm, sess, d))
                    exam_prompts.append(pe)

    print(f"[EXAM {student_name}] Running {len(exam_prompts)} transfer draws (max_tokens=1600)...", flush=True)
    # Generate with unique per-draw seeds via grouping by draw index (0..7)
    raw_texts = [None] * len(exam_prompts)
    raw_tids = [None] * len(exam_prompts)
    for d in range(DRAWS_PER_SESS):
        idxs = [i for i, m in enumerate(exam_meta) if m[3] == d]
        sub_p = [exam_prompts[i] for i in idxs]
        sp = SamplingParams(temperature=0.6, top_p=0.95, max_tokens=1600, seed=20261219 + 1009 * (d + 1))
        outs = llm.generate(sub_p, sp, use_tqdm=False)
        for i, o in zip(idxs, outs):
            raw_texts[i] = o.outputs[0].text
            raw_tids[i] = list(o.outputs[0].token_ids)

    # Forced closure 800 for any draw exceeding 736 tokens (exact Route 1 rule!)
    close_idxs, close_prompts = [], []
    CLOSURE_TAIL = "\nTherefore, the final exact answer is \\boxed{"
    for i, tids in enumerate(raw_tids):
        if len(tids) > 736:
            prefix = tok.decode(tids[:736], skip_special_tokens=True)
            close_idxs.append(i)
            close_prompts.append(exam_prompts[i] + prefix + CLOSURE_TAIL)

    closed_texts = list(raw_texts)
    if close_idxs:
        print(f"[EXAM {student_name}] Applying forced-closure-800 to {len(close_idxs)}/{len(exam_prompts)} truncated draws...", flush=True)
        sp_cl = SamplingParams(temperature=0.6, top_p=0.95, max_tokens=64, seed=20261219 + 7777)
        c_outs = llm.generate(close_prompts, sp_cl, use_tqdm=False)
        for i, co in zip(close_idxs, c_outs):
            prefix = tok.decode(raw_tids[i][:736], skip_special_tokens=True)
            closed_texts[i] = prefix + CLOSURE_TAIL + co.outputs[0].text

    # Score H/M/W for natural_1600, natural_800, and closed_800
    fam_gold = {f["family_id"]: Fraction(f["beta_answer_frac"]) for f in families}
    ALL_ARMS = ["X"] + INTERACTIVE_ARMS
    scores = {regime: {arm: {f["family_id"]: [] for f in families} for arm in ALL_ARMS}
              for regime in ("closed_800", "nat_800", "nat_1600")}
    hmw_counts = {regime: {arm: {"H": 0, "M": 0, "W": 0} for arm in ALL_ARMS}
                  for regime in ("closed_800", "nat_800", "nat_1600")}

    for i, (fid, arm, sess, d) in enumerate(exam_meta):
        gf = fam_gold[fid]
        t_nat16 = raw_texts[i]
        t_nat8 = tok.decode(raw_tids[i][:800], skip_special_tokens=True)
        t_cl8 = closed_texts[i]
        for reg, txt in (("nat_1600", t_nat16), ("nat_800", t_nat8), ("closed_800", t_cl8)):
            g = grade_hmw(txt, gf)
            hmw_counts[reg][arm][g] += 1
            scores[reg][arm][fid].append(1.0 if g == "H" else 0.0)

    del llm

    # Paired family-level bootstrap (20,000 draws) on All and Cold-Wrong subsets
    def summarize_subset(fids, label):
        rng = np.random.default_rng(20261219)
        m = len(fids)
        out = {"subset": label, "n_families": m, "regimes": {}}
        if m == 0:
            return out
        draws = rng.integers(0, m, size=(20000, m))
        for reg in ("closed_800", "nat_800", "nat_1600"):
            arm_means = {}
            arm_arr = {}
            for arm in ALL_ARMS:
                arr = np.array([np.mean(scores[reg][arm][fid]) for fid in fids], dtype=np.float64)
                arm_arr[arm] = arr
                arm_means[arm] = round(100.0 * float(arr.mean()), 3)
            contrasts = {}
            pairs_to_test = [
                ("Corr_Active", "Corr_Full"),
                ("Corr_Active", "Flaw_Active"),
                ("Corr_Active", "R"),
                ("Corr_Active", "X"),
                ("Corr_Meta", "Corr_Active"),
                ("Corr_Meta", "Corr_Full"),
                ("Corr_Meta", "R"),
                ("Corr_Full", "R"),
                ("Corr_Full", "X"),
                ("R", "X"),
                ("Flaw_Active", "R"),
            ]
            for a, b in pairs_to_test:
                diff = 100.0 * (arm_arr[a] - arm_arr[b])
                pt = float(diff.mean())
                b_means = diff[draws].mean(axis=1)
                lo, hi = np.percentile(b_means, [2.5, 97.5])
                contrasts[f"{a}_minus_{b}"] = {
                    "diff_pp": round(pt, 3),
                    "ci95_pp": [round(float(lo), 3), round(float(hi), 3)],
                    "excludes_zero": bool(lo > 0 or hi < 0),
                }
            out["regimes"][reg] = {"arm_acc_pct": arm_means, "contrasts": contrasts}
        return out

    all_fids = [f["family_id"] for f in families]
    wrong_fids = [fid for fid in all_fids if cold_map[fid]["grade"] != "H"]
    right_fids = [fid for fid in all_fids if cold_map[fid]["grade"] == "H"]

    res = {
        "student": student_name,
        "elapsed_sec": round(time.time() - t0, 1),
        "cold_acc_pct": round(100.0 * len(right_fids) / len(all_fids), 2),
        "classroom_src_recovery_pct": {k: round(100.0 * v[0] / v[1], 2) for k, v in src_rec.items()},
        "hmw_counts": hmw_counts,
        "all_families": summarize_subset(all_fids, "all_families"),
        "cold_wrong_only": summarize_subset(wrong_fids, "cold_wrong_only"),
        "cold_right_only": summarize_subset(right_fids, "cold_right_only"),
    }
    (out_dir / f"summary_2x2_{student_name}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE {student_name}] Elapsed {res['elapsed_sec']}s", flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-32b", required=True)
    ap.add_argument("--student-models", required=True, help="comma-separated name=path pairs")
    ap.add_argument("--math500", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--n-families", type=int, default=80)
    ap.add_argument("--stage", choices=["all", "1", "2", "3", "4"], default="all")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    students = []
    for tok in args.student_models.split(","):
        k, v = tok.split("=", 1)
        students.append((k.strip(), v.strip()))

    if args.stage in ("all", "1"):
        families = stage1_build_families(args.model_32b, Path(args.math500), out_dir, args.n_families)
        if args.stage == "1":
            return
    else:
        families = json.loads((out_dir / "families_verified.json").read_text(encoding="utf-8"))

    if args.stage in ("all", "2"):
        cold_by_student = {}
        for sname, spath in students:
            cold_by_student[sname] = stage2_cold_attempts(spath, sname, families, out_dir)
        if args.stage == "2":
            return
    else:
        cold_by_student = {sname: json.loads((out_dir / f"cold_{sname}.json").read_text(encoding="utf-8"))
                           for sname, _ in students}

    if args.stage in ("all", "3"):
        tutors = stage3_generate_tutors(args.model_32b, families, cold_by_student, out_dir)
        if args.stage == "3":
            return
    else:
        tutors = json.loads((out_dir / "tutors_2x2.json").read_text(encoding="utf-8"))

    all_res = {}
    for sname, spath in students:
        all_res[sname] = stage4_classroom_and_transfer(spath, sname, families, cold_by_student[sname], tutors[sname], out_dir)

    print("=== FINAL 2x2 HEADLINE ===", flush=True)
    for sname, r in all_res.items():
        print(f"\nStudent: {sname} (cold_acc={r['cold_acc_pct']}%)")
        for subk in ("all_families", "cold_wrong_only"):
            sub = r[subk]
            reg = sub["regimes"]["closed_800"]
            print(f"  [{subk} N={sub['n_families']}] closed_800 acc:", reg["arm_acc_pct"])
            for ck in ("Corr_Active_minus_Corr_Full", "Corr_Active_minus_Flaw_Active", "Corr_Active_minus_R", "Corr_Meta_minus_R", "Corr_Full_minus_R", "R_minus_X"):
                c = reg["contrasts"][ck]
                print(f"    {ck:30s}: {c['diff_pp']:+6.2f} pp {c['ci95_pp']} {'*' if c['excludes_zero'] else ''}")


if __name__ == "__main__":
    main()
