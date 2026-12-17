"""Build an offline, paired error dossier from the frozen dev60 slice and a baseline run."""
import argparse
from collections import Counter
import hashlib
from html import escape
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
MEMORY_TYPES = ("IE", "MR", "HC")  # Positions in the official grader's memory_correct.
SCORES = ("history_score", "strategy_score", "coherence_score", "comprehension_score", "overall_score")
STRATA = {"pure_text": "Pure-Text", "image_placeholder": "Image-Placeholder"}
MODES = {"MR": "MR mismatch", "diagnosis": "Diagnosis label mismatch", "history": "History score ≤ 3"}
CHECKBOXES = "- [ ] ①数据/缺图  [ ] ②工程/提示  [ ] ③评分器  [ ] ④结构性瓶颈"


def jsonl(path):
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
            except ValueError:
                raise ValueError(f"{path.name}, line {number} contains invalid JSON") from None
            if not isinstance(row, dict):
                raise ValueError(f"{path.name}, line {number} must be an object")
            yield row


def indexed(path, *, features=False):
    rows = {}
    for number, row in enumerate(jsonl(path), 1):
        if features:
            # The pinned upstream _sample_key hashes the unmodified current question.
            digest = hashlib.sha256(row["question_info"].encode("utf-8")).hexdigest()
            key = f"{row['uid']}||{digest}"
        else:
            key = row.get("_key")
        if not isinstance(key, str) or not key or key in rows:
            raise ValueError(f"{path.name}, line {number} has a missing or duplicate key")
        rows[key] = row
    return rows


def excerpt(value, limit=500):
    return value if len(value) <= limit else value[:limit].rstrip() + "…"


def case_record(entry, sample, gold, pred, grade, request_records):
    key = entry["_key"]
    matches = grade["memory_correct"]
    if (not isinstance(matches, list) or len(matches) != 3 or
            any(type(flag) is not bool for flag in matches) or
            len(gold["memory"]) != 3 or len(pred["memory"]) != 3):
        raise ValueError(f"Invalid memory grade or answers for {key}")
    memory = {}
    for i, name in enumerate(MEMORY_TYPES):
        gold_item, pred_item = gold["memory"][i], pred["memory"][i]
        answer, prediction = gold_item["answer"], pred_item["answer"]
        memory[name] = {"query": gold_item["query"], "gold": answer, "pred": prediction,
                        "exact_match": answer.split() == prediction.split(), "match": matches[i]}
    if (grade["diagnosis_gold"] != gold["diagnosis"] or grade["diagnosis_pred"] != pred["diagnosis"] or
            type(grade["diagnosis_correct"]) is not bool):
        raise ValueError(f"Diagnosis grade does not match the answers for {key}")
    scores = grade["content_scores"]
    if (not isinstance(scores, dict) or any(type(scores.get(k)) is not int or
            not 1 <= scores[k] <= 5 for k in SCORES) or
            not isinstance(grade["content_reason"], str) or not grade["content_reason"].strip()):
        raise ValueError(f"Invalid teaching grade for {key}")
    diag_correct = pred["diagnosis"] == gold["diagnosis"]
    modes = [name for name, failed in (("MR", not matches[1]), ("diagnosis", not diag_correct),
                                       ("history", scores["history_score"] <= 3)) if failed]
    return {
        "_key": key, "uid": entry["uid"],
        "has_image_marker": bool(re.search(r"question_\d+-image_\d+", sample["question_info"])),
        "question_info": sample["question_info"], "request_records": request_records,
        "IE": matches[0], "MR": matches[1], "HC": matches[2], "memory": memory,
        "diag_correct": diag_correct, "diagnosis_correct": grade["diagnosis_correct"],
        "diagnosis": {"gold": gold["diagnosis"], "pred": pred["diagnosis"]},
        "strategy": {"gold": gold["strategy"], "pred": pred["strategy"]},
        "content_scores": {**{k: scores[k] for k in SCORES}, "reason": grade["content_reason"]},
        "rationale": {"gold_excerpt": excerpt(gold["reason"]), "pred": pred["reason"]},
        "teaching": {"gold_excerpt": excerpt(gold["content"]), "pred_excerpt": excerpt(pred["content"])},
        "failure_modes": modes,
    }


def stratum(case):
    return "image_placeholder" if case["has_image_marker"] else "pure_text"


def counts(cases):
    tally = Counter(stratum(case) for case in cases)
    return {name: tally[name] for name in STRATA}


def select_pairs(failures, successes, maximum):
    # Preserve frozen manifest order on ties. Reserve one slot per represented
    # stratum when possible, then fill remaining slots by global contrast rank.
    ranked = sorted(failures, key=lambda f: (-len(f["failure_modes"]), f["content_scores"]["history_score"]))
    selected = set()
    strata = set(map(stratum, ranked))
    if maximum >= len(strata):
        for name in strata:
            selected.add(next(f["_key"] for f in ranked if stratum(f) == name))
    for case in ranked:
        if len(selected) >= maximum:
            break
        selected.add(case["_key"])

    pairs = []
    uses = Counter()
    for case in ranked:
        if case["_key"] not in selected:
            continue

        def match_rank(success):
            return (stratum(success) != stratum(case), success["diagnosis"]["gold"] != case["diagnosis"]["gold"],
                    uses[success["_key"]])

        success = min(successes, key=match_rank, default=None)
        if success is None:
            basis = "No qualifying success in the graded items"
        else:
            different_stratum, different_diagnosis, _ = match_rank(success)
            basis = {
                (False, False): "Same stratum and gold diagnosis", (False, True): "Same stratum only",
                (True, False): "Same gold diagnosis only", (True, True): "Other stratum and gold diagnosis",
            }[different_stratum, different_diagnosis]
            uses[success["_key"]] += 1
        pairs.append({"failure": case, "success": success, "match_basis": basis})
    # Keep the JSON in the same stratum and contrast order as the case cards.
    return sorted(pairs, key=lambda pair: pair["failure"]["has_image_marker"])


def build(run, frozen, maximum):
    manifest = indexed(frozen / "dev60.manifest.jsonl")
    features = indexed(frozen / "dev60.features.jsonl", features=True)
    tests = indexed(frozen / "dev60.tests.jsonl")
    if not manifest or manifest.keys() != features.keys() or manifest.keys() != tests.keys():
        raise ValueError("Frozen manifest, features and tests have different or empty key sets")
    partial = (run / "PARTIAL").is_file()
    run_rows = {}
    for name in ("predictions", "grades"):
        path = run / f"{name}.jsonl"
        run_rows[name] = {} if partial and not path.exists() else indexed(path)
        if run_rows[name].keys() - manifest.keys():
            raise ValueError(f"{path.name} contains a key outside the frozen slice")
    preds, grades = run_rows["predictions"], run_rows["grades"]
    if (run / "COMPLETE").is_file() and preds.keys() != grades.keys():
        raise ValueError("Completed run has unpaired predictions or grades")
    ledger = run / "requests.jsonl"
    requests = None
    if ledger.exists():
        requests = Counter()
        for row in jsonl(ledger):
            if row.get("_key") not in manifest:
                raise ValueError("requests.jsonl contains a key outside the frozen slice")
            requests[row["_key"]] += 1
    cases = []
    for key, entry in manifest.items():
        if key in preds and key in grades:
            cases.append(case_record(entry, features[key], tests[key], preds[key], grades[key],
                                     None if requests is None else requests[key]))
    failures = [case for case in cases if case["IE"] and case["failure_modes"]]
    successes = [case for case in cases if case["IE"] and not case["failure_modes"]]
    pairs = select_pairs(failures, successes, maximum)
    modes = Counter(mode for case in failures for mode in case["failure_modes"])
    return {"summary": {
        "total_graded": len(cases), "strata_counts": counts(cases),
        "priority_group_1_counts": counts(failures), "total_priority_group_1": len(failures),
        "failure_modes": {mode: modes[mode] for mode in MODES}, "qualifying_successes": len(successes),
        "selected_count": len(pairs), "selected_by_stratum": counts(pair["failure"] for pair in pairs),
        "predictions_without_grade": len(preds.keys() - grades.keys()),
        "grades_without_prediction": len(grades.keys() - preds.keys()),
        "request_records": None if requests is None else sum(requests.values()),
    }, "pairs": pairs}


def cell(value):
    return escape(str(value)).replace("|", "&#124;").replace("\n", "<br>")


def case_markdown(case, title):
    scores = case["content_scores"]
    lines = [f"#### {title} · UID {case['uid']}", "", f"**_key** `{case['_key']}`", "",
             f"**has_image_marker** `{str(case['has_image_marker']).lower()}`", "",
             "**Current question**", "", "> " + cell(case["question_info"]), "",
             "| Decision | Gold | Model |", "| --- | --- | --- |"]
    for field in ("diagnosis", "strategy"):
        lines.append(f"| {field.capitalize()} | {cell(case[field]['gold'])} | {cell(case[field]['pred'])} |")
    lines += ["", f"**Diagnosis match** Exact label `{case['diag_correct']}` · "
              f"Official grade `{case['diagnosis_correct']}`", "",
              "| Memory | Query | Gold answer | Model answer | Exact | Official match |",
              "| --- | --- | --- | --- | --- | --- |"]
    for name, item in case["memory"].items():
        lines.append(f"| {name} | {cell(item['query'])} | {cell(item['gold'])} | {cell(item['pred'])} "
                     f"| {item['exact_match']} | {item['match']} |")
    lines += ["", "| Hist | Strat | Coher | Appr | Overall |", "| --- | --- | --- | --- | --- |",
              "| " + " | ".join(str(scores[k]) for k in SCORES) + " |"]
    for label, value in (("Judge reason", scores["reason"]), ("Model rationale", case["rationale"]["pred"]),
                         ("Gold rationale excerpt", case["rationale"]["gold_excerpt"]),
                         ("Model teaching excerpt", case["teaching"]["pred_excerpt"]),
                         ("Gold teaching excerpt", case["teaching"]["gold_excerpt"])):
        lines += ["", f"**{label}**", "", "> " + cell(value)]
    return lines + ["", CHECKBOXES, ""]


def markdown(dossier):
    summary = dossier["summary"]
    lines = ["# LongTutor error dossier", "", f"**Total graded items** {summary['total_graded']}", "",
             "| Stratum | Graded | Priority Group 1 | Selected |", "| --- | --- | --- | --- |"]
    for k, name in STRATA.items():
        lines.append(f"| {name} | {summary['strata_counts'][k]} | {summary['priority_group_1_counts'][k]} "
                     f"| {summary['selected_by_stratum'][k]} |")
    lines += ["", "**Failure modes in Priority Group 1** (an item can have multiple modes)", ""]
    lines += [f"- {label} · {summary['failure_modes'][k]}" for k, label in MODES.items()]
    lines += ["", f"Unpaired predictions · {summary['predictions_without_grade']}. "
              f"Unpaired grades · {summary['grades_without_prediction']}.", "",
              "## Priority Group 1 · High-contrast failures", "",
              "Each failure passed information extraction (IE) and missed multi-session reasoning (MR), "
              "the exact diagnosis label, or scored 3 or lower on history utilization. "
              "A paired success passed IE, MR and exact diagnosis and scored at least 4 on history. "
              "HC denotes hallucination check. Official memory matches include exact and judge-accepted answers.", "",
              "Cases with more failure modes rank first, followed by lower history scores. When space allows, "
              "each represented stratum gets at least one case. Pairing favors the same stratum, then the "
              "same gold diagnosis. A success may be reused. Appr is the comprehension and difficulty score.", ""]
    for group, name in STRATA.items():
        lines += [f"### {name}", ""]
        pairs = [pair for pair in dossier["pairs"] if stratum(pair["failure"]) == group]
        if not pairs:
            lines += ["No selected failures in this stratum.", ""]
        for pair in pairs:
            failure = pair["failure"]
            lines.extend(case_markdown(failure, "Failure"))
            lines += ["**Failure modes** " + " · ".join(MODES[k] for k in failure["failure_modes"]), "",
                      "**Pairing** " + pair["match_basis"], ""]
            if pair["success"] is not None:
                lines.extend(case_markdown(pair["success"], "Paired success"))
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--frozen-dir", type=Path, default=ROOT / "frozen")
    parser.add_argument("--out-md", type=Path)
    parser.add_argument("--out-json", type=Path)
    parser.add_argument("--max-failures", type=int, default=30)
    args = parser.parse_args(argv)
    if args.max_failures < 0:
        parser.error("--max-failures must be nonnegative")
    md = args.out_md or args.run_dir / "error_dossier.md"
    data = args.out_json or args.run_dir / "error_dossier.json"

    def same_file(left, right):
        return left.resolve() == right.resolve() or (left.exists() and right.exists() and left.samefile(right))

    frozen_inputs = [args.frozen_dir / f"dev60.{name}.jsonl" for name in ("manifest", "features", "tests")]
    run_files = [args.run_dir / name for name in ("predictions.jsonl", "grades.jsonl", "requests.jsonl",
                                                  "summary.json", "protocol.json", "PARTIAL", "COMPLETE")]
    try:
        if same_file(md, data):
            parser.error("Markdown and JSON outputs must have distinct paths")
        if any(same_file(output, source) for output in (md, data) for source in frozen_inputs + run_files):
            parser.error("Dossier outputs must be distinct from the run records, markers and frozen inputs")
        dossier = build(args.run_dir, args.frozen_dir, args.max_failures)
        for path, contents in [(md, markdown(dossier)), (data, json.dumps(dossier, indent=2, ensure_ascii=False) + "\n")]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents, encoding="utf-8")
    except (OSError, KeyError, TypeError, AttributeError, ValueError) as exc:
        parser.exit(1, f"Unable to build dossier: {exc}\n")
    print(f"Wrote {md} and {data} ({dossier['summary']['selected_count']} selected failures).")


if __name__ == "__main__":
    main()
