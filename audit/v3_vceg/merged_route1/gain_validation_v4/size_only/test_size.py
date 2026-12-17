"""Exhaustive orientation checks, independent of polynomial recurrences."""
from collections import Counter
from fractions import Fraction as F
import itertools
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import size_test as s


def pairs(*counts):
    return [(str(i),x,y) for i,(x,y) in enumerate(counts)]


def exact_orientations(rows,cap):
    states = []
    for bits in itertools.product([0,1], repeat=len(rows)):
        sample = [(uid,y,x) if rev else (uid,x,y) for rev,(uid,x,y) in zip(bits,rows)]
        selected = [(uid,x,y) for uid,x,y in sample if x<=cap]
        ids = frozenset(uid for uid,_,_ in selected)
        d = sum(y-x for _,x,y in selected)
        u = sum(y-x for _,x,y in selected if y<=cap)
        states.append((ids,d,u))
    return states


def direct_reject(states, i, cond_id):
    """Probability of strict rejection and of tie-randomized rejection."""
    ids,d,_ = states[i]
    values = [a for l,a,_ in states if not cond_id or l==ids]
    greater = sum(x>d for x in values)
    same = values.count(d)
    alpha = F(len(values),20)
    sampled = max(F(),min(F(1),(alpha-greater)/same))
    return (int(greater+same<=alpha),float(sampled))


class Comparison(unittest.TestCase):
    def test_choose_enumeration(self):
        d = [1,2,1,3,5,4]
        for k in range(len(d)+1):
            self.assertEqual(s.subset_law(d,k), Counter(sum(g) for g in itertools.combinations(d,k)))

    def test_both_directions(self):
        a = pairs((0,1),(2,2),(0,4),(1,3),(4,1),(3,3),(1,2))
        for q in (a,[(uid,y,x) for uid,x,y in a]):
            states = exact_orientations(q,2)
            ids,d,_ = states[0]
            act = s.describe(q,n=4,cap=2)
            for name in ("fixed_count","fixed_ids"):
                arr = [t for j,t,u in states if j==ids or (name=="fixed_count" and len(j)==len(ids))]
                exact = F(sum(v>=d for v in arr),len(arr))
                self.assertEqual(exact,F(act[name]["tail_fraction"]))
                self.assertAlmostEqual(sum(arr)/len(arr),
                                       act["expected_v"] if name=="fixed_count" else act["observed_v"])

    def test_tilts_direct_mixture(self):
        q = pairs((0,2),(2,1),(2,0),(1,2),(3,0),(0,4),(1,3),(3,2))
        states = exact_orientations(q,2)
        states = [v for v in states if len(v[0])==len(states[0][0])]
        obj = s.describe(q,4,2)
        for tag,flag in [("id",True),("k",False)]:
            rejection = [direct_reject(states,i,flag) for i in range(len(states))]
            for tilt,component in [("tilt_D",1),("tilt_U",2)]:
                for val in obj["controls"][tilt]:
                    weights = [math.exp(val["theta"]*r[component]) for r in states]
                    for mode,suffix in [(0,""),(1,"_randomized")]:
                        exact = sum(w*rej[mode] for w,rej in zip(weights,rejection))/sum(weights)
                        self.assertAlmostEqual(exact,val[tag+"_rate"+suffix],places=12)

    def test_fixed_crossing_contribution(self):
        base = pairs((1,0),(2,1),(0,2),(1,2),(0,2))
        for extra in [((3,1),(4,0)), ((1,3),(0,4)), ((1,3),(3,1)), ()]:
            q = base + [("c"+i,x,y) for i,x,y in pairs(*extra)]
            obj = s.describe(q,4,2)
            self.assertEqual(obj["fixed_count"]["tail"],obj["fixed_ids"]["tail"])
            for values in obj["controls"].values():
                for val in values:
                    self.assertAlmostEqual(val["id_rate"],val["k_rate"])

    def test_no_information_for_ids(self):
        q = pairs((0,4),(3,2),(2,2))
        r = s.describe(q,4,2)
        self.assertEqual(r["fixed_ids"]["tail"],1)
        self.assertEqual(r["fixed_count"]["tail"],.5)
        self.assertIsNone(r["fixed_ids"]["cut"])
        self.assertEqual(r["controls"]["tilt_D"][0]["k_rate_randomized"],.05)

    def test_reject_bad_inputs(self):
        for q in ([],pairs((3,3)),pairs((1,5)),[("a",2,1),("a",1,3)],pairs((0,True))):
            with self.assertRaises(ValueError):
                s.describe(q,4,2)
        with self.assertRaises(ValueError):
            s.subset_law([1,2],3)

    def test_critical_boundary(self):
        rule = s.upper({-3:18,0:1,8:1},8)
        self.assertEqual(rule["cut"],8)
        self.assertEqual(rule["size"],.05)
        self.assertEqual(rule["random_probability"],0)

    def test_full_results(self):
        summary=s.archived()
        self.assertEqual(summary,json.loads((s.HERE/"results.json").read_text()))
        for directions in summary.values():
            a,b = directions["N_first"], directions["reversed"]
            self.assertEqual(a["possible_lists"],b["possible_lists"])
            self.assertEqual(a["k"]+b["k"],a["crossing"])
            self.assertEqual(a["observed_u"],-b["observed_u"])
            for r in (a,b):
                self.assertLessEqual(r["fixed_count"]["size"],.05)
                self.assertGreater(r["controls"]["tilt_D"][2]["k_minus_id_pp"],0)
                self.assertLess(r["controls"]["tilt_U"][2]["k_minus_id_pp"],0)


if __name__=="__main__":
    unittest.main()
