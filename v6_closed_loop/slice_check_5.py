"""Five locked, single-decision replays. Default and --dry-run only read prefixes.

Only --live constructs a loopback client. Diagnostics and comparisons are private.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import NamedTuple

if not __package__:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "v6_closed_loop"

from v4_multiturn.rollout import _block
from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import atomic_text, digest, parse_object, read_jsonl, seed_for, snapshot

from .common import ROOT, VALIDATION, add_endpoint_args, make_client, output_path, run_lock
from .legacy.policies_v6 import decide

HISTORY = VALIDATION / "val32_eduardo27b/results.jsonl"
# One-based decision turn, then digest of (problem, exact observed role/text tuples).
LOCKED = {
    "eduardo:train:3667": (3, "2959f016c3749f518817b6e9aea3c6c0f6eaae7c7104d14d976073e700d83ce5"),
    "eduardo:train:6146": (3, "fda0050c009782e3a08e20f9aa722985ef9e0c7bd9113aea95da69224f8ff839"),
    "eduardo:train:2059": (2, "84beba5341444bb7b25590a667023e1d3ee12ac03e75ed999b3b96735f78f57c"),
    "eduardo:train:8171": (7, "c172765cf7c9439a221c7a316f7f47e9e8518e9fc4d46d487a49366b1d8d246d"),
    "eduardo:train:6707": (4, "91d47ab9a775b70e0d0421d435534539140005d61b02ac50d51268fd90e84335"),
}


class Slice(NamedTuple):
    family_id: str
    turn: int
    view: OnlineStateView
    original: dict


def public_slices():
    """Replay the five pinned observations with compact historical reply metadata."""
    examples = parse_object((ROOT / "prompt_examples.json").read_text(encoding="utf8"))["B5"]
    if digest(examples) != "6b7a32c794fb70dbd96052e87047e01bd7734e6ac07ac55b359d286201a6d592":
        raise ValueError("Changed B5 prompt examples")
    items = []
    for fid, (turn, pinned) in LOCKED.items():
        source = examples[fid]
        view = OnlineStateView(source["problem"], tuple(map(tuple, source["turns"]))).decision()
        old = source["released"]
        if (digest(view) != pinned or len(view.turns) != 2 * turn - 1
                or old["turn"] != turn or old["stop"] != (fid.endswith(":6707"))
                or old["stop"] != (old["action"] == "STOP") or old["stop"] != (old["text"] == "")):
            raise ValueError(f"Changed B5 prefix or reply for {fid}")
        items.append(Slice(fid, turn, view, old))
    return items


def load_slices(history=HISTORY):
    if history == HISTORY and not HISTORY.exists():
        return public_slices()
    found = {}
    with Path(history).open(encoding="utf8") as stream:
        for line in stream:
            row = parse_object(line)
            fid = row["family_id"]
            if row["policy"] != "B5" or fid not in LOCKED:
                continue
            turn, pinned = LOCKED[fid]
            prefix = row["dialogue"][:2 * turn - 1]
            view = OnlineStateView.from_dialogue(row["problem"], prefix).decision()
            decision = row["decisions"][turn - 1]
            if (fid in found or digest(view) != pinned or decision["turn"] != turn
                    or any(r != ("student" if i % 2 == 0 else "tutor")
                           for i, (r, _) in enumerate(view.turns))
                    or [d["text"] for d in row["decisions"][:turn-1]]
                    != [s for r, s in view.turns if r == "tutor"]):
                raise ValueError(f"Prefix or decision alignment changed for {fid}")
            if fid.endswith(":6707"):
                if (decision["action"] != "STOP" or not decision["stop"] or decision["text"]
                        or len(row["decisions"]) != turn or row["dialogue"] != prefix):
                    raise ValueError("Expected terminal B5 STOP")
            elif row["dialogue"][len(prefix)] != dict(role="tutor", content=decision["text"]):
                raise ValueError("Expected next B5 tutor message")
            found[fid] = Slice(fid, turn, view, decision)
    if found.keys() != LOCKED.keys():
        raise ValueError(f"Missing B5 prefixes: {LOCKED.keys() - found.keys()}")
    return [found[fid] for fid in LOCKED]


def _details(decision):
    """Pair public text and exact assessment strings, including failed attempts."""
    if "pass1" not in decision:
        return {"Final action": decision["action"], "Released reply": decision["text"] or "(STOP)",
                "Historical trace": "Public excerpt. Private assessments omitted."}
    details = {"Final action": decision["action"], "Released reply": decision["text"] or "(STOP)",
               "Decision reason": decision["reason"], "State": decision["pass1"]}
    if "selected_candidate" in decision:
        details["Selected candidate"] = decision["selected_candidate"]
        details["Repair injected"] = decision["v6_repair_injected"]
        if decision.get("v6_repair_reason"):
            details["Repair trigger"] = decision["v6_repair_reason"]
    if "guidance_state" in decision:
        details["Guidance after checks"] = decision["guidance_state"]
    for i, call in enumerate(decision["pass1_calls"], 1):
        details[f"State / verification call {i}"] = call["public_text"]
        if "verification" in call:
            details["Independent verification with arithmetic"] = call["verification"]
        if "validation_error" in call:
            details[f"Validation {i}"] = call["validation_error"]
    for action in ("HOLD", "D1", "D2", "D3", "Native", "Repair"):
        if action not in decision["candidates"]:
            continue
        offer = decision["candidates"][action]
        for i, attempt in enumerate(offer["attempts"], 1):
            details[f"{action} draft {i}"] = attempt["draft"]["public_text"]
            gate = attempt["gate"]
            details[f"{action} gate {i}"] = ("Pass" if gate["passed"] else "Reject") + "\n" + gate["reason"]
        details[f"{action} candidate"] = offer["text"]
        details[f"{action} audit"] = decision["pass2"].get(action, "No valid audit")
    for key in ("joint_audit", "repair_audit", "router"):
        if key in decision:
            details[key] = {k: v for k, v in decision[key].items() if k != "calls"}
            for i, call in enumerate(decision[key]["calls"], 1):
                details[f"{key} call {i}"] = call["public_text"]
                details[f"{key} budget {i}"] = {k: call.get(k) for k in (
                    "budget", "truncated", "validation_error", "enable_thinking")}
    return details


def _cell(value):
    if value is None:
        return "<td>—</td>"
    if not isinstance(value, str):
        # storage.snapshot sorts keys. Keep reports identical on fresh and resumed runs.
        value = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
    # Blank lines terminate a Markdown HTML block, even inside <pre>.
    printable = html.escape(value, quote=False).replace("\n", "&#10;")
    return '<td><pre style="white-space:pre-wrap;overflow-wrap:anywhere">' + printable + "</pre></td>"


def comparison(rows):
    lines = ["# Private five-slice review", "Each comparison starts from the same observed dialogue."]
    for i, row in enumerate(rows, 1):
        lines += [f"## {i} · {row['family_id']} · tutor turn {row['turn']}", _block(row["problem"])]
        for j, msg in enumerate(row["dialogue"]):
            lines.extend([f"**{j} · {msg['role']}**", _block(msg["content"])])
        old, new = (_details(row[k]) for k in ("B5", "V6"))
        table = ['<table style="table-layout:fixed;width:100%">',
                 "<tr><th>Field</th><th>Original B5</th><th>V6</th></tr>"]
        for key in dict.fromkeys((*old, *new)):
            table.append("<tr><th>" + html.escape(key) + "</th>" +
                         _cell(old.get(key)) + _cell(new.get(key)) + "</tr>")
        lines.append("\n".join(table + ["</table>"]))
        # A plain Markdown copy works even in viewers which disable HTML tables.
        for k in ("B5", "V6"):
            d = row[k]
            lines.extend([f"### {k} · {d['action']}", _block(d["text"] or "(STOP)")])
    return "\n\n".join(lines) + "\n"


def run(client, out, *, router_thinking=True, workers=1):
    if workers < 1:
        raise ValueError("workers must be positive")
    slices = load_slices()
    out = output_path(out)
    path = out / "diagnostics.jsonl"
    config = dict(track="slice", policy="V6", seed=0, inputs=digest(slices),
                  endpoints=client.public_config(), router_thinking=router_thinking)
    with run_lock(out, config):
        expected = {}
        for fid, turn, view, original in slices:
            seed = seed_for(seed_for(0, fid), "decision", turn)
            expected[fid] = dict(family_id=fid, turn=turn, decision_index=turn-1,
                                 student_index=len(view.turns)-1, seed=seed, **view.observed(), B5=original)
        # A checkpoint can contain any subset of the locked slices, in locked order.
        done = {}
        for row in read_jsonl(path) if path.exists() else []:
            fid = row.get("family_id")
            if (fid not in expected or fid in done or not isinstance(row.get("V6"), dict)
                    or row["V6"].get("turn") != expected[fid]["turn"]
                    or row != dict(expected[fid], V6=row["V6"])):
                raise ValueError("Slice checkpoint changed")
            done[fid] = row
        if list(done) != [fid for fid in expected if fid in done]:
            raise ValueError("Slice checkpoint order changed")

        # Only the coordinator writes snapshots. Preserve successful siblings even
        # if one future fails, then propagate the failure without publishing a report.
        failure = None
        with ThreadPoolExecutor(max_workers=min(workers, len(slices))) as pool:
            pending = {
                pool.submit(decide, client, view, expected[fid]["seed"], turn=turn,
                            router_thinking=router_thinking, previous=original["previous_action"],
                            last_help_tier=original["last_help_tier"]): fid
                for fid, turn, view, original in slices if fid not in done
            }
            for future in as_completed(pending):
                fid = pending[future]
                try:
                    decision = future.result()
                except Exception as exc:
                    if failure is None:
                        failure = exc
                    continue
                done[fid] = dict(expected[fid], V6=decision)
                snapshot(path, [done[k] for k in expected if k in done])
        if failure is not None:
            raise failure
        rows = [done[fid] for fid in expected]
        # Rebuild from committed rows even when a previous run stopped between
        # committing the final diagnostic and publishing the comparison.
        atomic_text(out / "comparison.md", comparison(rows))
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Inspect locked prefixes only (default)")
    mode.add_argument("--live", action="store_true", help="Run after prompt review")
    parser.add_argument("--out", type=Path, default=ROOT / "runs/slice_check_5")
    parser.add_argument("--workers", type=int, default=16,
                        help="Shared HTTP slots and upper bound on concurrent slices (default 16)")
    parser.add_argument("--router-thinking", action=argparse.BooleanOptionalAction, default=True)
    add_endpoint_args(parser)
    args = parser.parse_args(argv)
    if not args.live:
        for fid, turn, view, original in load_slices():
            print(fid, f"T{turn} decisions[{turn-1}] dialogue[{len(view.turns)-1}] → {original['action']}")
            print(view.turns[-1][1])
        return
    out = output_path(args.out)
    rows = run(make_client(args, out), out, router_thinking=args.router_thinking, workers=args.workers)
    print(len(rows), "comparisons in", out)


if __name__ == "__main__":
    main()
