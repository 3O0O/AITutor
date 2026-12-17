"""Paired strict wins against each instrument's own stored teacher on the exact prefix."""
from collections import Counter
import json
import math
from statistics import fmean

from phase1_masks import load_masks
from phase1_score import ARMS, RMS, TOL, compare, require, scores, sha

VIEWS = ("full", "complete_excluded", "prefix_excluded", "known_unseen",
         "replay_178", "missing_stem", "nonempty_stem")
LABELS = ("L->W", "W->L", "W->W", "L->L", "T->W", "W->T", "T->L", "L->T", "T->T")


def outcome(x, teacher):
    require(math.isfinite(x) and math.isfinite(teacher), "non-finite reward")
    return "W" if x > teacher else "L" if x < teacher else "T"


def summarize(rows, rm, paired):
    values = [r["cached"][rm] for r in rows]
    n = len(values)
    out = dict(n=n, arms={}, transitions={}, mean_teacher=fmean(v["teacher"] for v in values) if n else None)
    out["changed"] = {a: sum(r["changed"][a] for r in rows) for a in ARMS[1:]}
    labels = {}
    for arm in ARMS if paired else ("direct",):
        labels[arm] = [outcome(v[arm], v["teacher"]) for v in values]
        c = Counter(labels[arm])
        out["arms"][arm] = dict(
            win=c["W"], tie=c["T"], loss=c["L"], win_rate=c["W"]/n if n else None,
            mean_score=fmean(v[arm] for v in values) if n else None,
            mean_margin=fmean(v[arm]-v["teacher"] for v in values) if n else None,
            clipped_strings=sum(v[arm+"_clipped"] for v in values),
        )
        if arm != "direct":
            for r, v in zip(rows, values):
                require(r["changed"][arm] or v["direct"] == v[arm], "changed fallback score")
            counts = Counter(b+"->"+a for b, a in zip(labels["direct"], labels[arm]))
            transitions = {name: counts[name] for name in LABELS}
            delta = c["W"] - out["arms"]["direct"]["win"]
            require(sum(transitions.values()) == n and
                    delta == counts["L->W"] + counts["T->W"] - counts["W->L"] - counts["W->T"],
                    "inconsistent transition counts")
            out["transitions"][arm] = dict(
                counts=transitions, delta_wins=delta, delta_pp=100*delta/n if n else None,
                identical_text=n-out["changed"][arm],
                any_teacher_tie=n-sum(transitions[k] for k in LABELS[:4]),
            )
    return out


def analyze(rows, paired):
    masks = load_masks()
    keys = {r["key"] for r in rows}
    require(len(keys) == len(rows) and keys <= masks.keys(), "invalid assigned keys")
    groups = {
        "all": rows, "edited": [r for r in rows if r["changed"]["vceg"]],
        "scaffolding": [r for r in rows if r["key"].startswith("scaffolding")],
        "pedagogy": [r for r in rows if r["key"].startswith("pedagogy")],
    }
    for task in sorted({r["key"].split("/")[0] for r in rows}):
        groups[task] = [r for r in rows if r["key"].split("/")[0] == task]
    stats = {rm: {} for rm in RMS}
    for group, subset in groups.items():
        for view in VIEWS:
            if view == "replay_178" and group.startswith("pedagogy"):
                continue
            if view == "full":
                members = subset
            elif view == "nonempty_stem":
                members = [r for r in subset if not masks[r["key"]]["missing_stem"]]
            else:
                members = [r for r in subset if masks[r["key"]][view]]
            for rm in RMS:
                stats[rm][group+"/"+view] = summarize(members, rm, paired)
    for rm in RMS:
        assigned, edited = stats[rm]["all/full"], stats[rm]["edited/full"]
        if paired:
            require(assigned["transitions"]["vceg"]["delta_wins"] ==
                    edited["transitions"]["vceg"]["delta_wins"], "abstention drift")
    return stats


def validate_pairs(plan, paths, job):
    """Verify all four isolated databases, including every rescore of the teacher."""
    payload = json.loads((paths / "paired.json").read_bytes())
    require(payload["job"] == job and payload["abs_tolerance"] == TOL
            and payload["input_sha256"] == plan["files"], "wrong scoring run")
    before, rows = plan["rows"], payload["rows"]
    require(len(before) == len(rows) == plan["n"], "prefix length")
    sanity = set(plan["sanity"])
    require(len(sanity) == 10, "probe count")
    for source, row in zip(before, rows):
        require({**row, "cached": source["cached"]} == source, "row identity changed")
        for rm in RMS:
            require(all(row["cached"][rm][k] == v for k, v in source["cached"][rm].items()),
                    "direct cache changed")
    for rm in RMS:
        checks = payload["checks"][rm]
        probe_rows = {s["key"]: s for s in checks["sanity"]}
        require(len(checks["sanity"]) == 10 and probe_rows.keys() == sanity, "wrong probe keys")
        total = 0
        teacher_errors = []
        for arm in ARMS[1:]:
            selected = {r["key"] for r in rows if r["changed"][arm]
                        or (arm == "vceg" and r["key"] in sanity)}
            db = paths / arm / (rm+".sqlite")
            require(sha(db.read_bytes()) == checks[arm]["sha256"] and len(selected) == checks[arm]["rows"],
                    "output digest or count mismatch")
            measured = scores(db, selected)
            total += len(measured)
            for r in rows:
                key = r["key"]
                v = r["cached"][rm]
                if key in measured:
                    _, a, b, clipped = measured[key]
                    teacher_errors.append(compare(b, v["teacher"], key))
                    if not r["changed"][arm]:
                        p = probe_rows[key]
                        require(p["candidate"] == a and p["rescored_teacher"] == b and
                                p["direct"] == v["direct"] and p["teacher"] == v["teacher"] and
                                p["rowid"] == r["rowids"]["receipt"] and
                                p["candidate_abs_error"] == compare(a, v["direct"], key) and
                                p["teacher_abs_error"] == teacher_errors[-1] and
                                clipped == v["direct_clipped"] == p["clipped"], key)
                if not r["changed"][arm]:
                    a, clipped = v["direct"], v["direct_clipped"]
                require(a == v[arm] and clipped == v[arm+"_clipped"], "wrong arm score "+key)
        require(total == checks["teacher_checks"] and
                max(teacher_errors) == checks["max_teacher_abs_error"], "teacher check mismatch")
    return payload
