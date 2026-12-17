"""Frozen inputs, local-only checkpoints, the original metered transport and release manifest."""
import hashlib
import json
import os
import sys
from pathlib import Path


sys.dont_write_bytecode = True
CODE = Path(__file__).resolve().parent
HERE = CODE
SMOKE_RECEIPT = CODE / "smoke_v2/smoke_complete.json"
REPO = HERE.parents[2]
PUBLIC = HERE.parents[1] / "v2_certify/gate0/gate0_public_inputs.jsonl"
PUBLIC_SHA = "3b8513ab3e307ce2293afa01e4278c388077a813b407b00cf86ca3ea5ecf67da"
ARMS = ("VCEG_Cached_b", "VCEG_Unfamiliar_Analogy", "VCEG_SimGate", "VCEG_AlwaysVerified", "VCEG_Full")
OBS = "observed_work"
MAIN = "outcome_only"
SEAL = HERE / "generation_freeze.json"
LEDGER = HERE / "requests.sqlite3"
PROJECTION = HERE / "observed_spans.json"
PROTOCOL = HERE / "generation_protocol.json"


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def atomic(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".part")
    with temp.open("wb") as stream:
        stream.write((canonical(obj) + "\n").encode())
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def load_public():
    data = PUBLIC.read_bytes()
    if sha(data) != PUBLIC_SHA:
        raise ValueError("Public input fingerprint mismatch")
    rows = [json.loads(line) for line in data.splitlines()]
    if ([r["episode_id"] for r in rows] != [f"G0-{i:03d}" for i in range(1,41)]
            or sum(bool(r["pinned_anchor"]) for r in rows) != 37):
        raise ValueError("Unexpected Gate 0 cohort")
    return rows


def load_spans():
    spans = read(PROJECTION)
    public = {r["episode_id"]:r for r in load_public()}
    if set(spans) != {f"G0-{i:03d}" for i in range(1,13)}:
        raise ValueError("Incomplete observed-work treatment")
    for eid, work in spans.items():
        ep = public[eid]
        if (len(work) != 1 or work[0]["learner_id"] != ep["uid"] or work[0]["role"] != "student"
                or work[0]["qid"] != ep["pinned_anchor"]["qid"] or not work[0]["text"].strip()):
            raise ValueError("Misbound observed-work treatment")
    return spans


def select_smoke_run():
    global HERE, LEDGER, PROJECTION, PROTOCOL, SEAL
    revision = sha(canonical(generation_inventory()).encode())[:20]
    HERE = CODE / "smoke_v2" / revision
    HERE.mkdir(parents=True, exist_ok=True)
    # Unchanged smoke requests keep their first valid response across prompt revisions.
    # Main uses an independent ledger for its fresh 40-episode run.
    LEDGER = CODE / "smoke_v2/requests.sqlite3"
    PROJECTION = HERE / "observed_spans.json"
    PROTOCOL = HERE / "generation_protocol.json"
    SEAL = HERE / "generation_freeze.json"


def ask_model(epid, arm, condition, stage, model, messages, validate, cap):
    from .transport import call_model
    from .arms import validate_for_transport
    def check(obj):
        return validate_for_transport(validate, obj)
    raw = call_model(epid, arm, condition, stage, model, messages, check, cap)
    validated = validate(raw)
    return validated if isinstance(validated, dict) else raw


def generation_inventory():
    paths = [CODE / f for f in ("vceg_pipeline.py", "replay_io.py", "transport.py", "span_projection.py",
                                 "arms.py", "formal_generation.py")]
    dirs = [CODE.parent / "formal", CODE.parent / "epistemic", CODE.parents[1] / "v2_certify/verifiers"]
    for folder in dirs:
        paths += [p for p in folder.glob("*.py") if not p.name.startswith(("test", "replay", "check_stage1"))]
    paths += [CODE.parents[1] / "v2_certify/gate0_probe/probe_transport.py"]
    paths += [CODE.parents[1] / ("longtutor/scripts/" + f + ".py") for f in
              ("stage3_transport", "baseline_transport", "run_baseline", "baseline_summary")]
    return {str(p.relative_to(REPO)):sha(p.read_bytes()) for p in sorted(paths)}


def condition_path(epid, condition):
    return HERE / "checkpoints" / condition / (epid + ".jsonl")


def validate_record(row, ep, cond, spans):
    eid = ep["episode_id"]
    b = row["baseline"]["cached_b"]
    accepted = ARMS if cond == MAIN else ARMS[2:]
    if (row["episode_id"] != eid or row["condition"] != cond or row["learner_work_spans"] != spans
            or set(row["releases"]) != set(accepted) or not isinstance(b,str) or not b.strip()
            or sha(b.encode()) != row["baseline"]["cached_b_sha256"]):
        raise ValueError(f"Incomplete checkpoint {eid}/{cond}")
    for arm, release in row["releases"].items():
        hint = release["hint"]
        decision = release["decision"]
        if (decision not in {"baseline","abstain","edit"} or (hint == b) != (decision != "edit")
                or not isinstance(hint,str) or not hint.strip()
                or (decision == "baseline") != (arm == ARMS[0])):
            raise ValueError(f"Release identity mismatch {eid}/{cond}/{arm}")
    if row["releases"][ARMS[-1]]["decision"] == "edit" and row["releases"][ARMS[-1]]["hint"] != row["releases"][ARMS[-2]]["hint"]:
        raise ValueError("Full emitted a different candidate from AlwaysVerified")


def inventory():
    files = {}
    rows = []
    spans = load_spans()
    for ep in load_public():
        eid = ep["episode_id"]
        bp = HERE / "checkpoints/baselines" / (eid + ".jsonl")
        baseline = read(bp)
        related = [bp]
        anchor = None
        if ep["pinned_anchor"]:
            ap = HERE / "checkpoints/anchors" / (eid + ".jsonl")
            related.append(ap)
            anchor = read(ap)
        for cond in ([MAIN,OBS] if eid in spans else [MAIN]):
            path = condition_path(eid,cond)
            related.append(path)
            row = read(path)
            validate_record(row, ep, cond, spans[eid] if cond == OBS else [])
            if row["baseline"] != baseline or row["anchor"] != anchor:
                raise ValueError("Frozen input reused inconsistently")
            rows.append(row)
        for p in related:
            files[str(p.relative_to(HERE))] = sha(p.read_bytes())
    for p in (PROJECTION,PROTOCOL,SMOKE_RECEIPT):
        files[str(p.relative_to(CODE))] = sha(p.read_bytes())
    return files, rows


def release_digests(rows):
    entries = {f"{r['episode_id']}/{r['condition']}/{arm}": sha(rel["hint"].encode("utf-8"))
               for r in rows for arm, rel in r["releases"].items()}
    if len(entries) != 236:
        raise ValueError("Expected 236 distinct release identities")
    return entries


def verified_rows():
    if not SEAL.is_file():
        raise RuntimeError("All 236 releases must be sealed before evaluation")
    sealed = read(SEAL)
    files, rows = inventory()
    if (sealed["release_sha256"] != release_digests(rows) or sealed["files"] != files or sealed["sources"] != generation_inventory()
            or sealed["public_sha256"] != PUBLIC_SHA or sealed["counts"] != {MAIN:200, OBS:36}):
        raise RuntimeError("Full generation seal mismatch")
    return rows
