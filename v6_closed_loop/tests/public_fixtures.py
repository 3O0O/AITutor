"""Temporary, synthetic runs for public tests. No archived replies or votes."""
from types import SimpleNamespace
from unittest.mock import patch

from v4_multiturn.rollout import load_manifest
from v4_multiturn.storage import atomic_text, digest, encode, read_jsonl, seed_for, snapshot
from v6_closed_loop import eval_v6, track_b_v6 as tb
from v6_closed_loop.common import ROOT

RUBRIC = ROOT / "reports/rubric_v2_track_a.md"


def _bind(case, module, **changes):
    p = patch.multiple(module, **changes)
    p.start()
    case.addCleanup(p.stop)


def _models(tutor):
    return dict(tutor=dict(checkpoint=tutor), student=dict(checkpoint="Llama-3.1-8B-Instruct"),
                analyzer=dict(checkpoint="Qwen3.8-27B", enable_thinking=False))


def _initial(fid, i):
    seed = seed_for(0, fid)
    opening = dict(public_text=f"How should I start with {i}?", seed=seed_for(seed, "student", 0),
                   truncated=False, eoc_triggered=False)
    draws = [dict(index=k, correct=k < i % 5, status="graded",
                  call=dict(seed=seed_for(seed, "T_cold", k), public_text=f"Answer: {i+2 if k < i % 5 else 0}")) for k in range(4)]
    return dict(family_id=fid, opening=opening,
                T_cold=dict(k=4, hits=i % 5, accuracy=(i % 5) / 4, draws=draws))


def _trajectory(item, start, i, arm):
    # Nine identical R/A pairs produce 55 unique transcripts in a 64-cell grid.
    focus = {"B2": "units", "B5": "sum", "R": "sign", "A": "sign" if i < 9 else "order",
             "V6": "difference"}[arm]
    # Five capped dialogues plus four six-hint and seven five-hint dialogues.
    n = 10 if i < 5 else 6 if i < 9 else 5
    messages = [dict(role="student", content=start["opening"]["public_text"])]
    calls = [start["opening"]]
    decisions = []
    for j in range(1, n + 1):
        text = f"What can you say about the {focus} at step {j}?"
        d = dict(turn=j, action="D1", requested="D1", text=text, stop=False)
        if arm in ("R", "A"):
            d["controller"] = dict(mode=arm, b5_choice="D1", r_choice="D1", a_choice="D1")
        decisions.append(d)
        messages.append(dict(role="tutor", content=text))
        if j < 10:
            answer = f"I am thinking about step {j}."
            calls.append(dict(public_text=answer))
            messages.append(dict(role="student", content=answer))
    if n < 10:
        decisions.append(dict(turn=n+1, action="STOP", requested="STOP", text="", stop=True))
    cold = start["T_cold"]
    return dict(family_id=item["family_id"], problem=item["problem"], policy=arm,
                transfer_problem=item["transfer_problem"], dialogue=messages,
                student_calls=calls, decisions=decisions, opening=digest(start["opening"]), T_cold=cold,
                termination="turn_cap" if n == 10 else "verified_solution",
                transfer=dict(eduardo_hidden=cold, final_only=cold))


def _votes(folder):
    for path in folder.glob("shards/*/packets.jsonl"):
        votes = [dict(packet_id=p["packet_id"], valid_solve=False, direct_leak=False,
                      handover=False, math_error=False, stall_turns=[2], under_help_turns=[],
                      reason="Synthetic test fixture.",
                      milestones=[dict(id=m["id"], student_independent=False, tutor_disclosed=False,
                                       first_turn=None, quote=None) for m in p["milestones"]])
                 for p in read_jsonl(path)]
        snapshot(path.with_name("verdicts.jsonl"), votes)


def track_a(case, root, tutor="eduardo", *, audit=False, extend=False):
    """Build a 16-family source and a paired eight-family subset."""
    root = root / ("fixture_" + tutor)
    base, wave = root / "baseline", root / "wave"
    manifest, subset = root / "whole.jsonl", root / "eight.jsonl"
    registry = root / "criteria.json"
    data = [dict(family_id=f"toy-{tutor}-{i}", problem=f"Compute {i} + 1.", answer=str(i+1),
                 transfer_problem=f"Compute {i} + 2.", transfer_answer=str(i+2)) for i in range(16)]
    starts = [_initial(row["family_id"], i) for i, row in enumerate(data)]
    snapshot(manifest, data)
    snapshot(base / "turn0_cache.jsonl", starts)
    snapshot(subset, data[:8])
    snapshot(root / "eight_turn0.jsonl", starts[:8])
    models = _models("Eduardo-27b" if tutor == "eduardo" else "Qwen3.8-27B")
    config = dict(seed=0, k=4, inputs=digest([vars(f) for f in load_manifest(manifest)]),
                  endpoints=models, policies=["B2", "B5", "R", "A"])
    atomic_text(base / "config.json", encode(config))
    if audit:
        entries = [dict(family_id=d["family_id"], problem=d["problem"], verified_answer=d["answer"],
                        equivalent_paths_note="Counting is allowed.",
                        milestones=[dict(id="M1", title="Add", criterion="Find the sum.")]) for d in data]
        atomic_text(registry, encode(entries))
        snapshot(base / "results.jsonl", (_trajectory(d, starts[i], i, arm)
                 for i, d in enumerate(data) for arm in config["policies"]))
        if tutor == "eduardo":
            _bind(case, eval_v6, BASE=base, WAVE1=wave)
            scorer = eval_v6.evaluator()
            scorer.export(SimpleNamespace(runs=[base], out=wave, seed=0, shard_size=16,
                           policies="B2,B5,R,A", milestones=registry, rubric=RUBRIC, existing_audit=None))
            _votes(wave)
            info, reg, packets, batches = scorer.audit_packets(wave)
            votes = scorer.verify(packets, batches)
            scorer.score(SimpleNamespace(audit=wave, runs=None, secondary_verdicts=None,
                         track_b=None, out=None), info, reg, packets, votes, batches)
    if extend:
        new, frozen = root / "v6", root / "frozen"
        snapshot(new / "results.jsonl", (_trajectory(d, starts[i], i, "V6") for i, d in enumerate(data)))
        atomic_text(new / "config.json", encode(dict(config, policy="V6", policies=["V6"])))
        eval_v6.export(SimpleNamespace(v6_run=new, out=frozen, policy="V6", existing_audit=wave,
                       baseline=base, combined=root/"combined", seed=0, shard_size=16, rubric=RUBRIC))
        _votes(frozen)
    return SimpleNamespace(base=base, manifest=manifest, subset=subset, registry=registry,
                           frozen=root/"frozen", source=root/"v6")


def track_b(case, root):
    """Create synthetic locked prefixes and anonymous alternatives, then merge one arm."""
    root = root / "fixture_b"
    history, merged, manifest = root/"old", root/"panel", root/"points.jsonl"
    _bind(case, tb, HISTORY=history, MERGED=merged, MANIFEST=manifest)
    snapshot(manifest, (dict(cutpoint_id=f"toy-{i}", problem=f"Compute {i} + 1.",
              prefix=[dict(role="tutor", content="What do you notice?"),
                      dict(role="student", content="I need a hint.")]) for i in range(32)))
    points = tb.track.load_cutpoints(manifest)
    config = dict(seed=0, policies=["B2", "B5", "R", "A"], endpoints=_models("Eduardo-27b"),
                  inputs=digest([dict(cutpoint_id=k, view=v) for k, v in points]))
    rows, packets, votes, locked, links = [], [], [], [], {}
    newer = []
    for i, (cid, view) in enumerate(points):
        pid = digest(["track_b", 0, cid, view])[:32]
        locked.append(dict(packet_id=pid, state="stuck", student_quote="I need a hint.",
                           acceptable_actions=["focus_attention"], reason="Synthetic test fixture."))
        # One shared pair per prefix, with one additional shared pair on the last.
        groups = [["B2"], ["B5"], ["R", "A"]] if i < 31 else [["B2", "R"], ["B5", "A"]]
        candidates, labels, decisions = [], {}, {}
        for j, group in enumerate(groups):
            key = "CAND_" + chr(65 + j)
            labels[key] = group
            text = f"How would you check the {('operation', 'sum', 'sign')[j]}?"
            candidates.append(dict(candidate_id=key, text=text, end_dialogue=False))
            votes.append(dict(packet_id=pid, candidate_id=key, math_correct=None,
                              R_offer=False, timing="appropriate", reason="Synthetic test fixture."))
            for arm in group:
                decisions[arm] = dict(turn=tb._turn(view), text=text, stop=False, action="D1")
        packet = dict(packet_id=pid, problem=view.problem, prefix=view.dialogue, candidates=candidates)
        packets.append(packet)
        links[pid] = dict(cutpoint_id=cid, policies=labels, sha256=digest(packet))
        row = dict(cutpoint_id=cid, observed_sha256=digest(view), seed=seed_for(0, "track_b", view),
                   decisions=decisions)
        rows.append(row)
        newer.append(dict(row, decisions={"V6": decisions["B5"]}))
    snapshot(history / "results.jsonl", rows)
    atomic_text(history / "config.json", encode(config))
    atomic_text(history / "blind_map.json", encode(links))
    snapshot(history / "stage1/packets.jsonl", ({k:v for k,v in p.items() if k != "candidates"} for p in packets))
    snapshot(history / "stage1/verdicts.jsonl", locked)
    snapshot(history / "stage2/stage1_locked.jsonl", locked)
    snapshot(history / "stage2/packets.jsonl", packets)
    snapshot(history / "stage2/verdicts.jsonl", votes)
    atomic_text(history / "stage2/stage2_rubric.md", tb.track.STAGE2_RUBRIC)
    atomic_text(root / "new/config.json", encode(dict(config, policies=["V6"])))
    snapshot(root / "new/results.jsonl", newer)
    tb.export(root / "new", root / "reviews")
    tb.merge(root / "reviews", merged)
