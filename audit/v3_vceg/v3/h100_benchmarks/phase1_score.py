"""Bind a committed MTB prefix, then reuse score.reward in a new, isolated directory.

Run with 'check' on <CLUSTER_HOST> first. Only 'score' on the allocated GPU uses torch.
The two production score tables have no teacher/context digest columns.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
from collections import Counter
from contextlib import closing

P = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
H = P / "src/h100_benchmarks"
Q = "Qwen2.5-7B-Instruct"
M = P / "outputs/mtb" / Q
OUT = M / "prefix_audit_919"
BUILD = "48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505"
BUNDLE = "41c2c1061d833d4574d226eb1d5d8dbf51e90bdb5fbcb30d934aaac036b5f70f"
SOURCE = {
    "score.py": "79d1e7c2823348ea8197966c96f2348174822cd77c378af1e3fb0c897385e641",
    "tasks.py": "d4d251f77ee0b4f397cdfeb2e7dac8dc292d8dac4691a2dd152bcd4d48031e1f",
    "run.py": "06609fe94b15ce0dd44cf17a687c1fcb041ae11c5b028ca112ab2691664925d7",
    "mtb_overlap.json": "e1979224483f69a38d544ce6cef0c920e1ee1df0b50155b5732ae2d70f2b9b8b",
}
ARMS = ("direct", "prompt_only", "vceg")
RMS = ("native", "lrec")
TOL = 1e-5


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def digest(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def read(path, query):
    # Never attach an input file to a writable connection.
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("pragma query_only=on")
        require(conn.execute("pragma quick_check").fetchall() == [("ok",)], str(path))
        return conn.execute(query).fetchall()


def unique(rows):
    result = {}
    for key, *fields in rows:
        require(isinstance(key, str) and key not in result, f"duplicate/invalid key {key}")
        result[key] = fields
    return result


def scores(path, keys):
    out = unique(read(path, "select key,rowid,a,b,clipped from scores"))
    require(out.keys() == set(keys), f"score key mismatch {path}")
    for k, (_, a, b, clip) in out.items():
        require(math.isfinite(a) and math.isfinite(b) and clip in (0, 1, 2), k)
    return out


def lineage(n):
    jobs = []
    for line in (P / "logs/submissions.jsonl").read_text().splitlines():
        job = json.loads(line)
        if job["key"] != "controls mtb " + Q or int(job["id"]) < 113476:
            continue
        if job["before"] >= n:
            continue
        jid = job["id"]
        p = P / f"outputs/wave5-provenance/{jid}.json"
        info = json.loads(p.read_bytes())
        require(info["job"] == jid and info["command"] == ["controls", "mtb", Q]
                and info["implementation"] == "src/wave5-releases/" + BUILD
                and info["source_bundle_sha256"] == BUNDLE, f"mixed build {jid}")
        jobs.append(dict(job=jid, before=job["before"], manifest_sha256=sha(p.read_bytes())))
    cuts = [r["before"] for r in jobs]
    require(cuts and cuts[0] == 0 and cuts == sorted(set(cuts)), "invalid job cuts")
    return jobs


def production_hashes():
    files = [M / "controllers/receipts.sqlite"]
    files.extend(M / a / "generations.sqlite" for a in ARMS)
    files.extend(M / "direct" / (r + ".sqlite") for r in RMS)
    for p in files:
        require(not any(Path(str(p) + suffix).exists() for suffix in ("-wal", "-journal")),
                f"active production writer {p}")
    return {str(p.relative_to(P)): sha(p.read_bytes()) for p in files}


def preflight():
    require(OUT.resolve() == OUT and Path(__file__).resolve().parent == OUT, "isolation")
    for name, expected in SOURCE.items():
        require(sha((H / name).read_bytes()) == expected, name)
    sys.path.insert(0, str(H))
    import tasks
    require(Path(tasks.__file__).resolve() == H / "tasks.py", "tasks import")
    before = production_hashes()
    rec = unique(read(M / "controllers/receipts.sqlite",
                      "select key,rowid,data from receipts order by rowid"))
    n = len(rec)
    require(n >= 919 and [i for i, _ in rec.values()] == list(range(1, n + 1)), "receipt gap")
    source = unique((row["key"], row["score_context"]) for task in tasks.COUNTS
                    if task.startswith(("scaffolding", "pedagogy"))
                    for row in tasks.mtb(P / "data/MathTutorBench", P / "data/mathtutorbench", task))
    require(len(source) == 2954, "incomplete dialogue source")
    gen = {arm: unique(read(M / arm / "generations.sqlite",
                            "select key,rowid,prompt_sha,record from results order by rowid"))
           for arm in ARMS}
    direct = gen["direct"]
    expected = {f"{name}/{idx}" for name, size in tasks.COUNTS.items() for idx in range(size)}
    require(direct.keys() == expected, "wrong direct universe")
    require([k for k in direct if k in source][:n] == list(rec), "incorrect prefix order")
    require(all(gen[a].keys() == rec.keys() for a in ARMS[1:]), "partial control commit")
    cache = {rm: scores(M / "direct" / (rm + ".sqlite"), source) for rm in RMS}
    records = {arm: {} for arm in ARMS}
    rows = []
    for key, (rid, data) in rec.items():
        receipt = json.loads(data)["v3"]
        release = receipt["releases"]["VCEG_v3_Full"]
        ctx = source[key][0]
        ids = {"receipt": rid}
        hashes = {}
        for arm in ARMS:
            rowid, prompt, raw = gen[arm][key]
            r = json.loads(raw)
            require(r["key"] == key and prompt == direct[key][1], f"identity {key} {arm}")
            require(digest(r["score_context"]) == digest(ctx)
                    and sha(r["score_context"]["teacher"]) == sha(ctx["teacher"]),
                    f"context {key} {arm}")
            records[arm][key] = r
            ids[arm] = rowid
            hashes[arm] = sha(r["text"])
        require(receipt["cached_b_sha256"] == hashes["direct"], f"base {key}")
        require(release["hint_sha256"] == hashes["vceg"]
                and release["hint"] == records["vceg"][key]["text"], f"hint {key}")
        changed = {a: records[a][key]["text"].encode() != records["direct"][key]["text"].encode()
                   for a in ARMS[1:]}
        require(release["decision"] == ("edit" if changed["vceg"] else "abstain"), f"decision {key}")
        cached = {}
        for rm in RMS:
            ids[rm], a, b, clip = cache[rm][key]
            cached[rm] = dict(direct=a, teacher=b, direct_clipped=clip)
        rows.append(dict(key=key, rowids=ids, text_sha256=hashes, changed=changed,
                         teacher_sha256=sha(ctx["teacher"]), score_context_sha256=digest(ctx),
                         inherited_prompt_sha256=direct[key][1], cached=cached))
    abstain = [r for r in rows if not r["changed"]["vceg"]]
    # Fixed evenly spaced receipt-order sample, independent of all score values.
    sanity = [abstain[i * (len(abstain) - 1) // 9]["key"] for i in range(10)]
    require(len(set(sanity)) == 10, "sanity selection")
    changed = {a: sum(r["changed"][a] for r in rows) for a in ARMS[1:]}
    require(changed["vceg"] >= 26 and changed["prompt_only"] >= 845, "prefix regressed")
    require(before == production_hashes(), "input changed during check")
    return dict(n=n, changed=changed, abstentions=len(abstain), sanity=sanity,
                tasks=dict(Counter(k.split("/")[0] for k in rec)), release=BUILD,
                bundle=BUNDLE, jobs=lineage(n), source_sha256=SOURCE, files=before,
                teacher_digest=digest([(r["key"], r["teacher_sha256"]) for r in rows]),
                context_digest=digest([(r["key"], r["score_context_sha256"]) for r in rows]),
                direct_keys=len(direct), cached_keys=len(source), rows=rows), records


def compare(got, expected, key):
    delta = abs(got - expected)
    require(math.isfinite(delta) and delta <= TOL, f"cache mismatch {key} delta={delta}")
    return delta


def evaluate(plan, records):
    import score
    import torch
    import transformers
    require(Path(score.__file__).resolve() == H / "score.py" and score.P == P, "score import")
    require("RM_DEADLINE" not in os. environ and torch.cuda.is_available(), "GPU environment")
    rows = plan["rows"]
    checks = {}
    for rm in RMS:
        checks[rm] = {"sanity": [], "teacher_checks": 0, "max_teacher_abs_error": 0.0}
        for arm in ("vceg", "prompt_only"):
            selected = [r for r in rows if r["changed"][arm]
                        or (arm == "vceg" and r["key"] in plan["sanity"])]
            dest = OUT / arm
            dest.mkdir(exist_ok=True)
            path = dest / (rm + ".sqlite")
            require(dest.resolve() == dest and not path.exists() and not path.is_symlink(), "output collision")
            print(rm, arm, len(selected), flush=True)
            score.reward([records[arm][r["key"]] for r in selected], dest, rm)
            got = scores(path, [r["key"] for r in selected])
            checks[rm][arm] = dict(rows=len(got), sha256=sha(path.read_bytes()))
            for r in rows:
                k = r["key"]
                cache = r["cached"][rm]
                if k in got:
                    _, a, b, clip = got[k]
                    error = compare(b, cache["teacher"], k)
                    checks[rm]["teacher_checks"] += 1
                    checks[rm]["max_teacher_abs_error"] = max(checks[rm]["max_teacher_abs_error"], error)
                    if not r["changed"][arm]:
                        diff = compare(a, cache["direct"], k)
                        require(clip == cache["direct_clipped"], "clipping " + k)
                        checks[rm]["sanity"].append(dict(key=k, rowid=r["rowids"]["receipt"],
                            direct=cache["direct"], teacher=cache["teacher"], candidate=a,
                            rescored_teacher=b, candidate_abs_error=diff, teacher_abs_error=error,
                            clipped=clip))
                if not r["changed"][arm]:
                    a, clip = cache["direct"], cache["direct_clipped"]
                cache[arm] = a
                cache[arm + "_clipped"] = clip
        require(len(checks[rm]["sanity"]) == 10, "missing sanity checks")
    require(production_hashes() == plan["files"], "production files changed")
    return dict(checks=checks, abs_tolerance=TOL, rows=rows, job=os. environ["SLURM_JOB_ID"],
                device=torch.cuda.get_device_name(), torch=torch.__version__,
                transformers=transformers.__version__, input_sha256=plan["files"])


def main(mode):
    plan, records = preflight()
    print({k: plan[k] for k in ("n", "tasks", "changed", "abstentions", "sanity")}, flush=True)
    manifest = OUT / "preflight.json"
    if mode == "check":
        with manifest.open("x") as f:
            json.dump(plan, f, sort_keys=True, allow_nan=False)
    elif mode == "score":
        require(json.loads(manifest.read_bytes()) == plan, "preflight changed")
        result = evaluate(plan, records)
        with (OUT / "paired.json").open("x") as f:
            json.dump(result, f, sort_keys=True, allow_nan=False)
        print("Validated all scores, teachers and unchanged probes", flush=True)
    else:
        raise ValueError(mode)


if __name__ == "__main__":
    main(*sys.argv[1:])
