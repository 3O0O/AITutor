"""Offline checks for the train-only priors and the Stage 3 soft diagnosis arm."""
from collections import Counter, defaultdict
import json
import unittest
from unittest.mock import patch

import run_stage3_longtutor as stage
import stage3_gate as sg
import stage3_projection as budget


class SoftGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gate = sg.load_gate()
        cls.items = stage.load_items("stage3_holdout")
        cls.evidence = [stage.prepare_evidence(sample, "learned_gate", cls.gate, arm="M2-soft")
                        for _, sample, _ in cls.items]

    def test_leaf_probabilities_equal_training_frequencies_and_support(self):
        # Independently count every training label routed to each of the archived leaves.
        leaves = {code: defaultdict(Counter) for code in sg.BYPASSES}
        for row in stage.base.jsonl_rows(sg.TRAIN):
            f = row["s1_features"]
            evidence = {"related_stats": {"count": f["L1_related_concept_count"],
                                         "acc_round2": f["L1_related_concept_acc"],
                                         "days_since_last_correct": f["L1_related_last_correct_interval_days"]}}
            with patch.object(sg.DecisionTreeClassifier, "fit", side_effect=AssertionError("Unexpected fit")):
                priors = sg.learned_gate_priors(evidence, self.gate)
            for code, groups in leaves.items():
                prefix = code.lower()
                key = priors[f"{prefix}_prob"], priors[f"{prefix}_leaf_samples"]
                groups[key][sg.CODES[row["diagnosis"]] == code] += 1
        for code, groups in leaves.items():
            self.assertEqual(len(groups), self.gate["leaves"][code]["tree_text"].count("weights:"))
            for (prob, samples), counts in groups.items():
                self.assertEqual(samples, counts.total())
                self.assertEqual(prob, counts[True] / counts.total())

    def test_holdout_preserves_all_bypasses_and_unlocks_four_labels(self):
        counts = Counter()
        for (_, sample, gold), evidence in zip(self.items, self.evidence, strict=True):
            route = evidence["route"]
            counts[route] += 1
            original = sg.route(evidence, self.gate)
            if route in stage.m2.BYPASS_LABELS:
                self.assertEqual(route, original)
                self.assertEqual(stage.m2.BYPASS_LABELS[route], gold["diagnosis"])
                self.assertNotIn("learned_gate_priors", evidence)
                continue
            self.assertNotIn(original, stage.m2.BYPASS_LABELS)
            self.assertEqual(route, sg.SOFT_ROUTE)
            messages = stage.diag_messages(sample, evidence)
            context = json.loads(messages[-1]["content"].rsplit("\n\n", 1)[1])
            self.assertEqual(context["learned_gate_priors"], evidence["learned_gate_priors"])
            self.assertEqual(set(context["learned_gate_priors"]), {"cg_prob", "rf_prob", "rf_leaf_samples", "cg_leaf_samples"})
            self.assertEqual(context["allowed_pairs"], stage.m2.STRATEGIES)
            self.assertIn(stage.DIAG_SYSTEM, messages[0]["content"])
            diag = budget.surrogate("M2-Diag", messages)
            for label, strategy in stage.m2.STRATEGIES.items():
                stage.validate_m2_diag({**diag, "diagnosis": label, "strategy": strategy}, evidence)
        self.assertEqual(counts[sg.SOFT_ROUTE], 68)
        self.assertEqual(sum(counts[r] for r in stage.m2.BYPASS_LABELS), 32)

    def test_soft_teaching_preserves_comparison_fading_and_provenance(self):
        _, sample, _ = self.items[next(i for i, e in enumerate(self.evidence) if e["route"] == sg.SOFT_ROUTE)]
        evidence = stage.prepare_evidence(sample, "learned_gate", self.gate, arm="M2-soft")
        comparator = {**evidence, "route": stage.m2.COMPARE_ROUTE}
        diag = budget.surrogate("M2-Diag", stage.diag_messages(sample, evidence))
        for label, strategy in stage.m2.STRATEGIES.items():
            diag.update(diagnosis=label, strategy=strategy)
            messages = stage.teach_messages(sample, diag, evidence)
            self.assertEqual(messages, stage.teach_messages(sample, diag, comparator))
            self.assertIn(stage.PROVENANCE, messages[0]["content"])
            self.assertIn(stage.m2.TEACH_GUIDES[label], messages[0]["content"])
            self.assertNotIn("learned_gate_priors", messages[-1]["content"])
            teach = budget.surrogate("M2-Teach", messages)
            stage.validate_m2_teach(teach, diag, evidence)
            with self.assertRaises(stage.base.HaltRun):
                stage.validate_m2_teach({**teach, "content": "没有引用"}, diag, evidence)

    def test_soft_full_and_skip_modes(self):
        with self.assertRaises(stage.base.HaltRun):
            stage.parse_args(["--arm", "M2-soft", "--gate-mode", "audited_rules"])
        i = next(i for i, e in enumerate(self.evidence) if e["route"] == sg.SOFT_ROUTE)
        for skip in (False, True):
            args = stage.parse_args(["--arm", "M2-soft"] + (["--skip-task1"] if skip else []))
            calls = Counter()

            def call(name, messages, validate):
                calls[name] += 1
                reply = budget.surrogate(name, messages)
                validate(reply)
                return reply

            result = stage.produce_item(args, self.items[i], self.evidence[i], call)
            self.assertEqual(calls["R1"], int(not skip))
            self.assertEqual(calls["M2-Diag"], 1)
            self.assertEqual(calls["M2-Teach"], 1)
            self.assertEqual(result["grade"].get("task1_skipped", False), skip)
            if skip:
                self.assertEqual(calls["memory_judge"], 0)
                self.assertEqual(result["prediction"]["memory"], stage.skipped_memory(self.items[i][2]))
