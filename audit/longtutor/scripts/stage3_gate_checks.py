"""Offline regression checks for the training boundary, exported gate, and score artifacts."""
import builtins
from collections import Counter
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import numpy as np
import stage3_gate as sg


def _evidence(count, acc, age, anchors=(), *, available=True):
    return {"current_qid": "1", "history_available": available,
            "related_stats": {"count": count, "acc_round2": acc, "days_since_last_correct": age},
            "positive_anchors": list(anchors)}


def _leaf(conditions, accepted=True):
    return {"conditions": conditions, "accepted": accepted}


class GateTests(unittest.TestCase):
    def test_gate_refit_is_train_only_and_reproduces_frozen_bytes(self):
        artifact = sg.load_gate()
        data_reads = []
        workspace = sg.AUDIT.parents[1]
        training = sg.TRAIN.resolve()
        venv = (sg.AUDIT / ".venv").resolve()

        def guard(path, writing):
            if isinstance(path, int):
                return
            path = Path(os.fsdecode(path)).resolve()
            if writing:
                self.fail(f"Fitting attempted to write {path}")
            if not path.is_relative_to(workspace) or path.is_relative_to(venv):
                return  # Package code and runtime resources live here.
            if path == training:
                data_reads.append(path)
            elif path.suffix not in (".py", ".pyc", ".so"):
                self.fail(f"Fitting attempted to read nontraining input {path}")

        def checked_open(original):
            def checked(path, mode="r", *args, **kwargs):
                guard(path, any(c in mode for c in "wax+"))
                return original(path, mode, *args, **kwargs)
            return checked

        original_os_open = os.open
        def checked_os_open(path, flags, *args, **kwargs):
            guard(path, flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            return original_os_open(path, flags, *args, **kwargs)

        with (patch.object(io, "open", checked_open(io.open)),
              patch.object(builtins, "open", checked_open(builtins.open)),
              patch.object(os, "open", checked_os_open)):
            fitted = sg.fit_from_manifest()
        self.assertEqual(set(data_reads), {training})
        self.assertEqual(artifact, fitted)
        expected = json.dumps(fitted, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        self.assertEqual(expected.encode(), sg.GATE.read_bytes())

    def test_gate_cv_counts_and_qualified_leaf_schemas(self):
        gate = sg.load_gate()
        self.assertEqual(gate["features"], ["related_count", "related_acc", "related_days_since_last_correct"])
        for pooled, folds in ((gate["selection_cv"]["qualified"], gate["selection_cv_folds"]),
                              (gate["nested_cv"], gate["nested_cv_folds"])):
            self.assertEqual(len(folds), 5)
            self.assertEqual(sum(f["coverage"]["n"] for f in folds), gate["train_n"])
            for name in ("RF", "CG", "combined"):
                count = sum(f["precision"][name]["count"] for f in folds)
                n = sum(f["precision"][name]["n"] for f in folds)
                self.assertEqual(pooled["precision"][name], {"count": count, "n": n, "rate": count / n})
        for c, leaf in gate["leaves"].items():
            self.assertIn(c, ("RF", "CG"))
            self.assertTrue(leaf["accepted"])
            self.assertGreaterEqual(gate["selection_cv"]["qualified"]["precision"][c]["rate"], 0.95)
            self.assertIn(leaf["max_depth"], (2, 3))
            self.assertLessEqual(len(leaf["conditions"]), leaf["max_depth"])
            for condition in leaf["conditions"]:
                self.assertIn(condition["feature"], gate["features"])
                self.assertIn(condition["op"], ("<=", ">"))
                self.assertTrue(np.isfinite(condition["threshold"]))

    def test_empty_trajectories_missing_age_and_unavailable_histories(self):
        gate = sg.load_gate()
        empty = _evidence(0, None, None)
        self.assertEqual(sg._evidence_vector(empty), [0, -1, -1])
        self.assertEqual(sg._s1_gate_vector({"L1_related_concept_count": 0, "L1_related_concept_acc": 0.0,
                                             "L1_related_last_correct_interval_days": None}), [0, -1, -1])
        self.assertEqual(sg._evidence_vector(_evidence(3, 0.0, None)), [3, 0.0, -1])
        self.assertEqual(sg.route(empty, gate), "CG_BYPASS")
        self.assertEqual(sg.route(_evidence(3, 1.0, 12), gate), "RF_BYPASS")
        self.assertEqual(sg.route(_evidence(0, None, None, available=False), gate), "NEURAL_4WAY_FALLBACK")
        self.assertEqual(sg.route(_evidence(None, None, None), gate), "NEURAL_4WAY_FALLBACK")

    def test_conflicts_rejected_leaves_and_latest_anchor_eligibility(self):
        solved = {"qid": "2", "outcome": "正确", "latest_visible_outcome": "正确"}
        good = _evidence(5, 0.6, 2, [solved])
        cases = [
            ({"RF": _leaf([]), "CG": _leaf([])}, "NEURAL_TD_PE_COMPARE"),
            ({"RF": _leaf([], False), "CG": _leaf(None)}, "NEURAL_TD_PE_COMPARE"),
            ({"RF": _leaf([]), "CG": _leaf(None)}, "RF_BYPASS"),
            ({"RF": _leaf(None), "CG": _leaf([])}, "CG_BYPASS"),
        ]
        for leaves, expected in cases:
            with self.subTest(leaves=leaves):
                self.assertEqual(sg.route(good, {"leaves": leaves}), expected)
        abstain = {"leaves": {"RF": _leaf(None), "CG": _leaf(None)}}
        for anchors in ([], [{**solved, "qid": "1"}], [{**solved, "latest_visible_outcome": "错误"}]):
            with self.subTest(anchors=anchors):
                self.assertEqual(sg.route(_evidence(5, 0.6, 2, anchors), abstain), "NEURAL_4WAY_FALLBACK")
        with self.assertRaises(ValueError):
            sg.route(good, abstain, "typo")

    def test_all_frozen_slices_recomputed_from_keyed_predictions(self):
        report = sg.offline_report()
        classes = report["class_order"]
        for split, rows in report["episodes"].items():
            prefix = "dev60" if split == "dev30" else split
            golden = {r["_key"]: sg.CODES[r["diagnosis"]] for r in sg._jsonl(sg.FROZEN / f"{prefix}.tests.jsonl")}
            self.assertEqual(len({r["_key"] for r in rows}), len(rows))
            self.assertTrue(all(golden[r["_key"]] == r["gold"] for r in rows))
            for name, scores in report["subsets"][split].items():
                group = [r for r in rows if name == "all" or r[name]]
                self.assertEqual(scores["n"], len(group))
                for model, result in scores["models"].items():
                    with self.subTest(split=split, subset=name, model=model):
                        pairs = Counter((r["gold"], r["predictions"][model]) for r in group)
                        matrix = [[pairs[g, p] for p in classes] for g in classes]
                        correct = sum(pairs[g, g] for g in classes)
                        metric = result["classification"]
                        self.assertEqual(metric["confusion_matrix"], matrix)
                        self.assertEqual(metric["correct"], correct)
                        self.assertEqual(metric["accuracy"], correct / len(group))
                        f1 = []
                        for i, c in enumerate(classes):
                            denominator = sum(matrix[i]) + sum(row[i] for row in matrix)
                            f1.append(2 * matrix[i][i] / denominator if denominator else 0.0)
                        self.assertAlmostEqual(metric["macro_f1"], sum(f1) / len(classes))
                        if model.startswith("S2-"):
                            routing = result["routing"]
                            bypass = [r for r in group if r["routes"][model].endswith("_BYPASS")]
                            hits = sum(r["routes"][model] == r["gold"] + "_BYPASS" for r in bypass)
                            td = [r for r in group if r["gold"] == "TD"]
                            loss = sum(r["routes"][model] != "NEURAL_TD_PE_COMPARE" for r in td)
                            self.assertEqual(routing["coverage"], sg._rate(len(bypass), len(group)))
                            self.assertEqual(routing["precision"]["combined"], sg._rate(hits, len(bypass)))
                            self.assertEqual(routing["td_lost_before_comparator"], sg._rate(loss, len(td)))

    def test_reference_model_refits_reproduce_all_keyed_predictions(self):
        self.assertEqual(sg.build_offline_report(), sg.offline_report())
