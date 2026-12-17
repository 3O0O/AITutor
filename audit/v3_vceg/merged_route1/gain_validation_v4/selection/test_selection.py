"""Enumeration tests. No model, credentials, or network required."""
import json
import sys
import unittest
from collections import Counter, defaultdict
from fractions import Fraction as F
from itertools import combinations
from math import comb
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze as a


def score(x, y, m):
    # Independent rate-based implementation.
    pre, post = F(x, m), F(y, m)
    return 100*((post-pre)/(1-pre) if pre < post else post-pre)


def pooled(h, m):
    values = []
    for hits in combinations(range(2*m), h):
        x = sum(i < m for i in hits)
        values.append(score(x, h-x, m))
    return sum(values) / len(values)


def patterns(h):
    counter = Counter()
    for hits in combinations(range(16), h):
        blocks = [0] * 4
        for i in hits:
            blocks[i//4] += 1
        counter[tuple(blocks)] += 1
    return counter


class ScreenTests(unittest.TestCase):
    def test_cutoffs(self):
        for s in range(9):
            for t in range(9):
                self.assertEqual(a.accept(s, 8, t, 8, "both"), t <= 6 and abs(s-t) <= 3)
        self.assertTrue(a.accept(6, 16, 6, 8, "both"))
        self.assertFalse(a.accept(5, 16, 6, 8, "both"))
        self.assertFalse(a.accept(12, 16, 7, 8, "both"))

    def test_ordinary_null(self):
        for m in (2, 4, 8):
            for h in range(2*m+1):
                self.assertEqual(a.baseline(h, m), pooled(h, m))

    def test_forced_directions(self):
        self.assertEqual(a.conditional_null(3, 3, 7), (25, 100, 1, 2))
        self.assertEqual(a.baseline(7, 4), F(75, 2))
        self.assertEqual(a.conditional_null(8, 3, 2), (-50, -50, 1, 3))
        with self.assertRaises(ValueError):
            a.conditional_null(0, 4, 8)

    def test_exhaustive_eight_slots(self):
        # For every feasible screen and every scored total, enumerate positions
        # without calling the analytical code's urn or screen helper.
        for u in range(9):
            for extra in range(5):
                for h in range(9):
                    xlist = [sum(i < 4 for i in pos) for pos in combinations(range(8), h)]
                    passed = [x for x in xlist if x+extra <= 6 and abs(x+extra-u) <= 3]
                    if not passed:
                        with self.assertRaises(ValueError):
                            a.conditional_null(u, extra, h)
                        continue
                    raw = F(sum(25*(h-2*x) for x in passed), len(passed))
                    total = sum(score(x, h-x, 4) for x in passed)/len(passed)
                    self.assertEqual(a.conditional_null(u, extra, h),
                                     (raw, total, len(set(passed)), len(set(xlist))))

    def test_direct_sixteen_positions(self):
        # x,extra,y,z in fixed slots of a uniformly permuted binary string.
        null = [pooled(h, 4) for h in range(9)]
        for s, t in [(8, 8), (5, 12), (14, 4), (6, 14), (16, 0), (8, 16)]:
            source = Counter()
            for hits in combinations(range(16), s):
                source[sum(i < 8 for i in hits)] += 1
            transfer = patterns(t)
            sums = [F(0)] * 8
            conditional = defaultdict(lambda: [F(0), F(0)])
            for u, nu in source.items():
                for (x, extra, y, z), nt in transfer.items():
                    if x+extra > 6 or abs(u-x-extra) > 3:
                        continue
                    r, h = score(x, y, 4), score(z, y, 4)
                    w = F(nt*nu, comb(16, s)*comb(16, t))
                    for j, val in enumerate((1, 25*(y-x), 25*(y-z), r, h, r-h,
                                             r-null[x+y], h-null[z+y])):
                        sums[j] += w*val
                    raw0, gain0, *_ = a.conditional_null(u, extra, x+y)
                    conditional[u, extra, x+y][0] += w*(25*(y-x)-raw0)
                    conditional[u, extra, x+y][1] += w*(r-gain0)
            self.assertEqual(tuple(sums), a.item(s, t))
            self.assertTrue(all(d == [0, 0] for d in conditional.values()))

    def test_all_possible_counts(self):
        for s in range(17):
            for t in range(17):
                for mode in a.MODES:
                    self.assertEqual(a.item(s, t, mode)[2], 0)
                    self.assertEqual(a.selective_item(s, t, mode)[4:6], (0, 0))

    def test_distinct_weighting(self):
        mix = [a.item(2, 4), a.item(10, 14), a.item(15, 16)]
        d = a.merge(mix)
        self.assertEqual(d["any_accept_n"], 2)
        self.assertNotEqual(d["pooled"]["reuse_raw_pp"], d["equal_item"]["reuse_raw_pp"])

    def test_overlap_and_reference(self):
        data, labels = a.source_tables()
        self.assertEqual(len(set(labels.values())), 493)
        rows = json.loads((HERE/"two_gates.json").read_text())
        self.assertEqual(rows["gate_intersection"],
                         {"both": 254, "Llama_only": 219, "Qwen_only": 4, "neither": 17})
        old = json.loads((a.ROOT/"results/official_control.json").read_text())["cohorts"]["E1_gate"]
        for target, label in (("Llama", "official_transfer"), ("Qwen", "historical_transfer")):
            cross = rows["fixed_full_gate"]["Llama"][target]
            self.assertEqual(cross["accepted"], old["n"])
            self.assertEqual(cross["exact"]["transfer_eq_8_8"], old[label]["exact_mean"])
            self.assertEqual(set(data[target]), set(labels))


if __name__ == "__main__":
    unittest.main(verbosity=2)
