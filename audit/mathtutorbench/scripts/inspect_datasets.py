"""Recreate stats.json from the pinned local files; this program never uses the network.

Run with -B using the audit environment described in ROUTE0_AUDIT.md. Audit-only
controls are descriptive diagnostics. Row positions in this file are zero-based.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import redirect_stdout
from hashlib import sha256
from itertools import combinations
from math import ceil
from pathlib import Path
from statistics import mean
from types import SimpleNamespace
import json
import os
import re
import subprocess
import unicodedata

import sacrebleu
import yaml
from sklearn.metrics import accuracy_score, f1_score
from scorer_checks import COMMIT, upstream

AUDIT = Path(__file__).resolve().parents[1]
ROOT = AUDIT.parents[1]
UPSTREAM = ROOT / "third_party/MathTutorBench"
DECODED = AUDIT / "data/decoded"
HOLDOUT_SEED = "mtb-format-probe-v1"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def counts(items):
    return dict(sorted(Counter(items).items(), key=lambda pair: str(pair[0])))


def lengths(items):
    values = sorted(items)
    if not values:
        return {"n": 0}
    def quantile(q):
        return values[ceil(q * len(values)) - 1]
    return {"n": len(values), "min": values[0], "p25": quantile(.25), "p50": quantile(.5),
            "p75": quantile(.75), "p90": quantile(.90), "p95": quantile(.95),
            "max": values[-1], "mean": mean(values)}


def duplicates(items):
    seen = Counter(items)
    repeated = [n for n in seen.values() if n > 1]
    return {"n": seen.total(), "distinct": len(seen), "duplicate_groups": len(repeated),
            "rows_in_repeated_groups": sum(repeated), "excess_rows": sum(n-1 for n in repeated)}


def overlap(left, right):
    a, b = Counter(left), Counter(right)
    shared = a.keys() & b.keys()
    return {"left_distinct": len(a), "right_distinct": len(b), "shared_distinct": len(shared),
            "left_rows_with_key_in_right": sum(a[k] for k in shared),
            "right_rows_with_key_in_left": sum(b[k] for k in shared)}


def local_rows(path):
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text().split("\n") if line.strip()]
    return json.loads(path.read_text())


def raw_profile(rows, path):
    types, size, empty = defaultdict(Counter), defaultdict(list), Counter()
    def inspect(value, key):
        types[key][type(value).__name__] += 1
        if isinstance(value, (list, str)):
            size[key].append(len(value))
        if value is None or value == [] or (isinstance(value, str) and not value.strip()):
            empty[key] += 1
        if isinstance(value, dict):
            for field, item in value.items():
                inspect(item, f"{key}.{field}" if key else field)
        if isinstance(value, list):
            for item in value:
                inspect(item, key + "[]")
    for row in rows:
        inspect(row, "")
    return {
        "path": str(path.relative_to(ROOT)), "sha256": digest(path), "rows": len(rows),
        "field_occurrences_by_type": {k: dict(v) for k, v in types.items() if k},
        "empty_or_null_occurrences": dict(empty),
        "character_or_list_element_counts": {k: lengths(v) for k, v in size.items()},
        "exact_whole_row_duplicates": duplicates(map(canon, rows)),
    }


def report_score(truth, pred):
    return {"n": len(truth), "correct": sum(t == p for t, p in zip(truth, pred, strict=True)),
            "accuracy": float(accuracy_score(truth, pred))}


def majority(labels):
    tally = Counter(labels)
    return min(tally, key=lambda x: (-tally[x], x))


def holdout(question):
    value = sha256((HOLDOUT_SEED + "\0" + norm(question)).encode()).digest()
    return int.from_bytes(value[:8], "big") % 5 == 0


def field_key(row, fields):
    return tuple(norm(row[f]) for f in fields)


def ambiguity(rows, fields, target):
    grouped = defaultdict(set)
    for row in rows:
        grouped[field_key(row, fields)].add(row[target])
    return sum(len(v) > 1 for v in grouped.values())


def fit_length_stump(train, text, target):
    """Find the minimum training-error split on character count, with stable ties."""
    by_length = defaultdict(Counter)
    for row in train:
        by_length[len(row[text])][row[target]] += 1
    left, right = Counter(), Counter(row[target] for row in train)
    best = None
    for threshold, bucket in sorted(by_length.items()):
        left.update(bucket)
        right.subtract(bucket)
        if not right.total():
            break
        lo, hi = majority(left.elements()), majority(right.elements())
        candidate = (-(left[lo] + right[hi]), threshold, lo, hi)
        if best is None or candidate < best:
            best = candidate
    _, threshold, lo, hi = best
    return threshold, lo, hi


def format_features(text):
    return (bool(re.search(r"\bI\b", text)), "<<" in text, bool(re.search(r"\bthink\b", text, re.I)),
            "?" in text, "$" in text, "=" in text, "\n" in text)


def step_probes(rows, task, text, target):
    training = [r for r in rows if not holdout(r["question"])]
    testing = [r for r in rows if holdout(r["question"])]
    truth = [r[target] for r in testing]
    default = majority(r[target] for r in training)
    cut, lo, hi = fit_length_stump(training, text, target)
    observed = defaultdict(list)
    for row in training:
        observed[format_features(row[text])].append(row[target])
    lookup = {k: majority(v) for k, v in observed.items()}
    predictions = {"training_majority": [default] * len(truth),
                   "training_length_stump": [lo if len(r[text]) <= cut else hi for r in testing],
                   "training_format_lookup": [lookup.get(format_features(r[text]), default) for r in testing]}
    if task == "correctness":
        predictions["always_yes"] = [True] * len(truth)
    scores = {}
    for name, pred in predictions.items():
        scores[name] = report_score(truth, pred)
        if task == "correctness":
            scores[name]["positive_error_f1"] = float(f1_score(truth, pred, zero_division=0))
        else:
            scores[name].update({f"f1_{method}": float(f1_score(truth, pred, average=method))
                                 for method in ("micro", "macro", "weighted")})
    return {"fit_rows": len(training), "holdout_rows": len(testing),
            "fit_unique_problems": len({norm(r["question"]) for r in training}),
            "holdout_unique_problems": len({norm(r["question"]) for r in testing}),
            "fit_majority": default, "holdout_targets": counts(truth), "visible_field": text,
            "length_threshold_chars": cut, "pred_at_or_below": lo, "pred_above": hi, "scores": scores}


def step_summary(raw):
    formatted = {}
    for task, module, cls in (("correctness", "solution_correctness", "SolutionCorrectnessTask"),
                              ("location", "mistake_location", "MistakeLocationTask"),
                              ("correction", "mistake_correction", "MistakeCorrectionTask")):
        formatted[task] = upstream(f"tasks/{module}.py", cls+"._format_dataset")(None, raw)
    correctness, location, correction = [formatted[k] for k in ("correctness", "location", "correction")]
    assert correctness == location and correction == location[::2]
    steps = [r["student_incorrect_solution"][:-1] for r in raw]
    bad = [i for i, (r, s) in enumerate(zip(raw, steps)) if not 0 <= r["incorrect_index"] < len(s)]
    valid = [i for i in range(len(raw)) if i not in bad]
    gold = [float(r["reference_solution"].split("\n")[-1].replace(",", "").strip()) for r in raw]
    exact_groups = defaultdict(list)
    for index, row in enumerate(location):
        exact_groups[(row["question"], row["student_solution"])].append((index,row["error_step"]))
    conflicting = [group for group in exact_groups.values() if len({v for _,v in group}) > 1]
    max_correct = sum(max(Counter(v for _,v in group).values()) for group in exact_groups.values())
    target_location = [r["error_step"] for r in location]
    target_correctness = [r["is_error"] for r in correctness]
    count_train = defaultdict(list)
    count_test = []
    for row in location:
        visible_steps = len(row["student_solution"].split(r"\n"))
        if holdout(row["question"]):
            count_test.append((visible_steps, row["error_step"]))
        else:
            count_train[visible_steps].append(row["error_step"])
    modes = {number: majority(labels) for number, labels in count_train.items()}
    any_error = {number: majority([label != 0 for label in labels]) for number, labels in count_train.items()}
    truth_steps = [label for _, label in count_test]
    count_only = {
        "input": "Number of visible numbered steps in the location prompt. Both lookups fit on the same problem-disjoint training partition as heldout_controls; unseen counts default to 0 / false.",
        "training_mode_by_count": modes, "training_binary_mode_by_count": any_error,
        "exact_step_on_holdout": report_score(truth_steps, [modes.get(n, 0) for n, _ in count_test]),
        "error_presence_on_holdout": report_score([v > 0 for v in truth_steps],
                                                  [any_error.get(n, False) for n, _ in count_test]),
    }
    settings = {"correctness": ("student_chat_solution", "is_error"),
                "location": ("student_solution", "error_step")}
    fit = [i for i, r in enumerate(raw) if not holdout(r["problem"])]
    test = [i for i, r in enumerate(raw) if holdout(r["problem"])]
    correction_parser = upstream("tasks/mistake_correction.py", "MistakeCorrectionTask.parse_response")
    copy = [correction_parser(None, correction[i]["student_chat_solution"]) for i in test]
    test_gold = [gold[i] for i in test]
    no_parse = sum(p is None for p in copy)
    correct_copy = sum(p is not None and abs(p - t) < 1e-6 for p, t in zip(copy, test_gold))
    evidence = {
        "raw_rows": len(raw), "error_category": counts(r["error_category"] for r in raw),
        "raw_incorrect_index_zero_based": counts(r["incorrect_index"] for r in raw),
        "raw_topic": counts(r["topic"] for r in raw),
        "incorrect_work_steps_shown": counts(map(len, steps)),
        "correct_work_steps_shown": counts(len(r["reference_solution"].split("\n")[:-1]) for r in raw),
        "gold_location_outside_visible_steps": {
            "n":len(bad), "source_row_indices":bad, "equal_to_dropped_final_answer":sum(
                raw[i]["incorrect_index"]==len(steps[i]) and
                norm(raw[i]["incorrect_step"])==norm(raw[i]["student_incorrect_solution"][-1]) for i in bad)},
        "exact_prompt_label_conflicts_location": {
            "key":"Exact (question, rendered student_solution), the two example-specific prompt fields",
            "n":len(location),"distinct":len(exact_groups),"conflicting_keys":len(conflicting),
            "rows_in_conflicting_keys":sum(map(len,conflicting)),"max_correct_for_input_only_function":max_correct,
            "max_micro_f1_for_input_only_function":max_correct/len(location),
            "conflict_groups": [
                [{"source_index":idx//2, "variant":"error" if idx%2==0 else "reference","target_step":v}
                 for idx,v in group] for group in conflicting]},
        "annotated_step_mismatch_with_in_bounds_index_normalized": [
            i for i in valid if norm(raw[i]["incorrect_step"]) != norm(steps[i][raw[i]["incorrect_index"]])],
        "normalized_problem": duplicates(norm(r["problem"]) for r in raw),
        "raw_source_final_student_answer_equals_reference_numeric": sum(
            correction_parser(None, r["student_incorrect_solution"][-1]) == t for r, t in zip(raw, gold)),
        "formatted_test_sizes": {k: len(v) for k, v in formatted.items()},
        "effective_labels": {"correctness": counts(target_correctness),
                             "location": counts(target_location), "correction_final_numeric": counts(gold)},
        "first_student_chat_and_reference_style": {
            typ: {"chars": lengths(len(r["student_chat_solution"]) for r in correctness if r["is_error"] == label),
                  "uses_first_person_I": sum(bool(re.search(r"\bI\b", r["student_chat_solution"]))
                                             for r in correctness if r["is_error"] == label)}
            for typ, label in (("error", True), ("reference", False))},
        "formatted_duplicates_and_conflicts": {}, "heldout_controls": {},
        "location_step_count_only": count_only,
        "always_yes_full_positive_f1": float(f1_score(target_correctness, [True]*len(correctness))),
        "always_zero_full_location": {method: float(f1_score(target_location, [0]*len(location), average=method))
                                      for method in ("micro", "macro", "weighted")},
        "always_zero_full_location_error_rows_correct": sum(r["error_step"] == 0 for r in correction),
        "order_artifact": {"hypothesis": "even 0-based row is an error, odd row is a reference",
                           "correct_full": sum(v == (i % 2 == 0) for i,v in enumerate(target_correctness)),
                           "n": len(correctness)},
        "source_target_visible_lengths": {
            "incorrect_work": lengths(len(r["student_solution"]) for r in correction),
            "reference_work": lengths(len(r["student_solution"]) for r in location if not r["is_error"]),
            "reference_step_error_distribution_on_error_rows": counts(r["error_step"] for r in correction)},
    }
    for name, rows, fields, label in [
        ("correctness", correctness, ("question","dialog_history","student_chat_solution"), "is_error"),
        ("location", location, ("question","student_solution"), "error_step"),
        ("correction", correction, ("question","dialog_history","student_chat_solution"), "reference_solution")]:
        evidence["formatted_duplicates_and_conflicts"][name] = {
            "normalized_input": duplicates(field_key(r, fields) for r in rows),
            "conflicting_distinct_input_keys": ambiguity(rows, fields, label), "fields": list(fields)}
    for task, (field, target) in settings.items():
        evidence["heldout_controls"][task] = step_probes(formatted[task], task, field, target)
    evidence["heldout_controls"]["correction"] = {
        "fit_rows":len(fit), "holdout_rows":len(test),
        "train_majority_final_numeric": majority(gold[i] for i in fit),
        "majority": report_score(test_gold, [majority(gold[i] for i in fit)] * len(test)),
        "echo_student_chat_via_native_parser": {"n":len(test),"unparsed":no_parse,
                                                "correct": correct_copy, "accuracy":correct_copy / len(test)}}
    return evidence


def dialog_key(row, prefix_only=True):
    turns = row["dialog_history"][:-1] if prefix_only else row["dialog_history"]
    return (norm(row["problem"]), tuple((t["user"], norm(t["text"])) for t in turns))


def bridge_summary(raw):
    as_question = upstream("tasks/scaffolding_generation.py", "_is_question")
    prefixes = [r["dialog_history"][:-1] for r in raw]
    targets = [r["dialog_history"][-1] for r in raw]
    key_targets = defaultdict(set)
    for r, t in zip(raw, targets):
        key_targets[dialog_key(r)].add(norm(t["text"]))
    controls = {}
    for name, predicate in (("all", lambda r: True), ("problem_present", lambda r: bool(r["problem"].strip())),
                            ("problem_blank", lambda r: not r["problem"].strip())):
        subset = [r for r in raw if predicate(r)]
        texts = [r["dialog_history"][-1]["text"] for r in subset]
        controls[name] = {
            "n":len(subset), "reference_is_question_count":sum(as_question(t) for t in texts),
            "reference_contains_question_mark":sum("?" in t for t in texts),
            "reference_ends_in_question_mark":sum(t.rstrip().endswith("?") for t in texts),
            "question_mark_count":counts(t.count("?") for t in texts),
            "question_marker_baseline_match": mean(as_question("?") for _ in subset),
            "declarative_baseline_match": mean(as_question("We can continue.") for _ in subset),
            "reference_response_characters":lengths(map(len, texts))}
    return {
        "rows":len(raw), "full_dialog_turn_counts":counts(len(r["dialog_history"]) for r in raw),
        "visible_turn_counts":counts(map(len, prefixes)), "visible_turns": lengths(map(len,prefixes)),
        "topic":counts(r["topic"] for r in raw), "target_user":counts(t["user"] for t in targets),
        "target_dialog_act":counts(t.get("dialog_act", "<missing>") for t in targets),
        "visible_last_user":counts(p[-1]["user"] if p else "<empty prefix>" for p in prefixes),
        "visible_empty_student_turn_rows": sum(any(t["user"]=="Student" and not t["text"].strip() for t in p)
                                              for p in prefixes),
        "blank_last_visible_student_rows": sum(bool(p) and p[-1]["user"]=="Student" and not p[-1]["text"].strip()
                                              for p in prefixes),
        "problem_blank_and_reference_NA": sum(not r["problem"].strip() and r["reference_solution"]=="N/A" for r in raw),
        "normalized_nonempty_problem": duplicates(norm(r["problem"]) for r in raw if r["problem"].strip()),
        "normalized_visible_input":duplicates(dialog_key(r) for r in raw),
        "normalized_full_dialog_with_problem":duplicates(dialog_key(r, False) for r in raw),
        "conflicting_distinct_visible_input_keys":sum(len(v)>1 for v in key_targets.values()),
        "reference_already_present_verbatim_normalized_earlier_turn":sum(
            bool(norm(t["text"])) and any(norm(t["text"])==norm(s["text"]) for s in p)
            for t,p in zip(targets,prefixes)),
        "lengths_visible_dialog_chars": lengths(len("\n".join(t["user"]+": "+t["text"] for t in p)) for p in prefixes),
        "format_controls_upstream_match":controls,
    }


def gsm_summary(packs):
    extract = upstream("tasks/extraction.py", "extract_ground_truth_questions")
    gsm_parser = upstream("tasks/gsm8k.py", "GSM8K.parse_response")
    socratic_score = upstream("tasks/socratic_questioning.py", "SocraticQuestioningTask.compute_metrics",
                                       extract_ground_truth_questions=extract, sacrebleu=sacrebleu)
    out = {}
    for config in ("main", "socratic"):
        train = packs["gsm8k-"+config+"-train"]
        test = packs["gsm8k-"+config+"-test"]
        for split, rows in (("train",train), ("test",test)):
            name = "gsm8k-"+config+"-"+split
            finals = [r["answer"].split("### ")[-1].replace(",","").strip() for r in rows]
            out[name] = {"n":len(rows), "normalized_questions": duplicates(norm(r["question"]) for r in rows),
                         "final_answer_raw_numeric_labels": counts(finals)}
            if config == "socratic":
                ref_sets = [extract(r["answer"]) for r in rows]
                out[name].update({
                    "reference_question_counts":counts(map(len,ref_sets)),
                    "no_extracted_reference_source_indices":[i for i, qs in enumerate(ref_sets) if not qs],
                    "repeated_normalized_reference_question_within_row":sum(
                        len({norm(q) for q in qs}) < len(qs) for qs in ref_sets),
                    "rows_with_at_least_one_ref_question_as_problem_substring":sum(
                        any(norm(q) in norm(r["question"]) for q in qs if norm(q)) for qs,r in zip(ref_sets,rows)),
                    "reference_question_chars":lengths(len(q) for qs in ref_sets for q in qs)})
        if config == "main":
            labels = [float(r["answer"].split("### ")[-1].replace(",","").strip()) for r in train]
            truth = [float(r["answer"].split("### ")[-1].replace(",","").strip()) for r in test]
            pred = [gsm_parser(None,r["question"]) for r in test]
            num_correct = sum(p is not None and abs(float(p)-t) < 1e-6 for p,t in zip(pred,truth))
            out["solving_controls"] = {
                "train_majority_final_numeric":majority(labels),
                "train_majority_on_test": report_score(truth,[majority(labels)]*len(truth)),
                "echo_entire_question_native_last_number": {
                    "n":len(test),"unparsed":pred.count(None),"correct":num_correct,"accuracy":num_correct/len(test)}}
        else:
            # The final interrogative sentence is selected by punctuation, without access to gold.
            copied = [[re.split(r"(?<=[.!?])\s+",r["question"].strip())[-1]] for r in test]
            root_questions = [q for r in train for q in extract(r["answer"])]
            frequent = majority(root_questions)
            target = [r["answer"] for r in test]
            controls = {}
            with open(os.devnull,"w") as quiet, redirect_stdout(quiet):
                for label, p in (("train_most_frequent_reference_question",[[frequent]]*len(test)),
                                 ("copy_last_problem_sentence",copied),
                                 ("constant_generic_question",[["What do you think?"]]*len(test))):
                    controls[label] = socratic_score(None,p,target)
            out["socratic_controls"] = {"test_rows":len(test), "train_most_frequent_reference_question":frequent,
                                        "native_metrics":controls}
    return out


def cross_checks(packs, configs):
    problem = {name: [norm(r.get("problem", r.get("question",""))) for r in rows] for name,rows in packs.items()}
    pairs = {}
    for left, right in combinations(sorted(packs), 2):
        pairs[left+" | "+right] = overlap(filter(None,problem[left]), filter(None,problem[right]))
    dialogs = ["stepverify-default-train","mathdial_bridge","mathdial_bridge_hard"]
    same_context, same_full = {}, {}
    for a,b in combinations(dialogs,2):
        same_context[a+" | "+b] = overlap([dialog_key(r) for r in packs[a]], [dialog_key(r) for r in packs[b]])
        same_full[a+" | "+b] = overlap([dialog_key(r,False) for r in packs[a]], [dialog_key(r,False) for r in packs[b]])
    examples = {}
    for cfg in configs.values():
        demos = re.findall(r"^(?:Question|Problem): (.+)$", cfg["few_shot_samples"] or "", re.M)
        exact = []
        for demo in demos:
            match = {k: [i for i,q in enumerate(questions) if norm(demo)==q] for k,questions in problem.items()}
            exact.append({"demo_problem":demo,"equal_normalized_problem_indices":{k:v for k,v in match.items() if v}})
        if exact:
            examples[cfg["name"]] = exact
    soc = packs["gsm8k-socratic-test"]
    demo = configs["socratic_questioning"]["few_shot_samples"]
    extract = upstream("tasks/extraction.py", "extract_ground_truth_questions")
    soc_refs = [extract(r["answer"]) for r in soc]
    all_ref_leak = [i for i,qs in enumerate(soc_refs) if qs and all(q in demo for q in qs)]
    return {"nonempty_normalized_problem_overlap_unique_and_rows":pairs,
            "normalized_problem_plus_complete_visible_dialog_overlap":same_context,
            "normalized_problem_plus_full_dialog_including_target_overlap":same_full,
            "few_shot_exact_problem_match_by_source_indices":examples,
            "socratic_test_all_extracted_questions_verbatim_in_few_shot_source_indices":all_ref_leak,
            "main_and_socratic_equal_question_at_same_position": {
                split:sum(norm(a["question"])==norm(b["question"]) for a,b in zip(
                    packs["gsm8k-main-"+split],packs["gsm8k-socratic-"+split],strict=True))
                for split in ("train","test")}}


def bridge_loader_check(slug, config):
    """Execute upstream train/test assignments and local JSON loader without API imports."""
    classes = {"scaffolding_generation":"ScaffoldingGeneration",
               "scaffolding_generation_hard":"ScaffoldingGeneretionHard",
               "pedagogy_following":"PedagogyFollowing", "pedagogy_following_hard":"PedagogyFollowingHard"}
    read = upstream("dataloaders/mathbridge.py", "MathBridge.load", json=json)
    init = upstream("dataloaders/mathbridge.py", "MathBridge.__init__")
    bridge = type("MathBridge", (), {"__init__":init, "load":read})
    load = upstream(f"tasks/{slug}.py", classes[slug]+"._load_dataset", MathBridge=bridge)
    task = SimpleNamespace(config=SimpleNamespace(dataset_path=str(UPSTREAM/config["dataset_path"])))
    load(task)
    train = upstream("tasks/base.py", "Task.get_train_examples")(task)
    test = upstream("tasks/base.py", "Task.get_test_examples")(task)
    return {"train_rows":len(train), "test_rows":len(test), "all_rows_equal_in_order":train==test,
            "train_and_test_are_distinct_list_objects":task.train_dataset is not task.test_dataset}


def main():
    commit = subprocess.check_output(["git", "-C", str(UPSTREAM), "rev-parse", "HEAD"], text=True).strip()
    if commit != COMMIT:
        raise ValueError(f"Unexpected upstream commit {commit}")
    files = dict(sorted((p.stem,p) for p in DECODED.glob("*.jsonl")))
    files = {k:v for k,v in files.items() if k.startswith(("gsm8k-","stepverify-"))}
    assert set(files) == {f"gsm8k-{c}-{s}" for c in ("main","socratic") for s in ("train","test")} | {"stepverify-default-train"}
    for name in ("mathdial_bridge","mathdial_bridge_hard"):
        files[name]=UPSTREAM/"datasets"/(name+".json")
    packs = {name:local_rows(path) for name,path in files.items()}
    configs = {p.stem:yaml.safe_load(p.read_text()) for p in sorted((UPSTREAM/"configs").glob("*.yaml"))}
    totals = {}
    metrics = {
        "problem_solving":["accuracy_strict-match","accuracy_flexible-extract"],
        "socratic_questioning":["bleu","avg_questions"], "solution_correctness":["accuracy","precision","recall","f1"],
        "mistake_location":["f1_micro","f1_macro","f1_weighted"],"mistake_correction":["accuracy"]}
    for slug,cfg in configs.items():
        name = cfg["name"]
        def source(split):
            if cfg["dataset_path"].startswith("datasets/"):
                return Path(cfg["dataset_path"]).stem
            return f"{cfg['dataset_path'].split('/')[-1]}-{cfg['dataset_name']}-{cfg[split]}"
        train,test = [source(x) for x in ("training_split","test_split")]
        factor = 2 if name in ("mistake_location","solution_correctness") else 1
        totals[slug] = {
            "name":name,"config_path":str((UPSTREAM/"configs"/(slug+".yaml")).relative_to(ROOT)),
            "dataset_path":cfg["dataset_path"], "config":cfg["dataset_name"],
            "train_split_as_configured":cfg["training_split"],"test_split_as_configured":cfg["test_split"],
            "actual_train_source":train,"actual_eval_source":test,"same_source_train_and_eval":train==test,
            "loader_training_examples":len(packs[train])*factor,"loader_evaluation_examples":len(packs[test])*factor,
            "generation_template_fields":sorted(set(re.findall(r"{{\s*(\w+)\s*}}",cfg["system_prompt"]))),
            "ground_truth_template":cfg["ground_truth_format"],
            "main_py_metrics":metrics.get(name,["match"]),
            "separate_reward_script":name.startswith(("pedagogy_","scaffolding_"))}
        if name.startswith(("pedagogy_","scaffolding_")):
            measured = bridge_loader_check(slug, cfg)
            assert measured["all_rows_equal_in_order"]
            assert measured["train_rows"] == totals[slug]["loader_training_examples"]
            assert measured["test_rows"] == totals[slug]["loader_evaluation_examples"]
            totals[slug]["executed_upstream_local_loader"] = measured
    out = {
        "upstream_commit":commit,
        "methods":{
            "environment":"Offline; no LLM-generated outputs, API calls or reward model scores in these checks.",
            "indices":"Zero-based source row indices, prior to StepVerify pair expansion; rendered step labels are 1-based with 0 for no error.",
            "raw_schema":"Counts of occurrences for each field path and Python type; nested turns/lists count elements, not rows. Empty means null, blank/whitespace-only string or empty list.",
            "lengths":"Python Unicode code points for strings, element counts for lists. Percentiles use nearest rank ceil(p*n), means are arithmetic.",
            "identity":"Exact rows use sorted-key compact JSON. Normalized strings use Unicode NFKC, casefold and collapsed whitespace. Nonempty problem overlaps exclude blanks, complete-dialog overlaps include blank-problem rows via role/text turns. Counts are exact under these keys; near duplicates and model-training contamination are unmeasured.",
            "bridge_prefix":"Whole dialog minus its final reference teacher entry. The prefix key includes the problem and all role/text pairs; excludes reference, topic and dialog-act metadata.",
            "holdout":f"StepVerify style-only probes use disjoint normalized problem groups. Holdout if first 8 SHA256 bytes of '{HOLDOUT_SEED}' + NUL + normalized problem, big-endian integer mod 5 == 0. Remaining problems fit the probe. Fit and holdout use both paired variants. Diagnostic internal holdout of release train.",
            "length_stump":"Select the character-count split maximizing correct training predictions; ties use the smallest threshold. Predict each side's training-majority target.",
            "format_lookup":"Predict training-majority label for the exact vector of surface flags: token I (case sensitive), <<, token think (case insensitive), ?, $, =, actual newline. Unknown vectors take training majority; majority ties select smallest label. All features read only the rendered student text for that subtask.",
            "native_controls":"Offline scoring on real examples. Socratic controls execute upstream compute_metrics and reference extractor under sacrebleu " + sacrebleu.__version__ + ". Bridge controls execute its question heuristic only. StepVerify holdout scores use sklearn. Numeric accuracy uses upstream target formatting/reader. These controls do not measure a language model.",
            "few_shot_scope":"Exact normalized problem match and entire Socratic gold question string search in static shots; these checks miss paraphrases. Repeated problems across tasks indicate dependence, not necessarily an identical prompt."
        },
        "task_effective_splits_and_targets":totals,
        "sources":{name:raw_profile(rows,files[name]) for name,rows in packs.items()},
        "stepverify":step_summary(packs["stepverify-default-train"]),
        "mathdialbridge":{k:bridge_summary(packs[k]) for k in ("mathdial_bridge","mathdial_bridge_hard")},
        "gsm8k":gsm_summary(packs), "cross_source_checks":cross_checks(packs,configs)}
    dest = AUDIT/"stats.json"
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False, allow_nan=False)+"\n")
    print(f"{dest}  {digest(dest)}")


if __name__ == "__main__":
    main()
