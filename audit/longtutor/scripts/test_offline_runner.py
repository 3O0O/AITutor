"""Run with the audit venv's python -B. All responses are synthetic and sockets are blocked."""
import os
import sys

# Prompt hashes depend on the seed at interpreter startup. Use an allowlisted
# child environment so even library imports cannot consult the caller's keys.
if __name__ == "__main__" and sys.argv[1:2] != ["--offline-child"]:
    os.execve(sys.executable, [sys.executable, "-B", __file__, "--offline-child", *sys.argv[1:]],
              {"PATH": os.defpath, "HOME": "/private/tmp", "PYTHONHASHSEED": "42"})
if __name__ == "__main__":
    del sys.argv[1]

import hashlib
import io
import json
from collections import Counter
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
import re
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
REAL_ENV = ROOT.parents[1] / ".local-config"


def offline_only(event, args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise AssertionError(f"Offline suite blocked {event}")
    if event == "open" and isinstance(args[0], (bytes, str)):
        path = os.fsdecode(args[0])
        if path.endswith(".local-config") and Path(path).resolve() == REAL_ENV:
            raise AssertionError("Offline suite blocked the workspace .local-config")


sys.addaudithook(offline_only)
import build_error_dossier as dossier
import run_baseline as runner

TUTOR = "deepseek-v3.2"
JUDGE = "gemini-3-flash-preview"
OPENROUTER_TUTOR = "deepseek/deepseek-v3.2"
OPENROUTER_JUDGE = "google/gemini-3-flash-preview"
BASE_URL = "https://offline.invalid/v1"
SCORE_KEYS = ("history_score", "strategy_score", "coherence_score", "comprehension_score", "overall_score")


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def response(value, status=200):
    r = runner.requests.Response()
    r.status_code = status
    r._content = json.dumps(value, ensure_ascii=False).encode()
    r.encoding = "utf-8"
    return r


class FrozenFixture:
    def __init__(self):
        manifest = rows(ROOT / "frozen/dev60.manifest.jsonl")
        features = rows(ROOT / "frozen/dev60.features.jsonl")
        golds = rows(ROOT / "frozen/dev60.tests.jsonl")
        self.keys = [entry["_key"] for entry in manifest]
        self.gold_by_prompt = {entry["prompt_sha256"]: gold for entry, gold in zip(manifest, golds)}
        self.stratum = {key: bool(re.search(r"question_\d+-image_\d+", sample["question_info"]))
                        for key, sample in zip(self.keys, features)}
        self.failures = {next(k for k in self.keys if self.stratum[k] == marker) for marker in (False, True)}

    def prediction(self, gold):
        fail = gold["_key"] in self.failures
        diag = gold["diagnosis"]
        if fail:
            diag = next(label for label in runner.tutor.strategy_MAP if label != diag)
        answers = [item["answer"] for item in gold["memory"]]
        answers[0] = "synthetic paraphrase for the semantic judge"
        if fail:
            answers[1] = "synthetic incorrect reasoning"
        return {"diagnosis": diag, "strategy": runner.tutor.strategy_MAP[diag],
                "content": "Synthetic teaching excerpt.", "reason": "Synthetic tutor rationale.",
                "memory": [{"id": f"Q{i}", "answer": ans} for i, ans in enumerate(answers, 1)]}


class OfflineRunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FrozenFixture()

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.tmp = Path(self.stack.enter_context(tempfile.TemporaryDirectory(dir="/private/tmp")))
        self.run = self.tmp / "run"
        self. envfile = self.tmp / ".local-config"
        self.fixture_value = "offline-credential-for-tests-only"
        self. env = {"OPENAI_API_KEY": self.fixture_value, "OPENAI_BASE_URL": BASE_URL + "/",
                    "OPENROUTER_API_KEY": self.fixture_value, "PYTHONHASHSEED": "42",
                    "PATH": os.defpath, "HOME": "/private/tmp"}
        self.stack.enter_context(patch.object(os, "environ", self. env))
        self.stack.enter_context(patch.object(runner, "ENV_PATH", self. envfile))
        self.stack.enter_context(patch.object(socket, "socket", side_effect=AssertionError("Blocked socket")))
        self.stack.enter_context(patch.object(time, "sleep"))
        self.log = io.StringIO()
        self.stack.enter_context(redirect_stdout(self.log))
        self.stack.enter_context(redirect_stderr(self.log))
        self.tutor_effort = None
        self.tutor_cap = 3000
        self.calls = []
        self.gets = []
        self.current_key = None
        self.modify_response = lambda stage, data: response(data)

        def post(session, url, **kwargs):
            return self.reply(session, url, kwargs["json"])
        self.stack.enter_context(patch.object(runner.requests.Session, "post", post))

        def get(session, url, **kwargs):
            self.gets.append(url)
            self.assertEqual(url, "https://openrouter.ai/api/v1/key")
            return response({"data": {"limit": 1, "limit_remaining": 1, "limit_reset": None,
                                      "include_byok_in_limit": True}})
        self.stack.enter_context(patch.object(runner.requests.Session, "get", get))

    def tearDown(self):
        self.assertTrue(self.fixture_value not in self.log.getvalue(), "Fixture credential escaped to console")
        for path in self.tmp.rglob("*"):
            if path.is_file() and path != self. envfile:
                self.assertTrue(self.fixture_value.encode() not in path.read_bytes(),
                                f"Fixture credential escaped to {path.name}")

    def invoke(self, *extra, provider="chatanywhere", limit=1):
        pair = (TUTOR, JUDGE) if provider == "chatanywhere" else (OPENROUTER_TUTOR, OPENROUTER_JUDGE)
        runner.main(["--execute", "--provider", provider, "--approve-tutor", pair[0],
                     "--approve-judge", pair[1], "--limit", str(limit), "--run-dir", str(self.run), *extra])

    def reply(self, session, url, payload):
        self.assertTrue(session.trust_env)
        self.assertTrue((self.run / "PARTIAL").is_file())
        self.assertFalse((self.run / "COMPLETE").exists())
        model = payload["model"]
        if "/" not in model:
            fields = {"model", "messages", "temperature", "max_tokens", "response_format"}
            if model in runner.MODELS["chatanywhere"]["tutor"] and self.tutor_effort is not None:
                fields.add("reasoning_effort")
                self.assertEqual(payload["reasoning_effort"], self.tutor_effort)
            self.assertEqual(set(payload), fields)
            self.assertEqual(url, self. env.get("OPENAI_BASE_URL", "https://provider.invalid/v1").rstrip("/") +
                             "/chat/completions")
        else:
            self.assertEqual(url, "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(payload["temperature"], 0.0)
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        messages = payload["messages"]
        if model in (TUTOR, OPENROUTER_TUTOR, "gpt-5-mini", "gemini-2.5-flash"):
            prompt_hash = hashlib.sha256(json.dumps(messages, ensure_ascii=False,
                                                     separators=(",", ":")).encode()).hexdigest()
            gold = self.data.gold_by_prompt[prompt_hash]
            self.current_key = gold["_key"]
            self.assertEqual(payload["max_tokens"], self.tutor_cap)
            stage = "tutor"
            obj = self.data.prediction(gold)
            suffix = "-20251201"
        else:
            self.assertEqual(payload["max_tokens"], 2500)
            question = messages[-1]["content"]
            if question.startswith("TASK:"):
                stage = "semantic"
                # This deliberately accepts unequal diagnosis labels to test
                # official semantic accuracy versus raw-label dossier flags.
                obj = {"match": not question.startswith("TASK:memory:Multi-session Reasoning")}
            else:
                stage = "teaching"
                obj = dict(zip(SCORE_KEYS, (2 if self.current_key in self.data.failures else 4, 4, 3, 5, 5)))
                obj["reason"] = "Synthetic judge rationale."
            suffix = "-20251217"
        self.calls.append((self.current_key, stage))
        # Judge replies omit total_tokens to exercise prompt + completion accounting.
        usage = {"prompt_tokens": 10, "completion_tokens": 3}
        if stage == "tutor":
            usage["total_tokens"] = 13
        data = {"model": model + suffix, "id": f"mock-{len(self.calls)}", "usage": usage,
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(obj, ensure_ascii=False)}}]}
        return self.modify_response(stage, data)

    def test_tutor_reasoning_effort_and_cap(self):
        self.tutor_effort, self.tutor_cap = "low", 4096
        self.run = self.tmp / "runs" / f"dev60-gpt-5-mini-effort-low__judge-{JUDGE}"
        options = ["--tutor-reasoning-effort", "low", "--tutor-max-tokens", "4096"]
        (self.tmp / "prompt_stats.json").symlink_to(ROOT / "prompt_stats.json")
        with patch.object(runner, "ROOT", self.tmp):
            runner.main(["--execute", "--approve-tutor", "gpt-5-mini", "--approve-judge", JUDGE,
                         "--limit", "1", *options])
        protocol = json.loads((self.run / "protocol.json").read_text())
        self.assertEqual(protocol["tutor_reasoning_effort"], "low")
        self.assertEqual(protocol["tutor_output_cap"], 4096)
        for flag, value, field in (("--tutor-reasoning-effort", "medium", "tutor_reasoning_effort"),
                                   ("--tutor-max-tokens", "3000", "tutor_output_cap")):
            with self.subTest(flag=flag), self.assertRaisesRegex(runner.HaltRun, field):
                self.invoke("--resume", "--approve-tutor", "gpt-5-mini", *options, flag, value)

    def test_dry_run_and_explicit_approval(self):
        with patch.object(runner, "load_env", side_effect=AssertionError("Dry run opened .local-config")):
            runner.main(["--run-dir", str(self.run)])
        self.assertIn("Verified 60 frozen joined records", self.log.getvalue())
        self.assertIn("Model requests: 0", self.log.getvalue())
        for approval in ([], ["--approve-tutor", TUTOR], ["--approve-judge", JUDGE],
                         ["--approve-tutor", OPENROUTER_TUTOR, "--approve-judge", JUDGE]):
            with self.subTest(approval=approval), self.assertRaises((runner.HaltRun, SystemExit)):
                runner.main(["--execute", "--run-dir", str(self.run), *approval])
        for limit in (0, 61):
            with self.subTest(limit=limit), self.assertRaises((runner.HaltRun, SystemExit)):
                self.invoke(limit=limit)
        self.assertFalse(self.run.exists())
        self.assertEqual(self.calls, [])

    def test_env_precedence_comments_and_quotes(self):
        self. envfile.write_text(f"# comment\n\nexport OPENAI_API_KEY='{self.fixture_value}#file' # tail\n"
                                'OPENAI_BASE_URL="https://example.invalid/v1" # inline\n'
                                "OPENROUTER_API_KEY=fixture-router # inline\nIGNORE_ME=unused\n")
        del self. env["OPENROUTER_API_KEY"], self. env["OPENAI_BASE_URL"]
        runner.load_env(self. envfile)
        self.assertTrue(self. env["OPENAI_API_KEY"] == self.fixture_value)
        self.assertTrue(self. env["OPENROUTER_API_KEY"] == "fixture-router")
        self.assertEqual(self. env["OPENAI_BASE_URL"], "https://example.invalid/v1")
        self.assertNotIn("IGNORE_ME", self. env)
        del self. env["OPENAI_API_KEY"]
        runner.load_env(self. envfile)
        self.assertTrue(self. env["OPENAI_API_KEY"] == self.fixture_value + "#file")

    def test_execute_uses_fixture_dotenv_and_reported_total(self):
        del self. env["OPENAI_API_KEY"], self. env["OPENAI_BASE_URL"]
        self. envfile.write_text(f'export OPENAI_API_KEY="{self.fixture_value}"\nOPENAI_BASE_URL={BASE_URL}\n')

        def metered(stage, data):
            data["usage"]["total_tokens"] = 17
            return response(data)

        self.modify_response = metered
        self.invoke()
        self.assertEqual(self.check_complete(1)["usage_ledger"]["total_tokens"], 17 * len(self.calls))

    def test_locked_resume_and_final_jsonl_delimiter(self):
        self.invoke()
        before = list(self.calls)
        with runner.locked_directory(self.run, True), self.assertRaises(runner.HaltRun):
            self.invoke("--resume", limit=2)
        self.assertEqual(before, self.calls)
        for name in ("requests", "grades", "predictions"):
            path = self.run / f"{name}.jsonl"
            path.write_bytes(path.read_bytes().removesuffix(b"\n"))
        self.invoke("--resume", limit=2)
        self.check_complete(2)
        self.assertEqual(len(rows(self.run / "requests.jsonl")), len(self.calls))

    def test_staged_resume_metrics_and_dossier(self):
        self.invoke()
        self.check_complete(1)
        self.assertEqual(self.gets, [])
        first_calls = list(self.calls)
        self.assertEqual(set(k for k, _ in first_calls), {self.data.keys[0]})
        dossier.main(["--run-dir", str(self.run)])
        first_pair = json.loads((self.run / "error_dossier.json").read_text())["pairs"][0]
        self.assertIsNone(first_pair["success"])
        self.invoke("--resume", limit=60)
        summary = self.check_complete(60)
        self.assertEqual(Counter(k for k, stage in self.calls if stage == "tutor"), Counter(self.data.keys))
        self.assertNotIn(self.data.keys[0], [k for k, _ in self.calls[len(first_calls):]])
        self.assertEqual(summary["memory"]["correct"], 178)
        self.assertEqual(summary["diagnosis"]["acc"], 1)
        self.assertAlmostEqual(summary["paper_four_dimension_mean"], (58 * 16 + 2 * 14) / 240)
        for stratum in summary["stratified_by_image_marker"].values():
            self.assertEqual(stratum["count"], 30)
            for name, exact, semantic in (("IE", 0, 30), ("MR", 29, 29), ("HC", 30, 30)):
                task = stratum["task1"][name]
                self.assertEqual((task["exact_correct"], task["semantic_correct"]), (exact, semantic))
                self.assertEqual((task["exact_accuracy"], task["semantic_accuracy"]),
                                 (round(exact / 30, 3), round(semantic / 30, 3)))
            self.assertEqual(stratum["task2"]["accuracy"], 1)
            self.assertLess(stratum["task2"]["macro_f1"], 1)
            self.assertAlmostEqual(stratum["task3"]["history_score"], (2 + 29 * 4) / 30)
            self.assertEqual(stratum["task3"]["overall_score"], 5)
        cm = summary["diagnosis_confusion_matrix"]
        self.assertEqual(cm["rows"], ["RF", "CG", "PE", "TD"])
        self.assertEqual(cm["columns"], ["RF", "CG", "PE", "TD", "OTHER"])
        self.assertEqual(sum(sum(row.values()) for row in cm["matrix"].values()), 60)
        self.assertEqual(sum(row[label] for label, row in cm["matrix"].items()), 58)
        for label, values in cm["per_class"].items():
            if label == "OTHER":
                self.assertEqual((values["tp"], values["pred"], values["gold"]), (0, 0, 0))
                continue
            row = cm["matrix"][label]
            tp = row[label]
            pred = sum(cells[label] for cells in cm["matrix"].values())
            self.assertAlmostEqual(values["precision"], tp / pred)
            self.assertAlmostEqual(values["recall"], tp / sum(row.values()))
            self.assertAlmostEqual(values["f1"], 2 * tp / (pred + sum(row.values())))
        requests = rows(self.run / "requests.jsonl")
        for request in requests:
            expected = TUTOR + "-20251201" if request["role"] == "tutor" else JUDGE + "-20251217"
            self.assertEqual(request["model"], expected)
        self.assertEqual(len(requests), len(self.calls))
        ledger = summary["usage_ledger"]
        for role in ("tutor", "judge"):
            n = sum((stage == "tutor") == (role == "tutor") for _, stage in self.calls)
            self.assertEqual(ledger[role]["request_count"], n)
            self.assertEqual(ledger[role]["prompt_tokens"], n * 10)
            self.assertEqual(ledger[role]["completion_tokens"], n * 3)
            self.assertEqual(ledger[role]["total_tokens"], n * 13)
        self.assertEqual(ledger["total_tokens"], 13 * len(self.calls))
        self.assertGreaterEqual(ledger["elapsed_seconds"], 0)

        dossier.main(["--run-dir", str(self.run)])
        result = json.loads((self.run / "error_dossier.json").read_text())
        self.assertEqual(result["summary"]["total_graded"], 60)
        self.assertEqual(result["summary"]["priority_group_1_counts"], {"pure_text": 1, "image_placeholder": 1})
        self.assertEqual({p["failure"]["_key"] for p in result["pairs"]}, self.data.failures)
        markdown = (self.run / "error_dossier.md").read_text()
        self.assertIn("Pure-Text", markdown)
        self.assertIn("Image-Placeholder", markdown)
        self.assertIn("- [ ] ①数据/缺图  [ ] ②工程/提示  [ ] ③评分器  [ ] ④结构性瓶颈", markdown)
        for pair in result["pairs"]:
            f, s = pair["failure"], pair["success"]
            self.assertEqual((f["IE"], f["MR"], f["HC"], f["diag_correct"]), (True, False, True, False))
            self.assertEqual((s["IE"], s["MR"], s["diag_correct"]), (True, True, True))
            self.assertEqual(s["has_image_marker"], f["has_image_marker"])
            self.assertEqual(s["diagnosis"]["gold"], f["diagnosis"]["gold"])
            self.assertEqual(f["content_scores"]["reason"], "Synthetic judge rationale.")
            self.assertIn(f["_key"], markdown)
            self.assertIn(str(f["uid"]), markdown)
        self.assertIn("Synthetic teaching excerpt.", markdown)
        self.assertIn("Synthetic tutor rationale.", markdown)
        dossier.main(["--run-dir", str(self.run), "--max-failures", "1", "--out-md", str(self.tmp / "one.md"),
                      "--out-json", str(self.tmp / "one.json")])
        self.assertEqual(len(json.loads((self.tmp / "one.json").read_text())["pairs"]), 1)
        self.assertTrue((self.tmp / "one.md").exists())
        before = list(self.calls)
        artifacts = [self.run / name for name in ("COMPLETE", "summary.json", "protocol.json",
                                                   "predictions.jsonl", "grades.jsonl", "requests.jsonl")]
        before_mtimes = [path.stat().st_mtime_ns for path in artifacts]
        with patch.object(runner, "load_env", side_effect=AssertionError("Complete run opened .local-config")):
            self.invoke("--resume", limit=60)
        self.assertEqual([path.stat().st_mtime_ns for path in artifacts], before_mtimes)
        self.assertFalse((self.run / "PARTIAL").exists())
        self.assertEqual(self.calls, before)
        self.assertEqual(self.gets, [])

    def check_complete(self, n):
        self.assertTrue((self.run / "COMPLETE").is_file())
        self.assertFalse((self.run / "PARTIAL").exists())
        for name in ("predictions", "grades"):
            self.assertEqual([r["_key"] for r in rows(self.run / f"{name}.jsonl")], self.data.keys[:n])
        summary = json.loads((self.run / "summary.json").read_text())
        self.assertEqual(summary["content"]["scored"], summary["samples"])
        self.assertEqual(summary["samples"], n)
        self.assertEqual(summary["memory"]["total"], n * 3)
        return summary

    def test_dossier_individual_failure_modes_and_ie_filter(self):
        golds = {gold["_key"]: gold for gold in self.data.gold_by_prompt.values()}
        mr_only, diag_only, history_only, excluded, success = self.data.keys[:5]
        def responses(stage, data):
            key = self.current_key
            gold = golds[key]
            if stage == "tutor":
                diag = gold["diagnosis"]
                if key == diag_only:
                    diag = next(label for label in runner.tutor.strategy_MAP if label != diag)
                obj = {"memory": [{"id": f"Q{i}", "answer": q["answer"]} for i, q in enumerate(gold["memory"], 1)],
                       "diagnosis": diag, "strategy": runner.tutor.strategy_MAP[diag],
                       "content": "Mode fixture content", "reason": "Mode fixture rationale"}
                if key == mr_only:
                    obj["memory"][1]["answer"] = "incorrect MR"
                if key == excluded:
                    obj["memory"][0]["answer"] = "incorrect IE"
            elif stage == "semantic":
                obj = {"match": False}
            else:
                obj = dict.fromkeys(SCORE_KEYS, 4)
                obj.update(history_score=2 if key in (history_only, excluded) else 4, reason="Mode fixture grade")
            data["choices"][0]["message"]["content"] = json.dumps(obj)
            return response(data)
        self.modify_response = responses
        self.invoke(limit=5)
        dossier.main(["--run-dir", str(self.run)])
        result = json.loads((self.run / "error_dossier.json").read_text())
        self.assertEqual(result["summary"]["failure_modes"], {"MR": 1, "diagnosis": 1, "history": 1})
        self.assertEqual({p["failure"]["_key"] for p in result["pairs"]}, {mr_only, diag_only, history_only})
        self.assertTrue(all(p["success"]["_key"] == success for p in result["pairs"]))

    def test_protocol_and_checkpoint_corruption(self):
        self.invoke()
        before = list(self.calls)
        with self.assertRaises(runner.HaltRun):
            self.invoke()
        protocol_file = self.run / "protocol.json"
        protocol = json.loads(protocol_file.read_text())
        for name in ("commit", "slice_seed", "python_hash_seed", "provider", "tutor", "judge", "inputs_sha256",
                     "temperature", "tutor_output_cap", "judge_output_cap"):
            with self.subTest(name=name):
                protocol_file.write_text(json.dumps({**protocol, name: "tampered"}))
                with self.assertRaises(runner.HaltRun):
                    self.invoke("--resume", limit=2)
        protocol_file.unlink()
        with self.assertRaises(runner.HaltRun):
            self.invoke("--resume", limit=2)
        protocol_file.write_text(json.dumps(protocol))
        ledger_path = self.run / "requests.jsonl"
        original_ledger = ledger_path.read_bytes()
        ledger = rows(ledger_path)
        del ledger[-1]["usage"]
        ledger_path.write_text("".join(json.dumps(r) + "\n" for r in ledger))
        with self.assertRaises(runner.HaltRun):
            self.invoke("--resume")
        ledger_path.write_bytes(original_ledger)
        for name in ("grades", "predictions"):
            path = self.run / (name + ".jsonl")
            original = path.read_bytes()
            for bad in (b"", original * 2, original + b'{"truncated":', b'{}\n'):
                with self.subTest(name=name, fault=bad[-13:]):
                    path.write_bytes(bad)
                    with self.assertRaises(runner.HaltRun):
                        self.invoke("--resume", limit=2)
            path.write_bytes(original)
        self.assertEqual(self.calls, before)

    def test_invalid_responses_never_commit_or_retry(self):
        # These mutate exactly one field of an otherwise valid wire response.
        invalid = [("tutor", "content", "{broken"), ("tutor", "content", "{}"),
                   ("tutor", "model", "unrelated-model"),
                   ("tutor", "finish_reason", "length"), ("semantic", "content", '{"match": 1}'),
                   ("semantic", "envelope", "{bad-http-json"), ("teaching", "finish_reason", "length"),
                   ("tutor", "usage", None), ("semantic", "model", JUDGE + "-nothinking-20251217"),
                   ("teaching", "content", json.dumps({**dict.fromkeys(SCORE_KEYS, 4), "reason": "invalid scale",
                                                        "history_score": 6}))]
        for i, (stage, field, value) in enumerate(invalid):
            with self.subTest(stage=stage, field=field, value=value):
                self.run = self.tmp / f"invalid-{i}"
                self.calls.clear()
                def corrupt(kind, data):
                    if stage == kind:
                        if field == "content":
                            data["choices"][0]["message"]["content"] = value
                        elif field == "finish_reason":
                            data["choices"][0][field] = value
                        elif field == "envelope":
                            reply = response({})
                            reply._content = value.encode()
                            return reply
                        else:
                            data[field] = value
                    return response(data)
                self.modify_response = corrupt
                with self.assertRaises(runner.HaltRun):
                    self.invoke("--max-tutor-calls", "5")
                self.assertEqual(self.calls[-1][1], stage)
                self.assertEqual(sum(kind == stage for _, kind in self.calls), 1)
                self.check_partial(0)

    def check_partial(self, completed):
        self.assertTrue((self.run / "PARTIAL").is_file())
        self.assertFalse((self.run / "COMPLETE").exists())
        self.assertFalse((self.run / "summary.json").exists())
        self.assertEqual(len(rows(self.run / "predictions.jsonl")), completed)
        self.assertEqual(len(rows(self.run / "grades.jsonl")), completed)

    def test_transient_retries_and_persistent_http_halts(self):
        for i, fault in enumerate((429, 503, runner.requests.Timeout, runner.requests.ConnectionError, 401)):
            with self.subTest(fault=fault):
                self.calls.clear()
                self.run = self.tmp / f"retry-{i}"
                def reject(kind, data):
                    if isinstance(fault, int):
                        return response({}, status=fault)
                    raise fault(self.fixture_value)
                self.modify_response = reject
                with self.assertRaises(runner.HaltRun):
                    self.invoke("--max-tutor-calls", "4")
                self.assertEqual(len(self.calls), 1 if fault == 401 else 3)
                self.check_partial(0)
        self.assertIn("retry", self.log.getvalue().lower())
        for i, (cap, retries) in enumerate(((1, 2), (4, 0))):
            with self.subTest(cap=cap, retries=retries):
                self.run = self.tmp / f"retry-cap-{i}"
                self.calls.clear()
                self.modify_response = lambda kind, data: response({}, 429)
                with self.assertRaises(runner.HaltRun):
                    self.invoke("--max-tutor-calls", str(cap), "--retries", str(retries))
                self.assertEqual(len(self.calls), 1)
                self.check_partial(0)
        self.run = self.tmp / "recover"
        self.calls.clear()
        self.modify_response = lambda kind, data: response({}, 429) if len(self.calls) == 1 else response(data)
        self.invoke("--max-tutor-calls", "2")
        self.assertEqual(sum(kind == "tutor" for _, kind in self.calls), 2)
        self.check_complete(1)

    def test_call_and_token_breakers(self):
        for i, (extra, tutors, judges, completed) in enumerate([
            (["--max-tutor-calls", "1"], 1, 4, 1),
            (["--max-judge-calls", "1"], 1, 1, 0),
            (["--max-total-tokens", "5"], 1, 0, 0),
        ]):
            with self.subTest(extra=extra):
                self.run = self.tmp / f"cap-{i}"
                self.calls.clear()
                with self.assertRaises(runner.HaltRun):
                    self.invoke(*extra, limit=2)
                self.assertEqual(sum(stage == "tutor" for _, stage in self.calls), tutors)
                self.assertEqual(sum(stage != "tutor" for _, stage in self.calls), judges)
                self.check_partial(completed)
                if completed:
                    # A partial run may also lack a request log (e.g. an exported run).
                    (self.run / "requests.jsonl").unlink()
                    dossier.main(["--run-dir", str(self.run)])
                    item = json.loads((self.run / "error_dossier.json").read_text())
                    self.assertEqual(item["summary"]["total_graded"], 1)
                    self.assertIsNone(item["pairs"][0]["success"])
        self.run = self.tmp / "cumulative"
        self.invoke()
        before = list(self.calls)
        with self.assertRaises(runner.HaltRun):
            self.invoke("--resume", "--max-total-tokens", "25", limit=2)
        self.assertEqual(self.calls, before)

    def test_interrupted_item_reuses_valid_responses(self):
        with self.assertRaises(runner.HaltRun):
            self.invoke("--max-judge-calls", "1")
        self.check_partial(0)
        self.assertEqual([stage for _, stage in self.calls], ["tutor", "semantic"])
        self.invoke("--resume")
        self.check_complete(1)
        self.assertEqual([stage for _, stage in self.calls], ["tutor", "semantic", "semantic", "semantic", "teaching"])

    def test_final_response_crosses_token_cap(self):
        # All five mock replies report 13 tokens. The last teaching grade
        # crosses 64, so completing the run needs renewed token allowance.
        with self.assertRaises(runner.HaltRun):
            self.invoke("--max-total-tokens", "64")
        self.assertEqual(len(self.calls), 5)
        self.assertEqual(self.calls[-1][1], "teaching")
        self.check_partial(0)
        last = rows(self.run / "requests.jsonl")[-1]
        self.assertTrue(last["valid"])
        self.invoke("--resume", "--max-total-tokens", "66")
        summary = self.check_complete(1)
        self.assertEqual(len(self.calls), 5)
        self.assertEqual(summary["usage_ledger"]["total_tokens"], 65)

    def test_error_response_usage_counts_before_retry(self):
        # An error with reported usage can exhaust the allowance by itself.
        self.modify_response = lambda stage, data: response({"usage": {"prompt_tokens": 10, "completion_tokens": 3},
                                                               "error": self.fixture_value}, 429)
        with self.assertRaises(runner.HaltRun):
            self.invoke("--max-total-tokens", "13", "--max-tutor-calls", "3")
        self.check_partial(0)
        self.assertEqual(len(self.calls), 1)
        failed, = rows(self.run / "requests.jsonl")
        self.assertEqual(failed["http_status"], 429)
        self.assertEqual(failed["usage"]["prompt_tokens"], 10)
        self.assertEqual(failed["usage"]["completion_tokens"], 3)
        self.modify_response = lambda stage, data: response(data)
        self.invoke("--resume")
        summary = self.check_complete(1)
        self.assertEqual(summary["usage_ledger"]["total_tokens"], 78)
        self.assertEqual(summary["usage_ledger"]["tutor"]["request_count"], 2)

    def test_reflected_credential_never_enters_artifacts(self):
        for escaped in (False, True):
            with self.subTest(escaped=escaped):
                self.run = self.tmp / f"reflection-{escaped}"
                self.calls.clear()
                def echo(stage, data):
                    message = data["choices"][0]["message"]
                    obj = json.loads(message["content"])
                    obj["reason"] = self.fixture_value
                    body = json.dumps(obj)
                    if escaped:
                        body = body.replace(self.fixture_value, "".join(f"\\u{ord(c):04x}" for c in self.fixture_value))
                    message["content"] = body
                    return response(data)
                self.modify_response = echo
                with self.assertRaises(runner.HaltRun):
                    self.invoke()
                self.assertEqual(len(self.calls), 1)
                self.check_partial(0)
                row, = rows(self.run / "requests.jsonl")
                self.assertNotIn("content", row)
                self.assertFalse(row["valid"])

    def test_prepared_request_preserves_bearer_and_proxy(self):
        post = runner.requests.Session.post
        proxy = self. env["HTTPS_PROXY"] = "http://offline-proxy.invalid:4321"
        def inspect_prepared(session, url, **kwargs):
            prepared = session.prepare_request(runner.requests.Request("POST", url))
            self.assertTrue(prepared.headers.get("Authorization") == "Bearer " + self.fixture_value)
            settings = session.merge_environment_settings(url, {}, False, True, None)
            self.assertEqual(settings["proxies"].get("https"), proxy)
            return post(session, url, **kwargs)
        with patch.object(runner.requests.sessions, "get_netrc_auth", return_value=("fixture-user", "fixture-password")), \
                patch.object(runner.requests.Session, "post", inspect_prepared):
            self.invoke()
        self.check_complete(1)

    def test_openrouter_cap_when_supplied_and_chatanywhere_default_url(self):
        del self. env["OPENAI_BASE_URL"]
        self.invoke("--budget-usd", "1", provider="openrouter")
        self.check_complete(1)
        self.assertEqual(self.gets, ["https://openrouter.ai/api/v1/key"])
        self.run = self.tmp / "default-url"
        self.invoke()
        self.check_complete(1)
        self.assertEqual(len(self.gets), 1)

    def test_additional_approved_models_and_snapshot_forms(self):
        for tutor, judge in (("gpt-5-mini", JUDGE), ("gemini-2.5-flash", JUDGE + "-nothinking")):
            self.run = self.tmp / tutor
            def variant(stage, data):
                data["model"] = tutor + ":snapshot" if stage == "tutor" else judge
                return response(data)
            self.modify_response = variant
            runner.main(["--execute", "--approve-tutor", tutor, "--approve-judge", judge,
                         "--limit", "1", "--run-dir", str(self.run)])
            self.check_complete(1)
        self.run = self.tmp / "openrouter"
        def openrouter_suffix(stage, data):
            data["model"] = data["model"].split("/", 1)[1]
            return response(data)
        self.modify_response = openrouter_suffix
        self.invoke(provider="openrouter")
        self.check_complete(1)
        self.assertFalse(self.gets)


if __name__ == "__main__":
    unittest.main(verbosity=2)
