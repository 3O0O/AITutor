"""Track A, one policy per run. Use the same arguments and folder on resume.

--init-turn0-from accepts a V4 run directory or its turn0_cache.jsonl.
--limit N runs the first N families, with the full manifest and cache pinned.
"""
from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

if not __package__:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "v6_closed_loop"

from v4_multiturn import rollout as base
from v4_multiturn.analyzer import require_frozen
from v4_multiturn.client import Client, clean_public
from v4_multiturn.grading import math_grade
from v4_multiturn.state import OnlineStateView, nonempty
from v4_multiturn.storage import atomic_text, digest, encode, parse_object, seed_for, snapshot

from .common import add_endpoint_args, make_client, output_path, run_lock
from .policies_v6 import POLICIES, decide

POLICY = "V6_1"
MAX_TUTOR = 10
MAX_STUDENT = MAX_TUTOR + 1  # The opening, then one response to every released hint.


def _import_cache(source: Path, ids: list, config: dict) -> dict:
    """Fail before sampling if a paired initialization would need a redraw."""
    source = Path(source).resolve()
    path = source / "turn0_cache.jsonl" if source.is_dir() else source
    if not path.is_file():
        raise ValueError(f"Missing turn0 cache at {path}")
    config_path = path.parent / "config.json"
    if config_path.is_file():
        old = parse_object(config_path.read_text(encoding="utf-8"))
        if (any(config[k] != old[k] for k in ("seed", "k", "inputs"))
                or config["endpoints"]["student"] != old["endpoints"]["student"]):
            raise ValueError("Shared initialization requires the original manifest, seed, k and student")
    starts = base._saved(path, ("family_id",), set(ids))
    if starts.keys() != set(ids):
        raise ValueError("Incomplete shared initialization")
    k = config["k"]
    for (fid,), start in starts.items():
        first, cold = start["opening"], start.get("T_cold", {})
        draws = cold.get("draws", [])
        family_seed = seed_for(config["seed"], fid)
        opening_seeds = {seed_for(family_seed, "student", 0),
                         *(seed_for(family_seed, "student", 0, "retry", i) for i in (1, 2))}
        if (not nonempty(first["public_text"]) or not clean_public(first["public_text"])
                or first.get("error") or first["truncated"] or first["eoc_triggered"]
                or first["seed"] not in opening_seeds):
            raise ValueError(f"Invalid shared opening for {fid}")
        if (cold.get("k") != k or len(draws) != k
                or any(d["index"] != i or type(d["correct"]) is not bool
                       or d["call"]["seed"] != seed_for(family_seed, "T_cold", i)
                       for i, d in enumerate(draws))
                or cold["hits"] != sum(d["correct"] for d in draws)
                or cold["accuracy"] != cold["hits"] / k):
            raise ValueError(f"Invalid shared T_cold for {fid}")
    return starts


def dialogue(client: Client, problem: str, opening: dict, seed: int,
             checkpoint: Path, router_thinking: bool, *, policy=POLICY) -> tuple[OnlineStateView, dict]:
    """Only the source problem and observed utterances enter the decision loop."""
    checkpoint = output_path(checkpoint)
    if checkpoint.exists():
        trace = parse_object(checkpoint.read_text(encoding="utf-8"))
        if trace["policy"] != policy or trace["opening"] != digest(opening):
            raise ValueError("Incompatible trajectory checkpoint")
        view = OnlineStateView.from_dialogue(problem, trace["dialogue"])
        if (trace["student_calls"][0] != opening
                or view.turns[slice(None, None, 2)] != tuple(("student", c["public_text"]) for c in trace["student_calls"])
                or view.turns[slice(1, None, 2)] != tuple(("tutor", d["text"]) for d in trace["decisions"] if d["text"])):
            raise ValueError("Checkpoint dialogue and call history differ")
    else:
        view = OnlineStateView(problem).add("student", opening["public_text"])
        trace = dict(opening=digest(opening), dialogue=view.dialogue, policy=policy,
                     decisions=[], student_calls=[opening], termination=None)

    decisions = trace["decisions"]
    while trace["termination"] is None:
        # Save each side independently. A pending student response, including
        # the last one, can resume without redoing a tutor decision.
        if view.turns[-1][0] == "tutor":
            index = len(trace["student_calls"])
            if index != len(decisions) or index >= MAX_STUDENT:
                raise ValueError("Student turn does not match public history")
            reply = base._student(client, view, seed, index)
            trace["student_calls"].append(reply)
            view = view.add("student", reply["public_text"])
            if len(trace["student_calls"]) == MAX_STUDENT:
                trace["termination"] = "turn_cap"
        else:
            turn = len(decisions) + 1
            if turn > MAX_TUTOR or len(view.decision().turns) != 2 * turn - 1:
                raise ValueError("Decision turn does not match public history")
            help_tier = next((d["action"] for d in reversed(decisions)
                              if d["action"] in ("D1", "D2", "D3", "Native")), None)
            choice = decide(client, view, seed_for(seed, "decision", turn), policy=policy,
                            router_thinking=router_thinking, turn=turn,
                            previous=decisions[-1]["action"] if decisions else None,
                            last_help_tier=help_tier)
            decisions.append(choice)
            if choice["stop"]:
                trace["termination"] = choice["reason"]
            else:
                view = view.add("tutor", choice["text"])
        trace["dialogue"] = view.dialogue
        atomic_text(checkpoint, encode(trace))
    return view, trace


def run(manifest: Path, out: Path, client: Client, *, seed: int = 0,
        transfer_draws: int = 4, workers: int = 8, family_workers: int = 2,
        init_turn0_from: Path | None = None, router_thinking: bool = True,
        dump_transcripts: bool = False, limit: int = 0, policy=POLICY) -> list[dict]:
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy: {policy}")
    out = output_path(out)
    rows = base.load_manifest(manifest)
    if min(family_workers, workers, transfer_draws) < 1 or limit < 0:
        raise ValueError("Expected positive worker and draw counts and a nonnegative limit")
    require_frozen(client)
    ids = [(r.family_id,) for r in rows]
    order = [(fid, policy) for fid, in ids]
    config = dict(track="A", policy=policy, policies=[policy], controller=None,
                  max_tutor=MAX_TUTOR, max_student=MAX_STUDENT,
                  seed=seed, k=transfer_draws, router_thinking=router_thinking,
                  endpoints=client.public_config(), inputs=digest([vars(r) for r in rows]))
    inherited = None
    if init_turn0_from is not None:
        inherited = _import_cache(init_turn0_from, ids, config)
        config["init_sha256"] = digest([inherited[i] for i in ids])

    with run_lock(out, config):
        init_path, path = out / "turn0_cache.jsonl", out / "results.jsonl"
        starts = base._saved(init_path, ("family_id",), set(ids))
        results = base._saved(path, ("family_id", "policy"), set(order))
        if inherited is not None:
            if init_path.exists() and starts != inherited:
                raise ValueError("Cached initialization differs from paired source")
            if not init_path.exists():
                starts = inherited
                snapshot(init_path, (starts[i] for i in ids))
        for (fid, _), record in results.items():
            start = starts.get((fid,))
            if (not start or start["T_cold"] != record["T_cold"]
                    or digest(start["opening"]) != record["opening"]
                    or start["opening"]["public_text"] != record["dialogue"][0]["content"]):
                raise ValueError("Missing or mismatched shared initialization")
        encoded = {key: encode(row) + "\n" for key, row in results.items()}
        lock = Lock()

        def save_start(start: dict) -> None:
            with lock:
                starts[start["family_id"],] = start
                snapshot(init_path, (starts[i] for i in ids if i in starts))

        def process(row: base.Family) -> None:
            fid = row.family_id
            key = fid, policy
            family_seed = seed_for(seed, fid)
            with lock:
                if key in results:
                    return
                start = starts.get((fid,))
            if start is None:
                first = base._student(client, OnlineStateView(row.problem), family_seed, 0)
                start = dict(family_id=fid, opening=first)
                save_start(start)
            if "T_cold" not in start:
                cold = base.measure(client, draws, family_seed, transfer_draws,
                                    "T_cold", row.target, row.target_gold)
                start = dict(start, T_cold=cold)
                save_start(start)
            checkpoint = out / "checkpoints" / (digest(key) + ".json")
            view, trace = dialogue(client, row.problem, start["opening"], family_seed,
                                   checkpoint, router_thinking, policy=policy)
            post = {p: base.measure(client, draws, family_seed, transfer_draws, p,
                                    row.target, row.target_gold, view) for p in base.PROTOCOLS}
            record = dict(trace, family_id=fid, problem=row.problem, transfer_problem=row.target,
                          transfer=post, T_cold=start["T_cold"])
            if row.gold is not None:
                final = next(t for r, t in reversed(view.turns) if r == "student")
                record["original_final_correct"] = math_grade(final, row.gold)
            line = encode(record) + "\n"
            with lock:
                results[key], encoded[key] = record, line
                atomic_text(path, "".join(encoded[k] for k in order if k in encoded))
            checkpoint.unlink(missing_ok=True)

        with ThreadPoolExecutor(workers) as draws, ThreadPoolExecutor(family_workers) as families:
            list(families.map(process, rows[:limit or None]))
        records = [results[k] for k in order if k in results]
        if dump_transcripts:
            atomic_text(out / "eye_transcripts.md", _transcripts(records))
        return records


def _transcripts(records):
    """Include the unpaired terminal student response in the private review."""
    header = base.transcripts([])
    sections = [header]
    for row in records:
        section = base.transcripts([row]).removeprefix(header)
        if row["termination"] == "turn_cap":
            before, heading, after = section.rpartition("\n\n### Transfer\n\n")
            section = (before + f"\n\n### Student {MAX_TUTOR}\n\n"
                       + base._block(row["dialogue"][-1]["content"]) + heading + after)
        sections.append(section)
    return "".join(sections)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--policy", "--policies", default=POLICY, choices=POLICIES)
    parser.add_argument("--init-turn0-from", type=Path)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--transfer-draws", type=int, default=4)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--family-workers", type=int, default=2)
    parser.add_argument("--router-thinking", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--dump-transcripts", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    add_endpoint_args(parser)
    args = parser.parse_args(argv)
    out = output_path(args.out)
    records = run(args.manifest, out, make_client(args, out), init_turn0_from=args.init_turn0_from,
                  seed=args.seed, transfer_draws=args.transfer_draws, workers=args.workers,
                  family_workers=args.family_workers, dump_transcripts=args.dump_transcripts,
                  router_thinking=args.router_thinking, limit=args.limit, policy=args.policy)
    print(f"{len(records)} {args.policy} trajectories in {out}")
    return records


if __name__ == "__main__":
    main()
