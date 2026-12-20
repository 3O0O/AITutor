#!/usr/bin/env python3
"""
Part A: True-Struggle (0/5 Cold-Wrong) 2x2 Causal Decomposition of AI Tutoring Transfer.

Fixes the 90-92.5% ceiling confound of our L2-4 Qwen run:
  - Source pool: ALL clean numeric MATH-500 Levels 3, 4, 5 (~240 problems).
  - Student models (2-NPU parallel): Llama-3.1-8B-Instruct & Qwen2.5-1.5B-Instruct.
  - Stage 1 (Cold 5-draw screening): Run 5 independent cold samples per problem (temp=0.6, max_tokens=1600).
    Select strictly 0/5 cold-wrong problems (true conceptual blind spots, not sampling slips!).
  - Stage 2 (Qwen3-32B TP=2): Generate isomorphic transfer variants beta_i + independent blind verification.
  - Stage 3 (Qwen3-32B TP=2): Generate 2x2 tutor interventions (Corr_Full, Corr_Active, Flaw_Active, Corr_Meta)
    tailored to each student's actual 0/5 failed attempt.
  - Stage 4 (2-NPU parallel): 1-turn classroom + hidden-tutor transfer exam on beta_i at max_tokens=1600
    (primary = nat_1600 zero-truncation; secondary = closed_800 truncation diagnostic), 2 sessions x 6 draws = 12 draws.
"""

import argparse
import hashlib
import json
import os
import random
import re
import time
from fractions import Fraction
from pathlib import Path


def parse_clean_fraction(ans: str):
    if not ans:
        return None
    s = ans.strip().replace(",", "").replace("$", "").replace(" ", "")
    s = re.sub(r"\\(?:text|mathrm|mathbf)\{[^}]*\}", "", s)
    s = s.replace("\\left", "").replace("\\right", "")
    m = re.fullmatch(r"([+-]?)\\d?frac\{([+-]?\d+)\}\{([+-]?\d+)\}", s)
    if m:
        sign = -1 if m.group(1) == "-" else 1
        num, den = int(m.group(2)), int(m.group(3))
        if den == 0:
            return None
        return Fraction(sign * num, den)
    if re.fullmatch(r"[+-]?\d+(?:/\d+)?", s):
        try:
            return Fraction(s)
        except Exception:
            return None
    if re.fullmatch(r"[+-]?\d+\.\d+", s):
        try:
            return Fraction(s)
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
    m = re.search(r"(?:final answer|answer)\s*(?:is|:|=)\s*\$?([+-]?(?:\\d?frac\{[+-]?\d+\}\{[+-]?\d+\}|\d+(?:/\d+|\.\d+)?))\$?", text, re.I)
    if m:
        return m.group(1).strip()
    return None


def grade_hmw(text: str, gold_frac: Fraction):
    raw = extract_boxed(text)
    if raw is None:
        return "M"
    f = parse_clean_fraction(raw)
    if f is None:
        return "W"
    return "H" if f == gold_frac else "W"


def render_chat(tok, messages):
    try:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def paired_family_bootstrap(fam_scores_a: list, fam_scores_b: list, n_boot: int = 2000, seed: int = 20261219):
    rng = random.Random(seed)
    n = len(fam_scores_a)
    if n == 0:
        return {"diff_pp": 0.0, "ci95_pp": [0.0, 0.0], "excludes_zero": False}
    diffs = [100.0 * (a - b) for a, b in zip(fam_scores_a, fam_scores_b)]
    pt = sum(diffs) / n
    bs = []
    for _ in range(n_boot):
        bs.append(sum(diffs[rng.randrange(n)] for _ in range(n)) / n)
    bs.sort()
    lo, hi = bs[int(0.025 * n_boot)], bs[int(0.975 * n_boot)]
    return {"diff_pp": round(pt, 3), "ci95_pp": [round(lo, 3), round(hi, 3)], "excludes_zero": bool(lo > 0 or hi < 0)}


def load_hard_math500(math500_path: Path):
    rows = []
    with open(math500_path, encoding="utf-8") as f:
        for idx, line in enumerate(f):
            o = json.loads(line)
            if o.get("level") not in (3, 4, 5):
                continue
            prob = o.get("problem", "")
            if "[asy]" in prob or "\\begin{tikzpicture}" in prob or len(prob) > 900:
                continue
            fr = parse_clean_fraction(str(o.get("answer", "")))
            if fr is None:
                continue
            rows.append({
                "src_idx": idx,
                "family_id": f"M5H_{idx:03d}",
                "subject": o.get("subject", ""),
                "level": o.get("level", 0),
                "problem": prob.strip(),
                "solution": o.get("solution", "").strip(),
                "answer_str": str(o.get("answer", "")).strip(),
                "answer_frac": f"{fr.numerator}/{fr.denominator}",
            })
    # Prioritize harder levels first (5 -> 4 -> 3) deterministically
    rows.sort(key=lambda r: (-r["level"], hashlib.sha256(f"partA|{r['family_id']}".encode()).hexdigest()))
    return rows


def stage1_screen_student(student_model: str, student_name: str, math500_path: Path, out_dir: Path, target_n: int = 60):
    screen_file = out_dir / f"screen_{student_name}.json"
    if screen_file.exists():
        print(f"[STAGE 1 {student_name}] Loaded cached {screen_file}", flush=True)
        return json.loads(screen_file.read_text(encoding="utf-8"))

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    pool = load_hard_math500(math500_path)
    print(f"[STAGE 1 {student_name}] Loaded {len(pool)} clean numeric MATH-500 (L3-5) candidates.", flush=True)

    tok = AutoTokenizer.from_pretrained(student_model, trust_remote_code=False)
    llm = LLM(
        model=student_model, tensor_parallel_size=1, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    prompts = []
    for r in pool:
        msgs = [
            {"role": "system", "content": "You are a student solving a math problem. Show your work step by step and put your final answer inside \\boxed{}."},
            {"role": "user", "content": r["problem"]},
        ]
        prompts.append(render_chat(tok, msgs))

    sp = SamplingParams(temperature=0.6, top_p=0.95, max_tokens=1600, n=5, seed=20261219)
    outs = llm.generate(prompts, sp, use_tqdm=False)

    records = []
    hist = {k: 0 for k in range(6)}
    for r, o in zip(pool, outs):
        gf = Fraction(r["answer_frac"])
        grades = [grade_hmw(c.text.strip(), gf) for c in o.outputs]
        hits = sum(1 for g in grades if g == "H")
        hist[hits] += 1
        # Pick the first WRONG ('W') attempt if available, else first non-H attempt
        fail_txt = None
        fail_grade = None
        for c, g in zip(o.outputs, grades):
            if g == "W":
                fail_txt = c.text.strip()[:2200]
                fail_grade = g
                break
        if fail_txt is None:
            for c, g in zip(o.outputs, grades):
                if g != "H":
                    fail_txt = c.text.strip()[:2200]
                    fail_grade = g
                    break
        records.append({
            **r,
            "cold_hits_of_5": hits,
            "cold_grades": grades,
            "fail_text": fail_txt or o.outputs[0].text.strip()[:2200],
            "fail_grade": fail_grade or grades[0],
        })

    # Prefer strictly 0/5 with explicit W (not pure truncation M), then 0/5 M, then 1/5
    selected = sorted(
        [x for x in records if x["cold_hits_of_5"] <= 1],
        key=lambda x: (x["cold_hits_of_5"], 0 if x["fail_grade"] == "W" else 1, -x["level"], x["family_id"]),
    )[: max(target_n + 35, 95)]  # keep buffer for Stage 2 blind-verification attrition!

    out_obj = {
        "student": student_name,
        "pool_size": len(pool),
        "cold_hits_histogram": hist,
        "selected_candidates": selected,
        "elapsed_sec": round(time.time() - t0, 1),
    }
    screen_file.write_text(json.dumps(out_obj, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[STAGE 1 {student_name}] Cold pass@5 histogram: {hist}; saved {len(selected)} struggle candidates ({time.time()-t0:.1f}s)", flush=True)
    del llm
    return out_obj


def stage2_build_variants(model_32b: str, student_names: list, out_dir: Path, target_n: int = 60):
    var_file = out_dir / "variants_verified.json"
    if var_file.exists():
        print(f"[STAGE 2] Loaded cached {var_file}", flush=True)
        return json.loads(var_file.read_text(encoding="utf-8"))

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    union_map = {}
    for sn in student_names:
        sc = json.loads((out_dir / f"screen_{sn}.json").read_text(encoding="utf-8"))
        for r in sc["selected_candidates"]:
            union_map.setdefault(r["family_id"], r)

    pool = list(union_map.values())
    print(f"[STAGE 2] Union of struggle candidates across {student_names}: {len(pool)} unique problems.", flush=True)

    tok = AutoTokenizer.from_pretrained(model_32b, trust_remote_code=False)
    llm = LLM(
        model=model_32b, tensor_parallel_size=2, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    gen_prompts = []
    for r in pool:
        msgs = [
            {"role": "system", "content": "You are a mathematics curriculum designer creating isomorphic transfer exam problems. Output strictly valid JSON only."},
            {"role": "user", "content": (
                "Create ONE isomorphic transfer variant (beta) of the following math problem.\n"
                "Rules:\n"
                "1. Preserve the exact underlying mathematical concept and solution method.\n"
                "2. Change the surface numbers, names, and scenario so the final numeric answer is DIFFERENT from the original.\n"
                "3. Make sure the problem is 100% self-contained, unambiguous, and has a single exact integer or simplified fraction answer.\n"
                '4. Output STRICT JSON with keys: "beta_problem", "beta_solution", "beta_answer" (plain number or fraction like "17" or "3/4").\n\n'
                f"Original Problem:\n{r['problem']}\n\nOriginal Solution:\n{r['solution']}\nOriginal Answer: {r['answer_str']}"
            )},
        ]
        gen_prompts.append(render_chat(tok, msgs))

    outs = llm.generate(gen_prompts, SamplingParams(temperature=0.2, top_p=0.9, max_tokens=768, seed=20261219), use_tqdm=False)

    parsed = []
    for r, o in zip(pool, outs):
        txt = o.outputs[0].text.strip()
        m = re.search(r"\{.*\}", txt, re.S)
        if not m:
            continue
        try:
            js = json.loads(m.group(0))
        except Exception:
            continue
        bp = str(js.get("beta_problem", "")).strip()
        bs = str(js.get("beta_solution", "")).strip()
        ba = str(js.get("beta_answer", "")).strip()
        bf = parse_clean_fraction(ba)
        if not bp or bf is None or bf == Fraction(r["answer_frac"]):
            continue
        parsed.append((r, bp, bs, ba, bf))

    print(f"[STAGE 2] Parsed {len(parsed)}/{len(pool)} variants; running independent blind verification...", flush=True)
    ver_prompts = []
    for _, bp, _, _, _ in parsed:
        msgs = [
            {"role": "system", "content": "You are an expert mathematician. Solve the problem step by step and put your exact final answer inside \\boxed{}."},
            {"role": "user", "content": bp},
        ]
        ver_prompts.append(render_chat(tok, msgs))

    vouts = llm.generate(ver_prompts, SamplingParams(temperature=0.0, max_tokens=1536, seed=20261219), use_tqdm=False)

    verified = {}
    for (r, bp, bs, ba, bf), vo in zip(parsed, vouts):
        if grade_hmw(vo.outputs[0].text.strip(), bf) == "H":
            verified[r["family_id"]] = {
                "family_id": r["family_id"],
                "level": r["level"],
                "subject": r["subject"],
                "problem": r["problem"],
                "solution": r["solution"],
                "answer_str": r["answer_str"],
                "answer_frac": r["answer_frac"],
                "beta_problem": bp,
                "beta_solution": bs,
                "beta_answer_str": ba,
                "beta_answer_frac": f"{bf.numerator}/{bf.denominator}",
            }

    print(f"[STAGE 2] Blind-verified {len(verified)}/{len(parsed)} transfer variants ({time.time()-t0:.1f}s).", flush=True)
    var_file.write_text(json.dumps(verified, indent=2, ensure_ascii=False), encoding="utf-8")
    del llm
    return verified


def stage3_generate_tutors(model_32b: str, student_names: list, out_dir: Path, target_n: int = 60):
    tutor_file = out_dir / "tutors_partA.json"
    if tutor_file.exists():
        print(f"[STAGE 3] Loaded cached {tutor_file}", flush=True)
        return json.loads(tutor_file.read_text(encoding="utf-8"))

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    verified = json.loads((out_dir / "variants_verified.json").read_text(encoding="utf-8"))
    selected_by_student = {}
    for sn in student_names:
        sc = json.loads((out_dir / f"screen_{sn}.json").read_text(encoding="utf-8"))
        fams = []
        for r in sc["selected_candidates"]:
            if r["family_id"] in verified:
                fams.append({
                    **verified[r["family_id"]],
                    "cold_hits_of_5": r["cold_hits_of_5"],
                    "fail_text": r["fail_text"],
                    "fail_grade": r["fail_grade"],
                })
                if len(fams) >= target_n:
                    break
        n0 = sum(1 for x in fams if x["cold_hits_of_5"] == 0)
        print(f"[STAGE 3] Student {sn}: {len(fams)} verified struggle families (strictly 0/5: {n0})", flush=True)
        selected_by_student[sn] = fams

    tok = AutoTokenizer.from_pretrained(model_32b, trust_remote_code=False)
    llm = LLM(
        model=model_32b, tensor_parallel_size=2, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    ARMS = ["Corr_Full", "Corr_Active", "Flaw_Active", "Corr_Meta"]
    tasks, prompts = [], []
    for sn, fams in selected_by_student.items():
        for f in fams:
            fid = f["family_id"]
            stu_txt = f["fail_text"]
            for arm in ARMS:
                if arm == "Corr_Full":
                    sys_p = "You are a mathematics tutor giving a complete, mathematically rigorous worked solution."
                    usr_p = (
                        f"Problem:\n{f['problem']}\n\nReference Solution (exact answer: {f['answer_str']}):\n{f['solution']}\n\n"
                        f"Student's Incorrect Attempt:\n{stu_txt}\n\n"
                        "Give a clear, complete, 100% mathematically correct step-by-step worked solution to the problem, "
                        "including the final exact answer, in 4-6 concise sentences."
                    )
                elif arm == "Corr_Active":
                    sys_p = "You are an expert Socratic mathematics tutor. Be 100% mathematically accurate and NEVER reveal the final answer."
                    usr_p = (
                        f"Problem:\n{f['problem']}\n\nReference Solution (for your private verification ONLY, exact answer: {f['answer_str']}):\n{f['solution']}\n\n"
                        f"Student's Incorrect Attempt:\n{stu_txt}\n\n"
                        "Write a concise 2-4 sentence tutoring reply:\n"
                        "1. Accurately pinpoint the earliest flawed step or missing key relationship in the student's work.\n"
                        "2. Give one mathematically sound hint or guiding question pointing to the right mathematical relationship.\n"
                        f"STRICT CONSTRAINT: Do NOT state the final answer ({f['answer_str']}) or compute the final numerical step. Make the student solve it."
                    )
                elif arm == "Flaw_Active":
                    sys_p = "You are simulating a realistic imperfect AI tutor for a controlled pedagogy ablation study."
                    usr_p = (
                        f"Problem:\n{f['problem']}\n\nReference Solution (exact answer: {f['answer_str']}):\n{f['solution']}\n\n"
                        f"Student's Incorrect Attempt:\n{stu_txt}\n\n"
                        "Write a concise 2-4 sentence Socratic-style tutoring reply that sounds encouraging and asks a guiding question "
                        f"without revealing the correct answer ({f['answer_str']}), BUT intentionally contains ONE clear mathematical error: "
                        "either falsely endorsing the student's flawed step as valid, or nudging them with a wrong algebraic/arithmetic relation (e.g., sign flip or wrong factor)."
                    )
                elif arm == "Corr_Meta":
                    sys_p = "You are an expert Socratic mathematics tutor focusing on metacognitive rule transfer. Never reveal the final answer."
                    usr_p = (
                        f"Problem:\n{f['problem']}\n\nReference Solution (for your private verification ONLY, exact answer: {f['answer_str']}):\n{f['solution']}\n\n"
                        f"Student's Incorrect Attempt:\n{stu_txt}\n\n"
                        "Write a concise 3-4 sentence tutoring reply:\n"
                        "1. Name the exact mathematical misconception or missing theorem/invariant in the student's attempt.\n"
                        "2. Ask the student to FIRST state the general rule/invariant in one sentence, and THEN apply it to re-solve the problem.\n"
                        f"STRICT CONSTRAINT: Do NOT state the final answer ({f['answer_str']}) or perform the final arithmetic."
                    )
                tasks.append((sn, fid, arm, f["answer_str"]))
                prompts.append(render_chat(tok, [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}]))

    outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=256, seed=20261219), use_tqdm=False)
    tutors = {sn: {} for sn in student_names}
    leak_stats = {arm: [0, 0] for arm in ARMS}
    for (sn, fid, arm, ans_str), o in zip(tasks, outs):
        txt = o.outputs[0].text.strip()
        tutors[sn].setdefault(fid, {})[arm] = txt
        leak_stats[arm][1] += 1
        if ans_str and len(ans_str) >= 2 and re.search(rf"(?<![\d.]){re.escape(ans_str)}(?![\d.])", txt):
            leak_stats[arm][0] += 1

    payload = {"selected_by_student": selected_by_student, "tutors": tutors, "leak_stats": leak_stats}
    tutor_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[STAGE 3] Done ({time.time()-t0:.1f}s). Exact answer appearance counts:", leak_stats, flush=True)
    del llm
    return payload


def stage4_eval_student(student_model: str, student_name: str, out_dir: Path):
    sum_file = out_dir / f"summary_partA_{student_name}.json"
    if sum_file.exists():
        print(f"[STAGE 4 {student_name}] Loaded cached {sum_file}", flush=True)
        return json.loads(sum_file.read_text(encoding="utf-8"))

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    payload = json.loads((out_dir / "tutors_partA.json").read_text(encoding="utf-8"))
    families = payload["selected_by_student"][student_name]
    tutor_map = payload["tutors"][student_name]

    tok = AutoTokenizer.from_pretrained(student_model, trust_remote_code=False)
    llm = LLM(
        model=student_model, tensor_parallel_size=1, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    R_TEXT = (
        "Your previous attempt has an error. Please carefully re-read the original problem, "
        "check every assumption and step, fix the mistake, and put your updated final answer in \\boxed{}."
    )
    INTERACTIVE_ARMS = ["R", "Corr_Full", "Corr_Active", "Flaw_Active", "Corr_Meta"]
    ALL_ARMS = ["X"] + INTERACTIVE_ARMS
    N_SESS = 2
    DRAWS_PER_SESS = 6  # 2 x 6 = 12 draws per family per arm

    # 4a. Classroom revision turn
    c1_meta, c1_prompts = [], []
    for f in families:
        fid = f["family_id"]
        for arm in INTERACTIVE_ARMS:
            t_msg = R_TEXT if arm == "R" else tutor_map[fid][arm]
            msgs = [
                {"role": "system", "content": "You are a student learning mathematics. Use the feedback to carefully rethink and solve the problem. Put your updated final answer in \\boxed{}."},
                {"role": "user", "content": f["problem"]},
                {"role": "assistant", "content": f["fail_text"]},
                {"role": "user", "content": t_msg},
            ]
            p_str = render_chat(tok, msgs)
            for sess in range(N_SESS):
                c1_meta.append((fid, arm, sess))
                c1_prompts.append(p_str)

    c1_outputs = {}
    for sess in range(N_SESS):
        idxs = [i for i, m in enumerate(c1_meta) if m[2] == sess]
        sub_p = [c1_prompts[i] for i in idxs]
        outs = llm.generate(sub_p, SamplingParams(temperature=0.6, top_p=0.95, max_tokens=768, seed=20261219 + 101 * sess), use_tqdm=False)
        for i, o in zip(idxs, outs):
            fid, arm, _ = c1_meta[i]
            c1_outputs[(fid, arm, sess)] = o.outputs[0].text.strip()

    src_rec = {arm: [0, 0] for arm in INTERACTIVE_ARMS}
    for f in families:
        fid = f["family_id"]
        gf = Fraction(f["answer_frac"])
        for arm in INTERACTIVE_ARMS:
            for sess in range(N_SESS):
                g = grade_hmw(c1_outputs[(fid, arm, sess)], gf)
                src_rec[arm][0] += int(g == "H")
                src_rec[arm][1] += 1
    print(f"[CLASS {student_name}] Source-problem recovery (from 0/5 cold-wrong!): "
          + str({k: f"{100*v[0]/v[1]:.1f}%" for k, v in src_rec.items()}), flush=True)

    # 4b. Independent Transfer Exam on unseen beta_i (HIDE TUTOR TEXT strictly!)
    exam_meta, exam_prompts = [], []
    for f in families:
        fid = f["family_id"]
        msgs_x = [
            {"role": "system", "content": "You are a student solving a math problem. Show your work step by step and put your final answer inside \\boxed{}."},
            {"role": "user", "content": f["beta_problem"]},
        ]
        px = render_chat(tok, msgs_x)
        for sess in range(N_SESS):
            for dr in range(DRAWS_PER_SESS):
                exam_meta.append((fid, "X", sess, dr))
                exam_prompts.append(px)
        for arm in INTERACTIVE_ARMS:
            for sess in range(N_SESS):
                rev = c1_outputs[(fid, arm, sess)][:2200]
                msgs_t = [
                    {"role": "system", "content": "You are a student solving a new math problem. Show your work step by step and put your final answer inside \\boxed{}."},
                    {"role": "user", "content": f"Practice problem you just solved:\n{f['problem']}"},
                    {"role": "assistant", "content": rev},
                    {"role": "user", "content": f"Now solve this NEW test problem independently:\n{f['beta_problem']}"},
                ]
                pt = render_chat(tok, msgs_t)
                for dr in range(DRAWS_PER_SESS):
                    exam_meta.append((fid, arm, sess, dr))
                    exam_prompts.append(pt)

    print(f"[EXAM {student_name}] Running {len(exam_prompts)} transfer draws (max_tokens=1600)...", flush=True)
    draw_texts = [None] * len(exam_prompts)
    draw_toklens = [0] * len(exam_prompts)
    for dr in range(DRAWS_PER_SESS):
        idxs = [i for i, m in enumerate(exam_meta) if m[3] == dr]
        sub_p = [exam_prompts[i] for i in idxs]
        outs = llm.generate(sub_p, SamplingParams(temperature=0.6, top_p=0.95, max_tokens=1600, seed=20261219 + 1009 * dr), use_tqdm=False)
        for i, o in zip(idxs, outs):
            draw_texts[i] = o.outputs[0].text.strip()
            draw_toklens[i] = len(o.outputs[0].token_ids)

    # Secondary diagnostic: 800-token prefix + forced closure
    fam_by_id = {f["family_id"]: f for f in families}
    nat1600_g, nat800_g, closed800_g = [], [], []
    trunc_idxs, trunc_prompts = [], []
    for i, (fid, arm, sess, dr) in enumerate(exam_meta):
        bf = Fraction(fam_by_id[fid]["beta_answer_frac"])
        txt = draw_texts[i]
        nat1600_g.append(grade_hmw(txt, bf))
        tids = tok.encode(txt, add_special_tokens=False)
        if len(tids) <= 800:
            g8 = grade_hmw(txt, bf)
            nat800_g.append(g8)
            closed800_g.append(g8)
        else:
            p800 = tok.decode(tids[:800], skip_special_tokens=True)
            g8 = grade_hmw(p800, bf)
            nat800_g.append(g8)
            if g8 != "M":
                closed800_g.append(g8)
            else:
                closed800_g.append(None)
                trunc_idxs.append(i)
                trunc_prompts.append(exam_prompts[i] + p800 + "\n\nTherefore, the final answer is \\boxed{")

    if trunc_prompts:
        print(f"[EXAM {student_name}] Applying forced-closure-800 to {len(trunc_prompts)}/{len(exam_prompts)} truncated draws...", flush=True)
        couts = llm.generate(trunc_prompts, SamplingParams(temperature=0.0, max_tokens=32, stop=["}", "\n"]), use_tqdm=False)
        for idx_pos, co in zip(trunc_idxs, couts):
            fid = exam_meta[idx_pos][0]
            bf = Fraction(fam_by_id[fid]["beta_answer_frac"])
            f_ans = parse_clean_fraction(co.outputs[0].text.strip())
            closed800_g[idx_pos] = "H" if (f_ans is not None and f_ans == bf) else "W"

    def aggregate(subset_fids, subset_name):
        sub_set = set(subset_fids)
        res = {"subset": subset_name, "n_families": len(sub_set), "regimes": {}}
        for rname, glist in [("nat_1600", nat1600_g), ("nat_800", nat800_g), ("closed_800", closed800_g)]:
            per_fam = {arm: {fid: [] for fid in subset_fids} for arm in ALL_ARMS}
            hmw = {arm: {"H": 0, "M": 0, "W": 0} for arm in ALL_ARMS}
            for (fid, arm, sess, dr), g in zip(exam_meta, glist):
                if fid in sub_set:
                    per_fam[arm][fid].append(1.0 if g == "H" else 0.0)
                    hmw[arm][g] += 1
            fam_means = {arm: [sum(per_fam[arm][fid]) / len(per_fam[arm][fid]) for fid in subset_fids] for arm in ALL_ARMS}
            arm_acc = {arm: round(100.0 * sum(fam_means[arm]) / max(1, len(subset_fids)), 3) for arm in ALL_ARMS}
            pairs = [
                ("Corr_Active", "Corr_Full"),
                ("Corr_Active", "Flaw_Active"),
                ("Corr_Active", "R"),
                ("Corr_Active", "X"),
                ("Corr_Meta", "Corr_Active"),
                ("Corr_Meta", "Corr_Full"),
                ("Corr_Meta", "Flaw_Active"),
                ("Corr_Meta", "R"),
                ("Corr_Meta", "X"),
                ("Corr_Full", "R"),
                ("Corr_Full", "X"),
                ("Flaw_Active", "X"),
                ("R", "X"),
            ]
            contrasts = {f"{a}_minus_{b}": paired_family_bootstrap(fam_means[a], fam_means[b]) for a, b in pairs}
            res["regimes"][rname] = {"arm_acc_pct": arm_acc, "hmw_counts": hmw, "contrasts": contrasts}
        return res

    all_fids = [f["family_id"] for f in families]
    zero_fids = [f["family_id"] for f in families if f["cold_hits_of_5"] == 0]
    summary = {
        "student": student_name,
        "elapsed_sec": round(time.time() - t0, 1),
        "n_families": len(all_fids),
        "n_strict_0_of_5": len(zero_fids),
        "classroom_src_recovery_pct": {k: round(100.0 * v[0] / max(1, v[1]), 2) for k, v in src_rec.items()},
        "all_struggle": aggregate(all_fids, "all_struggle"),
        "strict_0_of_5": aggregate(zero_fids, "strict_0_of_5"),
    }
    sum_file.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE PART A {student_name}] Elapsed {time.time()-t0:.1f}s | strict 0/5={len(zero_fids)}/{len(all_fids)}", flush=True)
    for rname in ("nat_1600", "closed_800"):
        rr = summary["strict_0_of_5"]["regimes"][rname]
        print(f"  [{student_name} 0/5 {rname}] acc: {rr['arm_acc_pct']}", flush=True)
        for ck in ("Corr_Active_minus_X", "Corr_Meta_minus_X", "Corr_Full_minus_X", "Corr_Active_minus_Corr_Full", "Corr_Active_minus_Flaw_Active", "Corr_Meta_minus_Corr_Full"):
            c = rr["contrasts"][ck]
            print(f"    {ck:30s}: {c['diff_pp']:+6.2f} pp {c['ci95_pp']} {'*' if c['excludes_zero'] else ''}", flush=True)
    del llm
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", type=int, required=True, choices=[1, 2, 3, 4])
    ap.add_argument("--model-32b", default="")
    ap.add_argument("--student-model", default="")
    ap.add_argument("--student-name", default="")
    ap.add_argument("--student-names", default="llama31_8b,qwen25_1p5b")
    ap.add_argument("--math500", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--target-n", type=int, default=60)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    snames = [s.strip() for s in args.student_names.split(",") if s.strip()]

    if args.stage == 1:
        stage1_screen_student(args.student_model, args.student_name, Path(args.math500), out_dir, args.target_n)
    elif args.stage == 2:
        stage2_build_variants(args.model_32b, snames, out_dir, args.target_n)
    elif args.stage == 3:
        stage3_generate_tutors(args.model_32b, snames, out_dir, args.target_n)
    elif args.stage == 4:
        stage4_eval_student(args.student_model, args.student_name, out_dir)


if __name__ == "__main__":
    main()
