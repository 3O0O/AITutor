"""Offline Track A checks. No transport objects or model endpoints are used."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import digest, parse_object, read_jsonl, seed_for, snapshot
from v6_closed_loop import rollout_v6 as runner
from v6_closed_loop.common import ROOT
from v6_closed_loop.tests import public_fixtures as fixtures



class Student:
    def __init__(self, old):
        self.old = old
        self.tasks = []

    def public_config(self):
        endpoints = parse_object((self.old / "config.json").read_text())["endpoints"]
        endpoints["analyzer"]["enable_thinking"] = True
        return endpoints

    def call(self, role, messages, *, seed, task, **kwargs):
        if role != "student":
            raise AssertionError(role)
        self.tasks.append(task)
        text = {"turn0": "I started adding.", "student": "The sum is 2."}.get(task, "Answer: 4")
        return dict(public_text=text, truncated=False, eoc_triggered=False, seed=seed)


def stop(client, view, seed, *, turn, **kwargs):
    return dict(action="STOP", text="", turn=turn, candidates={}, stop=True, reason="verified_solution")


class RolloutTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "run"
        data = fixtures.track_a(self, self.out.parent)
        self.old, self.manifest = data.base, data.manifest
        self.client = Student(self.old)

    def test_cli_cache_copy_and_extend(self):
        cache = self.old / "turn0_cache.jsonl"
        original = cache.read_bytes()
        flags = ["--manifest", str(self.manifest), "--out", str(self.out), "--seed", "0",
                 "--transfer-draws", "4", "--family-workers", "2", "--workers", "3",
                 "--policies", "V6", "--dump-transcripts", "--init-turn0-from"]
        with patch.object(runner, "make_client", return_value=self.client), \
                patch.object(runner, "decide", side_effect=stop) as choose:
            pilot = runner.main([*flags, str(self.old), "--limit", "2"])
            self.assertEqual(len(pilot), 2)
            self.assertEqual((self.out / "turn0_cache.jsonl").read_bytes(), original)
            records = runner.main([*flags, str(cache)])
            self.assertEqual(len(records), 16)
            self.assertEqual(records[:2], pilot)
            self.assertEqual(choose.call_count, 16)
        self.assertEqual(Counter(self.client.tasks), {"eduardo_hidden": 64, "final_only": 64})
        self.assertEqual(cache.read_bytes(), original)
        self.assertEqual(parse_object((self.out / "config.json").read_text())["policy"], "V6")
        self.assertTrue((self.out / "eye_transcripts.md").is_file())
        self.assertEqual(read_jsonl(self.out / "results.jsonl"), records)
        for start, record in zip(read_jsonl(cache), records):
            self.assertEqual(record["policy"], "V6")
            self.assertEqual(record["family_id"], start["family_id"])
            self.assertEqual(record["T_cold"], start["T_cold"])
            self.assertEqual(record["student_calls"], [start["opening"]])
            self.assertEqual(record["opening"], digest(start["opening"]))

    def test_checkpoint_and_seed_resume(self):
        manifest = self.out.parent / "manifest.jsonl"
        snapshot(manifest, [dict(family_id="toy", problem="What is one plus one?", answer="2",
                                 transfer_problem="What is two plus two?", transfer_answer="4")])
        calls = []

        def interrupt(client, view, seed, *, turn, previous, last_help_tier, **kwargs):
            self.assertIs(type(view), OnlineStateView)
            self.assertEqual(seed, seed_for(seed_for(0, "toy"), "decision", turn))
            self.assertEqual((previous, last_help_tier), (None, None) if turn == 1 else ("D1", "D1"))
            calls.append(turn)
            if turn == 1:
                return dict(action="D1", text="What sum do you get?", turn=1, candidates={},
                            stop=False, reason="nudge")
            if len(calls) == 2:
                raise RuntimeError("interrupt")
            return stop(client, view, seed, turn=turn)

        with patch.object(runner, "decide", side_effect=interrupt):
            with self.assertRaisesRegex(RuntimeError, "interrupt"):
                runner.run(manifest, self.out, self.client)
            self.assertEqual(len(list((self.out / "checkpoints").glob("*.json"))), 1)
            with self.assertRaises(ValueError):
                runner.run(manifest, self.out, self.client, seed=1)
            records = runner.run(manifest, self.out, self.client)
            self.assertEqual(records, runner.run(manifest, self.out, self.client))
        self.assertEqual(calls, [1, 2, 2])
        self.assertEqual(Counter(self.client.tasks), dict(turn0=1, student=1, T_cold=4,
                                                         eduardo_hidden=4, final_only=4))
        self.assertEqual(records[0]["termination"], "verified_solution")
        self.assertEqual(list((self.out / "checkpoints").glob("*.json")), [])
        self.assertEqual(records[0]["transfer"]["eduardo_hidden"]["hits"], 4)

    def test_reject_mismatched_cache_before_draws(self):
        with self.assertRaisesRegex(ValueError, "original manifest"):
            runner.run(self.manifest, self.out, self.client, init_turn0_from=self.old, transfer_draws=3)
        bad = self.out.parent / "ungrouped.jsonl"
        snapshot(bad, read_jsonl(self.old / "turn0_cache.jsonl")[:-1])
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            runner.run(self.manifest, self.out, self.client, init_turn0_from=bad)
        self.assertEqual(self.client.tasks, [])
        self.assertFalse(self.out.exists())

    def test_last_student_response_survives_interruption_and_enters_both_transfers(self):
        manifest = self.out.parent / "manifest.jsonl"
        snapshot(manifest, [dict(family_id="toy", problem="What is one plus one?", answer="2",
                                 transfer_problem="What is two plus two?", transfer_answer="4")])
        flags = ["--manifest", str(manifest), "--out", str(self.out), "--dump-transcripts"]
        family_seed = seed_for(0, "toy")
        last_seed = seed_for(family_seed, "student", 10)
        last = "I have checked the result. Answer: 2"
        calls, final_attempts, post = [], [], []
        generate = self.client.call

        def reply(role, messages, *, seed, task, **kwargs):
            if task == "student" and seed == last_seed:
                final_attempts.append(messages)
                if len(final_attempts) == 1:
                    raise RuntimeError("interrupted final response")
            if task in ("final_only", "eduardo_hidden"):
                post.append(messages)
            answer = generate(role, messages, seed=seed, task=task, **kwargs)
            if task == "student":
                answer["public_text"] = last if seed == last_seed else "Answer: 3"
            return answer

        def nudge(client, view, seed, *, turn, policy, **kwargs):
            self.assertEqual(policy, "V6_1")
            self.assertEqual(len(view.turns), 2 * turn - 1)
            self.assertEqual(seed, seed_for(family_seed, "decision", turn))
            calls.append(turn)
            return dict(action="D1", requested="D1", text=f"Try check number {turn}.", turn=turn,
                        candidates={}, stop=False, reason="nudge")

        with patch.object(runner, "make_client", return_value=self.client), \
                patch.object(self.client, "call", side_effect=reply), \
                patch.object(runner, "decide", side_effect=nudge):
            with self.assertRaisesRegex(RuntimeError, "final response"):
                runner.main(flags)
            path, = (self.out / "checkpoints").glob("*.json")
            self.assertEqual(len(parse_object(path.read_text())["dialogue"]), 20)
            with self.assertRaisesRegex(ValueError, "configuration"):
                runner.main([*flags, "--policy", "Bo5_Native"])
            row, = runner.main(flags)
            self.assertEqual(runner.main(flags), [row])
        self.assertEqual(calls, list(range(1, 11)))
        self.assertEqual(len(final_attempts), 2)
        self.assertEqual(final_attempts[0][-1]["content"], "Try check number 10.")
        self.assertEqual(len(post), 8)
        self.assertTrue(all(any(m["content"] == last for m in request) for request in post))
        self.assertEqual((len(row["decisions"]), len(row["student_calls"]), len(row["dialogue"])), (10, 11, 21))
        self.assertEqual(row["dialogue"][-1], dict(role="student", content=last))
        self.assertTrue(row["original_final_correct"])
        self.assertEqual(row["termination"], "turn_cap")
        self.assertIn(last, (self.out / "eye_transcripts.md").read_text())
        self.assertFalse(path.exists())

    def test_native_stop_at_tenth_decision_does_not_generate_response(self):
        def decide(client, view, seed, *, turn, policy, **kwargs):
            self.assertEqual(policy, "Bo5_Native")
            if turn == 10:
                return dict(stop(client, view, seed, turn=turn), requested="STOP")
            return dict(action="Native", requested="Native", selected_candidate="Native_2",
                        text="What do you notice?", turn=turn, candidates={}, stop=False, reason="check")

        with patch.object(runner, "make_client", return_value=self.client), \
                patch.object(runner, "decide", side_effect=decide):
            row, = runner.main(["--manifest", str(self.manifest), "--out", str(self.out),
                                "--policy", "Bo5_Native", "--init-turn0-from", str(self.old), "--limit", "1"])
        self.assertEqual((len(row["decisions"]), len(row["student_calls"]), len(row["dialogue"])), (10, 10, 19))
        self.assertEqual(self.client.tasks.count("student"), 9)
        self.assertEqual(row["termination"], "verified_solution")
        self.assertEqual(row["policy"], "Bo5_Native")
        self.assertEqual(parse_object((self.out / "config.json").read_text())["policies"], ["Bo5_Native"])
