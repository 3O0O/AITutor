"""Probe the pinned upstream scoring functions on controlled inputs, without an LLM.

Print JSON to standard output. Requires scikit-learn, Jinja2, PyYAML and sacrebleu==2.5.1.
Uses the original function bodies in isolation so these probes need neither the
candidate provider nor the torch/Transformers and Hugging Face loading stacks.
"""

from __future__ import annotations

import __future__
import ast
import contextlib
import hashlib
import importlib.metadata
import io
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

import sacrebleu
import jinja2
import yaml
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score


ROOT = Path(__file__).resolve().parents[3] / "third_party" / "MathTutorBench"
COMMIT = "6faed173ec2bef55cb899b2a3e0f93982f9cb176"
AUDIT = Path(__file__).resolve().parents[1]


def upstream(relative_path, qualified_name, **dependencies):
    path = ROOT / relative_path
    tree = ast.parse(path.read_text())
    scope = tree.body
    for name in qualified_name.split("."):
        node = next(node for node in scope if getattr(node, "name", None) == name)
        scope = node.body
    if not isinstance(node, ast.FunctionDef) or node.decorator_list:
        raise ValueError(f"Unexpected definition of {qualified_name} in {path}")
    module = ast.Module(body=[node], type_ignores=[])
    namespace = {"re": re, **dependencies}
    exec(compile(module, str(path), "exec", flags=__future__.annotations.compiler_flag), namespace)
    return namespace[node.name]


def location_prompt_conflicts():
    raw_path = AUDIT / "data/stepverify/stepverify.json"
    raw = json.loads(raw_path.read_bytes())
    config = yaml.safe_load((ROOT / "configs/mistake_location.yaml").read_text())
    format_rows = upstream("tasks/mistake_location.py", "MistakeLocationTask._format_dataset")
    render = upstream("tasks/base.py", "Task.get_system_prompt", jinja2=jinja2)
    task = SimpleNamespace(config=SimpleNamespace(**config))
    groups = defaultdict(list)
    unavailable = []
    for raw_index, row in enumerate(raw):
        for variant in format_rows(None, [row]):
            variant["shots"] = config["few_shot_samples"]
            prompt = render(task, variant)
            label = variant["error_step"]
            if label > len(row["student_incorrect_solution"]) - 1:
                unavailable.append(raw_index)
            groups[prompt].append({"raw_index": raw_index, "label": label})
    conflicts = {}
    majority_correct = 0
    for prompt, records in groups.items():
        counts = Counter(e["label"] for e in records)
        majority_correct += max(counts.values())
        if len(counts) > 1:
            conflicts[hashlib.sha256(prompt.encode()).hexdigest()] = records
    n = sum(len(items) for items in groups.values())
    return {"raw_rows_file_sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
            "key": "Exact upstream rendered prompt including shots, with no normalization.",
            "evaluated_rows": n, "distinct_prompts": len(groups), "conflicting_prompts": len(conflicts),
            "rows_in_conflicting_groups": sum(len(v) for v in conflicts.values()),
            "fixed_output_per_prompt_best_possible_correct": majority_correct,
            "fixed_output_per_prompt_best_possible_micro_f1": majority_correct / n,
            "gold_beyond_visible_step_count_error_rows_zero_based": unavailable,
            "conflicts_by_rendered_prompt_sha256": conflicts}


def probes():
    revision = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    if revision != COMMIT:
        raise RuntimeError(f"Unexpected upstream revision {revision}")
    gsm = "tasks/gsm8k.py"
    parse_gsm = upstream(gsm, "GSM8K.parse_response")
    score_gsm = upstream(gsm, "GSM8K.compute_metrics")
    correctness = "tasks/solution_correctness.py"
    parse_error = upstream(correctness, "SolutionCorrectnessTask.parse_response")
    score_error = upstream(correctness, "SolutionCorrectnessTask.compute_metrics",
                           accuracy_score=accuracy_score, f1_score=f1_score,
                           precision_score=precision_score, recall_score=recall_score)
    error_task = SimpleNamespace(parse_response=lambda answer: parse_error(None, answer))
    location = "tasks/mistake_location.py"
    parse_location = upstream(location, "MistakeLocationTask.parse_response")
    score_location = upstream(location, "MistakeLocationTask.compute_metrics", f1_score=f1_score)
    correction = "tasks/mistake_correction.py"
    parse_correction = upstream(correction, "MistakeCorrectionTask.parse_response")
    extract = upstream("tasks/extraction.py", "extract_ground_truth_questions")
    socratic = "tasks/socratic_questioning.py"
    parse_questions = upstream(socratic, "SocraticQuestioningTask.parse_response")
    score_questions = upstream(socratic, "SocraticQuestioningTask.compute_metrics",
                               extract_ground_truth_questions=extract, sacrebleu=sacrebleu)
    # The two exact questions and full gold chain appear in a release test fixture.
    test_file = ROOT / "tests/test_socratic_questioning.py"
    assignments = (n for n in ast.walk(ast.parse(test_file.read_text())) if isinstance(n, ast.Assign))
    example = next(n.value.value for n in assignments if n.targets[0].id == "input_answer")
    references = extract(example)
    scaff = "tasks/scaffolding_generation.py"
    is_question = upstream(scaff, "_is_question")
    score_scaff = upstream(scaff, "ScaffoldingGeneration.compute_metrics", _is_question=is_question)
    bridge_file = ROOT / "datasets/mathdial_bridge.json"
    bridge = upstream("dataloaders/mathbridge.py", "MathBridge.load", json=json)
    first = bridge(SimpleNamespace(file_path=bridge_file))[0]
    rm_file = "reward_model/compute_scaffolding_score.py"
    # Read the actual constant used by the RM when building its messages.
    rm_tree = ast.parse((ROOT / rm_file).read_text())
    rm_prompt = next(ast.literal_eval(n.value) for n in rm_tree.body if isinstance(n, ast.Assign)
                     and getattr(n.targets[0], "id", "") == "SYSTEM_PROMPT")
    format_conv = upstream(rm_file, "PreferenceDataLoader._format_conversation", SYSTEM_PROMPT=rm_prompt)
    format_dataset = upstream(rm_file, "PreferenceDataLoader._format_dataset")
    pair = {"problem": first["question"], "reference_solution": first["reference_solution"],
            "dialog_history": first["conversation_json"], "ground_truth_response": first["ground_truth_response"],
            "generated_teacher_utterance": "?"}
    loader = SimpleNamespace(raw_data=[pair], _format_conversation=lambda item, response: format_conv(None, item, response))
    messages = loader._format_conversation(pair, "?")
    try:
        format_dataset(loader)
    except IndexError as e:
        one_item_error = f"{type(e).__name__}: {e}"
    else:
        raise AssertionError("Expected the upstream index-10 diagnostic to reject one row")
    always_error = [parse_error(None, "")] * 2
    no_location = [parse_location(None, "")] * 2
    with contextlib.redirect_stdout(io.StringIO()):
        cases = {
            "problem_solving": {
                "parsed": {s: parse_gsm(None, s) for s in ["#### 1,200", "Final answer: 12. Check step 2.", ""]},
                "metrics_for_target_1200_and_output_comma_1200": score_gsm(None, [parse_gsm(None, "1,200")], ["1200"]),
            },
            "solution_correctness": {
                "parsed_error_flags": {s: parse_error(None, s) for s in ["", "yesterday", "no yes", "unknown"]},
                "empty_output_one_positive_one_negative": score_error(error_task, always_error, ["Yes", "No"]),
            },
            "mistake_location": {
                "parsed_step": {s: parse_location(None, s) for s in ["", "-1", "Step 1 is fine. Step 3 is wrong."]},
                "empty_output_one_positive_one_negative": score_location(None, no_location, [3, 0]),
            },
            "mistake_correction": {
                "parsed": {s: parse_correction(None, s) for s in ["Final Answer: $1,200", "Final answer: 12. Check step 2.",
                                                                  "Final Answer: 12. Check step 2.", "Final Answer: 3/4", ""]},
            },
            "socratic": {
                "gold_fixture": "tests/test_socratic_questioning.py:10",
                "n_reference_questions": len(references),
                "one_gold_question_only": score_questions(None, [parse_questions(None, references[0])], [example]),
                "all_gold_questions_on_one_line": score_questions(None, [parse_questions(None, " ".join(references))], [example]),
            },
            "bridge": {
                "unrelated_question_marker_only": score_scaff(None, ["?"], [first["ground_truth_response"]["text"]]),
                "unrelated_question_word_only": score_scaff(None, ["could"], [first["ground_truth_response"]["text"]]),
                "rm_formatted_single_record": {
                    "system_prompt": rm_prompt, "role_sequence": [m["role"] for m in messages],
                    "reference_solution_in_rm_inputs": first["reference_solution"] in messages[1]["content"],
                    "one_item_formatter_error": one_item_error,
                },
            },
        }
    source_files = [gsm, correctness, location, correction, socratic, scaff, rm_file, "tasks/extraction.py",
                    "dataloaders/mathbridge.py", "tests/test_socratic_questioning.py",
                    "configs/mistake_location.yaml", "tasks/base.py"]
    return {"git_revision": revision, "method": "Executed isolated original Python function bodies on controlled inputs.",
            "packages": {name: importlib.metadata.version(name) for name in ["sacrebleu", "scikit-learn", "jinja2", "PyYAML"]},
            "sources_sha256": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in source_files},
            "location_native_prompt_consistency": location_prompt_conflicts(), "probes": cases}


if __name__ == "__main__":
    print(json.dumps(probes(), sort_keys=True, indent=2, ensure_ascii=False))
