"""Offline integration checks for Stage 3 provider fallback, request identity, and replay."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import run_stage3_longtutor as runner
import stage3_transport as transport


def response(status, data):
    return Mock(status_code=status, **{"json.return_value": data})


def completed(model, content='{"answer":"ok"}', tokens=8):
    return response(200, {"id": "test-response", "model": model,
                          "usage": {"prompt_tokens": tokens-2, "completion_tokens": 2, "total_tokens": tokens},
                          "choices": [{"finish_reason": "stop", "message": {"content": content}}]})


def verify_answer(obj):
    runner.require(obj.keys() == {"answer"} and obj["answer"] == "ok", "Unexpected test answer")


class Stage3TransportTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        for method in ("socket.socket.connect", "socket.socket.connect_ex", "socket.getaddrinfo",
                       "requests.sessions.Session.send"):
            stack.enter_context(patch(method, side_effect=AssertionError("Offline test attempted network access")))
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory(
            prefix="stage3_test_", dir=Path(__file__).resolve().parent)))
        self.path = self.root / "requests.sqlite"
        self.db = transport.new_store(self.path)
        self.addCleanup(lambda: self.db.close())
        self.client = Mock()
        self.client.auth.key = "offline-fixture-credential"
        self.endpoint = "https://example.invalid/v1/chat/completions"
        self.args = SimpleNamespace(tutor_model="gpt-5-mini", judge_model="gemini-3-flash-preview",
            reasoning_effort="low", judge_reasoning_effort=None, retry_uncertain=False, retries=0,
            max_requests=30, max_total_tokens=100000, json_mode=True)
        self.messages = [{"role": "user", "content": "Return a JSON object."}]

    def call(self, stage="M2-Diag", *, run="experiment-a", key="u1", messages=None,
             endpoint=None, anchor_lock=None, validate=verify_answer):
        caller = transport.CachedCalls(self.db, self.client, endpoint or self.endpoint,
                                      self.args, run, runner.CAPS)
        return caller.for_item(key, anchor_lock)(stage, messages or self.messages, validate)

    def log(self):
        return self.db.execute("SELECT stage,status,json_mode,tokens FROM attempts ORDER BY id").fetchall()

    def test_fallback_on_explicit_json_rejection_once_per_model_and_endpoint(self):
        bad = response(400, {"error": {"param": "response_format", "message": "Unsupported parameter"}})
        self.client.post.side_effect = [bad, completed(self.args.tutor_model),
                                        completed(self.args.tutor_model), completed(self.args.judge_model)]
        self.assertEqual(self.call(), {"answer": "ok"})
        self.call(key="u2")
        self.call("teaching_judge")
        payloads = [c.kwargs["json"] for c in self.client.post.call_args_list]
        self.assertEqual([p.get("response_format") for p in payloads],
                         [{"type": "json_object"}, None, None, {"type": "json_object"}])
        self.assertTrue(all(p.get("reasoning_effort") == "low" for p in payloads[:3]))
        self.assertNotIn("reasoning_effort", payloads[-1])
        self.assertEqual([r[1] for r in self.log()], ["unsupported_json", "valid", "valid", "valid"])

    def test_unrelated_http_failure_does_not_trigger_fallback(self):
        self.client.post.return_value = response(401, {"error": {"message": "Invalid authorization"}})
        with self.assertRaises(runner.base.HaltRun):
            self.call()
        self.assertEqual(self.client.post.call_count, 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM unsupported_json").fetchone(), (0,))

    def test_native_openai_judge_budget_effort_and_proxy_identity(self):
        self.args.judge_model = "gpt-5-mini"
        self.args.judge_reasoning_effort = "low"
        self.client.post.return_value = completed(self.args.judge_model)
        self.call("diagnosis_judge", endpoint="https://api.openai.com/v1/chat/completions")
        native = self.client.post.call_args.kwargs["json"]
        self.assertEqual(native["max_completion_tokens"], runner.CAPS["diagnosis_judge"])
        self.assertEqual(native["reasoning_effort"], "low")
        self.assertNotIn("temperature", native)
        self.assertNotIn("max_tokens", native)
        self.call("diagnosis_judge")
        proxy = self.client.post.call_args.kwargs["json"]
        self.assertEqual(proxy["max_tokens"], runner.CAPS["diagnosis_judge"])
        self.assertEqual(proxy["temperature"], 0)
        self.assertEqual(proxy["reasoning_effort"], "low")

    def test_duplicate_completion_is_rejected_then_metered_and_replaced(self):
        self.args.retries = 1
        model = self.args.tutor_model
        self.client.post.side_effect = [completed(model, '{"answer":"x","answer":"ok"}'), completed(model)]
        result = self.call()
        self.assertEqual(self.log(), [("M2-Diag", "invalid_reply", 1, 8), ("M2-Diag", "valid", 1, 8)])
        self.assertEqual(self.call(), result)
        self.assertEqual(self.client.post.call_count, 2)

    def test_judge_switch_replays_tutor_and_uses_independent_judge(self):
        self.client.post.side_effect = lambda u, **k: completed(k["json"]["model"])
        self.call()
        self.call("teaching_judge")
        self.args.judge_model = "gemini-2.5-flash"
        self.call(run="judge-b")
        self.call("teaching_judge", run="judge-b")
        self.assertEqual(self.client.post.call_count, 3)
        self.assertEqual([c.kwargs["json"]["model"] for c in self.client.post.call_args_list],
                         ["gpt-5-mini", "gemini-3-flash-preview", "gemini-2.5-flash"])
        self.args.tutor_model = "deepseek-chat"
        self.args.reasoning_effort = None
        self.call(run="other-tutor")
        self.assertNotIn("reasoning_effort", self.client.post.call_args.kwargs["json"])

    def test_cache_distinguishes_prompt_model_stage_episode_anchor_and_options(self):
        self.client.post.side_effect = lambda u, **k: completed(k["json"]["model"])
        self.call("M2-Teach", anchor_lock="11")
        self.call("M2-Teach", anchor_lock="11")
        self.call("M2-Teach", anchor_lock="12")
        self.call("M2-Diag")
        self.call("M2-Diag", key="u2")
        self.call("M2-Diag", messages=[{"role": "user", "content": "different prompt"}])
        self.call("M2-Diag", endpoint="https://elsewhere.invalid/v1/chat/completions")
        self.args.json_mode = False
        self.call("M2-Diag")
        self.assertNotIn("response_format", self.client.post.call_args.kwargs["json"])
        self.args.reasoning_effort = None
        self.call("M2-Diag")
        self.assertEqual(self.client.post.call_count, 8)

    def test_cached_reply_is_revalidated_after_reopening_database(self):
        self.client.post.return_value = completed(self.args.tutor_model)
        self.call()
        self.db.close()
        self.db = transport.new_store(self.path)
        self.assertEqual(self.call(), {"answer": "ok"})
        with self.assertRaises(runner.base.HaltRun):
            self.call(validate=lambda _: runner.require(False, "new schema failed"))
        self.assertEqual(self.client.post.call_count, 1)

    def test_lost_response_and_process_interrupt_require_explicit_uncertain_retry(self):
        for key, error, expected_status in (("timeout", runner.base.requests.Timeout(), "unknown"),
                                            ("crash", KeyboardInterrupt(), "pending")):
            with self.subTest(key=key):
                self.args.retry_uncertain = False
                self.args.retries = 1
                self.client.post.side_effect = [error, completed(self.args.tutor_model)]
                with self.assertRaises((runner.base.HaltRun, KeyboardInterrupt)):
                    self.call(key=key)
                self.assertEqual(self.log()[-1][1], expected_status)
                before = self.client.post.call_count
                self.db.close()
                self.db = transport.new_store(self.path)
                with self.assertRaises(runner.base.HaltRun):
                    self.call(key=key)
                self.assertEqual(self.client.post.call_count, before)
                self.args.retry_uncertain = True
                self.assertEqual(self.call(key=key), {"answer": "ok"})
                self.assertEqual(self.client.post.call_count, before+1)

    def test_alternate_returned_model_and_unmetered_reply_are_rejected(self):
        self.args.retries = 2
        bad = completed(self.args.tutor_model).json()
        bad.pop("usage")
        self.client.post.side_effect = [completed("gpt-5"), response(200, bad)]
        for key in ("bad-model", "unmetered"):
            with self.assertRaises(runner.base.HaltRun):
                self.call(key=key)
            self.assertEqual(self.log()[-1][1], "provider_error")
        self.assertEqual(self.client.post.call_count, 2)

    def test_credential_reflection_redacts_persisted_response(self):
        reflected = completed(self.args.tutor_model, json.dumps({"answer":self.client.auth.key}))
        self.client.post.return_value = reflected
        with self.assertRaises(runner.base.HaltRun):
            self.call()
        self.assertEqual(self.log()[-1][1], "credential_reflected")
        self.assertNotIn(self.client.auth.key, str(self.db.execute("SELECT * FROM attempts").fetchall()))

    def _integration(self, arm):
        """One real frozen item, real grader, JSON parsing and disk lifecycle; mock only provider POST."""
        import os
        from stage3_projection import surrogate
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(runner, "OUTPUT", self.root / "stage3_run"))
        stack.enter_context(patch.dict(os. environ, {"OPENAI_API_KEY": "offline-fixture-credential"}))
        args = runner.parse_args(["--arm", arm, "--base-url", self.endpoint, "--execute"])
        gate = runner.sg.load_gate()
        item = next(it for it in runner.load_items(args.split) if runner.prepare_evidence(
            it[1], args.gate_mode, gate)["route"] == runner.m2.COMPARE_ROUTE)

        def fake_post(url, **kwargs):
            self.assertEqual(url, self.endpoint)
            payload = kwargs["json"]
            user = payload["messages"][-1]["content"]
            if user.startswith("GOLD:\n"):
                name = "teaching_judge"
            elif user.startswith("TASK:"):
                name = "memory_judge" if user.startswith("TASK:memory") else "diagnosis_judge"
            elif "selected_anchor_qid" in payload["messages"][0]["content"]:
                name = "M2-Teach" if "private_solution" in payload["messages"][0]["content"] else "M2-Diag"
            else:
                name = "R1" if args.arm.startswith("M2") else "B0"
            result = surrogate(name, payload["messages"])
            return completed(payload["model"], json.dumps(result, ensure_ascii=False))

        post = stack.enter_context(patch.object(runner.base.requests.Session, "post", side_effect=fake_post))
        return args, [item], gate, post

    def test_interrupted_after_accepted_calls_reconstructs_and_verifies_exports(self):
        args, items, gate, post = self._integration("B0")
        run = runner.run_path(args)
        with patch.object(runner, "_jsonl", side_effect=KeyboardInterrupt()), self.assertRaises(KeyboardInterrupt):
            runner.execute(args, items, gate, {})
        self.assertFalse((run / "COMPLETE").exists())
        self.assertGreater(post.call_count, 1)
        prior = post.call_count
        args.resume = True
        self.assertEqual(runner.execute(args, items, gate, {}), run)
        self.assertEqual(post.call_count, prior)
        marker = json.loads((run / "COMPLETE").read_bytes())
        self.assertEqual(marker["n"], 1)
        self.assertEqual(set(marker["exports"]), {"records.jsonl", "predictions.jsonl", "grades.jsonl", "summary.json"})
        for name, expected in marker["exports"].items():
            self.assertEqual(runner.sha(run / name), expected)
        self.assertEqual(runner.execute(args, items, gate, {}), run)
        with (run / "grades.jsonl").open("a") as out:
            out.write("{}\n")
        with self.assertRaises(runner.base.HaltRun):
            runner.execute(args, items, gate, {})
        self.assertEqual(post.call_count, prior)

    def test_empty_complete_marker_and_protocol_tampering_are_rejected(self):
        args, items, gate, post = self._integration("B0")
        run = runner.execute(args, items, gate, {})
        previous = post.call_count
        args.resume = True
        marker = run / "COMPLETE"
        original = marker.read_bytes()
        marker.write_text('{"exports":{},"n":0}\n')
        with self.assertRaises(runner.base.HaltRun):
            runner.execute(args, items, gate, {})
        marker.write_bytes(original)
        protocol = run / "protocol.json"
        payload = json.loads(protocol.read_bytes())
        payload["tutor_model"] = "altered-model"
        protocol.write_text(json.dumps(payload))
        with self.assertRaises(runner.base.HaltRun):
            runner.execute(args, items, gate, {})
        self.assertEqual(post.call_count, previous)

    def test_full_arm_source_replay_and_corrupted_pair_source(self):
        args, items, gate, post = self._integration("M2-v1.0")
        run = runner.execute(args, items, gate, {})
        previous = post.call_count
        args.arm = "M2-no-provenance"
        sources = runner.load_source(args, items, required=True)
        key = items[0][0]["_key"]
        paired = runner.execute(args, items, gate, sources)
        rows = runner.base.keyed_rows(paired / "records.jsonl")
        self.assertEqual(rows[key]["diag"], sources[key]["diag"])
        self.assertEqual(rows[key]["teach"]["selected_anchor_qid"], sources[key]["teach"]["selected_anchor_qid"])
        self.assertIn(post.call_count - previous, (1, 2))  # identical judge prompt can reuse its prior response
        with (run / "records.jsonl").open("a") as out:
            out.write("{}\n")
        before = post.call_count
        with self.assertRaises(runner.base.HaltRun):
            runner.load_source(args, items, required=True)
        self.assertEqual(before, post.call_count)

    def test_cross_judge_completed_runs_share_tutor_and_grade_each_judge(self):
        args, items, gate, post = self._integration("B0")
        first = runner.execute(args, items, gate, {})
        initial_requests = post.call_count
        args.judge_model = "gemini-2.5-flash"
        second = runner.execute(args, items, gate, {})
        self.assertNotEqual(first, second)
        self.assertEqual((first / "predictions.jsonl").read_bytes(), (second / "predictions.jsonl").read_bytes())
        self.assertNotEqual((first / "protocol.json").read_bytes(), (second / "protocol.json").read_bytes())
        later = post.call_args_list[initial_requests:]
        self.assertGreater(len(later), 0)
        self.assertTrue(all(c.kwargs["json"]["model"] == args.judge_model for c in later))
