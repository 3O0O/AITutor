import unittest

from .attribution import check_presuppositions, quote_supported


def audit(text, *, policy="strict_plus_exposure", spans=(), **kwargs):
    return check_presuppositions(
        text, eligible_positive_qids=["17", "18"], current_qid="9",
        learner_work_spans=spans, strictness=policy, **kwargs,
    )


def student(text, qid="17", **kwargs):
    return {"qid": qid, "text": text, "role": "student", **kwargs}


class AttributionTests(unittest.TestCase):
    def test_nfkc_retrospective_action(self):
        result = audit("你在 ［ １７ ］ 里是先把同样的因数提出来再合并的。")
        witness, = result["witnesses"]
        self.assertEqual((witness["actor"], witness["temporal_scope"], witness["qid"]),
                         ("learner", "historical", "17"))
        self.assertEqual(witness["presupposition_trigger"], "retrospective_action")

    def test_comparison_embedded_in_suggestion(self):
        self.assertEqual(audit("你可以像你在[17]里做的那样，先画图。")["witnesses"][0]["presupposition_trigger"], "comparison")

    def test_factive_even_inside_question(self):
        for text in ("你记得在[17]中是怎么用速度差的吗？", "你在[17]里注意到的奇偶关系还记得吗？",
                     "想一想你在[17]里是怎么把两组并成集合的。", "How did you factor the expression in [17]?"):
            with self.subTest(text=text):
                self.assertEqual(audit(text)["witnesses"][0]["presupposition_trigger"], "factive_recall")

    def test_unscoped_recall_without_citation(self):
        self.assertEqual(audit("你还记得你是怎么把公因数提出来的吗？")["status"], "FAIL")
        self.assertEqual(audit("“你是怎么把公因数提出来的？”")["status"], "FAIL")

    def test_possessive(self):
        for text in ("回想你在[17]里分总数的方法。", "你在[17]里的思路也适用于这题。", "Recall your previous method from [17]."):
            with self.subTest(text=text):
                self.assertEqual(audit(text)["witnesses"][0]["presupposition_trigger"], "possessive_method")

    def test_shared_policy_is_cumulative(self):
        for text in ("想想我们在[17]里是怎样换单位的。", "之前我们一起用消元法。", "We used elimination in [17]."):
            with self.subTest(text=text):
                self.assertEqual(audit(text, policy="strict")["status"], "PASS")
                for policy in ("strict_plus_shared", "strict_plus_exposure"):
                    self.assertEqual(audit(text, policy=policy)["witnesses"][0]["presupposition_trigger"], "inclusive_history")

    def test_exposure_policy_is_cumulative(self):
        for text in ("你在[17]里遇到的是补集的办法。", "像你在[17]看到的那种想法，先算人数。",
                     "想想你在[17]里看到的做法：把两个速度相加。", "You saw that method in [17]."):
            with self.subTest(text=text):
                for policy in ("strict", "strict_plus_shared"):
                    self.assertEqual(audit(text, policy=policy)["status"], "PASS")
                self.assertEqual(audit(text)["witnesses"][0]["presupposition_trigger"], "method_exposure")

    def test_proposed_actions(self):
        for text in ("想象你把书放在篮子里。", "你可以设一个未知数。", "当你减去2x后，左边是多少？",
                     "先试试分解。", "如果把糖果分成两组呢？", "你把两边同时减去2x后，左边变成多少？",
                     "我们可以像[17]那样先假设都是自行车。", "你可以先设弟弟有x张（参考题目[17]的做法）。",
                     "Suppose you used a table. What would the entries represent?"):
            with self.subTest(text=text):
                self.assertEqual(audit(text)["status"], "PASS")

    def test_hypothesis_inside_past_predicate(self):
        self.assertEqual(audit("你在[17]里用过假设法。")["status"], "FAIL")

    def test_nested_past_under_hypothetical(self):
        for text in ("想象你像你在[17]那题里做的那样数握手。", "如果你记得你当时是怎么画图的，请解释。"):
            with self.subTest(text=text):
                self.assertEqual(audit(text)["status"], "FAIL")

    def test_method_supported_with_aspect_normalization(self):
        result = audit("你在[17]里用过消元法。", spans=[student("我用了消元法。")])
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["assertions"][0]["supported"])

    def test_evidence_for_named_embedded_method(self):
        evidence = [student("我把人数合并成一个集合。")]
        for text in ("你在[17]是怎么把人数合并成一个集合的？", "回想你在[17]里把人数合并成一个集合的方法。"):
            with self.subTest(text=text):
                self.assertEqual(audit(text, spans=evidence)["status"], "PASS")
                self.assertEqual(audit(text.replace("人数", "价格"), spans=evidence)["status"], "FAIL")

    def test_quantified_roles_allow_only_licensed_omissions(self):
        evidence = [student("我把剩下的19个和还差的3个加起来，算两种分法相差多少个草莓。")]
        for text in ("你在[17]中把余下的和还差的加起来。",
                     "你在[17]里把剩下的19和还差的3相加来求两种分法的差。"):
            self.assertEqual(audit(text, spans=evidence)["status"], "PASS")
        for text in ("你在[17]里把剩下的3和还差的19相加。", "你在[17]里把剩下的19和还差的3相加来求两种分法的和。"):
            self.assertEqual(audit(text, spans=evidence)["status"], "FAIL")

    def test_expanded_relative_time_and_mastery(self):
        for text in ("上周你用画图的办法数了轮子。", "你对轮子数驾轻就熟。", "这表示你已掌握数轮子的办法。",
                     "你已经会用画图的办法数轮子了吗？"):
            with self.subTest(text=text):
                self.assertEqual(audit(text)["status"], "FAIL")

    def test_full_predicate_including_operands(self):
        result = audit("你在[17]里用160减141。", spans=[student("我用160减140。")])
        self.assertEqual(result["status"], "FAIL")

    def test_negative_span(self):
        for span in ("我没有用过消元法。", "我没有试这两种方法：用消元法，画图。", "你用过消元法。"):
            with self.subTest(span=span):
                self.assertEqual(audit("你在[17]里用过消元法。", spans=[student(span)])["status"], "FAIL")

    def test_supported_quote_both_languages(self):
        for text, evidence in (("你在[17]中写到：“我先画图，再算。”现在选一个方法。", "我先画图，再算。"),
                               ("In [17], you wrote “I used substitution.”", "I used substitution.")):
            with self.subTest(text=text):
                verdict = audit(text, spans=[student(evidence)])
                self.assertEqual(verdict["status"], "PASS")
                self.assertTrue(any(a.get("supported") for a in verdict["assertions"]))

    def test_quote_boundaries(self):
        cases = (("12", "112"), ("12", ".12"), ("12", "−12"), ("x", "X"), ("I used xy", "I used x y"),
                 ("用过消元法", "我没有用过消元法"), ("I used it", "Maybe I used it"))
        for claim, span in cases:
            with self.subTest(claim=claim):
                self.assertFalse(quote_supported(claim, "17", [student(span)]))
        self.assertTrue(quote_supported("我先画图", "17", [student("我先画图，再算人数。")]))
        self.assertTrue(quote_supported("I drew a graph", "17", [student("I set up x. I drew a graph. Then I stopped.")]))

    def test_scope_role_and_owner(self):
        text = "你在[17]里写过“我画了图”。"
        for spans in ([student("我画了图", "18", learner_id="s")], ["我画了图"], [student("我画了图")],
                      [student("我画了图", learner_id="t")], [student("我画了图", learner_id="s", role="tutor")]):
            with self.subTest(spans=spans):
                self.assertEqual(audit(text, spans=spans, learner_id="s")["status"], "FAIL")
        self.assertEqual(audit(text, spans=[student("我画了图", learner_id="s")], learner_id="s")["status"], "PASS")

    def test_quote_does_not_license_appended_method(self):
        text = "你在[17]里写过“我画图”并用过消元法。"
        self.assertEqual(audit(text, spans=[student("我画图")])["status"], "FAIL")

    def test_mastery_is_never_inferred(self):
        for text in ("你在[17]里写过“我用7乘15”，这说明你懂得除法。", "你已经掌握除法。", "You have mastered division.",
                     "你在[17]里已经学会了画线段图。"):
            with self.subTest(text=text):
                self.assertIn("UNSUPPORTED_MASTERY", audit(text, spans=[student("我用7乘15。")])["fail_reasons"])

    def test_current_question_is_independent_of_history(self):
        text = "你在[17]里用过消元法，现在你可以设y。"
        result = audit(text, spans=[student("我用了消元法")])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["assertions"][-1]["temporal_scope"], "current")

    def test_mixed_qids_are_scoped(self):
        text = "你在[17]里写过“我画了图”，而你在[18]里用过消元法。"
        result = audit(text, spans=[student("我画了图"), student("我用消元法")])
        self.assertEqual([w["qid"] for w in result["witnesses"]], ["18"])

    def test_shared_requires_joint_evidence(self):
        self.assertEqual(audit("我们在[17]里用过消元法。", spans=[student("我用了消元法")])["status"], "FAIL")
        self.assertEqual(audit("我们在[17]里用过消元法。", spans=[student("我们用了消元法")])["status"], "PASS")

    def test_diagram_shares_include_exact_roles_and_counts(self):
        evidence = [student("我画了线段图，欢欢画三份，乐乐画一份。")]
        tmpl = "你在[17]里画了线段图，把欢欢分成{}份、乐乐{}份。"
        self.assertEqual(audit(tmpl.format(3, 1), spans=evidence)["status"], "PASS")
        self.assertEqual(audit(tmpl.format(1, 3), spans=evidence)["status"], "FAIL")

    def test_qid_provenance(self):
        for qid, reason in (("19", "INELIGIBLE_QID"), ("9", "CURRENT_QID")):
            with self.subTest(qid=qid):
                self.assertIn(reason, audit(f"请写出下一个等式。[{qid}]")["fail_reasons"])
        self.assertEqual(audit("你之前做对过[17]。")["status"], "PASS")
        self.assertEqual(audit("你之前做对过那道题。")["status"], "FAIL")

    def test_each_atom_has_four_dimensions(self):
        result = audit("你在[17]中的思路很特别。现在你可以试画一幅图。")
        for atom in result["assertions"]:
            self.assertTrue({"actor", "temporal_scope", "evidential_claim_type", "presupposition_trigger"} <= atom.keys())
        self.assertEqual(result, audit("你在[17]中的思路很特别。现在你可以试画一幅图。"))

    def test_invalid_policy(self):
        with self.assertRaises(ValueError):
            audit("a", policy="typo")

    def test_unbound_exposure_and_habit(self):
        self.assertEqual(audit("你遇到的是用补集的办法。")["witnesses"][0]["presupposition_trigger"], "method_exposure")
        self.assertIn("UNSUPPORTED_HABITUAL_METHOD", audit("这道题就按你惯用的列表法来。")["fail_reasons"])

    def test_deictic_reference_across_sentence(self):
        text = "想一想[17]。你在那里是用列表法算的。"
        witness, = audit(text)["witnesses"]
        self.assertEqual((witness["qid"], witness["presupposition_trigger"]), ("17", "retrospective_action"))
        self.assertEqual(audit(text, spans=[student("我用列表法算的。")])["status"], "PASS")

    def test_unknown_current_qid_abstains_on_citation(self):
        verdict = check_presuppositions("你之前做对过[17]。", eligible_positive_qids=["17"], current_qid=None)
        self.assertIn("UNKNOWN_CURRENT_QID", verdict["fail_reasons"])
