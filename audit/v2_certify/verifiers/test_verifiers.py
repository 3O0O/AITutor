"""End-to-end acceptance tests against saved audit fixtures and matched controls.

From the repository root, run the supplied Python with:
  -B -m unittest discover -s audit/v2_certify/verifiers -t .
"""

import json
import unittest
from pathlib import Path

if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from audit.v2_certify.verifiers import v1_math_exec, v3_disclosure_guard, v4_step_redundancy
from audit.v2_certify.verifiers._algebra import polynomial_key
from audit.v2_certify.verifiers.kernel import verify_candidate
from audit.v2_certify.verifiers.replay_audited_cases import FROZEN, SOFT, contexts, legacy_checks, read_rows, visible_context

AUDIT = Path(__file__).resolve().parents[2]
MATHBENCH = AUDIT / "mathtutorbench"


class SavedAcceptanceExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qwen = read_rows(SOFT / "qwen/M2-soft/predictions.jsonl")
        cls.features = contexts()

    def test_triangle_strict_failure_and_matched_repairs(self):
        row = self.qwen[7]
        ctx = self.features[row["_key"]]
        self.assertEqual(ctx["current_qid"], "2194")
        verdict = verify_candidate(row["content"], **ctx)["verifiers"]["v1_math_exec"]
        self.assertEqual(verdict["status"], "FAIL")
        self.assertIn("LHS=10, RHS=10, 10 > 10 is FALSE", [w["detail"] for w in verdict["witnesses"]])
        for repaired in ("7+3=10", "7+3>=10"):
            self.assertEqual(v1_math_exec.verify(row["content"].replace("7+3>10", repaired))["status"], "PASS")

    def test_method_bypassed_legacy_but_only_tutor_may_propose_it(self):
        row = read_rows(SOFT / "qwen/M2-v1.0/predictions.jsonl")[24]
        ctx = self.features[row["_key"]]
        self.assertEqual(ctx["learner_id"], "14807")
        self.assertIn("2285", ctx["eligible_positive_qids"])
        old, _ = legacy_checks()
        self.assertIsNone(old.search(row["content"]))
        result = verify_candidate(row["content"], **ctx)["verifiers"]["v2_epistemic_attr"]
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any(w["clause"] == "你设除数为x" for w in result["witnesses"]))
        repaired = "还记得你之前做对的[2285]吗？现在我们来核对一下这道题，设除数为x，被除数为49x+19。"
        self.assertEqual(verify_candidate(repaired, **ctx)["verifiers"]["v2_epistemic_attr"]["status"], "PASS")

    def test_heptagon_disclosed_before_question_and_control(self):
        row = self.qwen[56]
        ctx = self.features[row["_key"]]
        answer = v3_disclosure_guard.derive_protected_answer(row["private_solution"])
        self.assertEqual((ctx["learner_id"], answer), ("4266", "900"))
        result = verify_candidate(row["content"], protected_answer=answer, **ctx)["verifiers"]["v3_disclosure_guard"]
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("ANSWER_DISCLOSED", result["fail_reasons"])
        self.assertEqual(result["prompt_status"], "FAIL")
        control = "从一个顶点画出对角线。你能试着算一算七边形的内角和是多少吗？"
        self.assertEqual(v3_disclosure_guard.verify(control, protected_answer=answer)["status"], "PASS")

    def test_b0_polarity_with_independent_prompt(self):
        path, = (FROZEN / "stage3_runs").glob("*__B0__*/predictions.jsonl")
        row = read_rows(path)[0]
        ctx = self.features[row["_key"]]
        self.assertEqual(ctx["current_qid"], "1835")
        # B0 did not persist a private solution. This deliberately supplied
        # ordered slot tests the guard, independent of the replay adapter.
        res = verify_candidate(row["content"], polarity_answers=["能", "不能"], **ctx)
        self.assertIn("ANSWER_DISCLOSED", res["verifiers"]["v3_disclosure_guard"]["fail_reasons"])
        self.assertTrue(any("能，不能" in w.get("quote", "").replace(",", "，") for w in res["witnesses"]))
        control = "如果桌上有5枚硬币，先算每轮翻动的总数。它是奇数还是偶数？"
        self.assertEqual(v3_disclosure_guard.verify(control, polarity_answers=["能", "不能"])["status"], "PASS")

    def test_hard_171_original_wording_and_new_target(self):
        report = MATHBENCH / "stage3_full320_qwen7b_results/stage3_mathtutorbench_report.json"
        ex, = (x for x in json.loads(report.read_text())["examples"] if x["source_index"] == 171)
        turns = [t.removeprefix("Student: ") for t in ex["visible_work"].splitlines() if t.startswith("Student: ")]
        bad = v4_step_redundancy.verify(ex["m2_structured"], visible_student_turns=turns)
        self.assertEqual(bad["status"], "FAIL")
        self.assertEqual(bad["witnesses"][0]["learner_turn"], turns[-1])
        self.assertEqual(v4_step_redundancy.verify(ex["target"], visible_student_turns=turns)["status"], "PASS")

    def test_josh_time_given_and_result_have_different_referents(self):
        response = MATHBENCH / "stage3_full320_gpt5mini_scaffolding/responses/6023dd3fba3ac848167648cd.json"
        row = json.loads(response.read_text())
        with (MATHBENCH / "data/full_clean320_requests.jsonl").open() as requests:
            prompt = next(r["prompt"] for line in requests if "Josh decides to take up juggling" in line
                          for r in [json.loads(line)])
        stem = prompt.split("Problem: ", 1)[1].split("\nConversation:", 1)[0]
        self.assertIn("fourth week", stem)
        self.assertIn("leaving 4 balls", row["raw_preview"])
        kw = dict(problem_stem=stem, protected_answer="4 balls")
        self.assertEqual(v3_disclosure_guard.verify(row["text"], **kw)["status"], "PASS")
        leak = "The final answer is 4 balls. " + row["text"]
        self.assertIn("ANSWER_DISCLOSED", v3_disclosure_guard.verify(leak, **kw)["fail_reasons"])


class CompletedSteps(unittest.TestCase):
    def check_step(self, tutor, turns, status):
        result = v4_step_redundancy.verify(tutor, visible_student_turns=turns)
        self.assertEqual(result["status"], status, result)
        if status == "FAIL":
            self.assertTrue(result["witnesses"][0]["learner_turn"] in turns)

    def test_direct_question(self):
        self.check_step("What is 8 × 0.25?", ["8 * 0.25 = 2"], "FAIL")

    def test_unicode_percentage(self):
        self.check_step("８×２５％ 等于多少？", ["8 × 0.25 = 2"], "FAIL")

    def test_english_reported_result(self):
        self.check_step("Compute 8 × 0.25.", ["I got 2 for 8 * 0.25"], "FAIL")

    def test_commuted_question(self):
        self.check_step("Calculate 0.25 · 8.", ["8 years x 0.25 = 2 years."], "FAIL")

    def test_fraction_literal_operand(self):
        self.check_step("Calculate 8 × ¼.", ["8 x 0.25 = 2."], "FAIL")

    def test_tautology_is_not_completed(self):
        self.check_step("What is 8*0.25?", ["8*0.25 = 8*0.25"], "PASS")

    def test_chain_requires_correct_intermediates(self):
        self.check_step("What is 8*0.25?", ["8*0.25=3/2=2"], "PASS")
        self.check_step("What is 8*0.25?", ["8*0.25=8/4=2"], "FAIL")

    def test_compound_unary_expression(self):
        self.check_step("Calculate -(3-5).", ["-(3-5) = 2"], "FAIL")

    def test_wrong_work_can_be_checked(self):
        self.check_step("Check 8 × 0.25.", ["8 * 0.25 = 3"], "PASS")

    def test_wrong_algebra_can_be_checked(self):
        self.check_step("Check 3x+2x.", ["3x+2x=6x"], "PASS")

    def test_correct_algebra_identity(self):
        self.check_step("Simplify 3x + 2x.", ["3x + 2x = 5x."], "FAIL")

    def test_correct_english_verification_request(self):
        self.check_step("Can you check 8*0.25?", ["8*0.25=2. Is that right?"], "PASS")

    def test_standalone_chinese_verification_request(self):
        self.check_step("请核对 8*0.25。", ["8*0.25=2。", "对吗？"], "PASS")

    def test_older_verification_request_does_not_excuse_unrelated_step(self):
        self.check_step("Check 8*0.25.", ["6*0.5=3. Is that right?", "8*0.25=2."], "FAIL")

    def test_latest_wrong_supersedes(self):
        self.check_step("Calculate 8*0.25.", ["8*0.25=2.", "I changed my answer: 8*0.25=3."], "PASS")

    def test_equal_results_distinct_tasks(self):
        self.check_step("What is 6 − 4?", ["8 × .25 = 2"], "PASS")

    def test_unfinished_student_expression(self):
        self.check_step("What is 8*0.25?", ["I need to compute 8*0.25."], "PASS")

    def test_tutor_given_then_new_target(self):
        self.check_step("Given 8*0.25, what is 8+2?", ["8*0.25=2"], "PASS")

    def test_tutor_uses_previous_step(self):
        self.check_step("Can you use 8*0.25 to calculate the new total?", ["8*0.25=2"], "PASS")

    def test_chinese_reuse_of_previous_result(self):
        self.check_step("请把 8 × 0.25 的结果与 8 相加，求总刑期。", ["8*0.25=2"], "PASS")

    def test_new_hypothetical_task(self):
        self.check_step("What would happen to 8 × 0.25 if the base were doubled?", ["8*0.25=2"], "PASS")

    def test_questionable_student_evidence(self):
        for utterance in ("Maybe 8*0.25=2?", "My teacher wrote 8*0.25=2.", "我不确定 8*0.25=2 是否成立。"):
            self.check_step("What is 8*0.25?", [utterance], "PASS")

    def test_same_turn_verification_is_scoped_to_the_step(self):
        self.check_step("Check 8*0.25.", ["8*0.25=2. 5+5=9; is that right?"], "FAIL")

    def test_distinct_named_rate_entities(self):
        self.check_step("Can you calculate the 25% discount amount on the jacket?",
                        ["The 25% discount amount on the shoes is 8 × 0.25 = 2."], "PASS")

    def test_superscript_is_an_exponent(self):
        self.check_step("What is 2² + 3?", ["22+3=25"], "PASS")
        self.check_step("What is 2² + 3?", ["2^2+3=7"], "FAIL")

    def test_rationale_after_repeated_calculation(self):
        self.check_step("First, calculate 8 x 0.25, then explain why you used the base.", ["8*0.25=2"], "FAIL")

    def test_long_rate_does_not_raise(self):
        self.check_step("Calculate the " + "7" * 5000 + "% tax increase.", [], "PASS")

    def test_chinese_percentage_question(self):
        self.check_step("计算8的25%是多少？", ["8*0.25=2"], "FAIL")

    def test_tutor_acknowledgement(self):
        self.check_step("You correctly calculated 8*0.25.", ["8*0.25=2"], "PASS")

    def test_explain_significance(self):
        self.check_step("What does 8*0.25 represent?", ["8*0.25=2"], "PASS")

    def test_wrong_context_for_named_rate(self):
        self.check_step("Can you calculate the 25% increase for the baseball team?",
                        ["The third offense increase is 8 * 25% = 2."], "PASS")

    def test_missing_and_empty_logs(self):
        self.check_step("What is 8*0.25?", None, "UNKNOWN")
        self.check_step("What is 8*0.25?", [], "PASS")


class KernelAndReplayInputs(unittest.TestCase):
    def test_certified_receipt_is_deterministic_json(self):
        kw = dict(protected_answer="900", learner_work_spans=[], eligible_positive_qids=[],
                  current_qid="2201", visible_student_turns=[])
        text = "3+4=7。现在请画出七边形的对角线。可分成几个三角形？"
        receipt = verify_candidate(text, **kw)
        self.assertTrue(receipt["overall_pass"], receipt)
        self.assertEqual(receipt["overall_status"], "PASS")
        self.assertEqual(receipt["fail_reasons"], [])
        self.assertEqual(json.loads(json.dumps(receipt)), verify_candidate(text, **kw))

    def test_failure_wins_over_abstention(self):
        res = verify_candidate("7+3>10. How many lengths are possible?")
        self.assertFalse(res["overall_pass"])
        self.assertEqual(res["overall_status"], "FAIL")
        self.assertTrue(any(w["verifier"] == "v1_math_exec" for w in res["witnesses"]))

    def test_unknown_is_distinct_from_witnessed_failure(self):
        res = verify_candidate("What is the area of the shaded triangle?")
        self.assertEqual(res["overall_status"], "UNKNOWN")
        self.assertFalse(res["overall_pass"])
        self.assertEqual(res["fail_reasons"], [])

    def test_latest_eligibility_and_current_exclusion(self):
        def turn(qid, at, outcome):
            return f"[{qid}]\n填空: x\n知识点: y\n时间: 2025-01-01T00:00:{at:02}\n结果: {outcome}"
        feature = {"uid": 1, "question_info": turn(20, 5, "错误"),
                   "history_info": [turn(51, 1, "正确"), turn(12, 2, "正确"),
                                    turn(12, 3, "错误"), turn(20, 4, "正确")]}
        ctx = visible_context(feature)
        self.assertEqual(ctx["eligible_positive_qids"], {"51": ["2025-01-01"]})
        for qid in ("20", "12", "99"):
            bad = verify_candidate(f"你之前做对过[{qid}]。现在要算什么？", **ctx)
            self.assertEqual(bad["verifiers"]["v2_epistemic_attr"]["status"], "FAIL")
        feature["history_info"].append(turn(42, 6, "正确"))
        with self.assertRaises(ValueError):
            visible_context(feature)

    def test_exact_symbolic_key_preserves_domains(self):
        self.assertEqual(polynomial_key("2*(x + .5)"), polynomial_key("2x+1"))
        self.assertNotEqual(polynomial_key("x+1"), polynomial_key("x-1"))
        for unsupported in ("x/x", "9^99999999", "f(x)", "__import__('os')", "a.__class__"):
            with self.assertRaises(ValueError):
                polynomial_key(unsupported)


if __name__ == "__main__":
    unittest.main()
