"""Offline checks of exact three-block tests and the four archived panels."""
import csv
from fractions import Fraction
from itertools import product
import json
from math import comb
from pathlib import Path
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import joint
import power


def independent_law(totals, ratio):
    """Tilt the item triples first, then convolve normalized probabilities."""
    law = np.ones(1)
    for t in totals:
        triples, weights = power.law(t, *ratio)
        pmf = np.zeros(17)
        for (_, _, b), weight in zip(triples, weights):
            pmf[b] += weight / sum(weights)
        law = np.convolve(law, pmf)
    return law / law.sum()


class JointChecks(unittest.TestCase):
    def test_labeled_exhaustion(self):
        # All binary assignments, with each of three slots expanded to n trials.
        for n in range(1, 5):
            for cap in range(n+1):
                freq = [[0]*(n+1) for _ in range(2*n+cap+1)]
                for x in product((0,1), repeat=3*n):
                    if sum(x[:n]) <= cap:
                        freq[sum(x)][sum(x[2*n:])] += 1
                for t, row in enumerate(freq):
                    self.assertEqual(joint.weights(t,n,cap),tuple(row))
        # Two rows: compare directly to all possible pairs of labeled assignments.
        cases = [x for x in product((0,1), repeat=6) if sum(x[:2])<=1]
        for t,u in product(range(6),repeat=2):
            hist = [0]*5
            for x in cases:
                if sum(x)==t:
                    for y in cases:
                        if sum(y)==u:
                            hist[sum(x[4:])+sum(y[4:])] += 1
            self.assertEqual(joint.convolve([t,u],2,1),hist)

    def test_unscreened_and_fixed_zero(self):
        for n in (1,3,16,64):
            # Without screening the other two blocks are one group of 2n.
            # With cap zero they reduce to one group of n.
            for cap in (0,n):
                others = n+cap
                for t in range(n+others+1):
                    expected = tuple(comb(n,k)*comb(others,t-k)
                                     if 0<=t-k<=others else 0 for k in range(n+1))
                    self.assertEqual(joint.weights(t,n,cap),expected)
                    self.assertEqual(sum(expected),comb(n+others,t))

    def test_degenerate_and_exact_cutoff(self):
        for r in [(0,0,0),(12,16,16)]:
            result=joint.analyze([('fixed',*r)])
            self.assertEqual(result['p_growth'],1)
            self.assertIsNone(result['critical_post_hits'])
            self.assertFalse(result['reject_at_005'])
            self.assertEqual(set(result['rates'].values()),{0.})
        self.assertEqual(joint.cutoff([19,1]),1)  # 1/20 exactly rejects.
        self.assertEqual(joint.cutoff([18,1]),2)
        self.assertEqual(joint.cutoff([0,19,1,0]),2)
        almost=joint.analyze([('first',0,0,16),('second',0,0,16)])
        self.assertTrue(almost['reject_at_005'])

    def test_tilt_all_critical_counts(self):
        coeffs = [0,11,127,309,57,3,0]
        for u,v in [(1,1),(1,2),(5,4),(3,2),(2,1),(8,4)]:
            scaled = [c*Fraction(u,v)**i for i,c in enumerate(coeffs)]
            for k in range(len(coeffs)+1):
                self.assertEqual(joint.rate(coeffs,k,u,v),float(sum(scaled[k:])/sum(scaled)))

    def test_invalid_inputs(self):
        for rows in [[],[(' ',2,3,4)],[('a',1,1,2),('a',2,1,3)],
                     [('a',13,0,0)],[('a',-1,1,1)],[('a',3,17,2)],
                     [('a',2,3,-1)],[('a',2,3,17)],[('a',2.,3,4)],[('a',True,1,1)]]:
            with self.assertRaises(ValueError):
                joint.analyze(rows)
        joint.weights(1,16,12)
        for args in [(-1,16,12),(45,16,12),(1,16,17),(0,0,0),
                     (1,65,0),(1,16,-1),(True,16,12),(1.,16,12)]:
            with self.assertRaises(ValueError):
                joint.weights(*args)
        with self.assertRaises(ValueError):
            joint.cutoff([0,0])
        for args in [(-1,1,1),(4,1,1),(2,0,1),(2,1,0)]:
            with self.assertRaises(ValueError):
                joint.rate([1,2,1],*args)

    def test_archive_by_triple_enumeration(self):
        saved=json.loads((HERE/'joint.json').read_text())
        self.assertEqual(joint.archive(),saved)
        roster=set((HERE.parent/'external/roster/frozen.txt').read_text().splitlines())
        with (HERE/'marks.csv').open() as f:
            raw=[r for r in csv.DictReader(f) if r['uid'] in roster]
        self.assertEqual(len(raw),384)
        for m,w,size in [('8',1,129),('8',2,127),('70',1,48),('70',2,44)]:
            d=saved[m][str(w)]
            start=(w-1)*48
            rows=[r['marks'][start:start+48] for r in raw if r['size']==m]
            kept=[x for x in rows if x[:16].count('1')<=12]
            self.assertEqual(len(kept),size)
            self.assertEqual(d['items'],size)
            a=sum(x[16:32].count('1') for x in kept)
            b=sum(x[32:].count('1') for x in kept)
            self.assertEqual(d['post_hits'],b)
            self.assertAlmostEqual(d['separate_raw_pp'],100*(b-a)/(16*size))
            totals=[x.count('1') for x in kept]
            null=independent_law(totals,(1,1))
            tails=np.cumsum(null[::-1])[::-1]
            critical=int(np.flatnonzero(tails<=.05)[0])
            self.assertEqual(d['critical_post_hits'],critical)
            self.assertAlmostEqual(d['p_growth'],tails[b],places=12)
            self.assertEqual(d['reject_at_005'],bool(tails[b]<=.05))
            self.assertEqual(set(d['rates']),{'1.0','1.25','1.5','2.0'})
            self.assertLessEqual(d['rates']['1.0'],.05)
            prev=0
            for u,v in [(1,1),(5,4),(3,2),(2,1)]:
                pmf=independent_law(totals,(u,v))
                actual=d['rates'][str(u/v)]
                self.assertAlmostEqual(actual,pmf[critical:].sum(),places=12)
                self.assertGreaterEqual(actual,prev)
                prev=actual


if __name__=='__main__':
    unittest.main()
