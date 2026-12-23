#!/usr/bin/env python3
"""Day-0 Ascend engineering checks using synthetic prompts and redacted receipts."""
from __future__ import annotations

import argparse
from collections import Counter
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
from typing import Any
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cluster_runners"))
from common_vllm import (Q7, digest, hf_template_kwargs, render_hf_prompt, render_ids,
                         strict_json, think_leak)
sys.path.pop(0)


class CheckError(ValueError):
    """Fixed diagnostic messages with no input, output, path or endpoint values."""


def collect_env_info():
    info = dict(python=platform.python_version(), platform=platform.system(),
                cann_configured=bool(os.getenv("ASCEND_HOME_PATH") or os.getenv("ASCEND_TOOLKIT_HOME")))
    for pkg in ("torch", "torch_npu", "transformers", "vllm", "vllm_ascend", "tokenizers"):
        try:
            # Drop local build suffixes, which sometimes contain site-specific identifiers.
            version = metadata.version(pkg).partition("+")[0]
            info[f"pkg_{pkg}"] = version if re.fullmatch(r"[0-9][0-9.abrcdevpost]*", version) else None
        except metadata.PackageNotFoundError:
            info[f"pkg_{pkg}"] = None
    info["driver_version"] = None
    try:
        output = subprocess.check_output(["npu-smi", "info"], stderr=subprocess.DEVNULL, timeout=10)
        match = re.search(rb"Driver Version:\s*([0-9]+(?:\.[0-9]+)+)", output)
        if match:
            info["driver_version"] = match[1].decode("ascii")
    except (OSError, subprocess.SubprocessError):
        pass
    return info


def _hf_tokenizer(path):
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    jinja = Path(path) / "chat_template.jinja"
    if not getattr(tok, "chat_template", None) and jinja.is_file():
        tok.chat_template = jinja.read_text(encoding="utf-8")
    return tok


def _stops(tok, path):
    stops = {tok.eos_token_id}
    config = Path(path) / "generation_config.json"
    if config.is_file():
        eos = strict_json(config.read_text(encoding="utf-8")).get("eos_token_id", [])
        stops.update(eos if isinstance(eos, list) else [eos])
    stops.discard(None)
    if not stops or any(type(i) is not int or i < 0 for i in stops):
        raise CheckError("missing or invalid EOS/stop IDs")
    return sorted(stops)


def inspect_tokenizer(tokenizer_path: str | None, model: str | None = None):
    if not tokenizer_path:
        return {"status": "UNVERIFIED"}
    model = model or Path(tokenizer_path).name
    tok = _hf_tokenizer(tokenizer_path)
    probe = render_ids(tok, model, "Template probe")
    rendered = render_hf_prompt(tok, model, "Template probe")
    ids_add = tok.encode(rendered, add_special_tokens=True)
    return {
        "status": "PASS",
        "vocab_size": len(tok),
        "eos_token_id": tok.eos_token_id,
        "pad_token_id": tok.pad_token_id,
        "bos_token_id": tok.bos_token_id,
        "stop_ids": _stops(tok, tokenizer_path),
        "chat_template_sha256": digest(tok.chat_template),
        "rendered_sample_sha256": digest(rendered),
        "probe_hash": digest(probe),
        "duplicate_bos_when_add_special_tokens_true": (
            len(ids_add) >= 2 and ids_add[0] == ids_add[1] == tok.bos_token_id
        ),
        "len_add_special_true": len(ids_add),
        "len_add_special_false": len(probe),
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
                    {"role": "user", "content": f"You are a Socratic math tutor. Do not give the final answer directly.\nProblem: {prob}\n\nDialogue so far:\n{history}\n\nGive one concise next hint."},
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
        return strict_json(resp.read().decode("utf-8"))


def _check_response(response, cap):
    choices = response.get("choices") if isinstance(response, dict) else None
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise CheckError("missing or malformed choice")
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        raise CheckError("length termination")
    if choice.get("finish_reason") != "stop":
        raise CheckError("missing or unexpected finish reason")
    msg = choice.get("message")
    text = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise CheckError("empty completion")
    if think_leak(text) or msg.get("reasoning_content") or msg.get("reasoning"):
        raise CheckError("generated thinking leak")
    usage = response.get("usage")
    if not isinstance(usage, dict):
        raise CheckError("missing token accounting")
    prompt, generated = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if type(prompt) is not int or prompt <= 0 or type(generated) is not int or not 0 < generated <= cap:
        raise CheckError("missing or invalid prompt/completion token counts")
    total = usage.get("total_tokens", prompt + generated)
    if type(total) is not int or total != prompt + generated:
        raise CheckError("inconsistent total token count")
    return text, generated


def run_openai_preflight(base_url: str, api_key: str, model: str, max_new_tokens: int):
    prompts = build_20_prompts()
    failures = {}
    tokens = Counter()
    reasons = {"greedy": Counter(), "sampled": Counter()}

    def request(index, kind, seed, number):
        payload = dict(model=model, messages=prompts[index]["messages"], seed=seed,
                       max_tokens=max_new_tokens, temperature=0.0)
        kwargs = hf_template_kwargs(Path(model).name)
        if kwargs:
            payload["chat_template_kwargs"] = kwargs
        if kind == "sampled":
            payload.update(temperature=0.6, top_p=0.95)
        response = openai_chat(base_url, api_key, payload)
        try:
            text, count = _check_response(response, max_new_tokens)
        except CheckError as exc:
            failures[number] = str(exc)
            reasons[kind]["invalid"] += 1
            return None
        tokens[kind] += count
        reasons[kind]["stop"] += 1
        return text

    start = time.perf_counter()
    greedy = [request(i % 20, "greedy", 42, i + 1) for i in range(40)]
    elapsed_greedy = time.perf_counter() - start
    matches = sum(a is not None and a == b for a, b in zip(greedy[:20], greedy[20:]))

    start = time.perf_counter()
    unique = []
    for batch, index in enumerate((0, 5, 10, 15, 19)):
        sampled = [request(index, "sampled", 1000 + index * 10 + k, 41 + batch * 6 + k)
                   for k in range(6)]
        unique.append(len({" ".join(text.split()) for text in sampled if text is not None}))
    elapsed_sampled = time.perf_counter() - start
    return {
        "status": "FAIL" if failures or matches != 20 else "PASS",
        "mode": "openai", "model_digest": digest(model), "num_prompts": len(prompts),
        "checked_requests": 70, "failed_requests": failures,
        "greedy_exact_repeat_match": f"{matches}/20",
        "greedy_finish_reasons": reasons["greedy"],
        "greedy_total_completion_tokens": tokens["greedy"],
        "greedy_wall_seconds": round(elapsed_greedy, 3),
        "greedy_single_stream_tok_per_sec": round(tokens["greedy"] / max(elapsed_greedy, 1e-6), 2),
        "k6_finish_reasons": reasons["sampled"],
        "k6_total_completion_tokens": tokens["sampled"],
        "k6_unique_counts_out_of_6": unique,
        "k6_mean_unique_ratio": round(sum(unique) / 30, 4),
        "k6_single_stream_tok_per_sec": round(tokens["sampled"] / max(elapsed_sampled, 1e-6), 2),
    }


def _require_npu():
    import torch
    import torch_npu  # noqa: F401

    if not hasattr(torch, "npu") or not torch.npu.is_available():
        raise CheckError("NPU unavailable, cannot run native inference")
    return torch


def _generated_suffix(tok, ids, stops):
    """Ignore batch padding after the first EOS. Count that EOS once, even when PAD=EOS."""
    end = next((i for i, token in enumerate(ids) if token in stops), None)
    if end is None:
        raise CheckError("native length termination without EOS")
    if tok.pad_token_id in ids[:end] or any(t != tok.pad_token_id for t in ids[end + 1:]):
        raise CheckError("invalid native padding")
    suffix = ids[:end]
    if think_leak(tok.decode(suffix, skip_special_tokens=False)):
        raise CheckError("generated thinking leak")
    if not suffix or not tok.decode(suffix, skip_special_tokens=True).strip():
        raise CheckError("empty native completion")
    return ids[:end + 1]


def run_torch_npu_preflight(model_path: str, max_new_tokens: int):
    torch = _require_npu()  # Never construct an HF model on an unavailable device.
    from transformers import AutoModelForCausalLM

    device = "npu:0"
    name = Path(model_path).name
    tok = _hf_tokenizer(model_path)
    stops = _stops(tok, model_path)
    if tok.pad_token_id is None:
        tok.pad_token_id = stops[0]
    tok.padding_side = "left"
    prompts = build_20_prompts()
    inputs = [render_ids(tok, name, item["messages"][0]["content"]) for item in prompts]
    model = AutoModelForCausalLM.from_pretrained(
        model_path, local_files_only=True, torch_dtype=torch.bfloat16, trust_remote_code=False
    ).to(device)
    if model.device.type != "npu":
        raise CheckError("model did not bind to NPU")
    model.eval()

    def generate(batch_size):
        results = []
        start = time.perf_counter()
        for i in range(0, len(inputs), batch_size):
            chunk = inputs[i:i + batch_size]
            batch = tok.pad({"input_ids": chunk}, padding=True, return_attention_mask=True,
                            return_tensors="pt").to(device)
            with torch.no_grad():
                output = model.generate(**batch, do_sample=False, max_new_tokens=max_new_tokens,
                                        pad_token_id=tok.pad_token_id, eos_token_id=stops)
            width = batch["input_ids"].shape[1]
            if len(output) != len(chunk):
                raise CheckError("native batch size mismatch")
            results.extend(_generated_suffix(tok, row[width:].tolist(), stops) for row in output)
        elapsed = time.perf_counter() - start
        total = sum(map(len, results))
        return results, total, round(total / max(elapsed, 1e-6), 2)

    single, single_tokens, single_rate = generate(1)
    batched, batch_tokens, batch_rate = generate(4)
    matches = sum(a == b for a, b in zip(single, batched))
    return {
        "status": "PASS" if matches == len(inputs) else "FAIL",
        "mode": "torch_npu", "device": device, "model_digest": digest(name),
        "num_prompts": len(inputs), "stop_ids": stops,
        "single_vs_batch4_exact_match": f"{matches}/{len(inputs)}",
        "single_completion_tokens": single_tokens, "batch4_completion_tokens": batch_tokens,
        "single_stream_tok_per_sec": single_rate, "batch4_tok_per_sec": batch_rate,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["openai", "torch_npu", "env_only"], default="env_only")
    parser.add_argument("--base-url", default="http://localhost:8000/v1")
    parser.add_argument("--api-key", default=os.getenv("OPENAI_API_KEY", "EMPTY"))
    parser.add_argument("--model", help="served model ID (defaults to Qwen2.5-7B-Instruct)")
    parser.add_argument("--model-path", help="native HF checkpoint directory")
    parser.add_argument("--tokenizer-path", help="optional local service tokenizer or env-only probe")
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    receipt = dict(timestamp_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), mode=args.mode)
    for key in ("env", "npu", "tokenizer", "inference_check"):
        receipt[key] = {"status": "UNVERIFIED"}
    stage = "env"
    try:
        receipt["env"] = dict(collect_env_info(), status="PASS")
        tok_path = args.tokenizer_path or args.model_path
        if args.mode == "torch_npu":
            stage = "npu"
            if not args.model_path:
                raise CheckError("--model-path required in torch_npu mode")
            _require_npu()
            receipt["npu"] = {"status": "PASS"}
            stage = "tokenizer"
            if tok_path != args.model_path:
                raise CheckError("native tokenizer must come from the model checkpoint")
        stage = "tokenizer"
        name = (args.model or Q7) if args.mode == "openai" else (args.model if args.mode == "env_only" else None)
        receipt["tokenizer"] = inspect_tokenizer(tok_path, Path(name).name if name else None)
        stage = "inference_check"
        if args.max_new_tokens <= 0:
            raise CheckError("max-new-tokens must be positive")
        if args.mode == "openai":
            receipt[stage] = run_openai_preflight(args.base_url, args.api_key, name, args.max_new_tokens)
        elif args.mode == "torch_npu":
            receipt[stage] = run_torch_npu_preflight(args.model_path, args.max_new_tokens)
    except Exception as exc:
        # External exceptions can contain model paths, hostnames, request data or tokens.
        reason = str(exc) if isinstance(exc, CheckError) else "subsystem unavailable or invalid response"
        receipt[stage] = {"status": "FAIL", "reason": reason}

    statuses = {k: receipt[k]["status"] for k in ("env", "npu", "tokenizer", "inference_check")}
    failed = "FAIL" in statuses.values()
    receipt["status"] = "FAIL" if failed else statuses["inference_check"]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(statuses), file=sys.stderr if failed else sys.stdout)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
