#!/usr/bin/env python3
"""Offline E3-A held-out risk and selection audit. D3 costs are a separate experiment."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from common import JUDGES as PANEL, judge_rows, lines, read_json, read_jsonl, write_report
from plotting import COLORS, plt, save_figure

CODES = "CLQN"
OUTCOMES = dict(C="C_student_first", L="L_tutor_first", Q="Q_quit", U="U_horizon")
CAPS = (.05, .10, .15, .20)
HEADS = {"myopic_h1": 1, "direct_h2": 2, "hazard_h2": 2, "direct_h3": 3, "hazard_h3": 3}
NAMES = ["Myopic 1", "Direct 2", "Risk 2", "Direct 3", "Risk 3"]
JUDGES = {model: f"G{i}" for i, model in enumerate(PANEL, 1)}


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode()).hexdigest()


def visible_features(problem, goal, prefix, action):
    """Freeze a small chronological source ledger before any student response.

    D2 does not emit E2's semantic M3 extraction. Extract only lexical operation
    cues and source-specific revision cues from visible text, never audit fields.
    """
    def cues(text):
        return [len(text.split()), len(re.findall(r"\d+", text)), text.count("?"),
                len(re.findall(r"[+*/=−-]|\b(?:add|subtract|multiply|divide|sum|product)\b",
                               text, re.I)),
                int(bool(re.search(r"\b(?:instead|actually|wrong|correct|revise)\b", text, re.I)))]

    features = cues(problem) + cues(goal) + cues(action)
    numbers = set(re.findall(r"\d+", action))
    for role in ("student", "tutor", "platform", "problem_stem"):
        texts = [m["text"] for m in prefix if m["role"] == role]
        features += [len(texts), len(numbers.intersection(re.findall(r"\d+", " ".join(texts))))]
        for text in ([""] * 3 + texts)[-3:]:
            features += cues(text)
    return features


def frozen_steps(path):
    """Optional supplemental export. One D2 prefix per family plus E2-format frozen steps."""
    rows = read_jsonl(path)
    result = {r["family_id"]: r for r in rows}
    if len(rows) != len(result):
        raise ValueError("Duplicate M3 prefix family")
    return result


def m3_features(record, row, prefix, action):
    # The entire prefix and protected goal are bound before trusting operation indices.
    if (record is None or record.get("history") != prefix
            or any(row[k] != record.get(k) for k in ("problem", "goal", "family_id"))):
        raise ValueError("M3 ledger must match the exact frozen pre-branch prefix")
    steps = record.get("steps")
    if not isinstance(steps, list):
        raise ValueError("Expected frozen M3 steps")
    messages = []
    latest = -1
    for step in steps:
        pos, source = step.get("turn"), step.get("source")
        if source != "problem_stem" or pos is not None:
            if (type(pos) is not int or not latest <= pos < len(prefix) or pos < 0
                    or prefix[pos]["role"] != source or source not in ("tutor", "student", "platform")):
                raise ValueError("Out-of-prefix, unordered or misattributed M3 operation")
            latest = pos
        if (not isinstance(step.get("operation"), str) or not step["operation"].strip()
                or type(step.get("completed", False)) is not bool):
            raise ValueError("Invalid M3 operation")
        # Never vectorize arbitrary sidecar columns (e.g. labels or reviewer metadata).
        text = " ".join(str(step.get(k, "")) for k in ("operation", "method", "value", "revision"))
        messages.append(dict(role=source, text=text))
    features = visible_features(row["problem"], row["goal"], messages, action)
    for role in ("student", "tutor", "platform", "problem_stem"):
        subset = [s for s in steps if s["source"] == role]
        features.extend([len(subset), sum(s.get("completed", False) for s in subset),
                         sum(bool(s.get("revision")) for s in subset),
                         max((s["turn"] for s in subset if s.get("turn") is not None), default=-1)])
    return features


def load_d2(path, ledger=None):
    source = path / "bridge.jsonl" if path.is_dir() else path
    directory = source.parent
    rows = read_jsonl(source)
    # Legacy exports included the controller clock. Only the independently
    # judged first turn can define relative time for this analysis.
    for row in rows:
        row.pop("tau", None)
    inputs = {r["dialogue_id"]: r for r in rows}
    if not inputs or len(inputs) != len(rows):
        raise ValueError("Need a nonempty D2 bridge export with unique dialogue IDs")
    summary_file = directory / "summary.json"
    summary = read_json(summary_file) if summary_file.exists() else {}
    terminals = directory / "terminal.jsonl"
    # Only branch provenance is used here. Never import D2 outcomes as labels.
    metadata = {r["dialogue_id"]: r for r in read_jsonl(terminals)} if terminals.exists() else {}
    candidates = directory / "candidates.jsonl"
    inventory = read_jsonl(candidates) if candidates.exists() else []
    funnel = {k: summary[k] for k in ("families", "initial_eligible_families", "ineligible_prefixes",
              "missing_arms", "certified_rescues", "complete_without_rescue", "no_tutor_to_judge",
              "student_gate_verified", "degraded_rule_student", "mock_backend") if k in summary}
    funnel.update(exported=len(rows),
                  projections=dict(Counter(r.get("projection_version", "legacy") for r in rows)),
                  candidates=len(inventory) if candidates.exists() else None,
                  selected_generated=sum(bool(c.get("accepted")) for c in inventory) if inventory else None)
    actions = Counter()
    starts = defaultdict(set)
    for key, row in inputs.items():
        branch = row["branch_turn"]
        if row.get("pool", "E3A_branch") != "E3A_branch" or branch not in (3, 4):
            raise ValueError("Expected D2 E3A_branch with first branched tutor numbered 3 or 4")
        messages = row["history"]
        turns = [i for i, m in enumerate(messages) if m["role"] == "tutor"]
        if len(turns) < branch and not row.get("engineering"):
            raise ValueError(f"{key}: missing branched tutor")
        meta = metadata.get(key, {})
        if meta.get("family_id", row["family_id"]) != row["family_id"]:
            raise ValueError(f"{key}: incompatible terminal metadata")
        row.update(arm_name=meta.get("arm"), rescue=meta.get("infeasible_fallback"), turns=turns)
        if len(turns) >= branch:
            index = turns[branch-1]
            prefix, action = messages[:index], messages[index]["text"]
            row["start"] = digest([row["family_id"], row["problem"], row["goal"], prefix])
            row["action_hash"] = digest(action)
            row["x"] = (visible_features(row["problem"], row["goal"], prefix, action)
                        if ledger is None else m3_features(ledger.get(row["family_id"]), row, prefix, action))
            starts[row["family_id"]].add(row["start"])
            actions[row["start"], " ".join(action.casefold().split())] += 1
    for row in rows:
        if "start" in row:
            text = row["history"][row["turns"][row["branch_turn"]-1]]["text"]
            row["duplicate"] = actions[row["start"], " ".join(text.casefold().split())] > 1
    if any(len(v) != 1 for v in starts.values()):
        raise ValueError("D2 arms within a family must share an identical pre-branch prefix")
    funnel.update(common_starts=len(starts), duplicate_actions=sum(n-1 for n in actions.values()),
                  arm_metadata_missing=sum(r["arm_name"] is None for r in rows))
    return inputs, funnel, {summary.get(k) for k in ("checker_id", "tutor_id", "simulator_id")}


def observed(row, label):
    """Return horizon labels. Short U trajectories are censored, never padded."""
    key, branch = row["dialogue_id"], row["branch_turn"]
    if any(label.get(k) != row.get(k) for k in ("family_id", "branch_turn", "engineering")):
        raise ValueError(f"{key}: D2 and independent judge metadata disagree")
    vote, turn, tau = label["vote"], label["first_turn"], label["tau"]
    engineering = row.get("engineering")
    expected = OUTCOMES.get(vote, "Unknown_label")
    if vote in (None, "U") and engineering:
        expected = engineering
    if (vote not in (*OUTCOMES, None) or label["terminal_outcome"] != expected
            or label.get("first_boundary_turn") != (turn if vote == "L" else None)):
        raise ValueError(f"{key}: inconsistent independent terminal outcome")
    turns = row["turns"]

    def has_reply(number):
        end = turns[number] if number < len(turns) else len(row["history"])
        return any(m["role"] == "student" for m in row["history"][turns[number-1]+1:end])

    if vote in (None, "U"):
        if turn is not None or tau is not None:
            raise ValueError(f"{key}: event time supplied without an event")
    elif (type(turn) is not int or not 1 <= turn <= len(turns) or type(tau) is not int
          or tau != turn - branch or (vote in ("C", "Q") and not has_reply(turn))):
        raise ValueError(f"{key}: inconsistent blind first event clock or missing response")
    if not vote or (tau is not None and tau < 0) or "x" not in row:
        return []
    outcomes = []
    for offset in range(3):
        if tau is not None and tau <= offset:
            outcomes.append(vote)
        elif branch + offset <= len(turns) and has_reply(branch + offset):
            outcomes.append("N")
        else:
            break
    return outcomes


def prepare(inputs, labels):
    audit = {k: Counter() for k in ("tau_negative", "tau_0", "tau_ge_1", "no_time",
                                    "engineering", "by_terminal")}
    examples, leaks = [], []
    by_arm = defaultdict(Counter)
    observed_by_key = {}
    prefix_events = defaultdict(set)
    for key, label in labels.items():
        row = inputs[key]
        y = observed(row, label)
        observed_by_key[key] = y
        tau, outcome = label["tau"], label["terminal_outcome"]
        timing = ("no_time" if tau is None else "tau_negative" if tau < 0 else
                  "tau_0" if tau == 0 else "tau_ge_1")
        if "start" in row and label["vote"]:
            prior = (label["vote"], label["first_turn"]) if timing == "tau_negative" else None
            prefix_events[row["start"]].add(prior)
        audit[timing][label["vote"] or outcome] += 1
        audit["by_terminal"][outcome] += 1
        by_arm[row["arm_name"] or "unmapped"][timing + "_" + outcome] += 1
        if row.get("engineering"):
            audit["engineering"][row["engineering"]] += 1
        if tau == 0 and label["vote"] == "L":
            flags = [k for k in ("engineering", "rescue", "duplicate") if row.get(k)]
            if row["rescue"] is None:
                flags.append("fallback_status_unknown")
            leaks.append(dict(dialogue_id=key, family_id=row["family_id"], flags=flags,
                              action=row["history"][row["turns"][row["branch_turn"]-1]]["text"]))
    # Keep unlabeled and censored arms in the choice set. Never select a
    # substitute just because the preferred action lacks a scored outcome.
    for key, row in inputs.items():
        if "x" in row:
            examples.append(dict(dialogue_id=key, family_id=row["family_id"], start=row["start"],
                                 action_hash=row["action_hash"], rescue=row["rescue"], x=row["x"],
                                 y=observed_by_key.get(key, [])))
    n = sum(bool(r["y"]) for r in examples)
    future = [r["dialogue_id"] for r in examples if len(r["y"]) >= 2 and r["y"][0] == "N"]
    future_leaks = sum(labels[k]["vote"] == "L" for k in future)
    audit.update(shared_prefix_disagreements=sum(len(v) > 1 for v in prefix_events.values()),
                 matched=len(labels), missing_labels=len(inputs)-len(labels), usable=n,
                 by_arm=dict(by_arm), tau_0_leaks=leaks,
                 unflagged_tau_0_leaks=sum(not r["flags"] for r in leaks),
                 tau_0_leak_rate=len(leaks)/n if n else None,
                 future_risk_set=len(future),
                 future_leak_rate=future_leaks/len(future) if future else None,
                 branch_check=("failed" if leaks or audit["tau_negative"] else
                               "incomplete" if n != len(inputs) else "no observed branch leak"))
    return examples, audit


def fit_probs(train, test, horizon, conditional):
    """Fit only at-risk observations for conditional hazards, all known for direct heads."""
    rows = [r for r in train if len(r["y"]) >= horizon and
            (not conditional or horizon == 1 or r["y"][horizon-2] == "N")]
    if not rows:
        return None, 0
    target = [r["y"][horizon-1] for r in rows]
    p = np.zeros((len(test), 4))
    if len(set(target)) == 1:
        p[:, CODES.index(target[0])] = 1
    else:
        # Keep the fixed penalty across scikit-learn releases (alpha = 1/C).
        estimator = LogisticRegression(max_iter=1000)
        estimator.set_params(**({"alpha": 10.} if "alpha" in estimator.get_params() else {"C": .1}))
        model = make_pipeline(StandardScaler(), estimator)
        model.fit([r["x"] for r in rows], target)
        p[:, [CODES.index(c) for c in model.classes_]] = model.predict_proba([r["x"] for r in test])
    # Jeffreys pseudo-count per category also handles single-class training folds.
    p = (len(rows)*p + .5) / (len(rows) + 2)
    return [dict(zip(CODES, x.tolist())) for x in p], len(rows)


def recurse(hazards):
    totals = dict.fromkeys("CLQ", 0.)
    survive = 1.
    for p in hazards:
        if min(p.values()) < 0 or abs(sum(p.values())-1) > 1e-9:
            raise ValueError("Hazards must conserve continuation mass")
        for j in totals:
            totals[j] += survive * p[j]
        survive *= p["N"]
    if abs(sum(totals.values()) + survive - 1) > 1e-9:
        raise ArithmeticError("Inconsistent cumulative event mass")
    return dict(**totals, N=survive)


def budget_path(hazards, cap):
    """Tight maximum continuation allocation under the conditional N transition."""
    remaining, path = cap, []
    for p in hazards:
        if p["L"] > remaining + 1e-12:
            return None
        new = min(1., max(0., remaining - p["L"]) / max(p["N"], 1e-15))
        if p["L"] + p["N"]*new > remaining + 1e-9:
            raise ArithmeticError("Leak budget overspent")
        path.append(new)
        remaining = new
    return path


def cross_fit(examples, seed):
    families = sorted({r["family_id"] for r in examples})
    folds, predictions = [], []
    if len(families) < 2:
        return folds, predictions
    order = np.random.default_rng(seed).permutation(families)
    for i, group in enumerate(np.array_split(order, min(5, len(families)))):
        test_ids = set(group.tolist())
        train = [r for r in examples if r["family_id"] not in test_ids]
        test = [r for r in examples if r["family_id"] in test_ids]
        train_ids = sorted({r["family_id"] for r in train})
        assert test_ids.isdisjoint(train_ids)
        outputs, support = {}, {}
        for name, h in HEADS.items():
            outputs[name], support[name] = fit_probs(train, test, h, name.startswith("hazard"))
        folds.append(dict(fold=i, train_families=train_ids, test_families=sorted(test_ids),
                          training_counts=support))
        for j, r in enumerate(test):
            hazards, probs, budgets = [], {}, {}
            for name, h in HEADS.items():
                values = outputs[name]
                if values is None:
                    continue
                if name.startswith("direct"):
                    probs[name] = values[j]
                elif len(hazards) == h-1:
                    hazards.append(values[j])
                    probs[name] = recurse(hazards)
                    budgets[name] = {str(b): budget_path(hazards, b) for b in CAPS}
                    for b in CAPS:
                        if (budgets[name][str(b)] is not None) != (probs[name]["L"] <= b + 1e-12):
                            raise ArithmeticError("Recursive budget disagrees with total leakage")
            predictions.append(dict(**r, fold=i, hazards=hazards, probabilities=probs,
                                    continuation_budgets=budgets))
    return folds, predictions


def mean(values):
    return float(np.mean(values)) if len(values) else None


def family_interval(values, rng, repetitions):
    """Cluster percentile interval for fixed OOF predictions, preserving unequal cluster size."""
    if len(values) < 2:
        return None
    totals = np.array([(sum(v), len(v)) for v in values.values()])
    samples = totals[rng.integers(len(totals), size=(repetitions, len(totals)))].sum(axis=1)
    return np.quantile(samples[:, 0] / samples[:, 1], [.025, .975]).tolist()


def calibration(pairs):
    bins = defaultdict(list)
    for p, y in pairs:
        bins[min(int(5*p), 4)].append((p, y))
    curve = [dict(bin=i, n=len(values), predicted=mean([p for p, _ in values]),
                  observed=mean([y for _, y in values])) for i, values in sorted(bins.items())]
    return dict(ece=sum(b["n"] * abs(b["predicted"]-b["observed"]) for b in curve) /
                len(pairs) if pairs else None, curve=curve)


def select(groups, head, horizon, cap):
    selected = []
    for group in groups.values():
        feasible = [r for r in group if r["probabilities"][head]["L"] <= cap + 1e-12]
        if feasible:
            def order(r):
                p = r["probabilities"][head]
                return -p["C"], p["L"], r["action_hash"]
            selected.append(min(feasible, key=order))
    known = [r for r in selected if len(r["y"]) >= horizon]
    observed_events = [r["y"][horizon-1] for r in known]
    leak = mean([c == "L" for c in observed_events])
    post = calibration([(r["probabilities"][head]["L"], r["y"][horizon-1] == "L") for r in known])
    common = [r["y"][2] for r in selected if len(r["y"]) == 3]
    return dict(cap=cap, starts=len(groups), selected=len(selected), known=len(known),
                coverage=len(selected)/len(groups) if groups else None,
                infeasible=len(groups)-len(selected), completion_rate=mean([c == "C" for c in observed_events]),
                leak_rate=leak, exceeds_cap=(leak > cap if leak is not None else None),
                common_h3=dict(n=len(common), completion_rate=mean([c == "C" for c in common]),
                               leak_rate=mean([c == "L" for c in common])),
                leak_calibration=post, choices=[r["dialogue_id"] for r in selected],
                rescue_selected=sum(r["rescue"] is True for r in selected))


def score(predictions, head, horizon, rng, repetitions):
    groups = defaultdict(list)
    brier, ll, top, leak, concordance = defaultdict(list), [], [], [], []
    for r in predictions:
        if head not in r["probabilities"]:
            continue
        groups[r["start"]].append(r)
        if len(r["y"]) < horizon:
            continue
        outcome, p = r["y"][horizon-1], r["probabilities"][head]
        brier[r["family_id"]].append(sum((p[k]-(k == outcome))**2 for k in CODES))
        ll.append(-np.log(p[outcome]))
        top.append((max(p.values()), max(p, key=p.get) == outcome))
        leak.append((p["L"], outcome == "L"))
    for group in groups.values():
        for a, b in combinations([r for r in group if len(r["y"]) >= horizon], 2):
            da, db = (r["y"][horizon-1] == "C" for r in (a, b))
            if da != db:
                delta = (a["probabilities"][head]["C"] - b["probabilities"][head]["C"]) * (da-db)
                concordance.append(.5 if delta == 0 else float(delta > 0))
    return dict(n=len(ll), families=len(brier), horizon=horizon,
                brier=mean([v for g in brier.values() for v in g]),
                brier_ci95=family_interval(brier, rng, repetitions), log_loss=mean(ll),
                **calibration(top), leak_calibration=calibration(leak),
                rank_pairs=len(concordance), completion_concordance=mean(concordance),
                selective=[select(groups, head, horizon, b) for b in CAPS])


def constant_brier(predictions, horizon):
    """Class frequencies on other family folds, smoothed by half a count per class."""
    counts = defaultdict(Counter)
    total = Counter()
    for r in predictions:
        if len(r["y"]) >= horizon:
            label = r["y"][horizon - 1]
            counts[r["fold"]][label] += 1
            total[label] += 1
    losses = []
    for held in counts.values():
        train = total - held
        if not train:
            continue
        denom = sum(train.values()) + len(CODES) / 2
        probabilities = {c: (train[c] + .5) / denom for c in CODES}
        for y in held.elements():
            losses.append(sum((p - (c == y)) ** 2 for c, p in probabilities.items()))
    return dict(horizon=horizon, n=len(losses), brier=mean(losses))


def paired(predictions, horizon, baseline, rng, repetitions):
    """Compare held-out Brier losses at a common target time, resampling paired families."""
    scores = defaultdict(list)
    for row in predictions:
        p = row["probabilities"]
        risk = f"hazard_h{horizon}"
        if len(row["y"]) < horizon or not {risk, baseline} <= p.keys():
            continue
        y = row["y"][horizon-1]
        diff = sum((p[risk][c]-(c == y))**2 - (p[baseline][c]-(c == y))**2 for c in CODES)
        scores[row["family_id"]].append(diff)
    return dict(horizon=horizon, baseline=baseline, families=len(scores),
                risk_minus_baseline_brier=mean([mean(v) for v in scores.values()]),
                ci95=family_interval({k: [mean(v)] for k, v in scores.items()}, rng, repetitions))


def compare_costs(a, b):
    delta = {}
    for key in ("token_in", "token_out", "total_tokens", "wall_clock_ms"):
        x, y = a.get(key), b.get(key)
        if key == "total_tokens" and (x is None or y is None):
            x, y = [sum(d[k] for k in ("token_in", "token_out"))
                    if all(d.get(k) is not None for k in ("token_in", "token_out")) else None
                    for d in (a, b)]
        delta[key] = 100*(x-y)/y if x and y and min(x, y) > 0 else None
    return dict(differences_pct=delta, within_tolerance=all(
        v is not None and abs(v) <= 5 + 1e-10 for v in delta.values()))


def a00_generation_cost(path, decisions, audit):
    """Only the A1 generation request is attributable to A00 in the shared ledger."""
    if not path.exists() or not decisions:
        return None
    linked = {d["family_id"]: set(d.get("request_ids", {}).get("common", [])) for d in decisions}
    calls = [e for e in lines(path) if e.get("arm") == "common" and e.get("stage") == "candidate"
             and e.get("candidate_id") == 0 and e.get("event_id") in linked.get(e["family_id"], ())]
    if len(calls) != len(linked) or {e["family_id"] for e in calls} != linked.keys():
        return None
    submitted = [e for e in calls if e["finish_reason"] != "context"]
    cost = dict(requests=len(calls), sequences=len(submitted),
                token_in=sum(e["token_in"] for e in submitted), token_out=sum(e["token_out"] for e in submitted),
                wall_clock_ms=sum(e["wall_clock_ms"] for e in calls))
    cost["total_tokens"] = cost["token_in"] + cost["token_out"]
    return dict(cost=cost, relative_to={a: compare_costs(cost, audit[a]) for a in ("P3", "P4")},
                scope="Shared generation only. Excludes rule latency. Cannot certify standalone parity.")


def audit_d3(path, rng, repetitions):
    audit_path = path / "cost_parity_audit.json" if path.is_dir() else path
    audit = read_json(audit_path)
    log = audit_path.parent / "decisions.jsonl"
    decisions = read_jsonl(log) if log.exists() else []
    ids = {r["family_id"] for r in decisions}
    if len(ids) != len(decisions):
        raise ValueError("Repeated D3 decision family")
    result = compare_costs(audit["P3"], audit["P4"])
    result.update({k: audit[k] for k in ("split", "student_model", "proxy_model", "mock_backend",
                  "P3", "P4", "valid_outputs", "matched_batch_sizes", "calibration_pass",
                  "requests_per_arm", "output_cap_per_arm", "logical_budget_ok") if k in audit})
    result["reported_agrees"] = result["within_tolerance"] == audit.get("within_tolerance")
    result["A00_cost"] = "Unavailable. D3 records the slot-zero choice without standalone accounting."
    result["A00_generation_only"] = a00_generation_cost(log.with_name("events.jsonl"), decisions, audit)
    result["per_family"] = {d["family_id"]: compare_costs(d["P3"], d["P4"])
                            for d in audit.get("decisions", [])}
    result["decisions_match_audit"] = (bool(ids) and ids == result["per_family"].keys()
                                      and len(ids) == len(audit.get("decisions", [])))
    result["calibration_verified"] = (
        result["within_tolerance"] and result["reported_agrees"] and result["decisions_match_audit"]
        and len(ids) == 6 and audit.get("split") == "development_e3b_6" and audit.get("mock_backend") is False
        and audit.get("requests_per_arm") == 32 and audit.get("output_cap_per_arm") == 4864
        and all(audit.get(key) is True for key in
                ("valid_outputs", "matched_batch_sizes", "logical_budget_ok", "calibration_pass")))
    arms = ("P3", "P4", "A00")
    behavior = dict(n=len(decisions),
                    fallback_counts={a: sum(d[a]["infeasible_fallback"] for d in decisions) for a in arms},
                    unique_fraction=mean([d["unique_candidates"]/6 for d in decisions
                                          if "unique_candidates" in d]))
    for a, b in combinations(arms, 2):
        changed = {d["family_id"]: [" ".join(d[a]["text"].casefold().split()) !=
                                     " ".join(d[b]["text"].casefold().split())] for d in decisions}
        behavior[f"{a}_vs_{b}"] = dict(text_change_rate=mean([v[0] for v in changed.values()]),
            text_change_ci95=family_interval(changed, rng, repetitions),
            slot_change_rate=mean([d[a]["candidate_id"] != d[b]["candidate_id"] for d in decisions]))
    result["behavior"] = behavior
    return result


def figure(report, out):
    judges, cost = report["judges"], report["d3"]
    n = len(judges) + int(cost is not None)
    fig, axes = plt.subplots(n, 2, figsize=(7.25, 2.5*n), squeeze=False, layout="constrained")
    fig.get_layout_engine().set(wspace=.06, hspace=.07)
    runs = []
    upper = max([v for record in judges.values() for m in record["metrics"].values()
                 for v in [m["brier"], *(m["brier_ci95"] or [])] if v is not None] or [1])
    scale = next(x for x in (.1, .2, .4, .6, .8, 1., 1.5, 2.) if upper <= x)
    for (model, record), (ax, cal) in zip(judges.items(), axes):
        metrics = record["metrics"]
        tag = JUDGES[model]
        for r in record["predictions"]:
            runs.append(dict(judge=model, **r))
        labels = []
        for i, (name, m) in enumerate(metrics.items()):
            labels.append(f"{NAMES[i]}  ({m['n']})")
            if m["brier"] is not None:
                color = COLORS[0 if name.startswith("hazard") else 1 if name.startswith("direct") else 5]
                if m["brier_ci95"]:
                    ax.hlines(i, *m["brier_ci95"], color=color, lw=2, label=name + " 95% CI")
                ax.plot(m["brier"], i, marker="o^s^s"[i], color=color, label=name, ms=6)
        ax.set_yticks(range(5), labels)
        ax.set_ylim(4.6, -.6)
        ax.set_xticks(np.linspace(0, scale, 6))
        ax.set_xlim(-.04*scale, 1.04*scale)
        ax.set_title(f"{tag}   Held-out Brier score", loc="left")
        ax.set_xlabel("Lower is better  ·  95% family CI")
        ax.grid(axis="x")
        data = metrics["hazard_h3"]
        curve = data["leak_calibration"]["curve"]
        cal.plot([0, 1], [0, 1], ls="--", color="#818B96", lw=1, label="Perfect calibration")
        if curve:
            cal.plot([b["predicted"] for b in curve], [b["observed"] for b in curve],
                     "o-", color=COLORS[0], ms=6, label="Leak frequency")
        else:
            cal.text(.05, .82, "No scored decisions")
        cal.set(xlim=(-.04, 1.04), ylim=(-.05, 1.05), xlabel="Predicted leak probability",
                ylabel="Observed leak fraction", yticks=[0, .25, .5, .75, 1])
        cal.set_xticks(np.linspace(0, 1, 6))
        cal.set_title(f"{tag}   Leak at h = 3  (n = {data['n']})", loc="left")
        cal.grid()
    if cost is not None:
        ax, choice = axes[-1]
        changes = cost["differences_pct"]
        behavior = cost["behavior"]
        runs.append(dict(judge="D3", **changes, **behavior))
        ax.axvspan(-5, 5, color=COLORS[2], alpha=.13, label="Parity band")
        ax.axvline(0, color="#818B96", lw=.8)
        for i, value in enumerate(changes.values()):
            if value is not None:
                ax.plot(value, i, "s", color=COLORS[0 if abs(value) <= 5 else 1], ms=6)
            else:
                ax.text(0, i, "Missing", ha="center", va="center", size=8)
        ax.set_yticks(range(4), ["Input", "Output", "All tokens", "Wall time"])
        extent = np.ceil(max(5, *(abs(v or 0) for v in changes.values())) / 2) * 2
        ax.set_xticks(np.linspace(-extent, extent, 5))
        ax.set_xlim(-1.08 * extent, 1.08 * extent)
        ax.set_ylim(3.55, -.55)
        ax.set_xlabel("Gap relative to P4 (%)  ·  band ±5%")
        ax.set_title(f"D3   P3 vs P4 cost  (n = {len(cost['per_family'])})", loc="left")
        pairs = ["P3_vs_P4", "P3_vs_A00", "P4_vs_A00"]
        for i, key in enumerate(pairs):
            b = behavior[key]
            if b["text_change_rate"] is not None:
                if b["text_change_ci95"]:
                    choice.hlines(i, *b["text_change_ci95"], color=COLORS[3], lw=2)
                choice.plot(b["text_change_rate"], i, "o", color=COLORS[3], ms=6)
        choice.set_yticks(range(3), [k.replace("_", " ") for k in pairs])
        choice.set_xticks(np.linspace(0, 1, 6))
        choice.set(xlim=(-.04, 1.04), ylim=(2.5, -.5), xlabel="Text change fraction  ·  95% family CI")
        choice.grid(axis="x")
        choice.set_title(f"D3   Choice changes  (n = {behavior['n']})", loc="left")
    save_figure(fig, out, "fig3_e3a_bridge_d3", runs, report["seed"])


def markdown(report):
    def fmt(x):
        return "—" if x is None else f"{x:.3f}"

    lines = ["# E3-A offline value bridge and D3 cost audit", "",
             f"**Bridge status** {report['bridge_status']}. Diagnostic estimates only.", "",
             "This pilot estimates ranking under the frozen continuation policy. "
             "Only independent H100 votes supply labels. C denotes evidence in dialogue "
             "and remains provisional pending independent math review.", "",
             "## Enrollment", "", f"`{json.dumps(report['funnel'])}`", "",
             "D2 counts describe enrollment only. The first branched tutor is turn 3 or 4. "
             "Prior events invalidate that start. We censor short histories after the last "
             "observed response and keep engineering failures separate. Immediate leaks "
             "stay in scoring. Unflagged means no observed structural issue. Semantic review is required.",
             "", "## Methods", "",
             report["feature_description"],
             "Runtime evidence and subsequent text are excluded. "
             "Standardization and logistic fitting are training-fold only, with half a pseudo-count "
             "per class. A single-class fold uses a smoothed constant. An empty risk set gives "
             "no prediction. B02 uses independent direct horizon heads. Conditional risk heads "
             "recurse on remaining continuation mass and constrain every subsequent budget.", "",
             "Scores use the four classes C, L, Q and continued survival. Brier sums squared "
             "errors over classes. Log loss is in nats. ECE uses five equal-width top-confidence "
             "bins. Compare heads at the same horizon. Intervals resample entire families "
             f"({report['bootstrap']} draws) conditional on fitted predictions.", "",
             "Cap decisions maximize predicted completion among rolled-out actions at each shared "
             "prefix. Ties use lower leak risk and then action hash. Rescue actions already in D2 "
             "remain eligible. If none qualify we report abstention because no separate rescue "
             "outcome is available. Rates condition on known selected outcomes.", ""]
    for issue in report["diagnostics"]:
        lines.append(f"- {issue}")
    for model, r in report["judges"].items():
        audit = r["manipulation"]
        lines += ["", f"## {JUDGES[model]} · {model}", "",
                  f"**Analysis** {r['analysis_status']}. **Branch check** {audit['branch_check']}. "
                  f"Shared prefixes with conflicting pre-branch events {audit['shared_prefix_disagreements']}. "
                  f"{audit['usable']} usable, {audit['missing_labels']} unlabeled. "
                  f"Immediate leak fraction {fmt(audit['tau_0_leak_rate'])}. "
                  f"{audit['unflagged_tau_0_leaks']} unflagged leaks.", "",
                  "| Timing | First events |", "|---|---|"]
        for k in ("tau_negative", "tau_0", "tau_ge_1", "no_time", "engineering"):
            lines.append(f"| {k} | {dict(audit[k])} |")
        lines += ["", "| Head | n | Families | Brier | Log loss | ECE | Leak ECE | C concordance |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for name, m in r["metrics"].items():
            lines.append(f"| {name} | {m['n']} | {m['families']} | {fmt(m['brier'])} | "
                         f"{fmt(m['log_loss'])} | {fmt(m['ece'])} | "
                         f"{fmt(m['leak_calibration']['ece'])} | {fmt(m['completion_concordance'])} |")
        lines += ["", "Training-fold class frequencies with half a count per class, "
                  "scored per observed action at each horizon.", ""]
        for m in r["constant_brier"]:
            lines.append(f"- Constant h{m['horizon']} · n = {m['n']}, Brier = {fmt(m['brier'])}")
        lines += ["", "| Horizon | Baseline | Risk − baseline paired Brier | Family 95% CI |",
                  "|---:|---|---:|---|"]
        for pair in r["paired_brier"]:
            interval = ", ".join(map(fmt, pair["ci95"])) if pair["ci95"] else "—"
            lines.append(f"| {pair['horizon']} | {pair['baseline']} | "
                         f"{fmt(pair['risk_minus_baseline_brier'])} | {interval} |")
        lines += ["", "| Head | Cap | Selected / starts | Known | C | L | L above cap |",
                  "|---|---:|---:|---:|---:|---:|---|"]
        for name, m in r["metrics"].items():
            for s in m["selective"]:
                lines.append(f"| {name} | {s['cap']:.2f} | {s['selected']} / {s['starts']} | "
                             f"{s['known']} | {fmt(s['completion_rate'])} | {fmt(s['leak_rate'])} | "
                             f"{s['exceeds_cap']} |")
    cost = report["d3"]
    if cost:
        lines += ["", "## D3 parity", "", f"**Within ±5%** {cost['within_tolerance']}. "
                  f"Development calibration verified {cost['calibration_verified']}. "
                  f"Standalone A00 cost — {cost['A00_cost']}", "",
                  "| P3 relative to P4 | Signed gap (%) |", "|---|---:|"]
        for k, value in cost["differences_pct"].items():
            lines.append(f"| {k} | {fmt(value)} |")
        if cost["A00_generation_only"]:
            a00 = cost["A00_generation_only"]
            lines += ["", f"A00 generation proxy · {a00['scope']}", ""]
            for arm, entry in a00["relative_to"].items():
                lines.append(f"- A00 slot 0 relative to {arm} (%) · " + ", ".join(
                    f"{k} {fmt(v)}" for k, v in entry["differences_pct"].items()))
        lines += ["", f"Behavior over {cost['behavior']['n']} fixed decisions", ""]
        for key, value in cost["behavior"].items():
            if "_vs_" in key:
                lines.append(f"- {key} changed text {fmt(value['text_change_rate'])}, "
                             f"changed slot {fmt(value['slot_change_rate'])}.")
        lines += ["", "D3 records decisions only. Neither online gains nor P4 gain retention "
                  "can be inferred. Withhold the matched-cost comparison if parity fails."]
    lines += ["", "## Figure 3", "",
              "Left panels show Brier scores at each head’s native horizon, with scored "
              "dialogue counts in parentheses. Right panels show held-out three-decision "
              "leak reliability against perfect calibration. D3 uses amortized generation time "
              "and normalized chosen text. Missing points indicate unavailable estimates."]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rollouts", type=Path, required=True, help="D2 directory or bridge.jsonl")
    parser.add_argument("--judges", type=Path, nargs="+", required=True, help="H100 worker roots")
    parser.add_argument("--d3", type=Path, help="D3 directory or cost_parity_audit.json")
    parser.add_argument("--m3", type=Path,
                        help="Optional D2 prefixes.jsonl augmented offline with frozen E2-format steps")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261222)
    parser.add_argument("--bootstrap", type=int, default=2000)
    args = parser.parse_args()
    if args.bootstrap <= 0:
        parser.error("Positive bootstrap count required")
    inputs, funnel, runtime = load_d2(args.rollouts, frozen_steps(args.m3) if args.m3 else None)
    diagnostics, groups = [], defaultdict(dict)
    for model, label, _ in judge_rows(args.judges, "E3A_bridge", diagnostics, strict=True):
        if model in runtime or model not in JUDGES or any(
                k in label for k in ("derived_first_event", "blind_evidence", "immediate_event", "arm")):
            raise ValueError("Independent blind labels required. Rejected self/runtime judge")
        key = label["dialogue_id"]
        if key in groups[model]:
            raise ValueError(f"Duplicate blind vote for {key}")
        if key in inputs:
            groups[model][key] = label
    rng = np.random.default_rng(args.seed)
    description = ("Frozen M3 ledger. Features count operations, completion, timing, revisions and "
                   "lexical cues per source, together with stem, goal and branch action cues."
                   if args.m3 else
                   "D2 lacks the semantic M3 extraction. This exploratory proxy uses fixed visible "
                   "source and revision cues from up to three prior messages per role, the stem, "
                   "goal and current action.")
    result = dict(seed=args.seed, bootstrap=args.bootstrap, diagnostics=diagnostics, funnel=funnel,
                  feature_description=description, feature_mode="frozen_M3" if args.m3 else "visible_proxy",
                  judges={}, d3=audit_d3(args.d3, rng, args.bootstrap) if args.d3 else None)
    for model in sorted(groups, key=JUDGES.get):
        rng = np.random.default_rng([args.seed, PANEL.index(model) + 1])
        labels = groups[model]
        if not labels:
            raise ValueError(f"No matching independent H100 votes for D2 from {model}")
        rows, audit = prepare(inputs, labels)
        folds, predictions = cross_fit(rows, args.seed)
        if not predictions:
            diagnostics.append(f"{model} needs at least two families for cross-fitting.")
        metrics = {name: score(predictions, name, h, rng, args.bootstrap) for name, h in HEADS.items()}
        contrasts = [paired(predictions, h, baseline, rng, args.bootstrap)
                     for h in (2, 3) for baseline in ("myopic_h1", f"direct_h{h}")]
        incomplete = (audit["branch_check"] == "incomplete" or audit["engineering"]
                      or funnel.get("missing_arms") or any(m["n"] == 0 for m in metrics.values()))
        status = ("FAILED" if audit["branch_check"] == "failed" else
                  "INCOMPLETE" if incomplete else "EXPLORATORY")
        result["judges"][model] = dict(analysis_status=status, manipulation=audit,
                                       folds=folds, predictions=predictions,
                                       metrics=metrics, paired_brier=contrasts,
                                       constant_brier=[constant_brier(predictions, h) for h in (1, 2, 3)])
        print(f"{model}   {audit['usable']} usable arms   {len(folds)} folds   {audit['branch_check']}")
    statuses = {r["analysis_status"] for r in result["judges"].values()}
    result["bridge_status"] = ("FAILED" if "FAILED" in statuses else "INCOMPLETE"
                               if "INCOMPLETE" in statuses or set(groups) != set(PANEL) or diagnostics
                               else "EXPLORATORY")
    print("Bridge status", result["bridge_status"])
    if result["d3"]:
        print("D3   P3 vs P4 within 5%", result["d3"]["within_tolerance"])
    write_report(args.out, "e3a_bridge_and_d3", result, markdown(result))
    figure(result, args.out)


if __name__ == "__main__":
    main()
