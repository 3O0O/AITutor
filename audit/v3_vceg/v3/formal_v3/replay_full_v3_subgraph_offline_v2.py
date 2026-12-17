"""Read-only sealed replay with separate relation and action counts.

Run from v3 with .venv/bin/python -B formal_v3/replay_full_v3_subgraph_offline_v2.py
Add --baseline-v3 /path/to/prechange/v3 for a fresh two-engine comparison.
Only the sibling V2 report is written. Never invoke the V1 report writer.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from datetime import datetime
import hashlib
from importlib import import_module, util
from itertools import product
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    __package__ = "audit.v3_vceg.v3.formal_v3"

from . import replay_full_v3_subgraph_offline as replay
from .replay_full_v3_subgraph_offline import (
    V3, FULL, _alignment, _check, _check_graph_pair, _digest, _graph, _manifest, _table,
)
from .dag_solution_graph import synthesize_dag
from .dual_align_v3 import verify_dual_formalization_v3
from .ir import ExecutableProblemGraph, SymbolSpec, canonical_hash
from .work_left_guard import public_closure, require_open_decision
from .transfer_verify_v3 import PartitionAdaptation, TransferProposal, verify_transfer_v3
from ..gate1_v3.bridge import verify_aligned_subgraph_transfer

REPORT = Path(__file__).with_name("SUBGRAPH_OFFLINE_REPLAY_V2_REPORT.md")
PINNED_V1 = "80a7d3ac5c6e4bb77c5228df6f342d184098c282e3c7673f5b69956d5d4b053d"
PLAN_V1 = "a57e7329fb90efb2fc06011829e44f0648f95cde1919d7722aa3679be6bd9546"
TIMEOUT = 4000
SIDES = ("primary", "independent")
R5 = V3 / "gate1_v3/smoke_v3_r5/checkpoints/outcome_only/G0-036.json"


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inputs():
    return {**replay._source_manifest(), **{
        p.relative_to(V3).as_posix(): _sha(p) for p in (
            Path(__file__).resolve(), replay.REPORT, R5, V3 / "formal_v3/verbal_setup.py",
            V3 / "gate1_v3/rewrite_gen_v3.py", V3 / "gate1_v3/pedagogy_r3.py",
            V3 / "epistemic_v3/evidence_ledger.py", V3 / "epistemic_v3/whole_text_auditor.py",
        )}}


def _archived():
    _check(_sha(replay.REPORT) == PINNED_V1, "unrecognized V1 input")
    raw = replay.REPORT.read_text(encoding="utf-8")
    pattern = r"<details><summary>(\w+) / (G0-\d+) · ([^<]+)</summary>\n\n```json\n(.*?)\n```"
    certs = {}
    for condition, episode, op, blob in re.findall(pattern, raw, re.S):
        cert = json.loads(blob)
        receipt_digest = cert.pop("sha256")
        _check(receipt_digest == canonical_hash(cert), "invalid archived commitment")
        _check(cert["status"] == "VERIFIED" and cert["operation"] == op, "invalid V1 label")
        _check(cert["unfinished_target_operation"]["step_id"] == cert["subgraph"]["target_outputs"][-1],
               "V1 terminal count changed")
        _check((condition, episode) not in certs, "duplicate V1 row")
        certs[condition, episode] = dict(cert, sha256=receipt_digest)
    probes = re.findall(r"^\| (G0-\d+) \| ([^|]+) \| rejected \|", raw, re.M)
    components = dict(re.findall(r"^\| (\S+) \| ([a-f0-9]{64}) \|$", raw, re.M))
    _check((len(certs), len(probes), len(components)) == (28, 28, 11), "incomplete V1 records")
    return certs, probes, components


def _load_baseline(root, components):
    """Load a separately preserved V1 checkout in its own module namespace."""
    root = root.resolve(strict=True)
    _check(root != V3 and all(_sha(root / name) == digest for name, digest in components.items()),
           "pre-change files do not match the V1 source manifest")
    spec = util.spec_from_file_location("_v1_sealed_replay", root / "__init__.py")
    mod = sys.modules[spec.name] = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    old = import_module(spec.name + ".formal_v3.replay_full_v3_subgraph_offline")
    _check(old._source_manifest() == components, "V1 module provenance mismatch")
    # V1 uses V3 for the separate R5 fixture. Both matchers read identical inputs.
    old.V3 = V3
    old.FULL = FULL
    return old


def _blind(pair):
    if not pair:
        return None
    fields = {k: pair[k] for k in (*SIDES, "compilation_attempts") if k in pair}
    alignment = pair["alignment"]
    return dict(fields, alignment=dict(status=alignment["status"], **{
        side: {"status": (alignment.get(side) or {}).get("status")}
        for side in ("primary_result", "independent_result")}))


def _check_receipt(cert, cp):
    data = cert.to_dict()
    _check(data.pop("sha256") == canonical_hash(data), "bad V2 receipt digest")
    _check(cert.timeout_ms == TIMEOUT, "solver budget changed")
    for name in ("anchor", "target"):
        _check(data[name + "_sha256"] in _check_graph_pair(cp["formal"][name]),
               "V2 selected an uncommitted graph")
    if cert.status != "VERIFIED":
        _check(not cert.unfinished_target_operation, "failed relation carries a decision")
        return
    _check(cert.target_path and cert.domain_witness is not None, "missing path or witness")
    target = next(_graph(cp, "target", s) for s in SIDES
                  if canonical_hash(cp["formal"]["target"][s]) == cert.target_sha256)
    dag = synthesize_dag(target, timeout_ms=TIMEOUT)
    _check(tuple(cert.reachable_terminals) == dag.terminals, "ordered terminals differ")
    closure = public_closure(dag.solution, dag.public_facts, protected_answers=dag.protected_answers,
                             coverage_obligations=cert.coverage_obligations, public_stem=target.stem)
    _check(closure["open_before"] == cert.open_before and closure["open_after"] == cert.open_after,
           "frontier mismatch on replay")
    if cert.decision_status != "VERIFIED":
        _check(not cert.unfinished_target_operation and not cert.matched_decision_ids_by_route,
               "unproved decision published as unfinished")
        return
    require_open_decision(closure, cert.matched_decision_ids_by_route)
    meaningful = {n.id for n in dag.nodes if n.kind == "MEANINGFUL_DECISION"}
    decision = cert.unfinished_target_operation["step_id"]
    _check(decision in meaningful and decision not in dag.terminals, "terminal or routine action")
    _check(all(ids == [decision] for ids in cert.matched_decision_ids_by_route.values())
           and cert.decision_binding["step_id"] == decision, "inconsistent witness")


def _episode(cp):
    a, t = (cp["formal"][key] for key in ("anchor", "target"))
    states = (_alignment(a), _alignment(t))
    cert = verify_aligned_subgraph_transfer(_blind(a), _blind(t), timeout_ms=TIMEOUT)
    _check((cert is not None) == (states == ("VERIFIED", "VERIFIED")), "alignment gate discrepancy")
    if cert is not None:
        _check_receipt(cert, cp)
    return replay.Row(cp["episode_id"], cp["condition"], *states, cp["formal"]["transfer"]["status"],
                      "", (), "", cert, "")


def _matrix(engine, cps, rows):
    """Force all four representation pairings, independent of bridge short-circuiting."""
    result = {}
    for key, row in rows.items():
        if not row.aligned:
            continue
        distinct = {}
        for a, t in product(SIDES, repeat=2):
            pair = (engine._graph(cps[key], "anchor", a), engine._graph(cps[key], "target", t))
            identity = tuple(g.sha256 for g in pair)
            if identity not in distinct:
                proof = engine.verify_transfer_v3(*pair, timeout_ms=TIMEOUT)
                if engine is replay:
                    _check_receipt(proof, cps[key])
                distinct[identity] = proof
            result[key, a, t] = distinct[identity]
    return result


def _action(cert):
    return bool(cert and cert.status == "VERIFIED" and cert.decision_status == "VERIFIED")


def _representation_counts(matrix, legacy=False):
    rows = []
    for a, t in product(SIDES, repeat=2):
        group = [p for (_, x, y), p in matrix.items() if (x, y) == (a, t)]
        counts = Counter(p.status for p in group)
        _check(len(group) == 32 and counts.keys() <= {"UNKNOWN", "VERIFIED", "REFUTED"},
               "unexpected representation result")
        rows.append(("V1" if legacy else "V2", a, t, len(group), counts["VERIFIED"],
                     counts["REFUTED"], counts["UNKNOWN"], "—" if legacy else sum(map(_action, group))))
    return rows


def _controls(cps, rows, probe_names):
    """Run the same 28 forced inputs, including the two using new certificates.

    The V1 helper assumes G0-023 always has a releasable action. Here that
    particular probe must also distinguish a deliberate action veto from any
    accidental exception. The exact case and label sequence comes from V1.
    """
    from .subgraph_transfer import verify_relations
    from .work_left_guard import check_work_left
    from ..epistemic_v3.evidence_ledger import EvidenceLedger
    from ..epistemic_v3.value_and_risk_gate import score_marginal_value
    from ..gate1_v3.bridge import bound_graph, project_receipts
    from ..gate1_v3.rewrite_gen_v3 import check_candidate_work

    probes = []

    def record(n, passed, evidence):
        episode, label = probe_names[len(probes)]
        _check(episode == f"G0-{n:03}", "wrong fixture or control order")
        _check(passed, f"control failure: {episode} {label} {evidence}")
        probes.append((episode, label, "rejected", evidence))

    def relation(n, left, right, names, guards):
        proof = verify_relations(left, right, tuple(SymbolSpec(k, "integer") for k in (*names, "out")),
                                 domain=tuple(guards), timeout_ms=TIMEOUT)
        record(n, proof.status == "REFUTED" and bool(proof.counterexample),
               f"{proof.status} · {json.dumps(proof.counterexample, sort_keys=True)}")

    def projection(n, expr=None, *, independent=False, observed=False, truncate=False, minimize=False):
        key = "observed_work" if observed else "outcome_only", f"G0-{n:03}"
        g = _graph(cps[key], side="independent" if independent else "primary")
        if truncate:
            wrong = replace(g, requested_slots=g.requested_slots[:1])
        elif minimize:
            wrong = replace(g, objective=replace(g.objective, sense="minimize"))
        else:
            first, *more = g.requested_slots
            wrong = replace(g, requested_slots=(replace(first, expression=expr(g) if callable(expr) else expr), *more))
        proof = verify_dual_formalization_v3(g, wrong, stem=g.stem, timeout_ms=TIMEOUT)
        solved = all((side or {}).get("status") == "VERIFIED" for side in
                     (proof.primary_result, proof.independent_result))
        record(n, solved and proof.status == "REFUTED",
               f"{proof.status} · " + ", ".join(c["field"] for c in proof.conflicts))

    relation(1, "out * (ratio + 1) == total * ratio", "out * (ratio + 1) == total",
             ("ratio", "total"), ("ratio > 1", "total > 0"))
    projection(1, "second_final")
    projection(7, "25 + 22 - 9", observed=True)
    relation(9, "out == 4*side - 4", "out == side*side", ("side",), ("side > 2",))
    projection(11, "wrong", observed=True)
    projection(12, "s")
    projection(13, "20 - only_sci", independent=True)
    projection(18, independent=True, truncate=True)

    key = "outcome_only", "G0-023"
    cp = cps[key]
    a, t = (ExecutableProblemGraph.from_dict(cp["formal"][s]["pedagogy"]["primary"]["graph"])
            for s in ("anchor", "target"))
    raw = dict(cp["formal"]["transfer"]["proposal"])
    part = PartitionAdaptation(**raw.pop("partition"))
    for mutant in (replace(part, distinguishable=True), replace(part, parts=4)):
        proof = verify_transfer_v3(a, t, TransferProposal(**raw, partition=mutant))
        record(23, proof.status == "REFUTED" and bool(proof.counterexample),
               f"{proof.reason} · {json.dumps(proof.counterexample, sort_keys=True)}")
    rel = cp["releases"]
    edit = rel["VCEG_v3_AlwaysVerified"]
    texts = (edit["hint"], rel["VCEG_v3_Cached_b"]["hint"], rel["VCEG_v3_NoHistory_Rewrite"]["hint"])
    score = score_marginal_value(*texts, cp["projected_transfer"], edit["projected_work"], edit["whole_text_audit"])
    record(23, not score["eligible"] and "baseline_redundancy" in score["reasons"],
           ", ".join(score["reasons"]))
    cert = rows[key].cert
    _check(rows[key].verified, "missing partition relation for action test")
    a, t = (bound_graph(cp["formal"][s], digest) for s, digest in
            (("anchor", cert.anchor_sha256), ("target", cert.target_sha256)))
    dag = synthesize_dag(t, timeout_ms=TIMEOUT)
    work = check_work_left(dag.solution, dag.public_facts, (), texts[0],
                           protected_answers=dag.protected_answers, public_stem=t.stem)
    try:
        projected, checked = project_receipts(
            transfer=cert, work=work, cached_b=texts[1], candidate=texts[0],
            no_history_rewrite=texts[2], ledger=EvidenceLedger.from_dict(edit["ledger"]),
            anchor_graph=a, target_graph=t, public_stem=t.stem)
    except ValueError as exc:
        record(23, not _action(cert) and str(exc) == "verified relation has no actionable matched decision",
               f"V2 action veto · {exc}")
    else:
        score = score_marginal_value(*texts, projected, checked, edit["whole_text_audit"])
        record(23, _action(cert) and not score["eligible"] and "baseline_redundancy" in score["reasons"],
               ", ".join(score["reasons"]))

    key = "outcome_only", "G0-032"
    projection(32, "m1")
    g = _graph(cps[key])
    dag = synthesize_dag(g, timeout_ms=TIMEOUT)
    indices = {c.expression: i for i, c in enumerate(g.constraints)}
    ratio = dag.nodes_for_origin("constraint", indices["m1 == 2 * h1"])
    change = dag.nodes_for_origin("constraint", indices["m1 == m0 + x"])
    complete = dag.certify_reachability(ratio)["path"]
    _check(change and set(change) <= set(complete), "missing change on unmodified path")
    try:
        dag.certify_reachability(ratio, path=tuple(k for k in complete if k not in change))
    except ValueError as exc:
        record(32, "path" in str(exc), str(exc))
    else:
        raise ValueError("G0-032 incomplete DAG passed")
    cert = rows[key].cert
    _check(rows[key].verified, "missing complete relation for G0-032 path truncation control")
    a, t = (bound_graph(cps[key]["formal"][s], digest) for s, digest in
            (("anchor", cert.anchor_sha256), ("target", cert.target_sha256)))
    bad = verify_transfer_v3(a, t, target_path=tuple(cert.target_path[:-1]), timeout_ms=TIMEOUT)
    record(32, bad.status == "REFUTED", f"{bad.status} · {bad.reason}")

    relation(33, "out == initial", "out == initial + incoming - outgoing", ("initial", "incoming", "outgoing"),
             ("incoming > 0", "outgoing > 0", "initial >= outgoing", "incoming != outgoing"))
    projection(33, "x - 3")
    projection(35, lambda g: "100 - (" + g.requested_slots[0].expression + ")")
    projection(40, minimize=True)
    relation(40, "out == a + b - common", "(a <= b and out == a) or (b < a and out == b)",
             ("a", "b", "common"), ("a > 0", "b > 0", "common >= 0", "common <= a", "common <= b"))

    cp = json.loads(R5.read_bytes())
    _check(_alignment(cp["formal"]["target"]) == "VERIFIED", "R5 alignment missing")
    g = _graph(cp)
    dag = synthesize_dag(g, timeout_ms=TIMEOUT)

    def standalone(text):
        return check_work_left(dag.solution, dag.public_facts, (), text,
                               protected_answers=dag.protected_answers, public_stem=g.stem)

    cache = standalone(cp["releases"]["VCEG_v3_Cached_b"]["hint"])
    _check(cache.status == "MEANINGFUL_WORK_PRESERVED" and cache.remaining_decisions,
           "R5 open-question positive failed")
    for name in ("NoHistory_Rewrite", "Unfamiliar_Analogy", "Normalized_v2", "AlwaysVerified"):
        hint = cp["releases"]["VCEG_v3_" + name]["hint"]
        for work in (check_candidate_work(hint, dict(cp["work_context"], public_stem=g.stem)), standalone(hint)):
            record(36, work.status == "TERMINAL_SETUP_DISCLOSURE" and work.remaining_decisions == 0,
                   f"{work.status} · {work.remaining_decisions} decisions")
    _check(len(probes) == len(probe_names), "missing control probes")
    return probes


def _action_controls():
    from .ir import RequestedSlot
    graph = ExecutableProblemGraph((), (), (RequestedSlot("quantity", "(31-11)*(8+5)"),),
                                   stem="A 31 dollar fare has an 11 dollar discount. There are 8 adults and 5 children.")
    dag = synthesize_dag(graph, timeout_ms=TIMEOUT)
    selected = dag.nodes_for_origin("slot", 0)
    subtract, add = [next(n.id for n in dag.nodes if n.operation == op) for op in ("subtract", "add")]

    def reach(key, **kwargs):
        return dag.certify_reachability(selected, decision_ids=[key], **kwargs)

    initial = reach(subtract)
    _check(initial["unfinished_target_operation"]["step_id"] == subtract, "open match blocked")
    for kwargs in (dict(candidate_hint="Compute 31-11."), dict(prior_disclosures=("31-11",)),
                   dict(validated_learner_steps=("31-11=20",))):
        result = reach(subtract, **kwargs)
        _check(not result["unfinished_target_operation"] and all(
            add in ids and subtract not in ids for ids in result["open_after"].values()),
            "unrelated open addition substituted for solved subtraction")
    _check(not reach(dag.terminals[0])["unfinished_target_operation"], "terminal sink admitted")
    _check(not reach(selected[0])["unfinished_target_operation"], "alias of terminal admitted")
    return ("The positive control on `(31−11) × (8+5)` admitted the subtraction before disclosure. "
            "The same matched subtraction failed after a candidate supplied it, after an earlier tutor "
            "supplied it and after a validated learner equation supplied it. Addition remained open in "
            "all three cases. Both the terminal sink and its final product alias failed as decision IDs.")


def _delivered(rows, cps):
    """Use historical Full bytes only after both engines finish discovery."""
    from ..gate1_v3.bridge import _matched_closure, bound_graph
    table = []
    for key, row in sorted(rows.items()):
        if not _action(row.cert):
            continue
        cp = cps[key]
        record = cp["releases"]["VCEG_v3_Full"]
        hint = record["hint"]
        digest = hashlib.sha256(hint.encode("utf-8")).hexdigest()
        _check(record["hint_sha256"] == digest, "archived delivery hash mismatch")
        if record["decision"] == "abstain":
            _check(cp["cached_b_sha256"] == digest, "archived fallback differs from cache")
        target = bound_graph(cp["formal"]["target"], row.cert.target_sha256)
        dag = synthesize_dag(target, timeout_ms=TIMEOUT)
        closure = public_closure(dag.solution, dag.public_facts, (), hint, public_stem=target.stem,
                                 protected_answers=dag.protected_answers,
                                 coverage_obligations=row.cert.coverage_obligations)
        _check(closure["delivered_sha256"] == digest, "closure bound to different text")
        try:
            _matched_closure(row.cert.to_dict(), dag.solution, dag.public_facts, dag.protected_answers,
                             (), (), hint, target.stem)
        except ValueError as exc:
            result = str(exc)
            _check(result in {"candidate does not elicit the matched choice",
                              "matched action completed, terminal or not on both frontiers"},
                   f"unexpected delivery error: {result}")
        else:
            result = "PASS"
        binding = row.cert.decision_binding
        action = f" {binding['operator']} ".join(x["expression"] for x in binding["target"])
        table.append((*key, record["decision"], action, closure["open_before"], closure["open_after"],
                      result, digest))
    return [
        "## Archived wording after discovery",
        f"**{sum(item[-2] == 'PASS' for item in table)}/{len(table)}** structural matches also passed "
        "the action check on the exact text returned by the frozen Full arm. This separate replay "
        "uses the target DAG and the delivered bytes, including unchanged fallbacks, after discovery. "
        "Each delivered UTF-8 string matched its archived hint digest and its closure commitment. "
        "Each fallback also matched the cached baseline digest. No whitespace or Unicode normalization "
        "was applied to these byte checks. No prior tutor disclosure or validated learner step for "
        "this target is assumed. The observed "
        "work condition concerns the anchor. This tests only the action guard, with no new release "
        "or judgment. A different open operation cannot replace a supplied one.",
        _table(("Condition", "Episode", "Full disposition", "Matched choice", "Before", "After",
                "Action check on archived text", "Delivered UTF-8 SHA-256"), table),
    ]


def _summary(rows, archived):
    new = {k for k, r in rows.items() if _action(r.cert)}
    retained = archived.keys() & new
    lost = archived.keys() - new
    gained = new - archived.keys()
    reasons = Counter(rows[k].cert.decision_reason.split(":", 1)[0] if rows[k].verified
                      else "relation unavailable" for k in lost)
    lines = [f"**{len(retained)}/28 prior episode–conditions retain a matched decision.** "
             f"{len(lost)} lose that claim and {len(gained)} previously uncovered rows gain it. "
             f"The candidate verifies {len(new)}/52 across all assignments and {len(new)}/32 among "
             "the dual-aligned pairs. All 28 original action IDs point to the last requested terminal. "
             "Every surviving claim therefore requires a different witness.",
             f"Among the {len(lost)} losses, {reasons['terminal_only']} had a modeled route with "
             f"no actionable nonterminal frontier, {reasons['unbound_action']} lacked a grounded action, "
             f"{reasons['incomplete_routes']} lacked a match across routes or representations and "
             f"{reasons['relation unavailable']} lacked a verified relation.",
             "V1 credited a reachable result as unfinished. V2 records the algebraic relation separately. "
             "An actionable proof needs a proper decision ancestor on both frontiers of every covered "
             "route with a common action across representations. An empty disclosure context tests "
             "structural availability only. The replay makes no learner mastery claim and produced "
             "zero new hints. No model, external service, reward evaluator or scheduler was used."]
    groups = []
    for condition in (*replay.COHORTS, "Total"):
        keys = {k for k in rows if condition == "Total" or k[0] == condition}
        accepted = sum(rows[k].verified for k in keys)
        groups.append((condition, len(keys), sum(rows[k].aligned for k in keys),
                       sum(rows[k].before == "VERIFIED" for k in keys), len(archived.keys() & keys),
                       accepted, len(new & keys), len(retained & keys), len(lost & keys), len(gained & keys)))
    lines.append(_table(("Condition", "Assigned", "Aligned", "Frozen Gate 1", "V1", "V2 relation",
                         "V2 decision", "Retained", "Lost", "Gained"), groups))
    transitions = Counter()
    ledger = []
    for key, row in sorted(rows.items()):
        prior = archived.get(key)
        if not row.aligned:
            continue
        cert = row.cert
        action = _action(cert)
        if action:
            result = "retained" if prior else "gained"
            detail = f"{cert.operation} · {cert.unfinished_target_operation['step_id']}"
        else:
            result = "lost" if prior else "unchanged"
            detail = cert.decision_reason if row.verified else cert.reason
        transitions[(result, detail)] += 1
        before = prior["operation"] + " · " + prior["unfinished_target_operation"]["step_id"] if prior else "—"
        ledger.append((*key, before, cert.status, cert.decision_status if row.verified else "—", result, detail))
    lines.extend([
        "## All aligned pairs",
        "The other 20 assignments failed the same alignment gate. The V1 column gives the original "
        "operation and terminal ID. A lost decision can also reflect unsupported correspondence or "
        "incomplete routes. The old ID alone cannot establish why the new proof failed.",
        _table(("Condition", "Episode", "V1 operation · terminal", "V2 relation", "V2 decision",
                "Decision change", "New action or reason"), ledger),
        _table(("Change", "Action or reason", "Rows"),
               [(state, detail, count) for (state, detail), count in sorted(transitions.items())]),
    ])
    return lines


def _legacy(old, cps, archived, names):
    rows = {key: old._episode(cp) for key, cp in cps.items()}
    matched = {k for k, r in rows.items() if r.verified}
    _check(matched == archived.keys(), "V1 admission set changed")
    same = sum(rows[k].cert.sha256 == archived[k]["sha256"] for k in matched)
    matrix = _matrix(old, cps, rows)
    probes = old._negatives(cps, rows)
    _check([(a, b) for a, b, status, _ in probes if status == "rejected"] == names, "V1 controls failed")
    note = (f"Fresh V1 execution matched all {len(matched)} archived admissions and {same}/28 receipt hashes, "
            "and passed the original 28/28 controls. All 11 listed V1 source hashes matched the pre-change copy. "
            "These comparisons use the same input checkpoints, four representation pairings and 4,000 ms "
            "per solver query for each engine.")
    return note, _representation_counts(matrix, legacy=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-v3", type=Path, help="Pre-change source tree with V1 component hashes")
    args = parser.parse_args()
    sys.addaudithook(replay._network_guard)
    before, sources = _manifest(), _inputs()
    _check(len(before) == 685 and _digest(before) == replay.BEFORE_SHA256, "full_v3 manifest mismatch")
    archived, names, components = _archived()
    cps = {}
    for path in sorted((FULL / "checkpoints").glob("*/*.json")):
        cp = json.loads(path.read_bytes())
        key = cp["condition"], cp["episode_id"]
        _check(key == (path.parent.name, path.stem) and key not in cps, "checkpoint identity mismatch")
        cps[key] = cp
    note = "V1 is reconstructed from the verified archive of 28 committed receipts."
    representation_rows = []
    if args.baseline_v3:
        base = _load_baseline(args.baseline_v3, components)
        note, representation_rows = _legacy(base, cps, archived, names)
    rows = {key: _episode(cp) for key, cp in cps.items()}
    for condition, (size, aligned, original, _) in replay.COHORTS.items():
        subset = [row for row in rows.values() if row.condition == condition]
        _check((len(subset), sum(r.aligned for r in subset), sum(r.before == "VERIFIED" for r in subset))
               == (size, aligned, original), "condition counts changed")
    _check(len(rows) == 52 and all(rows[key].aligned for key in archived), "sealed cohort changed")
    matrix = _matrix(replay, cps, rows)
    representation_rows.extend(_representation_counts(matrix))
    probes = _controls(cps, rows, names)
    action_note = _action_controls()
    guards, failures = replay._guard_inventory(cps, rows)
    _check(sum(guards.values()) == 128 and not failures, "missing DAG or indeterminate work guard")
    distinct = len({id(cert) for cert in matrix.values()})
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S %Z")
    report = [
        "# Offline subgraph replay V2",
        f"{stamp} · Local CPU · Development replay on the 40 sealed Gate 1 episode IDs",
        *_summary(rows, archived),
        *_delivered(rows, cps),
        "## Matched solver budgets",
        note,
        f"Each engine's representation audit forces the four ordered combinations on 32 aligned rows. "
        f"The 128 occurrences include {distinct} distinct graph pairs after collapsing duplicate bytes "
        "within each row. Counts overlap. They are separate from the bridge result above. UNKNOWN "
        "includes unsupported mappings and incomplete proofs. Graph-only discovery receives committed "
        "math inputs and alignment statuses. The episode IDs and prior receipts are used for comparison.",
        _table(("Engine", "Anchor", "Target", "N", "Relation verified", "Refuted", "Unknown", "Decision verified"),
               representation_rows),
        "## Forced negatives",
        f"**{len(probes)}/28 previous controls passed with zero false admissions.** "
        "G0-023 uses the original redundant candidate with a fresh symbolic relation. "
        "The bridge blocked it at the action check before scoring. "
        "The other partition control still tests baseline redundancy by score.",
        action_note,
        _table(("Episode", "Forced hypothesis", "Result", "V2 evidence"), probes),
        "## Empty-hint guard coverage",
        _table(("Side", "Compiler", "Status", "Occurrences"), [(*k, n) for k, n in sorted(guards.items())]),
        "## Provenance and reproduction",
        f"Execution plan §2 cites `{PLAN_V1}`. The available frozen [V1 report]({replay.REPORT.name}) "
        f"hashes to `{PINNED_V1}`. Its 28 embedded receipts all pass their canonical SHA-256 checks. "
        "The reported counts agree with the plan. No second report with the cited digest was located, "
        "so byte-level equivalence to that revision remains unverified. The observed local revision is "
        "the pinned baseline here.",
        "The Markdown and source comparisons hash the raw file bytes. Receipt hashes cover the "
        "parsed JSON object after removing only its top-level `sha256` and serializing compact, "
        "key-sorted UTF-8 JSON. The semantic comparison joins on condition and episode ID. V2 "
        "recomputes route coverage, both frontiers and the action proof independently. A matching "
        "V1 receipt digest alone gives no credit to a V2 decision.",
        f"All {len(before)} files under `gate1_v3/full_v3` had identical hashes before and after. "
        f"The SHA-256 of the compact sorted JSON mapping relative paths to hashes was `{_digest(before)}` "
        "on both passes. The original report and the source inputs below also matched across the run.",
        "From v3, use the following command to compare to archived V1 receipts. For a live paired V1 "
        "rerun append `--baseline-v3` followed by the separately preserved pre-change v3 source directory.",
        "```sh\n.venv/bin/python -B formal_v3/replay_full_v3_subgraph_offline_v2.py\n```",
        _table(("V2 input under v3", "SHA-256"), sorted(sources.items())),
        "## V2 receipt commitments",
        _table(("Condition", "Episode", "SHA-256"), [(*key, row.cert.sha256) for key, row in rows.items()
                                                    if row.cert is not None]),
    ]
    for key, row in rows.items():
        if _action(row.cert):
            blob = json.dumps(row.cert.to_dict(), ensure_ascii=False, sort_keys=True, indent=2)
            report.append(f"<details><summary>{key[0]} / {key[1]} · {row.cert.operation}</summary>\n\n"
                          f"```json\n{blob}\n```\n\n</details>")
    _check(before == _manifest(), "frozen files changed during replay")
    _check(sources == _inputs(), "source or V1 report changed during replay")
    if args.baseline_v3:
        _check(all(_sha(args.baseline_v3 / p) == h for p, h in components.items()), "V1 source changed")
    _check(not REPORT.is_symlink() and (not REPORT.exists() or REPORT.stat().st_nlink == 1),
           "V2 destination may not alias another file")
    REPORT.write_text("\n\n".join(report) + "\n", encoding="utf-8")
    print(report[2])
    print(f"{len(probes)} control probes rejected, sealed archive {_digest(before)}")


if __name__ == "__main__":
    main()
