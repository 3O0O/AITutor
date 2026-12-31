"""Durable, deterministic snapshots and configuration checks for a single run."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable


def encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def digest(value: Any) -> str:
    return hashlib.sha256(encode(value).encode()).hexdigest()


def seed_for(*parts: Any) -> int:
    return int(digest(parts)[:8], 16) & 0x7fffffff


def _unique(pairs: list) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def _invalid(value: str):
    raise ValueError(f"Invalid JSON number {value}")


def parse_object(text: str) -> dict:
    row = json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid)
    if type(row) is not dict:
        raise ValueError("Expected a JSON object")
    return row


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with Path(path).open(encoding="utf-8") as stream:
        for n, line in enumerate(stream, 1):
            try:
                rows.append(parse_object(line))
            except ValueError as exc:
                raise ValueError(f"{path} line {n}: {exc}") from exc
    return rows


def atomic_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix="."+path.name, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def snapshot(path: Path, rows: Iterable[dict]) -> None:
    atomic_text(path, "".join(encode(row)+"\n" for row in rows))


def check_output(out: Path) -> Path:
    out = Path(out).resolve()
    root = Path(__file__).resolve().parent
    if (out in (root, *root.parents) or root/"data" in (out, *out.parents)
            or root/"tests" in (out, *out.parents)
            or (root.parent in out.parents and root not in out.parents)):
        raise ValueError("Use a dedicated run directory, such as v4_multiturn/runs/eye")
    return out


@contextmanager
def run_lock(out: Path, config: dict):
    out = check_output(out)
    out.mkdir(parents=True, exist_ok=True)
    with (out/".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        modules = ("storage", "client", "prompts", "state", "analyzer", "policies",
                   "grading", "controller", "rollout", "track_b_runner")
        sources = {name: hashlib.sha256(Path(__file__).with_name(name+".py").read_bytes()).hexdigest()
                   for name in modules}
        frozen = encode(dict(config, sources=sources))+"\n"
        path = out/"config.json"
        if path.exists():
            previous = path.read_text(encoding="utf8")
            # Baselines may precede the first frozen arm. Bind its artifact
            # once under the same lock, without relaxing any other run pin.
            if config.get("track") == "A" and previous != frozen:
                original = parse_object(previous)
                if config["controller"] is None:
                    frozen = encode(dict(config, sources=sources, controller=original.get("controller")))+"\n"
                elif previous == encode(dict(config, sources=sources, controller=None))+"\n":
                    atomic_text(path, frozen)
                    previous = frozen
            if previous != frozen:
                raise ValueError("Configuration, inputs or protocol changed. Use a new run directory.")
        else:
            if any((out/name).exists() for name in ("results.jsonl", "turn0_cache.jsonl",
                                                   "stage1_prefix_packets.jsonl", "call_ledger.jsonl")):
                raise ValueError("Refusing to reuse checkpoints without a configuration")
            atomic_text(path, frozen)
        yield
