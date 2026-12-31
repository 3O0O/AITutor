"""V6-only write boundary and local serving configuration.

v4.storage.check_output intentionally excludes sibling projects. Keep the
original checks intact and initialize only the storage-dependent parts here.
"""
from __future__ import annotations

import fcntl
import hashlib
import threading
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from v4_multiturn.client import Client, ROLES, add_client_args, endpoints_from_args
from v4_multiturn.storage import atomic_text, encode

ROOT = Path(__file__).resolve().parent
V4 = ROOT.parent / "v4_multiturn"
VALIDATION = V4 / "runs/validation_v42"


def output_path(path) -> Path:
    actual = Path(path).resolve()
    if ROOT not in actual.parents:
        raise ValueError(f"Output must stay inside {ROOT}")
    return actual


def check_run_tree(path) -> Path:
    """Protect fixed child paths used by inherited caches and append-only logs."""
    out = output_path(path)
    if out.exists():
        for p in out.rglob("*"):
            if p.is_symlink() or (p.is_file() and p.stat().st_nlink > 1):
                raise ValueError(f"Linked run entry: {p}")
    return out


@contextmanager
def run_lock(out, config):
    out = check_run_tree(out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        files = [V4 / (name + ".py") for name in (
            "client", "storage", "grading", "policies", "analyzer", "state",
            "prompts", "rollout", "track_b_runner", "controller")]
        files += [ROOT.parent / "v5_error_intervention/exact_math.py"]
        files += [ROOT / (name + ".py") for name in (
            "__init__", "common", "prompts_v6", "analyzer_v6", "policies_v6")]
        files.append(ROOT / "arithmetic_evidence.py")
        if config.get("policy") == "V6" or "V6" in config.get("policies", ()):
            files.extend(sorted((ROOT / "legacy").glob("*.py")))
        runner = {"A": "rollout_v6", "slice": "slice_check_5",
                  "sanity": "sanity_check_4"}.get(config["track"], "track_b_v6")
        files.append(ROOT / (runner + ".py"))
        hashes = {str(p.relative_to(ROOT.parent)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in files}
        frozen = encode(dict(config, sources=hashes)) + "\n"
        path = out / "config.json"
        if path.exists():
            if path.read_text(encoding="utf8") != frozen:
                raise ValueError("Inputs, configuration or sources changed. Use a new directory.")
        else:
            if any(p.name not in (".lock", "call_cache") for p in out.iterdir()) or (
                    (out / "call_cache").exists() and any((out / "call_cache").iterdir())):
                raise ValueError("Refusing to reuse artifacts without configuration")
            atomic_text(path, frozen)
        yield


def add_endpoint_args(parser):
    add_client_args(parser)
    parser.set_defaults(tutor_url="http://localhost:18002/v1", tutor_model="Eduardo-27b",
                        student_url="http://localhost:18001/v1",
                        analyzer_url="http://localhost:18000/v1", tutor_thinking=False, analyzer_thinking=True,
                        **{role + "_api_key": "" for role in ROLES})


# vLLM closes its internal reasoning block at this point. The JSON response
# still has the remaining context-clamped allocation, up to 10,240 tokens total.
# These values are part of the frozen run identity, including its private cache.
THINKING_BUDGETS = {"pass1": 1400, "pass1_confirm": 2048, "pass2": 640, "router": 768}


class LocalClient(Client):
    """Use v4's unchanged request, tokenizer, coalescing, cache and ledger code."""

    def public_config(self):
        result = super().public_config()
        if "analyzer" in result:
            result["analyzer"]["thinking_token_budgets"] = dict(THINKING_BUDGETS)
        return result

    def _budget(self, ep, payload, log):
        budget = super()._budget(ep, payload, log)
        limit = THINKING_BUDGETS.get(log["task"])
        if limit and log["role"] == "analyzer" and log["enable_thinking"]:
            # Reserve at least half of a very short context for structured output.
            tokens = min(limit, budget["max_tokens"] // 2)
            if tokens:
                payload["thinking_token_budget"] = budget["thinking_token_budget"] = tokens
        return budget

    def __init__(self, endpoints, out, workers=8, retries=2, timeout=600.0):
        if workers < 1 or retries < 0 or timeout <= 0:
            raise ValueError("Invalid client limits")
        for ep in endpoints.values():
            for url in (ep.base, ep.tokenize):
                if urlsplit(url).hostname != "localhost":
                    raise ValueError("Only localhost model and tokenizer URLs are allowed")
        out = check_run_tree(out)
        self.endpoints = dict(endpoints)
        self.retries, self.timeout = retries, timeout
        self._local = threading.local()
        self._slots = threading.BoundedSemaphore(workers)
        self._lock = threading.Lock()
        self._pending = {}
        self.cache = out / "call_cache"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.ledger = out / "call_ledger.jsonl"
        self.api_calls = self.cache_hits = 0
        self._ledger_ready = False


def make_client(args, out):
    return LocalClient(endpoints_from_args(args), out, args.workers,
                       retries=getattr(args, "retries", 2), timeout=getattr(args, "timeout", 600.0))
