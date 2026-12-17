"""Dual-gate placebo stress on 16-count pairs. No model calls.

The randomization is imposed on saved counts. Reported error rates are for
this design only. See stress_design.md for choices frozen before simulation.
"""
import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter
from fractions import Fraction as F
from functools import lru_cache
from pathlib import Path

import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "replication"))
from decision import tails
from train import read_counts, sha, check
from analyze import QWEN, SHA_Q, item

PLAN = "4fbee190792854828064c33d28ea0e66fd9b7a4ce219ec4157f0422eceefecaf"
ROSTER = "7be673df086f93366aad1af335faeb67b867992eeb792f2391f5b8ab47efaf22"
SEED, R, BLOCK = 526032, 10000, 100
METHODS = ("reuse_ignore_screen", "reuse_condition_screen", "separate")
OUTPUT = HERE / "stress.json"


def panels():
    check(sha((HERE/"stress_design.md").read_bytes()) == PLAN, "Changed design")
    counts = read_counts()
    test = {i: (s, t) for i, (_, _, s, t) in enumerate(counts["test"]) if t is not None}
    check(sha(QWEN.read_bytes()) == SHA_Q, "Changed historical records")
    qwen = {}
    with QWEN.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            i = int(row["id"])
            check(i not in qwen, "Repeated historical row")
            qwen[i] = int(row["cold_same"]), int(row["cold_transfer"])
    check(len(test) == len(qwen) == 494 and test.keys() == qwen.keys(), "Test set changed")
    blocked = {k for r in counts["test"] for k in r[:2] if k is not None}
    first = {}
    for i, (a, b, _, _) in enumerate(counts["train"]):
        if b is not None and a not in blocked and b not in blocked:
            first.setdefault(a, i)
    check(len(first) == 9665, "Training pool changed")
    order = sorted(first.values(), key=lambda i: hashlib.sha256(f"secsa-e1-4x4-v1/{i}".encode()).digest())
    frozen = sorted(order[:494])
    ids = (HERE/"stress_train_ids.txt").read_bytes()
    check(sha(ids) == ROSTER and list(map(int, ids.splitlines())) == frozen, "Training roster mismatch")
    training = {i: counts["train"][i][2:] for i in frozen}
    return {name: np.array([records[i] for i in sorted(records)], dtype=np.int64) for name, records in
            (("Llama_test", test), ("Qwen_history", qwen), ("Llama_train_494", training))}


def generate(rng, st, repeats):
    s, t = st.T
    shape = (repeats, len(st))
    u = rng.hypergeometric(s, 16-s, 8, size=shape)
    v = rng.hypergeometric(t, 16-t, 8, size=shape)
    x = rng.hypergeometric(v, 8-v, 4)
    y = rng.hypergeometric(t-v, 8-t+v, 4)
    z = t-v-y
    return u, v, x, y, z


def bounds(u, a):
    return np.maximum(0, u-3-a), np.minimum(np.minimum(4, 6-a), u+3-a)


# Encode each combination as one small integer for grouping. Keep all
# singleton supports because omitting their contribution shifts the sum.
KEYS = [(h, low, high) for h in range(9) for low in range(5) for high in range(5)]


def group(h, low=0, high=4):
    frequencies = np.bincount(h*25+low*5+high)
    return {KEYS[j]: int(frequencies[j]) for j in np.flatnonzero(frequencies)}


@lru_cache(None)
def weights(h, lo, hi):
    # Independent reference by enumeration rather than the binomial formula.
    c = Counter()
    for mask in range(256):
        j = (mask & 15).bit_count()
        if mask.bit_count() == h and lo <= j <= hi:
            c[j] += 1
    check(c, "Impossible count")
    return min(c), [c[j] for j in range(min(c), max(c)+1)]


def integer_tail(groups, observed):
    """Exact integer sum on supports, clipped above the observed lower tail."""
    target = observed - sum(m * weights(*key)[0] for key, m in groups.items())
    check(target >= 0, "Out of bounds")
    counts, denominator = [1], 1
    for key, m in sorted(groups.items()):
        _, p = weights(*key)
        if len(p) == 1:
            continue
        denominator *= sum(p)**m
        for _ in range(m):
            size = min(target+1, len(counts)+len(p)-1)
            nxt = [0]*size
            for i, w in enumerate(p):
                for j, v in enumerate(counts[:max(0, size-i)]):
                    nxt[i+j] += w*v
            counts = nxt
    check(target < len(counts), "Outside observed support")
    return F(sum(counts), denominator)


def evaluate(u, v, x, y, z):
    ok = (v <= 6) & (np.abs(v-u) <= 3)
    U, V, X, Y, Z = (r[ok] for r in (u, v, x, y, z))
    n = int(U.size)
    check(n > 0, "Empty screen")
    lo, hi = bounds(U, V-X)
    check(np.all((lo <= X) & (X <= hi)), "Lost original assignment")
    x0, z0, y0 = int(X.sum()), int(Z.sum()), int(Y.sum())
    methods = ((group(X+Y), x0), (group(X+Y, lo, hi), x0), (group(Z+Y), z0))
    return (n, y0-x0, y0-z0), methods


def summary(P, raw, closest, st, stream):
    hits = P <= .05
    hist = {}
    for j, name in enumerate(METHODS):
        distance, k, groups, observed = closest[j]
        ref = integer_tail(groups, observed)
        check(abs(float(ref)-P[k, j]) < 1e-12 and (ref <= F(1, 20)) == hits[k, j],
              "Exact tail disagrees")
        n = int(hits[:, j].sum())
        rate = n/R
        hist[name] = {"count": n, "rate": rate, "mc_se": round(math.sqrt(rate*(1-rate)/R), 9),
                      "nearest_cutoff_rep_zero_based": k, "nearest_exact_p_rounded": round(float(ref), 12),
                      "min_absolute_p_minus_alpha": round(float(distance), 12)}
    diffs = {}
    for j in (1, 2):
        d = hits[:, 0].astype(int) - hits[:, j].astype(int)
        diffs["naive_minus_"+METHODS[j]] = {"rate_difference": round(float(d.mean()), 8),
             "mc_se_paired": round(float(d.std(ddof=1)/math.sqrt(R)), 9),
             "naive_only": int((d > 0).sum()), "other_only": int((d < 0).sum())}
    bank = [item(int(s), int(t)) for s, t in st]
    expected = sum(r[0] for r in bank)
    values = (expected, sum(r[1] for r in bank)/25, F(0))
    checks = {}
    for j, name in enumerate(("accepted", "reuse_post_minus_pre_hits", "held_post_minus_pre_hits")):
        mean, se = float(raw[:, j].mean()), float(raw[:, j].std(ddof=1)/math.sqrt(R))
        check(abs(mean - float(values[j])) <= 6*se + 1e-10, "Analytic vs simulated moment mismatch")
        checks[name] = {"mc_mean": mean, "mc_se": round(se, 9), "analytic": round(float(values[j]), 9)}
    return {"seed_sequence": [SEED, stream], "items": len(st),
            "mean_accepted": float(raw[:, 0].mean()),
            "mean_reuse_raw_pp": round(float((25*raw[:, 1]/raw[:, 0]).mean()), 8),
            "mean_separate_raw_pp": round(float((25*raw[:, 2]/raw[:, 0]).mean()), 8),
            "rejection": hist, "paired": diffs, "crosscheck": checks}


def simulate(st, stream):
    rng = np.random.default_rng([SEED, stream])
    check(st.shape == (494, 2) and st.min() >= 0 and st.max() <= 16 and R % BLOCK == 0, "Invalid panel")
    P = np.empty((R, 3))
    raw = np.empty((R, 3), dtype=np.int64)
    closest = [(2.,)]*3
    for start in range(0, R, BLOCK):
        for k, fields in enumerate(zip(*generate(rng, st, BLOCK), strict=True), start):
            raw[k], methods = evaluate(*fields)
            for j, (groups, obs) in enumerate(methods):
                p = tails(4, groups, obs)[0]
                distance = abs(p-.05)
                if distance < 1e-10:
                    p = float(integer_tail(groups, obs))
                if distance < closest[j][0]:
                    closest[j] = (distance, k, groups, obs)
                P[k, j] = p
    return summary(P, raw, closest, st, stream)


def main():
    result = {"scope": "Monte Carlo of random partitioning on pre-existing binary counts only. Not original-paper error rates.",
              "hypothesis": "Positive average raw accuracy change, one-sided upper tail including ties, p <= .05",
              "design_sha256": PLAN, "train_roster_sha256": ROSTER, "repetitions_each": R,
              "numpy": np.__version__, "block": BLOCK, "panels": {}}
    for stream, (name, st) in enumerate(panels().items(), 1):
        result["panels"][name] = panel = simulate(st, stream)
        print(name, panel["mean_accepted"], {k: v["count"] for k, v in panel["rejection"].items()}, flush=True)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--write", action="store_true", help="Refresh snapshot. Default is read-only verification.")
    args = cli.parse_args()
    snapshot = main()
    if args.write:
        OUTPUT.write_text(json.dumps(snapshot, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    else:
        check(snapshot == json.loads(OUTPUT.read_bytes()), "Stress snapshot mismatch")
