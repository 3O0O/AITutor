"""Exact conditional expectations, using only the pooled per-item counts.

Run with python3 -B checks/independent.py from the project root. All internal
scores and weights are rational. JSON includes decimals and exact fractions.
"""
from collections import Counter
from csv import DictReader
from fractions import Fraction as Q
from functools import lru_cache
from json import dumps
from math import comb
from pathlib import Path

POOL = 16
NEW = ("316_N", "424_N", "721_N")
INPUT = Path(__file__).resolve().parents[1] / "archive" / "input" / "counts.csv"


def g(x, y):
    delta = y - x
    return delta / (1 - x) if delta > 0 else delta


@lru_cache(None)
def draws(hits, size):
    """Enumerate success counts with multiplicities for a uniform subset."""
    weights = tuple(
        (j, comb(hits, j) * comb(POOL - hits, size - j))
        for j in range(max(0, hits + size - POOL), min(size, hits) + 1)
    )
    assert sum(w for _, w in weights) == comb(POOL, size)
    return weights


@lru_cache(None)
def cold_half(hits):
    return sum(w * g(Q(k, 8), Q(hits-k, 8)) for k, w in draws(hits, 8)) / comb(POOL, 8)


@lru_cache(None)
def post(cold, hits, size):
    # All groups have the same marginal law. The expected mean of their
    # scores equals the expected score of a single uniformly selected group.
    return sum(w * g(Q(cold, POOL), Q(k, size)) for k, w in draws(hits, size)) / comb(POOL, size)


@lru_cache(None)
def mix(cold, old, new):
    # Given k old items in group 1, sample each source without replacement.
    # Group 2 must contain every unused item from both sources exactly once.
    x = Q(cold, POOL)
    score = Q(0)
    mean_hits = Q(0)
    for k in range(POOL + 1):
        ways = comb(POOL, k) * comb(POOL, POOL - k)
        prob = Q(comb(POOL, k), 2**POOL * ways)
        # Collect the convolution exactly, then evaluate each score once.
        mass = Counter()
        for i, a in draws(old, k):
            for j, b in draws(new, POOL-k):
                mass[i+j] += a*b
        assert sum(mass.values()) == ways
        for first, w in mass.items():
            second = old + new - first
            assert 0 <= second <= POOL
            score += prob * w * (g(x, Q(first, POOL)) + g(x, Q(second, POOL))) / 2
            mean_hits += prob*w*first
    assert mean_hits == Q(old+new, 2)
    return score


def report(pairs, before, after):
    n = len(pairs)
    a = sum(u for u, _ in pairs)/n
    b = sum(v for _, v in pairs)/n
    vals = {before: a, after: b, "after_minus_before": b-a}
    return {
        "n": n, **{k: float(v) for k, v in vals.items()},
        "exact": {k: str(v) for k, v in vals.items()},
        "higher_after": sum(v > u for u,v in pairs),
        "lower_after": sum(v < u for u,v in pairs),
        "equal": sum(v == u for u,v in pairs),
    }


def main():
    with INPUT.open(encoding="utf-8-sig", newline="") as f:
        rows = [{k: int(v) for k,v in r.items() if v != ""} for r in DictReader(f)]
    assert len(rows) == len({r["id"] for r in rows}) == 494
    assert all(0 <= v <= POOL for r in rows for k,v in r.items() if k != "id")
    out = {"cold": {}, "post": {}}
    for kind in ("same", "transfer"):
        cold = "cold_" + kind
        out["cold"][kind] = report([(Q(0), cold_half(r[cold])) for r in rows], "identical", "split_8_8")
        for model, n in (("TR",494),("ED",216)):
            key = model + "_" + kind
            scores = [(post(r[cold],r[key],16),post(r[cold],r[key],4)) for r in rows if key in r]
            assert len(scores) == n
            out["post"][key] = report(scores,"all_16","groups_of_4")

    by_batch = Counter()
    pairs = []
    for r in rows:
        keys = [k for k in NEW if k in r]
        if not keys:
            continue
        assert len(keys) == 1
        by_batch[keys[0]] += 1
        x, old, new = r["cold_transfer"], r["TR_transfer"], r[keys[0]]
        separate = (post(x,old,POOL) + post(x,new,POOL)) / 2
        pairs.append((separate, mix(x,old,new)))
    assert by_batch == {"316_N":96, "424_N":120, "721_N":120}
    out["transfer_sources"] = report(pairs,"separate","reallocated")
    out["transfer_sources"]["batch_n"] = by_batch
    print(dumps(out, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
