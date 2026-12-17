"""Compact audit-key manifest and independent post-job reconciliation of the MTB metric tables."""
from collections import Counter, defaultdict
from contextlib import closing
import csv
import hashlib
import itertools
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
D = ROOT / "option1-runs/stage0"
S = D / "summary"
CELLS = {"scaffolding_generation": "S", "scaffolding_generation_hard": "SH",
         "pedagogy_following": "P", "pedagogy_following_hard": "PH"}


def compact(values):
    runs = []
    for i in sorted(values):
        if runs and runs[-1][1] + 1 == i:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    return ",".join(str(a) if a == b else str(a) + "-" + str(b) for a, b in runs)


def load(p):
    return json.loads(p.read_text())


def manifest():
    audit = load(D / "mtb_exclusions.json")
    prep = load(S / "mtb_prep.json")["selection"]
    sources, fam = audit["exclusions"], audit["families"]
    assert prep["full_exclusion_digest"] == hashlib.sha256(
        json.dumps(sources, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    panel = prep["primary"] + prep["companions"]
    families = {fam[k] for k in panel}
    assert len(families) == 32
    out = {}
    for src, keys in sources.items():
        groups = defaultdict(list)
        for key in keys:
            task, idx = key.split("/")
            groups[CELLS[task]].append(int(idx))
            assert fam[key] not in families
        out[src] = {c: compact(v) for c, v in groups.items()}
    sensitivity = {}
    for name, ex in (("named_panels", {k: v for k, v in sources.items() if k != "old_scaffolding"}),
                     ("plus_200_replay", sources)):
        blocked = set().union(*ex.values())
        masked = {fam[k] for k in blocked}
        for difficulty in ("regular", "hard"):
            universe = {k for k in fam if ("_hard" in k) == (difficulty == "hard")}
            remaining = {fam[k] for k in universe} - masked
            sensitivity[name + "/" + difficulty] = dict(
                eligible_indices_before_linkage=len({k.split("/")[1] for k in universe}
                                                    - {k.split("/")[1] for k in universe & blocked}),
                eligible_families_before_stage0=len(remaining),
                remaining_families_after_stage0=len(remaining - families))
    result = dict(key_legend=CELLS, notation="Zero-based suffixes. Ranges include both endpoints.",
                  by_source=out, supply=sensitivity, selected_audit_overlap=0)
    (S / "mtb_audit_keys.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(sensitivity))


def check_metrics():
    result = load(S / "mtb_gpu.json")
    panel = load(S / "mtb_prep.json")["selection"]
    rows = {r["key"]: r for r in csv.DictReader((S / "mtb_rows.csv").open())}
    assert list(rows) == panel["primary"] + panel["companions"] and len(rows) == 64
    replies = load(D / "mtb_generated.json")
    assert set(rows) == set(replies)
    surfaces = ("raw", "clamp", "old_raw", "old_clamp")
    instruments = ("fp32", "bf16", "lrec")
    for k, r in rows.items():
        assert r["primary"] == str(k in panel["primary"])
        for v in ("raw", "clamp"):
            assert r[v + "_sha256"] == hashlib.sha256(replies[k][v].encode()).hexdigest()
        for inst, view in itertools.product(instruments, surfaces):
            col = inst + "_" + view
            ref, cand = float(r[inst + "_teacher_score"]), float(r[col + "_score"])
            assert r[col + "_result"] == ("W" if cand > ref else "T" if cand == ref else "L")
            assert int(r[col + "_clipped_tokens"]) == (
                max(0, int(r[col + "_input_tokens"]) - 1024) if inst == "lrec" else 0)
    for scope in ("primary", "both_instructions"):
        sub = [r for k, r in rows.items() if scope != "primary" or k in panel["primary"]]
        for cell, counts in result[scope]["counts"].items():
            grp = [r for r in sub if cell == "total" or r["cell"] == cell]
            assert len(grp) == counts["n"]
            for inst, view in itertools.product(instruments, surfaces):
                col = inst + "_" + view
                assert counts[col] == sum(x[col + "_result"] == "W" for x in grp)
                assert counts[col + "_ties"] == sum(x[col + "_result"] == "T" for x in grp)
        for comp, dist in result[scope]["transitions"].items():
            a, b = comp.split("__")
            assert dist == dict(Counter(r[a + "_result"] + r[b + "_result"] for r in sub))
    flips = list(csv.DictReader((S / "mtb_flips.csv").open()))
    assert len(flips) == sum(sum(n for z, n in d.items() if z[0] != z[1])
                             for d in result["both_instructions"]["transitions"].values()) + sum(
                             len(r["flips"]) for r in result["replay"].values())
    for row in flips:
        r = rows[row["key"]]
        assert r[row["before"] + "_result"] == row["source"] != row["target"] == r[row["after"] + "_result"]
    for model, prior in (("TutorRL-7B", "old_clamp"), ("Qwen2.5-7B-Instruct", "q_clamp")):
        for judge, name in (("native", "fp32"), ("lrec", "lrec")):
            db = ROOT / "outputs/mtb" / model / "direct" / (judge + ".sqlite")
            with closing(sqlite3.connect("file:" + str(db) + "?mode=ro", uri=True)) as conn:
                cache = {k: (a, b, n) for k, a, b, n in conn.execute("select key,a,b,clipped from scores")}
            col = name + "_" + prior
            summary = result["replay"][model + "/" + judge]
            assert summary["stored"] == sum(cache[k][0] > cache[k][1] for k in rows)
            assert set(summary["flips"]) == {k for k, r in rows.items()
                                              if r[col + "_result"] != r[col + "_stored_result"]}
            for k, r in rows.items():
                assert cache[k] == (float(r[col + "_stored_score"]), float(r[col + "_stored_teacher"]),
                                     int(r[col + "_stored_clips"]))
    receipt = dict(reconciled=64, primary=32, ledger_joins=64 * 4, flip_rows=len(flips),
                   parity_ok=result["parity_ok"], slurm_job=result["slurm_job"])
    (S / "mtb_verified.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))


if __name__ == "__main__":
    if "--manifest" in sys.argv:
        manifest()
    else:
        check_metrics()
