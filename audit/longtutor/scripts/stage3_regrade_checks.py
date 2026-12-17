"""Offline judge-only integration, integrity and paired agreement tests."""
from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import run_stage3_longtutor as stage
import stage3_regrade as rg
from stage3_transport_checks import completed


class RegradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        all_gold, cls.inputs = rg.heldout_gold()
        cls.gold = dict(list(all_gold.items())[:4])
        cls.sources = {
            arm: stage.OUTPUT / f"stage3_holdout__{arm}__learned_gate__gpt-5-mini__judge-gemini-3-flash-preview__{tag}"
            for arm, tag in (("M2-v1.0", "d499bc095056"), ("B0", "b158cfc2711b"))
        }

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.out = self.root / "judge-runs"
        stack.enter_context(patch.dict(os. environ, OPENAI_API_KEY="offline-only-fixture"))
        stack.enter_context(patch.object(rg, "heldout_gold", return_value=(self.gold, self.inputs)))
        for obj, method in [(stage, "b0_messages"), (stage, "produce_item"), (stage, "load_items"),
                            (stage, "prepare_evidence"), (stage.sg, "load_gate"), (stage.base.requests.Session, "send")]:
            stack.enter_context(patch.object(obj, method, side_effect=AssertionError("Unexpected network or tutor path")))

        def mock_post(_url, **kwargs):
            payload = kwargs["json"]
            user = payload["messages"][-1]["content"]
            if user.startswith("GOLD:\n"):
                name = "teaching_judge"
            elif user.startswith("TASK:memory:"):
                name = "memory_judge"
            else:
                self.assertTrue(user.startswith("TASK:diagnosis\n"))
                name = "diagnosis_judge"
            reply = rg.surrogate(name, payload["messages"])
            return completed(payload["model"], json.dumps(reply, ensure_ascii=False))

        self.post = stack.enter_context(patch.object(stage.base.requests.Session, "post", side_effect=mock_post))

    def cli(self, *flags):
        with redirect_stdout(io.StringIO()) as stream:
            stage.main(list(map(str, flags)))
        return stream.getvalue().strip()

    def source(self, arm):
        original = self.sources[arm]
        path = self.root / arm
        path.mkdir()
        records = stage.base.keyed_rows(original / "records.jsonl")
        rows = [records[key] for key in self.gold]
        protocol = stage.read_artifact(original / "protocol.json")
        protocol.update(keys_sha256=stage.base.digest(list(self.gold)))
        stage._dump(path / "protocol.json", protocol)
        stage._dump(path / "summary.json", {"skip_task1": protocol["skip_task1"]})
        stage._jsonl(path / "records.jsonl", rows)
        stage._jsonl(path / "grades.jsonl", [r["grade"] for r in rows])
        stage._jsonl(path / "predictions.jsonl", [r["prediction"] for r in rows])
        stage._dump(path / "COMPLETE", {"n": len(rows), "protocol_sha256": stage.sha(path / "protocol.json"),
                                       "exports": {n: stage.sha(path / n) for n in stage.EXPORTS}})
        return path

    def test_cross_judge_replays_predictions_and_cached_judge_resumption(self):
        for arm in self.sources:
            with self.subTest(arm=arm):
                source = self.source(arm)
                flags = ("--cross-judge-from", source, "--output-root", self.out, "--base-url", "https://api.openai.com/v1")
                self.post.reset_mock()
                plan = json.loads(self.cli("--dry-run", *flags))
                self.assertEqual((plan["projection"]["tutor_calls"], plan["live_requests"]), (0, 0))
                self.assertEqual(plan["skip_task1"], arm != "B0")
                self.assertEqual(plan["stages"]["memory_judge"]["calls"] == 0, arm != "B0")
                self.assertFalse(Path(plan["output_dir"]).exists())
                self.post.assert_not_called()
                with patch.object(stage, "_jsonl", side_effect=KeyboardInterrupt()), self.assertRaises(KeyboardInterrupt):
                    self.cli("--execute", *flags)
                run = Path(self.cli("--execute", "--resume", *flags))
                self.assertEqual(run, Path(plan["output_dir"]))
                self.assertEqual(self.post.call_count, plan["projection"]["judge_calls"])
                for call in self.post.call_args_list:
                    payload = call.kwargs["json"]
                    self.assertEqual((payload["reasoning_effort"], payload["model"]), ("low", "gpt-5-mini"))
                    self.assertEqual(payload["max_completion_tokens"], stage.base.JUDGE_CAP)
                self.assertEqual((run / "predictions.jsonl").read_bytes(), (source / "predictions.jsonl").read_bytes())
                stage.verify_complete(run, len(self.gold))
                with sqlite3.connect(f"file:{run / 'requests.sqlite3'}?mode=ro", uri=True) as db:
                    names = {s for (s,) in db.execute("select distinct stage from attempts")}
                self.assertLessEqual(names, set(rg.JUDGE_STAGES))
                self.assertEqual("memory_judge" not in names, arm != "B0")
                self.assertFalse((self.out / "requests.sqlite3").exists())
                self.assertIn("inter_judge_agreement", stage.read_artifact(run / "summary.json"))

    def test_external_qwen_grading_reads_arm_and_skip_metadata(self):
        source = self.source("M2-v1.0")
        external = self.root / "open-model"
        external.mkdir()
        predfile = external / "predictions.jsonl"
        predictions = list(stage.base.keyed_rows(source / predfile.name).values())[::-1]
        stage._jsonl(predfile, predictions)
        stage._dump(external / "protocol.json", {"arm": "M2-soft", "skip_task1": True, "split": "stage3_holdout",
                                                "tutor_model": "Qwen/Qwen2.5-7B-Instruct"})
        flags = ("--grade-external-predictions", predfile, "--output-root", self.out)
        plan = json.loads(self.cli(*flags))
        self.assertEqual((plan["arm"], plan["judge_model"], plan["tutor_model"]),
                         ("M2-soft", "gemini-3-flash-preview", "Qwen/Qwen2.5-7B-Instruct"))
        self.assertEqual((plan["projection"]["tutor_calls"], plan["stages"]["memory_judge"]["calls"]), (0, 0))
        self.post.assert_not_called()
        run = Path(self.cli("--execute", *flags))
        self.assertEqual(stage.base.keyed_rows(predfile), stage.base.keyed_rows(run / predfile.name))
        self.assertEqual(plan["projection"]["judge_calls"], self.post.call_count)
        self.assertTrue(all("reasoning_effort" not in c.kwargs["json"] for c in self.post.call_args_list))
        self.assertTrue(all(g["task1_skipped"] for g in stage.base.keyed_rows(run / "grades.jsonl").values()))

    def test_explicit_skip_of_full_B0_preserves_memory_predictions(self):
        source = self.source("B0")
        flags = ("--cross-judge-from", source, "--skip-task1", "--arm", "B0", "--output-root", self.out)
        plan = json.loads(self.cli(*flags))
        self.assertEqual(plan["stages"]["memory_judge"]["calls"], 0)
        run = Path(self.cli("--execute", *flags))
        self.assertEqual((source / "predictions.jsonl").read_bytes(), (run / "predictions.jsonl").read_bytes())
        self.assertTrue(stage.read_artifact(run / "summary.json")["skip_task1"])
        self.assertEqual(self.post.call_count, plan["projection"]["judge_calls"])

    def test_bad_source_joins_and_corrupt_exports_rejected_before_grading(self):
        source = self.source("B0")
        predfile = source / "predictions.jsonl"
        with self.assertRaisesRegex(stage.base.HaltRun, "conflicts"):
            self.cli("--grade-external-predictions", predfile, "--arm", "M2-soft")
        with self.assertRaisesRegex(stage.base.HaltRun, "inside a completed run"):
            self.cli("--cross-judge-from", source, "--output-root", source, "--execute")
        with self.assertRaisesRegex(stage.base.HaltRun, "different judge"):
            self.cli("--cross-judge-from", source, "--judge-model", "gemini-3-flash-preview")
        with patch.dict(self.inputs, {"stage3_holdout.tests.jsonl": "other-gold"}):
            with self.assertRaisesRegex(stage.base.HaltRun, "population"):
                self.cli("--grade-external-predictions", predfile, "--execute")
        rows = list(stage.base.keyed_rows(predfile).values())
        for bad in ([*rows, rows[0]], rows[:-1]):
            stage._jsonl(predfile, bad)
            with self.assertRaises(stage.base.HaltRun):
                self.cli("--grade-external-predictions", predfile, "--execute", "--output-root", self.out)
        with self.assertRaisesRegex(stage.base.HaltRun, "export hash"):
            self.cli("--cross-judge-from", source, "--execute", "--output-root", self.out)
        self.post.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_agreement_kappa_rank_ties_MAD_and_constant_cases(self):
        def grades(flags, values):
            return {str(i): {"diagnosis_correct": v, "diagnosis_gold": "Concept Gap",
                             "diagnosis_pred": "Procedural Error" if i else "Concept Gap",
                             "content_scores": dict.fromkeys(stage.summary.SCORES, s)}
                    for i, (v, s) in enumerate(zip(flags, values))}
        a = grades([True, True, False, False], [1, 1, 3, 5])
        b = grades([True, False, True, False], [5, 5, 3, 1])
        stats = rg.agreement(a, b)
        self.assertEqual(stats["task2_semantic_correctness"], {"n": 4, "agreements": 2, "exact_agreement": .5, "cohens_kappa": 0.})
        self.assertEqual(stats["task2_non_exact_label_subset"]["n"], 3)
        self.assertAlmostEqual(stats["T-Avg"]["pearson"], -1.)
        self.assertAlmostEqual(stats["T-Avg"]["spearman"], -1.)
        self.assertEqual(stats["T-Avg"]["mean_absolute_difference"], 3.)
        const = grades([True], [4])
        stats = rg.agreement(const, const)
        self.assertIsNone(stats["T-Avg"]["spearman"])
        self.assertIsNone(stats["T-Avg"]["pearson"])
        self.assertIsNone(stats["task2_semantic_correctness"]["cohens_kappa"])

    def test_four_run_report_pairs_per_episode_under_each_judge(self):
        paths = []
        for arm in ("M2-v1.0", "B0"):
            src = self.source(arm)
            new = Path(self.cli("--execute", "--cross-judge-from", src, "--output-root", self.out))
            paths.extend([src, new])
        self.post.reset_mock()
        report = json.loads(self.cli("--agreement-report", *paths))
        self.assertEqual(set(report["arms"]), {"M2-v1.0", "B0"})
        self.assertEqual(report["judges"], ["gemini-3-flash-preview", "gpt-5-mini"])
        for index, name in enumerate(report["judges"]):
            a, b = [stage.base.keyed_rows(paths[i] / "grades.jsonl") for i in (index, index + 2)]
            diffs = [(rg.t_avg(a[k]) - rg.t_avg(b[k])) for k in self.gold]
            self.assertEqual(report["paired_M2_vs_B0"][name]["T-Avg"],
                             {"wins": sum(x > 0 for x in diffs), "ties": diffs.count(0), "losses": sum(x < 0 for x in diffs)})
        with self.assertRaisesRegex(stage.base.HaltRun, "identical predictions"):
            self.cli("--agreement-report", paths[0], paths[3])
        self.post.assert_not_called()
