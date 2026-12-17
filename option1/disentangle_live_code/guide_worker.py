"""S preparation exclusively through the resident 4.51.3 Qwen2.5 student."""
import time

from guide_logic import DIRECTIONS, request, finish
from protocol import RUN, digest, ids, require

STOP_IDS = [151645, 151643]
PARAMS = dict(do_sample=True, temperature=.7, top_p=.8, top_k=20,
              pad_token_id=151643, eos_token_id=STOP_IDS)


def unpack(tok, tokens, cap):
    require(0 < len(tokens) <= cap, "generation budget")
    end = next((i for i, t in enumerate(tokens) if t in STOP_IDS), len(tokens))
    finished = end < len(tokens)
    require(all(k == tok.pad_token_id for k in tokens[end+1:]), "unexpected padding")
    text = tok.decode(tokens[:end], skip_special_tokens=False, clean_up_tokenization_spaces=False)
    return dict(text=text, finished=finished, output_tokens=end+int(finished),
                output_sha256=digest(tokens[:end+int(finished)]))


def sample(model, tok, role, prompts, stats):
    import torch
    from greedy import no_overrides
    from runtime import drop_cache, stream
    cap = 96 if role == "guide" else 1024
    lengths = [len(ids(tok, p)) for p in prompts]
    order = sorted(range(len(prompts)), key=lengths.__getitem__, reverse=True)
    outputs = [None] * len(prompts)
    while order:
        require(not (RUN / "STOP").exists(), "guide interrupted")
        width = lengths[order[0]]
        require(width + cap <= 32768, "guide context")
        count = min(16, 49152 // (width + cap))
        batch, order = order[:count], order[count:]
        seqs = [prompts[i] for i in batch]
        seed = int(digest([42, role, seqs])[:15], 16)
        drop_cache()
        free, _ = torch.cuda.mem_get_info()
        # Preserve the original conservative budget for prefill and decoder intermediates.
        require(free/2**20 >= 4096 + 3072 + len(batch) * (.50*width + .25*cap),
                "insufficient 7B batch headroom")
        started = time.monotonic()
        x = tok(seqs, padding=True, truncation=False, add_special_tokens=False,
                return_tensors="pt").to("cuda")
        require(x.input_ids.shape == (len(batch), width), "7B input truncation")
        with torch.inference_mode(), stream(seed), no_overrides():
            y = generate_s(model, x, cap)
        require(y.shape[0] == len(batch), "7B generation cardinality")
        tails = y[:, width:].tolist()
        del y, x
        for j, i in enumerate(batch):
            outputs[i] = dict(**unpack(tok, tails[j], cap), role=role, slot=j, seed=seed,
                              batch=len(batch), width=width, input_tokens=lengths[i],
                              prompt_sha256=digest(prompts[i]))
        stats.append(dict(role=role, n=len(batch), seed=seed, width=width, steps=len(tails[0]),
                          seconds=time.monotonic()-started))
        require(torch.cuda.mem_get_info()[0] >= 4096 * 2**20, "7B batch reserve")
    return outputs


def generate_s(model, x, cap):
    # Qwen2.5 otherwise inherits the 1.05 repetition penalty used for live responses.
    from transformers import GenerationConfig
    cfg = GenerationConfig(**PARAMS, bos_token_id=151643, repetition_penalty=1., max_new_tokens=cap)
    return model.generate(**x, generation_config=cfg, use_model_defaults=False)


def render_s(tok, system, content):
    text = tok.apply_chat_template([dict(role="system", content=system),dict(role="user", content=content)],
                                   add_generation_prompt=True, tokenize=False)
    require(text.endswith("<|im_start|>assistant\n"), "7B guide template")
    return text


def synthesize(model, tok, rows, stats):
    require(len(rows) == 60 and all(set(r)=={"idx", "problem"} for r in rows), "S guide requests")
    def emit(role, prompts):
        return sample(model, tok, role, prompts, stats)
    trials = [emit(role, [render_s(tok, *request(role, r["problem"])) for r in rows])
              for role in DIRECTIONS]
    pairs = list(zip(*trials))
    prompts = [render_s(tok, *request("guide", r["problem"], p)) for r,p in zip(rows,pairs)]
    proposals = emit("guide", prompts)
    return {str(r["idx"]): finish(r["problem"], p, g, lambda s: len(ids(tok,s)))
            for r,p,g in zip(rows,pairs,proposals)}
