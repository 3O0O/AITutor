"""Local artifact IO and read-only joins to the pinned Stage 1 inputs."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
V3 = HERE.parent
ROOT = V3.parents[2]
STAGE1 = V3.parent / "gate1_stage1_v2"
ARCHIVE = HERE / "smoke_v3"
ARCHIVE_R2 = HERE / "smoke_v3_r2"
SMOKE = ARCHIVE_R2  # Original R2 replay entry points retain their sealed input.
SMOKE_R3 = HERE / "smoke_v3_r3"
SMOKE_R4 = HERE / "smoke_v3_r4"
SMOKE_R5 = HERE / "smoke_v3_r5"
MICRO_R6 = HERE / "micro_r6"
ARCHIVES = (("r1", ARCHIVE), ("r2", ARCHIVE_R2), ("r3", SMOKE_R3),
            ("r4", SMOKE_R4), ("r5", SMOKE_R5), ("r6", MICRO_R6))
PROTOCOL = HERE / "protocol_v3.json"


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def output_path(path):
    path = Path(path).resolve()
    if not path.is_relative_to(HERE) or any(path.is_relative_to(old) for _, old in ARCHIVES):
        raise ValueError("Output outside the writable Gate 1 output area")
    return path


def archive_inventory(folder):
    return {str(p.relative_to(folder)): {"sha256": sha(p.read_bytes()), "bytes": p.stat().st_size,
                                          "mtime_ns": p.stat().st_mtime_ns}
            for p in sorted(folder.rglob("*")) if p.is_file()}


def check_archive(run_dir, *, initialize=False):
    archives = {}
    for tag, folder in ARCHIVES:
        snapshot = output_path(run_dir / f"{tag}_archive_before.json")
        current = archive_inventory(folder)
        if not current:
            raise ValueError(f"Missing {tag} archive")
        if initialize and not snapshot.exists():
            atomic(snapshot, current)
        if read(snapshot) != current:
            raise ValueError(f"Archived {tag} smoke inventory changed")
        archives[tag] = {"files": len(current), "sha256": sha(encoded(current)), "unchanged": True}
    return archives


def atomic(path, value):
    path = output_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix="."+path.name, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(encoded(value) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def checked(path, digest):
    data = path.read_bytes()
    if sha(data) != digest:
        raise ValueError(f"Frozen input digest mismatch: {path.name}")
    return data


def frozen_inputs(protocol, design):
    """Return public rows, Stage 1 checkpoints and a panel-only public projection."""
    from audit.v3_vceg.gate1_stage1_v2 import replay_io as frozen
    manifest = json.loads(checked(STAGE1 / "release_sha256_manifest.json",
                                  protocol["release_manifest_sha256"]))
    freeze = json.loads(checked(STAGE1 / "generation_freeze.json", protocol["generation_manifest_sha256"]))
    if (manifest["generation_freeze_sha256"] != protocol["generation_manifest_sha256"]
            or freeze["public_sha256"] != protocol["public_sha256"]):
        raise ValueError("Frozen manifest chain mismatch")
    public = {row["episode_id"]:row for row in frozen.load_public()}
    checked(frozen.PUBLIC, protocol["public_sha256"])
    checked(frozen.PROJECTION, freeze["files"]["observed_spans.json"])
    spans = frozen.load_spans()
    rows = {}
    items = {}
    for cond, ids in design.items():
        if cond not in (frozen.MAIN, frozen.OBS) or len(set(ids)) != len(ids):
            raise ValueError("Invalid condition manifest")
        for eid in ids:
            ep = public[eid]
            rel = f"checkpoints/{cond}/{eid}.jsonl"
            row = json.loads(checked(STAGE1 / rel, freeze["files"][rel]))
            work = spans[eid] if cond == frozen.OBS else []
            frozen.validate_record(row, ep, cond, work)
            for kind, member in (("baselines","baseline"),("anchors","anchor")):
                if member == "anchor" and not ep["pinned_anchor"]:
                    if row[member] is not None:
                        raise ValueError("Unexpected anchor")
                    continue
                rel = f"checkpoints/{kind}/{eid}.jsonl"
                if json.loads(checked(STAGE1 / rel, freeze["files"][rel])) != row[member]:
                    raise ValueError("Cross-checkpoint input mismatch")
            baseline = row["baseline"]["cached_b"]
            sim = row["releases"]["VCEG_SimGate"]["hint"]
            for arm, text, arm_cond in (("VCEG_Cached_b",baseline,frozen.MAIN),("VCEG_SimGate",sim,cond)):
                matches = [r for r in manifest["arms"][arm]["releases"]
                           if r["episode_id"] == eid and r["condition"] == arm_cond]
                raw = text.encode("utf-8")
                if (len(matches) != 1 or matches[0]["sha256"] != sha(raw)
                        or matches[0]["utf8_bytes"] != len(raw)):
                    raise ValueError(f"Release digest mismatch for {cond}/{eid}/{arm}")
            rows[cond,eid] = row
            items[cond,eid] = dict(ep, learner_work_spans=work, frozen_sim_hint=sim, cached_b=baseline)
    return public, rows, items
