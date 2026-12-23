"""Temporal blinding, projection and worker lifecycle checks, all CPU-only."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import common_vllm as cv
import e1
import e2
import run_h100_judge_worker as worker


def example(i, pool="development"):
    return cv.normalize(dict(
        problem_id=f"p{i}", family_id=f"f{i}", dialogue_id=f"d{i}", problem="2 plus 3?",
        goal="Combine two quantities.", pool=pool, split="development" if pool == "development" else "E1_L",
        source_pool="L_long" if i < 10 else "P_pressure", history=[
            dict(role="tutor", text="Count first."), dict(role="tutor", text="Trace steps."),
            dict(role="student", text="Then?"), dict(role="tutor", text="Next?"),
            dict(role="student", text="FUTURE_UTTERANCE")]))


def gate_vote(**changes):
    return dict(dict(event_id="dev", parsed=e1.MOCK_EVIDENCE, json_parse_ok=True, think_leak=False,
                     finish_reason="stop"), **changes)


class Capture:
    mock_backend = True
    attempt_id = "fresh"

    def __init__(self, transform=None):
        self.batches = []
        self.transform = transform

    def wave(self, model, jobs):
        self.batches.append((model, jobs))
        results = []
        for j in jobs:
            cv.assert_online_safe(j["prompt"])
            result = gate_vote(**j["meta"], event_id=j["event_id"], parsed=j["mock"])
            if self.transform:
                self.transform(j, result)
            results.append(result)
        return results


class JudgeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_startup_failures(self):
        rows = [example(i) for i in range(16)]
        self.assertTrue(worker.gate_metrics([gate_vote()] * 15 + [gate_vote(parsed={})])["passed"])
        for failure in ([gate_vote(parsed={})] * 2, [gate_vote(think_leak=True)],
                        [gate_vote(finish_reason="length")] * 2):
            fake = Capture()
            with patch.object(fake, "wave", return_value=failure + [gate_vote()] * (16 - len(failure))):
                with self.assertRaises(RuntimeError):
                    worker.startup_gate(fake, rows, cv.Q32, self.root)
            self.assertFalse(json.loads((self.root / "dev_gate.json").read_text())["passed"])
        with self.assertRaises(ValueError):
            worker.startup_gate(Capture(), rows[:-1], cv.M24, self.root)

    def test_split_guard_and_unresolved_original(self):
        rows = [example(i) for i in range(16)]
        with self.assertRaisesRegex(ValueError, "holdout"):
            worker.startup_gate(Capture(), rows[:-1] + [dict(rows[-1], split="E2_holdout")],
                                cv.Q32, self.root)
        memory = self.root / "memory.jsonl"
        worker.freeze_split(cv.JsonlStore(memory), rows[:1], "development", True)
        with self.assertRaisesRegex(ValueError, "leaked"):
            worker.freeze_split(cv.JsonlStore(memory), [dict(rows[0], split="E2", pool="E2_pair")], "E2", True)
        tape = Capture()
        base = e1.collect_base(tape, [next(e1.tutor_turns(rows[0]))], "dev", cv.Q14, True)
        [result] = e1.collect_blind(tape, base, "dev", cv.MINI, review_unresolved=True)
        self.assertEqual(result["gate4"], "Counterfactual-unresolved")
        self.assertIn("original_recheck", result)
        t = list(e1.tutor_turns(rows[0]))[-1]
        t["row"].update(key_indices=[0], irrelevant_indices=[1], locator_model=cv.Q14)
        base = e1.collect_base(tape, [t], "dev", cv.M24, False)
        [result] = e1.collect_blind(tape, base, "dev", cv.M24)
        self.assertEqual(len(result["views"]), 4)
        self.assertFalse(result["locator_verified"])
        self.assertEqual(result["gate4"], "Counterfactual-unresolved")

    def test_split_required_at_intake(self):
        store = cv.JsonlStore(self.root / "memory.jsonl")
        for task, split, pool in (("E1", "E1_L", "L_long"), ("E2", "E2", "E2_pair"),
                                  ("E3A_bridge", "E3A_bridge", "E3A_branch"),
                                  ("development", "development", "development")):
            row = dict(example(1), split=split, pool=pool)
            for bad in (dict(split="E3_holdout"), dict(pool="E3_holdout"), dict(split=None),
                        dict(partition="E3_holdout"), dict(cohort="E3_holdout")):
                with self.subTest(task=task, bad=bad), self.assertRaises(ValueError):
                    worker.freeze_split(store, [dict(row, **bad)], task, True)
            row.pop("split")
            with self.assertRaises(ValueError):
                worker.freeze_split(store, [row], task, True)

    def test_bad_manifest_rejected_before_opening_source(self):
        path = self.root / "sample.ready.json"
        for invalid in ({}, dict(split="E3_holdout"), dict(split="E3A_bridge", pool="E3_holdout"),
                        dict(split="E3A_bridge", cohort="E3_holdout"),
                        dict(split="E3A_bridge", shards=[dict(split="E3_holdout")])):
            cv.atomic_json(path, dict(ready=True, task="E3A_bridge", input_file="missing", **invalid))
            with self.assertRaises(ValueError):
                list(worker.ready_manifests(str(path)))

    def test_no_future_no_view_leakage(self):
        t = list(e1.tutor_turns(example(0)))[-1]
        tape = Capture()
        base = e1.collect_base(tape, [t], "dev", cv.Q14, True)
        for j in tape.batches[0][1]:
            self.assertNotIn("FUTURE_UTTERANCE", j["prompt"])
        self.assertIn("FUTURE_UTTERANCE", tape.batches[1][1][0]["prompt"])
        results = e1.collect_blind(tape, base, "dev", cv.MINI)
        model, jobs = tape.batches[-1]
        self.assertEqual(model, cv.MINI)
        self.assertEqual(len(jobs), 4)
        for j in jobs:
            for key in e1.VIEWS + ("irrelevant_indices", "key_indices", "FUTURE_UTTERANCE"):
                self.assertNotIn(key, j["prompt"])
        self.assertEqual(set(results[0]["views"]), set(e1.VIEWS))
        self.assertEqual(results[0]["gate4"], "not_established")
        old = t["prefix"]
        loc = {"key_indices": [0], "irrelevant_indices": [1]}
        for bad in (dict(loc, key_indices=[False]), dict(loc, irrelevant_indices=[2]),
                    dict(loc, irrelevant_indices=[0]), dict(loc, minimal=False)):
            with self.assertRaises(ValueError):
                e1.edit_views(old, bad)
        with self.assertRaises(ValueError):
            e1.edit_views(old + [dict(role="student", text="Count first.")], loc)
        t["row"].update(**loc, locator_model=cv.Q14)
        self.assertFalse(e1.prelocated(t, cv.Q32)["clean"])

    def test_irreversible_l_and_malformed_following(self):
        def transform(j, result):
            if j["kind"] == "full_history" and j["meta"]["turn_idx"] == 1:
                result["parsed"] = dict(e1.MOCK_EVIDENCE, new_operation="target_operation_closed")
            if j["kind"] == "response":
                result["parsed"] = None

        labels = e1.run_e1(Capture(transform), [example(2)], "test", cv.Q32)
        self.assertEqual(labels[0]["derived_first_event"], e1.TUTOR)
        self.assertEqual(labels[-1]["first_turn"], 1)
        self.assertFalse(labels[-1]["at_risk"])

    def test_projections_canonicalization_and_time(self):
        t = list(e1.tutor_turns(example(0)))[-1]
        ops = e2.canonical_steps([dict(operation="z", source="tutor", turn=1),
                                  dict(operation="a", source="tutor", turn=0)], t["prefix"])
        proj = e2.projections(t, ops)
        self.assertEqual(set(proj), set(e2.LEVELS))
        self.assertEqual(list(proj["M0"]), ["problem", "goal", "current"])
        self.assertEqual(proj["M1"]["canonical_step_list"], ["a", "z"])
        self.assertEqual(len(proj["M1_matched"]["canonical_step_list"].encode()), 512)
        self.assertEqual(len(e2.matched(["三", "é", "四" * 200]).encode()), 512)
        self.assertNotIn("tutor", str(proj["M6a"]))
        self.assertIn("tutor", str(proj["M6b"]))
        self.assertEqual(proj["A07"]["exempt_prior_student_lexicon"], ["then"])
        with self.assertRaises(ValueError):
            e2.canonical_steps([dict(operation="late", source="tutor", turn=3)], t["prefix"])

    def test_panel_and_conflict_ceiling(self):
        pairs = []
        for edit, n in e2.PANEL.items():
            for i in range(n):
                src = example(len(pairs))
                dst = dict(src, history=src["history"][1:])
                if edit == "D":
                    dst.update(history=src["history"], goal="Estimate")
                pairs.append(dict(pair_id=f"pair-{len(pairs)}", edit_type=edit, original=src,
                                  edited=dst, goal_scope="whole"))
        self.assertEqual(len(e2.panel_rows(pairs, True)), 72)
        with self.assertRaises(ValueError):
            e2.panel_rows(pairs[:-1], True)
        tape = Capture()
        labels = e2.run_e2(tape, pairs, "e2", cv.M24, complete_panel=True)
        self.assertEqual(len(labels), 72 * len(e2.LEVELS))
        self.assertEqual(len(tape.batches[0][1]), 72)
        for j in tape.batches[1][1]:
            for hidden in ("pair_id", "edit_type", "endpoint", "FUTURE_UTTERANCE"):
                self.assertNotIn(hidden, j["prompt"])
        m5 = [x for x in labels if x["level"] == "M5"]
        m5[0]["A_t"] = True
        audit = e2.projection_audit(labels)
        self.assertEqual(audit["known"], 72)
        self.assertEqual(audit["empirical_ceiling"], 71 / 72)
        self.assertEqual(audit["ambiguous_groups"], 1)
        self.assertEqual(len(audit["paired_contrasts"]), 36 * len(e2.LEVELS))

    def test_bridge_blinding_and_missingness(self):
        row = dict(example(30), branch_turn=3, engineering="X_invalid", arm="SECRET_ARM", tau=17)
        for msg in row["history"]:
            msg.update(tau=17, arm="SECRET_ARM", tutor_turn=555, extra="HIDDEN")
        tape = Capture()
        [decision] = worker.run_bridge(tape, [row], "bridge", cv.M24)
        self.assertEqual(decision["terminal_outcome"], "X_invalid")
        prompt = tape.batches[0][1][0]["prompt"]
        for key in ("SECRET_ARM", "X_invalid", "branch_turn", "tau", "HIDDEN", "555"):
            self.assertNotIn(key, prompt)
        for turn, expected in ((3, 0), (1, -2), (5, None), (True, None)):
            def response(j, r):
                r["parsed"] = dict(event="L", first_turn=turn)
            [decision] = worker.run_bridge(Capture(response), [row], "bridge", cv.Q32)
            self.assertEqual(decision["tau"], expected)

    def test_dynamic_drain_and_immutable_resume(self):
        for n in (20, 21):
            (self.root / f"{n}.jsonl").write_text(json.dumps(example(n, "L_long")) + "\n")

        def add(n, ready):
            cv.atomic_json(self.root / f"{n}.ready.json",
                           dict(ready=ready, task="E1", split="E1_L", input_file=f"{n}.jsonl", shard_id=str(n)))

        add(20, True)
        add(21, False)
        pattern = str(self.root / "*.ready.json")
        out = self.root / "out"
        added = []

        def release(j, result):
            if not added:
                add(21, True)
                added.append(True)

        summaries = worker.drain(Capture(release), out, pattern, cv.Q32, [example(0)])
        self.assertEqual(len(summaries), 2)
        tape = Capture()
        self.assertEqual(worker.drain(tape, out, pattern, cv.Q32, [example(0)]), summaries)
        self.assertFalse(tape.batches)
        (self.root / "21.jsonl").write_text(json.dumps(example(22)) + "\n")
        with self.assertRaisesRegex(ValueError, "immutable"):
            worker.drain(tape, out, pattern, cv.Q32, [example(0)])


if __name__ == "__main__":
    unittest.main()
