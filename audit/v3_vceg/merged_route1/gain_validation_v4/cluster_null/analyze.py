"""Exact finite-label stress tests on archived success counts. No model calls."""
import argparse
import csv
import hashlib
import io
import itertools
import json
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from math import comb
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PANELS = ("316", "424", "721")
DESIGN = "5682392fc0c7fb785e3a060fa007ff7c97d06a4f33e38f236ecb3ac599ee06a2"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def load():
    lines = (HERE / "design.sha256").read_text().splitlines()[1:]
    expected = ["design.md", "../archive/input/counts.csv", "../archive/input/groups.csv",
                "../archive/code/assess.py", "../results/protocol_rows.csv", "../results/comparisons.csv"]
    check([x.split("  ", 1)[1] for x in lines] == expected and lines[0].split()[0] == DESIGN,
          "design or input list changed")
    for line in lines:
        digest, name = line.split("  ", 1)
        check(hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest, f"input drift: {name}")

    def table(path):
        with (ROOT / path).open(newline="", encoding="utf-8") as stream:
            return list(csv.DictReader(stream))

    records = {}
    for row in table("archive/input/counts.csv"):
        i = int(row.pop("id"))
        v = {k: int(x) for k, x in row.items() if x != ""}
        check(i not in records and all(0 <= c <= 16 for c in v.values()), "duplicate ID or invalid count")
        check({"cold_transfer", "TR_transfer"} <= v.keys(), "missing TR/cold")
        records[i] = v
    check(len(records) == 494, "archive size")
    batch = {}
    panel = {}
    for h, g in enumerate(table("archive/input/groups.csv")):
        label = g["panel"]
        check(label in PANELS, "unknown panel")
        for col in "abcdef":
            i = int(g[col])
            check(i not in batch and label + "_N" in records[i], "invalid batch")
            batch[i], panel[i] = h, label
    check(Counter(panel.values()) == {"316": 96, "424": 120, "721": 120}, "group coverage")
    for label in PANELS:
        check({i for i, v in records.items() if label + "_N" in v} ==
              {i for i, p in panel.items() if p == label}, "N IDs")
    primary = {i: (records[i]["TR_transfer"], records[i][label + "_N"]) for i, label in panel.items()}
    old = table("results/protocol_rows.csv")
    check(len(old) == len(primary) and {int(r["id"]) for r in old} == set(primary), "ID coverage")
    for row in old:
        i = int(row["id"])
        check(row["job_suffix"] == panel[i] and
              (int(row["historic"]), int(row["live"])) == primary[i] and
              int(row["cold"]) == records[i]["cold_transfer"], "archived pair mismatch")
    check(tuple(map(sum, zip(*primary.values()))) == (3366, 3291), "totals")
    old_pairs = table("results/comparisons.csv")
    check(len({frozenset((r["a"], r["b"])) for r in old_pairs}) == len(old_pairs) == 43,
          "legacy comparison count")
    return records, batch, panel, primary, old_pairs


# A symmetric count law with m+1 coefficients has support -m, -m+2,...,m.
# Integer weights, including zero coefficients, allow exact tail comparisons.
@lru_cache(None)
def position_factor(s, n=16):
    check(type(n) is int and n > 0 and type(s) is int and 0 <= s <= 2*n, "invalid count")
    w = tuple(comb(n, x)*comb(n, s-x) for x in range(max(0, s-n), min(n, s)+1))
    check(sum(w) == comb(2*n, s), "position mass")
    return w


def swap_factor(d):
    check(type(d) is int, "invalid difference")
    return (1,) if d == 0 else (1,) + (0,)*(abs(d)-1) + (1,)


def law(factors):
    w = [1]
    for f in sorted(factors, key=len, reverse=True):
        if len(f) == 1:
            continue
        v = [0]*(len(w)+len(f)-1)
        for j, factor in enumerate(f):
            if factor:
                for i, weight in enumerate(w):
                    v[i+j] += weight*factor
        w = v
    check(w == w[::-1] and w[0] > 0, "not symmetric")
    m = len(w)-1
    return {2*j-m: weight for j, weight in enumerate(w) if weight}


def cutoff(distr, sides=1):
    """Smallest attainable upper-tail (or absolute) cut giving size <= 5%."""
    check(sides in (1, 2), "tails")
    mass, tail, previous = sum(distr.values()), 0, None
    for d in sorted(distr, reverse=True):
        if d <= 0:
            break
        tail += sides*distr[d]
        if 20*tail > mass:
            break
        previous = d
    return previous


def tail(distr, critical, sides=1):
    if critical is None:
        return Fraction()
    return Fraction(sum(w for d, w in distr.items() if (d if sides == 1 else abs(d)) >= critical),
                    sum(distr.values()))


def number(x):
    return round(float(x), 12)


def one_law(out, name, distr, position, observed, sides):
    c = cutoff(distr, sides)
    c0 = cutoff(position, sides)
    matched = tail(distr, c, sides)
    check(matched <= Fraction(1, 20), "level exceeded")
    check(observed in distr, "unattainable observation")
    out[name + "_cut"] = c
    out[name + "_size"] = number(matched)
    out[name + "_reference_tail"] = number(tail(distr, observed if sides == 1 else abs(observed), sides))
    if name != "position":
        naive = tail(distr, c0, sides)
        out[name + "_naive_size"] = number(naive)
        out[name + "_naive_fraction"] = str(naive)
        out[name + "_matched_fraction"] = str(matched)


def compare(pairs, batch):
    check(bool(pairs), "no pairs")
    for a, b in pairs.values():
        check(all(type(x) is int and 0 <= x <= 16 for x in (a, b)), "invalid hit count")
    diff = {k: a-b for k, (a,b) in pairs.items()}
    observed = sum(diff.values())
    totals = [a+b for a,b in pairs.values()]
    position = law(position_factor(t) for t in totals)
    item = law(swap_factor(d) for d in diff.values())
    v0 = Fraction(sum(t*(32-t) for t in totals), 31)
    details = dict(n=len(pairs), non_ties=sum(d != 0 for d in diff.values()), observed=observed,
                   position_variance=number(v0), item_variance=sum(d*d for d in diff.values()))
    details["item_ratio"] = number(details["item_variance"]/v0) if v0 else None
    by_batch = None
    if pairs.keys() <= batch.keys():
        sums, sizes = Counter(), Counter()
        for i, d in diff.items():
            sums[batch[i]] += d
            sizes[batch[i]] += 1
        by_batch = law(swap_factor(d) for d in sums.values())
        vb = sum(d*d for d in sums.values())
        details.update(batches=len(sums), batch_min=min(sizes.values()), batch_max=max(sizes.values()),
                       batch_variance=vb, batch_ratio=number(vb/v0) if v0 else None)
    for sides in (1, 2):
        o = {}
        one_law(o, "position", position, position, observed, sides)
        one_law(o, "item", item, position, observed, sides)
        if by_batch is not None:
            one_law(o, "batch", by_batch, position, observed, sides)
        details["one" if sides == 1 else "two"] = o
    return details


def budget_variance(pairs, k):
    """Sample k of 16 independently within both classrooms, then flip whole items."""
    check(type(k) is int and 1 <= k <= 16, "bad budget")
    v, v0 = Fraction(), Fraction()
    for a, b in pairs.values():
        p, q = Fraction(a,16), Fraction(b,16)
        within = Fraction(k*(16-k),15)*(p*(1-p)+q*(1-q))
        v += k*k*(p-q)**2 + within
        v0 += (k*k*(p+q)*(2-p-q) - within)/(2*k-1)
    if k == 1:
        check(v == v0, "singleton identity")
    return dict(actual=number(v), position_mean=number(v0), ratio=number(v/v0) if v0 else None)


def cases(records, old_pairs):
    """Legacy 43, then any additional classroom pairs sharing at least one source."""
    used = set()
    for row in old_pairs:
        a, b = row["a"], row["b"]
        v = {i: (r[a], r[b]) for i, r in records.items() if a in r and b in r}
        check(len(v) == int(row["n"]), "legacy coverage")
        check(abs(sum(x-y for x,y in v.values())*100/(16*len(v))-float(row["raw"])) < 1e-6,
              "legacy difference")
        used.add(frozenset((a,b)))
        yield row["sample"], a, b, v
    labels = sorted(set().union(*(set(v) for v in records.values())) -
                    {"cold_same", "cold_transfer", "TR_same", "ED_same"})
    for a,b in itertools.combinations(labels, 2):
        if frozenset((a,b)) not in used:
            v = {i: (r[a], r[b]) for i, r in records.items() if a in r and b in r}
            if v:
                yield "extra", a,b,v


def run():
    records, batch, panel, primary, old_pairs = load()
    main = {}
    for lbl in ("all", *PANELS, "424+721"):
        pairs = {i: v for i,v in primary.items() if lbl == "all" or panel[i] in lbl.split("+")}
        res = compare(pairs, batch)
        res["subsample"] = {str(k): budget_variance(pairs,k) for k in (1,2,4,8,16)}
        check(res["subsample"]["16"]["ratio"] == res["item_ratio"], "budget mismatch")
        main[lbl] = res
    rows = []
    for tag,a,b,pairs in cases(records,old_pairs):
        stats = compare(pairs,batch)
        row = dict(group=tag, left=a, right=b)
        for key, val in stats.items():
            if key in ("one", "two"):
                row.update({key+"_"+k:v for k,v in val.items()})
            else:
                row[key] = val
        rows.append(row)
    def ranges(sub):
        out = {"contrasts":len(sub)}
        for field in ("one_item_naive_size","one_batch_naive_size","one_item_size","one_batch_size"):
            v = [r[field] for r in sub if field in r]
            out[field] = {"n":len(v), "min":min(v), "max":max(v), "above_005":sum(x > .05 for x in v)}
        return out
    summary = {key:ranges(part) for key,part in (
        ("legacy",rows[:43]),("legacy_excluding_S",[r for r in rows[:43] if "721_S" not in (r["left"],r["right"])]),
        ("full",rows),("full_excluding_S",[r for r in rows if "721_S" not in (r["left"],r["right"])]))}
    stream = io.StringIO(newline="")
    out = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row)),lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    results = {"design_sha256":DESIGN,"rates":"probabilities, not percentages","panels":main,"sensitivity":summary}
    return {"result.json":json.dumps(results,indent=2,allow_nan=False)+"\n", "all_pairs.csv":stream.getvalue()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="create both snapshots only when absent")
    args = parser.parse_args()
    files = run()
    if args.write:
        check(all(not (HERE / name).exists() for name in files), "snapshot already present")
    for name, body in files.items():
        if args.write:
            with (HERE / name).open("x", encoding="utf-8", newline="") as f:
                f.write(body)
        else:
            check((HERE / name).read_bytes() == body.encode("utf-8"), f"mismatch: {name}")
    print("Verified cluster-label controls and all paired comparisons.")
