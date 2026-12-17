"""Recompute the complete Route 0 audit from local snapshots. No network or inference."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

AUDIT = Path(__file__).resolve().parents[1]
WORK = AUDIT.parents[1]
REPO = WORK / "third_party/MathTutorBench"
DATA = AUDIT / "data"
ENV = dict(os. environ, PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1", HF_DATASETS_OFFLINE="1")
legacy = WORK / f"audit/longtutor/.venv/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
if legacy.is_dir():
    ENV["PYTHONPATH"] = os.pathsep.join([str(legacy), ENV.get("PYTHONPATH", "")]).rstrip(os.pathsep)


def run(name, *args):
    cmd = [sys.executable, "-B", str(AUDIT / "scripts" / name), *args]
    return subprocess.check_output(cmd, env=ENV)


def read(path):
    return json.loads(path.read_bytes())


def main():
    run("fetch_artifacts.py", "--offline")
    run("preferences.py")
    scorer = run("scorer_checks.py")
    (DATA / "scorer_checks.json").write_bytes(scorer)
    run("freeze_pilot.py")
    print(run("run_pilot.py", "--check").decode().strip())
    run("inspect_datasets.py")
    stats = read(AUDIT / "stats.json")
    rendered_examples = run("examples.py").decode()
    report = AUDIT / "ROUTE0_AUDIT.md"
    if rendered_examples.strip() not in report.read_text():
        raise ValueError("Report's seven examples differ from the release rendering.")
    result = {"artifact_revisions_and_sizes": read(DATA / "sources.json"),
              "native_scorer_checks": json.loads(scorer),
              "reward_preference_audit": read(DATA / "preferences.json"),
              "frozen_pilot": read(DATA / "pilot.json")}
    stats |= result
    stats["total_task_evaluations"] = sum(task["loader_evaluation_examples"]
                                          for task in stats["task_effective_splits_and_targets"].values())
    stats["manual_label_review"] = {
        "StepVerify/default/train:115": {"native_first_error": 1, "audit_reading_first_error": 3,
            "reason":"95 cents is 19 nickels. Step 3 doubles a count of nickels and calls it cents."},
        "StepVerify/default/train:307": {"native_first_error": 2, "audit_reading_first_error": 1,
            "reason":"The first displayed step states 250 x 2 = 2000.",
            "pilot_treatment":"Retain native labels and additionally score the other 38 location items."}}
    stats["paper_comparators"] = {
        "source":"data/2025.emnlp-main.11.pdf",
        "table_3_final_reward_pair_accuracy_reported":0.84,
        "table_4_Qwen2.5-Math-7B-Instruct":dict(zip(
            ("problem_solving","socratic_questioning","student_solution_correctness","mistake_location",
             "mistake_correction","scaffolding_generation","pedagogy_following","scaffolding_generation_hard",
             "pedagogy_following_hard"), (0.88,0.35,0.43,0.47,0.49,0.06,0.07,0.05,0.05))),
        "status":"Published rows read from the pinned PDF, not inference results from this audit."}
    assert stats["stepverify"]["exact_prompt_label_conflicts_location"]["max_correct_for_input_only_function"] == (
        stats["native_scorer_checks"]["location_native_prompt_consistency"]["fixed_output_per_prompt_best_possible_correct"])
    env = dict(ENV, GIT_OPTIONAL_LOCKS="0")
    assert subprocess.check_output(["git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=all"], env=env) == b""
    stats["execution"] = {"paid_llm_api_calls":0, "paid_llm_api_spend_usd":0,
                          "candidate_generations":0,"reward_model_forwards":0,
                          "git_worktree_clean_at_audit":True, "examples_verified":7,
                          "stage":"Offline Route 0 inspection. Pilot inputs and scorer controls verified. Inference pending."}
    index = DATA / "file_inventory.txt"
    # File names only. Avoid following third-party Python interpreter symlinks.
    files = set()
    for base in [REPO, AUDIT]:
        for path in base.rglob("*"):
            if path.is_symlink() or path.is_file():
                relative = path.relative_to(WORK)
                if base == AUDIT and (relative.parts[2:3] == ("pilot",) or
                        relative.parts[2:4] in [("data", "hf-cache"), ("data", "runtime-cache")]):
                    continue
                files.add(str(relative))
    files.add(str(index.relative_to(WORK)))
    index.write_text("\n".join(sorted(files))+"\n")
    summary = {}
    for category, prefix in [("clean_clone","third_party/"),("audit_environment","audit/mathtutorbench/.venv/"),
                             ("scripts","audit/mathtutorbench/scripts/"),("data","audit/mathtutorbench/data/")]:
        summary[category] = sum(x.startswith(prefix) for x in files)
    stats["file_inventory"] = {"path":str(index.relative_to(WORK)),"file_and_symlink_entries":len(files),
                               "by_directory":summary,"sha256":sha256(index.read_bytes()).hexdigest()}
    path = AUDIT / "stats.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(stats, indent=2, ensure_ascii=False, allow_nan=False)+"\n")
    tmp.replace(path)
    print(f"Verified offline report and stats. {len(files)} file/symlink entries in {index.name}.")


if __name__ == "__main__":
    main()
