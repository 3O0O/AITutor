"""Verify the archived six-control receipt authorizing full-cohort generation."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3

from .run_io import HERE, MICRO_R6, ROOT, checked, encoded, sha
from .verify_v3 import file_inventory


# These are commitments to the completed R6 publications, including its final launch review.
METRICS_SHA256 = "95d7290bc5bcc968258003a85d8f4f9439be8e7ab2a33f77f5c1ed92231b11bf"
OFFLINE_SHA256 = "5dcf5c1eb8a1b625e25a6811f86d24676a6bbe07195845d7c1d832010e87fbb1"
MANIFEST_SHA256 = "32d0181499b369d9e1e087bc50ce7471cf9d90b48c8e16edc64c7c18a232c32d"

_COUNTS = {"formal_v3/tests":178, "epistemic_v3/tests":68, "gate1_v3/tests":136,
           "gate1_v3/tests/test_v3_integration.py":15}
_ORCHESTRATION = {"pipeline_v3.py", "run_io.py", "verify_v3.py", "offline_v3.py", "eval_v3.py"}


def _unchanged_generation(original, current):
    if any(current[k] != original[k] for k in ("python", "libraries", "policy")):
        raise ValueError("Generation policy or runtime differs from the authorized R6 experiment")
    old, new = original["sources"], current["sources"]
    gate = HERE.relative_to(ROOT)
    changes = {}
    for key in sorted(old.keys() | new.keys()):
        if key in old and old[key] == new.get(key):
            continue
        p = Path(key)
        allowed = (p.parent == gate and key in new and
                   (p.name in _ORCHESTRATION if key in old else p.name.startswith("b1_")))
        if not allowed:
            raise ValueError(f"Generation mechanism changed since authorized R6 run: {key}")
        changes[key] = {"r6_sha256":old.get(key), "b1_sha256":new[key]}
    return changes


def _archived_ledger_sha256(folder):
    path = folder / "requests.sqlite3"
    wal = folder / "requests.sqlite3-wal"
    if wal.exists() and wal.stat().st_size:
        raise ValueError("Archived R6 SQLite ledger has an uncheckpointed WAL")
    # Immutable SQLite reads cannot open a WAL writer or update an archived SHM file.
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Archived R6 SQLite integrity check failed")
        db.row_factory = sqlite3.Row
        return sha(encoded([dict(row) for row in db.execute("SELECT * FROM attempts ORDER BY id")]))


def authorize_full_b1(current_inventory):
    """Return the content-bound Stage B1 authorization, without mutating the archive."""
    folder = MICRO_R6
    manifest = json.loads(checked(folder / "artifact_manifest.json", MANIFEST_SHA256))
    metrics = json.loads(checked(folder / "micro_r6_metrics.json", METRICS_SHA256))
    offline = json.loads(checked(folder / "offline_tests.json", OFFLINE_SHA256))
    if manifest["files"] != file_inventory(folder):
        raise ValueError("Archived R6 artifact inventory differs from its signed-off manifest")
    ledger_sha = _archived_ledger_sha256(folder)
    if manifest["sqlite_logical_sha256"] != ledger_sha or metrics["verification"]["ledger"]["logical_sha256"] != ledger_sha:
        raise ValueError("Archived R6 SQLite ledger commitment mismatch")
    if (metrics["mode"] != "generation_only" or not metrics["complete"] or metrics["recommendation"] != "GO"
            or len(metrics["episodes"]) != 6 or not all(e["passed"] for e in metrics["episodes"])
            or metrics["verification"]["episodes_generated"] != metrics["verification"]["episodes_expected"]
            or metrics["verification"]["generation_sha256"] != manifest["files"]["generation_manifest.json"]):
        raise ValueError("Archived R6 generation controls lack a verified pass")
    if (metrics["offline"] != offline or set(offline) != set(_COUNTS) or
            any(not offline[name]["passed"] or offline[name]["returncode"] != 0 or
                offline[name]["expected"] != count for name, count in _COUNTS.items())):
        raise ValueError("Archived R6 offline receipt does not attest to the 382 distinct tests")
    lock = json.loads(checked(folder / "protocol_lock.json", manifest["files"]["protocol_lock.json"]))
    if sha(encoded(lock["inventory"])) != lock["pipeline_sha256"]:
        raise ValueError("Archived R6 pipeline fingerprint mismatch")
    changes = _unchanged_generation(lock["inventory"], current_inventory)
    return {"authorization":"Stage B1 full generation and deterministic audit", "scope":{"outcome_only":40,"observed_work":12},
            "micro_r6_metrics_sha256":METRICS_SHA256, "micro_r6_offline_sha256":OFFLINE_SHA256,
            "micro_r6_manifest_sha256":MANIFEST_SHA256, "micro_r6_pipeline_sha256":lock["pipeline_sha256"],
            "micro_r6_generation_sha256":manifest["files"]["generation_manifest.json"],
            "micro_r6_sqlite_logical_sha256":ledger_sha, "distinct_offline_tests_passed":382,
            "archived_suite_counts":dict(_COUNTS), "micro_r6_controls_passed":len(metrics["episodes"]),
            "b1_pipeline_sha256":sha(encoded(current_inventory)), "orchestration_changes":changes}
