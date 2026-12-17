"""CPU-only regression checks for HF prompt construction, decoding, checkpoints and exports."""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_stage3_longtutor_hub_gpu as hf
from stage3_projection import surrogate


class MockTokenizer:
    exact = True
    name = "mock chat tokenizer"

    def encode(self, messages):
        self.messages = messages
        return [1] * 40


class OfflineHFTests(unittest.TestCase):
    grade_item = staticmethod(hf.stage.grade_item)

    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.getaddrinfo",
                     "requests.sessions.Session.send", "run_stage3_longtutor.grade_item"):
            stack.enter_context(patch(name, side_effect=AssertionError(f"Unexpected call to {name}")))
        cls.gate = hf.stage.sg.load_gate()
        cls.hold = hf.stage.load_items("stage3_holdout")
        cls.soft = next(it for it in cls.hold if hf.evidence_for(
            "M2-soft", it[1], cls.gate)["route"] not in hf.stage.m2.BYPASS_LABELS)
        cls.bypass = next(it for it in cls.hold if hf.evidence_for(
            "M2-soft", it[1], cls.gate)["route"] in hf.stage.m2.BYPASS_LABELS)

    def opts(self, arm, out=None, **opts):
        return SimpleNamespace(**({"arm": arm, "skip_task1": arm.startswith("M2"), "split": "stage3_holdout",
                                   "model_id": hf.MODEL, "max_new_tokens": 512, "output_dir": out,
                                   "show_lengths": False, "max_validation_retries": hf.DEFAULT_VALIDATION_RETRIES} | opts))

    def test_latex_preserves_valid_and_unescaped_commands(self):
        raw = r'{"text":"\frac{2}{3}\times x \neq \sqrt{4} \right] \\text{ok} \u4e00\nnext"}'
        obj, audit = hf.parse_reply("输出：\n```json\n" + raw + "\n```")
        self.assertEqual(obj["text"], r"\frac{2}{3}\times x \neq \sqrt{4} \right] \text{ok} 一" + "\nnext")
        self.assertEqual(audit, {"json_repaired": True, "json_extracted": True})
        original = {"content": '“{foo}”\n"quoted" \\beta'}
        obj, audit = hf.parse_reply(json.dumps(original, ensure_ascii=False))
        self.assertEqual(original, obj)
        self.assertFalse(any(audit.values()))

    def test_bad_or_duplicate_json_fails_closed(self):
        for bad in ('[{ "x": 1 }]', '{"x":1,"x":2}', '{"x": {"x":2}', '{} {}', '{"number":NaN}'):
            with self.subTest(raw=bad), self.assertRaises(ValueError):
                hf.parse_reply(bad)

    def test_b0_uses_exact_official_messages_without_trimming(self):
        item = self.hold[0]
        tokenizer = MockTokenizer()
        messages = hf.stage.b0_messages(item[1], item[2])
        _, stats = hf.prepare_prompt("B0", messages, tokenizer, item, 100)
        self.assertEqual(tokenizer.messages, messages)
        self.assertEqual(hf.base.digest(messages), item[0]["prompt_sha256"])
        self.assertEqual(stats["trimmed_history_turns"], 0)

    def test_b0_trims_oldest_whole_turns_and_preserves_target_and_queries(self):
        item = self.hold[0]
        sample, gold = item[1:]
        messages = hf.stage.b0_messages(sample, gold)
        turns = sample["history_info"]
        class TurnCounter:
            def encode(inner, msgs):
                inner.messages = msgs
                return [0] * (10 + sum(t in msgs[-1]["content"] for t in turns))
        tokenizer = TurnCounter()
        _, stats = hf.prepare_prompt("B0", messages, tokenizer, item, 204)
        self.assertEqual(stats, {"original_prompt_tokens": 209, "prompt_tokens": 203, "trimmed_history_turns": 6})
        self.assertEqual(tokenizer.messages, hf.stage.b0_messages({**sample, "history_info": turns[6:]}, gold))
        self.assertEqual(len(sample["history_info"]), 199)
        with self.assertRaises(hf.base.HaltRun):
            hf.prepare_prompt("M2-Teach", messages, tokenizer, item, 204)

    def test_no_m2_judges_and_frozen_gate_counts(self):
        for arm in ("M2-soft", "M2-v1.0"):
            stats = hf.dry_run(self.opts(arm), self.hold, self.gate, MockTokenizer(), 32768)
            self.assertEqual(stats["generation_calls_projected"], 168)
            self.assertEqual(stats["stages"]["M2-Diag"]["calls"], 68)
            self.assertEqual(stats["stages"]["M2-Teach"]["calls"], 100)
            self.assertEqual(stats["routes"]["RF_BYPASS"], 16)
            self.assertEqual(stats["routes"]["CG_BYPASS"], 16)
            self.assertEqual((stats["api_calls"], stats["gpu_runs"]), (0, 0))
        full = hf.dry_run(self.opts("M2-soft", skip_task1=False), [self.soft], self.gate, MockTokenizer(), 32768)
        self.assertEqual(set(full["stages"]), {"R1", "M2-Teach", "M2-Diag"})

    def test_retry_once_only_for_malformed_json_and_honor_generation_window(self):
        tok = MockTokenizer()
        logs = []
        gen = Mock(side_effect=[("truncated", 5), ('{"value":"ok"}', 8)])
        call = hf.local_call(self.soft, tok, 55, 40, gen, logs)
        messages = [{"role": "user", "content": "source"}]
        self.assertEqual(call("M2-Diag", messages, lambda obj: None), {"value": "ok"})
        self.assertEqual([a["json_parse_ok"] for a in logs], [False, True])
        self.assertEqual([a["schema_ok"] for a in logs], [False, True])
        self.assertEqual([a["attempt_index"] for a in logs], [0, 1])
        self.assertEqual([a["max_new_tokens"] for a in logs], [15, 15])
        self.assertEqual(messages[-1]["content"], "source")
        self.assertEqual(tok.messages[-1]["content"], "source" + hf.CORRECTION)
        gen = Mock(return_value=("{", 1))
        with self.assertRaises(hf.base.HaltRun):
            hf.local_call(self.soft, tok, 55, 40, gen, [])("M2-Diag", messages, lambda obj: None)
        self.assertEqual(gen.call_count, 2)

    def test_m2_teach_repairs_current_question_citation_without_gold(self):
        entry, sample, gold = next(item for item in self.hold if item[0]["uid"] == "16585")
        gold = {**gold, "content": "HIDDEN_TEACHING [987654]", "reason": "HIDDEN_REASON",
                "strategy": "HIDDEN_STRATEGY", "diagnosis": "Transfer Deficit"}
        item = ({**entry, "diagnosis": gold["diagnosis"]}, sample, gold)
        evidence = hf.evidence_for("M2-soft", sample, self.gate)
        self.assertEqual(evidence["current_qid"], "1094")
        diag = surrogate("M2-Diag", hf.stage.diag_messages(sample, evidence))
        diag["selected_anchor_qid"] = "1336"
        teach_prompt = hf.stage.teach_messages(sample, diag, evidence)
        bad = {"selected_anchor_qid": "1336", "private_solution": "a", "key_condition_check": "b",
               "content": "看旧题[1094]。"}
        good = {**bad, "content": "看旧题[1336]。"}
        raw = json.dumps(bad, ensure_ascii=False)
        tok = MockTokenizer()
        gen = Mock(side_effect=[(json.dumps(diag), 42), (raw, 42), (json.dumps(good), 42)])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            hf.run_generation(self.opts("M2-soft", out), [item], self.gate, tok, 32768, gen, {})
            logs = hf.base.keyed_rows(out / "records.jsonl")[entry["_key"]]["attempts"]
            self.assertEqual([a["stage"] for a in logs], ["M2-Diag", "M2-Teach", "M2-Teach"])
            self.assertEqual([a["attempt_index"] for a in logs], [0, 0, 1])
            self.assertEqual([a["schema_ok"] for a in logs], [True, False, True])
            self.assertTrue(all(a["json_parse_ok"] is True for a in logs))
            self.assertEqual(logs[1]["error"], "Teaching citations must exactly match the selected anchor")
            self.assertEqual(logs[2]["retry_reason"], "validation")
            pred = hf.base.keyed_rows(out / "predictions.jsonl")[entry["_key"]]
            exported = {k: pred[k] for k in good}
            self.assertEqual(exported, good)
            hf.stage.validate_m2_teach(exported, diag, evidence)
            summary = hf.stage.read_artifact(out / "summary_offline.json")
            expected = {"validation_retry_attempts": 1, "validation_failed_attempts": 1,
                        "stage_calls_total": 2, "stage_calls_first_try_valid": 1,
                        "generation_attempts": 3, "malformed_json_attempts": 0}
            self.assertEqual({k: summary[k] for k in expected}, expected)
        self.assertEqual(tok.messages[:-1], teach_prompt[:-1])
        self.assertEqual(tok.messages[-1]["role"], "user")
        prefix = teach_prompt[-1]["content"] + "\n\n"
        self.assertTrue(tok.messages[-1]["content"].startswith(prefix))
        feedback = tok.messages[-1]["content"][len(prefix):]
        self.assertNotIn(raw, feedback)
        for expected in ("[1094]", "[1336]", "selected_anchor_qid", "当前题号",
                         "JSON", "LaTeX", "不要加代码围栏"):
            self.assertIn(expected, feedback)
        for secret in (gold["diagnosis"], gold["reason"], gold["strategy"], "HIDDEN_TEACHING", "987654"):
            self.assertNotIn(secret, feedback)

    def test_cli_exhausted_validation_retries_do_not_export_predictions(self):
        bad = {"selected_anchor_qid": None, "private_solution": "a", "key_condition_check": "b",
               "content": "看旧题[999999]和[777777]，再看[999999]。"}
        for flags, limit in (([], 3), (["--max-validation-retries", "0"], 0)):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                weights = root / "weights"
                weights.mkdir()
                (weights / "model.safetensors").write_bytes(b"mock local model")
                out = root / "run"
                tok = MockTokenizer()
                tok.directory = weights
                gen = Mock(return_value=(json.dumps(bad), 42))
                with patch.object(hf, "Tokenizer", return_value=tok), \
                        patch.object(hf, "GreedyModel", return_value=gen), \
                        patch.object(hf.stage, "load_items", return_value=[self.bypass]), \
                        self.assertRaises(hf.base.HaltRun):
                    hf.main(["--arm", "M2-soft", "--model-path", str(weights), "--output-dir", str(out), *flags])
                spec = hf.stage.read_artifact(out / "protocol.json")
                self.assertEqual(spec["max_validation_retries"], limit)
                self.assertEqual(spec["repair_sampling"], "greedy_then_seeded_temp")
                self.assertEqual(gen.call_count, 1 + limit)
                fail = hf.stage.read_artifact(next((out / "checkpoints").glob("*.failed.json")))
                logs = fail["attempts"]
                self.assertEqual([a["attempt_index"] for a in logs], list(range(1 + limit)))
                self.assertTrue(all(a["json_parse_ok"] is True and a["schema_ok"] is False for a in logs))
                self.assertTrue(all("Teaching citations must exactly match" in a["error"] for a in logs))
                self.assertEqual([a["retry_reason"] for a in logs[1:]], ["validation"] * limit)
                self.assertFalse((out / "predictions.jsonl").exists())
                if limit:
                    feedback = tok.messages[-1]["content"]
                    self.assertLess(feedback.index("[777777]"), feedback.index("[999999]"))
                    self.assertEqual(feedback.count("[999999]"), 1)
                    self.assertIn("不能出现任何[数字]", feedback)

    def test_cli_rejects_negative_validation_retries_before_loading(self):
        with patch.object(hf, "local_snapshot", side_effect=AssertionError("Unexpected lookup")), \
                redirect_stderr(io.StringIO()) as stderr, self.assertRaises(SystemExit) as error:
            hf.main(["--arm", "B0", "--max-validation-retries", "-1"])
        self.assertEqual(error.exception.code, 2)
        self.assertIn("--max-validation-retries", stderr.getvalue())

    def test_h100_anchor_repairs_use_only_visible_prompt_and_latest_feedback(self):
        for uid, arm, name in (("3341", "M2-soft", "M2-Diag"), ("12502", "M2-v1.0", "M2-Teach")):
            with self.subTest(uid=uid):
                entry, sample, _ = next(item for item in self.hold if item[0]["uid"] == uid)
                evidence = hf.evidence_for(arm, sample, self.gate)
                if name == "M2-Diag":
                    messages = hf.stage.diag_messages(sample, evidence)
                    validate = lambda obj: hf.stage.validate_m2_diag(obj, evidence)
                else:
                    diag = hf.stage.symbolic_diagnosis(evidence)
                    messages = hf.stage.teach_messages(sample, diag, evidence)
                    validate = lambda obj: hf.stage.validate_m2_teach(obj, diag, evidence)
                original = deepcopy(messages)
                good = surrogate(name, messages)
                bad = {**good, "selected_anchor_qid": "1525"}
                second = bad if name == "M2-Diag" else {**good, "content": "请想一想旧题。"}
                replies = iter((bad, second, good))
                tok = MockTokenizer()
                prompts = []

                def generate(ids, cap):
                    prompts.append(deepcopy(tok.messages))
                    return json.dumps(next(replies)), 12

                item = (entry, sample, {"positive_anchors": [{"qid": "HIDDEN_GOLD"}]})
                result = hf.local_call(item, tok, 32768, 512, generate, [])(name, messages, validate)
                self.assertEqual(result, good)
                self.assertEqual(messages, original)
                feedbacks = []
                for prompt in prompts[1:]:
                    self.assertEqual(prompt[:-1], original[:-1])
                    self.assertEqual(prompt[-1]["role"], "user")
                    prefix = original[-1]["content"] + "\n\n"
                    self.assertTrue(prompt[-1]["content"].startswith(prefix))
                    feedback = prompt[-1]["content"][len(prefix):]
                    self.assertNotIn("HIDDEN_GOLD", feedback)
                    self.assertNotIn(json.dumps(bad), feedback)
                    feedbacks.append(feedback)
                self.assertIn('selected_anchor_qid="1525" 无效', feedbacks[0])
                if name == "M2-Diag":
                    self.assertIn('"242"、"1524"、"239"、null', feedbacks[0])
                    self.assertEqual(feedbacks[0], feedbacks[1])
                else:
                    self.assertIn('"5212"', feedbacks[0])
                    self.assertIn('selected_anchor_qid="5212"', feedbacks[1])
                    self.assertIn("还记得你之前做对的[5212]吗", feedbacks[1])
                    self.assertNotIn("1525", feedbacks[1])

    def test_sampling_schedule_is_repeatable_and_json_retry_stays_greedy(self):
        messages = [{"role": "user", "content": "诊断"}]
        for _ in range(2):
            replies = iter(('{}', '{}', '{', '{}', '{"ok": true}'))
            calls = []
            def generate(ids, cap, **kwargs):
                calls.append(kwargs)
                return next(replies), 3
            def validate(obj):
                if not obj.get("ok"):
                    raise ValueError("Invalid field")
            logs = []
            hf.local_call(self.soft, MockTokenizer(), 200, 100, generate, logs)("M2-Diag", messages, validate)
            for idx, temperature in enumerate((None, None, 0.35, None, 0.5)):
                with self.subTest(idx=idx):
                    if temperature is None:
                        self.assertEqual(calls[idx], {})
                        self.assertNotIn("sampling_seed", logs[idx])
                        self.assertNotIn("sampling_temperature", logs[idx])
                    else:
                        material = f"{self.soft[0]['_key']}|M2-Diag|{idx}".encode()
                        seed = int.from_bytes(hashlib.sha256(material).digest()[:4], "big")
                        self.assertEqual(calls[idx], {"temperature": temperature, "seed": seed})
                        self.assertEqual(logs[idx]["sampling_seed"], seed)
                        self.assertEqual(logs[idx]["sampling_temperature"], temperature)

    def test_feedback_handles_absent_anchors_and_incomplete_memory(self):
        obj = {"selected_anchor_qid": "999"}
        for content in ("纯文本", "[]", "{}", '{"positive_anchors":null}'):
            feedback = hf.validation_feedback("M2-Teach", "Invalid or unapproved selected_anchor_qid",
                                              obj, [{"role": "user", "content": content}])
            self.assertIn("以下值之一：null。", feedback)
        memory = hf.validation_feedback("B0", "Incomplete or duplicate tutor answers", {}, [])
        for term in ("memory", "Q1", "Q2", "Q3", "不能遗漏或重复"):
            self.assertIn(term, memory)

    def test_overlong_inline_validation_feedback_halts_before_generation(self):
        messages = [{"role": "user", "content": "source"}]
        def encode(prompt):
            return [1] * (20 if prompt == [{"role": "user", "content": "source"}] else 80)
        gen = Mock(return_value=("{}", 2))
        validate = Mock(side_effect=ValueError("Invalid field"))
        call = hf.local_call(self.soft, Mock(encode=encode), 80, 32, gen, [])
        with self.assertRaises(hf.base.HaltRun):
            call("M2-Diag", messages, validate)
        self.assertEqual(gen.call_count, 1)

    def test_trimmed_b0_validation_prompt_keeps_feedback(self):
        item = self.hold[0]
        turns = item[1]["history_info"]
        messages = hf.stage.b0_messages(item[1], item[2])
        tok = MockTokenizer()
        def encode(prompt):
            tok.messages = prompt
            return [1] * (10 + sum(t in prompt[1]["content"] for t in turns) + len(prompt))
        tok.encode = encode
        logs = []
        bad = '{"memory": []}'
        gen = Mock(side_effect=[(bad, 4), ("{}", 2)])
        validator = Mock(side_effect=[ValueError("Missing B0 fields"), None])
        with patch.object(hf, "HISTORY_LIMIT", 65):
            hf.local_call(item, tok, 1024, 100, gen, logs)("B0", messages, validator)
        self.assertGreater(logs[0]["trimmed_history_turns"], 0)
        self.assertEqual([m["role"] for m in tok.messages], ["system", "user"])
        self.assertIn("Missing B0 fields", tok.messages[-1]["content"])
        trimmed = logs[1]["trimmed_history_turns"]
        self.assertGreater(trimmed, 0)
        base_messages = hf.stage.b0_messages({**item[1], "history_info": turns[trimmed:]}, item[2])
        self.assertEqual(tok.messages[0], base_messages[0])
        self.assertTrue(tok.messages[1]["content"].startswith(base_messages[1]["content"] + "\n\n"))

    def test_m2_diag_validation_and_json_retries_have_independent_limits(self):
        sample = self.soft[1]
        evidence = hf.evidence_for("M2-soft", sample, self.gate)
        messages = hf.stage.diag_messages(sample, evidence)
        good = surrogate("M2-Diag", messages)
        invalid = json.dumps({**good, "strategy": "wrong strategy"})
        error = "Invalid route diagnosis or paired strategy"
        for replies, succeeds in (([invalid, "{", invalid, json.dumps(good)], True),
                                  ([invalid, "{", invalid, "{"], False),
                                  ([invalid, "{", "{"], False)):
            with self.subTest(attempts=len(replies), succeeds=succeeds):
                tok = MockTokenizer()
                prompts = []
                outputs = iter(replies)
                def generate(ids, cap):
                    prompts.append(deepcopy(tok.messages))
                    return next(outputs), 42
                logs = []
                call = hf.local_call(self.soft, tok, 32768, 512, generate, logs)
                def validate(obj):
                    hf.stage.validate_m2_diag(obj, evidence)
                if succeeds:
                    self.assertEqual(call("M2-Diag", messages, validate), good)
                else:
                    with self.assertRaises(hf.base.HaltRun):
                        call("M2-Diag", messages, validate)
                self.assertEqual(len(prompts), len(replies))
                self.assertEqual([a["attempt_index"] for a in logs], list(range(len(replies))))
                self.assertEqual(logs[0]["error"], error)
                self.assertTrue(logs[0]["json_parse_ok"])
                self.assertFalse(logs[0]["schema_ok"])
                self.assertIn(error, prompts[1][-1]["content"])
                self.assertEqual(logs[1]["retry_reason"], "validation")
                self.assertFalse(logs[1]["json_parse_ok"])
                self.assertEqual(logs[2]["retry_reason"], "json")
                self.assertEqual(prompts[2][:-1], prompts[1][:-1])
                self.assertEqual(prompts[2][-1]["content"], prompts[1][-1]["content"] + hf.CORRECTION)
                if succeeds:
                    self.assertEqual(logs[-1]["retry_reason"], "validation")
                    self.assertTrue(logs[-1]["schema_ok"])
                else:
                    self.assertFalse(any(a["schema_ok"] for a in logs))

    def test_atomic_resume_and_standard_external_prediction_exports(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            out = Path(tmp)
            opts = self.opts("B0", out)
            spec = {"arm": opts.arm, "skip_task1": False}
            items = self.hold[:2]
            raw = json.dumps(surrogate("B0", []))
            tok = MockTokenizer()
            gen = Mock(side_effect=[(raw, 11), RuntimeError("manual interruption")])
            with self.assertRaisesRegex(RuntimeError, "interruption"):
                hf.run_generation(opts, items, self.gate, tok, 32768, gen, spec)
            self.assertFalse((out / "predictions.jsonl").exists())
            gen = Mock(return_value=(raw, 11))
            result = hf.run_generation(opts, items, self.gate, tok, 32768, gen, spec)
            self.assertEqual(gen.call_count, 1)
            self.assertEqual(result["n"], 2)
            self.assertEqual(result["generation_attempts"], 3)
            self.assertEqual(result["interrupted_attempts"], 1)
            preds = hf.base.keyed_rows(out / "predictions.jsonl")
            rows = hf.base.keyed_rows(out / "records.jsonl")
            self.assertEqual([entry["_key"] for entry, _, _ in items], list(preds))
            self.assertEqual({key: r["prediction"] for key, r in rows.items()}, preds)
            self.assertTrue(all(r["grade"] is None for r in rows.values()))
            with self.assertRaises(hf.base.HaltRun):
                hf.run_generation(opts, items, self.gate, tok, 32768, gen, {**spec, "skip_task1": True})
            repeat = hf.run_generation(opts, items, self.gate, tok, 32768, Mock(side_effect=AssertionError), spec)
            self.assertEqual(result, repeat)
            self.assertEqual(list((out / "checkpoints").glob("*.failed.json")), [])

    def test_offline_summary_uses_exact_labels_and_existing_teaching_flags(self):
        td = next(it for it in self.hold if it[2]["diagnosis"] == "Transfer Deficit")
        pe = next(it for it in self.hold if it[2]["diagnosis"] == "Procedural Error")
        items = [td, pe]
        rows = []
        for entry, sample, _ in items:
            anchor = hf.stage.rivals.QID_CITATION.match(sample["history_info"][0]).group(1)
            text = f"你上次用过图[{anchor}]。设z=9，所以选A。" if not rows else "先看条件。"
            prediction = {"_key": entry["_key"], "diagnosis": "Transfer Deficit", "content": text}
            rows.append({"_key": entry["_key"], "route": None, "attempts": [], "prediction": prediction})
        # A pre-verifier log lacks an attempt index. Its validated call still counts.
        rows[0]["attempts"].append({"json_parse_ok": True, "schema_ok": True, "retry": False})
        result = hf.offline_summary(rows, items)
        self.assertEqual(result["stage_calls_total"], 1)
        self.assertEqual(result["stage_calls_first_try_valid"], 0)
        self.assertEqual(result["validation_retry_attempts"], 0)
        self.assertEqual(result["validation_failed_attempts"], 0)
        self.assertEqual(result["task2_exact_accuracy"], 0.5)
        self.assertAlmostEqual(result["td_f1"], 2 / 3)
        self.assertAlmostEqual(result["macro_f1"], 1 / 6)
        self.assertEqual(result["confusion_matrix"]["matrix"]["PE"]["TD"], 1)
        for name in ("anchor_citation_rate", "halumem_attribution_rate", "letter_algebra_rate", "answer_leak_rate"):
            self.assertEqual(result[name], 0.5)

    def test_hub_exports_grade_with_real_external_cli_and_official_judge_prompts(self):
        import stage3_regrade

        items = [self.soft, self.bypass]
        gold = {entry["_key"]: reference for entry, _, reference in items}
        _, hashes = stage3_regrade.heldout_gold()
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            root = Path(tmp)
            weights = root / "mock-weights"
            weights.mkdir()
            (weights / "model.safetensors").write_bytes(b"mock local model")
            tokenizer = MockTokenizer()
            tokenizer.directory = weights
            for arm in ("B0", "M2-soft"):
                with self.subTest(arm=arm):
                    opts = self.opts(arm, root / arm)
                    spec = hf.protocol(opts, items, self.gate, weights, tokenizer, 32768)
                    expected_stages = iter(["B0", "B0"] if arm == "B0" else ["M2-Diag", "M2-Teach", "M2-Teach"])
                    def generate(ids, cap):
                        return json.dumps(surrogate(next(expected_stages), tokenizer.messages)), 42
                    hf.run_generation(opts, items, self.gate, tokenizer, 32768, generate, spec)
                    self.assertEqual(hf.stage.read_artifact(opts.output_dir / "protocol.json")["max_validation_retries"], 3)
                    predictions = opts.output_dir / "predictions.jsonl"
                    before = hf.file_sha(predictions)
                    judge_output = root / "judge"
                    with patch.object(stage3_regrade, "heldout_gold", return_value=(gold, hashes)), \
                            patch.object(hf.stage, "grade_item", self.grade_item), \
                            patch.object(hf.stage, "produce_item", side_effect=AssertionError("Tutor call")), \
                            redirect_stdout(io.StringIO()) as buf:
                        hf.stage.main(["--grade-external-predictions", str(predictions), "--dry-run",
                                       "--output-root", str(judge_output)])
                    report = json.loads(buf.getvalue())
                    self.assertEqual((report["arm"], report["tutor_model"], report["judge_model"]),
                                     (arm, hf.MODEL, "gemini-3-flash-preview"))
                    self.assertEqual(report["items_in_projection"], 2)
                    self.assertEqual(report["skip_task1"], arm == "M2-soft")
                    self.assertEqual(report["live_requests"], 0)
                    self.assertEqual(report["projection"]["tutor_calls"], 0)
                    self.assertEqual(report["stages"]["memory_judge"]["calls"], 0 if arm == "M2-soft" else 6)
                    self.assertEqual(report["stages"]["teaching_judge"]["calls"], 2)
                    self.assertEqual(hf.file_sha(predictions), before)
                    self.assertFalse(judge_output.exists())

    def test_proxy_never_certifies_qwen_context_fit(self):
        proxy = hf.Tokenizer()
        stats = hf.dry_run(self.opts("B0", show_lengths=True), self.hold[:1], self.gate, proxy, 32768)
        self.assertFalse(stats["exact_tokenizer"])
        self.assertIsNone(stats["stages"]["B0"]["original_fits_window"])
        self.assertGreater(stats["stages"]["B0"]["items"][0]["prompt_tokens"], 0)

    def test_explicit_tokenizer_delegates_to_local_chat_template(self):
        transformers = MagicMock()
        local = transformers.AutoTokenizer.from_pretrained.return_value
        local.apply_chat_template.return_value = {"input_ids": [10, 20, 30]}
        with patch.dict(sys.modules, transformers=transformers):
            tokenizer = hf.Tokenizer(HERE)
        messages = [{"role": "system", "content": "约分"}]
        self.assertEqual(tokenizer.encode(messages), [10, 20, 30])
        self.assertTrue(tokenizer.exact)
        local.apply_chat_template.assert_called_once_with(messages, add_generation_prompt=True, tokenize=True)
        transformers.AutoTokenizer.from_pretrained.assert_called_once_with(
            str(HERE), local_files_only=True, trust_remote_code=False)
        transformers.AutoModelForCausalLM.from_pretrained.assert_not_called()

    def test_proxy_cli_never_imports_torch_or_transformers_or_writes_output(self):
        import builtins
        original = builtins.__import__
        def offline_import(name, *args, **kwargs):
            if name.split(".")[0] in ("torch", "transformers"):
                raise AssertionError(f"Unexpected import: {name}")
            return original(name, *args, **kwargs)
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            out = Path(tmp) / "nonexistent"
            with patch("builtins.__import__", offline_import), patch.object(hf, "local_snapshot", return_value=None), \
                    patch.object(hf.stage, "load_items", return_value=[self.soft]), redirect_stdout(io.StringIO()) as buf:
                hf.main(["--arm", "M2-soft", "--dry-run", "--output-dir", str(out)])
            report = json.loads(buf.getvalue())
            self.assertFalse(report["exact_tokenizer"])
            self.assertTrue(report["skip_task1"])
            self.assertEqual(report["gpu_runs"], 0)
            self.assertFalse(out.exists())

    def test_output_guards_against_completed_directories_and_symlinked_checkpoints(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            root = Path(tmp)
            protected = root / "complete"
            protected.mkdir()
            marker = protected / "COMPLETE"
            marker.write_text("complete")
            with self.assertRaises(hf.base.HaltRun):
                hf.run_generation(self.opts("B0", protected / "child"), [], self.gate, MockTokenizer(),
                                  100, Mock(), {})
            self.assertFalse((protected / "child").exists())
            out = root / "out"
            out.mkdir()
            hf.write_json(out / "protocol.json", {})
            (out / "checkpoints").symlink_to(protected, target_is_directory=True)
            with self.assertRaises(hf.base.HaltRun):
                hf.run_generation(self.opts("B0", out), [], self.gate, MockTokenizer(), 100, Mock(), {})
            self.assertEqual(list(protected.iterdir()), [marker])

    def test_greedy_model_loads_locally_without_device_map(self):
        torch, transformers = MagicMock(), MagicMock()
        torch.cuda.is_available.return_value = True
        model = transformers.AutoModelForCausalLM.from_pretrained.return_value.to.return_value.eval.return_value
        model.config.max_position_embeddings = 99
        model.generate.return_value.__getitem__.return_value.tolist.return_value = [4, 5]
        tok = MagicMock()
        tok.hf.decode.return_value = "ok"
        with patch.dict(sys.modules, torch=torch, transformers=transformers):
            backend = hf.GreedyModel(Path("/local/mock"), tok, 99)
            self.assertEqual(backend([1, 2, 3], 15), ("ok", 2))
            torch.manual_seed.assert_not_called()
            self.assertFalse(model.generate.call_args.kwargs["do_sample"])
            self.assertNotIn("temperature", model.generate.call_args.kwargs)
            backend([1, 2, 3], 15, temperature=0.35, seed=17)
            torch.manual_seed.assert_called_once_with(17)
            torch.cuda.manual_seed_all.assert_called_once_with(17)
        transformers.AutoModelForCausalLM.from_pretrained.assert_called_once_with(
            "/local/mock", local_files_only=True, trust_remote_code=False, torch_dtype=torch.bfloat16)
        transformers.AutoModelForCausalLM.from_pretrained.return_value.to.assert_called_once_with("cuda")
        self.assertTrue(model.generate.call_args.kwargs["do_sample"])
        self.assertEqual(model.generate.call_args.kwargs["temperature"], 0.35)
        self.assertEqual(model.generate.call_args.kwargs["top_p"], 0.9)
        self.assertEqual(model.generate.call_args.kwargs["max_new_tokens"], 15)


if __name__ == "__main__":
    unittest.main()
