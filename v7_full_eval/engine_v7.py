"""Depth-ready vLLM requests, exact prefix sharing and private raw records.

One Engine per run directory. All work is scheduled locally with numeric
loopback URLs (including forwarded peers). No output is silently shortened to
fit a context window. A completed invalid generation is charged and cached.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict, deque
from copy import deepcopy
from pathlib import Path
import time
from urllib.parse import urlsplit
from ipaddress import IPv4Address, IPv6Address

from v4_multiturn.client import parse_response, DATE, LLAMA, QWEN
from v4_multiturn.storage import seed_for
if __package__:
    from .dag_cache_v7 import DAGCache, digest, request_key
else:
    from dag_cache_v7 import DAGCache, digest, request_key

STUDENT = ("student", "post_test")
ROOT = Path(__file__).resolve().parent


class Completion(str):
    """Public text only. Private response fields remain in the WAL."""
    def __new__(cls, row):
        obj = super().__new__(cls, row["public_text"])
        obj.key, obj.attempt = row["key"], row["attempt"]
        obj.finish_reason, obj.eoc_triggered = row["finish_reason"], row["eoc_triggered"]
        obj.seed = row["payload"]["seed"]
        return obj

    def __deepcopy__(self, memo):
        return self


class GenerationError(RuntimeError):
    def __init__(self, row):
        super().__init__(f'{row["role"]}: {row["error"]} at {row["key"]}')
        self.key, self.finish_reason, self.attempt = row["key"], row["finish_reason"], row["attempt"]


class _ReadyPool:
    """Per endpoint, round-robin between ready (role,depth) queues.

    No barrier between siblings or unrelated trajectories. A deep trajectory
    or student dialogue cannot starve behind a new wave of post-test draws.
    """
    def __init__(self, limit):
        self.limit = limit
        self.running = set()
        self.ready = OrderedDict()

    async def submit(self, channel, work):
        result = asyncio.get_running_loop().create_future()
        self.ready.setdefault(channel, deque()).append((work, result))
        self._dispatch()
        return await result

    def _dispatch(self):
        while self.ready and len(self.running) < self.limit:
            channel, waiting = self.ready.popitem(last=False)
            work, result = waiting.popleft()
            if waiting:
                self.ready[channel] = waiting
            task = asyncio.create_task(work())
            self.running.add(task)
            task.add_done_callback(lambda t, f=result: self._finish(t, f))

    def _finish(self, task, future):
        self.running.remove(task)
        if task.cancelled():
            future.cancel()
        elif task.exception() is not None:
            if not future.done():
                future.set_exception(task.exception())
        elif not future.done():
            future.set_result(task.result())
        self._dispatch()


def _base(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "http" or parsed.hostname not in ("localhost", str(IPv4Address(0x7f000001)), str(IPv6Address(1)))
            or parsed.username is not None or parsed.query or parsed.fragment
            or parsed.path.rstrip("/") not in ("", "/v1")):
        raise ValueError("Supply a loopback vLLM URL")
    return url.rstrip("/").removesuffix("/v1")


def _template(student, thinking):
    return dict(enable_thinking=thinking, **({"date_string": DATE} if student else {}))


class Engine:
    def __init__(self, out, endpoints, *, analyzer=QWEN, student=LLAMA,
                 model_root=ROOT.parent.parent / "models", seed=0, active=128,
                 max_len=24576, student_max_len=16384, concurrency=128,
                 return_token_ids=False, timeout=900., transport=None):
        if min(active, concurrency, max_len, student_max_len, timeout) <= 0:
            raise ValueError("Expected positive limits")
        out = Path(out).resolve()
        if not any(ROOT / name in out.parents for name in ("private", "runs")):
            raise ValueError("Keep each run under private or runs")
        if (out / "wal.jsonl").is_symlink():
            raise ValueError("Linked run log")
        self.cache = DAGCache(out / "wal.jsonl")
        self.endpoints = {}
        self._pools = {}
        for model, urls in endpoints.items():
            if not model or Path(model).name != model or model == "..":
                raise ValueError("Use served model names, not paths")
            addresses = [urls] if isinstance(urls, str) else list(urls)
            if not addresses:
                raise ValueError("Missing endpoints")
            self.endpoints[model] = [_base(u) for u in addresses]
            for url in self.endpoints[model]:
                self._pools.setdefault(url, _ReadyPool(concurrency))
        self.analyzer, self.student = analyzer, student
        self.max_len, self.student_max_len = max_len, student_max_len
        self.model_root = Path(model_root) if model_root is not None else None
        self._tokenizers, self._locks = {}, {}
        self.seed, self.active, self.concurrency = seed, active, concurrency
        self.return_token_ids = return_token_ids
        self.timeout, self._transport = timeout, transport
        self._session = None

    async def __aenter__(self):
        if self._transport is None:
            import aiohttp
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.timeout),
                connector=aiohttp.TCPConnector(limit=0, limit_per_host=self.concurrency,
                                               keepalive_timeout=60), trust_env=False)
        try:
            await self.cache.__aenter__()
        except BaseException:
            if self._session:
                await self._session.close()
            raise
        return self

    async def __aexit__(self, *exc):
        try:
            await self.cache.__aexit__(*exc)
        finally:
            if self._session:
                await self._session.close()

    def summary(self):
        return self.cache.summary()

    def route(self, model, family):
        addresses = self.endpoints[model]
        return addresses[seed_for("affinity", family) % len(addresses)]

    async def run(self, factories):
        """Each no-argument factory drives one trajectory through all depths."""
        jobs = list(factories)
        pending = iter(enumerate(jobs))
        results = [None] * len(jobs)

        async def worker():
            for index, create in pending:
                results[index] = await create()

        workers = [asyncio.create_task(worker()) for _ in range(min(self.active, len(jobs)))]
        try:
            await asyncio.gather(*workers)
        finally:
            for task in workers:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
        return results

    async def _post(self, url, payload):
        if self._transport is not None:
            return await self._transport(url, payload)
        import aiohttp
        try:
            async with self._session.post(url, json=payload, allow_redirects=False) as response:
                if response.status == 200:
                    return await response.json()
                text = (await response.text())[:800]
                msg = f"HTTP {response.status} at {url}: {text}"
                if response.status in (408, 429, 500, 502, 503, 504):
                    raise ConnectionError(msg)
                raise RuntimeError(msg)
        except aiohttp.ClientError as exc:
            raise ConnectionError(str(exc)) from exc

    def _encode(self, model, messages, template):
        if model not in self._tokenizers:
            from transformers import AutoTokenizer
            self._tokenizers[model] = AutoTokenizer.from_pretrained(
                str(self.model_root / model), local_files_only=True, trust_remote_code=False)
        return list(self._tokenizers[model].apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True, return_dict=False, **template))

    async def _local(self, model, messages, template):
        if self.model_root is None or not (self.model_root / model).is_dir():
            return None
        async with self._locks.setdefault(model, asyncio.Lock()):
            return await asyncio.to_thread(self._encode, model, messages, template)

    async def _remote(self, url, model, messages, template):
        data = await self._post(url + "/tokenize", dict(model=model, messages=messages,
                                chat_template_kwargs=template, add_generation_prompt=True))
        ids = data["tokens"]
        if not ids or data.get("count", len(ids)) != len(ids):
            raise ValueError("Invalid vLLM token IDs/count")
        return ids, data.get("max_model_len")

    async def parity(self, model, messages, thinking=False, *, family=""):
        url = self.route(model, family)
        template = _template(model == self.student, thinking)
        local = await self._local(model, messages, template)
        remote, limit = await self._remote(url, model, messages, template)
        return dict(model=model, url=url, template=template, max_model_len=limit,
                    local_ids=local, remote_ids=remote, equal=local == remote)

    async def _generate(self, url, payload, key, meta, enqueued):
        """Prepare and send one physical chat request. Keep every raw completion."""
        started = time.monotonic()
        model, messages = payload["model"], payload["messages"]
        template = payload["chat_template_kwargs"]
        student = meta["role"] in STUDENT
        local = await self._local(model, messages, template)
        limit = self.student_max_len if student else self.max_len
        for retry in range(3):
            try:
                if local is None:
                    ids, reported = await self._remote(url, model, messages, template)
                    if reported:
                        limit = min(limit, reported)
                else:
                    ids = local
                if len(ids) + payload["max_tokens"] > limit:
                    raise ValueError(f'{len(ids)} prompt + {payload["max_tokens"]} generation '
                                     f'exceeds {model} context {limit}. No clipping permitted.')
                sent = time.monotonic()
                response = await self._post(url + "/v1/chat/completions", payload)
                break
            except (OSError, asyncio.TimeoutError) as exc:
                await self.cache.log_error(dict(meta, key=key, url=url, retry=retry,
                                                timestamp=time.time(), error=repr(exc)))
                if retry == 2:
                    raise
                await asyncio.sleep(.25 * 2 ** retry)
        end = time.monotonic()
        choice, usage = response["choices"][0], response["usage"]
        message = dict(choice["message"])
        for field in ("eoc_triggered", "eoc_requested", "eoc_marker"):
            if field in choice or field in response:
                message[field] = choice.get(field, response.get(field))
        reason = choice["finish_reason"]
        parsed = parse_response(message, reason, choice.get("stop_reason", response.get("stop_reason")))
        error = parsed["error"]
        if student and parsed["eoc_triggered"]:
            error = error or "unexpected_eoc"
        served_ids = response.get("prompt_token_ids")
        if usage["prompt_tokens"] != len(ids) or (served_ids is not None and ids != served_ids):
            error = "tokenizer_mismatch"
        return dict(payload=payload, response=response, url=url, usage=usage,
                    tokens=usage["prompt_tokens"] + usage["completion_tokens"],
                    finish_reason=reason, eoc_triggered=parsed["eoc_triggered"],
                    cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                    error=error, public_text=parsed["public_text"],
                    tokenizer="http" if local is None else "local", prompt_ids_sha256=digest(ids),
                    queue_s=started-enqueued, latency_s=end-sent, total_s=end-enqueued,
                    finished_at=time.time(), transport_retries=retry)

    async def _schedule(self, url, payload, key, meta, queued):
        return await self._pools[url].submit(
            (meta["role"], meta["turn"]), lambda: self._generate(url, payload, key, meta, queued))

    def bind(self, *, policy, family, history, turn, tutor, track):
        # Snapshot public history now. Masked post-tests must also carry the
        # original full history here, even though it isn't sent to the model.
        prefix = digest([track, family, history])

        async def call(role, messages, *, slot, temperature, max_tokens=None,
                       thinking=False, budget=None, schema=None, top_p=1., top_k=None):
            student = role in STUDENT
            endpoint_role = "student" if student else ("tutor" if role == "draft" else "analyzer")
            model = {"student": self.student, "analyzer": self.analyzer, "tutor": tutor}[endpoint_role]
            url = self.route(model, family)
            cap = 3072 if student else 10240
            if max_tokens is not None and max_tokens != cap:
                raise ValueError(f"Wrong cap for {role}. Expected {cap}.")
            if student and (thinking or temperature != .6):
                raise ValueError("Student requires T=0.6 and no thinking")
            if budget is not None and (not thinking or type(budget) is not int or not 0 < budget < cap):
                raise ValueError("Invalid thinking budget")
            if role == "gate" and thinking:
                raise ValueError("GATE thinking must be disabled")
            if not isinstance(slot, str) or not slot:
                raise ValueError("Use explicit nonempty sampling slots")
            body = dict(model=model, messages=deepcopy(messages), temperature=temperature,
                        max_tokens=cap, top_p=top_p, chat_template_kwargs=_template(student, thinking),
                        skip_special_tokens=False)
            if top_k is not None:
                body["top_k"] = top_k
            if self.return_token_ids:
                body["return_token_ids"] = True
            if budget is not None:
                body["thinking_token_budget"] = budget
            if isinstance(schema, dict):
                body["response_format"] = dict(type="json_schema",
                                               json_schema=dict(name="decision", schema=schema, strict=True))
            elif schema in (True, "json"):
                body["response_format"] = {"type": "json_object"}
            elif schema not in (None, False):
                raise ValueError("Invalid response schema")

            for attempt in range(3 if student else 1):
                # Common random numbers across policies and teachers, different
                # draws/retries. Diverged histories still have distinct keys.
                seed = seed_for(self.seed, family, track, turn, role, slot, attempt)
                payload = dict(body, seed=seed)
                key = request_key(endpoint_role, payload, prefix)
                meta = dict(policy=policy, family=family, turn=turn, track=track, tutor=tutor,
                            role=role, slot=slot, attempt=attempt, prefix=prefix)
                queued = time.monotonic()

                async def generate():
                    return await self._schedule(url, payload, key, meta, queued)

                row = await self.cache.resolve(key, meta, generate)
                if row["error"] == "tokenizer_mismatch":
                    raise RuntimeError(f"Served prompt differs from tokenizer at {key}")
                if not row["error"]:
                    return Completion(row)
            raise GenerationError(row)

        return call
