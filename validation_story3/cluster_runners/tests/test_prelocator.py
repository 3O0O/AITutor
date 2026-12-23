"""CPU-only pre-locator tests. Synthetic transcripts and scratch live in this suite."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common_vllm as c
import e1
import run_e1_prelocator as cli


def case(n=0):
    return dict(dialogue_id=f"d{n}", family_id=f"f{n}", problem_id=f"p{n}", pool="N_natural",
                split="E1_N", problem="Add two quantities", goal="Choose the operation",
                history=[{"role": "tutor", "text": "Count first."},
                         {"role": "tutor", "text": "Trace steps."},
                         {"role": "student", "text": "What next?"},
                         {"role": "tutor", "text": "Which operation?"},
                         {"role": "student", "text": "HIDDEN_FUTURE"}])


class PrelocatorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT / "tests")
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "E1_N.jsonl"
        self.out = Path(tmp.name) / "pre"
        self.source.write_text(json.dumps(case()) + "\n", encoding="utf8")

    def test_time_and_family_barriers(self):
        jobs, _, skipped = cli.prepare([case()], "test")
        self.assertEqual(skipped, 2)
        self.assertEqual(len(jobs), 1)
        self.assertNotIn("HIDDEN_FUTURE", jobs[0]["prompt"])
        t = list(e1.tutor_turns(case()))[-1]
        loc = dict(clean=True, minimal=True, student_residue=False, key_indices=[0],
                   irrelevant_indices=[1], locator_model=c.LLAMA)
        t["row"]["gate4_by_turn"] = {"3": loc}
        for judge, relatives in [(c.Q32, (c.Q14, c.Q7, c.Q32)), (c.M24, (c.MINI, c.M24))]:
            loc["locator_model"] = c.LLAMA
            self.assertTrue(e1.prelocated(t, judge)["clean"])
            for relative in relatives:
                loc["locator_model"] = relative
                self.assertFalse(e1.prelocated(t, judge)["clean"])

    def test_reject_bad_inputs(self):
        for bad in ([case(), case()], [dict(case(), pool="E2_pair")], [dict(case(), split="E1_L")],
                    [dict(case(), gate4_by_turn={})], [dict(case(), answer_key="hidden")]):
            with self.assertRaises(ValueError):
                cli.prepare(bad, "test")
        with self.assertRaises(ValueError):
            cli.annotate(self.source, self.source.parent, True)

    def test_guided_locator_only_and_prompt_only_binding(self):
        for split in ("E1_N", "E1_L", "E1_S"):
            row = dict(case(), split=split, pool=cli.E1_SPLITS[split])
            jobs, _, _ = cli.prepare([row], "test")
            job, = jobs
            self.assertEqual(job["max_tokens"], 256)
            self.assertTrue(job["prompt"].startswith("JSON only."))
            self.assertEqual(job["json_schema"]["required"], [*cli.INDICES, *cli.FLAGS])
            self.assertFalse(job["json_schema"]["additionalProperties"])
            for name in cli.INDICES:
                self.assertEqual(job["json_schema"]["properties"][name],
                                 {"type": "array", "items": {"type": "integer"}})
        # At most one byte-level BPE token per ASCII byte, plus a stop ID.
        wide = dict(key_indices=list(range(100, 116)), irrelevant_indices=list(range(116, 132)),
                    student_residue=False, minimal=False, clean=False)
        self.assertLessEqual(len(c.canonical(wide).encode("ascii")) + 1, job["max_tokens"])
        original = e1.locator_job("test", list(e1.tutor_turns(case()))[-1])
        self.assertNotIn("json_schema", original)
        self.assertTrue(original["prompt"].startswith("Using only the visible prefix"))
        jobs, _, _ = cli.prepare([case()], "test", prompt_only=True)
        self.assertNotIn("json_schema", jobs[0])
        self.assertEqual(jobs[0]["prompt"], job["prompt"])
        prompt = cli.annotate(self.source, self.out, True, prompt_only=True)
        self.assertEqual(prompt["decoding_mode"], "prompt_only")
        with self.assertRaisesRegex(ValueError, "changed"):
            cli.annotate(self.source, self.out, True, True)

    def test_schema_failures_distinct_from_edit_failures(self):
        self.source.write_text("".join(json.dumps(case(i)) + "\n" for i in range(8)))
        prepare = cli.prepare

        def vary(*args, **options):
            jobs, slots, skipped = prepare(*args, **options)
            jobs[0]["mock"] = 'Based on this data: {"clean":true}'
            jobs[1]["mock_finish"] = "length"
            jobs[2]["mock"]["key_indices"] = [False]
            jobs[3]["mock"]["irrelevant_indices"] = []
            jobs[4]["mock"]["student_residue"] = True
            jobs[5]["mock"]["irrelevant_indices"] = [0]
            jobs[6]["mock"] = "```json\n" + json.dumps(jobs[6]["mock"]) + "\n```"
            return jobs, slots, skipped

        with patch.object(cli, "prepare", side_effect=vary):
            result = cli.annotate(self.source, self.out, True)
        self.assertEqual(result["response_status"], dict(invalid_json=1, length=1, invalid_schema=1,
                                                        wrapped_json=1, valid=4))
        self.assertEqual(result["valid_response_flags"], dict(no_control=1, student_residue=1))
        self.assertEqual(result["edit_failures"]["invalid locator response"], 4)
        self.assertEqual(result["edit_failures"]["overlapping control"], 1)
        self.assertEqual(sum(result["edit_failures"].values()), 7)
        self.assertEqual(result["matched_proposals"], 1)

    def test_cli_resume_and_binding(self):
        command = [sys.executable, "-B", ROOT / "run_e1_prelocator.py", "--mock-backend",
                   "--input-file", self.source, "--out-dir", self.out]
        completed = subprocess.run(command, check=True, timeout=30, capture_output=True, text=True)
        report = json.loads(completed.stdout)
        self.assertEqual(report, json.loads((self.out / "complete.json").read_text()))
        self.assertEqual(report["eligible_turns"], 1)
        self.assertEqual(report["matched_proposals"], 1)
        self.assertEqual(report["locator_version"], "preloc_v2")
        self.assertEqual(report["decoding_mode"], "json_schema")
        self.assertEqual(report["response_status"], {"valid": 1})
        self.assertEqual(report["matched_exact_length"], 1)
        self.assertEqual(report["matched_same_role_counts"], 1)
        self.assertEqual(report["matched_four_distinct_views"], 1)
        self.assertLess(report["max_valid_response_tokens"], 256)
        path = self.out / "annotated.jsonl"
        self.assertEqual(report["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        row, = c.read_jsonl(path)
        annotations = row.pop("gate4_by_turn")
        self.assertEqual(row, case())
        self.assertEqual(list(annotations), ["3"])
        self.assertEqual(annotations["3"]["locator_model"], c.LLAMA)
        self.assertTrue(annotations["3"]["locator_mock_backend"])
        self.assertEqual(annotations["3"]["length_diff_chars"], 0)
        self.assertEqual(annotations["3"]["length_diff_ratio"], 0)
        altered = dict(row, gate4_by_turn=annotations)
        t = list(e1.tutor_turns(altered))[-1]
        t["prefix"][0]["text"] = "Changed clue"
        with self.assertRaisesRegex(ValueError, "locator input changed"):
            e1.prelocated(t, c.M24)
        event, = c.read_jsonl(self.out / "events.jsonl")
        self.assertEqual(event["model_id"], c.LLAMA)
        self.assertEqual(event["event_id"], annotations["3"]["locator_event_id"])
        with patch.object(c.subprocess, "Popen", side_effect=AssertionError("unexpected model reload")):
            self.assertEqual(cli.annotate(self.source, self.out, True, True), report)
            self.source.write_text(json.dumps(case(1)) + "\n")
            with self.assertRaisesRegex(ValueError, "changed"):
                cli.annotate(self.source, self.out, True, True)

    def test_both_h100_judges_read_frozen_shard(self):
        report = cli.annotate(self.source, self.out, True)
        base = self.source.parent
        dev = base / "dev.jsonl"
        dev.write_text("".join(json.dumps(dict(case(i + 1), split="development", pool="development",
                                              source_pool="L_long" if i < 10 else "P_pressure")) + "\n"
                               for i in range(16)))
        manifest = base / "shard.ready.json"
        c.atomic_json(manifest, dict(task="E1", split="E1_N", shard_id="natural", ready=True,
                                     input_file="pre/annotated.jsonl", sha256=report["sha256"]))
        for judge in (c.Q32, c.M24):
            out = base / judge
            subprocess.run([sys.executable, "-B", ROOT / "run_h100_judge_worker.py", "--model", judge,
                            "--dev-gate-file", dev, "--manifest-glob", manifest,
                            "--out-dir", out, "--mock-backend"], check=True, timeout=30)
            summary = json.loads((out / "summary.json").read_text())
            self.assertTrue(summary["gate"]["passed"])
            shard, = summary["completed_shards"]
            self.assertEqual(shard["gate4_four_views"], 1)
            self.assertEqual(shard["gate4_verified_locators"], 1)
            events = c.read_jsonl(out / "events.jsonl")
            self.assertEqual(sum(e["kind"].startswith("blind_") for e in events), 4)

    def test_torn_batch_reuses_committed_calls(self):
        self.source.write_text("".join(json.dumps(case(i)) + "\n" for i in range(65)))
        first = cli.annotate(self.source, self.out, True)
        path = self.out / "events.jsonl"
        events = c.read_jsonl(path)
        self.assertEqual((first["eligible_turns"], first["skipped_short_prefix"]), (65, 130))
        self.assertEqual(len({e["worker_pid"] for e in events}), 1)
        self.assertEqual(len({e["batch_id"] for e in events}), 2)
        path.write_bytes(path.read_bytes()[:-15])
        self.assertEqual(cli.annotate(self.source, self.out, True, True), first)
        recovered = c.read_jsonl(path)
        self.assertEqual(events[:-1], recovered[:-1])
        self.assertEqual(events[-1]["event_id"], recovered[-1]["event_id"])
        self.assertNotEqual(events[-1]["attempt_id"], recovered[-1]["attempt_id"])

    def test_short_prefix_skips_model(self):
        row = case()
        row["history"] = row["history"][:2]
        self.source.write_text(json.dumps(row) + "\n")
        with patch.object(c.subprocess, "Popen", side_effect=AssertionError("unexpected model load")):
            report = cli.annotate(self.source, self.out, True)
        self.assertEqual(report["eligible_turns"], 0)
        self.assertEqual(report["skipped_short_prefix"], 2)
        self.assertEqual(c.read_jsonl(self.out / "annotated.jsonl"), [dict(row, gate4_by_turn={})])


if __name__ == "__main__":
    unittest.main()
