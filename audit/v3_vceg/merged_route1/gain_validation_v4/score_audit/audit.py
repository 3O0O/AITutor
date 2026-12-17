"""Exact finite-sample audit. Stdlib only. No inference, no network."""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from fractions import Fraction as F
from functools import lru_cache
from math import comb, sqrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
INPUTS = {
    'external/public_labels.csv': '7edc6121daa45f8d8f78c40672655f1de380139040719ea5703c3826e178a877',
    'external/roster/frozen.txt': '5760c7fbdf4c614241e07ce27ee535df5134933e621ffc90825302acdebf7fc9',
    'results/official_control.json#histograms': '9060794465f403e756131445f45e0bde6d88030218c037cc9c50964f7278f953',
}
PANELS = {'Q35_math500': 500, 'Q35_aime25': 30, 'Q35_aime26': 30,
          'Q35_hmmt_feb_2025': 30, 'Q35_hmmt_feb_2026': 33,
          'Q25_aime24': 30, 'Q25_aime25': 30}
STATS = ('D', 'G', 'A', 'C', 'R', 'B')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verified(key, data=None):
    if data is None:
        data = (ROOT / key).read_bytes()
    require(hashlib.sha256(data).hexdigest() == INPUTS[key], 'Input drift at ' + key)
    return data.decode('utf-8')


def panels():
    roster = verified('external/roster/frozen.txt').splitlines()
    eligible = set(roster)
    require(len(eligible) == len(roster) == 192, 'Frozen roster')
    by_panel, seen = defaultdict(list), set()
    text = verified('external/public_labels.csv')
    for row in csv.DictReader(io.StringIO(text)):
        k, uid, z = row['panel'], row['uid'], row['correct']
        require(k in PANELS and (k, uid) not in seen and len(z) == 32 and
                set(z) <= {'0', '1'}, 'Label length, key or value')
        seen.add((k, uid))
        pair = (z[:16].count('1'), z[16:].count('1'))
        by_panel[k].append(pair)
        if k == 'Q35_math500' and uid in eligible:
            by_panel['Q35_frozen'].append(pair)
    for k, size in {'Q35_frozen': 192, **PANELS}.items():
        values = by_panel[k]
        require(len(values) == size, 'Panel size ' + k)
        yield k, 16, Counter(a + b for a, b in values), values
    # Only frozen histograms enter; no source questions or teacher measurements.
    groups = json.loads((ROOT / 'results/official_control.json').read_bytes())['cohorts']
    sizes = {'E1_gate': 473, 'paired_all': 494}
    hist = {k + '.' + m: groups[k][m]['n_by_hits_0_to_16'] for k in sizes
            for m in ('official_transfer', 'historical_transfer')}
    verified('results/official_control.json#histograms',
             json.dumps(hist, sort_keys=True, separators=(',', ':')).encode())
    for key, values in hist.items():
        require(len(values) == 17 and all(type(v) is int and v >= 0 for v in values)
                and sum(values) == sizes[key.split('.')[0]], 'Invalid histogram')
        yield key, 8, dict(enumerate(values)), None


def gain(n, a, b):
    return F(b - a, n - a if b > a else n)


def splits(n, s):
    require(n > 0 and 0 <= s <= 2*n, 'Invalid count')
    for a in range(max(0, s - n), min(n, s) + 1):
        b = s - a
        yield a, b, F(comb(n, a) * comb(n, b), comb(2*n, s))


@lru_cache(None)
def baseline(n, s):
    return sum(weight * gain(n, a, b) for a, b, weight in splits(n, s))


def scores(n, a, b):
    require(0 <= a <= n and 0 <= b <= n and n > 0, 'Out of bounds')
    g, gt = gain(n, a, b), gain(n, b, a)
    base = baseline(n, a+b)
    return dict(D=F(b-a, n), G=g, A=(g-gt)/2, C=g-base, R=(g+gt)/2, B=base)


@lru_cache(None)
def moments(n, s):
    """Under uniform balanced splitting, h is the score for log odds ratio."""
    e, e2, eh = (defaultdict(F) for _ in range(3))
    mass = F(0)
    for a, b, weight in splits(n, s):
        mass += weight
        for name, val in dict(**scores(n, a, b), h=F(b-a, 2)).items():
            e[name] += weight * val
            e2[name] += weight * val**2
            eh[name] += weight * val * F(b-a, 2)
    require(mass == 1 and all(e[k] == 0 for k in ('D', 'A', 'C', 'h')), 'Zero null mean')
    var = {k: e2[k] - v*v for k, v in e.items()}
    require(var['C'] == var['A'] + var['R'] == var['G'], 'Variance decomposition')
    require(eh['A'] == eh['C'] == eh['G'] and eh['R'] == 0, 'Local slopes')
    require(var['h'] == F(s*(2*n-s), 4*(2*n-1)), 'Hypergeometric variance')
    return dict(e), var, dict(eh)


def summarize(name, n, hist, observed):
    count = sum(hist.values())
    exp, var, cov = (defaultdict(F) for _ in range(3))
    for s, num in hist.items():
        for target, local in zip((exp, var, cov), moments(n, s)):
            for k, fraction in local.items():
                target[k] += num * fraction
    require(var['h'] > 0, 'No variation')
    relative = {k: cov[k]**2 / (var[k] * var['h']) for k in ('D', 'A', 'C')}
    require(0 < relative['C'] <= relative['A'] <= relative['D'] == 1, 'Information bounds')
    out = {
        'panel': name, 'items': count, 'n_per_side': n,
        'items_with_nonconstant_split': count - hist[0] - hist[2*n],
        'null_G_x100': float(exp['G']*100/count),
        'var_C_over_A': float(var['C']/var['A']),
    }
    for k in ('D', 'A', 'C'):
        out['null_sd_mean_' + k + '_x100'] = sqrt(float(var[k])) * 100 / count
        out['relative_squared_sensitivity_' + k] = float(relative[k])
    if observed:
        values = [scores(n, *pair) for pair in observed]
        for k in STATS:
            out['observed_' + k + '_x100'] = float(100*sum(v[k] for v in values)/count)
    return out


def unique_certificate(n):
    """Integers in the s=1..n linear equations for pre-test weights."""
    pivots = []
    for s in range(1, n+1):
        row = [comb(n, a)*comb(n, s-a)*(s-2*a) for a in range(s+1)]
        require(sum(row) == 0 and row[-1] == -s*comb(n, s) != 0, 'Nullspace certificate')
        pivots.append(row[-1])
    return {'n': n, 'rank': n, 'free_dimensions': 1, 'nonzero_diagonal': pivots}


def enumerate_grid(n):
    base = [baseline(n, s) for s in range(2*n+1)]
    bad_step, ties, wrong = [], [], []
    for a in range(n+1):
        previous = None
        for b in range(n+1):
            val = gain(n, a, b) - base[a+b]
            if a == b and val:
                ties.append(a)
            if b > a and val <= 0:
                wrong.append([a, b])
            if previous is not None and val < previous:
                bad_step.append([a, b-1])
            previous = val
    return {'n': n, 'tie_nonzero_a': ties, 'positive_raw_but_C_nonpositive_ab': wrong,
            'adjacent_C_drop_ab_before_increase': bad_step, 'total_adjacent': n*(n+1)}


def examples():
    cases = [(16, 8, 8), (16, 16, 14), (16, 16, 15),
             (46, 32, 33), (64, 34, 35), (16, 12, 16), (16, 5, 0)]
    vals = [scores(*row) for row in cases]
    notes = [{'n': n, 'a': a, 'b': b, 'exact_unscaled': {k: str(v) for k, v in row.items()},
              'x100': {k: float(100*v) for k, v in row.items()}}
             for (n, a, b), row in zip(cases, vals)]
    return {'individual': notes,
            'last_two_mean_x100': {k: float(50*(vals[-1][k]+vals[-2][k])) for k in STATS}}


def generate():
    rows = [summarize(*data) for data in panels()]
    grid = [enumerate_grid(n) for n in range(1, 65)]
    result = {
        'scope': 'Retrospective conditional calculations. No teacher comparison or new draws.',
        'hashes': INPUTS,
        'assumptions': 'Independent uniform within-item divisions conditional on observed hit totals. '
                       'Sensitivity is relative to raw D for a common infinitesimal log odds ratio.',
        'cohorts': rows, 'examples': examples(), 'uniqueness_16': unique_certificate(16),
        'first_n_with_C_direction_failure_up_to_64':
            next(r['n'] for r in grid if r['positive_raw_but_C_nonpositive_ab']),
        'C_grids': [r for r in grid if r['n'] in (4, 8, 16, 32, 46, 64)]
    }
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({k: format(v, '.10f') if isinstance(v, float) else v
                         for k, v in row.items()})
    return {'audit.json': json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)+'\n',
            'panels.csv': stream.getvalue()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='replace derived results only')
    opts = parser.parse_args()
    for file, text in generate().items():
        path = HERE / file
        if opts.write:
            path.write_bytes(text.encode('utf-8'))
        require(path.read_bytes() == text.encode('utf-8'), 'Recalculation differs: ' + file)
        print('PASS', file)


if __name__ == '__main__':
    main()
