"""Resume incomplete public checkpoints after terminal JSON schema failures.

Run as a module with the usual --limit / --workers flags. Use --verify for a
read-only check of the supplementary provenance ledger before post-hoc scoring.
"""
import copy
import json
import re
import sqlite3
import sys
import threading
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from types import FunctionType

from . import replay_io as io
from . import vceg_pipeline as pipeline
from .arms import validate_for_transport
from audit.v3_vceg.formal.spec import LINEAR_FAMILIES, exact_number

SOURCE = Path(__file__).resolve()
MANIFEST = io.HERE / "format_recovery_provenance.json"
INITIAL_FORMAL = {"target_primary","target_independent","anchor_formalizer"}
LOCK = threading.Lock()
ORIGINAL = io.ask_model
FORMAT_INSTRUCTION = (
    "Serialization clarification only. Keep the same problem, evidence, task and response schema. "
    "In a single-output linear MathSpec omit executable_model.outputs entirely. "
    "Only multi_blank uses outputs. Encode noninteger exact coefficients and values as decimal "
    "or fraction strings. Preserve the other required fields and the given response envelope."
)
POLICY = {"max_schema_attempts":8,"last_format_only_attempt":1,"initial_formal_uses_frozen_recovery":True,
          "order":"first accepted in attempt order","no_new_evidence":True}


def query(sql, params=()):
    with closing(sqlite3.connect(io.LEDGER.as_uri()+"?mode=ro",uri=True,timeout=60)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql,params)]


def wire_identity(args):
    from audit.v2_certify.gate0_probe import probe_transport as t
    episode,arm,condition,stage,model,messages,_,cap = args
    _, endpoint = t.client_settings()
    payload = {"model":model,"messages":messages,"temperature":0,"max_tokens":cap}
    if t.native_reasoning_judge(endpoint,model):
        del payload["temperature"]
        payload["max_completion_tokens"] = payload.pop("max_tokens")
    if model=="gpt-5-mini":
        payload["reasoning_effort"] = "low"
    return t.digest([t.digest(endpoint),episode,arm,condition,stage,payload])


def attempts(request):
    return query("SELECT id, request, attempt, status, raw, finish_reason FROM attempts WHERE request=? ORDER BY attempt",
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
    for name,digest in manifest["preexisting_checkpoints"].items():
        p = io.HERE / name
        if not p.is_file() or io.sha(p.read_bytes())!=digest:
            raise ValueError("An existing checkpoint changed during format recovery")


def open_manifest():
    if MANIFEST.is_file():
        return verify()
    if io.SEAL.exists():
        raise RuntimeError("Recovery must be declared before the original release seal")
    data = {"source_sha256":io.sha(SOURCE.read_bytes()),"parent_protocol_sha256":io.sha(io.PROTOCOL.read_bytes()),
            "policy":POLICY,"preexisting_checkpoints":{
                str(p.relative_to(io.HERE)):io.sha(p.read_bytes()) for p in
                sorted((io.HERE/"checkpoints").glob("*/*.jsonl"))},"receipts":{}}
    io.atomic(MANIFEST,data)
    return data


def verify():
    m = io.read(MANIFEST)
    if (m["source_sha256"]!=io.sha(SOURCE.read_bytes()) or m["parent_protocol_sha256"]!=io.sha(io.PROTOCOL.read_bytes())
          or m["policy"]!=POLICY):
        raise ValueError("Recovery source or policy fingerprint mismatch")
    check_untouched(m)
    for request,rec in m["receipts"].items():
        rows = query("SELECT * FROM attempts WHERE id=? AND request=?",(rec["ledger_id"],rec["accepted_request"]))
        if len(rows)!=1:
            raise ValueError("Missing recovery attempt")
        row = rows[0]
        if (row["finish_reason"]!="stop" or io.sha(row["raw"].encode())!=rec["raw_sha256"]
                or row["episode"]!=rec["episode"] or row["stage"]!=rec["accepted_stage"]
                or rec["original_request"]!=request or row["attempt"]!=rec["attempt"]):
            raise ValueError("Recovery attempt binding mismatch")
        from audit.v2_certify.gate0_probe import probe_transport as t
        obj, changes = (normalize(row["raw"]) if rec["transformations"] else (t.base.strict_json(row["raw"]),[]))
        if changes!=rec["transformations"] or io.sha(io.canonical(obj).encode())!=rec["normalized_sha256"]:
            raise ValueError("Recovered response digest mismatch")
    return m


def record(args,request,row,changes,obj,stage):
    eid,arm,cond,original,model,messages,_,cap = args
    rec = {"episode":eid,"arm":arm,"condition":cond,"stage":original,"model":model,"cap":cap,
           "original_messages_sha256":io.sha(io.canonical(messages).encode()),"original_request":request,
           "accepted_request":row["request"],"accepted_stage":stage,"ledger_id":row["id"],"attempt":row["attempt"],
           "status":row["status"],"raw_sha256":io.sha(row["raw"].encode()),
           "normalized_sha256":io.sha(io.canonical(obj).encode()),"transformations":changes}
    with LOCK:
        m = io.read(MANIFEST)
        existing = m["receipts"].get(request)
        if existing and existing!=rec:
            raise ValueError("Inconsistent recovery provenance")
        if not existing:
            m["receipts"][request]=rec
            io.atomic(MANIFEST,m)


def first_valid(args,request,rows,stage):
    validate = args[6]
    for row in rows:
        if row["finish_reason"]!="stop" or row["status"] not in ("invalid_reply","valid") or not row["raw"]:
            continue
        try:
            from audit.v2_certify.gate0_probe import probe_transport as t
            if row["status"]=="valid":
                candidate,changes = t.base.strict_json(row["raw"]),[]
            else:
                candidate,changes = normalize(row["raw"])
                if not changes:
                    continue
            result = validate(copy.deepcopy(candidate))
        except (ValueError, TypeError, KeyError, AssertionError, AttributeError, IndexError, ArithmeticError):
            continue
        record(args,request,row,changes,candidate,stage)
        return result if isinstance(result,dict) else candidate
    return None


def checkpoint_exists(episode,stage,condition):
    if stage.startswith("target_"):
        return (io.HERE/"checkpoints/baselines"/(episode+".jsonl")).is_file()
    if stage.startswith("anchor_formalizer"):
        return (io.HERE/"checkpoints/anchors"/(episode+".jsonl")).is_file()
    return io.condition_path(episode,condition).is_file()


def single_attempt(args, maximum):
    from audit.v2_certify.gate0_probe import probe_transport as t
    mcall = FunctionType(t.call_model.__code__,{**t.call_model.__globals__,"MAX_ATTEMPTS":maximum},
                         t.call_model.__name__)
    validate = args[6]
    def validate_wire(obj):
        return validate_for_transport(validate,obj)
    wire_args = [*args]
    wire_args[6] = validate_wire
    try:
        mcall(*wire_args)
    except RuntimeError as exc:
        if "retry budget exhausted" not in str(exc):
            raise


def ask(*args):
    eid,arm,cond,stage,model,messages,validate,cap = args
    # Preserve the already frozen fallback to a separate schema-recovery prompt.
    try:
        return ORIGINAL(*args)
    except RuntimeError as exc:
        if ("retry budget exhausted" not in str(exc) or stage in INITIAL_FORMAL
                or io.SEAL.exists() or checkpoint_exists(eid,stage,cond)):
            raise
    request = wire_identity(args)
    rows = attempts(request)
    if len(rows)<4 or any(r["status"]!="invalid_reply" for r in rows):
        raise RuntimeError("Recovery requires an exact-identity terminal schema exhaustion")
    # Scan first, then take one additional same-request attempt at a time,
    # so an earlier acceptable wire encoding always takes priority.
    while True:
        accepted = first_valid(args,request,rows,stage)
        if accepted is not None:
            return accepted
        if len(rows)>=7:
            break
        single_attempt(args,len(rows)+1)
        updated = attempts(request)
        if len(updated)!=len(rows)+1 or updated[-1]["status"] not in ("invalid_reply","valid"):
            raise RuntimeError("Same-request format retry failed outside schema policy")
        rows=updated
    new_args = list(args)
    new_args[3] = stage+"_final_wire_format"
    new_args[5] = [*messages,{"role":"user","content":FORMAT_INSTRUCTION if stage.startswith(("anchor_formalizer","target_"))
                             else "Serialization clarification only. Return exactly the requested JSON object with the declared field names, nesting, value types and no extra keys. Keep the original evidence and task."}]
    final_id = wire_identity(new_args)
    final_rows = attempts(final_id)
    if not final_rows:
        single_attempt(new_args,1)
        final_rows = attempts(final_id)
    if len(final_rows)==1:
        accepted = first_valid(args,request,final_rows,new_args[3])
        if accepted is not None:
            return accepted
    raise RuntimeError(f"{eid}/{stage}: terminal JSON schema could not be recovered within eight schema attempts")


def main():
    if sys.argv[1:]==["--verify"]:
        m=verify()
        print(f'Verified {len(m["receipts"])} terminal recovery receipts and {len(m["preexisting_checkpoints"])} preserved checkpoints.')
        return
    open_manifest()
    io.ask_model=ask
    pipeline.main()
    m=verify()
    print(f'Validated supplementary recovery provenance for {len(m["receipts"])} requests.')


if __name__=="__main__":
    main()
