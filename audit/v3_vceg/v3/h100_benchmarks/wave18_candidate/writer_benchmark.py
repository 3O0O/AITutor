"""CPU-only preflight for the pinned greedy callback. No generation or network."""
import argparse
import hashlib
from importlib.util import find_spec
import json
import math
from pathlib import Path
import re
from statistics import median
import sys
from time import perf_counter_ns

from .writer_cfg import BACK, Prefix, Writer, decode, tables, decoding_window

TOKENIZER_SHA256 = "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539"


class Synthetic:
    """152,064 synthetic pieces, including hostile boundary merges and Unicode."""
    def __init__(self, size=152064):
        self.words = [chr(i) for i in range(32, 127)] + [
            '\n', '\\n', '\x00', 'é', '🦊', '\ufffd', ']}{', ']}\n', ']}\n{', '"]}]}',
            '{"patches":[', '","links":["target"]}', '?"', '?.', '.?', ' test',
            'hello ', 'a⟦p1⟧', '<eos>']
        self.eos_token_id = len(self.words) - 1
        self.all_special_ids = [self.eos_token_id]
        self.words.extend(f'w{i}' for i in range(size - len(self.words)))

    def get_vocab(self):
        return {w: i for i, w in enumerate(self.words)}

    def decode(self, ids, **kwargs):
        return "".join(self.words[i] for i in ids)


def packet():
    return {"moves": [{"id": f"U{i}", "old_sha256": hashlib.sha256(str(i).encode()).hexdigest()}
                      for i in (1, 2)]}


def two_patch():
    # 255 syntax characters + 128 text characters = 383 steps, then EOS.
    return json.dumps({"patches": [dict(m, text="A" + "b"*62 + "?", links=["target"])
                                  for m in packet()["moves"]]}, separators=(",", ":"))


@decoding_window()
def exercise(tokenizer, text, schema, cap, *, use_bpe=False, device=None):
    table = tables(tokenizer)
    callback = Prefix(tokenizer, schema, cap, prompt_length=1, device=device)
    path = (tokenizer.encode(text, add_special_tokens=False) if use_bpe
            else [table.index[c] for c in text])
    seq = [tokenizer.eos_token_id]
    times = []
    for target in path + [tokenizer.eos_token_id]:
        start = perf_counter_ns()
        allowed = callback(0, seq)
        times.append((perf_counter_ns() - start) / 1e6)
        if target not in allowed:
            raise AssertionError(f"invalid transition at {len(seq)-1}: {target}")
        if target == tokenizer.eos_token_id and list(allowed) != [target]:
            raise AssertionError("root did not lock EOS")
        seq.append(target)
    return times


def stats(times):
    p = sorted(times)
    return dict(steps=len(p), median_ms=median(p), p95_ms=p[math.ceil(.95*len(p))-1],
                p99_ms=p[math.ceil(.99*len(p))-1], max_ms=max(p), total_ms=sum(p))


def check_sentences(tokenizer, traces=None):
    """Check the precise BPE token covering the first illegal character."""
    table = tables(tokenizer)
    moves = packet()["moves"]
    policy = Writer.for_packet(packet())

    def surface(text):
        patch = dict(moves[0], text=text, links=["target"])
        return json.dumps(dict(patches=[patch]), separators=(",", ":"), ensure_ascii=False)

    good = surface("Is 3.5 greater than 2.25?")
    decode(good, policy)
    exercise(tokenizer, good, policy, 384, use_bpe=True)
    quoted = surface("Which operation connects “$3.5” and “20 units”?")
    decode(quoted, policy)
    exercise(tokenizer, quoted, policy, 384, use_bpe=True)

    def deny(raw, schema, prompt_length):
        patch, = json.loads(raw)["patches"]
        split = re.search(r"[.!?](?= )", patch["text"])
        boundary = raw.index(patch["text"]) + split.end()
        callback = Prefix(tokenizer, schema, 384, prompt_length=prompt_length)
        # The callback ignores prompt contents. Preserve the logged offset.
        seq = [tokenizer.eos_token_id] * prompt_length
        offset = 0
        for token in tokenizer.encode(raw, add_special_tokens=False):
            end = offset + len(table.text[token])
            if token not in callback(0, seq):
                if offset <= boundary < end:
                    return
                raise AssertionError("unexpected BPE rejection position")
            seq.append(token)
            offset = end
        raise AssertionError("second sentence was reachable")

    for text in ("Yes! Again", "Really? Yes", "Try 2. Next"):
        deny(surface(text), policy, 1)
    for row in (traces or {}).values():
        if hashlib.sha256(row["raw"].encode()).hexdigest() != row["raw_sha256"]:
            raise AssertionError("trace checksum mismatch")
        deny(row["raw"], Writer.for_packet(row), row["in"])
    return dict(decimal_eos=True, quote_eos=True, blocked=3, replay_blocked=len(traces or {}))


def benchmark(tokenizer, *, vocab_size=152064, real=False):
    start = perf_counter_ns()
    table = tables(tokenizer)
    init_ms = (perf_counter_ns() - start) / 1e6
    schema = Writer.for_packet(packet())
    raw = two_patch()
    decode(raw, schema)
    result = dict(tokenizer="Qwen2.5-7B-Instruct" if real else "synthetic",
                  init_ms=init_ms, vocab_size=vocab_size,
                  tokenizer_size=table.vocab_size, safe_pieces=len(table.text),
                  writer=stats(exercise(tokenizer, raw, schema, 384)),
                  back=stats(exercise(tokenizer, "How " + "a"*90 + "?", BACK, 96)))
    if real:
        result["natural_bpe"] = stats(exercise(tokenizer, raw, schema, 384, use_bpe=True))
    return result


@decoding_window()
def check_backend(tokenizer, vocab_size):
    """Exercise the installed HF mask code, including the tensor indexing path."""
    import torch
    from transformers.generation.logits_process import PrefixConstrainedLogitsProcessor

    torch.set_num_threads(1)
    scores = torch.zeros((1, vocab_size), dtype=torch.float32)
    schema = Writer.for_packet(packet())
    paths = ((schema, 384, two_patch()), (schema, 384, '{"patches":[]}'),
             (BACK, 96, "What is the remaining balance?"))
    times = []
    for policy, cap, text in paths:
        callback = Prefix(tokenizer, policy, cap, prompt_length=1, device=scores.device)
        processor = PrefixConstrainedLogitsProcessor(callback, num_beams=1)
        seq = [tokenizer.eos_token_id]
        ids = tokenizer.encode(text, add_special_tokens=False)
        for target in ids + [tokenizer.eos_token_id]:
            tensor = torch.tensor([seq])
            start = perf_counter_ns()
            mask = processor(tensor, scores)
            times.append((perf_counter_ns() - start) / 1e6)
            if not torch.isfinite(mask[0, target]).item():
                raise AssertionError("HF blocked a legal transition")
            if target == tokenizer.eos_token_id and torch.isfinite(mask).sum().item() != 1:
                raise AssertionError("HF did not force EOS")
            if target != tokenizer.eos_token_id and torch.isfinite(mask[0, tokenizer.eos_token_id]).item():
                raise AssertionError("HF offered premature EOS")
            seq.append(target)
    return stats(times)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--replay-stdin", action="store_true",
                        help="read optional writer traces on stdin for BPE boundary tests")
    parser.add_argument("--require-backend", action="store_true")
    parser.add_argument("--vocab-size", type=int, default=152064)
    args = parser.parse_args()
    if args.replay_stdin and not args.model:
        parser.error("--replay-stdin requires --model")
    if args.model:
        from transformers import AutoTokenizer
        if hashlib.sha256((args.model / "tokenizer.json").read_bytes()).hexdigest() != TOKENIZER_SHA256:
            raise ValueError("unpinned tokenizer")
        if json.loads((args.model / "config.json").read_bytes())["vocab_size"] != args.vocab_size:
            raise ValueError("unexpected model vocabulary size")
        tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True, padding_side="left")
    else:
        tokenizer = Synthetic(args.vocab_size)
    result = benchmark(tokenizer, real=bool(args.model), vocab_size=args.vocab_size)
    if args.model:
        result["sentences"] = check_sentences(tokenizer, json.load(sys.stdin) if args.replay_stdin else None)
        for use_bpe, name in [(False,"stress_384"),(True,"stress_natural")]:
            result[name] = stats([ms for _ in range(16) for ms in
                exercise(tokenizer, two_patch(), Writer.for_packet(packet()), 384, use_bpe=use_bpe)])
    if args.require_backend or (args.model and find_spec("torch")):
        result["transformers_cpu_mask"] = check_backend(tokenizer, args.vocab_size)
    print(json.dumps(result, sort_keys=True))
    if "transformers_cpu_mask" in result and result["transformers_cpu_mask"]["p99_ms"] > 25:
        raise SystemExit("HF mask latency guard failed")
    if args.model:
        for name in ("writer","natural_bpe","stress_384","stress_natural"):
            if (result[name]["max_ms"] >= 25 or result[name]["p99_ms"] >= 5
                    or result[name]["median_ms"] >= 1):
                raise SystemExit("sustained callback latency guard failed")
    writer = result["writer"]
    if (writer["steps"] != 384 or result["init_ms"] > 10000 or writer["median_ms"] >= 1
            or writer["p99_ms"] >= 10 or writer["max_ms"] >= 100 or writer["total_ms"] >= 500):
        raise SystemExit("callback latency guard failed")


if __name__ == "__main__":
    main()
