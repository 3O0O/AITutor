"""Reconcile the sealed release, blinded packets, provider usage and byte identities."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from .eval_v3 import (ALWAYS, BASE, FULL, HERE, MODELS, SIM, arms_for, digest, expected_keys,
                      encoded, load_judgment, make_jobs, oracle, read, require, row_key, seal_generation, write, validate)


def ledger_summary(folder):
    path = folder / "requests.sqlite3"
    if not path.is_file():
        return {"sqlite_integrity": None, "attempts": 0, "http_400": 0, "by_model": {},
                "by_episode": {}, "status_counts": {}, "metered_prompt_tokens": 0,
                "metered_completion_tokens": 0, "metered_reasoning_tokens": 0, "metered_total_tokens": 0,
                "attempts_without_token_usage": 0, "logical_sha256": None}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        checks = [r[0] for r in db.execute("PRAGMA integrity_check")]
        require(checks == ["ok"], "SQLite integrity check failed")
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute("SELECT * FROM attempts ORDER BY id")]
        journal = db.execute("PRAGMA journal_mode").fetchone()[0]
    def summarize(group):
        out = {"attempts": len(group), "http_400": sum(r["http"] == 400 for r in group),
               "attempts_without_token_usage": sum(r["total_tokens"] is None for r in group),
               "status_counts": dict(Counter(r["status"] for r in group))}
        for field in ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens"):
            out["metered_" + field] = sum(r[field] or 0 for r in group)
        return out
    by_model = {m: summarize([r for r in rows if r["model"] == m]) for m in MODELS}
    by_episode = {}
    for r in rows:
        scope = "/".join(r["logical_key"].split("/")[:2])
        by_episode.setdefault(scope, []).append(r)
    return dict(sqlite_integrity="ok", journal_mode=journal, logical_sha256=digest(rows),
                endpoints=dict(Counter(r.get("endpoint") or "unrecorded" for r in rows)),
                automatic_failovers=[r["id"] for r in rows if r.get("route_event") == "failover_after_two"],
                by_model=by_model, by_episode={k: summarize(v) for k, v in by_episode.items()}, **summarize(rows))


def verify_compiler_prompts(folder, rows, items, protocol):
    """Reconstruct side-local prompts and bind each admitted graph to its wire content."""
    from .flat_math_v3 import DECLARATIVE, RELATIONAL, _graph, compiler_packet
    from .transport_v3 import JSON_INSTRUCTION
    counts = {"passes": 0, "completion_attempts": 0, "repairs": 0, "admitted": 0}
    if not rows:
        return counts
    with closing(sqlite3.connect((folder / "requests.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        for row in rows:
            cond, eid = row_key(row)
            item = items[cond,eid]
            for stage, problem in (("target", item["target_question_public"]), ("anchor", item["pinned_anchor"])):
                if problem is None:
                    require(row["formal"][stage] is None, "Missing source has a formal graph")
                    continue
                pair = row["formal"][stage]
                require(not pair.get("pedagogy") or pair["alignment"]["status"] == "VERIFIED",
                        "Pedagogical decomposition precedes dual alignment")
                for side, system in (("primary", DECLARATIVE), ("independent", RELATIONAL)):
                    attempts = pair["compilation_attempts"][side]
                    require(1 <= len(attempts) <= 1 + protocol["blind_compiler_repairs"], "Blind compiler retry budget")
                    require(not any(a["admitted"] for a in attempts[:-1]), "Repair followed successful admission")
                    if JSON_INSTRUCTION not in system:
                        system = system.rstrip() + "\n" + JSON_INSTRUCTION
                    feedback = None
                    for index, attempt in enumerate(attempts):
                        suffix = f"/repair_{index}" if index else ""
                        key = f"{stage}/{side}{suffix}"
                        require(attempt["stage"] == key, "Misbound compiler stage")
                        packet = compiler_packet(problem["stem"], problem.get("options"), feedback)
                        msgs = [{"role":"system", "content":system}, {"role":"user", "content":encoded(packet).decode()}]
                        calls = db.execute("SELECT raw,status,prompt_sha256,model FROM attempts WHERE logical_key=? "
                                           "AND total_tokens IS NOT NULL ORDER BY id", (f"{cond}/{eid}/{key}",)).fetchall()
                        require(len(calls) == 1, "Compiler pass missing or repeated a metered completion")
                        raw, status, prompt_sha, model = calls[0]
                        require(model == protocol["generation_model"] and prompt_sha == digest(msgs),
                                "Compiler prompt differs from its public source and side-local feedback")
                        if attempt["admitted"]:
                            require(status == "valid", "Invalid wire reply admitted")
                            compiled = _graph(json.loads(raw), problem["stem"], side == "independent")
                            require(compiled.sha256 == attempt["graph_sha256"] and compiled.to_dict() == pair[side],
                                    "Compiler graph differs from admitted wire reply")
                            require(not compiled.solution.steps, "Pedagogical steps entered blind math compilation")
                        feedback = attempt.get("diagnostic")
                        counts["completion_attempts"] += 1
                    require(bool(attempts[-1]["admitted"]) == (pair[side] is not None), "Inconsistent admission")
                    counts["passes"] += 1
                    counts["repairs"] += len(attempts)-1
                    counts["admitted"] += int(attempts[-1]["admitted"])
    return counts


def committed_inventory(folder, current, lock):
    """Resolve an historical source against its byte snapshot, only for a finished run.

    Protocol locking during generation always uses the installed source tree. Verification
    still checks every source, the runtime environment, and the hashes of individual
    compiler graphs produced from the recorded inputs. No archived Python is executed.
    """
    if current == lock["inventory"]:
        return current
    require((folder / "generation_manifest.json").is_file() and (folder / "panel.json").is_file(),
            "Only a completed sealed run supports historical source verification")
    from .run_io import ROOT
    expected = lock["inventory"]["sources"]
    sources = current["sources"].copy()
    require(sources.keys() == expected.keys(), "Source inventory membership changed")
    for key, actual in sources.items():
        if actual == expected[key]:
            continue
        relative = Path(key)
        require(relative.parent == HERE.relative_to(ROOT), "Non-Gate source fingerprint changed")
        snapshots = folder / "locked_sources"
        archived = snapshots / relative.name
        require(not snapshots.is_symlink() and not archived.is_symlink() and archived.is_file(),
                "Missing locked source snapshot")
        sources[key] = digest(archived.read_bytes())
        require(sources[key] == expected[key], "Locked source snapshot digest mismatch")
    resolved = {**current, "sources":sources}
    require(resolved == lock["inventory"], "Protocol or runtime mismatch in historical verification")
    return resolved


def verify_run(run_dir, rows, items):
    folder = Path(run_dir)
    keys = expected_keys(items)
    from .run_io import check_archive, output_path
    output_path(folder)
    archived = check_archive(folder)
    from .pipeline_v3 import inventory, _checkpoint
    lock = read(folder / "protocol_lock.json")
    protocol_file = HERE / "protocol_v3.json"
    current = committed_inventory(folder, inventory(read(protocol_file)), lock)
    fingerprint = digest(current)
    require(lock == {"pipeline_sha256":fingerprint, "inventory":current,
                     "protocol_sha256":digest(protocol_file.read_bytes())}, "Protocol/source fingerprint mismatch")
    recorded = set(map(row_key, rows))
    require(len(rows) == len(recorded) and recorded <= keys, "Duplicate or out-of-cohort release")
    disk = set(folder.glob("checkpoints/*/*.json"))
    require(disk == {folder / "checkpoints" / cond / (eid + ".json") for cond, eid in recorded},
            "Checkpoint inventory differs from supplied rows")
    n_abstain = n_identity = 0
    for row in rows:
        c, eid = key = row_key(row)
        require(_checkpoint(folder / "checkpoints" / c / (eid + ".json"), fingerprint, key) == row, "Checkpoint body mismatch")
        release = row["releases"]
        base = items[key]["cached_b"]
        require(set(release) == set(arms_for(c)), "Wrong arms")
        require(release[BASE]["hint"] == base and row["cached_b_sha256"] == digest(base), "Cache identity mismatch")
        require(release[SIM]["hint"] == items[key]["frozen_sim_hint"], "SimGate identity mismatch")
        transfer = row["formal"]["transfer"]
        if transfer["status"] == "VERIFIED":
            from .pedagogy_r3 import pedagogical_view
            from .report_v3 import mutated_transfer
            from ..formal_v3.ir import ExecutableProblemGraph
            for side in ("target","anchor"):
                pair = row["formal"][side]
                require(pair["alignment"]["status"] == "VERIFIED", "Unaligned graph used for transfer")
                if "subgraph" in transfer:
                    from .bridge import bound_graph
                    bound_graph(pair, transfer[side + "_sha256"])
                    continue
                entry = pair["pedagogy"]["primary"]
                graph = ExecutableProblemGraph.from_dict(pedagogical_view(pair)["primary"])
                require(entry["status"] == "VERIFIED" and graph.sha256 == entry["graph_sha256"]
                        and transfer[side+"_sha256"] == graph.sha256, "Mismatched pedagogical graph binding")
            require(mutated_transfer(row)["status"] == "VERIFIED", "Sealed transfer failed native replay")
        policy = row["policy_status"]
        protocol = lock["inventory"]["policy"]
        require(policy["certification_stage"] == protocol["certification_stage"] and
                policy["require_deployment_certificate"] == protocol["require_deployment_certificate"] and
                policy["threshold"] == protocol["threshold"], "Release policy differs from locked study protocol")
        if not policy["require_deployment_certificate"]:
            from ..epistemic_v3 import EvidenceLedger, score_marginal_value, verify_edit_receipt
            from .eval_v3 import R
            candidate = release[ALWAYS]
            spans = items[key]["learner_work_spans"]
            projected = row["projected_transfer"]
            if candidate["decision"] == "edit" and spans:
                from .bridge import observed_comparisons
                require(len(spans) == 1, "Ambiguous observed transcript")
                source = items[key]
                public_ledger = EvidenceLedger.from_observed_record(
                    source["uid"], source["current_qid"], source["target_question_public"]["stem"],
                    anchor_qid=source["pinned_anchor"]["qid"], record=spans[0],
                    anchor_stem=source["pinned_anchor"]["stem"], cached_b=base)
                require(projected.get("learner_evidence") ==
                        observed_comparisons(public_ledger, base, release[R]["hint"]),
                        "Learner grounding differs from the frozen source or comparator quotes")
            else:
                require("learner_evidence" not in projected, "Observed grounding without a historical edit and span")
            work = candidate.get("projected_work",{})
            strategy_hash = candidate.get("script",{}).get("strategy_transfer_sha256")
            if strategy_hash:
                require(transfer.get("status") == "VERIFIED" and strategy_hash == transfer["sha256"]
                        == work.get("strategy_transfer_sha256") == projected.get("transfer_receipt_sha256"),
                        "Whole-strategy edit lacks the verified transfer binding")
            score = score_marginal_value(candidate["hint"], base, release[R]["hint"], row["projected_transfer"],
                                         work,candidate["whole_text_audit"])
            require(row["marginal_value"] == score, "Reconstructed marginal policy score differs")
            eligible = candidate["decision"] == "edit" and score["eligible"] and score["score"] >= policy["threshold"]
            if eligible:
                evidence = EvidenceLedger.from_dict(candidate["ledger"])
                require(row["projected_transfer"].get("target_sha256") == digest(evidence.target_stem) and
                        verify_edit_receipt(base,candidate["hint"],candidate["script"],evidence,work,candidate["edit_receipt"]),
                        "Eligible diagnostic release has an invalid receipt")
            require(policy["deployment_risk_certified"] is False and policy["released"] == eligible
                    and policy["threshold_would_emit"] == eligible and (release[FULL]["hint"] != base) == eligible,
                    "Diagnostic release diverged from the locked threshold policy")
        for arm, rel in release.items():
            require(rel["hint_sha256"] == digest(rel["hint"]), "Mismatched released hint SHA")
            identical = rel["hint"].encode() == base.encode()
            require(rel["decision"] == ("baseline" if arm == BASE else "abstain" if identical else "edit"),
                    "Abstention flag disagrees with released bytes")
            n_abstain += rel["decision"] == "abstain"
            n_identity += rel["decision"] == "abstain" and identical
            if arm == FULL and not identical:
                require(rel["hint"] == release[ALWAYS]["hint"], "Full candidate diverged")
        require(all(rel["whole_text_audit"]["candidate_sha256"] == digest(rel["hint"])
                    for rel in release.values()), "Audit digest disagrees with released hint")
    seal = folder / "generation_manifest.json"
    if seal.is_file():
        seal_sha = seal_generation(folder, rows, items, verify_only=True)
    else:
        seal_sha = None
    planfile = folder / "panel_plan.json"
    completed, planned, done_keys = Counter(), Counter(), Counter()
    records = {}
    validated_order = 0
    if planfile.is_file():
        require(seal_sha, "Panel precedes generation seal")
        if folder.resolve() == HERE / "full_v3":
            from .b1_seal import postseal_official
            answers, key_sha = postseal_official(folder, rows, items)
        else:
            answers, key_sha = oracle(items)
        jobs = make_jobs(rows, items, answers, seal_sha)
        spec = read(planfile)
        require(spec == {"generation_sha256": seal_sha, "official_key_sha256": key_sha,
                         "jobs": {k: v[0] for k, v in jobs.items()}}, "Blinded job manifest mismatch")
        files = {p.stem for p in (folder / "judgments").glob("*.json")}
        require(files <= jobs.keys(), "Unexpected panel checkpoint")
        with closing(sqlite3.connect((folder / "requests.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)) as db:
            wire = set()
            for key, model, prompt_sha, raw in db.execute(
                    "SELECT logical_key, model, prompt_sha256, raw FROM attempts "
                    "WHERE status='valid' AND logical_key LIKE '%/judge_%'"):
                reply = json.loads(raw)
                kind = key.split("/")[2].split("_")[1]
                require(kind in ("flags", "pair"), "Unknown judge task")
                validate(kind, reply)
                wire.add((key, model, prompt_sha, digest(reply)))
                validated_order += 1
        for jid, (ident, system, packet) in jobs.items():
            planned[ident["model"], ident["kind"]] += 1
            if jid in files:
                records[jid] = load_judgment(folder, jid, ident)
                if "Return one JSON object." not in system:
                    system = system.rstrip() + "\nReturn one JSON object."
                messages = [{"role": "system", "content": system},
                            {"role": "user", "content": encoded(packet).decode()}]
                key = f"{ident['condition']}/{ident['episode_id']}/judge_{ident['kind']}_{jid}"
                require((key, ident["model"], digest(messages), digest(records[jid]["result"])) in wire,
                        "Judge checkpoint has no matching valid wire receipt")
                completed[ident["model"], ident["kind"]] += 1
                done_keys[ident["condition"], ident["episode_id"]] += 1
        by_ep = Counter((v[0]["condition"], v[0]["episode_id"]) for v in jobs.values())
        done_eps = sum(done_keys[k] == n for k,n in by_ep.items())
    else:
        require(not any((folder / "judgments").glob("*.json")), "Judgments without plan")
        done_eps = 0
    panel = folder / "panel.json"
    if panel.is_file():
        require(planned and sum(completed.values()) == sum(planned.values()) and
                read(panel) == {"plan_sha256": digest(planfile.read_bytes()), "records": records}, "Invalid complete panel")
    rates = {m: {kind: {"completed": completed[m,kind], "expected": planned[m,kind] if planned else None}
                 for kind in ("flags","pair")} for m in MODELS}
    ledger = ledger_summary(folder)
    compilers = verify_compiler_prompts(folder, rows, items, read(protocol_file))
    return {"blind_compiler_audit":compilers, "archive_integrity": archived, "wire_reason_first": validated_order,
            "episodes_expected": len(keys), "episodes_generated": len(rows), "generation_sha256": seal_sha,
            "panel_complete": panel.is_file(), "panel_episodes_complete": done_eps,
            "panel_jobs_complete": sum(completed.values()), "panel_jobs_expected": sum(planned.values()) if planned else None,
            "panel_coverage": rates, "abstentions": n_abstain, "byte_identical_abstentions": n_identity,
            "abstention_identity_rate": n_identity / n_abstain if n_abstain else None, "ledger": ledger}


def file_inventory(folder):
    return {str(p.relative_to(folder)): digest(p.read_bytes()) for p in sorted(folder.rglob("*"))
            if p.is_file() and p.name not in {"artifact_manifest.json","requests.sqlite3","requests.sqlite3-wal",
                                                "requests.sqlite3-shm"} and not p.name.startswith(".")}


def seal_report(folder):
    manifest = {"files": file_inventory(folder), "sqlite_logical_sha256": ledger_summary(folder)["logical_sha256"]}
    write(folder / "artifact_manifest.json", manifest)


def verify_artifacts(folder):
    expected = read(folder / "artifact_manifest.json")
    require(expected == {"files": file_inventory(folder), "sqlite_logical_sha256": ledger_summary(folder)["logical_sha256"]},
            "Run artifact manifest differs from disk")


def verify_release_audits(rows, items, frozen):
    """Replay guard receipts on all raw texts, and surface audits on comparators and edits."""
    from ..epistemic_v3 import EvidenceLedger, audit_whole_text, verify_edit_receipt
    from ..formal_v3 import audit_baseline_math
    from .arms_v3 import _make_ledger
    from .rewrite_gen_v3 import check_candidate_work, work_context
    from .pedagogy_r3 import pedagogical_view
    counts = Counter()
    for row in rows:
        source = items[row_key(row)]
        # The formal receipt commits to the source order of the public givens.
        # Canonical checkpoint JSON sorts object keys, so recover that order
        # from the frozen baseline and the ordered symbol/constraint lists.
        context = work_context(frozen[row_key(row)]["baseline"], pedagogical_view(row["formal"]["target"]),
                               public_stem=source["target_question_public"]["stem"])
        from .bridge import add_symbolic_work_context
        context = add_symbolic_work_context(context, row["formal"]["target"], row["formal"]["transfer"])
        require(context == row["work_context"], "Underspecified or altered native work context")
        cache, work_cache = source["cached_b"], {}
        frozen_row = {"baseline":{"cached_b":cache}, "learner_work_spans":source["learner_work_spans"]}
        for arm, release in row["releases"].items():
            text = release["hint"]
            if text not in work_cache:
                work_cache[text] = (check_candidate_work(text,context).to_dict(), audit_baseline_math(text).to_dict())
            work, math = work_cache[text]
            require(work == release["work_left"] and math == release["math_audit"],
                    "Replayed work or arithmetic audit differs for " + arm)
            counts["work_and_math"] += 1
            if arm in (SIM, BASE):
                ledger = _make_ledger(source, frozen_row, history=arm == SIM)
                links = ()
            elif release["decision"] == "edit":
                ledger = EvidenceLedger.from_dict(release["ledger"])
                links = release["script"]["claim_to_evidence_links"]
                require(verify_edit_receipt(cache, text, release["script"], ledger, release["projected_work"],
                                            release["edit_receipt"]), "Failed native edit receipt replay")
                counts["edit_receipts"] += 1
            else:
                continue
            require(audit_whole_text(text, ledger, claim_links=links, work_context=context) ==
                    release["whole_text_audit"], "Replayed whole-text audit differs for " + arm)
            counts["whole_text_on_comparators_and_edits"] += 1
    return dict(counts)


def main():
    from .run_io import PROTOCOL, MICRO_R6, frozen_inputs
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=HERE / "full_v3")
    parser.add_argument("--full", action="store_true", help="Verify an existing full-cohort directory")
    args = parser.parse_args()
    protocol = read(PROTOCOL)
    full = args.full or args.run_dir.resolve() == HERE / "full_v3"
    design = protocol["smoke"] if not full else {
        "outcome_only": [f"G0-{n:03}" for n in range(1,41)], "observed_work": [f"G0-{n:03}" for n in range(1,13)]}
    micro = args.run_dir.resolve() == MICRO_R6
    if micro:
        design = protocol["micro_r6"]
        from .micro_v3 import generation_requests, verify_emissions
        generation_requests(args.run_dir, design, protocol["generation_model"])
    _, frozen, items = frozen_inputs(protocol, design)
    rows = [read(p) for p in sorted(args.run_dir.glob("checkpoints/*/*.json"))]
    b1 = full and not (args.run_dir / "panel_plan.json").exists()
    if b1:
        from .micro_v3 import generation_requests
        from .b1_seal import verify_full_seals
        generation_requests(args.run_dir, design, protocol["generation_model"])
        verify_full_seals(args.run_dir, rows, items)
    status = verify_run(args.run_dir.resolve(), rows, items)
    verify_artifacts(args.run_dir)
    print(json.dumps({k: v for k,v in status.items() if k != "ledger"}, indent=2))
    passed = status["panel_complete"] and status["ledger"]["http_400"] == 0 and status["ledger"]["sqlite_integrity"] == "ok"
    if b1:
        audit_counts = verify_release_audits(rows, items, frozen)
        passed = (len(rows) == len(items) == 52 and audit_counts["work_and_math"] == 352
                  and status["ledger"]["sqlite_integrity"] == "ok" and status["ledger"]["http_400"] == 0
                  and status["abstentions"] == status["byte_identical_abstentions"]
                  and (args.run_dir/"deterministic_audit_summary.json").is_file())
        print("Stage B1 generation seals and audit verified" if passed else "Incomplete or failed Stage B1 audit")
    if micro:
        verify_emissions(args.run_dir, rows, items)
        passed = (len(rows) == len(items) and bool(status["generation_sha256"]) and
                  status["ledger"]["http_400"] == 0 and status["ledger"]["sqlite_integrity"] == "ok")
        print("Generation-only releases and artifact manifest verified" if passed else "Incomplete micro-check")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
