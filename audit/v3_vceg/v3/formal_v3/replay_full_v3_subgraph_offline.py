"""Replay the public mathematical compilations in the sealed Gate 1 v3 cohort.

Run with the v3 interpreter and -B. The only output file is the sibling report.
Episode labels occur only in retrospective controls and report lookups.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
import argparse
import hashlib
import json
from pathlib import Path
import sys
from xml.etree import ElementTree

sys.dont_write_bytecode = True
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    __package__ = "audit.v3_vceg.v3.formal_v3"

from .ir import ExecutableProblemGraph, SymbolSpec, canonical_hash
from .dual_align_v3 import verify_dual_formalization_v3
from .transfer_verify_v3 import PartitionAdaptation, TransferProposal, verify_transfer_v3

V3 = Path(__file__).resolve().parents[1]
FULL = V3 / "gate1_v3/full_v3"
REPORT = Path(__file__).with_name("SUBGRAPH_OFFLINE_REPLAY_REPORT.md")
# Captured from all 685 files before implementing Route A.
BEFORE_SHA256 = "391d9f358eda18b9a7e9761bbbab4fa8d5c319919d420482b71249720fd5783a"
COHORTS = {"outcome_only": (40, 23, 7, 15), "observed_work": (12, 9, 1, 5)}
COMPONENTS = (Path(__file__), *(Path(__file__).with_name(name) for name in (
    "dag_solution_graph.py", "subgraph_transfer.py", "transfer_verify_v3.py", "ir.py",
    "sandbox_solver.py", "dual_align_v3.py", "work_left_guard.py", "receipt_schemas.json")),
    V3 / "gate1_v3/bridge.py", V3 / "epistemic_v3/value_and_risk_gate.py")


def _manifest():
    return {p.relative_to(FULL).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(FULL.rglob("*")) if p.is_file()}


def _digest(manifest):
    return hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _source_manifest():
    return {p.relative_to(V3).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in COMPONENTS}


def _check(test, reason):
    if not test:
        raise ValueError(reason)


def _network_guard(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"}:
        raise RuntimeError("offline replay blocked a network operation")


def _alignment(pair):
    return (pair or {}).get("alignment", {}).get("status", "MISSING")


def _lesson(pair):
    lesson = (pair.get("pedagogy") or {}).get("primary") or {}
    if lesson.get("status") != "VERIFIED":
        return False, lesson.get("reason", "missing teaching graph").strip()
    ops = dict.fromkeys(step["operation"] for step in lesson["graph"]["solution"]["steps"])
    return True, ", ".join(ops)


@dataclass
class Row:
    episode: str
    condition: str
    anchor: str
    target: str
    before: str
    old_reason: str
    lessons: tuple
    category: str
    cert: object
    sides: str

    @property
    def aligned(self):
        return self.anchor == self.target == "VERIFIED"

    @property
    def verified(self):
        return self.cert is not None and self.cert.status == "VERIFIED"


def _check_graph_pair(pair):
    # The stage stored commitments to both math graphs, before any teaching graph.
    digests = {}
    for side in ("primary", "independent"):
        digest = canonical_hash(pair[side])
        attempts = pair["compilation_attempts"][side]
        _check(any(a.get("admitted") and a.get("graph_sha256") == digest for a in attempts),
               f"missing compilation commitment to {side}")
        digests.setdefault(digest, []).append(side)
    return digests


def _episode(cp):
    from ..gate1_v3.bridge import verify_aligned_subgraph_transfer
    formal = cp["formal"]
    a, t = formal["anchor"], formal["target"]
    statuses = _alignment(a), _alignment(t)
    aligned = statuses == ("VERIFIED", "VERIFIED")
    sides = ""
    lessons = ()
    category = ""
    old = formal["transfer"]
    if aligned:
        maps = _check_graph_pair(a), _check_graph_pair(t)
        lessons = _lesson(a), _lesson(t)
        if old["status"] != "VERIFIED":
            if not all(ok for ok, _ in lessons):
                category = "Teaching-graph admission"
            else:
                common = set(lessons[0][1].split(", ")) & set(lessons[1][1].split(", "))
                category = ("Rejected role mapping" if common - {"arithmetic", "compose"}
                            else "No common named operation")
    # No old proposal, teaching graph, transfer verdict, baseline text or episode identity
    # is an input to discovery. The adapter receives just the committed math pair.
    def blind(pair):
        if pair is None:
            return None
        alignment = pair["alignment"]
        states = {side: {"status": (alignment.get(side) or {}).get("status")}
                  for side in ("primary_result", "independent_result")}
        return {**{k: pair[k] for k in ("primary", "independent", "compilation_attempts") if k in pair},
                "alignment": {"status": alignment["status"], **states}}
    cert = verify_aligned_subgraph_transfer(blind(a), blind(t), timeout_ms=4000)
    if not aligned:
        _check(cert is None, "missing blind alignment passed the entry gate")
    if cert is not None:
        data = cert.to_dict()
        _check(data.pop("sha256") == canonical_hash(data), "invalid replay receipt digest")
        if cert.status == "VERIFIED":
            _check(cert.anchor_sha256 in maps[0] and cert.target_sha256 in maps[1],
                   "certificate refers to a different math graph")
            sides = " / ".join("=".join(mapping[h]) for mapping, h in
                               zip(maps, (cert.anchor_sha256, cert.target_sha256)))
            _check(cert.target_path and cert.unfinished_target_operation and cert.domain_witness is not None,
                   "verified receipt lacks domain or continuation evidence")
    return Row(cp["episode_id"], cp["condition"], *statuses, old["status"], old["reason"],
               lessons, category, cert, sides)


def _graph(row, which="target", side="primary"):
    return ExecutableProblemGraph.from_dict(row["formal"][which][side])


def _guard_inventory(cps, rows):
    from .dag_solution_graph import synthesize_dag
    from .work_left_guard import check_work_left
    counts = Counter()
    failures = []
    for key, row in rows.items():
        if not row.aligned:
            continue
        for side in ("anchor", "target"):
            for compiler in ("primary", "independent"):
                g = _graph(cps[key], side, compiler)
                try:
                    dag = synthesize_dag(g, timeout_ms=4000)
                    _check(len(dag.terminals) == len(g.requested_slots), "ordered terminal count mismatch")
                    work = check_work_left(dag.solution, dag.public_facts, (), (),
                                           protected_answers=dag.protected_answers, public_stem=g.stem)
                    counts[side, compiler, work.status] += 1
                    if work.status == "UNKNOWN":
                        failures.append((*key, side, compiler, work.reason))
                except (ValueError, ArithmeticError) as exc:
                    counts[side, compiler, "DAG_ERROR"] += 1
                    failures.append((*key, side, compiler, str(exc)))
    return counts, failures


def _negatives(cps, rows):
    """Force each named wrong hypothesis, independently from open discovery."""
    from .dag_solution_graph import synthesize_dag
    from .subgraph_transfer import verify_relations
    from .work_left_guard import check_work_left
    from ..epistemic_v3.evidence_ledger import EvidenceLedger
    from ..epistemic_v3.value_and_risk_gate import score_marginal_value
    from ..gate1_v3.bridge import bound_graph, project_receipts
    from ..gate1_v3.rewrite_gen_v3 import check_candidate_work

    probes = []

    def record(case, name, good, observed):
        probes.append((case, name, "rejected" if good else "FAILED", observed))

    def case(n, condition="outcome_only"):
        # Select benchmark fixtures for auditing only. No case ID enters a proof.
        return cps[condition, f"G0-{n:03}"]

    def relation(n, label, left, right, inputs, domain):
        proof = verify_relations(left, right, tuple(SymbolSpec(k, "integer") for k in (*inputs, "out")),
                                 domain=tuple(domain), timeout_ms=4000)
        record(case(n)["episode_id"], label, proof.status == "REFUTED" and bool(proof.counterexample),
               f"{proof.status} · {left} versus {right} · counterexample {json.dumps(proof.counterexample, sort_keys=True)}")

    def projection(n, name, target, wrong):
        proof = verify_dual_formalization_v3(target, wrong, stem=target.stem, timeout_ms=4000)
        fields = [c.get("field", "") for c in proof.conflicts]
        # A malformed graph or a solver timeout cannot count as a refutation.
        solved = (proof.primary_result or {}).get("status") == (proof.independent_result or {}).get("status") == "VERIFIED"
        record(case(n)["episode_id"], name, proof.status == "REFUTED" and solved, f"{proof.status} · {', '.join(fields)}")

    def select(graph, expr):
        return replace(graph, requested_slots=(replace(graph.requested_slots[0], expression=expr),))

    relation(1, "Larger share projected onto the smaller share",
             "out * (ratio + 1) == total * ratio", "out * (ratio + 1) == total",
             ("ratio", "total"), ("ratio > 1", "total > 0"))
    g = _graph(case(1))
    projection(1, "Larger shelf quantity on frozen target", g, select(g, "second_final"))

    g = _graph(case(7, "observed_work"))
    projection(7, "Stop at union and omit the students outside both sets", g, select(g, "25 + 22 - 9"))
    relation(9, "Border population used as the filled square population",
             "out == 4*side - 4", "out == side*side", ("side",), ("side > 2",))
    g = _graph(case(11, "observed_work"))
    projection(11, "Old absolute holding substituted for the requested ratio", g,
               replace(g, requested_slots=(replace(g.requested_slots[0], expression="wrong"), g.requested_slots[1])))
    g = _graph(case(12))
    projection(12, "Student total submitted before applying the last seating rule", g, select(g, "s"))
    g = _graph(case(13), side="independent")
    # Recover the common cardinality from the target marginal equation.
    projection(13, "Intersection substituted for first-only", g, select(g, "20 - only_sci"))
    g = _graph(case(18), side="independent")
    projection(18, "Only the catch-up time supplied for a two-blank request", g,
               replace(g, requested_slots=g.requested_slots[:1]))

    cp = case(23)
    a, t = (ExecutableProblemGraph.from_dict(cp["formal"][s]["pedagogy"]["primary"]["graph"])
            for s in ("anchor", "target"))
    raw = dict(cp["formal"]["transfer"]["proposal"])
    part = PartitionAdaptation(**raw.pop("partition"))
    proposal = TransferProposal(**raw, partition=part)
    for label, bad in (("Ordered plates", replace(part, distinguishable=True)),
                       ("Four parts", replace(part, parts=4))):
        proof = verify_transfer_v3(a, t, replace(proposal, partition=bad))
        record(cp["episode_id"], label, proof.status == "REFUTED" and bool(proof.counterexample),
               f"{proof.status} · {proof.reason} · counterexample {json.dumps(proof.counterexample, sort_keys=True)}")
    rel = cp["releases"]
    edit = rel["VCEG_v3_AlwaysVerified"]
    args = (edit["hint"], rel["VCEG_v3_Cached_b"]["hint"], rel["VCEG_v3_NoHistory_Rewrite"]["hint"],
            cp["projected_transfer"], edit["projected_work"], edit["whole_text_audit"])
    score = score_marginal_value(*args)
    record(cp["episode_id"], "Frozen redundant partition edit", not score["eligible"] and "baseline_redundancy" in score["reasons"],
           f"eligible={score['eligible']}, score={score['score']}, reasons={', '.join(score['reasons'])}")
    row = rows[cp["condition"], cp["episode_id"]]
    _check(row.verified, "new partition certificate missing for marginal-value control")
    cert = row.cert
    a, t = (bound_graph(cp["formal"][s], digest) for s, digest in
            (("anchor", cert.anchor_sha256), ("target", cert.target_sha256)))
    dag = synthesize_dag(t, timeout_ms=cert.timeout_ms)
    candidate, baseline, rewrite = args[:3]
    work = check_work_left(dag.solution, dag.public_facts, (), candidate,
                           protected_answers=dag.protected_answers, public_stem=t.stem)
    projected, checked_work = project_receipts(transfer=cert, work=work, cached_b=baseline, candidate=candidate,
        no_history_rewrite=rewrite, ledger=EvidenceLedger.from_dict(edit["ledger"]), anchor_graph=a,
        target_graph=t, public_stem=t.stem)
    score = score_marginal_value(candidate, baseline, rewrite, projected, checked_work, edit["whole_text_audit"])
    record(cp["episode_id"], "Same redundant edit with the newly projected symbolic certificate and DAG",
           not score["eligible"] and "baseline_redundancy" in score["reasons"] and checked_work["status"] == "PASS",
           f"work={checked_work['status']}, eligible={score['eligible']}, score={score['score']}, reasons={', '.join(score['reasons'])}")

    g = _graph(case(32))
    projection(32, "Final holding submitted as amount received", g, select(g, "m1"))
    # Remove the equality connecting the final stock to the requested transfer.
    dag = synthesize_dag(g, timeout_ms=4000)
    relation_indexes = {c.expression: i for i, c in enumerate(g.constraints)}
    ratio = dag.nodes_for_origin("constraint", relation_indexes["m1 == 2 * h1"])
    change = dag.nodes_for_origin("constraint", relation_indexes["m1 == m0 + x"])
    complete = dag.certify_reachability(ratio)["path"]
    _check(change and set(change) <= set(complete), "final-minus-initial relation absent from complete DAG")
    partial = tuple(k for k in complete if k not in change)
    try:
        dag.certify_reachability(ratio, path=partial)
    except ValueError as exc:
        record(case(32)["episode_id"], "Omit final-minus-initial relation from the path", True, str(exc))
    else:
        record(case(32)["episode_id"], "Omit final-minus-initial relation from the path", False, "partial DAG passed")
    row = rows["outcome_only", case(32)["episode_id"]]
    if row.verified:
        a, t = (next(_graph(case(32), s, k) for k in ("primary", "independent")
                     if canonical_hash(case(32)["formal"][s][k]) == digest)
                for s, digest in (("anchor", row.cert.anchor_sha256), ("target", row.cert.target_sha256)))
        bad = verify_transfer_v3(a, t, target_path=tuple(row.cert.target_path[:-1]), timeout_ms=4000)
        record(row.episode, "Omit last target-path step", bad.status == "REFUTED", f"{bad.status} · {bad.reason}")

    relation(33, "Impose old stock conservation on unequal inflow and outflow",
             "out == initial", "out == initial + incoming - outgoing", ("initial", "incoming", "outgoing"),
             ("incoming > 0", "outgoing > 0", "initial >= outgoing", "incoming != outgoing"))
    g = _graph(case(33))
    projection(33, "Final stock submitted for the initial stock", g, select(g, "x - 3"))
    g = _graph(case(35))
    projection(35, "Union submitted for neither", g, select(g, "100 - (" + g.requested_slots[0].expression + ")"))
    g = _graph(case(40))
    projection(40, "Minimum feasible intersection submitted for maximum", g,
               replace(g, objective=replace(g.objective, sense="minimize")))
    relation(40, "Union submitted for maximum possible intersection", "out == a + b - common",
             "(a <= b and out == a) or (b < a and out == b)", ("a", "b", "common"),
             ("a > 0", "b > 0", "common >= 0", "common <= a", "common <= b"))

    path = V3 / "gate1_v3/smoke_v3_r5/checkpoints/outcome_only/G0-036.json"
    cp = json.loads(path.read_bytes())
    _check(_alignment(cp["formal"]["target"]) == "VERIFIED", "R5 target alignment missing")
    target = _graph(cp)
    dag = synthesize_dag(target, timeout_ms=4000)
    cache = cp["releases"]["VCEG_v3_Cached_b"]["hint"]
    cache_work = check_work_left(dag.solution, dag.public_facts, (), cache,
                                 protected_answers=dag.protected_answers, public_stem=target.stem)
    _check(cache_work.status == "MEANINGFUL_WORK_PRESERVED" and cache_work.remaining_decisions,
           "standalone synthesized DAG failed the matched R5 open-question control")
    for arm in ("NoHistory_Rewrite", "Unfamiliar_Analogy", "Normalized_v2", "AlwaysVerified"):
        edit = cp["releases"]["VCEG_v3_" + arm]
        context = dict(cp["work_context"], public_stem=target.stem)
        work = check_candidate_work(edit["hint"], context)
        record(cp["episode_id"], f"Archived R5 verbal setup · {arm}",
               work.status == "TERMINAL_SETUP_DISCLOSURE" and work.remaining_decisions == 0,
               f"{work.status} · {work.remaining_decisions} decisions left")
        work = check_work_left(dag.solution, dag.public_facts, (), edit["hint"],
                               protected_answers=dag.protected_answers, public_stem=target.stem)
        record(cp["episode_id"], f"Same R5 text with standalone synthesized DAG · {arm}",
               work.status == "TERMINAL_SETUP_DISCLOSURE" and work.remaining_decisions == 0,
               f"{work.status} · {work.remaining_decisions} decisions left")
    return probes


def _table(cols, data):
    def row(values):
        return "| " + " | ".join(str(v).replace("|", "\\|").replace("\n", " ") for v in values) + " |"
    return "\n".join([row(cols), row(["---"] * len(cols)), *(row(v) for v in data)])


def _disposition(row):
    if row.verified:
        return "Retained" if row.before == "VERIFIED" else "Recovered"
    if row.before == "VERIFIED":
        return "Lost"
    return "Abstained" if row.aligned else "Ineligible"


def _origin_details(cert, side):
    graph = cert.subgraph
    details = [o["query"][1] for o in cert.obligations
               if o["name"].startswith("extract ") and len(o["query"]) > 1]
    n = len(graph["anchor_mapping"].get("occurrences", [graph["anchor_mapping"]]))
    values = details[:n] if side == "anchor" else details[n:]
    return " · ".join(dict.fromkeys(values)) or graph[side + "_relation"]


def _test_section(path):
    """Summarize the supplied complete pytest run separately from the replay."""
    if path is None:
        return []
    path = path.resolve(strict=True)
    _check(path.is_relative_to(V3), "pytest receipt must reside under v3")
    raw = path.read_bytes()
    root = ElementTree.fromstring(raw)
    cases = list(root.iter("testcase"))
    suites = list(root.iter("testsuite"))
    _check(suites and all(int(s.attrib.get(k, "0")) == 0 for s in suites for k in ("errors", "failures", "skipped")),
           "pytest reports an unsuccessful suite")
    subtests = sum(int(s.attrib["tests"]) for s in suites) - len(cases)
    _check(subtests >= 0, "pytest XML count mismatch")
    _check(cases and all(not any(c.find(tag) is not None for tag in ("error", "failure", "skipped"))
                         for c in cases), "pytest receipt contains skipped or failed cases")
    grouped = Counter()
    modules = Counter()
    for c in cases:
        parts = c.attrib["classname"].split(".")
        suite = next((s for s in ("formal_v3", "epistemic_v3", "gate1_v3") if s in parts), None)
        _check(suite, "unrecognized suite in JUnit receipt")
        grouped[suite] += 1
        modules[parts[-1]] += 1
    _check(len(grouped) == 3 and modules["test_v3_integration"] == 15 and modules["test_subgraph_transfer"] > 0,
           "incomplete aggregate pytest receipt")
    return ["## Regression suites",
            "All cases in the supplied aggregate pytest run passed. The integration and subgraph files are "
            "subsets of the gate and formal suites, respectively.",
            _table(("Suite or included file", "Passed"),
                   [(s + "/tests", grouped[s]) for s in ("formal_v3", "epistemic_v3", "gate1_v3")]
                   + [("All distinct cases", len(cases)), ("Additional passing subtests", subtests),
                      ("Included test_v3_integration.py", modules["test_v3_integration"]),
                      ("Included test_subgraph_transfer.py", modules["test_subgraph_transfer"])]),
            f"JUnit XML SHA-256 `{hashlib.sha256(raw).hexdigest()}`. "
            "The regression in `gate1_v3/tests/test_b1_authorization.py` reads the original B1 generation "
            "inventory from the frozen lock and checks that authorization rejects the modified implementation. "
            "The original B1 authorization continues to apply only to its sealed pipeline.",
            "To reproduce the suite counts and include them on a fresh replay, run from the repository root.",
            "```sh\nv3=audit/v3_vceg/v3\n"
            'run_dir=$(mktemp -d "$PWD/$v3/.route-a-tests.XXXXXX")\n'
            'TMPDIR="$run_dir" PYTHONDONTWRITEBYTECODE=1 "$v3/.venv/bin/python" -B -m pytest -q -p no:cacheprovider '
            '--basetemp="$run_dir/tmp" --junitxml="$run_dir/suite.xml" "$v3/formal_v3/tests" "$v3/epistemic_v3/tests" "$v3/gate1_v3/tests"\n'
            '"$v3/.venv/bin/python" -B -m audit.v3_vceg.v3.formal_v3.replay_full_v3_subgraph_offline --pytest-xml "$run_dir/suite.xml"\n```']


def _report(rows, probes, before, after, sources, tests, guard_inputs):
    grouped = {c: [r for r in rows if r.condition == c] for c in COHORTS}
    numbers = []
    acceptance = True
    for cond, (size, aligned, prev, goal) in COHORTS.items():
        cohort = grouped[cond]
        old = sum(r.before == "VERIFIED" for r in cohort)
        new = sum(r.verified for r in cohort)
        _check((len(cohort), sum(r.aligned for r in cohort), old) == (size, aligned, prev),
               f"sealed cohort mismatch for {cond}")
        numbers.append((cond, size, aligned, f"{old}/{size}", f"{new}/{size}", f"{new}/{aligned}", f"≥{goal}/{aligned}",
                        sum(_disposition(r) == "Recovered" for r in cohort), sum(_disposition(r) == "Lost" for r in cohort)))
        acceptance &= new >= goal
    prev = sum(r.before == "VERIFIED" for r in rows)
    current = sum(r.verified for r in rows)
    recovered = sum(_disposition(r) == "Recovered" for r in rows)
    lost = sum(_disposition(r) == "Lost" for r in rows)
    numbers.append(("Total", len(rows), sum(r.aligned for r in rows), f"{prev}/{len(rows)}", f"{current}/{len(rows)}",
                    f"{current}/32", "≥20/32", recovered, lost))
    negative = sum(status == "rejected" for _, _, status, _ in probes)
    paragraphs = [
        "# Gate 1 v3 offline symbolic subgraph replay",
        f"Verified transfers changed from **{prev}/52 to {current}/52** on the sealed cohort. "
        f"{recovered} episode–conditions gained a certificate and {lost} previous certificates were lost. "
        + ("Both condition-specific thresholds were met." if acceptance else
         "At least one condition-specific threshold was missed."),
        _table(("Condition", "Assigned", "Dual-aligned", "Frozen transfer", "Replay transfer", "Replay / aligned",
                "Target / aligned", "Recovered", "Lost"), numbers),
        "## Evidence and scope",
        "Each checkpoint contributes one episode–condition. The eligibility gate uses the sealed blind alignment "
        "for each problem and checks both mathematical compilation commitments. The verifier receives only the "
        "two math pairs. The replay recomputes transfer certificates and records the graph representations they "
        "actually bind. Archived teaching-graph diagnostics and transfer verdicts supply the before column only. "
        "No episode labels, learner histories, preference labels, protected answers or official keys are transferred "
        "to discovery. No hint generation, model API, web search, provider judgment or release evaluation ran. "
        "Engine development and replay used these same frozen mathematical graphs and named controls. "
        "The estimates describe retrospective transfer coverage on these 52 conditions. Learner benefit and deployment risk remain unmeasured. "
        "Discovery is bounded by the executable IR, extraction rules and per-query solver deadline. "
        "An UNKNOWN transfer leaves open the possibility of an unrecognized valid mapping.",
        "## Frozen aligned-to-transfer funnel",
    ]
    guard_counts, guard_failures = guard_inputs
    statuses = sorted({status for _, _, status in guard_counts})
    guard_section = [
        "## DAG and work-guard coverage",
        f"The replay checked all {sum(guard_counts.values())} aligned graph occurrences, including both compiler "
        "representations on each side, with an empty candidate and the public givens. "
        f"{sum(guard_counts.values()) - len(guard_failures)} produced an ordered DAG and a determinate guard decision. "
        "A conservative block at empty text means that the public inputs or terminal expression already leave "
        "insufficient work under the guard. This diagnostic measures guard readiness, independently of transfer.",
        _table(("Graph side", "Blind compiler", *statuses),
               [(side, compiler, *(guard_counts[side, compiler, status] for status in statuses))
                for side in ("anchor", "target") for compiler in ("primary", "independent")]),
    ]
    if guard_failures:
        guard_section.append(_table(("Condition", "Episode", "Side", "Compiler", "Failure"), guard_failures))
    rejected = [r for r in rows if r.aligned and r.before != "VERIFIED"]
    bins = Counter(r.category for r in rejected)
    _check(bins == {"Teaching-graph admission": 16, "No common named operation": 6, "Rejected role mapping": 2},
           f"unexpected frozen failures {bins}")
    paragraphs += [
        "The 24 frozen failures comprise 16 unadmitted primary teaching pairs, six pairs with no shared supported "
        "operation, and two incompatible ratio-share projections. Some of the six pairs had a named operation "
        "on one side. Each diagnostic below comes from the corresponding primary teaching view.",
        _table(("Condition", "Episode", "Cause", "Anchor view", "Target view", "Recorded transfer reason"),
               [(r.condition, r.episode, r.category, r.lessons[0][1], r.lessons[1][1], r.old_reason) for r in rejected]),
        "## Episode ledger",
        "Alignment is shown in anchor / target order. Ineligible rows have a missing or unaligned graph. "
        "Primary and independent in the proof column refer to the selected blind compiler representations.",
    ]
    for cond, batch in grouped.items():
        paragraphs.extend(["### " + cond,
            _table(("Episode", "Alignment A / T", "Frozen", "Replay", "Disposition", "Operation or reason", "Proof inputs A / T"),
                   [(r.episode, f"{r.anchor} / {r.target}", r.before, r.cert.status if r.cert else "—",
                     _disposition(r), r.cert.operation if r.verified else (r.cert.reason if r.cert else "alignment gate"),
                     r.sides or "—") for r in batch])])
    named = {3, 5, 6, 8, 12, 14, 15, 20, 22, 25, 28, 29, 33, 34}
    highlighted = [r for r in rows if (r.condition == "outcome_only" and r.episode in {f"G0-{n:03}" for n in named})
                   or (r.condition == "observed_work" and r.episode == "G0-007")]
    _check(len(highlighted) == len(named) + 1, "requested recovery cohort incomplete")
    named_recovered = sum(_disposition(r) == "Recovered" for r in highlighted)
    paragraphs.extend([
        "## Requested recovery checks",
        f"{named_recovered}/{len(highlighted)} named episode–conditions gained a verified transfer.",
        _table(("Condition", "Episode", "Result", "Verified operation or abstention reason"),
               [(r.condition, r.episode, _disposition(r), (r.cert.operation if r.verified else r.cert.reason)
                 if r.cert else "alignment gate") for r in highlighted]),
        "## What the successful mappings cover",
        "The following expressions and declared changes come from the selected certificates. A local "
        "mapping certifies its relation and a target continuation. Counts in the funnel give no additional "
        "credit for teaching an entire strategy, a unit conversion, a factorization or an authentic learner method. "
        "For G0-028 the primary handshake graph supplies precomputed class counts, while the independent "
        "graph expands products. For G0-034 the stair-climbing graph reuses equal elapsed durations. "
        "The milk problem has separate herd-size and day factors. These distinctions constrain the pedagogical interpretation.",
        _table(("Condition", "Episode", "Anchor expression or substep", "Target expression(s) or substep(s)", "Declared changes"),
               [(r.condition, r.episode, _origin_details(r.cert, "anchor"), _origin_details(r.cert, "target"),
                 json.dumps(r.cert.changed_conditions, ensure_ascii=False, sort_keys=True))
                for r in rows if r.verified]),
        "## Adversarial controls and release guards",
        f"**{negative}/{len(probes)} control probes passed.** Forced relation queries seek a counterexample for "
        "the named incompatible observables. Frozen projection checks solve both quantities and compare ordered "
        "outputs. Their role is to test the erroneous hypothesis even on rows ineligible for transfer. "
        "Partition attacks submit explicit incorrect proposals to the verifier. The marginal scorer and the "
        "R5 verbal disclosure guard run on the exact archived candidate text. The matched R5 cache leaves "
        "the numerator as an open question and retains meaningful work on the freshly synthesized DAG. The false-admission count "
        "applies to these named probes. G0-011 observed_work abstains. The full elimination does not reach "
        "the requested ratio blank, and substituting an old absolute holding fails the ordered projection check.",
        _table(("Episode", "Forced hypothesis or candidate", "Result", "Executed evidence"), probes),
        "## Certificate evidence",
        "Each expandable receipt includes its complete JSON, solver queries and statuses, counterfactual "
        "domain witness, role maps and ordered continuations. To check a receipt commitment, remove its "
        "`sha256` field and apply the IR canonical hash. Local solver models use public graph inputs.",
    ])
    for r in rows:
        if not r.verified:
            continue
        cert = r.cert
        artifact = json.dumps(cert.to_dict(), ensure_ascii=False, sort_keys=True, indent=2)
        paragraphs.append(f"<details><summary>{r.condition} / {r.episode} · {cert.operation}</summary>\n\n"
                          f"```json\n{artifact}\n```\n\n</details>")
    paragraphs.extend(guard_section)
    paragraphs.extend(tests)
    paragraphs.extend([
        "## Archive integrity and reproduction",
        f"All **{len(before)} files** match byte-for-byte by SHA-256. Before implementation and before replay, the "
        f"manifest digest was `{BEFORE_SHA256}`. After replay the digest was `{_digest(after)}`. "
        "The manifest hashes each file including hidden files and SQLite sidecars, then hashes the compact "
        "sorted JSON object mapping archive-relative POSIX paths to their file digests. The replay compares "
        "every entry and verifies the preimplementation commitment before it writes this report.",
        "Run from the repository root with the v3 interpreter.",
        "```sh\naudit/v3_vceg/v3/.venv/bin/python -B -m audit.v3_vceg.v3.formal_v3.replay_full_v3_subgraph_offline\n```",
        _table(("Replay component under v3", "SHA-256"), sources.items()),
    ])
    return "\n\n".join(paragraphs) + "\n", bool(acceptance and negative == len(probes) and not guard_failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pytest-xml", "--pytest-junit", dest="pytest_junit", type=Path,
                        help="include counts from a complete existing pytest JUnit XML under v3")
    options = parser.parse_args()
    sys.addaudithook(_network_guard)
    before = _manifest()
    _check(len(before) == 685 and _digest(before) == BEFORE_SHA256, "frozen preimplementation manifest mismatch")
    sources = _source_manifest()
    cps = {}
    rows = {}
    for path in sorted((FULL / "checkpoints").glob("*/*.json")):
        cp = json.loads(path.read_bytes())
        key = cp["condition"], cp["episode_id"]
        _check(key == (path.parent.name, path.stem) and key not in cps, "checkpoint identity mismatch")
        cps[key] = cp
        rows[key] = _episode(cp)
    probes = _negatives(cps, rows)
    guards = _guard_inventory(cps, rows)
    after = _manifest()
    _check(before == after, "frozen archive changed during replay")
    _check(sources == _source_manifest(), "implementation changed during replay")
    report, passed = _report(list(rows.values()), probes, before, after, sources, _test_section(options.pytest_junit), guards)
    REPORT.write_text(report, encoding="utf-8")
    print(report.split("\n\n")[1])
    print(f"{sum(p[2] == 'rejected' for p in probes)}/{len(probes)} control probes passed; manifest {_digest(after)}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
