"""Local exploratory audit of a complete, sealed Wave 1 discovery decision."""
import argparse
from array import array
from collections import Counter
from fractions import Fraction as F
from functools import lru_cache
from hashlib import sha256
from itertools import combinations, product
import json
from math import comb, lcm
from pathlib import Path
import random
import sys
from types import ModuleType

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
GATE_SHA = "35b78477f5b9145993cdf0fcaf5225bddbc639c01be4c6cfebe85571ae254eec"
MODES = ("n800", "closed", "n1600")
VIEWS = ("1x16", "2x8")
METHODS = ("G4", "D")
ARMS = ("A", "B", "C", "R")
CONTROLS = ("X", "S")
SEED = 20261217
REPS = 50_000


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(raw):
    return sha256(raw).hexdigest()


def load_gate():
    # Read only the registered pure scheduling/scoring module. No imports of
    # decision.py or package.py, which have access to raw scoring materials.
    path = HERE.parents[1] / "route1_preflight/experiment/gate.py"
    source = path.read_bytes()
    require(digest(source) == GATE_SHA, "Unexpected gate.py revision")
    mod = ModuleType("registered_gate")
    mod.__file__ = str(path)
    exec(compile(source, str(path), "exec"), vars(mod))
    return mod


gate = load_gate()


def unique_pairs(items):
    obj = dict(items)
    require(len(items) == len(obj), "Duplicate JSON key")
    return obj


def read(path):
    raw = Path(path).read_bytes()
    return json.loads(raw, object_pairs_hook=unique_pairs), digest(raw)


def audit(payload, roster):
    require(type(payload) is dict and set(payload) == {"rows", "result"}, "Decision format")
    rows = payload["rows"]
    require(type(rows) is list and len(rows) == 7680, "Need all 7680 discovery rows")
    index = {}
    for r in rows:
        require(type(r) is dict and set(r) == {"key", *MODES}, "Row fields")
        key = r["key"]
        require(type(key) is list and len(key) == 6 and
                all(type(key[i]) is int for i in (2, 3, 5)) and
                all(type(key[i]) is str and key[i] for i in (0, 1, 4)), "Invalid row key")
        require(all(r[m] in ("H", "M", "W") for m in MODES), "Invalid mark")
        index[tuple(key)] = r
    keys = sorted({k[0] for k in index})
    require(len(keys) == 64, "Need 64 discovery families")
    if roster is not None:
        require(type(roster) is list and all(type(k) is str for k in roster) and
                sorted(roster) == keys, "Discovery allowlist mismatch")
    require(len(index) == 7680 and set(index) == set(gate.schedule(keys)),
            "Missing, duplicate or unregistered positions/seeds")
    res = payload["result"]
    require(type(res) is dict and type(res.get("valid")) is int and 0 <= res["valid"] <= 64,
            "Invalid valid-action count")
    # valid is a sealed external input. Reproduce every other field by reusing
    # the registered aggregator. Never read raw actions or assign new grades.
    valid = res["valid"]
    actions = {k: {a: a if i < valid else "" for a in "ABC"} for i, k in enumerate(keys)}
    require(gate.code(gate.decide(rows, keys, actions)) == gate.code(res),
            "Stored decision disagrees with marks or valid count")
    return keys, index, res


def mean(values):
    return sum(values, F()) / len(values)


def point(value):
    return {"exact": str(value), "points": float(100 * value)}


def diff(a, b):
    return [x - y for x, y in zip(a, b)]


class Paired:
    """Share one resample of family indices across every registered column."""
    def __init__(self, n):
        self.n = n
        self.cols = {}

    def add(self, values, tests=1):
        require(len(values) == self.n, "Family length mismatch")
        column = tuple(values)
        record = point(mean(column))
        self.cols.setdefault(column, []).append((record, tests))
        return record

    def run(self, reps=REPS):
        # Pack exact integer columns into 64-bit lanes. Inputs in each lane are
        # nonnegative after shifting, and n*max is checked to exclude carries.
        require(array("Q").itemsize == 8, "Need uint64")
        packed = [0] * self.n
        scales = []
        for col in self.cols:
            denom = lcm(*(v.denominator for v in col))
            vals = [v.numerator * (denom // v.denominator) for v in col]
            low = min(vals)
            require((max(vals) - low) * self.n < 2**64, "Bootstrap lane overflow")
            scales.append((low * self.n, denom * self.n))
            packed = [(row << 64) + x - low for row, x in zip(packed, vals)]
        rng = random.Random(SEED)
        width = len(scales)
        draws = array("Q")
        for _ in range(reps):
            total = sum(rng.choices(packed, k=self.n))
            draws.frombytes(total.to_bytes(width * 8, "little"))
        if sys.byteorder == "big":
            draws.byteswap()
        for i, (column, targets) in enumerate(self.cols.items()):
            offset, scale = scales[i]
            ordered = sorted(draws[width - 1 - i::width])
            def interval(tests):
                cut = reps // (40 * tests)
                return [100 * (ordered[j] + offset) / scale for j in (cut, -1-cut)]
            for record, tests in targets:
                record["ci95"] = interval(1)
                if tests > 1:
                    record["ci95_bonf_" + str(tests)] = interval(tests)


def gain(x, y):
    return (y - x) / (1 - x) if y > x else y - x


def jensen(x, u, v):
    j = (gain(x, u) + gain(x, v)) / 2 - gain(x, (u + v) / 2)
    lo, hi = sorted((u, v))
    folded = F() if x == 1 else x * max(F(), min(x - lo, hi - x)) / (2 * (1 - x))
    require(j == folded and (j > 0) == (lo < x < hi), "Jensen identity failed")
    return j


def splits(hits):
    for left in range(max(0, hits - 8), min(hits, 8) + 1):
        p = F(comb(hits, left) * comb(16 - hits, 8 - left), comb(16, 8))
        yield F(left, 8), F(hits - left, 8), p


@lru_cache(None)
def null_j(x, hits):
    return sum((p * jensen(x, u, v) for u, v, p in splits(hits)), F())


@lru_cache(None)
def null_g(hits):
    return sum((p * gain(u, v) for u, v, p in splits(hits)), F())


def hits(outcomes):
    return F(outcomes.count("H"), len(outcomes))


def organize(keys, index):
    by = {}
    for (k, a, room, j, group, _), r in index.items():
        by.setdefault((k, a if group == "Y" else group, room), {})[j] = r
    table = {}
    for k in keys:
        kept = gate.subset(k)
        for m in MODES:
            for label in CONTROLS:
                vals = by[k, label, 0]
                table[k, m, label] = [vals[j][m] for j in range(len(vals))]
            for a in ARMS:
                f = gate.first(k, a)
                long, short = by[k, a, f], by[k, a, 1-f]
                # All matching below is by the same preassigned positions.
                u = [long[j][m] for j in sorted(kept)]
                w = [long[j][m] for j in sorted(set(range(16)) - kept)]
                v = [short[j][m] for j in range(8)]
                table[k, m, a] = (u, w, v)
    return table


def sample(table, k, mode, view, arm):
    z = table[k, mode, arm]
    if arm in CONTROLS:
        return z
    u, w, v = z
    return u + (w if view == "1x16" else v)


def count_tables(keys, table, res, boot):
    counts, transitions, h, rates_by_arm = {}, {}, {}, {}
    for m, v in product(MODES, VIEWS):
        cells = counts[m + "/" + v] = {}
        for a in (*ARMS, *CONTROLS):
            records = [sample(table, k, m, v, a) for k in keys]
            totals = Counter(z for r in records for z in r)
            raw = {z: totals[z] for z in "HMW"}
            require(raw == res["counts"][m][v][a], "HMW disagreement")
            rates = {z: [F(r.count(z), len(r)) for r in records] for z in "HMW"}
            cells[a] = {"n": sum(raw.values()), "counts": raw,
                        "rates": {z: boot.add(rates[z]) for z in "HMW"}}
            h[m, v, a] = rates["H"]
            rates_by_arm[m, v, a] = rates
            if m == "n800":
                continue
            flow = Counter(x + y for k, r in zip(keys, records)
                           for x, y in zip(sample(table, k, "n800", v, a), r))
            transitions.setdefault("n800_to_" + m + "/" + v, {})[a] = {
                x+y: flow[x+y] for x, y in product("HMW", repeat=2)}
    return counts, transitions, h, rates_by_arm


def mechanism(keys, table, boot, pairs):
    out, raw = {}, {}
    for m, a in product(MODES, ARMS):
        cols = {}
        for k in keys:
            x = hits(table[k, m, "X"])
            u, w, v = map(hits, table[k, m, a])
            between, within = jensen(x, u, v), jensen(x, u, w)
            finite = null_j(x, int(8 * (u + v)))
            replaced = (gain(x, w) - gain(x, v)) / 2
            change = gain(x, (u+w)/2) - gain(x, (u+v)/2)
            require(change == replaced + between - within, "G4 decomposition failed")
            for key, val in {
                "J_between": between, "J_within": within, "J_null": finite,
                "between_minus_within": between-within,
                "between_minus_null": between-finite,
                "G4_half_replacement": replaced, "G4_1x16_minus_2x8": change,
                "G4_average_two_8s": (gain(x, u) + gain(x, v))/2
            }.items():
                cols.setdefault(key, []).append(val)
        raw[m, a] = cols
        out[m + "/" + a] = {key: boot.add(vals) for key, vals in cols.items()}
        out[m + "/" + a]["strict_crossings"] = {
            name: sum(z > 0 for z in cols[name]) for name in ("J_between", "J_within")}
    for m in MODES:
        for a, b in pairs:
            out[m + "/" + a + "-" + b] = {
                name: boot.add(diff(col, raw[m, b][name])) for name, col in raw[m, a].items()
            }
    return out


def controls(keys, table, boot):
    out = {}
    for m in MODES:
        vals = {}
        for k in keys:
            x = table[k, m, "X"]
            x1, x2, s = hits(x[:8]), hits(x[8:]), hits(table[k, m, "S"])
            forward, reverse = gain(x1, s), gain(s, x1)
            j = jensen(x1, x2, s)
            for name, value in {
                "S_minus_Xfirst8": s-x1, "G4_Xfirst8_to_S": forward,
                "G4_S_to_Xfirst8": reverse, "G4_symmetric": (forward+reverse)/2,
                "G4_null": null_g(int(8*(x1+s))),
                "J_Xfirst8_Xlast8_S": j,
                "J_null": null_j(x1, int(8*(x2+s))),
                "J_minus_null": j-null_j(x1, int(8*(x2+s)))
            }.items():
                vals.setdefault(name, []).append(value)
        out[m] = {name: boot.add(col) for name, col in vals.items()}
    return out


def convolve(distributions):
    counts = {0: 1}
    for weights in distributions:
        new = {}
        for x, n in counts.items():
            for y, w in weights.items():
                new[x+y] = new.get(x+y, 0) + n*w
        counts = new
    return counts


def upper(null, observed, reference):
    """Exact inclusive upper tail, first attainable cutoff and reference size."""
    require(observed in null, "Observed difference absent from conditional null")
    total = sum(null.values())
    used, critical = 0, None
    for value in sorted(null, reverse=True):
        if (used + null[value]) * 20 > total:
            break
        used += null[value]
        critical = value
    p = F(sum(n for v, n in null.items() if v >= observed), total)
    size = F(sum(n for v, n in reference.items() if critical is not None and v >= critical),
             sum(reference.values()))
    return {"p": float(p), "p_exact": str(p), "critical_net_hits": critical,
            "attainable_alpha": float(F(used, total)),
            "reference_rejection_rate": float(size), "reference_rate_exact": str(size)}


def swaps(keys, table, a, b, m):
    deltas = []
    discordant = 0
    for k in keys:
        ua, wa, _ = table[k, m, a]
        ub, wb, _ = table[k, m, b]
        deltas.append((ua + wa).count("H") - (ub + wb).count("H"))
        long_a, long_b = ua + wa, ub + wb
        discordant += sum((x == "H") != (y == "H") for x, y in zip(long_a, long_b))
    observed = sum(deltas)
    whole = convolve([{d: 1, -d: 1} for d in deltas if d])
    pos = {2*j-discordant: comb(discordant, j) for j in range(discordant+1)}
    return {"net_hits": observed, "discordant_positions": discordant,
            "whole": upper(whole, observed, whole), "position": upper(pos, observed, whole)}


def screen_null(x, s):
    """Compare unrestricted and selected conditional randomization references."""
    free, restricted = [], []
    for u, v in zip(x, s):
        hits_total = int(8 * (u + v))
        weights = {int(8 * (a-b)): int(p * comb(16, 8))
                   for a, b, p in splits(hits_total)}
        free.append(weights)
        restricted.append({d: w for d, w in weights.items() if hits_total-d <= 12})
    conditional = convolve(restricted)
    net = int(8 * sum(diff(x, s)))
    return {"net_Xfirst8_minus_S": net,
            "naive": upper(convolve(free), net, conditional),
            "conditional": upper(conditional, net, conditional)}


def screening(keys, table):
    report = {}
    for m in MODES:
        chosen = [k for k in keys if hits(table[k, m, "S"]) <= F(6, 8)]
        row = report[m] = {"n_families": len(chosen)}
        if not chosen:
            continue
        x = [hits(table[k, m, "X"][:8]) for k in chosen]
        s = [hits(table[k, m, "S"]) for k in chosen]
        row["virtual_screen"] = screen_null(x, s)
        row["baselines"] = {"Xfirst8": point(mean(x)), "S": point(mean(s))}
        for v in VIEWS:
            view = row[v] = {}
            for a in ARMS:
                y = [hits(sample(table, k, m, v, a)) for k in chosen]
                view[a] = {"H": point(mean(y))}
                for z, base in (("S", s), ("Xfirst8", x)):
                    view[a][z] = {
                        "H_minus_base": point(mean(diff(y, base))),
                        "G4": point(mean([gain(u, w) for u, w in zip(base, y)]))}
            for a, b in combinations(ARMS, 2):
                def get_raw(label):
                    return F(view[a][label]["H_minus_base"]["exact"]) - F(view[b][label]["H_minus_base"]["exact"])
                require(get_raw("S") == get_raw("Xfirst8") ==
                        F(view[a]["H"]["exact"]) - F(view[b]["H"]["exact"]),
                        "Common baseline changed a raw contrast")
    return report


def cube(res, h, boot):
    values, cells = {}, {}
    for m, v, method in product(MODES, VIEWS, METHODS):
        cell = cells["/".join((m, v, method))] = {}
        frozen = res["table"][f"{m}/{VIEWS.index(v)}/{method}"]
        means = {}
        for a in ARMS:
            y = h[m, v, a]
            if method == "G4":
                col = [gain(x, t) for x, t in zip(h[m, v, "X"], y)]
            else:
                col = diff(y, h[m, v, "R"])
            values[m, v, method, a] = col
            means[a] = mean(col)
            require(str(means[a]) == frozen[a], "Cube disagrees with registered scores")
            cell[a] = boot.add(col)
        order = sorted("ABC", key=lambda a: -means[a])
        cell["order"] = order
        cell["top"] = [a for a in order if means[a] == means[order[0]]]
        if method == "D":
            cell["R_minus_X"] = boot.add(diff(h[m, v, "R"], h[m, v, "X"]))
    return values, cells


def edges():
    levels = (MODES[:2], VIEWS, METHODS)
    for idx, variable in enumerate(("closing", "classroom", "score")):
        for source in product(*levels):
            if source[idx] == levels[idx][0]:
                dest = list(source)
                dest[idx] = levels[idx][1]
                yield variable, source, tuple(dest)


def contrast(values, h, a, b, boot):
    data, cells, changes = {}, {}, {}
    for m, v, method in product(MODES, VIEWS, METHODS):
        pos = (m, v, method)
        col = diff(values[pos + (a,)], values[pos + (b,)])
        data[pos] = col
        cells["/".join(pos)] = boot.add(col, 1 if m == "n1600" else 8)
        if method == "D":
            x = h[m, v, "X"]
            require(col == diff(h[m, v, a], h[m, v, b]) ==
                    diff(diff(h[m, v, a], x), diff(h[m, v, b], x)),
                    "Common R vs X changed raw contrast")
    for factor, start, end in edges():
        key = "/".join(start) + "->" + "/".join(end)
        changes[key] = boot.add(diff(data[end], data[start]), 12)
        changes[key]["factor"] = factor
    return {"cells": cells, "changes": changes}


def analyze(payload, roster, reps=REPS):
    keys, index, res = audit(payload, roster)
    table = organize(keys, index)
    boot = Paired(len(keys))
    counts, transitions, h, rates_by_arm = count_tables(keys, table, res, boot)
    values, cells = cube(res, h, boot)
    a, b = res["L"], res["P"]
    pairs = list(combinations("ABC", 2))
    if a != b and (a, b) not in pairs:
        pairs.append((a, b))
    result = {
        "scope": "discovery_alpha_only_exploratory",
        "n_families": len(keys), "n_positions": len(index),
        "allowlist_checked": roster is not None,
        "decision": {k: res[k] for k in ("L", "P", "gates", "advance", "valid", "N0_H", "N0_M")},
        "decision_contrast": None if a == b else a+"-"+b,
        "bootstrap": {"unit": "family", "paired": True, "stratified": False,
                      "broad_component_sensitivity": False, "seed": SEED, "reps": reps,
                      "post_selection_adjusted": False},
        "units": "means exact as unscaled fractions; points and CI limits scaled by 100; p and sizes unscaled",
        "HMW": counts, "transitions": transitions, "scores": cells,
        "contrasts": {i+"-"+j: contrast(values, h, i, j, boot) for i, j in pairs},
        "HMW_differences": {
            i+"-"+j: {m+"/"+v: {z: boot.add(diff(rates_by_arm[m, v, i][z], rates_by_arm[m, v, j][z]))
                                 for z in "HMW"} for m, v in product(MODES, VIEWS)}
            for i, j in pairs + [(i, "R") for i in "ABC"] + [("R", "X")]},
        "J": mechanism(keys, table, boot, pairs), "N0_controls": controls(keys, table, boot),
        "screening": screening(keys, table),
        "virtual_1x16": {m: {i+"-"+j: swaps(keys, table, i, j, m) for i, j in pairs} for m in MODES}
    }
    boot.run(reps)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decision", help="sealed 64-family decision.py output")
    parser.add_argument("roster", help="JSON list of 64 discovery IDs, or - for no allowlist")
    parser.add_argument("output", help="new local JSON report")
    args = parser.parse_args()
    require(not Path(args.output).exists(), "Output exists")
    allowlist, roster_sha = (None, None) if args.roster == "-" else read(args.roster)
    require(args.roster == "-" or type(allowlist) is list, "Allowlist must be an array")
    payload, raw_sha = read(args.decision)
    result = analyze(payload, allowlist)
    result["sha256"] = {"decision": raw_sha, "roster": roster_sha, "gate": GATE_SHA,
                        "script": digest(Path(__file__).read_bytes())}
    gate.store(Path(args.output), result)


if __name__ == "__main__":
    main()
