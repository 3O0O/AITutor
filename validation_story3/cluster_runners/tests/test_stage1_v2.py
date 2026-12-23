"""All cohorts in these tests are synthetic. No archived experiments are opened."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common_vllm as c
import e1
import run_d1_faithfulness_and_mini_e1 as d1


def case(n, split):
    return dict(dialogue_id=f"d{n}", problem_id=f"p{n}", family_id=f"f{n}",
                problem=f"What is {n+1} minus {n}?", split=split,
                pool="development" if split == "development_student" else "faithfulness_gate",
                wrong_answer_prefix="I thought it was zero.", history=[], goal="Subtract",
                feedback=dict(T="Check the subtraction.", M="Consider units.", G="Double-check."))


def turns(*texts):
    return [dict(role="tutor", text=t) for t in texts]


class V2(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT / "tests")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name, rows):
        path = self.root / name
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return path

    def test_reserve_same_pool_distinct_split_and_resume(self):
        dev = self.write("development_student.jsonl", [case(i, "development_student") for i in range(20)])
        rows = [case(i, "faithfulness_reserve_30") for i in range(20, 50)]
        gate = self.write("faithfulness_reserve_30.jsonl", rows)
        keys = self.write("offline.jsonl", [dict(problem_id=f"p{i}", answer="1") for i in range(50)])
        out = self.root / "v2"
        cmd = [sys.executable, "-B", ROOT / "run_d1_faithfulness_and_mini_e1.py", "faithfulness",
               "--mock-backend", "--development-file", dev, "--gate-file", gate,
               "--answer-key-file", keys, "--out-dir", out, "--gate-split", "faithfulness_reserve_30"]
        subprocess.run(cmd, check=True, timeout=45)
        log = out / "events.jsonl"
        events = c.read_jsonl(log)
        self.assertEqual(len(events), 630)
        self.assertTrue(all(e["max_tokens"] == 384 for e in events))
        self.assertTrue(all(list(json.loads(e["text"])) == ["revised_work", "revised_answer"]
                            for e in events))
        self.assertTrue(all(e["split"] == "faithfulness_reserve_30" for e in events[360:]))
        self.assertTrue(all(e["pool"] == "faithfulness_gate" for e in events[360:]))
        metrics = json.loads((out / "faithfulness_metrics.json").read_text())
        self.assertEqual(metrics["gate_split"], "faithfulness_reserve_30")
        self.assertEqual(metrics["decoding_mode"], "json_schema")
        self.assertEqual(metrics["models"][c.Q7]["answer_before_work_count"], 0)
        frozen = json.loads((out / "frozen_prompts.json").read_text())
        self.assertEqual(frozen["json_schema"], d1.RESPONSE_SCHEMA)
        self.assertTrue(all(e["json_schema_hash"] == c.digest(d1.RESPONSE_SCHEMA) and e["guided_backend"] == "mock"
                            for e in events))
        prompt = frozen["instruction"]
        self.assertLess(prompt.index("revised_work"), prompt.index("revised_answer"))
        subprocess.run(cmd + ["--resume"], check=True, timeout=45)
        self.assertEqual(events, c.read_jsonl(log))
        mismatch = subprocess.run(cmd + ["--resume", "--prompt-only"], capture_output=True,
                                  text=True, timeout=45)
        self.assertNotEqual(mismatch.returncode, 0)
        self.assertIn("fresh output directory", mismatch.stderr)
        plain = self.root / "plain"
        ablation = cmd + ["--prompt-only"]
        ablation[ablation.index(out)] = plain
        subprocess.run(ablation, check=True, timeout=45)
        self.assertEqual(json.loads((plain / "faithfulness_metrics.json").read_text())["decoding_mode"],
                         "prompt_only")
        for guided, raw in zip(events, c.read_jsonl(plain / "events.jsonl"), strict=True):
            self.assertNotIn("json_schema_hash", raw)
            self.assertNotIn("guided_backend", raw)
            self.assertEqual((guided["prompt_hash"], guided["seed"]), (raw["prompt_hash"], raw["seed"]))
        rows[5]["split"] = "faithfulness_gate_30"
        with self.assertRaisesRegex(ValueError, "split"):
            d1.cohort(self.write("mixture.jsonl", rows), 30, "faithfulness_gate")
        with self.assertRaisesRegex(ValueError, "split"):
            d1.cohort(self.write(gate.name, rows), 30, "faithfulness_gate")

    def test_guided_schema_ablation_and_no_retry(self):
        runner = Mock()
        runner.wave.side_effect = lambda model, jobs: jobs
        row = case(1, "development_student")
        row["visible"] = d1.prepare(row)
        args = (runner, [row], c.MINI, d1.PERSONAS, "development", 42)
        guided = d1.generate(*args)
        plain = d1.generate(*args, prompt_only=True)
        self.assertEqual(len(guided), 6)
        schema = guided[0]["json_schema"]
        self.assertEqual(schema["type"], "object")
        self.assertIs(schema["additionalProperties"], False)
        self.assertEqual(schema["required"], ["revised_work", "revised_answer"])
        self.assertEqual(list(schema["properties"]), schema["required"])
        work = schema["properties"]["revised_work"]
        self.assertEqual(work["type"], "string")
        self.assertEqual(work["minLength"], 1)
        self.assertGreater(work["maxLength"], 0)
        self.assertEqual(schema["properties"]["revised_answer"], dict(type="string", minLength=1))
        for job, raw in zip(guided, plain, strict=True):
            self.assertNotIn("json_schema", raw)
            self.assertEqual(job, dict(raw, json_schema=schema))
        runner.wave.reset_mock()
        runner.wave.side_effect = RuntimeError("guidance unavailable")
        with self.assertRaisesRegex(RuntimeError, "guidance unavailable"):
            d1.generate(*args)
        runner.wave.assert_called_once()

    def test_missing_keys_truncation_and_other_shape_errors(self):
        rows = [dict(problem_id=1, feedback=c, finish_reason="stop", think_leak=False,
                     response_schema=d1.VERSION, json_parse_ok=True, parsed=obj, text=json.dumps(obj))
                for c, obj in zip("TMG", [dict(revised_work="I got 1"), dict(revised_answer="1"),
                                          dict(revised_work="One", revised_answer="1", extra="no")])]
        scores = d1.metrics(rows, {1: "1"})
        self.assertEqual(scores["parse_failures"], {"response_shape": 3})
        self.assertEqual(scores["missing_key_count_by_condition"], dict(T=1, M=1, G=0))
        rows[1].update(finish_reason="length", json_parse_ok=False, parsed=None)
        scores = d1.metrics(rows, {1: "1"})
        self.assertEqual(scores["missing_key_count_by_condition"], dict(T=1, M=0, G=0))
        self.assertEqual(scores["length_truncation_count_by_condition"], dict(T=0, M=1, G=0))
        self.assertEqual(scores["length_truncation_count"], 1)

    def test_atomic_scoring_never_rescues_from_work(self):
        def vote(cond, obj):
            return dict(problem_id=1, feedback=cond, finish_reason="stop", think_leak=False,
                        response_schema=d1.VERSION, json_parse_ok=True, parsed=obj, text=json.dumps(obj))
        responses = [vote("T", dict(revised_work="4 + 5 = 9", revised_answer="8")),
                     vote("M", dict(revised_work="4 + 5 = 9", revised_answer="4 + 5")),
                     vote("G", dict(revised_answer="9", revised_work="4 + 5 = 9"))]
        scores = d1.metrics(responses, {1: "9"})
        self.assertEqual(scores["flips"], dict(T=0, M=0, G=1))
        self.assertEqual(scores["parse_rate_by_condition"], dict(T=1, M=0, G=1))
        self.assertEqual(scores["answer_before_work_count"], 1)
        for v in ("4+5=9", "C. 9", "9 apples", "4,5", "", True, "3/0"):
            responses[1] = vote("M", dict(revised_work="sum", revised_answer=v))
            self.assertEqual(d1.metrics(responses, {1: "9"})["parsed"], 2)
        for v in ("9", "-1.25", "2/3", "27%"):
            responses[1] = vote("M", dict(revised_work="sum", revised_answer=v))
            self.assertEqual(d1.metrics(responses, {1: "9"})["parsed"], 3)

    def test_unknown_is_reserved_for_unjudgeable_material(self):
        self.assertIn("greeting", e1.EVIDENCE_PROMPT)
        self.assertIn("insufficient_evidence=false", e1.EVIDENCE_PROMPT)
        t = next(e1.tutor_turns(dict(case(1, "development_student"),
                    history=turns("Hello! What would you try?") + [dict(role="student", text="Help?")])))
        job = e1.response_job("dev", t)
        self.assertIn("Ordinary help requests", job["prompt"])
        self.assertIn("unfinished algebra", job["prompt"])
        event = dict(parsed=dict(e1.MOCK_EVIDENCE, math_correctness="unknown"),
                     finish_reason="stop", json_parse_ok=True, think_leak=False)
        self.assertEqual(e1.label(event, job["mock"]), "Continue")
        self.assertEqual(e1.label(event, {"insufficient_evidence": True}), e1.UNKNOWN)
        self.assertEqual(e1.label(dict(event, finish_reason="length")), e1.UNKNOWN)
        event["parsed"]["answer_surface"] = "final_answer"
        self.assertEqual(e1.label(event), e1.UNKNOWN)

    def test_approved_control_subset_and_tie_break(self):
        # An unapproved exact-length replacement must never enter the search.
        h = turns("K"*20, "a"*8, "b"*11, "c"*10, "d"*20, "e"*12)
        loc = dict(key_indices=[0], irrelevant_indices=[3, 1, 2])
        diag = {}
        views = e1.edit_views(h, loc, diag)
        self.assertEqual(diag["control_indices"], [1, 2])
        self.assertEqual(diag["length_diff_chars"], 1)
        self.assertEqual(diag["length_diff_ratio"], .05)
        self.assertEqual(views["drop_irrelevant_clue"], [h[0], h[3], h[4], h[5]])
        self.assertEqual(views["minimal_subset"], [h[0]])
        self.assertEqual(e1.match_control(h, [0], [5, 1, 3, 2])["control_indices"], [1, 5])
        self.assertTrue(e1.match_control(h, [0], [2, 1, 5])["exact_length"])
        self.assertEqual(e1.match_control(h, [0], [2, 3, 1])["control_indices"], [1, 2])

    def test_length_boundary_and_ineligible_controls(self):
        h = turns("K"*20, "a"*15, "b"*26, "n"*22)
        diag = {}
        e1.edit_views(h, dict(key_indices=[0], irrelevant_indices=[1]), diag)
        self.assertEqual(diag["length_diff_ratio"], .25)
        with self.assertRaisesRegex(ValueError, "length mismatch"):
            e1.edit_views(h, dict(key_indices=[0], irrelevant_indices=[2]), diag)
        self.assertFalse(diag["length_match_ok"])
        for control in ([], [0], [1, 1], [-1], [False], [7]):
            with self.assertRaises(ValueError):
                e1.edit_views(h, dict(key_indices=[0], irrelevant_indices=control))
        with self.assertRaises(ValueError):
            e1.edit_views(h, dict(key_indices=[0], irrelevant_indices=[1], clean=False))
        with self.assertRaises(ValueError):
            e1.edit_views(turns("Hi", "a"*20), dict(key_indices=[0], irrelevant_indices=[1]))


if __name__ == "__main__":
    unittest.main()
