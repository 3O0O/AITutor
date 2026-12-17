"""Inspect project artifacts and Slurm receipts without importing runtime code or reading raw predictions."""

import argparse
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
from datetime import datetime

P = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")


def cmd(*args):
    return subprocess.run(args, text=True, capture_output=True).stdout.strip()


def inspect_model(d):
    files = [p for p in d.iterdir() if p.is_file()]
    rec = dict(
        link_target=str(d.resolve()) if d.is_symlink() else None,
        artifact_bytes=sum(p.stat().st_size for p in files),
    )
    try:
        idx = d / "model.safetensors.index.json"
        shards = (
            sorted(set(json.loads(idx.read_text())["weight_map"].values()))
            if idx.exists()
            else ["model.safetensors"]
        )
        essential = ["config.json", "tokenizer_config.json", *shards]
        if (d / "tokenizer.json").is_file():
            essential.append("tokenizer.json")
        else:
            essential.extend(["vocab.json", "merges.txt"])
        rev = set()
        for name in essential:
            f = d / name
            if name.endswith(".safetensors"):
                with f.open("rb") as fp:
                    n = struct.unpack("<Q", fp.read(8))[0]
                    if not 0 < n < 100_000_000:
                        raise ValueError("invalid safetensors header")
                    hdr = json.loads(fp.read(n))
                    end = max(
                        v["data_offsets"][1]
                        for k, v in hdr.items()
                        if k != "__metadata__"
                    )
                    assert 8 + n + end == f.stat().st_size
            elif name.endswith(".json"):
                json.loads(f.read_bytes())
            else:
                assert f.stat().st_size
            rev.add(
                (d / ".cache/huggingface/download" / (name + ".metadata"))
                .read_text()
                .splitlines()[0]
            )
        assert len(rev) == 1
        rec.update(complete=True, revision=rev.pop(), shards=len(shards))
    except (OSError, ValueError, KeyError, AssertionError, struct.error) as exc:
        rec.update(complete=False, reason=type(exc).__name__)
    return rec


def main():
    a = argparse.ArgumentParser()
    a.add_argument("jobs", nargs="+")
    journal = P / "logs/submissions.jsonl"
    submissions = [json.loads(line) for line in journal.read_text().splitlines()]
    ids = list(dict.fromkeys([*a.parse_args().jobs, *(r["id"] for r in submissions)]))
    out = dict(
        as_of=datetime.now().astimezone().isoformat(),
        project=str(P),
        directories=sorted(d.name for d in P.iterdir() if d.is_dir()),
        df=cmd("df", "-h", str(P)),
        quota=cmd("quota", "-s"),
        du=cmd("du", "-sh", str(P)),
        models={p.name: inspect_model(p) for p in (P / "models").iterdir()},
        queue=cmd("squeue", "-u", "<CLUSTER_USER>", "-o", "%i|%j|%T|%b|%R"),
        acct=cmd(
            "sacct",
            "-j",
            ",".join(ids),
            "-nP",
            "-o",
            "JobIDRaw,JobName,Partition,State,ExitCode,Elapsed,AllocTRES",
        ),
        submissions=submissions,
        coordinator_tail=(P / "logs/wave-coordinator.log").read_text().splitlines()[-12:],
        data_directories=sorted(d.name for d in (P / "data").iterdir() if d.is_dir()),
        wheelhouses={d.name: {"wheels": len(list(d.glob("*.whl"))), "bytes": sum(w.stat().st_size for w in d.glob("*.whl"))} for d in sorted((P / "data").glob("*wheels"))},
        expected_start=cmd("squeue", "--start", "-u", "<CLUSTER_USER>"),
        context=json.loads((P/"outputs/context.json").read_bytes()),
        artifacts={},
        summary_mtimes={},
        usage={},
        progress={},
        metrics={},
        environments={},
    )
    for j in ids:
        for f in (P / "logs").glob("*-" + j + ".out"):
            lines = f.read_text(errors="replace").splitlines()
            gpu = [s for s in lines if s.startswith("gpu ")]
            prog = [s for s in lines if "last_key" in s or s.startswith("committed ")]
            out["usage"][j] = gpu[-4:]
            out["progress"][j] = prog[-1].split(" last_key")[0] if prog else None
    for f in sorted((P / "outputs").glob("*/*/*/*-metrics.json")):
        out["metrics"][str(f.relative_to(P))] = json.loads(f.read_bytes())
        out["summary_mtimes"][str(f.relative_to(P))] = datetime.fromtimestamp(f.stat().st_mtime).astimezone().isoformat()
    for pattern in ("*/*/*/*.sqlite", "*/rollouts/*/*/*.sqlite", "*/*/*/*complete.json", "*/*/*/cell-rates.json"):
        for f in sorted((P/"outputs").glob(pattern)):
            out["artifacts"][str(f.relative_to(P))] = f.stat().st_size
    for f in sorted((P / "outputs").glob("*canary.json")):
        out[f.name] = json.loads(f.read_bytes())
    prog = """import sys,json,importlib.metadata as m
v={'python':sys.version.split()[0]}
for k in ('torch','transformers','vllm','sympy','z3-solver','pyarrow'):
 try:v[k]=m.version(k)
 except m.PackageNotFoundError:v[k]=None
print(json.dumps(v))"""
    for path in [
        P / ".venv",
        P / ".venv-omni",
        P / ".venv-vllm",
        *([] if os. environ.get("PROJECT_ENVS_ONLY")=="1" else [P.parent / "local_project/.venv"]),
    ]:
        if (path / "bin/python").exists():
            out["environments"][str(path)] = json.loads(
                cmd(str(path / "bin/python"), "-IB", "-c", prog)
            )
    out["disk_by_directory"] = cmd(
        "du", "-sh", *[str(d) for d in sorted(P.iterdir()) if d.is_dir()]
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
