"""Offline M1 integration tests. Run directly or with python -B -m unittest."""
from collections import Counter
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parent
AUDIT = SCRIPTS.parent
TMP = Path("/private/tmp")
PYTHON = AUDIT / ".venv/bin/python3"
JUDGE = "gemini-3-flash-preview"
TUTOR = "gpt-5-mini"
URL = "https://offline-m1.invalid/v1"
ENV = {"PATH": os.defpath, "PYTHONHASHSEED": "42", "PYTHONDONTWRITEBYTECODE": "1",
       "GIT_OPTIONAL_LOCKS": "0", "OPENAI_API_KEY": "mock-credential-only", "OPENAI_BASE_URL": URL}
FIXED_ENV = {k: v for k, v in ENV.items() if not k.startswith("OPENAI_")}


def offline_guard(event, args):
    if event.startswith("socket."):
        raise AssertionError(f"Blocked network operation: {event}")
    if event == "open" and isinstance(args[0], (str, bytes)):
        target = Path(os.fsdecode(args[0]))
        if target.name == ".local-config":
            raise AssertionError("Unexpected credential-file access")
        if args[2] & (os.O_RDWR | os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            if not target.resolve().is_relative_to(TMP):
                raise AssertionError(f"Blocked write outside /private/tmp: {target}")
    if event in ("os.mkdir", "os.remove", "os.rmdir", "os.rename", "os.link", "os.symlink"):
        for arg in args[:2] if event in ("os.rename", "os.link", "os.symlink") else args[:1]:
            if isinstance(arg, (str, bytes)) and os.path.isabs(arg):
                if not Path(os.fsdecode(arg)).resolve().is_relative_to(TMP):
                    raise AssertionError(f"Blocked mutation outside /private/tmp: {arg}")


def seeded_venv():
    return os. environ.get("PYTHONHASHSEED") == "42" and Path(sys.prefix) == AUDIT / ".venv"


def load_tests(loader, tests, pattern):
    # unittest discovery may run in the system interpreter. The official prompt
    # schema hash is seed-dependent and its dependencies live in the audit venv.
    if seeded_venv():
        return tests

    def run_in_audit_venv():
        subprocess.run([str(PYTHON), "-B", __file__, "-v"], env=FIXED_ENV, check=True, timeout=180)

    return unittest.TestSuite([unittest.FunctionTestCase(run_in_audit_venv)])


def read_rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def turn(qid, day, concepts, outcome, stem="每盒糖果一样多，一共有几颗糖？"):
    return (f"[{qid}]\n填空: {stem}\n知识点: {concepts}\n"
            f"时间: 2021-05-{day:02d}T12:00:00\n结果: {outcome}")


def diagnosis(anchor):
    return {"diagnosis": "Procedural Error", "strategy": "Stepwise Scaffolding",
            "reason": "有相似的练习经历，先检查中间一步。",
            "structural_comparison": "观察两道题中哪些量已经知道，哪些量要求出来。",
            "positive_anchor_qid": anchor, "anchor_bridge": "先像以前那样画出已知的数量。" if anchor else ""}


def teaching(anchor):
    opening = f"小同学，你在[{anchor}]里画过图，找出了数量之间的关系。" if anchor else "小同学，我们一起看看题目中的数量。"
    return {"content": opening + "这次也可以把题目里已经知道的数量画在纸上。"
            "先读一遍题目，把表示数量的词圈出来，再看每个数量说的是哪一样东西。"
            "画图时先给它们各留一个位置，把名字写清楚，并在旁边放上题中给出的小数卡。"
            "遇到还需要知道的数量，可以先把那个位置空着。请再读一遍题目，看看每张小数卡是不是放在合适的位置。"
            "你能先说出图中第一个已知的数量吗？"}


def completion_response(model, answer):
    response = base.requests.Response()
    response.status_code = 200
    response._content = json.dumps({"model": model, "usage": {"prompt_tokens": 19, "completion_tokens": 8},
                                    "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer)}}]}).encode()
    return response


class OfflineM1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Install before importing transport, official grader, and either runner.
        # Deactivate our hook after this class for shared unittest processes.
        active = [True]
        sys.addaudithook(lambda event, args: offline_guard(event, args) if active[0] else None)
        cls.addClassCleanup(active.__setitem__, 0, False)
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        stack.enter_context(patch.dict(os. environ, ENV, clear=True))
        stack.enter_context(patch.object(sys, "path", [str(SCRIPTS), *sys.path]))
        global base, rivals, m1
        import run_baseline as base
        import run_rivals_dev30 as rivals
        import run_m1_dev30 as m1
        cls.items = rivals.select_items()
        cls.by_uid = {str(entry["uid"]): sample for entry, sample, _ in cls.items}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_frozen_population_and_causal_witnesses(self):
        self.assertEqual(len(self.items), 30)
        self.assertEqual(Counter(g["diagnosis"] for _, _, g in self.items), rivals.CLASS_COUNTS)
        self.assertEqual({k.split("||")[0] for k in rivals.load_mismatch(self.items)}, {"6690", "6083"})
        for uid, sample in self.by_uid.items():
            with self.subTest(uid=uid):
                visible = {k: sample[k] for k in ("question_info", "history_info")}
                forbidden = dict.fromkeys(("uid", "features", "related_history", "gold", "cur_question_error_rate",
                                           "concept_stats", "future_info"), object())
                evidence = m1.extract_symbolic_evidence(visible)
                self.assertEqual(m1.extract_symbolic_evidence({**visible, **forbidden}), evidence)
                prior = [rivals._parse_visible_turn(text) for text in visible["history_info"]]
                current = rivals._parse_visible_turn(visible["question_info"])["qid"]
                for field, outcome, limit in (("positive_anchors", "正确", 5), ("recent_wrong_context", "错误", 2)):
                    self.assertLessEqual(len(evidence[field]), limit)
                    for row in evidence[field]:
                        actual = prior[-row["turns_ago"]]
                        self.assertEqual((row["qid"], row["outcome"], row["date"]),
                                         (actual["qid"], outcome, actual["timestamp"][:10]))
                        self.assertEqual(actual["outcome"], outcome)
                        self.assertNotEqual(row["qid"], current)
                        self.assertTrue(0 < len(row["content"]) <= 220)
        evidence = m1.extract_symbolic_evidence(self.by_uid["6690"])
        self.assertEqual((evidence["leaf_stats"]["count"], evidence["leaf_stats"]["acc"]), (3, 2 / 3))
        self.assertEqual([a["qid"] for a in evidence["positive_anchors"] if a["kc_match_level"] == "exact_leaf"],
                         ["3644", "3643"])
        transfer = m1.extract_symbolic_evidence(self.by_uid["2077"])
        self.assertIn("1334", [a["qid"] for a in transfer["positive_anchors"]])

    def test_symbolic_ranking_nonroot_context_and_full_text(self):
        # These strings differ under literal matching. L1 removes 的, Unicode
        # punctuation/whitespace, and folds fullwidth Ａ to A.
        stem = "一盒彩笔比另一盒彩笔多一些，老师请同学按从少到多的顺序摆好。" * 3 + "最后一盒还要加上三支。"
        # As in the official visible rendering, paths start AFTER the taxonomy root.
        history = [turn(i, 1, "图形, 长方形", "正确") for i in range(1, 195)]
        history += [turn(195, 2, "数与量, Ａ的，份", "正确", stem),
                    turn(196, 3, "数与量, 倍数", "正确"),
                    turn(197, 4, "数与量, 倍数", "错误"),
                    turn(198, 5, "数与量, A份", "错误"),
                    turn(199, 6, "图形, 圆", "正确")]
        sample = {"history_info": history, "question_info": turn(200, 7, "数与量, A 份", "错误")}
        e = m1.extract_symbolic_evidence(sample)
        self.assertEqual(e["leaf_kc"], "A份")
        self.assertEqual((e["leaf_stats"]["count"], e["leaf_stats"]["acc"],
                          e["leaf_stats"]["days_since_last_correct"], e["leaf_stats"]["last_attempt_outcome"]),
                         (2, 0.5, 5, "错误"))
        self.assertEqual((e["recent_10_acc"], e["overall_acc"]), (8 / 10, 197 / 199))
        self.assertEqual((e["sibling_stats"]["count"], e["sibling_stats"]["acc"]), (2, 0.5))
        self.assertEqual((e["MASTERY_SIGNAL"], e["TEMPORAL_DECAY_SIGNAL"]), ("MODERATE", "LONG_GAP_FORGETTING"))
        self.assertEqual([(a["qid"], a["kc_match_level"], a["turns_ago"], a["days_ago"])
                          for a in e["positive_anchors"]], [("195", "exact_leaf", 5, 5), ("196", "sibling_module", 4, 4)])
        self.assertIn(stem, e["positive_anchors"][0]["content"])
        self.assertEqual([r["qid"] for r in e["recent_wrong_context"]], ["198", "197"])

    def test_signal_boundaries_and_empty_history_matches(self):
        for correct, gap, mastery, decay in [(0, 1, "COLD_OR_LOW", "NEVER_CORRECT"),
                                              (9, 1, "COLD_OR_LOW", "RECENT_ACTIVE"),
                                              (10, 5, "MODERATE", "LONG_GAP_FORGETTING"),
                                              (12, 4, "MODERATE", "RECENT_ACTIVE"),
                                              (13, 4, "ESTABLISHED", "RECENT_ACTIVE"),
                                              (20, 5, "ESTABLISHED", "LONG_GAP_FORGETTING")]:
            with self.subTest(correct=correct, gap=gap):
                history = [turn(i, 1, "图形, 正方形", "正确") for i in range(1, 180)]
                history += [turn(180 + i, 8 - gap, "计算, 加法", "正确" if i < correct else "错误") for i in range(20)]
                sample = {"history_info": history, "question_info": turn(200, 8, "计算, 加法", "错误")}
                evidence = m1.extract_symbolic_evidence(sample)
                self.assertEqual((evidence["MASTERY_SIGNAL"], evidence["TEMPORAL_DECAY_SIGNAL"]), (mastery, decay))
                self.assertTrue(evidence["ACTIVE_SUBSPACE_HINT"])
        sample["question_info"] = turn(200, 8, "统计, 平均数", "错误")
        empty = m1.extract_symbolic_evidence(sample)
        self.assertEqual(empty["positive_anchors"], [])
        self.assertEqual(empty["recent_wrong_context"], [])
        self.assertEqual(empty["MASTERY_SIGNAL"], "COLD_OR_LOW")
        m1.validate_diag(diagnosis(None), empty)
        with self.assertRaises(base.HaltRun):
            m1.validate_diag(diagnosis("1"), empty)

    def test_train940_fixed_priors_and_held_out_exclusion(self):
        checked = m1.verify_train940()
        self.assertEqual((checked["train_episodes"], checked["held_out_excluded"]), (940, 60))
        self.assertGreater(checked["positive_anchor_available"], 0)
        self.assertEqual(sum(checked["mastery_counts"].values()), 940)
        self.assertEqual(sum(checked["decay_counts"].values()), 940)
        self.assertEqual(sum(sum(counts.values()) for counts in checked["train_labels_by_signals"].values()), 940)

    def test_anchor_validation_and_stage_isolation(self):
        sample = self.by_uid["6690"]
        e = m1.extract_symbolic_evidence(sample)
        diag = diagnosis("3644")
        m1.validate_diag(diag, e)
        for changes in ({"positive_anchor_qid": None}, {"positive_anchor_qid": 3644}, {"positive_anchor_qid": "2200"},
                        {"positive_anchor_qid": "3645"}, {"positive_anchor_qid": "9999999"},
                        {"strategy": "Analogical Transfer"}, {"diagnosis": "made up"}, {"extra": 1}):
            with self.subTest(changes=changes), self.assertRaises(base.HaltRun):
                m1.validate_diag({**diag, **changes}, e)
        anchor = next(a for a in e["positive_anchors"] if a["qid"] == "3644")
        clean = m1.teach_messages(sample, diag, e)
        single_prior = [None] * 199
        single_prior[-anchor["turns_ago"]] = sample["history_info"][-anchor["turns_ago"]]
        self.assertEqual(clean, m1.teach_messages({**sample, "history_info": single_prior, "features": object()}, diag, e))
        user = clean[-1]["content"]
        for included in ("3644", anchor["date"], diag["reason"], diag["structural_comparison"], diag["anchor_bridge"]):
            self.assertIn(included, user)
        for excluded in ("3643", "2200", "recent_wrong_context", "MASTERY_SIGNAL"):
            self.assertNotIn(excluded, user)
        for bad in (teaching("2200"), teaching("9999999"), {"content": teaching("3644")["content"] + " [2200]"}):
            with self.subTest(bad=bad), self.assertRaises(base.HaltRun):
                m1.validate_teach(bad, diag)

    def test_cognitive_budget_validation(self):
        diag, good = diagnosis("3644"), teaching("3644")["content"]
        # Bracketed QID strings normalize cleanly while invalid/int/wrong QIDs still halt.
        bracketed = diagnosis("[3644]")
        m1.validate_diag(bracketed, m1.extract_symbolic_evidence(self.by_uid["6690"]))
        self.assertEqual(bracketed["positive_anchor_qid"], "3644")
        # Natural stylistic variation (e.g., two questions) is measured honestly without crashing T=0 runs.
        m1.validate_teach({"content": good}, diag)
        m1.validate_teach({"content": good.replace("。", "？", 1)}, diag)
        # Unapproved / hallucinated QIDs are strictly rejected.
        for bad in (teaching("2200"), teaching("9999999"), {"content": good + " [2200]"}, {"content": ""}):
            with self.subTest(bad=bad), self.assertRaises(base.HaltRun):
                m1.validate_teach(bad, diag)

    def test_correct_only_citation_rates_and_flags(self):
        sample = self.by_uid["6690"]
        pred = diagnosis("3644")
        gold = {"diagnosis": "Procedural Error", "content": "参考[3644]。"}
        grade = {"diagnosis_correct": True, "memory_correct": [True] * 3, "content_scores": dict.fromkeys(base.SCORES, 3)}
        prior = {"3644": "正确", "2200": "错误"}

        def flags(content):
            return m1._response_metrics({**pred, "content": content}, grade, sample, gold, prior)

        self.assertTrue(flags("看看[3644]。")["correct_anchor_rate"])
        mixed = flags("想想[3644]、[2200]和[9999999]。Retrieval Practice：设x为未知数。")
        for name in ("valid_prior_qid_cited", "cited_gold_anchor_overlap", "hallucinated_qid_cited",
                     "english_meta_tag_flag", "algebra_or_formula_flag"):
            self.assertTrue(mixed[name], name)
        self.assertFalse(mixed["correct_anchor_rate"])
        self.assertFalse(mixed["correct_anchor_precision"])
        absent = flags("先数一数苹果。")
        self.assertFalse(absent["correct_anchor_rate"])
        self.assertIsNone(absent["correct_anchor_precision"])

    def test_dry_run_cli_without_credentials_or_writes(self):
        code = ("import sys,runpy; sys.path.insert(0,sys.argv.pop(1)); "
                "from test_m1_dev30 import offline_guard; sys.addaudithook(offline_guard); "
                "sys.argv.pop(0); runpy.run_path(sys.argv[0],run_name='__main__')")
        proc = subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPTS), str(SCRIPTS / "run_m1_dev30.py"),
                               "--dry-run", "--output-dir", str(self.tmp / "forbidden-output")],
                              env=FIXED_ENV, cwd=self.tmp, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertRegex(proc.stdout.lower(), r"requests\s*[:=]\s*0|0\s+(?:model |api )?requests")
        self.assertIn("estimated token budget", proc.stdout.lower())
        self.assertRegex(proc.stdout, r"(?i)M1-Diag[^\n]*[0-9][0-9,]{3,}")
        self.assertRegex(proc.stdout, r"(?i)M1-Teach[^\n]*[0-9][0-9,]{3,}")
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_token_reservation_stops_before_http(self):
        with patch.object(base.requests.Session, "post", side_effect=AssertionError("Unexpected HTTP")) as post:
            with self.assertRaisesRegex(base.HaltRun, "token cap"), redirect_stdout(io.StringIO()):
                m1.main(["--execute", "--output-dir", str(self.tmp), "--max-total-tokens", "1"])
        post.assert_not_called()

    def test_report_collision_precedes_run_or_http(self):
        source = AUDIT / "diagnosis_separability_audit.json"
        before = source.read_bytes()
        with patch.object(base.requests.Session, "post", side_effect=AssertionError("Unexpected HTTP")) as post:
            with self.assertRaises(base.HaltRun):
                m1.main(["--execute", "--run-dir", str(self.tmp / "m1"),
                         "--report-prefix", str(source.with_suffix(""))])
        post.assert_not_called()
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_invalid_attempt_allowance_survives_restart(self):
        run = self.tmp / "capped"
        args = ["--execute", "--run-dir", str(run), "--retries", "0"]
        invalid = completion_response(TUTOR, diagnosis("9999999"))
        with patch.object(base.requests.Session, "post", autospec=True, return_value=invalid) as post:
            with self.assertRaises(base.HaltRun):
                m1.main(args)
            receipt = (run / "requests.jsonl").read_bytes()
            row, = read_rows(run / "requests.jsonl")
            self.assertFalse(row["valid"])
            self.assertEqual((row["stage"], row["attempt"], base.metered_tokens(row)), ("M1-Diag", 1, 27))
            with self.assertRaisesRegex(base.HaltRun, "attempt limit"):
                m1.main([*args, "--resume"])
            post.assert_called_once()
        self.assertEqual((run / "requests.jsonl").read_bytes(), receipt)
        self.assertEqual(list((run / "items").iterdir()), [])
        self.assertFalse((run / "COMPLETE").exists())

    def test_mock_pipeline_checkpoint_replay_and_paired_report(self):
        run = self.tmp / "m1"
        prefix = self.tmp / f"comparison_dev30_B0_R1_R2_M1__judge-{JUDGE}"
        args = ["--execute", "--run-dir", str(run), "--report-prefix", str(prefix), "--output-dir", str(self.tmp),
                "--max-total-tokens", "600000", "--retries", "8"]
        replies = {}
        scores = dict(zip(base.SCORES, (2, 3, 4, 5)), overall_score=4, reason="Offline rubric fixture.")
        cfg = base.grader.GradeConfig(JUDGE, 0.0, 2500, 1, False)
        for _, sample, gold in self.items:
            e = m1.extract_symbolic_evidence(sample)
            anchor = next((a["qid"] for a in e["positive_anchors"]), None)
            diag, teach = diagnosis(anchor), teaching(anchor)
            replies[base.digest(m1.diag_messages(sample, e))] = ("diag", diag)
            replies[base.digest(m1.teach_messages(sample, diag, e))] = ("teach", teach)
            # Capture the exact official message bytes offline. Only prompts from
            # these two grader paths are recognized by the fake HTTP endpoint.
            for stage in ("teaching_grade", "semantic_diagnosis"):
                answer = scores if stage == "teaching_grade" else {"match": gold["diagnosis"] == "Recall Failure"}
                if stage == "semantic_diagnosis" and gold["diagnosis"] == diag["diagnosis"]:
                    continue
                with patch.object(base.grader, "chat_completion_with_retry", return_value=json.dumps(answer)) as stub:
                    if stage == "teaching_grade":
                        base.grader._grade_content_with_gpt(cfg, base.grader._norm_text(teach["content"]),
                                                           base.grader._norm_text(gold["content"]))
                    else:
                        base.grader._judge_match_with_gpt(cfg, task="diagnosis", query="Choose the correct diagnosis label.",
                                                          gold_answer=gold["diagnosis"], pred_answer=diag["diagnosis"])
                replies[base.digest(stub.call_args.kwargs["messages"])] = (stage, answer)
        calls = []
        interrupt = True

        def post(session, url, **kwargs):
            nonlocal interrupt
            self.assertEqual(url, URL + "/chat/completions")
            payload = kwargs["json"]
            stage, answer = replies[base.digest(payload["messages"])]
            self.assertEqual(payload["temperature"], 0.0)
            self.assertEqual(payload["response_format"], {"type": "json_object"})
            if stage in ("diag", "teach"):
                self.assertEqual((payload["model"], payload["reasoning_effort"]), (TUTOR, "low"))
                self.assertEqual(payload["max_tokens"], 2048 if stage == "diag" else 1500)
            else:
                self.assertEqual((payload["model"], payload["max_tokens"]), (JUDGE, 2500))
            # First item already committed; second diagnosis is durable but
            # teaching did not reach the fake provider. Resume must replay it.
            if stage == "teach" and calls.count("teach") == 1 and interrupt:
                interrupt = False
                raise KeyboardInterrupt("simulated interruption")
            if stage == "diag" and not calls:
                calls.append("invalid_diag")
                answer = {**answer, "positive_anchor_qid": "9999999"}
            else:
                calls.append(stage)
            return completion_response(payload["model"], answer)

        with patch.object(base.requests.Session, "post", autospec=True, side_effect=post), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(KeyboardInterrupt, "simulated"):
                m1.main(args)
            self.assertTrue((run / "items/01/grades.jsonl").is_file())
            self.assertFalse((run / "items/02").exists())
            self.assertFalse((run / "COMPLETE").exists())
            self.assertEqual(calls.count("diag"), 2)
            m1.main([*args, "--resume"])
            self.assertEqual(Counter(calls), {"invalid_diag": 1, "diag": 30, "teach": 30, "teaching_grade": 30,
                                              "semantic_diagnosis": 22})
            saved = {p: p.read_bytes() for p in [run / "requests.jsonl", run / "predictions.jsonl", run / "grades.jsonl",
                                                 prefix.with_suffix(".md"), prefix.with_suffix(".json")]}
            prefix.with_suffix(".md").unlink()  # A crash between the two independent report renames.
            m1.main([*args, "--resume"])
            self.assertEqual(len(calls), 113)
            self.assertTrue(all(path.read_bytes() == data for path, data in saved.items()))
        self.assertEqual({p.name for p in (run / "items").iterdir()}, {f"{i:02d}" for i in range(1, 31)})
        self.assertTrue((run / "COMPLETE").is_file())
        ledger = read_rows(run / "requests.jsonl")
        self.assertEqual(Counter(row["stage"] for row in ledger),
                         {"M1-Diag": 31, "M1-Teach": 30, "diagnosis_judge": 22, "teaching_judge": 30})
        self.assertTrue(all(row["http_status"] == 200 for row in ledger))
        self.assertTrue(all(row["valid"] for row in ledger[1:]))
        self.assertFalse(ledger[0]["valid"])
        self.assertTrue(ledger[0]["validation_error"])
        self.assertEqual(base.metered_tokens(ledger[0]), 27)
        self.assertEqual(ledger[0]["prompt_sha256"], ledger[1]["prompt_sha256"])
        protocol = json.loads((run / "protocol.json").read_bytes())
        for k, value in {"judge": JUDGE, "tutor": TUTOR, "python_hash_seed": 42, "temperature": 0,
                         "tutor_reasoning_effort": "low", "judge_output_cap": 2500}.items():
            self.assertEqual(protocol[k], value)
        self.assertEqual(json.loads((run / "summary.json").read_bytes())["samples"], 30)
        r1 = AUDIT / "runs" / f"dev30-puretext-R1-profile__gpt-5-mini-effort-low__judge-{JUDGE}"
        for filename, inherited in (("predictions.jsonl", "memory"), ("grades.jsonl", "memory_correct")):
            source = base.keyed_rows(r1 / filename)
            rows = read_rows(run / filename)
            self.assertEqual([r["_key"] for r in rows], [entry["_key"] for entry, _, _ in self.items])
            for i, r in enumerate(rows, 1):
                self.assertEqual(r[inherited], source[r["_key"]][inherited])
                self.assertEqual(read_rows(run / "items" / f"{i:02d}" / filename), [r])
        self._check_report(prefix, run)

    def _check_report(self, prefix, run):
        report = json.loads(prefix.with_suffix(".json").read_bytes())
        md = prefix.with_suffix(".md").read_text()
        self.assertEqual(report["judge"], JUDGE)
        s1 = json.loads((AUDIT / "diagnosis_separability_audit.json").read_bytes())["models"]["models"]["S1"]
        preds = base.keyed_rows(run / "predictions.jsonl")
        for name, split in (("all", "dev30_pure_text"), ("clean", "clean28")):
            items = [item for item in self.items if name == "all" or str(item[0]["uid"]) not in {"6690", "6083"}]
            group = report["subsets"][name]
            arms = group["arms"]
            self.assertEqual(group["count"], len(items))
            self.assertTrue(group["gates"])
            for label, model in (("S1-RandomForest", "forest"), ("S1-Tree d=3", "tree3")):
                expected = s1[model]["scores"][split]
                for key in ("accuracy", "macro_f1", "confusion_matrix"):
                    self.assertEqual(arms[label]["task2"][key], expected[key])
                self.assertIn(label, md)
            diagnosis_metrics = arms["M1"]["task2"]
            self.assertAlmostEqual(diagnosis_metrics["accuracy"], 14 / len(items))
            self.assertAlmostEqual(diagnosis_metrics["exact_accuracy"], 8 / len(items))
            self.assertEqual(diagnosis_metrics["td_f1"], 0)
            self.assertEqual(diagnosis_metrics["per_class"]["PE"]["recall"], 1)
            self.assertEqual(diagnosis_metrics["td_vs_pe"]["correct"], 8)
            self.assertEqual(arms["M1"]["task3"]["T-Avg"], 3.5)
            faithful = arms["M1"]["faithfulness"]
            self.assertEqual(faithful["gold_median_char_length"], 228 if name == "all" else 232)
            self.assertEqual(faithful["hallucinated_qid_cited"]["count"], 0)
            self.assertEqual(faithful["correct_anchor_rate"]["count"], faithful["valid_prior_qid_cited"]["count"])
            self.assertEqual(faithful["median_char_length"], statistics.median(len(preds[e["_key"]]["content"]) for e, _, _ in items))
            for rival in ("B0", "R2"):
                arm_dir = next((AUDIT / "runs").glob(f"dev30-puretext-{rival}*__judge-{JUDGE}"))
                prior_grades = base.keyed_rows(arm_dir / "grades.jsonl")
                for metric in (*base.SCORES, "overall_score", "T-Avg"):
                    tally = group["paired"]["M1 vs " + rival][metric]
                    expected = dict.fromkeys(("win", "tie", "loss"), 0)
                    score = arms["M1"]["task3"][metric]  # identical fixture grades on every item
                    for entry, _, _ in items:
                        prior = prior_grades[entry["_key"]]["content_scores"]
                        other = statistics.mean(prior[k] for k in base.SCORES) if metric == "T-Avg" else prior[metric]
                        expected["win" if score > other else "loss" if score < other else "tie"] += 1
                    self.assertEqual(tally, expected)
        self.assertEqual(len(report["residual_failures"]), 8)


if __name__ == "__main__":
    if not seeded_venv():
        os.execve(str(PYTHON), [str(PYTHON), "-B", __file__, *sys.argv[1:]], FIXED_ENV)
    unittest.main()
