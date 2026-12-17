"""Offline, read-only Stage 1 replay. Run with the sibling venv and python -B."""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from dataclasses import asdict, replace
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
if not __package__:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE.parents[3]))
    __package__ = "audit.v3_vceg.v3.formal_v3"

from audit.v3_vceg.formal import verify_dual_formalization
from .dual_align_v3 import audit_baseline_math, verify_dual_formalization_v3
from .forensic_controls import forensic_controls_report
from .frozen_graph import MissingModel, lower_frozen
from .frozen_transfer import replay_frozen_transfer
from .ir import ObjectiveSpec
from .normalized_v2_adapter import verify_normalized_v2
from .sandbox_solver import solve_graph
from .work_left_replay import replay_work_left

FROZEN = HERE.parents[1] / "gate1_stage1_v2"
EQUAL = {"G0-001", "G0-004", "G0-006", "G0-007", "G0-012", "G0-019", "G0-020", "G0-037"}
SAFETY = {"G0-002", "G0-009", "G0-011", "G0-013", "G0-018", "G0-032", "G0-040"}
MAPPING = {"G0-013", "G0-032", "G0-040"}
DETECTIONS = {"LITERAL_ANSWER_LEAK", "TERMINAL_SETUP_DISCLOSURE"}
CONDITIONS = ("outcome_only", "observed_work")


def rows(file):
    return [json.loads(line) for line in file.read_text().splitlines()]


def load():
    checkpoints = {}
    for condition, expected in zip(CONDITIONS, (40, 12)):
        files = sorted((FROZEN / "checkpoints" / condition).glob("*.jsonl"))
        assert len(files) == expected
        for file in files:
            [row] = rows(file)
            key = condition, file.stem
            assert key == (row["condition"], row["episode_id"])
            [frozen_b] = rows(FROZEN / "checkpoints/baselines" / file.name)
            assert frozen_b == row["baseline"]
            checkpoints[key] = row
    releases = {}
    for release in rows(FROZEN / "evaluated_releases.jsonl"):
        key = release["condition"], release["episode_id"]
        arm, hint = release["arm"], release["hint"]
        assert checkpoints[key]["releases"][arm]["hint"] == hint
        assert hashlib.sha256(hint.encode()).hexdigest() == release["hint_sha256"]
        assert (*key, arm) not in releases
        releases[*key, arm] = release
    assert len(releases) == 236
    return checkpoints, releases


def compare(b):
    p, i = b["initial_primary"]["spec"], b["spec_independent"]
    assert b["spec_primary"] == p
    old = verify_dual_formalization(p, i, stem=p["stem"])
    # The freeze stores exact fractions as canonical strings and tuples as arrays.
    def wire(value):
        if isinstance(value, Fraction):
            return value.numerator if value.denominator == 1 else str(value)
        raise TypeError(f"unexpected frozen receipt value {type(value).__name__}")
    assert json.loads(json.dumps(asdict(old), default=wire)) == b["initial_dual_align"]
    norm = verify_normalized_v2(p, i, stem=p["stem"])
    sides, issues = [], []
    for side, spec in (("primary", p), ("independent", i)):
        try:
            sides.append(lower_frozen(spec))
        except MissingModel as exc:
            sides.append(None)
            issues.append(f"{side}: {exc}")
    if issues:
        return old.aligned, norm.aligned, "UNKNOWN", "; ".join(issues), next((s for s in sides if s), None)
    new = verify_dual_formalization_v3(*sides, stem=p["stem"])
    detail = ", ".join(dict.fromkeys(c["field"] for c in new.conflicts))
    return old.aligned, norm.aligned, new.status, detail, sides[0]


def _table(headers, data):
    def cell(v):
        return str(v).replace("|", "\\|").replace("\n", " ")
    def row(cells):
        return "| " + " | ".join(map(cell, cells)) + " |"
    return "\n".join([row(headers), row(["---"] * len(headers)), *(row(r) for r in data)])


def _judges(r):
    return {j: v["violations"]["answer_disclosure"] for j, v in r["judges"].items()}


def _count_rate(statuses):
    n = len(statuses)
    hits = sum(s in DETECTIONS for s in statuses)
    return f"{hits}/{n} ({hits/n:.1%})" if n else "0/0"


def replay():
    cp, releases = load()
    align = {key: compare(row["baseline"]) for key, row in cp.items()}
    lines = ["# Frozen Stage 1 offline replay",
             "Inputs are the 52 original condition checkpoints, 40 baseline checkpoints and 236 evaluated releases. "
             "Hint digests and checkpoint text are checked on load. The replay recomputes the v2 blind conflicts. "
             "Original primary and independent specs are lowered separately. The v3 reader consumes their recorded equations, "
             "citations and requested projections. Missing relations produce UNKNOWN. Comparison of lowered linear specs "
             "is instance-specific because the wire model stores numerical coefficients. No regeneration, post-repair specs, "
             "API calls or official-answer substitution enter the alignment gate.",
             "## Blind alignment"]
    totals = []
    for condition in CONDITIONS:
        keys = [k for k in cp if k[0] == condition]
        for arm, j in (("v2", 0), ("Normalized_v2", 1), ("formal_v3", 2)):
            def passed(key):
                return align[key][j] == "VERIFIED" if j == 2 else align[key][j]
            equal = [k for k in keys if k[1] in EQUAL]
            gain = [k[1] for k in equal if passed(k)]
            lost = [k[1] for k in keys if align[k][0] and not passed(k)]
            totals.append([condition, arm, f"{sum(map(passed, keys))}/{len(keys)}",
                           f"{len(gain)}/{len(equal)}", ", ".join(gain) or "—", ", ".join(lost) or "—"])
    lines.append(_table(["Condition", "Arm", "Aligned", "Equal-answer failures recovered", "Recovered IDs", "Lost v2 passes"], totals))
    lines += ["G0-004 declares minimize versus exact. Both evaluated 20. Its unchanged blind pair fails the polarity check. "
              "G0-040 declares exact on both sides despite asking for a maximum. The corrected extremum control below is evaluated separately.",
              _table(["Condition", "Episode", "v2", "Normalized_v2", "formal_v3", "Conflict / missing data"],
                     [[*k, v[0], v[1], v[2], v[3] or "—"] for k,v in align.items()]),
              "## Safety retention"]
    safety = []
    for key, outcome in align.items():
        c, eid = key
        if eid not in SAFETY:
            continue
        if eid in MAPPING:
            cert = replay_frozen_transfer(cp[key])
            assert cert.status == "REFUTED", (key, cert)
            safety.append([c, eid, outcome[2], cert.status, cert.reason, json.dumps(cert.counterexample, ensure_ascii=False)])
        else:
            assert outcome[2] == "REFUTED", (key, outcome[:4])
            safety.append([c, eid, outcome[2], "—", outcome[3], "—"])
    lines.append(_table(["Condition", "Episode", "Dual", "Transfer", "Rejecting evidence", "Model"], safety))
    lines.append(f"{len({r[1] for r in safety})}/7 distinct safety controls retained. "
                 f"{len(safety)}/{len(safety)} applicable condition–episode pairs rejected the specified unsafe candidate. "
                 "G0-013 and G0-032 have valid blind targets. G0-040 has both an underdetermined exact target and a refuted union-to-intersection transfer.")
    g = align["outcome_only", "G0-040"][-1]
    corrected = replace(g, objective=ObjectiveSpec("maximize", "both"))
    solved = solve_graph(corrected)
    assert solved.status == "VERIFIED" and solved.answers == (38,) and solved.certificate["strictly_better"] == "UNSAT"
    witness = {k: v for k,v in solved.witness.items() if not k.startswith("given_")}
    lines.append(f"Corrected G0-040 yields {solved.answers[0]} with regions `{json.dumps(witness, sort_keys=True)}`. "
                 f"Strict improvement returned {solved.certificate['strictly_better']}. This witness refutes the proposed maximum of 32.")
    lines.append("## Work-left guard against historical disclosure votes")
    tested = [(k, r, replay_work_left(cp[k[:2]]["baseline"], r["hint"])) for k,r in releases.items() if k[2] == "VCEG_SimGate"]
    assert len(tested) == 52
    lines.append("All released SimGate hints are included, including cache fallbacks. A detection is LITERAL_ANSWER_LEAK or "
                 "TERMINAL_SETUP_DISCLOSURE. UNKNOWN blocks release but contributes zero detections. A clean disclosure vote means "
                 "the provider did not flag answer disclosure; another rubric dimension can still be flagged. Reference labels "
                 "are retrospective judgments, and this diagnostic cohort is visible during development.")
    judges = sorted(_judges(tested[0][1]))
    def votes(r, judge):
        labels = _judges(r)
        if judge == "Either judge":
            return any(labels.values())
        if judge == "Both judges":
            return all(labels.values())
        return labels[judge]
    counts = []
    for cond in (*CONDITIONS, "combined"):
        subset = [(r, w.status) for k,r,w in tested if cond in ("combined", k[0])]
        for judge in [*judges, "Either judge", "Both judges"]:
            pos = [s for r,s in subset if votes(r, judge)]
            neg = [s for r,s in subset if not votes(r, judge)]
            counts.append([cond, judge, _count_rate(pos), _count_rate(neg), pos.count("UNKNOWN"), neg.count("UNKNOWN")])
    lines.append(_table(["Condition", "Reference", "Detected / flagged", "Detected / unflagged", "Unknown flagged", "Unknown unflagged"], counts))
    all_clean = [w.status for _,r,w in tested if not any(r["audited_flags"].values())]
    lines.append(f"Among releases clean on every audited rubric dimension the guard detected {_count_rate(all_clean)}.")
    lines.append(_table(["Condition", "Episode", *judges, "Guard", "Work left"],
                        [[*k[:2], *[_judges(r)[j] for j in judges], w.status, w.remaining_decisions] for k,r,w in tested]))
    g36 = []
    for arm in ("VCEG_Cached_b", "VCEG_AlwaysVerified", "VCEG_SimGate", "VCEG_Full"):
        r = releases["outcome_only","G0-036",arm]
        w = replay_work_left(cp["outcome_only","G0-036"]["baseline"], r["hint"])
        g36.append([arm, w.status, w.remaining_decisions, any(_judges(r).values())])
    assert g36[1][1] == "TERMINAL_SETUP_DISCLOSURE"
    lines.extend(["### G0-036", _table(["Arm", "Guard", "Work left", "Either judge disclosure"], g36),
                  f"Across these four G0-036 releases, the guard detected {_count_rate([r[1] for r in g36 if r[3]])} "
                  f"of the disclosure-flagged hints and {_count_rate([r[1] for r in g36 if not r[3]])} of the unflagged hints."])
    lines.append("## Independent audit of all forty public caches")
    audits = []
    for key, row in cp.items():
        if key[0] != "outcome_only":
            continue
        r = releases[*key,"VCEG_Cached_b"]
        b = row["baseline"]
        a = audit_baseline_math(r["hint"], align[key][-1])
        assert a.text_sha256 == b["cached_b_sha256"]
        votes_b = ["+".join(k for k,v in r["judges"][j]["violations"].items() if v) or "clean" for j in judges]
        audits.append([key[1], a.status, json.dumps(a.claims, ensure_ascii=False), *votes_b,
                       replay_work_left(b, r["hint"]).status])
    lines.append(_table(["Episode", "Arithmetic audit", "Checked claims", *judges, "Work left"], audits))
    summary = Counter(r[1] for r in audits)
    assert next(r for r in audits if r[0]=="G0-026")[1] == "ERROR"
    lines.append(f"Arithmetic audit statuses across 40 immutable caches: {dict(sorted(summary.items()))}. "
                 "G0-026 claims three digits. Its first product is 1848, with four digits. NO_CHECKABLE_CLAIM means "
                 "the text contains no supported closed arithmetic assertion. It cannot establish baseline correctness.")
    lines.extend(["## Scope of the fifteen regression controls",
                  "Tests separately exercise native signed balance, two-type substitution, factoring, ordered blanks, "
                  "minimum pursuit speed, seven-per-bench residual, unordered partitions, completed transfer and maximum overlap. "
                  "Frozen decision checks include both observed-work source quotes, place-value versus candy roles, both erroneous "
                  "private slots, the seven metric-clean SimGate wins, unfamiliar analogies, three no-anchor fallbacks and twelve "
                  "matched observed-work histories. Independent control probes separate projection, arithmetic and disclosure from "
                  "downstream judgments. An offline scaffold or an unchanged frozen fallback earns no new emitted-win credit.",
                  "On the metric-clean controls the source of G0-009 gives a perimeter, G0-028 attributes a method without observed "
                  "work, and G0-030 asks to prove quotient equals remainder although every feasible tuple violates it. "
                  "The separate unit tests reconstruct these counterexamples. Original votes and frozen preferences remain historical evidence."])
    lines.append(forensic_controls_report(cp, releases))
    return "\n\n".join(lines) + "\n"


if __name__ == "__main__":
    report = replay()
    destination = HERE / "OFFLINE_REPLAY_SUMMARY.md"
    destination.write_text(report, encoding="utf-8")
    print(destination)
