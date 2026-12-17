"""Replay the frozen Stage 1 formal gates. Run with python -B and optional --details.

The blind gate used initial_primary, before four certificate-guided repairs.
The operation gate used spec_primary, after any repair. The saved outcome_only
row contains both inputs and receipts. There is one such row per episode.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

if not __package__:  # Also allow invoking this file directly from any directory.
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    __package__ = "audit.v3_vceg.formal"

from .dual_align import verify_dual_formalization
from .op_map import verify_operation_mapping


AUDIT = Path(__file__).resolve().parents[2]
STAGE1 = AUDIT / "v3_vceg/gate1_stage1"
CHECKPOINTS = STAGE1 / "checkpoints/outcome_only"
PUBLIC_INPUTS = AUDIT / "v2_certify/gate0/gate0_public_inputs.jsonl"


def _same_verified_answer(receipt):
    p, i = receipt["primary_result"], receipt["independent_result"]
    return bool(p and i and p["status"] == i["status"] == "VERIFIED" and p["answer"] == i["answer"])


def replay():
    freeze = json.loads((STAGE1 / "generation_freeze.json").read_bytes())
    public_bytes = PUBLIC_INPUTS.read_bytes()
    if sha256(public_bytes).hexdigest() != freeze["public_sha256"]:
        raise ValueError("Public stems differ from the v1 generation freeze")
    public = {r["episode_id"]: r for r in map(json.loads, public_bytes.splitlines())}
    files = sorted(CHECKPOINTS.glob("*.jsonl"))
    if len(files) != 40 or {f.stem for f in files} != set(public):
        raise ValueError("Expected a complete set of 40 public episodes and frozen outcome checkpoints")
    for path in files:
        checkpoint = path.read_bytes()
        if sha256(checkpoint).hexdigest() != freeze["files"][str(path.relative_to(STAGE1))]:
            raise ValueError(f"{path.name} differs from the v1 generation freeze")
        row = json.loads(checkpoint)
        if row["episode_id"] != path.stem or row["condition"] != "outcome_only":
            raise ValueError(f"{path.name} has the wrong episode or evidence condition")
        source = public[path.stem]
        b = row["baseline"]
        initial = b["initial_primary"]["spec"]
        final = b["spec_primary"]
        independent = b["spec_independent"]
        stem = source["target_question_public"]["stem"]
        if any(s["problem_id"] != str(source["current_qid"]) for s in (initial, final, independent)):
            raise ValueError(f"{path.stem} has an unexpected target identifier")
        blind = verify_dual_formalization(initial, independent, stem=stem)
        stored = blind if final == initial else verify_dual_formalization(final, independent, stem=stem)
        repaired = b["regeneration"]
        v1 = b["initial_dual_align"]
        v1_stored = repaired["post_repair_dual_align"] if repaired else v1
        mapping = None
        pin = source["pinned_anchor"]
        if pin:
            a = row["anchor"]["anchor_spec"]
            if (a["problem_id"], a["stem"], final["stem"]) != (str(pin["qid"]), pin["stem"], stem):
                raise ValueError(f"{path.stem} mapping inputs do not match the public stems")
            # The runner appends this retrieval sidecar only after receiving the proposal.
            proposal = {k: v for k, v in row["proposed_mapping"].items() if k != "similarity_score"}
            mapping = verify_operation_mapping(a, final, proposal)
        elif any(row[k] is not None for k in ("anchor", "proposed_mapping", "op_map")):
            raise ValueError(f"{path.stem} has mapping data without a public anchor")
        yield dict(episode=path.stem, v1_blind=v1["aligned"], blind=blind, stored=stored,
                   v1_stored=v1_stored["aligned"], repaired=bool(repaired),
                   v1_equal=_same_verified_answer(v1), v1_map=row["op_map"], mapping=mapping)


def print_replay(rows, details):
    total = len(rows)
    attempted = [r for r in rows if r["mapping"] is not None]
    passed = [r for r in attempted if r["mapping"].status == "PASS"]
    print(f"Blind alignment, frozen -> replay: {sum(r['v1_blind'] for r in rows)}/{total} -> "
          f"{sum(r['blind'].aligned for r in rows)}/{total}")
    print(f"Stored primary alignment, including {sum(r['repaired'] for r in rows)} guided repairs: "
          f"{sum(r['v1_stored'] for r in rows)}/{total} -> {sum(r['stored'].aligned for r in rows)}/{total}")
    missed = [r for r in rows if r["v1_equal"] and not r["v1_blind"]]
    print(f"Recovered blind pairs among frozen rejections with equal VERIFIED answers: "
          f"{sum(r['blind'].aligned for r in missed)}/{len(missed)}")
    print(f"Mapping, frozen -> replay: {sum(r['v1_map']['status'] == 'PASS' for r in attempted)}"
          f"/{len(attempted)} -> {len(passed)}/{len(attempted)}")
    print("Verified saved proposals:", ", ".join(
        f"{r['episode']} ({r['mapping'].classification})" for r in passed) or "none")
    print("Both blind alignment and mapping passed:", ", ".join(
        r["episode"] for r in passed if r["blind"].aligned) or "none")
    print("\nEpisode  Blind alignment or conflicts | Stored alignment | Frozen mapping -> replay")
    for r in rows:
        blind, mapping = r["blind"], r["mapping"]
        conflicts = sorted({w["field"] for w in blind.conflict_witnesses})
        label = "PASS" if r["stored"].aligned else "FAIL"
        if r["repaired"]:
            label += " (guided repair)"
        map_label = "no eligible anchor" if mapping is None else (
            f"{r['v1_map']['reason']} -> {mapping.status} {mapping.reason}")
        print(f"{r['episode']}  {', '.join(conflicts) or 'PASS'} | {label} | {map_label}")
        if details:
            for witness in blind.conflict_witnesses:
                print("  blind:", witness)
            if r["repaired"]:
                for witness in r["stored"].conflict_witnesses:
                    print("  guided:", witness)
            if mapping:
                print("  mapping:", mapping.witness)


def check_fixture_controls():
    """Run the named operation regressions separately from the replay tallies."""
    from .test_mapping import OperationMappingTests

    names = unittest.defaultTestLoader.getTestCaseNames(OperationMappingTests)
    failures = []
    print("\nSeparate operation regression controls (outside the frozen replay counts)")
    cases = {"009": "perimeter and solid", "011": "old cards", "012": "old strawberry goal",
             "013": "old clubs and requested region", "019": "signed coefficient and product",
             "021": "two vehicle-count routes", "023": "container order and part count",
             "026": "factor and quotients", "032": "conservation and remaining subtraction",
             "033": "old chocolates", "040": "extremum polarity and bounds"}
    for episode, description in cases.items():
        suite = unittest.TestSuite(OperationMappingTests(name) for name in names
                                   if name.startswith(f"test_{episode}_"))
        result = unittest.TestResult()
        suite.run(result)
        if not result.testsRun or not result.wasSuccessful():
            failures.append(episode)
            for test, error in result.errors + result.failures:
                print(test, error, file=sys.stderr)
        status = "FAIL" if episode in failures else "PASS"
        print(f"  G0-{episode}  {description}  {result.testsRun} checks  {status}")
    return not failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true", help="print exact conflict and mapping witnesses")
    args = parser.parse_args()
    print_replay(list(replay()), args.details)
    print("""
Checkpoint-specific schema and prompt gaps
  The v1 blind formalizers omitted givens asymmetrically on six equal-answer
  pairs. The missing values were 2 (006), 5 and 12 (014), 3 and 287 (017),
  4 (033), 4, 6 and 8 (037), and 130 (039). List each given even when the
  model already incorporates it. G0-001 used choice and exact_value for
  the same blank. G0-032 used 个 and 个娃娃 for both givens and request.
  G0-004  The anchor chose other_unsupported for a constant rate difference
          over five minutes. A speed_distance linear model can express it.
          Both target models solve x. Neither declares relative_speed, which
          the saved mapping tries to use as an intermediate output.
  G0-007  The anchor chose other_unsupported for the union of two complements
          with a known intersection. Both set_overlap targets request universe,
          outside the supported set projections. The existing linear schema can
          encode the anchor total 74+92-46 and the target total 25+22-9+5.
          The saved anchor_op is unsupported.
  G0-011  Both targets chose other_unsupported for the two blanks about a
          dropped zero. A linear system can bind the place-value ratio and
          original number in blank order. The old card counts are unrelated.
  G0-012  The target needs the unseated-student expression after assigning
          seven per bench. The proposal's 'x and y' and '7x' are undeclared
          operands. Declare the affine quantities used in the checked steps.
  G0-013  Both targets use yes_no for the science-only blank. This solver
          verifies a_only as a count. The proposal also refers to an undeclared
          a_minus_intersection and switches to linear_solve on a Venn model.
  G0-019  The anchor and independent target chose other_unsupported. The
          primary reduced to subset_product with target_sum=7, removing the
          signed-total input. Emit signed_subset_product with the leading
          positive term and signed total. Certify 45-2N=31, then the optimum.
          The saved mapping asks for count_parts.
  G0-021  The proposal names the two literal vehicle blanks and repeats its
          first step. The model declares ordered outputs x,y. Preserve that
          output order and bind each name to its own blank.
  G0-023  The requested count of ways aligns across 1 and 种. The saved
          mapping quotes '3个盘子'; the stem says '3个一样的盘子'. Its changes
          also include total and parts outside the allowed adaptation fields.
          Cite the literal entities, declare the change of distinguishability,
          and give the count_parts operation its output role and partition.
  G0-026  The saved proposal uses array_count for both products and their sum.
          It never proposes a target factor or quotients. A factor-6 control
          needs the explicit factor operation with quotients [14,26].
  G0-032  Both targets and the anchor chose linear_system without a conservation
          trait. The proposal uses assume_one_type with a prose output and no
          conservation change. Bind the two holdings and the transfer, declare
          the conservation change, and supply the subtraction 16-15=1.
  G0-033  The primary omits the given ratio of four. The proposed linear_solve
          emits prose for setting up equations. Bind the checked output to
          the target's requested original candy stock.
  G0-040  The saved path compares the lower and upper intersection bounds and
          asks for the smaller value. The maximum requires the attained upper
          bound. Use set_regions with the polarity adaptation and requested
          intersection as its output.
    """.rstrip())
    return 0 if check_fixture_controls() else 1


if __name__ == "__main__":
    sys.exit(main())
