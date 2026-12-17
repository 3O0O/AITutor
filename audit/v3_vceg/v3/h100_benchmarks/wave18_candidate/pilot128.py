"""Run one frozen MTB backbone slice under a content-addressed offline release."""
import argparse
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import time

from . import port
from .bounded import WRITER_CAP, WRITER_INPUT_CAP
from .controls import unverified_local
from .english_edit import digest, sha
from .writer_cfg import Writer, VERSION as WRITER_VERSION, decode
from .public_cache import canonical, file_sha, PublicSpecCache
from .manifest import PANEL_DIR
from .run import Engine
from .tasks import public_text
from .wave9_compiler import GENERAL, MATH

TUTOR = "TutorRL-7B"
BACKBONES = (GENERAL, TUTOR)
CANARY_SECONDS = 840
PILOT_SECONDS = 3000
TOKENIZERS = {
    GENERAL: "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    MATH: "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    TUTOR: "5eee858c5123a4279c3e1f7b81247343f356ac767940b2692a928ad929543214",
}
TABLE = """CREATE TABLE IF NOT EXISTS rows(
 key TEXT PRIMARY KEY, payload TEXT NOT NULL, fingerprint TEXT NOT NULL, checksum TEXT NOT NULL)"""


@dataclass(frozen=True)
class Handles:
    draft_model: str
    verifier_models: tuple
    writer: object
    visible_tokenizer: object

    def __post_init__(self):
        if (self.draft_model not in BACKBONES or self.writer.model_id != GENERAL
                or tuple(e.model_id for e in self.verifier_models) != (MATH, GENERAL)):
            raise ValueError("wrong frozen role binding")


def public_input(row):
    """An explicit projection even when fed an adversarial enriched record."""
    history = []
    for t in row["history"]:
        speaker = public_text(t["user"])
        if speaker not in {"Tutor", "Teacher", "Student"}:
            raise ValueError("unknown speaker")
        history.append(dict(role="student" if speaker == "Student" else "teacher", text=public_text(t["text"])))
    return public_text(row["question"]), history, public_text(row["text"])


class LocalWriter:
    """One call, the same greedy settings and ceiling in both revision arms."""
    def __init__(self, engine, log):
        self.engine = engine
        self.model_id = engine.model_id
        self.log = log
        self.used = False

    def __call__(self, system, packet):
        if self.used:
            raise ValueError("budget_exhaustion")
        self.used = True
        prompt = self.engine.prompt(dict(messages=[dict(role="system", content=system),
                                                  dict(role="user", content=canonical(packet))]))
        n = len(self.engine.tokenizer.encode(prompt, add_special_tokens=False))
        if n > WRITER_INPUT_CAP or n+WRITER_CAP > self.engine.window:
            raise ValueError("budget_exhaustion")
        schema = Writer.for_packet(packet)
        start = time.monotonic()
        event = {"stage": "writer", "model": self.model_id, "cap": WRITER_CAP,
                 "grammar": WRITER_VERSION, "input_cap": WRITER_INPUT_CAP,
                 "seed": 42, "do_sample": False, "num_beams": 1,
                 "eos": getattr(self.engine.tokenizer, "eos_token_id", None),
                 "tokenizer_sha256": getattr(self.engine, "tokenizer_sha256", None),
                 "prompt_sha256": sha(prompt), "in": n, "out": 0, "stage_reached": "generation"}
        self.log.append(event)
        try:
            gen, = self.engine.generate([prompt], WRITER_CAP, [], schema=schema)
            event["out"] = gen["output_tokens"]
            # Keep both accepted and rejected responses in private telemetry,
            # never in the public cache or any verifier prompt.
            event["response"] = gen["text"]
            event["raw"] = gen["raw"]
            event["finish_reason"] = gen.get("finish_reason", "unknown")
            event["response_sha256"] = sha(gen["text"])
            event["raw_sha256"] = sha(gen["raw"])
            event["stage_reached"] = "termination"
            if (type(event["out"]) is not int or not 0 < event["out"] <= WRITER_CAP
                    or gen["input_tokens"] != n or event["finish_reason"] != "eos"
                    or gen["raw"] != gen["text"]):
                raise ValueError("invalid writer completion")
            event["stage_reached"] = "grammar"
            value = decode(gen["raw"], schema)
            event["stage_reached"] = "postcheck" if value["patches"] else "abstain"
            return value
        except (ValueError, TypeError, KeyError, RecursionError) as exc:
            event["rejected"] = type(exc).__name__
            raise ValueError("malformed_patch") from exc
        finally:
            event["seconds"] = time.monotonic()-start


def accounting(calls):
    physical = [c for c in calls if not c.get("cache_hit")]
    return dict(calls=len(physical), input_tokens=sum(c["in"] for c in physical),
                output_tokens=sum(c["out"] for c in physical), seconds=sum(c["seconds"] for c in physical),
                logical_calls=len(calls), logical_tokens=sum(c["in"]+c["out"] for c in calls),
                writer_calls=sum(c["stage"] == "writer" for c in calls))


def paired(row, handles, cache, run_sha256):
    """Return deterministic texts/receipts separately from wall-clock telemetry."""
    start = time.monotonic()
    q, turns, base = public_input(row)
    key = row["key"]
    calls = dict(r=[], vceg=[])
    control, reason, r_rank = unverified_local(LocalWriter(handles.writer, calls["r"]),
                                              q, turns, base, handles.visible_tokenizer)
    outcome = port.bounded_release(
        draft_model=handles.draft_model, verifier_models=handles.verifier_models,
        writer=LocalWriter(handles.writer, calls["vceg"]), visible_tokenizer=handles.visible_tokenizer,
        public_cache=cache, ep=port.episode(key, key, key, q), cached=base, history=turns,
        run_sha256=run_sha256, calls=calls["vceg"])
    core = dict(key=key, b=base, r=control, r_reason=reason, r_rank=r_rank, vceg=outcome.pop("hint"),
                draft_model=handles.draft_model, prompt_sha=row["prompt_sha"], run_sha256=run_sha256,
                public_input_sha256=digest([q, turns]), **outcome)
    # Keep the learned proposal's disposition separate from a surviving
    # deterministic template and from public verifier telemetry.
    for call in calls["r"]:
        call.update(arm="r", disposition=reason)
    writer_rows = [a for a in outcome.get("attempts", []) if a["source"] == "writer"]
    for call in calls["vceg"]:
        if call["stage"] == "writer":
            call.update(arm="vceg", disposition=(
                "edit" if any(a.get("accepted") for a in writer_rows) else
                "passed_unselected" if any(a.get("passed") for a in writer_rows) else
                next((a["reason"] for a in writer_rows if "reason" in a), outcome["reason"])))
    timing = dict(seconds=time.monotonic()-start, costs={k: accounting(v) for k, v in calls.items()},
                  cache_lookups=sum(bool(c.get("cache_lookup")) for c in calls["vceg"]),
                  cache_hits=sum(bool(c.get("cache_hit")) for c in calls["vceg"]), calls=calls)
    return core, timing


def pins(root):
    import torch
    import transformers
    from .open_domain import POLICY
    data = dict(open_policy=POLICY, torch=torch.__version__, transformers=transformers.__version__, seed=42, models={},
                writer_grammar=WRITER_VERSION, device=torch.cuda.get_device_name(), writer_cap=WRITER_CAP, writer_input=WRITER_INPUT_CAP)
    for name, expected in TOKENIZERS.items():
        folder = root / "models" / name
        hashes = {p.name: file_sha(p) for p in sorted(folder.iterdir())
                  if p.is_file() and p.suffix in (".json", ".txt", ".jinja", ".model", ".safetensors")}
        if hashes.get("tokenizer.json") != expected or not any(k.endswith(".safetensors") for k in hashes):
            raise ValueError("model or tokenizer incomplete")
        data["models"][name] = hashes
    return data


def load_handles(root, draft_model, provenance, *, deadline=None):
    import torch
    from transformers import AutoTokenizer
    torch.manual_seed(42)
    torch.backends.cuda.matmul.allow_tf32 = False
    engines = []
    for name in (MATH, GENERAL):
        model = Engine(name, root=root, deadline=deadline)
        model.config_sha256 = digest(provenance["models"][name])
        model.tokenizer_sha256 = TOKENIZERS[name]
        engines.append(model)
    visible = AutoTokenizer.from_pretrained(root / "models" / draft_model, padding_side="left",
                                            local_files_only=True)
    return Handles(draft_model, tuple(engines), engines[1], visible)


def check_resume(db, records, model, run, provenance):
    from .pilot_rm import validate_payload
    db.execute(TABLE)
    if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("damaged checkpoint")
    done = set()
    for key, raw, fingerprint, checksum in db.execute("SELECT key,payload,fingerprint,checksum FROM rows"):
        if (key not in records or sha(raw) != checksum or
                fingerprint != digest([run, provenance, model, records[key]])):
            raise ValueError("invalid resume")
        validate_payload(json.loads(raw), key, model, records[key], run)
        done.add(key)
    return done


def canary_keys():
    """Take each task's first eight assignments in the frozen global order."""
    from .manifest import load_manifest
    counts = Counter()
    keys = []
    for item in load_manifest()["rows"]:
        task = item["task"]
        if counts[task] < 8:
            keys.append(item["key"])
            counts[task] += 1
    if counts != {"scaffolding": 8, "pedagogy": 8} or len(set(keys)) != 16:
        raise ValueError("invalid canary assignment")
    return tuple(keys)


def canary_records(records):
    keys = canary_keys()
    if len(records) != 128 or not records.keys() >= set(keys):
        raise ValueError("incomplete pilot cache")
    return {k: records[k] for k in keys}


def export_canary(out, db, records, run):
    """Snapshot only committed rows. Rates on an empty denominator stay undefined."""
    from .pilot_rm import publish
    data = {k: json.loads(raw) for k, raw in db.execute("SELECT key,payload FROM rows")}
    rows = [data[k] for k in records if k in data]
    open_rows = [r for r in rows if r["family"] == "open_domain"]
    f3 = Counter(r["f3_status"] for r in open_rows)
    if set(f3) - {"pass", "reject", "not_run"}:
        raise ValueError("unexpected F3 status")
    audited = f3["pass"] + f3["reject"]
    admitted = sum(r["admitted"] for r in rows)
    open_admitted = sum(r["admitted"] for r in open_rows)
    edits = [dict(key=r["key"], b=r["b"], vceg=r["vceg"],
                  receipt_sha256=r["receipt"]["receipt_sha256"])
             for r in rows if r["b"] != r["vceg"]]

    def rate(n, total):
        return n / total if total else None

    report = dict(
        run_sha256=run, draft_model=GENERAL, keys=list(records), assigned=len(records),
        committed=len(rows), complete=len(rows) == len(records), admitted=admitted,
        admission_rate=rate(admitted, len(rows)), open_domain=len(open_rows),
        open_domain_admitted=open_admitted, open_domain_admission_rate=rate(open_admitted, len(open_rows)),
        f3_audited=audited, f3_rejected=f3["reject"], f3_not_run=f3["not_run"],
        f3_rejection_rate=rate(f3["reject"], audited),
        edited=len(edits), edit_rate=rate(len(edits), len(rows)), edits_per_admission=rate(len(edits), admitted),
        reasons=dict(Counter(r["reason"] for r in rows)),
        rows=[dict(key=r["key"], reason=r["reason"], family=r["family"],
                   f3_status=r.get("f3_status", "not_run"), admitted=r["admitted"],
                   edited=r["b"] != r["vceg"], seconds=r["seconds"]) for r in rows])
    publish(out / "edits.jsonl", edits, lines=True)
    publish(out / "summary.json", report)


def generate(root, out, model, deadline, *, canary16=False):
    from .manifest import load_direct
    from .pilot_rm import validate_payload
    run = out.name
    out = out / ("canary16" if canary16 else PANEL_DIR[model])
    if (canary16 and model != GENERAL) or out.is_symlink():
        raise ValueError("isolated generation panel required")
    for name in (model + ".lock", model + ".sqlite", "public_specs.sqlite", "inference.json"):
        if (out / name).is_symlink():
            raise ValueError("unsafe generation path")
    records = load_direct(root, model)
    if canary16:
        records = canary_records(records)
    out.mkdir(exist_ok=True)
    with (out / (model + ".lock")).open("a") as lock, closing(sqlite3.connect(out / (model+".sqlite"))) as db:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        provenance = pins(root)
        if canary16:
            provenance["canary16"] = list(records)
        config = out / "inference.json"
        try:
            with config.open("x") as stream:
                stream.write(canonical(provenance))
        except FileExistsError:
            if config.read_text() != canonical(provenance):
                raise ValueError("inference configuration changed")
        done = check_resume(db, records, model, run, provenance)
        if canary16:
            export_canary(out, db, records, run)
        cache = PublicSpecCache(out / "public_specs.sqlite")
        handles = None
        for key, row in records.items():
            if key in done:
                continue
            if time.monotonic() >= deadline:
                break
            if handles is None:
                handles = load_handles(root, model, provenance, deadline=deadline)
            if time.monotonic() >= deadline:
                break
            try:
                core, telemetry = paired(row, handles, cache, run)
            except TimeoutError:
                if time.monotonic() >= deadline:
                    break
                raise
            if time.monotonic() >= deadline:
                # A writer or verifier can translate TimeoutError into an abstention.
                # Leave the entire in-flight row uncommitted for the next slice.
                break
            payload = dict(core, **telemetry)
            validate_payload(payload, key, model, row, run)
            raw = canonical(payload)
            with db:
                db.execute("INSERT INTO rows VALUES(?,?,?,?)",
                           (key, raw, digest([run, provenance, model, row]), sha(raw)))
            done.add(key)
            if canary16:
                export_canary(out, db, records, run)
            print("committed", model, len(done), key, core["reason"], round(telemetry["seconds"], 3), flush=True)
        print("complete" if done == records.keys() else "resume required", model, len(done), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", choices=BACKBONES, required=True)
    parser.add_argument("--canary16", action="store_true")
    parser.add_argument("--seconds", type=int)
    args = parser.parse_args()
    if any(os.getenv(k) != "1" for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE",
                                         "HF_DATASETS_OFFLINE", "HF_HUB_DISABLE_IMPLICIT_TOKEN")):
        raise RuntimeError("offline environment required")
    root = args.root.resolve()
    out = args.out.resolve()
    arm = "canary16" if args.canary16 else PANEL_DIR[args.model]
    limit = CANARY_SECONDS if args.canary16 else PILOT_SECONDS
    if args.seconds is None:
        args.seconds = limit
    if (not re.fullmatch("[0-9a-f]{64}", out.parent.name)
            or out != root / "wave18-runs" / out.parent.name / arm
            or not 0 < args.seconds <= limit
            or (args.canary16 and args.model != GENERAL)):
        raise ValueError("isolated run and finite deadline required")
    out.mkdir(parents=True, exist_ok=True)
    generate(root, out.parent, args.model, time.monotonic()+args.seconds, canary16=args.canary16)


if __name__ == "__main__":
    main()
