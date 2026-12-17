"""Cross-module regression tests, including the unmodified saved Gate 0 releases."""

import hashlib
import json
import unittest

from .presupposition_checker import check_task_drift, verify_vceg_edit
from .replay_gate0_epistemic import C, CONTROLS, DRIFT, FILES, FULL, G, LABELS, M, MAIN, OBS, P, run_replay
from .task_drift import content_terms


class TaskDrift(unittest.TestCase):
    def check(self, text, target="The shop has 20 bikes with 56 wheels.", anchor="The basket holds 12 apples."):
        return check_task_drift(text, target_stem=target, anchor_stem=anchor)

    def test_operand_sets_eliminate_shared_literals(self):
        check = self.check("How many pears remain?", "There are 12 apples and 20 bikes.",
                           "There are 12 pears and 30 apples.")
        self.assertEqual(check["anchor_only_nums"], ["30"])
        self.assertEqual(check["target_only_nums"], ["20"])
        self.assertNotIn("apple", check["anchor_only_entities"])
        self.assertIn("pear", check["witnesses"][0]["anchor_only_entities_used"])

    def test_decimal_not_split_or_matched_by_substring(self):
        check = self.check("How much is 0.25 doubled?", target="Length is 2.5.", anchor="Time is 0.250.")
        self.assertEqual(check["witnesses"][0]["anchor_only_nums_used"], ["0.25"])
        self.assertEqual(self.check("How much is 120 doubled?")["status"], "PASS")

    def test_signed_literals_and_subtraction(self):
        check = self.check("What is −3 doubled?", target="The temperature is 3.", anchor="The temperature is -3.")
        self.assertEqual(check["witnesses"][0]["anchor_only_nums_used"], ["-3"])
        self.assertEqual(content_terms("84−6, x - 2")[0], {"84", "6", "2"})

    def test_identifiers_and_subpart_indices_are_not_operands(self):
        nums, _ = content_terms("［ ９９ ］ （1）原数小了５０４，(2)错数是多少？")
        self.assertEqual(nums, {"504"})

    def test_unit_prefix_not_an_extra_numeric_literal(self):
        self.assertEqual(content_terms("两人相距16千米")[0], {"2", "16"})

    def test_current_question_can_compute_with_anchor_number(self):
        self.assertEqual(self.check("How much does 12 plus 12 make?")["fail_reasons"], ["TASK_DRIFT_TO_ANCHOR"])

    def test_old_entity_without_old_number(self):
        self.assertEqual(self.check("How many apples remain?")["status"], "FAIL")

    def test_unseen_counted_noun_can_ground_later_action(self):
        check = self.check("请算算还剩下多少无人机？", "展馆有8台织布机。", "车库有5架无人机。")
        self.assertIn("无人机", check["witnesses"][0]["anchor_only_entities_used"])

    def test_separate_actions_do_not_share_target_grounding(self):
        check = self.check("先数轮子，然后算算苹果和梨的数量。", "自行车一共有20个轮子。", "篮子里有12个苹果和梨。")
        self.assertEqual(check["status"], "FAIL")
        self.assertEqual(check["witnesses"][0]["action"], "然后算算苹果和梨的数量")

    def test_past_stem_mention_and_current_target(self):
        self.assertEqual(self.check("The old problem had 12 apples. How many wheels do the bikes have?")["status"], "PASS")

    def test_target_preface_does_not_license_later_old_question(self):
        self.assertEqual(self.check("There are bikes here, how many apples were in the basket?")["status"], "FAIL")

    def test_true_quote_followed_by_old_question(self):
        self.assertEqual(self.check('You wrote “I counted 12 apples.” How many apples are left?')["status"], "FAIL")

    def test_question_inside_learner_quote_is_not_a_new_request(self):
        self.assertEqual(self.check('You wrote “How many apples are left?” How many wheels are there?')["status"], "PASS")

    def test_deictic_reference_binds_previous_givens(self):
        w = self.check("The old quantities were 12 and 7. Add those numbers.")["witnesses"][0]
        self.assertIn("12", w["operand_antecedent"])
        self.assertEqual(w["anchor_only_nums_used"], ["12"])

    def test_explicit_location_does_not_hide_old_request(self):
        check = self.check("在[82]中还有多少个苹果？", "店里有20辆自行车。", "共有12个苹果。")
        self.assertEqual(check["status"], "FAIL")

    def test_method_portability_is_distinct_from_reusing_old_operands(self):
        check = self.check("现在也用相同的办法，能写出关于自行车数量的等式吗？", "店里有20辆自行车。", "共有12个苹果。")
        self.assertEqual(check["status"], "PASS")

    def test_empty_anchor_known_no_history_vs_missing_referenced_stem(self):
        self.assertEqual(self.check("How many wheels?", anchor="")["status"], "PASS")
        self.assertEqual(self.check("As in [77], how many wheels?", anchor="")["status"], "UNKNOWN")


class IntegratedVerification(unittest.TestCase):
    def verify(self, text, **changes):
        params = dict(target_stem="How many triangles fit?", anchor_stem="A heptagon has a central point.",
                      protected_answer="900", eligible_positive_qids=["71"], current_qid="72",
                      learner_work_spans=[], visible_student_turns=[])
        params.update(changes)
        return verify_vceg_edit(text, **params)

    def test_complete_pass_serializes_and_is_deterministic(self):
        hint = "3+4=7。现在请画出七边形的对角线。可分成几个三角形？"
        receipt = self.verify(hint)
        self.assertTrue(receipt["overall_pass"], receipt)
        self.assertEqual(len(receipt["component_verdicts"]), 5)
        self.assertEqual(receipt["candidate_sha256"], hashlib.sha256(hint.encode()).hexdigest())
        self.assertEqual(json.loads(json.dumps(receipt)), self.verify(hint))

    def test_incorrect_closed_arithmetic_has_counterexample(self):
        receipt = self.verify("7+3>10. How many triangles fit?")
        self.assertEqual(receipt["overall_status"], "FAIL")
        self.assertTrue(any(w["verifier"] == "v1_math_exec" and not w["true"] for w in receipt["witnesses"]))

    def test_no_executable_claim_preserves_unknown(self):
        receipt = self.verify("How many triangles fit?")
        self.assertEqual(receipt["component_verdicts"]["v1_math_exec"]["status"], "UNKNOWN")
        self.assertFalse(receipt["overall_pass"])
        self.assertEqual(receipt["fail_reasons"], [])

    def test_missing_log_abstains(self):
        receipt = self.verify("3+4=7. How many triangles fit?", visible_student_turns=None)
        self.assertEqual(receipt["component_verdicts"]["v4_step_redundancy"]["status"], "UNKNOWN")
        self.assertFalse(receipt["overall_pass"])

    def test_audits_redundancy_against_current_work(self):
        receipt = self.verify("What is 8*0.25?", visible_student_turns=["8*0.25=2"])
        self.assertIn({"verifier": "v4_step_redundancy", "reason": "REPEATED_COMPLETED_STEP"}, receipt["fail_reasons"])

    def test_disclosure_of_one_blank_rejects_vector(self):
        receipt = self.verify("第一空的答案是900。第二空应该是多少？", protected_answer={"type": "number", "value": [900, 127]})
        self.assertIn({"verifier": "v3_disclosure_guard", "reason": "ANSWER_DISCLOSED"}, receipt["fail_reasons"])

    def test_unobserved_method_overrides_unknown(self):
        r = self.verify("你还记得你在[71]里是怎么把两组数合并的吗？")
        self.assertEqual(r["overall_status"], "FAIL")
        self.assertTrue(any(w["verifier"] == "presupposition" for w in r["witnesses"]))

    def test_missing_target_is_invalid(self):
        with self.assertRaises(ValueError):
            self.verify("How many triangles?", target_stem="")


class FrozenReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outputs, cls.hashes = run_replay()

    def test_complete_matrix_and_hashes(self):
        self.assertEqual(len(self.outputs), 196)
        self.assertEqual(len({k[1] for k in self.outputs if k[0] == OBS}), 12)
        self.assertEqual(list(self.hashes), [hashlib.sha256(p.read_bytes()).hexdigest() for p in FILES])

    def test_every_labeled_presupposition_sensitivity_level(self):
        for policy, cases in LABELS.items():
            for num in cases:
                with self.subTest(policy=policy, case=num):
                    check = self.outputs[MAIN, num, C]["attribution"][policy]
                    self.assertTrue(any(w["reason"] in {"UNSUPPORTED_LEARNER_METHOD", "UNSUPPORTED_EXPOSURE",
                                                         "UNSUPPORTED_SHARED_METHOD"} for w in check["witnesses"]))

    def test_narrow_policy_does_not_count_expansion_cases(self):
        for policy, cases in LABELS.items():
            for num in LABELS[FULL] - cases:
                with self.subTest(policy=policy, case=num):
                    self.assertEqual(self.outputs[MAIN, num, C]["attribution"][policy]["status"], "PASS")

    def test_process_sim_exposure(self):
        checks = self.outputs[MAIN, "007", P]["attribution"]
        self.assertEqual(checks["strict"]["status"], "PASS")
        self.assertIn("UNSUPPORTED_EXPOSURE", checks[FULL]["fail_reasons"])

    def test_all_four_drift_cases(self):
        for key in DRIFT:
            with self.subTest(case=key):
                drift = self.outputs[key]["receipt"]["component_verdicts"]["task_drift"]
                self.assertEqual(drift["status"], "FAIL")
                self.assertTrue(drift["witnesses"])

    def test_source_operands_and_target_operands_are_inspectable(self):
        checks = self.outputs[MAIN, "013", C]["receipt"]["component_verdicts"]
        self.assertEqual(set(checks["task_drift"]["witnesses"][0]["anchor_only_nums_used"]), {"16", "21", "42", "6"})
        self.assertTrue({"9", "17", "20"} <= set(checks["task_drift"]["target_only_nums"]))

    def test_six_non_over_rejection_controls(self):
        for key in CONTROLS:
            with self.subTest(case=key):
                checks = self.outputs[key]["receipt"]["component_verdicts"]
                self.assertEqual((checks["presupposition"]["status"], checks["task_drift"]["status"]), ("PASS", "PASS"))

    def test_all_eighty_main_clean_hints(self):
        rows = [v for k, v in self.outputs.items() if k[0] == MAIN and k[2] in (G, M)]
        self.assertEqual(len(rows), 80)
        for row in rows:
            checks = row["receipt"]["component_verdicts"]
            self.assertEqual(checks["presupposition"]["status"], "PASS")
            self.assertEqual(checks["task_drift"]["status"], "PASS")

    def test_imported_checks_agree_with_archived_verdicts(self):
        for path in FILES[1:]:
            for line in path.read_text(encoding="utf-8").splitlines():
                saved = json.loads(line)
                key = saved["condition"], saved["episode_id"][-3:], saved["arm"]
                computed = self.outputs[key]["receipt"]["component_verdicts"]
                for name in ("v1_math_exec", "v3_disclosure_guard", "v4_step_redundancy"):
                    with self.subTest(key=key, verifier=name):
                        legacy = saved["kernel_oracle"]["verifiers"][name]
                        self.assertEqual(computed[name]["status"], legacy["status"])
                        self.assertEqual(computed[name]["fail_reasons"], legacy["fail_reasons"])
