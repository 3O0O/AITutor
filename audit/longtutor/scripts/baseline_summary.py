"""Offline aggregation of saved LongTutor predictions, official grades and HTTP attempts."""

from contextlib import redirect_stdout
import io
import json
import re
from unittest.mock import patch

import compute_ai_tutor_eval_metrics as grader


SCORES = ("history_score", "strategy_score", "coherence_score", "comprehension_score")
MEMORY_CODES = ("IE", "MR", "HC")  # Same positional order as the pinned grader.MEM_TYPES.
DIAGNOSIS_CODES = {
    "Recall Failure": "RF",
    "Conceptual Gap": "CG",
    "Procedural Error": "PE",
    "Transfer Deficit": "TD",
}
IMAGE_MARKER = re.compile(r"question_\d+-image_\d+")
TOKEN_FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens")


def token_counts(usage):
    """Return provider counts, preserving unknowns and deriving a missing total if possible."""
    if usage is None:
        return None, None, None
    if not isinstance(usage, dict):
        raise ValueError("Invalid token usage object")
    counts = tuple(usage.get(key) for key in TOKEN_FIELDS)
    if any(n is not None and (type(n) is not int or n < 0) for n in counts):
        raise ValueError("Invalid token count")
    prompt, completion, total = counts
    if total is None and prompt is not None and completion is not None:
        total = prompt + completion
    return prompt, completion, total


def _read_rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def _usage_ledger(path, elapsed_seconds):
    by_role = {
        role: {"request_count": 0, **dict.fromkeys(TOKEN_FIELDS, 0),
               "unreported_counts": dict.fromkeys(TOKEN_FIELDS, 0)}
        for role in ("tutor", "judge")
    }
    for row in _read_rows(path):
        role = by_role[row["role"]]
        role["request_count"] += 1
        for field, count in zip(TOKEN_FIELDS, token_counts(row.get("usage"))):
            if count is None:
                role["unreported_counts"][field] += 1
            else:
                role[field] += count
    return {
        **by_role,
        "total_tokens": sum(role["total_tokens"] for role in by_role.values()),
        "elapsed_seconds": elapsed_seconds,
        "accounting": "Request counts include all attempts. Token sums include reported usage only.",
    }


def _confusion(grades):
    rows = list(DIAGNOSIS_CODES.values())
    columns = [*rows, "OTHER"]
    matrix = {g: dict.fromkeys(columns, 0) for g in rows}
    for grade in grades:
        gold = DIAGNOSIS_CODES[grade["diagnosis_gold"]]
        pred = DIAGNOSIS_CODES.get(grade["diagnosis_pred"], "OTHER")
        matrix[gold][pred] += 1

    per_class = {}
    for label in columns:
        gold_count = sum(matrix.get(label, {}).values())
        pred_count = sum(row[label] for row in matrix.values())
        tp = matrix.get(label, {}).get(label, 0)
        precision = tp / pred_count if pred_count else 0.0
        recall = tp / gold_count if gold_count else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "tp": tp, "pred": pred_count, "gold": gold_count,
        }
    return {"rows": rows, "columns": columns, "matrix": matrix, "per_class": per_class}


def _teaching_means(grades):
    n = len(grades)
    totals = {dim: sum(g["content_scores"][dim] for g in grades) for dim in (*SCORES, "overall_score")}
    return {
        **{dim: value / n if n else None for dim, value in totals.items()},
        "paper_four_dimension_mean": sum(totals[dim] for dim in SCORES) / (n * len(SCORES)) if n else None,
    }


def _stratum(joined_rows, has_image_marker):
    n = len(joined_rows)
    grades = [grade for pred, gold, grade in joined_rows]
    memory = {}
    for i, label in enumerate(MEMORY_CODES):
        exact = sum(grader._exact_match_memory(gold["memory"][i], pred["memory"][i])
                    for pred, gold, grade in joined_rows)
        # Upstream memory_correct includes exact matches plus accepted semantic judgments.
        semantic = sum(grade["memory_correct"][i] for grade in grades)
        memory[label] = {
            "exact_correct": exact, "semantic_correct": semantic, "total": n,
            "exact_accuracy": round(exact / n, 3) if n else None,
            "semantic_accuracy": round(semantic / n, 3) if n else None,
        }
    per_class = _confusion(grades)["per_class"]
    # Upstream macro F1 averages the union of raw predicted and gold labels. Distinct
    # unexpected predictions each contribute one zero, even though the matrix pools them.
    labels = {g[field] for g in grades for field in ("diagnosis_pred", "diagnosis_gold")}
    macro_f1 = sum(p["f1"] for p in per_class.values()) / len(labels) if labels else None
    correct = sum(g["diagnosis_correct"] for g in grades)
    return {
        "count": n, "has_image_marker": has_image_marker,
        "task1": memory,
        "task2": {
            "accuracy": round(correct / n, 3) if n else None,
            "macro_f1": round(macro_f1, 3) if n else None,
            "class_counts": {code: {"gold": p["gold"], "pred": p["pred"]} for code, p in per_class.items()},
        },
        "task3": _teaching_means(grades),
    }


def summarize(run, target_items, gold_path, elapsed_seconds):
    """Return the official resume aggregate plus breakdowns for exactly the requested keys."""
    pred_path, grade_path = run / "predictions.jsonl", run / "grades.jsonl"
    predictions = {row["_key"]: row for row in _read_rows(pred_path)}
    grades = {row["_key"]: row for row in _read_rows(grade_path)}
    keys = {entry["_key"] for entry, sample, gold in target_items}
    if not keys or predictions.keys() != keys or grades.keys() != keys:
        raise ValueError("Summary requires a prediction and grade for every target key")

    # The official --limit bounds NEW grading tasks. Resume first restores all saved
    # rows, including ROUGE and observed-label macro F1, for any completed stage size.
    buffer = io.StringIO()
    with redirect_stdout(buffer), patch.object(grader, "_process_one_sample",
                                                side_effect=AssertionError("Unexpected grading task")):
        status = grader.main(["--pred", str(pred_path), "--gold", str(gold_path), "--out", str(grade_path),
                              "--resume", "True", "--limit", "0", "--workers", "1"])
    if status != 0:
        raise ValueError("Official summary failed")
    output = buffer.getvalue()
    summary = json.loads(output[output.index('{\n  "pred"'):])
    n = len(target_items)
    if (summary["new"] != 0 or summary["samples"] != n or summary["content"]["scored"] != n
            or summary["memory"]["total"] != n * len(MEMORY_CODES)):
        raise ValueError("Official summary counts differ from the requested stage")

    groups = {False: [], True: []}
    for entry, sample, gold in target_items:
        key = entry["_key"]
        marked = bool(IMAGE_MARKER.search(sample["question_info"]))
        groups[marked].append((predictions[key], gold, grades[key]))
    summary["stratified_by_image_marker"] = {
        name: _stratum(groups[marked], marked) for marked, name in ((False, "pure_text"), (True, "image_placeholder"))
    }
    summary["paper_four_dimension_mean"] = _teaching_means(grades.values())["paper_four_dimension_mean"]
    summary["diagnosis_confusion_matrix"] = _confusion(grades.values())
    summary["usage_ledger"] = _usage_ledger(run / "requests.jsonl", elapsed_seconds)
    return summary
