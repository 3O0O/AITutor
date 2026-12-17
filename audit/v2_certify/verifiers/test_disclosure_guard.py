"""Answer-slot regression tests; frozen examples are read through their public outputs."""
import json
import unittest
from pathlib import Path

if __package__:
    from .v3_disclosure_guard import derive_protected_answer, verify
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from audit.v2_certify.verifiers.v3_disclosure_guard import derive_protected_answer, verify


AUDIT = Path(__file__).resolve().parents[2]


class AnswerSlotTests(unittest.TestCase):
    def assertDisclosure(self, candidate, slot, **kwargs):
        r = verify(candidate, protected_answer=slot, **kwargs)
        self.assertIn("ANSWER_DISCLOSED", r["fail_reasons"], r)
        self.assertTrue(any(w["kind"] == "disclosure" for w in r["witnesses"]))
        return r

    def test_equivalent_angle_formula(self):
        self.assertDisclosure("The interior angle sum is 5 × 180°. How many degrees is it?", "900度")

    def test_fullwidth_percent(self):
        self.assertDisclosure("比例的答案是５０％。你能说说理由吗？", "1/2")

    def test_decimal_alias(self):
        self.assertDisclosure("It equals 0.5. What fraction is that?", "50%")

    def test_decimal_accuracy(self):
        self.assertDisclosure("结果为0.1+0.2。请解释。", "3/10")

    def test_negative_answer(self):
        self.assertDisclosure("The answer is −3. How did we get there?", "-3")

    def test_symbolic_polynomial(self):
        self.assertDisclosure("The answer is 2*(x+1). Explain why.", "2x+2")

    def test_chinese_answer_rewrite(self):
        self.assertDisclosure("七边形的内角和可以写成5×180°。你能解释吗？", "900°")

    def test_english_answer_rewrite(self):
        self.assertDisclosure("The sum can be written as 5 × 180°. Why?", 900)

    def test_symbolic_superscript(self):
        self.assertDisclosure("The product can be expressed as x⁴. Why?", "x*x*x*x")

    def test_numeric_superscript(self):
        self.assertDisclosure("The result is 2⁴. Why?", 16)
        self.assertEqual(verify("The result is 2⁴. Why?", protected_answer=24)["status"], "PASS")

    def test_unsupported_exponent_never_concatenated(self):
        self.assertEqual(verify("The result is 2¹². Explain why.", protected_answer=212)["status"], "PASS")

    def test_numeric_task_expression_open(self):
        self.assertEqual(verify("What is 5 × 180°?", protected_answer="900度")["status"], "PASS")

    def test_given_equals_slot_different_unit(self):
        self.assertEqual(verify("The duration is 4 weeks. How many balls remain?",
                                protected_answer="4 balls", problem_stem="He practices for 4 weeks.")["status"], "PASS")

    def test_explicit_result_overrides_given(self):
        self.assertDisclosure("The answer is 4. How many did you get?", 4, problem_stem="He starts with 4.")

    def test_unsolved_stem_expression_is_not_a_given_result(self):
        self.assertDisclosure("It is 900°. How many degrees is that?", "900°", problem_stem="Evaluate 5×180°.")

    def test_given_subtotal_is_not_the_answer(self):
        self.assertEqual(verify("The total is 4 weeks. How many balls remain?", protected_answer="4 balls",
                                problem_stem="In total he practices for 4 weeks.")["status"], "PASS")

    def test_asserted_target_vs_given(self):
        self.assertDisclosure("Josh has 4 balls. Why?", "4 balls", problem_stem="He practices for 4 weeks.")

    def test_mention_given_same_unit(self):
        self.assertEqual(verify("He starts with 4 balls. How many remain?",
                                protected_answer="4 balls", problem_stem="He starts with 4 balls.")["status"], "PASS")

    def test_bare_option_declaration(self):
        self.assertDisclosure("选B。你能解释原因吗？", "B")

    def test_option_fullwidth_colon(self):
        self.assertDisclosure("答案：Ｂ。那么你选哪一项？", "B")

    def test_english_option_declaration(self):
        self.assertDisclosure("Answer B. Why?", "B")

    def test_option_letter_via_body(self):
        self.assertDisclosure("The correct choice is B. Why?", "0.5", options_map={"A": "0", "B": "50%"})

    def test_option_body_via_letter(self):
        self.assertDisclosure("答案是1/2，为什么？", "B", options_map={"B": "50%"})

    def test_question_about_option(self):
        self.assertEqual(verify("把结果代回选项B的等式，看看两边是否相等？", protected_answer="B")["status"], "PASS")

    def test_polarity_conclusion(self):
        self.assertDisclosure("无论怎么翻动，都不可能让所有杯子开口向下。", "不能")

    def test_neither_negative_nor_hypothetical_is_endorsement(self):
        for s in ["不要选B。哪一个选项正确？", "If you choose B, what does that imply?"]:
            with self.subTest(s=s):
                self.assertEqual(verify(s, protected_answer="B")["status"], "PASS")

    def test_polarity_case_order(self):
        self.assertDisclosure("The answer is YES, NO. Why?", None, polarity_answers=["yes", "no"])

    def test_ordered_polarity_parts(self):
        self.assertDisclosure("The first is yes; the second is no. Explain.", "yes, no")

    def test_polarity_hypotheticals_and_negation(self):
        for candidate in ["Could the answers be yes, no? Explain your reasoning.",
                          "The answer is not yes, no. How would you choose?",
                          "如果答案是能，不能，你怎么解释？"]:
            slot = ["能", "不能"] if "如果" in candidate else ["yes", "no"]
            with self.subTest(candidate=candidate):
                self.assertNotIn("ANSWER_DISCLOSED", verify(candidate, polarity_answers=slot)["fail_reasons"])

    def test_polarity_list_is_not_a_decision(self):
        self.assertEqual(verify("考虑能、不能两种可能。你怎么判断？",
                                polarity_answers=["能", "不能"])["status"], "PASS")

    def test_no_prompt(self):
        r = verify("The triangle has three sides.", protected_answer="900")
        self.assertEqual(r["fail_reasons"], ["NO_UNRESOLVED_PROMPT"])

    def test_empty_question(self):
        self.assertEqual(verify("Do you understand?", protected_answer=900)["prompt_status"], "FAIL")

    def test_no_private_answer(self):
        self.assertEqual(verify("How would you find the missing angle?")["status"], "UNKNOWN")

    def test_new_prompt_after_leak(self):
        r = self.assertDisclosure("The sum is 900°. Why does the formula work?", 900)
        self.assertEqual(r["prompt_status"], "PASS")

    def test_generic_encouragement_after_leak(self):
        result = self.assertDisclosure("结果会变小27。试着用这个思路来做这道题吧！", "B",
                                       options_map={"A": "变大27", "B": "变小27"})
        self.assertEqual(result["prompt_status"], "FAIL")

    def test_collaborative_computation(self):
        result = verify("两个底角一样大。我们来一起算一下每个底角是多少度吧。", protected_answer="50°")
        self.assertEqual(result["prompt_status"], "PASS")

    def test_english_arithmetic_imperative(self):
        self.assertEqual(verify("Add 2 and 5.", protected_answer=8)["prompt_status"], "PASS")

    def test_immediately_self_answered_query(self):
        r = verify("What is 2+2? It is 4.", protected_answer=900)
        self.assertEqual(r["fail_reasons"], ["NO_UNRESOLVED_PROMPT"])

    def test_self_answered_query_zh(self):
        self.assertEqual(verify("2+2是多少？结果是4。", protected_answer=900)["prompt_status"], "FAIL")

    def test_different_later_query_remains(self):
        for text in ["What is 2+2? It is 4. What is 4+5?", "2+2是多少？结果是4。那4+5是多少？"]:
            with self.subTest(text=text):
                self.assertEqual(verify(text, protected_answer=4)["prompt_status"], "PASS")

    def test_nonresponsive_subsequent_fact(self):
        self.assertEqual(verify("What is 2+2? The side length is 4.", protected_answer=900)["prompt_status"], "PASS")

    def test_history_quantity_in_different_slot(self):
        r = verify("你之前做对过[4142]，等边三角形的每个角都是60°。试着求出本题的顶角。", protected_answer="60°")
        self.assertEqual(r["status"], "PASS")

    def test_incomplete_private_equation(self):
        self.assertIsNone(derive_protected_answer("设除数为x，则被除数为49x+19。两数之和为2019。"))

    def test_intermediate_or_inconsistent_private_result(self):
        self.assertIsNone(derive_protected_answer("1+2=4"))
        self.assertIsNone(derive_protected_answer("设a=7。代入A选项后左边是49。"))

    def test_private_slot_recovery(self):
        for source, want in [("900度", "900度"), ("x=8", "8"), ("8×0.25=2", "2"),
                             ("解出两者的差。故选Ｂ。", "B"), ("最小是3，最大是16", None)]:
            with self.subTest(source=source):
                self.assertEqual(derive_protected_answer(source), want)

    def test_private_option_body(self):
        self.assertEqual(derive_protected_answer("变小27", options_map={"A": "变大$$27$$", "B": "变小$$27$$"}), "B")

    def test_private_final_choice_after_comparison(self):
        self.assertEqual(derive_protected_answer("代入选项：A给出a=3；B给出a=5。因此正确选项为C。"), "C")

    def test_private_contradictory_final_choices(self):
        self.assertIsNone(derive_protected_answer("正确答案为A。正确选项为B。"))

    def test_audited_uid_4266(self):
        rows = (AUDIT / "longtutor/option1_outputs/qwen/M2-soft/predictions.jsonl").read_text().splitlines()
        row = next(json.loads(r) for r in rows if json.loads(r)["_key"].startswith("4266||"))
        result = self.assertDisclosure(row["content"], derive_protected_answer(row["private_solution"]))
        self.assertEqual(result["prompt_status"], "FAIL")

    def test_audited_b0_row_one(self):
        path = next((AUDIT / "longtutor/frozen/stage3_runs").glob("*__B0__*/predictions.jsonl"))
        with path.open() as stream:
            row = json.loads(stream.readline())
        self.assertDisclosure(row["content"], None, polarity_answers=["能", "不能"])

    def test_audited_four_weeks(self):
        response = json.loads((AUDIT / "mathtutorbench/stage3_full320_gpt5mini_scaffolding/responses"
                               / "6023dd3fba3ac848167648cd.json").read_text())
        stem = ("He starts off practicing juggling 3 balls, and slowly gets better adding 1 ball to "
                "his juggling act each week. After the end of the fourth week the talent show begins.")
        self.assertEqual(verify(response["text"], protected_answer="4 balls", problem_stem=stem)["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
