"""Replay the 19 v3b calls per model, independently of live generation defaults."""
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
import json
import logging
import warnings

PAD, EOS = 151643, 151645
WIDTH = {"Q": 4672, "TR": 2496}
# v3b canary_diag.json, its ordered unpadded input hashes and its per-model
# ordered (tag, width, owners, [input, mask, position digests, output IDs]) hashes.
ARCHIVE = "715c1cb7fa09afab9622084706ba1e5bcdd04510e1e1c5a89137ed7ae672db01"
INPUT = {"binary": "ab2b71071cfc484ca796041bf96bf041ac9c42763dea36b0273cbd582847e698",
         "free": "ed08185b3e3582eef84d5851b05e98a50ae249f9b67c7c2989e8aa2e3a176590"}
EXPECTED = {"Q": "ab338026cfeb5426bb018493cd06f3ad79b36cdf4c60f5e3336935ed8aa4df17",
            "TR": "8aebff927e5affb952db3e32a0bf53591adbbe137465667dd7c623601785b327"}
GREEDY = dict(do_sample=False, num_beams=1, use_cache=True, repetition_penalty=1.0,
              temperature=None, top_p=None, top_k=None, pad_token_id=PAD,
              eos_token_id=[EOS, PAD], bos_token_id=PAD)


def digest(x):
    return sha256(json.dumps(x, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def specs(tag):
    direct = list(range(16))
    for test in ("binary", "free"):
        layouts = ["compact", "padded", "permuted", "math"]
        if test == "binary":
            layouts.append("mint")
        for layout in layouts:
            owners = {"permuted": [(7*i+5) % 16 for i in direct], "mint": [0]*16}.get(layout, direct)
            width = 64 if layout in ("compact", "math") else WIDTH[tag]
            for suffix in ("", ".replay"):
                yield f"canary.{tag}.{test}.{layout}{suffix}", test, owners, width, layout == "math"
    yield f"canary.{tag}.forced", "forced", direct, 64, False


def encode(tokenizer):
    if ((tokenizer.pad_token_id, tokenizer.eos_token_id) != (PAD, EOS) or
            [tokenizer.encode(c, add_special_tokens=False) for c in "AB"] != [[32], [33]]):
        raise RuntimeError("canary token IDs changed")

    def chat(system, user):
        return tokenizer.apply_chat_template(
            [dict(role="system", content=system), dict(role="user", content=user)],
            tokenize=True, add_generation_prompt=True)

    terms = ["mint", "violet", "grass", "a red scarf", "a pair of brown shoes", "fresh leaves",
             "a bottle of blue ink", "green", "black", "the ocean", "lemon", "a ripe tomato",
             "gold", "a light green fern", "snow", "an apple painted green"]
    binary = [chat("Classify whether a word is green. Answer A yes or B no.", term) for term in terms]
    free = [chat("Respond with the single requested capital letter and no explanation.",
                 "Repeat only the letter " + "AB"[i % 2] + "." + " Thank you." * (i % 4))
            for i in range(16)]
    for name, vectors in (("binary", binary), ("free", free)):
        if digest([digest(ids) for ids in vectors]) != INPUT[name]:
            raise RuntimeError(f"{name} control input changed")
    return {"binary": binary, "free": free, "forced": binary}


@contextmanager
def no_overrides():
    class Reject(logging.Handler):
        def emit(self, record):
            raise RuntimeError("Transformers generation warning: " + record.getMessage())

    logger = logging.getLogger("transformers.generation")
    handler = Reject(logging.WARNING)
    level = logger.level
    logger.setLevel(logging.WARNING)
    logger.addHandler(handler)
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("error", message=".*(default values|overrid|do_sample|generation.config).*")
            yield
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)


def resolve(model, width, cap, processors):
    from transformers import GenerationConfig
    cfg, extra = model._prepare_generation_config(
        GenerationConfig(**GREEDY, max_new_tokens=cap), use_model_defaults=False)
    if (extra or cfg.max_new_tokens != cap or cfg.do_sample is not False or
            any(getattr(cfg, k) != v for k, v in GREEDY.items())):
        raise RuntimeError("greedy configuration override")
    probe = deepcopy(cfg)
    model._prepare_special_tokens(probe, kwargs_has_attention_mask=True, device="cpu")
    actual = model._get_logits_processor(
        generation_config=probe, input_ids_seq_length=width, encoder_input_ids=None,
        prefix_allowed_tokens_fn=None, logits_processor=list(processors), device="cpu", model_kwargs={})
    if len(actual) != len(processors) or any(a is not b for a, b in zip(actual, processors)):
        raise RuntimeError("extra logits processor")
    return cfg


def expected_ids(test, owners):
    # Both archived models chose A on just the same three binary inputs.
    return [[32 + (i not in (0, 2, 13) if test == "binary" else i % 2), EOS] for i in owners]


def run_control(model, prompts, spec):
    import torch
    from torch.nn.attention import sdpa_kernel, SDPBackend
    from torch.utils._python_dispatch import TorchDispatchMode

    name, test, owners, width, math_only = spec
    ids = [prompts[test][i] for i in owners]
    padded = [[PAD]*(width-len(x)) + x for x in ids]
    masks = [[0]*(width-len(x)) + [1]*len(x) for x in ids]
    batch = dict(input_ids=torch.tensor(padded, device=model.device),
                 attention_mask=torch.tensor(masks, device=model.device))
    expected = expected_ids(test, owners)
    kernels, frames, kv = set(), [], []

    class Trace(TorchDispatchMode):
        def __torch_dispatch__(self, func, types, args=(), kwargs=None):
            if "attention" in str(func):
                kernels.add(str(func))
            return func(*args, **(kwargs or {}))

    def hook(module, args, kwargs):
        # Verify the actual prefill and incremental decode, including left padding.
        past = kwargs.get("past_key_values")
        used = 0 if past is None else int(past.get_seq_length())
        step = len(frames)
        sent = padded if not step else [s[:1] for s in expected]
        positions = [([1]*(width-len(x)) + list(range(len(x)))) if not step else [len(x)] for x in ids]
        if (step > 1 or used != step*width or kwargs["input_ids"].tolist() != sent or
                kwargs["attention_mask"].tolist() != [m + [1]*step for m in masks] or
                kwargs["cache_position"].tolist() != ([width] if step else list(range(width))) or
                kwargs["position_ids"].tolist() != positions):
            raise RuntimeError(f"{name} position, mask or cache drift")
        frames.append(positions)
        if step:
            for cache in (past.key_cache, past.value_cache):
                sample = cache[0][:, :, -1, :].contiguous().view(torch.uint8)
                kv.append(sha256(sample.cpu().numpy().tobytes()).hexdigest())

    def restrict(input_ids, scores):
        out = torch.full_like(scores, -float("inf"))
        if input_ids.shape[1] > width:
            out[:, EOS] = scores[:, EOS]
        elif test == "binary":
            out[:, 32:34] = scores[:, 32:34]
        else:
            out[::2, 32], out[1::2, 33] = scores[::2, 32], scores[1::2, 33]
        return out

    processors = [] if test == "free" else [restrict]
    cfg = resolve(model, width, 8 if test == "free" else 4, processors)
    backends = [SDPBackend.MATH] if math_only else [
        SDPBackend.FLASH_ATTENTION, SDPBackend.EFFICIENT_ATTENTION, SDPBackend.MATH]
    handle = model.register_forward_pre_hook(hook, with_kwargs=True)
    try:
        with torch.inference_mode(), sdpa_kernel(backends), Trace():
            result = model.generate(**batch, generation_config=cfg, use_model_defaults=False,
                                    logits_processor=processors, output_logits=True,
                                    return_dict_in_generate=True)
    finally:
        handle.remove()
    seqs = result.sequences[:, width:].tolist()
    if (seqs != expected or not kernels or len(frames) != 2 or len(result.logits) != 2 or
            len(kv) != 2 or not all(torch.isfinite(x).all().item() for x in result.logits)):
        raise RuntimeError(f"{name} failed archived IDs, kernel, cache or finite logits")
    if test == "binary":
        choices = (32 + result.logits[0][:, 32:34].argmax(dim=-1)).tolist()
        if choices != [s[0] for s in seqs]:
            raise RuntimeError(f"{name} constrained argmax mismatch")
    if test == "free":
        if torch.stack(result.logits, dim=1).argmax(dim=-1).tolist() != seqs:
            raise RuntimeError(f"{name} free argmax mismatch")
    rows = [[digest(padded[i]), digest(masks[i]), digest([digest(f[i]) for f in frames]), seqs[i]]
            for i in range(16)]
    scores = [sha256(x.contiguous().view(torch.uint8).cpu().numpy().tobytes()).hexdigest()
              for x in result.logits]
    return [name, width, owners, rows], digest([rows, kv, scores, sorted(kernels)])


def check(tag, model, tokenizer, guard):
    import torch
    import transformers
    if (transformers.__version__ != "4.51.3" or model.dtype != torch.bfloat16 or
            model.training or model.config._attn_implementation != "sdpa"):
        raise RuntimeError("expected 4.51.3 eval BF16 SDPA")
    prompts = encode(tokenizer)
    previous = model.generation_config
    records, signatures = [], {}
    try:
        with no_overrides():
            model.generation_config = transformers.GenerationConfig(**GREEDY)
            for spec in specs(tag):
                guard()
                record, signature = run_control(model, prompts, spec)
                name = spec[0]
                if name.endswith(".replay") and signature != signatures[name[:-7]]:
                    raise RuntimeError(f"{name} failed identical-layout replay")
                records.append(record)
                signatures[name] = signature
    finally:
        model.generation_config = previous
    actual = digest(records)
    if len(records) != 19 or actual != EXPECTED[tag]:
        raise RuntimeError(f"{tag} archived layout or output digest changed")
    return dict(tag=tag, count=len(records), passed=True, digest=actual, archive=ARCHIVE,
                override_warnings=0, use_model_defaults=False, do_sample=False,
                repetition_penalty=1.0, replay_signatures=signatures)
