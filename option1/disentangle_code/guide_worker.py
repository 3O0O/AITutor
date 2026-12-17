"""5.20.2-only Qwen3 preparation. No task files, grader, tutor, or student imports."""
import contextlib
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

from guide import MODEL, PINS, validate_public
from guide_logic import DIRECTIONS, request, finish
from protocol import ROOT, RUN, digest, ids, read, require, wire

PATH = Path(MODEL)
STOP_IDS = [151645, 151643]
PARAMS = dict(do_sample=True, temperature=.7, top_p=.8, top_k=20,
              pad_token_id=151643, eos_token_id=STOP_IDS)
CLOSED = "<think>\n\n</think>\n\n"


def render(tok, system, content, thinking=False):
    messages = [dict(role="system", content=system), dict(role="user", content=content)]
    text = tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False,
                                   enable_thinking=thinking)
    require(text.endswith("<|im_start|>assistant\n" + ("" if thinking else CLOSED)),
            "Qwen3 thinking template drift")
    return text


def inventory(full):
    require(PATH.is_dir() and PATH.resolve() == PATH, "Qwen3 path")
    index = read(PATH / "model.safetensors.index.json")
    shards = {f"model-{i:05d}-of-00008.safetensors" for i in range(1, 9)}
    require(index["metadata"]["total_size"] == 29536614400 and
            len(index["weight_map"]) == 443 and set(index["weight_map"].values()) == shards
            and {f.name for f in PATH.glob("*.safetensors")} == shards, "14B weight inventory")
    files = {}
    old = {} if full else read(PINS)["files"]
    for name in sorted(shards | {"config.json", "generation_config.json", "tokenizer.json",
                               "tokenizer_config.json", "vocab.json", "merges.txt",
                               "model.safetensors.index.json"}):
        path = PATH / name
        st = path.stat()
        require(path.is_file() and st.st_size > 0 and os.access(path, os.R_OK), "14B file " + name)
        if full or name not in shards:
            h = sha256()
            with path.open("rb") as f:
                for chunk in iter(lambda: f.read(2**22), b""):
                    h.update(chunk)
            sha = h.hexdigest()
        else:
            sha = old[name]["sha256"]
        files[name] = dict(size=st.st_size, mtime_ns=st.st_mtime_ns, sha256=sha)
        require(st.st_mtime_ns == path.stat().st_mtime_ns, "file changed while hashing")
    require(full or files == old, "Qwen3 metadata or shard drift")
    return files, index


def setup(full=False, cpu=True):
    import torch
    import transformers
    from transformers import AutoConfig, AutoTokenizer, AutoModelForCausalLM
    from safetensors import safe_open
    require(sys.prefix == str(ROOT / ".venv-omni") and transformers.__version__ == "5.20.2"
            and torch.__version__ == "2.6.0+cu124", "wrong guide environment")
    if cpu:
        require(os. environ.get("CUDA_VISIBLE_DEVICES") == "", "preflight must be CPU-only")
    files, index = inventory(full)
    tok = AutoTokenizer.from_pretrained(PATH, local_files_only=True, padding_side="left")
    cfg = AutoConfig.from_pretrained(PATH, local_files_only=True)
    require(cfg.architectures == ["Qwen3ForCausalLM"] and cfg.model_type == "qwen3"
            and cfg.max_position_embeddings == 40960 and cfg.num_hidden_layers == 40
            and cfg.num_key_value_heads == 8 and cfg.head_dim == 128 and tok.is_fast
            and (tok.eos_token_id, tok.pad_token_id) == tuple(STOP_IDS)
            and tok.padding_side == "left", "Qwen3 config or tokenizer")
    probe = render(tok, "Probe.", "Hello", True)
    closed = render(tok, "Probe.", "Hello")
    require(closed == probe + CLOSED and tok.decode(ids(tok, closed),
            clean_up_tokenization_spaces=False) == closed, "template tokenization")
    if cpu:
        with torch.device("meta"):
            model = AutoModelForCausalLM.from_config(cfg)
        shapes = {}
        for name in set(index["weight_map"].values()):
            with safe_open(PATH / name, framework="pt", device="cpu") as f:
                for key in f.keys():
                    tensor = f.get_slice(key)
                    require(index["weight_map"][key] == name and tensor.get_dtype() == "BF16",
                            "misindexed shard or dtype")
                    shapes[key] = tuple(tensor.get_shape())
        require(shapes == {k: tuple(v.shape) for k, v in model.state_dict().items()},
                "weight shape mismatch")
        smoke(tok)
    metadata = dict(path=MODEL, files=files, shards=8, tensors=len(index["weight_map"]),
                    weight_bytes=index["metadata"]["total_size"], context=cfg.max_position_embeddings,
                    architecture=cfg.architectures[0], tokenizer=type(tok).__name__,
                    transformers=transformers.__version__, torch=torch.__version__,
                    chat_template_sha256=digest(tok.chat_template), pad_token_id=tok.pad_token_id,
                    eos_token_id=tok.eos_token_id, thinking=False, closed_probe_sha256=digest(ids(tok, closed)),
                    open_probe_sha256=digest(ids(tok, probe)), generation=PARAMS, caps=[1024,1024,96])
    require(full or metadata == read(PINS), "14B model pin mismatch")
    return tok, metadata


def smoke(tok):
    """A tiny CPU Qwen3 exercises the real v5 sampling path with the 14B template and defaults."""
    import torch
    from transformers import Qwen3Config, Qwen3ForCausalLM, GenerationConfig
    cfg = Qwen3Config(vocab_size=151936, hidden_size=16, num_hidden_layers=1,
                      num_attention_heads=2, num_key_value_heads=1, head_dim=8,
                      intermediate_size=32, attn_implementation="sdpa")
    torch.manual_seed(42)
    m = Qwen3ForCausalLM(cfg).eval()
    m.generation_config = GenerationConfig.from_pretrained(PATH, local_files_only=True)
    prompts = [render(tok, *request(role, "What is the perimeter of a square?")) for role in DIRECTIONS]
    x = tok(prompts, padding=True, add_special_tokens=False, return_tensors="pt")
    require(x.attention_mask[0, 0] == 0 and x.attention_mask[:, -1].all(), "left padding")
    with torch.inference_mode():
        out = m.generate(**x, max_new_tokens=2, **PARAMS)
    require(out.shape == (2, x.input_ids.shape[1]+2) and
            torch.equal(x.input_ids, out[:, :-2]), "5.20.2 sampling")


def unpack(tok, tokens, cap):
    require(0 < len(tokens) <= cap, "generation budget")
    end = next((i for i, t in enumerate(tokens) if t in STOP_IDS), len(tokens))
    finished = end < len(tokens)
    require(all(k == tok.pad_token_id for k in tokens[end+1:]), "unexpected padding")
    text = tok.decode(tokens[:end], skip_special_tokens=False, clean_up_tokenization_spaces=False)
    return dict(text=text, finished=finished, output_tokens=end+int(finished),
                output_sha256=digest(tokens[:end+int(finished)]))


def sample(model, tok, role, prompts, stats, student=False):
    import torch
    cap = 96 if role == "guide" else 1024
    lengths = [len(ids(tok, p)) for p in prompts]
    order = sorted(range(len(prompts)), key=lengths.__getitem__, reverse=True)
    outputs = [None] * len(prompts)
    while order:
        require(not (RUN / "STOP").exists(), "guide interrupted")
        width = lengths[order[0]]
        require(width + cap <= (32768 if student else 40960), "guide context")
        count = min(16, 49152 // (width + cap))
        batch, order = order[:count], order[count:]
        seqs = [prompts[i] for i in batch]
        seed = int(digest([42, role, seqs])[:15], 16)
        torch.cuda.synchronize()
        if student:
            from runtime import drop_cache
            drop_cache()
        else:
            torch.cuda.empty_cache()
        free, total = torch.cuda.mem_get_info()
        # 160 KiB/token KV. Allow BF16 MLP/prefill intermediates and CUDA workspaces.
        require(free/2**20 >= 4096 + 3072 + len(batch) * (.50*width + .25*cap),
                "insufficient 14B batch headroom")
        started = time.monotonic()
        x = tok(seqs, padding=True, truncation=False, add_special_tokens=False,
                return_tensors="pt").to("cuda")
        require(x.input_ids.shape == (len(batch), width), "14B input truncation")
        with torch.inference_mode():
            if student:
                from runtime import stream
                from greedy import no_overrides
                with stream(seed), no_overrides():
                    y = generate_s(model, x, cap)
            else:
                torch.manual_seed(seed)
                y = model.generate(**x, max_new_tokens=cap, **PARAMS)
        require(y.shape[0] == len(batch), "14B generation cardinality")
        tails = y[:, width:].tolist()
        del y, x
        for j, i in enumerate(batch):
            outputs[i] = dict(**unpack(tok, tails[j], cap), role=role, slot=j, seed=seed,
                              batch=len(batch), width=width, input_tokens=lengths[i],
                              prompt_sha256=digest(prompts[i]))
        stats.append(dict(role=role, n=len(batch), seed=seed, width=width, steps=len(tails[0]),
                          seconds=time.monotonic()-started))
        require(torch.cuda.mem_get_info()[0] >= 4096 * 2**20, "14B batch reserve")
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


def synthesize(model, tok, rows, stats, student=False):
    render_fn = render_s if student else render
    def emit(role, prompts):
        return sample(model, tok, role, prompts, stats, student)
    trials = [emit(role, [render_fn(tok, *request(role, r["problem"])) for r in rows])
              for role in DIRECTIONS]
    pairs = list(zip(*trials))
    prompts = [render_fn(tok, *request("guide", r["problem"], p)) for r,p in zip(rows,pairs)]
    proposals = emit("guide", prompts)
    return {str(r["idx"]): finish(r["problem"], p, g, lambda s: len(ids(tok,s)))
            for r,p,g in zip(rows,pairs,proposals)}


def run(rows):
    import torch
    from transformers import AutoModelForCausalLM
    validate_public(rows)
    tok, pins = setup(cpu=False)
    require(torch.cuda.device_count() == 1 and "H100" in torch.cuda.get_device_name(), "14B hardware")
    free, total = torch.cuda.mem_get_info(0)
    require(free > (4096 + 32000)*2**20, "14B load headroom")
    model = AutoModelForCausalLM.from_pretrained(PATH, local_files_only=True, dtype=torch.bfloat16,
                attn_implementation="sdpa").eval().to("cuda:0")
    torch.cuda.synchronize()
    loaded = (total - torch.cuda.mem_get_info(0)[0])/2**20
    require(sum(p.numel()*p.element_size() for p in model.parameters()) == pins["weight_bytes"]
            and model.dtype == torch.bfloat16, "14B precision or residency")
    stats = []
    guides = synthesize(model, tok, rows, stats)
    peak = torch.cuda.max_memory_reserved()/2**20
    require(peak + 4096 <= free/2**20, "peak 14B reserve")
    return dict(guides=guides, summary=dict(loaded_mib=loaded, peak_reserved_mib=peak,
                model_sha256=digest(pins), batches=stats, pid=os.getpid()))


if __name__ == "__main__":
    require(__debug__ and sys.dont_write_bytecode and os. environ.get("HF_HUB_OFFLINE") == "1",
            "use isolated offline runtime")
    mode, = sys.argv[1:]
    require(mode in ("pin", "verify", "run"), "worker mode")
    with contextlib.redirect_stdout(sys.stderr):
        result = run(json.load(sys.stdin)) if mode == "run" else setup(mode == "pin")[1]
    print(wire(result), flush=True)
