"""Frozen paired analysis. No file access. All estimates are fractions."""
from collections import Counter
import math
import numpy as np

N, K, REPS, SEED = 192, 149, 50_000, 20261217
PAIRS = ("AB", "AC", "BC")
ROOMS = ("closed", "n800", "n1600")
PRIMARY = {("all", "closed", "ACB"), ("all", "closed", "R"), ("all", "math", "ACB")}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def validate(rows):
    require(len(rows) == N, "need 192 families")
    for key, count, size in (("id", N, 1), ("domain", 4, 48), ("component", K, None),
                             ("shard", 24, 8)):
        labels = [row[key] for row in rows]
        require(all(isinstance(z, str) and z.strip() for z in labels), key)
        counts = Counter(labels)
        require(len(counts) == count and (not size or set(counts.values()) == {size}), key)
    for row in rows:
        for endpoint in ROOMS:
            x = row[endpoint]
            require(set(x) == set("ABCRX") and all(type(v) in (float, int)
                    and 0 <= v <= 1 for v in x.values()), endpoint)
        grades, picks = row["math"], row["picks"]
        require(set(grades) == set("ABC") and all(isinstance(x, str) and len(x) == 2
                and set(x) <= set("SNEU") for x in grades.values()), "math")
        require(set(picks) == set(PAIRS) and all(picks[p] in tuple(p + "?")
                for p in PAIRS), "picks")


def family_values(rows):
    """P(first arm) for each policy. Freeze original shard expectations including self."""
    pick = np.array([[{a: 1., b: 0., "?": .5}[r["picks"][a+b]]
                      for a, b in PAIRS] for r in rows])
    shard = np.array([r["shard"] for r in rows])
    perm = np.empty_like(pick)
    for s in np.unique(shard):
        perm[shard == s] = pick[shard == s].mean(axis=0)
    probs = {"J4": pick, "random": np.full_like(pick, .5), "permuted": perm}
    for order in ("ACB", "CBA"):
        probs[order] = np.broadcast_to([order.index(a) < order.index(b)
                                        for a, b in PAIRS], pick.shape).astype(float)
    groups, vectors = {}, {}
    for group, width in (("all", 3), ("AB", 1)):
        groups[group] = {}
        for endpoint in ROOMS + ("math",):
            if endpoint == "math":
                # Neutral scores contribute exactly zero to all ineligible contrasts.
                grade = {"SS": 1, "EE": -1}
                diff = np.array([[(grade.get(r["math"][a], 0) -
                                   grade.get(r["math"][b], 0)) / 2
                                  for a, b in PAIRS] for r in rows])
                diff[np.abs(diff) != 1] = 0
                base = .5 - .5 * diff
            else:
                base = np.array([[r[endpoint][b] for a, b in PAIRS] for r in rows])
                diff = np.array([[r[endpoint][a] for a, b in PAIRS] for r in rows]) - base
            scores = {s: (base + diff * p)[:, :width] for s, p in probs.items()}
            if endpoint != "math":
                for key in ("R", "X"):
                    scores[key] = np.broadcast_to([[r[endpoint][key]] for r in rows], (N, width))
            info = dict(n=N * width, means={s: float(v.mean()) for s, v in scores.items()},
                        contrasts={})
            if endpoint == "math":
                ok = diff[:, :width] != 0
                info.update(eligible=int(ok.sum()), eligible_families=int(ok.any(axis=1).sum()),
                            strict_correct=int(((scores["J4"] == 1) & ok).sum()),
                            valid=int(((scores["J4"] != .5) & ok).sum()),
                            coverage=float(ok.mean()), conditional={
                                s: float(v[ok].mean()) if ok.any() else None
                                for s, v in scores.items()})
            for s, v in scores.items():
                if s != "J4":
                    vectors[group, endpoint, s] = (scores["J4"] - v).mean(axis=1)
            groups[group][endpoint] = info
    return groups, vectors


def bootstrap(rows, matrix, components, reps):
    """Draw whole units, then scale each domain to one quarter of its draw."""
    rng = np.random.Generator(np.random.PCG64(SEED + int(components)))
    domain = np.array([r["domain"] for r in rows])
    strata = np.array([np.flatnonzero(domain == d) for d in sorted(set(domain))])
    ids = [r["component"] for r in rows]
    index = {c: i for i, c in enumerate(dict.fromkeys(ids))}
    mapping = np.array([index[c] for c in ids])
    result = np.empty((reps, matrix.shape[1]))
    i = rejected = 0
    while i < reps:
        size = min(reps - i, 2048)
        offsets = np.arange(size)[:, None]
        if components:
            draws = rng.integers(K, size=(size, K))
            counts = np.bincount((draws + offsets * K).ravel(),
                                 minlength=size*K).reshape(size, K)
            weights = counts[:, mapping]
        else:
            draws = rng.integers(48, size=(size, 4, 48))
            selected = strata[np.arange(4)[:, None], draws].reshape(size, N)
            weights = np.bincount((selected + offsets * N).ravel(),
                                  minlength=size*N).reshape(size, N)
        by_domain = weights[:, strata]
        totals = by_domain.sum(axis=2, keepdims=True)
        keep = (totals > 0).all(axis=(1, 2))
        rejected += size - int(keep.sum())
        scaled = by_domain[keep] / (4 * totals[keep])
        n = len(scaled)
        result[i:i+n] = scaled.reshape(n, N) @ matrix[strata.ravel()]
        i += n
    return result, rejected


def bounds(family, component, alpha):
    q = [alpha / 2, 1 - alpha / 2]
    a, b = [np.quantile(x, q, method="linear").tolist() for x in (family, component)]
    return dict(family=a, component=b, envelope=[min(a[0], b[0]), max(a[1], b[1])])


def decide(groups):
    closed = groups["all"]["closed"]["contrasts"]
    grades = groups["all"]["math"]["contrasts"]
    main = closed["ACB"]
    lo, hi = main["bonf3"]["envelope"]
    r_lo = closed["R"]["bonf3"]["envelope"][0]
    m_lo = grades["ACB"]["bonf3"]["envelope"][0]
    # Suppress floating-point noise only at decision boundaries.
    checks = dict(effect_ge_3pp=round(main["estimate"], 14) >= .03,
                  effect_positive=round(lo, 14) > 0, beats_R=round(r_lo, 14) > 0,
                  math_positive=round(m_lo, 14) > 0, below_3pp=round(hi, 14) < .03,
                  at_least_3pp=round(lo, 14) > .03,
                  closed_beats_permuted=round(closed["permuted"]["ci95"]["envelope"][0], 14) > 0,
                  math_beats_permuted=round(grades["permuted"]["ci95"]["envelope"][0], 14) > 0,
                  math_beats_CBA=round(grades["CBA"]["ci95"]["envelope"][0], 14) > 0)
    if checks["effect_ge_3pp"] and checks["effect_positive"] and checks["beats_R"]:
        verdict, reason = "Go", "Point gain >= 3 pp and both closed lower bounds > 0."
    elif checks["math_positive"] and checks["below_3pp"]:
        verdict, reason = "Narrow", "Math lower bound > 0 and closed gain upper bound < 3 pp."
    elif not checks["math_positive"]:
        verdict, reason = "Stop", "Go criteria unmet and math lower bound <= 0."
    else:
        verdict, reason = "Stop", "Go criteria unmet and closed gain upper bound >= 3 pp."
    return dict(verdict=verdict, reason=reason, checks=checks)


def analyze(rows):
    validate(rows)
    rows = sorted(rows, key=lambda r: r["id"])
    groups, values = family_values(rows)
    matrix = np.column_stack(list(values.values()))
    family, _ = bootstrap(rows, matrix, False, REPS)
    component, rejected = bootstrap(rows, matrix, True, REPS)
    for i, key in enumerate(values):
        group, endpoint, policy = key
        stats = dict(estimate=math.fsum(values[key]) / N,
                     ci95=bounds(family[:, i], component[:, i], .05))
        if key in PRIMARY:
            stats["bonf3"] = bounds(family[:, i], component[:, i], .05 / 3)
        groups[group][endpoint]["contrasts"][policy] = stats
    return dict(families=N, groups=groups, decision=decide(groups),
                bootstrap=dict(reps=REPS, family_seed=SEED, component_seed=SEED + 1,
                               rejected_components=rejected, rng="PCG64", quantile="linear",
                               order="sorted domains, sorted family IDs, first-seen components",
                               units="fractions, J4 minus each comparator"))
