"""Three independent Chat Completions routes with a shared concurrency limit.

Every connection belongs to one thread. JSON cache entries are private (they may
contain reasoning). The append-only ledger has one line per logical network call,
including failed calls, with retry and budgeting information but no prompt or key.
Use a single writer process for any run directory.
"""
from __future__ import annotations

import argparse
import html
import http.client
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .storage import atomic_text, check_output, digest, encode, parse_object
else:
    from storage import atomic_text, check_output, digest, encode, parse_object


ROLES = ("tutor", "analyzer", "student")
QWEN = "Qwen3.8-27B"
LLAMA = "Llama-3.1-8B-Instruct"
DATE = "25 Dec 2026"  # Freeze Llama's time-dependent chat template.
CONTEXT = 16384


@dataclass(frozen=True)
class Endpoint:
    url: str
    model: str
    api_key: str = field(default="", repr=False)
    enable_thinking: bool = False
    max_model_len: int = CONTEXT
    tokenize_url: str | None = None
    checkpoint: str | None = None  # Actual checkpoint when the service exposes an opaque alias.

    def __post_init__(self):
        for url in (self.url, self.tokenize_url or self.url):
            p = urlsplit(url)
            if (p.scheme not in ("http", "https") or not p.hostname or p.username is not None
                    or p.query or p.fragment):
                raise ValueError("Supply an HTTP(S) base URL without credentials or query")
        if (not self.model.strip() or type(self.enable_thinking) is not bool
                or (self.checkpoint is not None and not self.checkpoint.strip())
                or type(self.max_model_len) is not int or self.max_model_len <= 0):
            raise ValueError("Invalid endpoint model, thinking flag or context size")
        if self.api_key and (not self.api_key.isascii() or not self.api_key.isprintable()):
            raise ValueError("API key contains invalid header characters")

    @property
    def base(self) -> str:
        return self.url.rstrip("/").removesuffix("/chat/completions")

    @property
    def tokenize(self) -> str:
        return self.tokenize_url or self.base.removesuffix("/v1") + "/tokenize"

    def public_config(self) -> dict:
        """Run identity excludes transport addresses and declared serving aliases."""
        return dict(checkpoint=self.checkpoint or self.model,
                    enable_thinking=self.enable_thinking, max_model_len=self.max_model_len)


def add_client_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--max-model-len", type=int, default=CONTEXT)
    parser.add_argument("--analyzer-checkpoint", choices=[QWEN],
                        help="Declare the frozen checkpoint when --analyzer-model is a serving alias")
    parser.add_argument("--tutor-checkpoint",
                        help="Declare the actual tutor checkpoint when --tutor-model is a serving alias")
    for role in ROLES:
        prefix = "--" + role + "-"
        port = 8001 if role == "student" else 8000
        parser.add_argument(prefix + "url", default=f"http://localhost:{port}/v1")
        parser.add_argument(prefix + "model", default=LLAMA if role == "student" else QWEN)
        parser.add_argument(prefix + "api-key", default=os.getenv(role.upper() + "_API_KEY", ""))
        parser.add_argument(prefix + "tokenize-url")
        parser.add_argument(prefix + "thinking", action=argparse.BooleanOptionalAction,
                            default=role == "tutor")


def endpoints_from_args(args: argparse.Namespace) -> dict[str, Endpoint]:
    config = vars(args)
    return {role: Endpoint(config[role + "_url"], config[role + "_model"],
                           config[role + "_api_key"], config[role + "_thinking"],
                           args.max_model_len, config[role + "_tokenize_url"],
                           config.get(role + "_checkpoint"))
            for role in ROLES}


_MARKER = r"(?:end[ _]of[ _]conversation|eoc)"
_EOC = re.compile(rf"(?:<{_MARKER}>|<\|{_MARKER}\|>|end_of_conversation|EOC)", re.I)
_EOS = re.compile(r"(?:\s*<\|(?:im_end|endoftext|eot_id|end_of_text)\|>)+\s*\Z", re.I)
_OPEN = re.compile(r"<\s*think\s*>", re.I)
_CLOSE = re.compile(r"<\s*/\s*think\s*>", re.I)
_META = re.compile(
    r"<\|[^<>\n]*\|>|<\s*\|?\s*/?\s*(?:think(?:ing)?|analysis|reasoning|final|scratchpad|reflection|"
    r"tool_call|system|user|assistant|end[_ ]of[_ ]conversation|eoc)\b"
    r"|</?[A-Za-z][\w:.-]*\s*/?>|\[/?(?:think|analysis|reasoning|scratchpad|INST)\]", re.I)


def clean_public(text: str) -> bool:
    """Reject leftover control markup, including escaped or incomplete tags."""
    return isinstance(text, str) and not _META.search(html.unescape(text))


def parse_response(message: dict, finish_reason: str, stop_reason=None) -> dict:
    """Parse split reasoning, inline blocks and template-prefilled opening tags.

    No inference from a model name or the absence of tags. Only a final standalone
    marker or a structured stop signal ends a conversation, never quoted reasoning.
    """
    raw = message.get("content")
    raw = "" if raw is None else raw
    private = message.get("reasoning_content") or message.get("reasoning") or ""
    if not isinstance(raw, str) or not isinstance(private, str):
        raise ValueError("Expected text in model content and reasoning")
    visible = _EOS.sub("", raw).strip()
    error = None
    close = _CLOSE.search(visible)
    if close:
        prefix = _OPEN.sub("", visible[:close.start()], count=1).strip()
        if _OPEN.search(prefix):
            error = "malformed_think"
        private = "\n".join(x for x in (private, prefix) if x)
        visible = visible[close.end():].strip()
    elif _OPEN.search(visible):
        private = "\n".join(x for x in (private, visible) if x)
        visible, error = "", "unclosed_think"

    marker = None
    last = visible.split("\n")[-1].strip()
    if _EOC.fullmatch(last):
        marker = last
        visible = visible.rpartition("\n")[0].rstrip()
    for signal in (stop_reason, finish_reason, message.get("eoc_marker")):
        if isinstance(signal, str) and _EOC.fullmatch(signal.strip()):
            marker = marker or signal.strip()
    if message.get("eoc_triggered") is True or message.get("eoc_requested") is True:
        marker = marker or "EOC"
    truncated = finish_reason in ("length", "max_tokens")
    if not clean_public(visible):
        error = error or "meta_leak"
    elif truncated:
        error = error or "truncated"
    elif finish_reason != "stop" and not _EOC.fullmatch(str(finish_reason)):
        error = error or "unexpected_finish"
    elif not visible and not marker:
        error = error or "empty_response"
    return dict(raw_text=raw, reasoning_text=private, public_text="" if error else visible,
                eoc_triggered=bool(marker) and not error, eoc_marker=marker,
                finish_reason=finish_reason, stop_reason=stop_reason, truncated=truncated, error=error)


class HTTPFailure(RuntimeError):
    def __init__(self, status: int, route: str):
        self.status = status
        super().__init__(f"HTTP {status} at {route}")


class Client:
    def __init__(self, endpoints: dict[str, Endpoint], out: Path, workers: int = 8,
                 retries: int = 2, timeout: float = 300.0):
        if workers < 1 or retries < 0 or timeout <= 0:
            raise ValueError("Invalid workers, retries or timeout")
        self.endpoints = dict(endpoints)
        self.retries, self.timeout = retries, timeout
        self._local = threading.local()
        self._slots = threading.BoundedSemaphore(workers)
        self._lock = threading.Lock()
        self._pending: dict[str, threading.Event] = {}
        out = check_output(out)
        self.cache = out / "call_cache"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.ledger = out / "call_ledger.jsonl"
        self.api_calls = self.cache_hits = 0
        self._ledger_ready = False

    def public_config(self) -> dict:
        return {role: ep.public_config() for role, ep in self.endpoints.items()}

    def _recover_ledger(self) -> None:
        # A crash during append can leave an uncommitted tail. Only a newline
        # commits a record. Never skip or repair a malformed committed row.
        with self.ledger.open("a+b") as f:
            f.seek(0)
            while True:
                start = f.tell()
                line = f.readline()
                if not line:
                    break
                if not line.endswith(b"\n"):
                    f.truncate(start)
                    break
                parse_object(line.decode())

    def _record(self, row: dict) -> None:
        data = encode(row).encode() + b"\n"
        with self._lock:
            if not self._ledger_ready:
                self._recover_ledger()
                self._ledger_ready = True
            with self.ledger.open("ab", buffering=0) as f:
                if f.write(data) != len(data):
                    self._ledger_ready = False
                    raise OSError("Incomplete call ledger write")
                os.fsync(f.fileno())

    def _post(self, url: str, payload: dict, key: str, log: dict) -> dict:
        target = urlsplit(url)
        pool = self._local.__dict__.setdefault("pool", {})
        conn_type = (http.client.HTTPSConnection if target.scheme == "https"
                     else http.client.HTTPConnection)
        origin = (target.scheme, target.netloc)
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        body = encode(payload).encode()
        for attempt in range(self.retries + 1):
            if origin not in pool:
                pool[origin] = conn_type(target.hostname, target.port, timeout=self.timeout)
            conn = pool[origin]
            try:
                conn.request("POST", target.path, body, headers)
                response = conn.getresponse()
                raw = response.read()
                if response.status != 200:
                    raise HTTPFailure(response.status, target.path)
                return parse_object(raw.decode())
            except (http.client.HTTPException, OSError, HTTPFailure) as exc:
                pool.pop(origin).close()
                if isinstance(exc, HTTPFailure) and not (
                        exc.status in (408, 429) or 500 <= exc.status < 600 and exc.status != 501):
                    raise
                if attempt >= self.retries:
                    raise
                log["retries"].append(dict(route=target.path, error=str(exc)))
                time.sleep(min(8.0, 0.25 * (2 ** attempt)))
        raise AssertionError("No attempts")

    def _budget(self, ep: Endpoint, payload: dict, log: dict) -> dict:
        body = {k: payload[k] for k in ("model", "messages", "chat_template_kwargs")}
        limit = ep.max_model_len
        try:
            response = self._post(ep.tokenize, dict(body, add_generation_prompt=True),
                                  ep.api_key, log)
        except HTTPFailure as exc:
            if ep.tokenize_url or exc.status not in (404, 405, 501):
                raise
            # Conservative UTF-8 bound for the supported byte-level tokenizers,
            # plus system template, per-message and generation prompt framing.
            count = 320 + sum(32 + len(m["content"].encode()) for m in body["messages"])
            source = "bytes_plus_framing"
            log["tokenize_unavailable"] = exc.status
        else:
            count = response.get("count")
            if count is None and isinstance(response.get("tokens"), list):
                count = len(response["tokens"])
            reported = response.get("max_model_len", limit)
            if any(type(v) is not int or v <= 0 for v in (count, reported)):
                raise ValueError("Invalid tokenizer count or context")
            limit = min(limit, reported)
            source = "tokenize"
        requested = payload["max_tokens"]
        return dict(prompt_tokens=count, context=limit, source=source,
                    requested_max_tokens=requested, max_tokens=max(0, min(requested, limit-count)))

    def _generate(self, ep: Endpoint, payload: dict, role: str, task: str, key: str) -> dict:
        start = time.monotonic()
        log = dict(role=role, task=task, request=key, model=ep.model, seed=payload["seed"],
                   enable_thinking=payload["chat_template_kwargs"]["enable_thinking"],
                   usage=None, retries=[], truncated=None, error=None)
        try:
            budget = log["budget"] = self._budget(ep, payload, log)
            if budget["max_tokens"] == 0:
                raise ValueError(f"No generation budget left: {budget}")
            with self._lock:
                self.api_calls += 1
            response = self._post(ep.base + "/chat/completions",
                                  dict(payload, max_tokens=budget["max_tokens"]), ep.api_key, log)
            log["usage"] = response.get("usage")
            choice = response["choices"][0]
            message = dict(choice["message"])
            for field in ("eoc_triggered", "eoc_requested", "eoc_marker"):
                if field in choice or field in response:
                    message[field] = choice.get(field, response.get(field))
            result = parse_response(message, choice["finish_reason"],
                                    choice.get("stop_reason", response.get("stop_reason")))
            log.update({k: result[k] for k in ("truncated", "finish_reason", "error", "eoc_triggered")})
            return dict(result, seed=payload["seed"], request=key, budget=budget, usage=log["usage"])
        except Exception as exc:
            log["error"] = type(exc).__name__ + ": " + str(exc)
            raise
        finally:
            log["latency_ms"] = round((time.monotonic() - start) * 1000, 3)
            self._record(log)

    def call(self, role: str, messages: list[dict], *, seed: int, max_tokens: int,
             temperature: float = 0.0, top_p: float = 1.0, enable_thinking: bool | None = None,
             task: str = "", top_k: int | None = None, json_mode: bool = False) -> dict:
        ep = self.endpoints[role]
        thinking = ep.enable_thinking if enable_thinking is None else enable_thinking
        if type(thinking) is not bool or type(seed) is not int or type(max_tokens) is not int or max_tokens < 1:
            raise ValueError("Expected a boolean thinking flag, integer seed and positive token budget")
        template = dict(enable_thinking=thinking)
        if role == "student":
            template["date_string"] = DATE
        # OpenAI SDK extra_body is flattened on the HTTP wire. Preserve special
        # tokens so a backend cannot erase the thinking boundary or natural EOC.
        payload = dict(model=ep.model, messages=messages, seed=seed, max_tokens=max_tokens,
                       temperature=temperature, top_p=top_p, chat_template_kwargs=template,
                       skip_special_tokens=False)
        if top_k is not None:
            payload["top_k"] = top_k
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        # Versioned cold migration. Never read or rewrite endpoint-bound v4 entries.
        # Only an explicit checkpoint declaration unifies different model aliases.
        # Use the effective template flag in payload, not the endpoint default.
        canonical = dict(payload, model=ep.checkpoint or ep.model)
        key = digest(["v4.2", ep.max_model_len, canonical])
        path = self.cache / (key + ".json")
        while True:
            with self._lock:
                if path.exists():
                    self.cache_hits += 1
                    result = parse_object(path.read_text(encoding="utf8"))
                    if result.get("request") != key:
                        raise ValueError("Cached response belongs to a different request")
                    return result
                pending = self._pending.get(key)
                if pending is None:
                    self._pending[key] = threading.Event()
                    break
            pending.wait()
        try:
            with self._slots:
                result = self._generate(ep, payload, role, task, key)
            # Even unusable completions are observations. Reuse them so arms
            # share retries and fallbacks. Transport exceptions never reach here.
            atomic_text(path, encode(result))
            return result
        finally:
            with self._lock:
                self._pending.pop(key).set()
