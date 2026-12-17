"""Publish the five LongTutor controls independently of admission of the Full arm."""
from contextlib import closing
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

from wave3_hash import code_hash

ARMS = ("r", "u", "PLCD", "RegulaTutor", "CLEAR-Mem")


def output_root(project, model):
    implementation = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return project / "outputs/lt-comparators" / model / (code_hash() + "-" + implementation[:12])


def compare(engine, episode, clear, base):
    from controls import historical_controller, object_from, reconstruct
    from port import dependencies

    native = dependencies()
    trace = {}
    result = historical_controller(engine, episode, trace)
    # The native analogy matches the length of the historical candidate. Keeping
    # its generation order also preserves the no-history comparison and cache.
    releases = result["releases"]
    controls = {name: releases[key] for name, key in (("r", native.R), ("u", native.U), ("PLCD", native.SIM))}
    hints = {name: value["hint"] for name, value in controls.items()}
    traces = dict(shared=trace, cached_b_sha256=result["cached_b_sha256"], controls=controls)
    for name, evidence in (("CLEAR-Mem", clear), ("RegulaTutor", None)):
        hints[name], traces[name] = reconstruct(engine, episode, evidence)
    try:
        head = object_from(base["text"])
    except ValueError:
        head = {}
    texts = {name: json.dumps(dict(head, content=hint), ensure_ascii=False) for name, hint in hints.items()}
    return dict(target=base["target"], texts=texts, traces=traces)


def write_json(path, value):
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    tmp.replace(path)


def run_slice(source, root, generate, score, deadline, expected=1000):
    root.mkdir(parents=True, exist_ok=True)
    with (root/"writer.lock").open("a") as lock, closing(sqlite3.connect(root/"receipts.sqlite")) as out, \
            closing(sqlite3.connect(source.as_uri()+"?mode=ro", uri=True)) as base:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        out.execute("create table if not exists receipts(key text primary key,prompt_sha text not null,data text not null)")
        keys = dict(base.execute("select key,prompt_sha from results order by rowid"))
        if len(keys) != expected:
            raise ValueError("B0 is incomplete")
        done = dict(out.execute("select key,prompt_sha from receipts"))
        if any(k not in keys or keys[k] != sha for k,sha in done.items()):
            raise ValueError("Committed baseline input changed")
        for key,digest in keys.items():
            if time.time() >= deadline:
                break
            if key in done:
                continue
            raw, = base.execute("select record from results where key=?", (key,)).fetchone()
            bundle = generate(key, json.loads(raw))
            if set(bundle["texts"]) != set(ARMS):
                raise ValueError("A comparator output is missing or unexpected")
            with out:
                out.execute("insert into receipts values(?,?,?)", (key,digest,json.dumps(bundle,ensure_ascii=False)))
            print("committed", key, flush=True)
        committed = {k:json.loads(v) for k,v in out.execute("select key,data from receipts order by key")}
        for name in ARMS:
            folder = root/name
            folder.mkdir(exist_ok=True)
            rows = [dict(key=k, target=row["target"], text=row["texts"][name]) for k,row in committed.items()]
            write_json(folder/"objective-metrics.json",score(rows))
        if len(committed)==expected:
            write_json(root/"complete.json",dict(rows=expected,arms=ARMS,port_sha256=code_hash()))


def main(model):
    from controls import Engine, P, episodes, rows
    from score import lt

    by_key = {ep["episode_id"]:ep for ep in episodes(P/"data/LongTutor/XES3G5M")}
    evidence = {r["key"]:r for r in rows(P/"data/masks/clear-claims.jsonl")}
    engine = Engine(model)
    run_slice(P/"outputs/lt"/model/"B0/generations.sqlite", output_root(P,model),
              lambda key,base:compare(engine,by_key[key],evidence[key],base), lt,
              float(os. environ["WAVE_DEADLINE"]))


if __name__=="__main__":
    main(sys.argv[1])
