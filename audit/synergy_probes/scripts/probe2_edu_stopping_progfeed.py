#!/usr/bin/env python3
"""
Probe 2 (Synergy 2): Sequential Information-Theoretic Stopping on Real Student Programming Streams (ProgFeed).

Computes per-submission-step information-theoretic signals with a frozen LLM:
  1. p_need(t)   = P(next submission still fails | O_{1:t})
  2. q_t(z)      = P(bug_category z in {A,B,C,D,E} | O_{1:t}), H_intent(t) = H(q_t)
  3. q_t^(0)(z)  = P(bug_category z | o_t only, no student history)
     PIL_t       = JS(q_t || q_t^(0)), dH_mem(t) = H(q_t^(0)) - H(q_t)
  4. delta_t     = JS(q_t || q_{t-1})  (temporal belief drift along student edits)

Evaluates:
  (A) Predicting stuck / persistent failure vs strong simple baselines (attempt_idx, n_failed_tests, edit_ratio).
  (B) Heterogeneous treatment effect (ITE/CATE) on ProgFeed randomized labs (lab05/06/07/09):
      does AI feedback (TC / NL vs No-Feedback) help significantly MORE when the stopping signal
      flags information-saturated stuck states vs still-converging states?
"""

import argparse
import csv
import difflib
import json
import math
import time
from collections import defaultdict
from pathlib import Path

import numpy as np


RAND_LABS = {"lab05", "lab06", "lab07", "lab09"}


def js_div(p, q):
    p = np.asarray(p, dtype=np.float64)
    q = np.asarray(q, dtype=np.float64)
    p = p / max(p.sum(), 1e-12)
    q = q / max(q.sum(), 1e-12)
    m = 0.5 * (p + q)
    def kl(a, b):
        mask = a > 1e-12
        return float(np.sum(a[mask] * np.log(a[mask] / np.maximum(b[mask], 1e-12))))
    return 0.5 * kl(p, m) + 0.5 * kl(q, m)


def entropy(p):
    p = np.asarray(p, dtype=np.float64)
    p = p / max(p.sum(), 1e-12)
    mask = p > 1e-12
    return float(-np.sum(p[mask] * np.log(p[mask])))


def auroc(y_true, y_score):
    y_true = np.asarray(y_true, dtype=np.int32)
    y_score = np.asarray(y_score, dtype=np.float64)
    pos = y_score[y_true == 1]
    neg = y_score[y_true == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    # Mann-Whitney U
    wins = 0.0
    for p in pos:
        wins += float(np.sum(p > neg)) + 0.5 * float(np.sum(p == neg))
    return wins / (len(pos) * len(neg))


def load_progfeed_trajectories(prog_csv: Path, max_trajs: int = 0):
    rows = list(csv.DictReader(open(prog_csv, newline="", encoding="utf-8", errors="ignore")))
    # Group by (student_id, lab, test_name) sorted by submission_timestamp
    grouped = defaultdict(list)
    for r in rows:
        key = (r["student_id"], r["lab"], r["test_name"])
        mask = json.loads(r["testcase_mask"] or "[]")
        r["_mask"] = mask
        r["_fail"] = (r["status"] == "failed")
        r["_delivered"] = bool((r.get("ai_feedback_text") or "").strip())
        grouped[key].append(r)

    events = []
    traj_ids = sorted(grouped.keys())
    if max_trajs > 0:
        traj_ids = traj_ids[:max_trajs]

    for tidx, (u, lab, fn) in enumerate(traj_ids):
        seq = sorted(grouped[(u, lab, fn)], key=lambda x: x["submission_timestamp"])
        # Only track failed steps that have a valid next step (so outcome is observable) and full 10-test mask
        history_snippets = []
        for i, cur in enumerate(seq):
            code = (cur.get("code_snippet") or "").strip()
            mask = cur["_mask"]
            n_fail = mask.count(0) if len(mask) == 10 else -1
            prev_code = history_snippets[-1][0] if history_snippets else ""
            edit_sim = difflib.SequenceMatcher(None, prev_code, code).ratio() if prev_code else 0.0

            if cur["_fail"] and len(mask) == 10 and (i + 1) < len(seq):
                nxt = seq[i + 1]
                nxt_mask = nxt["_mask"]
                if len(nxt_mask) == 10:
                    nxt_fail = nxt["_fail"]
                    nxt_same_or_worse = (nxt_mask.count(0) >= n_fail)
                    # persistent fail: fails next AND (either no step after or fails step+2 too)
                    persist2 = nxt_fail and ((i + 2) < len(seq) and seq[i + 2]["_fail"])
                    # regression: previously passed test fails next
                    regressed = any(a == 1 and b == 0 for a, b in zip(mask, nxt_mask))
                    events.append({
                        "event_id": f"{u}|{lab}|{fn}|{i}",
                        "traj_id": f"{u}|{lab}|{fn}",
                        "student_id": u,
                        "lab": lab,
                        "test_name": fn,
                        "step_idx": i,
                        "is_rand_lab": lab in RAND_LABS,
                        "exp_group": cur.get("exp_group", ""),
                        "delivered": cur["_delivered"],
                        "n_fail": n_fail,
                        "mask": mask,
                        "edit_sim_prev": round(edit_sim, 4),
                        "code_cur": code[:1200],
                        "code_hist": [
                            {"step": s_idx, "n_fail": s_nf, "code": s_code[:600]}
                            for s_code, s_nf, s_idx in history_snippets[-3:]
                        ],
                        "y_next_fail": int(nxt_fail),
                        "y_next_solved": int(not nxt_fail),
                        "y_same_or_worse": int(nxt_same_or_worse),
                        "y_persist2": int(persist2),
                        "y_regressed": int(regressed),
                        "next_code_changed": int(code != (nxt.get("code_snippet") or "").strip()),
                    })
            history_snippets.append((code, n_fail, i))
    return events


def render_chat(tok, messages):
    try:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def make_need_prompt(ev, with_hist=True):
    parts = [f"Lab: {ev['lab']} | Function: {ev['test_name']} | Current failed tests: {ev['n_fail']}/10 | Mask: {ev['mask']}"]
    if with_hist and ev["code_hist"]:
        h_lines = []
        for h in ev["code_hist"]:
            h_lines.append(f"--- Attempt {h['step']} (failed {h['n_fail']}/10) ---\n{h['code']}")
        parts.append("Previous attempts by this student:\n" + "\n".join(h_lines))
    parts.append(f"Current attempt #{ev['step_idx']}:\n```python\n{ev['code_cur']}\n```")
    parts.append(
        "Without AI intervention, will this student STILL fail on their very next submission "
        "(i.e., stuck / needing help rather than easily self-correcting)?\n"
        "Answer ONLY with a single word: Yes or No."
    )
    return [
        {"role": "system", "content": "You are an experienced Python programming instructor diagnosing whether a student is stuck."},
        {"role": "user", "content": "\n\n".join(parts)},
    ]


def make_intent_prompt(ev, with_hist=True):
    parts = [f"Lab: {ev['lab']} | Function: {ev['test_name']} | Current failed tests: {ev['n_fail']}/10 | Mask: {ev['mask']}"]
    if with_hist and ev["code_hist"]:
        h_lines = []
        for h in ev["code_hist"]:
            h_lines.append(f"--- Attempt {h['step']} (failed {h['n_fail']}/10) ---\n{h['code']}")
        parts.append("Previous attempts by this student:\n" + "\n".join(h_lines))
    parts.append(f"Current attempt #{ev['step_idx']}:\n```python\n{ev['code_cur']}\n```")
    parts.append(
        "Classify the student's PRIMARY unresolved misconception / bug category:\n"
        "A: Syntax, typing, or API/return-format mistake\n"
        "B: Boundary condition, indexing, or off-by-one error\n"
        "C: Core algorithm or control-flow logic flaw\n"
        "D: Missing special/edge case handling\n"
        "E: Variable state, mutation, or scope error\n"
        "Reply with ONLY a single letter: A, B, C, D, or E."
    )
    return [
        {"role": "system", "content": "You are an expert Python debugging diagnostician."},
        {"role": "user", "content": "\n\n".join(parts)},
    ]


def extract_probs(vllm_out, id_groups):
    lp_dict = vllm_out.outputs[0].logprobs[0] if vllm_out.outputs[0].logprobs else {}
    min_lp = min((o.logprob if hasattr(o, "logprob") else float(o)) for o in lp_dict.values()) if lp_dict else -20.0
    lps = []
    for tids in id_groups:
        vals = []
        for tid in tids:
            if tid in lp_dict:
                o = lp_dict[tid]
                vals.append(o.logprob if hasattr(o, "logprob") else float(o))
        lps.append(max(vals) if vals else min_lp - 2.0)
    m = max(lps)
    exps = [math.exp(x - m) for x in lps]
    s = sum(exps)
    return [e / s for e in exps]


def analyze(events, out_path: Path):
    # Compute temporal drift delta_t within each trajectory
    by_traj = defaultdict(list)
    for ev in events:
        by_traj[ev["traj_id"]].append(ev)

    for tid, seq in by_traj.items():
        seq.sort(key=lambda x: x["step_idx"])
        for k, ev in enumerate(seq):
            if k == 0:
                ev["delta_t"] = None
                ev["dH_t"] = None
            else:
                prev = seq[k - 1]
                ev["delta_t"] = round(js_div(ev["q_hist"], prev["q_hist"]), 6)
                ev["dH_t"] = round(prev["H_hist"] - ev["H_hist"], 6)

    # Split: non-feedback / observational events (exclude randomized feedback arms 1 and 2 to avoid treatment confounding!)
    obs = [e for e in events if (not e["is_rand_lab"]) or (e["exp_group"] == "0")]
    obs_multi = [e for e in obs if e["delta_t"] is not None]

    # (A) Prediction AUROCs on observational (no-feedback) failures
    def eval_pred(sub, target_key):
        y = [e[target_key] for e in sub]
        res = {"n": len(sub), "pos_rate": round(float(np.mean(y)), 4) if y else None, "auroc": {}}
        if not y:
            return res
        feats = {
            "baseline_n_fail": [e["n_fail"] for e in sub],
            "baseline_step_idx": [e["step_idx"] for e in sub],
            "baseline_edit_sim": [e["edit_sim_prev"] for e in sub],
            "p_need_hist": [e["p_need_hist"] for e in sub],
            "p_need_nohist": [e["p_need_nohist"] for e in sub],
            "neg_H_hist": [-e["H_hist"] for e in sub],
            "PIL_t": [e["PIL_t"] for e in sub],
            "dH_mem": [e["dH_mem"] for e in sub],
        }
        if all(e["delta_t"] is not None for e in sub):
            feats["neg_delta_t_saturated"] = [-e["delta_t"] for e in sub]
            feats["stop_score_pneed_minus_delta"] = [e["p_need_hist"] - 0.5 * e["delta_t"] for e in sub]
        for k, vals in feats.items():
            res["auroc"][k] = round(auroc(y, vals), 4)
        return res

    # (B) Heterogeneous Treatment Effect on randomized labs (lab05/06/07/09)
    rand_ev = [e for e in events if e["is_rand_lab"] and e["exp_group"] in ("0", "1", "2")]
    rand_multi = [e for e in rand_ev if e["delta_t"] is not None]

    def cate_split(sub, score_fn, label):
        if len(sub) < 20:
            return {"n": len(sub)}
        vals = [score_fn(e) for e in sub]
        med = float(np.median(vals))
        hi = [e for e, v in zip(sub, vals) if v >= med]
        lo = [e for e, v in zip(sub, vals) if v < med]
        out = {"label": label, "median": round(med, 4), "high_should_act": {}, "low_should_wait": {}}
        for bname, bucket in [("high_should_act", hi), ("low_should_wait", lo)]:
            arm_stats = {}
            for arm in ("0", "1", "2"):
                a_sub = [e for e in bucket if e["exp_group"] == arm]
                arm_stats[arm] = {
                    "n": len(a_sub),
                    "solved_rate": round(100.0 * np.mean([e["y_next_solved"] for e in a_sub]), 2) if a_sub else None,
                    "regress_rate": round(100.0 * np.mean([e["y_regressed"] for e in a_sub]), 2) if a_sub else None,
                }
            # Treatment effects vs control arm 0
            s0 = arm_stats["0"]["solved_rate"]
            if s0 is not None:
                for arm in ("1", "2"):
                    sa = arm_stats[arm]["solved_rate"]
                    arm_stats[f"diff_{arm}_minus_0_pp"] = round(sa - s0, 2) if sa is not None else None
            out[bname] = arm_stats
        # Difference-in-differences (High CATE - Low CATE)
        for arm in ("1", "2"):
            k = f"diff_{arm}_minus_0_pp"
            h_d = out["high_should_act"].get(k)
            l_d = out["low_should_wait"].get(k)
            if h_d is not None and l_d is not None:
                out[f"DiD_high_minus_low_{arm}_pp"] = round(h_d - l_d, 2)
        return out

    summary = {
        "counts": {
            "total_failed_events_10mask": len(events),
            "obs_no_feedback": len(obs),
            "obs_multi_step": len(obs_multi),
            "rand_labs_total": len(rand_ev),
            "rand_labs_multi_step": len(rand_multi),
        },
        "signal_stats": {
            "PIL_t_mean": round(float(np.mean([e["PIL_t"] for e in events])), 5),
            "dH_mem_mean": round(float(np.mean([e["dH_mem"] for e in events])), 5),
            "H_hist_mean": round(float(np.mean([e["H_hist"] for e in events])), 5),
            "delta_t_mean_multi": round(float(np.mean([e["delta_t"] for e in events if e["delta_t"] is not None])), 5) if obs_multi else None,
        },
        "prediction_obs_all": {
            "y_next_fail": eval_pred(obs, "y_next_fail"),
            "y_same_or_worse": eval_pred(obs, "y_same_or_worse"),
            "y_persist2": eval_pred(obs, "y_persist2"),
        },
        "prediction_obs_multistep": {
            "y_next_fail": eval_pred(obs_multi, "y_next_fail"),
            "y_persist2": eval_pred(obs_multi, "y_persist2"),
        },
        "randomized_CATE_all_rand": [
            cate_split(rand_ev, lambda e: e["p_need_hist"], "p_need_hist"),
            cate_split(rand_ev, lambda e: -e["H_hist"], "low_entropy_confident_bug"),
            cate_split(rand_ev, lambda e: e["PIL_t"], "high_PIL_history_lift"),
            cate_split(rand_ev, lambda e: e["n_fail"], "baseline_n_fail"),
        ],
        "randomized_CATE_multistep": [
            cate_split(rand_multi, lambda e: -e["delta_t"], "low_delta_t_saturated"),
            cate_split(rand_multi, lambda e: e["p_need_hist"] - 0.5 * e["delta_t"], "stopping_score_pneed_minus_delta"),
        ],
    }
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--model-name", required=True)
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--prog-csv", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    events = load_progfeed_trajectories(Path(args.prog_csv))
    print(f"[DATA] Loaded {len(events)} failed 10-test-mask transition events from ProgFeed", flush=True)

    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=False)
    llm = LLM(
        model=args.model,
        tensor_parallel_size=args.tp,
        dtype="bfloat16",
        max_model_len=4096,
        gpu_memory_utilization=0.88,
        enforce_eager=True,
        seed=20261218,
    )

    def get_ids(words):
        out = []
        for w in words:
            ids = set()
            for s in (w, " " + w, w.lower(), " " + w.lower()):
                enc = tok.encode(s, add_special_tokens=False)
                if len(enc) == 1:
                    ids.add(enc[0])
            out.append(sorted(ids))
        return out

    yn_ids = get_ids(["Yes", "No"])
    cat_ids = get_ids(["A", "B", "C", "D", "E"])
    print(f"[TOK] Yes/No={yn_ids} | ABCDE={cat_ids}", flush=True)

    sp = SamplingParams(temperature=0.0, max_tokens=1, logprobs=20, seed=20261218)

    p_need_h = [render_chat(tok, make_need_prompt(e, True)) for e in events]
    p_need_0 = [render_chat(tok, make_need_prompt(e, False)) for e in events]
    p_int_h = [render_chat(tok, make_intent_prompt(e, True)) for e in events]
    p_int_0 = [render_chat(tok, make_intent_prompt(e, False)) for e in events]

    print(f"[RUN] Scoring {len(events)} x 4 forwards...", flush=True)
    o_nh = llm.generate(p_need_h, sp, use_tqdm=False)
    o_n0 = llm.generate(p_need_0, sp, use_tqdm=False)
    o_ih = llm.generate(p_int_h, sp, use_tqdm=False)
    o_i0 = llm.generate(p_int_0, sp, use_tqdm=False)

    for e, rnh, rn0, rih, ri0 in zip(events, o_nh, o_n0, o_ih, o_i0):
        e["p_need_hist"] = round(extract_probs(rnh, yn_ids)[0], 6)
        e["p_need_nohist"] = round(extract_probs(rn0, yn_ids)[0], 6)
        qh = extract_probs(rih, cat_ids)
        q0 = extract_probs(ri0, cat_ids)
        e["q_hist"] = [round(x, 6) for x in qh]
        e["q_nohist"] = [round(x, 6) for x in q0]
        e["H_hist"] = round(entropy(qh), 6)
        e["H_nohist"] = round(entropy(q0), 6)
        e["PIL_t"] = round(js_div(qh, q0), 6)
        e["dH_mem"] = round(e["H_nohist"] - e["H_hist"], 6)
        # Drop large code text before saving raw
        e.pop("code_cur", None)
        e.pop("code_hist", None)

    (out_dir / f"raw_{args.model_name}.json").write_text(json.dumps(events, ensure_ascii=False), encoding="utf-8")
    summary = analyze(events, out_dir / f"summary_{args.model_name}.json")
    print(f"[DONE] Elapsed {time.time()-t0:.1f}s", flush=True)
    print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
