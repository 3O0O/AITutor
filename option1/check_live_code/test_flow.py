"""Exercise both paths through the live drivers with synthetic, key-free roles."""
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
                r["text"] = "Test the boundary now?" if p.PERFORM in req[0]["content"] else "What did you try?"
                if len(req) >= 4:
                    r["text"] += p.STOP
            else:
                r["text"] = "I checked it." if "Test" in req[-1]["content"] else "A guess."
        return out


class Flow(unittest.TestCase):
    def simulate(self, go):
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
            store(tmp / "summary/sources.json", dict(indices=list(range(120)),blind=list(range(48))))
            for m in (live, examiner, assessment, watch):
                env.enter_context(patch.object(m, "RUN", tmp))
            for m in (live, examiner):
                env.enter_context(patch.object(m, "SUMMARY", tmp / "summary"))
                env.enter_context(patch.object(m, "save", store))
                env.enter_context(patch.object(m, "templates", return_value=PROMPTS))
            env.enter_context(patch.object(examiner, "CP", tmp / "checkpoints"))
            env.enter_context(patch.dict(os. environ, SLURM_JOB_ID="1", SLURM_JOB_NAME="opt1-check-eduardo",
                                          LIVE_ORIGIN=str(watch.time.monotonic())))
            env.enter_context(patch.object(guide, "read_guides", return_value=NOTES))
            env.enter_context(patch.object(guide, "prepare", return_value=NOTES))
            env.enter_context(patch.object(live, "drop_cache"))
            env.enter_context(patch.object(verify, "Renderer", return_value=Engine()))
            env.enter_context(patch.object(metrics, "REPS", 100))
            env.enter_context(patch.object(assessment, "native"))
            env.enter_context(patch.object(assessment, "masked", side_effect=lambda a,b,c,d,e: [b,c[2::2],d,e]))
            grades = SimpleNamespace(grader=lambda:lambda *args:dict(acc=0,incorrect_format=0))
            env.enter_context(patch.dict(sys.modules, eduardo_score=grades))
            actual = examiner.draw_checkpoint
            def commit(i, kind, cells):
                if i < 38+go and "TR_P" in cells and kind == "transfer":
                    cells["TR_P"][0]["hit"] = True
                actual(i,kind,cells)
            env.enter_context(patch.object(examiner, "draw_checkpoint", commit))
            env.enter_context(patch.object(examiner, "student_canary", return_value="ok"))
            env.enter_context(patch.object(examiner, "sanity", return_value=[]))
            env.enter_context(patch.object(examiner, "student_suite", return_value={}))
            server = examiner.Session(Engine())
            client = SimpleNamespace(command=lambda action:server.step(action,None),
                                     turns=lambda req,role:server.step("turns",req), close=lambda:None)
            def setup(q, notes):
                for action in ("controls","overlap","parity"):
                    q.command(action)
                return Engine()
            e = Engine()
            e.close = lambda:None
            e.worker = SimpleNamespace(stdin=SimpleNamespace(close=lambda:None))
            def change(q, tr):
                q.command("swap")
                return e
            env.enter_context(patch.object(live, "Student", return_value=client))
            env.enter_context(patch.object(live.checks, "pre_score", side_effect=setup))
            swap = env.enter_context(patch.object(live, "handoff", side_effect=change))
            env.enter_context(patch.object(watch, "stage"))
            live.run()
            self.assertFalse(server.plan)
            self.assertEqual(swap.call_count,int(go))
            self.assertEqual(len(list((tmp/"checkpoints").iterdir())), 1320 if go else 480)
            self.assertEqual(len(list((tmp/"groups").iterdir())), 40 if go else 20)
            gate = p.read(tmp/"summary/gate.json")
            self.assertIs(gate["pass_gate"],go)
            self.assertEqual(gate["margin_hits"],38+go)
            self.assertEqual(p.read(tmp/"summary/packet.json")["count"],48)
            self.assertEqual(p.read(tmp/"summary/outcome.json")["draws"],23040 if go else 5760)
            self.assertEqual((tmp/"summary/full.json").exists(),go)
            self.assertEqual(examiner.packet(server.rows, Engine(), verify=True),48)
            costs = p.read(tmp/"summary/cost.json")
            self.assertEqual(costs["standalone_guide_debit_s"]["TR_P"], 150.)
            self.assertEqual(costs["remaining_gate_work_s"], 0)
            self.assertEqual(sum(r.get("draws",0) for r in costs["records"]),23040 if go else 5760)
            if go:
                self.assertEqual(p.read(tmp/"summary/full.json")["arms"]["Cold"]["same"]["draws"],1920)

    def test_no_go_at_38(self):
        self.simulate(False)

    def test_go_at_39(self):
        self.simulate(True)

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
        row = dict(total=81559, elapsed=watch.DECIDE_BY, phase="guide", used=30000, projected_min_pct=80)
        with self.assertRaises(watch.Unsafe):
            watch.enforce(row)
        with self.assertRaises(MemoryError):
            watch.enforce(dict(row, phase="TR_live", used=81559-4095))
        watch.enforce(dict(row, phase="TR_live", used=81559-4096))
