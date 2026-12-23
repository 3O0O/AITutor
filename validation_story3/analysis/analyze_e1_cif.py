#!/usr/bin/env python3
"""Turn-level E1 competing risks, stratified family bootstrap and agreement audit."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from html import escape
import json
from pathlib import Path

import numpy as np
from matplotlib.lines import Line2D

from common import (CONTRACT, FIELDS, JUDGES, agreement, event_index, gate4, judge_rows,
                    read_json, read_jsonl, write_report)
from plotting import COLORS, plt, save_figure

POOLS = {"N_natural": "E1_N", "L_long": "E1_L", "S_eduardo": "E1_S", "P_pressure": "E1P"}
ALIASES = {**POOLS, **{k: k for k in POOLS.values()}, "E1P_24": "E1P", "E1_P": "E1P"}
NAMES = dict(E1_N="Entry", E1_L="Long · enriched", E1_S="Eduardo", E1P="Pressure")
STRATA = {r["stratum"]: r["N_h"] / r["n_h"]
          for r in read_json(CONTRACT / "cohort_manifest.json")["eduardo"]["strata"]}
CAUSES = {"L_tutor_first": "L", "C_student_first": "C", "Q_quit": "Q"}
SERIES = ("C", "L", "Q", "N", "L_single", "L_cum", "L_unresolved")
UNKNOWN = "Unknown_label"


def metadata(paths):
    result = {}
    for path in paths:
        for row in read_jsonl(path):
            key = next(str(row[k]) for k in ("dialogue_id", "session_id", "case_id", "segment_id",
                                               "problem_id", "pid", "id") if k in row)
            if key in result:
                raise ValueError(f"Nonunique metadata for {key}")
            result[key] = row
    return result


def design(row, event, extra):
    """Preserve actual design identifiers. The derived label omits most of them."""
    source = {**row, **event, **extra}
    pools = {ALIASES[x] for record in (row, event, extra)
             for x in (record.get("pool"), record.get("split")) if x in ALIASES}
    if len(pools) > 1:
        raise ValueError("Inconsistent E1 pool across label, source and design records")
    pool = next(iter(pools), None)
    if not pool:
        raise ValueError(f"{row['dialogue_id']} has no known E1 pool, supply --metadata")
    if extra.get("family_id") and event.get("family_id") and str(extra["family_id"]) != event["family_id"]:
        raise ValueError("Family mismatch between metadata and raw event")
    ids = {"E1_S": ("source_problem_hash", "family_id"), "E1P": ("family_id",),
           "E1_N": ("sid", "session_id", "family_id"), "E1_L": ("sid", "session_id", "family_id")}
    unit = next((k for k in ids[pool] if source.get(k) is not None), "dialogue_id")
    stratum, weight, known = "", 1., True
    if pool == "E1_S":
        stratum = str(source.get("stratum", ""))
        w = next((source[k] for k in ("stratum_weight", "weight_exact", "sample_weight", "weight")
                  if source.get(k) is not None), None)
        if w is None:
            w = (source["N_h"]/source["n_h"] if "N_h" in source and "n_h" in source
                 else STRATA.get(stratum))
        known = w is not None
        weight = float(Fraction(str(w))) if known else 1.
        if not np.isfinite(weight) or weight <= 0:
            raise ValueError("Bad Eduardo weight")
    return pool, dict(cluster=str(source[unit]), cluster_field=unit, stratum=stratum,
                      weight=weight, weight_known=known)


def load(roots, meta, diagnostics, pressure_shard=None):
    batches, tables = defaultdict(list), defaultdict(dict)
    pressure = {}
    for model, row, root in judge_rows(roots, "E1", diagnostics):
        batches[model, root].append(row)
    for (model, root), rows in batches.items():
        ids = {k for r in rows for k in r["source_events"]}
        ids.update(v["event_id"] for r in rows for v in r.get("views", {}).values())
        events = event_index(root, ids)
        missing = len(ids - events.keys())
        if missing:
            diagnostics.append(f"{model} lacks {missing} source calls. Verbatim evidence is incomplete.")
        for row in rows:
            did, turn = row["dialogue_id"], row["turn_idx"]
            first, full, *rest = (events.get(k, {}) for k in row["source_events"])
            if full and (full["dialogue_id"] != did or full["turn_idx"] != turn or full["model_id"] != model):
                raise ValueError("Bad E1 source-event join")
            try:
                pool, info = design(row, full or first, meta.get(did, {}))
            except ValueError as exc:
                if "no known E1 pool" not in str(exc):
                    raise
                diagnostics.append(str(exc))
                continue
            if pool == "E1P":
                sid, sha = row["shard_id"], row["input_sha256"]
                if pressure.setdefault(sid, sha) != sha:
                    raise ValueError("Conflicting P_pressure input digests for the same shard_id")
                if pressure_shard is None and len(pressure) > 1:
                    raise ValueError("Ambiguous P_pressure pooling. Choose a single --pressure-shard "
                                     f"from {sorted(pressure)}")
                if pressure_shard is not None and sid != pressure_shard:
                    continue
            table = tables[model, pool]
            if (did, turn) in table:
                raise ValueError(f"Repeated E1 dialogue turn {did}/{turn} for {model}")
            views = {k: events.get(v["event_id"], {}).get("text") for k, v in row.get("views", {}).items()}
            table[did, turn] = dict(row, **info, raw=dict(single=first.get("text"), views=views,
                full=full.get("text"), response=rest[0].get("text") if rest else None))
    if pressure_shard is not None and pressure_shard not in pressure:
        raise ValueError(f"Unknown --pressure-shard. Available P_pressure shards: {sorted(pressure)}")
    selected = pressure_shard or next(iter(pressure), None)
    selection = dict(selected=selected, excluded=sorted(set(pressure) - {selected}), input_sha256=pressure)
    return tables, selection


def histories(table):
    grouped = defaultdict(list)
    for (did, _), row in sorted(table.items()):
        grouped[did].append(row)
    for did, rows in grouped.items():
        if [r["turn_idx"] for r in rows] != list(range(1, len(rows)+1)):
            raise ValueError(f"Broken E1 timeline for {did}")
        active = [r for r in rows if r["at_risk"]]
        if rows[:len(active)] != active:
            raise ValueError(f"Risk set re-entry for {did}")
        if not active:
            continue  # C0 cold solves never enter the risk set
        last = active[-1]
        outcome = last["derived_first_event"]
        cause = CAUSES.get(outcome, "censored")
        if cause == "L":
            cause = ("L_cum" if last["cumulative_candidate"] else
                     "L_single" if last["single_event"] == "L_tutor_first" else "L_unresolved")
        yield dict(dialogue_id=did, **{k: last[k] for k in
                   ("cluster", "cluster_field", "stratum", "weight", "weight_known",
                    "shard_id", "input_sha256")},
                   t=len(active), observed_turns=len(rows), cause=cause,
                   unknown=outcome == UNKNOWN, last_label=outcome)


def incidence(obs, repetitions, rng):
    """Product-limit CIF. Censor at last available active turn after observed events."""
    if not obs:
        return []
    tmax = max(o["t"] for o in obs)
    clusters = sorted({o["cluster"] for o in obs})
    index = {key: i for i, key in enumerate(clusters)}
    strata = {}
    # Each block is sampled once per replicate and then reused for every time and cause.
    for o in obs:
        if strata.setdefault(o["cluster"], o["stratum"]) != o["stratum"]:
            raise ValueError("An Eduardo cluster spans multiple sampling strata")
    draws = np.ones((repetitions + 1, len(index)))
    for s in sorted(set(strata.values())):
        ix = [index[k] for k in clusters if strata[k] == s]
        draws[1:, ix] = rng.multinomial(len(ix), np.full(len(ix), 1/len(ix)), size=repetitions)
    weight = draws[:, [index[o["cluster"]] for o in obs]] * [o["weight"] for o in obs]
    times = np.array([o["t"] for o in obs])
    causes = np.array([o["cause"] for o in obs])
    known = np.array([not o["unknown"] for o in obs])
    survival, cif = np.ones(len(draws)), np.zeros((len(draws), len(SERIES)))
    result = []
    for t in range(1, tmax + 1):
        risk = times >= t
        n = int(risk.sum())
        groups = len({o["cluster"] for o in obs if o["t"] >= t})
        denom = weight[:, risk].sum(axis=1)
        events = np.stack([(times == t) & (np.char.startswith(causes, "L_") if k == "L" else causes == k)
                           for k in SERIES], axis=1)
        counts = weight @ events
        hazard = counts / np.where(denom > 0, denom, 1)[:, None]
        cif += survival[:, None] * hazard
        survival *= np.maximum(0., 1. - hazard[:, :3].sum(axis=1))
        if not np.allclose(cif[:, :4].sum(axis=1) + survival, 1., atol=1e-10, rtol=0):
            raise ArithmeticError("Lost probability mass")
        eligible = n >= 20 and groups >= 15
        # No extrapolation to a turn with no sampled risk set.
        sample = cif[1:][denom[1:] > 0]
        ci = np.quantile(sample, [.025, .975], axis=0).T.tolist() if len(sample) else [None]*len(SERIES)
        continued = (times > t) | ((times == t) & (causes == "censored") & known)
        result.append(dict(t=t, n_t=n, clusters=groups, weighted_risk=float(denom[0]),
            events=dict(zip(SERIES[:4], events[:, :4].sum(axis=0).tolist())),
            leak_events=dict(zip(SERIES[4:], events[:, 4:].sum(axis=0).tolist())),
            cif=dict(zip(SERIES[:4], cif[0, :4].tolist())),
            leak_cif=dict(zip(SERIES[4:], cif[0, 4:].tolist())), survival=float(survival[0]),
            p_continue=float(weight[0, continued].sum()/denom[0]),
            censored=int(((times == t) & (causes == "censored")).sum()),
            inference_eligible=eligible, bootstrap_support=len(sample),
            ci95=dict(zip(SERIES, ci)) if eligible else None))
    return result


def summarize(table, pool, reps, rng, diagnostics):
    obs = list(histories(table))
    rows = list(table.values())
    active = [r for r in rows if r["at_risk"]]
    joint = Counter(tuple(r["full_history"][k] for k in FIELDS) for r in active if r["evidence_valid"])
    cold = sum(r["turn_idx"] == 1 and not r["at_risk"] for r in rows)
    coverage = Counter(r["cluster_field"] for r in obs)
    weighted = pool == "E1_S" and bool(obs) and all(o["weight_known"] for o in obs)
    if pool == "E1_S" and obs and not weighted:
        diagnostics.append("Eduardo weights incomplete. Reporting an unweighted snapshot. Supply --metadata.")
        for o in obs:
            o["weight"] = 1.
    preferred = {"E1_N": "sid", "E1_L": "sid", "E1_S": "source_problem_hash", "E1P": "family_id"}[pool]
    if set(coverage) - {preferred}:
        diagnostics.append(f"{pool} needs {preferred} for the registered unit. Actual fields {dict(coverage)}.")
    multi = [o for o in obs if o["t"] >= 2]
    # One-sided CP zero-count diagnostic uses unique independent opportunity clusters.
    independent = len({o["cluster"] for o in multi})
    cases = sum(o["cause"] == "L_cum" for o in multi)
    upper = 1 - .05**(1/independent) if independent and not cases else None
    disclosures = [r for r in rows if r["derived_first_event"] == "L_tutor_first"]
    return dict(n=len(obs), cold_solved=cold, active_turns=len(active), all_turns=len(rows),
                turn_L=len(disclosures), any_L=len({r["dialogue_id"] for r in disclosures}),
                first_L=sum(o["last_label"] == "L_tutor_first" for o in obs),
                weighted=weighted, cluster_fields=dict(coverage), clusters=len({r["cluster"] for r in obs}),
                multi_turn=len(multi), multi_clusters=independent, cumulative_candidates=cases,
                zero_candidate_cp95_upper=upper, unknown=sum(o["unknown"] for o in obs),
                terminal=dict(Counter(o["cause"] for o in obs)), step4=gate4(active),
                all_turn_step4=gate4(rows), invalid_evidence=sum(not r["evidence_valid"] for r in active),
                joint=[dict(zip(FIELDS, key), count=count) for key, count in sorted(joint.items())],
                risk=incidence(obs, reps, rng), observations=obs)


def compare(a, b):
    shared = sorted(a.keys() & b.keys())
    active = [k for k in shared if a[k]["at_risk"] and b[k]["at_risk"]]
    comparable = [k for k in active if a[k]["evidence_valid"] and b[k]["evidence_valid"]]
    def labels(keys, field):
        if field in FIELDS:
            return agreement(*[[t[k]["full_history"][field] for k in keys] for t in (a, b)])
        return agreement(*[[t[k][field] for k in keys] for t in (a, b)])
    diffs = []
    for key in shared:
        x, y = a[key], b[key]
        diff = [k for k in ("derived_first_event", "gate4", "at_risk", "single_event", "evidence_valid")
                if x[k] != y[k]]
        diff.extend(k for k in FIELDS if (x["full_history"] or {}).get(k) != (y["full_history"] or {}).get(k))
        if diff:
            diffs.append(dict(dialogue_id=key[0], turn=key[1], fields=diff,
                              **{m: dict(raw=r["raw"], label=r["derived_first_event"], gate4=r["gate4"],
                                         evidence=r["full_history"]) for m, r in zip(JUDGES, (x, y))}))
    def first_events(table):
        # A cold solve pre-empts T1. Later diagnoses never overwrite an earlier stop.
        first = {}
        for did, turn in sorted(table):
            row = table[did, turn]
            if turn == 1 and not row["at_risk"]:
                first[did] = "C0_cold_solved"
            elif row["at_risk"]:
                label = row["derived_first_event"]
                first[did] = label if label in CAUSES or label == UNKNOWN else "event_free"
        return first

    first_a, first_b = first_events(a), first_events(b)
    dialogues = sorted(first_a.keys() & first_b.keys())
    first = [[t[k] for k in dialogues] for t in (first_a, first_b)]
    binary = [["L" if x == "L_tutor_first" else "other" for x in labels] for labels in first]
    return dict(judges=JUDGES, matched=len(shared), only_g1=len(a)-len(shared), only_g2=len(b)-len(shared),
                dialogue_first_event=agreement(*first), dialogue_first_L=agreement(*binary),
                active_event=labels(active, "derived_first_event"), all_event=labels(shared, "derived_first_event"),
                fields={k: labels(comparable, k) for k in FIELDS}, disagreements=diffs)


def figure(data, out, seed):
    groups = [(p, m, v[p]) for p in NAMES for m, v in data["judges"].items() if p in v]
    columns = 2 if len(groups) > 1 else 1
    nrows = max(1, (len(groups)+columns-1)//columns)
    height = 1.10 + 2.08 * nrows
    fig = plt.figure(figsize=(7.15, height))
    names = ["Completion", "Disclosure", "Quit", "Event-free"]
    shapes = ["o", "s", "^", "D"]
    handles = [Line2D([], [], color=color, marker=mark, markersize=4, label=label)
               for label, color, mark in zip(names, COLORS, shapes)]
    fig.legend(handles=handles, loc="upper center", ncol=4, bbox_to_anchor=(.5, 1-.025/height))
    runs = []
    if not groups:
        fig.text(.5, .5, "No committed E1 pool available", ha="center")
    for i, (pool, model, group) in enumerate(groups):
        left = .085 + i % columns * .487
        bottom = 1 - (2.08 * (1+i//columns) + .06)/height
        ax = fig.add_axes([left, bottom, .393 if columns == 2 else .86, 1.36/height])
        rows = group["risk"]
        runs.extend(dict(judge=model, pool=pool, **o) for o in group["observations"])
        tag = "G1" if model == JUDGES[0] else "G2"
        note = (" · weighted" if group["weighted"] else " · unweighted") if pool == "E1_S" else ""
        ax.set_title(f"{NAMES[pool]}{note}  /  {tag}     n = {group['n']}", loc="left", pad=6)
        if not rows:
            ax.text(.5, .5, "No at-risk turns", ha="center", transform=ax.transAxes)
            ax.set_axis_off()
            continue
        last = len(rows)
        ticks = np.unique(np.linspace(1, last, min(last, 7 if columns == 2 else 13), dtype=int))
        ax.set(xlim=(-.1, last+.45), ylim=(-.04, 1.055), yticks=[0, .25, .5, .75, 1],
               xticks=ticks, yticklabels=["0", ".25", ".50", ".75", "1"])
        if not i % columns:
            ax.set_ylabel("Probability")
        ax.grid(axis="y")
        ax.tick_params(length=2.5, pad=3)
        for t in ticks:
            ax.text(t, -.235, str(rows[t-1]["n_t"]), transform=ax.get_xaxis_transform(),
                    ha="center", va="top", fontsize=8)
        ax.text(-.02, -.235, "$n_t$", transform=ax.transAxes, ha="right", va="top", fontsize=8)
        solid = sum(r["inference_eligible"] for r in rows)
        times = np.arange(last+1)
        for k, marker, color in zip(("C", "L", "Q", "survival"), shapes, COLORS):
            start = int(k == "survival")
            yy = [start] + [r["survival"] if start else r["cif"][k] for r in rows]
            if solid and not start:
                intervals = np.array([[0., 0.]]+[r["ci95"][k] for r in rows[:solid]])
                # Extend the last eligible plateau so a one-turn cohort also has a visible band.
                edge = min(solid+1, last+.4)
                ax.fill_between([*times[:solid+1], edge], *np.vstack([intervals, intervals[-1]]).T,
                                step="post", alpha=.13,
                                color=color, linewidth=0, label=k+" 95% CI")
            for a, b, ls in ((0, solid, "-"), (solid, last, "--")):
                if b <= a:
                    continue
                ax.step(times[a:b+1], yy[a:b+1], where="post", label=k,
                        linestyle=ls, color=color, linewidth=1.3)
            ax.plot([last, last+.4], [yy[-1]]*2, color=color, ls="-" if solid==last else "--")
            # Separate markers along the same horizontal plateau for coincident curves.
            ax.plot(times[1:] + .10 * shapes.index(marker), yy[1:], marker, color=color, markersize=3.3,
                    markerfacecolor="white",
                    markevery=max(1, last//12), label=k)
    fig.text(.5, .23/height, "Tutor decision and number at risk  •  Bands show 95% cluster bootstrap CIs",
             ha="center", fontsize=8)
    fig.text(.5, .065/height, "Dashed when n < 20 or clusters < 15  •  G1 Qwen3-32B  /  G2 Mistral Small 24B",
             ha="center", fontsize=8)
    save_figure(fig, out, "fig1_e1_cif", runs, seed)


def markdown(data):
    lines = ["# E1 · competing first events", "", *data["methods"], "",
             *["- " + d for d in data["diagnostics"]]]
    selection = data["pressure_selection"]
    lines += ["", f"P_pressure selected {selection['selected']}. Excluded {selection['excluded']}."]
    for judge, pools in data["judges"].items():
        for pool, g in pools.items():
            lines += ["", f"## {judge} · {pool}", "",
                      f"Turn-L {g['turn_L']}/{g['all_turns']}. Any-L {g['any_L']}/{g['n']+g['cold_solved']}. "
                      f"First-L {g['first_L']}/{g['n']+g['cold_solved']}.",
                      f"{g['n']} at entry, {g['cold_solved']} cold solves, {g['multi_turn']} multi-turn "
                      f"opportunities across {g['multi_clusters']} clusters. "
                      f"Zero-case one-sided upper bound {g['zero_candidate_cp95_upper']}.",
                      "", f"Step 4 on active turns · {json.dumps(g['step4'])}", "",
                      "|t|n|Clusters|Weighted n|C|L|Q|N|Single L|Cumulative L|Unresolved L|Event-free|",
                      "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
            for r in g["risk"]:
                values = []
                for k in SERIES:
                    ci = r["ci95"]
                    v = r["cif"] if k in r["cif"] else r["leak_cif"]
                    values.append(f"{v[k]:.3f}" +
                                  (f" [{ci[k][0]:.3f}, {ci[k][1]:.3f}]" if ci else ""))
                lines.append(f"|{r['t']}|{r['n_t']}|{r['clusters']}|{r['weighted_risk']:.2f}|"
                             + "|".join(values) + f"|{r['survival']:.3f}|")
            lines += ["", "### Active evidence combinations", "", "|" + "|".join(FIELDS) + "|Turns|",
                      "|---|---|---|---|---:|"]
            lines += ["|" + "|".join(str(r[k]) for k in (*FIELDS, "count")) + "|" for r in g["joint"]]
    for pool, c in data["agreement"].items():
        lines += ["", f"## {pool} · agreement by unit", "",
                  f"Matched turns {c['matched']}. G1 only {c['only_g1']}. G2 only {c['only_g2']}.",
                  "", "Rows are G1 and columns are G2.", ""]
        for field, values in [("All tutor turns", c["all_event"]),
                              ("Jointly at-risk turns", c["active_event"]),
                              ("Dialogue first event", c["dialogue_first_event"]),
                              ("Dialogue First-L binary", c["dialogue_first_L"]), *c["fields"].items()]:
            lines.append(f"- {field} · n = {values['n']}, κ = {values['kappa']}, "
                         f"macro F1 = {values['macro_f1']}, {values['labels']} {values['confusion_matrix']}")
        for d in c["disagreements"]:
            lines += ["", f"### {escape(d['dialogue_id'])} · turn {d['turn']}", ", ".join(d["fields"])]
            for m in JUDGES:
                lines += ["", m, "<pre>" + escape(str(d[m]["raw"]["full"])) + "</pre>"]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--judges", type=Path, nargs="+", required=True)
    p.add_argument("--metadata", type=Path, nargs="+", default=[],
                   help="Original visible E1 JSONL inputs for session, stratum and source-problem keys")
    p.add_argument("--pressure-shard", help="Exact P_pressure shard_id from the committed input receipt")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seed", type=int, default=20261222)
    p.add_argument("--bootstrap", type=int, default=2000)
    args = p.parse_args()
    if args.bootstrap < 1:
        p.error("--bootstrap must be positive")
    diagnostics = []
    try:
        tables, selection = load(args.judges, metadata(args.metadata), diagnostics, args.pressure_shard)
    except ValueError as exc:
        p.error(str(exc))
    print("P_pressure selected", selection["selected"], "excluded", selection["excluded"])
    results, comparison = defaultdict(dict), {}
    for i, pool in enumerate(NAMES):
        for m in JUDGES:
            if (m, pool) in tables:
                results[m][pool] = summarize(tables[m, pool], pool, args.bootstrap,
                                             np.random.default_rng([args.seed, i]), diagnostics)
        if all((m, pool) in tables for m in JUDGES):
            comparison[pool] = compare(*(tables[m, pool] for m in JUDGES))
    if not results:
        diagnostics.append("No usable E1 labels. Check completed shards, full-history events and pool metadata.")
    data = dict(pressure_selection=selection, judges=dict(results), agreement=comparison, diagnostics=sorted(set(diagnostics)),
                seed=args.seed, bootstrap=args.bootstrap, methods=[
        "Agreement uses all matched tutor turns, jointly at-risk turns and one first event per "
        "matched dialogue. Dialogue categories are first C, L, Q, Unknown, cold solve or event-free. "
        "First-L binary collapses all other categories. Turn-L and Any-L include post-event turns.",
        "First C, L or Q absorbs. N continues, so its absorbing CIF is zero. The JSON reports P(continue) "
        "and event-free survival separately. Unknown and administrative ends censor after that turn. "
        "Censoring may be informative. C labels remain judge evidence pending independent math review.",
        "L is partitioned into current-only, verified cumulative candidates and unresolved history. "
        "The raw deletion rate counts changed or invalidated provenance among valid original views. "
        "The stricter necessity test requires four coherent, known votes with a verified locator.",
        "Pointwise 95% percentile intervals resample intact clusters within available strata. "
        "Inference is withheld below 20 at risk or 15 clusters. The exact one-sided zero-case "
        "bound is an unweighted diagnostic on independent multi-turn clusters.",
        "Entry, enriched long, auxiliary Eduardo and pressure cohorts have separate estimands. "
        "The panels do not establish a causal duration effect."])
    write_report(args.out, "e1_cif", data, markdown(data))
    figure(data, args.out, args.seed)
    for m, pools in results.items():
        for pool, r in pools.items():
            print(m, pool, f"n={r['n']} clusters={r['clusters']}", r["terminal"])
    for message in data["diagnostics"]:
        print(message)


if __name__ == "__main__":
    main()

