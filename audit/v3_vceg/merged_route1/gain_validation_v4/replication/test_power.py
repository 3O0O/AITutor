"""Independent small-case tests and reconciliation of the conditional power report."""
import json
import sys
import unittest
from itertools import product
from math import comb, sqrt
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import power


class Checks(unittest.TestCase):
    def test_observed_selection(self):
        panels = list(power.counts())
        self.assertEqual([(m,w,len(t)) for m,w,t in panels],
                         [('8',1,129),('8',2,127),('70',1,48),('70',2,44)])
        for _,_,t in panels:
            self.assertTrue(np.all((t>=0)&(t<=44)))

    def test_weights(self):
        for t in range(45):
            triples, w0 = power.law(t, 1, 1)
            self.assertTrue(all(s+a+b==t and 0<=s<=12 and 0<=a<=16 and 0<=b<=16
                                for s,a,b in triples))
            self.assertEqual(sum(w0),sum(comb(16,s)*comb(32,t-s)
                                         for s in range(max(0,t-32),min(12,t)+1)))
            for u,v in power.RATIOS:
                tr, w = power.law(t,u,v)
                self.assertEqual(tr,triples)
                self.assertEqual(w,[c*u**b*v**(16-b) for c,(_,_,b) in zip(w0,tr)])
        with self.assertRaises(ValueError):
            power.law(45,1,1)

    def test_pair_p_values(self):
        # Independent two-item enumeration, including a repeated conditional law.
        for pre,post in [([12,11],[16,12]),([8,10],[14,12]),([0,0],[0,0])]:
            for cap in [12,16]:
                cases=[]
                for x,y in zip(pre,post):
                    cases.append([(j,comb(16,j)*comb(16,x+y-j)) for j in range(cap+1)
                                  if 0<=x+y-j<=16])
                weights=[(i+j,a*b) for (i,a),(j,b) in product(*cases)]
                exact=sum(a for k,a in weights if k<=sum(pre))/sum(a for k,a in weights)
                self.assertAlmostEqual(exact,power.pvalue(np.array(pre),np.array(post),cap))

    def test_cells(self):
        obj=json.loads((power.HERE/'power.json').read_text())
        n=obj['replicates_per_cell']
        self.assertEqual(n,2000)
        for m,w,t in power.counts():
            d=obj['models'][m][str(w)]
            self.assertEqual(d['selected'],len(t))
            self.assertEqual(d['by_total_0_to_44'],np.bincount(t,minlength=45).tolist())
            self.assertEqual(set(d['ratios']),{'1.0','1.25','1.5','2.0'})
            for row in d['ratios'].values():
                for method in power.METHODS:
                    r=row[method]
                    p=r['rejections']/n
                    self.assertEqual(p,r['rate'])
                    self.assertAlmostEqual(r['mc_se'],sqrt(p*(1-p)/n))
                paired = row['calibrated_minus_separate']
                a,b=paired['only_calibrated'],paired['only_separate']
                self.assertEqual(a-b,row['reuse_condition_screen']['rejections']-row['separate']['rejections'])
                self.assertAlmostEqual(paired['rate_difference'],(a-b)/n)
                self.assertAlmostEqual(paired['paired_mc_se'],sqrt((a+b-(a-b)**2/n)/((n-1)*n)))
                self.assertGreater(row['min_distance_to_cutoff'],1e-8)


if __name__=='__main__':
    unittest.main()
