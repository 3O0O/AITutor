"""Run both spending paths through the same drivers used on the worker."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from contextlib import ExitStack
from unittest.mock import patch
import assessment
import cluster
import live
import metrics
import protocol as p
import test_live
import test_verify


class Simulated(test_verify.Fake):
    def turns(self, requests, role):
        rows = super().turns(requests, role)
        for req, row in zip(requests, rows):
            if role == "teacher" and len(req) >= 6:
                row["text"] += p.STOP
        return rows


class Flow(unittest.TestCase):
    def simulate(self, passed):
        with ExitStack() as env:
            tmp = Path(env.enter_context(tempfile.TemporaryDirectory(dir=test_live.local_temp())))
            for d in ("summary", "checkpoints", "sealed", "public"):
                (tmp / d).mkdir()
            rows = [{"idx": i, "problem": f"q{i}"} for i in range(96)]
            exam = {str(i): {"transfer_problem": f"variant {i}.", "answer": "x", "transfer_answer": "z"}
                    for i in range(96)}
            p.save(tmp / "public/panel.json", rows)
            p.save(tmp / "public/sanity.json", [])
            p.save(tmp / "summary/sources.json", {"indices": list(range(96))})
            p.save(tmp / "summary/parity.json", {"student_E": "same"})
            p.save(tmp / "sealed/exam.json", exam)
            env.enter_context(patch.dict(os. environ, SLURM_JOB_ID="123", SLURM_JOB_NAME="opt1-live-eduardo"))
            stages = []
            q, tr, e = Simulated(), Simulated(), Simulated()
            q.model = SimpleNamespace(parameters=lambda: [])
            tr.model = object()
            e.ready = e.close = lambda: None
            prompts = test_verify.PROMPTS
            env.enter_context(patch.object(live, "SUMMARY", tmp / "summary"))
            env.enter_context(patch.object(live, "RUN", tmp))
            env.enter_context(patch.object(assessment, "RUN", tmp))
            env.enter_context(patch.object(live, "CHECKPOINT", tmp / "checkpoints"))
            env.enter_context(patch.object(live.watch, "stage", stages.append))
            env.enter_context(patch.object(live.watch, "before_free", return_value=26000))
            env.enter_context(patch.object(live, "drop_cache"))
            env.enter_context(patch.object(live, "trim_cache", return_value=53000))
            env.enter_context(patch.object(live.checks, "pre_score", return_value=(q, tr, prompts)))
            env.enter_context(patch.object(live.checks, "student_canary", return_value="same"))
            child = env.enter_context(patch.object(live, "Eduardo", return_value=e))
            env.enter_context(patch.object(live.os, "_exit", side_effect=sys.exit))
            env.enter_context(patch.object(assessment, "native"))
            env.enter_context(patch.object(metrics, "REPS", 100))
            cuda = SimpleNamespace(reset_peak_memory_stats=lambda: None,
                                   max_memory_allocated=lambda: 0, memory_allocated=lambda: 0,
                                   memory_reserved=lambda: 0)
            def score(text, answer):
                return {"acc": 0, "incorrect_format": 1}
            env.enter_context(patch.dict(sys.modules, torch=SimpleNamespace(cuda=cuda),
                                        eduardo_score=SimpleNamespace(grader=lambda: score)))
            env.enter_context(patch.object(assessment, "masked", side_effect=lambda *a: str(a[1])))
            original = live.record_draws
            def commit(i, kind, cells):
                if i < (31 if passed else 30) and kind == "transfer" and "TR_F" in cells:
                    cells["TR_F"][0].update(hit=True, malformed=False)
                original(i, kind, cells)
            env.enter_context(patch.object(live, "record_draws", commit))
            with self.assertRaises(SystemExit) as stopped:
                live.main()
            self.assertEqual(stopped.exception.code, 0)
            self.assertEqual(stages[:4], ["parity", "TR_live", "TR_transfer", "gate"])
            self.assertEqual(stages[-1], "release")
            gate = p.read(tmp / "summary/gate.json")
            self.assertEqual(gate["pass_gate"], passed)
            self.assertEqual(gate["margin_hits"], 30 + passed)
            self.assertEqual(child.call_count, int(passed))
            result = p.read(tmp / "summary/outcome.json")
            self.assertEqual(result["draws"], 18432 if passed else 4608)
            self.assertEqual(len(list((tmp / "checkpoints").iterdir())), 1056 if passed else 384)
            if passed:
                self.assertEqual(p.read(tmp / "summary/packet.json")["count"], 32)
                self.assertEqual(stages[4:-1], ["TR_same", "handoff", "Cold", "E_live", "E_post"])
                self.assertEqual(p.read(tmp / "summary/full.json")["arms"]["Cold"]["same"]["draws"], 1536)
            else:
                self.assertFalse((tmp / "summary/full.json").exists())
                self.assertEqual(stages[4:], ["release"])

    def test_end_to_end_gate_stop(self):
        self.simulate(False)

    def test_end_to_end_full_allocation(self):
        self.simulate(True)

    def test_failing_parity_cannot_start_rollout(self):
        with patch.dict(os. environ, SLURM_JOB_NAME="opt1-live-eduardo"), \
             patch.dict(sys.modules, torch=SimpleNamespace()), \
             patch.object(live.watch, "stage"), patch.object(live.checks, "pre_score", side_effect=ValueError), \
             patch.object(live.dialogue, "converse") as rollout:
            with self.assertRaises(ValueError):
                live.main()
            rollout.assert_not_called()

    def test_unexpected_retrieval(self):
        for name in ("../sealed/exam.json", "gate.json;run", "/path"):
            with self.assertRaises(ValueError):
                cluster.fetch([name])
