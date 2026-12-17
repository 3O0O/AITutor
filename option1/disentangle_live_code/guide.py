"""Immutable 115647 C guides and fresh S notes from the resident student."""
from collections import Counter
import json
import re
import time
from protocol import RUN, digest, read, require, save

MODEL = "<MODEL_ROOT>/Qwen3-14B"
PINS = RUN / "summary/guide_model.json"
CACHE = RUN / "guides_14b.json"
CACHE_SHA = "5a9662c1b96f6b97cdc041385f5de598ee68a5ed547d198f378de8b861d297a0"
SUMMARY_SHA = "718e00cdcee87e223f0ae1c69be7a050e6958c74317f836cabbc92322b21f841"
SELF = RUN / "guides_7b.json"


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
    rows = validate_public(read(RUN / "public/panel.json"))
    sources = read(RUN / "summary/sources.json")
    require([r["idx"] for r in rows] == sources["indices"]
            and sources["s_indices"] == sources["indices"][:60], "C/S assignment mismatch")
    return rows


def validate_cache(cache, rows):
    from guide_logic import safe
    require(set(cache) == {str(r["idx"]) for r in rows}, "guide coverage")
    for row in rows:
        r = cache[str(row["idx"])]
        require(r["stem_sha256"] == digest(row["problem"]) and r["sha256"] == digest(r["text"])
                and safe(r["text"]) and 0 < r["tokens"] <= 96, "invalid cached guide")
    return {int(i): r["text"] for i, r in cache.items()}


def validate_evidence(cache):
    for g in cache.values():
        derivations = g["evidence"]
        require([x["role"] for x in derivations] == ["solve", "challenge", "guide"] and
                derivations[0]["seed"] != derivations[1]["seed"] and
                all(0 < x["output_tokens"] <= limit and 0 <= x["slot"] < x["batch"] <= 16
                    and x["input_tokens"] <= x["width"] and "text" not in x
                    for x,limit in zip(derivations,(1024,1024,96))), "guide derivation ledger")
        require(set(g["rejections"]) == set(map(str,g["replaced_slots"])), "slot rejection ledger")


def read_guides():
    """The only C path is a fail-closed import. No generation fallback."""
    summary_bytes = (RUN / "summary/guide.json").read_bytes()
    require(digest(summary_bytes) == SUMMARY_SHA, "115647 guide summary changed")
    summary = json.loads(summary_bytes)
    raw = CACHE.read_bytes()
    require(summary["cache_sha256"] == digest(raw) == CACHE_SHA and
            summary["model_sha256"] == digest(read(PINS)) and summary["released"] is True,
            "115647 guide cache or model provenance changed")
    check_release(summary["before_mib"], summary["loaded_mib"], summary["after_mib"])
    cache = json.loads(raw)
    validate_evidence(cache)
    require(len(cache) == summary["count"] == 120 and
            max(r["tokens"] for r in cache.values()) == summary["max_tokens"], "C size or length")
    return validate_cache(cache, public())


def check_release(before, loaded, after):
    require(loaded - before >= 26000 and loaded - after >= 26000 and
            after <= before + 256, "Qwen3-14B load/release failed")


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
    cache = synthesize(q.model, q.tokenizer, rows, stats)
    require(q.model.generation_config.to_dict() == before, "student contamination")
    require(avail - torch.cuda.max_memory_reserved() >= 4096*2**20, "7B peak reserve")
    validate_cache(cache, rows)
    validate_evidence(cache)
    save(SELF, cache)
    SELF.chmod(0o400)
    save(RUN / "summary/self_prep.json", dict(count=len(rows), batches=stats,
         generation=dict(PARAMS, repetition_penalty=1.), elapsed_s=time.monotonic()-start,
         cache_sha256=digest(SELF.read_bytes()), model=q.model_id, env=q. env,
         fallback=sum(r["fallback"] for r in cache.values()),
         rejections=dict(Counter(v for r in cache.values() for v in r["rejections"].values()))))
    drop_cache()


def read_self():
    raw = SELF.read_bytes()
    require(digest(raw) == read(RUN / "summary/self_prep.json")["cache_sha256"], "self cache changed")
    cache = json.loads(raw)
    validate_evidence(cache)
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
