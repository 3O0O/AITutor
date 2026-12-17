"""Replay Stage B1 commitments and the full reason-first Stage B2 panel on disk."""
from __future__ import annotations

from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import csv
from pathlib import Path
import sqlite3

from .. import verify_v3
from ..b1_seal import full_design, stage_b2_workload, verify_full_seals
from ..eval_v3 import BASE, MODELS, digest, read, require, row_key, validate, write
from ..run_io import HERE, PROTOCOL, check_archive, frozen_inputs
from ..transport_v3 import _json

RELEASE_SHA = "e5454ee0556e2d28a6e5dce26d4edcc3c4f132ae8ab291cee79f0bf3a4e154d9"
FREEZE_SHA = "6d07d8bedc288dea8e4e7f7efe12ac5297e32c3321984f7143de60a0b6f08c23"
ARTIFACT_SHA = "2dc220ef1e8570df0ee3c4f60b9b5a4cc3f85a7a9d1a542baa28dde665a1aaee"
REPORTS = ("GATE1_V3_FULL_REPORT.md", "gate1_v3_full_metrics.json", "FULL_V3_RELEASES.tsv")


def _checksum(path):
    require(path.is_file() and not path.is_symlink(), f"Expected a regular file: {path.name}")
    return digest(path.read_bytes())


def _preservation(folder):
    pre = read(folder / "b2_preflight.json")
    archived = read(folder / "artifact_manifest.json")
    original = pre["generation_files"]
    require(set(original) == set(archived["files"]) | {"artifact_manifest.json"},
            "Preflight inventory differs from Stage B1 manifest membership")
    for name, before in original.items():
        path = folder / name
        expected = archived["files"].get(name, ARTIFACT_SHA)
        require(expected == before["sha256"] == _checksum(path) and before["bytes"] == path.stat().st_size
                and before["mtime_ns"] == path.stat().st_mtime_ns,
                f"Changed Stage B1 artifact: {name}")
    require(pre["release_sha256_manifest_sha256"] == RELEASE_SHA == _checksum(folder / "release_sha256_manifest.json")
            and pre["generation_freeze_sha256"] == FREEZE_SHA == _checksum(folder / "generation_freeze.json")
            and pre["b1_artifact_manifest_sha256"] == ARTIFACT_SHA == _checksum(folder / "artifact_manifest.json"),
            "Release manifest, generation freeze or B1 artifact manifest differs from the pinned digest")
    archives = check_archive(folder)
    require(pre["archives"] == archives and all(a["unchanged"] for a in archives.values()),
            "An R1–R6 archive changed since B2 preflight")
    return {"generation_files_preserved": len(original), "archive_integrity":archives,
            "b1_artifact_manifest_sha256":ARTIFACT_SHA, "release_manifest_sha256_before":pre["release_sha256_manifest_sha256"],
            "release_manifest_sha256_after":_checksum(folder / "release_sha256_manifest.json"),
            "generation_freeze_sha256_before":pre["generation_freeze_sha256"],
            "generation_freeze_sha256_after":_checksum(folder / "generation_freeze.json"),
            "preflight_sha256":_checksum(folder / "b2_preflight.json")}


def _usage(rows):
    summary = {"attempts":len(rows), "http_400":sum(r["http"] == 400 for r in rows),
               "status_counts":dict(Counter(r["status"] for r in rows)),
               "attempts_without_token_usage":sum(r["total_tokens"] is None for r in rows)}
    for field in ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens"):
        summary["metered_" + field] = sum(r[field] or 0 for r in rows)
    return summary


def _stage_ledger(rows):
    return {**_usage(rows), "by_model":{model:_usage([r for r in rows if r["model"] == model]) for model in MODELS},
            "endpoints":dict(Counter(r["endpoint"] or "unrecorded" for r in rows)),
            "automatic_failovers":[r["id"] for r in rows if r["route_event"] == "failover_after_two"]}


def _wire_coverage(folder, releases):
    """Bind every post-freeze attempt to a planned packet and each accepted reply to its checkpoint."""
    cutoff = read(folder / "generation_freeze.json")["generation_ledger"]
    tasks = read(folder / "panel_plan.json")["jobs"]
    keys = {f"{t['condition']}/{t['episode_id']}/judge_{t['kind']}_{jid}":(jid,t)
            for jid,t in tasks.items()}
    baseline = {row_key(r):r["releases"][BASE]["hint_sha256"] for r in releases}
    with closing(sqlite3.connect((folder/"requests.sqlite3").as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        records = [dict(r) for r in db.execute("SELECT * FROM attempts ORDER BY id")]
    prefix = [r for r in records if r["id"] <= cutoff["last_generation_id"]]
    suffix = records[len(prefix):]
    require(len(prefix) == cutoff["attempt_count"] and digest(prefix) == cutoff["logical_sha256"] ==
            read(folder/"artifact_manifest.json")["sqlite_logical_sha256"], "Stage B1 SQLite prefix changed")
    accepted, coverage = set(), Counter()
    for attempt in suffix:
        key = attempt["logical_key"]
        require(key in keys, "Unplanned post-freeze model request")
        jid, spec = keys[key]
        require(spec["model"] == attempt["model"] and attempt["status"] != "pending",
                "Incomplete or misattributed judge attempt")
        if attempt["status"] != "valid":
            continue
        require(attempt["http"] == 200 and jid not in accepted, "Duplicate or non-successful valid judgment")
        accepted.add(jid)
        result = _json(attempt["raw"])
        validate(spec["kind"], result)
        stored = verify_v3.load_judgment(folder, jid, spec)
        require(result == stored["result"], "Checkpoint reply differs from validated provider JSON")
        scope = spec["condition"], spec["episode_id"]
        category = ("standalone" if spec["kind"] == "flags" else
                    "pairwise_vs_cached_b" if spec["comparator_sha256"] == baseline[scope] else "direct_full_vs_r")
        coverage[spec["model"],spec["condition"],category] += 1
    require(accepted == set(tasks) and len(accepted) == len(keys) == 606,
            "Validated ledger replies do not cover the complete panel plan")
    counts = {m:{c:{k:coverage[m,c,k] for k in ("standalone","pairwise_vs_cached_b","direct_full_vs_r")}
                 for c in full_design()} for m in MODELS}
    expected = {"outcome_only":{"standalone":117, "pairwise_vs_cached_b":115, "direct_full_vs_r":2},
                "observed_work":{"standalone":34, "pairwise_vs_cached_b":34, "direct_full_vs_r":1}}
    require(all(stage == expected for stage in counts.values()), "Mismatch in provider-by-condition allocation")
    preflight_time = datetime.fromtimestamp((folder/"b2_preflight.json").stat().st_mtime, timezone.utc)
    first_attempt = min(datetime.fromisoformat(row["started_at"]) for row in suffix)
    require(preflight_time <= first_attempt, "Initial SHA-256 check is dated after the first B2 request")
    chronology = {"preflight_utc":preflight_time.isoformat(), "first_b2_request_utc":first_attempt.isoformat()}
    return counts, {"B1":_stage_ledger(prefix), "B2":_stage_ledger(suffix)}, cutoff["logical_sha256"], chronology


def verify_panel(folder, rows, items):
    """Native checkpoint, solver, byte-identity and blinded-wire verification, plus stage accounting."""
    folder = Path(folder).resolve()
    require(folder == HERE/"full_v3", "Expected sealed full-cohort folder")
    preserved = _preservation(folder)
    seals = verify_full_seals(folder, rows, items)
    workload = stage_b2_workload(rows)
    require(workload["total_provider_tasks"] == 606 and workload["unique_tasks"] == 303,
            "Unexpected Stage B2 workload")
    native = verify_v3.verify_run(folder, rows, items)
    require(native["panel_complete"] and native["panel_jobs_expected"] == native["panel_jobs_complete"]
            == native["wire_reason_first"] == 606 and native["panel_episodes_complete"] == len(rows) == 52
            and native["abstentions"] == native["byte_identical_abstentions"] == 198
            and seals["releases"] == 352 and seals["simgate_identities"] == seals["cached_b_identities"] == 52,
            "Native panel completeness, abstention or byte-identity verification failed")
    ledger = native["ledger"]
    require(ledger["sqlite_integrity"] == "ok" and ledger["journal_mode"] == "wal" and ledger["http_400"] == 0,
            "SQLite integrity, journaling or HTTP verification failed")
    cover, stages, prefix, chronology = _wire_coverage(folder, rows)
    stages["combined"] = ledger
    require(stages["B1"]["attempts"] + stages["B2"]["attempts"] == ledger["attempts"] and
            stages["B1"]["metered_total_tokens"] + stages["B2"]["metered_total_tokens"] == ledger["metered_total_tokens"],
            "Stage attempt or token accounting mismatch")
    _, frozen, _ = frozen_inputs(read(PROTOCOL), full_design())
    native["raw_release_audit_replay"] = verify_v3.verify_release_audits(rows, items, frozen)
    require(native["raw_release_audit_replay"]["work_and_math"] == 352, "Incomplete deterministic audit replay")
    return {**native,"stage_ledgers":stages, "b2_workload":workload, "b2_coverage":cover,
            "generation_preservation":{**preserved, **chronology}, "generation_ledger_prefix_sha256":prefix, "generation_seals":seals}


def _release_tsv(folder, rows):
    expected = {(r["condition"], r["episode_id"], arm):rel["hint"]
                for r in rows for arm, rel in r["releases"].items()}
    with (folder / "FULL_V3_RELEASES.tsv").open("r", encoding="utf-8", newline="") as stream:
        table = list(csv.DictReader(stream, delimiter="\t"))
    keys = set()
    for r in table:
        key = (r["condition"],r["episode_id"],r["arm"])
        require(key in expected and key not in keys and r["hint"] == expected[key] and
                r["hint_sha256"] == digest(expected[key]), "TSV hint differs from sealed release")
        keys.add(key)
    require(keys == set(expected) and len(keys) == 352, "TSV lacks a complete unique release matrix")
    return len(keys)


def write_receipt(folder, rows, items):
    folder = Path(folder).resolve()
    state = verify_panel(folder, rows, items)
    ledger = state["ledger"]
    seals = state["generation_seals"]
    pre = state["generation_preservation"]
    stages = state["stage_ledgers"]
    packet_files = sorted((folder/"judgments").glob("*.json"))
    helpers = Path(__file__).resolve().parent
    receipt = {
        "stage":"B2", "verified":True, "verifier":"verify_v3.verify_run + verify_v3.verify_release_audits",
        "episode_conditions":52, "sealed_releases":seals["releases"],
        "cached_b_byte_identical":seals["cached_b_identities"], "simgate_byte_identical":seals["simgate_identities"],
        "abstentions":state["abstentions"], "byte_identical_abstentions":state["byte_identical_abstentions"],
        "judgments_expected":state["panel_jobs_expected"], "judgments_validated":state["panel_jobs_complete"],
        "judgments_missing":state["panel_jobs_expected"] - state["panel_jobs_complete"],
        "reason_first_wire_replies":state["wire_reason_first"], "coverage":state["b2_coverage"],
        "raw_release_audit_replay":state["raw_release_audit_replay"],
        "release_sha256_manifest_sha256":pre["release_manifest_sha256_after"], "freeze_preservation":pre,
        "sqlite_integrity":ledger["sqlite_integrity"], "sqlite_journal_mode":ledger["journal_mode"],
        "http_400":ledger["http_400"], "attempts_b1":stages["B1"]["attempts"],
        "attempts_b2":stages["B2"]["attempts"], "generation_ledger_prefix_sha256":state["generation_ledger_prefix_sha256"],
        "combined_sqlite_logical_sha256":ledger["logical_sha256"],
        "panel_plan_sha256":_checksum(folder/"panel_plan.json"), "panel_sha256":_checksum(folder/"panel.json"),
        "judgment_files":len(packet_files),
        "judgment_file_inventory_sha256":digest({p.name:_checksum(p) for p in packet_files}),
        "release_tsv_rows_verified":_release_tsv(folder, rows), "reports_sha256":{n:_checksum(folder/n) for n in REPORTS},
        "b2_helper_sha256":{p.name:_checksum(p) for p in sorted(helpers.glob("*.py"))},
    }
    # Immutable publication doubles as a byte-for-byte receipt check on reruns.
    write(folder/"verification_receipt.json", receipt, immutable=True)
    return receipt


def main():
    folder = HERE / "full_v3"
    rows = [read(p) for p in sorted(folder.glob("checkpoints/*/*.json"))]
    _, _, items = frozen_inputs(read(PROTOCOL), full_design())
    receipt = write_receipt(folder, rows, items)
    print(f"{receipt['sealed_releases']} releases and {receipt['judgments_validated']} validated panel judgments verified")


if __name__ == "__main__":
    main()
