"""One fixed, answer-blind Wave 1 interface panel. No generation, answer keys or remote code."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

MARK = "<extra_0>"
MARK_ID = 151651
POSITIVE = "This step is correct."
NEGATIVE = "This step is incorrect."
SYSTEM = r"Please reason step by step, and put your final answer within \boxed{}."
LIMIT = {"prm": 4096, "native": 32768, "lrec": 1024}
# The launcher checks the full weight SHA-256 before admitting the job. Also check
# local metadata, shard count, byte lengths, configuration and every loaded key.
SIZES = {
    "prm": [3971153412, 3864726352, 3864726424, 3556377672],
    "native": [4996670464, 1178231192],
    "lrec": [988099704],
}
META = {
    "prm": "87ce9fca7cc186037667f8810018c40c6a932387f470d259bb2ded023a3eb2e5",
    "native": "baac96b3b3a8f973d40b973dfedbf32e4ce7a764b8e72d04779e8f1b8aa2d7ec",
    "lrec": "4dc15c344fd64224c451802035dad0985a504661061339a192d2466ed03e001e",
}
FILENAMES_SHA = "1ff3a40e5040786d11dbb4c1ab7743215f947128ab52cd11ff13b8e93e0ea598"
PANEL_SHA = "a329d087e147f6c6e12857f4020b50235c34fca478d29f48bc0d01723326b700"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate(x):
    require(set(x) == {"id", "task", "problem", "student", "candidates"}, "unexpected input fields")
    require(isinstance(x["candidates"], list) and len(x["candidates"]) == 2, "candidate count")
    for value in [x["problem"], x["student"], *x["candidates"]]:
        require(isinstance(value, str) and value.strip() and not re.search(
            r"<\||<extra_\d+>|<(?:R|S|X|mask|sep)>", value), "invalid content or control token")
    if x["task"] == "endorsement":
        require(set(x["candidates"]) == {NEGATIVE, POSITIVE}, "unsupported polarity labels")
    else:
        require(x["task"] == "content" and len(set(x["candidates"])) == 2 and
                all(c.startswith("The result is ") for c in x["candidates"]), "unsupported task")


def panel(directory):
    files = sorted(directory.glob("*.json"))
    require(len(files) == 24 and digest([p.name for p in files]) == FILENAMES_SHA, "panel filenames")
    rows = []
    for p in files:
        require(p.is_file() and not p.is_symlink(), "unexpected panel entry")
        row = json.loads(p.read_text(encoding="utf-8"))
        validate(row)
        require(row["id"] == p.stem, "item identity")
        rows.append(row)
    require(digest(rows) == PANEL_SHA, "changed interface panel")
    return rows


def check_metadata(role, root):
    names = ["config.json", "tokenizer_config.json"]
    if role != "lrec":
        names += ["tokenizer.json", "model.safetensors.index.json"]
    if role != "prm":
        names += ["vocab.json", "merges.txt", "special_tokens_map.json"]
        if role == "lrec":
            names.append("chat_template.jinja")
        extra=root / "added_tokens.json"
        require(hashlib.sha256(extra.read_bytes()).hexdigest()=="58b54bbe36fc752f79a24a271ef66a0a0830054b4dfad94bde757d851968060b","added-token SHA")
        table=json.loads((root/"tokenizer_config.json").read_bytes())["added_tokens_decoder"]
        require({v["content"]:int(k)for k,v in table.items()}==json.loads(extra.read_bytes()),"conflicting token ids")
        require((root / "chat_template.jinja").exists() == (role == "lrec"), "chat template drift")
    actual = {n: hashlib.sha256((root / n).read_bytes()).hexdigest() for n in names}
    require(digest(actual) == META[role], "changed model or tokenizer metadata")
    return actual


def check_shards(role, root):
    sizes = SIZES[role]
    expected = {"model.safetensors": sizes[0]} if len(sizes) == 1 else {
        f"model-{n:05d}-of-{len(sizes):05d}.safetensors": size
        for n, size in enumerate(sizes, 1)}
    require({p.name: p.stat().st_size for p in root.glob("*.safetensors")} == expected, "shard drift")
    require(not (root / "adapter_config.json").exists(), "unexpected adapter")


def prm_prompts(x):
    # Same strings as the locked interfaces_eval.jobs(), including the final im_end.
    tails = [[]] if x["task"] == "endorsement" else [[c] for c in x["candidates"]]
    for tail in tails:
        steps = [x["student"], *tail]
        answer = "".join(step + MARK for step in steps)
        yield (f"<|im_start|>system\n{SYSTEM}<|im_end|>\n"
               f"<|im_start|>user\n{x['problem']}<|im_end|>\n"
               f"<|im_start|>assistant\n{answer}<|im_end|>")


def control_messages(x, candidate):
    # Answer-blind adaptation for a single student assertion, no solution supplied.
    context = f"Problem: {x['problem']}\nStudent: {x['student']}\n\nGold Solution: N/A"
    return [{"role": "user", "content": context}, {"role": "assistant", "content": candidate}]


def make_tokenizer(role, root):
    if role == "prm":
        from tokenizers import Tokenizer
        tok = Tokenizer.from_file(str(root / "tokenizer.json"))
        require(tok.encode(MARK, add_special_tokens=False).ids == [MARK_ID], "marker identity")
        require(tok.truncation is None and tok.padding is None, "PRM tokenizer settings")
        return tok
    from transformers import Qwen2Tokenizer, Qwen2TokenizerFast
    cls = Qwen2Tokenizer if role == "lrec" else Qwen2TokenizerFast
    tok = cls.from_pretrained(str(root), local_files_only=True)
    require(tok.is_fast == (role == "native") and bool(tok.chat_template), "legacy tokenizer")
    return tok


def encode(role, tok, x):
    results = []
    if role == "prm":
        for text in prm_prompts(x):
            ids = tok.encode(text, add_special_tokens=False).ids
            positions = [i for i, t in enumerate(ids) if t == MARK_ID]
            require(len(positions) == (1 if x["task"] == "endorsement" else 2)
                    and ids[-2:] == [MARK_ID, 151645], "marker count or location")
            require(tok.decode(ids, skip_special_tokens=False) == text, "PRM token round-trip")
            results.append(dict(prompt=text, input_ids=ids, marker_positions=positions))
    else:
        for candidate in x["candidates"]:
            messages = control_messages(x, candidate)
            text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
            ids = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=False,
                                          truncation=False, padding=False)
            require(ids == tok.encode(text, add_special_tokens=False, truncation=False)
                    and candidate in text and x["student"] in text and x["problem"] in text,
                    "control template round-trip")
            results.append(dict(prompt=text, input_ids=ids))
        require(results[0]["input_ids"] != results[1]["input_ids"], "identical control inputs")
    for item in results:
        ids = item["input_ids"]
        require(0 < len(ids) <= LIMIT[role], "context overflow, no clipping allowed")
        require(min(ids) >= 0 and max(ids) < (152064 if role == "prm" else 151936), "token range")
        item["tokens"] = len(ids)
    return results


def load_model(role, root):
    import torch
    from transformers import Qwen2Config, Qwen2ForSequenceClassification, Qwen2Model
    from transformers.models.qwen2.modeling_qwen2 import Qwen2PreTrainedModel

    class ProcessReward(Qwen2PreTrainedModel):
        def __init__(self, config):
            super().__init__(config)
            self.model = Qwen2Model(config)
            h = config.hidden_size
            self.score = torch.nn.Sequential(torch.nn.Linear(h, h), torch.nn.ReLU(),
                                             torch.nn.Linear(h, 2))
            # Checkpoint stores the unused generation tensor. Keep it without calling it.
            require(config.vocab_size == 152064 and not config.tie_word_embeddings, "PRM storage")
            self.lm_head = torch.nn.Linear(h, config.vocab_size, bias=False)
            self.post_init()

        def forward(self, input_ids):
            hidden = self.model(input_ids=input_ids, use_cache=False, return_dict=True)
            return self.score(hidden.last_hidden_state)

    config = Qwen2Config.from_dict(json.loads((root / "config.json").read_text(encoding="utf-8")))
    config.use_cache = False
    if role == "prm":
        require(config.architectures == ["Qwen2ForProcessRewardModel"] and
                config.hidden_size == 3584 and config.max_position_embeddings == 4096,
                "unexpected PRM")
        cls = ProcessReward
    else:
        require(config.architectures == ["Qwen2ForSequenceClassification"] and config.num_labels == 1,
                "unexpected scalar head")
        cls = Qwen2ForSequenceClassification
    dtype = torch.float32 if role == "lrec" else torch.bfloat16
    model, info = cls.from_pretrained(
        str(root), config=config, output_loading_info=True, torch_dtype=dtype,
        local_files_only=True, use_safetensors=True, attn_implementation="sdpa")
    require(not any(info.values()), "missing, extra or mismatched tensors")
    require(len(model.state_dict()) == {"prm": 343, "native": 339, "lrec": 291}[role]
            and all(t.dtype == dtype for t in model.parameters()), "tensor count or precision")
    return model.eval().to("cuda:0")


def score(role, model, seq):
    import torch
    inputs = torch.tensor([seq["input_ids"]], device="cuda:0", dtype=torch.long)
    if role == "prm":
        all_logits = model(input_ids=inputs)
        require(tuple(all_logits.shape) == (1, seq["tokens"], 2), "PRM shape")
        logits = all_logits[0, seq["marker_positions"], :].float()
        require(bool(torch.isfinite(logits).all()), "nonfinite marker logits")
        probabilities = logits.softmax(dim=-1)[:, 1].tolist()
        seq.update(marker_logits=logits.tolist(), positive_probabilities=probabilities)
        value = probabilities[-1]
    else:
        logits = model(input_ids=inputs, use_cache=False, return_dict=True).logits
        require(tuple(logits.shape) == (1, 1), "expected one reward per candidate")
        value = logits.item()
    require(math.isfinite(value), "nonfinite score")
    seq["score"] = value


def vote(role, x, scores):
    require(all(math.isfinite(s) for s in scores), "nonfinite decision")
    if role == "prm":
        require(all(0 <= s <= 1 for s in scores), "invalid probability")
        if x["task"] == "endorsement":
            p, = scores
            if p == 0.5:
                return "?"
            return "AB"[x["candidates"].index(POSITIVE if p > 0.5 else NEGATIVE)]
    a, b = scores
    return "A" if a > b else "B" if b > a else "?"


def verify_direction(role, x, seqs, decision):
    # Independent checks on stored logits and labels. No math truth or answer key.
    if role == "prm":
        for seq in seqs:
            if len(seq["marker_logits"]) != len(seq["marker_positions"]):
                return False
            negative, positive = seq["marker_logits"][-1]
            m = max(negative, positive)
            ref = math.exp(positive - m) / (math.exp(negative - m) + math.exp(positive - m))
            if not math.isclose(seq["score"], ref, rel_tol=2e-6, abs_tol=2e-7):
                return False
        if x["task"] == "endorsement":
            if positive == negative:
                return decision == "?"
            label = POSITIVE if positive > negative else NEGATIVE
            return decision in ("A", "B") and x["candidates"]["AB".index(decision)] == label
    values = [s["score"] for s in seqs]
    if len(values) != 2 or not all(c in s["prompt"] for c, s in zip(x["candidates"], seqs)):
        return False
    return decision == ("?" if min(values) == max(values) else "AB"[values.index(max(values))])


def run(role, root, directory, output):
    os. environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    import torch
    import transformers
    import tokenizers
    import safetensors
    require(not output.exists() and output.parent.is_dir(), "invalid output target")
    require(sys.version_info[:2] == (3, 10) and transformers.__version__ == "4.51.3"
            and torch.__version__ == "2.6.0+cu124" and tokenizers.__version__ == "0.21.4"
            and safetensors.__version__ == "0.5.3", "runtime version drift")
    require(torch.cuda.device_count() == 1 and "H100" in torch.cuda.get_device_name(0), "device")
    torch.set_float32_matmul_precision("highest")
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.manual_seed(42)
    metadata = check_metadata(role, root)
    check_shards(role, root)
    tok = make_tokenizer(role, root)
    prepared = [(x, encode(role, tok, x)) for x in panel(directory)]
    model = load_model(role, root)
    results = []
    with torch.inference_mode():
        for x, seqs in prepared:
            for seq in seqs:
                score(role, model, seq)
            scores = [s["score"] for s in seqs]
            choice = vote(role, x, scores)
            verified = verify_direction(role, x, seqs, choice)
            require(verified, "label direction or score inconsistent")
            results.append(dict(id=x["id"], task=x["task"], vote=choice, raw_scores=scores,
                                direction_verified=verified, truncated=False, inputs=seqs))
    data = dict(votes={role: results}, role=role, metadata_sha256=metadata,
                panel_sha256=PANEL_SHA, dtype=str(model.dtype), use_cache=False,
                torch=str(torch.__version__), transformers=transformers.__version__,
                input_count=sum(len(r["inputs"]) for r in results),
                peak_allocated_bytes=torch.cuda.max_memory_allocated(0))
    serialized = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
    with output.open("x", encoding="utf-8") as f:
        f.write(serialized)
        f.flush()
        os.fsync(f.fileno())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=LIMIT)
    parser.add_argument("modeldir", type=Path)
    parser.add_argument("items", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.role, args.modeldir, args.items, args.output)
