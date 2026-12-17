"""Resume GPT pair judgments rejected with HTTP 400, preserving sealed packets and side assignment."""
import hashlib
import json
import sqlite3
import sys
import threading
from contextlib import closing
from pathlib import Path

from . import eval_gate1_stage1 as evaluation
from . import replay_io as io
from .resume_generation import wire_identity
from . import transport


CLARIFICATION = "Return one JSON object."
SOURCE = Path(__file__).resolve()
MANIFEST = io.HERE / "judge_resume_provenance.json"
ORIGINAL = io.ask_model
LOCK = threading.Lock()
require = evaluation.require


def attempts(request):
    with closing(sqlite3.connect(io.LEDGER.as_uri() + "?mode=ro", uri=True, timeout=60)) as db:
        db.row_factory = sqlite3.Row
        return list(db.execute("SELECT * FROM attempts WHERE request=? ORDER BY attempt", (request,)))


def revised(args):
    eid, arm, cond, stage, model, messages, validate, cap = args
    system, packet = messages
    require(system == {"role":"system","content":evaluation.PAIR_RUBRIC} and packet["role"] == "user",
            "Unexpected original pair rubric or packet")
    change = [{**system, "content":system["content"] + "\n" + CLARIFICATION}, packet]
    return (eid, arm, cond, stage, model, change, validate, cap)


def header():
    return {"source_sha256":io.sha(SOURCE.read_bytes()),
            "evaluator_sha256":io.sha(Path(evaluation.__file__).read_bytes()),
            "release_manifest_sha256":io.sha((io.HERE / "release_sha256_manifest.json").read_bytes()),
            "clarification":CLARIFICATION}


def verify_receipt(original, rec):
    require(rec["model"] == "gpt-5-mini" and rec["stage"].startswith("blinded_pair_")
            and original != rec["accepted_request"], "Invalid JSON clarification scope")
    old_rows = attempts(original)
    new_rows = attempts(rec["accepted_request"])
    failed = [r for r in old_rows if r["status"] == "failed_http" and r["http"] == 400]
    valid = [r for r in new_rows if r["status"] == "valid"]
    require(failed and not any(r["status"] == "valid" for r in old_rows) and valid, "Missing wire evidence")
    old, new = failed[0], valid[0]
    expected = (rec["episode"], "blinded_panel", rec["condition"], rec["stage"], rec["model"])
    require(all(tuple(r[k] for k in ("episode","arm","condition","stage","model")) == expected for r in (old,new)),
            "Packet or model identity mismatch")
    require((old["id"],old["prompt_sha256"]) == (rec["failed_ledger_id"],rec["original_prompt_sha256"])
            and (new["id"],new["prompt_sha256"]) == (rec["accepted_ledger_id"],rec["accepted_wire_prompt_sha256"])
            and new_rows[0]["prompt_sha256"] == rec["revised_prompt_sha256"]
            and new["http"] == 200 and new["finish_reason"] == "stop" and transport.model_matches(rec["model"],new["returned_model"])
            and io.sha(new["raw"].encode()) == rec["raw_reply_sha256"], "Clarification receipt digest mismatch")
    transport.parse_body(new["raw"],evaluation.validate_pair)


def verify():
    m = io.read(MANIFEST)
    require(all(m[k] == v for k,v in header().items()), "Judge resume provenance source or panel seal changed")
    for original,rec in m["receipts"].items():
        verify_receipt(original, rec)
    return m


def ask(*args):
    ep, arm, cond, stage, model, messages, validate, cap = args
    if model != "gpt-5-mini" or arm != "blinded_panel" or not stage.startswith("blinded_pair_"):
        return ORIGINAL(*args)
    original = wire_identity(args)
    old_rows = attempts(original)
    prompt_hash = transport.digest(messages)
    failed = [r for r in old_rows if r["status"] == "failed_http" and r["http"] == 400
              and r["prompt_sha256"] == prompt_hash]
    if not failed or any(r["status"] == "valid" for r in old_rows):
        return ORIGINAL(*args)
    updated = revised(args)
    accepted_request = wire_identity(updated)
    value = ORIGINAL(*updated)
    valid = next(r for r in attempts(accepted_request) if r["status"] == "valid")
    require(transport.parse_body(valid["raw"], validate) == value, "Ledger judgment differs from selected reply")
    rec = {"episode":ep, "condition":cond,"stage":stage, "model":model, "cap":cap,
           "failed_ledger_id":failed[0]["id"], "accepted_ledger_id":valid["id"],
           "accepted_request":accepted_request, "original_prompt_sha256":prompt_hash,
           "user_packet_sha256":transport.digest(messages[1]), "revised_prompt_sha256":transport.digest(updated[5]),
           "accepted_wire_prompt_sha256":valid["prompt_sha256"], "raw_reply_sha256":io.sha(valid["raw"].encode())}
    verify_receipt(original,rec)
    with LOCK:
        m = io.read(MANIFEST)
        existing = m["receipts"].get(original)
        require(existing is None or existing == rec, "Conflicting judge resume receipt")
        if existing is None:
            m["receipts"][original] = rec
            io.atomic(MANIFEST, m)
    return value


def main():
    if sys.argv[1:] == ["--verify"]:
        print(f'Verified {len(verify()["receipts"])} GPT pair clarification receipts.')
        return
    if any(arg in ("--help","-h") for arg in sys.argv[1:]):
        evaluation.main()
        return
    io.verified_rows()
    if MANIFEST.exists():
        verify()
    else:
        io.atomic(MANIFEST, {**header(), "receipts":{}})
    io.ask_model = ask
    try:
        evaluation.main()
    finally:
        io.ask_model = ORIGINAL
    provenance = verify()
    path = io.HERE / "gate1_stage1_v2_metrics.json"
    m = io.read(path)
    m["judge_resume"] = {**header(), "manifest":MANIFEST.name, "manifest_sha256":io.sha(MANIFEST.read_bytes()),
                         "clarified_gpt_pair_count":len(provenance["receipts"])}
    io.atomic(path,m)


if __name__ == "__main__":
    main()
