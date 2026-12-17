"""Independent arithmetic checks and invariants for the fixed-count audit."""
import importlib.util
import itertools
import json
import unittest
from fractions import Fraction as F
from math import comb
from pathlib import Path

P = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('score_audit', P/'audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class AuditTests(unittest.TestCase):
    def test_explicit_splits(self):
        # Enumerate the member positions directly, not via the hit-count law.
        for n in range(1, 6):
            for s in range(2*n+1):
                gs = []
                for left in itertools.combinations(range(2*n), n):
                    x = F(sum(j < s for j in left), n)
                    y = F(s, n) - x
                    gs.append(y-x if y <= x else (y-x)/(1-x))
                B = sum(gs)/len(gs)
                self.assertEqual(B, audit.baseline(n, s))
                _, var, _ = audit.moments(n, s)
                self.assertEqual(sum((v-B)**2 for v in gs) / len(gs), var['C'])

    def test_tilting_conditional_sign(self):
        for n in (2, 8, 16):
            for s in range(1, 2*n):
                for odds in (F(1, 3), F(1), F(3)):
                    denom = sum(w * odds**b for a,b,w in audit.splits(n,s))
                    for name in ('D', 'C', 'A'):
                        mu = sum(w * odds**b * audit.scores(n,a,b)[name]
                                 for a,b,w in audit.splits(n,s)) / denom
                        self.assertEqual((mu > 0) - (mu < 0),
                                         (odds > 1) - (odds < 1))

    def test_grid_16(self):
        grid = audit.enumerate_grid(16)
        self.assertEqual(grid['tie_nonzero_a'], list(range(2,16)))
        self.assertEqual(grid['positive_raw_but_C_nonpositive_ab'], [])
        self.assertEqual(grid['adjacent_C_drop_ab_before_increase'],
                         [[15,13], [16,12], [16,14]])
        self.assertEqual(audit.baseline(16,30), F(105,496))
        self.assertEqual(audit.baseline(16,31), F(15,32))
        self.assertLess(audit.scores(46,32,33)['C'], 0)

    def test_raw_and_A(self):
        for n in (1, 4, 8, 16, 32):
            for a in range(n+1):
                vals = [audit.scores(n,a,b) for b in range(n+1)]
                for b, v in enumerate(vals):
                    z = audit.scores(n,b,a)
                    self.assertEqual(v['A'], -z['A'])
                    self.assertEqual(v['G'], v['A']+v['R'])
                    self.assertEqual(v['C'], v['A']+v['R']-v['B'])
                    self.assertEqual(v['A'] == 0, a == b)
                    self.assertEqual(v['A'] > 0, b > a)
                    if b:
                        self.assertGreater(v['A'], vals[b-1]['A'])
        means = audit.examples()['last_two_mean_x100']
        self.assertEqual(means['D'], -3.125)
        self.assertEqual(means['A'], 15.625)
        self.assertGreater(means['C'], 0)

    def test_uniqueness_and_regrouping(self):
        for n in (4, 8, 16, 32):
            pivots = audit.unique_certificate(n)['nonzero_diagonal']
            self.assertEqual(len(pivots), n)
            self.assertTrue(all(t < 0 for t in pivots))
            for a in range(n+1):
                for r,t in itertools.product(range(n//2+1), repeat=2):
                    x = F(a,n)
                    self.assertEqual((F(2*r,n)-x + F(2*t,n)-x)/2,
                                     audit.scores(n,a,r+t)['D'])
        # Fixed pre-test 1/2, post-test either a tie or equal-weight 0 and 1.
        # A loses post-test regrouping invariance despite exact sign symmetry.
        self.assertEqual(audit.scores(16,8,8)['A'], 0)
        self.assertEqual((audit.scores(8,4,0)['A']+audit.scores(8,4,8)['A'])/2, F(1,8))

    def test_preweight_bias(self):
        for n in (4, 8):
            for p in (F(1, 10), F(1, 2), F(9, 10)):
                mass = [comb(n,i)*p**i*(1-p)**(n-i) for i in range(n+1)]
                w = [1/(F(9,8)-F(i,n)) for i in range(n+1)]
                null = sum(mass[i]*w[i]*(p-F(i,n)) for i in range(n+1))
                self.assertLess(null, 0)
                self.assertEqual(null, -sum(mass[i]*mass[j]*(w[i]-w[j])*(i-j)
                    for i,j in itertools.product(range(n+1),repeat=2))/(2*n))

    def test_cohort_results(self):
        results = {k:audit.summarize(k,n,hist,pairs)
                   for k,n,hist,pairs in audit.panels()}
        self.assertEqual(len(results), 12)
        frozen = results['Q35_frozen']
        self.assertAlmostEqual(frozen['observed_D_x100'], -1000/3072, places=10)
        self.assertAlmostEqual(frozen['observed_G_x100'], 4.657118, places=6)
        self.assertAlmostEqual(frozen['relative_squared_sensitivity_A'], .657252, places=6)
        self.assertAlmostEqual(frozen['relative_squared_sensitivity_C'], .614631, places=6)
        for key,r in results.items():
            self.assertGreaterEqual(r['var_C_over_A'], 1)
            if key.startswith('Q'):
                self.assertAlmostEqual(r['observed_G_x100']-r['null_G_x100'],
                                       r['observed_C_x100'])
            else:
                self.assertNotIn('observed_G_x100',r)
                group, source = key.split('.')
                expected = json.loads((P.parent/'results/official_control.json').read_bytes())
                self.assertAlmostEqual(expected['cohorts'][group][source]['mean'],
                                       r['null_G_x100'], places=10)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            audit.verified('external/public_labels.csv', b'bad')
        with self.assertRaises(ValueError):
            audit.scores(8, -1, 1)
        with self.assertRaises(ValueError):
            audit.summarize('constant', 8, {0: 3, 16: 1}, None)


if __name__ == '__main__':
    unittest.main()
