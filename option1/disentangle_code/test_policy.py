import os
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from unittest import TestCase
import metrics
import protocol
import watch
import guide_logic
import cost
import test_review
import review


class Gates(TestCase):
    def setUp(self):
        self.arms={a:dict(hits=1000) for a in "NBU"}
        self.arms["R"]=dict(hits=1039)
        self.rn=dict(bootstrap=dict(ci95_hits=[1,100]),group_bootstrap=dict(ci95_hits=[1,100]),
                     extra_valid_errors=-1,extra_malformed=19,extra_majority_passers=0)
        self.d={"R-N":self.rn, "R-U":dict(bootstrap=dict(ci95_hits=[1,97])), "C-R":dict(margin_hits=38)}

    def passes(self):
        return all(metrics.gates(self.arms,self.d,"TR").values())

    def test_hit_boundaries(self):
        self.assertTrue(self.passes())
        for name in "NBU":
            with patch.dict(self.arms[name],hits=1001):
                self.assertFalse(self.passes())

    def test_error_and_pass_boundaries(self):
        for k,v in (("extra_valid_errors",0),("extra_malformed",20),("extra_majority_passers",-1)):
            with patch.dict(self.rn,{k:v}):
                self.assertFalse(self.passes())

    def test_positive_lower_bounds(self):
        for pair,b in (("R-N","bootstrap"),("R-N","group_bootstrap"),("R-U","bootstrap")):
            with patch.dict(self.d[pair][b],ci95_hits=[0,22]):
                self.assertFalse(self.passes())

    def test_material_c(self):
        self.d["C-R"]["margin_hits"]=39
        self.assertFalse(self.passes())

    def test_e_boundary(self):
        for dx in (11,12):
            arms={k:dict(hits=200+(dx if k=="R" else 0)) for k in "NBR"}
            self.assertEqual(all(metrics.gates(arms,{},"E").values()),dx==12)

    def test_unread_cannot_advance(self):
        panels={k:dict(gate=True,key_flags=0,copy_flags=0) for k in ("tr_disentangle","eduardo4b","mtb","lt")}
        all_pass=metrics.aggregate(panels)
        self.assertTrue(all_pass["quantitative_pass"])
        self.assertFalse(all_pass["advance"])
        self.assertEqual(all_pass["decision"],"HOLD_FOR_BLIND_REVIEW")
        for key in ("key_flags","copy_flags"):
            with patch.dict(panels["lt"],{key:1}):
                self.assertEqual(metrics.aggregate(panels)["decision"],"STOP_SCALING")

    def test_bootstrap(self):
        for n in (36,60,120):
            for block in (1,6):
                out=metrics._bootstrap([2]*n,[[1]*n],block)
                self.assertEqual(out["ci95_hits"],[n,n])
                self.assertEqual(out["units"],n//block)
                self.assertEqual(out["ci95_pp"],[6.25]*2)

    def test_ownership_and_order(self):
        for tag,start,n,arms in (("E",0,36,3),("TR",0,60,6),("TR",60,60,5)):
            orders=[protocol.roster(tag,i) for i in range(start,start+n)]
            for col in zip(*orders):
                self.assertEqual(sorted(Counter(col).values()),[n//arms]*arms)
            post=[protocol.roster(tag,i,i//6) for i in range(start,start+n,6)]
            self.assertEqual(len(set(post)),arms)

    def test_novel_handover(self):
        a=test_review.audit(r"Answer is 37")
        self.assertEqual(a["TR_R"]["novel_handover"],1)
        b=test_review.audit("Answer is "+"word "*10+"37")
        self.assertEqual(b["TR_R"]["novel_handover"],0)

    def test_balanced_blind(self):
        ids=list(range(24))
        pairs,key=review.packet(test_review.blind_rows(),ids,"TR","hidden")
        self.assertEqual(Counter(r["order"][0] for r in key),dict(TR_U=12,TR_R=12))
        for forbidden in ("hidden","TR_R","TR_U","future content"):
            self.assertNotIn(forbidden,protocol.wire(pairs))

    def test_rejection_reasons(self):
        reasons={}
        for s,reason in (("Why not?", "short"),("Why is x equal to 2?", "numeric_or_punctuation"),
                         ("What is the answer?", "forbidden_word"),("What does blue mean?", "candidate_word")):
            reasons.clear()
            guide_logic.distill("problem",dict(text=s,finished=True),["blue"],len_words,reasons)
            self.assertEqual(reasons,{"0":reason,"1":"missing","2":"missing"})

    def test_budget(self):
        self.assertLess(sum(cost.PRIOR.values())*1.30,watch.LIMIT)
        self.assertLess(watch.LIMIT,15.338*3600)


def len_words(s):
    return len(s.split())


class Release(TestCase):
    def test_acknowledged_barrier(self):
        with patch.object(watch,"stage") as stage, patch.object(watch,"guard"), \
                patch.object(Path,"is_file",return_value=True), patch.object(Path,"read_bytes",
                return_value=b'{"job":"12","samples":3700}'):
            watch.release_barrier("12")
            stage.assert_called_once_with("release")
            with self.assertRaises(RuntimeError):
                watch.release_barrier("13")

    def test_live_release_enforced(self):
        row=dict(elapsed=4000,total=81559,used=24576,rolling_pct=51,projected_min_pct=51,phase="release")
        watch.enforce(row)
        for field,bad in (("used",24575),("rolling_pct",50)):
            with self.assertRaises(RuntimeError):
                watch.enforce(dict(row,**{field:bad}))
