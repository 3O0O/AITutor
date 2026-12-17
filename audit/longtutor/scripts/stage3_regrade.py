"""Judge saved holdout predictions and compare independently scored copies by episode key."""
from argparse import Namespace
from contextlib import closing
import json
import os
from pathlib import Path
import re
from statistics import correlation, mean

from scipy.stats import rankdata

import run_stage3_longtutor as stage
from baseline_transport import require
from stage3_projection import JUDGE_STAGES, surrogate
from stage3_transport import CachedCalls, native_reasoning_judge, new_store


def heldout_gold():
    """Read the judge inputs without constructing any tutor prompt or loading a gate."""
    split = "stage3_holdout"
    pins = stage.read_artifact(stage.base.FROZEN / "stage3_split_statistics.json")["frozen_sha256"]
    inputs = {name: digest for name, digest in pins.items() if name.startswith(split + ".")}
    for kind in ("manifest", "tests"):
        name = f"{split}.{kind}.jsonl"
        require(stage.sha(stage.base.FROZEN / name) == inputs[name], "Frozen judge input hash mismatch")
    entries = stage.base.keyed_rows(stage.base.FROZEN / f"{split}.manifest.jsonl")
    gold = stage.base.keyed_rows(stage.base.FROZEN / f"{split}.tests.jsonl")
    require(entries and entries.keys() == gold.keys(), "Frozen manifest and judge keys differ")
    return {key: gold[key] for key in entries}, inputs


def load_predictions(args, gold, inputs):
    completed = args.cross_judge_from
    path = completed / "predictions.jsonl" if completed else args.grade_external_predictions
    folder = path.parent
    if completed:
        stage.verify_complete(folder, len(gold))
    metadata_file = folder / "protocol.json"
    metadata = stage.read_artifact(metadata_file) if metadata_file.exists() else {}
    summary = stage.read_artifact(folder / "summary.json") if completed else {}
    source_skip = stage.source_skips_task1(metadata, summary)
    keys_sha = stage.base.digest(list(gold))
    if completed:
        require(metadata.get("keys_sha256") == keys_sha and metadata.get("inputs_sha256") == inputs,
                "Completed source differs from the frozen holdout")
        require(metadata.get("judge_model") and metadata["judge_model"] != args.judge_model,
                "Select a different judge for the completed source")
    require(metadata.get("keys_sha256", keys_sha) == keys_sha
            and metadata.get("inputs_sha256", inputs) == inputs
            and metadata.get("split", "stage3_holdout") == "stage3_holdout", "Wrong prediction population")
    arm = metadata.get("arm", args.arm)
    require(arm in ("B0", "M2-v1.0", "M2-soft", "R2", "M2-no-provenance"),
            "Provide a full holdout arm via protocol.json or --arm")
    require(args.arm in (None, arm), "--arm conflicts with the saved predictions")
    tutor = metadata.get("tutor_model", args.tutor_model or "external-unspecified")
    require(isinstance(tutor, str) and tutor and args.tutor_model in (None, tutor),
            "--tutor-model conflicts with prediction metadata")

    predictions = stage.base.keyed_rows(path)
    require(predictions.keys() == gold.keys(), "Saved predictions do not cover exactly the frozen holdout")
    if completed:
        records = stage.base.keyed_rows(folder / "records.jsonl")
        prior_grades = stage.base.keyed_rows(folder / "grades.jsonl")
        require(records.keys() == predictions.keys() == prior_grades.keys() and all(
            records[k].get("prediction") == predictions[k] and records[k].get("grade") == prior_grades[k]
            for k in records), "Completed source exports are not aligned")
    for key, pred in predictions.items():
        stage.base.validate_tutor(pred, gold[key])
        require(all(m.get("id") == f"Q{i}" for i, m in enumerate(pred["memory"], 1)),
                "Prediction memory must be in official question order")
        if pred["memory"] == stage.skipped_memory(gold[key]):
            require(source_skip or args.skip_task1, "Skipped predictions require Task 1 metadata or --skip-task1")
    protocol = {
        "mode": "cross_judge" if completed else "grade_external",
        "split": "stage3_holdout", "arm": arm, "tutor_model": tutor,
        "skip_task1": bool(source_skip or args.skip_task1), "judge_model": args.judge_model,
        "judge_reasoning_effort": args.judge_reasoning_effort, "json_mode": args.json_mode,
        "endpoint": args.base_url,
        "temperature": None if native_reasoning_judge(args.base_url, args.judge_model) else 0,
        "output_caps": {s: stage.CAPS[s] for s in JUDGE_STAGES},
        "keys_sha256": keys_sha, "inputs_sha256": inputs, "source_predictions_sha256": stage.sha(path),
        "source_protocol_sha256": stage.sha(metadata_file) if metadata_file.is_file() else None,
        "source_complete_sha256": stage.sha(folder / "COMPLETE") if completed else None,
        "grader_sha256": stage.sha(Path(stage.base.grader.__file__)),
        "implementation_sha256": {p.name: stage.sha(p) for p in (
            Path(__file__), Path(stage.__file__), Path(stage.base.__file__),
            Path(stage.summary.__file__), Path(stage.__file__).with_name("stage3_transport.py"))},
    }
    return predictions, protocol


def grade_saved(args, predictions, gold, for_item):
    for key, reference in gold.items():
        grade = stage.grade_item(args, for_item(key), predictions[key], reference, skip_task1=args.skip_task1)
        yield {"_key": key, "prediction": predictions[key], "grade": grade}


def project_judges(args, predictions, gold, protocol):
    encoder = stage.m1._local_encoder()
    stages = {s: dict(calls=0, prompt_tokens=0, completion_tokens_proxy=0, completion_token_cap=0)
              for s in JUDGE_STAGES}

    def count(name, messages, validate):
        require(name in stages, "Tutor request in judge-only projection")
        obj = surrogate(name, messages)
        validate(obj)
        row = stages[name]
        row["calls"] += 1
        row["prompt_tokens"] += sum(len(encoder.encode_ordinary(m["content"])) for m in messages)
        row["completion_tokens_proxy"] += len(encoder.encode_ordinary(json.dumps(
            obj, ensure_ascii=False, separators=(",", ":"))))
        row["completion_token_cap"] += stage.CAPS[name]
        return obj

    for _ in grade_saved(args, predictions, gold, lambda key: count):
        pass
    totals = {k: sum(r[k] for r in stages.values()) for k in stages["teaching_judge"]}
    return {**{k: protocol[k] for k in ("mode", "arm", "split", "tutor_model", "judge_model",
                                        "judge_reasoning_effort", "skip_task1", "source_predictions_sha256")},
            "items_in_projection": len(gold), "live_requests": 0, "stages": stages,
            "tokenizer": "o200k_base on exact saved-prediction judge message contents",
            "basis": "Cold logical calls before cache/retries. Prompt counts exclude provider framing. "
                     "Completion proxy uses fixed replies; actual completion and reasoning usage is unknown.",
            "projection": {**totals, "judge_calls": totals["calls"], "tutor_calls": 0,
                           "total_tokens_at_completion_cap": totals["prompt_tokens"] + totals["completion_token_cap"]}}


def t_avg(grade):
    return mean(grade["content_scores"][k] for k in stage.summary.SCORES)


def diagnosis_agreement(decisions):
    n = len(decisions)
    same = sum(x == y for x, y in decisions)
    yes1 = sum(x for x, y in decisions)
    yes2 = sum(y for x, y in decisions)
    chance_numerator = yes1 * yes2 + (n - yes1) * (n - yes2)
    denominator = n * n - chance_numerator
    return {"n": n, "agreements": same, "exact_agreement": same / n if n else None,
            "cohens_kappa": (same * n - chance_numerator) / denominator if denominator else None}


def agreement(first, second):
    require(first and first.keys() == second.keys(), "Unpaired judge grades")
    decisions = {k: (first[k]["diagnosis_correct"], second[k]["diagnosis_correct"]) for k in first}
    # Both official grades automatically accept identical diagnosis labels before consulting the judge.
    differs = [decisions[k] for k in first if first[k]["diagnosis_gold"] != first[k]["diagnosis_pred"]]
    a = [t_avg(first[k]) for k in first]
    b = [t_avg(second[k]) for k in first]
    variable = len(set(a)) > 1 and len(set(b)) > 1
    return {"n": len(first), "task2_semantic_correctness": diagnosis_agreement(decisions.values()),
            "task2_non_exact_label_subset": diagnosis_agreement(differs),
            "T-Avg": {"pearson": correlation(a, b) if variable else None,
                      "spearman": correlation(rankdata(a), rankdata(b)) if variable else None,
                      "mean_absolute_difference": mean(abs(x - y) for x, y in zip(a, b))}}


def completed_grades(folder):
    meta = stage.read_artifact(folder / "protocol.json")
    predictions = stage.base.keyed_rows(folder / "predictions.jsonl")
    stage.verify_complete(folder, len(predictions))
    grades = stage.base.keyed_rows(folder / "grades.jsonl")
    require(predictions and grades.keys() == predictions.keys(), "Missing grades for saved predictions")
    require(all(type(g.get("diagnosis_correct")) is bool and g.get("diagnosis_pred") == predictions[k]["diagnosis"]
                for k, g in grades.items()), "Invalid diagnosis grades for agreement")
    for g in grades.values():
        stage.base.validate_scores(g.get("content_scores"), g.get("content_reason"))
    return meta, predictions, grades


def agreement_report(paths):
    require(len(paths) in (2, 4), "--agreement-report takes ORIGINAL SECOND [B0_ORIGINAL B0_SECOND]")
    pairs = []
    arms = {}
    for a, b in zip(paths[::2], paths[1::2]):
        left, pred, first = completed_grades(a)
        right, other_pred, second = completed_grades(b)
        require(all(left.get(k) == right.get(k) for k in ("split", "arm", "tutor_model", "keys_sha256", "inputs_sha256"))
                and pred == other_pred, "Agreement requires two gradings of identical predictions")
        judges = (left["judge_model"], right["judge_model"])
        require(judges[0] != judges[1], "Agreement requires distinct judges")
        arms[left["arm"]] = agreement(first, second)
        policies = [[m.get(k) for k in ("judge_model", "judge_reasoning_effort", "endpoint", "json_mode", "temperature")]
                    for m in (left, right)]
        pairs.append((left, judges, policies, first, second))
    left, judges, policies, first, second = pairs[0]
    report = {"judges": judges, "arms": arms}
    if len(pairs) == 2:
        b0, _, b0_policies, b0_first, b0_second = pairs[1]
        require(left["arm"].startswith("M2-") and b0["arm"] == "B0" and policies == b0_policies and
                all(left[k] == b0[k] for k in ("split", "tutor_model", "keys_sha256", "inputs_sha256"))
                and first.keys() == b0_first.keys(), "Expected M2 then B0 pairs on the same episodes and judges")
        report["paired_M2_vs_B0"] = {}
        for judge, m2_grades, b0_grades in zip(judges, (first, second), (b0_first, b0_second)):
            by_metric = {}
            for name, score in (("T-Avg", t_avg), ("task2_semantic_correctness", lambda g: int(g["diagnosis_correct"]))):
                deltas = [score(m2_grades[k]) - score(b0_grades[k]) for k in first]
                by_metric[name] = {"wins": sum(d > 0 for d in deltas), "ties": deltas.count(0),
                                   "losses": sum(d < 0 for d in deltas)}
            report["paired_M2_vs_B0"][judge] = by_metric
    return report


def run_judge_only(args):
    gold, inputs = heldout_gold()
    predictions, protocol = load_predictions(args, gold, inputs)
    args = Namespace(**{**vars(args), "skip_task1": protocol["skip_task1"], "arm": protocol["arm"]})
    root = (args.output_root or stage.OUTPUT).resolve()
    judge = re.sub(r"[^A-Za-z0-9_.-]", "-", args.judge_model)[:60]
    run = root / f"{protocol['mode']}__{args.arm}__{judge}__{stage.base.digest(protocol)[:12]}"
    if not args.execute:
        return {**project_judges(args, predictions, gold, protocol), "output_dir": str(run)}

    require(not any((p / "COMPLETE").exists() for p in (root, *root.parents)),
            "Output root is inside a completed run")
    require(not run.is_symlink(), "Refusing linked judge output directory")
    with stage.base.locked_directory(run, args.resume) as fresh:
        require(not any(p.is_symlink() for p in run.iterdir()), "Refusing linked judge outputs")
        if fresh or not any(run.iterdir()):
            stage._dump(run / "protocol.json", protocol)
        else:
            require(stage.read_artifact(run / "protocol.json") == protocol, "Judge-only resume protocol differs")
        if (run / "COMPLETE").exists():
            stage.verify_complete(run, len(gold))
            return run
        credential = os. environ.get("OPENAI_API_KEY")
        require(credential and credential.strip(), "Set OPENAI_API_KEY for an explicit live judge run")
        # Isolate all judge writes from the shared, completed tutor-run ledger.
        with closing(new_store(run / "requests.sqlite3")) as db, stage.base.requests.Session() as client:
            client.auth = stage.base.BearerAuth(credential)
            transport = CachedCalls(db, client, stage.base.completion_url(args.base_url), args, run.name,
                                    protocol["output_caps"])
            rows = list(grade_saved(args, predictions, gold, transport.for_item))
        grades = {r["_key"]: r["grade"] for r in rows}
        official = stage.summary._stratum([(r["prediction"], gold[r["_key"]], r["grade"]) for r in rows], False)
        if args.skip_task1:
            official["task1"] = None
        summary = {"skip_task1": args.skip_task1, "all": {"n": len(rows), "official": official}}
        if args.cross_judge_from:
            original = stage.base.keyed_rows(args.cross_judge_from / "grades.jsonl")
            first_model = stage.read_artifact(args.cross_judge_from / "protocol.json")["judge_model"]
            summary["inter_judge_agreement"] = {"judges": [first_model, args.judge_model],
                                                 **agreement(original, grades)}
        stage._jsonl(run / "records.jsonl", rows)
        stage._jsonl(run / "predictions.jsonl", (r["prediction"] for r in rows))
        stage._jsonl(run / "grades.jsonl", grades.values())
        stage._dump(run / "summary.json", summary)
        stage._dump(run / "COMPLETE", {"n": len(rows), "protocol_sha256": stage.sha(run / "protocol.json"),
                                       "exports": {name: stage.sha(run / name) for name in stage.EXPORTS}})
    return run
