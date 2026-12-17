"""Rebuild the Stage 3 audit from frozen inputs, offline unit tests and CLI dry runs."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import stage3_gate as sg

AUDIT = Path(__file__).resolve().parents[1]
ROOT = AUDIT.parents[1]
FROZEN = AUDIT / "frozen"
SCRIPTS = AUDIT / "scripts"
ARMS = ("B0", "R2", "M2-v1.0", "M2-soft", "M2-no-provenance", "M2-td-pe-swap")
CODES = ("RF", "CG", "PE", "TD")
NAMES = ("S1-RandomForest", "S1-Tree d=3", "S2-AuditedRules", "S2-LearnedGate")
# Fingerprints taken before producing Stage 3 files, including file mtimes and symlink targets.
PROTECTED = {
    "audit/longtutor/frozen": (6, "ce7f93f1515cc1d64b64e915363451be6dab38d5edf955785aa660fafbad3f2d"),
    "audit/longtutor/scripts": (16, "d18d485b3ef8cf299faf5e71068a0749a0fd67c71d8b8264ea67cbba68661132"),
    "audit/longtutor/runs": (431, "e705207eeb6972432988f265238348f441f583645191405875ea992d87c71246"),
}


def protect():
    from audit_diagnosis_separability import protected_inventory
    results = {}
    for folder, (expected_n, expected_digest) in PROTECTED.items():
        h, n = hashlib.sha256(), 0
        for p in sorted((ROOT / folder).rglob("*")):
            if (p.is_dir() and not p.is_symlink()) or (p.parent == SCRIPTS and "stage3" in p.name):
                continue
            if folder.endswith("/frozen") and p.relative_to(FROZEN).parts[0].startswith(("s2_", "stage3_")):
                continue
            st = p.lstat()
            h.update(f"{p.relative_to(ROOT).as_posix()}:{st.st_mode}:{st.st_mtime_ns}:".encode())
            h.update(str(p.readlink()).encode() if p.is_symlink() else hashlib.sha256(p.read_bytes()).digest())
            n += 1
        results[folder] = {"files": n, "before_sha256": expected_digest, "after_sha256": h.hexdigest(),
                           "matches_preparation_snapshot": (n, h.hexdigest()) == (expected_n, expected_digest)}
    upstream = "third_party/LongTutor"
    previous = json.loads((AUDIT / "diagnosis_separability_audit.json").read_bytes())
    before = previous["verification"]["protected_directories"][upstream]
    after = protected_inventory()[upstream]
    results[upstream] = {"files": after["regular_files"], "before": before, "after": after,
                         "reference": "archived diagnosis separability audit",
                         "matches_preparation_snapshot": before == after}
    return results


def cli(*args):
    result = subprocess.run([sys.executable, "-B", *map(str, args)], capture_output=True,
                            encoding="utf-8", cwd=ROOT, env={**os. environ, "GIT_OPTIONAL_LOCKS": "0"})
    if result.returncode:
        raise RuntimeError(f"Offline command failed {args}\n{result.stderr}\n{result.stdout}")
    return result


def plan(arm):
    split = "dev30" if arm == "M2-dev30-teach-check" else "stage3_holdout"
    return json.loads(cli(SCRIPTS / "run_stage3_longtutor.py", "--dry-run", "--arm", arm,
                          "--split", split).stdout)


def table(headers, rows):
    return "\n".join("| " + " | ".join(map(str, row)) + " |" for row in [headers, ["---"] * len(headers), *rows])


def fraction(stat):
    return f"{stat['count']}/{stat['n']}"


def _completed_holdout_runs(runs_dir, run_dirs, scores):
    from run_stage3_longtutor import (base, eligible_source, read_artifact, require, sha,
                                     source_skips_task1, verify_complete)

    split = "stage3_holdout"
    keys = [row["_key"] for row in scores["episodes"][split]]
    keys_sha = base.digest(keys)
    inputs = {name: digest for name, digest in scores["input_sha256"].items() if name.startswith(split + ".")}
    gates = {"learned_gate": base.digest(sg.load_gate()), "audited_rules": None}
    selected = {}
    paths = run_dirs or sorted(marker.parent for marker in Path(runs_dir).glob("*/COMPLETE"))
    for path in map(Path, paths):
        if not run_dirs and not (path / "protocol.json").is_file():
            continue  # Older run formats may share the artifact directory.
        require((path / "COMPLETE").is_file() and (path / "protocol.json").is_file(),
                f"Expected a completed Stage 3 run at {path}")
        protocol = read_artifact(path / "protocol.json")
        if protocol.get("mode") in ("cross_judge", "grade_external"):
            require(not run_dirs, f"Compare independent judge outputs with --agreement-report: {path}")
            continue
        if protocol.get("split") != split:
            require(not run_dirs, f"Selected run does not use {split}: {path}")
            continue
        arm = protocol.get("arm")
        require(arm in ARMS, f"Unsupported holdout arm at {path}")
        require(arm not in selected, f"Multiple completed {arm} runs. Select one per arm with --report-runs.")
        require(protocol.get("keys_sha256") == keys_sha and protocol.get("inputs_sha256") == inputs,
                f"{arm} protocol differs from the frozen holdout population")
        require(protocol.get("gate_mode") in gates and "gate_sha256" in protocol
                and protocol["gate_sha256"] == gates[protocol["gate_mode"]],
                f"{arm} protocol differs from the frozen gate")
        require(all(isinstance(protocol.get(k), str) and protocol[k] for k in ("tutor_model", "judge_model")),
                f"Missing tutor or judge model in {arm} protocol")
        records = base.keyed_rows(path / "records.jsonl")
        verify_complete(path, len(records))
        summary = read_artifact(path / "summary.json")
        skipped = source_skips_task1(protocol, summary)
        require(not skipped or arm.startswith("M2-"), f"{arm} cannot skip Task 1")
        require(all(r["grade"]["_key"] == r["prediction"]["_key"] == key for key, r in records.items()),
                f"{arm} export has an unaligned prediction or grade")
        require(all(r["grade"].get("task1_skipped", False) is skipped for r in records.values()),
                f"{arm} Task 1 grades disagree with its protocol")
        selected[arm] = ({"directory": str(path), "protocol_sha256": sha(path / "protocol.json"),
                          "source_sha256": protocol.get("source_sha256"), "skip_task1": skipped,
                          "gate_mode": protocol["gate_mode"], "tutor_model": protocol["tutor_model"],
                          "judge_model": protocol["judge_model"]}, records)
    required = ("B0", "M2-v1.0", "M2-no-provenance", "M2-td-pe-swap")
    missing = [arm for arm in required if arm not in selected]
    require(not missing, f"Missing completed holdout runs: {', '.join(missing)}")
    source_info, source = selected["M2-v1.0"]
    source_sha = base.digest(source)
    for arm, (info, records) in selected.items():
        expected = set(keys)
        if arm in ("M2-no-provenance", "M2-td-pe-swap"):
            require(info["source_sha256"] == source_sha and info["skip_task1"] == source_info["skip_task1"]
                    and info["gate_mode"] == source_info["gate_mode"],
                    f"{arm} does not match the selected M2-v1.0 source")
            if arm == "M2-td-pe-swap":
                expected = {key for key, row in source.items() if eligible_source(row)}
        require(records.keys() == expected, f"{arm} export keys differ from its holdout population")
    return selected


def _comparison_row(n, skipped=False):
    return {"n": n, "task1_skipped": skipped, "memory_acc": None, "diagnosis_acc": None,
            "diagnosis_macro_f1": None, "official_diagnosis_acc": None, "teaching_four_dimension_mean": None}


def _graded_slice(arm, info, records, keys):
    from baseline_summary import _confusion, _teaching_means

    grades = [records[key]["grade"] for key in keys if key in records]
    n = len(grades)
    row = _comparison_row(n, info["skip_task1"])
    if not n:
        return row
    row["teaching_four_dimension_mean"] = _teaching_means(grades)["paper_four_dimension_mean"]
    if arm == "M2-td-pe-swap":
        return row  # Only teaching is evaluated after the diagnosis intervention.
    if not info["skip_task1"]:
        correct = sum(sum(g["memory_correct"]) for g in grades)
        row["memory_acc"] = correct / sum(len(g["memory_correct"]) for g in grades)
    classes = _confusion(grades)["per_class"]
    row.update(diagnosis_acc=sum(g["diagnosis_gold"] == g["diagnosis_pred"] for g in grades) / n,
               diagnosis_macro_f1=sum(classes[code]["f1"] for code in CODES) / len(CODES),
               official_diagnosis_acc=sum(g["diagnosis_correct"] for g in grades) / n)
    return row


def _comparison_table(rows):
    def number(value):
        return "—" if value is None else f"{value:.4f}"

    cells = []
    for arm, row in rows.items():
        memory = "skipped" if row["task1_skipped"] else number(row["memory_acc"])
        cells.append([arm, row["n"], memory, number(row["diagnosis_acc"]), number(row["diagnosis_macro_f1"]),
                      number(row["official_diagnosis_acc"]), number(row["teaching_four_dimension_mean"])])
    return table(("Arm", "Episodes", "Task 1 memory accuracy", "Exact diagnosis accuracy", "Diagnosis macro-F1",
                  "Official diagnosis accuracy", "Teaching mean"), cells)


def write_holdout_comparison(runs_dir, report_dir, run_dirs=None):
    """Join completed Stage 3 exports to the frozen S1/S2 holdout scores without invoking a model."""
    from run_rivals_dev30 import atomic_text

    scores = sg.offline_report()
    split = "stage3_holdout"
    runs = _completed_holdout_runs(runs_dir, run_dirs, scores)
    arms = [arm for arm in ("B0", *NAMES, *ARMS[1:]) if arm in runs or arm in NAMES]
    report = {"split": split, "runs": {arm: info for arm, (info, _) in runs.items()},
              "zero_llm_scoring": scores["zero_llm_scoring"], "slices": {}}
    markdown = ["# Stage 3 holdout comparison",
                "Task 1 gives the fraction of memory questions accepted by the official grader. "
                "Exact diagnosis accuracy and macro-F1 use the four diagnosis classes. Official diagnosis "
                "accuracy also includes accepted semantic matches. Teaching is the mean of the four "
                "official dimensions on a 1–5 scale.",
                scores["zero_llm_scoring"],
                "S1 and S2 score diagnosis only. The TD/PE swap scores teaching on source episodes with "
                "an eligible anchor. Each row gives the number of episodes used for that arm and slice."]
    for name in ("all", "clean", "unseen_qid"):
        keys = [r["_key"] for r in scores["episodes"][split] if name == "all" or r[name]]
        subset = scores["subsets"][split][name]
        rows = {}
        for arm in arms:
            if arm in runs:
                rows[arm] = _graded_slice(arm, *runs[arm], keys)
            else:
                row = _comparison_row(subset["n"])
                classification = subset["models"][arm]["classification"]
                if classification:
                    row.update(diagnosis_acc=classification["accuracy"],
                               diagnosis_macro_f1=classification["macro_f1"])
                rows[arm] = row
        report["slices"][name] = rows
        markdown.extend((f"## {name}", _comparison_table(rows)))
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    md_path, json_path = (report_dir / f"{split}_comparison.{ext}" for ext in ("md", "json"))
    atomic_text(md_path, "\n\n".join(markdown) + "\n")
    atomic_text(json_path, json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    return md_path, json_path


def render(report):
    s, score, gate = report["split"], report["offline_evaluation"], report["learned_gate"]
    rows = []
    for kind, groups in s["remaining_940_by_image_diagnosis_kc"].items():
        for name in (*CODES, "total"):
            g = groups[name]
            rows.append([kind, name, *(g[k] for k in ("total", "clean", "L1_only", "reviewed_L2_only", "both"))])
    split_rows = [[k, v["n"], *(v["diagnosis"][c] for c in CODES), v["pure_text"], v["clean"],
                   v["unique_current_qid"], v["unique_leaf_kc"]] for k, v in s["splits"].items()]
    classification, routing = [], []
    for split, subsets in score["subsets"].items():
        for name, sub in subsets.items():
            models = sub["models"]
            cell = []
            for model in NAMES:
                cl = models[model]["classification"]
                cell.append(f"{cl['correct']}/{cl['n']} · {cl['macro_f1']:.4f}")
            classification.append([split, name, *cell])
            for model in NAMES[-2:]:
                r = models[model]["routing"]
                routing.append([split, name, model, *r["routes"].values(), fraction(r["coverage"]),
                               fraction(r["precision"]["combined"]), fraction(r["td_lost_before_comparator"])])
    projections = []
    stage_rows = []
    for arm, data in report["dry_runs"].items():
        p = data["projection"]
        projections.append([arm, data["items_in_projection"], f"{p['tutor_calls']} + {p['judge_calls']}",
                            "–".join(map(str, data["possible_calls_before_retries"])),
                            f"{p['prompt_tokens']:,}", f"{p['completion_tokens_proxy']:,}",
                            f"{p['completion_token_cap']:,}", f"{p['total_tokens_at_completion_cap']:,}"])
        for k, v in data["stages"].items():
            stage_rows.append([arm, k, v["calls"], f"{v['prompt_tokens']:,}", f"{v['completion_token_cap']:,}"])
    crossval = []
    for k, cv in (("Five-fold qualification", gate["selection_cv"]["qualified"]), ("Nested 5 × 5", gate["nested_cv"])):
        crossval.append([k, fraction(cv["coverage"]), *(fraction(cv["precision"][k]) for k in ("RF","CG","combined"))])
    rules = []
    for name, v in gate["leaves"].items():
        conditions = " AND ".join(f"{c['feature']} {c['op']} {c['threshold']}" for c in v["conditions"])
        rules.append(f"**{name} bypass** uses fitted leaf {v['selected_leaf']} at depth {v['max_depth']}. "
                     f"The path is `{conditions}`.")
    executable = "PYTHONHASHSEED=42 audit/longtutor/.venv/bin/python3 -B"
    return "\n\n".join([
        "# LongTutor Stage 3 split and offline evaluation",
        "All 100 holdout episodes come from current-question families absent from the 840 fitting episodes. "
        "On this holdout, the learned gate made 32 symbolic diagnoses, all correct, and passed all 25 gold "
        "TD cases to the comparator. Teaching quality and the TD/PE comparator require future model outputs.",
        "## Population and split",
        "The source joins the first 1,000 aligned XES3G5M Gold and sequence lines by student and reconstructed "
        "episode key. The following counts exclude frozen dev60. RF means Recall Failure, CG Conceptual Gap, "
        "PE Procedural Error and TD Transfer Deficit. Image status uses only the current question.",
        table(("Current question","Diagnosis","N","KC clean","L1 only","Reviewed-L2 only","Both"),rows),
        f"The 581 pure-text episodes span {s['remaining_pure_text']['unique_current_qid']} current QIDs and "
        f"{s['remaining_pure_text']['unique_leaf_kc']} normalized final visible KC segments. The JSON audit contains "
        "the full frequency distribution for each field. Three image cases triggered both KC mismatch levels. "
        "Manifests retain the complete level list and assign the higher level to the single-valued tag.",
        "The remaining population has 38 pure-text TD episodes. Sampling 25 per class leaves 13 pure-text TD "
        "episodes available for fitting. The integer program selected whole QID families, minimized overlap with "
        "dev60, then broke ties using SHA-256 ranks seeded with 42. Each output retains source line order.",
        table(("Split","Students",*CODES,"Text","Clean","QIDs","Leaf KCs"),split_rows),
        table(("Split pair","Shared students","Shared keys","Shared current QIDs","Shared leaves"),
              [[k,*[v[f] for f in ("uid","_key","current_qid","leaf_kc")]] for k,v in s["overlaps"].items()]),
        "All 47 holdout QIDs are unseen in fitting. Four holdout episodes share two QIDs with dev60. "
        "Only 23 pure-text TD episodes had QIDs outside dev60. Eighty holdout episodes have a leaf KC seen in fitting. "
        "A QID overlap check compares current questions across splits. The 199 prior turns remain visible per protocol.",
        s["historical_scope"] + " Fitting and evaluation were verified in the same local workspace.",
        "## Training and gate qualification",
        score["s1_settings"] + " The separate gate consumes only related count, two-decimal accuracy and days "
        "since the last correct related attempt. Missing accuracy and age use −1. Neither gate fitting nor S1 "
        "fitting reads target labels outside the training manifest. Training-median imputation applies to S1.",
        gate["selection"], *rules,
        "An exclusive, qualified RF or CG leaf bypasses the comparator. Other available-history episodes "
        "with an eligible positive anchor use the TD/PE comparator. Remaining episodes use four-way fallback. "
        "The audited comparator retains the existing rounded-accuracy and day predicates.",
        table(("Validation","Coverage","RF precision","CG precision","Combined precision"),crossval),
        "### Exact fitted trees",
        *["```text\n" + name + "\n" + v["tree_text"].rstrip() + "\n```" for name,v in gate["leaves"].items()],
        "## Offline diagnosis and routing",
        "Each cell gives exact diagnoses / episodes and four-class macro-F1. " + score["zero_llm_scoring"] +
        " All and unseen-QID refer to the same 100 holdout students. The JSON includes keyed predictions, confusion "
        "matrices and class-specific results for each method and slice.",
        table(("Split","Slice",*NAMES),classification),
        table(("Split","Slice","Gate","RF","CG","Compare","4-way","Bypass coverage","Bypass precision","TD lost"),routing),
        "The held-out depth-three S1 tree recovered 70/100 diagnoses, including 0/25 TD. The learned gate "
        "kept all 25 TD cases available for neural comparison. The offline PE majority completion recovers "
        "zero TD diagnoses by construction.",
        "## Locked arms and projected budgets",
        "B0 uses the official 199-turn prompt. R2 shares its R1 diagnosis and memory with its retrieval-guided "
        "teaching stage. M2-v1.0 uses R1 for Task 1, the fitted gate, the seven-field operational comparator, "
        "and the archived mastery-adaptive teaching prompt. The validator requires the exact selected citation "
        "set. M2-soft preserves the learned bypasses and gives the other diagnoses the RF and CG training "
        "leaf frequencies and sample counts, all four diagnosis options, and the same operational comparator "
        "and teaching prompt. Response-format fallback only follows an explicit provider rejection of JSON mode.",
        "M2-no-provenance removes the two-sentence provenance clause and fixes the full arm’s diagnosis and actual "
        "teaching anchor. The paired swap changes TD/PE and the corresponding strategy while preserving the question, "
        "comparison and anchor. It records within-item character-bigram distance, comparison and checking cues, "
        "and changes in method-attribution flags. These are descriptive proxies. The dev30 check replays only "
        "teaching against the archived M2 diagnoses.",
        "Each row gives one exact deterministic cold-cache projection before retries. The two paired rows are "
        "incremental to a completed full arm. Input counts tokenize the actual prompt builders with local o200k_base. "
        "Unknown generated fields use a fixed PE diagnosis, first eligible anchor and fixed local response texts. "
        "Provider message framing and hidden reasoning are excluded. The output proxy and configured maximum "
        "completion allowance are reported separately. A real swap can range from zero to 68 eligible pairs. "
        "The live token count, semantic-match skips and validation retries depend on the generated replies.",
        table(("Arm","Items","Tutor + judge","Possible calls","Prompt tokens","Output proxy","Output cap","Input + cap"),projections),
        "The JSON provides per-stage counts and allowances, possible completion-cap ranges and conditional "
        "incremental budgets when identical R1 and memory-judge calls have already been cached.",
        table(("Arm","Stage","Calls","Prompt tokens","Output cap"),stage_rows),
        "## Offline verification",
        f"The local suite passed {report['verification']['tests_passed']} tests. All {len(ARMS)} holdout CLI dry runs and the "
        "archived dev30 teach check completed with zero provider requests. The split regenerated byte-for-byte. "
        "An independent in-memory refit and evaluation reproduced the frozen gate and all 130 keyed score rows.",
        "Run from the workspace root with the pinned interpreter. The report builder repeats the tests, CLI "
        "projections and fingerprint checks. Stage 3 execution documents the explicit live switch in its help.",
        "```sh\n"+executable+" audit/longtutor/scripts/audit_and_build_stage3_split.py --check\n"+
        executable+" -m unittest -v audit/longtutor/scripts/test_stage3_longtutor.py\n"+
        executable+" audit/longtutor/scripts/run_stage3_longtutor.py --split stage3_holdout --arm M2-v1.0 --dry-run\n"+
        executable+" audit/longtutor/scripts/stage3_report.py\n```",
        table(("Protected path","Files","Matches reference fingerprint"),[[k,v["files"],v["matches_preparation_snapshot"]]
              for k,v in report["verification"]["protected"].items()]),
        "The upstream reference includes file and directory metadata from the archived separability audit. "
        "The three protected LongTutor audit paths use a snapshot taken during preparation. During that interval, "
        "a separate MathTutorBench checkout and audit were visible in the shared workspace. The whole-workspace "
        "inventory changed there. Stage 3 writes were confined to the listed LongTutor artifacts.",
    ]) + "\n"


def main():
    if os. environ.get("PYTHONHASHSEED") != "42":
        raise SystemExit("Use PYTHONHASHSEED=42")
    stats = json.loads((FROZEN / "stage3_split_statistics.json").read_bytes())
    gate, scores = sg.load_gate(), sg.offline_report()
    if sg.fit_from_manifest() != gate or sg.build_offline_report() != scores:
        raise ValueError("Frozen gate or scores differ on replay")
    cli(SCRIPTS / "audit_and_build_stage3_split.py", "--check")
    tests = cli("-m", "unittest", "-v", "audit/longtutor/scripts/test_stage3_longtutor.py")
    count = int(re.search(r"Ran (\d+) tests", tests.stderr)[1])
    with ThreadPoolExecutor(max_workers=3) as pool:
        plans = list(pool.map(plan, [*ARMS, "M2-dev30-teach-check"]))
    for p in plans:
        if p.pop("offline_scores") != scores["subsets"][p["split"]] or p["live_requests"] != 0:
            raise RuntimeError("Dry-run output disagrees with offline scores or contacted a provider")
    protected = protect()
    report = {"paid_api_calls": 0, "split": stats, "learned_gate": gate, "offline_evaluation": scores,
              "dry_runs": {p["arm"]: p for p in plans}, "verification": {"tests_passed": count,
              "tests": [line.split(" (", 1)[0] for line in tests.stderr.splitlines() if line.startswith("test_")],
              "protected": protected, "split_byte_replay": True, "gate_refit_equal": True, "scores_refit_equal": True},
              "implementation_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                           for p in sorted(SCRIPTS.glob("*stage3*.py"))}}
    outputs = {"md": render(report), "json": json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n"}
    for suffix, body in outputs.items():
        target = AUDIT / f"stage3_split_audit.{suffix}"
        if target.is_file() and target.read_text() == body:
            continue
        with tempfile.NamedTemporaryFile(dir=FROZEN, prefix="stage3_report_", delete=False) as f:
            temporary = Path(f.name)
        try:
            temporary.write_text(body, encoding="utf-8")
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"Verified {count} tests, {len(plans)} offline projections, split replay, gate refit and score replay.")
    if not all(v["matches_preparation_snapshot"] for v in protected.values()):
        print("A protected file differs from the original preparation snapshot; see the audit.")


if __name__ == "__main__":
    main()
