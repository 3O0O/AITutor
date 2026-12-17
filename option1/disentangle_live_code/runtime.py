"""Native EduardoRL text surface with separate, reproducible sampling streams."""
from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace
import os
import sys
from protocol import CAP, H, NAMES, ROOT, RUN, digest, groups, ids, read, require, seed, wire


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


def weight_identity(tag):
    pins = read(RUN / "summary/weights.json")
    base = ROOT / "models" / NAMES[tag]
    expected = {k:v for k,v in pins.items() if (ROOT / k).parent == base}
    actual = {}
    for f in base.glob("*.safetensors"):
        st = f.stat()
        actual[str(f.relative_to(ROOT))] = [st.st_size, st.st_mtime_ns]
    require(expected and expected == actual, "weight inventory drift")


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


class EduardoGuard:
    """Observe the decoder without altering its logits, stop decisions or RNG."""
    def __init__(self):
        self.steps = 0
        self.samples = []
        self.trims = 0
        self.mask = None

    def measure(self, event):
        import torch
        cuda = torch.cuda
        r = dict(step=self.steps, event=event,
                 allocated_mib=cuda.memory_allocated() / 2**20,
                 reserved_mib=cuda.memory_reserved() / 2**20,
                 spare_mib=cuda.mem_get_info()[0] / 2**20)
        self.samples.append(r)
        return r

    def observe(self):
        import watch
        watch.guard()
        now = self.measure("decode")
        if now["reserved_mib"] - now["allocated_mib"] > 10240 or now["spare_mib"] < 20480:
            # drop_cache synchronizes and checks the projected residency floor.
            # It cannot evict model parameters, the current KV or recurrent state.
            drop_cache()
            self.trims += 1
            after = self.measure("trim")
            if after["spare_mib"] < 8192:
                raise MemoryError("E decode headroom under 8 GiB after trim")

    def __call__(self, input_ids, scores, **kwargs):
        import torch
        self.steps += 1
        if self.steps == 1 or self.steps % 16 == 0:
            self.observe()
        if self.mask is None:
            self.mask = input_ids.new_zeros((input_ids.shape[0],), dtype=torch.bool)
        return self.mask

    def record(self, prompts, width, cap, value, available, success):
        import torch
        peak = torch.cuda.max_memory_reserved()
        last = self.measure("end")
        record = dict(pid=os.getpid(), seed=value, rows=len(prompts), width=width, cap=cap,
                      steps=self.steps, trims=self.trims, generated=success,
                      prompt_hashes=[digest(text) for text in prompts],
                      peak_allocated_mib=torch.cuda.max_memory_allocated()/2**20,
                      peak_reserved_mib=peak/2**20,
                      min_spare_mib=min((available-peak)/2**20, min(x["spare_mib"] for x in self.samples)),
                      idle_peak_mib=max(x["reserved_mib"]-x["allocated_mib"] for x in self.samples),
                      last=last, samples=self.samples)
        with (RUN / "allocator.jsonl").open("a", encoding="utf-8") as f:
            print(wire(record), file=f, flush=True)
        return record


def check_e_guard_cpu():
    """Exercise the installed HF stopping-criteria composition without using CUDA."""
    import torch
    from transformers.generation.stopping_criteria import MaxLengthCriteria, StoppingCriteriaList
    guard = EduardoGuard()
    ticks = []
    guard.observe = lambda: ticks.append(guard.steps)
    normal = StoppingCriteriaList([MaxLengthCriteria(33)])
    guarded = StoppingCriteriaList([*normal, guard])
    state = torch.random.get_rng_state()
    for step in range(1, 34):
        ids_in = torch.zeros((16, step), dtype=torch.long, device="cpu")
        require(torch.equal(guarded(ids_in, None), normal(ids_in, None)), "E changed stopping criteria")
    require(ticks == [1,16,32] and torch.equal(state, torch.random.get_rng_state()), "E guard drift")
    return True


class Sampler:
    """Observe exact student I/O for controls without changing native text handling."""
    def __init__(self, model, capture, omni=False):
        self.model, self.capture, self.omni = model, capture, omni
        self.guard = EduardoGuard() if omni else None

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
        else:
            from transformers.generation.stopping_criteria import StoppingCriteriaList
            kwargs["stopping_criteria"] = StoppingCriteriaList([*kwargs.get("stopping_criteria", []), self.guard])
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
        if tag != "E":
            # 4.51.3 warns on a truthy serialized window even when the separate
            # switch is false. Check that it is unreachable, then restore it for
            # all inference, including native attention masks and canaries.
            require(not cfg.use_sliding_window and cfg.sliding_window == 131072
                    and self.window == 32768, "unexpected Qwen window")
            cfg.sliding_window = None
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
            if tag != "E":
                model.config.sliding_window = 131072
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
        weight_identity(tag)
        require(torch.cuda.device_count() == 1 and "H100" in torch.cuda.get_device_name(), "need one H100")
        trim_cache(13000 if tag == "E" else 17408)
        flags = (dict(dtype=torch.bfloat16) if tag == "E" else
                 dict(config=cfg, torch_dtype=torch.bfloat16, attn_implementation="sdpa"))
        self.model = cls.from_pretrained(path, local_files_only=True, **flags).eval().to("cuda:0")
        if tag != "E":
            self.model.config.sliding_window = 131072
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
        import torch
        torch.cuda.reset_peak_memory_stats()
        available = torch.cuda.mem_get_info()[0] + torch.cuda.memory_reserved()
        monitor = engine.model.guard
        generated = False
        try:
            with stream(value), no_overrides():
                rows = native().generate(engine, prompts, cap, [], sample=True)
            generated = True
        finally:
            if monitor is not None:
                logged = monitor.record(prompts, width or n, cap, value, available, generated)
        if monitor is not None:
            require(monitor.steps > 0 and logged["min_spare_mib"] >= watch.SPARE, "E guard or headroom")
        require(available - torch.cuda.max_memory_reserved() >= watch.SPARE * 2**20,
                "allocator peak reserve")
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



def check_e_sampling_cpu():
    """Exercise both hybrid decoder layer types and the real HF 5 generate path."""
    import torch
    from transformers import Qwen3_5Config, Qwen3_5ForConditionalGeneration
    from greedy import no_overrides
    text = dict(vocab_size=64, hidden_size=32, intermediate_size=64, num_hidden_layers=2,
                num_attention_heads=2, num_key_value_heads=1, head_dim=16,
                linear_key_head_dim=16, linear_value_head_dim=16,
                linear_num_key_heads=1, linear_num_value_heads=2,
                layer_types=["linear_attention","full_attention"],
                pad_token_id=0, bos_token_id=1, eos_token_id=None)
    vision = dict(depth=1, hidden_size=32, intermediate_size=64, num_heads=2, out_hidden_size=32)
    cfg = Qwen3_5Config(text_config=text, vision_config=vision)
    with torch.random.fork_rng(devices=[]), torch.inference_mode(), no_overrides():
        torch.manual_seed(42)
        model = Qwen3_5ForConditionalGeneration(cfg).eval()
        x = torch.arange(16*6).reshape(16,6) % 60 + 3
        params = dict(input_ids=x, attention_mask=torch.ones_like(x), do_sample=True,
                      pad_token_id=0, temperature=.6, top_p=.95, max_new_tokens=34)
        engine = Sampler(model, None, omni=True)
        seen = []
        engine.guard.observe = lambda: seen.append(engine.guard.steps)
        torch.manual_seed(73)
        raw = model.generate(**params)
        state = torch.random.get_rng_state()
        torch.manual_seed(73)
        guarded = engine.generate(**params)
        require(guarded.shape == (16,40) and torch.equal(guarded,raw) and
                torch.equal(state,torch.random.get_rng_state()) and seen==[1,16,32],
                "guard changed E sampling or execution schedule")
    return True
