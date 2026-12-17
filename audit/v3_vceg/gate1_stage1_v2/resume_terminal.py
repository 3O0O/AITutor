"""Resume incomplete episodes, preserving both prior generation protocols.

Use --limit 40 --workers 4 for generation, or --verify for offline verification.
"""
import copy
import sys
import threading
from pathlib import Path

from . import formal_generation as formal
from . import replay_io as io
from . import resume_generation as previous
from . import transport
from . import vceg_pipeline as pipeline

SOURCE = Path(__file__).resolve()
MANIFEST = io.HERE / "checkpoints/terminal_recovery_manifest.json"
LOCK = threading.Lock()
SURFACE_ERROR = "In cached_b ask a concrete intermediate question in words, with target subjects and literal givens. Move equations and derived results to private_solution."
# Used only to exercise the original parser's OTHER fields. This sentence is
# never sent to any model, written to a checkpoint, or returned as a hint.
PARSER_PROBE = "题目给出的条件之间有什么关系？"
POLICY = {
    "primary_eligibility": "original target_primary exhausted with no accepted primary or fallback",
    "selection": "first raw original draft in attempt order failing solely the cached_b wording check",
    "frozen_fields": "all original response fields except cached_b; no mathematical normalization",
    "hint_repair": "same model, target and own draft; one literal Chinese question matching its original subgoal",
    "maximum_invalid_replies": 5,
    "downstream": "frozen runner and recorded format-recovery policy for remaining stages",
}
PARSER_ERRORS = (ValueError, KeyError, TypeError, AttributeError, IndexError, AssertionError, ArithmeticError)


def first_surface_only(rows, validate):
    for row in rows:
        if row["status"] != "invalid_reply" or not previous.eligible_row(row, "gpt-5-mini"):
            continue
        try:
            draft = transport.base.strict_json(row["raw"])
            if not isinstance(draft, dict):
                continue
            validate(copy.deepcopy(draft))
        except ValueError as exc:
            if str(exc) != SURFACE_ERROR:
                continue
        except PARSER_ERRORS:
            continue
        else:
            continue
        try:
            validate({**copy.deepcopy(draft), "cached_b": PARSER_PROBE})
        except PARSER_ERRORS:
            continue
        return row, draft
    return None


def store_receipt(request, rec):
    with LOCK:
        m = io.read(MANIFEST)
        old = m["receipts"].get(request)
        if old is not None and old != rec:
            raise ValueError("Terminal continuation receipt changed")
        if old is None:
            m["receipts"][request] = rec
            previous.ATOMIC(MANIFEST, m)


def bind(args, request, row):
    eid, arm, cond, stage, model, messages, _, cap = args
    return {"episode":eid, "arm":arm, "condition":cond, "stage":stage, "model":model, "cap":cap,
            "original_messages_sha256":io.sha(io.canonical(messages).encode()), "original_request":request,
            "accepted_request":row["request"], "accepted_stage":row["stage"], "ledger_id":row["id"],
            "attempt":row["attempt"], "status":row["status"], "wire_cap":row["cap"],
            "raw_sha256":io.sha(row["raw"].encode())}


def apply_hint(draft, patch, validate):
    if not isinstance(patch, dict) or set(patch) != {"cached_b"} or not isinstance(patch["cached_b"], str):
        raise ValueError("Return exactly one string field named cached_b")
    combined = {**copy.deepcopy(draft), "cached_b":patch["cached_b"]}
    validate(combined)
    return combined


def hint_instructions(messages, draft):
    # No ID, peer output, checker verdict, answer key or historical context.
    # This is a surface-only revision of the original primary model's own work.
    turns = [dict(m) for m in messages]
    turns[0]["content"] += ("\nCurrent response format for this surface-only revision: your full draft is"
                            " already saved. Return only a JSON object with the one field cached_b."
                            " Retain the original tutoring instructions for that field.")
    return [*turns, {"role":"assistant", "content":io.canonical(draft)}, {"role":"user","content":(
        "You must return only one JSON object with exactly one field: cached_b. Keep the same learner-facing "
        "subgoal and leave the stated remaining learner operation open. The rest of your own prior draft "
        "is already frozen. Return ONE short Chinese Socratic question about a concrete intermediate "
        "decision involving the current stem's actual subjects. For this public question use words only: "
        "no digits, numeric literals, equations, algebraic symbols, intermediate results, answer options, "
        "history, citations or worked steps. Do not assert a calculated fact or merely repeat the request. "
        "You can name the quantities or categories in words and ask the learner how they relate. "
        "The private derivation belongs only in the frozen private fields."
    )}]


def repair_hint(args, request, source, draft):
    eid, arm, cond, stage, model, msgs, validate, cap = args
    messages = hint_instructions(msgs, draft)
    def check(patch):
        apply_hint(draft, patch, validate)
        return patch
    repair = (eid, arm, cond, stage + "_surface_only_continuation", model, messages, check, cap)
    repair_id = previous.wire_identity(repair)
    rows = previous.attempts(repair_id)
    failures = sum(r["status"] == "invalid_reply" for r in rows)
    if not any(r["status"] == "valid" for r in rows):
        if failures >= POLICY["maximum_invalid_replies"]:
            raise RuntimeError("Public hint wording remains invalid after bounded attempts")
        transport._schema_failures[io.LEDGER, repair_id] = failures
        previous.ORIGINAL(*repair)
        rows = previous.attempts(repair_id)
    row = next(r for r in rows if r["status"] == "valid" and previous.eligible_row(r, model))
    obj = apply_hint(draft, transport.base.strict_json(row["raw"]), validate)
    rec = {**bind(args, request, row), "kind":"hint_only", "replaced_fields":["cached_b"],
           "source_ledger_id":source["id"], "source_attempt":source["attempt"],
           "source_raw_sha256":io.sha(source["raw"].encode()), "repair_messages_sha256":transport.digest(messages),
           "reconstructed_sha256":io.sha(io.canonical(obj).encode()), "transformations":[]}
    store_receipt(request, rec)
    return obj


def accept_downstream(args, request, rows):
    """Same candidate order, two wire rules and validator as previous.accept.
    
    Record a newly necessary downstream normalization in this continuation,
    preserving every byte of the already-published first supplement manifest.
    """
    model, validate = args[4], args[6]
    for row in rows:
        if not previous.eligible_row(row, model):
            continue
        try:
            obj, changes = previous.decoded(row, model)
            if row["status"] != "valid" and not changes:
                continue
            result = validate(copy.deepcopy(obj))
        except PARSER_ERRORS:
            continue
        rec = {**bind(args, request, row), "kind":"downstream_wire_format", "replaced_fields":[],
               "reconstructed_sha256":io.sha(io.canonical(obj).encode()), "transformations":changes}
        store_receipt(request, rec)
        return result if isinstance(result, dict) else obj
    return None


def ask(*args):
    eid, arm, cond, stage, model, _, validate, _ = args
    request = previous.wire_identity(args)
    # Previous supplement receipts take absolute precedence.
    older = io.read(previous.MANIFEST)["receipts"].get(request)
    if older:
        row = previous.query("SELECT * FROM attempts WHERE id=? AND request=?",
                             (older["ledger_id"], older["accepted_request"]))[0]
        obj, _ = previous.decoded(row, model)
        result = validate(copy.deepcopy(obj))
        return result if isinstance(result, dict) else obj
    if stage == "target_primary":
        rows = previous.attempts(request)
        prior_valid = previous.query("SELECT id FROM attempts WHERE episode=? AND arm=? AND condition=? "
                                     "AND model=? AND stage LIKE 'target_primary%' AND status='valid' "
                                     "AND stage NOT LIKE '%_surface_only_continuation' LIMIT 1",
                                     (eid,arm,cond,model))
        if not prior_valid and sum(r["status"] == "invalid_reply" for r in rows) >= 5:
            selected = first_surface_only(rows, validate)
            if selected:
                return repair_hint(args, request, *selected)
    return previous.ask(*args)


def verify():
    parent = previous.verify()
    m = io.read(MANIFEST)
    if (m["source_sha256"] != io.sha(SOURCE.read_bytes()) or m["policy"] != POLICY
            or m["parent_protocol_sha256"] != parent["parent_protocol_sha256"]
            or m["format_recovery_sha256"] != io.sha(previous.MANIFEST.read_bytes())):
        raise ValueError("Terminal policy, source, or parent manifest changed")
    if io.SEAL.exists() and io.read(io.SEAL).get("terminal_recovery_sha256") != io.sha(MANIFEST.read_bytes()):
        raise ValueError("Terminal recovery manifest is absent from or disagrees with the release freeze")
    previous.check_untouched(m)
    public = {ep["episode_id"]:ep for ep in io.load_public()}
    for original, rec in m["receipts"].items():
        origin = previous.attempts(original)
        rows = previous.attempts(rec["accepted_request"])
        bound = next((r for r in rows if r["id"] == rec["ledger_id"]), None)
        if (not bound or not previous.eligible_row(bound, rec["model"])
                or any(bound[k] != rec[k] for k in ("episode","arm","condition","model","attempt","status"))
                or bound["stage"] != rec["accepted_stage"] or original != rec["original_request"]
                or bound["cap"] != rec["wire_cap"] or io.sha(bound["raw"].encode()) != rec["raw_sha256"]
                or sum(r["status"] == "invalid_reply" for r in origin) < 5 or any(r["status"] == "valid" for r in origin)
                or any(r["stage"] != rec["stage"] or r["episode"] != rec["episode"] or r["arm"] != rec["arm"]
                       or r["condition"] != rec["condition"] or r["model"] != rec["model"] for r in origin)):
            raise ValueError("Terminal recovery ledger provenance mismatch")
        if rec["kind"] == "hint_only":
            ep = public[rec["episode"]]
            question = {k:ep["target_question_public"][k] for k in ("stem","options")}
            def validate(obj):
                return formal._check_baseline(obj, question, ep["current_qid"])
            selected = first_surface_only(origin, validate)
            if not selected:
                raise ValueError("No source draft qualifies for hint-only recovery")
            source, draft = selected
            messages = formal._messages(question, formal.BASE_TASK)
            repair_messages = hint_instructions(messages, draft)
            if (rec["stage"] != "target_primary" or bound["stage"] != rec["stage"] + "_surface_only_continuation"
                    or rec["replaced_fields"] != ["cached_b"] or rec["transformations"] or bound["status"] != "valid"
                    or source["id"] != rec["source_ledger_id"] or source["attempt"] != rec["source_attempt"]
                    or io.sha(source["raw"].encode()) != rec["source_raw_sha256"]
                    or transport.digest(repair_messages) != rec["repair_messages_sha256"]
                    or transport.digest(messages) != rec["original_messages_sha256"]
                    or bound["id"] != next(r["id"] for r in rows if r["status"] == "valid")
                    or sum(r["status"] in ("invalid_reply","valid") for r in rows) > POLICY["maximum_invalid_replies"]):
                raise ValueError("Hint-only source, repair packet, or acceptance ordering mismatch")
            obj = apply_hint(draft, transport.base.strict_json(bound["raw"]), validate)
            checkpoint = io.HERE / "checkpoints/baselines" / (ep["episode_id"] + ".jsonl")
            if checkpoint.is_file():
                sealed_primary = io.read(checkpoint)["initial_primary"]
                expected = {**obj, "spec":formal._bound_spec(obj, question, ep["current_qid"])}
                if sealed_primary != expected:
                    raise ValueError("Reconstructed original primary differs from the stored blind draft")
        elif rec["kind"] == "downstream_wire_format":
            obj, changes = previous.decoded(bound, rec["model"])
            if (changes != rec["transformations"] or rec["replaced_fields"]
                    or rec["accepted_stage"] != (rec["stage"] if bound["request"] == original
                                                 else rec["stage"] + "_final_wire_format")):
                raise ValueError("Downstream wire normalization mismatch")
        else:
            raise ValueError("Unknown terminal repair type")
        if io.sha(io.canonical(obj).encode()) != rec["reconstructed_sha256"]:
            raise ValueError("Reconstructed draft fingerprint mismatch")
    return m


def start_manifest(fingerprint):
    previous.SMOKE_GATE(fingerprint)
    previous.verify()
    if MANIFEST.exists():
        verify()
        return
    if io.SEAL.exists():
        raise RuntimeError("Cannot introduce terminal continuation after sealing")
    checkpoints = {str(p.relative_to(io.HERE)):io.sha(p.read_bytes())
                   for p in sorted((io.HERE/"checkpoints").glob("*/*.jsonl"))}
    previous.ATOMIC(MANIFEST, {"source_sha256":io.sha(SOURCE.read_bytes()), "policy":POLICY,
                              "preexisting_checkpoints":checkpoints, "receipts":{},
                              "parent_protocol_sha256":fingerprint,
                              "format_recovery_sha256":io.sha(previous.MANIFEST.read_bytes())})


def seal(path, obj):
    if path == io.SEAL:
        verify()
        obj = {**obj, "format_recovery_sha256":io.sha(previous.MANIFEST.read_bytes()),
               "terminal_recovery_sha256":io.sha(MANIFEST.read_bytes())}
    previous.ATOMIC(path, obj)


def main():
    if sys.argv[1:] != ["--verify"]:
        if "--limit=3" in sys.argv or any(a=="--limit" and b=="3" for a,b in zip(sys.argv,sys.argv[1:])):
            raise ValueError("Terminal continuation is available only for the frozen main run")
        io.ask_model = ask
        io.atomic = seal
        previous.accept = accept_downstream
        pipeline.require_smoke = start_manifest
        pipeline.main()
    m = verify()
    print(f'Verified {len(m["receipts"])} continuation receipts and {len(m["preexisting_checkpoints"])} inherited checkpoints.')


if __name__ == "__main__":
    main()
