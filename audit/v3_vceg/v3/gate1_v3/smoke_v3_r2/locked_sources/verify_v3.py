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
                by_model=by_model, by_episode={k: summarize(v) for k, v in by_episode.items()}, **summarize(rows))


def verify_compiler_prompts(folder, rows, items, protocol):
    """Reconstruct side-local prompts and bind each admitted graph to its wire content."""
    from .formal_gen_v3 import DECLARATIVE, RELATIONAL, _graph, compiler_packet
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
                        feedback = attempt.get("diagnostic")
                        counts["completion_attempts"] += 1
                    require(bool(attempts[-1]["admitted"]) == (pair[side] is not None), "Inconsistent admission")
                    counts["passes"] += 1
                    counts["repairs"] += len(attempts)-1
                    counts["admitted"] += int(attempts[-1]["admitted"])
    return counts


def verify_run(run_dir, rows, items):
    folder = Path(run_dir)
    keys = expected_keys(items)
    from .run_io import check_archive, output_path
    output_path(folder)
    archived = check_archive(folder)
    from .pipeline_v3 import inventory, _checkpoint
    lock = read(folder / "protocol_lock.json")
    protocol_file = HERE / "protocol_v3.json"
    current = inventory(read(protocol_file))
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


def main():
    from .run_io import PROTOCOL, SMOKE, frozen_inputs
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=SMOKE)
    parser.add_argument("--full", action="store_true", help="Verify an existing full-cohort directory")
    args = parser.parse_args()
    protocol = read(PROTOCOL)
    design = protocol["smoke"] if not args.full else {
        "outcome_only": [f"G0-{n:03}" for n in range(1,41)], "observed_work": [f"G0-{n:03}" for n in range(1,13)]}
    _, _, items = frozen_inputs(protocol, design)
    rows = [read(p) for p in sorted(args.run_dir.glob("checkpoints/*/*.json"))]
    status = verify_run(args.run_dir, rows, items)
    verify_artifacts(args.run_dir)
    print(json.dumps({k: v for k,v in status.items() if k != "ledger"}, indent=2))
    passed = status["panel_complete"] and status["ledger"]["http_400"] == 0 and status["ledger"]["sqlite_integrity"] == "ok"
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
