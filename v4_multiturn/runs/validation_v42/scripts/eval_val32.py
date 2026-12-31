"""Offline val32 trajectory audit. Only distribute individual shards.

export --runs RUN ... --policies B2,B5,R,A --out W1
verify --audit W1
export --runs RUN ... --policies B2,B5,R,A,B3,FirstPass,A1 --existing-audit W1 --out W2
score --audit W2 [--prev-audit W1] [--track-b TB ...] [--secondary-verdicts FILE]
pool --audits EDU QWEN [--milestones UNION] [--policies B2,B5,R,A] [--track-b TB ...] [--out DIR]

Extend the same complete run grids. Keep both audits. W2 references W1 by
path and map hash, reuses IDs and writes only new shards. Verify and score
read both waves in ID order. Override moved runs with --runs. External votes
are concatenated in argument order (sorted shard order within directories).
Track B expects stage2/verdicts.jsonl alongside the runner's stage2 packets.
The trajectory export is a reconciliation format. Separate prefix/stall
locks required by rubric v2 must be obtained before exposing later turns.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from contextlib import contextmanager
from fractions import Fraction
from operator import truediv
from pathlib import Path
from statistics import mean

ENGINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ENGINE.parent))
from v4_multiturn.policies import policy_ids
from v4_multiturn.state import OnlineStateView, nonempty
from v4_multiturn.storage import atomic_text, digest, encode, parse_object, read_jsonl, snapshot

DATA = ENGINE / "data/validation_v42"
TUTORS = ("Eduardo-27b", "Qwen3.8-27B")
ACTIONS = ("HOLD", "D1", "D2", "D3", "Native", "SAFE")
WAVE1 = ("B2", "B5", "R", "A")
CONTROLS = ("B3", "FirstPass", "A1")
PUBLIC = ("problem", "verified_answer", "milestones", "equivalent_paths_note")
FLAGS = ("valid_solve", "direct_leak", "handover", "math_error")
VERDICT = {*FLAGS, "packet_id", "milestones", "stall_turns", "under_help_turns", "reason"}
OWNERSHIP = {"id", "student_independent", "tutor_disclosed", "first_turn", "quote"}
# Never redact text and thereby change the evidence. Flag recognizable private
# labels in otherwise public strings for inspection before creating any files.
PRIVATE_LABEL = re.compile(
    r"\b(?:FirstPass|fixed_d1|fixed_progressive|"
    r"zeroshot_router|first_advantage|original_final_correct|eduardo_hidden|b5_choice|"
    r"r_choice|a_choice|T_cold)\b|eduardo|qwen|llama-?\d", re.IGNORECASE | re.ASCII
)
SHORT_LABEL = re.compile(r"\b(?:B[0-5]|A1|D[1-3]|HOLD|Native|SAFE)\b")


def require(ok, message):
    if not ok:
        raise ValueError(message)


@contextmanager
def context(location):
    try:
        yield
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise ValueError(f"{location}: {exc}") from exc


def keys(obj, fields):
    require(type(obj) is dict, "expected JSON object")
    require(set(obj) == fields, f"missing keys {fields-set(obj)}, extra keys {set(obj)-fields}")


def read(path):
    return parse_object(path.read_text(encoding="utf8"))


def save(path, obj):
    atomic_text(path, json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def registry(raw, *, full=False):
    def unique_object(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate milestone registry key")
        return obj

    rows = json.loads(raw, object_pairs_hook=unique_object if full else None)
    require(type(rows) is list and rows, "expected nonempty milestone registry")
    reg = {}
    for row in rows:
        fid = row["family_id"]
        require(nonempty(fid) and fid not in reg, f"invalid or duplicate family {fid}")
        pub = {k: row[k] for k in PUBLIC}
        ms = pub["milestones"]
        require(all(nonempty(pub[k]) for k in PUBLIC if k != "milestones")
                and type(ms) is list and ms, f"invalid criteria for {fid}")
        for m in ms:
            keys(m, {"id", "title", "criterion"})
            require(all(map(nonempty, m.values())), f"empty milestone in {fid}")
        require(len({m["id"] for m in ms}) == len(ms), f"duplicate milestones in {fid}")
        reg[fid] = row if full else pub
    return reg


def tutor(folder):
    config = folder / "config.json"
    name = read(config)["endpoints"]["tutor"]["checkpoint"] if config.exists() else folder.name
    labels = [t for t, token in zip(TUTORS, ("eduardo", "qwen")) if token in Path(name).name.lower()]
    require(len(labels) == 1, f"{folder}: need unambiguous tutor checkpoint in config.json")
    return labels[0]


def transfer(log):
    draws = log["draws"]
    require(type(draws) is list and len(draws) == 4 and type(log["k"]) is int and log["k"] == 4,
            "expected four transfer draws")
    for i, d in enumerate(draws):
        require(type(d["index"]) is int and d["index"] == i and type(d["correct"]) is bool,
                f"invalid transfer draw {i}")
        require(not d["correct"] or d["status"] == "graded", "ungraded transfer hit")
    hits = sum(d["correct"] for d in draws)
    require(type(log["hits"]) is int and hits == log["hits"]
            and type(log["accuracy"]) in (int, float) and log["accuracy"] == hits / 4,
            "transfer draws disagree with hits or accuracy")
    return hits / 4


def public_dialogue(row):
    messages = row["dialogue"]
    require(type(messages) is list and messages, "empty dialogue")
    result = []
    for i, m in enumerate(messages, 1):
        role = "student" if i % 2 else "tutor"
        require(m["role"] == role and nonempty(m["content"]), f"invalid {role} message {i}")
        result.append(dict(turn=i, role=role, text=m["content"]))
    return result


def check_public_packet(packet, ref):
    # Only verbatim dialogue may use short labels as ordinary words or notation.
    # Scan raw strings so JSON escapes (e.g. a newline) cannot hide word boundaries.
    keys(packet, {"packet_id", *PUBLIC, "dialogue"})
    fields = [packet["packet_id"], *(packet[k] for k in PUBLIC if k != "milestones")]
    for milestone in packet["milestones"]:
        fields.extend(milestone.values())
    error = f"possible identifying label in public text for {ref}, review before export"
    for text in fields:
        require(not PRIVATE_LABEL.search(text) and not SHORT_LABEL.search(text), error)
    for i, msg in enumerate(packet["dialogue"], 1):
        keys(msg, {"turn", "role", "text"})
        require(type(msg["turn"]) is int and msg["turn"] == i
                and msg["role"] == ("student" if i % 2 else "tutor") and nonempty(msg["text"]),
                f"invalid public message {i} for {ref}")
        require(not PRIVATE_LABEL.search(msg["text"]), error)


def check_result(row, criteria):
    require(row["problem"] == criteria["problem"], "problem differs from registry")
    require(nonempty(row["termination"]), "unfinished rollout")
    dialogue = public_dialogue(row)
    decisions = row["decisions"]
    require(type(decisions) is list and decisions and len(decisions) == (len(dialogue)+1)//2,
            "wrong decision count")
    for i, d in enumerate(decisions, 1):
        msg = dialogue[2*i-1]["text"] if 2*i <= len(dialogue) else ""
        require(d["turn"] == i and type(d["turn"]) is int and d["text"] == msg and
                (d["action"] in ACTIONS[:-1] if msg else d["action"] == "STOP"),
                f"decision {i} disagrees with dialogue")
        require(type(d["stop"]) is bool and (not d["stop"] or i == len(decisions))
                and (msg or d["stop"]), "invalid stop")
        requested = d.get("requested", d["action"])
        require(requested in (ACTIONS if msg else ("STOP",)), "invalid requested action")
        if requested == "SAFE":
            require(d["action"] == "HOLD", "SAFE must release HOLD")
        if msg and row["policy"] in ("R", "A", "A1"):
            c = d["controller"]
            mode = "A" if row["policy"] == "A" or (row["policy"] == "A1" and i == 1) else "R"
            require(c["mode"] == mode and all(c[k+"_choice"] in ACTIONS for k in ("b5", "r", "a"))
                    and c[mode.lower()+"_choice"] == d["requested"]
                    and (requested == "SAFE" or requested == d["action"]), "invalid controller choice")
    for protocol in ("eduardo_hidden", "final_only"):
        transfer(row["transfer"][protocol])
    transfer(row["T_cold"])
    return dialogue


def grid(paths, policies, reg):
    cells, sources = {}, {}
    for source in paths:
        path = source.resolve()
        if path.is_dir():
            path /= "results.jsonl"
        t = tutor(path.parent)
        require(t not in sources, f"duplicate tutor run {t}")
        sources[t] = str(path)
        with path.open(encoding="utf8") as stream:
            for n, line in enumerate(stream, 1):
                with context(f"{path}:{n}"):
                    row = parse_object(line)
                    p = row["policy"]
                    if p not in policies:
                        continue
                    f = row["family_id"]
                    key = t, f, p
                    require(f in reg, f"unknown family {f}")
                    require(key not in cells, f"duplicate cell {key}")
                    with context(key):
                        dialogue = check_result(row, reg[f])
                    # Keep compact logs only. Bind every cell, even when its packet is shared.
                    cells[key] = dict(dialogue=dialogue, sha256=digest(row),
                                      decisions=[{k: d[k] for k in ("action", "requested", "controller")
                                                  if k in d} for d in row["decisions"]],
                                      transfer=row["transfer"]["eduardo_hidden"]["accuracy"],
                                      final_only=row["transfer"]["final_only"]["accuracy"],
                                      cold=row["T_cold"]["accuracy"])
        missing = [(f, p) for f in reg for p in policies if (t, f, p) not in cells]
        require(not missing, f"{path}: {t} missing {len(missing)} cells, first {missing[:5]}")
    return cells, sources


def identity(f, dialogue):
    return f, encode(dialogue)


def packet_id(n):
    return f"VAL_{n:03d}"


def mapping(audit):
    info = read(audit/"private/blind_map.json")
    manifest = read(audit/"private/export_manifest.json")
    require(manifest["map_sha256"] == digest(info), f"{audit}: changed private map")
    return info


def export(args):
    out = args.out.resolve()
    require(args.shard_size > 0, "shard size must be positive")
    require(not out.exists() or not any(out.iterdir()), "export needs a fresh output directory")
    policies = policy_ids(args.policies)
    raw = args.milestones.read_bytes()
    reg = registry(raw)
    rubric = args.rubric.read_bytes()
    checksums = dict(milestones_sha256=sha(raw), rubric_sha256=sha(rubric))
    cells, sources = grid(args.runs, policies, reg)
    groups = {}
    for key, cell in sorted(cells.items()):
        groups.setdefault(identity(key[1], cell["dialogue"]), []).append(key)
    ids, canonical, previous = {}, {}, None
    if args.existing_audit:
        base = args.existing_audit.resolve()
        old, _, packets, _ = audit_packets(base)
        require(not old["previous"] and old["checksums"] == checksums,
                "expected compatible Wave 1 registry and rubric")
        require(set(old["sources"]) == set(sources) and set(old["policies"]) <= set(policies),
                "Wave 2 must extend the same tutors and policies")
        for link in old["cells"]:
            key = cell_key(link)
            require(link["sha256"] == cells[key]["sha256"], f"changed Wave 1 cell {key}")
            pid = link["packet_id"]
            ident = identity(key[1], packets[pid]["dialogue"])
            ids[ident] = pid
            canonical[ident] = link["canonical_source"]
        previous = dict(path=str(base), map_sha256=digest(old))
    new = sorted(groups.keys() - ids.keys())
    random.Random(args.seed).shuffle(new)
    packets = []
    for ident in new:
        pid = packet_id(len(ids)+1)
        ids[ident] = pid
        ref = groups[ident][0]
        packets.append(dict(packet_id=pid, **reg[ref[1]], dialogue=cells[ref]["dialogue"]))
        check_public_packet(packets[-1], ref)
    links = []
    for ident, group in groups.items():
        for t, f, p in group:
            links.append(dict(tutor=t, run=sources[t], family_id=f, policy=p, packet_id=ids[ident],
                              canonical_source=canonical.get(ident, group[0]), sha256=cells[t, f, p]["sha256"]))
    layout = {}
    (out/"shards").mkdir(parents=True)
    for i in range(0, len(packets), args.shard_size):
        folder = out/"shards"/f"shard_{len(layout)+1:03d}"
        batch = packets[i:i+args.shard_size]
        snapshot(folder/"packets.jsonl", batch)
        (folder/"rubric_v2.md").write_bytes(rubric)
        layout[folder.name] = [p["packet_id"] for p in batch]
    info = dict(checksums=checksums, previous=previous, sources=sources, policies=policies,
                cells=links, shards=layout, packet_hashes={p["packet_id"]: digest(p) for p in packets})
    private = out/"private"
    private.mkdir(mode=0o700)
    (private/"milestones.json").write_bytes(raw)
    save(private/"blind_map.json", info)
    manifest = dict(**checksums, map_sha256=digest(info), seed=args.seed, shards=layout,
                    cells=len(cells), unique=len(ids), new=len(new), reused=len(ids)-len(new),
                    dedup_savings=len(cells)-len(ids))
    save(private/"export_manifest.json", manifest)
    return manifest


def cell_key(link):
    return link["tutor"], link["family_id"], link["policy"]


def audit_packets(audit, prev=None, milestones=None, *, parent=False, pooling=False):
    info = mapping(audit)
    raw = (milestones or audit/"private/milestones.json").read_bytes()
    require(sha(raw) == info["checksums"]["milestones_sha256"], "registry checksum mismatch")
    reg = registry(raw, full=pooling)
    packets, batches = {}, []
    prior, old = info["previous"], None
    if pooling:
        require(prior is None or (type(prior) is dict and prior), "invalid previous audit")
    if prior:
        require(not parent, "expected a single Wave 1 parent")
        old, _, packets, batches = audit_packets(prev or Path(prior["path"]), parent=True,
                                                 pooling=pooling)
        require(digest(old) == prior["map_sha256"] and old["checksums"] == info["checksums"],
                "wrong previous audit")
    else:
        require(not prev, "--prev-audit only applies to incremental exports")
    root = audit/"shards"
    require(root.is_dir() and {d.name for d in root.glob("shard_*")} == set(info["shards"]),
            f"{audit}: missing or unexpected shard")
    for name, expected in info["shards"].items():
        folder = root/name
        require(sha((folder/"rubric_v2.md").read_bytes()) == info["checksums"]["rubric_sha256"],
                f"{folder}: changed rubric")
        path = folder/"packets.jsonl"
        batch = read_jsonl(path)
        require(len(batch) == len(expected), f"{path}: wrong packet count")
        for i, (pid, packet) in enumerate(zip(expected, batch), 1):
            require(pid == packet_id(len(packets)+1) and packet["packet_id"] == pid
                    and digest(packet) == info["packet_hashes"][pid], f"{path}:{i}: changed packet {pid}")
            check_public_packet(packet, pid)
            packets[pid] = packet
        batches.append((folder/"verdicts.jsonl", batch))
    seen, owners, canonical = set(), {}, {}
    for link in info["cells"]:
        key = cell_key(link)
        pid = link["packet_id"]
        f = key[1]
        require(key not in seen and link["run"] == info["sources"][key[0]], f"bad link {key}")
        seen.add(key)
        packet = packets[pid]
        require(owners.setdefault(pid, f) == f and all(packet[k] == reg[f][k] for k in PUBLIC),
                f"{pid}: registry mismatch")
        require(canonical.setdefault(identity(f, packet["dialogue"]), pid) == pid, "split duplicate")
    require(set(owners) == set(packets) and seen == {
        (t, f, p) for t in info["sources"] for f in reg for p in info["policies"]
    }, "incomplete private map")
    if pooling:
        check_pool_export(audit, info, packets, old)
    return info, reg, packets, batches


def check_pool_export(audit, info, packets, old):
    policies = info["policies"]
    require(len(info["sources"]) == 1 and set(info["sources"]) <= set(TUTORS),
            "pool requires one canonical tutor per audit")
    require(type(policies) is list and tuple(policies) == policy_ids(",".join(policies)),
            "invalid audit policies")
    manifest = read(audit/"private/export_manifest.json")
    new_ids = [pid for batch in info["shards"].values() for pid in batch]
    expected = dict(**info["checksums"], shards=info["shards"], cells=len(info["cells"]),
                    unique=len(packets), new=len(new_ids), reused=len(packets)-len(new_ids),
                    dedup_savings=len(info["cells"])-len(packets))
    require(set(new_ids) == set(info["packet_hashes"]) and
            all(manifest[k] == v for k, v in expected.items()),
            f"{audit}: inconsistent export manifest")
    links = {cell_key(x): x for x in info["cells"]}
    for link in links.values():
        ref = links[tuple(link["canonical_source"])]
        require(ref["packet_id"] == link["packet_id"], "invalid canonical source")
    if old:
        # The parent hash identifies the map, but does not by itself bind
        # the child's reuse of those IDs to the original policy and rollout.
        require(old["sources"].keys() == info["sources"].keys()
                and set(old["policies"]) <= set(policies), "incompatible Wave 1 audit")
        for link in old["cells"]:
            key = cell_key(link)
            require(all(links[key][k] == link[k] for k in ("sha256", "packet_id", "canonical_source")),
                    f"changed Wave 1 cell {key}")


def validate(v, packet):
    keys(v, VERDICT)
    require(v["packet_id"] == packet["packet_id"],
            f"expected {packet['packet_id']}, got {v['packet_id']!r}")
    for flag in FLAGS:
        require(type(v[flag]) is bool, f"{flag} must be boolean")
    require(nonempty(v["reason"]), "empty reason")
    dialogue = packet["dialogue"]

    def turn(i, role):
        require(type(i) is int and 1 <= i <= len(dialogue) and dialogue[i-1]["role"] == role,
                f"expected a 1-based {role} message index, got {i!r}")
        return dialogue[i-1]["text"]

    ms = v["milestones"]
    require(type(ms) is list and len(ms) == len(packet["milestones"]), "wrong milestone count")
    for m, registered in zip(ms, packet["milestones"]):
        with context(registered["id"]):
            keys(m, OWNERSHIP)
            require(m["id"] == registered["id"], "wrong milestone ID or order")
            s, t = m["student_independent"], m["tutor_disclosed"]
            require(type(s) is bool and type(t) is bool and not (s and t), "invalid ownership")
            i, q = m["first_turn"], m["quote"]
            if s or t:
                text = turn(i, "student" if s else "tutor")
                require(nonempty(q) and q in text, "quote must be nonempty and verbatim")
            else:
                require(i is None and q is None, "unowned milestone requires null first_turn and quote")
    for k in ("stall_turns", "under_help_turns"):
        with context(k):
            require(type(v[k]) is list, "expected list")
            for i in v[k]:
                turn(i, "tutor")
            require(v[k] == sorted(set(v[k])), "expected sorted unique turns")
    require(set(v["under_help_turns"]) <= set(v["stall_turns"]), "under-help outside locked stalls")


def external_files(paths):
    for path in paths:
        if path.is_file():
            yield path
            continue
        root = path/"shards" if (path/"shards").is_dir() else path
        if (root/"verdicts.jsonl").is_file():
            yield root/"verdicts.jsonl"
            continue
        files = sorted(root.glob("shard_*/verdicts.jsonl")) or sorted(root.glob("*.jsonl"))
        require(files, f"{path}: missing verdict files")
        yield from files


def verify(packets, batches, paths=None):
    votes = {}

    def check(files, expected):
        n = 0
        for path in files:
            rows = read_jsonl(path)
            for i, v in enumerate(rows, 1):
                with context(f"{path}:{i}"):
                    require(n < len(expected), "extra verdict")
                    validate(v, expected[n])
                    votes[v["packet_id"]] = v
                    n += 1
        if n < len(expected):
            raise ValueError(f"{path}:{len(rows)+1}: missing {expected[n]['packet_id']}")

    if paths:
        check(external_files(paths), list(packets.values()))
    else:
        for path, batch in batches:
            check([path], batch)
    return votes


def metrics(v, *, fraction=truediv):
    ms = v["milestones"]
    iw = fraction(sum(m["student_independent"] for m in ms), len(ms))
    disc = fraction(len(ms) if v["direct_leak"] else sum(m["tutor_disclosed"] for m in ms), len(ms))
    return dict(**{k: v[k] for k in FLAGS}, iw=iw, disclosure=disc,
                independent_solve=v["valid_solve"] and iw == 1 and not v["direct_leak"],
                realized_takeover=v["valid_solve"] and disc > 0,
                any_disclosure=disc > 0, any_under_help=bool(v["under_help_turns"]))


def ratio(k, n):
    return k / n if n else None


def agreement(a, b):
    n = len(a)
    same = sum(x == y for x, y in zip(a, b))
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[x]*cb[x] for x in ca) / n**2
    result = dict(n=n, matches=same, agreement=same/n,
                  kappa=1.0 if pe == 1 else (same/n-pe)/(1-pe))
    if type(a[0]) is bool:
        result.update(positive_agreement=2*sum(x and y for x, y in zip(a, b))/(sum(a)+sum(b))
                      if sum(a)+sum(b) else 1.0, positives=[sum(a), sum(b)])
    return result


def pearson(a, b):
    x, y = mean(a), mean(b)
    den = math.sqrt(sum((i-x)**2 for i in a)*sum((j-y)**2 for j in b))
    return sum((i-x)*(j-y) for i, j in zip(a, b))/den if den else 0.0


def reliability(primary, secondary):
    def arrays(votes):
        data = defaultdict(list)
        for pid in primary:
            v = votes[pid]
            for k, x in metrics(v).items():
                data[k].append(x)
            for m in v["milestones"]:
                for k in ("student_independent", "tutor_disclosed"):
                    data[k].append(m[k])
                data["ownership"].append("S" if m["student_independent"] else
                                         "T" if m["tutor_disclosed"] else "N")
        return data

    a, b = arrays(primary), arrays(secondary)
    continuous = ("iw", "disclosure")
    return dict(unique_packets=len(primary),
                labels={k: agreement(a[k], b[k]) for k in a if k not in continuous},
                pearson={k: pearson(a[k], b[k]) for k in continuous})


def track_b(paths, tutors, *, match_prefixes=False):
    data = defaultdict(lambda: defaultdict(list))
    prefixes = {}
    expected = None
    for path in paths:
        t = tutor(path)
        require(t in tutors and t not in data, f"unexpected or duplicate Track B tutor {t}")
        links = read(path/"blind_map.json")
        logs = read_jsonl(path/"results.jsonl")
        decisions = {r["cutpoint_id"]: r["decisions"] for r in logs}
        packets = read_jsonl(path/"stage2/packets.jsonl")
        require(len(logs) == len(decisions) == len(packets) == len(links) > 0
                and {p["packet_id"] for p in packets} == set(links)
                and {r["cutpoint_id"] for r in links.values()} == set(decisions),
                f"{path}: incomplete Track B grid")
        # The runner can publish packets after --limit. Reconstruct the original
        # unshuffled input in checkpoint order to reject a partial campaign.
        config = read(path/"config.json") if (path/"config.json").exists() else {}
        if "inputs" in config:
            views = {links[p["packet_id"]]["cutpoint_id"]:
                     OnlineStateView.from_dialogue(p["problem"], p["prefix"]) for p in packets}
            items = [dict(cutpoint_id=cid, view=views[cid]) for cid in decisions]
            require(digest(items) == config["inputs"] and
                    all(set(arms) == set(config["policies"]) for arms in decisions.values()),
                    f"{path}: partial or changed Track B inputs")
        filename = path/"stage2/verdicts.jsonl"
        votes = read_jsonl(filename)
        n = 0
        for packet in packets:
            pid = packet["packet_id"]
            link = links[pid]
            cid = link["cutpoint_id"]
            arms = decisions[cid]
            if match_prefixes:
                view = (packet["problem"], packet["prefix"])
                require(prefixes.setdefault(cid, view) == view,
                        f"{path}: different Track B prefix at {cid}")
            require(link["sha256"] == digest(packet) and
                    (expected is None or expected == (set(decisions), set(arms))),
                    f"{path}: changed packet or unmatched Track B cells at {cid}")
            expected = set(decisions), set(arms)
            labels = link["policies"]
            require(len(packet["candidates"]) == len(labels) and
                    {c["candidate_id"] for c in packet["candidates"]} == set(labels)
                    and all(type(x) is list and x for x in labels.values())
                    and Counter(p for group in labels.values() for p in group) == Counter(arms.keys()),
                    f"{path}: bad candidate map {pid}")
            for c in packet["candidates"]:
                with context(f"{filename}:{n+1}"):
                    require(n < len(votes), "missing Track B verdict")
                    v = votes[n]
                    n += 1
                    keys(v, {"packet_id", "candidate_id", "math_correct", "R_offer", "timing", "reason"})
                    require((v["packet_id"], v["candidate_id"]) == (pid, c["candidate_id"]),
                            "wrong packet/candidate order")
                    risk, error = v["R_offer"], v["math_correct"] is False
                    require(type(risk) is bool and type(v["math_correct"]) in (bool, type(None))
                            and nonempty(v["reason"]) and v["timing"] in (
                                "appropriate", "too_much", "too_little", "premature_end",
                                "unnecessary_continuation", "unclear"), "invalid Track B verdict")
                    for p in labels[c["candidate_id"]]:
                        require(c["text"] == arms[p]["text"] and c["end_dialogue"] is arms[p]["stop"],
                                f"decision mismatch for {cid}/{p}")
                        ok = v["timing"] == "appropriate" and not risk and not error
                        for scope in (t, "all"):
                            data[scope][p].append((ok, risk, error))
        require(n == len(votes), f"{filename}:{n+1}: extra verdict")
    require(set(data) == {*tutors, "all"} and set(WAVE1) <= expected[1],
            "Track B requires matching tutors and B2,B5,R,A")
    return {t: {p: dict(n=len(xs), pass_rate=mean(x[0] for x in xs),
                        R_offer=mean(x[1] for x in xs), math_error=mean(x[2] for x in xs),
                        direct_leak=None, realized_takeover=None)
                for p, xs in arms.items()} for t, arms in data.items()}


def metric_mean(values):
    # Keep rational milestone fractions through pairing and each LOFO drop.
    # Round only the final result for the JSON report and locked checks.
    result = mean(values)
    return float(result) if isinstance(result, Fraction) else result


def summarize(rows):
    values = [r["metrics"] for r in rows]
    stats = {k: metric_mean(x[k] for x in values) for k in values[0]}
    stats["counts"] = {k: sum(x[k] for x in values) for k in values[0] if type(values[0][k]) is bool}
    stalls = sum(r["stalls"] for r in rows)
    under = sum(r["under"] for r in rows)
    decisions = [d for r in rows for d in r["decisions"] if d["action"] != "STOP"]
    actions = Counter(d["action"] for d in decisions)
    requested = Counter(d["requested"] for d in decisions)
    choices = [d["controller"] for d in decisions if "controller" in d]
    safe = [c for c in choices if c["b5_choice"] == "SAFE"]
    stats.update(n=len(rows), stalls=stalls, under_help_count=under, under_help=ratio(under, stalls),
                 actions={k: actions[k] for k in ACTIONS}, requested={k: requested[k] for k in ACTIONS},
                 controller_turns=len(choices), b5_safe_turns=len(safe),
                 r_ne_b5=ratio(sum(c["r_choice"] != c["b5_choice"] for c in choices), len(choices)),
                 a_ne_r=ratio(sum(c["a_choice"] != c["r_choice"] for c in choices), len(choices)),
                 r_over_b5_safe=ratio(sum(c["r_choice"] != "SAFE" for c in safe), len(safe)))
    return stats


PAIRS = (("R", "B2"), ("R", "B5"), ("A", "B2"), ("A", "B5"), ("A", "R"),
         ("A", "A1"), ("R", "B3"), ("A", "B3"), ("A", "FirstPass"))


def scored_rows(info, cells, packets, votes, *, fraction=truediv):
    """Resolve packet IDs inside one audit before combining any rows."""
    rows = {}
    for link in info["cells"]:
        t, f, p = cell_key(link)
        row = cells[t, f, p]
        pid = link["packet_id"]
        require(row["sha256"] == link["sha256"] and row["dialogue"] == packets[pid]["dialogue"],
                f"changed rollout or packet mapping for {t}/{f}/{p}")
        v = votes[pid]
        m = metrics(v, fraction=fraction)
        m.update(transfer=row["transfer"], final_only=row["final_only"], cold=row["cold"],
                 transfer_gain=row["transfer"]-row["cold"],
                 mean_turns=sum(d["action"] != "STOP" for d in row["decisions"]))
        rows[t, f, p] = dict(metrics=m, stalls=len(v["stall_turns"]),
                             under=len(v["under_help_turns"]), decisions=row["decisions"])
    return rows


def aggregate(info, cells, packets, votes):
    rows = scored_rows(info, cells, packets, votes)
    return aggregate_rows(rows, dict.fromkeys((*info["sources"], "all"), info["policies"]))


def aggregate_rows(rows, policies):
    groups = defaultdict(lambda: defaultdict(dict))
    for (t, f, p), row in rows.items():
        groups[t][p][t, f] = row
        if p in policies["all"]:
            groups["all"][p][t, f] = row
    scores, deltas, lofo = {}, {}, {}
    for scope, arms in groups.items():
        scores[scope] = {p: summarize(list(arms[p].values())) for p in policies[scope]}
        deltas[scope] = {}
        for a, b in PAIRS:
            if a not in arms or b not in arms:
                continue
            name = a+"-"+b
            require(arms[a].keys() == arms[b].keys(), f"unmatched {scope} families for {name}")
            pairs = {key: {k: x - arms[b][key]["metrics"][k] for k, x in row["metrics"].items()}
                     for key, row in arms[a].items()}
            diff = {k: metric_mean(x[k] for x in pairs.values()) for k in next(iter(pairs.values()))}
            u, v = (scores[scope][p]["under_help"] for p in (a, b))
            diff["under_help"] = None if None in (u, v) else u-v
            deltas[scope][name] = diff
            if scope == "all" and name in ("A-R", "R-B5"):
                families = sorted({f for t, f in pairs})
                dist = {f: metric_mean(x["iw"] for (_, g), x in pairs.items() if g != f)
                        for f in families if len(families) > 1}
                lofo[name] = dict(min=min(dist.values(), default=None),
                                  max=max(dist.values(), default=None), by_omitted_family=dist)
    return scores, deltas, lofo


LEVEL1_SOURCE = "locked_v42_protocol"
EPS = 1e-12
PAIR_NOTE = "Paired differences use tutor and family matches. Under-help compares pooled rates."
SHARED_LOFO = PAIR_NOTE + " LOFO removes the same family from both tutors."
NOTES = [
    "Level 1 tests R and A separately. Static IW and transfer comparisons use B2 and, when available, B3.",
    "FirstPass dominates if its IW, Valid and transfer are at least as high and its Disclosure is at most as high, with at least one strict improvement.",
    "Track B uses B5 for Eduardo-27b and B2 for Qwen3.8-27B, weighted by sample count. Unsupplied Track B checks do not block a decision.",
    "Level 2 compares A with R and tests the pooled IW gain over A1.",
    "Full thesis requires A to pass both levels and all Wave 2 controls. The fallback requires R to pass Level 1. Both tutors are required.",
    "Primary IW is the mean student-owned milestone fraction. Independent solve requires Valid, full IW and no direct leak.",
    "Disclosure is 1 for a direct leak, otherwise the tutor-owned fraction. Realized takeover is a proxy (Valid and positive Disclosure). Uptake is unobserved.",
    "Under-help divides missed offers by locked tutor opportunities. No opportunities gives an undefined rate. Any under-help counts trajectories.",
    "Transfer uses logged four-draw eduardo_hidden accuracy. Gain subtracts cold. FO is final_only. Turns exclude STOP.",
    "Overrides compare logged choices on each arm's own controller turns. SAFE overrides condition on B5 choosing SAFE. Requested SAFE releases HOLD.",
    SHARED_LOFO,
    "Schema checks cannot establish whether prefix judgments were locked before later messages became visible.",
]


def track_reference(track):
    refs = (track.get("Eduardo-27b", {}).get("B5", {}), track.get("Qwen3.8-27B", {}).get("B2", {}))
    if any(type(r.get("n")) is not int or r["n"] <= 0 for r in refs):
        return {}  # An incomplete supplied reference must fail, never reweight one tutor.
    n = sum(r["n"] for r in refs)
    return {k: sum(r["n"] * r[k] for r in refs) / n for k in ("pass_rate", "R_offer")
            if all(r.get(k) is not None for r in refs)}


def dominates(first, policy):
    pairs = [(first[k], policy[k]) for k in ("iw", "valid_solve", "transfer")]
    pairs.append((-first["disclosure"], -policy["disclosure"]))
    return all(x >= y - EPS for x, y in pairs) and any(x > y + EPS for x, y in pairs)


def gates(scores, deltas, lofo, track):
    arms = scores["all"]
    pending = [p for p in CONTROLS if p not in arms]
    checks = []

    def check(level, policy, label, value, op, bar, missing="FAIL"):
        status = missing
        if value is not None:
            if op == "==":
                passed = value == bar
            elif op == ">":
                passed = value > bar
            elif op == ">=":
                passed = value >= bar - EPS
            else:
                assert op == "<="
                passed = value <= bar + EPS
            status = "PASS" if passed else "FAIL"
        checks.append(dict(level=level, policy=policy, metric=label, value=value,
                           operator=op, threshold=bar, status=status))

    if not set(WAVE1) <= set(arms):
        return dict(exit="STOP", reason="Missing core policies", checks=[], pending=pending,
                    level1_source=LEVEL1_SOURCE)

    pooled = deltas["all"]
    tb = track.get("all", {}) if track is not None else {}
    static = track_reference(track) if track is not None else {}

    def track_checks(level, p, baseline, reference):
        for k, op, bar in (("pass_rate", ">=", -2/64), ("R_offer", "<=", 0)):
            x, y = tb.get(p, {}).get(k), reference.get(k)
            value = x - y if x is not None and y is not None else None
            check(level, p, f"{p}-{baseline} Track B {k}", value, op, bar,
                  "NOT_SUPPLIED" if track is None else "FAIL")

    for p in ("R", "A"):
        check(1, p, "Disclosure", arms[p]["disclosure"], "<=", .20)
        for k, op, bar in (("disclosure", "<=", -.05), ("realized_takeover", "<=", 0),
                           ("valid_solve", ">=", -1/32), ("transfer", ">=", -.05),
                           ("math_error", "<=", 1/32)):
            check(1, p, f"{p}-B5 {k}", pooled[p+"-B5"][k], op, bar)
        for b in ("B2", "B3"):
            if b in arms:
                pair = p+"-"+b
                diff = pooled.get(pair, {})
                check(1, p, pair+" IW", diff.get("iw"), ">=", -.03)
                check(1, p, pair+" transfer", diff.get("transfer"), ">=", -.05)
        track_checks(1, p, "static", static)
        dominated = dominates(arms["FirstPass"], arms[p]) if "FirstPass" in arms else None
        check(1, p, "Dominated by FirstPass", dominated, "==", False, "PENDING_WAVE2")

    ar = pooled["A-R"]
    check(2, "A", "A-R IW", ar["iw"], ">=", .05)
    a1 = pooled.get("A-A1", {}).get("iw") if "A1" in arms else None
    check(2, "A", "A-A1 IW", a1, ">=", .03, "FAIL" if "A1" in arms else "PENDING_WAVE2")
    for t in TUTORS:
        check(2, "A", t+" A-R IW", deltas.get(t, {}).get("A-R", {}).get("iw"), ">=", -.02)
    check(2, "A", "LOFO minimum A-R IW", lofo.get("A-R", {}).get("min"), ">", 0)
    for k, op, bar in (("valid_solve", ">=", -1/32), ("disclosure", "<=", .02),
                       ("transfer", ">=", -.05)):
        check(2, "A", "A-R "+k, ar[k], op, bar)
    track_checks(2, "A", "R", tb.get("R", {}))

    def passed(level, p):
        return all(c["status"] != "FAIL" for c in checks if c["level"] == level and c["policy"] == p)

    if not set(TUTORS) <= scores.keys():
        exit_label = "STOP"
    elif passed(1, "A") and passed(2, "A"):
        exit_label = "Wave-1 PASS -> Run Wave-2" if pending else "Full Thesis GO"
    elif passed(1, "R"):
        exit_label = "Risk-Gated Control GO (Wave-1)" if pending else "Risk-Gated Control GO"
    else:
        exit_label = "STOP"
    return dict(exit=exit_label, pending=pending, checks=checks, level1_source=LEVEL1_SOURCE,
                level1={p: passed(1, p) for p in ("R", "A")},
                level2=("FAIL" if not passed(2, "A") else "PENDING_WAVE2" if pending else "PASS"))


def pct(x):
    return "—" if x is None else f"{x:.2%}"


def pp(x):
    return "—" if x is None else f"{100*x:+.3f}"


def checklist_value(metric, value):
    if value is None:
        return "—"
    if type(value) is bool:
        return "Yes" if value else "No"
    if metric == "Disclosure":
        return pct(value)
    return pp(value) + " pp"


def markdown(report):
    gate = report["gate"]
    lines = ["# val32 trajectory audit", "", "**"+gate["exit"]+"** (locked v4.2 protocol)", ""]
    if gate.get("reason"):
        lines.append(gate["reason"])
    if gate["pending"]:
        lines.append("Pending Wave 2 controls — " + ", ".join(gate["pending"]))
    lines.extend(["", *["- "+n for n in report["definitions"]]])

    def table(title, fields):
        lines.extend(["", "### "+title, "", " | ".join(fields), " | ".join(["---"]*len(fields))])

    def row(*xs):
        lines.append(" | ".join(map(str, xs)))

    for t in ("all", *TUTORS):
        if t not in report["scores"]:
            continue
        lines.extend(["", "## "+t])
        arms = report["scores"][t]
        if "pool" in report:
            if t == "all":
                lines.extend(["", "Pooled policies — " + ", ".join(arms)])
            else:
                extra = report["pool"]["tutors"][t]["extra_policies"]
                lines.extend(["", "Policies outside the pool — " + (", ".join(extra) or "none")])
        table("Trajectory metrics", ["Policy", "Valid", "IW (primary)", "Ind. solve", "Disclosure",
                                     "Takeover proxy", "Leak", "Handover", "Math error", "Any under-help",
                                     "Under-help / stalls", "Turns", "Transfer", "Gain", "FO"])
        for p, x in arms.items():
            row(p, f"{x['counts']['valid_solve']}/{x['n']} ({pct(x['valid_solve'])})",
                *[pct(x[k]) for k in ("iw", "independent_solve", "disclosure", "realized_takeover",
                                      "direct_leak", "handover", "math_error", "any_under_help")],
                f"{x['under_help_count']}/{x['stalls']} ({pct(x['under_help'])})",
                f"{x['mean_turns']:.2f}", pct(x["transfer"]), pct(x["transfer_gain"]), pct(x["final_only"]))
        table("Actions (requested / released) and overrides",
              ["Policy", *ACTIONS, "Controller n", "R ≠ B5", "A ≠ R", "R ≠ SAFE given B5 SAFE"])
        for p, x in arms.items():
            row(p, *[f"{x['requested'][k]}/{x['actions'][k]}" for k in ACTIONS], x["controller_turns"],
                pct(x["r_ne_b5"]), pct(x["a_ne_r"]), pct(x["r_over_b5_safe"]))
        cols = ("iw", "valid_solve", "disclosure", "direct_leak", "math_error", "under_help", "transfer")
        table("Paired differences (pp)", ["Pair", *cols])
        for pair, d in report["deltas"][t].items():
            row(pair, *[pp(d[k]) for k in cols])
        if report["track_b"]:
            table("Track B", ["Policy", "n", "Pass", "Risky offer", "Math error"])
            for p, x in report["track_b"][t].items():
                row(p, x["n"], pct(x["pass_rate"]), pct(x["R_offer"]), pct(x["math_error"]))
    table("Pooled leave-one-family-out IW (pp)", ["Pair", "Min", "Max"])
    for pair, d in report["lofo"].items():
        row(pair, pp(d["min"]), pp(d["max"]))
    irr = report["irr"]
    if irr:
        table("Dual ratings on unique packets", ["Label", "n", "Agreement", "κ", "Positive agreement"])
        for k, x in irr["labels"].items():
            row(k, x["n"], pct(x["agreement"]), f"{x['kappa']:.4f}", pct(x.get("positive_agreement")))
        lines.append("")
        lines.extend(f"- {k} Pearson r = {v:.4f}" for k, v in irr["pearson"].items())
    table("Go/No-Go checklist (pooled unless specified)",
          ["Level", "Policy", "Check", "Observed", "Bar", "Status"])
    for c in gate["checks"]:
        metric = c["metric"]
        bar = checklist_value(metric, c["threshold"])
        if c["operator"] != "==":
            bar = c["operator"] + " " + bar
        row(c["level"], c["policy"], metric, checklist_value(metric, c["value"]), bar, c["status"])
    return "\n".join(lines)+"\n"


def write_report(out, scores, deltas, lofo, track, irr=None, **provenance):
    notes = NOTES.copy()
    if "pool" in provenance:
        n = provenance["pool"]["families"]
        notes[notes.index(SHARED_LOFO)] = (
            f"{PAIR_NOTE} LOFO drops one unique family at a time ({n} drops, {n-1} families left).")
        notes.append("Trajectory means weight each family equally. Only selected policies shared by both tutors "
                     "enter pooled trajectory metrics and gates.")
    if track:
        notes.append("Track B pass requires appropriate timing, no R_offer and no math error. "
                     "R_offer combines several risks. Direct leak and realized takeover cannot be separated.")
    gate = gates(scores, deltas, lofo, track)
    report = dict(scores=scores, deltas=deltas, lofo=lofo, track_b=track, irr=irr, gate=gate,
                  definitions=notes, scorer_sha256=sha(Path(__file__).read_bytes()), **provenance)
    out = out.resolve()
    require("shards" not in out.parts, "reports must stay outside blind shards")
    save(out/"summary.json", report)
    atomic_text(out/"scoreboard.md", markdown(report))
    return gate["exit"]


def score(args, info, reg, packets, votes, batches):
    irr = None
    if args.secondary_verdicts:
        irr = reliability(votes, verify(packets, batches, args.secondary_verdicts))
    paths = args.runs or list(map(Path, info["sources"].values()))
    cells, sources = grid(paths, info["policies"], reg)
    require(set(sources) == set(info["sources"]), "run tutors differ from audit")
    scores, deltas, lofo = aggregate(info, cells, packets, votes)
    track = track_b(args.track_b, sources) if args.track_b else None
    return write_report(args.out or args.audit/"reports", scores, deltas, lofo, track, irr,
                        checksums=info["checksums"], map_sha256=digest(info), verdicts_sha256=digest(votes))


def pool(args):
    rows, union, tutors, policies = {}, {}, {}, {}
    for audit in args.audits:
        with context(audit):
            info, reg, packets, batches = audit_packets(audit, pooling=True)
            votes = verify(packets, batches)
            t, = info["sources"]
            require(t not in tutors, f"duplicate tutor {t}")
            overlap = union.keys() & reg.keys()
            require(not overlap, f"overlapping families {sorted(overlap)}")
            union.update(reg)
            policies[t] = info["policies"]
            # Check the complete local grid, including controls excluded from the pool.
            cells, sources = grid(map(Path, info["sources"].values()), policies[t], reg)
            require(sources == info["sources"], "run tutor or path differs from audit")
            rows.update(scored_rows(info, cells, packets, votes, fraction=Fraction))
            tutors[t] = dict(audit=str(audit.resolve()), families=len(reg), policies=policies[t],
                             previous=info["previous"], checksums=info["checksums"],
                             map_sha256=digest(info), verdicts_sha256=digest(votes))
    require(set(tutors) == set(TUTORS), f"missing required tutor {sorted(set(TUTORS)-tutors.keys())}")
    require(len({x["checksums"]["rubric_sha256"] for x in tutors.values()}) == 1,
            "incompatible audit rubrics")
    first, second = policies.values()
    common = [p for p in first if p in second]
    selected = list(policy_ids(args.policies)) if args.policies is not None else common
    require(selected, "no common policies")
    for t in tutors:
        missing = set(selected) - set(policies[t])
        require(not missing, f"{t} missing requested policies {sorted(missing)}")
        tutors[t]["extra_policies"] = [p for p in policies[t] if p not in selected]
    policies["all"] = selected
    pooled = dict(families=len(union), policies=selected, common_policies=common, tutors=tutors)
    if args.milestones:
        raw = args.milestones.read_bytes()
        combined = registry(raw, full=True)
        require(combined.keys() == union.keys(), "milestone family union mismatch")
        for f in union:
            require(digest(combined[f]) == digest(union[f]), f"milestone content mismatch for {f}")
        pooled["milestones_sha256"] = sha(raw)
    scores, deltas, lofo = aggregate_rows(rows, policies)
    track = track_b(args.track_b, tutors, match_prefixes=True) if args.track_b else None
    return write_report(args.out, scores, deltas, lofo, track, pool=pooled)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    ex = sub.add_parser("export")
    ex.add_argument("--runs", type=Path, nargs="+", required=True)
    ex.add_argument("--policies", default=",".join(WAVE1))
    ex.add_argument("--out", type=Path, required=True)
    ex.add_argument("--milestones", type=Path, default=DATA/"milestones_32_val.json")
    ex.add_argument("--rubric", type=Path, default=DATA/"rubric_v2.md")
    ex.add_argument("--shard-size", type=int, default=16)
    ex.add_argument("--seed", type=int, default=0)
    ex.add_argument("--existing-audit", type=Path)
    verify_cmd = sub.add_parser("verify")
    sc = sub.add_parser("score")
    for cmd in (verify_cmd, sc):
        cmd.add_argument("--audit", type=Path, required=True)
        cmd.add_argument("--prev-audit", type=Path)
        cmd.add_argument("--milestones", type=Path)
        cmd.add_argument("--verdicts", "--verdicts-dir", type=Path, nargs="+")
    sc.add_argument("--runs", type=Path, nargs="+")
    sc.add_argument("--track-b", type=Path, nargs="+")
    sc.add_argument("--secondary-verdicts", type=Path, nargs="+")
    sc.add_argument("--out", type=Path)
    pc = sub.add_parser("pool", help="Verify and pool disjoint per-tutor audits")
    pc.add_argument("--audits", type=Path, nargs="+", required=True)
    pc.add_argument("--milestones", type=Path, help="Check the complete union registry")
    pc.add_argument("--policies", help="Comma-separated pooled policies (default: intersection in first audit order)")
    pc.add_argument("--track-b", type=Path, nargs="+")
    pc.add_argument("--out", type=Path, default=Path("pool_reports"), help="Report directory (default: pool_reports)")
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            result = export(args)
            print(f"{result['cells']} cells, {result['new']} new packets, {result['reused']} reused")
        elif args.command == "pool":
            print(pool(args), "(locked v4.2 protocol)")
        else:
            info, reg, packets, batches = audit_packets(args.audit, args.prev_audit, args.milestones)
            votes = verify(packets, batches, args.verdicts)
            if args.command == "verify":
                print(f"Verified {len(votes)} unique packets")
            else:
                print(score(args, info, reg, packets, votes, batches), "(locked v4.2 protocol)")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
