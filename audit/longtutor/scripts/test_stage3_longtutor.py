"""Offline regression checks for the frozen split, fitted gate, and paired Stage 3 arms."""
from collections import Counter
from contextlib import closing, ExitStack, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_stage3_longtutor as stage
import run_m2_dev30 as legacy
import stage3_gate as sg
import stage3_projection as budget
import stage3_transport as transport
from stage3_transport_checks import Stage3TransportTests
from stage3_gate_checks import GateTests
from stage3_regrade_checks import RegradeTests
from stage3_soft_checks import SoftGateTests

FROZEN = HERE.parent / "frozen"


def rows(filename):
    with (FROZEN / filename).open() as stream:
        return [json.loads(line) for line in stream]


def options(arm, split="stage3_holdout", **overrides):
    return SimpleNamespace(**({"arm": arm, "split": split, "gate_mode": "learned_gate",
        "tutor_model": "gpt-5-mini", "judge_model": "gemini-3-flash-preview",
        "json_mode": True, "reasoning_effort": "low", "tutor_reasoning_effort": "low"} | overrides))


def fake_call(stage_name, messages, validate):
    obj = budget.surrogate(stage_name, messages)
    validate(obj)
    return obj


class OfflineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.getaddrinfo",
                     "requests.sessions.Session.send"):
            stack.enter_context(patch(name, side_effect=AssertionError("Network use in offline test")))
        cls.gate = sg.load_gate()
        cls.hold = stage.load_items("stage3_holdout")
        cls.dev = stage.load_items("dev30")
        cls.item = next(it for it in cls.hold if stage.prepare_evidence(
            it[1], "learned_gate", cls.gate)["route"] == legacy.COMPARE_ROUTE)
        cls.evidence = stage.prepare_evidence(cls.item[1], "learned_gate", cls.gate)
        cls.full = stage.produce_item(options("M2-v1.0"), cls.item, cls.evidence, fake_call)

    def test_frozen_partition_matches_all_1000_source_lines(self):
        train = rows("stage3_train_fit.manifest.jsonl")
        dev60 = rows("dev60.manifest.jsonl")
        hold = [i[0] for i in self.hold]
        all_rows = train + dev60 + hold
        self.assertEqual((len(dev60), len(hold), len(train)), (60, 100, 840))
        self.assertEqual(len({str(r["uid"]) for r in all_rows}), 1000)
        self.assertEqual(len({r["_key"] for r in all_rows}), 1000)
        self.assertEqual({r["gold_line"] for r in all_rows}, set(range(1, 1001)))
        data = legacy.base.REPO / "data" / "XES3G5M"
        byline = sorted(all_rows, key=lambda r: r["gold_line"])
        with (data / "sequences_long.jsonl").open() as seq, (data / "human_an_updated.jsonl").open() as gold:
            for line, record in enumerate(byline, 1):
                sequence, label = json.loads(next(seq)), json.loads(next(gold))
                self.assertEqual((record["sequence_line"], str(record["uid"]), record["_key"],
                                  record["diagnosis"]), (line, str(sequence["uid"]), label["_key"], label["diagnosis"]))
                if "current_qid" in record:
                    self.assertEqual(str(record["current_qid"]), str(sequence["sequence"][-1]["question"]))

    def test_holdout_tags_questions_and_pipeline_joins(self):
        train = rows("stage3_train_fit.manifest.jsonl")
        qids = {str(r["current_qid"]) for r in train}
        leaves = {r["leaf_kc"] for r in train}
        kc = json.loads((HERE.parent / "kc_mismatch_and_triage.json").read_bytes())
        counts = {r["key"]: r["counts"] for r in kc["episodes"]}
        self.assertEqual(set(Counter(i[2]["diagnosis"] for i in self.hold).values()), {25})
        for entry, sample, gold in self.hold:
            c = counts[gold["_key"]]
            self.assertEqual(entry["kc_mismatch"] is None, c["official"] == c["L1+reviewed_L2"])
            self.assertIn(entry["kc_mismatch"], (None, "L1", "reviewed-L2"))
            self.assertEqual(entry["qid_seen_in_train_fit"], str(entry["current_qid"]) in qids)
            self.assertIs(entry["qid_seen_in_train_fit"], False)
            self.assertEqual(entry["leaf_kc_seen_in_train_fit"], entry["leaf_kc"] in leaves)
            self.assertEqual(len(sample["history_info"]), 199)
            self.assertNotRegex(sample["question_info"], r"question_\d+-image_\d+")
            self.assertEqual(legacy.base.tutor._sample_key(sample), gold["_key"])
            prompt = legacy.base.tutor.build_messages(*legacy.base.tutor._build_prompts(sample, gold))
            self.assertEqual(legacy.base.digest(prompt), entry["prompt_sha256"])

    def test_existing_dev_slice_byte_digests(self):
        self.assertEqual(len(self.dev), 30)
        for name, digest in legacy.base.SLICE_HASHES.items():
            self.assertEqual(hashlib.sha256((FROZEN / name).read_bytes()).hexdigest(), digest)

    def test_frozen_protocols_and_immutable_request_replay(self):
        cache = (stage.OUTPUT / "requests.sqlite3").as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(cache, uri=True)) as db:
            for arm in ("B0", "M2-v1.0", "M2-no-provenance", "M2-td-pe-swap"):
                with self.subTest(arm=arm):
                    args = stage.parse_args(["--arm", arm, "--base-url", stage.base.CHATANYWHERE_BASE]
                                            + (["--skip-task1"] if arm != "B0" else []))
                    path = stage.run_path(args)
                    saved = stage.read_artifact(path / "protocol.json")
                    skip = stage.source_skips_task1(saved, stage.read_artifact(path / "summary.json"))
                    self.assertIs(args.skip_task1, skip)
                    sources = stage.load_source(args, self.hold, required=True)
                    expected = stage.protocol(args, self.hold, self.gate, sources)
                    self.assertTrue(stage.matches_protocol(saved, expected, skip))
                    bad = deepcopy(saved)
                    bad["code_sha256"]["stage3_transport.py"] = "unrecognized"
                    self.assertFalse(stage.matches_protocol(bad, expected, skip))
                    records = stage.base.keyed_rows(path / "records.jsonl")
                    stage.verify_complete(path, len(records))
                    self.assertEqual(len(records), 62 if arm == "M2-td-pe-swap" else 100)
                    # A cache miss cannot issue HTTP or write a ledger entry.
                    transport_replay = transport.CachedCalls(
                        db, None, stage.base.completion_url(args.base_url), args, path.name, stage.CAPS)
                    for item in self.hold:
                        key = item[0]["_key"]
                        source = sources.get(key)
                        if arm == "M2-td-pe-swap" and not stage.eligible_source(source):
                            continue
                        lock = ["locked", source["teach"]["selected_anchor_qid"]] if source else None
                        evidence = stage.prepare_evidence(item[1], args.gate_mode, self.gate)
                        row = stage.produce_item(args, item, evidence, transport_replay.for_item(key, lock), source)
                        self.assertEqual(records[key], row)

    def test_schema_and_duplicate_keys(self):
        diag = deepcopy(self.full["diag"])
        self.assertEqual(set(stage.DIAG_FIELDS), {"selected_anchor_qid", "anchor_actions", "target_actions",
            "first_divergence_step", "diagnosis", "strategy", "reason_and_bridge"})
        stage.validate_m2_diag(diag, self.evidence)
        for bad in (dict(diag, common_principle="extra"), dict(diag, strategy="wrong"),
                    dict(diag, selected_anchor_qid=self.evidence["current_qid"]),
                    dict(diag, first_divergence_step=" ")):
            with self.subTest(bad=bad), self.assertRaises(legacy.base.HaltRun):
                stage.validate_m2_diag(bad, self.evidence)
        with self.assertRaises(ValueError):
            legacy.base.strict_json('{"diagnosis":"a","diagnosis":"b"}')

    def test_citation_required_and_exclusive_with_no_style_rejection(self):
        diag = self.full["diag"]
        teach = deepcopy(self.full["teach"])
        selected = teach["selected_anchor_qid"]
        self.assertIsNotNone(selected)
        for text in (f"[{selected}]", f"【{selected}】", f"题号：{selected}", "长" * 1500 + f"[{selected}]"):
            stage.validate_m2_teach(dict(teach, content=text), diag, self.evidence)
        for bad in (dict(teach, content="没有题号"), dict(teach, content=f"[{selected}] [999999999]"),
                    dict(teach, selected_anchor_qid=None, content=f"[{selected}]"),
                    dict(teach, content="QID 999999999")):
            with self.subTest(bad=bad), self.assertRaises(legacy.base.HaltRun):
                stage.validate_m2_teach(bad, diag, self.evidence)

    def test_gold_firewall_for_tutor_messages(self):
        entry, sample, gold = self.item
        gold = deepcopy(gold)
        poison = "HIDDEN_GOLD_CANARY"
        gold.update(content=poison, reason=poison, _draft={"secret": poison})
        for answer in gold["memory"]:
            answer["answer"] = poison
        def observe(name, messages, validate):
            if name not in budget.JUDGE_STAGES:
                self.assertNotIn(poison, str(messages))
            return fake_call(name, messages, validate)
        for arm in ("B0", "R2", "M2-v1.0"):
            with self.subTest(arm=arm):
                stage.produce_item(options(arm), (entry, sample, gold), self.evidence, observe)

    def test_paired_arms_freeze_diagnosis_and_actual_anchor(self):
        args = options("M2-v1.0")
        source = deepcopy(self.full)
        original = deepcopy(source)
        snapshots = {}
        for arm in ("M2-v1.0", "M2-no-provenance", "M2-td-pe-swap"):
            names = []
            def observe(name, messages, validate):
                names.append(name)
                if name == "M2-Teach":
                    snapshots[arm] = messages
                return fake_call(name, messages, validate)
            args.arm = arm
            result = stage.produce_item(args, self.item, self.evidence, observe,
                                        None if arm == "M2-v1.0" else source)
            if arm != "M2-v1.0":
                self.assertEqual(names, ["M2-Teach", "teaching_judge"])
                self.assertEqual(result["teach"]["selected_anchor_qid"], source["teach"]["selected_anchor_qid"])
                self.assertEqual(result["prediction"]["memory"], source["prediction"]["memory"])
            if arm == "M2-no-provenance":
                self.assertEqual(result["diag"], source["diag"])
            if arm == "M2-td-pe-swap":
                self.assertEqual(result["prediction"]["diagnosis"], "Transfer Deficit")
                self.assertTrue(result["paired"])
        self.assertEqual(source, original)
        full, stripped, swap = (snapshots[a] for a in ("M2-v1.0", "M2-no-provenance", "M2-td-pe-swap"))
        self.assertEqual(full[-1], stripped[-1])
        self.assertLess(len(stripped[0]["content"]), len(full[0]["content"]))
        self.assertEqual(full[0]["content"].split("本次策略")[0], swap[0]["content"].split("本次策略")[0])
        left, right = (json.loads(s[-1]["content"]) for s in (full, swap))
        self.assertEqual({k for k in left.keys() | right.keys() if left.get(k) != right.get(k)}, {"diagnosis", "strategy"})

    def test_altering_paired_anchor_is_rejected(self):
        def drop(name, messages, validate):
            if name == "M2-Teach":
                obj = dict(budget.surrogate(name, messages), selected_anchor_qid=None, content="练习一下")
                validate(obj)
                return obj
            return fake_call(name, messages, validate)
        for arm in ("M2-no-provenance", "M2-td-pe-swap"):
            with self.subTest(arm=arm), self.assertRaises(legacy.base.HaltRun):
                stage.produce_item(options(arm), self.item, self.evidence, drop, self.full)

    def test_paired_null_selection_is_preserved_and_excluded_from_swap(self):
        source = deepcopy(self.full)
        source["teach"].update(selected_anchor_qid=None, content="做第一步。")
        source["prediction"].update(selected_anchor_qid=None, content="做第一步。")
        self.assertFalse(stage.eligible_source(source))
        with self.assertRaises(legacy.base.HaltRun):
            stage.produce_item(options("M2-td-pe-swap"), self.item, self.evidence, fake_call, source)
        res = stage.produce_item(options("M2-no-provenance"), self.item, self.evidence, fake_call, source)
        self.assertIsNone(res["teach"]["selected_anchor_qid"])
        def force_anchor(name, messages, validate):
            if name == "M2-Teach":
                obj = dict(budget.surrogate(name, messages), selected_anchor_qid=self.full["teach"]["selected_anchor_qid"],
                           content=f"看看[{self.full['teach']['selected_anchor_qid']}]。")
                validate(obj)
                return obj
            return fake_call(name, messages, validate)
        with self.assertRaises(legacy.base.HaltRun):
            stage.produce_item(options("M2-no-provenance"), self.item, self.evidence, force_anchor, source)

    def test_legacy_teach_only_reconstructs_archived_prompt_hashes(self):
        args = stage.parse_args(["--arm", "M2-dev30-teach-check"])
        self.assertEqual((args.split, args.gate_mode), ("dev30", "audited_rules"))
        sources = stage.load_source(args, self.dev, required=True)
        path = stage.rivals.RUNS / legacy.RUN_NAME / "requests.jsonl"
        hashes = {r["_key"]: r["prompt_sha256"] for r in legacy.base.jsonl_rows(path)
                  if r.get("stage") == "M2-Teach" and r["valid"]}
        for item in self.dev:
            key = item[0]["_key"]
            def check(stage_name, messages, validate):
                self.assertEqual(stage_name, "M2-Teach")
                self.assertEqual(legacy.base.digest(messages), hashes[key])
                return fake_call(stage_name, messages, validate)
            ev = stage.prepare_evidence(item[1], args.gate_mode, self.gate)
            result = stage.produce_item(args, item, ev, check, sources[key])
            self.assertIsNone(result["grade"])
            self.assertEqual(result["diag"], sources[key]["diag"])

    def test_cli_defaults_and_second_model_options(self):
        defaults = stage.parse_args([])
        self.assertEqual((defaults.split, defaults.gate_mode, defaults.arm),
                         ("stage3_holdout", "learned_gate", "M2-v1.0"))
        self.assertTrue(defaults.json_mode)
        self.assertFalse(defaults.execute)
        self.assertFalse(defaults.skip_task1)
        args = stage.parse_args(["--dry-run", "--arm", "R2", "--split", "dev30", "--no-json-mode",
                                "--tutor-model", "gemini-2.5-flash", "--judge-model", "gpt-5-mini",
                                "--judge-reasoning-effort", "low", "--gate-mode", "audited_rules"])
        self.assertEqual((args.tutor_model, args.reasoning_effort, args.judge_model, args.judge_reasoning_effort),
                         ("gemini-2.5-flash", None, "gpt-5-mini", "low"))
        self.assertFalse(args.execute or args.json_mode)

    def test_no_anchor_neural_route_and_audited_mode(self):
        evidence = deepcopy(self.evidence)
        evidence["positive_anchors"] = []
        self.assertEqual(sg.route(evidence, self.gate), legacy.FALLBACK_ROUTE)
        for _, sample, _ in self.dev:
            evidence = legacy.extract_m2_symbolic_evidence(sample)
            self.assertEqual(sg.route(evidence, self.gate, "audited_rules"), legacy.route_m2(evidence))

    def test_projection_replays_all_arms_with_local_only_encoder(self):
        item = [self.item]
        for arm in ("B0", "R2", "M2-v1.0", "M2-no-provenance", "M2-td-pe-swap"):
            source = {item[0][0]["_key"]: self.full} if arm in ("M2-no-provenance", "M2-td-pe-swap") else {}
            with self.subTest(arm=arm):
                plan = budget.project(options(arm), item, self.gate, source)
                p = plan["projection"]
                self.assertEqual(plan["live_requests"], 0)
                self.assertEqual(p["calls"], sum(s["calls"] for s in plan["stages"].values()))
                self.assertEqual(p["completion_token_cap"], sum(s["calls"] * stage.CAPS[k]
                    for k, s in plan["stages"].items()))
                lo, hi = plan["possible_calls_before_retries"]
                self.assertLessEqual(lo, p["calls"])
                self.assertLessEqual(p["calls"], hi)
                self.assertGreater(p["prompt_tokens"], 0)
                if source:
                    self.assertEqual([lo, hi], [2, 2])

    def test_skip_task1_removes_only_memory_costs_from_projection(self):
        full = budget.project(options("M2-v1.0"), [self.item], self.gate, {})
        lean = budget.project(options("M2-v1.0", skip_task1=True), [self.item], self.gate, {})
        self.assertIs(lean["skip_task1"], True)
        self.assertIs(full["skip_task1"], False)
        for name, values in full["stages"].items():
            if name in ("R1", "memory_judge"):
                self.assertGreater(values["calls"], 0)
                self.assertEqual(lean["stages"][name]["calls"], 0)
            else:
                self.assertEqual(lean["stages"][name], values)
        for field in ("calls", "prompt_tokens", "completion_tokens_proxy", "completion_token_cap"):
            removed = sum(full["stages"][name][field] for name in ("R1", "memory_judge"))
            self.assertEqual(lean["projection"][field], full["projection"][field] - removed)
        lo, hi = full["possible_calls_before_retries"]
        self.assertEqual(lean["possible_calls_before_retries"], [lo - 1, hi - 1 - len(self.item[2]["memory"])])
        lo, hi = full["possible_completion_caps_before_retries"]
        memory_cap = len(self.item[2]["memory"]) * stage.CAPS["memory_judge"]
        self.assertEqual(lean["possible_completion_caps_before_retries"],
                         [lo - stage.CAPS["R1"], hi - stage.CAPS["R1"] - memory_cap])
        self.assertEqual(lean["live_requests"], 0)


class CompletedRunTests(unittest.TestCase):
    """Exercise the CLI, graded exports and report with a two-episode holdout and local replies."""

    @classmethod
    def setUpClass(cls):
        scores = sg.offline_report()
        episodes = scores["episodes"]["stage3_holdout"]
        compare = next(r for r in episodes if r["gold"] == "TD" and r["clean"]
                       and r["routes"]["S2-LearnedGate"] == legacy.COMPARE_ROUTE)
        bypass = next(r for r in episodes if not r["clean"] and r["routes"]["S2-LearnedGate"] in legacy.BYPASS_LABELS)
        keys = {compare["_key"], bypass["_key"]}
        cls.items = [it for it in stage.load_items("stage3_holdout") if it[0]["_key"] in keys]
        group = [r for r in episodes if r["_key"] in keys]
        names = scores["subsets"]["stage3_holdout"]["all"]["models"]
        scores["episodes"]["stage3_holdout"] = group
        scores["subsets"]["stage3_holdout"] = {
            sl: sg._evaluate_slice([r for r in group if sl == "all" or r[sl]], names)
            for sl in ("all", "clean", "unseen_qid")}
        cls.scores = scores

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=HERE)))
        stack.enter_context(patch.object(stage, "OUTPUT", self.root / "artifacts"))
        stack.enter_context(patch.object(stage, "load_items", return_value=self.items))
        stack.enter_context(patch.object(sg, "offline_report", return_value=self.scores))
        stack.enter_context(patch.dict(os. environ, OPENAI_API_KEY="offline-fixture",
                                      OPENAI_BASE_URL="https://example.invalid/v1"))
        for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.getaddrinfo",
                     "requests.sessions.Session.send"):
            stack.enter_context(patch(name, side_effect=AssertionError("Network use in offline test")))
        self.calls = Counter()

        def observe(name, messages, validate):
            self.calls[name] += 1
            return fake_call(name, messages, validate)

        stack.enter_context(patch.object(transport.CachedCalls, "for_item", return_value=observe))

    def cli(self, *flags):
        self.calls.clear()
        with redirect_stdout(io.StringIO()) as stream:
            stage.main(list(map(str, flags)))
        return stream.getvalue().strip()

    def complete(self, arm, *flags):
        run = Path(self.cli("--execute", "--arm", arm, *flags))
        self.assertTrue((run / "COMPLETE").is_file())
        self.assertTrue(run.is_relative_to(self.root))
        return run

    def test_skip_task1_exports_and_uses_official_diagnosis_and_teaching_grader(self):
        full = self.complete("M2-v1.0")
        self.assertEqual(self.calls["R1"], len(self.items))
        self.assertGreater(self.calls["memory_judge"], 0)
        self.assertIs(json.loads((full / "protocol.json").read_bytes())["skip_task1"], False)
        grader = stage.base.grader
        with (patch.object(grader, "_judge_match_with_gpt", wraps=grader._judge_match_with_gpt) as match,
              patch.object(grader, "_grade_content_with_gpt", wraps=grader._grade_content_with_gpt) as teach):
            lean = self.complete("M2-v1.0", "--skip-task1")
        self.assertNotEqual(lean, full)
        self.assertEqual(self.calls, {"M2-Diag": 1, "M2-Teach": 2, "teaching_judge": 2, "diagnosis_judge": 1})
        self.assertEqual([c.kwargs["task"] for c in match.call_args_list], ["diagnosis"])
        self.assertEqual(teach.call_count, len(self.items))
        protocol = json.loads((lean / "protocol.json").read_bytes())
        self.assertIs(protocol["skip_task1"], True)
        self.assertIs(protocol["task1_skipped"], True)
        predictions = stage.base.keyed_rows(lean / "predictions.jsonl")
        grades = stage.base.keyed_rows(lean / "grades.jsonl")
        full_grades = stage.base.keyed_rows(full / "grades.jsonl")
        for entry, _, gold in self.items:
            pred, grade = predictions[entry["_key"]], grades[entry["_key"]]
            self.assertEqual(pred["memory"], [{"id": f"Q{i}", "answer": "[SKIPPED_TASK1]"}
                                              for i in range(1, len(gold["memory"]) + 1)])
            stage.base.validate_tutor(pred, gold)
            self.assertIs(grade["task1_skipped"], True)
            self.assertEqual(grade["memory_correct"], [False] * len(gold["memory"]))
            for field in ("diagnosis_correct", "diagnosis_gold", "diagnosis_pred", "content_scores", "rouge_l"):
                self.assertEqual(grade[field], full_grades[entry["_key"]][field])
        summary = json.loads((lean / "summary.json").read_bytes())
        self.assertIs(summary["task1_skipped"], True)
        for sl in ("all", "clean", "unseen_qid"):
            self.assertIsNone(summary[sl]["memory_acc"])
            self.assertIsNone(summary[sl]["official"]["task1"])
            self.assertEqual(summary[sl]["official"]["task3"]["paper_four_dimension_mean"], 3)

    def test_paired_arms_inherit_and_validate_explicit_source_mode(self):
        source = self.complete("M2-v1.0", "--skip-task1").rename(self.root / "selected-source")
        for arm in ("M2-no-provenance", "M2-td-pe-swap"):
            with self.subTest(arm=arm):
                run = self.complete(arm, "--source-run", source)
                n = len(self.items) if arm == "M2-no-provenance" else 1
                self.assertEqual(self.calls, {"M2-Teach": n, "teaching_judge": n})
                self.assertNotEqual(run, stage.run_path(stage.parse_args(["--arm", arm])))
                protocol = json.loads((run / "protocol.json").read_bytes())
                self.assertIs(protocol["skip_task1"], True)
                records = stage.base.keyed_rows(source / "records.jsonl")
                self.assertEqual(protocol["source_sha256"], stage.base.digest(records))
                self.assertIs(json.loads((run / "summary.json").read_bytes())["task1_skipped"], True)
                grades = stage.base.keyed_rows(run / "grades.jsonl")
                self.assertEqual(len(grades), n)
                self.assertTrue(all(g["task1_skipped"] is True for g in grades.values()))
                source_preds = stage.base.keyed_rows(source / "predictions.jsonl")
                for key, pred in stage.base.keyed_rows(run / "predictions.jsonl").items():
                    self.assertEqual(pred["memory"], source_preds[key]["memory"])
                plan = json.loads(self.cli("--dry-run", "--arm", arm, "--source-run", source))
                self.assertIs(plan["skip_task1"], True)
                self.assertEqual(plan["possible_calls_before_retries"], [2 * n, 2 * n])
                self.assertEqual(plan["stages"]["R1"]["calls"], 0)
                self.assertEqual(plan["stages"]["memory_judge"]["calls"], 0)
                self.assertEqual(self.complete(arm, "--source-run", source, "--skip-task1", "--resume"), run)
                self.assertFalse(self.calls)

    def test_skip_task1_invalid_arm_or_full_source_fails_before_calls(self):
        for arm in ("B0", "R2", "M2-dev30-teach-check"):
            with self.subTest(arm=arm), self.assertRaisesRegex(stage.base.HaltRun, "skip.task1"):
                self.cli("--arm", arm, "--skip-task1", "--execute")
        self.assertFalse(stage.OUTPUT.exists())
        source = self.complete("M2-v1.0")
        for arm in ("M2-no-provenance", "M2-td-pe-swap"):
            with self.subTest(arm=arm), self.assertRaisesRegex(stage.base.HaltRun, "(?i)task.?1"):
                self.cli("--arm", arm, "--skip-task1", "--source-run", source, "--execute")
            self.assertFalse(self.calls)

    def test_source_summary_disagreement_fails_even_with_valid_export_hashes(self):
        source = self.complete("M2-v1.0", "--skip-task1")
        summary = json.loads((source / "summary.json").read_bytes())
        summary.update(skip_task1=False, task1_skipped=False)
        stage._dump(source / "summary.json", summary)
        marker = json.loads((source / "COMPLETE").read_bytes())
        marker["exports"]["summary.json"] = stage.sha(source / "summary.json")
        stage._dump(source / "COMPLETE", marker)
        with self.assertRaises(stage.base.HaltRun):
            self.cli("--execute", "--arm", "M2-no-provenance", "--source-run", source)
        self.assertFalse(self.calls)

    def test_pre_flag_full_source_is_still_reusable(self):
        source = self.complete("M2-v1.0")
        protocol = json.loads((source / "protocol.json").read_bytes())
        del protocol["skip_task1"], protocol["task1_skipped"]
        protocol["code_sha256"]["run_stage3_longtutor.py"] = (
            "7f8f6f0a8812444f61d0f53e0503a98e8168dfa90b90ca8aa189efa565c91e2a")
        protocol["code_sha256"].update(stage.LEGACY_STAGE3_MODULES)
        stage._dump(source / "protocol.json", protocol)
        marker = json.loads((source / "COMPLETE").read_bytes())
        marker["protocol_sha256"] = stage.sha(source / "protocol.json")
        stage._dump(source / "COMPLETE", marker)
        args = stage.parse_args(["--arm", "M2-no-provenance"])
        legacy_identity = (args.tutor_model, args.judge_model, args.reasoning_effort, args.judge_reasoning_effort,
                           args.json_mode, args.base_url)
        legacy_name = (f"{args.split}__M2-v1.0__{args.gate_mode}__{args.tutor_model}__judge-{args.judge_model}"
                       f"__{stage.base.digest(legacy_identity)[:12]}")
        self.assertEqual(source.name, legacy_name)
        self.assertEqual(stage.run_path(args, arm="M2-v1.0"), source)
        paired = self.complete("M2-no-provenance")
        self.assertEqual(self.calls, {"M2-Teach": len(self.items), "teaching_judge": len(self.items)})
        self.assertIs(json.loads((paired / "protocol.json").read_bytes())["skip_task1"], False)

    def test_report_only_joins_completed_arms_and_frozen_models_across_slices(self):
        b0 = self.complete("B0")
        self.assertEqual(self.calls["B0"], len(self.items))
        self.assertGreater(self.calls["memory_judge"], 0)
        source = self.complete("M2-v1.0", "--skip-task1")
        for arm in ("M2-no-provenance", "M2-td-pe-swap"):
            self.complete(arm, "--source-run", source)
        dest = self.root / "report"
        flags = ("--report-only", "--runs-dir", stage.OUTPUT, "--report-dir", dest)
        with (patch.object(transport, "new_store", side_effect=AssertionError("Report opened the paid-call cache")),
              patch.dict(os. environ, OPENAI_API_KEY="")):
            self.cli(*flags)
        report = json.loads((dest / "stage3_holdout_comparison.json").read_bytes())
        markdown = (dest / "stage3_holdout_comparison.md").read_text()
        models = ("S1-RandomForest", "S1-Tree d=3", "S2-AuditedRules", "S2-LearnedGate")
        model_scores = self.scores["subsets"]["stage3_holdout"]
        self.assertEqual(set(report["slices"]), {"all", "clean", "unseen_qid"})
        for sl, arms in report["slices"].items():
            self.assertIn(sl, markdown)
            self.assertEqual(set(arms), {"B0", *models, "M2-v1.0", *stage.PAIRED})
            for arm, metrics in arms.items():
                self.assertIn(arm, markdown)
                self.assertEqual(metrics["n"], 1 if arm == "M2-td-pe-swap" else model_scores[sl]["n"])
                if arm in models:
                    expected = model_scores[sl]["models"][arm]["classification"]
                    self.assertEqual(metrics["diagnosis_acc"], expected["accuracy"])
                    self.assertIsNone(metrics["memory_acc"])
                    self.assertIsNone(metrics["teaching_four_dimension_mean"])
                elif arm == "B0":
                    self.assertEqual(metrics["memory_acc"], 0.0)
                    self.assertEqual(metrics["teaching_four_dimension_mean"], 3)
                else:
                    self.assertIs(metrics["task1_skipped"], True)
                    self.assertIsNone(metrics["memory_acc"])
                    self.assertEqual(metrics["teaching_four_dimension_mean"], 3)
                    self.assertEqual(metrics["diagnosis_acc"], None if arm == "M2-td-pe-swap"
                                     else (0.0 if sl == "clean" else 0.5))
        self.assertRegex(markdown, r"M2-v1\.0[^\n]*skipped")
        with (b0 / "grades.jsonl").open("a") as f:
            f.write("\n")
        with self.assertRaises(stage.base.HaltRun):
            self.cli(*flags)

    def test_report_selects_consistent_runs_when_both_task1_modes_exist(self):
        b0 = self.complete("B0")
        full = self.complete("M2-v1.0")
        lean = self.complete("M2-v1.0", "--skip-task1")
        paired = [self.complete(arm, "--source-run", lean) for arm in sorted(stage.PAIRED)]
        dest = self.root / "report"
        flags = ("--report-only", "--report-dir", dest)
        with self.assertRaisesRegex(stage.base.HaltRun, "--report-runs"):
            self.cli(*flags, "--runs-dir", stage.OUTPUT)
        with self.assertRaises(stage.base.HaltRun):
            self.cli(*flags, "--report-runs", b0, full, *paired)
        self.assertFalse(dest.exists())
        self.cli(*flags, "--report-runs", b0, lean, *paired)
        report = json.loads((dest / "stage3_holdout_comparison.json").read_bytes())
        self.assertIs(report["slices"]["all"]["M2-v1.0"]["task1_skipped"], True)

    def test_soft_run_in_a_separate_root_joins_the_paper_matrix(self):
        b0 = self.complete("B0")
        source = self.complete("M2-v1.0", "--skip-task1")
        paired = [self.complete(arm, "--source-run", source) for arm in sorted(stage.PAIRED)]
        out = self.root / "new-runs"
        soft = self.complete("M2-soft", "--skip-task1", "--output-root", out)
        self.assertEqual(soft.parent, out)
        self.assertTrue((out / "requests.sqlite3").is_file())
        dest = self.root / "report"
        self.cli("--report-only", "--report-dir", dest, "--report-runs", b0, source, *paired, soft)
        report = stage.read_artifact(dest / "stage3_holdout_comparison.json")
        for part in report["slices"].values():
            self.assertEqual(part["M2-soft"]["n"], part["M2-v1.0"]["n"])
            self.assertTrue(part["M2-soft"]["task1_skipped"])
            self.assertIsNotNone(part["M2-soft"]["official_diagnosis_acc"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
