"""Run one resumable local-weight generation slice. The database retains raw outputs on Slurm."""

import argparse
import fcntl
import hashlib
import itertools
import json
import os
import re
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time

from .tasks import COUNTS, longtutor, mtb, public_text

H = Path(__file__).resolve().parent
# Keep even the inherited CLI defaults outside all production and frozen roots.
P = H / "development"


class Engine:
    def __init__(self, model, *, root=P, deadline=None):
        import torch
        from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

        self.model_id = model
        # Both verifier models and the writer share one slice deadline.
        self.deadline = deadline
        path = root / "models" / model
        flags = dict(local_files_only=True)
        self.tokenizer = AutoTokenizer.from_pretrained(
            path, padding_side="left", **flags
        )
        cfg = AutoConfig.from_pretrained(path, **flags)
        cls = AutoModelForCausalLM
        if "Qwen3_5ForConditionalGeneration" in cfg.architectures:
            from transformers import Qwen3_5ForConditionalGeneration

            cls = Qwen3_5ForConditionalGeneration
        precision = {"dtype" if cls != AutoModelForCausalLM else "torch_dtype": torch.bfloat16}
        self.model = (
            cls.from_pretrained(path, **precision, **flags)
            .eval()
            .to("cuda:0")
        )
        self.window = getattr(
            getattr(cfg, "text_config", cfg), "max_position_embeddings"
        )
        if self.tokenizer.pad_token_id is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        import ctypes
        import uuid

        driver = ctypes.CDLL("libcuda.so.1")
        device = ctypes.c_int()
        raw = (ctypes.c_ubyte * 16)()
        if (
            driver.cuInit(0)
            or driver.cuDeviceGet(ctypes.byref(device), 0)
            or driver.cuDeviceGetUuid_v2(ctypes.byref(raw), device)
        ):
            raise RuntimeError("CUDA UUID lookup failed")
        self.gpu_uuid = "GPU-" + str(uuid.UUID(bytes=bytes(raw)))
        import threading

        def telemetry():
            while True:
                monitor(self.gpu_uuid)
                time.sleep(15)

        threading.Thread(target=telemetry, daemon=True).start()

    def prompt(self, r):
        if "messages" in r:
            # Expose only the chat protocol fields to the tokenizer template.
            msgs = [
                {k: public_text(turn[k]) for k in ("role", "content")}
                for turn in r["messages"]
            ]
        elif r["chat"]:
            msgs = [
                dict(
                    role="user" if "Omni" in self.model_id else "system",
                    content=public_text(r["prompt"]),
                )
            ]
        else:
            return public_text(r["prompt"])
        return self.tokenizer.apply_chat_template(
            msgs,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking="think" in self.model_id,
        )

    def generate(self, prompts, cap, stops, *, sample=False, schema=None, max_time=None):
        import torch

        tok = self.tokenizer
        x = tok(
            prompts, add_special_tokens=False, padding=True, return_tensors="pt"
        ).to("cuda")
        if cap <= 0 or x.input_ids.size(1) + cap > self.window:
            raise ValueError("context overflow; no truncation allowed")
        opts = dict(do_sample=sample, max_new_tokens=cap, pad_token_id=tok.pad_token_id)
        if self.deadline is not None:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("generation slice expired")
            max_time = remaining if max_time is None else min(max_time, remaining)
        if max_time is not None:
            opts["max_time"] = max_time
        from contextlib import nullcontext
        from .writer_cfg import BACK, Writer, decoding_window
        constrained = isinstance(schema, Writer) or schema == BACK
        if constrained:
            if (len(prompts) != 1 or sample or stops or cap != (96 if schema == BACK else 384)
                    or isinstance(schema, Writer) and x.input_ids.size(1) > 4096):
                raise ValueError("constrained generation requires one bounded greedy request")
            opts.update(eos_token_id=tok.eos_token_id, forced_eos_token_id=None,
                        min_length=0, min_new_tokens=None, num_return_sequences=1)
        if schema is not None:
            from .port_grammar import allowed_tokens
            opts["prefix_allowed_tokens_fn"] = allowed_tokens(
                tok, schema, cap=cap, prompt_length=x.input_ids.size(1),
                device=getattr(x.input_ids, "device", None))
        if sample:
            opts.update(temperature=0.6, top_p=0.95)
        else:
            # Neutralize the checkpoint's sampling-only defaults for this call.
            # Preserve its EOS list and repetition penalty. Never mutate shared config.
            opts.update(num_beams=1, temperature=1.0, top_p=1.0, top_k=50)
        if stops and "think" not in self.model_id:
            opts.update(stop_strings=stops, tokenizer=tok)
        with torch.inference_mode(), (decoding_window() if constrained else nullcontext()):
            y = self.model.generate(**x, **opts)[:, x.input_ids.shape[1] :]
        if self.deadline is not None and time.monotonic() >= self.deadline:
            # Do not let timed-out generations enter a public cache.
            raise TimeoutError("generation slice expired")
        lengths = x.attention_mask.sum(1).tolist()
        ans = []
        eos = self.model.generation_config.eos_token_id
        eos = {eos} if isinstance(eos, int) else set(eos or ())
        for ids, n in zip(y.tolist(), lengths):
            if constrained:
                # No batch padding, no stop strings, no thinking markers or
                # whitespace cleanup. Only the final protocol EOS is removed.
                ended = bool(ids) and ids[-1] == tok.eos_token_id
                raw = tok.decode(ids[:-1] if ended else ids, skip_special_tokens=False,
                                 clean_up_tokenization_spaces=False)
                reason = "eos" if ended else ("length" if len(ids) >= cap else "stop_or_time")
                ans.append(dict(raw=raw, text=raw, token_ids=ids, input_tokens=n,
                                output_tokens=len(ids), finish_reason=reason))
                continue
            # Check before stripping padding. A checkpoint may also use PAD as EOS.
            finish = ("eos" if any(i in eos for i in ids) else
                      "length" if len(ids) >= cap else "stop_or_time")
            while ids and ids[-1] == tok.pad_token_id:
                ids.pop()
            raw = tok.decode(ids, skip_special_tokens=True)
            visible = (
                raw.split("</think>")[-1].strip() if "</think>" in raw else raw.strip()
            )
            if ("think" in self.model_id or "<think>" in raw) and "</think>" not in raw:
                visible = ""
            for stop in stops:
                visible = visible.split(stop, 1)[0]
            ans.append(
                dict(
                    raw=raw,
                    text=visible.strip(),
                    input_tokens=n,
                    output_tokens=len(ids),
                    finish_reason=finish,
                )
            )
        return ans


def monitor(uuid):
    args = [
        "nvidia-smi",
        "-i",
        uuid,
        "--query-gpu=uuid,memory.used,utilization.gpu",
        "--format=csv,noheader,nounits",
    ]
    obs = subprocess.run(args, capture_output=True, text=True)
    print(
        "gpu",
        uuid,
        obs.stdout.strip() if obs.returncode == 0 else "sample unavailable",
        flush=True,
    )


def visible_hint(text, tokenizer):
    """Deterministically enforce the shared two-sentence, 128-token dialogue surface."""
    sentences = re.split(r"(?<=[.!?。！？])\s+(?=\S)", text.strip(), maxsplit=2)
    surface = " ".join(sentences[:2])
    ids = tokenizer.encode(surface, add_special_tokens=False)
    if len(ids) > 128:
        surface = tokenizer.decode(ids[:128], skip_special_tokens=True).strip()
    return surface


def pending_batches(name, stream, engine, db, batch_size):
    batch = []
    for row in stream:
        prompt = engine.prompt(row)
        digest = hashlib.sha256(prompt.encode()).hexdigest()
        old = db.execute("SELECT prompt_sha FROM results WHERE key=?", (row["key"],)).fetchone()
        if old is not None:
            if old[0] != digest:
                raise ValueError("prompt changed on resume")
            continue
        batch.append((row, prompt, digest))
        if len(batch) == batch_size:
            yield name, batch
            batch = []
    if batch:
        yield name, batch


def interleave(streams):
    while streams:
        remaining = []
        for stream in streams:
            item = next(stream, None)
            if item is not None:
                yield item
                remaining.append(stream)
        streams = remaining


def run(args):
    if any(
        os.getenv(k) != "1"
        for k in (
            "HF_HUB_OFFLINE",
            "TRANSFORMERS_OFFLINE",
            "HF_DATASETS_OFFLINE",
            "HF_HUB_DISABLE_IMPLICIT_TOKEN",
        )
    ):
        raise RuntimeError("offline environment required")
    if args.track == "mtb" and args.arm != "direct":
        raise ValueError("unsupported MTB arm")
    if args.track == "lt" and args.arm not in ("B0", "strong"):
        raise ValueError("unsupported LT arm")
    root = P / "outputs" / args.track / args.model / args.arm
    root.mkdir(parents=True, exist_ok=True)
    lock = (root / "generation.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    db = sqlite3.connect(root / "generations.sqlite")
    db.execute(
        "CREATE TABLE IF NOT EXISTS results (key TEXT PRIMARY KEY, prompt_sha TEXT, record TEXT)"
    )
    engine = Engine(args.model)
    if args.track == "lt" and engine.window < 32768:
        raise ValueError("requires 32k context")
    if args.track == "lt":
        smoke_r = {
            "messages": [{"role": "user", "content": "Reply with the number 4."}]
        }
    else:
        smoke_r = {"chat": False, "prompt": "2+2="}
    smoke = engine.generate([engine.prompt(smoke_r)] * 5, 8, [])
    if len(smoke) != 5 or not all(x["raw"] if "think" in args.model else x["text"] for x in smoke):
        raise RuntimeError("empty five-row inference canary")
    print("five-row GPU smoke passed", flush=True)
    deadline = int(os.getenv("WAVE_DEADLINE", "0"))
    completed = 0
    with tempfile.TemporaryDirectory(dir="/tmp", ignore_cleanup_errors=True) as tmp:
        if args.track == "mtb":
            streams = [
                (k, mtb(P / "data/MathTutorBench", P / "data/mathtutorbench", k))
                for k in COUNTS
            ]
        else:
            streams = [
                (
                    "lt",
                    longtutor(
                        P / "src/longtutor_scripts",
                        P / "data/LongTutor/XES3G5M",
                        args.arm,
                        Path(tmp),
                    ),
                )
            ]
        for name, batch in interleave([pending_batches(n, s, engine, db, args.batch) for n, s in streams]):
            dialogue = name.startswith(("scaffolding", "pedagogy"))
            cap = (
                3000
                if name == "lt"
                else (128 if dialogue and "think" not in args.model else 2048)
            )

            gen = engine.generate(
                [b[1] for b in batch], cap, batch[0][0].get("stop", [])
            )
            with db:
                for (r, _, digest), g in zip(batch, gen):
                    record = {
                        k: v
                        for k, v in r.items()
                        if k not in ("prompt", "messages")
                    }
                    if dialogue:
                        visible = visible_hint(g["text"], engine.tokenizer)
                        g["visible_truncated"] = visible != g["text"]
                        g["text"] = visible
                    record.update(g)
                    db.execute(
                        "INSERT INTO results VALUES(?,?,?)",
                        (r["key"], digest, json.dumps(record, ensure_ascii=False)),
                    )
            completed += len(batch)
            print(
                time.strftime("%FT%T"),
                name,
                "new",
                completed,
                "last_key",
                r["key"],
                flush=True,
            )
            monitor(engine.gpu_uuid)
            if (args.limit and completed >= args.limit) or (
                deadline and time.time() >= deadline
            ):
                return
    count = db.execute("SELECT count(*) FROM results").fetchone()[0]
    assert count == (sum(COUNTS.values()) if args.track == "mtb" else 1000)
    (root / "complete.json").write_text(
        json.dumps({"rows": count, "model": args.model, "arm": args.arm})
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("track", choices=["mtb", "lt"])
    parser.add_argument("model")
    parser.add_argument("arm")
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--limit", type=int)
    run(parser.parse_args())
