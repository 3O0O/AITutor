"""Reproduce the offline LongTutor Gold audit with the audit venv and -B."""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import stat
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
AUDIT = Path(__file__).resolve().parents[1]
ROOT = AUDIT.parents[1]
RELEASE = ROOT / "third_party/LongTutor"
DATA = RELEASE / "data/XES3G5M"
FROZEN = AUDIT / "frozen"
RUNS = AUDIT / "runs"
OUT_MD = AUDIT / "diagnosis_separability_audit.md"
OUT_JSON = AUDIT / "diagnosis_separability_audit.json"
COMPARISON = RUNS / "comparison_dev30_B0_R1_R2__judge-gemini-3-flash-preview.json"
R2_DIR = RUNS / "dev30-puretext-R2-decoupled__gpt-5-mini-effort-low__judge-gemini-3-flash-preview"
CLASSES = ("RF", "CG", "PE", "TD")
CODES = dict(zip(("Recall Failure", "Conceptual Gap", "Procedural Error", "Transfer Deficit"), CLASSES))


def offline_guard(event, args):
    """Restrict Python network and file operations, including accidental library writes."""
    if event.startswith("socket.") and event != "socket.__new__":
        raise PermissionError(f"Offline audit blocked {event}")
    if event in {"os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.link", "os.symlink",
                 "os.chmod", "os.chown", "os.truncate", "os.utime"}:
        raise PermissionError(f"Unexpected filesystem operation {event}")
    if event == "open" and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
        path = args[0]
        if not isinstance(path, (str, bytes)) or Path(os.fsdecode(path)).resolve() not in (OUT_MD, OUT_JSON):
            raise PermissionError("Unexpected output destination")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("This audit requires assertions. Run the requested command without -O.")
    sys.addaudithook(offline_guard)

import numpy as np
from audit_gold_kc_mismatch import FeatureSink, normalize, official_tools


def jsonl(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def table(headers, rows):
    def line(cells):
        return "| " + " | ".join(str(v).replace("|", r"\|").replace("\n", " ") for v in cells) + " |"
    return "\n".join([line(headers), line(["---"] * len(headers)), *(line(row) for row in rows)])


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def protected_inventory():
    """Fingerprint names, modes, sizes, mtimes, file bytes and symlink targets; ignore access times."""
    inventory = {}
    for root in (RELEASE, RUNS, FROZEN):
        content, metadata = hashlib.sha256(), hashlib.sha256()
        n = 0
        for p in sorted([root, *root.rglob("*")]):
            name = str(p.relative_to(ROOT))
            s = p.lstat()
            metadata.update(json.dumps([name, s.st_mode, s.st_size, s.st_mtime_ns]).encode())
            if stat.S_ISREG(s.st_mode):
                content.update(json.dumps([name, file_hash(p)]).encode())
                n += 1
            elif stat.S_ISLNK(s.st_mode):
                content.update(json.dumps([name, os.readlink(p)]).encode())
        inventory[str(root.relative_to(ROOT))] = {
            "regular_files": n, "file_contents_sha256": content.hexdigest(), "metadata_sha256": metadata.hexdigest(),
        }
    return inventory

IMAGE_PATTERN = re.compile(r"question_\d+-image_\d+")
RELATED_FIELDS = (
    "related_concept_count", "related_concept_acc", "related_last_correct_interval_days",
    "recent_same_kc_streak", "last_attempt_correct", "last_attempt_wrong", "last_attempt_none",
    "surface_similarity_to_last_correct_same_kc",
)
INDICATOR = "related_last_correct_interval_days_is_null"
STUDENT_SHARED = ["recent_acc", "overall_acc", "has_image_marker"]
COHORT_FEATURE = "cur_question_error_rate"


def feature_columns(mapping):
    if mapping not in ("official", "L1"):
        raise ValueError(f"Unknown KC mapping {mapping}")
    return [f"{mapping}_{field}" for field in RELATED_FIELDS] + STUDENT_SHARED


def load_data():
    bank_rows = jsonl(DATA / "questions.jsonl")
    bank = {str(r["id"]): r["info"] for r in bank_rows}
    gold = jsonl(DATA / "human_an_updated.jsonl")
    gold_uids = {r["_key"].split("||")[0] for r in gold}
    assert len(bank) == len(bank_rows) == 7652 and len(gold_uids) == len(gold) == 1000
    attempts, errors = Counter(), Counter()
    sequences, sequence_lines, cohort_uids = {}, {}, set()
    with (DATA / "sequences_long.jsonl").open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            raw = json.loads(line)
            uid = str(raw["uid"])
            seq = raw["sequence"]
            assert uid not in cohort_uids and len(seq) == 200
            cohort_uids.add(uid)
            for turn in seq:
                q, response = str(turn["question"]), int(turn["response"])
                assert q in bank and response in (0, 1)
                attempts[q] += 1
                errors[q] += response == 0
            if uid in gold_uids:
                sequences[uid] = raw
                sequence_lines[uid] = line_number
    assert set(sequences) == gold_uids and len(cohort_uids) == 3437
    global_rates = {q: errors[q] / n for q, n in attempts.items()}
    upstream = official_tools()
    render = upstream["_render_qinfo_str"]
    segments = {q: set(upstream["_concept_segments"](info["concepts"])) for q, info in bank.items()}
    segments_l1 = {q: {normalize(x) for x in tags} - {""} for q, tags in segments.items()}
    manifest = jsonl(FROZEN / "dev60.manifest.jsonl")
    frozen = {str(r["uid"]): r for r in jsonl(FROZEN / "dev60.features.jsonl")}
    frozen_gold = jsonl(FROZEN / "dev60.tests.jsonl")
    assert len(frozen) == len(manifest) == len(frozen_gold) == 60
    frozen_features_hash = hashlib.sha256((FROZEN / "dev60.features.jsonl").read_bytes()).hexdigest()
    kc_audit = json.loads((AUDIT / "kc_mismatch_and_triage.json").read_bytes())
    assert kc_audit["input_sha256"]["dev60.features.jsonl"] == frozen_features_hash
    kc_rows = {r["key"]: r for r in kc_audit["episodes"]}
    assert len(kc_rows) == len(kc_audit["episodes"]) == 1000

    @lru_cache(maxsize=None)
    def grams(q):
        stem = " ".join(unicodedata.normalize("NFKC", bank[q]["content"]).split())
        return {stem[i:i+width] for width in (2, 3) for i in range(len(stem)-width+1)}

    rows, mismatches = {}, {}
    def process(output):
        uid = output["uid"]
        gold_line = len(rows) + 1
        g = gold[gold_line - 1]
        key = upstream["_sample_key"](output)
        assert key == g["_key"] and key not in rows and sequence_lines[uid] == gold_line
        seq = sequences[uid]["sequence"]
        c = str(seq[-1]["question"])
        assert seq[-1]["response"] == 0
        times = [datetime.fromisoformat(t["timestamp"]) for t in seq]
        assert times == sorted(times)
        hist = seq[:-1]
        rendered = [render(bank[str(t["question"])], t) for t in hist]
        assert output["history_info"] == rendered and render(bank[c], seq[-1]) == output["question_info"]
        u = output["features"]
        recent = sum(t["response"] == 1 for t in hist[-10:]) / 10
        overall = sum(t["response"] == 1 for t in hist) / len(hist)
        assert u["recent_count"] == 10 and u["recent_acc"] == round(recent, 2) and u["overall_acc"] == round(overall, 2)
        assert u[COHORT_FEATURE] == round(global_rates[c], 2)
        features = {"recent_acc": u["recent_acc"], "overall_acc": u["overall_acc"],
                    "has_image_marker": int(bool(IMAGE_PATTERN.search(output["question_info"]))),
                    COHORT_FEATURE: u[COHORT_FEATURE]}
        prev = kc_rows[key]
        assert prev["uid"] == uid and prev["current_qid"] == c and prev["diagnosis"] == g["diagnosis"]
        for mapping, tags in (("official", segments), ("L1", segments_l1)):
            indices = [i for i, t in enumerate(hist) if tags[c] & tags[str(t["question"])]]
            correct = [i for i in indices if hist[i]["response"] == 1]
            last = correct[-1] if correct else None
            interval = (times[-1] - times[last]).days if last is not None else None
            similarity = None
            if last is not None:
                a, b = grams(c), grams(str(hist[last]["question"]))
                if a and b:
                    similarity = len(a & b) / len(a | b)
            outcome = hist[indices[-1]]["response"] if indices else None
            # Signed run over the subsequence of related attempts, ending at its latest turn.
            run = sum(1 for _ in itertools.takewhile(lambda i: hist[i]["response"] == outcome, reversed(indices)))
            stats = {
                "related_concept_count": len(indices),
                "related_concept_acc": round(len(correct) / len(indices), 2) if indices else 0.0,
                "related_last_correct_interval_days": interval, INDICATOR: int(interval is None),
                "recent_same_kc_streak": run if outcome == 1 else -run,
                "last_attempt_correct": int(outcome == 1), "last_attempt_wrong": int(outcome == 0),
                "last_attempt_none": int(outcome is None), "surface_similarity_to_last_correct_same_kc": similarity,
            }
            assert prev["counts"][mapping] == len(indices)
            if mapping == "official":
                for name in ("related_concept_count", "related_concept_acc", "related_last_correct_interval_days"):
                    assert stats[name] == u[name]
                assert u["related_last_correct_question_info"] == (rendered[last] if last is not None else None)
                assert output["related_history"] == [rendered[i] for i in indices]
            features.update({f"{mapping}_{k}": v for k, v in stats.items()})
        official, l1, reviewed = (prev["counts"][k] for k in ("official", "L1", "L1+reviewed_L2"))
        assert 0 <= official <= l1 <= reviewed <= 199
        mismatches[key] = official != reviewed
        if uid in frozen:
            assert frozen[uid] == output
        rows[key] = {"uid": uid, "current_qid": c, "diagnosis": CODES[g["diagnosis"]],
                     "gold": g, "sequence": seq, "features": features}

    # Use the released builder and its XES segmenter without importing plotting or API libraries.
    sink = FeatureSink()
    sink.verify = process
    upstream["_iter_jsonl"] = lambda unused: iter(sequences.values())
    upstream["build_history_features"](None, bank, global_rates, sink, recent_k=10)
    assert len(rows) == 1000 and len(rows) == len(kc_rows)
    counts = Counter(r["diagnosis"] for r in rows.values())
    assert counts == {"RF": 212, "CG": 180, "PE": 506, "TD": 102}
    dev60 = [r["_key"] for r in manifest]
    assert len(set(dev60)) == 60 and set(dev60) <= rows.keys()
    for entry, g in zip(manifest, frozen_gold, strict=True):
        r = rows[entry["_key"]]
        assert r["gold"] == g and r["uid"] == str(entry["uid"]) and entry["source"] == "XES3G5M"
        assert sequence_lines[r["uid"]] == entry["sequence_line"] == entry["gold_line"]
        assert r["gold"]["diagnosis"] == entry["diagnosis"] and r["uid"] in frozen
    dev_set = set(dev60)
    train = [k for k in rows if k not in dev_set]
    dev30 = [k for k in dev60 if not rows[k]["features"]["has_image_marker"]]
    clean = [k for k in dev30 if not mismatches[k]]
    cmp_file = RUNS / "comparison_dev30_B0_R1_R2__judge-gemini-3-flash-preview.json"
    comparison = json.loads(cmp_file.read_bytes())["items"]
    assert dev30 == [i["_key"] for i in comparison]
    assert clean == [i["_key"] for i in comparison if i["kc_mismatch"] is None]
    assert (len(train), len(dev60), len(dev30), len(clean)) == (940, 60, 30, 28)
    assert set(train).isdisjoint(dev_set) and set(train) | dev_set == rows.keys()
    assert Counter(rows[k]["diagnosis"] for k in dev30) == {"RF": 6, "CG": 9, "PE": 8, "TD": 7}
    subsets = {"train940": train, "dev60": dev60, "dev30_pure_text": dev30, "clean28": clean}
    checks = {
        "cohort_sequences": len(cohort_uids), "cohort_attempts": attempts.total(), "bank_questions": len(bank),
        "gold": len(rows), "gold_class_counts": dict(counts), "student_history_turns": 199 * len(rows),
        "gold_keys_rebuilt": len(rows), "official_features_checked_against_upstream": len(rows),
        "prior_L1_counts_checked": len(rows), "all_frozen_dev60_features_and_histories_matched": len(frozen),
        "frozen_gold_rows_checked": len(frozen_gold), "train_dev60_overlap": len(set(train) & dev_set),
        "class_counts_by_subset": {name: dict(Counter(rows[k]["diagnosis"] for k in keys)) for name, keys in subsets.items()},
        "clean28_excluded_uids": [rows[k]["uid"] for k in dev30 if k not in clean],
        "gold_current_image_marked": sum(r["features"]["has_image_marker"] for r in rows.values()),
    }
    return rows, subsets, bank, checks


def feature_distributions(rows):
    features = {"A": STUDENT_SHARED + [f"{m}_{s}" for m in ("official", "L1") for s in (*RELATED_FIELDS, INDICATOR)],
                "B": [COHORT_FEATURE]}
    result = {}
    for group, names in features.items():
        result[group] = {}
        for name in names:
            by_class = {}
            for c in CLASSES:
                values = [r["features"][name] for r in rows.values() if r["diagnosis"] == c]
                observed = [x for x in values if x is not None]
                n = len(values)
                qq = np.percentile(observed, [10, 25, 50, 75, 90], method="linear") if observed else [None]*5
                null_count = n - len(observed)
                d = {"n": n, "non_null": len(observed), "null_count": null_count, "null_rate": null_count/n}
                d.update(dict(zip(("p10", "p25", "median", "p75", "p90"), [float(x) if x is not None else None for x in qq])))
                if name == "has_image_marker" or name.endswith(("_is_null", "last_attempt_correct", "last_attempt_wrong", "last_attempt_none")):
                    d.update(positive_count=sum(observed), positive_rate=sum(observed)/n)
                by_class[c] = d
            result[group][name] = by_class
    return result


def feature_markdown(distributions):
    a = distributions["A"]
    gaps = a["official_related_last_correct_interval_days"]
    accuracy = a["official_related_concept_acc"]
    parts = [
        "## Feature distributions across Gold",
        f"RF has a median interval of {gaps['RF']['median']:g} days since the most recent official-KC success. "
        f"PE and TD both have a median of zero and an interquartile range of {gaps['PE']['p25']:g}–{gaps['PE']['p75']:g} days. "
        f"CG has median related accuracy {accuracy['CG']['median']:.2f}, compared with {accuracy['PE']['median']:.2f} for PE and "
        f"{accuracy['TD']['median']:.2f} for TD. All {gaps['CG']['null_count']} missing official intervals occur in CG.",
        "The official XES matcher splits each KC path on `----`, skips the root, strips each remaining segment, and accepts any shared segment at any depth. L1 applies the existing audit’s Unicode NFKC normalization to each segment, removing 的, whitespace and Unicode punctuation, then compares nonempty segments. Each of the 199 prior attempts can count once, including repeated QIDs. Recent accuracy uses the last 10 attempts. Accuracies and cohort error rates use the upstream two-decimal rounding. Accuracy is zero for an empty related history.",
        "The interval counts whole elapsed days since the most recent correct related turn. Later positions break timestamp ties. The signed streak counts consecutive identical outcomes at the end of the related-attempt subsequence, positive for correct, negative for wrong and zero for no match. Three binary last-attempt indicators also give the categorical shares. Stem similarity is Jaccard over sets of character bigrams and trigrams after NFKC and whitespace collapsing. It compares current and last-correct related question content, including any literal LaTeX or image placeholders. Missing anchors or empty n-gram sets give null. The image flag uses `question_\\d+-image_\\d+` in the entire rendered current question, including options.",
        "All percentiles use linear interpolation over non-null values. The final column gives the number and share of ones for binary indicators. Each class contributes its full Gold population before any split.",
    ]
    for group, title in (("A", "Group A · Student history and current question"), ("B", "Group B · Privileged global cohort")):
        parts.append(f"### {title}")
        if group == "B":
            parts.append("Global question error rate is wrong attempts divided by all attempts at the current QID across 3,437 XES sequences (687,400 turns), including the current outcome and held-out students. It is available only to privileged feature sets.")
        entries = []
        for name, by_class in distributions[group].items():
            for c, data in by_class.items():
                def fmt(k):
                    return "—" if data[k] is None else format(data[k], ".5g")
                binary = f"{data['positive_count']} ({100*data['positive_rate']:.2f}%)" if "positive_rate" in data else "—"
                entries.append([name, c, data["n"], data["non_null"], f"{100*data['null_rate']:.2f}%", fmt("median"),
                                f"{fmt('p25')}–{fmt('p75')}", f"{fmt('p10')}–{fmt('p90')}", binary])
        parts.append(table(["Feature", "Class", "N", "Non-null", "Null %", "Median", "p25–p75", "p10–p90", "Ones (%)"], entries))
    return "\n\n".join(parts)

EVALUATIONS = ("cv5_train940", "dev60", "dev30_pure_text", "clean28")
MODEL_NAMES = {
    "tree3": "Tree d=3", "tree4": "Tree d=4", "tree5": "Tree d=5",
    "logit": "Logistic", "forest": "Random forest",
}


def diagnosis_metrics(truth, predictions):
    """Four-class metrics and their exact integer sufficient statistics."""
    from sklearn.metrics import confusion_matrix

    observed_labels = set(truth) | set(predictions)
    if len(truth) != len(predictions) or not observed_labels.issubset(CLASSES):
        raise ValueError("Unaligned predictions or unsupported diagnosis label")
    matrix = confusion_matrix(truth, predictions, labels=list(CLASSES))
    per_class = {}
    for i, name in enumerate(CLASSES):
        tp, gold, predicted = (int(x) for x in (matrix[i, i], matrix[i].sum(), matrix[:, i].sum()))
        per_class[name] = {
            "tp": tp, "gold": gold, "predicted": predicted,
            "recall": tp / gold if gold else 0.0,
            "f1": 2 * tp / (gold + predicted) if gold + predicted else 0.0,
        }
    correct = int(matrix.trace())
    return {
        "n": len(truth), "correct": correct, "accuracy": correct / len(truth),
        "macro_f1": sum(v["f1"] for v in per_class.values()) / len(CLASSES),
        "per_class": per_class, "confusion_matrix": matrix.tolist(),
    }


def archived_diagnoses(rows, subsets, comparison):
    b0_path = RUNS / "dev60-gpt-5-mini-effort-low__judge-gemini-2.5-flash" / "predictions.jsonl"
    b0_records = jsonl(b0_path)
    b0 = {r["_key"]: CODES[r["diagnosis"]] for r in b0_records}
    items = {r["_key"]: r for r in comparison["items"]}
    assert len(b0_records) == len(b0) == 60 and set(b0) == set(subsets["dev60"])
    assert len(items) == len(comparison["items"]) == 30 and set(items) == set(subsets["dev30_pure_text"])
    assert all(CODES[r["gold_diagnosis"]] == rows[k]["diagnosis"] for k, r in items.items())
    assert all(b0[k] == CODES[r["arms"]["B0"]["diagnosis"]] for k, r in items.items())
    archived = {sl: dict.fromkeys(("B0", "R1", "R2")) for sl in EVALUATIONS}
    predictions = {sl: {} for sl in EVALUATIONS}
    for sl in EVALUATIONS[1:]:
        keys = subsets[sl]
        truth = [rows[k]["diagnosis"] for k in keys]
        for arm in ("B0", "R1", "R2"):
            if sl == "dev60":
                if arm != "B0":
                    continue
                preds = [b0[k] for k in keys]
            else:
                preds = [CODES[items[k]["arms"][arm]["diagnosis"]] for k in keys]
            scores = diagnosis_metrics(truth, preds)
            if sl != "dev60":
                stored = comparison["subsets"]["all" if sl == "dev30_pure_text" else "clean"]
                arm_scores = stored["arms"][arm]
                assert arm_scores["diagnosis_exact"] == scores["accuracy"]
                assert abs(arm_scores["task2"]["macro_f1"] - scores["macro_f1"]) <= 0.00051
                if arm in stored["confusion"]:
                    matrix = stored["confusion"][arm]["matrix"]
                    assert [[matrix[a][b] for b in CLASSES] for a in CLASSES] == scores["confusion_matrix"]
            archived[sl][arm] = scores
            predictions[sl][arm] = preds
    return archived, predictions


def diagnosis_pipeline(model_name, columns):
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import MissingIndicator, SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier

    # The two nullable measures have the same eligibility. Retain one indicator.
    candidates = [i for i, col in enumerate(columns) if "surface_similarity" not in col]
    preprocess = ColumnTransformer([
        ("values", SimpleImputer(strategy="median", keep_empty_features=True), list(range(len(columns)))),
        ("missing", MissingIndicator(error_on_new=False), candidates),
    ], verbose_feature_names_out=False)
    steps = [("impute", preprocess)]
    if model_name.startswith("tree"):
        estimator = DecisionTreeClassifier(max_depth=int(model_name[-1]), class_weight="balanced", random_state=42)
    elif model_name == "logit":
        steps.append(("scale", StandardScaler()))
        estimator = LogisticRegression(class_weight="balanced", max_iter=2000, random_state=42)
    elif model_name == "forest":
        estimator = RandomForestClassifier(n_estimators=100, class_weight="balanced", random_state=42, n_jobs=1)
    else:
        raise ValueError(f"Unsupported classifier {model_name}")
    return Pipeline([*steps, ("model", estimator)])


def model_audit(rows, subsets, comparison):
    import sklearn
    from sklearn.model_selection import StratifiedKFold
    from sklearn.tree import export_text

    feature_sets = {
        "S1": ("L1 per-student", "L1", False), "S2": ("Official per-student", "official", False),
        "S3": ("Official + cohort error", "official", True), "S4": ("L1 + cohort error", "L1", True),
    }
    train = list(subsets["train940"])
    keys_by_slice = {"cv5_train940": train, **{s: list(subsets[s]) for s in EVALUATIONS[1:]}}
    targets = {s: np.asarray([rows[k]["diagnosis"] for k in keys]) for s, keys in keys_by_slice.items()}
    y = targets["cv5_train940"]
    stratified = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    folds = list(stratified.split(np.zeros(len(train)), y))
    fold_ids = np.zeros(len(train), dtype=int)
    for fold_id, (fit_idx, valid_idx) in enumerate(folds, 1):
        assert len(fit_idx) == 752 and len(valid_idx) == 188 and not fold_ids[valid_idx].any()
        fold_ids[valid_idx] = fold_id
    assert fold_ids.min() == 1 and fold_ids.max() == 5
    archived, archived_predictions = archived_diagnoses(rows, subsets, comparison)
    result = {
        "sklearn_version": sklearn.__version__, "random_state": 42, "class_order": list(CLASSES),
        "confusion_orientation": "rows = Gold, columns = prediction; recall and F1 use zero when denominator is zero",
        "score_definition": "Exact diagnosis. CV is pooled out-of-fold on train940. Held-out scores use a full train940 refit.",
        "estimator_settings": {
            "trees": "DecisionTreeClassifier, depths 3/4/5", "logit": "LogisticRegression, max_iter=2000, StandardScaler",
            "forest": "RandomForestClassifier, n_estimators=100, n_jobs=1",
            "shared": "class_weight=balanced, random_state=42, other sklearn defaults; within-fit median imputation; one indicator per distinct eligible measure as described in the report",
            "cv": "StratifiedKFold(n_splits=5, shuffle=True, random_state=42); same folds for all configurations",
        },
        "evaluation_keys": keys_by_slice, "true_labels": {s: v.tolist() for s, v in targets.items()},
        "train940_validation_fold_ids": fold_ids.tolist(), "feature_sets": {}, "models": {},
        "archived": archived, "archived_predictions": archived_predictions,
        "archived_sources": {
            "dev60_B0": "runs/dev60-gpt-5-mini-effort-low__judge-gemini-2.5-flash/predictions.jsonl",
            "dev30_clean28": "runs/comparison_dev30_B0_R1_R2__judge-gemini-3-flash-preview.json",
            "unavailable": "No train940 archive for B0/R1/R2, or complete R1/R2 dev60 archive.",
        },
    }
    for set_id, (description, kc, privileged) in feature_sets.items():
        columns = list(feature_columns(kc))
        assert "cur_question_error_rate" not in columns and len(set(columns)) == len(columns)
        if privileged:
            columns.append("cur_question_error_rate")
        result["feature_sets"][set_id] = {"description": description, "columns": columns}
        matrices = {s: np.asarray([[rows[k]["features"][c] for c in columns] for k in keys], dtype=float)
                    for s, keys in keys_by_slice.items()}
        interval = next(i for i, c in enumerate(columns) if c.endswith("related_last_correct_interval_days"))
        similarity = next(i for i, c in enumerate(columns) if "surface_similarity" in c)
        for data in matrices.values():
            assert np.array_equal(np.isnan(data[:, interval]), np.isnan(data[:, similarity]))
        x = matrices["cv5_train940"]
        models = result["models"][set_id] = {}
        for name in MODEL_NAMES:
            oof = np.full(len(train), "", dtype=y.dtype)
            fold_metrics = []
            for fold_no, (fit_idx, valid_idx) in enumerate(folds, 1):
                pipeline = diagnosis_pipeline(name, columns)
                pipeline.fit(x[fit_idx], y[fit_idx])
                oof[valid_idx] = pipeline.predict(x[valid_idx])
                fold_metrics.append({"fold": fold_no, **diagnosis_metrics(y[valid_idx], oof[valid_idx])})
            assert set(oof) <= set(CLASSES)
            pipeline = diagnosis_pipeline(name, columns).fit(x, y)
            preds = {"cv5_train940": oof.tolist()}
            preds.update({s: pipeline.predict(matrices[s]).tolist() for s in EVALUATIONS[1:]})
            scored = {s: diagnosis_metrics(targets[s], preds[s]) for s in EVALUATIONS}
            models[name] = {"scores": scored, "fold_metrics": fold_metrics, "predictions": preds}
            if name == "tree3" and set_id in ("S1", "S3"):
                feat_names = pipeline.named_steps["impute"].get_feature_names_out(columns).tolist()
                tree = pipeline.named_steps["model"]
                rules = export_text(tree, feature_names=feat_names, class_names=tree.classes_.tolist(), decimals=17)
                models[name]["tree_text"] = rules
                print(f"\n{set_id} {description}, depth 3, fit on 940\n{rules}", flush=True)
    result["global_rate_lifts"] = {
        pair: {
            name: {sl: result["models"][with_rate][name]["scores"][sl]["macro_f1"]
                   - result["models"][without_rate][name]["scores"][sl]["macro_f1"] for sl in EVALUATIONS}
            for name in MODEL_NAMES}
        for pair, with_rate, without_rate in (("S3-S2", "S3", "S2"), ("S4-S1", "S4", "S1"))
    }
    result["cv_selected_by_set"] = {
        set_id: max(models, key=lambda name: models[name]["scores"]["cv5_train940"]["macro_f1"])
        for set_id, models in result["models"].items()
    }
    return result


def model_markdown(result):
    out = ["## Diagnosis separability", "",
           "Each fold fits on 752 students and predicts the other 188. The pooled five-fold score counts everyone in train940 once. "
           "Each configuration refits on all 940 students and predicts the three held-out slices. All configurations use the "
           "same shuffled stratified folds and seed 42. Training students alone determine fitted parameters, imputation medians and scaling statistics. "
           "The privileged sets separately use all attempts, including held-out students, to compute the official cohort error rate.", "",
           "The trees use balanced class weights at depths 3, 4 and 5. The balanced logistic model uses standardized inputs and "
           "up to 2,000 iterations. The balanced random forest has 100 trees. All models median-impute within each fit and include "
           "a missingness indicator for the last-correct interval. Surface similarity shares its eligibility. Other estimator settings "
           f"use scikit-learn {result['sklearn_version']} defaults.", "",
           table(["Set", "Model inputs"], [[k, d["description"]] for k, d in result["feature_sets"].items()]), "",
           "B0 dev60 comes from the complete saved GPT-5-mini low-effort run with Gemini 2.5 Flash. Its diagnosis decisions agree "
           "with the 30-item Gemini 3 Flash regrade. Dev30 and clean28 use the saved comparison. R2 reused R1’s diagnoses. "
           "All comparisons score exact diagnosis labels. Macro-F1 averages the four class F1s equally. Class columns show recall / F1. "
           "Tables display six decimals. The JSON preserves unrounded scores, confusion counts, ordered predictions, validation folds "
           "and per-fold scores.", "",
           "### Strongest shortcut models by training-set cross-validation", "",
           "Within each feature set, choose the highest pooled training macro-F1 among the five prespecified models. "
           "The next columns evaluate that choice on untouched students. These are empirical results for the tested classifiers. "
           "Other functions of the same features could perform better.", "",
           table(["Set", "CV-selected model", "CV macro-F1", "dev60 correct", "dev60 macro-F1", "dev30 macro-F1", "clean28 macro-F1"],
                 ([s, MODEL_NAMES[name], f"{sc['cv5_train940']['macro_f1']:.6f}", f"{sc['dev60']['correct']}/60",
                   *[f"{sc[sl]['macro_f1']:.6f}" for sl in EVALUATIONS[1:]]]
                  for s, name in result["cv_selected_by_set"].items()
                  for sc in [result["models"][s][name]["scores"]])), ""]
    titles = {"cv5_train940": "Train940, five-fold out-of-fold", "dev60": "Frozen dev60",
              "dev30_pure_text": "Frozen dev30 pure text", "clean28": "Frozen clean28"}
    for sl in EVALUATIONS:
        values = []

        def add_row(label, score):
            if score is None:
                values.append([label, "unavailable", "—", "—", *(["—"] * len(CLASSES))])
                return
            per = score["per_class"]
            values.append([label, f"{score['correct']}/{score['n']}", f"{score['accuracy']:.6f}", f"{score['macro_f1']:.6f}",
                           *[f"{per[c]['recall']:.6f} / {per[c]['f1']:.6f}" for c in CLASSES]])

        for arm, score in result["archived"][sl].items():
            add_row(arm, score)
        for set_id, models in result["models"].items():
            for name, model in models.items():
                add_row(f"{set_id} {MODEL_NAMES[name]}", model["scores"][sl])
        out.extend([f"### {titles[sl]}", "",
                    table(["Classifier", "Correct / N", "Accuracy", "Macro-F1", *CLASSES], values), ""])
    out.extend(["### Change in macro-F1 from adding the cohort error rate", "",
                "Each cell subtracts the same estimator’s score without the cohort rate from its score with that rate. "
                "Both configurations use identical rows, labels and KC matching.", ""])
    lift_rows = [[pair + " " + MODEL_NAMES[name], *[f"{lifts[s]:+.6f}" for s in EVALUATIONS]]
                 for pair, models in result["global_rate_lifts"].items() for name, lifts in models.items()]
    out.extend([table(["Pair and model", "CV train940", "dev60", "dev30 pure text", "clean28"], lift_rows), "",
                "### Depth-3 decision rules", "",
                "The following are the full scikit-learn exports from the 940-row fits, including every leaf and "
                "17 decimal places on each split threshold.", ""])
    for set_id in ("S1", "S3"):
        out.extend([f"**{set_id} · {result['feature_sets'][set_id]['description']}**", "", "```text",
                    result["models"][set_id]["tree3"]["tree_text"].rstrip(), "```", ""])
    return "\n".join(out)

ANCHOR_PATTERN = re.compile(r"\[(\d+)\]")
ANCHOR_STRATA = ("only_correct", "only_wrong", "mixed", "none_or_invalid")
ANCHOR_KC_BINS = ("exact_leaf", "other_shared_segment", "different")
ANCHOR_SCORE_DIMS = ("history_score", "strategy_score", "coherence_score", "comprehension_score")


def _anchor_taxonomy(bank):
    """Keep path terminals as well as the official flattened, root-excluded segments."""
    taxonomy = {}
    for qid, info in bank.items():
        paths = [path.split("----") for path in info["concepts"]]
        leaves = {path[-1].strip() for path in paths if len(path) > 1} - {""}
        segments = {part.strip() for path in paths for part in path[1:]} - {""}
        taxonomy[str(qid)] = {
            "official": (leaves, segments),
            "L1": ({normalize(s) for s in leaves} - {""}, {normalize(s) for s in segments} - {""}),
        }
    return taxonomy


def _anchor_record(row, content, taxonomy):
    history, now = row["sequence"][:-1], row["sequence"][-1]
    current = row["current_qid"]
    date = datetime.fromisoformat(now["timestamp"])
    attempts = defaultdict(list)
    for index, turn in enumerate(history):
        attempts[str(turn["question"])].append((index, turn))
    raw = ANCHOR_PATTERN.findall(content)
    citations = Counter(raw)
    invalid = {qid: n for qid, n in citations.items() if qid != current and qid not in attempts}
    anchors = []
    for qid, mentions in citations.items():
        if qid == current or qid not in attempts:
            continue
        index, turn = attempts[qid][-1]
        elapsed = (date - datetime.fromisoformat(turn["timestamp"])).total_seconds()
        assert elapsed >= 0
        bins = {}
        for rule in ("official", "L1"):
            leaves, segments = taxonomy[current][rule]
            h_leaves, h_segments = taxonomy[qid][rule]
            if leaves & h_leaves:
                bins[rule] = "exact_leaf"
            elif segments & h_segments:
                bins[rule] = "other_shared_segment"
            else:
                bins[rule] = "different"
        anchors.append({"qid": qid, "mentions": mentions, "correct": bool(turn["response"]),
                        "prior_attempt_count": len(attempts[qid]),
                        "prior_outcomes_disagree": len({t["response"] for _, t in attempts[qid]}) > 1,
                        "turns_ago": len(history) - index, "elapsed_whole_days": int(elapsed // 86400),
                        "kc": bins})
    outcomes = {a["correct"] for a in anchors}
    if len(outcomes) == 2:
        stratum = "mixed"
    elif outcomes:
        stratum = "only_correct" if True in outcomes else "only_wrong"
    else:
        stratum = "none_or_invalid"
    pools = {rel: {"available": 0, "available_correct": 0, "selected": 0, "selected_correct": 0}
             for rel in ("related", "different")}
    current_segments = taxonomy[current]["official"][1]
    for qid, visits in attempts.items():
        if qid == current:
            continue
        rel = "related" if current_segments & taxonomy[qid]["official"][1] else "different"
        pool = pools[rel]
        pool["available"] += 1
        pool["available_correct"] += int(visits[-1][1]["response"])
    for anchor in anchors:
        rel = "different" if anchor["kc"]["official"] == "different" else "related"
        pools[rel]["selected"] += 1
        pools[rel]["selected_correct"] += int(anchor["correct"])
    for pool in pools.values():
        assert pool["selected_correct"] <= pool["available_correct"]
        assert pool["selected"] - pool["selected_correct"] <= pool["available"] - pool["available_correct"]
    official_tags = taxonomy[current]["official"][1]
    last_correct = next((str(t["question"]) for t in reversed(history)
                         if t["response"] == 1 and official_tags & taxonomy[str(t["question"])]["official"][1]), None)
    return {"uid": row["uid"], "diagnosis": row["diagnosis"], "stratum": stratum, "chars": len(content),
            "official_last_correct_qid": last_correct, "official_last_correct_eligible": last_correct not in (None, current),
            "cites_official_last_correct": any(a["qid"] == last_correct for a in anchors),
            "raw_brackets": len(raw), "current_mentions": citations[current], "invalid": invalid,
            "valid": anchors, "official_candidate_pools": pools}


def _anchor_rate(n, denominator):
    return {"n": int(n), "denominator": int(denominator), "pct": 100 * n / denominator if denominator else None}


def _anchor_median(values):
    return float(np.median(values)) if values else None


def _anchor_opportunities(records, relations):
    """Condition on each student's number of selected distinct QIDs within each official KC pool."""
    draws = correct = candidate_qids = contributing_pools = contributing_responses = empty_pools = 0
    expected = 0.0
    for record in records:
        contributed = False
        for rel in relations:
            pool = record["official_candidate_pools"][rel]
            n, available = pool["selected"], pool["available"]
            empty_pools += int(available == 0)
            if n == 0:
                continue
            assert 0 < n <= available
            draws += n
            correct += pool["selected_correct"]
            expected += n * pool["available_correct"] / available
            candidate_qids += available
            contributing_pools += 1
            contributed = True
        contributing_responses += int(contributed)
    return {
        "anchor_denominator": draws, "observed_correct": correct, "observed_wrong": draws - correct,
        "expected_correct": expected, "expected_wrong": draws - expected,
        "observed_correct_pct": 100 * correct / draws if draws else None,
        "expected_correct_pct": 100 * expected / draws if draws else None,
        "difference_percentage_points": 100 * (correct - expected) / draws if draws else None,
        "contributing_responses": contributing_responses, "contributing_student_kc_pools": contributing_pools,
        "available_distinct_qids_across_contributing_pools": candidate_qids,
        "empty_pools_across_all_responses": empty_pools,
    }


def _anchor_summary(records):
    total = len(records)
    strata = Counter(r["stratum"] for r in records)
    valid = [a for r in records for a in r["valid"]]

    def citation_summary(anchors):
        n = len(anchors)
        correct = sum(a["correct"] for a in anchors)
        return {
            "n": n, "correct": _anchor_rate(correct, n), "wrong": _anchor_rate(n - correct, n),
            "turns_ago_median": _anchor_median([a["turns_ago"] for a in anchors]),
            "days_ago_median": _anchor_median([a["elapsed_whole_days"] for a in anchors]),
            "kc": {rule: {name: _anchor_rate(sum(a["kc"][rule] == name for a in anchors), n)
                          for name in ANCHOR_KC_BINS} for rule in ("official", "L1")},
            "repeated_prior_attempts": sum(a["prior_attempt_count"] > 1 for a in anchors),
            "conflicting_prior_outcomes": sum(a["prior_outcomes_disagree"] for a in anchors),
        }

    covered = total - strata["none_or_invalid"]
    distinct = citation_summary(valid)
    mentions = citation_summary([a for a in valid for _ in range(a["mentions"])])
    raw = sum(r["raw_brackets"] for r in records)
    excluded = sum(r["current_mentions"] for r in records)
    invalid = sum(sum(r["invalid"].values()) for r in records)
    assert raw == excluded + invalid + mentions["n"]
    return {
        "responses": total, "with_valid": _anchor_rate(covered, total),
        "outcome_strata_all_responses": {s: _anchor_rate(strata[s], total) for s in ANCHOR_STRATA},
        "outcome_strata_citing_responses": {s: _anchor_rate(strata[s], covered) for s in ANCHOR_STRATA[:-1]},
        "responses_with_any_bracket": sum(r["raw_brackets"] > 0 for r in records),
        "raw_bracket_occurrences": raw, "excluded_current_occurrences": excluded,
        "invalid_occurrences": invalid, "responses_with_invalid": sum(bool(r["invalid"]) for r in records),
        "chars_median": _anchor_median([r["chars"] for r in records]),
        "distinct_response_qids": distinct, "literal_valid_occurrences": mentions,
        "cites_official_last_correct_among_eligible": _anchor_rate(
            sum(r["cites_official_last_correct"] for r in records), sum(r["official_last_correct_eligible"] for r in records)),
        "availability_comparison": {k: _anchor_opportunities(records, rels) for k, rels in
                                    (("both", ("related", "different")), ("related", ("related",)),
                                     ("different", ("different",)))},
    }


def anchor_audit(rows, subsets, bank, comparison, preds, grades):
    taxonomy = _anchor_taxonomy(bank)
    dev = subsets["dev30_pure_text"]
    assert set(preds) == set(grades) == set(dev)
    gold = {k: _anchor_record(r, r["gold"]["content"], taxonomy) for k, r in rows.items()}
    r2 = {k: _anchor_record(rows[k], preds[k]["content"], taxonomy) for k in dev}
    paired = {item["_key"]: item["arms"]["R2"] for item in comparison["items"]}
    assert set(paired) == set(dev)
    for k in dev:
        assert sorted(a["qid"] for a in gold[k]["valid"]) == paired[k]["gold_prior_qids"]
        assert sorted(a["qid"] for a in r2[k]["valid"]) == paired[k]["prior_qids_cited"]
        assert sorted(r2[k]["invalid"]) == paired[k]["hallucinated_qids"]
        scores = dict(grades[k]["content_scores"])
        scores["T-Avg"] = sum(scores[d] for d in ANCHOR_SCORE_DIMS) / 4
        assert all(scores[d] == paired[k][d] for d in (*ANCHOR_SCORE_DIMS, "overall_score", "T-Avg"))
        r2[k]["scores"] = scores
    score_names = list(r2[dev[0]]["scores"])
    strata = {}
    for name in ANCHOR_STRATA:
        group = [r for r in r2.values() if r["stratum"] == name]
        strata[name] = {"n": len(group), "mean": {d: sum(r["scores"][d] for r in group) / len(group)
                                                  if group else None for d in score_names}}
    return {
        "pattern": ANCHOR_PATTERN.pattern, "fields": "Gold content and R2 prediction content only",
        "unit": "The primary unit is a distinct QID within each response, following run_rivals_dev30.citation_metrics. "
                "Occurrence-weighted results retain every bracket mention.",
        "history_resolution": "Latest sequence position for each cited QID across 199 prior turns. "
                              "Exclude current QID, including if previously attempted. 1 turn ago = immediately preceding. "
                              "Days are floored 24-hour elapsed intervals. Length is Python len(content), including whitespace.",
        "kc_rule": "Exact leaf = any shared terminal tag from the bank paths. Other shared segment = "
                   "at least one shared root-excluded segment with no shared leaf. Different = no such overlap. "
                   "Run once on stripped raw segments and once with L1 applied separately to each nonempty tag.",
        "availability_rule": "For each student, split distinct prior noncurrent QIDs into two pools by any official "
                             "segment overlap with the current question. Use the latest student outcome for each QID. "
                             "Within each pool with k distinct cited QIDs, uniform sampling of k QIDs without replacement "
                             "gives expected correct count k × available correct / available. Sum expected counts and "
                             "observed counts across the same pools and divide both by the same sum of k. Pools with "
                             "zero selections contribute zero to both counts. Empty pools have zero selections. "
                             "A group with no eligible selections has undefined percentages.",
        "scores_definition": "Saved per-item judge dimensions on 1–5 scale. T-Avg is the arithmetic mean of history, "
                             "strategy, coherence and comprehension. The saved overall_score is separate.",
        "gold_all": _anchor_summary(list(gold.values())),
        "gold_by_class": {c: _anchor_summary([r for r in gold.values() if r["diagnosis"] == c]) for c in CLASSES},
        "gold_dev30_pure_text": _anchor_summary([gold[k] for k in dev]),
        "r2_dev30_pure_text": _anchor_summary(list(r2.values())), "r2_score_strata": strata,
        "gold_episodes": gold, "r2_episodes": r2,
    }


def anchor_markdown(result):
    def fmt(v):
        return "—" if v is None else f"{v:.6f}".rstrip("0").rstrip(".")

    def rate(m):
        return f"{m['n']} ({m['pct']:.2f}%)" if m["denominator"] else "0 (—)"

    groups = [("Gold 1,000", result["gold_all"]), *result["gold_by_class"].items(),
              ("Gold dev30", result["gold_dev30_pure_text"]), ("R2 dev30", result["r2_dev30_pure_text"])]
    lines = ["## Teaching citations and positive transfer", "",
             "The released Gold teaching and saved R2 teaching both use bracketed numeric IDs, such as `[1366]` "
             "and `[3812]`. The parser matches `" + result["pattern"] + "` in the teaching text. "
             "Bare numbers, memory answers, rationales and R2’s separate anchor selection field do not count. "
             "Each eligible QID must occur in the same student's preceding 199 turns.", "",
             result["unit"] + " " + result["history_resolution"], "",
             "### Response coverage and length", "",
             "Percentages in this table use all responses in each row. A mixed response cites at least one "
             "correct and one wrong prior item. None/invalid includes responses with only the current QID.", "",
             table(["Group", "N", "≥1 valid", "Only correct", "Only wrong", "Mixed", "None/invalid", "Median characters"],
                   [[name, v["responses"], rate(v["with_valid"]),
                     *[rate(v["outcome_strata_all_responses"][s]) for s in ANCHOR_STRATA], fmt(v["chars_median"])]
                    for name, v in groups]), "",
             "### Outcomes of cited prior items", "",
             table(["Group", "Distinct valid", "Correct", "Wrong", "Valid mentions", "Correct mentions", "Wrong mentions",
                    "Current mentions excluded", "Invalid mentions"],
                   [[name, v["distinct_response_qids"]["n"], rate(v["distinct_response_qids"]["correct"]),
                     rate(v["distinct_response_qids"]["wrong"]), v["literal_valid_occurrences"]["n"],
                     rate(v["literal_valid_occurrences"]["correct"]), rate(v["literal_valid_occurrences"]["wrong"]),
                     v["excluded_current_occurrences"], v["invalid_occurrences"]] for name, v in groups]), ""]
    all_gold = result["gold_all"]
    distinct = all_gold["distinct_response_qids"]
    last_correct = all_gold["cites_official_last_correct_among_eligible"]
    availability_rows = []
    for name, v in groups:
        rels = ("both", "related", "different") if name in ("Gold dev30", "R2 dev30") else ("both",)
        for rel in rels:
            a = v["availability_comparison"][rel]
            availability_rows.append([name, rel, a["contributing_responses"], a["anchor_denominator"],
                                      a["observed_correct"], fmt(a["expected_correct"]), fmt(a["observed_correct_pct"]),
                                      fmt(a["expected_correct_pct"]), fmt(a["difference_percentage_points"])])
    lines += [f"Gold contains {all_gold['raw_bracket_occurrences']:,} bracket mentions across "
              f"{all_gold['responses_with_any_bracket']} responses. Of {distinct['n']} distinct valid anchors, "
              f"{distinct['repeated_prior_attempts']} have multiple prior attempts and "
              f"{distinct['conflicting_prior_outcomes']} have both prior outcomes. "
              "A citation identifies a question without necessarily identifying its attempt.", "",
              f"The released draft and optimization prompts display the officially related history and explicitly surface the most recent correct related problem. "
              f"Among {last_correct['denominator']} Gold responses with an eligible noncurrent QID in that field, {last_correct['n']} "
              f"({last_correct['pct']:.2f}%) cite it. This matches question identities even if a question was attempted more than once. "
              "The prompts also ask for a reference to past behavior. This construction helps explain why Gold anchors concentrate within the official KC match. "
              "[Annotation prompts](../../third_party/LongTutor/scripts/gpt_memory_diagnose.py)", "",
              "### Correctness relative to available prior items", "", result["availability_rule"], "",
              table(["Group", "Official KC pool", "Citing responses", "Selected QIDs", "Observed correct",
                     "Expected correct", "Observed %", "Expected %", "Difference (pp)"], availability_rows), "",
              "The combined comparison holds each response’s citation count and its mix of related and different-KC "
              "anchors fixed. A positive difference means its selected anchors were more often correct than uniform "
              "selection from the corresponding histories would predict. This descriptive comparison does not control "
              "for recency, question content or instructional suitability.", "",
              "### Recency and KC relationship of valid anchors", "", result["kc_rule"], "",
              table(["Group", "Unit", "Turns ago, median", "Days ago, median", "Official exact leaf", "Official sibling/parent",
                     "Official different", "L1 exact leaf", "L1 sibling/parent", "L1 different"],
                    [[name, label, fmt(v[key]["turns_ago_median"]), fmt(v[key]["days_ago_median"]),
                      *[rate(v[key]["kc"][rule][b]) for rule in ("official", "L1") for b in ANCHOR_KC_BINS]]
                     for name, v in groups for key, label in (("distinct_response_qids", "Distinct QIDs"), ("literal_valid_occurrences", "Mentions"))]), "",
              "### R2 judge scores by outcome of the cited prior item", "", result["scores_definition"], "",
              table(["Response stratum", "N", "History", "Strategy", "Coherence", "Comprehension", "Judge overall", "T-Avg"],
                    [[s.replace("_", " "), v["n"], *[fmt(v["mean"][d]) for d in
                        (*ANCHOR_SCORE_DIMS, "overall_score", "T-Avg")]] for s, v in result["r2_score_strata"].items()]), "",
              "Each judge mean gives equal weight to each response. The archive provides the five rubric fields above. T-Avg reproduces its four-dimension teaching average. "
              "The score differences describe these frozen items. "
              "Anchor correctness was not randomized, and topic, diagnosis and the rest of the teaching response can differ "
              "between the groups."]
    return "\n".join(lines)

def rationale_patterns():
    """Row-level, overlapping lexical screens of final reason only."""
    fields = ("related_concept_acc", "related_concept_count", "recent_acc", "cur_question_error_rate",
              "related_last_correct_interval_days", "overall_acc")
    patterns = {f"field_{f}": rf"(?<![A-Za-z0-9_]){f}(?![A-Za-z0-9_])" for f in fields}
    patterns.update({
        "literal_全局错误率": r"全局错误率", "literal_全网错误率": r"全网错误率",
        "accuracy_words": r"正确率|准确率|命中率|accuracy",
        "error_rate_words": r"错误率|出错率|错题率|error[_\s-]*rate",
        "cohort_error_words": r"(?:全局|全网|全站|全球|全员|全平台|全体)(?:的|学生|用户|平均|高|低){0,3}(?:错误率|出错率)|cur_question_error_rate",
        "practice_count_words": r"(?:练习|尝试|作答|答题|训练|做题)(?:总)?次数|related_concept_count",
        "numbered_attempts": r"(?:共|累计|练习|尝试|作答|训练|历史|总计|一共)\s*(?:了|过|有|为)?\s*\d+\s*(?:次|道|题)|\d+\s*次(?:练习|尝试|作答|训练)",
        "accuracy_with_number": r"(?:正确率|准确率|related_concept_acc|recent_acc|overall_acc)[^\d。！？；\n]{0,14}\d+(?:\.\d+)?\s*[%％]?",
        "error_rate_with_number": r"(?:错误率|出错率|错题率|error[_\s-]*rate)[^\d。！？；\n]{0,14}\d+(?:\.\d+)?\s*[%％]?",
        "Cold Start": r"cold\s*start", "冷启动": r"冷启动", "练习次数为0": r"练习次数为\s*[0零](?!\d)",
        "第一次接触": r"第一次接触", "首次接触": r"首次接触", "未练习": r"未练习",
        "zero_practice_count": r"(?:练习|作答|尝试|训练|答题)(?:总)?次数\s*(?:为|是|等于|[:：=])?\s*[0零](?!\d)",
        "numeric_days": r"\d+\s*天", "天前": r"天前", "elapsed_numeric_days": r"已过去(?:了)?\s*\d+\s*天",
        "超过_any_context": r"超过", "literal_greater_than_4_days": r"[>＞]\s*4\s*天",
        "explicit_four_day_cutoff": r"(?:[><≥≤＞＜]=?|超过|远超|超出|大于|小于|低于|少于|不足|长于|短于)\s*了?\s*(?:4|四)\s*天|(?<!\d)(?:4|四)\s*天[的以内外长短间隔遗忘记忆]{0,6}(?:阈值|临界)|(?:阈值|临界值)[（(：:\s]*(?:4|四)\s*天",
        "explicit_accuracy_cutoff": r"(?:[><≥≤＞＜]=?|超过|高于|低于|小于|大于|不足)\s*(?:50\s*[%％]|80\s*[%％]|0\.[58](?!\d))|(?:50|80)\s*[%％](?:的)?阈值",
        "rule_language": r"决策矩阵|判定矩阵|决策规则|诊断规则|阈值|临界值|decision\s+matrix|threshold",
    })
    def union(keys):
        return "|".join(f"(?:{patterns[k]})" for k in keys)
    patterns["any_named_feature"] = union([f"field_{f}" for f in fields])
    patterns["any_requested_cold_phrase"] = union(
        ["Cold Start", "冷启动", "练习次数为0", "第一次接触", "首次接触", "未练习"])
    patterns["any_documented_cutoff"] = union(["explicit_four_day_cutoff", "explicit_accuracy_cutoff"])
    return patterns


def threshold_evidence(rows, subsets):
    result = {}
    for selection, keys in (("gold1000", list(rows)), ("dev60", subsets["dev60"])):
        block = result[selection] = {}
        for mapping in ("official", "L1"):
            by_rule = {}
            for code in ("RF", "CG"):
                selected, true = [], []
                for k in keys:
                    r = rows[k]
                    f = r["features"]
                    acc = f[f"{mapping}_related_concept_acc"]
                    days = f[f"{mapping}_related_last_correct_interval_days"]
                    if code == "RF":
                        trigger = acc > 0.80 and days is not None and days > 4
                    else:
                        trigger = acc < 0.50 or f[f"{mapping}_related_concept_count"] == 0
                    if trigger:
                        selected.append(k)
                    if r["diagnosis"] == code:
                        true.append(k)
                hits = len(set(selected) & set(true))
                by_rule[code] = {"triggered": len(selected), "gold_class": len(true), "true_positive": hits,
                                 "precision": hits / len(selected) if selected else None, "recall": hits / len(true),
                                 "triggered_gold_labels": dict(Counter(rows[k]["diagnosis"] for k in selected))}
            block[mapping] = by_rule
    return result


def rationale_audit(rows, subsets):
    pops = Counter(r["diagnosis"] for r in rows.values())
    results, hits = {}, defaultdict(list)
    for name, expression in rationale_patterns().items():
        rx = re.compile(expression, re.IGNORECASE)
        classes = {c: {"n": pops[c], "rows": 0, "occurrences": 0, "example": None} for c in CLASSES}
        for key, r in rows.items():
            reason = r["gold"]["reason"]
            matches = list(rx.finditer(reason))
            if matches:
                b = classes[r["diagnosis"]]
                b["rows"] += 1
                b["occurrences"] += len(matches)
                hits[key].append(name)
                if b["example"] is None:
                    m = matches[0]
                    b["example"] = {"uid": r["uid"], "match": m.group(), "start": m.start(), "end": m.end(),
                                    "excerpt": reason[max(0, m.start()-22):m.end()+22]}
        for b in classes.values():
            b["percent"] = 100 * b["rows"] / b["n"]
        results[name] = {"regex": expression, "by_class": classes, "rows_total": sum(b["rows"] for b in classes.values())}
    return {"scope": "Final Gold reason, Python re.IGNORECASE, Unicode, no normalization or draft. "
                     "Count one row per expression even when there are multiple hits. Patterns overlap.",
            "patterns": results, "row_hits": {k: hits[k] for k in rows},
            "published_rule_checks": threshold_evidence(rows, subsets)}


def rationale_markdown(result):
    pats = result["patterns"]
    blocks = ["## Explicit rules in Gold rationales",
              "Each cell counts final Gold reasons containing the expression at least once and gives the percentage of that diagnosis. "
              "Patterns can overlap. A mention can describe, question or reject a condition. In particular, 未练习 can describe a gap after prior success. "
              "Numeric proximity records lexical evidence and can also catch a nearby number with a different referent. The JSON includes occurrence counts, row memberships and matched excerpts.",
              table(["Pattern", "Matching rows / 1,000", *CLASSES], (
                  [name, entry["rows_total"], *[f"{v['rows']}/{v['n']} ({v['percent']:.2f}%)"
                    for v in (entry["by_class"][c] for c in CLASSES)]] for name, entry in pats.items())),
              "### Rationale search expressions",
              "Expressions use Python Unicode case-insensitive search on the original text. The three unions at the end combine the named component expressions.",
              "```text\n" + "\n".join(f"{name}    {p['regex']}" for name, p in pats.items()) + "\n```",
              "### Examples of matched text",
              table(["Screen", "Class", "UID", "Match", "Excerpt from the final reason"], (
                  [name, c, e["uid"], e["match"], e["excerpt"]]
                  for name, c in [("explicit_four_day_cutoff", "RF"), ("冷启动", "CG"), ("field_recent_acc", "PE"),
                                  ("field_related_concept_acc", "TD"), ("cohort_error_words", "PE")]
                  if (e := pats[name]["by_class"][c]["example"]) is not None)),
              "### Concordance with the annotation decision matrix",
              "The released annotation prompt specifies RF when prior accuracy exceeds 80% and the interval exceeds four days, and CG when prior accuracy is below 50% or the KC is new. "
              "We apply these strict inequalities to the rounded related accuracy and integer interval, taking zero prior related attempts as a new KC. "
              "The two predicates are disjoint. The table shows agreement without fitting a classifier. PE and TD additionally depend on question attributes in the prompt. "
              "[LongTutor annotation decision matrix](../../third_party/LongTutor/scripts/gpt_memory_diagnose.py)",
              table(["Sample", "KC", "Predicate", "Triggered", "Gold in class", "True positives", "Precision", "Recall"],
                    ([sl, mapping, code, d["triggered"], d["gold_class"], d["true_positive"], f"{d['precision']:.4f}", f"{d['recall']:.4f}"]
                     for sl, mappings in result["published_rule_checks"].items() for mapping, rules in mappings.items()
                     for code, d in rules.items()))]
    return "\n\n".join(blocks)

def archived_teaching(comparison, subsets):
    dimensions = (*ANCHOR_SCORE_DIMS, "overall_score", "T-Avg")
    items = {r["_key"]: r for r in comparison["items"]}
    result = {}
    for sl, block in (("dev30_pure_text", "all"), ("clean28", "clean")):
        keys = subsets[sl]
        arms = result[sl] = {}
        for arm in ("B0", "R1", "R2"):
            aggregate = {d: sum(items[k]["arms"][arm][d] for k in keys) / len(keys) for d in dimensions}
            archived = comparison["subsets"][block]["arms"][arm]["task3"]
            for d, v in aggregate.items():
                stored = archived["paper_four_dimension_mean" if d == "T-Avg" else d]
                assert np.isclose(stored, v)
            arms[arm] = {"n": len(keys), **aggregate}
    return result


def summary_markdown(report):
    model, anc = report["models"], report["anchors"]
    rf = report["rationales"]["published_rule_checks"]["gold1000"]["official"]["RF"]
    cg = report["rationales"]["published_rule_checks"]["gold1000"]["official"]["CG"]
    days = report["rationales"]["patterns"]["numeric_days"]["by_class"]["RF"]
    cut = report["rationales"]["patterns"]["explicit_four_day_cutoff"]["by_class"]["RF"]
    forest = model["models"]["S1"]["forest"]["scores"]
    held = forest["dev60"]
    tree = {s: model["models"][s]["tree3"]["scores"]["dev60"] for s in ("S1", "S2", "S3")}
    b0 = model["archived"]["dev60"]["B0"]
    forest_lift = model["global_rate_lifts"]["S3-S2"]["forest"]
    d5 = model["models"]["S3"]["tree5"]["scores"]
    opportunity = anc["gold_all"]["availability_comparison"]["both"]
    score = anc["r2_score_strata"]
    def pair(name):
        return " / ".join(f"{score[s]['mean'][name]:.2f}" for s in ("only_correct", "only_wrong"))
    return "\n\n".join([
        "# LongTutor Gold diagnosis and teaching-anchor audit",
        f"**Gold labels closely follow two published rules.** All {rf['triggered']} students meeting the official high-accuracy, long-gap predicate received RF. "
        f"This covers {rf['true_positive']}/{rf['gold_class']} RF labels. The low-accuracy or cold-start predicate identified CG in "
        f"{cg['true_positive']}/{cg['triggered']} cases and covered {cg['true_positive']}/{cg['gold_class']} CG labels. "
        f"All {days['rows']} RF reasons give a duration in days. The explicit four-day cutoff pattern matched {cut['rows']} of them.",
        f"**Four-way separation is partial.** On the balanced 60-student holdout, the L1 student-only forest scored "
        f"{held['correct']}/{held['n']} with macro-F1 {held['macro_f1']:.3f}, compared with {forest['cv5_train940']['macro_f1']:.3f} on pooled train-set cross-validation. "
        f"Its dev60 recall was RF {held['per_class']['RF']['recall']:.2f}, CG {held['per_class']['CG']['recall']:.2f}, "
        f"PE {held['per_class']['PE']['recall']:.2f} and TD {held['per_class']['TD']['recall']:.2f}. "
        f"The forest classified {held['confusion_matrix'][3][2]} of the 15 TD cases as PE. These scores measure how well tabular features reproduce released labels. They leave the student’s underlying cause of error unverified.",
        f"**The global error rate adds little to the shallow tree.** Both depth-3 exports split first at 4.5 days, equivalent to five or more whole days on the upper branch. "
        f"On dev60 the L1 student-only tree scored {tree['S1']['correct']}/60, and the official tree scored {tree['S2']['correct']}/60 both with and without the cohort rate "
        f"(macro-F1 {tree['S3']['macro_f1']:.3f}). Archived B0 scored {b0['correct']}/60 (macro-F1 {b0['macro_f1']:.3f}). "
        f"The cohort rate changed official random-forest macro-F1 by {forest_lift['cv5_train940']:+.3f} in cross-validation and {forest_lift['dev60']:+.3f} on dev60. "
        f"The depth-5 privileged official tree reached {d5['dev60']['correct']}/60 on dev60, with pooled training macro-F1 {d5['cv5_train940']['macro_f1']:.3f}.",
        f"**Gold favors successful prior items.** {anc['gold_all']['with_valid']['n']}/1,000 responses cite a verified prior question. "
        f"Of {opportunity['anchor_denominator']} distinct response–QID pairs, {opportunity['observed_correct']} "
        f"({opportunity['observed_correct_pct']:.2f}%) were previously correct. Uniform draws from the same students’ histories, holding the official KC mix fixed, give "
        f"{opportunity['expected_correct_pct']:.2f}% in expectation. On dev30, R2’s mean history scores were {pair('history_score')} "
        f"for responses citing only correct / only wrong items (n={score['only_correct']['n']} / {score['only_wrong']['n']}). "
        "These are associations with judged teaching quality. The records provide no measure of subsequent learning.",
    ])


def render_report(report):
    checks = report["verification"]
    held_overlap = checks["dev60_current_questions_seen_in_train"]
    baseline_rows = [[sl, arm, v["n"], *[f"{v[d]:.4f}" for d in ("history_score", "strategy_score", "overall_score", "T-Avg")]]
                     for sl, arms in report["archived_teaching"].items() for arm, v in arms.items()]
    blocks = [
        summary_markdown(report), "## Population and split",
        "RF = Recall Failure, CG = Conceptual Gap, PE = Procedural Error, and TD = Transfer Deficit. "
        "The final XES Gold answers come from `human_an_updated.jsonl`. Every row joins to one student’s 199 earlier attempts and current incorrect question by its reconstructed LongTutor key.",
        table(["Population", "N", *CLASSES], [[sl, sum(d.values()), *[d[c] for c in CLASSES]] for sl, d in
              [("All Gold", checks["gold_class_counts"]), *checks["class_counts_by_subset"].items()]]),
        f"Train940 is the complement of the frozen dev60 manifest. The two sets have {checks['train_dev60_overlap']} shared rows and "
        f"{checks['train_dev60_uid_overlap']} shared students. On {held_overlap['rows']}/60 held-out rows the current QID also appears as a current question in train940. "
        "This holdout measures generalization to other students, with some familiar questions. Student IDs, QIDs, final diagnoses, rationales, teaching text and judge outputs are excluded from model inputs.",
        "The pure-text subset filters frozen current questions using the saved image-marker definition. Clean28 also removes any episode where L1 matching or the reviewed L2 extension adds a prior attempt to the official count. "
        f"The excluded UIDs are {', '.join(checks['clean28_excluded_uids'])}. Dev60 balances the four classes, while the 940-row complement retains their uneven frequencies. "
        "Comparisons across these nested slices share observations.",
        model_markdown(report["models"]),
        rationale_markdown(report["rationales"]),
        anchor_markdown(report["anchors"]),
        "### Archived teaching baselines",
        "Each mean uses the same Gemini 3 Flash Preview judge and the matching saved responses on the specified slice. "
        "The stored overall score and four-dimension teaching average are reported separately.",
        table(["Slice", "Arm", "N", "History", "Strategy", "Judge overall", "T-Avg"], baseline_rows),
        feature_markdown(report["feature_distributions"]),
        "## Reproduction and verification",
        "From the workspace root run",
        "```sh\naudit/longtutor/.venv/bin/python -B audit/longtutor/scripts/audit_diagnosis_separability.py\n```",
        f"The audit executed locally in Python {report['runtime']['python']} with NumPy {report['runtime']['numpy']} and scikit-learn "
        f"{report['models']['sklearn_version']}. Paid API calls and spend were both zero. Archived tutor and judge outputs are inputs. "
        "The JSON contains the fitted-model evaluations, full fold membership, predictions, per-row features, anchor evidence, literal search patterns and hashes of the input files.",
        "The run checked the 1,000 current keys and official history statistics, all 1,000 previously audited L1 counts, and every frozen dev60 history, feature, test label and manifest hash. "
        "It also checked file content and metadata fingerprints for the release, saved runs and frozen artifacts before and after analysis.",
        table(["Protected tree", "Regular files", "Content and metadata check"],
              [[k, d["regular_files"], "Matched"] for k, d in checks["protected_directories"].items()]),
    ]
    return "\n\n".join(blocks) + "\n"


def main():
    before = protected_inventory()
    inputs = [Path(__file__).resolve(), DATA / "human_an_updated.jsonl", DATA / "questions.jsonl", DATA / "sequences_long.jsonl",
              RELEASE / "scripts/compute_history_stats.py", RELEASE / "scripts/gpt_memory_diagnose.py",
              AUDIT / "scripts/audit_data.py", AUDIT / "scripts/audit_gold_kc_mismatch.py", AUDIT / "scripts/run_rivals_dev30.py",
              AUDIT / "scripts/baseline_summary.py", AUDIT / "kc_mismatch_and_triage.json", COMPARISON,
              R2_DIR / "predictions.jsonl", R2_DIR / "grades.jsonl", R2_DIR / "protocol.json",
              RUNS / "dev60-gpt-5-mini-effort-low__judge-gemini-2.5-flash/predictions.jsonl",
              *(FROZEN / f"dev60.{suffix}.jsonl" for suffix in ("features", "tests", "manifest"))]
    hashes = {str(p.relative_to(ROOT)): file_hash(p) for p in inputs}
    protocol = json.loads((R2_DIR / "protocol.json").read_bytes())
    assert all(file_hash(FROZEN / name) == expected for name, expected in protocol["inputs_sha256"].items())
    assert set(protocol["inputs_sha256"]) == {p.name for p in inputs if p.parent == FROZEN}
    comparison = json.loads(COMPARISON.read_bytes())
    assert comparison["judge"] == protocol["judge"] == "gemini-3-flash-preview"
    def keyed(path):
        records = jsonl(path)
        out = {r["_key"]: r for r in records}
        assert len(out) == len(records) == 30
        return out
    preds = keyed(R2_DIR / "predictions.jsonl")
    grades = keyed(R2_DIR / "grades.jsonl")
    rows, subsets, bank, checks = load_data()
    train_uids, train_qids = ({rows[k][field] for k in subsets["train940"]} for field in ("uid", "current_qid"))
    checks["train_dev60_uid_overlap"] = len(train_uids & {rows[k]["uid"] for k in subsets["dev60"]})
    assert checks["train_dev60_uid_overlap"] == 0 and len(train_uids) == 940
    hold_qids = [rows[k]["current_qid"] for k in subsets["dev60"]]
    checks["dev60_current_questions_seen_in_train"] = {
        "rows": sum(q in train_qids for q in hold_qids), "distinct": len(set(hold_qids) & train_qids),
        "total_distinct_dev60_qids": len(set(hold_qids)),
    }
    for r in comparison["items"]:
        k = r["_key"]
        assert r["arms"]["R1"]["diagnosis"] == r["arms"]["R2"]["diagnosis"] == preds[k]["diagnosis"]
        assert preds[k]["diagnosis"] == grades[k]["diagnosis_pred"] and r["gold_diagnosis"] == grades[k]["diagnosis_gold"]
    report = {
        "dataset": "LongTutor XES3G5M final human_an_updated Gold answers", "paid_api_calls": 0, "spend_usd": 0,
        "runtime": {"python": sys.version.split()[0], "numpy": np.__version__},
        "input_sha256": hashes, "release_commit_in_saved_protocol": protocol["commit"], "class_codes": CODES,
        "verification": checks, "feature_distributions": feature_distributions(rows),
        "episode_features": {k: {name: row[name] for name in ("uid", "current_qid", "diagnosis", "features")} for k, row in rows.items()},
        "models": model_audit(rows, subsets, comparison), "rationales": rationale_audit(rows, subsets),
        "anchors": anchor_audit(rows, subsets, bank, comparison, preds, grades),
        "archived_teaching": archived_teaching(comparison, subsets),
    }
    assert before == protected_inventory(), "A protected input tree changed during the audit."
    checks["protected_directories"] = before
    checks["protected_directories_unchanged"] = True
    for p in (OUT_JSON, OUT_MD):
        if p.is_symlink() or p.resolve().parent != AUDIT or (p.exists() and p.stat().st_nlink > 1):
            raise RuntimeError(f"Unexpected output path {p}")
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    md = render_report(report)
    OUT_JSON.write_text(payload, encoding="utf-8")
    OUT_MD.write_text(md, encoding="utf-8")
    saved = json.loads(OUT_JSON.read_bytes())
    assert saved == report and OUT_MD.read_text(encoding="utf-8") == render_report(saved)
    assert before == protected_inventory()
    print("Verified 1,000 Gold rows, 940 disjoint training rows, 60 held out, 20 classifier configurations, "
          "and 30 R2 judge records. Protected inputs and both reports verified. API spend $0.")


if __name__ == "__main__":
    main()
