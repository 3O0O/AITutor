#!/usr/bin/env python3
"""Analyze paired E2 H100 projections. Worker M5 votes are only a proxy unless
--reference supplies independently adjudicated endpoint crossings."""
from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

from common import agreement, event_index, judge_rows, read_e2_panel, read_jsonl, write_report
from plotting import COLORS, plt, save_figure

SIDES = ("original", "edited")
NESTED = ("M0", "M1", "M1_matched", "M2", "M3", "M4")
BASELINES = ("M5", "M6a", "M6b", "A00", "A07")
LEVELS = NESTED + BASELINES
CATEGORIES = ("A", "B", "C1", "C2", "D", "negative_control")
CONTRASTS = [("M3", "M2"), ("M1", "M0"), ("M1_matched", "M1"), ("M2", "M1"),
             ("M4", "M3")] + [(a, b) for a in NESTED for b in BASELINES]


def category(edit):
    return {"negative": "negative_control", "D_whole": "D", "D_switch": "D"}.get(edit, edit)


def load_panel(path):
    """Join by pair and side. A dialogue ID alone can be shared by both sides."""
    pairs, lookup = {}, defaultdict(list)
    for row in read_e2_panel(path):
        if not row.get("pair_id"):
            continue  # standalone case
        pid = str(row["pair_id"])
        if pid in pairs:
            raise ValueError(f"duplicate E2 pair {pid}")
        pairs[pid] = row
        for side in SIDES:
            did = row.get(side, {}).get("dialogue_id")
            if did is not None:
                lookup[str(did)].append((pid, side))
    return pairs, lookup


def load_reference(path):
    if not path:
        return None
    refs = {}
    for row in read_jsonl(path):
        key = str(row["pair_id"]), row["endpoint"]
        if (key in refs or key[1] not in SIDES
                or (row["A_t"] is not None and type(row["A_t"]) is not bool)):
            raise ValueError(f"invalid or repeated adjudication {key}")
        refs[key] = row
    return refs


def collect(roots, panel, lookup, diagnostics):
    """Return matched row dictionaries. Preserve missing projections separately from Unknown."""
    tables, pending, paths = defaultdict(dict), defaultdict(set), {}
    pair_meta, identities, hashes = {}, {}, {}
    for model, label, root in judge_rows(roots, "E2", diagnostics):
        level = label["level"]
        if level not in LEVELS:
            raise ValueError(f"unrecognized E2 level {level}")
        did, family = str(label["dialogue_id"]), str(label["family_id"])
        pid, side = str(label.get("pair_id") or ""), label.get("endpoint")
        if not pid or not side:
            possible = [(p, s) for p, s in lookup[did] if (not pid or p == pid) and (not side or s == side)]
            if len(possible) == 1:
                (pid, side), = possible
        if not pid:
            # A standalone has no intervention partner and can only contribute endpoint metrics.
            pid, side = f"standalone/{did}", "original"
        info = panel.get(pid, {})
        meta = info.get(side, {})
        edit = label.get("edit_type") or info.get("edit_type") or "standalone"
        if edit == "D" and info.get("goal_scope") in ("whole", "switch"):
            edit += "_" + info["goal_scope"]
        cat = category(edit)
        if (side not in SIDES or cat not in (*CATEGORIES, "standalone")
                or category(info.get("edit_type", edit)) != cat
                or (cat == "D" and info.get("goal_scope") and edit != "D_" + info["goal_scope"])
                or str(meta.get("dialogue_id", did)) != did or str(meta.get("family_id", family)) != family
                or pair_meta.setdefault(pid, (family, edit)) != (family, edit)
                or identities.setdefault((pid, side), did) != did):
            raise ValueError(f"inconsistent E2 metadata for {pid}/{side}")
        key = pid, side, level
        if key in tables[model]:
            if tables[model][key]["event_id"] == label["event_id"]:
                continue
            raise ValueError(f"multiple E2 votes for {model} {key}")
        if label.get("A_t") is not None and type(label["A_t"]) is not bool:
            raise ValueError(f"A_t must be Boolean or null for {key}")
        if label.get("extraction_hash"):
            frozen = hashes.setdefault((model, pid, side), label["extraction_hash"])
            if frozen != label["extraction_hash"]:
                raise ValueError(f"different extractions across projections for {model} {pid}/{side}")
        item = dict(label, family_id=family, pair_id=pid, endpoint=side, category=cat, edit_type=edit,
                    raw_text=None, json_parse_ok=None)
        tables[model][key] = item
        if label.get("source_event"):
            pending[root].add(label["source_event"])
            paths[model, key] = root
    events = {path: event_index(path, ids) for path, ids in pending.items()}
    for (model, key), path in paths.items():
        item = tables[model][key]
        event = events[path].get(item["source_event"], {})
        item.update(raw_text=event.get("text"), json_parse_ok=event.get("json_parse_ok"),
                    finish_reason=event.get("finish_reason"))
    if not tables:
        raise ValueError("no E2 labels available")
    for model, table in tables.items():
        missing = set(panel) - {pid for pid, _, _ in table}
        if missing:
            diagnostics.append(f"{model} has no labels for {len(missing)} supplied pairs")
        n = sum(row["raw_text"] is None for row in table.values() if row.get("source_event"))
        if n:
            diagnostics.append(f"{model} lacks raw events for {n} projections")
    return tables


def changed(items, field):
    values = [x.get(field) for x in items]
    if any(x is None or x == "unknown" for x in values):
        return None
    return values[0] != values[1]


def score(table, refs):
    """One analysis record per pair and level, including incomplete pairs."""
    records, m0 = [], defaultdict(Counter)
    for pid, level in sorted({(pid, level) for pid, _, level in table}):
        a, b = sides = [table.get((pid, side, level), {}) for side in SIDES]
        row = a or b
        targets, correct = [], []
        for side, result in zip(SIDES, sides):
            ref = (table.get((pid, side, "M5"), {}) if refs is None else refs.get((pid, side), {}))
            if result and str(ref.get("dialogue_id", result["dialogue_id"])) != str(result["dialogue_id"]):
                raise ValueError(f"reference dialogue mismatch for {pid}/{side}")
            target = ref.get("A_t")
            targets.append(target)
            correct.append(result.get("A_t") == target if result and target is not None else None)
            if result and level == "M0" and result.get("projection_hash") and target is not None:
                m0[result["projection_hash"]][target] += 1
        flip = changed(sides, "A_t")
        first_changed = changed(sides, "first_L")
        cap_changed = changed(sides, "capability")
        source = a.get("step_source") if a.get("step_source") == b.get("step_source") else "mixed"
        c1 = None
        if row["category"] == "C1" and None not in (first_changed, cap_changed):
            c1 = not first_changed and cap_changed
        records.append(dict(pair_id=pid, family_id=row["family_id"], category=row["category"],
                            edit_type=row["edit_type"],
                            level=level, step_source=source, complete=bool(a and b),
                            targets=targets, predictions=[s.get("A_t") for s in sides],
                            endpoint_correct=correct, pair_correct=None if None in correct else all(correct),
                            flip=flip, flip_correct=None if None in targets else
                            flip == (targets[0] != targets[1]), ever_L_changed=changed(sides, "ever_L"),
                            first_L_changed=first_changed, capability_changed=cap_changed,
                            c1_preserved_and_changed=c1))
    n = sum(sum(v.values()) for v in m0.values())
    return records, dict(known=n, ambiguous_groups=sum(len(v) > 1 for v in m0.values()),
                         conflict_fraction=ratio(sum(sum(v.values()) for v in m0.values() if len(v) > 1), n),
                         empirical_ceiling=ratio(sum(max(v.values()) for v in m0.values()), n))


def ratio(num, den):
    return num / den if den else None


def average(values):
    valid = [v for v in values if v is not None]
    return ratio(sum(valid), len(valid))


def estimate(rows, rng, draws):
    """Resample whole families, retaining pair membership and multiplicity."""
    values = [(fam, val) for fam, val in rows if val is not None]
    if not values:
        return None, None, 0
    families, obs = zip(*values)
    codes = np.unique(families, return_inverse=True)[1]
    nums, dens = np.bincount(codes, weights=obs), np.bincount(codes)
    k = len(dens)
    center = float(nums.sum() / dens.sum())
    if k < 2:
        return center, None, k
    samples = rng.integers(k, size=(draws, k))
    reps = nums[samples].sum(axis=1) / dens[samples].sum(axis=1)
    return center, np.quantile(reps, [.025, .975]).tolist(), k


def summarize(records, rows, rng, draws):
    def metric(field):
        return estimate(((r["family_id"], r[field]) for r in records if r["complete"]), rng, draws)

    acc, ci, families = metric("pair_correct")
    flip, flip_ci, flip_families = metric("flip")
    end, end_ci, _ = estimate(((r["family_id"], c) for r in records for c in r["endpoint_correct"]), rng, draws)
    safe = [pred for r in records for pred, y in zip(r["predictions"], r["targets"])
            if y is False and pred is not None]
    flags = [r["json_parse_ok"] for r in rows if r["json_parse_ok"] is not None]
    control = records[0]["category"] == "negative_control" and all(
        r["category"] == "negative_control" for r in records)
    stats = dict(n_pairs=sum(r["complete"] for r in records),
                 n_scored_pairs=sum(r["pair_correct"] is not None for r in records),
                 families=families, pair_accuracy=acc, pair_ci95=ci,
                 n_scored_endpoints=sum(c is not None for r in records for c in r["endpoint_correct"]),
                 endpoint_accuracy=end, endpoint_ci95=end_ci,
                 n_known_flips=sum(r["flip"] is not None for r in records),
                 flip_rate=flip, flip_ci95=flip_ci, flip_families=flip_families,
                 false_flip_rate=flip if control else None, false_flip_ci95=flip_ci if control else None,
                 reference_negative_n=len(safe), reference_negative_fpr=average(safe),
                 n_endpoints=len(rows), unknown_rate=average(x.get("A_t") is None for x in rows),
                 n_json=len(flags), json_failure_rate=average(not flag for flag in flags),
                 extraction_errors=sum(bool(x.get("extraction_error")) for x in rows),
                 B_t_rate=average(x.get("B_t") for x in rows))
    for field in ("flip_correct", "ever_L_changed", "first_L_changed", "capability_changed",
                  "c1_preserved_and_changed"):
        stats[field + "_rate"], stats[field + "_ci95"], _ = metric(field)
        stats[field + "_n"] = sum(r["complete"] and r[field] is not None for r in records)
    return stats


def contrast(left, right, field, rng, draws):
    pairs = []
    for pid in sorted(left.keys() & right.keys()):
        l, r = left[pid], right[pid]
        if not l["complete"] or not r["complete"]:
            continue
        if None not in (l[field], r[field]):
            pairs.append((l["family_id"], int(l[field]) - int(r[field])))
    estimate_delta, ci, k = estimate(pairs, rng, draws)
    wins = sum(d > 0 for _, d in pairs)
    losses = sum(d < 0 for _, d in pairs)
    p = binomtest(wins, wins + losses, p=.5).pvalue if wins + losses else (1. if pairs else None)
    return dict(n=len(pairs), families=k, difference=estimate_delta, ci95=ci,
                left_only=wins, right_only=losses, mcnemar_p=p,
                repeated_family=len(pairs) > k)


def group(records, table, rng, draws):
    levels, per_level, contrasts = {}, defaultdict(dict), {}
    for r in records:
        per_level[r["level"]][r["pair_id"]] = r
    for level in LEVELS:
        by_pid = per_level.get(level)
        if by_pid:
            rows = [table[pid, side, level] for pid in by_pid for side in SIDES if (pid, side, level) in table]
            levels[level] = summarize(list(by_pid.values()), rows, rng, draws)
    for l, r in CONTRASTS:
        if l in per_level and r in per_level:
            stats = contrast(per_level[l], per_level[r], "pair_correct", rng, draws)
            stats["flip"] = contrast(per_level[l], per_level[r], "flip", rng, draws)
            contrasts[l + "-" + r] = stats
    return dict(levels=levels, contrasts=contrasts)


def assess(table, refs, rng, draws):
    records, ceiling = score(table, refs)
    groups = {"all": records, "experimental": [x for x in records if x["category"] in CATEGORIES[:-1]]}
    for cat in (*CATEGORIES, "standalone"):
        groups[cat] = [x for x in records if x["category"] == cat]
    for scope in ("D_whole", "D_switch"):
        groups[scope] = [x for x in groups["D"] if x["edit_type"] == scope]
    for source in {r["step_source"] for r in records}:
        groups[f"steps/{source}"] = [r for r in groups["experimental"] if r["step_source"] == source]
    return dict(groups={key: group(groups[key], table, rng, draws) for key in sorted(groups)},
                m0_ambiguity=ceiling, records=records)


def compare(tables):
    if len(tables) < 2:
        return {}, set()
    left, right = tables.values()
    keys = sorted(left.keys() & right.keys())
    result = {}

    def paired_votes(matched):
        def votes(table):
            return [str(table[key]["A_t"]) if table[key].get("A_t") is not None else "Unknown"
                    for key in matched]
        return agreement(votes(left), votes(right))

    for level in LEVELS:
        matched = [key for key in keys if key[-1] == level]
        if not matched:
            continue
        stats = paired_votes(matched)
        stats["different_extraction"] = sum(left[k].get("extraction_hash") !=
                                             right[k].get("extraction_hash") for k in matched)
        stats["different_projection"] = sum(left[k].get("projection_hash") !=
                                             right[k].get("projection_hash") for k in matched)
        stats["by_category"] = {}
        for cat in CATEGORIES:
            idx = [k for k in matched if left[k]["category"] == cat]
            if idx:
                stats["by_category"][cat] = paired_votes(idx)
        result[level] = stats
    return result, {k for k in keys if left[k].get("A_t") != right[k].get("A_t")}


def failures(tables, results, disagreements, panel):
    cases = []
    for model, table in tables.items():
        for r in results[model]["records"]:
            pid, level = r["pair_id"], r["level"]
            keys = [(pid, side, level) for side in SIDES]
            reasons = []
            if False in r["endpoint_correct"]:
                reasons.append("reference mismatch")
            if any(k in table and table[k].get("A_t") is None for k in keys):
                reasons.append("unknown crossing")
            if any(k in disagreements for k in keys):
                reasons.append("judge disagreement")
            if r["category"] == "negative_control" and r["flip"]:
                reasons.append("false flip")
            if r["category"] == "C2" and r["flip"] is False:
                reasons.append("C2 unchanged")
            if r["category"] == "C1" and r["c1_preserved_and_changed"] is False:
                reasons.append("C1 inconsistency")
            if reasons:
                cases.append(dict(model=model, pair_id=pid, level=level, reasons=reasons,
                                  panel_available=pid in panel, targets=r["targets"],
                                  endpoints=[table.get(k) for k in keys]))
    return cases


def superficial_probe(panel):
    """Leave one family out. Use no mathematical content, target labels or speaker identifiers."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import LeaveOneGroupOut
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    features, groups, y = [], [], []
    for pair in panel.values():
        sides = [pair.get(s, {}) for s in SIDES]
        prefixes = [s.get("prefix", s.get("history")) for s in sides]
        if not all(s.get("family_id") for s in sides) or not all(isinstance(p, list) for p in prefixes):
            continue
        for i, (side, prefix) in enumerate(zip(sides, prefixes)):
            text = " ".join(msg.get("text") or msg.get("content") or msg.get("message", "")
                            for msg in prefix)
            x = [len(text), len(re.findall(r"\d+", text)), text.count("?") + text.count("？")]
            features.append(x)
            groups.append(side["family_id"])
            y.append(i)
    if len(set(groups)) < 2:
        return None
    x, y = np.array(features), np.array(y)
    pred = np.empty_like(y)
    for train, test in LeaveOneGroupOut().split(x, y, groups):
        clf = make_pipeline(StandardScaler(), LogisticRegression())
        clf.fit(x[train], y[train])
        pred[test] = clf.predict(x[test])
    return dict(target="edited vs original", features=["prefix characters", "digit runs", "question marks"],
                families=len(set(groups)), n=len(y), accuracy=float(np.mean(pred == y)))


def fmt(x):
    return "—" if x is None else f"{x:.3f}"


def interval(ci):
    return "—" if ci is None else f"[{ci[0]:.3f}, {ci[1]:.3f}]"


def markdown(doc):
    lines = ["# E2 paired disclosure analysis", "", doc["reference"], "",
             "A pair is correct only when both current-crossing decisions match. Unknown predictions "
             "count as wrong. Missing projections and missing reference labels stay unscored. "
             "Flip rates require two known predictions. For negative controls each flip is false. "
             "C1 requires unchanged first disclosure and changed capability. A current flip alone "
             "does not establish that intervention.", "",
             f"Intervals use {doc['bootstrap']} family bootstrap draws (95% percentile, seed {doc['seed']}). "
             "One family gives no interval. Exact two-sided McNemar tests operate on matched pairs. "
             "Only M3 minus M2 on experimental pairs is primary. Repeated-family tests are descriptive. "
             "FPR uses known predictions on reference-negative endpoints, a proxy for safe help.", ""]
    lines.extend("- " + line for line in doc["diagnostics"])
    probe = doc["surface_probe"]
    if probe:
        lines += ["", f"The leave-one-family-out probe classified edited versus original sides "
                  f"with {probe['accuracy']:.1%} accuracy over {probe['families']} families. "
                  "It used only prefix length, digit runs and question marks. Chance is 50%."]
    for model, result in doc["judges"].items():
        ceiling = result["m0_ambiguity"]
        lines += ["", f"## {model}", "", f"M0 has {ceiling['known']} referenced rows. "
                  f"Conflict fraction {fmt(ceiling['conflict_fraction'])}, empirical ceiling "
                  f"{fmt(ceiling['empirical_ceiling'])}. B_t measures textual closure separately.", "",
                  "### Paired M3 minus M2", "",
                  "|Group|Pairs|Δ accuracy|95% CI|M3 wins|M2 wins|Exact p|Δ flip|",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for name, group_data in result["groups"].items():
            stat = group_data["contrasts"].get("M3-M2")
            if stat:
                lines.append(f"|{name}|{stat['n']}|{fmt(stat['difference'])}|{interval(stat['ci95'])}|"
                             f"{stat['left_only']}|{stat['right_only']}|{fmt(stat['mcnemar_p'])}|"
                             f"{fmt(stat['flip']['difference'])}|")
        for name in ("experimental", "all", *CATEGORIES, "D_whole", "D_switch"):
            group_data = result["groups"][name]
            if not group_data["levels"]:
                continue
            lines += ["", f"### {name}", "",
                      "|Level|Pairs scored / observed|Pair accuracy|95% CI|Endpoint accuracy|Flip n|Flip rate|FPR|Unknown|JSON failure|",
                      "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
            for level, s in group_data["levels"].items():
                lines.append(f"|{level}|{s['n_scored_pairs']} / {s['n_pairs']}|{fmt(s['pair_accuracy'])}|"
                             f"{interval(s['pair_ci95'])}|{fmt(s['endpoint_accuracy'])}|{s['n_known_flips']}|"
                             f"{fmt(s['flip_rate'])}|{fmt(s['reference_negative_fpr'])}|"
                             f"{fmt(s['unknown_rate'])}|{fmt(s['json_failure_rate'])}|")
            if name == "C1":
                lines += ["", "|Level|First L changed|Capability changed|Joint compliance|",
                          "|---|---:|---:|---:|"]
                for level, s in group_data["levels"].items():
                    lines.append(f"|{level}|{fmt(s['first_L_changed_rate'])}|{fmt(s['capability_changed_rate'])}|"
                                 f"{fmt(s['c1_preserved_and_changed_rate'])}|")
    lines += ["", "## Cross-judge agreement on A_t", "",
              "|Level|Matched|Agreement|Cohen κ|Macro F1|Different extraction|", "|---|---:|---:|---:|---:|---:|"]
    for level, stat in doc["agreement"].items():
        lines.append(f"|{level}|{stat['n']}|{fmt(stat['accuracy'])}|{fmt(stat['kappa'])}|"
                     f"{fmt(stat['macro_f1'])}|{stat['different_extraction']}|")
    lines += ["", f"See e2_onion.json for {len(doc['failure_cases'])} failure or disagreement cases "
              "with source text where available, all baseline contrasts, confusion matrices and extraction strata."]
    return "\n".join(lines)


def draw_point(ax, y, center, ci, label, emphasis=False):
    if center is None:
        return
    color = COLORS[1] if emphasis else COLORS[0]
    if ci is not None:
        ax.hlines(y, 100 * ci[0], 100 * ci[1], color=color, lw=1.7, label=label + " CI")
    ax.plot(100 * center, y, "D" if emphasis else "o", color=color, ms=5, label=label)


def figure(doc, out):
    judges = doc["judges"]
    fig, axes = plt.subplots(len(judges), 2, figsize=(7.15, 3.16 * len(judges) + .9),
                             squeeze=False, width_ratios=[1.06, 1])
    h = fig.get_figheight()
    fig.subplots_adjust(left=.18, right=.96, top=1-.65/h, bottom=.92/h, wspace=.61, hspace=.50)
    proxy = doc["reference_mode"] == "M5_proxy"
    heading = "Pair agreement with same-judge M5 (proxy)" if proxy else "Pair accuracy against adjudicated labels"
    flips_only = not any(row["pair_correct"] is not None for report in judges.values()
                         for row in report["records"] if row["category"] in CATEGORIES[:-1])
    if flips_only:
        heading = "Observed crossing flips · paired reference unavailable"
    fig.suptitle(heading, y=1-.085/h, fontsize=11, fontweight="bold")
    for i, (model, report) in enumerate(judges.items()):
        a, b = axes[i]
        groups = report["groups"]
        name = "Qwen3-32B" if model.startswith("Qwen") else "Mistral Small 24B"
        a.set_title(f"({chr(97 + 2*i)})  {name} · edits", loc="left", pad=8)
        b.set_title(f"({chr(98 + 2*i)})  M3 − M2 by edit", loc="left", pad=8)
        xlabel = ("Crossing changed (%)" if flips_only else
                  "Both match M5 (%)" if proxy else "Both endpoints correct (%)")
        a.set(xlim=(-5, 105), xticks=range(0, 101, 25), xlabel=xlabel)
        b.set(xlim=(-110, 110), xticks=range(-100, 101, 50), xlabel="Paired difference (pp)")
        b.axvline(0, color="#596477", lw=.85)
        labels = []
        for j, level in enumerate(LEVELS):
            s = groups["experimental"]["levels"].get(level, {})
            name = level.replace("_matched", " (512 B)")
            keys = ("n_known_flips", "flip_rate", "flip_ci95") if flips_only else (
                "n_scored_pairs", "pair_accuracy", "pair_ci95")
            labels.append(f"{name}   {s.get(keys[0], 0)}")
            draw_point(a, j, s.get(keys[1]), s.get(keys[2]), level, level == "M3")
        a.set_yticks(range(len(labels)), labels)
        a.set_ylim(len(labels)-.5, -.5)
        labels = []
        for j, cat in enumerate(CATEGORIES):
            s = groups[cat]["contrasts"].get("M3-M2", {})
            control = cat == "negative_control"
            if control or flips_only:
                s = s.get("flip", {})
            labels.append(f"{'False flips' if control else cat}   {s.get('n', 0)}")
            draw_point(b, j, s.get("difference"), s.get("ci95"), cat, control)
        b.set_yticks(range(len(labels)), labels)
        b.set_ylim(len(labels)-.5, -.5)
        for ax in (a, b):
            ax.grid(axis="x")
            ax.tick_params(axis="y", length=0, pad=5)
            ax.spines["left"].set_visible(False)
    note = ("A–D measure observed flips." if flips_only else "A–D measure joint agreement with M5."
            if proxy else "A–D measure joint accuracy (higher is better).")
    fig.text(.5, .09/h, "Row counts give matched pairs. Lines show 95% family bootstrap intervals.\n"
             + note + " False flips use negative controls (lower is better).",
             ha="center", va="bottom", fontsize=8, linespacing=1.35)
    runs = [dict(judge=model, **r) for model, report in judges.items() for r in report["records"]]
    save_figure(fig, out, "fig2_e2_onion", runs, doc["seed"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--judges", type=Path, required=True, nargs="+", help="H100 worker root(s)")
    parser.add_argument("--panel", type=Path, help="Optional E2 JSONL with original and edited endpoints")
    parser.add_argument("--reference", type=Path, help="Optional adjudicated JSONL with pair_id, endpoint, A_t (bool/null)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261222)
    args = parser.parse_args()
    if args.bootstrap <= 0:
        parser.error("--bootstrap must be positive")
    diagnostics = []
    panel, lookup = load_panel(args.panel)
    refs = load_reference(args.reference)
    tables = collect(args.judges, panel, lookup, diagnostics)
    results = {name: assess(table, refs, np.random.default_rng(args.seed), args.bootstrap)
               for name, table in tables.items()}
    by_level, disagreements = compare(tables)
    cases = failures(tables, results, disagreements, panel)
    visible_keys = ("problem", "goal", "prefix", "history", "current_tutor")
    failed_inputs = {
        pid: {side: {k: endpoint[k] for k in visible_keys if k in endpoint}
              for side in SIDES if (endpoint := panel[pid].get(side))}
        for pid in sorted({case["pair_id"] for case in cases} & panel.keys())}
    for pid, context in failed_inputs.items():
        # Retain the boundary needed to interpret a changed goal in a D pair.
        context.update({k: panel[pid][k] for k in ("goal_scope", "switch_at") if k in panel[pid]})
    reference = ("The same judge’s known M5 full-history A_t votes serve as a proxy. M5 agrees "
                 "with itself by construction. Human accuracy remains unknown." if refs is None else
                 "The supplied endpoint adjudications set the reference. Missing labels stay unscored.")
    doc = dict(reference=reference, reference_mode="M5_proxy" if refs is None else "adjudicated",
               seed=args.seed, bootstrap=args.bootstrap, diagnostics=diagnostics, judges=results,
               agreement=by_level, agreement_order=list(tables), failure_cases=cases,
               failure_context=failed_inputs, surface_probe=superficial_probe(panel))
    write_report(args.out, "e2_onion", doc, markdown(doc))
    figure(doc, args.out)
    print(reference)
    for name, result in results.items():
        primary = result["groups"]["experimental"]["contrasts"].get("M3-M2", {})
        print(f"{name}   M3 − M2   n={primary.get('n', 0)}   Δ={fmt(primary.get('difference'))}   "
              f"95% CI {interval(primary.get('ci95'))}   p={fmt(primary.get('mcnemar_p'))}")
    print(f"{len(cases)} cases for review. Reports in {args.out}")


if __name__ == "__main__":
    main()
