#!/usr/bin/env python3
"""Day-0 Ascend 910B / NPU (or OpenAI-compatible vllm-ascend / MindIE) preflight verification.

Verifies without any CUDA-specific dependencies:
1. Environment, driver/CANN/torch/torch_npu versions.
2. Tokenizer & chat template SHA-256 fingerprint, EOS/EOT stop IDs, add_special_tokens check.
3. 20 short/medium/long prompts: greedy single-request vs batched-request determinism.
4. Candidate generation (K=6, T=0.6, top_p=0.95) deduplication rate & finish_reason audit.
5. Long-context stress test & realized output throughput (tok/s) for 72h budget planning.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any


def sha256_str(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_cmd(cmd: list[str]) -> str:
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, timeout=10)
        return out.decode("utf-8", errors="replace").strip()
    except Exception as exc:
        return f"UNAVAILABLE: {exc}"


def collect_env_info() -> dict[str, Any]:
    info: dict[str, Any] = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "ascend_smi": run_cmd(["npu-smi", "info"]),
    }
    for pkg in ("torch", "torch_npu", "transformers", "vllm", "vllm_ascend", "tokenizers"):
        try:
            mod = __import__(pkg)
            info[f"pkg_{pkg}"] = getattr(mod, "__version__", "installed")
        except Exception:
            info[f"pkg_{pkg}"] = None
    info["cann_home"] = os.environ.get("ASCEND_HOME_PATH") or os.environ.get("ASCEND_TOOLKIT_HOME")
    return info


def inspect_tokenizer(tokenizer_path: str | None) -> dict[str, Any]:
    if not tokenizer_path:
        return {"skipped": True, "reason": "no --tokenizer-path provided"}
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(tokenizer_path, local_files_only=True, trust_remote_code=False)
    sample_msgs = [
        {"role": "system", "content": "You are a concise math tutor."},
        {"role": "user", "content": "Solve 2x + 5 = 17. I got x = 11."},
        {"role": "assistant", "content": "Let us check what happens if we subtract 5 from both sides first."},
    ]
    chat_tmpl = getattr(tok, "chat_template", None) or ""
    rendered = tok.apply_chat_template(sample_msgs, tokenize=False, add_generation_prompt=True) if chat_tmpl else ""
    ids_add = tok(rendered, add_special_tokens=True)["input_ids"] if rendered else []
    ids_noadd = tok(rendered, add_special_tokens=False)["input_ids"] if rendered else []
    return {
        "tokenizer_class": tok.__class__.__name__,
        "vocab_size": len(tok),
        "eos_token": tok.eos_token,
        "eos_token_id": tok.eos_token_id,
        "pad_token": tok.pad_token,
        "pad_token_id": tok.pad_token_id,
        "bos_token": tok.bos_token,
        "bos_token_id": tok.bos_token_id,
        "chat_template_sha256": sha256_str(chat_tmpl) if chat_tmpl else None,
        "rendered_sample_sha256": sha256_str(rendered) if rendered else None,
        "duplicate_bos_when_add_special_tokens_true": (
            len(ids_add) >= 2 and ids_add[0] == ids_add[1] and ids_add[0] == tok.bos_token_id
        ),
        "len_add_special_true": len(ids_add),
        "len_add_special_false": len(ids_noadd),
    }


def build_20_prompts() -> list[dict[str, Any]]:
    prompts: list[dict[str, Any]] = []
    # 7 short, 7 medium, 6 long (~2500-3500 chars context)
    base_problems = [
        "A store sells 3 pens for 12 dollars. How much do 7 pens cost?",
        "Solve for x: 3(x - 2) + 4 = 19.",
        "A train travels 180 km in 2.5 hours. What is its average speed?",
        "Two numbers sum to 40 and differ by 12. Find both numbers.",
        "A rectangle has perimeter 54 cm and length 17 cm. Find its area.",
        "If 40% of a number is 28, what is 75% of that number?",
        "A tank fills at 15 L/min and drains at 6 L/min. How long to fill 270 L?",
    ]
    for i in range(20):
        prob = base_problems[i % len(base_problems)]
        if i < 7:
            bucket = "short"
            history = "Student: I am stuck. Can you help me start?"
        elif i < 14:
            bucket = "medium"
            history = "\n".join(
                [f"Turn {t} Student: I tried step {t} and got {t*3+1}. Is that right?\nTurn {t} Tutor: Check the arithmetic in step {t} and tell me what operation connects the given quantities." for t in range(1, 5)]
            )
        else:
            bucket = "long"
            history = "\n".join(
                [f"Turn {t} Student: I attempted method {t}, substituting {t+2} and checking whether the ratio stays constant across both parts of the problem.\nTurn {t} Tutor: Let us keep track of which intermediate quantity you derived yourself and verify the units before moving to the next step." for t in range(1, 13)]
            )
        prompts.append(
            {
                "id": f"preflight_{i:02d}_{bucket}",
                "bucket": bucket,
                "messages": [
                    {"role": "system", "content": "You are a Socratic math tutor. Do not give the final answer directly."},
                    {"role": "user", "content": f"Problem: {prob}\n\nDialogue so far:\n{history}\n\nGive one concise next hint."},
                ],
            }
        )
    return prompts


def openai_chat(base_url: str, api_key: str, payload: dict[str, Any]) -> dict[str, Any]:
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_openai_preflight(base_url: str, api_key: str, model: str, max_new_tokens: int) -> dict[str, Any]:
    prompts = build_20_prompts()
    run1_texts: list[str] = []
    run2_texts: list[str] = []
    finish_reasons: dict[str, int] = {}
    total_completion_tokens = 0
    t0 = time.perf_counter()

    # Pass 1: greedy
    for item in prompts:
        res = openai_chat(
            base_url,
            api_key,
            {
                "model": model,
                "messages": item["messages"],
                "temperature": 0.0,
                "max_tokens": max_new_tokens,
                "seed": 42,
            },
        )
        choice = res["choices"][0]
        run1_texts.append((choice["message"].get("content") or "").strip())
        fr = str(choice.get("finish_reason"))
        finish_reasons[fr] = finish_reasons.get(fr, 0) + 1
        total_completion_tokens += int(res.get("usage", {}).get("completion_tokens", 0))

    elapsed_greedy = time.perf_counter() - t0

    # Pass 2: repeat greedy for determinism check
    for item in prompts:
        res = openai_chat(
            base_url,
            api_key,
            {
                "model": model,
                "messages": item["messages"],
                "temperature": 0.0,
                "max_tokens": max_new_tokens,
                "seed": 42,
            },
        )
        run2_texts.append((res["choices"][0]["message"].get("content") or "").strip())

    exact_matches = sum(a == b for a, b in zip(run1_texts, run2_texts))

    # Pass 3: K=6 candidate sampling deduplication check on 5 prompts
    k_unique_counts: list[int] = []
    k_tokens = 0
    t1 = time.perf_counter()
    for idx in (0, 5, 10, 15, 19):
        cands: list[str] = []
        for k in range(6):
            res = openai_chat(
                base_url,
                api_key,
                {
                    "model": model,
                    "messages": prompts[idx]["messages"],
                    "temperature": 0.6,
                    "top_p": 0.95,
                    "max_tokens": max_new_tokens,
                    "seed": 1000 + idx * 10 + k,
                },
            )
            cands.append(" ".join((res["choices"][0]["message"].get("content") or "").split()))
            k_tokens += int(res.get("usage", {}).get("completion_tokens", 0))
        k_unique_counts.append(len(set(cands)))
    elapsed_k6 = time.perf_counter() - t1

    return {
        "mode": "openai",
        "model": model,
        "num_prompts": len(prompts),
        "greedy_exact_repeat_match": f"{exact_matches}/{len(prompts)}",
        "greedy_finish_reasons": finish_reasons,
        "greedy_total_completion_tokens": total_completion_tokens,
        "greedy_wall_seconds": round(elapsed_greedy, 3),
        "greedy_single_stream_tok_per_sec": round(total_completion_tokens / max(elapsed_greedy, 1e-6), 2),
        "k6_unique_counts_out_of_6": k_unique_counts,
        "k6_mean_unique_ratio": round(sum(k_unique_counts) / (6.0 * len(k_unique_counts)), 4),
        "k6_single_stream_tok_per_sec": round(k_tokens / max(elapsed_k6, 1e-6), 2),
    }


def run_torch_npu_preflight(model_path: str, max_new_tokens: int) -> dict[str, Any]:
    import torch
    import torch_npu  # noqa: F401
    from transformers import AutoModelForCausalLM, AutoTokenizer

    device = "npu:0" if hasattr(torch, "npu") and torch.npu.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(model_path, local_files_only=True, trust_remote_code=False)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token
    tok.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        local_files_only=True,
        torch_dtype=torch.bfloat16,
        trust_remote_code=False,
    ).to(device)
    model.eval()

    prompts = build_20_prompts()
    rendered = [
        tok.apply_chat_template(item["messages"], tokenize=False, add_generation_prompt=True)
        for item in prompts
    ]

    # Single-request greedy
    single_out: list[str] = []
    total_tokens = 0
    t0 = time.perf_counter()
    for text in rendered:
        inp = tok(text, return_tensors="pt", add_special_tokens=False).to(device)
        with torch.no_grad():
            gen = model.generate(
                **inp,
                do_sample=False,
                max_new_tokens=max_new_tokens,
                pad_token_id=tok.pad_token_id,
            )
        new_ids = gen[0, inp["input_ids"].shape[1] :]
        total_tokens += int(new_ids.shape[0])
        single_out.append(tok.decode(new_ids, skip_special_tokens=True).strip())
    elapsed_single = time.perf_counter() - t0

    # Batched greedy (batch_size=4)
    batch_out: list[str] = []
    batch_tokens = 0
    t1 = time.perf_counter()
    for start in range(0, len(rendered), 4):
        chunk = rendered[start : start + 4]
        inp = tok(chunk, return_tensors="pt", padding=True, add_special_tokens=False).to(device)
        with torch.no_grad():
            gen = model.generate(
                **inp,
                do_sample=False,
                max_new_tokens=max_new_tokens,
                pad_token_id=tok.pad_token_id,
            )
        prompt_len = inp["input_ids"].shape[1]
        for row in gen:
            new_ids = row[prompt_len:]
            batch_tokens += int((new_ids != tok.pad_token_id).sum().item())
            batch_out.append(tok.decode(new_ids, skip_special_tokens=True).strip())
    elapsed_batch = time.perf_counter() - t1

    exact_single_vs_batch = sum(a == b for a, b in zip(single_out, batch_out))
    return {
        "mode": "torch_npu",
        "device": device,
        "model_path": Path(model_path).name,
        "num_prompts": len(prompts),
        "single_vs_batch4_exact_match": f"{exact_single_vs_batch}/{len(prompts)}",
        "single_stream_tok_per_sec": round(total_tokens / max(elapsed_single, 1e-6), 2),
        "batch4_tok_per_sec": round(batch_tokens / max(elapsed_batch, 1e-6), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Day-0 Ascend 910B preflight checker")
    parser.add_argument("--mode", choices=["openai", "torch_npu", "env_only"], default="openai")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--api-key", default="EMPTY")
    parser.add_argument("--model", default="Qwen2.5-7B-Instruct")
    parser.add_argument("--model-path", default=None)
    parser.add_argument("--tokenizer-path", default=None)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    tok_path = args.tokenizer_path or args.model_path
    receipt: dict[str, Any] = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "env": collect_env_info(),
        "tokenizer": inspect_tokenizer(tok_path),
    }
    if args.mode == "openai":
        receipt["inference_check"] = run_openai_preflight(
            args.base_url, args.api_key, args.model, args.max_new_tokens
        )
    elif args.mode == "torch_npu":
        if not args.model_path:
            raise ValueError("--model-path is required when --mode torch_npu")
        receipt["inference_check"] = run_torch_npu_preflight(args.model_path, args.max_new_tokens)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote preflight receipt to {out_path}")


if __name__ == "__main__":
    main()
