"""Offline regression tests. Run with audit/longtutor/.venv/bin/python -B."""
import os
import sys

# The official schema contains a set, so verify it with the frozen interpreter seed.
if __name__ == "__main__" and os. environ.get("PYTHONHASHSEED") != "42":
    os.execve(sys.executable, [sys.executable, "-B", __file__, *sys.argv[1:]],
              {"PATH": os.defpath, "HOME": "/private/tmp", "PYTHONHASHSEED": "42"})

sys.dont_write_bytecode = True
from collections import Counter
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
B0 = ROOT / "runs/dev60-gpt-5-mini-effort-low__judge-gemini-2.5-flash"
URL = "https://rivals-offline.invalid/v1"
ENV = {"OPENAI_API_KEY": "offline-fixture-only", "OPENAI_BASE_URL": URL,
       "PATH": os.defpath, "PYTHONHASHSEED": "42", "HOME": "/private/tmp", "GIT_OPTIONAL_LOCKS": "0"}
COUNTS = {"Recall Failure": 6, "Conceptual Gap": 9, "Procedural Error": 8, "Transfer Deficit": 7}


def guard(event, args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise AssertionError(f"Offline suite blocked {event}")
    if event in ("os.rename", "os.mkdir", "os.remove", "os.rmdir"):
        paths = args[:2] if event == "os.rename" else args[:1]
        for target in paths:
            if isinstance(target, (str, bytes)) and os.path.isabs(target):
                if not Path(os.fsdecode(target)).resolve().is_relative_to(Path("/private/tmp")):
                    raise AssertionError(f"Test modification outside temporary tree: {target}")
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = Path(os.fsdecode(args[0]))
        if path.name == ".local-config":
            raise AssertionError("Offline suite blocked dotenv read")
        writes = args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        if writes and not path.resolve().is_relative_to(Path("/private/tmp")):
            raise AssertionError(f"Test write outside temporary tree: {path}")


if __name__ == "__main__":
    sys.addaudithook(guard)

import run_baseline as base
import run_rivals_dev30 as runner
from baseline_summary import DIAGNOSIS_CODES

OFFICIAL_PROMPTS = base.tutor._build_prompts


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class OfflineRivals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os. environ, ENV, clear=True):
            cls.items = runner.select_items()
        cls.uid = {str(e["uid"]): (e, s, g) for e, s, g in cls.items}

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(dir="/private/tmp")))
        self.r1, self.r2, self.out = (self.tmp / name for name in ("r1", "r2", "reports"))
        self.paths = ["--r1-dir", str(self.r1), "--r2-dir", str(self.r2), "--b0-dir", str(B0),
                      "--out-dir", str(self.out)]
        stack.enter_context(patch.dict(os. environ, ENV, clear=True))
        stack.enter_context(patch.object(socket, "socket", side_effect=AssertionError("socket blocked")))
        stack.enter_context(patch.object(base, "ENV_PATH", self.tmp / ".local-config"))
        self.calls = []
        self.current = None
        self.judge = "gemini-2.5-flash"
        self.judge_system = None
        self.log = io.StringIO()
        stack.enter_context(redirect_stdout(self.log))
        stack.enter_context(patch.object(base.requests.Session, "post", autospec=True, side_effect=self.reply))

    def test_frozen_population_and_mismatch(self):
        manifest = rows(ROOT / "frozen/dev60.manifest.jsonl")
        features = rows(ROOT / "frozen/dev60.features.jsonl")
        expected = [entry["_key"] for entry, sample in zip(manifest, features, strict=True)
                    if re.search(r"question_\d+-image_\d+", sample["question_info"]) is None]
        self.assertEqual([entry["_key"] for entry, _, _ in self.items], expected)
        self.assertEqual(len(set(expected)), 30)
        self.assertEqual(Counter(gold["diagnosis"] for _, _, gold in self.items), COUNTS)
        self.assertEqual({key.split("||")[0] for key in runner.load_mismatch(self.items)}, {"6690", "6083"})

    def test_profile_visibility_and_l1(self):
        _, sample, _ = self.uid["6690"]
        visible = {k: sample[k] for k in ("history_info", "question_info")}
        profile, meta = runner.build_normalized_profile(visible)
        poisoned = dict(sample, uid="unrelated student", features={"cur_question_error_rate": object()},
                        related_history=object(), gold=object(), future_info=object())
        self.assertEqual((profile, meta), runner.build_normalized_profile(poisoned))
        self.assertEqual(len(meta["history"]), 199)
        self.assertEqual(meta["current"]["qid"], "3645")
        self.assertEqual({r["qid"] for r in meta["leaf_matches"]}, {"2200", "3643", "3644"})
        self.assertEqual(meta["leaf_stats"]["correct"], 2)
        self.assertEqual(meta["leaf_stats"]["count"], 3)
        self.assertIn("多边形的内角和", sample["question_info"])
        self.assertTrue(all("多边形内角和" in s for s in sample["history_info"]
                            if re.match(r"\[(2200|3643|3644)\]", s)))
        self.assertNotIn("2201", {r["qid"] for r in meta["leaf_matches"]})  # Related only by meaning.
        _, transfer, _ = self.uid["2077"]
        block, other = runner.build_normalized_profile(transfer)
        self.assertIn("1334", {r["qid"] for r in other["solved_anchors"]})
        self.assertIn("[1334]", block)
        self.assertLessEqual(len(other["solved_anchors"]), 5)

    def test_days_since_last_correct(self):
        def record(qid, day, concept, outcome):
            return (f"[{qid}]\n填空: 一共有几颗糖？\n知识点: 数与量, {concept}\n"
                    f"时间: 2021-05-{day:02d}T12:00:00\n结果: {outcome}")

        history = [record(i, 1, "个位", "正确") for i in range(1, 198)]
        history.extend((record(198, 3, "十位", "正确"), record(199, 10, "十位", "错误")))
        _, meta = runner.build_normalized_profile({
            "history_info": history, "question_info": record(200, 12, "十位", "错误")})
        stats = meta["leaf_stats"]
        self.assertEqual((stats["count"], stats["correct"]), (2, 1))
        self.assertEqual((stats["days_since_last"], stats["days_since_last_correct"]), (2, 9))

    def test_step2_anchor_contract(self):
        _, sample, _ = self.uid["2077"]
        _, meta = runner.build_normalized_profile(sample)
        reply = {"anchor_qid": "1334", "anchor_rationale": "这两道题里都有转移。",
                 "content": "你在[1334]里比较过两队人数，还记得怎么画图吗？"}
        runner.validate_step2(reply, meta)
        for overrides in ({"anchor_qid": "9999999"}, {"anchor_qid": None}, {"anchor_qid": 1334},
                          {"content": "先想一想？"}, {"anchor_qid": meta["current"]["qid"]},
                          {"anchor_rationale": ""}, {"extra": "ignored?"}):
            with self.subTest(overrides=overrides), self.assertRaises(base.HaltRun):
                runner.validate_step2(dict(reply, **overrides), meta)
        never_solved = dict(sample, history_info=[r.replace("结果: 正确", "结果: 错误")
                                                  for r in sample["history_info"]])
        _, meta = runner.build_normalized_profile(never_solved)
        runner.validate_step2({"anchor_qid": None, "anchor_rationale": "没有相关或近期答对的旧题。",
                               "content": "先画一画两个筐，可以吗？"}, meta)

    def test_r2_needs_complete_r1(self):
        with self.assertRaises(base.HaltRun):
            runner.main(["--stage", "r2", "--execute", *self.paths])
        self.assertEqual(self.calls, [])
        self.assertFalse(self.r2.exists())

    def test_citation_metrics(self):
        _, sample, _ = self.uid["6690"]
        evidence = runner.citation_metrics("在[3643]和[3645]之间找不同。设边数为x。[9999999]",
                                          sample, "想一想[3643]。")
        for field in ("valid_prior_qid_cited", "hallucinated_qid_cited", "cited_gold_anchor_overlap",
                      "algebra_or_formula_flag"):
            self.assertIs(evidence[field], True, field)
        current = runner.citation_metrics("看看[3645]。", sample, "目前这一题[3645]。")
        for field in ("valid_prior_qid_cited", "hallucinated_qid_cited", "algebra_or_formula_flag"):
            self.assertIs(current[field], False, field)
        self.assertIsNone(current["cited_gold_anchor_overlap"])
        self.assertIs(runner.citation_metrics("[3643]", sample, "[2200]")["cited_gold_anchor_overlap"], False)

    def test_dry_run_cli(self):
        # Execute the real __main__ path under the same socket and filesystem audit hook.
        code = ("import sys, runpy; sys.path.insert(0, sys.argv.pop(1)); "
                "from test_rivals_dev30 import guard; sys.addaudithook(guard); "
                "sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name='__main__')")
        proc = subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPTS),
                               str(SCRIPTS / "run_rivals_dev30.py"), "--stage", "all", *self.paths],
                              cwd=self.tmp, env={k: ENV[k] for k in ("PATH", "HOME", "PYTHONHASHSEED", "GIT_OPTIONAL_LOCKS")},
                              capture_output=True, text=True, timeout=45)
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertRegex(proc.stdout.lower(), r"requests\s*[:=]?\s*0|0\s+(?:api |model )?requests")
        self.assertIn("30", proc.stdout)
        self.assertIn("token", proc.stdout.lower())
        self.assertEqual(list(self.tmp.iterdir()), [])

    def reply(self, session, url, *, json: dict, **kwargs):
        """Intercept the actual serialized API payload, before socket construction."""
        payload = json
        self.assertEqual(url, URL + "/chat/completions")
        self.assertEqual(payload["temperature"], 0)
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        system, user = [m["content"] for m in payload["messages"]]
        if payload["model"] == "gpt-5-mini":
            self.assertEqual(payload["reasoning_effort"], "low")
            stage = {4096: "r1", 2048: "r2"}[payload["max_tokens"]]
            index = sum(kind == stage for kind, _ in self.calls)
            self.current = self.items[index]
            entry, sample, gold = self.current
            block, meta = runner.build_normalized_profile(sample)
            self.assertIn(sample["question_info"], user)
            self.assertIn(block, user)
            self.assertLessEqual(len(block), 800)
            if stage == "r1":
                official_system, official_user = OFFICIAL_PROMPTS(sample, gold)
                self.assertEqual(system, official_system)
                self.assertEqual(user.replace(block + "\n\n", "", 1), official_user)
                obj = {"diagnosis": "Procedural Error", "strategy": "Stepwise Scaffolding",
                       "reason": "夹具判断步骤出错。", "content": "R1教学示例。", "memory": [
                           {"id": f"Q{i}", "answer": "夹具记忆作答。"} for i in range(1, 4)]}
            else:
                for locked in ("Procedural Error", "Stepwise Scaffolding", "夹具判断步骤出错。"):
                    self.assertIn(locked, user)
                for excluded in ("### INTERACTION HISTORY", "### MEMORY QUERIES", "R1教学示例。",
                                 "夹具记忆作答。", gold["content"], gold["reason"]):
                    self.assertNotIn(excluded, user)
                anchor = next((r["qid"] for r in meta["solved_anchors"]), None)
                content = f"想想你做过的[{anchor}]，先数一数，好吗？" if anchor else "我们先数一数，好吗？"
                if index == 0:
                    content += " 你还记得[9999999]吗？"  # Independent of the declared, valid anchor.
                obj = {"anchor_qid": anchor, "anchor_rationale": "相关旧题" if anchor else "没有相关记录",
                       "content": content}
        else:
            self.assertEqual(payload["model"], self.judge)
            self.assertEqual(payload["max_tokens"], 2500)
            entry, sample, gold = self.current
            if user.startswith("TASK:"):
                stage = "semantic"
                self.assertFalse(any(kind == "r2" for kind, _ in self.calls), "R2 regraded Task 1 or 2")
                obj = {"match": False}
            else:
                stage = "teaching"
                self.assertTrue(user.startswith("GOLD:\n" + base.grader._norm_text(gold["content"]) + "\n\nMODEL:\n"))
                self.assertIn("History Utilization (history_score)", system)
                self.assertIn("Comprehension & Difficulty (comprehension_score)", system)
                if self.judge_system is None:
                    self.judge_system = system
                self.assertEqual(system, self.judge_system)
                obj = dict(zip(base.SCORES, (2, 3, 4, 5)))
                obj.update(overall_score=3.5, reason="Synthetic official-rubric response.")
        self.calls.append((stage, entry["_key"]))
        return self. envelope(payload["model"], obj)

    @staticmethod
    def envelope(model, obj):
        response = base.requests.Response()
        response.status_code = 200
        response.encoding = "utf-8"
        response._content = json.dumps({
            "model": model, "usage": {"prompt_tokens": 10, "completion_tokens": 3},
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(obj, ensure_ascii=False)}}]
        }).encode()
        return response

    def test_preview_judge_all_with_b0_regrade_and_r1_seed(self):
        # Capture one real-format tutor ledger row using the offline HTTP fixture.
        with self.assertRaisesRegex(base.HaltRun, "token cap"):
            runner.main(["--stage", "r1", "--execute", "--max-total-tokens", "1", *self.paths])
        seed = self.r1 / "requests.jsonl"
        first, = rows(seed)
        keys = [entry["_key"] for entry, _, _ in self.items]
        entry, sample, gold = self.items[1]
        messages = runner.r1_messages(sample, gold, runner.build_normalized_profile(sample)[0])
        for row in (first, dict(first, _key=entry["_key"]),
                    dict(first, _key=entry["_key"], prompt_sha256=base.digest(messages), content="{}")):
            base.write_line(seed, row)

        source = self.tmp / "frozen-preds.jsonl"
        preds = base.keyed_rows(B0 / "predictions.jsonl")
        preds[keys[0]]["content"] = "Frozen B0 teaching fixture."
        for key in keys:
            base.write_line(source, preds[key])
        self.judge = "gemini-3-flash-preview"
        args = ["--judge", self.judge, "--stage", "all", "--out-dir", str(self.out),
                "--b0-source-preds", str(source), "--seed-r1-tutor-from", str(seed)]
        suffix = f"__gpt-5-mini-effort-low__judge-{self.judge}"
        b0, r1, r2 = [self.out / ("dev30-puretext-" + arm + suffix)
                      for arm in ("B0", "R1-profile", "R2-decoupled")]
        runner.main(args)
        self.assertFalse(self.out.exists())
        by_key = {item[0]["_key"]: item for item in self.items}
        process = base.grader._process_one_sample

        def grade(**kwargs):
            self.current = by_key[kwargs["key"]]  # B0 and cached tutors have no preceding HTTP tutor call.
            return process(**kwargs)

        with patch.object(base.grader, "_process_one_sample", grade):
            with self.assertRaisesRegex(base.HaltRun, "token cap"):
                runner.main([*args, "--execute", "--max-total-tokens", "65"])
            self.assertTrue((b0 / "items/01").is_dir())
            runner.main([*args, "--execute", "--resume"])
        self.assertEqual([k for stage, k in self.calls[1:] if stage == "r1"], keys[1:])
        self.assertEqual(rows(b0 / "predictions.jsonl"), rows(source))
        self.assertTrue((b0 / "COMPLETE").is_file())
        self.assertEqual(json.loads((b0 / "summary.json").read_text())["usage_ledger"]["tutor"]["request_count"], 0)
        for run in (b0, r1, r2):
            ledger = rows(run / "requests.jsonl")
            self.assertEqual({r["requested"] for r in ledger if r["role"] == "judge"}, {self.judge})
            self.assertEqual([r["_key"] for r in ledger if r["role"] == "tutor"], [] if run == b0 else keys)
        self.assertEqual(rows(r1 / "requests.jsonl")[0], first)
        prefix = self.out / f"comparison_dev30_B0_R1_R2__judge-{self.judge}"
        report = json.loads(prefix.with_suffix(".json").read_text())
        self.assertEqual(report["judge"], self.judge)
        self.assertEqual(set(report["subsets"]["all"]["arms"]), {"B0", "R1", "R2"})
        self.assertIn(self.judge, prefix.with_suffix(".md").read_text())

    def test_mock_pipeline_resume_and_report(self):
        # Interrupt after the first metered success but before it can be graded.
        with self.assertRaisesRegex(base.HaltRun, "token cap"):
            runner.main(["--stage", "r1", "--execute", "--max-total-tokens", "1", *self.paths])
        self.assertEqual(self.calls, [("r1", self.items[0][0]["_key"])])
        publish = runner.atomic_text

        def interrupted_export(path, text):
            if path == self.r1 / "grades.jsonl":
                raise OSError("simulated export interruption")
            publish(path, text)

        with patch.object(runner, "atomic_text", interrupted_export), self.assertRaisesRegex(OSError, "simulated"):
            runner.main(["--stage", "r1", "--execute", "--resume", *self.paths])
        self.assertTrue((self.r1 / "predictions.jsonl").exists())
        self.assertFalse((self.r1 / "grades.jsonl").exists())
        self.assertFalse((self.r1 / "COMPLETE").exists())
        runner.main(["--stage", "all", "--execute", "--resume", *self.paths])
        keys = [entry["_key"] for entry, _, _ in self.items]
        for stage in ("r1", "r2"):
            self.assertEqual([key for kind, key in self.calls if kind == stage], keys)
        self.assertEqual(Counter(key for kind, key in self.calls if kind == "teaching"), Counter(keys * 2))
        self.assertEqual(Counter(x["role"] for x in rows(self.r2 / "requests.jsonl")), {"tutor": 30, "judge": 30})
        for name, fields in (("predictions", ("memory", "diagnosis", "strategy", "reason")),
                             ("grades", ("memory_correct", "diagnosis_correct", "diagnosis_pred", "diagnosis_gold"))):
            r1, r2 = [rows(path / f"{name}.jsonl") for path in (self.r1, self.r2)]
            self.assertEqual([row["_key"] for row in r1], keys)
            self.assertEqual([row["_key"] for row in r2], keys)
            for first, second in zip(r1, r2, strict=True):
                for field in fields:
                    self.assertEqual(first[field], second[field])
        prefix = self.out / "comparison_dev30_B0_R1_R2"
        report = json.loads(prefix.with_suffix(".json").read_text())
        markdown = prefix.with_suffix(".md").read_text()
        for name, n in (("all", 30), ("clean", 28)):
            group = report["subsets"][name]
            self.assertEqual(group["count"], n)
            self.assertEqual(set(group["arms"]), {"B0", "R1", "R2"})
            self.assertEqual(group["paired"]["R2 vs R1"]["T-Avg"], {"win": 0, "tie": n, "loss": 0})
            keys_in_group = {r["_key"] for r in report["items"] if name == "all" or not r["kc_mismatch"]}
            b0_grades = [r for r in rows(B0 / "grades.jsonl") if r["_key"] in keys_in_group]
            losses = sum(r["memory_correct"][1] for r in b0_grades)
            self.assertEqual(group["paired"]["R1 vs B0"]["MR"], {"win": 0, "tie": n - losses, "loss": losses})
            gold_class = Counter(DIAGNOSIS_CODES[r["diagnosis_gold"]] for r in b0_grades)
            for code, cm in group["confusion"]["R1"]["matrix"].items():
                self.assertEqual(cm["PE"], gold_class[code])
                self.assertEqual(cm["PE"], sum(cm.values()))
            self.assertEqual(group["arms"]["R2"]["citation_counts"]["hallucinated_qid_cited"],
                             {"count": 1, "eligible": n})
            eligible = group["arms"]["B0"]["citation_counts"]["cited_gold_anchor_overlap"]["eligible"]
            self.assertEqual(eligible, 23 if name == "all" else 22)
        self.assertEqual(len(report["items"]), 30)
        self.assertEqual(len(report["residual_failures"]), 10)
        self.assertIn("夹具判断步骤出错。", markdown)
        before = list(self.calls)
        runner.main(["--stage", "all", "--resume", "--execute", *self.paths])
        self.assertEqual(self.calls, before)
        prefix.with_suffix(".md").unlink()
        runner.main(["--report-only", *self.paths])
        self.assertEqual(prefix.with_suffix(".md").read_text(), markdown)
        self.assertEqual(self.calls, before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
