"""Regression, exact enumeration, and boundary checks for the dual gate."""
import itertools
import json
import math
import sys
import unittest
from fractions import Fraction as F
from pathlib import Path

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stress as s


class StressChecks(unittest.TestCase):
    def test_gate_via_all_five_count_combinations(self):
        for u in range(9):
            for a in range(5):
                lo, hi = s.bounds(u, a)
                for x in range(5):
                    self.assertEqual(lo <= x <= hi, (x+a) <= 6 and abs(x+a-u) <= 3)

    def test_toy_forced_gain(self):
        # Five identical marginal situations on distinct items. The ceiling
        # forces 3 -> 4 because 4 -> 3 would have failed the gate.
        vectors = [np.full(5, v) for v in (4, 6, 3, 4, 4)]
        observed, cases = s.evaluate(*vectors)
        self.assertEqual(observed, (5, 5, 0))
        self.assertEqual([s.integer_tail(g, k) for g, k in cases], [F(1, 32), F(1), F(1)])
        self.assertEqual([s.tails(4, g, k)[0] for g, k in cases], [1/32, 1., 1.])

    def test_joint_conditional_type_one_by_enumeration(self):
        # Enumerate ALL placements for totals 2,3,7. Enforce a lower bound,
        # upper bound, and untruncated support on three different items.
        keys = [(2, 1, 4), (3, 0, 2), (7, 0, 4)]
        lengths = []
        samples = []
        for h, lo, hi in keys:
            values = [sum(j < 4 for j in chosen) for chosen in itertools.combinations(range(8), h)]
            samples.append([x for x in values if lo <= x <= hi])
        counts = [sum(row) for row in itertools.product(*samples)]
        g = {key: 1 for key in keys}
        cumulative = 0
        for obs in sorted(set(counts)):
            cumulative += counts.count(obs)
            ref = F(cumulative, len(counts))
            self.assertEqual(s.integer_tail(g, obs), ref)
            self.assertAlmostEqual(s.tails(4, g, obs)[0], float(ref), places=13)
            if ref <= F(1, 20):
                lengths.append(counts.count(obs))
        self.assertLessEqual(F(sum(lengths), len(counts)), F(1, 20))

    def test_all_single_item_tails(self):
        for h in range(9):
            for lo in range(5):
                for hi in range(lo, 5):
                    for k in range(max(lo, h-4), min(hi, h)+1):
                        g = {(h, lo, hi): 1}
                        self.assertAlmostEqual(float(s.integer_tail(g, k)), s.tails(4, g, k)[0], places=13)

    def test_support_and_common_sample_on_panels(self):
        for j, st in enumerate(s.panels().values(), 1):
            self.assertEqual(st.shape, (494, 2))
            u, v, x, y, z = s.generate(np.random.default_rng([s.SEED, j]), st, 2)
            self.assertTrue(np.all(v+y+z == st[:, 1]))
            self.assertTrue(np.all((0 <= v-x) & (v-x <= 4)))
            for record in zip(u, v, x, y, z):
                observed, groups = s.evaluate(*record)
                for g, pre in groups:
                    self.assertEqual(sum(g.values()), observed[0])
                    self.assertAlmostEqual(s.tails(4, g, pre)[0], float(s.integer_tail(g, pre)), places=12)
                self.assertEqual(groups[0][1], groups[1][1])
                self.assertEqual(groups[0][1]+observed[1], groups[2][1]+observed[2])

    def test_output_mc_summary(self):
        obj = json.loads(s.OUTPUT.read_bytes())
        for panel in obj["panels"].values():
            h = panel["rejection"]
            for k in h.values():
                self.assertEqual(k["count"]/s.R, k["rate"])
                self.assertAlmostEqual(math.sqrt(k["rate"]*(1-k["rate"])/s.R), k["mc_se"], places=8)
            for label in s.METHODS[1:]:
                paired = panel["paired"]["naive_minus_"+label]
                self.assertEqual(h[s.METHODS[0]]["count"]-h[label]["count"],
                                 paired["naive_only"]-paired["other_only"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
