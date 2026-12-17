"""Exercise all panels through the live drivers with synthetic, key-free roles."""
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import assessment
import cluster
import examiner
import guide
import live
import metrics
import protocol as p
import test_live
from test_verify import Fake, PROMPTS, NOTES
import verify
import watch


class Engine(Fake):
    def turns(self, requests, role):
        out = super().turns(requests, role)
        for r, req in zip(out, requests):
            if role == "teacher":
                r["text"] = "Test the boundary now?" if p.GUIDANCE in req[0]["content"] else "What did you try?"
                if len(req) >= 4:
                    r["text"] += p.STOP
            else:
                r["text"] = "I checked it." if "Test" in req[-1]["content"] else "A guess."
        return out


class Flow(unittest.TestCase):
    def test_full_transfers(self):
        with ExitStack() as env:
            tmp = Path(env.enter_context(tempfile.TemporaryDirectory(dir=test_live.local_temp())))
            for name in ("public","summary","sealed","checkpoints","groups"):
                (tmp / name).mkdir()
            rows = [dict(idx=i, problem=f"problem{i}") for i in range(120)]
            exam = {str(i):dict(transfer_problem=f"withheld_{i}", answer="alpha",
                                transfer_answer="beta") for i in range(120)}
            def store(path, obj):
                path.write_text(p.wire(obj))
            store(tmp / "summary/guide.json", dict(elapsed_s=150.))
            store(tmp / "public/panel.json", rows)
            store(tmp / "sealed/exam.json", exam)
            e = list(range(35,-1,-1))
            store(tmp/"summary/sources.json",dict(indices=list(range(120)),blind=list(range(24)),
                 e_indices=e,e_blind=e[:24]))
            store(tmp/"summary/openings.json", dict(E=dict(R_note_tokens=[10]*36)))
            import cost
            for m in (live,examiner,assessment,watch,cost,guide):
                env.enter_context(patch.object(m,"RUN",tmp))
            for m in (live,examiner,cost):
                env.enter_context(patch.object(m,"save",store))
            for m in (live, examiner):
                env.enter_context(patch.object(m,"SUMMARY",tmp/"summary"))
                env.enter_context(patch.object(m,"templates",return_value=PROMPTS))
            env.enter_context(patch.object(examiner,"CP",tmp/"checkpoints"))
            env.enter_context(patch.dict(os. environ, LIVE_ORIGIN=str(watch.time.monotonic())))
            env.enter_context(patch.object(guide,"read_guides",return_value={i:"abc" for i in range(120)}))
            env.enter_context(patch.object(guide,"read_self",return_value={i:"xyz" for i in range(60)}))
            env.enter_context(patch.object(live,"drop_cache"))
            env.enter_context(patch.object(watch,"stage"))
            env.enter_context(patch.object(examiner,"native"))
            env.enter_context(patch.object(assessment,"masked",side_effect=lambda a,b,c,d,e:[b,c[2::2],d,e]))
            grades = SimpleNamespace(grader=lambda:lambda *args:dict(acc=0,incorrect_format=0))
            env.enter_context(patch.dict(sys.modules,eduardo_score=grades))
            q=Engine()
            q.command=lambda tag:examiner.draws(q,tag)
            # Identical grades must not gate the subsequent panel.
            for name in ("mtb","lt"):
                store(tmp/f"summary/{name}.json",dict(key_flags=0,copy_flags=0,gate=False))
            for tag,name in (("E","eduardo4b"),("TR","tr_disentangle")):
                live.run_panel(q,Engine(),tag)
                panel=p.read(tmp/f"summary/{name}.json")
                self.assertEqual(panel["blind"]["count"],24)
                self.assertFalse(panel["gate"])
                rows=examiner.attach(tag)
                for role,batch in verify._requests(rows,tag,PROMPTS,guide.assigned(tag,rows)):
                    verify._batch(role,batch,Engine(),None)
                for j,g in enumerate(p.groups(rows,6)):
                    for row in g:
                        cells=p.read(tmp/"checkpoints"/f"{row['idx']}.{tag}.transfer.json")
                        for a,c in cells.items():
                            row["arms"][a]["transfer"]=c
                    self.assertEqual(p.read(tmp/f"groups/done_{tag}_{j:02}.json"),
                                     examiner.group_seal(g,p.roster(tag,j*6,j)))
                self.assertEqual(examiner.packet(rows,tag,True)["count"],24)
            live.seal("1")
            self.assertEqual(len(list((tmp/"checkpoints").iterdir())),924)
            self.assertEqual(len(list((tmp/"groups").iterdir())),52)
            self.assertEqual(panel["contrasts"]["C-S"]["n"],60)
            self.assertEqual(panel["contrasts"]["R-C"]["n"],120)
            self.assertEqual(panel["contrasts"]["R-U"]["bootstrap"]["replicates"],10000)
            self.assertEqual(panel["contrasts"]["R-U"]["group_bootstrap"]["units"],20)
            final=p.read(tmp/"summary/all_results.json")
            self.assertEqual(final["decision"],"STOP_SCALING")
            self.assertEqual(sum(final["panels"][k]["draws"] for k in ("tr_disentangle","eduardo4b")),12288)

    def test_no_phase_jump(self):
        with patch.object(examiner,"templates",return_value=PROMPTS):
            session = examiner.Session(Engine())
            for phase in ("turns","swap","gate","full","cold","same"):
                with self.assertRaises(ValueError):
                    session.step(phase,None)

    def test_preflight_uses_sanity_ids(self):
        q = Engine()
        q.model = None
        data = [dict(idx=i, **live.checks.synthetic()) for i in range(4)]
        with patch.object(examiner,"drop_cache"), patch.object(examiner.greedy,"check"), \
             patch.object(live.checks,"isolation"), patch.object(examiner,"student_canary") as call:
            q. env = {}
            examiner.student_suite(q, PROMPTS, data)
            call.assert_called_once_with(q,PROMPTS,data)

    def test_retrieval_boundary(self):
        for name in ("../sealed/exam.json", "gate.json;run", "/path"):
            with self.assertRaises(ValueError):
                cluster.fetch([name])

    def test_peak_or_unsafe_swap(self):
        row = dict(total=81559, elapsed=watch.DECIDE_BY, phase="parity", used=30000, projected_min_pct=80)
        with self.assertRaises(watch.Unsafe):
            watch.enforce(row)
        with self.assertRaises(MemoryError):
            watch.enforce(dict(row, phase="TR_live", used=81559-4095))
        watch.enforce(dict(row, phase="TR_live", used=81559-4096))
