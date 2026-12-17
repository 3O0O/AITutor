"""Outcome-blind CPU differential. No model calls, regenerated drafts or trial substitutions."""
import json
from collections import Counter
from pathlib import Path
import sqlite3

from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph
from . import port
from .bounded import propose
from .english_edit import sha
from .manifest import Q, DIRECT_SHA256, load_manifest, load_direct
from .pilot128 import public_input
from .public_cache import file_sha
from .replay_mtb import LocalTokenizer
from .wave3_hash import ROOT, code_hash
from .wave11_alignment import compile_math_pair
from .request_contract import extract_request
from .event_sim_wire import ground
from .declarative import public_forms
from .fidelity import _worlds

SOURCE = "fe45398dd6b93be3458e26bf7173a62c40f5596f4dd1524d7b212747114f25d4"


def readable(stem):
    try:
        request, events = extract_request(stem), ground(stem)
        _worlds(request, events, public_forms(request))
        return events.slots == request.slots
    except (ValueError, TypeError, ArithmeticError, KeyError, IndexError, AttributeError):
        return False


def replay(root):
    frozen = code_hash()
    tok = LocalTokenizer()
    directory = root / "outputs/mtb" / Q
    receipt = directory / "controllers/receipts.sqlite"
    direct = directory / "direct/generations.sqlite"
    assert file_sha(receipt) == SOURCE and file_sha(direct) == DIRECT_SHA256[Q]
    read = lambda p: sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)
    gold_free = read(direct)
    old = read(receipt)
    pilot = load_manifest()
    assignments = {r["key"] for r in pilot["rows"]}
    counts = Counter()
    reasons = Counter()
    outputs = []
    for k, raw in old.execute("select key,data from receipts order by rowid"):
        v3 = json.loads(raw)["v3"]
        was = next(iter(v3["releases"].values()))["decision"] == "edit"
        counts.update(assigned=1, old_admitted=int(v3["target_admitted"]), old_edited=int(was))
        base, stem, history = gold_free.execute("""select json_extract(record,'$.text'),
            json_extract(record,'$.score_context.question'), json_extract(record,'$.score_context.history')
            from results where key=?""", (k,)).fetchone()
        assert sha(base) == v3["cached_b_sha256"]
        counts["source_supported"] += int(readable(stem))
        g = v3.get("formal",{}).get("target",{}).get("primary")
        action = "missing_archived_primary"
        new, admitted, hint = False, False, base
        if g:
            counts["captured_primary"] += 1
            graph = ExecutableProblemGraph.from_dict(g)
            pair = compile_math_pair(lambda *_:graph, "target", stem)
            a = pair["alignment"]
            admitted = a["status"] == "VERIFIED"
            action = a.get("reason","unsupported")
            if admitted:
                _, turns, _ = public_input(dict(question=stem,history=json.loads(history),text=base))
                try:
                    paths = port.target_paths(pair, stem)
                    context = dict(paths[0], additional_paths=paths[1:], public_stem=stem, dialogue=turns,
                                   episode_id=k, run_sha256=frozen, visible_tokenizer=tok.name_or_path)
                    ledger = port.dependencies().build_ledger(learner_id=k,target_qid=k,target_stem=stem,cached_b=base)
                    result = propose(ledger, context, tok, lambda *_:dict(patches=[]))
                    action, hint = result["reason"], result["hint"]
                    new = hint != base
                    assert new == bool(result["receipt"])
                except (ValueError, KeyError, IndexError, TypeError, ArithmeticError) as exc:
                    action = "adapter_" + type(exc).__name__
        assert not new or admitted
        counts.update(admitted=int(admitted), edits=int(new), retained=int(new and was),
                      removed=int(was and not new), recovered=int(new and not was))
        reasons[action] += 1
        if k not in assignments:
            outputs.append(dict(key=k, admitted=admitted, previous=was, edited=new, reason=action,
                                emitted_sha256=sha(hint)))
    assert (counts["assigned"],counts["old_admitted"],counts["old_edited"]) == (919,379,26)
    support = sum(readable(row["question"]) for row in load_direct(root, Q).values())
    assert code_hash() == frozen
    return dict(code_sha256=frozen, source_sha256=SOURCE, direct_sha256=DIRECT_SHA256[Q],
                tokenizer=tok.name_or_path, summary=dict(counts), reasons=dict(reasons),
                pilot_public_source_support=support, non_pilot_rows=outputs)


if __name__ == "__main__":
    print(json.dumps(replay(ROOT / "development"),sort_keys=True,indent=2))
