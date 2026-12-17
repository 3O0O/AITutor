"""Conditional 8+8 negative control from released prior counts. No model calls.

Run from any directory with Python 3.12 and NumPy 2.3.5. The input JSONL
comes from decode_edu.py. All filters are computed on the official prior
fields, never on the historical Qwen results or on llama8b_solve_rate.
"""
import csv
import hashlib
import json
import statistics
from collections import defaultdict
from fractions import Fraction as F
from math import comb
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'external/inputs/eduardo.jsonl'
HIST = ROOT / 'archive/input/counts.csv'
HASH_DATA = 'c5de72f7f69ded12d904193ba57ff0dfb03f7da3cb5b4b111c9e61e1da68b118'
HASH_HIST = 'e66ccebdf49e8508878f414f87fa811776ddc911c1cb83e265d50ad43cef154c'
SEED, N_BOOT = 20261216, 20000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact(h):
    """Condition on h successes. Allocate h success positions among two eights."""
    pos = neg = raw = mass = F(0)
    for k in range(max(0, h-8), min(h, 8)+1):
        prob = F(comb(8, k) * comb(8, h-k), comb(16, h))
        pre, post = F(k, 8), F(h-k, 8)
        delta = post - pre
        raw += prob * delta
        mass += prob
        if delta > 0:
            pos += prob * delta / (1-pre)
        else:
            neg += prob * delta
    require(mass == 1 and raw == 0, 'Invalid split distribution')
    return 100*(pos+neg), 100*raw, 100*pos, 100*neg


BY_HIT = [exact(h) for h in range(17)]


def expected_score(hits):
    return [BY_HIT[h][0] for h in hits]


def describe(values, key):
    """Bootstrap items after integrating out split assignment analytically."""
    n = len(values)
    estimate = sum(values, F(0)) / n
    x = np.asarray(values, dtype=np.float64)
    rng = np.random.default_rng([SEED, int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], 'big')])
    sim = np.empty(N_BOOT)
    for j in range(0, N_BOOT, 500):
        ids = rng.integers(0, n, size=(min(500, N_BOOT-j), n))
        sim[j:j+len(ids)] = np.mean(x[ids], axis=1)
    return {'n': n, 'mean': float(estimate), 'exact_mean': str(estimate),
            'item_percentile95': np.quantile(sim, [.025, .975], method='linear').tolist()}


def summarize(hits, key):
    parts = [BY_HIT[h] for h in hits]
    return dict(describe(expected_score(hits), key),
                pooled_accuracy=float(F(sum(hits), 16*len(hits))),
                expected_raw_pp=float(sum(v[1] for v in parts)/len(parts)),
                expected_raw_item_percentile95=[0, 0],
                expected_positive_term=float(sum(v[2] for v in parts)/len(parts)),
                expected_negative_term=float(sum(v[3] for v in parts)/len(parts)),
                positive_expected_items=sum(v[0] > 0 for v in parts),
                n_by_hits_0_to_16=[hits.count(h) for h in range(17)])


def duplicate_ids(rows, name):
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        if row[name] is not None:
            groups[row[name]].append(i)
    return [g for g in groups.values() if len(g) > 1]


def main():
    require(hashlib.sha256(DATA.read_bytes()).hexdigest() == HASH_DATA, 'Unexpected EDUARDO export')
    require(hashlib.sha256(HIST.read_bytes()).hexdigest() == HASH_HIST, 'Unexpected Qwen counts')
    rows = [json.loads(s) for s in DATA.read_bytes().splitlines()]
    src, tgt = {}, {}
    for i, r in enumerate(rows):
        require(r['problem'] and r['answer'] and r['pre_solve_rate_n_scored'] == 16, 'Incomplete source')
        for dest, rate in [(src, r['pre_solve_rate']), (tgt, r['pre_solve_rate_transfer_problem'])]:
            if dest is tgt:
                if r['transfer_problem'] is None:
                    require(rate is None and r['transfer_answer'] is None and
                            r['pre_solve_rate_transfer_n_scored'] == 0, 'Bad missing transfer')
                    continue
                require(r['transfer_answer'] and r['pre_solve_rate_transfer_n_scored'] == 16,
                        'Incomplete transfer')
            h = 16*rate
            require(h == int(h) and 0 <= h <= 16, 'Invalid prior hit count')
            dest[i] = int(h)
    require(len(src) == 500 and len(tgt) == 494, 'Unexpected row counts')
    with HIST.open(newline='', encoding='utf-8-sig') as f:
        hist = list(csv.DictReader(f))
    qsrc = {int(r['id']): int(r['cold_same']) for r in hist}
    qtgt = {int(r['id']): int(r['cold_transfer']) for r in hist}
    require(len(hist) == len(qsrc) and qsrc.keys() == tgt.keys() == qtgt.keys(), 'Row IDs differ')
    require(all(0 <= h <= 16 for d in [qsrc, qtgt] for h in d.values()), 'Invalid historical count')

    dups = duplicate_ids(rows, 'problem')
    later = {i for group in dups for i in group[1:]}
    high = {i for i in tgt if tgt[i] > 12}
    gap = {i for i in tgt if abs(tgt[i]-src[i]) > 6}
    gate = set(tgt) - high - gap
    # Appendix E.2 and Table 5 are separate from the E.1 generation gate.
    literal = {i for i in tgt if 0 < min(src[i], tgt[i]) and max(src[i], tgt[i]) <= 14}
    both_zero = {i for i in tgt if src[i] == tgt[i] == 0}
    both_high = {i for i in tgt if min(src[i], tgt[i]) >= 15}
    candidate = set(tgt) - both_zero - both_high
    cohorts = {'paired_all': set(tgt), 'E1_gate': gate, 'E1_fails': high | gap,
               'E2_literal': literal, 'E1_and_E2_literal': gate & literal,
               'table5_candidate': candidate, 'paired_first_exact_source_only': set(tgt)-later}
    out = {
        'scope': 'Post hoc conditional randomization of published no-tutoring counts. No new draws.',
        'estimand': 'Each item has 16 prior outcomes. Uniformly label 8 pre and 8 post. Average Eq. (4) in that one direction over all 12870 assignments. Raw difference is exactly zero in expectation for each item.',
        'units': 'Eq. (4) times 100, raw difference in percentage points. Accuracy and table summaries use 0-1.',
        'interpretation': 'The magnitude reflects the hit-count distribution. This is neither an independent 16+16 retest nor a measured tutoring effect. Historical model contrasts are descriptive. Shared items, filtering on priors, prompts, grading and sampling can all matter.',
        'inputs': {'paper': 'https://arxiv.org/pdf/2610.06446', 'reference': 'Eq. (4), Appendix E.1 and E.2, Table 5',
                   'dataset': 'https://huggingface.co/datasets/dmacjam/eduardoRL-transfer-dataset/blob/5d7529f06359f31b692c92634f5cc11c8b7953af/data/test-00000-of-00001.parquet',
                   'official_model_as_reported': 'Frozen Llama-3.1-8B-Instruct',
                   'official_fields': ['pre_solve_rate', 'pre_solve_rate_transfer_problem'],
                   'ordered_jsonl_sha256': HASH_DATA, 'historical_counts_sha256': HASH_HIST,
                   'historical_model': 'Qwen2.5-7B-Instruct', 'historical_fields': ['cold_same', 'cold_transfer']},
        'uncertainty': {'resamples': N_BOOT, 'base_seed': SEED, 'numpy': np.__version__,
                        'method': 'Percentile 95% over resampled item rows after exact integration. Paired contrasts resample within-row differences. No extra draws, split noise, multiplicity adjustment or dependence correction. Illustrative only if rows are dependent or selected.'},
        'audit': {'source_n16': len(src), 'transfer_n16': len(tgt), 'missing_transfer_zero_based': sorted(src.keys()-tgt.keys()),
                  'exact_duplicate_source_groups': dups, 'exact_duplicate_transfer_groups': duplicate_ids(rows, 'transfer_problem'),
                  'matched_historical_ids': len(hist), 'missing_handling': 'Source retained, no transfer imputation.'},
        'E1': {'definition': 'transfer <= 0.75 and absolute gap <= 0.375',
               'pass': len(gate), 'above_ceiling': len(high), 'above_gap': len(gap), 'both': len(high & gap),
               'fail_zero_based': sorted(high | gap),
               'note': 'Some released pairs fail this screen. Generation and release versions cannot be reconstructed from counts.'},
        'E2': {'reported_n': 433, 'literal_both_rates_in_0_exclusive_to_0.9_inclusive': len(literal),
               'candidate_exclude_both_zero_or_both_above_0.9': len(candidate),
               'both_zero': len(both_zero), 'both_above_0.9': len(both_high),
               'note': 'Candidate filter found after reading Table 5. Matching several published summaries does not establish which implementation was used. Its source maximum is 0.9375, Table 5 displays 1.'},
        'exact_by_hits_0_to_16': [str(t[0]) for t in BY_HIT],
        'official_source_all': summarize(list(src.values()), 'source_all'),
        'official_source_first_exact_only': summarize([h for i,h in src.items() if i not in later], 'source_first'),
        'cohorts': {},
        'sensitivity_by_prior_hits': {}
    }
    for cohort, members in cohorts.items():
        ids = sorted(members)
        a, b, c, d = [[pool[i] for i in ids] for pool in [src, tgt, qsrc, qtgt]]
        group = {'n': len(ids)}
        for name, values in [('official_source', a), ('official_transfer', b),
                             ('historical_source', c), ('historical_transfer', d)]:
            group[name] = summarize(values, cohort+'/'+name)
        for name, x, y in [('official_transfer_minus_source', b, a),
                           ('historical_minus_official_transfer', d, b)]:
            group[name] = describe([v-w for v,w in zip(expected_score(x), expected_score(y))], cohort+'/'+name)
        group['official_rates'] = {'pearson': statistics.correlation(a, b)}
        for name, data in [('source', a), ('transfer', b)]:
            group['official_rates'][name] = {f.__name__: f(data)/16 for f in
                                             (statistics.mean, statistics.median, statistics.pstdev, min, max)}
        out['cohorts'][cohort] = group
    for name, pool in [('official_source_all', src), ('official_transfer_all', tgt)]:
        bands = {}
        for lo, hi in [(0, 1), (2, 4), (5, 8), (9, 12), (13, 15), (16, 16)]:
            hits = [h for h in pool.values() if lo <= h <= hi]
            label = f'{lo}-{hi}'
            bands[label] = describe(expected_score(hits), name+'/'+label)
            bands[label]['contribution_to_all_points'] = float(sum(expected_score(hits))/len(pool))
        out['sensitivity_by_prior_hits'][name] = bands
    path = ROOT/'results/official_control.json'
    path.write_text(json.dumps(out, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print('official_source_all', out['official_source_all']['mean'], out['official_source_all']['item_percentile95'])
    for cohort, g in out['cohorts'].items():
        print(cohort, g['n'], *(round(g[k]['mean'], 5) for k in ['official_source', 'official_transfer', 'historical_source', 'historical_transfer']), g['official_transfer']['item_percentile95'])


if __name__ == '__main__':
    main()
