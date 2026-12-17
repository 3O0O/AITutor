"""One-way public-stem requests and immutable guide preparation before scoring."""
from collections import Counter
import json
import os
import re
import subprocess
import time
from protocol import HERE, ROOT, RUN, digest, read, require, save, wire

MODEL = "<MODEL_ROOT>/Qwen3-14B"
PINS = RUN / "summary/guide_model.json"
CACHE = RUN / "guides.json"
CHILD = [str(ROOT / ".venv-omni/bin/python"), "-Bu", str(HERE / "guide_worker.py")]


def copied(text, private):
    """Mechanical copy alarm. Asking a similar question in new words is allowed."""
    if re.search(r"(?i)\b(?:private|hidden|secret|internal)\s+(?:guide|note|hint|instructions?)s?\b"
                 r"|<\|(?:im_start|im_end)\|>|</?think>|\bQwen3-14B\b", text):
        return True
    words = lambda s: re.findall(r"\w+", s.casefold())
    src, dst = words(private), words(text)
    n = min(12, len(src))
    if not n:
        return False
    windows = {tuple(src[i:i+n]) for i in range(len(src)-n+1)}
    return any(tuple(dst[i:i+n]) in windows for i in range(len(dst)-n+1))


def validate_public(rows):
    require(isinstance(rows, list) and len(rows) == 124 and
            all(set(r) == {"idx", "problem"} and type(r["idx"]) is int and
                isinstance(r["problem"], str) and r["problem"].strip() and
                not re.search(r"<\||</?think>", r["problem"], re.I) for r in rows)
            and len({r["idx"] for r in rows}) == 124, "guide request boundary")
    return rows


def public():
    return validate_public([dict(idx=r["idx"], problem=r["problem"])
                            for name in ("sanity", "panel") for r in read(RUN / f"public/{name}.json")])


def preflight(full=True):
    """Full mode hashes every shard. Repeat checks compare size/mtime and rehash metadata."""
    return json.loads(subprocess.check_output(CHILD + ["pin" if full else "verify"],
                      env=dict(os. environ, CUDA_VISIBLE_DEVICES=""), stdin=subprocess.DEVNULL))


def validate_cache(cache, rows):
    from guide_logic import safe
    require(set(cache) == {str(r["idx"]) for r in rows}, "guide coverage")
    for row in rows:
        r = cache[str(row["idx"])]
        require(r["stem_sha256"] == digest(row["problem"]) and r["sha256"] == digest(r["text"])
                and safe(r["text"]) and 0 < r["tokens"] <= 96, "invalid cached guide")
    return {int(i): r["text"] for i, r in cache.items()}


def read_guides():
    summary = read(RUN / "summary/guide.json")
    raw = CACHE.read_bytes()
    require(summary["cache_sha256"] == digest(raw), "post-prepare guide drift")
    cache = json.loads(raw)
    for r in cache.values():
        sources = r["evidence"]
        require([d["role"] for d in sources] == ["solve","challenge","guide"] and
                sources[0]["seed"] != sources[1]["seed"] and
                all(0 < d["output_tokens"] <= cap for d,cap in zip(sources, (1024,1024,96))),
                "invalid guide derivation ledger")
    return validate_cache(cache, public())


def check_release(before, loaded, after):
    require(loaded - before >= 26000 and loaded - after >= 26000 and
            after <= before + 256, "Qwen3-14B load/release failed")


def prepare():
    import torch
    rows = public()
    require(not CACHE.exists() and int(os. environ["SLURM_JOB_ID"]) > 0, "guide cache already built")
    def used():
        torch.cuda.synchronize()
        free, total = torch.cuda.mem_get_info(0)
        return (total - free) / 2**20
    before = used()
    require(before < 4096, "prepare guides before loading other models")
    start = time.monotonic()
    # subprocess.run waits for process teardown and destruction of the entire CUDA context.
    data = json.loads(subprocess.check_output(CHILD + ["run"], input=wire(rows).encode()))
    time.sleep(1)
    after = used()
    info = data["summary"]
    check_release(before, info["loaded_mib"], after)
    cache = data["guides"]
    validate_cache(cache, rows)
    save(CACHE, cache)
    CACHE.chmod(0o400)
    info.update(before_mib=before, after_mib=after, released=True, elapsed_s=time.monotonic()-start,
                cache_sha256=digest(CACHE.read_bytes()), count=len(cache),
                unresolved=sum(r["unresolved"] for r in cache.values()),
                fallback=sum(r["fallback"] for r in cache.values()),
                max_tokens=max(r["tokens"] for r in cache.values()))
    scored = [cache[str(r["idx"])] for r in rows[4:]]
    info["scored"] = dict(count=len(scored), unresolved=sum(r["unresolved"] for r in scored),
        fallback=sum(r["fallback"] for r in scored),
        issues=dict(Counter(i for r in scored for i in r["issues"])),
        arithmetic=dict(Counter(n["arithmetic"] for r in scored for n in r["notes"])),
        total_new_tokens=sum(d["output_tokens"] for r in scored for d in r["evidence"]))
    save(RUN / "summary/guide.json", info)
    return read_guides()
