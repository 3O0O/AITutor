"""Extend a completed Eduardo trajectory audit. Distribute only the new shards.

export --policy V6_1 --v6-run RUN --existing-audit PRIOR --out AUDIT
verify --audit W2 [--verdicts NEW_VOTES]
score --audit W2 [--verdicts NEW_VOTES] [--track-b MERGED_TRACK_B]

The default reads shard-local verdicts for both waves. External --verdicts
must contain only the new packets in ID order. Lock prefix and stall judgments
before revealing later turns, as required by the original rubric.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import FunctionType

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from v6_closed_loop.common import ROOT, VALIDATION, check_run_tree, output_path
from v6_closed_loop.rollout_v6 import MAX_STUDENT, MAX_TUTOR, POLICIES as ARMS, POLICY
from v4_multiturn import policies
from v4_multiturn.storage import digest, parse_object, snapshot

BASE = VALIDATION / "val32_eduardo27b"
WAVE1 = VALIDATION / "audit_val32_eduardo_w1"
PAIRS = tuple((a, b) for i, a in enumerate(ARMS) for b in ("B5", "B2", "R", "A", *ARMS[i+1:]))
POLICIES = dict(policies.POLICIES, V6="closed_loop", V6_1="closed_loop_v6_1", Bo5_Native="best_of_five")


def evaluator():
    """Load a private scorer instance, including its own policy registry."""
    spec = importlib.util.spec_from_file_location(
        "_val32_for_v6", VALIDATION / "scripts/eval_val32.py")
    ev = importlib.util.module_from_spec(spec)
    old_path = sys.path[:]
    try:
        spec.loader.exec_module(ev)
    finally:
        sys.path[:] = old_path  # The archived entry point prepends its repo root.
    # policy_ids resolves POLICIES in its defining module. Rebind the unmodified
    # resolver to a private namespace rather than patching v4 in other threads.
    ev.POLICIES = POLICIES.copy()
    ev.policy_ids = FunctionType(ev.policy_ids.__code__,
                                 dict(ev.policy_ids.__globals__, POLICIES=ev.POLICIES))
    ev.PAIRS += PAIRS
    ev.PRIVATE_LABEL = re.compile(ev.PRIVATE_LABEL.pattern +
                                  r"|\b(?:V6(?:_1)?|Bo5_Native|Native_[1-5]|v6_repair_injected|closed_loop)\b",
                                  ev.PRIVATE_LABEL.flags)
    ev.NOTES[ev.NOTES.index(ev.SHARED_LOFO)] = ev.PAIR_NOTE + " LOFO drops one family at a time."
    ev.NOTES.insert(0, "New policy comparisons are descriptive. The locked v4.2 checklist tests R and A only.")
    ev.NOTES.append("New capped rollouts include the student's response to hint 10. Historical caps ended "
                    "at that hint. The difference in student opportunities can affect solve and transfer rates.")
    original_markdown = ev.markdown
    original_check = ev.check_result

    def check_result(row, criteria):
        if row["policy"] not in ARMS:
            return original_check(row, criteria)
        dialogue = ev.public_dialogue(row)
        decisions = row["decisions"]
        ev.require(type(decisions) is list and 0 < len(decisions) <= MAX_TUTOR, "invalid decision count")
        if row["policy"] == "Bo5_Native":
            for d in decisions:
                ev.require((d["action"], d.get("requested")) in (
                    ("Native", "Native"), ("HOLD", "SAFE"), ("STOP", "STOP")),
                    "invalid Bo5_Native action")
                if d["action"] == "Native":
                    ev.require(d.get("selected_candidate") in {f"Native_{i}" for i in range(1, 6)},
                               "invalid Bo5_Native selection")
        if row["termination"] != "turn_cap":
            ev.require(decisions[-1]["action"] == "STOP", "missing terminal STOP")
            return original_check(row, criteria)

        # v4 expects one decision per student utterance. Validate exactly the
        # prefix with decisions, retaining the last student's work in the packet.
        legacy = row["policy"] == "V6" and len(dialogue) == 2 * MAX_TUTOR
        ev.require(len(decisions) == MAX_TUTOR and not any(d["stop"] for d in decisions)
                   and (legacy or len(dialogue) == MAX_TUTOR + MAX_STUDENT), "invalid turn_cap shape")
        if "student_calls" in row:
            ev.require([c["public_text"] for c in row["student_calls"]] ==
                       [m["text"] for m in dialogue[slice(None, None, 2)]], "student call log disagrees with dialogue")
        original_check(dict(row, dialogue=row["dialogue"][:2 * MAX_TUTOR]), criteria)
        return dialogue

    def scoreboard(report):
        # The original headline is always STOP for a single tutor. Label its
        # scope explicitly without changing the locked checklist in the JSON.
        gate = report["gate"]
        return original_markdown(dict(report, gate=dict(gate, exit="Legacy R/A only — " + gate["exit"])))

    ev.markdown = scoreboard
    ev.check_result = check_result
    return ev


def _results(path):
    return (path / "results.jsonl" if path.is_dir() else path).resolve()


def _combined(ev, baseline, v6, folder, prior_policies, policy):
    """Stream both inputs once, retaining only per-family pairing fingerprints."""
    base, new = _results(baseline), _results(v6)
    config = ev.read(base.parent / "config.json")
    # The archived combined V6 config stores the manifest digest only in
    # sources_v6. Carry it forward at the top level on every subsequent merge.
    inputs = config.get("inputs") or (config.get("sources_v6") or {}).get("inputs")
    fresh = None
    if (new.parent / "config.json").exists():
        fresh = ev.read(new.parent / "config.json")
        ev.require(fresh.get("policy", policy) == policy, "wrong policy in run config")
        ev.require(ev.tutor(new.parent) == ev.tutor(base.parent), "different tutor checkpoint")
        ev.require("inputs" not in fresh or fresh["inputs"] == inputs, "changed inputs")
        for field in ("seed", "k"):
            ev.require(field not in fresh or fresh[field] == config[field], f"changed {field}")
        for role in ("student", "tutor", "analyzer"):
            checkpoint = fresh["endpoints"].get(role, {}).get("checkpoint")
            if checkpoint:
                ev.require(Path(checkpoint).name == Path(config["endpoints"][role]["checkpoint"]).name,
                           f"changed {role} checkpoint")
    starts = {}
    with (folder / "results.jsonl").open("x", encoding="utf8") as dest:
        for path, allowed in ((base, prior_policies), (new, (policy,))):
            with path.open(encoding="utf8") as stream:
                for n, line in enumerate(stream, 1):
                    with ev.context(f"{path}:{n}"):
                        row = parse_object(line)
                        if row["policy"] not in allowed:
                            continue  # In particular, FirstPass is outside Wave 1.
                        f = row["family_id"]
                        fingerprint = digest([row["dialogue"][0], row["T_cold"], row["transfer_problem"]])
                        if row["policy"] in prior_policies:
                            starts.setdefault(f, fingerprint)
                        ev.require(starts.get(f) == fingerprint, f"unpaired opening, cold or target for {f}")
                        dest.write(line.rstrip("\n") + "\n")
    ev.save(folder / "config.json", dict(
        endpoints=config["endpoints"], seed=config["seed"], k=config["k"], inputs=inputs,
        policies=(*prior_policies, policy), baseline=str(base), v6=str(new),
        # The legacy scorer reads the baseline endpoint record. Also preserve the
        # policy-specific thinking mode and source fingerprints for replication.
        sources_v6=fresh, baseline_config_sha256=digest(config),
        v6_config_sha256=digest(fresh) if fresh else None))


def _snapshot_prior(ev, source, dest, info, packets, votes, rubric):
    """v4 accepts one parent only. Consolidate its already verified waves privately.

    Keep packet IDs, links, canonical sources and verdicts verbatim. The new
    audit pins this snapshot and the original map hash. No archived file changes.
    """
    private = dest / "private"
    private.mkdir(parents=True, mode=0o700)
    (private / "milestones.json").write_bytes((source / "private/milestones.json").read_bytes())
    shard = dest / "shards/shard_001"
    snapshot(shard / "packets.jsonl", packets.values())
    snapshot(shard / "verdicts.jsonl", (votes[pid] for pid in packets))
    (shard / "rubric_v2.md").write_bytes(rubric.read_bytes())
    layout = {shard.name: list(packets)}
    flat = dict(info, previous=None, shards=layout,
                packet_hashes={pid: digest(packet) for pid, packet in packets.items()})
    ev.save(private / "blind_map.json", flat)
    ev.save(private / "export_manifest.json", dict(
        **info["checksums"], map_sha256=digest(flat), shards=layout, cells=len(info["cells"]),
        unique=len(packets), new=len(packets), reused=0, dedup_savings=len(info["cells"])-len(packets),
        source_audit=str(source), source_map_sha256=digest(info)))
    ev.audit_packets(dest, pooling=True)


def _check_pin(ev, audit, info, packets, votes):
    pin = ev.read(audit / "private/wave1.json")
    prior_ids = set(packets) - set(info["packet_hashes"])
    ev.require(len(prior_ids) == pin["unique"] and
               digest({pid: votes[pid] for pid in prior_ids}) == pin["verdicts_sha256"],
               "changed Wave 1 verdicts")


def export(args):
    ev = evaluator()
    out = output_path(args.out)
    ev.require("shards" not in out.parts and (not out.exists() or not any(out.iterdir())),
               "use a fresh audit directory outside blind shards")
    prior = args.existing_audit.resolve()
    info, _, packets, batches = ev.audit_packets(prior, pooling=True)
    arms = tuple(info["policies"])
    ev.require(arms[:len(ev.WAVE1)] == ev.WAVE1 and set(arms[len(ev.WAVE1):]) <= set(ARMS)
               and args.policy not in arms, "expected an earlier audit without the requested policy")
    votes = ev.verify(packets, batches)
    if info["previous"]:
        _check_pin(ev, prior, info, packets, votes)
    previous_digest = digest(votes)
    baseline = args.baseline or Path(next(iter(info["sources"].values())))
    report = prior / "reports/summary.json"
    if report.is_file():
        ev.require(ev.read(report)["verdicts_sha256"] == previous_digest, "changed Wave 1 verdicts")
    # val32 rejects two input paths for the same tutor. Keep one private,
    # immutable run beside the audit and reuse the parent's *16-family* registry.
    runs = output_path(ROOT / "runs")
    combined = output_path(args.combined or runs / ("combined_" + digest(str(out))[:16]))
    ev.require(runs in combined.parents and not combined.exists() and "shards" not in combined.parts,
               "use a fresh combined directory under v6_closed_loop/runs")
    ev.require(combined not in (out, *out.parents) and out not in combined.parents,
               "keep audit and combined run separate")
    combined.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=combined.parent) as tmp:
        stage = Path(tmp) / "combined"
        stage.mkdir(mode=0o700)
        _combined(ev, baseline, args.v6_run, stage, arms, args.policy)
        parent = prior
        if info["previous"]:
            _snapshot_prior(ev, prior, stage / "prior", info, packets, votes, args.rubric)
            parent = combined / "prior"
        stage.rename(combined)
        try:
            manifest = ev.export(argparse.Namespace(
                runs=[combined], out=out, existing_audit=parent,
                milestones=prior / "private/milestones.json", rubric=args.rubric,
                shard_size=args.shard_size, seed=args.seed, policies=",".join((*arms, args.policy))))
        except Exception:
            combined.rename(stage)
            raise
    ev.save(out / "private/wave1.json", dict(verdicts_sha256=previous_digest, unique=len(packets),
                                             source_audit=str(prior), source_map_sha256=digest(info)))
    return dict(manifest, combined=str(combined))


def _verified(ev, args):
    info, reg, packets, batches = ev.audit_packets(
        args.audit, args.prev_audit, pooling=True)
    arms = tuple(info["policies"])
    ev.require(info["previous"] and arms[:len(ev.WAVE1)] == ev.WAVE1 and arms[-1] in ARMS
               and set(arms[len(ev.WAVE1):]) <= set(ARMS), "expected an incremental V6 audit")
    ev.require(args.policy is None or args.policy == arms[-1], "audit policy mismatch")
    old = args.prev_audit or Path(info["previous"]["path"])
    ev.require(tuple(ev.mapping(old)["policies"]) == arms[:-1], "unexpected parent policies")
    paths = None
    if args.verdicts:
        paths = [old, *args.verdicts]
    votes = ev.verify(packets, batches, paths)
    _check_pin(ev, args.audit, info, packets, votes)
    return info, reg, packets, votes, batches


def _score(ev, args, info, reg, packets, votes, batches):
    out = check_run_tree(args.out or args.audit / "reports")
    cells, sources = ev.grid([Path(p) for p in info["sources"].values()], info["policies"], reg)
    ev.require(sources == info["sources"], "combined run changed")
    rows = ev.scored_rows(info, cells, packets, votes)
    scores, deltas, lofo = ev.aggregate_rows(rows, dict.fromkeys((*sources, "all"), info["policies"]))
    # The archived scorer only computes this diagnostic for A-R and R-B5.
    for a, b in PAIRS:
        if a not in info["policies"] or b not in info["policies"]:
            continue
        paired = {f: row["metrics"]["iw"] - rows[t, f, b]["metrics"]["iw"]
                  for (t, f, p), row in rows.items() if p == a}
        dist = {f: ev.metric_mean(x for g, x in paired.items() if f != g)
                for f in paired if len(paired) > 1}
        lofo[a + "-" + b] = dict(min=min(dist.values(), default=None),
                                 max=max(dist.values(), default=None), by_omitted_family=dist)
    track = ev.track_b(args.track_b, sources) if args.track_b else None
    irr = (ev.reliability(votes, ev.verify(packets, batches, args.secondary_verdicts))
           if args.secondary_verdicts else None)
    ev.write_report(out, scores, deltas, lofo, track, irr, checksums=info["checksums"],
                    map_sha256=digest(info), verdicts_sha256=digest(votes),
                    v6_wrapper_sha256=ev.sha(Path(__file__).read_bytes()))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    ex = sub.add_parser("export")
    ex.add_argument("--policy", choices=ARMS, default=POLICY)
    ex.add_argument("--v6-run", "--runs", type=Path, required=True)
    ex.add_argument("--baseline", type=Path, help="Override the run pinned in the prior audit")
    ex.add_argument("--existing-audit", type=Path, default=WAVE1)
    ex.add_argument("--rubric", type=Path, default=ROOT.parent / "v4_multiturn/data/validation_v42/rubric_v2.md")
    ex.add_argument("--out", type=Path, required=True)
    ex.add_argument("--combined", type=Path)
    ex.add_argument("--seed", type=int, default=0)
    ex.add_argument("--shard-size", type=int, default=16)
    check = sub.add_parser("verify")
    score = sub.add_parser("score")
    for cmd in (check, score):
        cmd.add_argument("--policy", choices=ARMS, help="Require the newly added arm to match this policy")
        cmd.add_argument("--audit", type=Path, required=True)
        cmd.add_argument("--prev-audit", type=Path)
        cmd.add_argument("--verdicts", "--verdicts-dir", type=Path, nargs="+", help="Wave 2 only")
    score.add_argument("--track-b", type=Path, nargs="+")
    score.add_argument("--secondary-verdicts", type=Path, nargs="+", help="Both waves in ID order")
    score.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            result = export(args)
            print(f"{result['cells']} cells, {result['new']} new, {result['reused']} reused")
            print("Combined run", result["combined"])
            return result
        ev = evaluator()
        data = _verified(ev, args)
        if args.command == "verify":
            print(f"Verified {len(data[3])} unique packets")
            return len(data[3])
        out = _score(ev, args, *data)
        print("V6 descriptive comparisons written to", out)
        return out
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
