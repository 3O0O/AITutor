"""Offline regression tests for the locked LongTutor M2 protocol."""
from collections import Counter
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parent
AUDIT = SCRIPTS.parent
ENV = {"PATH": os.defpath, "PYTHONHASHSEED": "42", "PYTHONDONTWRITEBYTECODE": "1",
       "GIT_OPTIONAL_LOCKS": "0"}
RF, CG, PE, TD = "Recall Failure", "Conceptual Gap", "Procedural Error", "Transfer Deficit"
COMPARE, FALLBACK = "NEURAL_TD_PE_COMPARE", "NEURAL_4WAY_FALLBACK"


def read_only_audit(event, args):
    if event.startswith("socket."):
        raise AssertionError(f"Unexpected network operation {event}")
    if event == "open":
        path, _, flags = args
        if isinstance(path, (str, bytes)) and Path(os.fsdecode(path)).name == ".local-config":
            raise AssertionError("Unexpected credential file access")
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC):
            raise AssertionError(f"Unexpected file write {path!r}")
    if event in {"os.mkdir", "os.rmdir", "os.remove", "os.rename", "os.link", "os.symlink",
                 "os.chmod", "os.chown", "os.utime", "os.truncate"}:
        raise AssertionError(f"Unexpected mutation {event}")


def turn(qid, kc="计数, 乘法, 成组", outcome="正确", day=7, hour=11, stem="有几组？"):
    # The XES visible renderer has already removed the taxonomy root.
    return (f"[{qid}]\n填空: {stem}\n知识点: {kc}\n"
            f"时间: 2021-05-{day:02d}T{hour:02d}:00:00\n结果: {outcome}")


def sample(history, current=None):
    return {"history_info": history, "question_info": current or turn("9000", outcome="错误", day=8)}


def diag_obj(anchor=None, label=PE):
    return {"diagnosis": label, "strategy": m1.STRATEGIES[label], "selected_anchor_qid": anchor,
            "common_principle": "相同数量的几组可以合起来数。", "anchor_required_actions": "圈出每组数量。",
            "target_required_actions": "找出每组数量。", "first_divergence_step": "none" if label == PE else "先判断所求。",
            "evidence_uncertainty": "只有正误记录，无法排除另一种解释。", "reason": "先确定两题要求的具体动作。",
            "anchor_bridge": "看看每组表示什么。" if anchor else "没有合适的先例。"}


def teach_obj(anchor=None):
    # Intentionally outside style/length targets. It must survive single-shot measurement.
    words = f"你之前做对过[{anchor.strip('[]')}]。我们可以画一画。" if anchor else "我们可以画一画。"
    return {"selected_anchor_qid": anchor, "content": f"小同学，{words}每组有几个？你能圈出来吗？",
            "private_solution": "仅供测试的私下解答。", "key_condition_check": "仅供测试的独立核对。"}


class OfflineM2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        stack.enter_context(patch.dict(os. environ, ENV, clear=True))
        stack.enter_context(patch.object(sys, "path", [str(SCRIPTS), *sys.path]))
        active = [True]
        sys.addaudithook(lambda event, args: read_only_audit(event, args) if active[0] else None)
        stack.callback(active.__setitem__, 0, False)
        global m2, m1, rivals, base
        import run_m2_dev30 as m2
        import run_m1_dev30 as m1
        import run_rivals_dev30 as rivals
        import run_baseline as base
        cls.items = rivals.select_items()

    def test_dual_scope_counts_ranking_latest_outcome_and_full_text(self):
        long_text = "小明把这些糖分给几个同学，" * 28 + "最后一颗要留给妹妹。"
        history = [turn(10, day=1, stem=long_text), turn(11, "计数, 乘法, 除法", day=2),
                   turn(12, "计数, 分数", day=3), turn(13, day=4),
                   turn(14, day=5), turn(15, day=5), turn(16, day=5),
                   turn(13, outcome="错误", day=6, stem="只用于诊断的旧错题。"),
                   turn(9000, day=7)]
        current = turn(9000, "计数, 乘法, 成 的 组", "错误", day=7, hour=10)
        history[-1] = turn(9000, day=7, hour=9)
        visible = sample(history, current)
        e = m2.extract_m2_symbolic_evidence(visible)
        self.assertEqual(m2.extract_m2_symbolic_evidence(
            {**visible, **dict.fromkeys(("uid", "features", "related_history", "gold", "future_info"), object())}), e)
        leaf, related = e["leaf_stats"], e["related_stats"]
        self.assertEqual((leaf["count"], leaf["correct"], leaf["acc"], leaf["days_since_last_correct"]),
                         (7, 6, 6 / 7, 0))
        self.assertEqual((related["count"], related["correct"], related["acc"], related["acc_round2"]),
                         (9, 8, 8 / 9, 0.89))
        self.assertEqual((related["days_since_last_attempt"], related["days_since_last_correct"]), (0, 0))
        pool = e["positive_anchors"]
        self.assertEqual([a["qid"] for a in pool], ["16", "15", "14", "10", "11"])
        self.assertIn(long_text, pool[3]["content"])
        self.assertEqual((pool[3]["date"], pool[3]["shared_concept"]), ("2021-05-01", "成组"))
        self.assertTrue(all(a["latest_visible_outcome"] == "正确" for a in pool))
        self.assertIn("13", [r["qid"] for r in e["recent_wrong_context"]])

    def test_whole_days_thresholds_rounding_and_novelty(self):
        # Only 4 whole days have elapsed at 10:00 on the 8th since 11:00 on the 3rd.
        cases = [
            (1, 1, 3, COMPARE), (1, 1, 2, "RF_BYPASS"), (4, 5, 2, FALLBACK),
            (81, 101, 2, FALLBACK),  # 0.80198 -> 0.80
            (49, 99, 7, "CG_BYPASS"), (50, 101, 7, COMPARE),  # 0.49505 -> 0.50
            (3, 4, 7, COMPARE), (2, 3, 7, COMPARE), (0, 2, 7, "CG_BYPASS")]
        for hit, n, day, route in cases:
            for cold_leaf in (False, True):
                with self.subTest(hit=hit, n=n, day=day, cold_leaf=cold_leaf):
                    kc = "计数, 乘法, 分发" if cold_leaf else "计数, 乘法, 成组"
                    history = [turn(i, kc, "正确" if i < hit else "错误", day) for i in range(n)]
                    e = m2.extract_m2_symbolic_evidence(sample(history, turn(9000, day=8, hour=10)))
                    self.assertIs(e["NEW_SUBSKILL_TRANSFER"], cold_leaf and hit / n >= 0.75)
                    self.assertEqual(m2.route_m2(e), route)
                    self.assertEqual(m2.s2_prediction(e), {"RF_BYPASS": RF, "CG_BYPASS": CG}.get(route, PE))

    def test_unavailable_history_observed_zero_and_absent_eligible_anchor(self):
        for value in ({}, {"history_info": None}):
            e = m2.extract_m2_symbolic_evidence({"question_info": turn(9000), **value})
            self.assertIsNone(e["related_stats"]["count"])
            self.assertEqual(m2.route_m2(e), FALLBACK)
            self.assertEqual(m2.s2_prediction(e), PE)
        for hist in ([], [turn(1, "图形, 圆")]):
            e = m2.extract_m2_symbolic_evidence(sample(hist))
            self.assertEqual(e["related_stats"]["count"], 0)
            for field in ("acc", "acc_round2", "days_since_last_attempt", "days_since_last_correct"):
                self.assertIsNone(e["related_stats"][field])
            self.assertEqual(m2.route_m2(e), "CG_BYPASS")
            self.assertFalse(e["NEW_SUBSKILL_TRANSFER"])
        # A repeated current QID counts in trajectories but can never anchor either tutor stage.
        e = m2.extract_m2_symbolic_evidence(sample([turn(9000)]))
        self.assertEqual((e["related_stats"]["acc"], e["positive_anchors"], m2.route_m2(e)), (1, [], FALLBACK))

    def test_source_order_rejects_future_history(self):
        with self.assertRaises(base.HaltRun):
            m2.extract_m2_symbolic_evidence(sample([turn(1, day=9)]))

    def test_diag_schema_route_restriction_and_qid_provenance(self):
        e = m2.extract_m2_symbolic_evidence(sample([turn(71), turn(72, outcome="错误")]))
        self.assertEqual(m2.route_m2(e), COMPARE)
        for anchor in ("[71]", "71", None, "null"):
            obj = diag_obj(anchor)
            m2.validate_m2_diag(obj, e)
            self.assertEqual(obj["selected_anchor_qid"], "71" if anchor in ("[71]", "71") else None)
        for changes in ({"extra": 1}, {"target_required_actions": ""}, {"reason": 1},
                        {"diagnosis": "Other"}, {"strategy": "Analogical Transfer"},
                        {"diagnosis": CG, "strategy": m1.STRATEGIES[CG]},
                        *({"selected_anchor_qid": q} for q in (71, "72", "9000", "999", "[71", "71]"))):
            with self.subTest(changes=changes), self.assertRaises(base.HaltRun):
                m2.validate_m2_diag({**diag_obj(), **changes}, e)
        bad = diag_obj()
        del bad["first_divergence_step"]
        with self.assertRaises(base.HaltRun):
            m2.validate_m2_diag(bad, e)
        fallback = m2.extract_m2_symbolic_evidence(sample([turn(9000)]))
        for label in (RF, CG, TD, PE):
            m2.validate_m2_diag(diag_obj(label=label), fallback)

    def test_teach_only_sees_permitted_positive_sources(self):
        visible = sample([turn(71, stem="第一道成功记录"), turn(72, stem="另一道成功记录"),
                          turn(73, outcome="错误", stem="旧错题私有文本")])
        e = m2.extract_m2_symbolic_evidence(visible)
        diag_messages = m2.diag_messages(visible, e)
        self.assertIn("旧错题私有文本", diag_messages[-1]["content"])
        for qid, expected in (("71", ["第一道成功记录"]), (None, [])):
            d = diag_obj(qid)
            messages = m2.teach_messages(visible, d, e)
            prompt = messages[-1]["content"]
            for text in ("第一道成功记录", "另一道成功记录", "旧错题私有文本"):
                self.assertEqual(text in prompt, text in expected)
            for allowed in ([None, "[71]"] if qid else [None]):
                obj = teach_obj(allowed)
                m2.validate_m2_teach(obj, d, e)
                self.assertEqual(obj["selected_anchor_qid"], "71" if allowed else None)
            for obj in (teach_obj("72"), teach_obj("73"), teach_obj("9000"), teach_obj("999"),
                        {**teach_obj(qid), "content": "看看[72]。"}, {**teach_obj(None), "content": "看看[71]。"},
                        {**teach_obj(qid), "content": "看看【72】。"}, {**teach_obj(qid), "content": "看看题号72。"},
                        {**teach_obj(qid), "key_condition_check": ""}, {**teach_obj(qid), "private_solution": 3},
                        {**teach_obj(qid), "extra": 1}):
                with self.subTest(qid=qid, obj=obj), self.assertRaises(base.HaltRun):
                    m2.validate_m2_teach(obj, d, e)

    def test_bypasses_and_fallback_pass_ranked_pool_to_teaching(self):
        for history, route in [
                ([turn(71, day=1), turn(72, day=2)], "RF_BYPASS"),
                ([turn(71), turn(72), *(turn(i, outcome="错误") for i in (73, 74, 75))], "CG_BYPASS"),
                ([turn(71, day=2), turn(72, day=2), turn(73, outcome="错误", day=2)], FALLBACK)]:
            visible = sample(history)
            e = m2.extract_m2_symbolic_evidence(visible)
            self.assertEqual(m2.route_m2(e), route)
            d = diag_obj("71") if route == FALLBACK else m2.symbolic_diagnosis(e)
            if route != FALLBACK:
                self.assertEqual((d["route"], d["diagnosis"]), (route, m2.s2_prediction(e)))
                self.assertEqual(d["strategy"], m1.STRATEGIES[d["diagnosis"]])
            for candidate in ("71", "72", None):
                m2.validate_m2_teach(teach_obj(candidate), d, e)
            with self.assertRaises(base.HaltRun):
                m2.validate_m2_teach(teach_obj("73"), d, e)

    def test_cognitive_load_and_attribution_flags(self):
        question = turn(100, stem="除数和被除数是什么？")
        for text in ("先设除数为d。", "试着列5d+d=60。"):
            self.assertTrue(m2.expanded_letter_algebra_flag(text, question))
        self.assertFalse(m2.expanded_letter_algebra_flag("先用5×6来试算。", question))
        self.assertFalse(m2.expanded_letter_algebra_flag("你能说说d表示什么吗？",
                                                        turn(100, stem="式子5d+d=60里的d表示什么？")))
        self.assertTrue(m2.ungrounded_method_attribution_flag("你之前做[242]时用了移项的方法。"))
        self.assertFalse(m2.ungrounded_method_attribution_flag("你之前做对过[242]。我们可以把等式两边同时加一。"))

    def test_train940_exclusion_rule_agreement_and_majority(self):
        checked = m2.verify_train940()
        self.assertEqual((checked["train_episodes"], checked["held_out_excluded"], checked["train_dev_uid_overlap"]),
                         (940, 60, 0))
        self.assertEqual(checked["majority"], PE)
        self.assertEqual(checked["novelty"], {"count": 270, "gold_labels": {TD: 30, PE: 110, RF: 114, CG: 16},
                                              "RF_BYPASS": 96})
        for route, expected in (("RF_BYPASS", (123, 123)), ("CG_BYPASS", (72, 73))):
            check = checked["rule_checks"][route]
            self.assertEqual((check["correct"], check["triggered"]), expected)
        scores = checked["S2-SymRules"]
        self.assertEqual(scores["exact_correct"], 685)
        self.assertAlmostEqual(scores["macro_f1"], 0.5418285710033002)

    def test_transport_caps_payload_and_replays_without_http(self):
        import baseline_transport
        # Exercise the real transport validators and retry accounting with an in-memory ledger.
        args = SimpleNamespace(provider="chatanywhere", tutor_reasoning_effort="low", retries=0,
                               max_total_tokens=500_000, max_tutor_calls=99, max_judge_calls=99)
        visible = sample([turn(77)])
        e = m2.extract_m2_symbolic_evidence(visible)
        messages = m2.diag_messages(visible, e)
        key = "test-key"
        client = Mock(auth=base.BearerAuth("offline-auth-placeholder"))
        response = Mock(status_code=200)
        reply = json.dumps(diag_obj("77"))
        response.json.return_value = {"id": "offline", "model": m1.TUTOR, "usage": {"total_tokens": 123},
                                      "choices": [{"finish_reason": "stop", "message": {"content": reply}}]}
        client.post.return_value = response
        recorded = []
        def validate(obj):
            m2.validate_m2_diag(obj, e)

        def transport(ledger, used):
            return m2.M2Transport(client, "https://offline.invalid/", AUDIT, args, ledger, used, 0)

        with patch.object(baseline_transport, "write_line", side_effect=lambda path, row: recorded.append(row.copy())):
            first = transport([], 0)
            self.assertEqual(first.for_item(key)("M2-Diag", messages, validate), reply)
            self.assertEqual(first.used, 123)
            payload = client.post.call_args.kwargs["json"]
            self.assertEqual((payload["temperature"], payload["max_tokens"], payload["reasoning_effort"]),
                             (0, 4096, "low"))
            self.assertEqual(m2.STAGES["M2-Teach"], ("tutor", m1.TUTOR, 4096))
            self.assertEqual((recorded[0]["stage"], recorded[0]["valid"]), ("M2-Diag", True))
            client.post.reset_mock()
            resumed = transport(recorded, 123)
            self.assertEqual(resumed.for_item(key)("M2-Diag", messages, validate), reply)
            self.assertEqual(resumed.used, 123)
            replay = m2.ItemReplay(recorded)
            self.assertEqual(replay("M2-Diag", messages, validate), reply)
            with self.assertRaises(base.HaltRun):
                m2.ItemReplay(recorded)("M2-Teach", messages, validate)
            with self.assertRaisesRegex(base.HaltRun, "token cap"):
                transport([], args.max_total_tokens).for_item(key)("M2-Diag", messages, validate)
            client.post.assert_not_called()
            response.json.return_value["choices"][0]["message"]["content"] = json.dumps(diag_obj("9999"))
            with self.assertRaises(base.HaltRun):
                transport([], 0).for_item(key)("M2-Diag", messages, validate)
            self.assertFalse(recorded[-1]["valid"])
            self.assertEqual(base.metered_tokens(recorded[-1]), 123)
            client.post.reset_mock()
            with self.assertRaisesRegex(base.HaltRun, "attempt limit"):
                transport([recorded[-1]], 123).for_item(key)("M2-Diag", messages, validate)
            client.post.assert_not_called()

    def test_dry_run_cli_no_keys_network_or_writes(self):
        # An audit hook inside the key-free child catches Python filesystem writes
        # even when the requested destination is temporary.
        code = """import runpy,sys
sys.path.insert(0, sys.argv.pop(1))
from test_m2_dev30 import read_only_audit
sys.addaudithook(read_only_audit)
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
"""
        result = subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPTS), str(SCRIPTS / "run_m2_dev30.py"),
                                 "--dry-run"], cwd=AUDIT, env=ENV, capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for term in ("train940", "123/123", "72/73", "270", "96", PE, "S2-SymRules", "19/30", "19/28",
                     "RF_BYPASS", "CG_BYPASS", COMPARE, FALLBACK, "M2-Diag", "M2-Teach"):
            self.assertIn(term, result.stdout)
        self.assertRegex(result.stdout.lower(), r"requests\s*[:=]\s*0|0\s+(?:model |api )?requests")

    def test_mock_generation_grading_and_paired_report(self):
        arms = m2.load_baselines(self.items)
        preds, grades, evidence_by_key = {}, {}, {}
        requests = Counter()
        for item in self.items:
            entry, visible, gold = item
            key = entry["_key"]
            e = evidence_by_key[key] = m2.extract_m2_symbolic_evidence(visible)
            route = m2.route_m2(e)
            bypass = route.endswith("_BYPASS")
            qid = next((a["qid"] for a in e["positive_anchors"]), None)
            bracketed = f"[{qid}]" if qid else None
            messages = None if bypass else m2.diag_messages(visible, e)
            expectation = [] if bypass else ["M2-Diag"]
            expectation.append("M2-Teach")
            answered = []

            def reply(stage, prompt, validate):
                requests[stage] += 1
                answered.append(stage)
                if stage == "M2-Diag":
                    self.assertEqual(prompt, messages)
                    # Fixed synthetic outcomes exercise TD wins, PE->TD, and four-way rescue.
                    label = {"1435": TD, "6083": TD, "17309": TD, "10294": RF}.get(str(entry["uid"]), PE)
                    answer = diag_obj(bracketed, label)
                elif stage == "M2-Teach":
                    answer = teach_obj(bracketed)
                elif stage == "diagnosis_judge":
                    answer = {"match": False}
                else:
                    self.assertEqual(stage, "teaching_judge")
                    self.assertNotIn(teach_obj()["private_solution"], prompt[-1]["content"])
                    self.assertNotIn(teach_obj()["key_condition_check"], prompt[-1]["content"])
                    answer = {**dict.fromkeys((*base.SCORES, "overall_score"), 3), "reason": "测试用评语。"}
                raw = json.dumps(answer)
                validate(json.loads(raw))
                return raw

            pred, grade = m2.produce_item(item, e, messages, arms["R1"], reply)
            self.assertEqual([s for s in answered if s.startswith("M2-")], expectation)
            self.assertEqual(pred["selected_anchor_qid"], qid)
            self.assertEqual((pred["memory"], grade["memory_correct"]),
                             (arms["R1"][0][key]["memory"], arms["R1"][1][key]["memory_correct"]))
            preds[key], grades[key] = pred, grade
        self.assertEqual((requests["M2-Diag"], requests["M2-Teach"], requests["teaching_judge"]), (19, 30, 30))
        arms["M2"] = (preds, grades)
        report = m2.build_comparison(self.items, arms, rivals.load_mismatch(self.items), evidence_by_key)
        expected_arms = {"B0", "R1", "R2", "M1", "M2", "S2-SymRules", "S1-RandomForest", "S1-Tree d=3"}
        for split, size, f1 in (("all", 30, .5754208754208754), ("clean", 28, .6015584415584415)):
            group = report["subsets"][split]
            self.assertEqual(group["count"], size)
            self.assertEqual(set(group["arms"]), expected_arms)
            s2 = group["arms"]["S2-SymRules"]["task2"]
            self.assertEqual((s2["exact_correct"], s2["td_f1"]), (19, 0))
            self.assertAlmostEqual(s2["macro_f1"], f1)
            held_items = [item for item in self.items if split == "all" or str(item[0]["uid"]) not in ("6690", "6083")]
            measured = group["arms"]["M2"]["task2"]
            self.assertEqual(measured["exact_correct"], 21 if split == "all" else 20)
            for i, a in enumerate((RF, CG, PE, TD)):
                for j, b in enumerate((RF, CG, PE, TD)):
                    count = sum(g["diagnosis"] == a and preds[e["_key"]]["diagnosis"] == b for e, _, g in held_items)
                    self.assertEqual(measured["confusion_matrix"][i][j], count)
            self.assertEqual(group["arms"]["M2"]["task3"]["T-Avg"], 3)
            for rival in ("B0", "R2", "M1"):
                for metric in m1.TEACHING_SCORES:
                    expected = dict.fromkeys(("win", "tie", "loss"), 0)
                    for e, _, _ in held_items:
                        scores = arms[rival][1][e["_key"]]["content_scores"]
                        prior = sum(scores[k] for k in base.SCORES) / 4 if metric == "T-Avg" else scores[metric]
                        expected["win" if prior < 3 else "loss" if prior > 3 else "tie"] += 1
                    self.assertEqual(group["paired"][f"M2 vs {rival}"][metric], expected)
            for arm in ("B0", "R1", "R2", "M1", "M2"):
                flags = group["arms"][arm]["faithfulness"]
                for name in (*m1.REPORT_FLAGS, "ungrounded_method_attribution_flag", "expanded_letter_algebra_flag",
                             "explicit_answer_leak_flag", "median_char_length"):
                    self.assertIn(name, flags)
            telemetry = group["routing_telemetry"]
            delta = telemetry["m2_vs_s2"]
            self.assertEqual(delta["net_correct"], measured["exact_correct"] - 19)
            self.assertEqual(delta["td_f1_delta"], measured["td_f1"])
            self.assertEqual(delta["macro_f1_delta"], measured["macro_f1"] - s2["macro_f1"])
            self.assertEqual(telemetry["td_lost_before_comparator"]["count"], 0)
            self.assertEqual(telemetry["comparator_td_precision"]["rate"], 2 / 3 if split == "all" else 1 / 2)
            self.assertEqual(telemetry["comparator_td_recall"]["rate"], 2 / 7 if split == "all" else 1 / 6)
            self.assertEqual(telemetry["pe_to_td_false_positives"], 1)
            overlap = telemetry["anchor_gold_overlap"]["gold_td"]
            td_cases = [(e["_key"], set(rivals.QID_CITATION.findall(g["content"]))) for e, _, g in held_items
                        if g["diagnosis"] == TD]
            self.assertEqual(overlap["candidate"]["count"], sum(any(
                a["qid"] in references for a in evidence_by_key[k]["positive_anchors"]) for k, references in td_cases))
            self.assertEqual(overlap["selected"]["count"], sum(preds[k]["selected_anchor_qid"] in references
                                                               for k, references in td_cases))
            for route, covered in (("RF_BYPASS", 5), ("CG_BYPASS", 6)):
                self.assertEqual(telemetry["bypass"][route]["coverage"]["count"], covered)
                self.assertEqual(telemetry["bypass"][route]["precision"]["rate"], 1)
            self.assertEqual(len(group["gates"]["Gate 2"]["checks"]), 5)
            self.assertFalse(group["gates"]["Gate 2"]["pass"])
            for i, metric in ((1, "macro_f1"), (2, "td_f1")):
                gate = group["gates"]["Gate 1"]["checks"][i]
                self.assertIn("S2-SymRules", gate["rule"])
                threshold = max(group["arms"][a]["task2"][metric] for a in ("B0", "R2", "S1-RandomForest", "S2-SymRules"))
                self.assertEqual((gate["threshold"], gate["pass"]), (threshold, measured[metric] > threshold))
        self.assertTrue(all(row["arms"]["M1"]["ungrounded_method_attribution_flag"] for row in report["items"]
                            if str(row["uid"]) in ("6083", "2577")))
        markdown = m2._comparison_markdown(report)
        self.assertIn("clean28", markdown)
        self.assertIn("S1-Tree d=3", markdown)
        self.assertEqual(len(report["residual_failures"]), 8)
        for row in report["residual_failures"]:
            key = row["_key"]
            for field in ("content", "private_solution", "key_condition_check"):
                self.assertEqual(row[field], preds[key][field])
                self.assertIn(row[field], markdown)
            self.assertIn("first_divergence_step", row)
            self.assertEqual(row["judge_reason"], grades[key]["content_reason"])


if __name__ == "__main__":
    unittest.main()
