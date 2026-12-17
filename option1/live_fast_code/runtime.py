"""Native EduardoRL text surface with separate, reproducible sampling streams."""
from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace
import sys
from protocol import CAP, H, NAMES, ROOT, digest, groups, ids, require, seed


def native():
    if str(H) not in sys.path:
        sys.path.append(str(H))
    from run import Engine
    return Engine


def environment(tag):
    import torch
    import transformers
    omni = tag == "E"
    expected = ROOT / (".venv-omni" if omni else ".venv")
    require(sys.prefix == str(expected) and transformers.__version__ == ("5.20.2" if omni else "4.51.3")
            and torch.__version__ == "2.6.0+cu124", "runtime drift")
    return dict(transformers=transformers.__version__, torch=torch.__version__, env=sys.prefix)


def tokenizer(tag):
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(ROOT / "models" / NAMES[tag], padding_side="left",
                                        local_files_only=True)
    require(tok.pad_token_id is not None, "missing native pad")
    return tok


def trim_cache(required=0):
    """Only return unused allocator blocks. No dummy retention or retries."""
    import torch
    import watch
    torch.cuda.synchronize()
    if torch.cuda.mem_get_info()[0] < (required + 4096) * 2**20:
        drop_cache()
    return watch.room(required)


def drop_cache():
    import torch
    import watch
    torch.cuda.synchronize()
    watch.before_free((torch.cuda.memory_reserved() - torch.cuda.memory_allocated()) / 2**20)
    torch.cuda.empty_cache()


def working_mib(rows, width, cap):
    # BF16 KV is 56 KiB/token for Qwen2.5 7B. Allow extra prefill/MLP and decode work.
    return int(2304 + rows * (width * .175 + cap * .080))


@contextmanager
def stream(value):
    import torch
    with torch.random.fork_rng(devices=[0]):
        torch.manual_seed(value)
        yield


class Pad:
    def __init__(self, tok, width):
        self.tok, self.width = tok, width

    def __getattr__(self, name):
        return getattr(self.tok, name)

    def __call__(self, *args, **kwargs):
        kwargs.update(padding="max_length", max_length=self.width, truncation=False)
        x = self.tok(*args, **kwargs)
        require(x.input_ids.shape[1] == self.width, "post layout")
        return x


class Sampler:
    """Observe exact student I/O for controls without changing native text handling."""
    def __init__(self, model, capture, omni=False):
        self.model, self.capture, self.omni = model, capture, omni

    def generate(self, **kwargs):
        import torch
        require(kwargs["do_sample"] and (kwargs["temperature"], kwargs["top_p"]) == (.6, .95),
                "sampling policy changed")
        if self.capture is not None:
            self.capture["input"] = kwargs["input_ids"].tolist()
            self.capture["mask"] = kwargs["attention_mask"].tolist()
        # Passing the model's saved sampling configuration explicitly keeps native
        # repetition_penalty and top_k, independent of previous greedy controls.
        if not self.omni:  # 5.x removed use_model_defaults and forbids mixing styles.
            kwargs.update(generation_config=deepcopy(self.model.generation_config), use_model_defaults=False)
        out = self.model.generate(**kwargs)
        if self.capture is not None:
            self.capture["output"] = out[:, kwargs["input_ids"].shape[1]:].tolist()
        require(out.ndim == 2 and out.dtype == torch.long, "unexpected output")
        return out


class Agent:
    def __init__(self, tag, check=False):
        import torch
        from transformers import AutoConfig, AutoModelForCausalLM, GenerationConfig
        self.tag, self. env = tag, environment(tag)
        self.model_id = NAMES[tag]
        path = ROOT / "models" / self.model_id
        self.tokenizer = tokenizer(tag)
        cfg = AutoConfig.from_pretrained(path, local_files_only=True)
        self.window = getattr(cfg, "text_config", cfg).max_position_embeddings
        cls = AutoModelForCausalLM
        if tag == "E":
            from transformers import Qwen3_5ForConditionalGeneration
            cls = Qwen3_5ForConditionalGeneration
        self.saved = GenerationConfig.from_pretrained(path, local_files_only=True)
        if tag != "E":
            require((self.saved.repetition_penalty, self.saved.top_k, self.saved.eos_token_id) ==
                    (1.05, 20, [151645, 151643]), "native generation settings")
        if check:
            from safetensors import safe_open
            from transformers import Qwen2ForCausalLM
            with torch.device("meta"):
                model = cls(cfg) if tag == "E" else cls.from_config(cfg)
            model.generation_config = self.saved
            self.check_sampling(model)
            shapes = {}
            for part in path.glob("*.safetensors"):
                with safe_open(part, framework="pt", device="cpu") as f:
                    shapes.update({k: tuple(f.get_slice(k).get_shape()) for k in f.keys()})
            for k, value in model.state_dict().items():
                if k == "lm_head.weight" and tag == "E" and k not in shapes:
                    continue
                require(tuple(value.shape) == shapes[k], "weight shape " + k)
            self. env.update(weights=len(shapes), window=self.window)
            return
        require(torch.cuda.device_count() == 1 and "H100" in torch.cuda.get_device_name(), "need one H100")
        trim_cache(13000 if tag == "E" else 17408)
        flags = (dict(dtype=torch.bfloat16) if tag == "E" else
                 dict(torch_dtype=torch.bfloat16, attn_implementation="sdpa"))
        self.model = cls.from_pretrained(path, local_files_only=True, **flags).eval().to("cuda:0")
        require(self.model.dtype == torch.bfloat16, "precision drift")
        self.check_sampling(self.model)
        trim_cache()

    def check_sampling(self, model):
        params = dict(max_new_tokens=4192, temperature=.6, top_p=.95,
                      do_sample=True, pad_token_id=self.tokenizer.pad_token_id)
        if self.tag == "E":
            actual, _ = model._prepare_generation_config(None, **params)
            expected = (1., 50, 248046)
        else:
            actual, _ = model._prepare_generation_config(self.saved, use_model_defaults=False, **params)
            expected = (1.05, 20, [151645, 151643])
        require(all(getattr(actual, k) == v for k, v in params.items()) and
                (actual.repetition_penalty, actual.top_k, actual.eos_token_id) == expected,
                "sampling settings drift")

    def render(self, messages):
        return native().prompt(self, {"messages": messages})

    def sample(self, prompts, cap, value, width=None, capture=None):
        import watch
        from greedy import no_overrides
        watch.guard()
        tok = self.tokenizer
        n = max(len(ids(tok, p)) for p in set(prompts))
        require(n <= (width or n) and (width or n) + cap <= self.window, "context overflow")
        if self.tag != "E":
            cfg = self.model.generation_config
            require((cfg.repetition_penalty, cfg.top_k, cfg.eos_token_id) ==
                    (1.05, 20, [151645, 151643]), "sample configuration contamination")
        trim_cache(working_mib(len(prompts), width or n, cap))
        engine = SimpleNamespace(tokenizer=Pad(tok, width) if width else tok, window=self.window,
                                 model_id=self.model_id, model=Sampler(self.model, capture, self.tag == "E"))
        with stream(value), no_overrides():
            rows = native().generate(engine, prompts, cap, [], sample=True)
        require(len(rows) == len(prompts) and all(0 <= r["output_tokens"] <= cap for r in rows),
                "incomplete native batch")
        trim_cache()
        watch.guard()
        return rows

    def turns(self, requests, role):
        """One record per request, None only for the native context limit."""
        prompts = [self.render(m) for m in requests]
        lengths = [len(ids(self.tokenizer, p)) for p in prompts]
        cap = CAP[role]
        valid = [i for i, n in enumerate(lengths) if n + cap <= min(16384, self.window)]
        rows = [None] * len(requests)
        if not valid:
            return rows
        width = min(16, 90000 // (max(lengths[i] for i in valid) + cap))
        for block in groups(valid, width):
            value = seed(role, [requests[i] for i in block])
            result = self.sample([prompts[i] for i in block], cap, value)
            for pos, (i, row) in enumerate(zip(block, result)):
                require(row["input_tokens"] == lengths[i], "rendered length")
                rows[i] = dict(text=row["text"], input_tokens=lengths[i], output_tokens=row["output_tokens"],
                               seed=value, slot=pos, batch=len(block), prompt_sha256=digest(prompts[i]))
        return rows

    def margins(self, pairs):
        """Fresh, cache-free, single-token A/B logit comparisons in both orders."""
        import torch
        import watch
        require(self.tag == "Q" and [ids(self.tokenizer, x) for x in "AB"] == [[32], [33]], "selector vocabulary")
        margins = []
        for block in groups(pairs, 8):
            texts = [self.render(m) for pair in block for m in pair]
            width = max(len(ids(self.tokenizer, t)) for t in texts)
            require(width < self.window, "selector overflow")
            # Keep each order pair together, including for unusually long histories.
            limit = max(2, (48000 // width // 2) * 2)
            for chunk in groups(texts, limit):
                watch.guard()
                trim_cache(working_mib(len(chunk), width, 0))
                with stream(seed("selector", chunk)), torch.inference_mode():
                    x = self.tokenizer(chunk, add_special_tokens=False, padding=True,
                                       return_tensors="pt").to("cuda")
                    position = x.attention_mask.cumsum(-1) - 1
                    position.masked_fill_(x.attention_mask == 0, 1)
                    logits = self.model(**x, position_ids=position, use_cache=False,
                                        logits_to_keep=1).logits[:, -1, 32:34].float()
                    require(torch.isfinite(logits).all().item(), "nonfinite selector")
                    margins.extend((logits[:, 0] - logits[:, 1]).tolist())
                    del logits, x, position
                trim_cache()
        require(len(margins) == 2 * len(pairs), "missing order")
        return list(zip(margins[::2], margins[1::2]))
