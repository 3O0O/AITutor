"""CPU receipt replay of the exact archived 919-prefix changes and four controls.

The adapter receives either both captured public compilations or the captured
primary alone. No generation, reference answers or remote access. The CLI uses a digest-pinned local copy
of the deployed tokenizer. Unit tests can inject a small offline stand-in.
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
import gzip
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, ExecutableProblemGraph
from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
from audit.v3_vceg.v3.gate1_v3 import rewrite_gen_v3 as native

from . import port
from .english_edit import digest, ledger_for, sha


ROOT = Path(__file__).resolve().parent
CONTROLS = {45, 352, 833, 865}


class LocalTokenizer:
    """Read-only Hugging Face fast tokenizer. No model weights or hub access."""
    name_or_path = "sha256:c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539"

    def __init__(self, path=None):
        audit = ROOT.parents[3]
        path = path or audit / "mathtutorbench/data/pilot-model/tokenizer.json"
        data = path.read_bytes()
        if "sha256:" + hashlib.sha256(data).hexdigest() != self.name_or_path:
            raise ValueError("changed tokenizer")
        # The local v3 environment does not ship tokenizers. Use only the
        # installed tokenizer backend in this workspace during CLI replay.
        saved = sys.path[:]
        try:
            if importlib.util.find_spec("tokenizers") is None:
                sys.path.append(str(audit / "longtutor/.venv/lib/python3.12/site-packages"))
            from tokenizers import Tokenizer
        finally:
            sys.path[:] = saved
        self.tokenizer = Tokenizer.from_str(data.decode())

    def encode(self, text, **kwargs):
        return self.tokenizer.encode(text, **kwargs).ids

    def decode(self, ids, **kwargs):
        return self.tokenizer.decode(ids, **kwargs)


class StubTokenizer:
    """For portable tests only. Every whitespace-delimited word is one token."""

    name_or_path = "unit-test-word-count"

    @staticmethod
    def encode(text, **kwargs):
        return text.split()

    @staticmethod
    def decode(ids, **kwargs):
        return " ".join(ids)


def fixtures():
    with gzip.open(ROOT / "fixtures/mtb_edits.json.gz") as f:
        captured = {int(k): v for k, v in json.load(f).items()}
    rows = json.loads((ROOT.parent / "phase1_mtb_919_utility_and_ops_report.json").read_bytes())["rows"]
    changes = {r["rowids"]["receipt"] for r in rows if r["changed"]["vceg"]}
    assert len(rows) == 919 and len(changes) == 26 and changes == captured.keys() - CONTROLS
    for r in rows:
        rowid = r["rowids"]["receipt"]
        if rowid not in captured:
            continue
        case = captured[rowid]
        assert case["key"] == r["key"]
        v3 = case["v3"]
        release, = v3["releases"].values()
        assert sha(case["baseline"]) == r["text_sha256"]["direct"] == v3["cached_b_sha256"]
        assert sha(release["hint"]) == r["text_sha256"]["vceg"] == release["hint_sha256"]
        assert (release["decision"] == "edit") == (rowid in changes)
    original = json.loads((ROOT.parent / "wave17_mtb_production_audit_527.json").read_bytes())
    first = {v["key"]: v for i, v in captured.items() if i <= 527 and i in changes}
    assert len(first) == len(original["edits"]) == 17
    for e in original["edits"]:
        r = first[e["key"]]
        assert r["baseline"] == e["before"] and r["stem"] == e["public_problem"]
        assert r["v3"]["candidate_receipt"]["hint"] == e["after"]
        assert r["v3"]["candidate_receipt"]["edit_receipt"]["receipt_sha256"] == e["receipt_sha256"]
    return captured


def inputs(r):
    paths = port.target_paths(r["v3"]["formal"]["target"], r["stem"])
    context = dict(paths[0], public_stem=r["stem"], additional_paths=paths[1:], dialogue=r["history"])
    ledger = port.dependencies().build_ledger(learner_id=r["key"], target_qid=r["key"],
                                             target_stem=r["stem"], cached_b=r["baseline"])
    return context, ledger


def replay_archived(r):
    """Verify Wave 17's actual intermediate bytes and receipts, with its original history policy."""
    context, ledger = inputs(r)
    v3 = r["v3"]
    candidate = v3["candidate_receipt"]
    proof = candidate["edit_receipt"]
    base, final = r["baseline"], candidate["hint"]
    assert proof["receipt_sha256"] == digest({k: v for k, v in proof.items() if k != "receipt_sha256"})
    assert proof["cached_b_sha256"] == sha(base) and proof["candidate_sha256"] == sha(final)
    assert final == next(iter(v3["releases"].values()))["hint"]
    for stage in proof["stages"]:
        after = stage["after"]
        work, args, _ = native._selected_work(after, context)
        assert work.status == "MEANINGFUL_WORK_PRESERVED"
        projected = native.project_work(work, cached_b=base, candidate=after,
                                        operation_id="target_only_rewrite", **args)
        assert native.verify_edit_receipt(base, after, stage["script"], ledger_for(ledger, base),
                                          projected, stage["receipt"])
        base = after
    assert len(proof["stages"]) == 2 and base == final
    links = tuple(native.ClaimLink(u.char_start, u.char_start+len(u.text.rstrip()), "target")
                  for u in native.segment_baseline(final))
    audit = native.audit_whole_text(final, ledger, claim_links=links, work_context=context)
    assert audit == candidate["whole_text_audit"] and audit["passed"] and not audit["findings"]
    assert native.audit_baseline_math(final).to_dict() == candidate["math_audit"]
    prior = [t["text"] for t in r["history"] if t["role"] == "teacher"]
    for path, saved in zip((context, *context["additional_paths"]), v3["cumulative_work"], strict=True):
        work = check_work_left(SolutionGraph.from_dict(path["solution_graph"]), path["public_facts"],
                               prior, final, protected_answers=path["protected_answers"],
                               coverage_complete=path["coverage_complete"], public_stem=r["stem"])
        assert work.status == "MEANINGFUL_WORK_PRESERVED" and work.to_dict() == saved
    return True


def replay_editor(r, *, base=None, tokenizer=None, **kwargs):
    """An editor-only differential replay. Keep the formal proposal fixed."""
    ep = port.episode(r["key"], r["key"], r["key"], r["stem"])
    engine = SimpleNamespace(tokenizer=tokenizer or StubTokenizer(), model_id="captured")
    with patch.object(port.dependencies(), "compile_math_pair", return_value=r["v3"]["formal"]["target"]):
        return port.current_release(engine, ep, r["baseline"] if base is None else base, r["history"], **kwargs)


def replay_integrated(r, tokenizer):
    """Replay the original declarative proposal through the new source/event checks."""
    ep = port.episode(r["key"], r["key"], r["key"], r["stem"])
    engine = SimpleNamespace(tokenizer=tokenizer, model_id="captured")
    g = ExecutableProblemGraph.from_dict(r["v3"]["formal"]["target"]["primary"])

    def captured(key, model, system, payload):
        # A captured proposal cannot improve on retry. Keep retries deterministic.
        assert key.startswith("target/primary")
        return g
    with patch.object(port.LocalTransport, "ask", side_effect=captured):
        return port.current_release(engine, ep, r["baseline"], r["history"])


def _record(result, case):
    candidate = result.get("candidate_receipt", {})
    release, = result["releases"].values()
    old, = case["v3"]["releases"].values()
    if release["decision"] == "edit":
        assert result["work_pass"] and result["epistemic_pass"]
        assert release["hint"] == candidate["hint"]
        assert release["hint_sha256"] == candidate["edit_receipt"]["candidate_sha256"]
        assert all(r["status"] == "MEANINGFUL_WORK_PRESERVED" for r in result["cumulative_work"])
    else:
        assert release["hint"].encode() == case["baseline"].encode()
    orders = [(r["order"], r.get("reason", "passed")) for r in candidate.get("attempts", ())]
    return dict(admitted=result["target_admitted"], same=old["hint"] == release["hint"],
                decision=release["decision"], reason=release["reason"], orders=orders,
                output_sha256=release["hint_sha256"])


def replay(tokenizer):
    for rowid, case in fixtures().items():
        if rowid not in CONTROLS:
            assert replay_archived(case)
        editor = _record(replay_editor(case, tokenizer=tokenizer), case)
        fresh = _record(replay_integrated(case, tokenizer), case)
        yield dict(rowid=rowid, key=case["key"], archived_chain_pass=True if rowid not in CONTROLS else None,
                   editor=editor, integrated=fresh)


if __name__ == "__main__":
    from .wave3_hash import code_hash
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--tokenizer", type=Path)
    tokenizer = LocalTokenizer(parser.parse_args().tokenizer)
    fingerprint = code_hash()
    rows = list(replay(tokenizer))
    assert code_hash() == fingerprint, "source changed during replay"
    print(json.dumps(dict(code_sha256=fingerprint, tokenizer=tokenizer.name_or_path,
                          fixture_sha256=hashlib.sha256((ROOT / "fixtures/mtb_edits.json.gz").read_bytes()).hexdigest(),
                          rows=rows), indent=2, sort_keys=True))
