"""Regression and independent finite-design checks. Only Python's standard library."""
from collections import defaultdict
from fractions import Fraction as F
import io
from itertools import combinations, product
from math import comb
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from estimate import baseline, estimates, moments, observed, read_counts, replay, HERE, DRIFT


class ProjectionTest(unittest.TestCase):
    def test_no_selection(self):
        for ns,na in [(3,7),(16,16),(16,8)]:
            for total in range(ns+na+1):
                self.assertEqual(baseline(total,ns,na,0,ns),F(total,ns+na))

    def test_forced_screen(self):
        for a in range(17):
            self.assertEqual(baseline(6+a,16,16,6,6),F(a,16))
            self.assertEqual(baseline(6+a,16,16,6,6,F(4,5)),F(a,16))

    def test_hand_computable(self):
        # One hit in A+S, S has 2 slots, A has 1, no selection.
        self.assertEqual(baseline(1,2,1,0,2,F(2)), F(1,5))
        # Two hits in A+S. S in [0,1], A has 2 slots, four ways for S=1, one for S=0.
        self.assertEqual(baseline(2,2,2,0,1), F(3,5))

    def test_exhaust_positions(self):
        # Enumerate every placement of hits into 4+3+2 labeled positions at fixed t.
        for low,high in [(0,3),(1,2),(2,4)]:
            for t in range(low,high+6):
                pairs = []
                groups = defaultdict(list)
                for subset in combinations(range(9),t):
                    s = sum(k<4 for k in subset)
                    a = sum(4<=k<7 for k in subset)
                    if low <= s <= high:
                        pairs.append((s,a,t-s-a))
                        groups[s+a].append(a)
                mean = {k:F(sum(v),3*len(v)) for k,v in groups.items()}
                obs = [(F(b,2)-F(a,3), F(b,2)-mean[s+a]) for s,a,b in pairs]
                summary = moments(t,4,3,2,low,high)
                for j,vector in zip((0,3),zip(*obs)):
                    mu=sum(vector)/len(obs)
                    self.assertEqual(summary[j],(mu,sum((x-mu)**2 for x in vector)/len(obs)))

    def test_binomial_effect(self):
        # Independent binomial counts with an actual nonzero mean change; no fixed 3-block total.
        for drift in [F(2,3),F(1),F(7,5)]:
            for u,v in [(F(1,7),F(1,3)), (F(7,8),F(3,5))]:
                ps=drift*u/(1-u+drift*u)
                for lo,hi in [(0,2),(1,4),(2,3)]:
                    def binomial(k,n,p):
                        return comb(n,k)*p**k*(1-p)**(n-k)
                    mass=m=m2=pre2=F()
                    for s,a,b in product(range(lo,hi+1),range(4),range(3)):
                        weight = binomial(s,4,ps)*binomial(a,3,u)*binomial(b,2,v)
                        values = estimates(s,a,b,4,3,2,lo,hi,drift)
                        mass+=weight
                        m+=weight*values[-1]
                        m2+=weight*values[-1]**2
                        pre2+=weight*values[0]**2
                    self.assertEqual(m/mass,v-u)
                    self.assertLess(m2,pre2)

    def test_drift_order(self):
        for k in range(5,21):
            vals = [baseline(k,16,8,5,12,d) for d in DRIFT]
            self.assertEqual(vals,sorted(vals,reverse=True))
        x=moments(22,16,16,16,0,12,F(4,5))
        self.assertGreater(x[3][0],0)
        self.assertEqual(x[0][0],x[-1][0])
        self.assertEqual(x[0][0],0)

    def test_reject_bad_counts(self):
        valid=('x',4,1,8,16,8,8,0,12)
        for candidate in [[],[valid,valid],[(' ',*valid[1:])],[('x',13,*valid[2:])],
                          [('x',4,1,9,*valid[4:])],[('x',True,*valid[2:])]]:
            with self.assertRaises(ValueError):
                observed(candidate)
        for case in [(True,1,1,0,1),(8,2,2,0,2),(3,2,2,2,1),(3,2,0,1,2)]:
            with self.assertRaises(ValueError):
                baseline(*case)
        for bad in [0,F(-1),1.2]:
            with self.assertRaises(ValueError):
                baseline(1,2,2,0,1,bad)

    def test_csv(self):
        with (HERE/'example.csv').open() as f:
            result=read_counts(f)
        self.assertEqual(result['items'],129)
        self.assertEqual(result['gain_pp']['held'],round(3200/(16*129),10))
        self.assertEqual(result['gain_pp'],replay()['Llama8_1']['observed']['gain_pp'])
        for malformed in ['a,b\n1,2','uid,screen,pre,post,n_screen,n_pre,n_post,low,high\n1,2,3,4,5,6,7,8,9,10']:
            with self.assertRaises(ValueError):
                read_counts(io.StringIO(malformed))

    def test_snapshot(self):
        z = replay()
        self.assertEqual(z,json.loads((HERE/'results.json').read_text()))
        self.assertEqual(len(z),11)
        for p in z.values():
            for v in [p['conditional']['1'], p['conditional_post_5_over_4']]:
                self.assertEqual(v['held']['mean_pp'],v['rb']['mean_pp'])
                self.assertLess(v['rb']['variance_pp2'],v['held']['variance_pp2'])
            self.assertEqual(p['conditional']['1']['rb']['mean_pp'],0)


if __name__=='__main__':
    unittest.main()
