"""Rebuild previously published direct MTB summaries using SQLite and stdlib only.

Run locally with python -B phase1_cache_crosscheck.py. The remote process
receives this script via stdin, returns aggregate counts and writes no files.
"""

from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
HELPER = "<REPO_ROOT>/scripts/local_connection_adapter.sh"
H = ROOT / "src/h100_benchmarks"
M = ROOT / "outputs/mtb/Qwen2.5-7B-Instruct"
D = M / "direct"
PREFLIGHT = M / "prefix_audit_919/preflight.json"
SOURCES = (H / "mtb_overlap.json", H / "score.py", H / "dual_summary.py")
METRICS = (D / "native-metrics.json", D / "lrec-metrics.json", D / "dual-rm-complete.json")
RMS = ("native", "lrec")
DATABASES = (D / "generations.sqlite", D / "native.sqlite", D / "lrec.sqlite")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inputs():
    for path in DATABASES:
        for suffix in ("-wal", "-journal"):
            require(not Path(str(path) + suffix).exists(), f"Unstable input {path}")
    return {str(p): sha(p.read_bytes()) for p in (*SOURCES, *METRICS, *DATABASES, PREFLIGHT)}


def read(path, sql):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("pragma query_only=on")
        require(db.execute("pragma quick_check").fetchall() == [("ok",)], str(path))
        rows = db.execute(sql).fetchall()
        result = {k: v for k, *v in rows}
        require(len(result) == len(rows), f"Duplicate keys in {path}")
        return result


def rebuild():
    hashes = inputs()
    manifest = json.loads(PREFLIGHT.read_bytes())
    for db in DATABASES:
        require(hashes[str(db)] == manifest["files"][str(db.relative_to(ROOT))], str(db))
    masks = json.loads(SOURCES[0].read_bytes())
    tasks = ("scaffolding_generation", "pedagogy_following")
    expected = {f"{task}{suffix}/{i}" for task in tasks
                for suffix, n in (("", 1150), ("_hard", 327)) for i in range(n)}
    require(masks.keys() == {k for k in expected if k.startswith("scaffolding")}, "Overlap keys")
    data = read(DATABASES[0], "select key,record from results where key glob 'pedagogy*' "
                              "or key glob 'scaffolding*' order by key")
    cached = {rm: read(D / (rm + ".sqlite"), "select key,a,b,clipped from scores order by key")
              for rm in RMS}
    require(data.keys() == cached["native"].keys() == cached["lrec"].keys() == expected,
            "Direct generation and score key sets differ")
    frames = {m.name: defaultdict(Counter) for m in METRICS}
    overall = {rm: Counter() for rm in RMS}
    for key, (raw,) in data.items():
        record = json.loads(raw)
        require(key == record["key"], f"Record mismatch at {key}")
        solution = record["score_context"]["solution"] or "N/A"
        missing = solution.strip().casefold() in ("n/a", "unknown", "none", "")
        task = key.split("/")[0]
        family = task.split("_")[0]
        flags = masks[key.replace(tasks[1], tasks[0])]
        margins = {}
        for rm in RMS:
            a, b, clipped = cached[rm][key]
            require(math.isfinite(a) and math.isfinite(b) and clipped in (0, 1, 2), key)
            margins[rm] = a - b
            overall[rm].update(n=1, win=a > b, tie=a == b, loss=a < b,
                               sum_margin=a - b, clipped_strings=clipped, missing_solution=missing)
        for label in ["full"] + [k for k, selected in flags.items() if selected]:
            # Reproduce score.py's mirrored pedagogy replay rows only in its original tables.
            for rm in RMS:
                c = frames[rm + "-metrics.json"][task + "/" + label]
                c.update(n=1, win=margins[rm] > 0, tie=margins[rm] == 0,
                         clipped_strings=cached[rm][key][2], missing_solution=missing,
                         sum_margin=margins[rm])
            if label == "replay_178" and family != "scaffolding":
                continue
            c = frames["dual-rm-complete.json"][family + "/" + label]
            c.update(n=1, clipped_strings=cached["lrec"][key][2],
                     native_only_win=margins["native"] > 0 >= margins["lrec"],
                     lrec_only_win=margins["lrec"] > 0 >= margins["native"])
            for rm, margin in margins.items():
                c[rm + "_win"] += margin > 0
                c[rm + "_tie"] += margin == 0
                c[rm + "_loss"] += margin < 0
                c[rm + "_margin_sum"] += margin

    checks = {}
    for path in METRICS:
        reference = json.loads(path.read_bytes())
        actual = frames[path.name]
        require(actual.keys() == reference.keys(), f"Frame mismatch in {path.name}")
        for label, c in actual.items():
            if path.name == "dual-rm-complete.json":
                for rm in RMS:
                    c[rm + "_win_rate"] = c[rm + "_win"] / c["n"]
            else:
                c["strict_win_rate"] = c["win"] / c["n"]
            # dict equality is intentional. Counter equality may ignore missing zero fields.
            require(dict(c) == reference[label], f"Metric mismatch in {path.name} {label}")
        checks[path.name] = dict(exact=True, frames=len(actual),
                                 numeric_fields=sum(map(len, actual.values())))
    require(hashes == inputs(), "Inputs changed during verification")
    return dict(sha256=hashes, distinct_dialogue_keys=len(data), overall=overall, comparisons=checks,
                recomputed=frames,
                interpretation="Exact equality of stored summaries and rebuilt aggregates. "
                "The scores tables lack per-row context digests. The replay population "
                "is scaffolding only, following dual_summary.py.")


def main():
    local = Path(__file__).resolve()
    subprocess.run([HELPER, "ensure", "slurm"], check=True)
    proc = subprocess.run([HELPER, "exec", "slurm", "--", str(ROOT / ".venv/bin/python"),
                           "-I", "-B", "-", "--remote-read"], input=local.read_bytes(),
                          stdout=subprocess.PIPE, check=True)
    result = json.loads(proc.stdout)
    for p in (*SOURCES, *METRICS, PREFLIGHT):
        relative = p.relative_to(H if p in SOURCES else ROOT)
        require(result["sha256"][str(p)] == sha((local.parent / relative).read_bytes()),
                f"Local/remote hash mismatch at {relative}")
    result["matching_local_inputs"] = [str(p) for p in (*SOURCES, *METRICS, PREFLIGHT)]
    result["script_sha256"] = sha(local.read_bytes())
    target = local.parent / "phase1_evidence/cache-crosscheck.json"
    text = json.dumps(result, sort_keys=True, allow_nan=False, indent=2) + "\n"
    if target.exists():
        require(target.read_text() == text, f"Previous measurement differs in {target}")
    else:
        with target.open("x") as f:
            f.write(text)
    print(result["comparisons"], result["overall"], sha(target.read_bytes()), target)


if __name__ == "__main__":
    if sys.argv[1:] == ["--remote-read"]:
        print(json.dumps(rebuild(), allow_nan=False))
    else:
        main()
