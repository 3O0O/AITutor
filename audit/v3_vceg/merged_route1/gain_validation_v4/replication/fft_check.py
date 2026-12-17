"""Independently reproduce all six rejection counts using a 4096-point FFT.

Run with Python 3.12 and NumPy 2.3.5. No model calls or writes. Random
assignments match the archived stress test. The distribution of the aggregate
pre-test count is constructed without using decision.py or its convolutions.
"""
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
L = 4096  # Aggregate pre-test degree <= 192*16 = 3072. No wraparound.
SEED = 526031
REPS = 10000
NAMES = ('reuse_ignore_screen', 'reuse_condition_screen', 'separate')


def check(ok, why):
    if not ok:
        raise ValueError(why)


def makepgf(cut):
    """Pre-test conditional probabilities via sampling from 32 fixed marks."""
    P = np.zeros((33, L))
    for t in range(33):
        for a in range(max(0, t-16), min(t, cut)+1):
            P[t, a] = math.comb(t, a)*math.comb(32-t, 16-a)
        if not P[t].any():
            # Only t>28 for the screened law. These rows cannot be used.
            P[t, 0] = 1
        P[t] /= P[t].sum()
    Z = np.fft.rfft(P, axis=-1)
    return np.log(np.where(abs(Z) < 1e-20, 1e-20+0j, Z))


def evalcdf(x, y, mask, lp, screened=False):
    c = np.eye(33)[x+y]*mask[:, :, None]
    m = c.sum(axis=1)
    check(np.all(m.sum(1) > 0), 'Empty screen')
    check(not screened or not m[:, 29:].any(), 'Impossible screened total')
    F = np.exp(m @ lp)
    pdf = np.fft.irfft(F, axis=1)
    check(abs(pdf.sum(1)-1).max() < 1e-9, 'FFT mass')
    return pdf.cumsum(1)[np.arange(len(mask)), (x*mask).sum(1)]


def main():
    path = HERE/'marks.csv'
    frozen = HERE.parent/'external/roster/frozen.txt'
    check(hashlib.sha256(path.read_bytes()).hexdigest() ==
          '2c7a2a18d56ab02ffe67b2aa3c001c3e6524d2b9a6e4683cda1c12909912fd5c', 'Marks drift')
    check(hashlib.sha256(frozen.read_bytes()).hexdigest() ==
          '5760c7fbdf4c614241e07ce27ee535df5134933e621ffc90825302acdebf7fc9', 'Roster drift')
    rows = {str(m): {} for m in (8, 70)}
    with path.open(encoding='utf-8') as f:
        for d in csv.DictReader(f):
            rows[d['size']][d['uid']] = d['marks'].count('1')
    ids = frozen.read_text(encoding='utf-8').splitlines()
    check(len(ids) == 192 and len(ids)*16 < L, 'Unexpected dimensions')
    summary = json.loads((HERE/'decisions.json').read_bytes())
    check(summary['seed'] == SEED and summary['replicates'] == REPS, 'Protocol drift')
    reg, scr = makepgf(16), makepgf(12)
    for m in rows:
        H = np.array([rows[m][uid] for uid in ids])
        rng = np.random.default_rng([SEED, int(m)])
        blocks = []
        for _ in range(REPS//200):
            S = rng.hypergeometric(H, 100-H, 16, size=(200, 192))
            A = rng.hypergeometric(H-S, 84-H+S, 16)
            B = rng.hypergeometric(H-S-A, 68-H+S+A, 16)
            ok = S <= 12
            blocks.append(np.column_stack([evalcdf(S, B, ok, reg),
                                           evalcdf(S, B, ok, scr, screened=True),
                                           evalcdf(A, B, ok, reg)]))
        V = np.vstack(blocks)
        check(V.shape == (REPS, 3) and np.isfinite(V).all(), 'Incomplete simulation')
        obs = (V <= .05).sum(0)
        stress = summary['models'][m]['stress']
        target = [stress[key]['count'] for key in NAMES]
        gaps = abs(V-.05).min(0)
        check(np.all(obs == target), 'Rejection counts differ')
        check(np.all(V[:, 0] <= V[:, 1]+1e-11), 'Screening tail order')
        check(np.all(gaps > 1e-8), 'Decision too close to cutoff')
        print(m+'B PASS', dict(zip(NAMES, obs.tolist())), 'min distances', gaps, flush=True)


if __name__ == '__main__':
    main()
