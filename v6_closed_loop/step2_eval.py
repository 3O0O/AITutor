"""Offline Step 2 audits. All outputs must be fresh directories under v6_closed_loop.

track-a-export --manifest SUBSET --runs NEW_RUN NEW_RUN NEW_RUN --out AUDIT
track-a-verify --audit AUDIT [--verdicts NEW_VOTES]
track-a-score  --audit AUDIT [--verdicts NEW_VOTES] [--out REPORT]
track-b-export --policy Vanilla_Bo5 --run RUN --existing PRIOR --out AUDIT
track-b-merge  --policy Vanilla_Bo5 --audit AUDIT --out PANEL [--verdicts NEW_VOTES]
track-b-score  --panel PANEL [PANEL ...] [--out REPORT]

Share only individual Track A shards or the new Track B stage2 folder. The
private map, original runs and frozen votes must remain available for verification.
"""
from __future__ import annotations

import argparse
import random
import re
import sys
from fractions import Fraction
from pathlib import Path
from types import FunctionType

sys.dont_write_bytecode = True
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "v6_closed_loop"

from v4_multiturn.rollout import load_manifest
from v4_multiturn.storage import atomic_text, digest, encode, parse_object, read_jsonl, snapshot
from . import eval_v6, track_b_v6 as tb
from .common import VALIDATION, V4, output_path

DATA = V4 / "data/validation_v42"
BASELINES = ("B2", "B5")
NEW = ("Vanilla_Bo5", "Bo5_Native", "V6_1")
POLICIES = BASELINES + NEW
PAIRS = (("V6_1", "Bo5_Native"), ("V6_1", "Vanilla_Bo5"), ("V6_1", "B5"),
         ("V6_1", "B2"), ("Bo5_Native", "Vanilla_Bo5"), ("Bo5_Native", "B5"))
TUTORS = {"eduardo": "Eduardo-27b", "qwen": "Qwen3.8-27B"}
SLOTS = {f"Native_{i}" for i in range(1, 6)}


def _check_decision(policy, d):
    if (d.get("policy", policy) != policy or d["stop"] != (d["action"] == "STOP")
            or (not d["stop"] and "requested" not in d)):
        raise ValueError("Inconsistent policy or stop flag")
    if policy in ("Vanilla_Bo5", "Bo5_Native"):
        if ((d["action"], d.get("requested")) not in
                (("Native", "Native"), ("HOLD", "SAFE"), ("STOP", "STOP"))
                or (d["action"] == "Native" and d.get("selected_candidate") not in SLOTS)):
            raise ValueError(f"Invalid public action or selected candidate for {policy}")


def evaluator():
    """Only this instance sees the Step 2 registry, pairs and validation rules."""
    ev = eval_v6.evaluator()
    ev.POLICIES["Vanilla_Bo5"] = "vanilla_best_of_five"
    ev.PAIRS = PAIRS
    ev.PRIVATE_LABEL = re.compile(ev.PRIVATE_LABEL.pattern + r"|\bVanilla_Bo5\b", ev.PRIVATE_LABEL.flags)
    check = ev.check_result

    def check_result(row, criteria):
        policy = row["policy"]
        if policy in NEW:
            for d in row["decisions"]:
                _check_decision(policy, d)
        # Both five-native arms have the same public action contract. The
        # temporary adapter does not change the recorded policy or row digest.
        return check(dict(row, policy="Bo5_Native") if policy == "Vanilla_Bo5" else row, criteria)

    ev.check_result = check_result
    return ev


def _folder(path):
    path = Path(path).resolve()
    return path.parent if path.name == "results.jsonl" else path


def _output(path):
    out = output_path(path)
    if "shards" in out.parts or (out.exists() and any(out.iterdir())):
        raise ValueError("Use a fresh output directory outside blind shards")
    return out


def _sources(ev, args):
    runs = {}
    for source in args.runs:
        folder = _folder(source)
        config = ev.read(folder / "config.json")
        policy, = config["policies"]
        ev.require(policy in NEW and policy not in runs, "Expected one distinct run per new policy")
        runs[policy] = str(folder)
    ev.require(set(runs) == set(NEW), "Expected all three new policies")
    name = ev.tutor(Path(runs["V6_1"]))
    tutor = next(k for k, v in TUTORS.items() if v == name)
    ev.require(args.tutor in (None, tutor, name), "Tutor differs from run")
    prior = args.existing_audit or (eval_v6.WAVE1 if tutor == "eduardo" else None)
    ev.require(not prior or tutor == "eduardo", "Qwen requires fresh judgments")
    return dict(tutor=name, runs=runs, manifest=str(args.manifest.resolve()),
                milestones=str((args.milestones or DATA / f"milestones_16_val_{tutor}.json").resolve()),
                baseline=str(_folder(args.baseline or VALIDATION / f"val32_{tutor}27b")),
                existing_audit=str(prior.resolve()) if prior else None,
                rubric=str(args.rubric.resolve()), seed=args.seed, shard_size=args.shard_size)


def _grid(ev, src, families, reg):
    """Keep v4's compact projection, checking every full row before projection."""
    tutor = src["tutor"]
    base = Path(src["baseline"])
    manifest = {r.family_id: r for r in families}
    inputs = digest([vars(r) for r in families])
    config = ev.read(base / "config.json")
    ev.require(ev.tutor(base) == tutor and config["k"] == 4, "Incompatible baseline")
    initial = read_jsonl(base / "turn0_cache.jsonl")
    starts = {s["family_id"]: s for s in initial}
    ev.require(len(starts) == len(initial), "Duplicate opening in historical cache")
    init = digest([starts[f] for f in manifest])
    pairs = {f: digest([starts[f]["opening"], starts[f]["T_cold"], family.target])
             for f, family in manifest.items()}
    cells, configs = {}, {}
    for path, allowed in [(base, BASELINES), *((Path(src["runs"][p]), (p,)) for p in NEW)]:
        cfg = ev.read(path / "config.json")
        configs[str(path)] = digest(cfg)
        if path != base:
            policy, = allowed
            ev.require(cfg["policies"] == [policy] and cfg.get("policy", policy) == policy
                       and cfg["inputs"] == inputs and cfg.get("init_sha256", init) == init
                       and cfg["seed"] == config["seed"] and cfg["k"] == 4,
                       f"Incompatible manifest, initialization, seed or policy for {policy}")
            for role in ("student", "tutor", "analyzer"):
                ev.require(cfg["endpoints"][role]["checkpoint"] == config["endpoints"][role]["checkpoint"],
                           f"Changed {role} checkpoint")
        with (path / "results.jsonl").open(encoding="utf8") as stream:
            for i, line in enumerate(stream, 1):
                with ev.context(f"{path}:{i}"):
                    row = parse_object(line)
                    p, f = row["policy"], row["family_id"]
                    if path == base and (p not in allowed or f not in manifest):
                        continue
                    key = tutor, f, p
                    ev.require(p in allowed and f in manifest and key not in cells, "Unexpected or duplicate cell")
                    start = starts[f]
                    ev.require(row["opening"] == digest(start["opening"])
                               and row["dialogue"][0]["content"] == start["opening"]["public_text"]
                               and digest([row["student_calls"][0], row["T_cold"],
                                           row["transfer_problem"]]) == pairs[f]
                               and row["problem"] == manifest[f].problem, "Unpaired opening, cold, problem or target")
                    dialogue = ev.check_result(row, reg[f])
                    cells[key] = dict(dialogue=dialogue, sha256=digest(row),
                                      decisions=[{k: d[k] for k in ("action", "requested") if k in d}
                                                 for d in row["decisions"]],
                                      transfer=row["transfer"]["eduardo_hidden"]["accuracy"],
                                      final_only=row["transfer"]["final_only"]["accuracy"],
                                      cold=row["T_cold"]["accuracy"])
    ev.require(len(cells) == len(families) * len(POLICIES), "Incomplete five-policy grid")
    return cells, configs


def _prior(ev, src, reg, cells, rubric):
    """Use only the baseline cells in this subset. Preserve their sparse Wave 1 IDs."""
    if not src["existing_audit"]:
        return {}, {}, 0, None
    prior = Path(src["existing_audit"])
    info, old_reg, packets, batches = ev.audit_packets(prior, pooling=True)
    votes = ev.verify(packets, batches)
    report = ev.read(prior / "reports/summary.json")
    ev.require(tuple(info["policies"]) == ev.WAVE1 and not info["previous"]
               and info["checksums"]["rubric_sha256"] == ev.sha(rubric)
               and report["verdicts_sha256"] == digest(votes)
               and report["map_sha256"] == digest(info), "Changed Wave 1 map, votes or rubric")
    links = {ev.cell_key(c): c for c in info["cells"]}
    ids, reused = {}, {}
    for key, cell in cells.items():
        _, f, p = key
        if p not in BASELINES:
            continue
        link = links[key]
        pid = link["packet_id"]
        ev.require({k: old_reg[f][k] for k in ev.PUBLIC} == reg[f] and cell["sha256"] == link["sha256"]
                   and packets[pid]["dialogue"] == cell["dialogue"], f"Changed Wave 1 cell {key}")
        ids[ev.identity(f, cell["dialogue"])] = pid
        reused[pid] = votes[pid]
    return ids, reused, len(packets), dict(map_sha256=digest(info), verdicts_sha256=digest(votes))


def _plan(ev, src):
    """Reconstruct the same cells, frozen votes and blind assignments at each command."""
    size = src["shard_size"]
    ev.require(size > 0, "Expected positive shard size")
    families = load_manifest(Path(src["manifest"]))
    registry = ev.registry(Path(src["milestones"]).read_bytes(), full=True)
    criteria = [registry[r.family_id] for r in families]
    raw = (encode(criteria) + "\n").encode()
    reg = ev.registry(raw)
    rubric = Path(src["rubric"]).read_bytes()
    cells, configs = _grid(ev, src, families, reg)
    ids, reused, offset, prior = _prior(ev, src, reg, cells, rubric)
    groups = {}
    for key, cell in sorted(cells.items()):
        groups.setdefault(ev.identity(key[1], cell["dialogue"]), []).append(key)
    new = sorted(groups.keys() - ids.keys())
    random.Random(src["seed"]).shuffle(new)
    for i, ident in enumerate(new, 1):
        ids[ident] = ev.packet_id(offset + i)
    packets, links = {}, []
    for ident, pid in ids.items():
        members = groups[ident]
        first = members[0]
        packet = dict(packet_id=pid, **reg[first[1]], dialogue=cells[first]["dialogue"])
        ev.check_public_packet(packet, first)
        packets[pid] = packet
        for key in members:
            t, f, p = key
            links.append(dict(tutor=t, family_id=f, policy=p, packet_id=pid, canonical_source=list(first),
                              run=src["runs"].get(p, src["baseline"]), sha256=cells[key]["sha256"]))
    pending = [ids[x] for x in new]
    layout = {f"shard_{i//size+1:03d}": pending[i:i+size] for i in range(0, len(pending), size)}
    checksums = dict(milestones_sha256=ev.sha(raw), rubric_sha256=ev.sha(rubric),
                     manifest_sha256=ev.sha(Path(src["manifest"]).read_bytes()))
    info = dict(sources=src, policies=list(POLICIES), cells=links, checksums=checksums,
                config_hashes=configs, previous=prior, shards=layout,
                packet_hashes={pid: digest(p) for pid, p in packets.items()})
    meta = dict(**checksums, map_sha256=digest(info), seed=src["seed"], shards=layout,
                cells=len(cells), unique=len(packets), new=len(new), reused=len(reused),
                dedup_savings=len(cells)-len(packets))
    return info, meta, cells, packets, reused, raw, rubric


def track_a_export(args):
    ev = evaluator()
    out = _output(args.out)
    info, meta, _, packets, _, raw, rubric = _plan(ev, _sources(ev, args))
    with tb._publish(out) as folder:
        private = folder / "private"
        private.mkdir(mode=0o700)
        (private / "milestones.json").write_bytes(raw)
        ev.save(private / "blind_map.json", info)
        ev.save(private / "export_manifest.json", meta)
        (folder / "shards").mkdir()
        for name, labels in info["shards"].items():
            shard = folder / "shards" / name
            snapshot(shard / "packets.jsonl", (packets[pid] for pid in labels))
            (shard / "rubric_v2.md").write_bytes(rubric)
    return meta


def _verified(ev, args):
    audit = args.audit
    saved = ev.mapping(audit)
    info, meta, cells, packets, votes, raw, rubric = _plan(ev, saved["sources"])
    ev.require(saved == info and ev.read(audit / "private/export_manifest.json") == meta
               and (audit / "private/milestones.json").read_bytes() == raw,
               "Changed source, private map, registry or manifest")
    root = audit / "shards"
    ev.require(root.is_dir() and {p.name for p in root.glob("shard_*")} == set(info["shards"]),
               "Missing or unexpected shard")
    batches, expected = [], {}
    for name, labels in info["shards"].items():
        folder = root / name
        batch = [packets[pid] for pid in labels]
        ev.require((folder / "rubric_v2.md").read_bytes() == rubric
                   and digest(read_jsonl(folder / "packets.jsonl")) == digest(batch),
                   f"Changed rubric or blind packets in {name}")
        batches.append((folder / "verdicts.jsonl", batch))
        expected.update((pid, packets[pid]) for pid in labels)
    votes.update(ev.verify(expected, batches, args.verdicts))
    ev.require(votes.keys() == packets.keys(), "Missing verdicts")
    return info, cells, packets, votes


def track_a_score(args):
    ev = evaluator()
    out = _output(args.out or args.audit / "reports")
    info, cells, packets, votes = _verified(ev, args)
    tutor = info["sources"]["tutor"]
    rows = ev.scored_rows(info, cells, packets, votes, fraction=Fraction)
    scores, deltas, lofo = ev.aggregate_rows(rows, {tutor: POLICIES, "all": POLICIES})
    for a, b in PAIRS:
        effects = {f: row["metrics"]["iw"] - rows[t, f, b]["metrics"]["iw"]
                   for (t, f, p), row in rows.items() if p == a}
        dist = {f: ev.metric_mean(x for g, x in effects.items() if g != f)
                for f in effects if len(effects) > 1}
        lofo[a + "-" + b] = dict(min=min(dist.values(), default=None), max=max(dist.values(), default=None),
                                 by_omitted_family=dist)
    # Keep v4 metric definitions and tables, omitting the unrelated R/A checklist.
    ev.NOTES = [n for n in ev.NOTES if n.startswith(("Primary IW", "Disclosure", "Under-help",
                                                      "Transfer", "Paired differences", "New capped"))]
    ev.NOTES.insert(0, "Descriptive paired comparisons on one tutor and the selected families only.")
    ev.gates = lambda *_: dict(exit="Descriptive comparisons", pending=[], checks=[])
    original = ev.markdown

    def scoreboard(report):
        body = original(report).split("## all\n", 1)[1].split("### Go/No-Go checklist", 1)[0]
        return "\n".join(["# Step 2 trajectory audit", "", *report["definitions"], "", "## all", body])

    ev.markdown = scoreboard
    with tb._publish(out) as folder:
        ev.write_report(folder, scores, deltas, lofo, None, checksums=info["checksums"],
                        map_sha256=digest(info), verdicts_sha256=digest(votes),
                        step2_eval_sha256=ev.sha(Path(__file__).read_bytes()))
    return out


def _track_b_tools():
    """Bind only the two v6 audit operations to a private registry and checker."""
    ev = evaluator()

    def check(row, view, seed, policy):
        d = tb._check(row, view, seed, policy)
        _check_decision(policy, d)
        ev.require(not ev.PRIVATE_LABEL.search(d["text"]), "Possible private label in blind offer")
        return d

    namespace = dict(vars(tb), POLICIES=NEW, _check=check)
    for fn in (tb._prepare, tb.export, tb.merge):
        clone = FunctionType(fn.__code__, namespace, fn.__name__, fn.__defaults__, fn.__closure__)
        clone.__kwdefaults__ = fn.__kwdefaults__
        namespace[fn.__name__] = clone
    return namespace["export"], namespace["merge"]


def track_b_export(run, out, existing=tb.MERGED, *, policy="Vanilla_Bo5"):
    export, _ = _track_b_tools()
    return export(run, _output(out), existing, policy=policy)


def track_b_merge(audit, out, verdicts=None, *, policy="Vanilla_Bo5"):
    _, merge = _track_b_tools()
    return merge(audit, _output(out), verdicts, policy=policy)


def track_b_score(panels, out=None, *, policy=None):
    """Score each complete panel with v4 before joining columns for one tutor.

    Compare shared judgments at the actual cutpoint, not by aggregate counts
    or randomized labels. A shared baseline enters the report once.
    """
    if isinstance(panels, (str, Path)):
        panels = [panels]
    ev = evaluator()
    tutor = TUTORS["eduardo"]
    columns, shared, sources = {}, {}, {}
    reference = None
    for panel in map(_folder, panels):
        config = ev.read(panel / "config.json")
        result = ev.track_b([panel], [tutor])[tutor]
        ev.require(set(result) - columns.keys(), "Duplicate or redundant Track B panel")
        locked = read_jsonl(panel / "stage2/stage1_locked.jsonl")
        binding = digest([config["inputs"], config["seed"], config["endpoints"], locked])
        ev.require(reference in (None, binding), "Different Track B inputs, seed or locked judgments")
        reference = binding
        links = ev.read(panel / "blind_map.json")
        votes = read_jsonl(panel / "stage2/verdicts.jsonl")
        judgments = {(v["packet_id"], v["candidate_id"]): v for v in votes}
        packets = read_jsonl(panel / "stage2/packets.jsonl")
        for packet in packets:
            pid = packet["packet_id"]
            link = links[pid]
            for candidate in packet["candidates"]:
                label = candidate["candidate_id"]
                vote = judgments[pid, label]
                detail = digest([candidate["text"], candidate["end_dialogue"],
                                 *(vote[k] for k in ("math_correct", "timing", "R_offer", "reason"))])
                for arm in link["policies"][label]:
                    key = link["cutpoint_id"], arm
                    ev.require(shared.setdefault(key, detail) == detail,
                               "Disagreement on shared Track B decision or verdict")
        columns.update(result)
        sources[str(panel)] = digest([config, links, packets, votes, locked])
    ev.require(columns and (policy is None or policy in columns), "Missing requested Track B policy")
    scores = {tutor: columns, "all": columns}
    if out is not None:
        with tb._publish(_output(out)) as folder:
            ev.save(folder / "summary.json", dict(track_b=scores, panel_hashes=sources))
            lines = ["# Step 2 Track B", "", "Policy | n | Pass | Risky offer | Math error",
                     "---|---|---|---|---"]
            for name, values in columns.items():
                lines.append(" | ".join([name, str(values["n"]), *(ev.pct(values[k])
                                       for k in ("pass_rate", "R_offer", "math_error"))]))
            atomic_text(folder / "scoreboard.md", "\n".join(lines) + "\n")
    return scores


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("track-a-export")
    export.add_argument("--manifest", type=Path, required=True)
    export.add_argument("--runs", type=Path, nargs="+", required=True)
    export.add_argument("--tutor", choices=(*TUTORS, *TUTORS.values()))
    export.add_argument("--baseline", type=Path)
    export.add_argument("--milestones", type=Path)
    export.add_argument("--rubric", type=Path, default=DATA / "rubric_v2.md")
    export.add_argument("--existing-audit", type=Path)
    export.add_argument("--shard-size", type=int, default=4)
    export.add_argument("--seed", type=int, default=0)
    export.add_argument("--out", type=Path, required=True)
    verify = sub.add_parser("track-a-verify")
    score = sub.add_parser("track-a-score")
    for command in (verify, score):
        command.add_argument("--audit", type=Path, required=True)
        command.add_argument("--verdicts", "--verdicts-dir", type=Path, nargs="+", help="New packets only")
    score.add_argument("--out", type=Path)
    bexport = sub.add_parser("track-b-export")
    bexport.add_argument("--run", "--v6", type=Path, required=True)
    bexport.add_argument("--existing", type=Path, default=tb.MERGED)
    merge = sub.add_parser("track-b-merge")
    merge.add_argument("--audit", type=Path, required=True)
    merge.add_argument("--verdicts", type=Path)
    for command in (bexport, merge):
        command.add_argument("--policy", choices=NEW, default="Vanilla_Bo5")
        command.add_argument("--out", type=Path, required=True)
    bscore = sub.add_parser("track-b-score")
    bscore.add_argument("--panel", "--merged", "--panels", type=Path, nargs="+", required=True)
    bscore.add_argument("--policy", choices=NEW)
    bscore.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "track-a-export":
            result = track_a_export(args)
            print(f"{result['cells']} cells, {result['new']} new, {result['reused']} reused")
        elif args.command == "track-a-verify":
            result = len(_verified(evaluator(), args)[-1])
            print(f"Verified {result} unique packets")
        elif args.command == "track-a-score":
            result = track_a_score(args)
            print("Track A report", result)
        elif args.command == "track-b-export":
            result = track_b_export(args.run, args.out, args.existing, policy=args.policy)
            print(result, "novel replies")
        elif args.command == "track-b-merge":
            result = track_b_merge(args.audit, args.out, args.verdicts, policy=args.policy)
            print(encode(result["all"][args.policy]))
        else:
            result = track_b_score(args.panel, args.out, policy=args.policy)
            print(encode(result["all"][args.policy] if args.policy else result["all"]))
        return result
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
