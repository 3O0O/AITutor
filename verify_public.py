"""Check the published summary contrasts without loading any individual data."""
import argparse
import ast
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIRM = ROOT / "audit/v3_vceg/route1_confirm"
SCOUT = ROOT / "audit/aitutor_fresh_scout"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def legacy():
    with (SCOUT / "VENUE_INDEX.tsv").open(encoding="utf-8") as stream:
        rows = list(csv.reader(stream, delimiter="\t"))
    require(len(rows) == 178 and all(len(row) == 3 for row in rows), "Bibliography")
    print("Fresh Scout: 177 references")
    data = load(CONFIRM / "results/decision.json")
    require(data == load(CONFIRM / "print_view/results/decision.json"), "Print data")
    require(data["families"] == 192, "Family count")
    groups = data["groups"]["all"]
    audit = load(CONFIRM / "checks_release.json")["descriptive"]
    require(groups["math"]["n"] == 576 and groups["math"]["eligible"] == 154, "Pair counts")
    intervals = {}
    for metric, baseline in (("math", "ACB"), ("closed", "ACB"), ("closed", "R")):
        g = groups[metric]
        contrast = g["contrasts"][baseline]
        delta = g["means"]["J4"] - g["means"][baseline]
        if metric == "math":
            counts_delta = (audit["J4"] - audit[baseline]) / g["n"]
            require(math.isclose(delta, counts_delta, abs_tol=1e-12), "Selection count")
        require(math.isclose(delta, contrast["estimate"], abs_tol=1e-12), "Contrast")
        bounds = contrast["bonf3"]
        lo = min(bounds["family"][0], bounds["component"][0])
        hi = max(bounds["family"][1], bounds["component"][1])
        require([lo, hi] == bounds["envelope"], "Simultaneous interval")
        intervals[metric, baseline] = lo, hi
        print(f"{metric} J4 - {baseline}: {100*delta:+.3f} pp [{100*lo:+.3f}, {100*hi:+.3f}]")
    narrow = intervals["math", "ACB"][0] > 0 and intervals["closed", "ACB"][1] < 0.03
    require(narrow and data["decision"]["verdict"] == "Narrow", "Decision")
    print("Route 1: Narrow")


# The qualification checkout carries six projections. Pin reviewed bytes so that
# additional keys (even in a nested stratum or enum) require another review.
CONTRACTS = {
    "cohort_manifest.json": "d5d4dc2a0ff686ce276bde582607051918d3facac43c2f3f2066dd79f118d356",
    "decision_matrix.json": "4aff7a9d5791a3bb41c9b467b71de4228a5625a85014de88507b5649a5523d60",
    "event_and_label_schema.json": "4e80322a929629b1b9a0a4ef8b213ea6e515dbd3bf3a1877dd2d2e1ba5d9db43",
    "runtime_and_final_judge_matrix.json": "8237160757ecf9e83b602bd8d1593a1bfc80cd0d1697fcc7171109fce127cff0",
    "simulator_faithfulness_gate.json": "80176624d9f6dd0159b44ee604840a59e5946d6d763c87700cef0ba9f442bbd8",
    "teacher_annotation_rubric.json": "4e0b64846f1770526f21baec71d3999db7d864178d512bac99afd63a7814d5c2"
}


def qualification():
    base = ROOT / "validation_story3"
    folder = base / "contract_v1"
    require(not folder.is_symlink() and {p.name for p in folder.iterdir()} == set(CONTRACTS),
            "Expected exactly the six contract projections")
    for name, sha in CONTRACTS.items():
        p = folder / name
        require(not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest() == sha,
                "Unreviewed contract: " + name)
    schema = load(base / "schemas/contract_v1_schema.json")
    events = load(folder / "event_and_label_schema.json")
    require(events["contract_version"] == schema["schema_version"] == "contract_v1.1", "Version")
    for k in ("enums", "trajectory_jsonl_record_fields"):
        require(events[k] == schema[k], k)
    module = ast.parse((base / "cluster_runners/common_vllm.py").read_text(encoding="utf8"))
    evidence = next(ast.literal_eval(node.value) for node in module.body
                    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name)
                    and t.id == "EVIDENCE" for t in node.targets))
    require(evidence == events["enums"]["orthogonal_evidence"] ==
            load(folder / "teacher_annotation_rubric.json")["evidence"], "Evidence vocabulary")
    cohort = load(folder / "cohort_manifest.json")
    require(sum(cohort["sizes"].values()) == 458, "Pool sizes")
    strata = cohort["eduardo"]["strata"]
    require((sum(x["N_h"] for x in strata), sum(x["n_h"] for x in strata)) == (220, 60),
            "Eduardo weights")
    print("Phase 0 PASS | 6 contract_v1.1 projections | runner, schema and rubric agree | Eduardo 60/220")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy", action="store_true",
                        help="Also verify the archived bibliography and Route 1 tables in a full archive")
    args = parser.parse_args()
    qualification()
    if args.legacy:
        legacy()
