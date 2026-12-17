"""Regression tests for the executable numeric claim grammar."""

import json
import unittest
from fractions import Fraction
from pathlib import Path

if __package__:
    from .v1_math_exec import evaluate_numeric, verify
else:
    from v1_math_exec import evaluate_numeric, verify


class MathExecTests(unittest.TestCase):
    def assertStatus(self, text, status):
        result = verify(text)
        self.assertEqual(result["status"], status, (text, result))
        self.assertEqual(bool(result["fail_reasons"]), status == "FAIL")

    def test_real_triangle_row_and_matched_control(self):
        audit = Path(__file__).resolve().parents[2]
        path = audit / "longtutor/option1_outputs/qwen/M2-soft/predictions.jsonl"
        text = json.loads(path.read_text().splitlines()[7])["content"]
        self.assertIn("因为7+3>10", text)
        result = verify(text)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["witnesses"][0]["detail"], "LHS=10, RHS=10, 10 > 10 is FALSE")
        self.assertTrue(result["witnesses"][1]["true"])
        self.assertStatus(text.replace("7+3>10", "7+4>10"), "PASS")

    def test_strictness_at_equality(self):
        for relation in (">", "<", "≠"):
            self.assertStatus("7+3" + relation + "10", "FAIL")
        for relation in ("=", ">=", "<=", "≥", "≤"):
            self.assertStatus("7+3" + relation + "10", "PASS")

    def test_float_roundoff_cannot_flip_verdict(self):
        self.assertStatus("0.1+0.2=0.3", "PASS")
        self.assertStatus("0.1+0.2>0.3", "FAIL")

    def test_large_integer_precision(self):
        self.assertStatus("9007199254740993 > 9007199254740992", "PASS")

    def test_chained_mixed_relations(self):
        result = verify("-2 < -1 ≤ 0.0 = 0 < 1")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(len(result["witnesses"]), 4)

    def test_one_false_link_falsifies_chain(self):
        result = verify("1/2 = 0.5 < 50%")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual([w["true"] for w in result["witnesses"]], [True, False])

    def test_nested_parentheses(self):
        self.assertStatus("(2 + (5-3)) / (4 · 2) = 1/2", "PASS")
        self.assertStatus("因为（（２＋３）×２＞１０）", "FAIL")

    def test_degrees_in_arithmetic(self):
        self.assertStatus("5×180°等于900度", "PASS")

    def test_chinese_comparison_words(self):
        for expression in ("2不等于1", "2大于等于2", "2大于1", "1小于等于2", "1小于2"):
            self.assertStatus(expression, "PASS")
        self.assertStatus("2乘以5小于10", "FAIL")

    def test_stated_english_comparison(self):
        self.assertStatus("We know 7 plus 3 is greater than 10.", "FAIL")
        self.assertStatus("The expression is 7 + 3 = 10.", "PASS")

    def test_postfix_percent_precedence(self):
        self.assertEqual(evaluate_numeric("1 / (40 + 10)%"), Fraction(2))
        self.assertStatus("0.5 / 50% = 1", "PASS")

    def test_fractional_and_scientific_literals(self):
        self.assertEqual(evaluate_numeric("½ ÷ .25"), 2)
        self.assertEqual(evaluate_numeric("12.43e-2"), Fraction(1243, 10000))

    def test_nfkc_and_unicode_minus(self):
        self.assertStatus("（１０−６）÷２＝２", "PASS")

    def test_program_text_is_never_executed(self):
        for s in ("abs(-2)", "a + 7", "'4'", "__import__('os')", "2**9999999", "2//3"):
            with self.subTest(expression=s), self.assertRaises(ValueError):
                evaluate_numeric(s)

    def test_bounds_and_undefined_arithmetic(self):
        for expression in ("", "4/0", "1e999999", "9" * 150, "(" * 400 + "1" + ")" * 400):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                evaluate_numeric(expression)
        self.assertStatus("3/0=7", "UNKNOWN")

    def test_no_assertion_or_diagram(self):
        for text in ("Draw a triangle.", "根据图像，∠A 大于 ∠B。", "The angle ∠1=2°.", "a+b>c"):
            self.assertStatus(text, "UNKNOWN")

    def test_references_to_questions(self):
        for text in ("Is 7+3>10?", "7+3>10 对吗？", "检查 7+3 是否大于 10？",
                     "Suppose 7+3>10, what follows?", "If 2+2=7, consider the consequences."):
            self.assertStatus(text, "UNKNOWN")
        self.assertStatus("7+3>10. What would that imply?", "FAIL")

    def test_negated_and_rejected_claims(self):
        for text in ("7+3>10 是错的。", "7+3>10 is false.", "并非7+3>10。"):
            self.assertStatus(text, "UNKNOWN")

    def test_no_fragment_of_symbolic_operands(self):
        for text in ("x + 2 = 5", "3 = 2 x", "3^2=9", "∠1=4", "sqrt (4) = 2",
                     "50倍的除数加19等于2019", "6份减去17等于39", "6×□ - 15 = 43",
                     "2² + 1 = 5", "8m + 2 = 10", "3:4=0.75", "9=3 ^ 2",
                     "3=1米+2米", "3=1 meter + 2 meters"):
            self.assertStatus(text, "UNKNOWN")

    def test_quoted_learner_error_and_disjunction(self):
        self.assertStatus('You wrote “7+3>10”.', "UNKNOWN")
        self.assertStatus("Either 7+3>10 or 7+3=10.", "UNKNOWN")

    def test_remainder_notation_is_not_truncated(self):
        for statement in ("21÷5=4...1", "21÷5=4……1", "21÷5=4余1", "21/5=4 remainder 1"):
            self.assertStatus(statement, "UNKNOWN")

    def test_trailing_link_in_assignment(self):
        result = verify("S = 1+2+3 = 7.")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["witnesses"][0]["lhs"], "6")

    def test_independent_assertions_with_commas(self):
        result = verify("1+2=3, 2+4=5, and 4>3.")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(result["witnesses"]), 3)

    def test_tex_multiplication_and_variable_guard(self):
        self.assertStatus(r"可得\( 3 \times 4 = 12 \)。", "PASS")
        self.assertStatus("[fixture omitted]", "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
