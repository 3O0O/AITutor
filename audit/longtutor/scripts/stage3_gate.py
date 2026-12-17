"""Train the Stage 3 gate or reproduce its offline diagnosis scores, without a provider."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import numpy as np
from sklearn import __version__ as sklearn_version
from sklearn.model_selection import StratifiedKFold
from sklearn.tree import DecisionTreeClassifier, export_text

from audit_diagnosis_separability import CLASSES, CODES, diagnosis_metrics, diagnosis_pipeline, feature_columns

AUDIT = Path(__file__).resolve().parents[1]
FROZEN = AUDIT / "frozen"
TRAIN = FROZEN / "stage3_train_fit.manifest.jsonl"
GATE = FROZEN / "s2_learned_gate.json"
SCORES = FROZEN / "s2_offline_scores.json"
FEATURES = ("related_count", "related_acc", "related_days_since_last_correct")
S1_COLUMNS = feature_columns("L1")
BYPASSES = ("RF", "CG")
ROUTES = ("RF_BYPASS", "CG_BYPASS", "NEURAL_TD_PE_COMPARE", "NEURAL_4WAY_FALLBACK")
SOFT_ROUTE = "NEURAL_SOFT_4WAY"
FLOOR = 0.95
ABSENT = -1.0


def _jsonl(path):
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def _sha(path):
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _save(path, payload):
    from run_rivals_dev30 import atomic_text
    atomic_text(path, json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def _rate(count, total):
    return {"count": int(count), "n": int(total), "rate": count / total if total else None}


def _vector(count, acc, days):
    # Every real trajectory value is nonnegative. An empty trajectory has undefined accuracy.
    return [ABSENT if value is None else value for value in (count, acc if count else None, days)]


def _s1_gate_vector(features):
    return _vector(features["L1_related_concept_count"], features["L1_related_concept_acc"],
                   features["L1_related_last_correct_interval_days"])


def _evidence_vector(evidence):
    s = evidence["related_stats"]
    return _vector(s["count"], s["acc_round2"], s["days_since_last_correct"])


def _tree_leaf(x, y, target, depth):
    """On fitting rows only, choose the largest sufficiently pure positive leaf."""
    labels = (y == target)
    tree = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=10, random_state=42).fit(x, labels)
    leaf_ids = tree.apply(x)
    counts = Counter(map(int, leaf_ids))
    hits = Counter(map(int, leaf_ids[labels]))
    eligible = [i for i, n in counts.items() if hits[i] / n >= FLOOR]
    winner = max(eligible, key=lambda i: (counts[i], hits[i] / counts[i], -i), default=None)
    topology = tree.tree_
    def descend(node, path):
        if node == winner:
            return path
        if topology.children_left[node] == topology.children_right[node]:
            return None
        feature, threshold = FEATURES[topology.feature[node]], float(topology.threshold[node])
        for op, child in (("<=", topology.children_left[node]), (">", topology.children_right[node])):
            found = descend(child, path + [{"feature": feature, "op": op, "threshold": threshold}])
            if found is not None:
                return found
        return None
    predicates = descend(0, []) if winner is not None else None
    result = {"max_depth": depth, "selected_leaf": winner, "conditions": predicates,
              "fit_support": _rate(hits[winner], counts[winner]),
              "tree_text": export_text(tree, feature_names=list(FEATURES), decimals=17, show_weights=True)}
    expected = (leaf_ids == winner) if winner is not None else np.zeros(len(y), dtype=bool)
    if not np.array_equal(expected, _matches(x, result)):
        raise ValueError("Exported path differs from the fitted CART leaf")
    return result


def _matches(x, leaf):
    conditions = leaf["conditions"]
    if conditions is None:
        return np.zeros(len(x), dtype=bool)
    matched = np.ones(len(x), dtype=bool)
    for c in conditions:
        # sklearn tree inputs are float32 and split thresholds are float64.
        values = np.asarray(x[:, FEATURES.index(c["feature"])], dtype=np.float32).astype(float)
        if c["op"] == "<=":
            matched &= values <= c["threshold"]
        elif c["op"] == ">":
            matched &= values > c["threshold"]
        else:
            raise ValueError(f"Unknown tree comparison {c['op']!r}")
    return matched


def _predict_bypass(x, leaves):
    calls = {c: _matches(x, leaves[c]) for c in BYPASSES}
    return [("RF" if rf else "CG") if rf != cg else None for rf, cg in zip(calls["RF"], calls["CG"])]


def _qualified_bypass(x, gate):
    # Ambiguous rows are always deferred, including when a route fails CV qualification.
    return [p if p and gate["leaves"][p]["accepted"] else None for p in _predict_bypass(x, gate["leaves"])]


def _cv_stats(y, predicted):
    precision = {}
    for label in (*BYPASSES, "combined"):
        fired = [i for i, p in enumerate(predicted) if p is not None and (label == "combined" or p == label)]
        precision[label] = _rate(sum(y[i] == predicted[i] for i in fired), len(fired))
    return {"precision": precision, "coverage": _rate(precision["combined"]["n"], len(y))}


def _induce(x, y):
    splitter = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    folds = list(splitter.split(x, y))
    leaves, calls, candidates = {}, {}, {}
    for c in BYPASSES:
        candidates[c] = {}
        depth_matches = {}
        for depth in (2, 3):
            mask = np.zeros(len(y), dtype=bool)
            for fit, test in folds:
                leaf = _tree_leaf(x[fit], y[fit], c, depth)
                mask[test] = _matches(x[test], leaf)
            stat = _rate(int(np.sum(y[mask] == c)), int(mask.sum()))
            candidates[c][str(depth)] = stat
            depth_matches[depth] = mask
        passing = [d for d in depth_matches if (candidates[c][str(d)]["rate"] or 0) >= FLOOR]
        # Keep the shallower candidate only as an audit record when neither qualifies.
        depth = max(passing, key=lambda d: (candidates[c][str(d)]["n"], -d), default=2)
        leaves[c] = _tree_leaf(x, y, c, depth)
        leaves[c]["accepted"] = bool(passing) and leaves[c]["conditions"] is not None
        calls[c] = depth_matches[depth]
    predictions = [("RF" if rf else "CG") if rf != cg else None for rf, cg in zip(calls["RF"], calls["CG"])]
    cv = _cv_stats(y, predictions)
    for c, leaf in leaves.items():
        # Removing conflicts must also preserve the target precision floor.
        leaf["accepted"] = leaf["accepted"] and (cv["precision"][c]["rate"] or 0) >= FLOOR
    qualified = [p if p and leaves[p]["accepted"] else None for p in predictions]
    cv["qualified"] = _cv_stats(y, qualified)
    fold_stats = [_cv_stats(y[test], [qualified[i] for i in test]) for _, test in folds]
    return {"leaves": leaves, "depth_candidates_oof": candidates,
            "selection_cv": cv, "selection_cv_folds": fold_stats}


def _read_train():
    rows = _jsonl(TRAIN)
    for field in ("uid", "_key", "gold_line"):
        if len(set(r[field] for r in rows)) != len(rows):
            raise ValueError(f"Duplicate train {field}")
    for row in rows:
        if set(row["s1_features"]) != set(S1_COLUMNS):
            raise ValueError("Train row must contain exactly the archived S1 student-only feature columns")
    return rows


def fit_from_manifest():
    """Only the train manifest is opened by this fitting entry point."""
    rows = _read_train()
    x = np.array([_s1_gate_vector(r["s1_features"]) for r in rows])
    y = np.array([CODES[r["diagnosis"]] for r in rows])
    gate = _induce(x, y)
    # Each outer validation fold is unseen even during inner precision qualification.
    outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    predictions = [None] * len(y)
    outer_folds = []
    for fit, test in outer.split(x, y):
        trained = _induce(x[fit], y[fit])
        pred = _qualified_bypass(x[test], trained)
        for i, label in zip(test, pred):
            predictions[i] = label
        outer_folds.append(_cv_stats(y[test], pred))
    counts = Counter(y.tolist())
    return {"version": 1, "training_manifest_sha256": _sha(TRAIN), "train_n": len(rows),
            "class_counts": dict(counts), "majority": max(CLASSES, key=counts.get),
            "features": list(FEATURES), "missing_sentinel": ABSENT,
            "feature_definition": "Normalized shared non-root concept trajectory. Accuracy rounded to 2 decimals. "
                                  "Undefined accuracy (count zero) and missing age use -1. Unavailable history defers.",
            "estimator": {"name": "one-vs-rest DecisionTreeClassifier", "max_depth_candidates": [2, 3], "min_samples_leaf": 10,
                          "random_state": 42, "criterion": "gini", "class_weight": None,
                          "sklearn_version": sklearn_version},
            "selection": "One fixed candidate per binary tree: largest leaf with in-fit target precision >= 0.95 "
                         "(ties by purity, then smaller node id). For each target try depth 2 and 3. Choose the depth "
                         "with largest OOF coverage at pooled precision >= 0.95 (shallower wins ties). "
                         "Conflicting matches always defer. "
                         "Enable the full-train refit's candidate only if its induction procedure achieves >= 0.95 "
                         "pooled out-of-fold target precision in five stratified shuffled folds, seed 42. "
                         "Nested 5x5 folds evaluate the full qualification procedure independently.",
            "precision_floor": FLOOR, **gate, "nested_cv": _cv_stats(y, predictions),
            "nested_cv_folds": outer_folds}


def load_gate():
    artifact = json.loads(GATE.read_bytes())
    if (artifact["version"] != 1 or artifact["features"] != list(FEATURES)
            or artifact["training_manifest_sha256"] != _sha(TRAIN)):
        raise ValueError("Gate schema or training manifest fingerprint differs")
    return artifact


def _leaf_weights(tree_text, features):
    """Walk sklearn's saved export_text(show_weights=True) using its float32 inputs."""
    active = []
    matched = []
    for line in tree_text.splitlines():
        indent, sep, node = line.partition("|--- ")
        depth = len(indent) // 4
        if not sep or indent != "|   " * depth or depth > len(active):
            raise ValueError("Malformed frozen gate tree indentation")
        del active[depth:]
        if node.startswith("weights: "):
            weights, sep, label = node.removeprefix("weights: ").partition(" class: ")
            if not sep or label not in ("False", "True"):
                raise ValueError("Malformed frozen gate tree leaf")
            negative, positive = json.loads(weights)
            if any(w < 0 or not float(w).is_integer() for w in (negative, positive)) or negative + positive == 0:
                raise ValueError("Expected binary training counts in frozen gate tree leaf")
            if all(active):
                matched.append((int(positive), int(negative + positive)))
        else:
            feature, op, threshold = node.split()
            if feature not in features or op not in ("<=", ">"):
                raise ValueError("Unknown frozen gate tree predicate")
            left = features[feature] <= float(threshold)
            active.append(left if op == "<=" else not left)
    if len(matched) != 1:
        raise ValueError("Expected exactly one matching leaf in frozen gate tree")
    return matched[0]


def learned_gate_priors(evidence, artifact):
    """Replay the two full train_fit trees without loading labels or fitting a model."""
    values = (float(np.float32(x)) for x in _evidence_vector(evidence))
    features = dict(zip(FEATURES, values, strict=True))
    priors = {}
    for code in BYPASSES:
        positive, samples = _leaf_weights(artifact["leaves"][code]["tree_text"], features)
        prefix = code.lower()
        priors[f"{prefix}_prob"] = positive / samples
        priors[f"{prefix}_leaf_samples"] = samples
    return priors


def route(evidence, artifact, gate_mode="learned_gate"):
    import run_m2_dev30 as m2
    if gate_mode == "audited_rules":
        return m2.route_m2(evidence)
    if gate_mode != "learned_gate":
        raise ValueError(f"Unknown gate mode {gate_mode!r}")
    if not evidence["history_available"] or evidence["related_stats"]["count"] is None:
        return m2.FALLBACK_ROUTE
    vector = np.array([_evidence_vector(evidence)])
    label, = _qualified_bypass(vector, artifact)
    if label:
        return f"{label}_BYPASS"
    return m2.COMPARE_ROUTE if m2.eligible_anchors(evidence) else m2.FALLBACK_ROUTE


def _fit_s1(train):
    x = _matrix([r["s1_features"] for r in train])
    y = [CODES[r["diagnosis"]] for r in train]
    return {name: diagnosis_pipeline(impl, S1_COLUMNS).fit(x, y) for name, impl in
            (("S1-RandomForest", "forest"), ("S1-Tree d=3", "tree3"))}


def _matrix(features):
    return np.array([[f[k] for k in S1_COLUMNS] for f in features], dtype=float)


def _routing(rows, model):
    labels = [r["gold"] for r in rows]
    routes = [r["routes"][model] for r in rows]
    preds = [p.partition("_")[0] if p.endswith("_BYPASS") else None for p in routes]
    result = _cv_stats(labels, preds)
    td = Counter(rt for rt, gold in zip(routes, labels) if gold == "TD")
    result.update(routes={r: routes.count(r) for r in ROUTES}, gold_td_by_route={r: td[r] for r in ROUTES},
                  td_lost_before_comparator=_rate(td.total() - td["NEURAL_TD_PE_COMPARE"], td.total()))
    return result


def _evaluate_slice(rows, names):
    results = {}
    for name in names:
        classification = diagnosis_metrics([r["gold"] for r in rows], [r["predictions"][name] for r in rows]) if rows else None
        results[name] = {"classification": classification}
        if name.startswith("S2-"):
            results[name]["routing"] = _routing(rows, name)
    return {"n": len(rows), "class_counts": {c: sum(r["gold"] == c for r in rows) for c in CLASSES},
            "models": results}


def build_offline_report():
    # Fit reference models before opening any development/holdout inputs.
    artifact = load_gate()
    train = _read_train()
    s1 = _fit_s1(train)
    from run_m2_dev30 import extract_m2_symbolic_evidence
    from run_rivals_dev30 import load_mismatch
    from baseline_summary import IMAGE_MARKER

    archived = json.loads((AUDIT / "diagnosis_separability_audit.json").read_bytes())["episode_features"]
    train_qids = {r["current_qid"] for r in train}
    train_uids = {r["uid"] for r in train}
    s2 = {"S2-LearnedGate": "learned_gate", "S2-AuditedRules": "audited_rules"}
    report = {"version": 1, "train_n": len(train), "training_manifest_sha256": _sha(TRAIN),
              "gate_sha256": _sha(GATE), "input_sha256": {}, "class_order": list(CLASSES),
              "selection_cv": artifact["selection_cv"], "nested_cv": artifact["nested_cv"],
              "s1_columns": S1_COLUMNS, "s1_settings": "Archived S1 pipelines refit on train_fit only, using "
                  "training-median imputation and training missing indicators. Balanced RF, 100 estimators, "
                  "n_jobs=1; balanced CART depth 3. Both use seed 42.",
              "zero_llm_scoring": f"Each S2 gate assigns its bypass class. All neural routes take the "
                  f"train_fit majority ({artifact['majority']}) only for four-class offline scoring. "
                  "TD lost counts all gold TD outside the TD/PE comparator, including four-way fallback.",
              "subsets": {}, "episodes": {}, "paid_api_calls": 0}
    for split, prefix in (("dev30", "dev60"), ("stage3_holdout", "stage3_holdout")):
        files = [FROZEN / f"{prefix}.{suffix}.jsonl" for suffix in ("manifest", "features", "tests")]
        report["input_sha256"].update({p.name: _sha(p) for p in files})
        triples = list(zip(*[_jsonl(p) for p in files], strict=True))
        if split == "dev30":
            triples = [t for t in triples if not IMAGE_MARKER.search(t[1]["question_info"])]
            mismatch = load_mismatch(triples)
        rows, all_s1 = [], []
        for entry, sample, gold in triples:
            key = entry["_key"]
            audit_row = archived[key]
            label = CODES[gold["diagnosis"]]
            if (gold["_key"] != key or sample["uid"] != entry["uid"] or entry["uid"] in train_uids
                    or audit_row["uid"] != sample["uid"] or audit_row["diagnosis"] != label):
                raise ValueError("Unaligned evaluation rows or training student in evaluation")
            evidence = extract_m2_symbolic_evidence(sample)
            features = {k: audit_row["features"][k] for k in S1_COLUMNS}
            if _s1_gate_vector(features) != _evidence_vector(evidence):
                raise ValueError(f"Archived and runtime trajectory disagree for {key}")
            seen = evidence["current_qid"] in train_qids
            if split == "stage3_holdout":
                if entry["s1_features"] != features or entry["qid_seen_in_train_fit"] != seen:
                    raise ValueError("Holdout manifest disagrees with frozen inputs")
                clean = entry["kc_mismatch"] is None
            else:
                clean = key not in mismatch
            routes = {name: route(evidence, artifact, gate_mode) for name, gate_mode in s2.items()}
            predictions = {name: rt.partition("_")[0] if rt.endswith("_BYPASS") else artifact["majority"]
                           for name, rt in routes.items()}
            rows.append({"_key": key, "uid": entry["uid"], "gold": label, "clean": clean, "unseen_qid": not seen,
                         "routes": routes, "predictions": predictions})
            all_s1.append(features)
        for name, model in s1.items():
            preds = model.predict(_matrix(all_s1))
            for row, predicted in zip(rows, preds, strict=True):
                row["predictions"][name] = str(predicted)
        report["subsets"][split] = {name: _evaluate_slice(subset, (*s1, *s2)) for name, subset in
                                    (("all", rows), ("clean", [r for r in rows if r["clean"]]),
                                     ("unseen_qid", [r for r in rows if r["unseen_qid"]]))}
        report["episodes"][split] = rows
    return report


def offline_report():
    """Read cached scores and verify the exact frozen data and gate that produced them."""
    report = json.loads(SCORES.read_bytes())
    if report["gate_sha256"] != _sha(GATE) or report["training_manifest_sha256"] != _sha(TRAIN):
        raise ValueError("Cached offline scores have a stale gate or training manifest")
    for name, expected in report["input_sha256"].items():
        if _sha(FROZEN / name) != expected:
            raise ValueError(f"Cached scores use different inputs: {name}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fit", "evaluate", "all"))
    args = parser.parse_args()
    if os. environ.get("PYTHONHASHSEED") != "42":
        parser.error("Use PYTHONHASHSEED=42 with the audit virtual environment and -B")
    if args.action in ("fit", "all"):
        gate = fit_from_manifest()
        _save(GATE, gate)
        for target, leaf in gate["leaves"].items():
            print(target, "enabled" if leaf["accepted"] else "deferred", leaf["conditions"])
            print(leaf["tree_text"])
        print("5-fold qualification", gate["selection_cv"], "\nNested cross-validation", gate["nested_cv"])
    if args.action in ("evaluate", "all"):
        report = build_offline_report()
        _save(SCORES, report)
        for split, slices in report["subsets"].items():
            for name, sub in slices.items():
                print(split, name, "n", sub["n"])
                for model, result in sub["models"].items():
                    cl = result["classification"]
                    print(" ", model, "accuracy", cl["accuracy"] if cl else None,
                          "macro F1", cl["macro_f1"] if cl else None, result.get("routing", ""))


if __name__ == "__main__":
    main()
