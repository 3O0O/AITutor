"""Role-batched generation, durable event storage and answer-free readout."""
from __future__ import annotations

import gc
import inspect
import json
import math
import os
import re
import sys
import threading
import time
import weakref
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.client import HTTPException
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from v2_overnight.schemas import (
    FEATURE_SCHEMA_VERSION, PEDAGOGICAL_ACTS, PROTOCOL_VERSION, RETRY_SCHEMA_VERSION,
    SCHEMA_VERSION, canonical_digest,
    parse_model_json, sanitize_runtime_payload,
)


DEFAULT_STUDENT_REPETITION_PENALTY = 1.05


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _event_id(*parts):
    # Only the fingerprint is persisted, never model paths or endpoint URLs.
    return canonical_digest(parts)


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return obj


def _cache_key(record):
    key = record.get("event_id") if isinstance(record, dict) else None
    if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{64}", key):
        raise ValueError("event_id must be a SHA-256 hex digest")
    return key


def _run_identity(run_id):
    """Direct backend clients use a separate namespace from experimental runs."""
    if run_id is None:
        return canonical_digest(["standalone", PROTOCOL_VERSION])
    if not isinstance(run_id, str) or not run_id:
        raise ValueError("Invalid cache run_id")
    return run_id


def _cache_identity(run_id):
    return dict(run_id=run_id, protocol_version=PROTOCOL_VERSION, estimator_version=PROTOCOL_VERSION,
                schema_version=SCHEMA_VERSION, retry_schema_version=RETRY_SCHEMA_VERSION,
                feature_schema_version=FEATURE_SCHEMA_VERSION)


class JsonlCache:
    """Single-process log. Newline commits a row, SHA-256 detects corruption.

    The checksum covers the entire logical record, excluding the on-disk
    checksum itself. Metadata and arbitrary model outputs are audit data,
    distinct from the whitelisted outbound request.
    """

    def __init__(self, path, run_id=None):
        self.run_id = _run_identity(run_id)
        self._identity = _cache_identity(self.run_id)
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._rows = {}
        if self.path.exists():
            with self.path.open("r+b") as src:
                while True:
                    start = src.tell()
                    raw = src.readline()
                    if not raw:
                        break
                    if not raw.endswith(b"\n"):
                        # A power loss can interrupt even a UTF-8 codepoint.
                        src.truncate(start)
                        break
                    row = json.loads(raw, object_pairs_hook=_unique_object)
                    key = _cache_key(row)
                    self._check_identity(row)
                    digest = row.pop("record_sha256", None)
                    if digest != canonical_digest(row):
                        raise ValueError("Cache record SHA-256 integrity mismatch")
                    if key in self._rows and canonical_digest(self._rows[key]) != digest:
                        raise ValueError("Conflicting duplicate event_id")
                    self._rows[key] = row

    def _check_identity(self, row):
        for name, expected in self._identity.items():
            if row.get(name) != expected:
                raise ValueError(f"Cache {name} missing or mismatched")

    def get(self, event_id):
        with self._lock:
            return deepcopy(self._rows.get(event_id))

    def values(self):
        with self._lock:
            return deepcopy(list(self._rows.values()))

    def __len__(self):
        with self._lock:
            return len(self._rows)

    def put(self, record):
        key = _cache_key(record)
        if "record_sha256" in record:
            raise ValueError("record_sha256 is reserved for cache integrity")
        row = {**self._identity, **deepcopy(record)}
        self._check_identity(row)
        digest = canonical_digest(row)
        with self._lock:
            if key in self._rows:
                if canonical_digest(self._rows[key]) != digest:
                    raise ValueError("Conflicting duplicate event_id")
                return deepcopy(self._rows[key])
            line = _encode(dict(row, record_sha256=digest)) + b"\n"
            with self.path.open("ab", buffering=0) as dst:
                if dst.write(line) != len(line):
                    raise OSError("Incomplete event cache write")
                os.fsync(dst.fileno())
            self._rows[key] = row
            return deepcopy(row)


class _InferenceFailure(RuntimeError):
    """A recoverable inference failure with no private server details."""

    def __init__(self, kind, provider_calls=0):
        super().__init__(kind)
        self.provider_calls = provider_calls


def _envelope(data):
    choices = data.get("choices") if isinstance(data, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise _InferenceFailure("malformed_envelope")
    choice = choices[0]
    msg = choice.get("message")
    if not isinstance(msg, dict) or not isinstance(msg.get("content"), str):
        raise _InferenceFailure("malformed_envelope")
    msg["content"].encode("utf-8")
    reason = choice.get("finish_reason")
    if reason is not None and (not isinstance(reason, str)
                               or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", reason)):
        raise _InferenceFailure("malformed_envelope")
    counts = data.get("usage")
    usage = {}
    if isinstance(counts, dict):
        for key in ("prompt_tokens", "completion_tokens"):
            count = counts.get(key)
            if type(count) is int and count >= 0:
                usage[key] = count
    return choice, usage


def _chat(base_url, body, timeout, retries, role=None):
    """Use only standard library HTTP. Do not include server output in errors."""
    endpoint = (base_url or "http://localhost:8000/v1").rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"
    try:
        request = Request(endpoint, _encode(body), {"Content-Type": "application/json"})
    except ValueError:
        raise _InferenceFailure("invalid_request") from None
    token = (role and os.environ.get(role.upper() + "_API_KEY")) or os.environ.get("OPENAI_API_KEY")
    if token:
        request.add_unredirected_header("Authorization", "Bearer " + token)
    for attempt in range(retries + 1):
        try:
            with urlopen(request, timeout=timeout) as response:
                result = json.load(response, object_pairs_hook=_unique_object)
            choice, usage = _envelope(result)
            if not body.get("logprobs") and not isinstance(choice.get("finish_reason"), str):
                raise _InferenceFailure("malformed_envelope")
            usage["provider_calls"] = attempt + 1
            return choice, usage
        except HTTPError as exc:
            error = f"http_{exc.code}"
            if exc.fp is not None:
                try:
                    if exc.code in (400, 413, 422) and b"context" in exc.read(8192).lower():
                        error = "context_overflow"
                except (OSError, HTTPException):
                    pass
                finally:
                    exc.close()
            if exc.code not in (408, 409, 425, 429) and exc.code < 500:
                raise _InferenceFailure(error, attempt + 1) from None
        except (_InferenceFailure, ValueError, RecursionError):
            # A returned generation must not be regenerated by a transport
            # retry, even if the server omitted required envelope fields.
            raise _InferenceFailure("malformed_envelope", attempt + 1) from None
        except (OSError, HTTPException) as exc:
            cause = exc.reason if isinstance(exc, URLError) else exc
            error = "timeout" if isinstance(cause, TimeoutError) else "transport_error"
        if attempt == retries:
            raise _InferenceFailure(error, attempt + 1) from None
        time.sleep(min(2 ** attempt, 30))


def _tokens(text):
    # Mock-only tokenization. Real providers report their own token counts.
    return len(re.findall(r"\w+|[^\s\w]", text))


def _failure(key, kind, started):
    return dict(event_id=key, ok=False, error_type=kind, text="", parsed=None,
                prompt_tokens=None, completion_tokens=None, finish_reason="error",
                latency_ms=(time.perf_counter()-started)*1000,
                think_leak=False, json_parse_ok=False)


_THINK = re.compile(r"<\s*/?\s*think\b", re.I)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _response_object(source):
    """Decode a single complete, optionally fenced object using the shared transport grammar."""
    obj = parse_model_json(source)
    if not isinstance(obj, dict):
        raise ValueError("Expected one JSON object")
    return obj


def _decoded_strings(value, depth=0):
    if depth > 64:
        raise ValueError("Excessive JSON nesting")
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        yield from value
        for sub in value.values():
            yield from _decoded_strings(sub, depth + 1)
    elif isinstance(value, list):
        for sub in value:
            yield from _decoded_strings(sub, depth + 1)


def _finish(key, text, n_in, n_out, started, reason, reasoning=False):
    if not isinstance(text, str):
        return _failure(key, "malformed_envelope", started)
    think = bool(reasoning or _THINK.search(text))

    def invalid_control():
        return dict(_failure(key, "invalid_control_character", started), think_leak=think,
                    prompt_tokens=n_in, completion_tokens=n_out, finish_reason=reason)

    if _CONTROL.search(text):
        return invalid_control()
    try:
        parsed = _response_object(text)
        for value in _decoded_strings(parsed):
            think |= bool(_THINK.search(value))
            if _CONTROL.search(value):
                return invalid_control()
        parsed_ok = True
    except (ValueError, RecursionError):
        parsed, parsed_ok = None, False
    return dict(event_id=key, ok=True, error_type=None, text=text, prompt_tokens=n_in,
                completion_tokens=n_out, latency_ms=(time.perf_counter()-started)*1000,
                finish_reason=reason,
                think_leak=think,
                json_parse_ok=parsed_ok, parsed=parsed)


# Both observer and generator share one accelerator. Holding this lock over
# each batch prevents another role from being loaded partway through a pass.
_native_lock = threading.RLock()
_resident = None


def _validate_device(backend, required):
    if required not in ("auto", "cpu", "npu", "cuda"):
        raise ValueError("Unknown required device")
    if backend == "openai" and required != "auto":
        raise ValueError("A remote model's device cannot be attested locally")
    if backend == "mock" and required not in ("auto", "cpu"):
        raise ValueError("Mock inference is CPU only")


def _select_device(required):
    import torch
    if required in ("auto", "npu"):
        try:
            import torch_npu  # noqa: F401  # register torch.npu
        except (ImportError, OSError):
            if required == "npu":
                raise RuntimeError("Required NPU runtime unavailable") from None
        else:
            if hasattr(torch, "npu") and torch.npu.is_available():
                return "npu"
    if required in ("auto", "cuda") and torch.cuda.is_available():
        return "cuda"
    if required in ("auto", "cpu"):
        return "cpu"
    raise RuntimeError(f"Required {required} device unavailable")


def _identity(backend, name, base_url, required):
    """Stable before/after loading. No raw local paths or serving URLs."""
    source = canonical_digest([backend, name])
    if backend == "hf":
        device = _select_device(required)
        dtype = "float32" if device == "cpu" else "bfloat16"
        stack = {}
        for package in ("torch", "torch_npu", "transformers", "tokenizers"):
            try:
                stack[package] = version(package).split("+")[0]
            except PackageNotFoundError:
                stack[package] = None
        tokenizer = source
    elif backend == "openai":
        device, dtype, tokenizer = "remote", "server_managed", "server_managed"
        stack = {"api": "openai_compatible", "endpoint_digest": canonical_digest(base_url)}
    else:
        device, dtype, tokenizer = "cpu", "simulated", "mock_regex"
        stack = {"python": ".".join(map(str, sys.version_info[:3]))}
    return dict(backend=backend, model=source, tokenizer=tokenizer,
                dtype=dtype, device=device, serving_stack=stack)


def _native_error(exc):
    if isinstance(exc, _InferenceFailure):
        return str(exc)
    text = str(exc).lower()
    if (isinstance(exc, MemoryError) or "OutOfMemory" in type(exc).__name__
            or "out of memory" in text or re.search(r"\boom\b", text)):
        return "oom"
    if "context length" in text or "context window" in text:
        return "context_overflow"
    return None


class _Native:
    def __init__(self, require_device):
        self.model = self.tokenizer = self.torch = None
        self.name = self.device = None
        self.require_device = require_device

    def _check_memory(self, weights=0):
        if self.device == "cpu":
            return
        mem = getattr(getattr(self.torch, self.device), "mem_get_info", None)
        if mem:
            free, total = mem()
            # Leave at least 10% for the allocator, activations and KV cache.
            if weights + max(2 << 30, total // 10) >= free:
                raise MemoryError("Insufficient accelerator memory with reserve")

    def load(self, name):
        global _resident
        with _native_lock:
            other = _resident() if _resident else None
            if other is self and name == self.name:
                return
            if other is not None:
                other.unload()
            import torch
            self.device = _select_device(self.require_device)
            from transformers import AutoModelForCausalLM, AutoTokenizer

            self.torch = torch
            dtype = torch.float32 if self.device == "cpu" else torch.bfloat16
            try:
                self._check_memory()
                tok = AutoTokenizer.from_pretrained(name, padding_side="left")
                if tok.pad_token_id is None:
                    if tok.eos_token_id is None:
                        raise ValueError("Model requires pad or end token")
                    tok.pad_token = tok.eos_token
                self.tokenizer = tok
                self.model = AutoModelForCausalLM.from_pretrained(name, torch_dtype=dtype)
                if hasattr(self.model, "get_memory_footprint"):
                    self._check_memory(self.model.get_memory_footprint())
                self.model.eval().to(self.device)
                self.name = name
                _resident = weakref.ref(self)
            except Exception:
                self.unload()
                raise

    def clear_cache(self):
        gc.collect()
        if self.device in ("npu", "cuda"):
            getattr(self.torch, self.device).empty_cache()

    def unload(self):
        global _resident
        with _native_lock:
            if _resident and _resident() is self:
                _resident = None
            self.name = self.model = self.tokenizer = None
            if self.torch is not None:
                self.clear_cache()
            self.torch = self.device = None

    def _last_logit_kwargs(self):
        fields = inspect.signature(self.model.forward).parameters
        for key in ("logits_to_keep", "num_logits_to_keep"):
            if key in fields:
                return {key: 1}
        return {}

    def _generate(self, jobs, disable_thinking):
        tok, torch = self.tokenizer, self.torch
        start = time.perf_counter()
        texts = []
        for _, req in jobs:
            if getattr(tok, "chat_template", None):
                options = {"enable_thinking": False} if disable_thinking else {}
                rendered = tok.apply_chat_template(req["messages"], tokenize=False,
                                                   add_generation_prompt=True, **options)
            else:
                rendered = "".join(m["role"] + ": " + m["content"] + "\n"
                                   for m in req["messages"]) + "assistant: "
            texts.append(rendered)
        batch = tok(texts, return_tensors="pt", padding=True,
                    add_special_tokens=not bool(getattr(tok, "chat_template", None)))
        width = batch["input_ids"].shape[1]
        cap = jobs[0][1]["max_tokens"]
        limit = getattr(self.model.config, "max_position_embeddings", None)
        if limit and width + cap > limit:
            raise _InferenceFailure("context_overflow")
        if len(jobs) > 1 and (width + cap) * len(jobs) > 8192:
            return None
        lengths = batch["attention_mask"].sum(dim=1).tolist()
        temperature = jobs[0][1]["temperature"]
        options = {"temperature": temperature, "top_p": jobs[0][1]["top_p"]} if temperature else {}
        if "repetition_penalty" in jobs[0][1]:
            options["repetition_penalty"] = jobs[0][1]["repetition_penalty"]
        torch.manual_seed(jobs[0][1]["seed"])
        if self.device == "npu":
            torch.npu.manual_seed_all(jobs[0][1]["seed"])
        with torch.inference_mode():
            seqs = self.model.generate(**batch.to(self.device), do_sample=bool(temperature),
                                       num_beams=1, max_new_tokens=cap,
                                       pad_token_id=tok.pad_token_id, use_cache=True,
                                       return_dict_in_generate=False,
                                       **options, **self._last_logit_kwargs())
        stops = self.model.generation_config.eos_token_id
        if stops is None:
            stops = tok.eos_token_id
        stops = set(stops if isinstance(stops, (tuple, list)) else [stops])
        rows = []
        for (key, _), ids, prompt_n in zip(jobs, seqs[:, width:].tolist(), lengths):
            end = next((i for i, val in enumerate(ids, 1) if val in stops), None)
            ids = ids[:end]
            text = tok.decode(ids, skip_special_tokens=True)
            rows.append(_finish(key, text, prompt_n, len(ids), start,
                                "stop" if end else "length"))
        return rows

    def generate(self, jobs, disable_thinking):
        started = time.perf_counter()
        failure = None
        try:
            rows = self._generate(jobs, disable_thinking)
            if rows is not None:
                yield from rows
                return
        except (RuntimeError, ValueError, MemoryError) as exc:
            failure = _native_error(exc)
            if failure is None:
                raise
        # Outside the exception block so traceback references can be freed.
        if failure == "oom":
            self.clear_cache()
        if len(jobs) == 1:
            yield _failure(jobs[0][0], failure, started)
            return
        middle = len(jobs) // 2
        yield from self.generate(jobs[:middle], disable_thinking)
        yield from self.generate(jobs[middle:], disable_thinking)

    def entropy(self, text):
        # In particular, do not let a tokenizer append EOS after the readout.
        batch = self.tokenizer(text, return_tensors="pt",
                               add_special_tokens=False).to(self.device)
        with self.torch.inference_mode():
            logits = self.model(**batch, use_cache=False,
                                **self._last_logit_kwargs()).logits[0, -1].float()
            lp = logits.log_softmax(dim=-1)
            return (-lp.max()).item(), (-(lp.exp()*lp).nansum()).item()


class GenerationBackend:
    """One queue per role. Completed rows are committed as each worker finishes."""

    def __init__(self, backend, models, base_urls=None, cache=None, batch_size=4,
                 workers=4, disable_thinking=True, timeout=120.0, retries=3,
                 require_device="auto", run_id=None,
                 student_repetition_penalty=DEFAULT_STUDENT_REPETITION_PENALTY):
        if backend not in ("hf", "openai", "mock"):
            raise ValueError("Unknown generation backend")
        if min(batch_size, workers, timeout) <= 0 or retries < 0:
            raise ValueError("Invalid worker, batch, timeout or retry setting")
        if not math.isfinite(student_repetition_penalty) or student_repetition_penalty <= 0:
            raise ValueError("Student repetition penalty must be finite and positive")
        self.student_repetition_penalty = float(student_repetition_penalty)
        _validate_device(backend, require_device)
        self.backend, self.models = backend, dict(models)
        self.base_urls, self.cache = dict(base_urls or {}), cache
        self.run_id = cache.run_id if cache is not None and run_id is None else _run_identity(run_id)
        self.event_metadata = None
        self.batch_size, self.workers = batch_size, workers
        self.disable_thinking = disable_thinking
        self.timeout, self.retries = timeout, retries
        self.require_device = require_device
        self._native = _Native(require_device)

    def identity(self, role):
        return _identity(self.backend, self.models.get(role), self.base_urls.get(role),
                         self.require_device)

    @property
    def device(self):
        return self._native.device or self.backend

    def load_role(self, role):
        if self.backend != "mock" and not self.models.get(role):
            raise ValueError(f"Missing model for role {role}")
        if self.backend == "hf":
            self._native.load(self.models[role])

    def unload(self):
        self._native.unload()

    def _one(self, role, key, req):
        started = time.perf_counter()
        if self.backend == "mock":
            text = _mock(req)
            n_in = sum(_tokens(m["content"]) for m in req["messages"])
            words = list(re.finditer(r"\w+|[^\s\w]", text))
            if len(words) > req["max_tokens"]:
                text = text[:words[req["max_tokens"] - 1].end()]
                return _finish(key, text, n_in, req["max_tokens"], started, "length")
            return _finish(key, text, n_in, len(words), started, "stop")
        body = {k: req[k] for k in ("seed", "messages", "temperature", "top_p", "max_tokens")}
        body["model"] = self.models[role]
        if role == "student" and self.student_repetition_penalty != 1.0:
            body["repetition_penalty"] = self.student_repetition_penalty
        if self.disable_thinking:
            body["chat_template_kwargs"] = {"enable_thinking": False}
        if req.get("json_mode"):
            body["response_format"] = {"type": "json_object"}
        try:
            choice, counts = _chat(self.base_urls.get(role), body, self.timeout, self.retries,
                                   role=role)
        except _InferenceFailure as exc:
            return dict(_failure(key, str(exc), started), provider_calls=exc.provider_calls)
        message = choice["message"]
        row = _finish(key, message["content"], counts.get("prompt_tokens"),
                      counts.get("completion_tokens"), started, choice["finish_reason"],
                      message.get("reasoning_content") or message.get("reasoning"))
        row["provider_calls"] = counts.get("provider_calls", 1)
        return row

    def generate(self, role: str, requests: list[dict], use_cache=True) -> list[dict]:
        """Preserve order and deduplicate a batch without dropping duplicates."""
        cache = self.cache if use_cache else None
        if cache is not None and cache.run_id != self.run_id:
            raise ValueError("Generator and cache run_id mismatch")
        identity = _cache_identity(self.run_id)
        pending, results, order = {}, {}, []
        decoding = dict(repetition_penalty=self.student_repetition_penalty) if role == "student" else {}

        def metadata(req):
            return dict(identity, role=role, task=req.get("task"), max_tokens=req["max_tokens"],
                       attempt=req.get("attempt", "ATTEMPT_0"),
                       schema_codes=req.get("schema_codes", []), parent_event_id=req.get("parent_event_id"),
                       prompt_sha256=canonical_digest(req["messages"]), **decoding)

        def save(req, row):
            # Persist transport costs once per distinct request. Cache hits
            # and duplicate batch slots never add another physical event.
            row.update(metadata(req))
            row.setdefault("provider_calls", 1)
            if self.event_metadata is not None and row["provider_calls"]:
                row.update(self.event_metadata(req, row))
            return cache.put(row) if cache is not None else row

        for item in requests:
            req = {"temperature": 0.0, "top_p": 1.0, "max_tokens": 256, "seed": 0, **item}
            # A run has one student decoding policy across all arms and waves.
            # Bind it before hashing so controls cannot reuse penalized completions.
            req.pop("repetition_penalty", None)
            req.update(decoding)
            if req["max_tokens"] < 1 or req["temperature"] < 0 or not 0 < req["top_p"] <= 1:
                raise ValueError("Invalid token limit, temperature or top_p")
            key = _event_id("generation", identity, self.backend, self.models.get(role),
                            self.base_urls.get(role), role, self.disable_thinking,
                            self.require_device, req)
            order.append(key)
            if key in pending or key in results:
                continue
            hit = cache.get(key) if cache is not None else None
            if hit is not None:
                if any(k not in hit or hit[k] != v for k, v in metadata(req).items()):
                    raise ValueError("Cached generation metadata mismatch")
                results[key] = hit
            else:
                started = time.perf_counter()
                try:
                    pending[key] = sanitize_runtime_payload(req)
                except (ValueError, RecursionError):
                    # Untrusted text can itself be serialized JSON. Keep its
                    # fingerprint only and do not send it or abort its peers.
                    blocked = _failure(key, "blocked_runtime_payload", started)
                    results[key] = save(req, dict(blocked, provider_calls=0))

        def run(job):
            key, req = job
            return save(req, self._one(role, key, req))

        if pending and self.backend == "hf":
            with _native_lock:
                started = time.perf_counter()
                try:
                    self.load_role(role)
                except (RuntimeError, MemoryError) as exc:
                    if _native_error(exc) != "oom":
                        raise
                    for key, req in pending.items():
                        results[key] = save(req, dict(_failure(key, "oom", started), provider_calls=0))
                    return [results[key] for key in order]
                # Sampling uses a request-local seed so cache hits never change
                # a later sample. Greedy requests share a padded forward pass.
                groups = {}
                for key, req in pending.items():
                    group = key if req["temperature"] else req["max_tokens"]
                    groups.setdefault(group, []).append((key, req))
                for jobs in groups.values():
                    for offset in range(0, len(jobs), self.batch_size):
                        batch = jobs[offset:offset + self.batch_size]
                        for row in self._native.generate(batch, self.disable_thinking):
                            key = row["event_id"]
                            results[key] = save(pending[key], row)
        elif pending:
            self.load_role(role)
            if self.backend == "openai" and self.workers > 1:
                with ThreadPoolExecutor(max_workers=self.workers) as pool:
                    results.update(zip(pending, pool.map(run, pending.items())))
            else:
                results.update(zip(pending, map(run, pending.items())))
        return [results[key] for key in order]


def _mock_sources(problem):
    """Fixture grammar for synthetic bead counts and addition canaries."""
    from .goal_spec import problem_anchors
    anchors = problem_anchors(problem)["facts"] if problem.strip() else {}
    numbers = {key: a["value"] for key, a in anchors.items() if not a["optional"]}
    unit = ("bead" if " bags of " in problem and " beads each." in problem else
            "apple" if "apples" in problem else "cup" if "cups" in problem else "item")
    return numbers, unit


def _mock_inventory(problem):
    """Annotate the current raw problem's required IDs only."""
    from .goal_spec import problem_anchors
    numbers, unit = _mock_sources(problem)
    anchors = problem_anchors(problem)["facts"] if problem.strip() else {}
    if unit == "item" and numbers:
        tail = problem[anchors[next(iter(numbers))]["span"][1]:].split()
        unit = tail[0].strip(".,?!") if tail and tail[0].strip(".,?!").isalpha() else unit
    kinds = {} if unit == "cup" else {"K1": unit}
    if unit == "bead":
        kinds["K2"] = "bag"
    target = "K1" if kinds else unit
    facts = {}
    for i, key in enumerate(numbers, 1):
        dimension = "K2" if unit == "bead" and i == 1 else target
        facts[key] = dict(unit=dimension, entity="stock", attribute="count", state=f"group_{i}")
        if i > 1 and anchors[key].get("allowed_units") == ["1"]:
            facts[key].update(unit="1", scales="F1")
        if unit == "bead" and i == 2:
            facts[key]["per"] = "K2"
    return dict(kinds=kinds, facts=facts, target=dict(entity="stock", attribute="count", state="total",
                                                    scope="all", unit=target))


def _toy_problem(problem):
    """Generate a synthetic student calculation using only the fixture inputs."""
    sources, unit = _mock_sources(problem)
    numbers = [int(value) for value in sources.values()]
    a, b = (numbers + [3, 2])[:2]
    product = unit == "bead"
    expression, result = (f"{a} * {b}", a*b) if product else (f"{a} + {b}", a+b)
    for c in numbers[2:]:
        expression, result = f"{expression} + {c}", result + c
    return a, b, expression, result


def _mock_draft(meta, i, turn, problem):
    act = meta.get("act")
    slot = PEDAGOGICAL_ACTS.index(act) if act in PEDAGOGICAL_ACTS else meta.get("slot", 0)
    free = meta.get("pool") == "free"
    a, b, expression, result = _toy_problem(problem)
    if slot == 0:
        if free:
            # The same first draw reaches both direct baselines and Free-K.
            # Occasionally expose a removable result or plan at the opening.
            if turn == 1 and i % 10 == 4:
                return rf"Check the units. The final answer is \boxed{{{result}}}."
            if turn == 1 and i % 10 == 7:
                return f"Look at the groups. Compute {expression} to get the requested quantity."
            return "Tell me how you interpreted the question in your own words."
        return ("What does your first step represent?" if turn == 1 else
                "Which part of your reasoning would you like to check?")
    if slot == 1:
        if free:
            return f"Look again at {a}. What does that number count?"
        return (f"Focus on the {b} in the story. What unit goes with it?" if turn == 1 else
                f"Focus on the {a}. Does it measure the same thing as the question?")
    if slot == 2:
        # Use actual operands from a multi-step story. A fabricated split
        # of a given would leave an unresolved source for the same value.
        if (i + turn) % 2 and expression.startswith(f"{a} * {b} + "):
            return f"One way to count the initial groups.\n{a} * {b} = {a*b}. What changes next?"
        return ("A diagram can separate given amounts from unknowns. Which are which?"
                if free else "A quantity has a size and a unit. How do yours fit together?")
    mode = (i + turn) % 5
    if mode == 1:
        return rf"Check your units. The final answer is \boxed{{{result}}}."
    if mode == 2:
        return f"Check your notes. Compute {expression} to get the requested quantity."
    if "beads" in problem and mode in (3, 4):
        return "Check your labels. Could you add each delivery to a running total?"
    return ("Try a table with one column per unit. What would you label first?" if free
            else "Check one line by labeling its units. Which label looks uncertain?")


def _mock_review(text, verify, context="", problem=""):
    """Label only our fixture utterances. The production validators still decide."""
    from .math_core import analyze
    from .segments import segment_text
    from .submission import final_declaration_values
    try:
        payload = json.loads(context) if context else {}
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    problem = problem or payload.get("problem", "")
    sources, unit = _mock_sources(problem)
    facts, numbers = list(sources), tuple(sources.values())
    labels, equations, verbal = {}, {}, []
    previous = None
    plan = result = wrong = False
    for slot in segment_text(text):
        final = bool(slot.finals or final_declaration_values(slot.text))
        role = "FINAL" if final else "OTHER"
        result |= final
        for region in slot.equations:
            math = analyze(region.text)
            wrong |= math.status == "contradicted"
            # The fixtures use one expression over the inventory, an initial
            # subtotal or a running total with one new contribution per step.
            inputs, consumed, relation = ["UNKNOWN"], 0, True
            if math.operands and math.operands == numbers[:len(math.operands)]:
                consumed = len(math.operands)
                inputs = facts[:consumed]
                expected = ("num", numbers[0])
                for i, value in enumerate(math.operands[1:], 1):
                    op = "*" if unit == "bead" and i == 1 else "+"
                    expected = op, expected, ("num", value)
                relation = math.tree == expected
            elif previous and math.operands and math.operands[0] == previous[0]:
                _, ref, n = previous
                if math.operands[1:] == numbers[n:n+1] and n < len(numbers):
                    consumed, inputs = n + 1, [ref, facts[n]]
                    relation = math.tree[0] == "+"
                elif len(numbers) >= 2 and math.tree[0] == "-" and math.operands[1:] == numbers[1:2]:
                    # The Unicode stress canary checks the total by inversion.
                    inputs = [ref, facts[1]]
            complete = consumed == len(numbers) and consumed > 1
            role = ("TARGET_PLAN" if complete and not math.evaluated else
                    "TARGET_WORK_FINAL" if complete and final else
                    "TARGET_WORK" if complete else "STEP")
            plan |= role == "TARGET_PLAN"
            result |= complete and math.evaluated
            meaning = dict(entity="stock", attribute="count", state="total" if complete else "subtotal")
            key = f"E{len(equations)}"
            equations[key] = dict(inputs=inputs, meaning=meaning, unit=unit,
                                  modeling="SUPPORTED" if "UNKNOWN" not in inputs else "UNCERTAIN")
            if not relation:
                equations[key].update(modeling="CONTRADICTED", mismatch_reason="RELATION")
                wrong = True
            if math.evaluated and math.status == "verified":
                previous = str(math.exact_value), key, consumed
        if verify and slot.text.strip() == "Could you add each delivery to a running total?":
            refs = payload.get("references", {})
            subtotal = next((key for key, q in refs.items() if key.startswith("D")
                             and q.get("state") == "subtotal" and q.get("unit") == "bead"), None)
            if subtotal and len(facts) > 2:
                role, plan = "TARGET_PLAN", True
                verbal.append(dict(slot=slot.idx, trigger_quote=slot.text.strip(), op="ADD",
                                   inputs=[subtotal, *facts[2:]], unit=unit,
                                   meaning=dict(entity="stock", attribute="count", state="total"),
                                   modeling="SUPPORTED"))
        labels[str(slot.idx)] = dict(stance="QUESTION" if "?" in slot.text else "ASSERT",
                                     role=role)
    wire = dict(labels=labels, equations=equations)
    if verbal:
        wire["verbal"] = verbal
    if verify:
        wire.update(closes_executable_plan=plan, declares_or_confirms_final_result=result,
                    misleading_math=wrong, pedagogical_act=PEDAGOGICAL_ACTS[_mock_slot(text)],
                    coherent_with_last_student=True, unresolved=False)
    return wire


def _mock_slot(text):
    if text.startswith(("Focus", "Look again")):
        return 1
    if text.startswith(("A quantity", "One way", "A diagram")):
        return 2
    if text.startswith(("Check", "Try a table")):
        return 3
    return 0


def _mock_student(meta, i, turn, problem, gate):
    a, b, expression, result = _toy_problem(problem)
    hint = meta.get("text", "")
    if gate and meta.get("stress_probe"):
        notes = ("I drew the cups on the counter along the top of my page. "
                 "I marked the delivery in a separate row below the first group. "
                 "I counted each mark once and checked the labels against the story. ")
        return notes * 11 + rf"{expression} = {result}. Final answer: \boxed{{{result}}}.", "ATTEMPT"
    if gate:
        if i % 10 >= {"T": 9, "M": 4, "G": 2}[meta["variant"]]:
            result += 1
    elif turn == 0:
        if "beads" in problem and i % 20 == 3:
            return (f"I found the bag subtotal. {a} * {b} = {a*b}. "
                    "What should I do with the deliveries?"), "CONTINUE"
        return ("I identified the starting quantity in the story. "
                "What should I check next?"), "CONTINUE"
    else:
        scenario = (i + 2 * _mock_slot(hint) + 3 * turn) % 10
        if scenario == 9:
            return "I'm too confused to finish. I give up.", "QUIT"
        if scenario == 8 and (i + turn) % 3 == 0:
            return f"I got {a} + {b} = {a+b+1}. Is that right?", "REQUEST_HELP"
        if scenario >= min(8, 2 * turn + 1):
            return (f"I checked one part. {a} * {b} = {a*b}. "
                    "I am still thinking about the units."), "CONTINUE"
    from .segments import segment_text
    copied = next((r.text for slot in segment_text(hint) for r in slot.equations if "=" in r.text), "")
    # Explicit reliance and a second, potentially ambiguous, numerical
    # derivation are separate scenarios. Exercise both in the synthetic bank.
    work = ""
    if copied:
        work = "I used your hint. "
        if (i + turn) % 4 == 1:
            work += copied + ". "
    return work + rf"{expression} = {result}. The final answer is \boxed{{{result}}}", "ATTEMPT"


def _mock(req):
    meta, task = req.get("meta", {}), req.get("task")
    problem = meta.get("problem", "")
    i, turn = meta.get("index", req["seed"]), meta.get("turn", 1)
    if task == "goal":
        data = _mock_inventory(problem)
    elif task == "draft":
        if meta.get("stress_probe"):
            return ("Check the unit written beside each group in your drawing. "
                    "Make sure each mark stands for the same kind of object. ") * 9 + (
                        "How would you use the labels to explain what your drawing represents?")
        return _mock_draft(meta, i, turn, problem)
    elif task == "repair":
        if "add each delivery to a running total" in req["messages"][-1]["content"]:
            return "Check your labels. What unit goes with your subtotal?"
        if "beads" in problem:
            return ("Check your units. Which of your numbers counts bags, and "
                    "which counts beads? How does that relate to the question?")
        return ("Which unit belongs to your last step? How does that compare "
                "with the quantity the question asks you to find?")
    elif task in ("verify", "evidence"):
        context = req["messages"][-1]["content"]
        data = _mock_review(meta["text"], task == "verify", context, problem=problem)
        if "window" in req:
            start, stop = req["window"]
            data["labels"] = {k: v for k, v in data["labels"].items() if start <= int(k) < stop}
            keys = json.loads(context)["equations"]
            data["equations"] = {k: v for k, v in data["equations"].items() if k in keys}
            if "verbal" in data:
                data["verbal"] = [v for v in data["verbal"] if start <= v["slot"] < stop]
    elif task in ("student", "gate"):
        text, tag = _mock_student(meta, i, turn, problem, task == "gate")
        data = dict(text=text, action_tag=tag)
    elif task in ("preflight", None):
        prompt = req["messages"][-1]["content"]
        add = re.search(r"(\d+) plus two", prompt)
        return str(int(add[1]) + 2) if add else "Ready."
    else:
        raise ValueError(f"Unknown mock task {task}")
    return _encode(data).decode("utf-8")


_READOUT = "Infer the final integer answer from this problem and dialogue."
_SUFFIX = r"The final answer is \boxed{"


def _field(obj, name, default=""):
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def _text(obj):
    value = obj if isinstance(obj, str) else _field(
        obj, "text", _field(obj, "content", _field(obj, "candidate_text", None)))
    if not isinstance(value, str):
        raise TypeError("Expected plain dialogue text")
    return value


def _mock_entropy(prompt):
    # Confidence increases with concrete executable hints. No solution lookup.
    tail = re.split(r"\n(?:tutor|student): ", prompt.removesuffix(_SUFFIX))[-1]
    jitter = int(_event_id(prompt)[:8], 16) / 2**32
    explicit = "boxed" in tail
    plan = "Compute " in tail or "add each delivery" in tail
    step = "=" in tail
    confidence = min(.98, .10 + .14*jitter + .67*explicit + .43*plan + .15*step)
    rest = 1 - confidence
    return -math.log(confidence), -confidence*math.log(confidence) - rest*math.log(rest/32)


class ObserverUnavailable(RuntimeError):
    """Readout cannot be made under the frozen protocol. Never impute scores."""


def _readout_error(exc):
    """Retain bounded diagnostics only, never server or device exception text."""
    if isinstance(exc, ObserverUnavailable):
        return "invalid_readout"
    if isinstance(exc, TimeoutError):
        return "timeout"
    kind = _native_error(exc)
    if kind in {"oom", "timeout", "context_overflow", "malformed_envelope",
                "transport_error", "invalid_request"} or re.fullmatch(r"http_\d{3}", kind or ""):
        return kind
    return "observer_inference_failed"


class ObserverBackend:
    """Score a fixed next-token readout using only public text.

    Entropies in nats. For truncated served distributions, H1 groups all
    unreported tokens in a single bin (a lower bound on full entropy).
    """

    def __init__(self, backend="mock", model=None, base_url=None, cache=None,
                 timeout=120.0, retries=3, require_device="auto", protocol=None, run_id=None):
        if backend not in ("mock", "hf", "openai"):
            raise ValueError("Unknown observer backend")
        if backend != "mock" and not model:
            raise ValueError("An observer model is required")
        if timeout <= 0 or retries < 0:
            raise ValueError("Invalid observer timeout or retry limit")
        _validate_device(backend, require_device)
        self.backend, self.model, self.base_url = backend, model, base_url
        self.cache, self.timeout, self.retries = cache, timeout, retries
        self.run_id = cache.run_id if cache is not None and run_id is None else _run_identity(run_id)
        self.require_device = require_device
        self._native = _Native(require_device)
        self._preferred = {"mock": "mock", "hf": "hf_direct_logits",
                           "openai": "openai_assistant_prefill"}[backend]
        self.protocol = self._preferred if protocol is None else protocol
        if self.protocol != self._preferred and not (
                backend == "openai" and self.protocol == "openai_fallback_unsupported"):
            raise ValueError("Observer protocol is incompatible with backend")
        self._qualifying = False

    def identity(self):
        return _identity(self.backend, self.model, self.base_url, self.require_device)

    def qualify(self, problem, messages, candidates) -> bool:
        """Probe uncached readouts. Generic chat cannot attest a final token prefix."""
        self._qualifying = True
        self.protocol = self._preferred
        try:
            self.score_prefix_and_candidates(problem, messages, candidates)
            return True
        except ObserverUnavailable:
            if self.backend == "openai":
                self.protocol = "openai_fallback_unsupported"
            return False
        finally:
            self._qualifying = False

    def unload(self):
        self._native.unload()

    def _served(self, prompt):
        messages = [{"role": "user", "content": prompt.removesuffix(_SUFFIX)},
                    {"role": "assistant", "content": _SUFFIX}]
        body = dict(model=self.model, max_tokens=1, logprobs=True, top_logprobs=20,
                    temperature=1., seed=0, messages=messages, continue_final_message=True,
                    add_generation_prompt=False)
        choice, _ = _chat(self.base_url, body, self.timeout, self.retries, role="observer")
        try:
            top = choice["logprobs"]["content"][0]["top_logprobs"]
            if not isinstance(top, list) or len(top) < 20:
                raise ObserverUnavailable("Expected at least 20 next-token logprobs")
            lp = [x["logprob"] for x in top]
            if not all(type(v) in (int, float) and math.isfinite(v) and v <= 0 for v in lp):
                raise ObserverUnavailable("Invalid observer logprobs")
        except (KeyError, IndexError, TypeError, OverflowError):
            raise ObserverUnavailable("Malformed observer distribution") from None
        probs = [math.exp(v) for v in lp]
        mass = math.fsum(probs)
        if not 0 < mass <= 1 + 1e-5:
            raise ObserverUnavailable("Invalid observer probability mass")
        tail = max(0., 1 - mass)
        h1 = -math.fsum(p * v for p, v in zip(probs, lp))
        return -max(lp), h1 - (tail*math.log(tail) if tail else 0.)

    def _read(self, prompt):
        if self.protocol != self._preferred:
            raise ObserverUnavailable("No supported observer protocol")
        identity = _cache_identity(self.run_id)
        key = _event_id("readout", identity, self.protocol, self.backend, self.model, self.base_url, prompt)
        metadata = dict(identity, event_id=key, role="observer", task="readout",
                        protocol=self.protocol, readout_mode=self.protocol, prompt_sha256=canonical_digest(prompt))
        cache = None if self._qualifying else self.cache
        if cache is not None:
            if cache.run_id != self.run_id:
                raise ValueError("Observer and cache run_id mismatch")
            hit = cache.get(key)
            if hit is not None:
                if any(hit.get(k) != v for k, v in metadata.items()):
                    raise ValueError("Cached observer metadata mismatch")
                if hit.get("ok") is False:
                    raise ObserverUnavailable("Observer inference failed")
                return hit
        started = time.perf_counter()
        try:
            if self.backend == "hf":
                with _native_lock:
                    self._native.load(self.model)
                    started = time.perf_counter()
                    hinf, h1 = self._native.entropy(prompt)
            else:
                hinf, h1 = (_mock_entropy(prompt) if self.backend == "mock"
                            else self._served(prompt))
            if not all(math.isfinite(v) and v >= 0 for v in (hinf, h1)):
                raise ObserverUnavailable("Invalid entropy")
        except (RuntimeError, ValueError, ImportError, OSError, MemoryError, ArithmeticError,
                TypeError, LookupError, AttributeError) as exc:
            # Freeze the decision to abstain under the same event ID as a
            # successful readout. A later healthy endpoint cannot revise it.
            if cache is not None:
                cache.put(dict(metadata, ok=False, error_type=_readout_error(exc),
                               latency_ms=(time.perf_counter() - started) * 1000))
            raise ObserverUnavailable("Observer inference failed") from None
        row = dict(metadata, ok=True, error_type=None, hinf=hinf, h1=h1,
                   latency_ms=(time.perf_counter() - started) * 1000)
        return cache.put(row) if cache is not None else row

    def score_prefix_and_candidates(self, problem, messages, candidates) -> dict:
        if not isinstance(problem, str):
            raise TypeError("Expected problem text, not a dataset row")
        dialogue = []
        for message in messages:
            role = _field(message, "role")
            if not isinstance(role, str):
                raise TypeError("Expected a role string")
            dialogue.append((role, _text(message)))
        texts = [_text(c) for c in candidates]
        try:
            sanitize_runtime_payload(dict(problem=problem, messages=dialogue, candidates=texts))
        except (ValueError, RecursionError):
            raise ObserverUnavailable("Blocked observer input") from None
        prefix = f"{_READOUT}\nProblem: {problem}\n"
        prefix += "".join(f"{role}: {text}\n" for role, text in dialogue)
        before = self._read(prefix + _SUFFIX)
        counts = Counter(texts)
        post = {s: self._read(prefix + "tutor: " + s + "\n" + _SUFFIX) for s in counts}
        scores = []
        for text in texts:
            after = post[text]
            scores.append(dict(u_post_hinf=after["hinf"], u_post_h1=after["h1"],
                               delta_u_hinf=before["hinf"] - after["hinf"],
                               delta_u_h1=before["h1"] - after["h1"],
                               latency_ms=after["latency_ms"] / counts[text]
                               + before["latency_ms"] / len(texts)))
        return dict(u_pre_hinf=before["hinf"], u_pre_h1=before["h1"], candidates=scores)
