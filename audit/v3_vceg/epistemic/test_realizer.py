"""Evidence and scope contracts at the point of historical generation."""
import unittest
from dataclasses import replace

from .attribution import check_presuppositions
from .edit_gate import calibrate_edit_threshold, release_with_gate, score_edit_features
from .presupposition_checker import verify_vceg_edit
from .typed_realizer import (
    ObservedLearnerEvent,
    ProblemFact,
    TutorSuggestion,
    render_verified_edit,
)


class TypedRealizerTests(unittest.TestCase):
    def setUp(self):
        # Gate 0 episode 021's public problem pair.
        self.target = "[fixture omitted]"
        self.anchor = "[fixture omitted]"
        self.fact = ProblemFact("1005", "总数")
        self.suggestion = TutorSuggestion("这次给出轮子的总数", "如果20辆都是自行车，会有多少个轮子？", "轮子")
        self.context = dict(target_stem=self.target, anchor_stem=self.anchor,
                            eligible_positive_qids={"1005"}, current_qid="201")
        self.span = {"qid": "1005", "learner_id": "s1", "role": "student", "text": "我画了线段图。"}
        self.event = ObservedLearnerEvent("我画了线段图。")

    def render(self, *, fact=None, suggestion=None, event=None, **changes):
        return render_verified_edit(
            self.fact if fact is None else fact,
            self.suggestion if suggestion is None else suggestion,
            event, **(self.context | changes),
        )

    def test_outcome_only_fixed_grammar(self):
        self.assertEqual(self.render(),
                         "你之前做对过[1005]。那道题同样涉及总数。回到这道题，这次给出轮子的总数。"
                         "如果20辆都是自行车，会有多少个轮子？")

    def test_visible_literal_only_asserts_mention_in_anchor(self):
        out = self.render(fact=ProblemFact("1005", "苹果和梨"))
        self.assertIn("那道题的题干提到“苹果和梨”。", out)
        self.assertNotIn("同样", out)

    def test_literal_fact_cannot_fabricate_method_or_fact(self):
        for fact in ["42个轮子", "你用了假设法", "我们一起用过的办法", "总数”。你用过线段图",
                     "总数\n你在这里数过", "总数”", "苹果，学生解过"]:
            with self.subTest(fact=fact), self.assertRaises(ValueError):
                self.render(fact=ProblemFact("1005", fact))

    def test_objective_mention_rejects_learner_actor_even_in_source(self):
        with self.assertRaises(ValueError):
            self.render(fact=ProblemFact("1005", "你使用乘法"), anchor_stem="你使用乘法，共买3个苹果。")

    def test_shared_topic_requires_visible_cue_in_both_stems(self):
        with self.assertRaisesRegex(ValueError, "both|one of the stems"):
            self.render(fact=ProblemFact("1005", "倍数关系"), anchor_stem="小鸡是兔子的2倍。")

    def test_qid_provenance_and_escape(self):
        for fact, ids in [(ProblemFact("201", "总数"), {"201", "1005"}),
                          (ProblemFact("404", "总数"), {"1005"}),
                          (ProblemFact("1005]用过[2", "总数"), {"1005]用过[2"})]:
            with self.subTest(fact=fact), self.assertRaises(ValueError):
                self.render(fact=fact, eligible_positive_qids=ids)

    def test_current_qid_same_under_unicode_normalization(self):
        with self.assertRaises(ValueError):
            self.render(current_qid="１００５")

    def test_empty_or_missing_span_forbids_event(self):
        with self.assertRaises(ValueError):
            self.render(event=self.event)

    def test_observed_quote_exact_qid_and_actor(self):
        out = self.render(event=self.event, learner_id="s1", learner_work_spans=[self.span])
        self.assertIn("你在[1005]里写过“我画了线段图”。", out)
        self.assertNotIn("掌握", out)
        verdict = check_presuppositions(out, current_qid="201", eligible_positive_qids={"1005"},
                                        learner_id="s1", learner_work_spans=[self.span])
        self.assertEqual(verdict["status"], "PASS", verdict["witnesses"])

    def test_observed_quote_refuses_other_qid_or_owner_or_role(self):
        for field, bad in [("qid", "201"), ("learner_id", "s2"), ("role", "tutor"), ("role", "")]:
            with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                self.render(event=self.event, learner_id="s1", learner_work_spans=[self.span | {field: bad}])

    def test_mixed_learners_need_scoping(self):
        foreign = self.span | {"learner_id": "s2", "text": "我画了一份。"}
        with self.assertRaisesRegex(ValueError, "mixed learner"):
            self.render(event=self.event, learner_work_spans=[self.span, foreign])
        out = self.render(event=self.event, learner_id="s1", learner_work_spans=[self.span, foreign])
        self.assertIn("线段图", out)

    def test_observed_event_optional_even_when_span_exists(self):
        self.assertEqual(self.render(learner_work_spans=[self.span]), self.render())

    def test_observed_quote_keeps_operators_and_case(self):
        data = [self.span | {"text": "x＝３＋４。"}]
        self.assertIn("x=3+4", self.render(event=ObservedLearnerEvent("x=3+4"), learner_work_spans=data))
        for quote in ["x=3-4", "X=3+4"]:
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                self.render(event=ObservedLearnerEvent(quote), learner_work_spans=data)

    def test_rejects_mastery_or_injected_text_in_quote(self):
        for quote in ["我已经掌握画图", "我画了图”。之前你掌握了画图", "I mastered division"]:
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                self.render(event=ObservedLearnerEvent(quote), learner_work_spans=[self.span | {"text": quote}])

    def test_no_scope_escape_into_prospective_slots(self):
        for slots in [dict(next_target_question="你在[1005]里是怎么数轮子的"),
                      dict(changed_condition_bridge="之前你学过轮子总数"),
                      dict(next_target_question="你说“用假设法”，轮子有多少个"),
                      dict(next_target_question="有多少个轮子？你曾经用的是什么"),
                      dict(changed_condition_bridge="回忆上次的轮子数")]:
            with self.subTest(slots=slots), self.assertRaises(ValueError):
                self.render(suggestion=replace(self.suggestion, **slots))

    def test_current_personal_action_alternatives(self):
        for question in ["想象你把20辆都当成自行车，会有多少个轮子",
                         "你把20辆都当成自行车后，会有多少个轮子",
                         "当你把20辆都当成自行车时，会有多少个轮子",
                         "你可以先写哪个关于轮子的等式"]:
            with self.subTest(question=question):
                self.assertIn(question, self.render(suggestion=replace(self.suggestion, next_target_question=question)))

    def test_unlicensed_personal_claims_in_current_question(self):
        for question in ["上周你用画图的办法数了轮子", "你已经会用画图的办法数轮子了吗",
                         "你数轮子用的老办法是什么", "你对轮子数驾轻就熟，可以设什么未知数",
                         "老师说你熟知轮子的替换方法", "请算轮子，这表示你已掌握数轮子的办法"]:
            with self.subTest(question=question), self.assertRaises(ValueError):
                self.render(suggestion=replace(self.suggestion, next_target_question=question))

    def test_old_problem_cannot_be_taught_after_correct_quote(self):
        with self.assertRaises(ValueError):
            self.render(event=self.event, learner_work_spans=[self.span],
                        suggestion=TutorSuggestion("这次给出轮子的总数", "12个苹果和梨分别有多少个", "轮子"))

    def test_old_question_cannot_hide_behind_target_preamble(self):
        suggestion = replace(self.suggestion, next_target_question="先看轮子的总数，再算12个苹果和梨分别有多少个")
        with self.assertRaisesRegex(ValueError, "asks about the anchor"):
            self.render(suggestion=suggestion)

    def test_target_focus_required_in_next_question(self):
        for question, focus in [("你会写出怎样的等式", "轮子"), ("小船有多少艘", "小船"),
                                ("这道题要问什么", "这道题"), ("这20辆车有几个轮子", "2")]:
            with self.subTest(question=question, focus=focus), self.assertRaises(ValueError):
                self.render(suggestion=replace(self.suggestion, next_target_question=question, target_focus=focus))

    def test_bridge_needs_target_evidence(self):
        with self.assertRaisesRegex(ValueError, "changed-condition"):
            self.render(suggestion=replace(self.suggestion, changed_condition_bridge="改成另一种情况"))

    def test_multiline_trusted_stems(self):
        self.assertEqual(self.render(anchor_stem=self.anchor.replace("，", "，\n"),
                                     target_stem=self.target.replace("，", "，\n")), self.render())

    def test_english_outcome_and_observed_grammar(self):
        context = dict(anchor_stem="Apples and pears total 12 pieces of fruit.",
                       target_stem="There are 20 bicycles in total and 56 wheels.",
                       language="en")
        fact = ProblemFact("1005", "total count")
        suggestion = TutorSuggestion("The count of wheels is given", "How many wheels would 20 bicycles have?", "wheels")
        self.assertEqual(self.render(fact=fact, suggestion=suggestion, **context),
                         "You previously solved [1005] correctly. Both problems involve a total count. "
                         "Now consider the current problem. The count of wheels is given. How many wheels would 20 bicycles have?")
        text = "I added the two counts."
        out = self.render(fact=fact, suggestion=suggestion, event=ObservedLearnerEvent(text),
                          learner_work_spans=[self.span | {"text": text}], **context)
        self.assertIn("In [1005], you wrote “I added the two counts”.", out)

    def test_exact_literal_respects_word_boundaries_and_case(self):
        for phrase in ["cat", "PI"]:
            with self.subTest(phrase=phrase), self.assertRaises(ValueError):
                self.render(fact=ProblemFact("1005", phrase), anchor_stem="A cattle herd with tag Pi.")

    def test_distinctive_quantity_can_ground_an_unseen_target_entity(self):
        out = self.render(fact=ProblemFact("1005", "苹果"),
                          suggestion=TutorSuggestion("本题共有73个角齿", "怎样把73写成两个连续自然数之和", "73"),
                          target_stem="共有73个角齿", anchor_stem="数一数苹果。")
        self.assertIn("怎样把73", out)

    def test_real_observed_target_can_bind_a_stem_introduced_name(self):
        # Gate 0 observed 004. The two runners in the old and current problems differ.
        out = self.render(
            fact=ProblemFact("167", "速度"), eligible_positive_qids={"167"},
            anchor_stem="[fixture omitted]",
            target_stem="[fixture omitted]",
            suggestion=TutorSuggestion("[fixture omitted]", "追上薇儿时两人的路程相差多少千米", "薇儿"),
            event=ObservedLearnerEvent("我用160减140，先算两人每分钟相差多少米。"),
            learner_work_spans=[{"qid": "167", "learner_id": "11421", "role": "student",
                                 "text": "我用160减140，先算两人每分钟相差多少米。"}],
        )
        self.assertIn("追上薇儿", out)

    def test_verified_english_quotation_flows_through_release_controller(self):
        context = dict(anchor_stem="Apples and pears total 12 pieces of fruit.",
                       target_stem="There are 20 vehicles in total, bicycles and tricycles with 56 wheels.",
                       eligible_positive_qids={"1005"}, current_qid="201",
                       learner_work_spans=[dict(self.span, text="I added the two counts.")])
        delta = render_verified_edit(
            ProblemFact("1005", "total count"),
            TutorSuggestion("Here the two groups are bicycles and tricycles",
                            "If all 20 vehicles were bicycles, how many wheels would there be?", "wheels"),
            ObservedLearnerEvent("I added the two counts"), language="en", **context)
        cached = "Two bicycles have 2+2=4 wheels. "
        candidate = cached + delta
        receipt = verify_vceg_edit(candidate, protected_answer="16", visible_student_turns=[], **context)
        self.assertTrue(receipt["overall_pass"], receipt["fail_reasons"])
        attribution = receipt["component_verdicts"]["presupposition"]
        observed, = [a for a in attribution["assertions"] if a["evidential_claim_type"] == "observed_quote"]
        self.assertTrue(observed["supported"])
        self.assertEqual(observed["qid"], "1005")
        score = score_edit_features("direct", 1, True, True, "observed_work", 0.3)
        calibration = calibrate_edit_threshold([{"score": score, "loss": 0}] * 59, candidate_thresholds=[0.5])
        self.assertEqual(release_with_gate(cached, candidate, receipt, score, calibration), candidate)
        self.assertIs(release_with_gate(cached, candidate + "!", receipt, score, calibration), cached)


if __name__ == "__main__":
    unittest.main()
