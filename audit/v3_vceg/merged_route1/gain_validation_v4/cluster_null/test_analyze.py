"""Independent support checks and archived-input regression tests."""
import csv
import io
import itertools as it
import json
import math
from collections import Counter
from fractions import Fraction as F
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze as a


def probabilities(d):
    return {k: F(v, sum(d.values())) for k,v in d.items()}


class Laws(unittest.TestCase):
    def test_position_direct(self):
        for n in range(1, 6):
            for s in range(2*n+1):
                counts = Counter(2*sum(j<n for j in ids)-s for ids in it.combinations(range(2*n),s))
                self.assertEqual(a.law([a.position_factor(s,n)]),counts)

    def test_swap_direct(self):
        ds = (7,0,-2,4,1,-2)
        ref = Counter(sum(x*z for x,z in zip(ds,y)) for y in it.product((-1,1),repeat=len(ds)))
        self.assertEqual(probabilities(ref), probabilities(a.law(a.swap_factor(x) for x in ds)))

    def test_cut_at_alpha(self):
        d = {-1:1,0:18,1:1}
        self.assertEqual(a.cutoff(d),1)
        self.assertEqual(a.tail(d,1),F(1,20))
        self.assertIsNone(a.cutoff(d,2))
        self.assertEqual(a.tail(d,None),0)
        self.assertEqual(a.cutoff({-2:1,0:38,2:1},2),2)

    def test_no_direction(self):
        r = a.compare({1:(16,16),2:(0,0)},{1:0,2:0})
        for k in ("one","two"):
            self.assertEqual(r[k]["item_naive_size"],0)
            self.assertEqual(r[k]["item_reference_tail"],1)
            self.assertIsNone(r[k]["item_cut"])
        self.assertIsNone(r["batch_ratio"])

    def test_fragments(self):
        rows = {j:(16,0) for j in range(6)}
        each = a.compare(rows,{j:j for j in rows})
        joined = a.compare(rows,{j:0 for j in rows})
        self.assertEqual(joined["one"]["batch_size"],0)
        self.assertEqual(each["one"]["batch_size"],each["one"]["item_size"])
        self.assertEqual(joined["one"]["batch_naive_size"],.5)
        self.assertNotIn("batch_size",a.compare(rows,{0:1})["one"])

    def test_malformed(self):
        for mapping in ({},{0:(17,0)},{0:(-1,0)},{1:(False,8)},{1:(0,1.0)}):
            with self.assertRaises(ValueError):
                a.compare(mapping,{})
        for k in (0,17,1.0,True):
            with self.assertRaises(ValueError):
                a.budget_variance({1:(0,2)},k)

    def test_one_draw_equals_item(self):
        for x,y in it.product(range(2),repeat=2):
            f = a.law([a.position_factor(x+y,1)])
            g = a.law([a.swap_factor(x-y)])
            self.assertEqual(probabilities(f),probabilities(g))

    def test_subsample_moments(self):
        # Independent check via the whole finite-population sampling distribution.
        for k in [1,2,4,8,16]:
            for x,y in [(5,13),(0,0),(14,16),(1,15),(7,7)]:
                def pmf(t,h):
                    return F(math.comb(t,h)*math.comb(16-t,k-h),math.comb(16,k))
                true = ref = F(0)
                for i,j in it.product(range(k+1),repeat=2):
                    q = pmf(x,i)*pmf(y,j)
                    true += q*(i-j)**2
                    ref += q*(i+j)*(2*k-i-j)/(2*k-1)
                t = a.budget_variance({0:(x,y)},k)
                self.assertAlmostEqual(t["actual"],float(true),places=10)
                self.assertAlmostEqual(t["position_mean"],float(ref),places=10)


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = a.run()
        cls.main = json.loads(cls.files["result.json"])["panels"]["all"]
        cls.rows = list(csv.DictReader(io.StringIO(cls.files["all_pairs.csv"])))

    def test_snapshot(self):
        for name,body in self.files.items():
            self.assertEqual((a.HERE/name).read_bytes(), body.encode("utf-8"))

    def test_atomic_batches(self):
        self.assertEqual([self.main[k] for k in ("n","non_ties","batches","batch_min","batch_max")],
                         [336,172,56,6,6])
        self.assertEqual([self.main["one"][k+"_cut"] for k in ("position","item","batch")],
                         [51,111,117])

    def test_independent_upper_tail(self):
        # No shared coefficient or convolution implementation. DP on counts >=0
        # selected from each unordered pair, separate recurrence for signed batches.
        _, group, _, raw, _ = a.load()
        for use_groups, label in ((False,"item"),(True,"batch")):
            delta = Counter()
            for uid, (x,y) in raw.items():
                delta[group[uid] if use_groups else uid] += x-y
            m = sum(abs(d) for d in delta.values())
            counts = Counter({0:1})
            for d in delta.values():
                counts += Counter({i+abs(d):n for i,n in counts.items()})
            self.assertEqual(sum(counts.values()), 2**len(delta))
            for tails,name in [(1,"one"),(2,"two")]:
                for ref,mode in (("position","naive"),(label,"matched")):
                    out = self.main[name]
                    crit = out[ref+"_cut"]
                    expected = sum(n for i,n in counts.items() if (2*i-m if tails==1 else abs(2*i-m)) >= crit)
                    self.assertEqual(F(expected,2**len(delta)),F(out[f"{label}_{mode}_fraction"]))

    def test_pair_coverage(self):
        self.assertEqual(len({frozenset((r["left"],r["right"])) for r in self.rows}),73)
        self.assertEqual(sum(r["group"]!="extra" for r in self.rows),43)
        self.assertEqual(sum(r["batches"]=="" for r in self.rows),1)
        for row in self.rows:
            for name in ("one","two"):
                for part in ("item","batch"):
                    key = row[f"{name}_{part}_matched_fraction"]
                    if key:
                        self.assertLessEqual(F(key),F(1,20))


if __name__ == "__main__":
    unittest.main()
