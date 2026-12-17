"""Cross-check the archived outputs and two independent combinatorial identities."""
import json
import sys
import unittest
from fractions import Fraction as F
from itertools import combinations
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replicate as audit


class AuditTests(unittest.TestCase):
    def test_input_and_grid(self):
        pairs, groups = audit.load()
        self.assertEqual([g for g in groups if len(g)>1], [[231, 414]])
        self.assertEqual((sum(x for x, y in pairs), sum(y for x, y in pairs)), (7115, 2050))
        for x in [-1, 1.1, None, True, 0.1]:
            with self.assertRaises(ValueError):
                audit.hits(x, 64)
        with self.assertRaises(ValueError):
            audit.split(3, 33)

    def test_exhaustive_toy(self):
        # Enumerate labeled samples in both groups, allowing leftovers.
        ids = set(range(7))
        for h in range(8):
            correct = set(range(h))
            for n in [1, 2, 3]:
                scores = []
                for a in combinations(ids, n):
                    for b in combinations(ids-set(a), n):
                        pre = F(len(correct.intersection(a)), n)
                        post = F(len(correct.intersection(b)), n)
                        d = post-pre
                        scores.append(d/(1-pre) if d > 0 else d)
                self.assertEqual(100*sum(scores)/len(scores), audit.split(h, n, 7))

    def test_multivariate_16(self):
        # Put h successes into 16+16+32 fixed slots instead of drawing groups.
        for h in range(65):
            score = F()
            for i in range(17):
                for j in range(i+1, 17):
                    if 0 <= h-i-j <= 32:
                        arrangements = comb(16, i)*comb(16, j)*comb(32, h-i-j)
                        # Net score of the two opposite directions on the same pair.
                        score += arrangements * F((j-i)*i, 16*(16-i))
            self.assertEqual(100*score/comb(64, h), audit.split(h, 16))

    def test_conditioning(self):
        for s in range(1, 55):
            p = audit.weights(s)
            self.assertAlmostEqual(sum(p), 1)
            self.assertEqual([i for i, v in enumerate(p) if v > 0],
                             list(range(max(0,s-38), min(s-1,16)+1)))
            if 17 <= s <= 38:
                self.assertAlmostEqual(sum(i*v for i, v in enumerate(p)), s/5)
        self.assertEqual(audit.reference([(1, 0), (38, 16)])['upper_tail'], 1)

    def test_archived(self):
        recorded = json.loads((audit.HERE/'results.json').read_bytes())
        self.assertEqual(audit.build(), recorded)
        self.assertEqual(recorded['cross_process_reference']['one_per_exact_stem']['interior']['n'], 173)


if __name__ == '__main__':
    unittest.main()
