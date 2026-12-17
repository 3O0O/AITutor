"""Full-cohort release commitments and key-independent Stage B2 workload."""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import json
import os
import sqlite3

from .eval_v3 import (BASE, MODELS, SIM, arms_for, digest, release_comparisons,
                      require, row_key, seal_generation, write)
from .run_io import PROTOCOL, STAGE1, checked, encoded, output_path, read


def full_design():
    return {"outcome_only": [f"G0-{n:03}" for n in range(1, 41)],
            "observed_work": [f"G0-{n:03}" for n in range(1, 13)]}


def stage_b2_workload(rows):
    """Count exact content-distinct stimuli; each provider receives every stimulus."""
    def tally(group):
        counts = {"unique_standalone": 0, "unique_pairwise_vs_cached_b": 0, "direct_full_vs_r": 0}
        for row in group:
            releases = row["releases"]
            baseline = releases[BASE]["hint"]
            for kind, _, comparator in release_comparisons(releases):
                if kind == "flags":
                    counts["unique_standalone"] += 1
                elif comparator == baseline:
                    counts["unique_pairwise_vs_cached_b"] += 1
                else:
                    counts["direct_full_vs_r"] += 1
        return {**counts, "unique_tasks": sum(counts.values())}

    require(len({row_key(r) for r in rows}) == len(rows), "Repeated episode in panel workload")
    counts = tally(rows)
    return {**counts, "by_provider": {model: counts.copy() for model in MODELS},
            "total_provider_tasks": counts["unique_tasks"] * len(MODELS),
            "by_condition": {c: tally([row for row in rows if row["condition"] == c])
                             for c in sorted({r["condition"] for r in rows})}}


def _generation_ledger(folder, keys, model, *, creating):
    """Freeze all generation attempts. Subsequent B2 judge attempts form a separate suffix."""
    path = (folder / "requests.sqlite3").resolve()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        require([r[0] for r in db.execute("PRAGMA integrity_check")] == ["ok"], "Damaged SQLite ledger")
        require(db.execute("PRAGMA journal_mode").fetchone()[0] == "wal", "Generation ledger is not WAL")
        attempts = []
        seen = set()
        judging_started = False
        for row in db.execute("SELECT * FROM attempts ORDER BY id"):
            condition, eid, stage, *_ = row["logical_key"].split("/")
            key = (condition, eid)
            require(key in keys, "Unexpected episode in request ledger")
            if stage.startswith("judge_"):
                require(not creating, "Panel request precedes Stage B1 freeze")
                judging_started = True
                continue
            require(not judging_started and row["model"] == model and
                    stage in {"target", "anchor", "pedagogy", "transfer", "rewrite"},
                    "Unexpected generation model, stage or request ordering")
            require(row["status"] != "pending", "Unsettled generation attempt")
            attempts.append(dict(row))
            seen.add(key)
    require(seen == keys, "Generation ledger does not cover every episode")
    return {"attempt_count": len(attempts), "last_generation_id": attempts[-1]["id"],
            "logical_sha256": digest(attempts)}


def _comparator_hashes(protocol):
    source = json.loads(checked(STAGE1 / "release_sha256_manifest.json", protocol["release_manifest_sha256"]))
    require(source["generation_freeze_sha256"] == protocol["generation_manifest_sha256"],
            "Stage 1 release manifest refers to a different generation")
    pinned = {}
    for arm, previous in ((BASE, "VCEG_Cached_b"), (SIM, "VCEG_SimGate")):
        entries = source["arms"][previous]["releases"]
        pinned[arm] = {(r["condition"], r["episode_id"]): (r["sha256"], r["utf8_bytes"]) for r in entries}
        require(len(pinned[arm]) == len(entries), "Duplicate frozen comparator identity")
    return pinned


def _publish(folder, name, body, *, creating):
    """Byte-exact, restartable publication; an existing divergent artifact always fails."""
    path = folder / name
    raw = encoded(body) + b"\n"
    if creating:
        write(path, raw, immutable=True)
        directory_fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    require(path.is_file() and not path.is_symlink() and path.read_bytes() == raw,
            f"Missing or inconsistent sealed artifact {name}")
    return digest(raw)


def _full_seals(folder, rows, items, *, creating):
    from .pipeline_v3 import _checkpoint

    folder = output_path(folder)
    design = full_design()
    keys = {(c, eid) for c, ids in design.items() for eid in ids}
    require(set(items) == keys and set(map(row_key, rows)) == keys and len(rows) == 52,
            "Stage B1 requires the complete 40 + 12 design")
    if creating:
        require(not any((folder / name).exists() for name in ("judgments", "panel_plan.json", "panel.json")),
                "Blinded panel artifacts precede generation freeze")
    legacy_sha = seal_generation(folder, rows, items, verify_only=not creating)
    lock = read(folder / "protocol_lock.json")
    fingerprint = lock["pipeline_sha256"]
    require(fingerprint == digest(lock["inventory"]) and lock["protocol_sha256"] == digest(PROTOCOL.read_bytes()),
            "Invalid protocol/source commitment")
    protocol = read(PROTOCOL)
    pinned = _comparator_hashes(protocol)

    files = {name: digest((folder / name).read_bytes()) for name in
             ("protocol_lock.json", "b1_authorization.json", "offline_tests.json", "generation_manifest.json")}
    arms = defaultdict(list)
    identities = Counter()
    abstentions = identical_abstentions = 0
    checkpoint_paths = set()
    for row in sorted(rows, key=row_key):
        c, eid = key = row_key(row)
        path = folder / "checkpoints" / c / (eid + ".json")
        checkpoint_paths.add(path)
        require(not path.is_symlink() and _checkpoint(path, fingerprint, key) == row,
                "Invalid episode checkpoint commitment")
        files[str(path.relative_to(folder))] = digest(path.read_bytes())
        baseline = items[key]["cached_b"].encode("utf-8")
        for arm in arms_for(c):
            rel = row["releases"][arm]
            raw = rel["hint"].encode("utf-8")
            checksum = digest(raw)
            entry = {"condition": c, "episode_id": eid, "decision": rel["decision"],
                     "sha256": checksum, "utf8_bytes": len(raw)}
            arms[arm].append(entry)
            if arm in pinned:
                ref_key = ("outcome_only", eid) if arm == BASE else key
                require(pinned[arm][ref_key] == (checksum, len(raw)), "Release differs from frozen Stage 1 bytes")
                identities[arm] += 1
            if rel["decision"] == "abstain":
                abstentions += 1
                identical_abstentions += raw == baseline
    require(set(folder.glob("checkpoints/*/*.json")) == checkpoint_paths, "Unexpected checkpoint inventory")
    n = sum(map(len, arms.values()))
    require(n == 352 and identities[BASE] == identities[SIM] == 52 and identical_abstentions == abstentions,
            "Incomplete full-cohort release matrix or changed abstention")
    ledger = _generation_ledger(folder, keys, protocol["generation_model"], creating=creating)
    freeze = {"schema": "vceg.gate1.v3.full_generation.v1", "stage": "B1", "design": design,
              "pipeline_sha256": fingerprint, "files": files, "generation_ledger": ledger,
              "input_commitments": {k: protocol[k] for k in ("release_manifest_sha256",
                                    "generation_manifest_sha256", "public_sha256")},
              "episode_conditions": len(keys), "releases": n}
    freeze_sha = _publish(folder, "generation_freeze.json", freeze, creating=creating)
    packet = {"schema": "vceg.gate1.v3.full_releases.v1", "encoding": "UTF-8",
              "generation_freeze_sha256": freeze_sha, "release_count": n,
              "arms": {arm: {"count": len(entries), "releases": entries} for arm, entries in arms.items()}}
    release_sha = _publish(folder, "release_sha256_manifest.json", packet, creating=creating)
    return {"generation_freeze_sha256": freeze_sha, "release_sha256_manifest_sha256": release_sha,
            "generation_manifest_sha256": legacy_sha, "episodes": len(keys), "releases": n,
            "cached_b_identities": identities[BASE], "simgate_identities": identities[SIM],
            "abstentions": abstentions, "byte_identical_abstentions": identical_abstentions}


def seal_full_generation(folder, rows, items):
    return _full_seals(folder, rows, items, creating=True)


def verify_full_seals(folder, rows, items):
    return _full_seals(folder, rows, items, creating=False)


def postseal_official(folder, rows, items):
    verify_full_seals(folder, rows, items)
    from .eval_v3 import oracle
    return oracle(items)
