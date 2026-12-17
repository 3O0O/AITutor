"""Batched Qwen2.5 cold draws. Requires the pinned Transformers 4.51.3 runtime.

Each row gets its own stream, indexed by the continuation token position. The
conditional law uses the HF sampling processors in their native order. We draw
by inverse CDF instead of the batch-global torch.multinomial call. This does
not reproduce historical random sequences. Fixed logits and seeds are enough
to reproduce a draw; batch shape, padding and device can affect model logits.
"""
import random

import torch
from transformers import GenerationConfig
from transformers.generation.logits_process import (
    LogitsProcessor, LogitsProcessorList, RepetitionPenaltyLogitsProcessor,
    TemperatureLogitsWarper, TopKLogitsWarper, TopPLogitsWarper,
)

CAP, WINDOW = 800, 32768
PAD, EOS = 151643, (151645, 151643)
PENALTY, TEMPERATURE, TOP_K, TOP_P = 1.05, 0.6, 20, 0.95
DECODER = dict(
    max_new_tokens=CAP, max_position_embeddings=WINDOW, pad_token_id=PAD,
    eos_token_id=list(EOS), repetition_penalty=PENALTY, temperature=TEMPERATURE,
    top_k=TOP_K, top_p=TOP_P, sampling="per-draw CPython Random(seed), 53-bit U, "
    "HF 4.51.3 logits, fp32 softmax, token-ID order fp64 inverse CDF",
    padding_side="left", add_special_tokens=False, use_model_defaults=False,
)


def _uniforms(seeds, length, device):
    if not seeds or any(type(s) is not int or not 0 <= s < 2**63 for s in seeds):
        raise ValueError("expected a nonempty list of 63-bit integer seeds")
    if len(set(seeds)) != len(seeds):
        raise ValueError("duplicate draw seed")
    # Seed *once* per row. CPython consumes the full integer, including high bits.
    streams = [random.Random(s) for s in seeds]
    return torch.tensor([[r.random() for r in streams] for _ in range(length)],
                        dtype=torch.float64, device=device)


def _filters():
    return LogitsProcessorList([
        RepetitionPenaltyLogitsProcessor(PENALTY),
        TemperatureLogitsWarper(TEMPERATURE),
        TopKLogitsWarper(TOP_K),
        TopPLogitsWarper(TOP_P),
    ])


class _SeededDraw(LogitsProcessor):
    def __init__(self, seeds, width, cap, device):
        self.uniforms = _uniforms(seeds, cap, device)
        self.width = width
        self.filters = _filters()
        self.invalid = torch.zeros((), dtype=torch.bool, device=device)

    def __call__(self, input_ids, scores):
        step = input_ids.size(1) - self.width
        if not 0 <= step < self.uniforms.size(0) or scores.size(0) != self.uniforms.size(1):
            raise RuntimeError("unexpected generation step or row count")
        warped = self.filters(input_ids, scores.float())
        # Keep HF's handling of ties at the k-th logit, even when >k survive.
        cdf = warped.softmax(dim=-1).cumsum(-1, dtype=torch.float64)
        threshold = self.uniforms[step, :, None] * cdf[:, -1:]
        # right=True skips zero-mass bins even when U is exactly 0.
        pick = torch.searchsorted(cdf, threshold, right=True)
        self.invalid.logical_or_((~torch.isfinite(threshold) | (pick >= cdf.size(1))).any())
        # Avoid a device assertion for invalid rows; reject the entire batch after
        # generation. No host sync, per-step RNG calls or per-row GPU launches.
        return warped.fill_(-torch.inf).scatter_(1, pick.clamp_max_(cdf.size(1) - 1), 0.)


def _decode(tokenizer, tokens):
    # PAD is also a valid stop. Count a sampled EOS, never the post-stop padding.
    stop = next((i + 1 for i, t in enumerate(tokens) if t in EOS), None)
    if stop is None and len(tokens) != CAP:
        raise RuntimeError("early stop without EOS")
    if stop is not None and any(t != PAD for t in tokens[stop:]):
        raise RuntimeError("non-padding after EOS")
    ids = tokens[:stop]
    raw = tokenizer.decode(ids, skip_special_tokens=True)
    # Match h100_benchmarks/run.py's visible text for the non-thinking student.
    text = raw.split("</think>")[-1].strip()
    if "<think>" in raw and "</think>" not in raw:
        text = ""
    return dict(text=text, n_tokens=len(ids), truncated=stop is None)


@torch.inference_mode()
def generate(model, tokenizer, prompts, seeds):
    """Draw one answer per fully rendered prompt. Any failure aborts the batch."""
    if not prompts or len(prompts) != len(seeds) or any(
            not isinstance(p, str) or not p.strip() for p in prompts):
        raise ValueError("missing or unpaired prompts")
    saved = model.generation_config
    if (model.training or model.config.max_position_embeddings != WINDOW
            or tokenizer.padding_side != "left" or tokenizer.pad_token_id != PAD
            or (saved.repetition_penalty, saved.top_k, saved.eos_token_id)
            != (PENALTY, TOP_K, list(EOS))):
        raise ValueError("student generation settings drift")
    batch = tokenizer(prompts, add_special_tokens=False, padding=True,
                      truncation=False, return_tensors="pt").to(model.device)
    width = batch.input_ids.size(1)
    if not width or width + CAP > WINDOW:
        raise ValueError("invalid context length; no truncation allowed")
    draw = _SeededDraw(seeds, width, CAP, model.device)
    # We have already sampled by the time HF sees the scores. Supply exactly
    # one finite logit per row so the final argmax simply returns that draw.
    # Fresh config prevents double application of native sampling processors.
    cfg = GenerationConfig(
        do_sample=False, max_new_tokens=CAP, pad_token_id=PAD, eos_token_id=list(EOS),
        use_cache=True, num_beams=1,
    )
    out = model.generate(**batch, generation_config=cfg, use_model_defaults=False,
                         logits_processor=LogitsProcessorList([draw]))
    if draw.invalid.item() or out.ndim != 2 or out.size(0) != len(prompts):
        raise RuntimeError("invalid probability or output batch")
    return [_decode(tokenizer, row) for row in out[:, width:].tolist()]
