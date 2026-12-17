"""Offline dual RM scoring on the isolated pilot. Only this stage sees gold fields."""
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import time
from contextlib import closing

from .evaluate_pilot128 import (ARMS, MODELS, RMS, blinded_review, digest, evaluate,
                                require, sha)

# Frozen production reference scores are read only as parity controls.
DIRECT_RM_SHA = {
    MODELS[0]: {
        "native": "cc2b3c4bb7e02f8a8f9a0bbc2a33e3afe83b5579911e626a31d9b99a92e2ba56",
        "lrec": "b2aa3ae37544c2189c6496bd16ba6a0a0e022b22e0834eb1f604fec65c66ae00",
    },
    MODELS[1]: {
        "native": "e3af681e582dd8404671cc1167bffa5cb52e7ee9319f83872ed696a917b37a05",
        "lrec": "7306436a845d6495c5a9b162641ca67f9ab5a495275887db2bf6557ecb14eebc",
    },
}
RM_MODELS = dict(native="Qwen2.5-1.5B-pedagogical-rewardmodel", lrec="towards-reward-modeling-tutors")
TOL = 1e-5
# score.py SHA-256 79d1e7c2823348ea8197966c96f2348174822cd77c378af1e3fb0c897385e641
NATIVE = (
    "Judge the pedagogical quality of the responses provided by two teachers. Focus on the quality of the "
    "scaffolding guidance, correctness, and actionability of the feedback through nudges, questions "
    "and hints. Do not give high scores for revealing the full answer."
)


def prefix(ctx, rm):
    """Exactly reproduce score.reward, including missing-solution asymmetry."""
    history = ctx["history"]
    problem = "Problem: " + ctx["question"]
    if rm == "lrec":
        packet = problem + "\n" + "\n".join(t["user"] + ": " + t["text"] for t in history)
        return [dict(role="user", content=packet + "\n\nGold Solution: " + (ctx["solution"] or "N/A"))]
    require(rm == "native", "unknown reward instrument")
    turns = [dict(role="system", content=NATIVE),
             dict(role="user", content=problem + "\nReference Solution: " + ctx["solution"])]
    turns.extend(dict(role="assistant" if t["user"] in ("Teacher", "Tutor") else "user",
                      content=t["text"]) for t in history)
    return turns


def load_forward(path, rm):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    torch.set_float32_matmul_precision("highest")
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    model = AutoModelForSequenceClassification.from_pretrained(
        path, local_files_only=True, torch_dtype=torch.float32).eval().to("cuda")
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, use_fast=rm == "native")

    def forward(messages):
        ids = tokenizer.apply_chat_template(messages, return_tensors="pt")
        clipped = rm == "lrec" and ids.shape[1] > 1024
        if clipped:
            ids = ids[:, -1024:]
        with torch.inference_mode():
            return model(ids.to("cuda")).logits.item(), clipped
    return forward


def file_sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read(path, sql, expected=None):
    require(not any(Path(str(path)+s).exists() for s in ("-wal", "-journal")), "active input table")
    if expected:
        require(file_sha(path) == expected, "sealed cache changed " + str(path))
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        require(conn.execute("pragma quick_check").fetchall() == [("ok",)], "invalid input table")
        records = conn.execute(sql).fetchall()
    data = {k: v for k, *v in records}
    require(len(records) == len(data), "duplicate row")
    return data


def validate_payload(row, key, model, direct, run_id):
    require(row["key"] == key and row["draft_model"] == model and row["run_sha256"] == run_id
            and row["prompt_sha"] == direct["prompt_sha"] and row["b"] == direct["text"]
            and all(isinstance(row[a], str) for a in ARMS),
            "mismatched treatment or baseline")
    require(type(row["admitted"]) is bool and row["reason"]
            and type(row["rank"]) is int and type(row["r_rank"]) is int
            and 0 <= row["cache_hits"] <= row["cache_lookups"]
            and math.isfinite(row["seconds"]) and row["seconds"] >= 0,
            "invalid row accounting")
    for arm, name in (("vceg", "receipt"), ("template", "template_receipt")):
        proof = row[name]
        if row[arm] == row["b"]:
            require(proof is None, "receipt on abstention")
        else:
            require(row["admitted"] and proof and proof["cached_b_sha256"] == sha(row["b"])
                    and proof["candidate_sha256"] == sha(row[arm])
                    and digest({k: v for k, v in proof.items() if k != "receipt_sha256"}) == proof["receipt_sha256"],
                    "wrong release receipt")


def inputs(root, out):
    from .manifest import PANEL_DIR, load_manifest, load_score_records, public_context

    manifest = load_manifest()
    rows = manifest["rows"]
    keys = {r["key"] for r in rows}
    require(len(keys) == len(rows) == 128, "assignment size")
    pins = None
    panels, contexts, caches = {}, {}, {}
    for model in MODELS:
        panel = out / PANEL_DIR[model]
        config, path = panel / "inference.json", panel / (model + ".sqlite")
        require(config.resolve() == config and path.resolve() == path, "unsafe pilot input")
        current = json.loads(config.read_bytes())
        if pins is None:
            pins = current
        require(isinstance(pins, dict) and pins == current, "generation configurations differ")
        direct = load_score_records(root, model)
        payloads = read(path, "select key,payload,fingerprint,checksum from rows")
        require(payloads.keys() == direct.keys() == keys, "pilot incomplete or key mismatch " + model)
        panels[model] = []
        for meta in rows:
            k = meta["key"]
            raw, fingerprint, checksum = payloads[k]
            ctx = direct[k]["score_context"]
            visible = dict(key=k, text=direct[k]["text"], prompt_sha=direct[k]["prompt_sha"],
                           **public_context(ctx["question"], ctx["history"]))
            require(sha(raw) == checksum and fingerprint == digest([out.name, pins, model, visible]),
                    "wrong input binding " + k)
            row = json.loads(raw)
            validate_payload(row, k, model, visible, out.name)
            require(contexts.setdefault(k, ctx) == ctx, "context mismatch " + k)
            missing = (ctx["solution"] or "N/A").strip().casefold() in ("n/a", "unknown", "none", "")
            panels[model].append(dict(row, **meta, missing_solution=missing, scores={}))
        caches[model] = {}
        for rm in RMS:
            cache = read(root / "outputs/mtb" / model / "direct" / (rm + ".sqlite"),
                         "select key,a,b,clipped from scores", DIRECT_RM_SHA[model][rm])
            require(len(cache) == 2954 and keys <= cache.keys(), "invalid reference universe")
            caches[model][rm] = cache
    return panels, contexts, caches


def score_row(ctx, pair, rm, forward):
    # Share identical serialized forwards within the same context and instrument.
    messages = prefix(ctx, rm)
    unique = {}
    scores = {}
    for model, row in pair.items():
        result = {"clipped": {}}
        for arm in (*ARMS, "teacher"):
            text = ctx["teacher"] if arm == "teacher" else row[arm]
            if text not in unique:
                unique[text] = forward(messages + [dict(role="assistant", content=text)])
            result[arm], result["clipped"][arm] = unique[text]
        scores[model] = result
    return scores


def validate_scores(scores, pair, caches, rm, key):
    require(scores.keys() == pair.keys(), "unpaired reward rows")
    seen = {}
    for model, row in pair.items():
        result = scores[model]
        for arm in (*ARMS, "teacher"):
            value = result[arm], result["clipped"][arm]
            require(math.isfinite(value[0]) and type(value[1]) is bool, "invalid reward")
            token = ("teacher",) if arm == "teacher" else ("reply", row[arm])
            require(seen.setdefault(token, value) == value, "same-context reward drift")
        a, b, clips = caches[model][rm][key]
        require(abs(result["b"] - a) <= TOL and abs(result["teacher"] - b) <= TOL
                and result["clipped"]["b"] + result["clipped"]["teacher"] == clips,
                f"direct or teacher parity failure {model} {rm} {key}")


def checkpoint(db, rm, key, fingerprint, compute, validate):
    """A commit contains both backbones and every arm for one key and instrument."""
    old = db.execute("select fingerprint,payload,checksum from scores where rm=? and key=?",
                     (rm, key)).fetchone()
    if old:
        require(old[0] == fingerprint and old[2] == sha(old[1]), "stale or corrupt score checkpoint")
        result = json.loads(old[1])
        validate(result)
        return result
    result = compute()
    validate(result)
    raw = json.dumps(result, sort_keys=True, allow_nan=False)
    with db:
        db.execute("insert into scores values(?,?,?,?,?)", (rm, key, fingerprint, raw, sha(raw)))
    return result


def publish(path, obj, lines=False):
    def serialize(item):
        return json.dumps(item, allow_nan=False, ensure_ascii=False, sort_keys=True) + "\n"
    tmp = path.with_suffix(path.suffix + ".partial")
    tmp.write_text("".join(map(serialize, obj)) if lines else serialize(obj), encoding="utf-8")
    tmp.replace(path)


TABLE = """create table if not exists scores (
    rm text, key text, fingerprint text, payload text, checksum text, primary key(rm,key))"""


def collect(root, out, db, deadline):
    import torch
    import transformers
    panels, contexts, caches = inputs(root, out.parent)
    db.execute(TABLE)
    # Freeze the pre-score ranks, decisions, receipts and timings as well as
    # all serialized inputs. A changed treatment requires a fresh checkpoint.
    provenance = dict(run=out.parent.name, panels_sha256=digest(panels), contexts_sha256=digest(contexts), torch=torch.__version__, transformers=transformers.__version__,
                      device=torch.cuda.get_device_name(), direct=DIRECT_RM_SHA,
                      abs_tolerance=TOL, instrument_sha256={})
    for rm in RMS:
        path = root / "models" / RM_MODELS[rm]
        provenance["instrument_sha256"][rm] = digest(
            {p.name: file_sha(p) for p in path.iterdir() if p.is_file() and
             p.suffix in (".safetensors", ".json", ".txt", ".bin", ".model", ".jinja")})
        forward = None
        for i, k in enumerate(contexts):
            if time.monotonic() >= deadline:
                print("Scoring slice saved", rm, i, flush=True)
                return
            pair = {m: panels[m][i] for m in MODELS}
            fingerprint = digest([provenance, rm, k])

            def compute():
                nonlocal forward
                if forward is None:
                    forward = load_forward(path, rm)
                return score_row(contexts[k], pair, rm, forward)

            scores = checkpoint(db, rm, k, fingerprint, compute,
                                lambda val: validate_scores(val, pair, caches, rm, k))
            for m in MODELS:
                pair[m]["scores"][rm] = scores[m]
            if (i + 1) % 16 == 0:
                print("Paired scores committed", rm, i + 1, flush=True)
        del forward
    require(db.execute("select count(*) from scores").fetchone()[0] == 256, "mixed score assignment")
    report = evaluate(panels)
    report["provenance"] = provenance
    panel, sample, index = blinded_review(panels, contexts, digest(provenance))
    selected = {entry["key"] for entry in index.values() if entry["sample"]}
    report["blinded_review"] = dict(
        assigned=len(panel), sample=len(sample), sample_vceg_edits={
            m: sum(r["key"] in selected and r["vceg"] != r["b"] for r in rows)
            for m, rows in panels.items()},
        design="Per backbone, up to 16 changed and 16 unchanged assignments by blind hash, then union.")
    publish(out / "review_key.private.json", index)
    publish(out / "review_blind.jsonl", panel, True)
    publish(out / "review_sample.jsonl", sample, True)
    publish(out / "pilot128_metrics.json", report)
    print("Complete paired scorecard", out / "pilot128_metrics.json", flush=True)


def run(root, out, seconds):
    require(re.fullmatch("[0-9a-f]{64}", out.parent.name) and out.is_dir() and 0 < seconds <= 840
            and out == root / "wave18-runs" / out.parent.name / "score", "bad run")
    require(all(os. environ.get(k) == "1" for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")),
            "offline scoring required")
    with (out / "score.lock").open("a") as lock, closing(sqlite3.connect(out / "pilot128_scores.sqlite")) as db:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        collect(root, out, db, time.monotonic() + seconds)
