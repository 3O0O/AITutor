"""Per-server vLLM counter deltas and one-second GPU/gauge samples.

The selected GPU may also host another process. Its utilization and memory are
whole-device readings. Token counters belong to this API endpoint. They isolate
a workload only when it owns the endpoint during the observation window.
"""
from __future__ import annotations

import asyncio
import csv
import math
import re
from statistics import mean
import time
from urllib.parse import urlsplit
from ipaddress import IPv4Address, IPv6Address


def metrics(text):
    """Aggregate engine shards, keeping finish reasons and prefill sources."""
    result = {}
    for line in text.splitlines():
        if not line.startswith("vllm:"):
            continue
        match = re.match(r'^vllm:([a-zA-Z_0-9:]+)(?:\{(.*)\})?\s+(\S+)', line)
        if not match:
            continue
        name, labels, value = match.groups()
        if name.endswith(("_bucket", "_created", "_info")):
            continue
        try:
            number = float(value)
        except ValueError:
            continue
        if not math.isfinite(number):
            continue
        keys = [name]
        if name in ("request_success_total", "prompt_tokens_by_source_total"):
            field = "finished_reason" if name == "request_success_total" else "source"
            value = re.search(rf'(?:^|,\s*){field}="([^"]+)"', labels or "")
            if value:
                keys.append(name + "/" + value[1])
        for key in keys:
            result[key] = result.get(key, 0.) + number
    return result


async def gpu_sample(device):
    proc = await asyncio.create_subprocess_exec(
        "nvidia-smi", "-i", str(device),
        "--query-gpu=uuid,name,memory.total,memory.used,utilization.gpu,power.draw",
        "--format=csv,noheader,nounits", stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE)
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), 4.)
    except BaseException:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        raise
    if proc.returncode:
        raise RuntimeError(stderr.decode(errors="replace")[:300])
    uuid, card, total, used, util, watts = next(csv.reader(stdout.decode().splitlines(), skipinitialspace=True))
    return dict(uuid=uuid, name=card, total_mib=float(total), mem_mib=float(used), util_pct=float(util),
                power_w=float(watts) if re.fullmatch(r"[0-9.]+", watts) else None)


def summarize(samples, elapsed_s):
    """Throughput denominator is workload wall time, including its fill/drain."""
    first, last = samples[0], samples[-1]
    before, after = first["counters"], last["counters"]
    resets = []

    def delta(*names):
        for name in names:
            if name not in before or name not in after:
                continue
            value = after[name] - before[name]
            if value < 0:
                resets.append(name)
                return None
            return value

    def ratio(n, d):
        return n / d if n is not None and d else None

    def duration(*names):
        for name in names:
            if name+"_count" in after:
                return ratio(delta(name+"_sum"), delta(name+"_count"))

    prompt = delta("prompt_tokens_total")
    decode = delta("generation_tokens_total")
    hits = delta("prefix_cache_hits_total", "gpu_prefix_cache_hits_total")
    queries = delta("prefix_cache_queries_total", "gpu_prefix_cache_queries_total")
    prefill = delta("prompt_tokens_by_source_total/local_compute",
                    "prompt_tokens_by_source_total/computed")
    source = "local_compute" if prefill is not None else None
    cached = delta("prompt_tokens_cached_total", "cached_prompt_tokens_total")
    if prefill is None and prompt is not None and cached is not None and cached <= prompt:
        prefill, source = prompt - cached, "prompt minus cached"
    # Prefix queries may exclude some requests or count retried lookups.
    # Treat them as an estimate of compute only with an identical denominator.
    if (prefill is None and prompt is not None and queries == prompt
            and hits is not None and hits <= prompt):
        prefill, source = prompt - hits, "estimate from matched prefix-query count"
    info = dict(elapsed_s=elapsed_s, sample_count=len(samples),
                observation_s=last["offset_s"] - first["offset_s"],
                failures=sum(len(row["errors"]) for row in samples), counter_resets=resets,
                prompt_tokens=prompt, decode_tokens=decode, prefill_tokens=prefill,
                prefill_source=source, prompt_tps=ratio(prompt, elapsed_s),
                decode_tps=ratio(decode, elapsed_s), prefill_tps=ratio(prefill, elapsed_s),
                apc_hits=hits, apc_queries=queries, apc_rate=ratio(hits, queries),
                preemptions=delta("num_preemptions_total", "preemptions_total"),
                requests=delta("request_success_total"),
                length_finishes=delta("request_success_total/length"),
                mean_queue_s=duration("request_queue_time_seconds"),
                mean_ttft_s=duration("time_to_first_token_seconds"),
                mean_e2e_s=duration("e2e_request_latency_seconds"),
                mean_prefill_s=duration("request_prefill_time_seconds"),
                mean_decode_s=duration("request_decode_time_seconds"),
                mean_inter_token_s=duration("inter_token_latency_seconds", "time_per_output_token_seconds"),
                mean_iteration_tokens=duration("iteration_tokens_total", "iteration_tokens"))
    for label, fields in {
        "running": ("num_requests_running",), "waiting": ("num_requests_waiting",),
        "kv": ("kv_cache_usage_perc", "gpu_cache_usage_perc"),
        "gpu_util_pct": ("util_pct",), "gpu_mem_mib": ("mem_mib",), "gpu_power_w": ("power_w",)
    }.items():
        source = "gpu" if label.startswith("gpu_") else "counters"
        values = []
        for row in samples:
            for field in fields:
                if row[source].get(field) is not None:
                    values.append(row[source][field])
                    break
        info[label + "_mean"] = mean(values) if values else None
        info[label + "_max"] = max(values, default=None)
    return info


class Telemetry:
    def __init__(self, url, *, device=0, interval=1.):
        u = urlsplit(url)
        if (u.scheme != "http" or u.hostname not in ("localhost", str(IPv4Address(0x7f000001)), str(IPv6Address(1)))
                or u.path.rstrip("/") not in ("", "/v1") or u.username or u.query or u.fragment):
            raise ValueError("Use a loopback vLLM base URL")
        if interval <= 0:
            raise ValueError("Sampling interval must be positive")
        self.url = url.rstrip("/").removesuffix("/v1") + "/metrics"
        self.device, self.interval = device, interval
        self.samples = []
        self._done = asyncio.Event()
        self.elapsed_s = None

    async def _metrics(self):
        async with self._session.get(self.url, allow_redirects=False) as response:
            response.raise_for_status()
            data = metrics(await response.text())
            if not data:
                raise ValueError("No vLLM metrics")
            return data

    async def _read(self):
        row = dict(timestamp=time.time(), offset_s=time.monotonic()-self._zero, errors=[])
        results = await asyncio.gather(self._metrics(), gpu_sample(self.device), return_exceptions=True)
        for key, value in zip(("counters", "gpu"), results):
            if isinstance(value, BaseException):
                row["errors"].append(f"{key}: {value!r}")
                row[key] = {}
            else:
                row[key] = value
        row["sample_duration_s"] = time.monotonic()-self._zero-row["offset_s"]
        self.samples.append(row)

    async def _sample(self):
        target = self._start + self.interval
        while not self._done.is_set():
            try:
                await asyncio.wait_for(self._done.wait(), max(0., target-time.monotonic()))
            except asyncio.TimeoutError:
                if not self._done.is_set():
                    await self._read()
                    target = max(target+self.interval, time.monotonic())

    async def __aenter__(self):
        import aiohttp
        self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5), trust_env=False)
        self._zero = time.monotonic()
        try:
            await self._read()
            self._start = time.monotonic()
            self._task = asyncio.create_task(self._sample())
            return self
        except BaseException:
            await self._session.close()
            raise

    async def __aexit__(self, *exc):
        self.elapsed_s = time.monotonic() - self._start
        self._done.set()
        try:
            await self._task
            await self._read()
        finally:
            await self._session.close()

    def summary(self):
        if self.elapsed_s is None:
            raise RuntimeError("End the observation window before computing deltas")
        return summarize(self.samples, self.elapsed_s)
