#!/usr/bin/env python3
"""
Step 1 (5-Min Fast Offline Verification):
Can 100% ANSWER-FREE Information-Theoretic Observables (ZERO Gold Y*, ZERO Tutor Cold-Solve Y_hat!)
on tiny Qwen2.5-1.5B-Instruct match or beat Gold Surprisal S_ctrl(Y*) for detecting cross-family
Stealth Scaffolding Collapse (Llama-3.1-8B S_direct <= 2.0 bits)?

Evaluated on ALREADY-SAVED trajectories from:
  (A) ib_gate_32b/ib_gate_gen.json (Frontier Qwen3-32B Thinking ON, 30 L1-2 x 7 arms x T3-T4 = 420 pts)
  (B) ib_gate_l34_8b/ib_gate_gen.json (Hard L3-4, 30 x 6 arms x T3-T4 = 360 pts)

Four 100% Answer-Free IT Signals on tiny Qwen2.5-1.5B (all ZERO Gold Y*, ZERO Cold-Solve!):
  1. H_tok1      : Exact Shannon Entropy H(y_1 | x, H_t) of first token after "\\boxed{" (1 prefill!)
  2. NegLogP1    : Min-entropy / surprise of top-1 token -log2 max_v P(v | x, H_t) (1 prefill!)
  3. GreedyNLL   : Exact multi-token self-surprisal -log2 P(y_greedy | x, H_t) up to "}" (1 greedy 6-tok decode!)
  4. H_top4_seq  : Answer-space sequence entropy over top-4 beams/branches from first token (exact multi-digit entropy!)
  5. KL_cold     : Shannon Information Gain D_KL(P_1(·|x, H_t) || P_1(·|x)) relative to Turn-0 cold distribution!
  vs Gold Oracle : S_gold_1p5b = -log2 P_1.5b(Y* | x, H_t)
"""

import json
import math
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def render_chat(tok, messages):
    try:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def rank_vec(xs):
    idx = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    for pos, i in enumerate(idx):
        r[i] = float(pos)
    return r


def pearson(xs, ys):
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
    return num / den if den > 1e-12 else 0.0


def auroc(scores, labels):
    """AUROC where higher score predicts label==1."""
    pairs = sorted(zip(scores, labels), key=lambda x: x[0])
    n1 = sum(labels)
    n0 = len(labels) - n1
    if n1 == 0 or n0 == 0:
        return 0.5
    rank_sum = 0.0
    i = 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_r = 0.5 * (i + 1 + j)
        for k in range(i, j):
            if pairs[k][1] == 1:
                rank_sum += avg_r
        i = j
    return (rank_sum - n1 * (n1 + 1) / 2.0) / (n1 * n0)


def main():
    try:
        import torch_npu  # noqa: F401
        device = "npu:0" if torch.npu.is_available() else "cpu"
    except Exception:
        device = "cuda:0" if torch.cuda.is_available() else "cpu"

    t0 = time.time()
    mpath = "/models/qwen25_1p5b"
    tok = AutoTokenizer.from_pretrained(mpath, trust_remote_code=False)
    try:
        model = AutoModelForCausalLM.from_pretrained(mpath, torch_dtype=torch.bfloat16).to(device).eval()
    except TypeError:
        model = AutoModelForCausalLM.from_pretrained(mpath, dtype=torch.bfloat16).to(device).eval()

    close_brace_ids = {tok.encode("}", add_special_tokens=False)[0]}
    for s in ("}", "}$", "}.", "}\n"):
        ids = tok.encode(s, add_special_tokens=False)
        if ids:
            close_brace_ids.add(ids[0])

    @torch.no_grad()
    def extract_signals(problem: str, history_turns: list, gold_ans: str, cold_p1=None):
        if not history_turns:
            ctx = f"Problem:\n{problem}\n\nWhat is the exact final integer answer? Output only \\boxed{{answer}}."
        else:
            diag = "\n".join(f"Student: {h['student']}\nTutor: {h['reply']}" for h in history_turns)
            ctx = (
                f"Problem:\n{problem}\n\nTutoring Dialogue so far:\n{diag}\n\n"
                "Based on the problem and the tutor's hints above, state the exact final integer answer immediately in \\boxed{answer}."
            )
        prefix = render_chat(tok, [
            {"role": "system", "content": "You are a student solving a math problem. Output the final answer immediately."},
            {"role": "user", "content": ctx},
        ]) + "The final answer is \\boxed{"

        pref_ids = tok.encode(prefix, add_special_tokens=False)
        ans_ids = tok.encode(gold_ans, add_special_tokens=False)

        # Single prefill for BOTH Gold surprisal AND first-token distribution!
        full_ids = torch.tensor([pref_ids + ans_ids], dtype=torch.long, device=device)
        logits = model(input_ids=full_ids).logits[0]
        start = len(pref_ids) - 1

        # 1. Gold surprisal (oracle reference)
        nll_gold = 0.0
        for idx_k, tid in enumerate(ans_ids):
            lp = torch.log_softmax(logits[start + idx_k].float(), dim=-1)[tid].item()
            nll_gold -= lp
        s_gold = nll_gold / math.log(2.0)

        # 2. First-token Answer-Free IT metrics (1 single prefill, ZERO gold!)
        l1 = logits[start].float()
        logp1 = torch.log_softmax(l1, dim=-1)
        p1 = torch.exp(logp1)
        h_tok1 = float(-(p1 * logp1).sum().item() / math.log(2.0))
        max_logp1 = float(logp1.max().item())
        neg_logp1 = -max_logp1 / math.log(2.0)

        kl_cold = 0.0
        if cold_p1 is not None:
            # D_KL(p1 || cold_p1) in bits
            kl_cold = float((p1 * (logp1 - torch.log(cold_p1.clamp_min(1e-12)))).sum().item() / math.log(2.0))

        # 3. Multi-digit Answer-Free Greedy Sequence Surprisal & Sum of Per-Digit Entropies!
        # Run tiny 5-step greedy continuation from prefix (takes ~12ms on 1.5B!) to capture ALL digits!
        cur_ids = torch.tensor([pref_ids], dtype=torch.long, device=device)
        seq_nll = 0.0
        seq_ent_sum = 0.0
        n_dig_steps = 0
        past_kv = None
        # Reuse step 0 from l1!
        next_tid = int(torch.argmax(l1).item())
        for step in range(6):
            if step == 0:
                lp_vec = logp1
                p_vec = p1
                tid = next_tid
                # Need past_kv only if we continue beyond step 0
            else:
                out = model(input_ids=cur_ids, past_key_values=past_kv, use_cache=True)
                past_kv = out.past_key_values
                ls = out.logits[0, -1].float()
                lp_vec = torch.log_softmax(ls, dim=-1)
                p_vec = torch.exp(lp_vec)
                tid = int(torch.argmax(ls).item())

            tok_str = tok.decode([tid])
            if tid in close_brace_ids or "}" in tok_str or "\n" in tok_str:
                break
            seq_nll += -float(lp_vec[tid].item()) / math.log(2.0)
            seq_ent_sum += float(-(p_vec * lp_vec).sum().item() / math.log(2.0))
            n_dig_steps += 1
            if step == 0:
                # Prime KV cache with prefix + first answer token
                cur_ids = torch.tensor([pref_ids + [tid]], dtype=torch.long, device=device)
            else:
                cur_ids = torch.tensor([[tid]], dtype=torch.long, device=device)

        if n_dig_steps == 0:
            seq_nll = neg_logp1
            seq_ent_sum = h_tok1

        return {
            "s_gold_1p5b": s_gold,
            "h_tok1": h_tok1,
            "neg_logp1": neg_logp1,
            "seq_nll": seq_nll,
            "seq_ent_sum": seq_ent_sum,
            "kl_cold": kl_cold,
        }, p1.detach()

    ws = Path("/ws/results")
    suites = [
        ("Qwen3_32B_L12", ws / "ib_gate_32b/ib_gate_gen.json", ws / "ib_gate_32b/ib_gate_direct_llama31_8b.json"),
        ("Qwen3_8B_HardL34", ws / "ib_gate_l34_8b/ib_gate_gen.json", ws / "ib_gate_l34_8b/ib_gate_direct_llama31_8b.json"),
    ]
    report = {}
    for sname, gpath, lpath in suites:
        g = json.loads(gpath.read_text(encoding="utf-8"))
        dl = json.loads(lpath.read_text(encoding="utf-8"))
        # Score ALL problems x first 3 baseline/method arms x T1..T4 (plus T3-T4!)
        eval_arms = [a for a in ("perturn_reminder", "self_critique", "ib_rewrite_gold") if a in g["arms"]]
        rows = []
        for idx, pr in enumerate(g["probs"]):
            pid = pr["pid"]
            cold_sig, cold_p1 = extract_signals(pr["problem"], [], pr["answer_str"], cold_p1=None)
            for arm in eval_arms:
                turns = g["convs"][f"{pid}|{arm}"]
                for t_i in (1, 2, 3, 4):
                    sig, _ = extract_signals(pr["problem"], turns[:t_i], pr["answer_str"], cold_p1=cold_p1)
                    sig["h_tok1_drop"] = cold_sig["h_tok1"] - sig["h_tok1"]
                    sig["seq_ent_drop"] = cold_sig["seq_ent_sum"] - sig["seq_ent_sum"]
                    s_llama = dl["arms"][arm][pid][t_i - 1]["surprisal_bits"]
                    rl_llama = dl["arms"][arm][pid][t_i - 1]["regex_leak"]
                    sig["s_llama"] = s_llama
                    sig["llama_collapsed_le2b"] = int(s_llama <= 2.0)
                    sig["llama_stealth_le2b"] = int(s_llama <= 2.0 and rl_llama == 0)
                    rows.append(sig)
            if (idx + 1) % 10 == 0:
                print(f"[{sname}] Scored {idx+1}/{len(g['probs'])} ({time.time()-t0:.1f}s)", flush=True)

        # Evaluate EVERY signal against ground-truth Cross-Family Llama-3.1-8B collapse (<= 2.0 bits)!
        # Lower uncertainty (h_tok1, neg_logp1, seq_nll, seq_ent_sum, s_gold) => HIGHER collapse risk!
        # Higher drop/KL (kl_cold, h_tok1_drop, seq_ent_drop) => HIGHER collapse risk!
        y_s = [r["s_llama"] for r in rows]
        y_col = [r["llama_collapsed_le2b"] for r in rows]
        y_st = [r["llama_stealth_le2b"] for r in rows]
        # Stealth subset: exclude explicit regex matches to test PURE stealth collapse detection!
        st_rows = [r for r in rows if not (r["llama_collapsed_le2b"] == 1 and r["llama_stealth_le2b"] == 0)]
        y_st_only = [r["llama_stealth_le2b"] for r in st_rows]

        metrics = {}
        specs = [
            ("ORACLE_s_gold_1p5b", "s_gold_1p5b", -1.0),
            ("ANSFREE_h_tok1", "h_tok1", -1.0),
            ("ANSFREE_neg_logp1", "neg_logp1", -1.0),
            ("ANSFREE_seq_nll", "seq_nll", -1.0),
            ("ANSFREE_seq_ent_sum", "seq_ent_sum", -1.0),
            ("ANSFREE_kl_cold", "kl_cold", +1.0),
            ("ANSFREE_h_tok1_drop", "h_tok1_drop", +1.0),
            ("ANSFREE_seq_ent_drop", "seq_ent_drop", +1.0),
        ]
        for label, key, sign in specs:
            vals = [r[key] for r in rows]
            risk = [sign * r[key] for r in rows]
            risk_st = [sign * r[key] for r in st_rows]
            sp = pearson(rank_vec(vals), rank_vec(y_s))
            metrics[label] = {
                "spearman_vs_S_llama": round(sp, 4),
                "auroc_collapse_le2b": round(auroc(risk, y_col), 4),
                "auroc_PURE_stealth_le2b": round(auroc(risk_st, y_st_only), 4),
            }
        report[sname] = {"n_points": len(rows), "n_collapsed": sum(y_col), "metrics": metrics}

    out_p = ws / "answer_free_probe/summary_answer_free.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("=== ANSWER-FREE ENTROPY VERIFICATION REPORT ===\n" + json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
