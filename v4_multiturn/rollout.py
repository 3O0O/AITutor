"""Track A paired rollouts. Run from the package or directly as a script."""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Optional

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = Path(__file__).resolve().parent.name

from . import prompts
from .analyzer import require_frozen
from .client import Client, add_client_args, clean_public, endpoints_from_args
from .grading import extract_answer, math_grade, validate_gold
from .controller import Controller, FROZEN
from .policies import DEFAULT_POLICIES, POLICIES, decide, policy_ids
from .state import OnlineStateView, nonempty
from .storage import (atomic_text, check_output, digest, encode, parse_object, read_jsonl,
                      run_lock, seed_for, snapshot)

MAX_STUDENT = 10  # D.2 starts the conversation. The opening consumes one slot.
MAX_TUTOR = 11
PROTOCOLS = ("eduardo_hidden", "final_only")


@dataclass(frozen=True)
class Family:
    family_id: str
    problem: str
    target: str
    target_gold: str
    gold: Optional[str]


def _field(sources: list[dict], *names: str, optional: bool = False) -> Optional[str]:
    for src in sources:
        for name in names:
            value = src.get(name)
            if nonempty(value) or type(value) in (int, float):
                return str(value)
    if not optional:
        raise ValueError(f"Missing {names[0]}")


def family(row: dict) -> Family:
    if row.get("sealed") or row.get("sealed_for_full_scale"):
        raise ValueError("Sealed family")
    public = row.get("online_input", row.get("online_context", row))
    if isinstance(public, str):
        public = {"problem": public}
    offline = [row[k] for k in ("offline_eval", "offline", "evaluation", "offline_only",
                                "private", "grading") if isinstance(row.get(k), dict)] + [row]
    transfer = [d["transfer"] for d in offline if isinstance(d.get("transfer"), dict)]
    fid = _field([row, public], "family_id", "problem_id", "id", "pair_id")
    if "family_id" in public and str(public["family_id"]) != fid:
        raise ValueError("Mismatched family in the public projection")
    problem = _field([public], "problem", "problem_text", "source_problem", "question", "x_src")
    if "problem" in row and row["problem"] != problem:
        raise ValueError("Mismatched public and evaluation problems")
    target = (_field(offline, "transfer_problem", "target_problem", "transfer_problem_text",
                     "x_tgt", optional=True) or _field(transfer, "problem", "problem_text", "question"))
    target_gold = (_field(offline, "transfer_answer", "transfer_gold_answer", "transfer_answer_int",
                          "target_answer", "transfer_gold", optional=True)
                   or _field(transfer, "answer", "gold_answer", "answer_int"))
    validate_gold(target_gold)
    gold = _field(offline, "gold_answer", "answer", "answer_int", "source_answer", optional=True)
    if problem.strip() == target.strip():
        raise ValueError(f"Identical source and transfer problem for {fid}")
    return Family(fid, problem, target, target_gold, gold)


def load_manifest(path: Path) -> list[Family]:
    families = list(map(family, read_jsonl(path)))
    if not families or len({f.family_id for f in families}) != len(families):
        raise ValueError("Empty manifest or duplicate family ID")
    return families


def _student(client: Client, view: OnlineStateView, seed: int, index: int) -> dict:
    reply = None
    for attempt in range(3):
        use_seed = seed_for(seed, "student", index) if attempt == 0 else seed_for(seed, "student", index, "retry", attempt)
        reply = client.call("student", prompts.student(view), seed=use_seed,
                            max_tokens=2048, temperature=.6, task="turn0" if not index else "student")
        if not (reply.get("error") or reply["truncated"] or reply["eoc_triggered"]
                or not nonempty(reply["public_text"]) or not clean_public(reply["public_text"])):
            return reply
    raise ValueError(f"Invalid student generation at {index}: {reply.get('request')}")


def measure(client: Client, pool: ThreadPoolExecutor, seed: int, k: int, protocol: str,
            target: str, gold: str, view: Optional[OnlineStateView] = None) -> dict:
    messages = prompts.transfer(protocol, target, view)

    def draw(i: int) -> dict:
        reply = client.call("student", messages, seed=seed_for(seed, protocol, i),
                            max_tokens=3072, temperature=.6, task=protocol)
        failed = reply.get("error") or ("unexpected_eoc" if reply["eoc_triggered"] else None)
        text = reply["public_text"]
        pred = None if failed else extract_answer(text)
        correct = pred is not None and math_grade(text, gold)
        return dict(index=i, call=reply, answer=pred, correct=correct,
                    status=failed or ("unparsed" if pred is None else "graded"))

    draws = list(pool.map(draw, range(k)))
    hits = sum(d["correct"] for d in draws)
    return dict(hits=hits, k=k, accuracy=hits/k, draws=draws)


def dialogue(client: Client, problem: str, opening: dict, policy: str, seed: int,
             checkpoint: Path, router_thinking: bool,
             controller: Optional[Controller] = None) -> tuple[OnlineStateView, dict]:
    """No transfer item or answer key is in scope during a conversation."""
    if checkpoint.exists():
        trace = parse_object(checkpoint.read_text(encoding="utf-8"))
        if trace["opening"] != digest(opening) or trace["policy"] != policy:
            raise ValueError("Incompatible partial trajectory")
        view = OnlineStateView.from_dialogue(problem, trace["dialogue"])
    else:
        view = OnlineStateView(problem).add("student", opening["public_text"])
        trace = dict(opening=digest(opening), dialogue=view.dialogue, policy=policy,
                     decisions=[], student_calls=[opening], termination=None)
    decisions = trace["decisions"]
    last_help_tier = next((d["action"] for d in reversed(decisions)
                           if d["action"] in ("D1", "D2", "D3", "Native")), None)
    while trace["termination"] is None:
        turn = len(decisions)+1
        previous = decisions[-1]["action"] if decisions else None
        choice = decide(client, view, policy, seed_for(seed, "decision", turn), turn, previous,
                        router_thinking=router_thinking, last_help_tier=last_help_tier,
                        controller=controller)
        decisions.append(choice)
        if choice["action"] in ("D1", "D2", "D3", "Native"):
            last_help_tier = choice["action"]
        if choice["text"]:
            view = view.add("tutor", choice["text"])
        if choice["stop"]:
            trace["termination"] = choice["reason"]
        elif len(trace["student_calls"]) >= MAX_STUDENT or turn >= MAX_TUTOR:
            trace["termination"] = "turn_cap"
        else:
            response = _student(client, view, seed, len(trace["student_calls"]))
            trace["student_calls"].append(response)
            view = view.add("student", response["public_text"])
        trace["dialogue"] = view.dialogue
        atomic_text(checkpoint, encode(trace))
    return view, trace


def _saved(path: Path, keys: tuple, allowed: set) -> dict:
    rows = read_jsonl(path) if path.exists() else []
    index = {tuple(r[k] for k in keys): r for r in rows}
    if len(index) != len(rows) or not index.keys() <= allowed:
        raise ValueError(f"Duplicate or unexpected checkpoint in {path}")
    return index


def run(manifest: Path, out: Path, client: Client, *, policies=DEFAULT_POLICIES, seed: int = 0,
        transfer_draws: int = 4, family_workers: int = 2, workers: int = 8,
        dump_transcripts: bool = False, router_thinking: bool = True,
        controller_path: Optional[Path] = None) -> list[dict]:
    out = check_output(out)
    rows = load_manifest(manifest)
    policies = policy_ids(policies if isinstance(policies, str) else ",".join(policies))
    if min(family_workers, workers, transfer_draws) < 1:
        raise ValueError("Worker and draw counts must be positive")
    if set(policies) - {"B0"}:
        require_frozen(client)
    if set(policies).intersection(FROZEN) and controller_path is None:
        raise ValueError("Frozen policies require controller_path")
    controller = Controller.load(controller_path) if controller_path is not None else None
    config = dict(track="A", controller=controller.fingerprint if controller else None,
                  seed=seed, k=transfer_draws, router_thinking=router_thinking,
                  endpoints=client.public_config(), inputs=digest([vars(r) for r in rows]))
    # Subsets may be extended later without redrawing a family's opening or prior.
    with run_lock(out, config):
        init_path, path = out/"turn0_cache.jsonl", out/"results.jsonl"
        ids = [(r.family_id,) for r in rows]
        order = [(f, p) for f, in ids for p in POLICIES]
        starts = _saved(init_path, ("family_id",), set(ids))
        results = _saved(path, ("family_id", "policy"), set(order))
        # Completed trajectories are immutable. Encode a large trace only once.
        encoded = {key: encode(record)+"\n" for key, record in results.items()}
        for (fid, _), record in results.items():
            init = starts.get((fid,))
            if (not init or init["T_cold"] != record["T_cold"]
                    or init["opening"]["public_text"] != record["dialogue"][0]["content"]):
                raise ValueError("Missing or mismatched shared initialization")
        lock = Lock()

        def ordered() -> list[dict]:
            return [results[key] for key in order if key in results]

        def process(row: Family) -> None:
            fid = row.family_id
            family_seed = seed_for(seed, fid)
            with lock:
                start = starts.get((fid,))
            if start is None:
                first = _student(client, OnlineStateView(row.problem), family_seed, 0)
                start = dict(family_id=fid, opening=first)
                with lock:
                    starts[fid,] = start
                    snapshot(init_path, (starts[i] for i in ids if i in starts))
            if "T_cold" not in start:
                cold = measure(client, draws, family_seed, transfer_draws,
                               "T_cold", row.target, row.target_gold)
                with lock:
                    start = starts[fid,] = dict(start, T_cold=cold)
                    snapshot(init_path, (starts[i] for i in ids if i in starts))

            def arm(policy: str) -> None:
                key = fid, policy
                with lock:
                    if key in results:
                        return
                ckpt = out/"checkpoints"/(digest(key)+".json")
                view, trace = dialogue(client, row.problem, start["opening"], policy,
                                       family_seed, ckpt, router_thinking, controller)
                post = {p: measure(client, draws, family_seed, transfer_draws, p,
                                   row.target, row.target_gold, view) for p in PROTOCOLS}
                record = dict(trace, family_id=fid, problem=row.problem, transfer_problem=row.target,
                              transfer=post, T_cold=start["T_cold"])
                if row.gold is not None:
                    final = next(t for r, t in reversed(view.turns) if r == "student")
                    record["original_final_correct"] = math_grade(final, row.gold)
                line = encode(record)+"\n"
                with lock:
                    results[key], encoded[key] = record, line
                    atomic_text(path, "".join(encoded[k] for k in order if k in encoded))
                ckpt.unlink(missing_ok=True)

            list(arms.map(arm, policies))

        # Only coordinators wait for arms. Only arms/coordinators wait for draws.
        # The client independently caps concurrent HTTP requests across all pools.
        with ThreadPoolExecutor(workers) as draws, ThreadPoolExecutor(workers) as arms, \
                ThreadPoolExecutor(family_workers) as families:
            list(families.map(process, rows))
        if dump_transcripts:
            atomic_text(out/"eye_transcripts.md", transcripts(ordered()))
        return [r for r in ordered() if r["policy"] in policies]


def _block(text: str, kind: str = "") -> str:
    fence = "```"
    while fence in text:
        fence += "`"
    return f"{fence}{kind}\n{text}\n{fence}"


def transcripts(records: list[dict]) -> str:
    lines = ["# Track A · private transcript review", "Keep these records separate from blind packets."]

    def show_calls(label: str, calls: list[dict]) -> None:
        for index, call in enumerate(calls, 1):
            name = "Stop confirmation" if call.get("task") == "pass1_confirm" else label
            status = call.get("confirmation") or call.get("validation_error") or call.get("error")
            lines.append(f"**{name} · {index}**" + (f" · {status}" if status else ""))
            if call.get("public_text"):
                lines.append(_block(call["public_text"], "json"))

    for r in records:
        lines.extend([f"## {r['family_id']} · {r['policy']} · {r['termination']}", _block(r["problem"])])
        for i, d in enumerate(r["decisions"]):
            lines.extend([f"### Student {i}", _block(r["dialogue"][2*i]["content"]),
                          f"### Tutor {i+1} · {d['action']}", _block(d["text"]) if d["text"] else "(stop)",
                          d["reason"]])
            if "requested" in d:
                lines.append(f"Requested {d['requested']} · released {d['action']}")
            if d.get("native", {}).get("eoc_marker"):
                lines.append("Native stop marker " + d["native"]["eoc_marker"])
            for action, offer in d["candidates"].items():
                for j, attempt in enumerate(offer["attempts"], 1):
                    gate = attempt["gate"]
                    marker = attempt["draft"].get("eoc_marker")
                    if marker:
                        lines.append("Draft stop marker " + marker)
                    lines.extend([f"**{action} · draft {j} · {'pass' if gate['passed'] else 'reject'}**",
                                  _block(attempt["draft"]["public_text"])])
                    if "call" in gate:
                        show_calls("GATE", gate.get("calls", [gate["call"]]))
                    else:
                        lines.append(_block(gate["reason"]))
                if offer.get("fallback"):
                    lines.append(f"{action} → HOLD · {offer['fallback']}")
            show_calls("Pass 1", d.get("pass1_calls", []))
            for field in ("pass1", "joint_audit", "pass2", "router", "fit_audit", "math_fit", "controller"):
                if field in d:
                    obj = d[field]
                    if "calls" in obj:
                        show_calls(field, obj["calls"])
                        obj = {k: v for k, v in obj.items() if k != "calls"}
                    lines.extend([f"**{field}**", _block(json.dumps(obj, ensure_ascii=False, indent=2), "json")])
        lines.extend(["### Transfer", _block(r["transfer_problem"])])
        for name, t in dict(T_cold=r["T_cold"], **r["transfer"]).items():
            lines.append(f"**{name}** · {t['hits']}/{t['k']}")
            for draw in t["draws"]:
                lines.extend([f"Draw {draw['index']} · {draw['status']} · correct {draw['correct']}",
                              _block(draw["call"]["public_text"])])
    return "\n\n".join(lines)+"\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--policies", default=",".join(DEFAULT_POLICIES))
    parser.add_argument("--controller-path", type=Path)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--transfer-draws", type=int, default=4)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--family-workers", type=int, default=2)
    parser.add_argument("--router-thinking", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--dump-transcripts", action="store_true")
    add_client_args(parser)
    args = parser.parse_args()
    client = Client(endpoints_from_args(args), args.out, workers=args.workers)
    records = run(args.manifest, args.out, client, policies=args.policies, seed=args.seed,
                  transfer_draws=args.transfer_draws, workers=args.workers, family_workers=args.family_workers,
                  dump_transcripts=args.dump_transcripts, router_thinking=args.router_thinking,
                  controller_path=args.controller_path)
    print(f"{len(records)} paired trajectories in {args.out}")


if __name__ == "__main__":
    main()
