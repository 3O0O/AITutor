import hashlib
import json
import math
import unittest

from .edit_gate import (
    adjust_p_values, calibrate_edit_threshold, clopper_pearson_upper, release_with_gate,
    score_edit_features,
)


class ExactBinomialTests(unittest.TestCase):
    def test_zero_of_59(self):
        self.assertAlmostEqual(clopper_pearson_upper(0, 59), 0.04950760988822694)
        self.assertGreater(clopper_pearson_upper(0, 58), 0.05)

    def test_zero_of_40(self):
        self.assertAlmostEqual(clopper_pearson_upper(0, 40), 0.07215752450551458)

    def test_vacuous_and_all_errors(self):
        self.assertEqual(clopper_pearson_upper(0, 0), 1)
        self.assertEqual(clopper_pearson_upper(5, 5), 1)

    def test_closed_form_one_nonerror(self):
        self.assertAlmostEqual(clopper_pearson_upper(9, 10), 0.95 ** 0.1)

    def test_interior_quantiles(self):
        self.assertAlmostEqual(clopper_pearson_upper(1, 10), 0.3941633024365047, places=13)
        self.assertAlmostEqual(clopper_pearson_upper(5, 10), 0.7775588989918709, places=13)

    def test_tail_inversion_across_shapes_and_levels(self):
        # An independent finite binomial sum, including both sides of the mode.
        for n, k in ((3, 1), (27, 20), (110, 3), (260, 180)):
            for alpha in (0.001, 0.05, 0.3, 0.8):
                with self.subTest(n=n, k=k, alpha=alpha):
                    p = clopper_pearson_upper(k, n, alpha)
                    cdf = math.fsum(math.comb(n, j) * p**j * (1-p)**(n-j)
                                    for j in range(k + 1))
                    self.assertAlmostEqual(cdf, alpha, places=11)

    def test_exact_finite_sample_coverage_by_enumeration(self):
        n = 17
        bounds = [clopper_pearson_upper(k, n) for k in range(n + 1)]
        for p in (0.007, 0.2, 0.45, 0.83, 0.99):
            miss = sum(math.comb(n, k) * p**k * (1-p)**(n-k)
                       for k, upper in enumerate(bounds) if upper < p)
            self.assertLessEqual(miss, 0.05)

    def test_binomial_input_validation(self):
        for args in ((-1, 3), (4, 3), (0, -1), (True, 3), (0, 4.0),
                     (0, 3, 0), (0, 3, 1), (0, 3, float("nan"))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                clopper_pearson_upper(*args)

    def test_holm_order_monotonicity_and_cap(self):
        raw = [0.03, 0.01, 0.8, 0.02]
        self.assertEqual(adjust_p_values(raw), [0.06, 0.04, 0.8, 0.06])
        self.assertEqual(adjust_p_values([0.8, 0.9]), [1.0, 1.0])

    def test_bonferroni_empty_and_invalid_family(self):
        result = adjust_p_values([0.4, 0.2, 0.01], "bonferroni")
        for actual, expected in zip(result, [1, 0.6, 0.03], strict=True):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(adjust_p_values([]), [])
        for values, method in (([-0.1], "holm"), ([1.1], "bonferroni"), ([], "sidak")):
            with self.subTest(values=values, method=method), self.assertRaises(ValueError):
                adjust_p_values(values, method)


class CalibrationTests(unittest.TestCase):
    def test_insufficient_independent_emissions_abstain(self):
        policy = calibrate_edit_threshold([{"score": 1, "loss": 0}]*40)
        self.assertTrue(policy["abstain_all"])
        self.assertIsNone(policy["threshold"])

    def test_predeclared_single_policy_vs_multiple_testing(self):
        rows = [{"score": 1, "loss": 0}] * 59
        single = calibrate_edit_threshold(rows, candidate_thresholds=[0.5])
        family = calibrate_edit_threshold(rows, candidate_thresholds=[0.5, 0.9])
        self.assertEqual(single["threshold"], 0.5)
        self.assertTrue(family["abstain_all"])
        self.assertGreater(family["curve"][0]["simultaneous_upper"], 0.05)

    def test_lowest_simultaneously_certified_threshold(self):
        rows = ([{"score": 0.8, "loss": 0}]*120 + [{"score": 0.4, "loss": 1}]*40)
        policy = calibrate_edit_threshold(rows, candidate_thresholds=[1, 0.8, 0.5, 0])
        self.assertEqual(policy["threshold"], 0.5)
        self.assertEqual([r["threshold"] for r in policy["curve"]], [0, 0.5, 0.8, 1])
        self.assertEqual([r["n_emitted"] for r in policy["curve"]], [160, 120, 120, 0])
        self.assertEqual([r["threshold"] for r in policy["pareto_frontier"]], [0, 0.5])
        self.assertEqual([r["threshold"] for r in policy["empirical_pareto_frontier"]], [0, 0.5])

    def test_duplicate_thresholds_only_count_once(self):
        rows = [{"score": 0.4, "loss": 0}] * 59
        self.assertEqual(calibrate_edit_threshold(rows, candidate_thresholds=[0.4, 0.4]),
                         calibrate_edit_threshold(rows, candidate_thresholds=[0.4]))

    def test_holm_stepdown_at_fixed_target_is_valid_release_rule(self):
        rows = ([{"score": 0.8, "loss": 0}]*90 + [{"score": 0.2, "loss": 0}]*9
                + [{"score": 0.2, "loss": 1}])
        holm = calibrate_edit_threshold(rows, candidate_thresholds=[0.2, 0.8], adjustment="holm")
        bonf = calibrate_edit_threshold(rows, candidate_thresholds=[0.2, 0.8])
        self.assertEqual(holm["threshold"], 0.2)
        self.assertEqual(bonf["threshold"], 0.8)
        self.assertEqual(holm["curve"][0]["simultaneous_upper"], 0.05)
        self.assertAlmostEqual(holm["curve"][0]["adjusted_p_value"],
                               0.95**100 + 100*0.05*0.95**99)
        self.assertGreater(bonf["curve"][0]["simultaneous_upper"], 0.05)

    def test_global_vs_conditional_loss_and_coverage(self):
        rows = [{"verified": False}, {"verified": False, "score": 1, "loss": 1},
                {"score": 0.5, "loss": 1}, {"score": 0.5, "loss": 0}]
        result = calibrate_edit_threshold(rows, candidate_thresholds=[0.5])
        point = result["curve"][0]
        self.assertEqual(result["n_total"], 4)
        self.assertEqual(result["n_verified"], 2)
        self.assertEqual(point["k_errors"], 1)
        self.assertEqual(point["conditional_risk"], 0.5)
        self.assertEqual(point["global_risk"], 0.25)
        self.assertEqual(point["coverage"], 0.5)

    def test_no_emissions_do_not_certify_conditional_risk(self):
        policy = calibrate_edit_threshold([], target_risk=1, candidate_thresholds=[0.5])
        self.assertTrue(policy["abstain_all"])
        point = policy["curve"][0]
        self.assertIsNone(point["conditional_risk"])
        self.assertIsNone(point["global_risk"])
        self.assertEqual(point["simultaneous_upper"], 1)
        self.assertEqual(policy["pareto_frontier"], [])
        self.assertEqual(json.loads(json.dumps(policy, allow_nan=False)), policy)

    def test_empty_family_abstains(self):
        policy = calibrate_edit_threshold([{"score": 1, "loss": 0}], candidate_thresholds=[])
        self.assertEqual(policy["curve"], [])
        self.assertTrue(policy["abstain_all"])

    def test_validation_and_missing_label(self):
        for row in ({}, {"score": 0.5}, {"score": "0.5", "loss": 0}, {"score": 0.5, "loss": 2},
                    {"score": 0.5, "loss": "0"}, {"verified": "False"},
                    {"score": math.nan, "loss": 0}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                calibrate_edit_threshold([row])
        for kwargs in ({"target_risk": -0.1}, {"delta": 1}, {"candidate_thresholds": [math.inf]},
                       {"candidate_thresholds": [False]}, {"adjustment": "wrong"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                calibrate_edit_threshold([], **kwargs)

    def test_order_invariant_and_no_grid_fit_to_calibration_scores(self):
        rows = [{"score": 0.4231234, "loss": 0}, {"score": 0.8831234, "loss": 1}]
        result = calibrate_edit_threshold(rows)
        self.assertEqual(result, calibrate_edit_threshold(reversed(rows)))
        self.assertNotIn(0.4231234, [p["threshold"] for p in result["curve"]])


class UpliftTests(unittest.TestCase):
    def test_scoring_components_and_caps(self):
        self.assertEqual(score_edit_features("direct", 2, True, True, "observed_work", 0), 1)
        self.assertEqual(score_edit_features("partial", 1, True, False, "outcome_only", 0.5), 0.35)
        self.assertEqual(score_edit_features("divergent", 0, False, False, "outcome_only", 3), 0)
        self.assertEqual(score_edit_features("direct", 6, True, True, "observed_work", 6), 0.7)

    def test_qid_and_citation_are_not_score_inputs(self):
        allowed = ("direct", 1, True, True, "outcome_only", 0.5)
        for key in ("qid", "anchor_qid", "cites_pinned_anchor", "has_citation"):
            with self.subTest(key=key), self.assertRaises(TypeError):
                score_edit_features(*allowed, **{key: 1})

    def test_reject_unrecognised_or_nonfinite_features(self):
        for args in (("unknown", 0, True, False, "observed_work", 0),
                     ("direct", -1, False, True, "observed_work", 0),
                     ("partial", 0, 1, True, "observed_work", 0),
                     ("partial", 0, False, True, "has_qid", 0),
                     ("partial", 0, False, True, "observed_work", math.nan)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                score_edit_features(*args)


class CacheReleaseTests(unittest.TestCase):
    def setUp(self):
        self.base = " 原提示 e\u0301\r\n".encode()
        self.candidate = self.base + "[123]".encode()
        self.verification = {"overall_pass": True, "fail_reasons": [], "witnesses": [],
                             "component_verdicts": {},
                             "candidate_sha256": hashlib.sha256(self.candidate).hexdigest()}
        self.calibration = calibrate_edit_threshold([{"score": 0.6, "loss": 0}]*59,
                                                    candidate_thresholds=[0.6])

    def test_full_verified_candidate_at_boundary(self):
        self.assertIs(release_with_gate(self.base, self.candidate, self.verification, 0.6,
                                        self.calibration), self.candidate)
        candidate = self.candidate.decode()
        self.assertIs(release_with_gate(self.base.decode(), candidate, self.verification, 0.6,
                                        self.calibration), candidate)

    def test_abstention_returns_exact_object_including_non_utf8_bytes(self):
        base = b"\xff\xfe \r\n"
        self.assertIs(release_with_gate(base, self.candidate, {}, 1, self.calibration), base)
        self.assertIs(release_with_gate(self.base, self.candidate, self.verification, 0.5999,
                                        self.calibration), self.base)

    def test_failed_or_malformed_verification_never_releases(self):
        for receipt in (None, {}, dict(self.verification, overall_pass=False),
                        dict(self.verification, overall_pass=1),
                        dict(self.verification, fail_reasons=["TASK_DRIFT_TO_ANCHOR"]),
                        dict(self.verification, candidate_sha256=None)):
            with self.subTest(receipt=receipt):
                self.assertIs(release_with_gate(self.base, self.candidate, receipt, 1,
                                                self.calibration), self.base)

    def test_certificate_cannot_be_reused_for_different_candidate(self):
        self.assertIs(release_with_gate(self.base, self.candidate+b" changed", self.verification,
                                        1, self.calibration), self.base)

    def test_approved_replacement_that_drops_cache_abstains(self):
        baseline = b"other baseline"
        self.assertIs(release_with_gate(baseline, self.candidate, self.verification,
                                        1, self.calibration), baseline)

    def test_release_from_actual_complete_edit_receipts(self):
        from .presupposition_checker import verify_vceg_edit
        context = dict(target_stem="有8辆自行车，一共有多少个轮子？", anchor_stem="有4辆小汽车。",
                       eligible_positive_qids=["31"], current_qid="32", protected_answer=16,
                       visible_student_turns=[])
        base = "2+3=5。"
        for history, should_emit in (("你之前做对过[31]。", True), ("你在[31]里用过列表法。", False),
                                     ("8+2=7。", False)):
            with self.subTest(history=history):
                candidate = base + history + "现在有8辆自行车，一共有多少个轮子？"
                receipt = verify_vceg_edit(candidate, **context)
                self.assertEqual(receipt["overall_pass"], should_emit)
                released = release_with_gate(base, candidate, receipt, 1, self.calibration)
                self.assertIs(released, candidate if should_emit else base)

    def test_abstain_all_and_malformed_policy(self):
        for policy in (None, {}, calibrate_edit_threshold([]),
                       dict(self.calibration, abstain_all=True),
                       dict(self.calibration, threshold=0.1),
                       dict(self.calibration, curve=[]),
                       dict(self.calibration, threshold=math.nan)):
            self.assertIs(release_with_gate(self.base, self.candidate, self.verification,
                                            1, policy), self.base)

    def test_malformed_score_and_mixed_encoding_abstain(self):
        for score in (None, math.nan, math.inf, "1", True, 10**1000):
            self.assertIs(release_with_gate(self.base, self.candidate, self.verification, score,
                                            self.calibration), self.base)
        self.assertIs(release_with_gate(self.base, self.candidate.decode(), self.verification,
                                        1, self.calibration), self.base)
