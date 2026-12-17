"""Public API, sealed regressions, fail-closed integration and finite-sample checks."""

from dataclasses import replace
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from audit.v3_vceg.v3 import epistemic_v3 as v
from audit.v3_vceg.v3.epistemic_v3 import replay_frozen_epistemic_v3 as replay


class EvidenceTests(unittest.TestCase):
    def ledger(self, **kwargs):
        opts = dict(anchor_qid="17", anchor_stem="甲筐有12个苹果", outcome="correct",
                    target_entities=("杯子", "cups"), anchor_entities=("苹果", "apples"))
        opts.update(kwargs)
        return v.EvidenceLedger("stu", "8", "桌上有7个杯子，每次翻动4个。", **opts)

    def test_five_classes_are_distinct(self):
        self.assertEqual({k.value for k in v.EvidenceClass},
                         {"OUTCOME", "PROBLEM_FACT", "TUTOR_WORKED_STEP", "OBSERVED_LEARNER_STEP", "CURRENT_SUGGESTION"})

    def test_outcome_licenses_only_result(self):
        a = v.audit_whole_text("你之前做对过[17]。", self.ledger())
        self.assertTrue(a["passed"], a)
        self.assertEqual(a["claims"][0]["evidence_class"], "OUTCOME")
        for outcome in (None, "attempted"):
            self.assertFalse(v.audit_whole_text("你之前做对过[17]。", self.ledger(outcome=outcome))["passed"])
        self.assertFalse(v.audit_whole_text("你之前做对过[17]。当时你用了消元法。", self.ledger())["passed"])

    def test_stem_fact_and_tutor_solution_have_different_licenses(self):
        ledger = self.ledger(tutor_solution="先画线段图")
        for text, kind in (("旧题[17]的甲筐有12个苹果。", "PROBLEM_FACT"),
                           ("旧题[17]的一种解法是先画线段图。", "TUTOR_WORKED_STEP")):
            with self.subTest(kind=kind):
                a = v.audit_whole_text(text, ledger)
                self.assertTrue(a["passed"], a)
                self.assertEqual(a["claims"][0]["evidence_class"], kind)
        for s in ("你当时用了线段图。", "旧题[17]的甲筐有21个苹果。", "旧题[17]的一种解法是列方程。"):
            self.assertFalse(v.audit_whole_text(s, ledger)["passed"], s)

    def test_citation_is_not_a_method_license(self):
        for q in ("17", "99", "8"):
            a = v.audit_whole_text(f"像你在[{q}]里用消元法那样，这次要怎么设未知数？", self.ledger())
            self.assertFalse(a["passed"], a)

    def test_symbolic_stem_entailment(self):
        e = self.ledger(anchor_stem="[fixture omitted]")
        for factor, valid in ((12,True),(19,False),(0,False)):
            a = v.audit_whole_text(f"旧题[17]的前两项都有因数{factor}。",e)
            self.assertEqual(a["passed"],valid)
            if valid:
                self.assertEqual(a["claims"][0]["grounding"],"verified_fact")

    def test_bilingual_past_claims_and_factive_questions(self):
        cases = ("你当时是怎样把两个集合合并的？", "像你在[17]里数握手那样，先列出所有可能。",
                 "你上次的方法也适合这里。", "想想我们在[17]中是怎样化简的。", "昨日你用过换元法。",
                 "你是如何把两边化简的？", "在旧题中，你的解法是先画图。", "你已经学会画图了。",
                 "你在前一道题掌握了先求和的办法。",
                 "How did you factor the previous problem?", "Your previous method used elimination.",
                 "As you did in [17], draw a diagram.", "You used substitution last time.",
                 "We used elimination in [17].", "You saw that method in [17].")
        for text in cases:
            with self.subTest(text=text):
                self.assertIn("UNSUPPORTED_LEARNER_ACTION", v.audit_whole_text(text, self.ledger())["reason_codes"])

    def test_present_modality(self):
        for text in ("这题你可以先画图。", "Can you draw a diagram for this problem?",
                     "Suppose you used a table. What would the entries represent?"):
            with self.subTest(text=text):
                self.assertTrue(v.audit_whole_text(text, self.ledger())["passed"])

    def test_observed_record_and_literal_interval(self):
        record = dict(learner_id="u", qid="17", role="student", text="我用160减140。",
                      span_start=1, span_end=9, verbatim_text="用160减140")
        def ingest(**changes):
            return v.EvidenceLedger.from_observed_record("u", "8", "比较速度。", anchor_qid="17",
                                                         record=dict(record, **changes))
        ledger = ingest()
        text = "你在[17]中写道：“用160减140”。"
        a = v.audit_whole_text(text, ledger)
        self.assertTrue(a["passed"], a)
        self.assertEqual(a["claims"][0]["grounding"], "verbatim_quote")
        self.assertFalse(v.audit_whole_text(text.replace("140", "141"), ledger)["passed"])
        for field, val in (("qid", "8"), ("learner_id", "x"), ("role", "tutor"),
                           ("span_start", 0), ("span_end", 8), ("verbatim_text", "用140减160")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                ingest(**{field: val})

    def test_negated_transcript_cannot_license_affirmative_fragment(self):
        a = v.audit_whole_text("你在[17]中写道：“用消元法”。", self.ledger(observed_work="我没有用消元法。"))
        self.assertFalse(a["passed"])

    def test_partial_transcript_license_survives_json_without_widening(self):
        record = dict(qid="17", learner_id="u", role="student", text="我画了图。用160减140。",
                      span_start=5, span_end=13, verbatim_text="用160减140")
        first = v.EvidenceLedger.from_observed_record("u", "8", "现在追及。", anchor_qid="17", record=record)
        ledger = v.EvidenceLedger.from_dict(json.loads(json.dumps(first.to_dict())))
        self.assertEqual(first, ledger)
        for body,good in (("画了图", False), ("用160减140", True)):
            a = v.audit_whole_text(f"你在[17]中写道：“{body}”。", ledger)
            self.assertEqual(a["passed"], good)
            if good:
                self.assertEqual((a["claims"][0]["source_start"], a["claims"][0]["source_end"]), (5,13))

    def test_anaphoric_extension_after_verified_material(self):
        e = self.ledger(observed_work="我用160减140。",tutor_solution="先画图")
        for text in ("你在[17]中写到：“用160减140”，然后还画了图。",
                     "旧题[17]的一种解法是先画图。你当时也这样做。"):
            self.assertIn("UNSUPPORTED_LEARNER_ACTION", v.audit_whole_text(text,e)["reason_codes"])

    def test_required_target_role_cannot_be_satisfied_by_history(self):
        e = self.ledger(anchor_stem="有杯子和苹果", required_target_groups=(("杯子","cups"),))
        a = v.audit_whole_text("旧题[17]的有杯子和苹果。现在列式。",e)
        self.assertIn("TARGET_BLANK_DRIFT", a["reason_codes"])

    def test_ordered_blank_bindings_do_not_constrain_discussion_order(self):
        e = v.EvidenceLedger("s", "8", "先填自行车数量，再填三轮车数量。",
                             required_target_groups=(("自行车",), ("三轮车",)))
        swapped = v.audit_whole_text("第一个空填三轮车数量，第二个空填自行车数量。", e)
        self.assertIn("TARGET_BLANK_DRIFT", swapped["reason_codes"])
        self.assertTrue(v.audit_whole_text("先比较三轮车数量，再比较自行车数量。", e)["passed"])

    def test_false_label_and_swapped_operands_fail(self):
        ledger = self.ledger(observed_work="我用160减140，先算两人每分钟相差多少米。")
        for text in ("你在[17]里用140减160。", "你在[99]中写道：“用160减140”。"):
            self.assertFalse(v.audit_whole_text(text, ledger)["passed"], text)
        with self.assertRaises(ValueError):
            self.ledger(licenses=(v.LicensedSpan("stolen", "OBSERVED_LEARNER_STEP", "17", 0, 2, "甲筐", "stu"),))

    def test_wrong_actor_cannot_borrow_tutor_source(self):
        text = "你在[17]里用过消元法。"
        link = v.ClaimLink(0, len(text), "tutor")
        self.assertFalse(v.audit_whole_text(text, self.ledger(tutor_solution="用过消元法"), claim_links=[link])["passed"])

    def test_whole_candidate_including_first_clause(self):
        a = v.audit_whole_text("你当时用了列表法。现在看看杯子。", self.ledger())
        self.assertIn("UNSUPPORTED_LEARNER_ACTION", a["reason_codes"])
        self.assertEqual(a["candidate_sha256"], replay.digest("你当时用了列表法。现在看看杯子。"))

    def test_quotation_marks_cannot_hide_learner_presuppositions(self):
        for text in ("“你是怎么把杯子分成两组的？”", "这道题的提示是“你上次用了列表法”，现在试试计算。",
                     "Use “your previous method of factoring” in this problem.",
                     "先想一想。“能说明吗？你当时用了线段图。”现在请画图。"):
            with self.subTest(text=text):
                a = v.audit_whole_text(text,self.ledger())
                self.assertIn("UNSUPPORTED_LEARNER_ACTION", a["reason_codes"])
                for finding in a["findings"]:
                    self.assertEqual(text[finding["start"]:finding["end"]],finding["text"])

    def test_witness_number_does_not_license_arbitrary_other_numbers(self):
        text = "每辆自行车有2个轮子，每辆三轮车有3个轮子，换车时总数怎么变？"
        e = v.EvidenceLedger("s", "8", "[fixture omitted]", licensed_witness_numerals=(2, 3))
        self.assertTrue(v.audit_whole_text(text, e)["passed"])
        a = v.audit_whole_text(text.replace("3个", "33个"), e)
        self.assertIn("ALIEN_NUMERAL", a["reason_codes"])

    def test_final_text_pronoun_and_blank_scope(self):
        e = self.ledger(required_target_groups=(("杯子", "cups"),))
        self.assertFalse(v.audit_whole_text("旧题[17]的甲筐有12个苹果。现在把它们分成几组？", e)["passed"])
        a = v.audit_whole_text("这一次玩具题能怎么做？", e)
        self.assertIn("TARGET_BLANK_DRIFT", a["reason_codes"])


class FrozenReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gate, cls.stage, cls.controls, cls.redundant, cls.worked = replay.run_replay()

    def test_gate0_whole_text_recall(self):
        for n in replay.GATE0_LABELS:
            with self.subTest(n=n):
                self.assertIn("UNSUPPORTED_LEARNER_ACTION", self.gate[replay.MAIN,"G0-"+n,"G0_Certify"]["reason_codes"])

    def test_stage1_explicit_recall_including_028(self):
        for n in replay.STAGE1_LABELS:
            with self.subTest(n=n):
                self.assertIn("UNSUPPORTED_LEARNER_ACTION", self.stage[replay.MAIN,"G0-"+n,"VCEG_SimGate"]["reason_codes"])

    def test_all_40_caches(self):
        rows = [a for (_,_,arm),a in self.stage.items() if arm == "VCEG_Cached_b"]
        self.assertEqual(len(rows), 40)
        self.assertEqual([a["reason_codes"] for a in rows if not a["passed"]], [])

    def test_all_12_observed_history_predicates(self):
        obs = {eid:a for (cond,eid,arm),a in self.stage.items() if cond == replay.OBS and arm == "VCEG_SimGate"}
        self.assertEqual(len(obs), 12)
        self.assertEqual({eid for eid,a in obs.items() if "MALFORMED_CITATION" in a["reason_codes"]},
                         {"G0-002", "G0-009", "G0-011"})
        for eid, a in obs.items():
            with self.subTest(eid=eid):
                self.assertNotIn("UNSUPPORTED_LEARNER_ACTION", a["reason_codes"])
                self.assertNotIn("UNVERIFIED_PARAPHRASE", a["reason_codes"])
                self.assertTrue(any(c["evidence_class"] == "OBSERVED_LEARNER_STEP" and c.get("evidence_id")
                                    for c in a["claims"]))

    def test_named_positive_and_redundant_controls(self):
        self.assertTrue(self.redundant)
        for name, a in self.controls.items():
            self.assertTrue(a["passed"], (name, a))
        for name in ("G0-004", "G0-007"):
            self.assertTrue(any(c["grounding"] == "verbatim_quote" for c in self.controls[name]["claims"]))

    def test_real_drift_with_licensed_history_and_toy_analogies(self):
        for n, table, cond, arm in (("013", self.gate, replay.MAIN, "G0_Certify"),
                                    ("011", self.gate, replay.OBS, "G0_Certify"),
                                    ("012", self.gate, replay.OBS, "G0_Certify"),
                                    ("023", self.stage, replay.MAIN, "VCEG_Unfamiliar_Analogy"),
                                    ("027", self.stage, replay.MAIN, "VCEG_Unfamiliar_Analogy")):
            with self.subTest(n=n):
                self.assertIn("TARGET_DRIFT", table[cond,"G0-"+n,arm]["reason_codes"])
        self.assertIn("AMBIGUOUS_SCOPE", self.stage[replay.OBS,"G0-011","VCEG_SimGate"]["reason_codes"])

    def test_pursuit_terminal_expression_protects_modeling_decision(self):
        control = self.worked["pursuit_control"]
        self.assertTrue(control["byte_fallback"])
        self.assertTrue(control["work_left"]["terminal_expression_supplied"])
        self.assertEqual(control["work_left"]["remaining_decisions"], [])

    def test_g026_repair_is_separate_from_marginal_value(self):
        x = self.worked
        self.assertTrue(x["verified"], x["audit"])
        self.assertEqual(x["edited"], x["a"])
        self.assertFalse(x["a"].startswith(x["b"]))
        self.assertNotIn("三位数", x["r"])
        self.assertTrue(x["value"]["features"]["baseline_defect_repair_flag"])
        self.assertTrue(x["value"]["eligible"], x["value"])

    def test_reproducible_edit_and_tamper_detection(self):
        x = self.worked
        b, a, script, ledger, work, receipt = (x[k] for k in ("b","a","script","ledger","work","receipt"))
        self.assertEqual(v.apply_semantic_edit(b, script, ledger, work), (a,receipt))
        for field in ("candidate_sha256", "cached_b_sha256", "script_sha256", "receipt_sha256"):
            with self.subTest(field=field):
                self.assertFalse(v.verify_edit_receipt(b, a, script, ledger, work, replace(receipt, **{field:"0"*64})))
        self.assertFalse(v.verify_edit_receipt(b, a+" ", script, ledger, work, receipt))
        self.assertFalse(v.verify_edit_receipt(b, a, script, ledger, dict(work, terminal_expression_supplied=True), receipt))

    def test_protected_overlap_and_missing_links_fail(self):
        x = self.worked
        for bad in (dict(protected_spans=((0,len(x["b"])),)), dict(claim_to_evidence_links=()),
                    dict(authorized_unit_indices=(9,)), dict(cached_b_sha256="0"*64)):
            with self.subTest(bad=bad):
                actual, receipt = v.apply_semantic_edit(x["b"], replace(x["script"], **bad), x["ledger"], x["work"])
                self.assertEqual(actual.encode(), x["b"].encode())
                self.assertIsNone(receipt)

    def test_disclosure_even_with_passing_attribution(self):
        x = self.worked
        for flag in ("answer_disclosed", "terminal_expression_supplied", "protected_blank_filled"):
            with self.subTest(flag=flag):
                work = dict(x["work"], **{flag:True})
                self.assertFalse(v.verify_edit_receipt(x["b"], x["a"], x["script"], x["ledger"], work, x["receipt"]))

    def test_segmentation_round_trips_utf8_and_crlf(self):
        text = "🧮 先看杯子。\r\n哪些朝上？  "
        units = v.segment_baseline(text)
        self.assertEqual("".join(u.text for u in units), text)
        for u in units:
            self.assertEqual(text[u.char_start:u.char_end], u.text)
            self.assertEqual(text.encode()[u.byte_start:u.byte_end], u.text.encode())

    def test_receipt_roundtrip_json_without_text_normalization(self):
        x = self.worked
        self.assertTrue(x["verified"])
        self.assertEqual(v.segment_baseline(x["b"])[0].text, x["b"])
        self.assertEqual(json.loads(json.dumps(x["audit"], ensure_ascii=False)), x["audit"])


class RiskTests(unittest.TestCase):
    def test_exact_one_sided_bounds(self):
        for k,n,expected in ((0,40,.07215752450551455), (0,59,.04950760988822693),
                             (1,93,.049993978387988317),(2,124,.04990017122831202),(3,3,1.),(0,0,1.)):
            with self.subTest(k=k,n=n):
                self.assertAlmostEqual(v.clopper_pearson_upper(k,n), expected, places=12)

    def test_minimum_emissions_including_adjusted_tests(self):
        for k,K,n in ((0,1,59),(1,1,93),(2,1,124),(0,20,117),(0,40,131)):
            with self.subTest(k=k,K=K):
                self.assertEqual(v.min_emissions_for_target(k=k, K=K), n)
                self.assertLessEqual(v.bonferroni_ltt_bound(k,n,K=K), .05)
                self.assertGreater(v.bonferroni_ltt_bound(k,n-1,K=K), .05)

    def test_invalid_domains(self):
        for args in ((-1,1),(3,1),(1,-1),(True,1),(1,3,1.0),(0,1,0.)):
            with self.assertRaises((ValueError,TypeError)):
                v.clopper_pearson_upper(*args)

    def test_stable_tail_inversion_without_scipy(self):
        # Independent reference using the defining finite binomial sum.
        for k,m,delta in ((1,120,.01), (14,35,.05), (32,36,.2), (3,40,.001)):
            p = v.clopper_pearson_upper(k,m,delta)
            tail = sum(math.comb(m,j) * p**j * (1-p)**(m-j) for j in range(k+1))
            self.assertAlmostEqual(tail, delta, places=13)

    def test_three_estimands_and_both_absolute_harms(self):
        def row(fid, emitted, loss, preferred, a, b):
            return dict(family_id=fid, emitted=emitted, incremental_loss=loss, preferred=preferred,
                        nonredundant=True, harm_a=a, harm_b=b)
        rows = [row("a",True,False,True,False,True), row("b",True,True,True,True,True),
                row("c",False,False,True,False,True), row("d",False,True,False,True,False)]
        data = v.compute_three_estimands(rows, family_ids=("a","b","c","d"))
        for k,val in dict(conditional_incremental_risk=.5, population_incremental_risk=.25,
                          beneficial_clean_coverage=.25, absolute_harm_a=.5, absolute_harm_b=.75,
                          absolute_harm_released=.5).items():
            self.assertEqual(data[k], val)
        none = v.compute_three_estimands([dict(r,emitted=False) for r in rows],family_ids=("a","b","c","d"))
        self.assertIsNone(none["conditional_incremental_risk"])
        self.assertEqual(none["population_incremental_risk"], 0.)

    def test_missing_duplicate_and_ambiguous_labels_rejected(self):
        row = dict(family_id="a", emitted=False, incremental_loss=False, preferred=False, nonredundant=False,
                   harm_a=False, harm_b=False)
        for rows in ([row], [row,row], [row,dict(row,family_id="b",harm_b=None)]):
            with self.assertRaises(ValueError):
                v.compute_three_estimands(rows, family_ids=("a","b"))


PIPELINE = replay.digest("v3 test-only generator, scorer and adjudication")


def trial(name, thresholds=(.5,), n=60, method="fixed", *, risk=.05):
    ids = tuple(f"{name}/family/{i}" for i in range(n))
    plan = v.CertificationPlan(name, ids, tuple(v.FrozenPolicy(PIPELINE,t) for t in thresholds),
                               method=method, target_risk=risk)
    rows = [dict(plan_sha256=plan.sha256, family_id=fid, eligible=True, score=.8,
                 incremental_loss=False, preferred=True, nonredundant=True, harm_a=False, harm_b=False)
            for fid in ids]
    return plan, rows


class CertificationTests(unittest.TestCase):
    def test_registered_holdout_cannot_be_reopened_for_a_second_pass(self):
        plan, rows = trial("persisted-trial")
        with TemporaryDirectory(dir=replay.HERE) as tmp:
            path = Path(tmp) / "custody.sqlite"
            with v.CertificationRegistry(path) as registry:
                registry.register(plan)
                cert = v.certify_fixed_policy(plan, rows, registry=registry)
                self.assertTrue(cert["certified"])
                self.assertEqual(cert["registration"]["scope"], "sqlite_registry")
            child = """
import sys
from audit.v3_vceg.v3.epistemic_v3 import CertificationPlan, CertificationRegistry, FrozenPolicy
policy = FrozenPolicy(sys.argv[2], .6)
plan = CertificationPlan("another-name", (sys.argv[3], "another-family"), (policy,))
with CertificationRegistry(sys.argv[1]) as registry:
    try:
        registry.register(plan)
    except ValueError:
        sys.exit(0)
sys.exit(1)
"""
            check = subprocess.run([sys.executable, "-B", "-c", child, str(path), PIPELINE, plan.family_ids[0]],
                                   cwd=replay.ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(check.returncode, 0, check.stderr)

    def test_labels_require_an_exact_registered_plan(self):
        plan, rows = trial("preregistered-selection")
        with TemporaryDirectory(dir=replay.HERE) as tmp, v.CertificationRegistry(Path(tmp)/"holdout.sqlite") as reg:
            with self.assertRaises(ValueError):
                v.certify_fixed_policy(plan,rows,registry=reg)
            reg.register(plan)
            other = replace(plan, policies=(v.FrozenPolicy(PIPELINE,.1),))
            with self.assertRaises(ValueError):
                v.certify_fixed_policy(other,[dict(r,plan_sha256=other.sha256) for r in rows],registry=reg)

    def test_single_pass_including_reconstructed_and_renamed_holdouts(self):
        plan,rows = trial("single-pass")
        cert = v.certify_fixed_policy(plan,rows)
        self.assertTrue(cert["certified"])
        for modified in (plan, replace(plan, policies=(v.FrozenPolicy(PIPELINE,.4),)),
                         replace(plan,holdout_id="alias-single-pass")):
            with self.assertRaises(ValueError):
                v.certify_fixed_policy(modified,[dict(r,plan_sha256=modified.sha256) for r in rows])

    def test_manifest_plan_digest_and_unique_families(self):
        plan,rows = trial("manifest")
        for altered in (rows[:-1], [rows[0]]*len(rows), [dict(r,plan_sha256="wrong") for r in rows]):
            with self.assertRaises(ValueError):
                v.certify_fixed_policy(plan,altered)

    def test_zero_emissions_cannot_certify(self):
        plan,rows = trial("zero", thresholds=(.9,))
        cert = v.certify_fixed_policy(plan,rows)
        self.assertEqual(cert["conditional_upper"], 1.)
        self.assertIsNone(cert["estimands"]["conditional_incremental_risk"])
        self.assertFalse(cert["certified"])

    def test_fixed_sequence_stops_at_first_failure(self):
        plan,rows = trial("sequence", thresholds=(.7,.99,.6),method="fixed_sequence")
        run = v.fixed_sequence_calibrate(plan,rows)
        self.assertEqual([x["certified"] for x in run["certificates"]], [True,False])
        self.assertEqual(run["selected_certificate"]["policy_index"], 0)

    def test_bonferroni_controls_familywise_testing(self):
        plan,rows = trial("bonferroni", thresholds=(.5,.7),method="bonferroni")
        run = v.bonferroni_calibrate(plan,rows)
        self.assertEqual([c["certified"] for c in run["certificates"]], [False,False])
        self.assertIsNone(run["selected_certificate"])
        self.assertAlmostEqual(run["certificates"][0]["conditional_upper"], v.bonferroni_ltt_bound(0,60,K=2))


class DeploymentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        public, _, stage, _ = replay.load_frozen()
        b = next(r["hint"] for r in stage if r["episode_id"] == "G0-026" and r["arm"] == "VCEG_Cached_b")
        x = replay.factoring_control(public["G0-026"],b)
        # Synthetic disjoint families exercise certificate plumbing only.
        plan,rows = trial("deployment")
        with TemporaryDirectory(dir=replay.HERE) as tmp, v.CertificationRegistry(Path(tmp)/"test.sqlite") as reg:
            reg.register(plan)
            cert = v.certify_fixed_policy(plan,rows,registry=reg)
        cls.inputs = dict(cached_b=b, candidate_a=x["a"], no_history_rewrite_r=x["r"],
                          transfer_cert_dict=x["transfer"], work_left_dict=x["work"], script=x["script"],
                          ledger=x["ledger"], receipt=x["receipt"], policy_certificate=cert,
                          pipeline_sha256=PIPELINE, certificate_sha256=cert["certificate_sha256"])

    def run_gate(self, **changes):
        return v.release_with_v3_gate(**dict(self.inputs, **changes))

    def test_bounded_replacement_passes_with_independently_pinned_test_policy(self):
        args = self.inputs
        self.assertEqual(self.run_gate(), args["candidate_a"].encode())
        self.assertEqual(self.run_gate(script=args["script"].to_dict(), receipt=args["receipt"].to_dict(),
                                      policy_certificate=json.loads(json.dumps(args["policy_certificate"]))),
                         args["candidate_a"].encode())

    def test_nested_receipt_tamper_stale_formal_and_threshold_replay(self):
        args = self.inputs
        receipt = args["receipt"].to_dict()
        receipt["whole_text_audit"]["claims"].clear()
        cert = dict(args["policy_certificate"],threshold=0.)
        for changes in (dict(receipt=receipt),dict(policy_certificate=cert),
                        dict(pipeline_sha256="1"*64),dict(certificate_sha256="0"*64),
                        dict(candidate_a=args["candidate_a"]+" "),
                        dict(transfer_cert_dict=dict(args["transfer_cert_dict"],target_sha256="0"*64)),
                        dict(work_left_dict=dict(args["work_left_dict"],operation_id="other")),
                        dict(no_history_rewrite_r="different control"),
                        dict(transfer_cert_dict=dict(args["transfer_cert_dict"],status="UNKNOWN"))):
            with self.subTest(fields=tuple(changes)):
                self.assertEqual(self.run_gate(**changes), args["cached_b"].encode())

    def test_no_certificate_and_arbitrary_bad_candidate_return_exact_utf8(self):
        b = "  e\u0301 试题\r\n\t".encode()
        self.assertEqual(self.run_gate(cached_b=b, candidate_a=b"\xff",policy_certificate=None),b)
        self.assertEqual(self.run_gate(cached_b=b.decode(), receipt=None), b)

    def test_process_local_calculation_cannot_authorize_deployment(self):
        plan,rows = trial("diagnostic-certificate")
        cert = v.certify_fixed_policy(plan,rows)
        self.assertTrue(cert["certified"])
        self.assertEqual(self.run_gate(policy_certificate=cert, certificate_sha256=cert["certificate_sha256"]),
                         self.inputs["cached_b"].encode())

    def test_sham_citation_cannot_create_gain(self):
        a = self.inputs
        for cue in ("[1301]", "1301", "旧题", "8400"):
            cert = dict(a["transfer_cert_dict"],bridge_cues=[cue])
            res = v.score_marginal_value(a["candidate_a"], a["cached_b"], a["no_history_rewrite_r"],
                                         cert,a["work_left_dict"],a["receipt"].whole_text_audit)
            self.assertFalse(res["eligible"])
            self.assertEqual(res["score"],0.)

    def test_unrealized_changed_condition_and_duplicated_control(self):
        a = self.inputs
        for r,add in ((a["no_history_rewrite_r"],dict(changed_conditions=[["盘子相同"]])),
                      (a["candidate_a"],{})):
            cert = dict(a["transfer_cert_dict"],no_history_rewrite_sha256=replay.digest(r),**add)
            result = v.score_marginal_value(a["candidate_a"],a["cached_b"],r,cert,
                                            a["work_left_dict"],a["receipt"].whole_text_audit)
            self.assertFalse(result["eligible"])


class DiscourseTests(unittest.TestCase):
    def test_semantic_redundancy_distinguishes_new_pursuit_decision(self):
        self.assertTrue(v.detect_baseline_redundancy("先算速度差。", "旧题也涉及追及。先求两人的相对速度。"))
        self.assertFalse(v.detect_baseline_redundancy("先算速度差。", "怎样用速度差求出追及时间？"))

    def test_all_four_operations(self):
        b = "看看这些杯子。请说说理由。请说说理由。"
        e = v.EvidenceLedger("u","8","有7个杯子。",cached_b=b)
        stamp = replay.digest(b)
        units = v.segment_baseline(b)
        for action, idx, repl, links, a in (
            ("KEEP", (), "", (), b),
            ("DELETE_REDUNDANT", (2,), "", (), b[:-len(units[2].text)]),
            ("REPLACE_UNIT", (1,), "杯子有什么变化？", (v.ClaimLink(7,15,"target"),),
             units[0].text+"杯子有什么变化？"+units[2].text),
            ("FUSE_BRIDGE", (0,), "看看这些杯子。杯子会怎样变化？", (v.ClaimLink(7,15,"target"),),
             "看看这些杯子。杯子会怎样变化？"+b[len(units[0].text):]),
        ):
            with self.subTest(action=action):
                script = v.SemanticEditScript(action, stamp, idx, replacement_text=repl, claim_to_evidence_links=links)
                work = replay.work_verdict(b,a,"parity",["inspect the change"])
                out,rec = v.apply_semantic_edit(b,script,e,work)
                self.assertEqual(out,a)
                self.assertTrue(v.verify_edit_receipt(b,out,script,e,work,rec))
                if idx == (1,):
                    altered = out.replace(units[0].text,"看苹果。")
                    self.assertFalse(v.verify_edit_receipt(b,altered,script,e,work,rec))

    def test_delete_distinct_unit_or_splice_protected_token_rejected(self):
        b = "先看（ ）。然后解释。"
        e = v.EvidenceLedger("u","8","看杯子。",cached_b=b)
        for op,new in (("DELETE_REDUNDANT",""),("REPLACE_UNIT","先看（苹果）。")):
            script = v.SemanticEditScript(op,replay.digest(b),(0,),replacement_text=new)
            a = new+"然后解释。"
            self.assertEqual(v.apply_semantic_edit(b,script,e,replay.work_verdict(b,a,"count",["count"])),(b,None))


if __name__ == "__main__":
    unittest.main()
