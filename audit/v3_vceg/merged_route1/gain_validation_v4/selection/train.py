"""Same-release train check. Counts suffice after the optional local projection.

No network, model or student outputs. Any exact-string overlap uses a joint
integer dictionary. No prompts, solution strings or answer keys are exported.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from fractions import Fraction as F
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze as a

TRAIN = HERE.parent / "external/inputs/eduardo_train.parquet"
TEST = HERE.parent / "external/inputs/eduardo.jsonl"
TRAIN_HASH = "5171c9891b502f9792b14ac2b15684ce85b8ceb2593689ed3e88b9f349b25d61"
TEST_HASH = "c5de72f7f69ded12d904193ba57ff0dfb03f7da3cb5b4b111c9e61e1da68b118"
COUNTS = HERE / "train_counts.csv"
COUNTS_HASH = "025f571061092bd876c66e659a578eaaf95cde768f5d18ba6315e3eb4497b1bb"
SNAPSHOT = HERE / "train_audit.json"
FIELDS = ("split", "row", "source_string_id", "transfer_string_id", "source_hits", "transfer_hits")
PAPER = {
    "train": [8238, ".289", ".280", ".250", ".188", ".246", ".246", "0", "1", "0", "1", ".648"],
    "test": [433, ".283", ".280", ".250", ".250", ".240", ".237", "0", "1", "0", "1", ".675"],
}
METRICS = ("n", "source_mean", "transfer_mean", "source_median", "transfer_median",
           "source_population_sd", "transfer_population_sd", "source_min", "source_max",
           "transfer_min", "transfer_max", "pearson")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def project():
    """Assign the same integer to each byte-identical stem across both splits."""
    import pyarrow.parquet as pq
    check(sha(TRAIN.read_bytes()) == TRAIN_HASH and sha(TEST.read_bytes()) == TEST_HASH,
          "Unexpected raw input")
    train = pq.ParquetFile(TRAIN).read(columns=["problem", "transfer_problem", "pre_solve_rate",
        "pre_solve_rate_n_scored", "pre_solve_rate_transfer_problem", "pre_solve_rate_transfer_n_scored"],
        use_threads=False).to_pylist()
    test = list(map(json.loads, TEST.read_bytes().splitlines()))
    check(len(train) == 10000 and len(test) == 500, "Unexpected split sizes")
    ids = {}
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)

    def token(stem):
        check(type(stem) is str and bool(stem.strip()), "Empty task")
        return ids.setdefault(stem, len(ids))

    def count(rate, n):
        check(n == 16 and rate is not None and rate*16 in range(17), "Invalid prior")
        return int(rate*16)

    for label, rows in (("train", train), ("test", test)):
        for i, row in enumerate(rows):
            src = token(row["problem"])
            s = count(row["pre_solve_rate"], row["pre_solve_rate_n_scored"])
            val, n = row["pre_solve_rate_transfer_problem"], row["pre_solve_rate_transfer_n_scored"]
            if row["transfer_problem"] is None:
                check(val is None and n == 0, "Invalid missing transfer")
                writer.writerow([label, i, src, "", s, ""])
            else:
                writer.writerow([label, i, src, token(row["transfer_problem"]), s, count(val, n)])
    return out.getvalue().encode("ascii")


def read_counts():
    raw = COUNTS.read_bytes()
    check(sha(raw) == COUNTS_HASH, "Unexpected projection")
    reader = csv.DictReader(io.StringIO(raw.decode("ascii")))
    check(tuple(reader.fieldnames) == FIELDS, "Invalid projection columns")
    rows = {"train": [], "test": []}
    for row in reader:
        label, i, src, tgt, s, t = (row[k] for k in FIELDS)
        check(label in rows and int(i) == len(rows[label]) and bool(t) == bool(tgt), "Index mismatch")
        check(0 <= int(s) <= 16 and (not t or 0 <= int(t) <= 16), "Bad count")
        rows[label].append((int(src), int(tgt) if tgt else None, int(s), int(t) if t else None))
    check((len(rows["train"]), len(rows["test"])) == (10000, 500), "Unexpected projected shape")
    return rows


def overlap(data):
    out = {}
    for ix, iy, key in [(0, 0, "source_source"), (1, 1, "transfer_transfer"),
                        (0, 1, "source_transfer"), (1, 0, "transfer_source"), (2, 2, "full_pair")]:
        def lookup(rows, col):
            d = defaultdict(list)
            for i, r in enumerate(rows):
                if col > 0 and r[1] is None:
                    continue
                d[r[col] if col != 2 else r[:2]].append(i)
            return d
        x = lookup(data["train"], ix)
        y = lookup(data["test"], iy)
        common = sorted(x.keys() & y.keys())
        out[key] = {"unique_shared": len(common), "unique_train": len(x), "unique_test": len(y),
                    "train_rows": sum(len(x[k]) for k in common), "test_rows": sum(len(y[k]) for k in common),
                    "zero_based_row_groups": [{"train": x[k], "test": y[k]} for k in common]}
    return out


def table5(rows, label):
    xs, ys = [[row[j]/16 for row in rows] for j in (2, 3)]
    z = (len(xs), statistics.mean(xs), statistics.mean(ys), statistics.median(xs), statistics.median(ys),
         statistics.pstdev(xs), statistics.pstdev(ys), min(xs), max(xs), min(ys), max(ys),
         statistics.correlation(xs, ys))
    # Rounding only for comparison; keep the unrounded range endpoints.
    bad = [k for k, obs, ref in zip(METRICS, z, PAPER[label], strict=True)
           if f"{obs:.3f}" != f"{float(ref):.3f}"]
    return {"observed": dict(zip(METRICS, z, strict=True)), "mismatches_at_3dp": bad,
            "matched_fields": len(z)-len(bad)}


def independent_reference():
    """Independent slot-allocation check in integer units, 12 per unit gain.

    Enumerate 65,536 binary vectors. The first four slots are the reused pre,
    the next four are screen-only, then shared post and disjoint pre. For 8+8,
    just use first eight and last eight. Source screening is a separate draw.
    """
    patterns = [defaultdict(Counter) for _ in range(17)]
    gains8 = [F(0)] * 17

    def units(x, y):
        if y <= x:
            return 3*(y-x)
        return (y-x)*(12//(4-x))

    for mask in range(2**16):
        x, extra, y, z = ((mask >> shift & 15).bit_count() for shift in (0, 4, 8, 12))
        t = x+extra+y+z
        v = x+extra
        c = patterns[t][v]
        c["n"] += 1
        c["reuse_raw"] += 3*(y-x)
        c["held_raw"] += 3*(y-z)
        c["reuse"] += units(x, y)
        c["held"] += units(z, y)
        diff = (y+z)-v
        gains8[t] += F(100*diff, 8-v if diff > 0 else 8)
    gains8 = [g/math.comb(16, t) for t, g in enumerate(gains8)]
    check(all(g == a.baseline(t, 8) for t, g in enumerate(gains8)), "8+8 reference mismatch")
    for s in range(17):
        for t in range(17):
            sums = Counter()
            for u, cs in patterns[s].items():
                for v, ct in patterns[t].items():
                    if v <= 6 and abs(u-v) <= 3:
                        for field, numerator in ct.items():
                            sums[field] += cs["n"] * numerator
            denom = math.comb(16, s)*math.comb(16, t)
            ref = (F(sums["n"], denom), *(F(100*sums[k], 12*denom)
                   for k in ("reuse_raw", "held_raw", "reuse", "held")))
            check(ref == a.item(s, t)[:5], "4+4 reference mismatch")
    return gains8


def random_screen(rows):
    frequencies = Counter((s, t) for _, _, s, t in rows)
    # Compress repeated hit configurations before adding any rational terms.
    mass, raw, held_raw, gain, held, contrast, naive, centered = [
        sum(a.item(s, t)[j]*n for (s, t), n in frequencies.items()) for j in range(8)]
    censored = [sum(a.selective_item(s, t)[j]*n for (s, t), n in frequencies.items()) for j in range(9)]
    check(censored[:4] == [mass, raw, gain, naive], "Screen and centered counts differ")
    check(contrast == gain-held and centered == held_raw == censored[4] == censored[5] == 0, "Null failure")
    out = {"expected_accepted": mass, "reuse_raw_pp": raw/mass, "held_raw_pp": held_raw/mass,
           "reuse_eq": gain/mass, "held_eq": held/mass, "extra_eq": contrast/mass,
           "reuse_naive_centered": naive/mass, "reuse_gate_centered": censored[5]/mass,
           "narrowed_fraction": censored[8]/mass, "singleton_given_variable_fraction": censored[7]/censored[6]}
    return {**{k: float(v) for k, v in out.items()}, "exact": {k: str(v) for k, v in out.items()}}


def rate_8(values, gains):
    c = Counter(values)
    total = sum(c.values())
    mean = sum(gains[k]*v for k, v in c.items())/total
    return {"n": total, "expected_raw_pp": 0, "expected_eq": float(mean), "eq_exact": str(mean),
            "n_by_hits": [c[j] for j in range(17)]}


def summary(label, data, gains):
    records = data[label]
    opposite = data["train" if label == "test" else "test"]
    used = {k for row in opposite for k in row[:2] if k is not None}
    valid = [r for r in records if r[3] is not None]
    clean = [r for r in valid if r[0] not in used and r[1] not in used]
    unique = {}
    for r in clean:
        unique.setdefault(r[0], r)
    kept = list(unique.values())
    gate = lambda r: r[3] <= 12 and abs(r[2]-r[3]) <= 6
    literal = lambda r: min(r[2:]) > 0 and max(r[2:]) <= 14
    candidate = lambda r: max(r[2:]) > 0 and min(r[2:]) <= 14
    both_zero = sum(s == t == 0 for _, _, s, t in valid)
    both_high = sum(min(s, t) >= 15 for _, _, s, t in valid)
    high = sum(t > 12 for _, _, s, t in valid)
    gap = sum(abs(s-t) > 6 for _, _, s, t in valid)
    fail_both = sum(t > 12 and abs(s-t) > 6 for _, _, s, t in valid)
    check(sum(gate(r) for r in valid) == len(valid)-high-gap+fail_both, "Gate partition failure")
    check(sum(candidate(r) for r in valid) == len(valid)-both_zero-both_high, "E2 partition failure")
    groups = {"valid": valid, "E1": list(filter(gate, valid)), "E2_literal": list(filter(literal, valid)),
              "E2_candidate": list(filter(candidate, valid)),
              "no_shared_text": clean, "no_shared_first_source": kept,
              "no_shared_first_source_E1": list(filter(gate, kept))}
    out = {"all_n": len(records), "missing_transfer_n": len(records)-len(valid),
           "source_all_8_8": rate_8([r[2] for r in records], gains),
           "excluded_counts": {"E1_above_ceiling": high, "E1_above_gap": gap, "E1_both": fail_both,
                               "E2_both_zero": both_zero, "E2_both_above_0.9": both_high},
           "groups": {name: {"table5": table5(rows, label), "transfer_8_8": rate_8([r[3] for r in rows], gains)}
                      for name, rows in groups.items()},
           "two_gate_4_4": random_screen(valid),
           "no_shared_first_source_4_4": random_screen(kept)}
    return out


def report():
    data = read_counts()
    gains = independent_reference()
    return {
        "scope": "Post hoc within-release replication on pre-existing counts. No independent draws or effects of teachers.",
        "data": {"train_sha256": TRAIN_HASH, "test_jsonl_sha256": TEST_HASH, "projection_sha256": COUNTS_HASH,
                 "version": "5d7529f06359f31b692c92634f5cc11c8b7953af",
                 "fields": ["pre_solve_rate", "pre_solve_rate_transfer_problem"], "scored_per_rate": 16},
        "comparison": {"source": "https://arxiv.org/pdf/2610.06446",
                       "table5": {k: dict(zip(METRICS, v, strict=True)) for k, v in PAPER.items()},
                       "E1": "transfer <= 0.75 and absolute difference <= 0.375",
                       "E2_literal": "both > 0 and both <= 0.9",
                       "E2_candidate": "exclude both zero or both > 0.9. Defined on test in v2.",
                       "warning": "A match does not identify the authors' implementation."},
        "controls": {"8_8": "All 16 records of a transfer randomly split after a fixed gate on all hits.",
                     "4_4": "Recompute E1 on independent 8-of-16 assignments from source and transfer. Use 4 reused vs 4 held-out pre, same 4 post. Ratio of sums over passing assignments.",
                     "precision": "Exact rational expectations, checked on 65536 binary vectors and 289 hit pairs.",
                     "de_overlap": "Drop valid pairs matching either stem in opposite split. Then retain first remaining pair per exact source stem, in release order.",
                     "units": "Eq. (4) times 100; raw in percentage points. Table 5 rates in [0,1]."},
        "overlap": overlap(data), **{label: summary(label, data, gains) for label in data}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--verify-source", action="store_true", help="Check raw files with PyArrow against CSV")
    cli.add_argument("--extract", action="store_true", help="Recreate pinned projection only if missing")
    cli.add_argument("--check", action="store_true", help="Compare without rewriting report")
    args = cli.parse_args()
    if args.verify_source or args.extract:
        projected = project()
        check(sha(projected) == COUNTS_HASH, "Unexpected projection")
        if args.extract and not COUNTS.exists():
            with COUNTS.open("xb") as f:
                f.write(projected)
        check(COUNTS.read_bytes() == projected, "Projection differs from release")
    result = report()
    blob = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n").encode()
    if args.check:
        check(SNAPSHOT.read_bytes() == blob, "Train snapshot mismatch")
    else:
        SNAPSHOT.write_bytes(blob)
    for label in ("train", "test"):
        group = result[label]
        print(label, {k: r["transfer_8_8"]["n"] for k, r in group["groups"].items()})
        print(label, {k: round(v, 5) for k, v in group["two_gate_4_4"].items() if k != "exact"})
