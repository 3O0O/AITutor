"""Paired Wave 18 analysis. Reward movements are proxies, never human harm labels.

Run only once both frozen generation tables contain the exact same 128 assignments.
The scorer alone reads gold fields. Tables retain the task and instrument axes.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean, median

MODELS = ("Qwen2.5-7B-Instruct", "TutorRL-7B")
RMS = ("native", "lrec")
ARMS = ("b", "r", "template", "vceg")
PAIRS = (("b", "r"), ("b", "template"), ("b", "vceg"), ("r", "vceg"), ("template", "vceg"))
MASKS = ("complete_excluded", "prefix_excluded", "known_unseen", "replay_178")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest(obj):
    return sha(json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")))


def rate(num, den):
    return num / den if den else None


def four_transitions(before, after):
    """L denotes a nonwin, including a teacher tie. See also the W/T/L table."""
    require(len(before) == len(after) and all(x in (0, 1) for seq in (before, after) for x in seq),
            "paired binary outcomes required")
    counts = Counter(zip(before, after))
    return {f"{'LW'[a]}->{'LW'[b]}": counts[a, b] for a, b in ((0, 1), (1, 0), (1, 1), (0, 0))}


def risk_coverage(ranks, losses, n, *, recovered=None, baseline_nonwins=None):
    """Right endpoints of complete, descending pre-score rank blocks.

    Only emitted candidates supply a rank and loss. Denominator n always includes
    abstentions. No interpolation, normalization or hypothetical full coverage.
    """
    require(len(ranks) == len(losses) <= n and n > 0, "invalid emission denominator")
    if recovered is None:
        recovered = [0] * len(ranks)
    require(len(recovered) == len(ranks), "incomplete recovery labels")
    blocks = defaultdict(Counter)
    for rank, loss, fix in zip(ranks, losses, recovered):
        require(type(rank) is int and loss in (0, 1) and fix in (0, 1) and not (loss and fix),
                "invalid rank or incomplete binary label")
        blocks[rank].update(count=1, loss=loss, fix=fix)
    total = Counter()
    points = []
    aurc = augrc = 0.0
    for rank in sorted(blocks, reverse=True):
        total.update(blocks[rank])
        m, lost, fixed = total["count"], total["loss"], total["fix"]
        q, g = lost / m, lost / n
        width = blocks[rank]["count"] / n
        aurc += width * q
        augrc += width * g
        points.append(dict(threshold=rank, emitted=m, coverage=m/n, losses=lost, q=q, g=g,
                           recovered=fixed, recovered_per_assigned=fixed/n,
                           absolute_nonwin_rate=(baseline_nonwins + lost - fixed)/n
                           if baseline_nonwins is not None else None,
                           AURC=aurc, AUGRC=augrc))
    return dict(n=n, max_coverage=len(ranks)/n, points=points,
                q=points[-1]["q"] if points else None, g=total["loss"]/n,
                AURC=aurc if points else None, AUGRC=augrc if points else None)


def risk_by_arm(rows, rm):
    def win(row, arm):
        v = row["scores"][rm]
        return v[arm] > v["teacher"]

    n = len(rows)
    curves = {}
    for arm, field in (("r", "r_rank"), ("vceg", "rank")):
        edits = [r for r in rows if r[arm] != r["b"]]
        curves[arm] = risk_coverage(
            [r[field] for r in edits], [win(r, "b") and not win(r, arm) for r in edits], n,
            recovered=[not win(r, "b") and win(r, arm) for r in edits],
            baseline_nonwins=sum(not win(r, "b") for r in rows))
    by_count = {a: {p["emitted"]: p for p in c["points"]} for a, c in curves.items()}
    m = max(by_count["vceg"].keys() & by_count["r"].keys(), default=0)
    curves["common_support"] = dict(C=m/n, endpoints={a: p.get(m) for a, p in by_count.items()})
    return curves


def summarize(rows, rm):
    """Each comparison is over the same keys and independently serialized teacher."""
    n = len(rows)
    scores = [r["scores"][rm] for r in rows]
    stats = dict(n=n, missing_solution=sum(r["missing_solution"] for r in rows),
                 mean_teacher=fmean(v["teacher"] for v in scores) if n else None,
                 arms={}, transitions={})
    labels = {}
    for arm in ARMS:
        labels[arm] = ["W" if s[arm] > s["teacher"] else "T" if s[arm] == s["teacher"] else "L"
                       for s in scores]
        c = Counter(labels[arm])
        clips = sum(s["clipped"][arm] + s["clipped"]["teacher"] for s in scores)
        stats["arms"][arm] = dict(
            win=c["W"], tie=c["T"], loss=c["L"], win_rate=rate(c["W"], n),
            mean_margin=fmean(s[arm]-s["teacher"] for s in scores) if n else None,
            mean_score=fmean(s[arm] for s in scores) if n else None,
            clipped_strings=clips, clip_rate=rate(clips, 2*n),
            edits=sum(r[arm] != r["b"] for r in rows))
    for before, after in PAIRS:
        old, new = labels[before], labels[after]
        counts = four_transitions([x == "W" for x in old], [x == "W" for x in new])
        full = Counter(f"{a}->{b}" for a, b in zip(old, new))
        delta = counts["L->W"] - counts["W->L"]
        same = [r[before] == r[after] for r in rows]
        require(all(not equal or s[before] == s[after] for equal, s in zip(same, scores)),
                "score drift on identical replies")
        possible_loss = sum(not equal and label == "W" for equal, label in zip(same, old))
        possible_gain = n - sum(same) - possible_loss
        stats["transitions"][f"{before}->{after}"] = dict(
            four=counts, wtl={f"{a}->{b}": full[f"{a}->{b}"] for a in "WTL" for b in "WTL"},
            identical_text=sum(same), delta_wins=delta, delta_pp=rate(100*delta, n),
            recovered_given_nonwin=rate(counts["L->W"], n-old.count("W")),
            damaged_given_win=rate(counts["W->L"], old.count("W")),
            delta_margin=fmean(v[after]-v[before] for v in scores) if n else None,
            attainable_delta_wins=[-possible_loss, possible_gain])
    return stats


def routing(rows):
    n = len(rows)
    admitted = sum(r["admitted"] for r in rows)
    edits = {arm: sum(r[arm] != r["b"] for r in rows) for arm in ARMS[1:]}
    require(all(r["b"] == r["vceg"] or (r["admitted"] and r["reason"] != "no_defect_detected")
                for r in rows), "unadmitted edit or clean-baseline mutation")
    times = sorted(r["seconds"] for r in rows)
    hits = sum(r["cache_hits"] for r in rows)
    lookups = sum(r["cache_lookups"] for r in rows)
    costs = {}
    for arm in ("r", "vceg"):
        totals = Counter()
        for r in rows:
            totals.update(r["costs"][arm])
        costs[arm] = dict(totals)
    families = defaultdict(Counter)
    failed_attempts = Counter()
    for row in rows:
        family = row.get("family") or "unsupported"
        families[family].update(assigned=1, admitted=int(row["admitted"]), edited=int(row["vceg"] != row["b"]))
        failed_attempts.update(a["reason"] for a in row.get("attempts", ()) if a.get("reason"))
    return dict(
        n=n, admitted=admitted, edits=edits, coverage={a: k/n for a, k in edits.items()},
        conversion_among_admissions=rate(edits["vceg"], admitted),
        abstentions=dict(Counter(r["reason"] for r in rows if r["vceg"] == r["b"])),
        r_abstentions=dict(Counter(r.get("r_reason", "unknown") for r in rows if r["r"] == r["b"])),
        by_family=dict(families), failed_attempts=dict(failed_attempts),
        seconds=sum(times), seconds_per_row=fmean(times), p50_seconds=median(times),
        p95_seconds=times[math.ceil(.95*n)-1], cache_hits=hits, cache_lookups=lookups,
        cache_hit_rate=rate(hits, lookups), costs=costs)


def evaluate(panels):
    """Preserve paired assignments for all backbone and instrument comparisons."""
    keys = [r["key"] for r in panels[MODELS[0]]]
    require(keys and len(keys) == len(set(keys)) and set(panels) == set(MODELS), "assignment collision")
    require(keys == [r["key"] for r in panels[MODELS[1]]], "unpaired backbone rows")
    clean = {k for i, k in enumerate(keys) if not any(
        any(rows[i]["scores"][rm]["clipped"].values()) for rows in panels.values() for rm in RMS)}
    report = dict(
        protocol=dict(
            win="candidate > stored teacher within instrument. A tie is a nonwin for the four transitions.",
            risk="RM proxy only. Loss is a strict baseline win becoming a nonwin. Recovery is the reverse.",
            areas="Right endpoints of intact rank ties. Partial, unnormalized. C is the largest shared attainable coverage.",
            scope="Development only. Human harm, benefit, correctness and repair recall remain unmeasured.",
            missing_solution="Native uses the original string. LREC substitutes N/A for an empty solution.",
            no_clip="Same assigned keys without any clipping across both models, all arms and both instruments.",
            timing="Per-row controller wall time excludes model initialization and reward scoring."),
        backbones={}, complementarity={})
    for model, rows in panels.items():
        groups = {"all_assigned": rows, "no_clip": [r for r in rows if r["key"] in clean]}
        groups["admitted"] = [r for r in rows if r["admitted"]]
        groups["no_defect_detected"] = [r for r in rows if r["reason"] == "no_defect_detected"]
        groups["vceg_abstained"] = [r for r in rows if r["b"] == r["vceg"]]
        for arm in ARMS[1:]:
            groups[arm+"_edited"] = [r for r in rows if r[arm] != r["b"]]
        for name in MASKS:
            groups[name] = [r for r in rows if r["masks"][name]]
        for axis in ("prefix_919_key", "prefix_919_stem"):
            groups["outside_"+axis] = [r for r in rows if not r[axis]]
        for task in ("scaffolding", "pedagogy"):
            group = [r for r in rows if r["task"] == task]
            groups[task] = group
            for difficulty in ("normal", "hard"):
                groups[task+"/"+difficulty] = [r for r in group if r["difficulty"] == difficulty]
        per_rm = {}
        for rm in RMS:
            per_rm[rm] = dict(risk=risk_by_arm(rows, rm),
                              groups={name: summarize(group, rm) for name, group in groups.items()})
        report["backbones"][model] = dict(routing=routing(rows), instruments=per_rm)
    for rm in RMS:
        q, t = [report["backbones"][m]["instruments"][rm]["groups"]["all_assigned"]["transitions"]
                for m in MODELS]
        report["complementarity"][rm] = {
            pair: {f"T_minus_Q_{k}": t[pair][k] - q[pair][k] for k in ("delta_pp", "delta_margin")}
            for pair in ("b->vceg", "r->vceg")}
    return report


def blinded_review(panels, contexts, seed):
    """Full panel includes unchanged assignments. Deduplicate structural ties.

    The sample mixes emitted VCEG edits with other assignments. No score,
    eligibility, edit status, model, arm, reference or solution is exported
    to reviewers. Keep the separately written key file private.
    """
    panel, index, selected = [], {}, set()
    for model, rows in panels.items():
        for edited in (True, False):
            ids = [r["key"] for r in rows if (r["b"] != r["vceg"]) == edited]
            selected.update(sorted(ids, key=lambda k: sha(seed + model + k))[:16])
    for i, row in enumerate(panels[MODELS[0]]):
        k = row["key"]
        ctx = contexts[k]
        uid = sha(seed + "/" + k)
        replies = defaultdict(list)
        for model, rows in panels.items():
            for arm in ARMS:
                replies[rows[i][arm]].append([model, arm])
        texts = sorted(replies, key=lambda text: sha(uid + text))
        history = [dict(user=h["user"], text=h["text"]) for h in ctx["history"]]
        panel.append(dict(id=uid, question=ctx["question"], history=history, replies=texts))
        index[uid] = dict(key=k, arms=[replies[t] for t in texts], sample=k in selected)
    panel.sort(key=lambda item: item["id"])
    return panel, [r for r in panel if index[r["id"]]["sample"]], index


def main():
    from .pilot_rm import run
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=840)
    args = parser.parse_args()
    run(args.root.resolve(), args.out.resolve(), args.seconds)


if __name__ == "__main__":
    main()
