import itertools
import math
import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from extract import project, KEYS
from discover import (mean_gain, sample, policy_means, values, candidates, names, verify_pins)
from validate import selected, decision

class Tests(unittest.TestCase):
    def test_all_small_pair_choices(self):
        for y in itertools.product([0,1],repeat=4):
            for s in itertools.product([0.,.5,1.],repeat=4):
                expected = sum(2*y[i] if s[i]>s[j] else 2*y[j] if s[i]<s[j] else y[i]+y[j]
                               for i,j in itertools.combinations(range(4),2))
                self.assertEqual(project(y,s),expected)

    def test_malformed(self):
        for y,score in [([1],[0]),([1,0],[1,float('nan')]),([1,0],[1]),
                        ([1,2],[1,0]),([1,0,0],[1,0,np.inf])]:
            with self.assertRaises(ValueError):
                project(y,score)

    def test_flat_or_perfect(self):
        for k in range(101):
            y = np.array([1]*k+[0]*(100-k))
            self.assertEqual(project(y,np.zeros(100)),k*99)
            self.assertEqual(project(y,y),9900-(100-k)*(99-k))
            self.assertEqual(project(y,-y),k*(k-1))

    def test_mean_gain(self):
        for n in [1,4,16,32]:
            for p,q in [(0,0),(0,1),(.37,.61),(1,.12),(.5,.5),(.94,.96),(1,1)]:
                ref = sum(math.comb(n,a)*p**a*(1-p)**(n-a)*math.comb(n,b)*q**b*(1-q)**(n-b)
                          *(b-a)/(n-a if b>a else n)
                          for a,b in itertools.product(range(n+1),repeat=2))
                self.assertAlmostEqual(mean_gain(np.array([p]),np.array([[q]]),n)[0,0],ref,places=13)
        self.assertEqual(mean_gain(np.array([1]),np.array([[1]]),None)[0,0],0)

    def test_candidate_order(self):
        d = sample('8')
        z = policy_means(d)
        for family in ['fixed','by_level']:
            _,(_,dx,dg,i,j) = candidates(z,family)
            v = values(selected(d,names(i),names(j))).mean(axis=0)
            self.assertAlmostEqual(dx,v[0,0]-v[1,0],places=10)
            self.assertAlmostEqual(dg,v[1,1]-v[0,1],places=10)
            self.assertEqual(family=='fixed',len(set(names(i)))==len(set(names(j)))==1)

    def test_decision(self):
        ci = np.array([[.01,2],[.01,2]])
        for dev,dx,dg,lower,passed in [(True,.25,.25,.01,True),(False,1,1,.01,False),
                       (True,.249,1,.01,False),(True,1,-1,.01,False),(True,1,1,0,False)]:
            ci[0,0] = lower
            self.assertEqual(decision(dev,np.array([dx,dg]),ci)['substantive_replication'],passed)

if __name__=='__main__':
    unittest.main()
