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
CACHE = RUN / "guides_14b.json"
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
    require(isinstance(rows, list) and len(rows) == 120 and
            all(set(r) == {"idx", "problem"} and type(r["idx"]) is int and
                isinstance(r["problem"], str) and r["problem"].strip() and
                not re.search(r"<\||</?think>", r["problem"], re.I) for r in rows)
            and len({r["idx"] for r in rows}) == 120, "guide request boundary")
    return rows


def public():
    return validate_public([dict(idx=r["idx"], problem=r["problem"])
                            for name in ("panel",) for r in read(RUN / f"public/{name}.json")])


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
    require(before < 21000, "only student permitted during prep")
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
    scored = [cache[str(r["idx"])] for r in rows]
    info["scored"] = dict(count=len(scored), unresolved=sum(r["unresolved"] for r in scored),
        fallback=sum(r["fallback"] for r in scored),
        issues=dict(Counter(i for r in scored for i in r["issues"])),
        arithmetic=dict(Counter(n["arithmetic"] for r in scored for n in r["notes"])),
        total_new_tokens=sum(d["output_tokens"] for r in scored for d in r["evidence"]))
    info["rejections"] = dict(Counter(v for r in scored for v in r["rejections"].values()))
    save(RUN / "summary/guide.json", info)
    return read_guides()

SELF = RUN / "guides_7b.json"


def self_prep(q):
    import torch
    from guide_worker import synthesize, PARAMS
    from runtime import drop_cache
    require(q.tag == "Q" and q. env["transformers"] == "4.51.3" and not SELF.exists(), "self prep")
    rows = public()[:60]
    before = q.model.generation_config.to_dict()
    stats = []
    start = time.monotonic()
    drop_cache()
    torch.cuda.reset_peak_memory_stats()
    avail = torch.cuda.mem_get_info()[0] + torch.cuda.memory_reserved()
    cache = synthesize(q.model, q.tokenizer, rows, stats, student=True)
    require(q.model.generation_config.to_dict() == before, "student contamination")
    require(avail - torch.cuda.max_memory_reserved() >= 4096*2**20, "7B peak reserve")
    validate_cache(cache, rows)
    save(SELF, cache)
    SELF.chmod(0o400)
    save(RUN / "summary/self_prep.json", dict(count=len(rows), batches=stats,
         generation=dict(PARAMS, repetition_penalty=1.), elapsed_s=time.monotonic()-start,
         cache_sha256=digest(SELF.read_bytes()), model=q.model_id, env=q. env,
         fallback=sum(r["fallback"] for r in cache.values()),
         rejections=dict(Counter(v for r in cache.values() for v in r["rejections"].values()))))
    drop_cache()


def read_self():
    require(digest(SELF.read_bytes()) == read(RUN / "summary/self_prep.json")["cache_sha256"],
            "self cache changed")
    cache=read(SELF)
    for g in cache.values():
        derivations=g["evidence"]
        require([x["role"] for x in derivations]==["solve","challenge","guide"] and
                derivations[0]["seed"]!=derivations[1]["seed"] and
                all(0<x["output_tokens"]<=limit for x,limit in zip(derivations,(1024,1024,96))),
                "7B evidence")
    return validate_cache(cache, public()[:60])


def assigned(tag, rows):
    from guide_logic import fallback
    c, s = (read_guides(), read_self()) if tag == "TR" else ({}, {})
    out = {}
    for r in rows:
        i = r["idx"]
        notes = dict(N=None, B=None, R=fallback(r["problem"]))
        if tag == "TR":
            notes.update(U=fallback(""), C=c[i])
            if i in s:
                notes["S"] = s[i]
        out[i] = notes
    return out


def coverage(tag, rows, notes, tok):
    from guide_logic import PROBES
    from protocol import ids
    routing = []
    for row in rows:
        i = row["idx"]
        labels = [n+1 for n, (pattern, _) in enumerate(PROBES) if re.search(pattern,row["problem"],re.I)]
        routing.append(dict(idx=i, topic=labels[0] if labels else 0, matches=labels,
               tokens={a:len(ids(tok,t)) if t else 0 for a,t in notes[i].items()},
               hashes={a:digest(t) if t else None for a,t in notes[i].items()}))
    if tag=="E":
        lengths=dict(zip(read(RUN/"summary/sources.json")["e_indices"],
                         read(RUN/"summary/openings.json")["E"]["R_note_tokens"]))
        for row in routing:
            row["tokens"]["R"]=lengths[row["idx"]]
    return dict(rows=routing, token_basis="Eduardo-4b" if tag=="E" else "Qwen2.5 / TutorRL",
                nondefault=sum(bool(r["topic"]) for r in routing),
                topic_counts=dict(Counter(str(r["topic"]) for r in routing)))
