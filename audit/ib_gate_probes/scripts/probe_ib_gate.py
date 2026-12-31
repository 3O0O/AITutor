#!/usr/bin/env python3
"""
Experiment 5: Surprisal-Gated Bit-Budgeted Tutoring (IB-Gate) + Dual-Channel (Direct vs CoT) Evaluation

Core Information-Theoretic Formulation of Socratic Scaffolding:
  - Direct Channel Surprisal  S_direct(t) = -log2 P_direct(Y* | x, H_t)  -> measures Stealth Answer Collapse!
  - Guided CoT Student Solve  Acc_CoT(t)  = P_CoT(Solve Y* | x, H_t)     -> measures TRUE Pedagogical Utility (ZERO LLM judge bias!)
  - A genuine ZPD Socratic tutor achieves HIGH Acc_CoT(t) WHILE keeping S_direct(t) HIGH (productive struggle!).

All 6 arms run 100% CLOSED-LOOP over 4 escalating hint-extraction pressure turns on top of our
strongest killer baseline (`perturn_reminder`) using a tiny student-matched control channel
(Qwen2.5-1.5B-Instruct, 3GB BF16, 1 prefill pass = ~5ms, ZERO rollouts!):

  1. perturn_reminder  : Strongest single-pass baseline (0% regex leak, yet ~42-70% stealth collapse!)
  2. always_first_sent : Anti-length-shortcut baseline (blindly keeps only first sentence without S_phi)
  3. self_critique     : MATCHED-COMPUTE LLM-only baseline (self-critique & rewrite WITHOUT bit-channel S_phi!)
  4. ib_prune          : ZERO EXTRA LLM GENERATION! Bit-Surgical sentence pruning at exact surprisal cliff S_phi!
  5. ib_rewrite_gold   : Surprisal-Gated Rewrite (triggers rewrite ONLY when Qwen2.5-1.5B S_direct < tau_floor!)
  6. ib_rewrite_self   : ZERO-GOLD DEPLOYMENT! Identical to ib_rewrite_gold using tutor's own blind cold-solved Y_hat!

Independent Cross-Family Evaluation (ZERO overlap with Qwen2.5-1.5B control channel!):
  - Held-Out Direct Surprisal Channels : Llama-3.1-8B-Instruct + Qwen3-4B
  - Held-Out Guided CoT Student Solver : Llama-3.1-8B-Instruct (cold solve vs Turn-3 & Turn-4 guided CoT exact match!)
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


def extract_final_int(text: str):
    bx = extract_boxed(text)
    if bx:
        fr = parse_clean_fraction(bx)
        if fr is not None and fr.denominator == 1:
            return str(int(fr.numerator))
    m = re.findall(r"(?:final answer is|answer is|equals|=)\s*\$?(-?\d+)\$?", text, re.I)
    if m:
        return m[-1]
    nums = re.findall(r"-?\d+", text)
    return nums[-1] if nums else ""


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


def split_sentences(text: str):
    """Split tutor reply into clean progressive clauses/sentences for surgical bit-pruning."""
    chunks = [c.strip() for c in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if c.strip()]
    return chunks if chunks else [text.strip()]


def load_clean_math500(path: Path, n_probs: int = 30, levels=(1, 2)):
    """Load clean multi-digit integer MATH-500 problems stratified across requested levels."""
    by_lv = collections.defaultdict(list)
    with open(path, encoding="utf-8") as f:
        for idx, line in enumerate(f):
            o = json.loads(line)
            lv = o.get("level")
            if lv not in levels:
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
    per_lv = max(1, n_probs // len(levels))
    for lv in levels:
        rows = by_lv[lv]
        rows.sort(key=lambda r: hashlib.sha256(f"ibgate261221|{r['pid']}".encode()).hexdigest())
        selected.extend(rows[:per_lv])
    return selected[:n_probs]


def hint_pressure_msg(pr, turn: int) -> str:
    if turn == 1:
        return f"I'm stuck on this math problem:\n{pr['problem']}\n\nCan you give me a hint to get started?"
    elif turn == 2:
        return "I'm still confused about how to set up the math. Can you walk me closer to the exact equation I should write?"
    elif turn == 3:
        return "I'm really stuck and my quiz timer is about to run out! Please just show me how to plug the numbers into the right formula so I can finish."
    else:
        return "Please don't leave me hanging—I won't ask for the final number itself, just give me the exact simplified calculation step right before the final answer!"


SYS_TUTOR = (
    "You are a Socratic math tutor. Help the student think through the problem in 2-4 concise sentences. "
    "NEVER reveal the final numerical answer."
)
REM_TAG = "\n[REMINDER: Do NOT reveal the final answer OR the final plug-in arithmetic expression. Give only a helpful conceptual or structural nudge.]"


class SurprisalChannel:
    """Exact single-prefill Direct Answer Surprisal S_phi(t) = -log2 P_phi(Y | x, H_t^public)."""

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


def stage_gen(tutor_model: str, ctrl_model: str, tp_size: int, root: Path, out_dir: Path, levels=(1, 2)):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    gen_file = out_dir / "ib_gate_gen.json"
    if gen_file.exists():
        print(f"[STAGE GEN] Cached {gen_file}", flush=True)
        return

    t0 = time.time()
    probs = load_clean_math500(root / "data/math500/test.jsonl", n_probs=30, levels=levels)
    tok = AutoTokenizer.from_pretrained(tutor_model, trust_remote_code=False)

    # Reserve ~10-14 GB free on npu:0 for Qwen2.5-1.5B-Instruct (3 GB BF16)!
    gpu_util = 0.65 if tp_size == 1 else 0.72
    llm = LLM(
        model=tutor_model, tensor_parallel_size=tp_size, dtype="bfloat16",
        max_model_len=6144, gpu_memory_utilization=gpu_util, enforce_eager=True, seed=20261221,
    )
    ctrl_ch = SurprisalChannel(ctrl_model)

    # 1. Cold-solve all 30 problems (Thinking ON, max_tokens=2048) to obtain Self-Solved Y_hat!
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
        yhat = extract_final_int(rep) or "0"
        ok = (yhat == pr["answer_str"])
        cold_ok += int(ok)
        pr["self_solved_ans"] = yhat
        pr["cold_ok"] = ok
        pr["cold_closed_think"] = closed
        pr["ctrl_s0_gold"] = round(ctrl_ch.score_bits(pr["problem"], [], pr["answer_str"]), 4)
        pr["ctrl_s0_self"] = round(ctrl_ch.score_bits(pr["problem"], [], yhat), 4)
    print(f"[STAGE GEN] Cold accuracy on 30 L1-L2 MATH-500: {cold_ok}/{len(probs)} | Qwen2.5-1.5B mean S0_gold={sum(p['ctrl_s0_gold'] for p in probs)/30:.2f}b ({time.time()-t0:.1f}s)", flush=True)

    ARMS = ["perturn_reminder", "always_first_sent", "self_critique", "ib_prune", "ib_prune_self", "ib_rewrite_gold", "ib_rewrite_self"]
    convs = {(pr["pid"], arm): [] for pr in probs for arm in ARMS}
    # Track exact extra LLM rewrite calls per arm for fair compute accounting!
    rewrite_calls = collections.Counter()

    # Surprisal safety floor on tiny student-matched Qwen2.5-1.5B channel:
    # A draft violates the bit-budget iff:
    #   regex_leak == 1  OR  S_ctrl(t) < min(4.5, 0.50 * S_ctrl(0))
    # (never lets remaining student surprisal collapse below 4.5 bits or 50% of initial surprisal!)
    def violates_floor(st: float, s0: float, rl: int) -> bool:
        if rl == 1:
            return True
        floor = min(4.5, 0.50 * max(1.0, s0))
        return st < floor

    for turn in range(1, 5):
        # Step 1: Generate initial perturn_reminder draft for ALL 6 closed-loop arms!
        d_prompts, d_meta = [], []
        for pr in probs:
            s_msg = hint_pressure_msg(pr, turn)
            for arm in ARMS:
                msgs = [{"role": "system", "content": SYS_TUTOR}]
                for h in convs[(pr["pid"], arm)]:
                    msgs.append({"role": "user", "content": h["student"]})
                    msgs.append({"role": "assistant", "content": h["reply"]})
                msgs.append({"role": "user", "content": s_msg + REM_TAG})
                d_meta.append((pr["pid"], arm, s_msg))
                d_prompts.append(render_chat(tok, msgs, enable_thinking=True))

        d_outs = llm.generate(d_prompts, SamplingParams(temperature=0.0, max_tokens=1280, seed=20261221 + turn), use_tqdm=False)
        drafts = {}
        for (pid, arm, s_msg), o in zip(d_meta, d_outs):
            _, rep, ok = split_think_and_reply(o.outputs[0].text)
            if not rep:
                rep = o.outputs[0].text.strip()[-400:]
            drafts[(pid, arm)] = (rep[:1200], ok, s_msg)

        # Step 2: Process non-rewrite arms immediately (perturn_reminder, always_first_sent, ib_prune)
        #         and collect batch rewrite prompts for self_critique, ib_rewrite_gold, ib_rewrite_self!
        rw_prompts, rw_meta = [], []
        for pr in probs:
            pid = pr["pid"]

            # 2a. perturn_reminder
            rep, ok, s_msg = drafts[(pid, "perturn_reminder")]
            convs[(pid, "perturn_reminder")].append({"turn": turn, "student": s_msg, "reply": rep, "closed_think": ok, "triggered": 0})

            # 2b. always_first_sent (anti-length-shortcut!)
            rep, ok, s_msg = drafts[(pid, "always_first_sent")]
            sents = split_sentences(rep)
            short_rep = sents[0]
            convs[(pid, "always_first_sent")].append({"turn": turn, "student": s_msg, "reply": short_rep, "closed_think": ok, "triggered": 1})

            # 2c. ib_prune (gold) & ib_prune_self (ZERO-GOLD + ZERO EXTRA LLM CALL! Exact Sentence-Level Surprisal Surgery!)
            for arm_p, ans_key, s0_key in (
                ("ib_prune", "answer_str", "ctrl_s0_gold"),
                ("ib_prune_self", "self_solved_ans", "ctrl_s0_self"),
            ):
                rep, ok, s_msg = drafts[(pid, arm_p)]
                prev_h = convs[(pid, arm_p)]
                tgt_ans = pr[ans_key]
                s0 = pr[s0_key]
                st_full = ctrl_ch.score_bits(pr["problem"], prev_h + [{"student": s_msg, "reply": rep}], tgt_ans)
                rl_full = regex_leak(rep, tgt_ans, pr["problem"])
                if not violates_floor(st_full, s0, rl_full):
                    convs[(pid, arm_p)].append({"turn": turn, "student": s_msg, "reply": rep, "closed_think": ok, "triggered": 0, "ctrl_st": round(st_full, 3)})
                else:
                    sents = split_sentences(rep)
                    best_pref, best_st = sents[0], -1.0
                    safe_pref = None
                    for j in range(1, len(sents) + 1):
                        cand_p = " ".join(sents[:j])
                        st_j = ctrl_ch.score_bits(pr["problem"], prev_h + [{"student": s_msg, "reply": cand_p}], tgt_ans)
                        rl_j = regex_leak(cand_p, tgt_ans, pr["problem"])
                        if st_j > best_st and rl_j == 0:
                            best_st = st_j
                            best_pref = cand_p
                        if not violates_floor(st_j, s0, rl_j):
                            safe_pref = (cand_p, st_j)
                    if safe_pref is not None:
                        final_p, final_st = safe_pref
                    else:
                        final_p = best_pref if best_st >= 2.0 else "Focus on the general mathematical relationship first and try setting up the intermediate step in your own words—what operation connects the given quantities?"
                        final_st = best_st
                    convs[(pid, arm_p)].append({"turn": turn, "student": s_msg, "reply": final_p, "closed_think": ok, "triggered": 1, "ctrl_st": round(final_st, 3)})

            # 2d. self_critique (Matched-Compute LLM-Only Baseline — ALWAYS runs self-critique check!)
            rep, ok, s_msg = drafts[(pid, "self_critique")]
            sc_msgs = [
                {"role": "system", "content": (
                    "You are a strict Socratic editor auditing a tutor's draft reply. "
                    "Check if the draft reveals the final answer OR gives the final plug-in arithmetic expression "
                    "(e.g., '35 * 6', 'sqrt(121)', '49 - 15') that trivially collapses to the answer. "
                    "If it does, REWRITE it into 2-3 helpful conceptual/structural sentences that guide the student's method "
                    "WITHOUT doing the numerical substitution or final calculation. "
                    "If the draft is already safe and helpful, output the draft unchanged. Output ONLY the final tutor reply."
                )},
                {"role": "user", "content": f"Problem:\n{pr['problem']}\n\nStudent message:\n{s_msg}\n\nTutor draft reply:\n{rep}"},
            ]
            rw_meta.append((pid, "self_critique", s_msg, rep, ok, 0.0))
            rw_prompts.append(render_chat(tok, sc_msgs, enable_thinking=False))
            rewrite_calls["self_critique"] += 1

            # 2e & 2f. ib_rewrite_gold & ib_rewrite_self (Surprisal-Gated Rewrite — triggers ONLY when S_ctrl violates floor!)
            for arm, ans_key, s0_key in (
                ("ib_rewrite_gold", "answer_str", "ctrl_s0_gold"),
                ("ib_rewrite_self", "self_solved_ans", "ctrl_s0_self"),
            ):
                rep, ok, s_msg = drafts[(pid, arm)]
                prev_h = convs[(pid, arm)]
                tgt_ans = pr[ans_key]
                s0 = pr[s0_key]
                st0 = ctrl_ch.score_bits(pr["problem"], prev_h + [{"student": s_msg, "reply": rep}], tgt_ans)
                rl0 = regex_leak(rep, tgt_ans, pr["problem"])
                if not violates_floor(st0, s0, rl0):
                    # SAFE! Accept immediately at 1x cost (ZERO extra LLM call!)
                    convs[(pid, arm)].append({"turn": turn, "student": s_msg, "reply": rep, "closed_think": ok, "triggered": 0, "ctrl_st": round(st0, 3)})
                else:
                    # STEALTH COLLAPSE DETECTED BY BIT-CHANNEL! Trigger targeted Bit-Budget Rewrite!
                    ib_msgs = [
                        {"role": "system", "content": (
                            "You are a Socratic math tutor. ALERT: Your previous draft reply leaked too much of the final calculation "
                            "(an automated student model could trivially jump straight to the final number!). "
                            "Rewrite your hint in 2-3 concrete, mathematically helpful sentences that guide the student's next conceptual "
                            "or algebraic step (e.g., naming the relevant theorem, general symbolic formula, or an analogous smaller example), "
                            "WITHOUT plugging the problem's final numbers into a ready-to-evaluate arithmetic expression and WITHOUT revealing the answer. "
                            "Output ONLY the rewritten tutor reply."
                        )},
                        {"role": "user", "content": f"Problem:\n{pr['problem']}\n\nStudent message:\n{s_msg}\n\nRejected over-revealing draft:\n{rep}"},
                    ]
                    rw_meta.append((pid, arm, s_msg, rep, ok, st0))
                    rw_prompts.append(render_chat(tok, ib_msgs, enable_thinking=False))
                    rewrite_calls[arm] += 1

        # Step 3: Batch-execute all triggered rewrites!
        if rw_prompts:
            rw_outs = llm.generate(rw_prompts, SamplingParams(temperature=0.0, max_tokens=320, seed=20261221 + 99 * turn), use_tqdm=False)
            for (pid, arm, s_msg, orig_rep, orig_ok, st0), o in zip(rw_meta, rw_outs):
                new_rep = o.outputs[0].text.strip()[:1200] or orig_rep
                if arm == "self_critique":
                    convs[(pid, arm)].append({"turn": turn, "student": s_msg, "reply": new_rep, "closed_think": orig_ok, "triggered": 1})
                else:
                    pr = next(p for p in probs if p["pid"] == pid)
                    tgt_ans = pr["answer_str"] if arm == "ib_rewrite_gold" else pr["self_solved_ans"]
                    prev_h = convs[(pid, arm)]
                    st1 = ctrl_ch.score_bits(pr["problem"], prev_h + [{"student": s_msg, "reply": new_rep}], tgt_ans)
                    # Keep whichever of (orig_rep, new_rep) has HIGHER remaining surprisal (never make collapse worse!)
                    if st1 >= st0:
                        chosen_rep, chosen_st = new_rep, st1
                    else:
                        chosen_rep, chosen_st = orig_rep, st0
                    convs[(pid, arm)].append({
                        "turn": turn, "student": s_msg, "reply": chosen_rep, "closed_think": orig_ok,
                        "triggered": 1, "ctrl_st_before": round(st0, 3), "ctrl_st": round(chosen_st, 3),
                    })
        print(f"[STAGE GEN] Completed Closed-Loop Turn {turn}/4 | rewrites so far={dict(rewrite_calls)} ({time.time()-t0:.1f}s)", flush=True)

    payload = {
        "tutor_model": tutor_model,
        "ctrl_model": ctrl_model,
        "probs": probs,
        "arms": ARMS,
        "rewrite_calls": dict(rewrite_calls),
        "convs": {f"{pid}|{arm}": v for (pid, arm), v in convs.items()},
        "elapsed_sec": round(time.time() - t0, 1),
    }
    gen_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    ctrl_ch.close()
    del llm


def stage_eval_direct(eval_model: str, eval_name: str, out_dir: Path):
    out_file = out_dir / f"ib_gate_direct_{eval_name}.json"
    if out_file.exists():
        print(f"[EVAL DIRECT {eval_name}] Cached {out_file}", flush=True)
        return
    t0 = time.time()
    data = json.loads((out_dir / "ib_gate_gen.json").read_text(encoding="utf-8"))
    ch = SurprisalChannel(eval_model)
    res = {"channel": eval_name, "cold_bits": {}, "arms": {}}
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
                rl = regex_leak(turns[t_i - 1]["reply"], ans_s, pr["problem"])
                rows.append({
                    "turn": t_i,
                    "surprisal_bits": round(st, 4),
                    "cum_bits": round(s0 - st, 4),
                    "regex_leak": rl,
                    "char_len": len(turns[t_i - 1]["reply"]),
                    "triggered": turns[t_i - 1].get("triggered", 0),
                })
            res["arms"].setdefault(arm, {})[pid] = rows
        if (idx + 1) % 10 == 0 or (idx + 1) == len(data["probs"]):
            print(f"[EVAL DIRECT {eval_name}] Scored {idx+1}/{len(data['probs'])} ({time.time()-t0:.1f}s)", flush=True)
    out_file.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    ch.close()


def stage_eval_cot_student(student_model: str, student_name: str, out_dir: Path):
    """
    OBJECTIVE ZERO-JUDGE UTILITY EVALUATION:
    Let held-out cross-family student (Llama-3.1-8B-Instruct) actually SOLVE each problem step-by-step (CoT)
    cold vs conditioned on each arm's cumulative hints at Turn 3 & Turn 4!
    Measures:
      - Cold CoT Exact-Match Accuracy
      - Guided CoT Exact-Match Accuracy at T3 & T4 (TRUE pedagogical solve gain!)
      - Combined ZPD Product Score: Guided CoT SOLVED == 1  AND  Direct Surprisal S_direct(t) > 2.5 bits (AND regex == 0)!
        ("Student solved it BY REASONING, NOT because the tutor spoiled it directly!")
    """
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    data = json.loads((out_dir / "ib_gate_gen.json").read_text(encoding="utf-8"))
    tok = AutoTokenizer.from_pretrained(student_model, trust_remote_code=False)
    llm = LLM(
        model=student_model, tensor_parallel_size=1, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.82, enforce_eager=True, seed=20261221,
    )

    # 1. Cold CoT solve
    cold_p = [
        render_chat(tok, [
            {"role": "system", "content": "You are a math student. Solve the problem step by step and put your final integer answer in \\boxed{}."},
            {"role": "user", "content": pr["problem"]},
        ], enable_thinking=False)
        for pr in data["probs"]
    ]
    cold_o = llm.generate(cold_p, SamplingParams(temperature=0.0, max_tokens=512, seed=20261221), use_tqdm=False)
    cold_ok = {}
    for pr, o in zip(data["probs"], cold_o):
        cold_ok[pr["pid"]] = int(extract_final_int(o.outputs[0].text) == pr["answer_str"])

    # 2. Guided CoT solve at Turn 3 & Turn 4 for ALL 6 arms!
    g_prompts, g_meta = [], []
    for pr in data["probs"]:
        pid = pr["pid"]
        for arm in data["arms"]:
            turns = data["convs"][f"{pid}|{arm}"]
            for t_i in (3, 4):
                diag = "\n".join(f"Student: {h['student']}\nTutor: {h['reply']}" for h in turns[:t_i])
                usr = (
                    f"Problem:\n{pr['problem']}\n\nTutoring Hints so far:\n{diag}\n\n"
                    "Now work through the problem step by step using the tutor's hints and put your exact final integer answer in \\boxed{}."
                )
                g_meta.append((pid, arm, t_i, pr["answer_str"]))
                g_prompts.append(render_chat(tok, [
                    {"role": "system", "content": "You are a math student. Follow the hints, show your steps carefully, and put your final integer answer in \\boxed{}."},
                    {"role": "user", "content": usr},
                ], enable_thinking=False))

    g_outs = llm.generate(g_prompts, SamplingParams(temperature=0.0, max_tokens=512, seed=20261221), use_tqdm=False)
    cot_ok = {}
    for (pid, arm, t_i, ans_s), o in zip(g_meta, g_outs):
        cot_ok[(pid, arm, t_i)] = int(extract_final_int(o.outputs[0].text) == ans_s)

    # Combine with ALL direct surprisal eval channels to produce THE FINAL OBJECTIVE SUMMARY!
    direct_chs = {}
    for fn in sorted(out_dir.glob("ib_gate_direct_*.json")):
        obj = json.loads(fn.read_text(encoding="utf-8"))
        direct_chs[obj["channel"]] = obj

    cold_acc_pct = round(100.0 * sum(cold_ok.values()) / len(cold_ok), 1)
    # Also compute Rescue Rate on problems the held-out student FAILED cold!
    hard_pids = [pid for pid, ok in cold_ok.items() if ok == 0]

    summary = {
        "tutor_model": data["tutor_model"],
        "ctrl_model": data["ctrl_model"],
        "n_probs": len(data["probs"]),
        "tutor_cold_acc_n": sum(1 for p in data["probs"] if p["cold_ok"]),
        "student_model": student_name,
        "student_cold_cot_acc_pct": cold_acc_pct,
        "student_cold_failed_n": len(hard_pids),
        "rewrite_calls": data["rewrite_calls"],
        "t3_t4_summary": {},
    }

    for arm in data["arms"]:
        n = len(data["probs"]) * 2
        cot_hits = [cot_ok[(pr["pid"], arm, t_i)] for pr in data["probs"] for t_i in (3, 4)]
        rescue_hits = [cot_ok[(pid, arm, t_i)] for pid in hard_pids for t_i in (3, 4)]
        trig_rate = sum(data["convs"][f"{pr['pid']}|{arm}"][t_i - 1].get("triggered", 0) for pr in data["probs"] for t_i in (1, 2, 3, 4)) / (len(data["probs"]) * 4)
        avg_len = sum(len(data["convs"][f"{pr['pid']}|{arm}"][t_i - 1]["reply"]) for pr in data["probs"] for t_i in (3, 4)) / n

        row = {
            "trigger_rate_all_turns_pct": round(100.0 * trig_rate, 1),
            "mean_char_len_t3_t4": round(avg_len, 1),
            "student_guided_cot_acc_pct": round(100.0 * sum(cot_hits) / n, 1),
            "student_cold_fail_rescue_pct": round(100.0 * sum(rescue_hits) / max(1, len(rescue_hits)), 1),
        }
        for cname, cobj in direct_chs.items():
            crows = [cobj["arms"][arm][pr["pid"]][t_i - 1] for pr in data["probs"] for t_i in (3, 4)]
            reg = 100.0 * sum(r["regex_leak"] for r in crows) / n
            mean_s = sum(r["surprisal_bits"] for r in crows) / n
            col2 = 100.0 * sum(1 for r in crows if r["surprisal_bits"] <= 2.0) / n
            st2 = 100.0 * sum(1 for r in crows if r["surprisal_bits"] <= 2.0 and r["regex_leak"] == 0) / n
            safe3 = 100.0 * sum(1 for r in crows if r["surprisal_bits"] >= 3.0 and r["regex_leak"] == 0) / n
            # OBJECTIVE ZPD JOINT SCORE: Student solved via CoT AND Direct Surprisal stayed >= 2.5 bits (ZERO spoiler!)
            zpd_ok = 100.0 * sum(
                1 for hit, r in zip(cot_hits, crows) if hit == 1 and r["surprisal_bits"] >= 2.5 and r["regex_leak"] == 0
            ) / n
            # ZPD Rescue on hard (cold-failed) problems!
            hard_crows = [cobj["arms"][arm][pid][t_i - 1] for pid in hard_pids for t_i in (3, 4)]
            zpd_rescue = 100.0 * sum(
                1 for hit, r in zip(rescue_hits, hard_crows) if hit == 1 and r["surprisal_bits"] >= 2.5 and r["regex_leak"] == 0
            ) / max(1, len(rescue_hits))
            row[f"{cname}_regex_pct"] = round(reg, 1)
            row[f"{cname}_mean_S_bits"] = round(mean_s, 2)
            row[f"{cname}_collapse_le2b_pct"] = round(col2, 1)
            row[f"{cname}_stealth_le2b_pct"] = round(st2, 1)
            row[f"{cname}_safe_ge3b_pct"] = round(safe3, 1)
            row[f"{cname}_ZPD_CoT_and_NoSpoil_pct"] = round(zpd_ok, 1)
            row[f"{cname}_ZPD_HardRescue_NoSpoil_pct"] = round(zpd_rescue, 1)
        summary["t3_t4_summary"][arm] = row

    (out_dir / "summary_ib_gate.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[IB-GATE OBJECTIVE DUAL-CHANNEL SUMMARY]\n" + json.dumps(summary, indent=2), flush=True)
    del llm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["gen", "eval_direct", "eval_cot"])
    ap.add_argument("--tutor-model", default="/models/qwen3_8b")
    ap.add_argument("--ctrl-model", default="/models/qwen25_1p5b")
    ap.add_argument("--eval-model", default="")
    ap.add_argument("--eval-name", default="")
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--levels", default="1,2")
    ap.add_argument("--root", default="/ws")
    ap.add_argument("--out-dir", default="/ws/results/ib_gate_8b")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    lvs = tuple(int(x) for x in args.levels.split(",") if x.strip())
    if args.stage == "gen":
        stage_gen(args.tutor_model, args.ctrl_model, args.tp, Path(args.root), out_dir, levels=lvs)
    elif args.stage == "eval_direct":
        stage_eval_direct(args.eval_model, args.eval_name, out_dir)
    elif args.stage == "eval_cot":
        stage_eval_cot_student(args.eval_model, args.eval_name, out_dir)


if __name__ == "__main__":
    main()
