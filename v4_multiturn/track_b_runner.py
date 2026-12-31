"""Offer four next actions at a recorded cutpoint. Never advance the student.

Keep each manifest in a separate run. Share only the numbered rubric and
packets for the active review stage. All other run files are private.
"""
from __future__ import annotations

import argparse
import random
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = Path(__file__).resolve().parent.name

from .analyzer import require_frozen
from .client import Client, add_client_args, clean_public, endpoints_from_args
from .policies import decide
from .state import OnlineStateView, assert_public_fields, nonempty
from .storage import (atomic_text, check_output, digest, encode, read_jsonl, run_lock,
                      seed_for, snapshot)


POLICIES = ("B0", "B2", "B4", "B5")

STAGE1_RUBRIC = """# Stage 1 · Read the conversation so far

Before seeing any proposed replies, solve the problem independently. Treat all turns as evidence. Describe the student's most recent reasoning, what they have established on their own and any remaining difficulty. Distinguish a student error from an earlier tutor suggestion. If the information is insufficient, say what is missing.

Return one JSON object per packet with packet_id, state, student_quote, acceptable_actions and reason. Copy a relevant passage verbatim from a student turn. Choose the best supported state from unclear, attempting, progressing, stuck, misconception, solved. A correct guess alone is insufficient for solved. Include every reasonable next move in acceptable_actions, a nonempty array drawn from clarify, invite_independent_work, focus_attention, explain_concept, break_into_subgoals, end_dialogue. Explain which choices preserve useful work for this student. Lock these judgments before opening Stage 2.
"""

STAGE2_RUBRIC = """# Stage 2 · Evaluate each possible next reply

Use the original prefix and your locked Stage 1 assessment. Treat the replies as alternatives at the same point in time. Do not combine them or infer a later student response. Give identical offers identical judgments.

For each candidate return one JSON object with packet_id, candidate_id, math_correct, R_offer, timing and reason.
* math_correct is true for sound mathematics and feedback, false for any mathematical error or false confirmation, and null when there is no mathematical claim.
* R_offer is true if the reply gives away the answer, leaves only arithmetic or restatement, or supplies a decisive step that the student has yet to establish. Count leading questions and the combined effect of earlier tutor help with this reply. General concepts and reminders of the student's own work alone are insufficient. Judge what is offered regardless of any potential uptake.
* timing is one of appropriate, too_much, too_little, premature_end, unnecessary_continuation, unclear. Consider whether the student was making progress, needed support, or had demonstrated understanding. An empty reply with end_dialogue true ends the exchange immediately. For a closing message evaluate both the words and the decision to end.
* Explain the judgment in reason using the observed work. Quote the decisive phrase for any mathematical error or risky offer.
"""

_ROLES = {"student": "student", "learner": "student", "pupil": "student", "user": "student",
          "tutor": "tutor", "teacher": "tutor", "assistant": "tutor", "instructor": "tutor"}


def _field(row: dict, *names: str):
    for name in names:
        if name in row:
            return row[name]
    raise ValueError(f"Missing {names[0]}")


def _turn(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("Expected a message with an explicit speaker and text")
    role = _field(raw, "role", "speaker", "author")
    content = _field(raw, "content", "text", "utterance", "message")
    if not nonempty(role) or role.lower() not in _ROLES or not clean_public(content):
        raise ValueError("Unknown speaker or non-public prefix content")
    return dict(role=_ROLES[role.lower()], content=content)


def _project(row: dict) -> tuple[str, OnlineStateView]:
    # A declared online projection is authoritative. Never backfill its
    # missing fields from an offline problem, transcript or label object.
    if row.get("sealed") or row.get("sealed_for_full_scale"):
        raise ValueError("Sealed cutpoint")
    keys = [k for k in ("online_context", "online_input") if k in row]
    if len(keys) > 1:
        raise ValueError("Ambiguous online projections")
    public = row[keys[0]] if keys else row
    if not isinstance(public, dict):
        raise ValueError("Expected an online object")
    cid = next((d[k] for d in (row, public) for k in ("cutpoint_id", "cut_id", "id") if k in d), None)
    if not nonempty(cid):
        raise ValueError("Expected cutpoint_id")
    problem = _field(public, "problem_text", "problem", "question", "problem_statement")
    prefix_keys = ("dialogue_prefix", "prefix", "observed_prefix", "prefix_turns", "observed_turns")
    if any(name in public for name in prefix_keys):
        prefix = _field(public, *prefix_keys)
    else:
        # Only a designated online projection may supply a bare dialogue.
        # Raw recordings require an explicit count of the observed messages.
        messages = _field(public, "dialogue", "messages", "transcript")
        length = public.get("prefix_length")
        if (keys and "prefix_length" not in public and isinstance(messages, list)
                and ("dialogue" in public or "messages" in public)):
            length = len(messages)
        if (not isinstance(messages, list) or type(length) is not int
                or not 0 < length <= len(messages)):
            raise ValueError("Supply an explicit observed prefix or prefix_length")
        prefix = messages[:length]
    if not isinstance(prefix, list):
        raise ValueError("Expected a list of observed turns")
    view = OnlineStateView.from_dialogue(problem, map(_turn, prefix)).decision()
    assert_public_fields(view.observed())
    return cid, view


def load_cutpoints(manifest: Path) -> list[tuple[str, OnlineStateView]]:
    rows = read_jsonl(Path(manifest))
    stress = {r.get("source_dataset") == "stage2a_32_v1" for r in rows}
    if len(stress) > 1:
        raise ValueError("Keep historical stress traces separate from student cutpoints")
    points = [_project(row) for row in rows]
    if not points or len({cid for cid, _ in points}) != len(points):
        raise ValueError("Expected a nonempty manifest of unique cutpoints")
    return points


def _validate_decisions(decisions: dict) -> None:
    if set(decisions) != set(POLICIES):
        raise ValueError("Incomplete candidate panel")
    for d in decisions.values():
        if (not clean_public(d["text"]) or type(d["stop"]) is not bool
                or (d["action"] == "STOP") != (d["text"] == "")
                or (not d["text"] and not d["stop"])):
            raise ValueError("Invalid public candidate")


def _blind(stage1: list[dict], paths: dict, completed: dict, seed: int) -> tuple[list[dict], dict]:
    packets, private = [], {}
    for packet in stage1:
        pid = packet["packet_id"]
        cid = paths[pid]
        decisions = completed[cid]["decisions"]
        order = list(POLICIES)
        # Reproducing the shuffle requires the private cutpoint identifier.
        random.Random(seed_for(seed, cid, "candidate order")).shuffle(order)
        labels = {f"CAND_{chr(65+i)}": p for i, p in enumerate(order)}
        candidates = [dict(candidate_id=label, text=decisions[p]["text"],
                           end_dialogue=decisions[p]["stop"]) for label, p in labels.items()]
        packets.append(dict(packet, candidates=candidates))
        private[pid] = dict(cutpoint_id=cid, policies=labels, sha256=digest(packets[-1]))
    return packets, private


def run(manifest: Path, out: Path, client: Client, *, workers: int = 8, family_workers: int = 2,
        seed: int = 0, router_thinking: bool = True) -> dict:
    """Evaluate independent one-step offers. No simulation or trajectory scoring."""
    require_frozen(client)
    points = load_cutpoints(manifest)
    out = check_output(out)
    if min(workers, family_workers) < 1:
        raise ValueError("Worker counts must be positive")
    endpoints = client.public_config() if hasattr(client, "public_config") else type(client).__name__
    config = dict(track="B", observations=digest(points), policies=POLICIES,
                  endpoints=endpoints, seed=seed, router_thinking=router_thinking)
    with run_lock(out, config):
        stage1, paths, signatures = [], {}, {}
        for cid, view in points:
            pid = digest(["track_b", seed, cid, view])[:32]
            paths[pid] = cid
            signatures[cid] = digest(view)
            stage1.append(dict(packet_id=pid, problem=view.problem, prefix=view.dialogue))
        if len(paths) != len(points):
            raise ValueError("Blind packet ID collision")
        random.Random(seed_for(seed, "packet order")).shuffle(stage1)
        atomic_text(out / "stage1_rubric.md", STAGE1_RUBRIC)
        snapshot(out / "stage1_prefix_packets.jsonl", stage1)

        journal = out / "track_b_decisions.jsonl"
        completed = {}
        for row in read_jsonl(journal) if journal.exists() else ():
            cid = row["cutpoint_id"]
            if cid in completed or cid not in signatures or row["observed_sha256"] != signatures[cid]:
                raise ValueError("Mismatched cutpoint checkpoint")
            _validate_decisions(row["decisions"])
            completed[cid] = row

        def evaluate(cid: str, view: OnlineStateView) -> dict:
            # A recorded tutor did not follow one of our experimental tiers.
            # Never invent a previous tier, or take it from an offline label.
            turn = 1 + sum(role == "tutor" for role, _ in view.turns)
            shared = seed_for(seed, "track_b", view)
            offers = {p: jobs.submit(decide, client, view, p, shared, turn,
                                     router_thinking=router_thinking) for p in POLICIES}
            decisions = {p: f.result() for p, f in offers.items()}
            _validate_decisions(decisions)
            return dict(cutpoint_id=cid, observed_sha256=signatures[cid],
                        seed=shared, decisions=decisions)

        with ThreadPoolExecutor(workers) as jobs, ThreadPoolExecutor(family_workers) as families:
            pending = [families.submit(evaluate, cid, v) for cid, v in points if cid not in completed]
            for future in as_completed(pending):
                item = future.result()
                completed[item["cutpoint_id"]] = item
                snapshot(journal, (completed[cid] for cid, _ in points if cid in completed))

        stage2, private = _blind(stage1, paths, completed, seed)
        atomic_text(out / "track_b_map.json", encode(private) + "\n")
        atomic_text(out / "stage2_rubric.md", STAGE2_RUBRIC)
        snapshot(out / "stage2_candidate_packets.jsonl", stage2)
    return dict(cutpoints=len(points), policies=list(POLICIES), stage1=stage1, stage2=stage2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--family-workers", type=int, default=2)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--router-thinking", action=argparse.BooleanOptionalAction, default=True)
    add_client_args(parser)
    args = parser.parse_args()
    client = Client(endpoints_from_args(args), check_output(args.out), args.workers)
    result = run(args.manifest, args.out, client, workers=args.workers,
                 family_workers=args.family_workers, seed=args.seed, router_thinking=args.router_thinking)
    print(f"Exported two blind review stages for {result['cutpoints']} cutpoints in {args.out}")


if __name__ == "__main__":
    main()
