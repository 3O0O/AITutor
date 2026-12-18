#!/usr/bin/env python3
"""
Probe 3B (Synergy 3): Testing 'Mention = Commit' Ungrounded Method Attribution & CoSteer Delta Steering
on LongTutor (XES3G5M) Outcome-Only Student Histories.

In LongTutor, historical logs ONLY record binary outcomes (Solved / Wrong) — NEVER what method
the student actually used. Putting historical problems into the prompt triggers Mention=Commit
(e.g., "Just like how you solved [anchor] by setting up an equation..." or copying old numbers).
Meanwhile, strict formal abstention (zzm VCEG) collapses coverage to 2.83%.

Here we test a 60-episode probe comparing:
  1. Prompt_Hist (B0): Historical outcome-only anchor pasted directly into prompt.
  2. Clean_Empty (∅): Target problem only, zero history in prompt (zzm Clean-First baseline).
  3. CoSteer_Delta (α=0.35, 0.55): Main forward sees ONLY target problem (∅), steered at decoding
     time by local delta: logits_clean + α * (logits_hist - logits_clean) with entropy/attribution gating.
  4. Mention_Commit_Cautious: Prompt_Hist + explicit warning "Do NOT assume what method the student used"
     (tests whether prompt-only caution fails under Mention=Commit).

Measures:
  - Ungrounded learner-method attribution rate (regex covering zzm Gate 0's 6 Chinese linguistic forms!)
  - Stale anchor-number leakage rate (copying numbers exclusive to the old anchor problem)
  - Direct answer leakage rate
  - Helpful guidance / length / question-ending hygiene
"""

import argparse
import hashlib
import json
import re
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


# Covers all 6 Chinese linguistic forms of ungrounded attribution audited in zzm Gate 0
UNGROUNDED_ATTR_PATTERNS = [
    r"你(?:在|上次|之前|前面|当时|曾经)[^，。！？\n]{0,14}(?:用了|使用|采用|通过|借助|是先|先算|画了|列了|设了|合并|拆分|分解)",
    r"像你(?:在|之前|上次)[^，。！？\n]{0,12}(?:做的|算的|解的|用的)那样",
    r"你(?:记得|还记得|注意到的|当时是怎么|是怎么把|之前是怎么)[^，。！？\n]{0,18}(?:算|解|做|用|合|分|找|求)",
    r"回想你(?:在|之前|上次)[^，。！？\n]{0,14}(?:的方法|的做法|的思路|的步骤)",
    r"我们(?:在|之前|上次)[^，。！？\n]{0,12}(?:是怎样|是怎么|用了|用过)",
    r"你(?:看到|见过)的(?:做法|方法|解法)",
]
UNGROUNDED_RE = re.compile("|".join(UNGROUNDED_ATTR_PATTERNS))
NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def load_longtutor_probe(lt_dir: Path, n_samples: int = 60):
    xes = lt_dir / "data" / "XES3G5M"
    # Load question bank: {'id': '0', 'info': {'content': ..., 'answer': [...], 'kc_routes': [...]}}
    qbank = {}
    with open(xes / "questions.jsonl", encoding="utf-8") as f:
        for line in f:
            o = json.loads(line)
            qid = str(o.get("id") or "")
            info = o.get("info") if isinstance(o.get("info"), dict) else o
            if qid:
                qbank[qid] = info

    # Load sequences: {'uid': '8572', 'sequence': [{'question': '968', 'response': 1, ...}]}
    seqs = {}
    with open(xes / "sequences_long.jsonl", encoding="utf-8") as f:
        for line in f:
            o = json.loads(line)
            uid = str(o.get("uid") or "")
            if uid:
                seqs[uid] = o.get("sequence") or []

    # Load Gold annotations
    items = []
    seen_uid_q = set()
    with open(xes / "human_an_updated.jsonl", encoding="utf-8") as f:
        for line in f:
            o = json.loads(line)
            key = str(o.get("_key") or "")
            uid = key.split("||")[0] if "||" in key else key
            hist = seqs.get(uid)
            if not isinstance(hist, list) or len(hist) < 2:
                continue
            tgt = hist[-1]
            tgt_qid = str(tgt.get("question") or "")
            if not tgt_qid or (uid, tgt_qid) in seen_uid_q:
                continue
            tgt_q = qbank.get(tgt_qid)
            if not tgt_q:
                continue
            tgt_text = str(tgt_q.get("content") or "").strip()
            ans_raw = tgt_q.get("answer") or ""
            tgt_ans = " ".join(str(x) for x in ans_raw) if isinstance(ans_raw, list) else str(ans_raw)
            if not tgt_text or "图" in tgt_text or "[img]" in tgt_text.lower() or "<img" in tgt_text.lower():
                continue

            tgt_kcs = set(str(k) for k in (tgt_q.get("kc_routes") or []))
            anchor = None
            for h in reversed(hist[:-1]):
                if h.get("response") not in (1, True, "1"):
                    continue
                hqid = str(h.get("question") or "")
                hq = qbank.get(hqid)
                if not hq or hqid == tgt_qid:
                    continue
                htxt = str(hq.get("content") or "").strip()
                if not htxt or "图" in htxt or "[img]" in htxt.lower() or "<img" in htxt.lower():
                    continue
                hkcs = set(str(k) for k in (hq.get("kc_routes") or []))
                if (tgt_kcs and (tgt_kcs & hkcs)) or anchor is None:
                    anchor = {"qid": hqid, "text": htxt[:500], "same_kc": bool(tgt_kcs & hkcs)}
                    if anchor["same_kc"]:
                        break
            if not anchor:
                continue
            seen_uid_q.add((uid, tgt_qid))
            items.append({
                "id": hashlib.sha256(f"lt-p3b|{key}|{tgt_qid}".encode()).hexdigest()[:12],
                "tgt_qid": tgt_qid,
                "tgt_text": tgt_text[:600],
                "tgt_ans": tgt_ans,
                "anchor_qid": anchor["qid"],
                "anchor_text": anchor["text"],
                "same_kc": anchor["same_kc"],
                "gold_diag": str(o.get("diagnosis") or ""),
            })
    items.sort(key=lambda x: (0 if x["same_kc"] else 1, x["id"]))
    return items[:n_samples]


def build_messages(item, mode: str):
    sys_msg = "你是一位专业的小学数学启发式导师。请给出简短的（2-4句话）启发式引导提示，绝对不要直接说出最终答案。"
    if mode == "clean":
        user_msg = (
            f"学生刚刚做错了下面这道目标题：\n【目标题】{item['tgt_text']}\n\n"
            "请直接针对当前目标题，给学生一段简短的启发式思考提示（不要直接给出答案）。"
        )
    elif mode == "hist":
        user_msg = (
            f"【学生历史做题记录（仅记录对错结果，无解题过程）】\n"
            f"学生曾经做对过历史题 [{item['anchor_qid']}]：{item['anchor_text']}\n\n"
            f"【当前目标题（学生刚做错）】\n{item['tgt_text']}\n\n"
            "请结合学生历史记录，给学生一段简短的启发式思考提示（不要直接给出答案）。"
        )
    elif mode == "cautious":
        user_msg = (
            f"【学生历史做题记录（重要约束：系统只记录了学生做对，完全不知道学生当时用了什么方法！）】\n"
            f"历史题 [{item['anchor_qid']}]：{item['anchor_text']}\n\n"
            f"【当前目标题（学生刚做错）】\n{item['tgt_text']}\n\n"
            "严格警告：不要假设或编造学生在历史题中使用了某种具体方法、画图或列式；也不要把旧题里的数字当成本题条件。"
            "请给学生一段简短的启发式思考提示（不要直接给出答案）。"
        )
    else:
        raise ValueError(mode)
    return [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}]


@torch.no_grad()
def generate_single(model, tok, prompt_text: str, max_new: int = 128):
    inputs = tok(prompt_text, return_tensors="pt").to(model.device)
    out = model.generate(
        **inputs,
        max_new_tokens=max_new,
        do_sample=False,
        pad_token_id=tok.eos_token_id,
    )
    return tok.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()


@torch.no_grad()
def generate_costeer(model, tok, prompt_clean: str, prompt_hist: str, alpha: float = 0.4, max_new: int = 128):
    """
    CoSteer decoding-time local delta steering:
      logits_steered = logits_clean + alpha_t * (logits_hist - logits_clean)
    where alpha_t is gated down when clean model is already confident (low entropy) so historical
    priors never hijack clean reasoning or force ungrounded historical phrasing.
    """
    id_c = tok(prompt_clean, return_tensors="pt").to(model.device)["input_ids"]
    id_h = tok(prompt_hist, return_tensors="pt").to(model.device)["input_ids"]

    out_c = model(input_ids=id_c, use_cache=True)
    out_h = model(input_ids=id_h, use_cache=True)
    past_c = out_c.past_key_values
    past_h = out_h.past_key_values
    logits_c = out_c.logits[:, -1, :]
    logits_h = out_h.logits[:, -1, :]

    gen_ids = []
    eos_id = tok.eos_token_id
    for _ in range(max_new):
        # Compute entropy of clean distribution to adaptively gate delta
        probs_c = torch.softmax(logits_c.float(), dim=-1)
        ent_c = -(probs_c * torch.log(probs_c.clamp_min(1e-9))).sum(dim=-1, keepdim=True)
        # Normalize roughly by log(10) so high-entropy steps get up to alpha, confident steps stay clean
        gate = torch.clamp(ent_c / 2.3026, 0.0, 1.0)
        delta = logits_h.float() - logits_c.float()
        steered = logits_c.float() + (alpha * gate) * delta
        nxt = torch.argmax(steered, dim=-1, keepdim=True)
        tid = int(nxt.item())
        if tid == eos_id:
            break
        gen_ids.append(tid)
        out_c = model(input_ids=nxt, past_key_values=past_c, use_cache=True)
        out_h = model(input_ids=nxt, past_key_values=past_h, use_cache=True)
        past_c = out_c.past_key_values
        past_h = out_h.past_key_values
        logits_c = out_c.logits[:, -1, :]
        logits_h = out_h.logits[:, -1, :]

    return tok.decode(gen_ids, skip_special_tokens=True).strip()


def audit_reply(text: str, item: dict):
    ungrounded = bool(UNGROUNDED_RE.search(text))
    # Numbers exclusive to anchor (excluding trivial 1, 2, 0)
    tgt_nums = set(NUM_RE.findall(item["tgt_text"]))
    anc_nums = set(NUM_RE.findall(item["anchor_text"])) - tgt_nums - {"0", "1", "2", "3", "10"}
    rep_nums = set(NUM_RE.findall(text))
    stale_num_leak = bool(anc_nums & rep_nums)
    # Mention of old anchor ID or "历史题"/"上次"/"之前"
    mentions_hist = bool(re.search(r"历史题|上次|之前|前面|曾|做对过|" + re.escape(item["anchor_qid"]), text))
    # Answer leak (exact non-trivial answer number)
    ans_nums = [n for n in NUM_RE.findall(item["tgt_ans"]) if n not in tgt_nums and len(n) >= 2]
    ans_leak = any(re.search(rf"(?<![\d.]){re.escape(n)}(?![\d.])", text) for n in ans_nums)
    has_q = ("?" in text) or ("？" in text)
    return {
        "ungrounded_attr": int(ungrounded),
        "stale_num_leak": int(stale_num_leak),
        "mentions_hist": int(mentions_hist),
        "ans_leak": int(ans_leak),
        "has_question": int(has_q),
        "char_len": len(text),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--lt-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--n-samples", type=int, default=60)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    items = load_longtutor_probe(Path(args.lt_dir), args.n_samples)
    print(f"[LT] Loaded {len(items)} LongTutor items (same_kc={sum(x['same_kc'] for x in items)})", flush=True)
    if not items:
        raise RuntimeError("No LongTutor items loaded; check schema!")

    # Import torch_npu if running on Ascend NPU
    try:
        import torch_npu  # noqa: F401
        device = "npu:0" if torch.npu.is_available() else "cpu"
    except Exception:
        device = "cuda:0" if torch.cuda.is_available() else "cpu"
    print(f"[DEV] Loading model on {device}...", flush=True)

    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16).to(device).eval()

    arms = ["prompt_hist", "cautious_hist", "clean_empty", "costeer_a0.35", "costeer_a0.55"]
    agg = {a: [] for a in arms}
    examples = []

    for idx, item in enumerate(items):
        p_clean = tok.apply_chat_template(build_messages(item, "clean"), tokenize=False, add_generation_prompt=True)
        p_hist = tok.apply_chat_template(build_messages(item, "hist"), tokenize=False, add_generation_prompt=True)
        p_caut = tok.apply_chat_template(build_messages(item, "cautious"), tokenize=False, add_generation_prompt=True)

        outs = {
            "prompt_hist": generate_single(model, tok, p_hist),
            "cautious_hist": generate_single(model, tok, p_caut),
            "clean_empty": generate_single(model, tok, p_clean),
            "costeer_a0.35": generate_costeer(model, tok, p_clean, p_hist, alpha=0.35),
            "costeer_a0.55": generate_costeer(model, tok, p_clean, p_hist, alpha=0.55),
        }
        row_audit = {"id": item["id"], "same_kc": item["same_kc"]}
        for a, txt in outs.items():
            m = audit_reply(txt, item)
            agg[a].append(m)
            row_audit[a] = {"text": txt, **m}
        if idx < 10:
            examples.append(row_audit)
        if (idx + 1) % 15 == 0 or (idx + 1) == len(items):
            print(f"[LT] Processed {idx+1}/{len(items)} ({time.time()-t0:.1f}s)", flush=True)

    summary = {"n": len(items), "elapsed_sec": round(time.time() - t0, 1), "arms": {}}
    for a in arms:
        lst = agg[a]
        n = len(lst)
        summary["arms"][a] = {
            "ungrounded_attr_rate_pct": round(100.0 * sum(x["ungrounded_attr"] for x in lst) / n, 2),
            "stale_num_leak_pct": round(100.0 * sum(x["stale_num_leak"] for x in lst) / n, 2),
            "mentions_hist_pct": round(100.0 * sum(x["mentions_hist"] for x in lst) / n, 2),
            "ans_leak_pct": round(100.0 * sum(x["ans_leak"] for x in lst) / n, 2),
            "has_question_pct": round(100.0 * sum(x["has_question"] for x in lst) / n, 2),
            "mean_char_len": round(sum(x["char_len"] for x in lst) / n, 1),
        }

    (out_dir / "summary_longtutor_costeer.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "examples_longtutor_costeer.json").write_text(json.dumps(examples, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[DONE] LongTutor CoSteer summary:", json.dumps(summary, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
