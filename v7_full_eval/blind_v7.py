"""Issue blind packets after a completed shard, then unlock one wave at a time.

Only the model-specific packets and their byte digests are for a reviewer.
Keep joins and votes private. Use job messages alone in fresh sessions.
Identical jobs are issued once but retain every logical consumer.

Without approved criteria Track A runs only the stall/help diagnostic.
Re-export completed records into a fresh directory when cards are available.
Never infer milestones from generation traces or post-tests.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import random
import re
import tempfile

from offline_judge_v7 import Judge, MODELS, _view, _ownership, _ids

ROOT = Path(__file__).resolve().parent
GEMMA, PHI = MODELS
QUOTA = {"A": 80, "B": 120}
IDENTIFIERS = {"A_offer": "offer_id", "A_progress": "cont_id", "B_reply": "candidate_id"}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def _parse(raw):
    def exact(pairs):
        result = dict(pairs)
        _require(len(result) == len(pairs), "Duplicate JSON key")
        return result
    obj = json.loads(raw, object_pairs_hook=exact)
    _require(isinstance(obj, dict), "Expected a JSON object")
    _encode(obj)
    return obj


def _identity(*parts):
    return _sha(_encode(["blind-v1", *parts]))


def _paths(shard, directory):
    _require(re.fullmatch(r"(?:S[1-8]|TB[1-4])", shard), "Expected one V3 shard")
    directory = Path(directory).resolve()
    relative = directory.relative_to(ROOT)
    _require(len(relative.parts) > 1 and relative.parts[0] in ("private", "runs"),
             "Choose a dedicated packet folder below private or runs")
    private = ROOT / "private" / "blind" / _identity(str(relative)) / shard
    _require(directory != ROOT and directory not in private.parents and private not in directory.parents
             and directory != private and private.resolve() == private, "Private mapping must remain separate")
    return directory, private


def _put(path, raw):
    """Immutable files. A repeated export must be byte-for-byte identical."""
    _require(path.resolve() == path, "Linked output path")
    path.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
    if path.exists():
        _require(path.is_file() and path.stat().st_nlink == 1 and path.read_bytes() == raw,
                 "Frozen output changed. Use a fresh directory for a new version.")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            try:
                os.link(tmp, path)
            except FileExistsError:
                _require(not path.is_symlink() and path.read_bytes() == raw, "Conflicting concurrent output")
        finally:
            tmp.unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _freeze(path, raw):
    _put(path, raw)
    _put(path.with_suffix(path.suffix + ".sha256"), (_sha(raw) + "\n").encode())


def _read(path):
    _require(path.resolve() == path, "Linked input file")
    raw = path.read_bytes()
    _require((_sha(raw) + "\n").encode() == path.with_suffix(path.suffix + ".sha256").read_bytes(),
             "Frozen file hash mismatch")
    return raw


def _project(shard, records, criteria):
    """Allowlist the observed data. No traces, grades, transfers or paid call metadata."""
    track = "A" if shard.startswith("S") else "B"
    rows = {}
    for r in records:
        _require(r["track"] == track, "Wrong track for shard")
        ids = {key: r[key] for key in ("family", "tutor", "policy")}
        _require(all(type(x) is str and x.strip() for x in ids.values()), "Invalid case identity")
        case = _identity(shard, ids)
        _require(case not in rows, "Duplicate family, tutor and method")
        row = dict(_view(r["problem"], r["dialogue"], track), **ids)
        if track == "B":
            decision, = r["decisions"]
            text, stop = decision["text"], decision["stop"]
            _require(type(stop) is bool and type(text) is str and (text == "" if stop else text.strip()),
                     "Malformed cutpoint decision")
            row.update(text=text, stop=stop)
        elif criteria is not None:
            _require(type(criteria.get(r["family"])) is dict, "Incomplete approved criteria")
            row["criteria"] = criteria[r["family"]]
        rows[case] = row
    _require(rows, "Cannot issue an empty shard")
    return dict(version=1, shard=shard, track=track, rows=rows,
                criteria_missing=track == "A" and criteria is None)


def _phi(shard, rows, quota):
    """Sample on identities only. Cycle through methods, then families.

    Keep both tutors per method/family when available. Complete two-tutor
    panels have even quotas, so pairs stay intact.
    """
    groups = defaultdict(lambda: defaultdict(list))
    for key, row in rows.items():
        groups[row["policy"]][row["family"]].append(key)
    methods = sorted(groups, key=lambda m: _identity(shard, "method", m))
    available = {m: sorted(groups[m], key=lambda f: _identity(shard, m, f)) for m in methods}
    selected = []
    while methods:
        for m in methods:
            family = available[m].pop()
            selected.extend(sorted(groups[m][family]))
            if len(selected) >= quota:
                return selected[:quota]
        methods = [m for m in methods if available[m]]
    return selected


def _selection(panel, model):
    _require(model in MODELS, "Unregistered judge model")
    keys = sorted(panel["rows"]) if model == GEMMA else _phi(
        panel["shard"], panel["rows"], QUOTA[panel["track"]])
    return {k: panel["rows"][k] for k in keys}


def _job_id(job):
    packet = _parse(job["messages"][1]["content"])
    return packet[IDENTIFIERS.get(job["role"], "packet_id")]


def _ready(panel, model, locks, wave):
    """Replay validated locks, stopping each branch at its first unresolved votes."""
    judge = Judge(model)
    ready, joins = {}, defaultdict(list)

    def use(job, message_index):
        key = _job_id(job)
        if key in locks:
            if key not in judge.votes:
                judge.submit(job, locks[key])
            return locks[key]
        ready[key] = job
        joins[key].append(dict(case=case, role=job["role"], message_index=message_index))
        return None

    for case, row in _selection(panel, model).items():
        problem, dialogue = row["problem"], row["prefix"]
        if panel["track"] == "B":
            state = judge.state(problem, dialogue)
            if use(state, len(dialogue)) is not None:
                use(judge.reply(state, row["text"], row["stop"]), len(dialogue) + 1)
            continue
        criteria = row.get("criteria")
        previous = None
        for n in range(1, len(dialogue) + 1, 2):
            prefix = dialogue[:n]
            last = n == len(dialogue)
            if criteria is not None:
                head = judge.prefix(problem, prefix, criteria)
                vote = use(head, n)
                if vote:
                    owners = _ownership(prefix, _ids(criteria), vote["milestones"])
                    _require(previous is None or previous == owners, "First attribution changed across prefixes")
            if last:
                if criteria is not None and vote:
                    use(judge.trajectory(problem, dialogue, criteria), n)
                break
            stall = judge.stall(problem, prefix)
            locked = use(stall, n + 1)
            if not locked or (criteria is not None and not vote):
                break
            text = dialogue[n]["content"]
            help_ready = not locked["stall_turns"] or use(judge.help(stall, text), n + 1)
            if criteria is not None:
                offer = judge.offer(head, text)
                tv = use(offer, n + 1)
                if not tv or not help_ready:
                    break
                sv = use(judge.progress(offer, dialogue[n+1]["content"]), n + 2)
                if not sv:
                    break
                previous = dict(owners)
                previous.update({m: n+1 for m in tv["disclosed_milestones"]})
                previous.update({m: n+2 for m in sv["new_student_milestones"]})
            elif not help_ready:
                break
    _require(locks.keys() == judge.votes.keys(), "Extraneous or premature vote")
    keys = sorted(ready)
    random.Random(_identity(model, panel["shard"], wave)).shuffle(keys)
    return b"".join(_encode(ready[k]) + b"\n" for k in keys), dict(joins)


def _packet(directory, model, shard, wave):
    stem = shard if wave == 1 else f"{shard}_w{wave:02d}"
    return directory / model / (stem + "_blind_packets.jsonl")


def _publish(directory, private, panel, model, wave, batch):
    raw, joins = batch
    path = _packet(directory, model, panel["shard"], wave)
    mapping = private / model / f"wave{wave}.json"
    _freeze(mapping, _encode(dict(sha256=_sha(raw), joins=joins)))
    if raw:
        _freeze(path, raw)
    return dict(wave=wave, count=len(joins), sha256=_sha(raw) if raw else None,
                packets=str(path.relative_to(directory)) if raw else None,
                cases=len(_selection(panel, model)), complete=not raw,
                awaiting_criteria=panel["criteria_missing"])


def export(shard: str, records: list[dict], directory: Path, criteria=None):
    """First wave for Gemma and the preregistered quota of Phi cases."""
    directory, private = _paths(shard, directory)
    panel = _project(shard, records, criteria)
    batches = {m: _ready(panel, m, {}, 1) for m in MODELS}
    _freeze(private / "panel.json", _encode(panel))
    return {m: _publish(directory, private, panel, m, 1, batches[m]) for m in MODELS}


def _votes(raw, model, joins, packet_sha, backend):
    votes = {}
    for line in raw.splitlines():
        data = _parse(line)
        _require(set(data) == {"model", "role", "id", "vote", "backend_id", "packets_sha256"},
                 "Wrong vote envelope")
        key = data["id"]
        _require(data["model"] == model and data["packets_sha256"] == packet_sha and
                 key in joins and data["role"] == joins[key][0]["role"], "Vote/packet mismatch")
        _require(type(data["backend_id"]) is str and data["backend_id"].strip(), "Missing backend identity")
        backend = backend or data["backend_id"]
        _require(data["backend_id"] == backend and key not in votes, "Backend drift or duplicate vote")
        _require(type(data["vote"]) is dict, "Invalid verdict")
        votes[key] = data["vote"]
    _require(votes.keys() == joins.keys(), "Incomplete votes")
    return votes, backend


def advance(shard, directory, model, wave, votes, sha256):
    """Validate a complete collaborator return, freeze it and reveal the next wave.

    Replaying the same command after interruption is safe. The coordinator
    supplies the exact SHA-256 of the collaborator's returned vote file.
    """
    directory, private = _paths(shard, directory)
    _require(model in MODELS and type(wave) is int and 1 <= wave <= 64, "Invalid judge or wave")
    panel = _parse(_read(private / "panel.json"))
    _require(panel["version"] == 1 and panel["shard"] == shard, "Unknown panel")
    raw = Path(votes).read_bytes()
    _require(_sha(raw) == sha256, "Returned vote file hash mismatch")
    locks, backend = {}, None
    for w in range(1, wave+1):
        jobs = _read(_packet(directory, model, shard, w))
        binding = _parse(_read(private / model / f"wave{w}.json"))
        _require(binding["sha256"] == _sha(jobs), "Packet digest differs from its binding")
        if w == wave:
            expected, joins = _ready(panel, model, locks, w)
            _require(expected == jobs and joins == binding["joins"], "Packet or private join drift")
        lock = private / model / f"votes{w}.jsonl"
        source = raw if w == wave else _read(lock)
        new, backend = _votes(source, model, binding["joins"], _sha(jobs), backend)
        _require(not locks.keys() & new.keys(), "Duplicate cross-wave verdict")
        locks.update(new)
    # Reconstruct every dependency and run Judge.submit before a single
    # candidate, continuation or previously withheld state is written.
    batch = _ready(panel, model, locks, wave + 1)
    _freeze(private.parent / model / "backend.json", _encode(dict(backend_id=backend)))
    _freeze(lock, raw)
    return _publish(directory, private, panel, model, wave + 1, batch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["advance"])
    parser.add_argument("--shard", required=True)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--model", required=True, choices=MODELS)
    parser.add_argument("--wave", required=True, type=int)
    parser.add_argument("--votes", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(advance(args.shard, args.directory, args.model, args.wave, args.votes, args.sha256)))


if __name__ == "__main__":
    main()
