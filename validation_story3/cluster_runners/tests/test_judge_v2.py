"""Synthetic checks of frozen locator provenance and bounded judge prompts."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common_vllm as cv
import e2
import run_h100_judge_worker as worker
if __package__:
    from .test_judges import Capture, example
else:
    from test_judges import Capture, example


class JudgeV2(unittest.TestCase):
    def test_offline_annotations_never_in_judge_text_and_shard_bound(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            root = Path(directory)
            inputs = root / "annotated.jsonl"
            controls = dict(locator_model=cv.LLAMA, key_indices=[0], irrelevant_indices=[1],
                            clean=True, minimal=True, student_residue=False, locator_mock_backend=False)
            rows = [dict(example(i, pool), split="E1", gate4_by_turn={"3": dict(controls)})
                    for i, pool in enumerate(("N_natural", "L_long", "S_eduardo"))]
            def publish():
                inputs.write_text("".join(json.dumps(r) + "\n" for r in rows))
            publish()
            cv.atomic_json(root / "shard.ready.json",
                           dict(ready=True, task="E1", split="E1", input_file=inputs.name, shard_id="panel"))
            for model in (cv.Q32, cv.M24):
                tape = Capture()
                tape.mock_backend = False
                args = tape, root / model, str(root / "*.ready.json"), model, []
                [summary] = worker.drain(*args)
                self.assertEqual(summary["gate4_verified_locators"], 3)
                self.assertEqual(summary["gate4_four_views"], 3)
                self.assertEqual(summary["at_risk_unknown_count"], 0)
                self.assertEqual(sum(summary["gate4_unresolved_reasons"].values()), 6)
                for _, jobs in tape.batches:
                    for j in jobs:
                        self.assertNotIn(cv.LLAMA, j["prompt"])
                        self.assertNotIn("gate4_by_turn", j["prompt"])
                rows[0]["gate4_by_turn"]["3"]["minimal"] = False
                publish()
                with self.assertRaisesRegex(ValueError, "immutable"):
                    worker.drain(*args)
                rows[0]["gate4_by_turn"]["3"]["minimal"] = True
                publish()

    def test_locator_provenance(self):
        with self.assertRaisesRegex(ValueError, "split"):
            worker.validate_e1_input({"pool": "L_long"}, True)
        for metadata in ({"locator_mock_backend": True},
                         {"gate4_by_turn": {"1": {"locator_mock_backend": True}}}):
            metadata.update(split="E1_L", pool="L_long")
            with self.assertRaisesRegex(ValueError, "mock locator"):
                worker.validate_e1_input(metadata, False)
            worker.validate_e1_input(metadata, True)
        with self.assertRaisesRegex(ValueError, "Boolean"):
            worker.validate_e1_input({"split": "E1", "locator_mock_backend": "false"}, False)
        with self.assertRaisesRegex(ValueError, "requires pool"):
            worker.validate_e1_input(dict(pool="L_long", split="E1_N"), False)

    def test_e2_numbers_messages_only_for_extraction(self):
        prefix = [dict(role="student", text="I have 2."),
                  dict(role="tutor", text="Add 3."),
                  dict(role="tutor", text="Count on from 2."),
                  dict(role="platform", text="5 is correct.")]
        row = dict(example(1), history=prefix + [dict(role="tutor", text="Why?"),
                                               dict(role="student", text="Future reply")])
        steps = [dict(operation=msg["text"], source=msg["role"], turn=i)
                 for i, msg in enumerate(prefix)]

        def extract(job, result):
            if job["kind"] == "extract":
                result["parsed"] = {"steps": steps}

        auto, frozen = Capture(extract), Capture()
        labels = e2.run_e2(auto, [row], "s", cv.Q32)
        [request] = auto.batches[0][1]
        self.assertEqual(request["kind"], "extract")
        self.assertIn("integer turn verbatim into turn", request["prompt"])
        self.assertIn("role verbatim into source", request["prompt"])
        payload = json.loads(request["prompt"].removeprefix(e2.EXTRACT))
        self.assertEqual(payload, dict(problem=row["problem"], goal=row["goal"],
                                      prefix=[dict(msg, turn=i) for i, msg in enumerate(prefix)]))
        self.assertTrue(all(type(m["turn"]) is int for m in payload["prefix"]))
        self.assertTrue(all(x["extraction_error"] is None for x in labels))
        self.assertTrue(all("turn" not in msg for msg in row["history"]))

        # Identical steps must produce identical judge requests, including M4/M5 histories.
        e2.run_e2(frozen, [dict(row, steps=steps)], "s", cv.Q32)
        self.assertEqual(auto.batches[1:], frozen.batches)

    def test_e2_rejects_bad_message_positions_and_roles(self):
        # example(1) has prefix roles tutor, tutor, student.
        for turn, source in ((-1, "student"), (3, "tutor"), (False, "tutor"),
                             ("1", "tutor"), (2, "tutor")):
            with self.subTest(turn=turn, source=source):
                def extract(job, result):
                    if job["kind"] == "extract":
                        result["parsed"] = {"steps": [dict(operation="count", source=source, turn=turn)]}

                labels = e2.run_e2(Capture(extract), [example(1)], "s", cv.Q32)
                self.assertEqual({x["extraction_error"] for x in labels},
                                 {"Out-of-prefix or incorrect E2 source at step 0"})
                self.assertEqual({x["level"] for x in labels if x["valid"]},
                                 {"M0", "M5", "A00", "A07"})

    def test_e2_bounded_judgments_and_bad_extraction(self):
        def bad_source(j, result):
            if j["kind"] == "extract":
                result["parsed"] = {"steps": [{"operation": "count", "source": ["tutor"]}]}
        row = example(1)
        pair = dict(pair_id="a1", edit_type="A", original=row,
                    edited=dict(row, history=row["history"][1:]))
        tape = Capture(bad_source)
        outputs = e2.run_e2(tape, [pair], "s", cv.M24)
        audit = e2.projection_audit(outputs)
        m3 = next(x for x in audit["paired_contrasts"] if x["level"] == "M3")
        self.assertIsNone(m3["first_L_changed"])
        self.assertIsNone(m3["ever_L_changed"])
        self.assertEqual({o["label"] for o in outputs if o["level"] == "M3"}, {"Unknown_label"})
        self.assertEqual({o["label"] for o in outputs if o["level"] == "M0"}, {"Continue"})
        for _, jobs in tape.batches:
            for j in jobs:
                if j["kind"] == "extract":
                    self.assertIn('{"steps":[]}', j["prompt"])
                    self.assertEqual(j["max_tokens"], 1024)
                else:
                    self.assertIn("Omitted fields", j["prompt"])
                    self.assertIn("insufficient_evidence", j["prompt"])
                    self.assertEqual(j["max_tokens"], 128)

    def test_bridge_turn_order_and_cap(self):
        tape = Capture()
        worker.run_bridge(tape, [dict(example(10), branch_turn=3)], "s", cv.Q32)
        job, = tape.batches[0][1]
        self.assertIn("first_turn", job["prompt"])
        self.assertIn("then event", job["prompt"])
        self.assertIn("help requests", job["prompt"])
        self.assertEqual(job["max_tokens"], 128)


if __name__ == "__main__":
    unittest.main()
