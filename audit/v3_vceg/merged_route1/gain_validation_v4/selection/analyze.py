"""Two-threshold selection diagnostic on pre-existing counts only.

Primary: independent uniform screen assignments within the source and transfer
records, each of size 8 out of 16. On transfer use 4 pre, 4 post, sharing the
same post between protocols. Everything is a finite sum, including centering.
Quantiles only describe variation over resampled source strings.
"""
import csv
import hashlib
import json
import math
from fractions import Fraction as F
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LLAMA = ROOT / "external/inputs/eduardo.jsonl"
QWEN = ROOT / "archive/input/counts.csv"
SHA_L = "c5de72f7f69ded12d904193ba57ff0dfb03f7da3cb5b4b111c9e61e1da68b118"
SHA_Q = "e66ccebdf49e8508878f414f87fa811776ddc911c1cb83e265d50ad43cef154c"
MODES = ("none", "ceiling", "gap", "both")
NAMES = ("reuse_raw_pp", "held_raw_pp", "reuse_eq", "held_eq",
         "reuse_minus_held_eq", "reuse_centered", "held_centered")
BOOT, SEED = 10000, 267914


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def source_tables():
    require(hashlib.sha256(LLAMA.read_bytes()).hexdigest() == SHA_L, "Unexpected release")
    require(hashlib.sha256(QWEN.read_bytes()).hexdigest() == SHA_Q, "Unexpected counts")
    rows = list(map(json.loads, LLAMA.read_bytes().splitlines()))
    llama, qwen, keys = {}, {}, {}
    for i, r in enumerate(rows):
        if r["transfer_problem"] is None:
            require(r["pre_solve_rate_transfer_n_scored"] == 0, "Missing counts")
            continue
        require(r["pre_solve_rate_n_scored"] == r["pre_solve_rate_transfer_n_scored"] == 16,
                "Invalid public trial counts")
        u, v = r["pre_solve_rate"] * 16, r["pre_solve_rate_transfer_problem"] * 16
        require(all(h == int(h) and 0 <= h <= 16 for h in (u, v)), "Not a count")
        llama[i] = (int(u), int(v))
        keys[i] = r["problem"]
    with QWEN.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            i = int(r["id"])
            require(i not in qwen, "Duplicate historical ID")
            u, v = int(r["cold_same"]), int(r["cold_transfer"])
            require(all(0 <= h <= 16 for h in (u, v)), "Bad historical count")
            qwen[i] = (u, v)
    require(len(rows) == 500 and len(llama) == 494 and llama.keys() == qwen.keys(),
            "Unmatched ID universe")
    return {"Llama": llama, "Qwen": qwen}, keys


@lru_cache(None)
def hg(n, hits, m):
    """Probability of k hits among m uniformly selected records from n."""
    require(0 <= hits <= n and 0 <= m <= n, "Bad urn")
    pairs = tuple((k, F(math.comb(hits, k) * math.comb(n-hits, m-k), math.comb(n, m)))
                  for k in range(max(0, hits-(n-m)), min(hits, m)+1))
    require(sum(p for k, p in pairs) == 1, "Unnormalized urn")
    return pairs


def accept(u, ns, v, nt, mode):
    require(mode in MODES and 0 <= u <= ns and 0 <= v <= nt and ns*nt > 0, "Bad gate")
    ceiling = 4*v <= 3*nt
    gap = 8*abs(u*nt - v*ns) <= 3*ns*nt
    return (mode not in ("ceiling", "both") or ceiling) and (mode not in ("gap", "both") or gap)


def eq(a, b, m):
    """Eq. (4) in points, m trials in each batch."""
    return F(100*(b-a), m-a if b > a else m)


@lru_cache(None)
def baseline(total, m):
    return sum(p*eq(k, total-k, m) for k, p in hg(2*m, total, m))


@lru_cache(None)
def contrast(v, w, n=8):
    """Conditional on v screen and w remaining successes, each out of n."""
    require(n >= 2 and n % 2 == 0, "Screen must split evenly")
    m = n//2
    raw_r = raw_h = r = h = rc = hc = F(0)
    for x, p in hg(n, v, m):  # reused pre
        for y, q in hg(n, w, m):  # common post, held pre z is its complement
            z = w-y
            weight = p*q
            gr, gh = eq(x, y, m), eq(z, y, m)
            raw_r += weight*F(100*(y-x), m)
            raw_h += weight*F(100*(y-z), m)
            r += weight*gr
            h += weight*gh
            rc += weight*(gr-baseline(x+y, m))
            hc += weight*(gh-baseline(z+y, m))
    require(raw_r == F(100*(w-v), n) and raw_h == 0, "Failed raw identity")
    require(h == baseline(w, m) and hc == 0, "Failed held-out identity")
    return (raw_r, raw_h, r, h, r-h, rc, hc)


@lru_cache(None)
def item(s, t, mode="both", n=8, source_draw=8):
    """Unnormalized sums with selection indicator, plus inclusion probability."""
    mass = F(0)
    totals = [F(0)] * len(NAMES)
    for v, pv in hg(2*n, t, n):
        keep = sum((p for u, p in hg(2*n, s, source_draw)
                    if accept(u, source_draw, v, n, mode)), F(0))
        if not keep:
            continue
        mass += pv * keep
        for j, x in enumerate(contrast(v, t-v, n)):
            totals[j] += pv * keep * x
    if mode == "none":
        require(mass == 1 and totals[0] == totals[4] == totals[5] == 0,
                "No-gate exchangeability check")
    if mode == "ceiling":
        require(totals[0] >= 0, "Ceiling sign check")
    if mode == "gap" and source_draw == n:
        require((t-s)*totals[0] >= 0 and (s != t or totals[0] == 0),
                "Gap sign check")
    return (mass, *totals)



@lru_cache(None)
def conditional_null(u, a, total, mode="both", m=4):
    """Expected score over reassignments STILL passing the original screen.

    u = source hits in 2m screen slots, a = hits in m screen-only transfer
    slots; total = hits across the m reused pre and m post slots. Do NOT
    condition on the original transfer screen total v = a+x.
    """
    allowed = [(x, p) for x, p in hg(2*m, total, m)
               if accept(u, 2*m, a+x, 2*m, mode)]
    if not allowed:
        raise ValueError("Incompatible screen metadata")
    q = sum(p for x, p in allowed)
    raw = sum(p*F(100*(total-2*x), m) for x, p in allowed)/q
    gain = sum(p*eq(x, total-x, m) for x, p in allowed)/q
    return raw, gain, len(allowed), len(hg(2*m, total, m))


@lru_cache(None)
def selective_on_source(u, t, mode="both", m=4):
    """Direct screen-first enumeration; verify corrected means independently."""
    n = 2*m
    mass = raw = gain = simple = adj_raw = adj_gain = informative = lost = narrowed = F(0)
    for v, pv in hg(2*n, t, n):
        if not accept(u, n, v, n, mode):
            continue
        for x, px in hg(n, v, m):
            for y, py in hg(n, t-v, m):
                p = pv * px * py
                br, bg, k, k0 = conditional_null(u, v-x, x+y, mode, m)
                mass += p
                raw += p*F(100*(y-x), m)
                gain += p*eq(x, y, m)
                simple += p*(eq(x, y, m)-baseline(x+y, m))
                adj_raw += p*(F(100*(y-x), m)-br)
                adj_gain += p*(eq(x, y, m)-bg)
                informative += p*(k0 > 1)
                lost += p*(k0 > 1 and k == 1)
                narrowed += p*(k < k0)
    require(adj_raw == adj_gain == 0, "Screen-conditional centering failed")
    return mass, raw, gain, simple, adj_raw, adj_gain, informative, lost, narrowed


@lru_cache(None)
def selective_item(s, t, mode="both", m=4):
    parts = [(p, selective_on_source(u, t, mode, m)) for u, p in hg(4*m, s, 2*m)]
    out = tuple(sum(p*x[i] for p, x in parts) for i in range(9))
    ref = item(s, t, mode, n=2*m, source_draw=2*m)
    require(out[:4] == (ref[0], ref[1], ref[3], ref[6]), "Screen integrals disagree")
    return out


def selective_summary(counts):
    rows = [selective_item(s, t) for s, t in counts]
    den, raw, gain, simple, adj_raw, adj_gain, informative, lost, narrowed = map(sum, zip(*rows))
    values = {
        "raw_pp": raw/den, "eq": gain/den, "naive_centered": simple/den,
        "screen_conditioned_raw_pp": adj_raw/den, "screen_conditioned_eq": adj_gain/den,
        "variable_total_fraction": informative/den,
        "narrowed_support_fraction": narrowed/den,
        "new_singleton_fraction": lost/den,
        "new_singleton_fraction_given_variable_total": lost/informative,
    }
    return {**{k: float(v) for k, v in values.items()}, "exact": {k: str(v) for k, v in values.items()}}


def merge(rows):
    """Return exact finite sums in both weighting schemes."""
    require(len(rows) > 0, "Empty universe")
    good = [r for r in rows if r[0]]
    require(good, "Impossible gate")
    den = sum(r[0] for r in good)
    pooled = {name: sum(r[j] for r in good)/den for j, name in enumerate(NAMES, 1)}
    equal = {name: sum(r[j]/r[0] for r in good)/len(good) for j, name in enumerate(NAMES, 1)}
    return dict(n=len(rows), any_accept_n=len(good), certain_accept_n=sum(r[0] == 1 for r in good),
                expected_number_accepted=float(den), acceptance_probability=float(den/len(rows)),
                exact_expected_number=str(den),
                sign_counts_raw_among_possible={
                    "positive": sum(r[1] > 0 for r in good), "zero": sum(r[1] == 0 for r in good),
                    "negative": sum(r[1] < 0 for r in good)},
                pooled={name: float(x) for name, x in pooled.items()},
                pooled_exact={name: str(x) for name, x in pooled.items()},
                equal_item={name: float(x) for name, x in equal.items()})


def bootstrap(rows, labels, names):
    """Same literal source stems share bootstrap weight; no claim about other dependencies."""
    import numpy as np
    stems = {label: j for j, label in enumerate(dict.fromkeys(labels))}
    x = np.zeros((len(stems), len(names)+1))
    for name, row in zip(labels, rows, strict=True):
        x[stems[name]] += np.array(row, dtype=np.float64)
    # Use same resampled indices for all quantities with the same stem universe.
    rng = np.random.default_rng(SEED)
    estimates = np.empty((BOOT, len(names)))
    for start in range(0, BOOT, 250):
        sel = rng.integers(len(stems), size=(min(250, BOOT-start), len(stems)))
        y = x[sel].sum(axis=1)
        require(np.all(y[:, 0] > 0), "Empty bootstrap sample")
        estimates[start:start+len(sel)] = y[:, 1:] / y[:, :1]
    q = np.quantile(estimates, [.025, .975], axis=0, method="linear").T
    return dict(zip(names, q.tolist(), strict=True))


def cross(gate_data, target, ids, labels):
    """Condition on the full observed gate. No random 8-record source gate here."""
    names = ("transfer_eq_4_4", "transfer_eq_8_8", "transfer_accuracy_percent")
    rows = []
    for i in ids:
        s, t = gate_data[i]
        ok = int(accept(s, 16, t, 16, "both"))
        h = target[i][1]
        four = sum(p*baseline(k, 4) for k, p in hg(16, h, 8))
        rows.append((ok, ok*four, ok*baseline(h, 8), ok*F(100*h, 16)))
    n = sum(r[0] for r in rows)
    values = {name: sum(row[j] for row in rows)/n for j, name in enumerate(names, 1)}
    return dict(accepted=n, expected_raw_pp=0, **{name: float(x) for name, x in values.items()},
                exact={name: str(x) for name, x in values.items()},
                stem_percentile95=bootstrap(rows, labels, names))


def run():
    import numpy as np
    data, stems = source_tables()
    ids = sorted(stems)
    labels = [stems[i] for i in ids]
    results = {
        "scope": "Post hoc exact random reassignments of existing no-instruction counts. No new generations or teacher comparisons.",
        "sha256": {"external/inputs/eduardo.jsonl": SHA_L, "archive/input/counts.csv": SHA_Q},
        "source": {"Llama": "Released Llama-3.1-8B-Instruct, pre_solve_rate and pre_solve_rate_transfer_problem",
                   "Qwen": "Historical Qwen2.5-7B-Instruct, cold_same and cold_transfer"},
        "rows": len(ids), "unique_source_strings": len(set(labels)),
        "gate": "transfer <= 3/4 and absolute transfer-source gap <= 3/8, endpoints included",
        "units": "Eq. (4) times 100, raw in percentage points",
        "pooled": "Uniform item ID, uniform independent screen subsets, then condition on passing. Ratio of sums.",
        "equal_item": "Uniform over IDs with nonzero acceptance probability; conditional split for each ID. Mean of ratios.",
        "centered": "Subtract Eq. (4) expectation for a random balanced split of the eight scored responses, conditioning on pooled hits.",
        "selective_calibration": "Condition on source screen hits, screen-only transfer hits, and total scored hits. Recompute acceptance under every pre/post reassignment. Variable means 1-7 hits among 8 scored trials. New singleton means only one pre-hit count still possible, despite a variable total.",
        "uncertainty": {"bootstrap": BOOT, "seed": SEED, "numpy": np.__version__,
                        "unit": "literal source string, resample before computing ratio",
                        "limits": "Exploratory percentiles only. Shared generation, pre-filtering, other item families and multiple searches not accounted for."},
        "random_screen": {}, "fixed_full_gate": {},
    }
    sets = {}
    for name, dataset in data.items():
        main = {}
        for mode in MODES:
            rows = [item(*dataset[i], mode) for i in ids]
            main[mode] = merge(rows)
            main[mode]["pooled_stem_percentile95"] = bootstrap(rows, labels, NAMES)
        main["selective_calibration"] = selective_summary(dataset.values())
        main["both_source16_sensitivity"] = merge([item(*dataset[i], source_draw=16) for i in ids])
        for mode in ("gap", "both"):
            bands = {}
            for key in ("source_higher", "equal", "transfer_higher"):
                sub = [item(s, t, mode) for s, t in dataset.values()
                       if ("source_higher" if s > t else "equal" if s == t else "transfer_higher") == key]
                bands[key] = merge(sub)
            main[mode+"_by_observed_hits"] = bands
        results["random_screen"][name] = main
        sets[name] = {i for i, (s, t) in dataset.items() if accept(s, 16, t, 16, "both")}
        results["fixed_full_gate"][name] = {target: cross(dataset, table, ids, labels)
                                              for target, table in data.items()}
    a, b = sets["Llama"], sets["Qwen"]
    results["gate_intersection"] = {"both": len(a & b), "Llama_only": len(a-b),
                                    "Qwen_only": len(b-a), "neither": len(ids)-len(a|b)}
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Read-only comparison against saved JSON")
    args = parser.parse_args()
    result = run()
    output = HERE / "two_gates.json"
    blob = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.check:
        require(output.read_bytes() == blob.encode(), "Snapshot mismatch")
    else:
        output.write_text(blob, encoding="utf-8")
    for model, table in result["random_screen"].items():
        for mode in (*MODES, "both_source16_sensitivity"):
            x = table[mode]
            print(model, mode, round(x["expected_number_accepted"], 2),
                  {name: round(v, 4) for name, v in x["pooled"].items()})
    print(result["gate_intersection"])
