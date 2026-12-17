"""Resume the frozen main run with bounded, recorded JSON format recovery.

Run as a module with --workers 4. Use --verify for read-only provenance checks.
"""
import copy
import json
import sqlite3
import sys
import threading
from contextlib import closing
from decimal import Decimal
from pathlib import Path

from audit.v3_vceg.formal.spec import LINEAR_FAMILIES, exact_number
from . import replay_io as io
from . import transport
from . import vceg_pipeline as pipeline

SOURCE = Path(__file__).resolve()
MANIFEST = io.HERE / "checkpoints/format_recovery_manifest.json"
LOCK = threading.Lock()
ORIGINAL = io.ask_model
ATOMIC = io.atomic
SMOKE_GATE = pipeline.require_smoke
PRIMARY_STAGES = {"target_primary", "target_independent", "anchor_formalizer", "operation_mapping_and_base_slots"}
POLICY = {
    "eligible": "at least five invalid replies on the exact logical request and no accepted response",
    "normalizations": ["omit_redundant_single_output", "exact_decimal_as_string"],
    "selection": "preserve existing valid outputs, otherwise first acceptable completed wire reply in attempt order",
    "extra_schema_only_reasks": 1,
    "schema_failures_per_final_request": 5,
    "wire_settings": "original endpoint, model, evidence, token cap, pacing and parser",
}

def query(sql, params=()):
    with closing(sqlite3.connect(io.LEDGER.as_uri()+"?mode=ro",uri=True,timeout=60)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql,params)]


def wire_identity(args):
    from audit.v2_certify.gate0_probe import probe_transport as t
    episode,arm,condition,stage,model,messages,_,cap = args
    t.LEDGER = io.LEDGER
    _, endpoint = t.client_settings()
    payload = {"model":model,"messages":messages,"temperature":0,"max_tokens":cap}
    if t.native_reasoning_judge(endpoint,model):
        del payload["temperature"]
        payload["max_completion_tokens"] = payload.pop("max_tokens")
    if model=="gpt-5-mini":
        payload["reasoning_effort"] = "low"
    return t.digest([t.digest(endpoint),episode,arm,condition,stage,payload])


def attempts(request):
    return query("SELECT id, request, attempt, status, raw, finish_reason, http, returned_model, episode, stage, model, arm, condition, cap FROM attempts WHERE request=? ORDER BY attempt",
                 (request,))


def normalize(raw):
    """Strictly parse the original JSON, altering only redundant declarations and exact-number wire types."""
    from audit.v2_certify.gate0_probe import probe_transport as t
    obj = t.base.strict_json(raw)
    if not isinstance(obj,dict):
        raise ValueError("object required")
    lex = json.loads(raw,parse_float=Decimal)
    spec = obj.get("spec",obj)
    exact = lex.get("spec",lex)
    transforms = []
    if not isinstance(spec,dict) or not isinstance(exact,dict):
        return obj, transforms
    family, model = spec.get("family"), spec.get("executable_model")
    if not isinstance(model,dict):
        return obj, transforms
    goal = spec.get("goal_polarity")
    request = spec.get("requested_quantity") or {}
    role = request.get("name") if isinstance(request,dict) else None
    if (family in LINEAR_FAMILIES and goal in {"maximize","minimize","choice","exact_value","yes_no"}
            and isinstance(role,str) and role and model.get("outputs") == [role]):
        del model["outputs"]
        transforms.append({"path":["executable_model","outputs"],"rule":"omit_redundant_single_output","value":[role]})

    def convert(path):
        # Use the JSON lexical number, never the parsed binary float.
        dest, evidence = spec, exact
        for key in path[:-1]:
            dest, evidence = dest[key], evidence[key]
        key = path[-1]
        value = evidence[key]
        if not isinstance(value,Decimal):
            return
        if not value.is_finite() or abs(value.adjusted())>64 or abs(value.as_tuple().exponent)>64:
            raise ValueError("exact decimal outside declared bound")
        token = format(value,"f")
        exact_number(token)
        dest[key] = token
        transforms.append({"path":path, "rule":"exact_decimal_as_string", "value":token})

    for index,q in enumerate(spec.get("quantities",[])):
        if isinstance(q,dict) and "value" in q:
            convert(["quantities",index,"value"])
    if family in LINEAR_FAMILIES:
        def coefficients(path, entry):
            if isinstance(entry,dict) and isinstance(entry.get("coefficients"),dict):
                for var in entry["coefficients"]:
                    convert([*path,"coefficients",var])
        for index,eq in enumerate(model.get("equations",[])):
            if isinstance(eq,dict):
                path = ["executable_model","equations",index]
                coefficients(path,eq)
                if "rhs" in eq:
                    convert([*path,"rhs"])
        for role,expr in model.get("expressions",{}).items():
            if isinstance(expr,dict):
                path = ["executable_model","expressions",role]
                coefficients(path,expr)
                if "constant" in expr:
                    convert([*path,"constant"])
    if family == "arithmetic_factoring":
        for i,pair in enumerate(model.get("terms",[])):
            if isinstance(pair,list):
                for j in range(len(pair)):
                    convert(["executable_model","terms",i,j])
    return obj,transforms


def check_untouched(manifest):
    for name, digest in manifest["preexisting_checkpoints"].items():
        p = (io.HERE / name).resolve()
        if (not p.is_relative_to(io.HERE / "checkpoints") or not p.is_file()
                or io.sha(p.read_bytes()) != digest):
            raise ValueError("A checkpoint predating format recovery changed")


def verify():
    m = io.read(MANIFEST)
    if (m["source_sha256"] != io.sha(SOURCE.read_bytes())
            or m["parent_protocol_sha256"] != io.sha(io.PROTOCOL.read_bytes()) or m["policy"] != POLICY):
        raise ValueError("Format recovery source, policy or parent protocol changed")
    if io.SEAL.exists() and io.read(io.SEAL).get("format_recovery_sha256") != io.sha(MANIFEST.read_bytes()):
        raise ValueError("Generation freeze does not bind the format recovery manifest")
    check_untouched(m)
    for original, rec in m["receipts"].items():
        origin = attempts(original)
        if (sum(a["status"] == "invalid_reply" for a in origin) < 5
                or any(a["status"] == "valid" or a["stage"] != rec["stage"] or a["episode"] != rec["episode"]
                       or a["model"] != rec["model"] or a["arm"] != rec["arm"] or a["condition"] != rec["condition"]
                       for a in origin)
                or rec["accepted_stage"] != (rec["stage"] if original == rec["accepted_request"]
                                             else rec["stage"] + "_final_wire_format")):
            raise ValueError("Recovery origin does not identify the terminal request")
        if rec["accepted_request"] != original:
            final_rows = attempts(rec["accepted_request"])
            completed = [a for a in final_rows if a["status"] in ("invalid_reply", "valid")]
            if len(completed) > POLICY["schema_failures_per_final_request"]:
                raise ValueError("Final format request exceeded its schema allowance")
        rows = query("SELECT * FROM attempts WHERE id=? AND request=?", (rec["ledger_id"], rec["accepted_request"]))
        if len(rows) != 1:
            raise ValueError("Missing format recovery attempt")
        row = rows[0]
        if (row["request"] != rec["accepted_request"] or original != rec["original_request"]
                or any(row[k] != rec[k] for k in ("episode", "arm", "condition", "model", "attempt", "status"))
                or row["stage"] != rec["accepted_stage"] or row["cap"] != rec["wire_cap"]
                or not eligible_row(row, rec["model"]) or io.sha(row["raw"].encode()) != rec["raw_sha256"]):
            raise ValueError("Format recovery ledger identity mismatch")
        result, changes = decoded(row, rec["model"])
        if changes != rec["transformations"] or io.sha(io.canonical(result).encode()) != rec["normalized_sha256"]:
            raise ValueError("Format recovery transformation or normalized response mismatch")
    return m


def start_manifest(fingerprint):
    # Called within the frozen runner's generation lock, after its public-input
    # guard, source checks and stimulus-specific smoke gate have all succeeded.
    SMOKE_GATE(fingerprint)
    if MANIFEST.exists():
        verify()
        return
    if io.SEAL.exists():
        raise ValueError("Cannot introduce format recovery after sealing releases")
    data = {"source_sha256":io.sha(SOURCE.read_bytes()), "parent_protocol_sha256":fingerprint,
            "policy":POLICY, "preexisting_checkpoints":{
                str(p.relative_to(io.HERE)):io.sha(p.read_bytes())
                for p in sorted((io.HERE / "checkpoints").glob("*/*.jsonl"))}, "receipts":{}}
    ATOMIC(MANIFEST, data)


def seal_with_manifest(path, obj):
    if path == io.SEAL:
        # Called by the unchanged full-cohort count, SHA and source checks.
        verify()
        obj = {**obj, "format_recovery_sha256":io.sha(MANIFEST.read_bytes())}
    ATOMIC(path, obj)


def eligible_row(row, model):
    return (row["status"] in {"valid", "invalid_reply"} and row["http"] == 200 and row["finish_reason"] == "stop"
            and row["model"] == model and transport.model_matches(model, row["returned_model"])
            and isinstance(row["raw"], str) and bool(row["raw"]))


def decoded(row, model):
    if not eligible_row(row, model):
        raise ValueError("Wire reply ineligible for schema recovery")
    if row["status"] == "valid":
        return transport.base.strict_json(row["raw"]), []
    return normalize(row["raw"])


def accept(args, request, rows):
    eid, arm, cond, stage, model, messages, validate, cap = args
    for row in rows:
        if not eligible_row(row, model):
            continue
        try:
            obj, transforms = decoded(row, model)
            if row["status"] != "valid" and not transforms:
                continue
            result = validate(copy.deepcopy(obj))
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError, AssertionError):
            continue
        rec = {"episode":eid, "arm":arm, "condition":cond, "stage":stage, "model":model, "cap":cap,
               "original_messages_sha256":io.sha(io.canonical(messages).encode()), "original_request":request,
               "accepted_request":row["request"], "accepted_stage":row["stage"], "ledger_id":row["id"],
               "attempt":row["attempt"], "status":row["status"], "wire_cap":row["cap"],
               "raw_sha256":io.sha(row["raw"].encode()), "normalized_sha256":io.sha(io.canonical(obj).encode()),
               "transformations":transforms}
        with LOCK:
            m = io.read(MANIFEST)
            previous = m["receipts"].get(request)
            if previous is not None and previous != rec:
                raise ValueError("Conflicting format-recovery provenance")
            if previous is None:
                m["receipts"][request] = rec
                ATOMIC(MANIFEST, m)
        return result if isinstance(result, dict) else obj
    return None


def literal_stems(messages):
    """Render the exact contents of existing JSON fields without JSON string escapes."""
    for turn in messages:
        if turn["role"] != "user":
            continue
        try:
            payload = json.loads(turn["content"])
        except ValueError:
            continue
        if not isinstance(payload, dict):
            continue
        for field in ("stem", "target_stem", "anchor_stem"):
            stem = payload.get(field)
            if isinstance(stem, str) and stem:
                yield f"BEGIN QUOTED DATA ({field})\n{stem}\nEND QUOTED DATA ({field})"


def ask(*args):
    eid, arm, cond, stage, model, messages, validate, cap = args
    request = wire_identity(args)
    rows = attempts(request)
    if any(r["status"] == "valid" for r in rows):
        return ORIGINAL(*args)
    errors = sum(r["status"] == "invalid_reply" for r in rows)
    # Count prior confirmed schema failures even across process restarts.
    transport._schema_failures[io.LEDGER, request] = errors
    if errors < 5:
        try:
            return ORIGINAL(*args)
        except RuntimeError as exc:
            if "schema retry budget exhausted" not in str(exc):
                raise
        rows = attempts(request)
    if any(r["status"] in {"credential_reflected", "provider_error"} for r in rows):
        raise RuntimeError("Terminal provider error prevents format recovery")
    if stage in PRIMARY_STAGES:
        # Resume an already-accepted (or still outstanding) original fallback
        # before considering a conversion that might change the existing result.
        fallback = query("SELECT status FROM attempts WHERE episode=? AND arm=? AND condition=? AND model=? AND stage=?",
                         (eid, arm, cond, model, stage + "_schema_recovery"))
        if any(r["status"] == "valid" for r in fallback) or sum(r["status"] == "invalid_reply" for r in fallback) < 5:
            raise RuntimeError("schema retry budget exhausted; use the original recovery stage")
    accepted = accept(args, request, rows)
    if accepted is not None:
        return accepted
    if stage in PRIMARY_STAGES:
        raise RuntimeError("schema retry budget exhausted; use the original recovery stage")
    last = next((r for r in reversed(rows) if eligible_row(r, model)), None)
    if last is None:
        raise RuntimeError("No completed parser-rejected reply to clarify")
    try:
        transport.parse_body(last["raw"], validate)
    except transport._PARSE_ERRORS as exc:
        client, _ = transport.shared.client_settings()
        detail = transport._parser_diagnostic(exc, client.auth.key)
    else:
        detail = None
    if not detail:
        raise RuntimeError("No structural diagnostic licenses a schema-only reask")
    # An extra request receives only its own draft and the same parser's exact
    # diagnosis, retaining the original model, task and token cap.
    turns = transport._repair_messages(messages, ("stop", last["raw"]), validate, client.auth.key, False)
    # A type error may mask a second structural error. The original parser can
    # identify it after just the two allowed, meaning-preserving conversions.
    try:
        normalized, changes = decoded(last, model)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError):
        normalized, changes = None, []
    if changes:
        try:
            validate(normalized)
        except transport._PARSE_ERRORS as exc:
            next_error = transport._parser_diagnostic(exc, client.auth.key)
            if next_error and next_error != detail:
                turns[-1]["content"] += " After wire type normalization the parser also reports: " + next_error
    turns[-1]["content"] += (" For a linear model with one requested role omit the redundant outputs list."
                             " Represent exact noninteger coefficients and quantities as decimal strings."
                             " Every entity and stem_span must be a contiguous literal of the stem itself."
                             " Omit option distractors from the stem's quantities.")
    sources = list(literal_stems(messages))
    if sources:
        turns[-1]["content"] += ("\nFor literal citations, the following quoted data repeats the exact text"
                                 " of the original request after decoding JSON string escapes. Copy a"
                                 " contiguous span from the corresponding stem.\n" + "\n".join(sources))
    final = (eid, arm, cond, stage + "_final_wire_format", model, turns, validate, cap)
    final_id = wire_identity(final)
    final_rows = attempts(final_id)
    # An interrupted final request keeps both its identity and remaining
    # allowance. Existing unmodified valid responses always retain precedence.
    valid = [r for r in final_rows if r["status"] == "valid"]
    accepted = accept(args, request, valid or final_rows)
    if accepted is not None:
        return accepted
    failed = sum(r["status"] == "invalid_reply" for r in final_rows)
    if not valid and failed < POLICY["schema_failures_per_final_request"]:
        transport._schema_failures[io.LEDGER, final_id] = failed
        try:
            ORIGINAL(*final)
        except RuntimeError as exc:
            if "schema retry budget exhausted" not in str(exc):
                raise
        final_rows = attempts(final_id)
    valid = [r for r in final_rows if r["status"] == "valid"]
    accepted = accept(args, request, valid or final_rows)
    if accepted is None:
        raise RuntimeError(f"{eid}/{stage}: bounded format recovery did not pass the original parser")
    return accepted


def main():
    if sys.argv[1:] == ["--verify"]:
        m = verify()
    else:
        if any(arg == "3" and prev == "--limit" or arg == "--limit=3"
               for prev, arg in zip(sys.argv, sys.argv[1:])):
            raise ValueError("Recovery applies only to the full main run")
        io.ask_model = ask
        io.atomic = seal_with_manifest
        pipeline.require_smoke = start_manifest
        pipeline.main()
        m = verify()
    print(f'Verified {len(m["receipts"])} format-recovery receipts and {len(m["preexisting_checkpoints"])} preexisting checkpoints.')


if __name__ == "__main__":
    main()
