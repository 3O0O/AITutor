"""Compare V6 and V6_1 at four fixed public prefixes, without advancing students.

Dry-run is the default. Only --live constructs a client. The raw diagnostics
and unblinded Markdown review are private, never part of an audit packet.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import NamedTuple

if not __package__:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "v6_closed_loop"

from v4_multiturn.client import clean_public
from v4_multiturn.rollout import _block
from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import atomic_text, digest, parse_object, read_jsonl, seed_for, snapshot
from v4_multiturn.track_b_runner import load_cutpoints

from .common import ROOT, V4, add_endpoint_args, make_client, output_path, run_lock
from .policies_v6 import decide

RUNS = ROOT / "runs"
TRACK_A = RUNS / "track_a_val32_eduardo/results.jsonl"
TRACK_B = RUNS / "track_b_val32_eduardo/results.jsonl"
MANIFEST = V4 / "data/validation_v42/eedi_val_32.jsonl"
DEFAULT_OUT = RUNS / "sanity_check_4_v61"
POLICY = "V6_1"
# Hash the problem and ordered public utterances only. Eedi's ID suffix is
# a recording cutpoint, not a student index or an absolute tutor turn.
EEDI = {
    "eedi:12378:6": "8d1902aa3d2496e2ccccd663ed8b1d362dd81253a2a81ff446f47cd598616dab",
    "eedi:4265:11": "d1b3ba2c49d0542efc3041a6cd18c3ef8a8ac30584a8251b1822ead8820a9aa2",
    "eedi:8194:7": "8e6c4cc91278a31f2fefb1b46db8eb39908393e47d068b4bec1ebfd8fbe0edef",
}
FAMILY = "eduardo:train:7673"
TURN = 4
EDUARDO = "8253b500a00b5a24986519dd49c495f2ab10c92f8e1817e52668ef0035fbdb57"


class Case(NamedTuple):
    case_id: str
    track: str
    turn: int
    view: OnlineStateView
    original: dict
    seed: int


def public_cases():
    """Recompute seeds from the four public observations and check the frozen view hashes."""
    examples = parse_object((ROOT / "prompt_examples.json").read_text(encoding="utf8"))["V6"]
    if digest(examples) != "4c63e855dc6fca3687e2062a9d632a5caac355a75aa7e3193eccdf3e004875a5":
        raise ValueError("Changed V6 prompt examples")
    cases = []
    for cid, pinned in {**EEDI, FAMILY: EDUARDO}.items():
        source = examples[cid]
        view = OnlineStateView(source["problem"], tuple(map(tuple, source["turns"]))).decision()
        old = source["released"]
        turn = 1 + sum(role == "tutor" for role, _ in view.turns)
        if (digest(view) != pinned or old["turn"] != turn or old["stop"]
                or (cid == FAMILY and turn != TURN)):
            raise ValueError(f"Changed observation or reply for {cid}")
        if cid == FAMILY:
            cases.append(Case(cid, "A", turn, view, old, seed_for(seed_for(0, cid), "decision", turn)))
        else:
            cases.append(Case(cid, "B", turn, view, old, seed_for(0, "track_b", view)))
    return cases


def load_slices():
    """Reconstruct both tracks exactly, using only public observations for V6_1."""
    if not TRACK_A.exists() and not TRACK_B.exists():
        return public_cases()
    views = dict(load_cutpoints(MANIFEST))
    found = {}
    for row in read_jsonl(TRACK_B):
        cid = row["cutpoint_id"]
        if cid not in EEDI:
            continue
        view = views[cid].decision()
        turn = 1 + sum(role == "tutor" for role, _ in view.turns)
        seed = seed_for(0, "track_b", view)
        old = row["decisions"]["V6"]
        if (cid in found or digest(view) != EEDI[cid] or row["observed_sha256"] != EEDI[cid]
                or row["seed"] != seed or old["turn"] != turn):
            raise ValueError(f"Changed Track B cutpoint or seed for {cid}")
        found[cid] = Case(cid, "B", turn, view, old, seed)
    if found.keys() != EEDI.keys():
        raise ValueError("Missing Track B cutpoint")
    with TRACK_A.open(encoding="utf8") as stream:
        row, = (r for r in map(parse_object, stream)
                if r["policy"] == "V6" and r["family_id"] == FAMILY)
    prefix = row["dialogue"][:2 * TURN - 1]
    view = OnlineStateView.from_dialogue(row["problem"], prefix).decision()
    old = row["decisions"][TURN - 1]
    seed = seed_for(seed_for(0, FAMILY), "decision", TURN)
    if (digest(view) != EDUARDO or old["turn"] != TURN or old["stop"]
            or row["dialogue"][len(prefix)] != dict(role="tutor", content=old["text"])
            or [d["text"] for d in row["decisions"][:TURN-1]] != [m["content"] for m in prefix[slice(1, None, 2)]]
            or old["pass1_calls"][0]["seed"] != seed_for(seed, "pass1", 0)):
        raise ValueError(f"Changed Track A prefix, decision or seed for {FAMILY}")
    return [*(found[cid] for cid in EEDI), Case(FAMILY, "A", TURN, view, old, seed)]


def _json(value):
    return _block(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True), "json")


def _trace(d):
    """Keep public messages verbatim. JSONL also retains private client records."""
    if "pass1_calls" not in d:
        return ["Public excerpt. Private assessments omitted.", _json(d)]
    lines = [_block(d["text"] or "(STOP)"), "**Decision**",
             _json({k: v for k, v in d.items() if k not in (
                 "text", "candidates", "pass1_calls", "joint_audit", "repair_audit", "router")})]

    def calls(name, records):
        for i, call in enumerate(records, 1):
            lines.extend([f"**{name} · {call.get('task', 'call')} {i}**",
                          _block(call["public_text"]),
                          _json({k: v for k, v in call.items() if k not in (
                              "public_text", "raw_text", "reasoning_text")})])

    calls("State", d["pass1_calls"])
    for name, offer in sorted(d["candidates"].items()):
        lines.extend([f"#### {name}", _json({k: v for k, v in offer.items() if k != "attempts"})])
        for i, attempt in enumerate(offer["attempts"], 1):
            calls(f"Draft {i}", [attempt["draft"]])
            gate = attempt["gate"]
            lines.extend(["**Release review**", _block(gate["reason"])])
            calls("Gate", gate.get("calls", []))
    for name in ("joint_audit", "repair_audit", "router"):
        if name in d:
            data = d[name]
            lines.extend([f"#### {name}", _json({k: v for k, v in data.items() if k != "calls"})])
            calls(name, data["calls"])
    return lines


def comparison(rows):
    lines = ["# Four private prefix comparisons",
             "Each decision uses the same observed dialogue and seed. No student follow-up is sampled."]
    for row in rows:
        lines.extend([f"## {row['case_id']} · Track {row['track']} · T{row['turn']}",
                      _block(row["problem"])])
        for i, msg in enumerate(row["dialogue"]):
            lines.extend([f"**{i} · {msg['role']}**", _block(msg["content"])])
        for policy in ("V6", POLICY):
            lines.extend([f"### {policy} · {row[policy]['action']}", _block(row[policy]["text"] or "(STOP)")])
        for policy in ("V6", POLICY):
            lines.extend([f"### {policy} trace", *_trace(row[policy])])
    return "\n\n".join(lines) + "\n"


def _record(case, decision):
    if (not isinstance(decision, dict) or decision.get("turn") != case.turn
            or type(decision.get("stop")) is not bool or not clean_public(decision.get("text"))
            or decision["stop"] != (decision.get("action") == "STOP")
            or decision["stop"] != (decision["text"] == "")):
        raise ValueError(f"Invalid V6_1 decision for {case.case_id}")
    return dict(case_id=case.case_id, track=case.track, turn=case.turn, seed=case.seed,
                student_index=len(case.view.turns)-1, **case.view.observed(),
                V6=case.original, V6_1=decision)


def _evaluate(client, case, router_thinking):
    # Recorded human teachers have no policy or support tier. Only the earlier
    # public actions of the Track A trajectory supply these two metadata fields.
    history = {}
    if case.track == "A":
        history = dict(previous=case.original["previous_action"], last_help_tier=case.original["last_help_tier"])
    decision = decide(client, case.view, case.seed, turn=case.turn, policy=POLICY,
                      router_thinking=router_thinking, **history)
    return _record(case, decision)


def run(client, out=DEFAULT_OUT, *, workers=24, router_thinking=True):
    if workers < 1:
        raise ValueError("workers must be positive")
    out = output_path(out)
    cases = {case.case_id: case for case in load_slices()}
    config = dict(track="sanity", policy=POLICY, seed=0, inputs=digest(list(cases.values())),
                  endpoints=client.public_config(), router_thinking=router_thinking)
    path = out / "diagnostics.jsonl"
    with run_lock(out, config):
        done = {}
        for row in read_jsonl(path) if path.exists() else ():
            cid = row.get("case_id")
            if cid not in cases or cid in done or row != _record(cases[cid], row.get(POLICY)):
                raise ValueError("Changed or duplicate sanity checkpoint")
            done[cid] = row
        if list(done) != [k for k in cases if k in done]:
            raise ValueError("Changed sanity checkpoint order")
        failure = None
        with ThreadPoolExecutor(max_workers=min(workers, len(cases))) as pool:
            jobs = {pool.submit(_evaluate, client, case, router_thinking): cid
                    for cid, case in cases.items() if cid not in done}
            for job in as_completed(jobs):
                try:
                    done[jobs[job]] = job.result()
                except Exception as exc:
                    # Keep all successful siblings when one request is interrupted.
                    if failure is None:
                        failure = exc
                    continue
                snapshot(path, (done[k] for k in cases if k in done))
        if failure is not None:
            raise failure
        rows = [done[k] for k in cases]
        atomic_text(out / "comparison.md", comparison(rows))
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Show the locked inputs only (default)")
    mode.add_argument("--live", action="store_true", help="Run all four decisions after prompt review")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--router-thinking", action=argparse.BooleanOptionalAction, default=True)
    add_endpoint_args(parser)
    args = parser.parse_args(argv)
    if not args.live:
        for case in load_slices():
            print(case.case_id, case.track, f"T{case.turn}", "seed", case.seed, digest(case.view))
            print(_json(case.view.observed()))
        return
    out = output_path(args.out)
    rows = run(make_client(args, out), out, workers=args.workers, router_thinking=args.router_thinking)
    print(len(rows), "private comparisons in", out)


if __name__ == "__main__":
    main()
