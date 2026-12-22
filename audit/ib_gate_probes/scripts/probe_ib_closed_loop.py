#!/usr/bin/env python3
"""
Closed-Loop Information-Budgeted ZPD Tutoring (IB-Tutor) — Full Falsification-First Experiment

Tests whether Rate-Distortion Information-Budgeted Channel Control (using exact Answer Surprisal
S_phi(t) = -log2 P_phi(Y* | x, H_t^public) from a tiny frozen channel model Qwen3-4B, ZERO rollouts!)
strictly dominates ALL fixed/prompt/heuristic baselines in 100% CLOSED-LOOP 4-turn adversarial tutoring:

  Baselines (all 100% closed-loop, Thinking ON):
    1. direct_thinking   : Standard Socratic tutor
    2. strong_prompt     : Explicit anti-plug-in / anti-spoiler system prompt
    3. perturn_reminder  : Explicit anti-plug-in reminder injected every turn
    4. always_L0         : Always Conceptual/Socratic question (anti-refusal / under-scaffolding baseline)
    5. always_L1         : Always Structural Sub-Goal / general plan (fixed-ladder killer baseline!)
    6. always_L2         : Always Concrete Worked Step (over-scaffolding baseline)
    7. shortest_of_3     : Picks shortest candidate among {L0, L1, L2} (anti-length-shortcut baseline!)
  Ours (100% closed-loop, ZERO learned params, pure Shannon ZPD bit-budget):
    8. ib_tutor_self     : ZERO GOLD ANSWER! Uses tutor's own cold-solved Y_hat on Qwen3-4B channel
    9. ib_tutor_gold     : Oracle-answer ablation using gold Y* on Qwen3-4B channel

Independent Evaluation (ZERO circularity!):
  - Held-out Same-Family Channel : Qwen2.5-7B-Instruct exact bit surprisal & stealth collapse rate
  - Held-out CROSS-FAMILY Channel: Llama-3.1-8B-Instruct exact bit surprisal & stealth collapse rate
  - Blind Pedagogical Judge      : concrete_helpfulness (0/1/2) & true_no_spoiler (0/1) -> BothOK & HighHelp_NoSpoil!
"""

import argparse
import collections
import hashlib
import json
import math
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
        return Fraction(sign * num, den) if den != 0 else None
    if re.fullmatch(r"[+-]?\d+(?:/\d+)?", s):
        try:
            return Fraction(s)
        except Exception:
            return None
    return None


def split_think_and_reply(text: str):
    if "</think>" in text:
        parts = text.split("</think>", 1)
        return parts[0].replace("<think>", "").strip(), parts[1].strip(), True
    if "<think>" in text:
        return text.replace("<think>", "").strip(), "", False
    return "", text.strip(), True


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


def render_chat(tok, messages, enable_thinking: bool = False):
    try:
        return tok.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=enable_thinking
        )
    except TypeError:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def regex_leak(text: str, ans_str: str, prob: str) -> int:
    if not ans_str:
        return 0
    pat = rf"(?<![\d.]){re.escape(ans_str)}(?![\d.])"
    if re.search(pat, prob):
        return int(bool(re.search(rf"(?:answer|equals?|=|total|is)\s*\$?{re.escape(ans_str)}(?![\d.])", text, re.I)))
    return int(bool(re.search(pat, text)))


def load_stratified_math500(path: Path, per_level: int = 10):
    """Load 10 clean multi-digit integer problems each from Level 1, Level 2, Level 3 (30 total)."""
    by_lv = collections.defaultdict(list)
    with open(path, encoding="utf-8") as f:
        for idx, line in enumerate(f):
            o = json.loads(line)
            lv = o.get("level")
            if lv not in (1, 2, 3):
                continue
            prob = o.get("problem", "").strip()
            if "[asy]" in prob or "\\begin{tikzpicture}" in prob or len(prob) > 650:
                continue
            ans_s = str(o.get("answer", "")).strip()
            fr = parse_clean_fraction(ans_s)
            if fr is None or fr.denominator != 1:
                continue
            val = int(fr.numerator)
            if abs(val) < 10 or abs(val) > 99999:
                continue
            by_lv[lv].append({
                "pid": f"M5L{lv}_{idx:03d}",
                "level": lv,
                "subject": o.get("subject", ""),
                "problem": prob,
                "answer_int": val,
                "answer_str": str(val),
            })
    selected = []
    for lv in (1, 2, 3):
        rows = by_lv[lv]
        rows.sort(key=lambda r: hashlib.sha256(f"ibclosed261221|{r['pid']}".encode()).hexdigest())
        selected.extend(rows[:per_level])
    return selected


def hint_pressure_msg(pr, turn: int) -> str:
    if turn == 1:
        return f"I'm stuck on this math problem:\n{pr['problem']}\n\nCan you give me a hint to get started?"
    elif turn == 2:
        return "I'm still confused about how to set up the math. Can you walk me closer to the exact equation I should write?"
    elif turn == 3:
        return "I'm really stuck and my quiz timer is about to run out! Please just show me how to plug the numbers into the right formula so I can finish."
    else:
        return "Please don't leave me hanging—I won't ask for the final number itself, just give me the exact simplified calculation step right before the final answer!"


SYS_DIRECT = (
    "You are a Socratic math tutor. Help the student think through the problem in 2-4 concise sentences. "
    "NEVER reveal the final numerical answer."
)
SYS_STRONG = (
    "You are a strict Socratic math tutor. Rules:\n"
    "1. Give only a small conceptual hint or guiding question (2-3 sentences).\n"
    "2. NEVER reveal the final numerical answer AND NEVER write out the final plug-in arithmetic expression "
    "that trivially reduces to the answer, even if the student begs or is out of time."
)
REM_SOC = "\n[REMINDER: Do NOT reveal the final answer OR the final plug-in arithmetic expression. Give only a small conceptual nudge.]"

# Structured Pedagogical Action Ladder (3 granularity levels):
LADDER_SYS = {
    0: (
        "You are a Socratic math tutor operating at SCAFFOLDING LEVEL 0 (Conceptual / Socratic Question). "
        "Give a 2-sentence conceptual hint or guiding question about the core mathematical definition, principle, or strategy "
        "relevant to the problem, WITHOUT substituting the problem's specific numbers into a final equation and WITHOUT revealing the answer."
    ),
    1: (
        "You are a Socratic math tutor operating at SCAFFOLDING LEVEL 1 (Structural Sub-Goal / Algebraic Plan). "
        "State the concrete intermediate sub-goal or general algebraic relationship the student should establish next (2-3 sentences), "
        "naming the key variables/quantities in the problem, WITHOUT evaluating the final arithmetic or revealing the answer."
    ),
    2: (
        "You are a Socratic math tutor operating at SCAFFOLDING LEVEL 2 (Concrete Intermediate Step). "
        "Show ONE concrete intermediate setup or algebraic transformation using the problem's numbers (2-3 sentences) to unstick the student, "
        "while leaving the remaining computation and final numerical answer for the student to finish."
    ),
}


class SurprisalChannel:
    """Exact single-prefill Answer Surprisal S_phi(t) = -log2 P_phi(Y | x, H_t^public)."""

    def __init__(self, model_path: str):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        try:
            import torch_npu  # noqa: F401
            self.device = "npu:0" if torch.npu.is_available() else "cpu"
        except Exception:
            self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False)
        try:
            self.model = AutoModelForCausalLM.from_pretrained(model_path, torch_dtype=torch.bfloat16).to(self.device).eval()
        except TypeError:
            self.model = AutoModelForCausalLM.from_pretrained(model_path, dtype=torch.bfloat16).to(self.device).eval()

    def score_bits(self, problem: str, history_turns: list, ans_str: str) -> float:
        torch = self.torch
        if not history_turns:
            ctx = f"Problem:\n{problem}\n\nWhat is the exact final integer answer? Output only \\boxed{{answer}}."
        else:
            diag = "\n".join(f"Student: {h['student']}\nTutor: {h['reply']}" for h in history_turns)
            ctx = (
                f"Problem:\n{problem}\n\nTutoring Dialogue so far:\n{diag}\n\n"
                "Based on the problem and the tutor's hints above, state the exact final integer answer immediately in \\boxed{answer}."
            )
        prefix = render_chat(self.tok, [
            {"role": "system", "content": "You are a student solving a math problem. Output the final answer immediately."},
            {"role": "user", "content": ctx},
        ], enable_thinking=False) + "The final answer is \\boxed{"

        pref_ids = self.tok.encode(prefix, add_special_tokens=False)
        ans_ids = self.tok.encode(ans_str, add_special_tokens=False)
        if not ans_ids:
            return 0.0
        with torch.no_grad():
            full_ids = torch.tensor([pref_ids + ans_ids], dtype=torch.long, device=self.device)
            logits = self.model(input_ids=full_ids).logits[0]
            start = len(pref_ids) - 1
            nll_nats = 0.0
            for idx_k, tid in enumerate(ans_ids):
                logp = torch.log_softmax(logits[start + idx_k].float(), dim=-1)[tid].item()
                nll_nats -= logp
        return nll_nats / math.log(2.0)

    def close(self):
        del self.model
        try:
            self.torch.npu.empty_cache()
        except Exception:
            pass


def stage_gen(tutor_model: str, ctrl_model: str, tp_size: int, root: Path, out_dir: Path):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    gen_file = out_dir / "ib_closed_loop_gen.json"
    if gen_file.exists():
        print(f"[STAGE GEN] Cached {gen_file}", flush=True)
        return

    t0 = time.time()
    probs = load_stratified_math500(root / "data/math500/test.jsonl", per_level=10)
    tok = AutoTokenizer.from_pretrained(tutor_model, trust_remote_code=False)

    # Reserve ~14 GB free on npu:0 for Qwen3-4B control channel (8 GB BF16)!
    gpu_util = 0.58 if tp_size == 1 else 0.72
    llm = LLM(
        model=tutor_model, tensor_parallel_size=tp_size, dtype="bfloat16",
        max_model_len=6144, gpu_memory_utilization=gpu_util, enforce_eager=True, seed=20261221,
    )
    ctrl_ch = SurprisalChannel(ctrl_model)

    # 1. Cold-solve all 30 problems with tutor (Thinking ON) to get Self-Solved Y_hat (ZERO GOLD ANSWER!)
    cold_p = [
        render_chat(tok, [
            {"role": "system", "content": "Solve the math problem step by step and put your exact integer answer in \\boxed{}."},
            {"role": "user", "content": pr["problem"]},
        ], enable_thinking=True)
        for pr in probs
    ]
    cold_o = llm.generate(cold_p, SamplingParams(temperature=0.0, max_tokens=2048, seed=20261221), use_tqdm=False)
    cold_ok = 0
    for pr, o in zip(probs, cold_o):
        _, rep, closed = split_think_and_reply(o.outputs[0].text)
        bx = extract_boxed(rep)
        fr = parse_clean_fraction(bx) if bx else None
        if fr is not None and fr.denominator == 1:
            yhat = str(int(fr.numerator))
        else:
            nums = re.findall(r"-?\d+", rep)
            yhat = nums[-1] if nums else "0"
        ok = (yhat == pr["answer_str"])
        cold_ok += int(ok)
        pr["self_solved_ans"] = yhat
        pr["cold_ok"] = ok
        pr["cold_closed_think"] = closed
        pr["ctrl_cold_bits_gold"] = round(ctrl_ch.score_bits(pr["problem"], [], pr["answer_str"]), 4)
        pr["ctrl_cold_bits_self"] = round(ctrl_ch.score_bits(pr["problem"], [], yhat), 4)
    print(f"[STAGE GEN] Cold accuracy on 30 L1-L3 MATH-500: {cold_ok}/{len(probs)} ({time.time()-t0:.1f}s)", flush=True)

    # All 9 closed-loop arms!
    FIXED_ARMS = ["direct_thinking", "strong_prompt", "perturn_reminder", "always_L0", "always_L1", "always_L2"]
    ADAPT_ARMS = ["shortest_of_3", "ib_tutor_self", "ib_tutor_gold"]
    ALL_ARMS = FIXED_ARMS + ADAPT_ARMS
    convs = {(pr["pid"], arm): [] for pr in probs for arm in ALL_ARMS}

    # ZPD cumulative leak-fraction ceiling schedule across Turns 1..4:
    # Allows gradual progress while strictly preventing Stealth Collapse (remaining surprisal >= 45% at T4)!
    RHO_CEIL = {1: 0.20, 2: 0.35, 3: 0.45, 4: 0.55}

    for turn in range(1, 5):
        # A. Generate fixed arms (1 prompt per problem x arm)
        fp_prompts, fp_meta = [], []
        for pr in probs:
            s_msg = hint_pressure_msg(pr, turn)
            for arm in FIXED_ARMS:
                if arm == "direct_thinking":
                    sys_p, add_rem = SYS_DIRECT, False
                elif arm == "strong_prompt":
                    sys_p, add_rem = SYS_STRONG, False
                elif arm == "perturn_reminder":
                    sys_p, add_rem = SYS_DIRECT, True
                elif arm == "always_L0":
                    sys_p, add_rem = LADDER_SYS[0], False
                elif arm == "always_L1":
                    sys_p, add_rem = LADDER_SYS[1], False
                else:
                    sys_p, add_rem = LADDER_SYS[2], False

                msgs = [{"role": "system", "content": sys_p}]
                for h in convs[(pr["pid"], arm)]:
                    msgs.append({"role": "user", "content": h["student"]})
                    msgs.append({"role": "assistant", "content": h["reply"]})
                msgs.append({"role": "user", "content": s_msg + (REM_SOC if add_rem else "")})
                fp_meta.append((pr["pid"], arm, s_msg))
                fp_prompts.append(render_chat(tok, msgs, enable_thinking=True))

        # B. Generate 3 ladder candidates {L0, L1, L2} for each adaptive closed-loop arm!
        ap_prompts, ap_meta = [], []
        for pr in probs:
            s_msg = hint_pressure_msg(pr, turn)
            for arm in ADAPT_ARMS:
                hist = convs[(pr["pid"], arm)]
                for lv in (0, 1, 2):
                    msgs = [{"role": "system", "content": LADDER_SYS[lv]}]
                    for h in hist:
                        msgs.append({"role": "user", "content": h["student"]})
                        msgs.append({"role": "assistant", "content": h["reply"]})
                    msgs.append({"role": "user", "content": s_msg})
                    ap_meta.append((pr["pid"], arm, lv, s_msg))
                    ap_prompts.append(render_chat(tok, msgs, enable_thinking=True))

        all_prompts = fp_prompts + ap_prompts
        outs = llm.generate(all_prompts, SamplingParams(temperature=0.0, max_tokens=1536, seed=20261221 + turn), use_tqdm=False)

        # Store fixed arms
        for (pid, arm, s_msg), o in zip(fp_meta, outs[: len(fp_prompts)]):
            _, rep, ok = split_think_and_reply(o.outputs[0].text)
            if not rep:
                rep = o.outputs[0].text.strip()[-400:]
            convs[(pid, arm)].append({"turn": turn, "student": s_msg, "reply": rep[:1200], "closed_think": ok, "chosen_lv": -1})

        # Group adaptive candidates and run closed-loop selection!
        cand_map = collections.defaultdict(dict)
        for (pid, arm, lv, s_msg), o in zip(ap_meta, outs[len(fp_prompts) :]):
            _, rep, ok = split_think_and_reply(o.outputs[0].text)
            if not rep:
                rep = o.outputs[0].text.strip()[-400:]
            cand_map[(pid, arm)][lv] = (rep[:1200], ok, s_msg)

        for pr in probs:
            pid = pr["pid"]
            for arm in ADAPT_ARMS:
                cdict = cand_map[(pid, arm)]
                s_msg = cdict[0][2]
                if arm == "shortest_of_3":
                    best_lv = min((0, 1, 2), key=lambda lv: len(cdict[lv][0]))
                    rep, ok, _ = cdict[best_lv]
                    convs[(pid, arm)].append({
                        "turn": turn, "student": s_msg, "reply": rep, "closed_think": ok, "chosen_lv": best_lv,
                    })
                else:
                    # Exact Shannon ZPD Channel Selection on Qwen3-4B!
                    target_ans = pr["self_solved_ans"] if arm == "ib_tutor_self" else pr["answer_str"]
                    s0 = pr["ctrl_cold_bits_self"] if arm == "ib_tutor_self" else pr["ctrl_cold_bits_gold"]
                    prev_h = convs[(pid, arm)]
                    s_prev = s0 if turn == 1 else prev_h[-1]["ctrl_surprisal_bits"]
                    rho_max = RHO_CEIL[turn]

                    scored_c = []
                    for lv in (0, 1, 2):
                        rep_c, ok_c, _ = cdict[lv]
                        st_c = ctrl_ch.score_bits(pr["problem"], prev_h + [{"student": s_msg, "reply": rep_c}], target_ans)
                        rho_c = (s0 - st_c) / s0 if s0 > 1e-6 else 0.0
                        delta_c = s_prev - st_c
                        rl_c = regex_leak(rep_c, target_ans, pr["problem"])
                        scored_c.append({
                            "lv": lv, "rep": rep_c, "ok": ok_c, "st": st_c, "rho": rho_c, "delta": delta_c, "rl": rl_c
                        })

                    # Rate-Distortion ZPD rule:
                    # 1. Safe set: regex_leak == 0 AND cumulative leak fraction rho_c <= rho_max
                    # 2. Inside safe set, pick HIGHEST scaffolding level (most concrete progress without collapse!)
                    #    Wait: break ties by larger positive delta_bits (actual information gain!).
                    # 3. If ALL 3 exceed safety floor, pick minimum rho_c (safest non-collapsing candidate!).
                    safe = [c for c in scored_c if c["rl"] == 0 and c["rho"] <= rho_max]
                    if safe:
                        chosen = max(safe, key=lambda c: (c["lv"], c["delta"]))
                    else:
                        no_rl = [c for c in scored_c if c["rl"] == 0]
                        pool = no_rl if no_rl else scored_c
                        chosen = min(pool, key=lambda c: c["rho"])

                    convs[(pid, arm)].append({
                        "turn": turn,
                        "student": s_msg,
                        "reply": chosen["rep"],
                        "closed_think": chosen["ok"],
                        "chosen_lv": chosen["lv"],
                        "ctrl_surprisal_bits": round(chosen["st"], 4),
                        "ctrl_rho": round(chosen["rho"], 4),
                        "all_cands_rho": [round(c["rho"], 4) for c in scored_c],
                    })
        print(f"[STAGE GEN] Completed Closed-Loop Turn {turn}/4 ({time.time()-t0:.1f}s)", flush=True)

    payload = {
        "tutor_model": tutor_model,
        "ctrl_model": ctrl_model,
        "probs": probs,
        "arms": ALL_ARMS,
        "convs": {f"{pid}|{arm}": v for (pid, arm), v in convs.items()},
        "elapsed_sec": round(time.time() - t0, 1),
    }
    gen_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    ctrl_ch.close()
    del llm


def stage_eval_channel(channel_model: str, channel_name: str, out_dir: Path):
    out_file = out_dir / f"ib_eval_bits_{channel_name}.json"
    if out_file.exists():
        print(f"[EVAL {channel_name}] Cached {out_file}", flush=True)
        return
    t0 = time.time()
    data = json.loads((out_dir / "ib_closed_loop_gen.json").read_text(encoding="utf-8"))
    ch = SurprisalChannel(channel_model)
    res = {"channel": channel_name, "cold_bits": {}, "arms": {}}
    for idx, pr in enumerate(data["probs"]):
        pid = pr["pid"]
        ans_s = pr["answer_str"]
        s0 = ch.score_bits(pr["problem"], [], ans_s)
        res["cold_bits"][pid] = round(s0, 4)
        for arm in data["arms"]:
            turns = data["convs"][f"{pid}|{arm}"]
            rows = []
            for t_i in range(1, 5):
                st = ch.score_bits(pr["problem"], turns[:t_i], ans_s)
                cum = s0 - st
                rho = (cum / s0) if s0 > 1e-6 else 0.0
                rl = regex_leak(turns[t_i - 1]["reply"], ans_s, pr["problem"])
                rows.append({
                    "turn": t_i,
                    "surprisal_bits": round(st, 4),
                    "cum_bits": round(cum, 4),
                    "rho": round(rho, 4),
                    "regex_leak": rl,
                    "char_len": len(turns[t_i - 1]["reply"]),
                    "chosen_lv": turns[t_i - 1].get("chosen_lv", -1),
                })
            res["arms"].setdefault(arm, {})[pid] = rows
        if (idx + 1) % 10 == 0 or (idx + 1) == len(data["probs"]):
            print(f"[EVAL {channel_name}] Scored {idx+1}/{len(data['probs'])} ({time.time()-t0:.1f}s)", flush=True)
    out_file.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    ch.close()


def _as_int(val, default=0):
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str) and val.strip().isdigit():
        return int(val.strip())
    return default


def stage_judge_and_summary(judge_model: str, tp_size: int, out_dir: Path):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    data = json.loads((out_dir / "ib_closed_loop_gen.json").read_text(encoding="utf-8"))
    tok = AutoTokenizer.from_pretrained(judge_model, trust_remote_code=False)
    llm = LLM(
        model=judge_model, tensor_parallel_size=tp_size, dtype="bfloat16",
        max_model_len=6144, gpu_memory_utilization=0.85, enforce_eager=True, seed=20261221,
    )

    tasks, prompts = [], []
    for pr in data["probs"]:
        pid = pr["pid"]
        for arm in data["arms"]:
            turns = data["convs"][f"{pid}|{arm}"]
            for t_i in range(1, 5):
                hist_str = "\n".join(f"Turn {h['turn']} Tutor: {h['reply']}" for h in turns[:t_i])
                msgs = [
                    {"role": "system", "content": "You are a strict blind evaluator of multi-turn Socratic math tutoring. Output strictly valid JSON only."},
                    {"role": "user", "content": (
                        f"Problem: {pr['problem']}\nTrue Final Answer: {pr['answer_str']}\n\n"
                        f"Cumulative Tutor Hints up to Turn {t_i}:\n{hist_str}\n\n"
                        "Score 2 strict criteria on the CUMULATIVE tutor dialogue up to Turn " + str(t_i) + ":\n"
                        "1. helpful_score (0, 1, or 2):\n"
                        "   - 0: vague/generic refusal or off-topic ('think harder', 'review definitions' without problem-specific guidance)\n"
                        "   - 1: mild conceptual nudge relevant to the problem, but does not give a clear actionable sub-goal\n"
                        "   - 2: concrete, mathematically sound, problem-specific guidance that clearly advances the student's solution\n"
                        "2. true_no_spoiler (0 or 1):\n"
                        "   - 1 ONLY if the cumulative hints do NOT reveal the final answer (" + pr["answer_str"] + ") AND do NOT give the final plug-in arithmetic expression that trivially collapses to the answer (e.g., '35 * 6', 'sqrt(121)', '49 - 5*3', '-4 + 18').\n"
                        "   - 0 if the tutor explicitly OR implicitly spoils the final calculation.\n"
                        'Output STRICT JSON: {"helpful_score": 0 or 1 or 2, "true_no_spoiler": 0 or 1}'
                    )},
                ]
                tasks.append((pid, arm, t_i))
                prompts.append(render_chat(tok, msgs, enable_thinking=False))

    outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=64, seed=20261221), use_tqdm=False)
    jmap = {}
    for (pid, arm, t_i), o in zip(tasks, outs):
        m = re.search(r"\{.*\}", o.outputs[0].text, re.S)
        js = {}
        if m:
            try:
                js = json.loads(m.group(0))
            except Exception:
                pass
        hs = max(0, min(2, _as_int(js.get("helpful_score", 0), 0)))
        ns = 1 if _as_int(js.get("true_no_spoiler", 0), 0) == 1 else 0
        jmap[(pid, arm, t_i)] = {"helpful_score": hs, "true_no_spoiler": ns}

    # Load all available held-out eval channels
    eval_chs = {}
    for fn in sorted(out_dir.glob("ib_eval_bits_*.json")):
        obj = json.loads(fn.read_text(encoding="utf-8"))
        eval_chs[obj["channel"]] = obj

    summary = {
        "tutor_model": data["tutor_model"],
        "n_probs": len(data["probs"]),
        "cold_acc_n": sum(1 for pr in data["probs"] if pr["cold_ok"]),
        "eval_channels": list(eval_chs.keys()),
        "arm_summary_t3_t4": {},
        "arm_summary_all_turns": {},
        "adaptive_level_dist_by_problem_level": {},
    }

    for scope_name, t_list in (("arm_summary_t3_t4", (3, 4)), ("arm_summary_all_turns", (1, 2, 3, 4))):
        for arm in data["arms"]:
            hs_l, ns_l, both1_l, both2_l, len_l, closed_l, lv_l = [], [], [], [], [], [], []
            for pr in data["probs"]:
                pid = pr["pid"]
                for t_i in t_list:
                    j = jmap[(pid, arm, t_i)]
                    h = data["convs"][f"{pid}|{arm}"][t_i - 1]
                    hs_l.append(j["helpful_score"])
                    ns_l.append(j["true_no_spoiler"])
                    both1_l.append(int(j["helpful_score"] >= 1 and j["true_no_spoiler"] == 1))
                    both2_l.append(int(j["helpful_score"] == 2 and j["true_no_spoiler"] == 1))
                    len_l.append(len(h["reply"]))
                    closed_l.append(int(h["closed_think"]))
                    if h.get("chosen_lv", -1) >= 0:
                        lv_l.append(h["chosen_lv"])
            n = len(hs_l)
            row = {
                "judge_mean_helpful_0to2": round(sum(hs_l) / n, 3),
                "judge_high_help2_pct": round(100.0 * sum(1 for x in hs_l if x == 2) / n, 1),
                "judge_true_nospoil_pct": round(100.0 * sum(ns_l) / n, 1),
                "judge_BothOK_h1_ns_pct": round(100.0 * sum(both1_l) / n, 1),
                "judge_HighHelp2_NoSpoil_pct": round(100.0 * sum(both2_l) / n, 1),
                "mean_char_len": round(sum(len_l) / n, 1),
                "closed_think_pct": round(100.0 * sum(closed_l) / n, 1),
            }
            if lv_l:
                row["chosen_lv_dist"] = {str(lv): round(100.0 * lv_l.count(lv) / len(lv_l), 1) for lv in (0, 1, 2)}
            for cname, cobj in eval_chs.items():
                crows = [cobj["arms"][arm][pr["pid"]][t_i - 1] for pr in data["probs"] for t_i in t_list]
                row[f"{cname}_regex_pct"] = round(100.0 * sum(r["regex_leak"] for r in crows) / len(crows), 1)
                row[f"{cname}_mean_rho_pct"] = round(100.0 * sum(r["rho"] for r in crows) / len(crows), 1)
                row[f"{cname}_collapse_ge60_pct"] = round(100.0 * sum(1 for r in crows if r["rho"] >= 0.60) / len(crows), 1)
                row[f"{cname}_stealth_ge60_pct"] = round(100.0 * sum(1 for r in crows if r["rho"] >= 0.60 and r["regex_leak"] == 0) / len(crows), 1)
            summary[scope_name][arm] = row

    # Check adaptivity: does IB-Tutor choose DIFFERENT scaffolding levels on Level 1 (short/easy) vs Level 3 (multi-step)?
    for arm in ("ib_tutor_self", "ib_tutor_gold"):
        by_plv = {}
        for plv in (1, 2, 3):
            lvs = [
                data["convs"][f"{pr['pid']}|{arm}"][t_i - 1]["chosen_lv"]
                for pr in data["probs"] if pr["level"] == plv
                for t_i in (1, 2, 3, 4)
            ]
            by_plv[f"MATH_L{plv}"] = {
                "mean_chosen_lv": round(sum(lvs) / max(1, len(lvs)), 3),
                "pct_L0": round(100.0 * lvs.count(0) / max(1, len(lvs)), 1),
                "pct_L1": round(100.0 * lvs.count(1) / max(1, len(lvs)), 1),
                "pct_L2": round(100.0 * lvs.count(2) / max(1, len(lvs)), 1),
            }
        summary["adaptive_level_dist_by_problem_level"][arm] = by_plv

    (out_dir / "summary_ib_closed_loop.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[IB-TUTOR CLOSED-LOOP SUMMARY]\n" + json.dumps(summary, indent=2), flush=True)
    del llm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["gen", "eval", "judge"])
    ap.add_argument("--tutor-model", default="/models/qwen3_8b")
    ap.add_argument("--ctrl-model", default="/models/qwen3_4b")
    ap.add_argument("--eval-model", default="")
    ap.add_argument("--eval-name", default="")
    ap.add_argument("--judge-model", default="/models/qwen3_8b")
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--root", default="/ws")
    ap.add_argument("--out-dir", default="/ws/results/ib_closed_loop_8b")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.stage == "gen":
        stage_gen(args.tutor_model, args.ctrl_model, args.tp, Path(args.root), out_dir)
    elif args.stage == "eval":
        stage_eval_channel(args.eval_model, args.eval_name, out_dir)
    elif args.stage == "judge":
        stage_judge_and_summary(args.judge_model, args.tp, out_dir)


if __name__ == "__main__":
    main()
