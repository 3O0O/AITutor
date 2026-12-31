"""One policy per run, one decision per observed Eedi cutpoint. No post-tests.

run    --policy V6_1 --out RUN [--manifest FILE] [--limit N]
export --v6 RUN --out AUDIT [--existing OLD] [--policy POLICY]
merge  --audit AUDIT --out COMBINED [--verdicts FILE] [--policy POLICY]

Use separate RUN and AUDIT directories for each policy. Export reuses the
merged V4 + V6 panel by default for new policies. Only distribute AUDIT/stage2.
Return votes in that packet order. COMBINED is private and can be supplied to
eval_v6 score --track-b.
"""
from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "v6_closed_loop"

from v4_multiturn import track_b_runner as track
from v4_multiturn.analyzer import require_frozen
from v4_multiturn.client import clean_public
from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import atomic_text, digest, encode, parse_object, read_jsonl, seed_for, snapshot
from .common import ROOT, V4, VALIDATION, add_endpoint_args, make_client, output_path, run_lock
from .policies_v6 import POLICIES, decide

MANIFEST = V4 / "data/validation_v42/eedi_val_32.jsonl"
HISTORY = VALIDATION / "track_b_val32_eduardo"
MERGED = ROOT / "runs/merged_track_b_val32_eduardo"


def _read(path):
    return parse_object(path.read_text(encoding="utf-8"))


def _turn(view):
    return 1 + sum(role == "tutor" for role, _ in view.turns)


def _check(row, view, seed, policy):
    if (row["observed_sha256"] != digest(view) or row["seed"] != seed_for(seed, "track_b", view)
            or set(row["decisions"]) != {policy}):
        raise ValueError("Incompatible Track B prefix, seed or policy")
    d = row["decisions"][policy]
    if (type(d["turn"]) is not int or d["turn"] != _turn(view)
            or type(d["stop"]) is not bool or not clean_public(d["text"])
            or d["action"] not in ("STOP", "HOLD", "Native", "D1", "D2", "D3", "SAFE")
            or (d["action"] == "STOP") != (d["text"] == "")
            or (not d["text"].strip() and (d["text"] or not d["stop"]))):
        raise ValueError("Invalid public Track B decision")
    return d


def run(manifest: Path, out: Path, client, *, seed=0, family_workers=2, limit=0,
        router_thinking=True, policy="V6_1"):
    """Checkpoint in manifest order. The client separately bounds HTTP concurrency."""
    if policy not in POLICIES:
        raise ValueError("Unknown Track B policy")
    if family_workers < 1 or limit < 0:
        raise ValueError("Invalid family workers or limit")
    require_frozen(client)
    out = output_path(out)
    points = track.load_cutpoints(manifest)
    views = dict(points)
    items = [dict(cutpoint_id=cid, view=v) for cid, v in points]
    config = dict(track="validationB", inputs=digest(items), seed=seed, policies=[policy],
                  router_thinking=router_thinking, endpoints=client.public_config())

    def evaluate(cid, view):
        shared = seed_for(seed, "track_b", view)
        # A recorded human reply has no known experimental tier.
        decision = decide(client, view, shared, policy=policy, turn=_turn(view),
                          router_thinking=router_thinking)
        row = dict(cutpoint_id=cid, observed_sha256=digest(view), seed=shared,
                   decisions={policy: decision})
        _check(row, view, seed, policy)
        return row

    path = out / "results.jsonl"
    with run_lock(out, config):
        done = {}
        for row in read_jsonl(path) if path.exists() else ():
            cid = row["cutpoint_id"]
            if cid not in views or cid in done:
                raise ValueError("Unknown or duplicate Track B checkpoint")
            _check(row, views[cid], seed, policy)
            done[cid] = row
        with ThreadPoolExecutor(family_workers) as pool:
            jobs = [pool.submit(evaluate, cid, v) for cid, v in points[:limit or None] if cid not in done]
            for job in as_completed(jobs):
                row = job.result()
                done[row["cutpoint_id"]] = row
                snapshot(path, (done[cid] for cid in views if cid in done))
    return [done[cid] for cid in views if cid in done]


@contextmanager
def _publish(out):
    """Validate in a private directory inside V6 before publishing a fresh snapshot."""
    out = output_path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError("Use a new output directory to preserve completed reviews")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        folder = Path(temp) / "snapshot"
        folder.mkdir()
        yield folder
        folder.rename(out)


def _match(candidates, decision):
    # Only presentation whitespace can change. Keep case, signs, punctuation,
    # mathematical notation, and the decision to end the exchange significant.
    choices = [c for c in candidates if c["end_dialogue"] is decision["stop"]]
    for c in choices:
        if c["text"] == decision["text"]:
            return "exact", c["candidate_id"]
    near = [c for c in choices if c["text"].split() == decision["text"].split()]
    if len(near) == 1:
        return "whitespace", near[0]["candidate_id"]
    return "novel", None


def _prepare(v6, existing=None, *, policy=None):
    """Reconstruct from both read-only sources at export and again at merge."""
    from .eval_v6 import evaluator
    ev = evaluator()
    v6 = Path(v6).resolve()
    if v6.name == "results.jsonl":
        v6 = v6.parent
    config = _read(v6 / "config.json")
    if len(config["policies"]) != 1 or config["policies"][0] not in POLICIES:
        raise ValueError("Expected a single known Track B policy per run")
    if policy is not None and config["policies"] != [policy]:
        raise ValueError("Requested policy differs from the Track B run")
    policy = config["policies"][0]
    existing = Path(existing or (HISTORY if policy == "V6" else MERGED)).resolve()
    if existing.name == "results.jsonl":
        existing = existing.parent
    ev.track_b([existing], ["Eduardo-27b"])  # validates map, votes, order, texts and end flags
    old = _read(existing / "config.json")
    if (config["seed"] != old["seed"] or config["inputs"] != old["inputs"]
            or policy in old["policies"]
            or any(config["endpoints"][role]["checkpoint"] != old["endpoints"][role]["checkpoint"]
                   for role in ("tutor", "analyzer"))):
        raise ValueError("Track B sources differ in inputs, endpoints, seed or policy")
    rows, new = (read_jsonl(path / "results.jsonl") for path in (existing, v6))
    if [r["cutpoint_id"] for r in rows] != [r["cutpoint_id"] for r in new]:
        raise ValueError("Expected complete, matching Track B grids in manifest order")
    links = _read(existing / "blind_map.json")
    prefixes = read_jsonl(existing / "stage1/packets.jsonl")
    locked = read_jsonl(existing / "stage2/stage1_locked.jsonl")
    packets = read_jsonl(existing / "stage2/packets.jsonl")
    votes = read_jsonl(existing / "stage2/verdicts.jsonl")
    if ((existing / "stage2/stage2_rubric.md").read_text(encoding="utf8") != track.STAGE2_RUBRIC
            or locked != read_jsonl(existing / "stage1/verdicts.jsonl")
            or [v["packet_id"] for v in locked] != [p["packet_id"] for p in packets]
            or prefixes != [{k: p[k] for k in ("packet_id", "problem", "prefix")} for p in packets]):
        raise ValueError("Historical Stage 1 is inconsistent with the locked prefix review")
    binding = dict(v6=str(v6), existing=str(existing), assignments={},
                   source_sha256=digest([old, config, rows, new, links, packets, locked, votes]))
    # Keep the original V6 binding byte-compatible with its sealed audit.
    if policy != "V6":
        binding["policy"] = policy
    by_id = {r["cutpoint_id"]: r for r in rows}
    new_by_id = {r["cutpoint_id"]: r for r in new}
    judgments = {(v["packet_id"], v["candidate_id"]): v for v in votes}
    novel, assessments = [], []
    for packet, assessment in zip(packets, locked):
        pid = packet["packet_id"]
        link = links[pid]
        cid = link["cutpoint_id"]
        view = OnlineStateView.from_dialogue(packet["problem"], packet["prefix"]).decision()
        d = _check(new_by_id[cid], view, old["seed"], policy)
        if (by_id[cid]["observed_sha256"] != digest(view)
                or by_id[cid]["seed"] != new_by_id[cid]["seed"]
                or pid != digest(["track_b", old["seed"], cid, view])[:32]):
            raise ValueError("Unmatched historical cutpoint")
        by_id[cid]["decisions"][policy] = d
        candidates = packet["candidates"]
        mode, source = _match(candidates, d)
        label, blind = source, None
        if mode == "exact":
            link["policies"][label].append(policy)
        else:
            # The historical scorer requires byte-for-byte candidate text.
            # Preserve the submitted spelling and copy only the matched judgment.
            label = f"CAND_{chr(65 + len(candidates))}"
            if label in link["policies"]:
                raise ValueError("Candidate label collision")
            c = dict(candidate_id=label, text=d["text"], end_dialogue=d["stop"])
            candidates.append(c)
            link["policies"][label] = [policy]
            if mode == "whitespace":
                judgments[pid, label] = dict(judgments[pid, source], candidate_id=label)
            else:
                # A changed offer gets a new opaque id. Old packet ids, policy
                # names, other proposals and private traces stay out of Stage 2.
                blind = digest(["novel", pid, c, assessment])[:32]
                if ev.PRIVATE_LABEL.search(c["text"]):
                    raise ValueError("Possible private label in blind offer")
                novel.append(dict(problem=view.problem, prefix=view.dialogue, packet_id=blind,
                                  candidates=[dict(c, candidate_id="CAND_A")]))
                assessments.append(dict(assessment, packet_id=blind))
        link["sha256"] = digest(packet)
        binding["assignments"][cid] = dict(match=mode, packet_id=pid, candidate_id=label,
                                           source=source, review_id=blind)
    if len({p["packet_id"] for p in novel}) != len(novel):
        raise ValueError("Blind packet id collision")
    combined = dict(old, policies=old["policies"] + [policy])
    combined["sources_" + policy.lower()] = config
    return binding, novel, assessments, (combined, rows, links, prefixes, locked, packets, judgments)


def export(v6, out, existing=None, *, policy=None):
    binding, novel, locked, _ = _prepare(v6, existing, policy=policy)
    with _publish(out) as audit:
        atomic_text(audit / "private.json", encode(binding) + "\n")
        atomic_text(audit / "stage2/stage2_rubric.md", track.STAGE2_RUBRIC)
        snapshot(audit / "stage2/packets.jsonl", novel)
        snapshot(audit / "stage2/stage1_locked.jsonl", locked)
    return len(novel)


def merge(audit, out, verdicts=None, *, policy=None):
    from .eval_v6 import evaluator
    audit = Path(audit)
    saved = _read(audit / "private.json")
    binding, novel, reviews, panel = _prepare(saved["v6"], saved["existing"], policy=policy)
    stage = audit / "stage2"
    if (saved != binding or read_jsonl(stage / "packets.jsonl") != novel
            or read_jsonl(stage / "stage1_locked.jsonl") != reviews
            or (stage / "stage2_rubric.md").read_text(encoding="utf-8") != track.STAGE2_RUBRIC):
        raise ValueError("Track B sources, blind offers or locked assessments changed")
    path = Path(verdicts) if verdicts else stage / "verdicts.jsonl"
    ballots = read_jsonl(path) if (novel or verdicts or path.exists()) else []
    if [(v["packet_id"], v["candidate_id"]) for v in ballots] != [
            (p["packet_id"], "CAND_A") for p in novel]:
        raise ValueError("Missing, duplicate or out-of-order novel votes")
    config, rows, links, prefixes, locked, packets, votes = panel
    by_review = {v["packet_id"]: v for v in ballots}
    for item in binding["assignments"].values():
        if item["match"] == "novel":
            key = item["packet_id"], item["candidate_id"]
            votes[key] = dict(by_review[item["review_id"]], packet_id=key[0], candidate_id=key[1])
    with _publish(out) as folder:
        for name, data in (("config", config), ("blind_map", links), ("private", binding)):
            atomic_text(folder / f"{name}.json", encode(data) + "\n")
        snapshot(folder / "results.jsonl", rows)
        atomic_text(folder / "stage1/stage1_rubric.md", track.STAGE1_RUBRIC)
        snapshot(folder / "stage1/packets.jsonl", prefixes)
        snapshot(folder / "stage1/verdicts.jsonl", locked)
        atomic_text(folder / "stage2/stage2_rubric.md", track.STAGE2_RUBRIC)
        snapshot(folder / "stage2/stage1_locked.jsonl", locked)
        snapshot(folder / "stage2/packets.jsonl", packets)
        snapshot(folder / "stage2/verdicts.jsonl", (votes[p["packet_id"], c["candidate_id"]]
                 for p in packets for c in p["candidates"]))
        scores = evaluator().track_b([folder], ["Eduardo-27b"])
    return scores


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subs = parser.add_subparsers(dest="command", required=True)
    live = subs.add_parser("run")
    live.add_argument("--policy", choices=POLICIES, default="V6_1")
    live.add_argument("--manifest", "--input", type=Path, default=MANIFEST)
    live.add_argument("--workers", type=int, default=6)
    live.add_argument("--family-workers", type=int, default=2)
    live.add_argument("--seed", type=int, default=0)
    live.add_argument("--limit", type=int, default=0)
    live.add_argument("--timeout", type=float, default=600)
    live.add_argument("--retries", type=int, default=2)
    live.add_argument("--router-thinking", action=argparse.BooleanOptionalAction, default=True)
    add_endpoint_args(live)
    review = subs.add_parser("export")
    review.add_argument("--existing", type=Path, help="Reviewed panel (default V4 + V6 for new policies)")
    review.add_argument("--v6", "--v6-run", "--run", type=Path, required=True)
    combine = subs.add_parser("merge")
    combine.add_argument("--audit", type=Path, required=True)
    combine.add_argument("--verdicts", type=Path)
    for sub in (review, combine):
        sub.add_argument("--policy", choices=POLICIES, help="Require this policy in the input run")
    for sub in (live, review, combine):
        sub.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "run":
        client = make_client(args, output_path(args.out))
        rows = run(args.manifest, args.out, client, seed=args.seed, family_workers=args.family_workers,
                   limit=args.limit, router_thinking=args.router_thinking, policy=args.policy)
        print(len(rows), args.policy, "cutpoints")
    elif args.command == "export":
        print(export(args.v6, args.out, args.existing, policy=args.policy), "novel replies")
    else:
        policy = args.policy or _read(args.audit / "private.json").get("policy", "V6")
        print(encode(merge(args.audit, args.out, args.verdicts, policy=policy)["all"][policy]))


if __name__ == "__main__":
    main()
