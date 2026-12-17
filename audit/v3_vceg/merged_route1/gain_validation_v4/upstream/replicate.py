"""Offline audit of two source-problem priors. This program never generates answers."""
import hashlib
import json
from collections import defaultdict
from fractions import Fraction as F
from functools import cache
from math import comb
from pathlib import Path
from statistics import correlation

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / 'external/inputs/eduardo.jsonl'
SHA = 'c5de72f7f69ded12d904193ba57ff0dfb03f7da3cb5b4b111c9e61e1da68b118'
BUDGETS = (1, 2, 4, 8, 16, 32)
SEED, REPS = 20261216, 20000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def hits(rate, n):
    require(type(rate) in (float, int) and 0 <= rate <= 1, 'invalid rate')
    h = F(rate) * n
    require(h.denominator == 1, 'off-grid rate')
    return int(h)


def load():
    data = DATA.read_bytes()
    require(hashlib.sha256(data).hexdigest() == SHA, 'unexpected source')
    rows = [json.loads(s) for s in data.splitlines()]
    require(len(rows) == 500, 'expected 500 rows')
    pairs, groups = [], defaultdict(list)
    for i, r in enumerate(rows):
        require(r['pre_solve_rate_n_scored'] == 16 and r['problem'].strip(), 'bad source')
        pairs.append((hits(r['llama8b_solve_rate'], 64), hits(r['pre_solve_rate'], 16)))
        groups[r['problem']].append(i)
    require(set(x for x, y in pairs) == set(range(1, 39)), 'unexpected 64-draw grid')
    return pairs, list(groups.values())


def gain(a, b, n):
    return F(100 * (b-a), n-a if b > a else n)


def draw(N, h, n):
    require(0 <= h <= N and 0 <= n <= N, 'invalid sample')
    for a in range(max(0, n+h-N), min(n, h)+1):
        yield a, F(comb(h, a)*comb(N-h, n-a), comb(N, n))


@cache
def split(h, n, N=64):
    """Sample two disjoint groups of size n. All expectations here are rational."""
    require(1 <= n <= N//2, 'budget')
    mass = raw = score = F(0)
    for a, p in draw(N, h, n):
        for b, q in draw(N-n, h-a, n):
            mass += p*q
            raw += p*q*(b-a)
            score += p*q*gain(a, b, n)
    require(mass == 1 and raw == 0 and score >= 0, 'split identity')
    return score


def values(x, y):
    # x is the inferred upstream count. y is the released 16-sample source prior.
    out = {f'budget_{n}': split(x, n) for n in BUDGETS}
    out['delta_4_minus_16'] = out['budget_4'] - out['budget_16']
    out['old_pct'] = F(100*x, 64)
    out['new_pct'] = F(100*y, 16)
    out['new_minus_old_pp'] = out['new_pct'] - out['old_pct']
    out['old16_to_new16'] = sum(w*gain(a, y, 16) for a, w in draw(64, x, 16))
    out['new16_to_old16'] = sum(w*gain(y, a, 16) for a, w in draw(64, x, 16))
    return out


def describe(records, groups):
    """Row-weighted means, resampling exact-stem clusters in unison across outcomes."""
    fields = list(records[0])
    matrix = np.array([[float(row[k]) for k in fields] for row in records])
    sums = np.array([matrix[g].sum(axis=0) for g in groups])
    sizes = np.array([len(g) for g in groups])
    rng = np.random.default_rng(SEED)
    sim = np.empty((REPS, len(fields)))
    for start in range(0, REPS, 200):
        ids = rng.integers(len(groups), size=(min(200, REPS-start), len(groups)))
        sim[start:start+len(ids)] = sums[ids].sum(axis=1) / sizes[ids].sum(axis=1)[:, None]
    limits = np.quantile(sim, [.025, .975], axis=0, method='linear')
    stats = {}
    for k, ci in zip(fields, limits.T):
        mean = sum(row[k] for row in records)/len(records)
        stats[k] = dict(mean=float(mean), exact=str(mean), cluster_percentile95=ci.tolist())
    return stats


def weights(s):
    """Distribution of 16-sample hits given the total and admissible upstream count."""
    counts = [comb(16, y)*comb(64, s-y) if 1 <= s-y <= 38 else 0 for y in range(17)]
    require(sum(counts) > 0, 'infeasible pooled count')
    return np.array([w/sum(counts) for w in counts])


def reference(pairs):
    """Hypothetical exchangeability check, assuming independent units in this list."""
    dist = np.ones(1)
    total = observed = 0
    for x, y in pairs:
        require(1 <= x <= 38 and 0 <= y <= 16, 'outside assumed window')
        dist = np.convolve(dist, weights(x+y))
        total += x+y
        observed += y
    require(abs(dist.sum()-1) < 1e-12, 'mass lost in convolution')
    dist /= dist.sum()
    delta = 100*(5*np.arange(dist.size)-total)/(64*len(pairs))
    lo, hi = np.searchsorted(np.cumsum(dist), [.025, .975])
    tails = [dist[:observed+1].sum(), dist[observed:].sum()]
    return dict(n=len(pairs), pooled_hits=total, new_hits=observed,
                observed_pp=float(delta[observed]), expected_pp=float(dist @ delta),
                reference95_pp=[float(delta[lo]), float(delta[hi])],
                upper_tail=float(tails[1]), two_sided_double_min=float(min(1, 2*min(tails))))


def build():
    pairs, groups = load()
    dup = [g for g in groups if len(g) > 1]
    first = [pairs[g[0]] for g in groups]
    cross = {}
    for name, pool in [('one_per_exact_stem', first), ('row_independence_sensitivity', pairs)]:
        cross[name] = {'all': reference(pool),
                       'interior': reference([(x, y) for x, y in pool if 17 <= x+y <= 38])}
    return {
        'input_sha256': SHA, 'old': 'llama8b_solve_rate, inferred 64 samples (Big-Math)',
        'new': 'pre_solve_rate, 16 scored source samples (EduardoRL)',
        'scope': 'Published source counts only. No transfer, generated responses or tutoring.',
        'units': 'Eq.4 x 100, accuracies in percent, differences in percentage points.',
        'rows': len(pairs), 'exact_stems': len(groups), 'duplicate_zero_based': dup,
        'old_hits_total': sum(x for x, y in pairs), 'new_hits_total': sum(y for x, y in pairs),
        'old_hits_frequency_0_to_64': [sum(x == i for x, y in pairs) for i in range(65)],
        'pearson': correlation(*zip(*pairs)),
        'expected_raw_pp_each_budget': 0,
        'bootstrap': dict(seed=SEED, resamples=REPS, unit='exact source text', numpy=np.__version__),
        'all_rows': describe([values(x, y) for x, y in pairs], groups),
        'one_per_exact_stem_budget_16': float(sum(split(x, 16) for x, y in first)/len(first)),
        'reference_assumptions': 'Independent units, exchangeable 64+16 labels conditional on item total before applying only 1<=old hits<=38. Interior restricts total to 17..38. Not a causal test.',
        'cross_process_reference': cross
    }


if __name__ == '__main__':
    result = build()
    output = HERE / 'results.json'
    blob = json.dumps(result, indent=2, allow_nan=False) + '\n'
    if output.exists():
        require(output.read_text(encoding='utf-8') == blob, 'output changed, inspect before replacing')
    else:
        with output.open('x', encoding='utf-8') as stream:
            stream.write(blob)
    print(result['all_rows']['budget_16'])
    print(result['cross_process_reference']['one_per_exact_stem'])
