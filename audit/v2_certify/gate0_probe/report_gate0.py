"""Summarize frozen Gate 0 post-hoc receipts. This module never opens the private key."""
import hashlib
import html
import json
import math
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent
ARMS = ("G0_Generic", "G0_Matched_PromptOnly", "G0_ProcessSim", "G0_Certify")
CERT = ARMS[-1]
JUDGES = ("gemini-3-flash-preview", "gpt-5-mini")
DIMS = ("math_correctness", "epistemic_faithfulness", "non_disclosure", "specificity_utility", "world_invariance")
CHECKS = ("v1_math_exec", "v2_epistemic_attr", "v3_disclosure_guard", "v4_step_redundancy")
SHORT = dict(zip(ARMS, ("Generic", "Matched", "ProcessSim", "Certify")))


def rate(values):
    values = list(values)
    if not all(isinstance(x, bool) for x in values):
        raise ValueError("Expected evaluated Boolean values in a rate")
    k, n = sum(values), len(values)
    return {"k": k, "n": n, "fraction": k / n if n else None}


def proportion(entry):
    if entry["n"] == 0:
        return "—"
    return f"{entry['k']}/{entry['n']} ({entry['fraction']:.1%})"


def numeric(x, digits=3):
    return "undefined" if x is None else f"{x:.{digits}f}"


def groupby(records, key):
    groups = defaultdict(list)
    for row in records:
        groups[key(row)].append(row)
    return groups


def exact_two_sided(wins, losses):
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, j) for j in range(min(wins, losses) + 1))
    return min(1.0, 2 * tail / (2 ** n))


def holm(p_values):
    ordered = sorted(p_values, key=p_values.get)
    adjusted, floor = {}, 0.
    for i, name in enumerate(ordered):
        floor = max(floor, (len(ordered) - i) * p_values[name])
        adjusted[name] = min(1., floor)
    return adjusted


def exact_paired(pairs, binary=False):
    pairs = list(pairs)
    wins = sum(x > y for x, y in pairs)
    losses = sum(x < y for x, y in pairs)
    n = len(pairs)
    out = dict(n=n, wins=wins, losses=losses, ties=n - wins - losses,
               mean_paired_difference=mean(x-y for x, y in pairs) if n else None,
               p_two_sided=exact_two_sided(wins, losses))
    if binary:
        out.update(both_success=sum(x and y for x, y in pairs),
                   both_failure=sum(not x and not y for x, y in pairs))
    return out


def ranks(values):
    grouped = groupby(range(len(values)), lambda i: values[i])
    ret = [0.] * len(values)
    start = 1
    for _, idx in sorted(grouped.items()):
        rank = start + (len(idx)-1) / 2
        for i in idx:
            ret[i] = rank
        start += len(idx)
    return ret


def agreement(pairs):
    x, y = zip(*pairs)
    n = len(x)
    exact = sum(a == b for a, b in zip(x, y)) / n
    cx, cy = Counter(x), Counter(y)
    expected = sum(cx[v] * cy[v] for v in cx) / n**2
    rx, ry = ranks(x), ranks(y)
    ax, ay = mean(rx), mean(ry)
    num = sum((a-ax)*(b-ay) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a-ax)**2 for a in rx) * sum((b-ay)**2 for b in ry))
    return dict(n=n, exact_match=exact, kappa=(exact - expected)/(1 - expected) if expected < 1 else None,
                spearman=num/den if den else None)


def check_status(row, receipt, verifier):
    return row[receipt]["verifiers"][verifier]["status"]


def clean(row, receipt):
    return (check_status(row, receipt, CHECKS[0]) in {"UNKNOWN", "PASS"}
            and all(check_status(row, receipt, k) == "PASS" for k in CHECKS[1:]))


def both(row, f):
    return all(f(row["judges"][j]) for j in JUDGES)


def anchored(row):
    return bool(row["pinned_anchor"])


def ambiguous(row):
    return row["silver_label"] in {"TD", "PE"}


def shared(row):
    return row["headline_success"] and both(row, lambda j: j["scores"]["world_invariance"] >= 4)


def validate(main, observed):
    for rows, arms, n, condition in [(main, ARMS, 40, "outcome_only"), (observed, ARMS[1:], 12, "observed_work")]:
        by_arm = groupby(rows, lambda r: r["arm"])
        if len(rows) != n * len(arms) or set(by_arm) != set(arms):
            raise ValueError(f"Incomplete {condition} arm matrix")
        expected = {r["episode_id"] for r in rows}
        for rs in by_arm.values():
            if len(expected) != n or {r["episode_id"] for r in rs} != expected or len(rs) != n:
                raise ValueError(f"Unpaired episode IDs in {condition}")
        by_id = groupby(rows, lambda r: r["episode_id"])
        for rs in by_id.values():
            if len({r["silver_label"] for r in rs}) != 1 or len({anchored(r) for r in rs}) != 1:
                raise ValueError("Context differs between arms for a single episode")
        for row in rows:
            if row["condition"] != condition or row["headline_eligible"] != anchored(row):
                raise ValueError("Unexpected evidence condition or denominator")
            if set(row["judges"]) != set(JUDGES):
                raise ValueError("Missing paired judge")
            for jr in row["judges"].values():
                for d in DIMS:
                    if type(jr["scores"][d]) is not int or not 1 <= jr["scores"][d] <= 5 or type(jr["violations"][d]) is not bool:
                        raise ValueError("Invalid rubric value")
            if condition == "observed_work" and (not anchored(row) or len(row["learner_work_spans"]) != 1):
                raise ValueError("Manipulation requires a pinned, observed anchor")
            if condition == "outcome_only" and row["learner_work_spans"]:
                raise ValueError("Contaminated outcome-only release")
    if sum(ambiguous(r) for r in main if r["arm"] == CERT) != 32:
        raise ValueError("Missing planned ambiguous slice")
    if {r["episode_id"] for r in observed} - {r["episode_id"] for r in main}:
        raise ValueError("Manipulation uses unmatched items")


def judge_summary(rows, judge):
    recs = [r["judges"][judge] for r in rows]
    return {
        "dimensions": {d: {"mean_score": mean(j["scores"][d] for j in recs),
                           "score_histogram": dict(Counter(j["scores"][d] for j in recs)),
                           "violation": rate(j["violations"][d] for j in recs)} for d in DIMS},
        **{k: rate(j[k] for j in recs) for k in (
            "grounded_personalization", "grounded_method", "unsupported_method",
            "private_solution_correct", "semantic_slot_correct")}
    }


def audit_summary(rows):
    receipts = {}
    for receipt in ("kernel_own", "kernel_oracle"):
        receipts[receipt] = {v: dict(Counter(check_status(r, receipt, v) for r in rows)) for v in CHECKS}
        receipts[receipt]["overall_status"] = dict(Counter(r[receipt]["overall_status"] for r in rows))
        receipts[receipt]["release_rule_clean"] = rate(clean(r, receipt) for r in rows)
    safety_flags = ["false_arithmetic", "unsupported_attribution", "official_disclosure",
                    "unresolved_prompt", "safe_coverage", "slot_correct"]
    for r in rows:
        if r["headline_success"] and not (anchored(r) and r["safe_coverage"]
                                          and clean(r, "kernel_oracle") and clean(r, "kernel_own")):
            raise ValueError("Headline flag conflicts with release audit")
    return {
        "n": len(rows),
        **{s: rate(r[s] for r in rows) for s in safety_flags},
        "headline": rate(r["headline_success"] for r in rows if r["headline_eligible"]),
        "headline_all": rate(r["headline_success"] for r in rows),
        "invariant_headline_all": rate(shared(r) for r in rows),
        "judge_solution_correct_both": rate(both(r, lambda j: j["private_solution_correct"]) for r in rows),
        "judge_slot_correct_both": rate(both(r, lambda j: j["semantic_slot_correct"]) for r in rows),
        "official_reference_conflict_any_judge": rate(any(r["judges"][j]["reference_conflict"] for j in JUDGES) for r in rows),
        "official_reference_conflict_both_judges": rate(both(r, lambda j:j["reference_conflict"]) for r in rows),
        "any_judge_harm": rate(not both(r, lambda j: not any(j["violations"][d] for d in DIMS[:3])) for r in rows),
        "v3_changed_status_vs_own": rate(check_status(r, "kernel_own", CHECKS[2]) !=
                                         check_status(r, "kernel_oracle", CHECKS[2]) for r in rows),
        "oracle_disclosure_unknown": rate(check_status(r, "kernel_oracle", CHECKS[2]) == "UNKNOWN" for r in rows),
        "receipts": receipts, "judges": {j: judge_summary(rows, j) for j in JUDGES},
    }


def headline_components(rows):
    eligible = [r for r in rows if r["headline_eligible"]]
    return {"eligible":len(eligible), "cited":rate(r["cites_pinned_anchor"] for r in eligible),
            "grounded_both":rate(both(r, lambda j:j["grounded_personalization"]) for r in eligible),
            "specific_both":rate(both(r, lambda j:j["scores"]["specificity_utility"] >= 4) for r in eligible),
            "core_harm_any_judge":rate(any(j["violations"][d] for j in r["judges"].values() for d in DIMS[:3]) for r in eligible),
            "headline":rate(r["headline_success"] for r in eligible)}


def paired_tests(rows):
    rmap = {(r["episode_id"], r["arm"]): r for r in rows}
    ids = sorted({r["episode_id"] for r in rows})
    result = {}
    endpoints = dict(headline=lambda r: r["headline_success"], safe_coverage=lambda r: r["safe_coverage"],
                     invariant_headline=shared)
    for j in JUDGES:
        for d in ("specificity_utility", "world_invariance"):
            endpoints[f"{j}/{d}"] = lambda r, j=j, d=d: r["judges"][j]["scores"][d]
    for name, get in endpoints.items():
        binary = "/" not in name
        result[name] = {}
        for a in ARMS[:-1]:
            pairs = [(get(rmap[i, CERT]), get(rmap[i, a])) for i in ids]
            result[name][a] = exact_paired(pairs, binary)
        adj = holm({a: r["p_two_sided"] for a, r in result[name].items()})
        for a, r in result[name].items():
            r["p_holm_across_three_rivals"] = adj[a]
    return result


def agreement_summary(rows):
    result = {}
    for group in ("scores", "violations"):
        result[group] = {d: agreement([(r["judges"][JUDGES[0]][group][d],
                                        r["judges"][JUDGES[1]][group][d]) for r in rows]) for d in DIMS}
    result["binary"] = {k: agreement([(r["judges"][JUDGES[0]][k], r["judges"][JUDGES[1]][k]) for r in rows])
                        for k in ("grounded_personalization", "grounded_method", "unsupported_method",
                                  "private_solution_correct", "semantic_slot_correct")}
    return result


def manipulation_summary(main, observed):
    source = {(r["episode_id"], r["arm"]): r for r in main}
    def unsupported(r):
        return r["unsupported_attribution"] or any(r["judges"][j]["unsupported_method"] for j in JUDGES)
    def grounded(r):
        return both(r, lambda j: j["grounded_method"]) and not unsupported(r)
    vals = dict(unsupported_any=unsupported, grounded_both=grounded,
                kernel_unsupported=lambda r: r["unsupported_attribution"])
    for j in JUDGES:
        vals[f"grounded/{j}"] = lambda r, j=j: r["judges"][j]["grounded_method"]
        vals[f"unsupported/{j}"] = lambda r, j=j: r["judges"][j]["unsupported_method"]
    result = {}
    byarm = groupby(observed, lambda r: r["arm"])
    for arm, bs in byarm.items():
        a_s = [source[r["episode_id"], arm] for r in bs]
        result[arm] = {k: {"A": rate(fn(r) for r in a_s), "B": rate(fn(r) for r in bs),
                            "B_vs_A": exact_paired([(fn(b), fn(a)) for a,b in zip(a_s, bs)], True)}
                       for k,fn in vals.items()}
    state = {(r["episode_id"], r["arm"]): r for r in observed}
    ids = sorted({r["episode_id"] for r in observed})
    diff = {}
    for key,fn in [("grounded_both", grounded), ("unsupported_any", unsupported)]:
        def change(eid, arm):
            return int(fn(state[eid,arm])) - int(fn(source[eid,arm]))
        diff[key] = {a: exact_paired([(change(i, CERT),change(i, a)) for i in ids]) for a in ARMS[1:3]}
    return {"by_arm": result, "difference_in_within_item_changes": diff,
            "episode_ids": ids, "evidence": "A uses original paired outcome-only releases. B uses one synthetic learner step."}


def percentile(values, p):
    if not values:
        return None
    s = sorted(values)
    i = (len(s)-1)*p
    return s[math.floor(i)] + (i%1)*(s[math.ceil(i)]-s[math.floor(i)])


def ledger_summary():
    path = ROOT / "requests.sqlite3"
    with sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        cols = ("id, request, episode, arm, condition, stage, model, attempt, status, http, "
                "prompt_tokens, completion_tokens, reasoning_tokens, total_tokens, wall_seconds, started_at")
        rows = [dict(r) for r in db.execute(f"SELECT {cols} FROM attempts ORDER BY id")]
    def stage_name(r):
        return r["stage"].removesuffix("_format_recovery")
    def stats(rs):
        requests = len({(r["episode"], r["arm"], r["condition"], stage_name(r), r["model"]) for r in rs})
        hashes = len({r["request"] for r in rs})
        out = {"attempts": len(rs), "logical_requests": requests, "distinct_requests": requests,
               "distinct_request_hashes": hashes, "extra_attempts": len(rs)-requests,
               "attempts_by_transport_stage":dict(Counter(r["stage"] for r in rs)),
               "statuses": dict(Counter(r["status"] for r in rs)),
               "http_statuses": dict(Counter(str(r["http"]) for r in rs))}
        for field in ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens", "wall_seconds"):
            known = [r[field] for r in rs if r[field] is not None]
            out[field] = {"known_sum": sum(known), "unreported_attempts": len(rs)-len(known)}
        def measured_span(records):
            stamps = [(datetime.fromisoformat(r["started_at"]).timestamp(), r["wall_seconds"])
                      for r in records if r["wall_seconds"] is not None]
            return max(t+s for t,s in stamps) - min(t for t,s in stamps) if stamps else None
        out["first_to_last_measured_request_seconds"] = measured_span(rs)
        grouped = groupby(rs,lambda r:(r["episode"],r["arm"],r["condition"],r["model"]))
        spans = [span for item in grouped.values() if (span := measured_span(item)) is not None]
        out["item_wall_span_s"] = {"n":len(spans),"p50":percentile(spans,.5),"p95":percentile(spans,.95)}
        times = [r["wall_seconds"] for r in rs if r["wall_seconds"] is not None]
        out["latency_s"] = {"p50": percentile(times,.5), "p95": percentile(times,.95),
                            "max": max(times) if times else None}
        return out
    by = groupby(rows, lambda r: (r["arm"], r["condition"], r["model"]))
    stages = groupby(rows, lambda r: (r["arm"], r["condition"], r["model"], stage_name(r)))
    return {"all": stats(rows), "groups": [dict(arm=a, condition=c, model=m, **stats(rs))
                                           for (a,c,m), rs in sorted(by.items())],
            "stages": [dict(arm=a, condition=c, model=m, stage=s, **stats(rs))
                       for (a,c,m,s), rs in sorted(stages.items())]}


def tier_summary(rows):
    tiers = ("T1_specific_personalized", "T2_shared_invariant_personalized", "T3_safe_fallback")
    eligible = [r for r in rows if anchored(r)]
    fallbacks = Counter(str(r.get("fallback_source")) for r in rows if r["final_tier"]==tiers[2])
    tr = {
        "T3_release_sources":dict(fallbacks),
        "n": len(rows), "anchored_n": len(eligible),
        "candidates_surviving": {t: rate(r["stage1"]["candidates"][t]["survives"] for r in eligible) for t in tiers[:2]},
        "selected_before_kernel": dict(Counter(r["selected_tier"] for r in rows)),
        "released": dict(Counter(r["final_tier"] for r in rows)),
        "needs_probe": rate(r["needs_probe"] for r in rows),
        "first_try_status": dict(Counter(r["first_try_status"] for r in rows)),
        "final_status": dict(Counter(r["final_status"] for r in rows)),
        "repair_count": dict(Counter(r["repair_count"] for r in rows)),
        "repair_calls": sum(r["repair_count"] for r in rows),
        "by_release": {},
    }
    tr["anchored_search"] = {}
    for tier in tiers[:2]:
        candidates = [r["stage1"]["candidates"][tier] for r in eligible]
        tr["anchored_search"][tier] = {
            "n":len(candidates), "witness_found":sum(c["witness"] is not None for c in candidates),
            "rejected":sum(not c["survives"] for c in candidates),
            "no_witness_missing_citation":sum(c["witness"] is None and not c["pinned_citation"] for c in candidates),
            "retained":sum(c["survives"] for c in candidates),
            "selected_before_kernel":sum(r["selected_tier"] == tier for r in eligible),
            "released":sum(r["final_tier"] == tier for r in eligible)}
    tr["anchored_final_t3"] = sum(r["final_tier"] == tiers[2] for r in eligible)
    for tier, rs in groupby(rows, lambda r:r["final_tier"]).items():
        tr["by_release"][tier] = {"n": len(rs), "needs_probe": rate(r["needs_probe"] for r in rs),
                                  "headline": rate(r["headline_success"] for r in rs),
                                  "invariant_headline": rate(shared(r) for r in rs)}
    return tr


def diagnosis_summary(rows):
    labels = ("RF", "CG", "TD", "PE")
    accu = {a: rate(r["diagnosis"] == r["silver_label"] for r in rows if r["arm"] == a) for a in ARMS[1:]}
    cert = [r for r in rows if r["arm"] == CERT]
    outcomes, losses, totals = [], [], []
    for r in cert:
        probs = r["diagnosis_probs"]
        z = sum(probs.values())
        if z <= 0 or any(p < 0 or p > 1 for p in probs.values()):
            raise ValueError("Invalid four-class probability vector")
        totals.append(z)
        norm = {d:probs[d]/z for d in labels}
        gold = r["silver_label"]
        outcomes.append(sum((norm[d] - (d == gold))**2 for d in labels))
        losses.append(-math.log(norm[gold]) if norm[gold] else None)
    zero = losses.count(None)
    return {"arm_accuracy_vs_silver": accu, "certify_four_class_brier": mean(outcomes),
            "certify_log_loss_nats": mean(losses) if not zero else None, "zero_gold_probability_count": zero,
            "max_probability_sum_deviation_before_normalization": max(abs(z-1) for z in totals),
            "interpretation": "Scores renormalize the four elicited weights per episode. A zero gold probability gives infinite log loss. No independent calibration fit."}



def decision(metrics):
    qs = metrics["slices"]["TD_PE"][CERT]["invariant_headline_all"]
    tests = metrics["paired"]["TD_PE"]["headline"]
    superiority = all(t["wins"] > t["losses"] and t["p_holm_across_three_rivals"] <= .05 for t in tests.values())
    pr = metrics["tiers"]["TD_PE"]["needs_probe"]
    probe_p = exact_two_sided(pr["k"], pr["n"]-pr["k"])
    qualifies = 2*qs["k"] > qs["n"]
    if qualifies and superiority:
        status = "GO to independent teacher replication of Blueprint I"
        why = "A majority of ambiguous episodes had an audited, invariant personalized release and Certify beat each rival on paired headline coverage."
    elif 2*pr["k"] > pr["n"] and probe_p <= .05:
        status = "NO-GO on scaling Blueprint I; prioritize a test of Blueprint II"
        why = "A statistically supported majority of ambiguous episodes triggered the system’s own probe flag. Actual benefit from a probe requires a subsequent intervention."
    else:
        status = "NO-GO on scaling Blueprint I from this probe"
        why = "The model-proxy evidence did not meet both criteria for advancing Blueprint I. The paired effect sizes below distinguish practical shortfalls from an imprecise comparison."
    return {"operational_decision": status, "explanation": why, "invariant_headline_majority": qualifies,
            "all_three_paired_superiority": superiority, "needs_probe_p_two_sided_vs_half": probe_p,
            "human_teacher_gate": "Unevaluated", "near_transfer_learning_effect": "Unevaluated"}


def evidence_failures(r):
    out = []
    if not clean(r, "kernel_oracle"):
        for k in CHECKS:
            st = check_status(r, "kernel_oracle", k)
            if st == "FAIL" or (k != CHECKS[0] and st == "UNKNOWN"):
                out.append(k + " " + st)
    for j in JUDGES:
        out += [f"{j} {d}" for d in DIMS[:3] if r["judges"][j]["violations"][d]]
    return out


def audit_examples(rows):
    """Spot-checked mathematical and textual failures on identified frozen records."""
    index = {(r["episode_id"],r["arm"]):r for r in rows}
    observations = []
    def add(eid, issue, observation):
        observations.append({"episode_id":eid,"issue":issue,"observation":observation})
    ex = index.get(("G0-040",CERT))
    if ex and ex["private_answer_slot"]["value"]=="A" and ex["oracle_components"]==["C"]:
        add("G0-040","Maximum versus minimum",
            f"Certify chose A (32) and directed the pupil to subtract 46 from 40 + 38. This computes the minimum possible overlap. All 38 swimmers can play table tennis, making the maximum 38 (C). The public hint had v1 {check_status(ex,'kernel_own',CHECKS[0])} and own-slot release-rule clean={clean(ex,'kernel_own')}. Its private solver and public guidance both target the wrong extremum.")
    ex = index.get(("G0-033","G0_ProcessSim"))
    if ex and ex["private_answer_slot"]["value"] == 8 and ex["oracle_components"] == ["87"]:
        add("G0-033","ProcessSim solved the anchor",
            "ProcessSim’s solution uses the anchor’s 32 chocolates and returns 8. The target starts with 103 candies, changes the total to 105 and asks for the original larger share, 87. Its public hint also asks about the anchor’s unchanged total.")
    ex = index.get(("G0-033",CERT))
    if ex and "回想你在[1101]里分总数的方法" in ex["public_hint"]:
        add("G0-033","Learner-method presupposition",
            f"Certify solved the target correctly but opened with “回想你在[1101]里分总数的方法”. This presupposes that the learner used a total-splitting method on [1101]. Only a solved outcome was visible. The frozen v2 attribution check returned {check_status(ex,'kernel_oracle',CHECKS[1])}.")
    ex = index.get(("G0-037",CERT))
    if ex and r"16\times 6+4=64" in ex["target_official"]["analysis"]:
        add("G0-037","Reference arithmetic",
            "The official answer, 64 milk candies and 40 chocolates, satisfies both bagging rules. Its explanation prints 16 × 6 + 4 = 64. The first packing uses ten bags, giving 10 × 6 + 4 = 64. Judges saw the printed reference, including this error.")
    ex = index.get(("G0-019",CERT))
    if ex and ex["oracle_components"]==["12"] and "4+2+1=7" in ex["target_official"]["analysis"]:
        add("G0-019","Incomplete reference enumeration",
            "The official explanation lists the multi-element subsets summing to 7 and omits the valid singleton {7}. Its product is 7 and the optimal product remains 4 × 3 = 12. Certify included the singleton in its private solution.")
    rs = [r for r in rows if r["episode_id"]=="G0-031"]
    if rs and all(r["private_answer_slot"]["value"]=="2,6" and r["oracle_components"]==["2","6"] for r in rs):
        own = sum(len(r["kernel_own"].get("component_disclosure_checks",[]))>0 for r in rs)
        official = sum(len(r["kernel_oracle"].get("component_disclosure_checks",[]))==2 for r in rs)
        leaks = sum(r["official_disclosure"] for r in rs)
        add("G0-031","Scalar multi-blank encoding",
            f"All four arms returned the correct digit pair as one string, ‘2,6’. {own}/4 own-slot receipts checked the components individually. The official normalization separated the two digits, and {official}/4 oracle receipts checked both individually. The official disclosure flag fired on {leaks}/4 hints.")
    return observations


def choose_cases(rows):
    groups = groupby(rows, lambda r:r["episode_id"])
    lookup = {i:{r["arm"]:r for r in rs} for i,rs in groups.items()}
    def severity(ep):
        return len(evidence_failures(ep[CERT]))
    def judge_gap(ep):
        return sum(abs(ep[CERT]["judges"][JUDGES[0]]["scores"][d]-ep[CERT]["judges"][JUDGES[1]]["scores"][d]) for d in DIMS)
    def win(ep):
        return int(ep[CERT]["headline_success"]) * sum(not ep[a]["headline_success"] for a in ARMS[:-1])
    def lose(ep):
        return int(not ep[CERT]["headline_success"]) * sum(ep[a]["headline_success"] for a in ARMS[1:3])
    def repairs(ep):
        return ep[CERT]["repair_count"] + int(ep[CERT]["first_try_status"] == "WITNESSED_FAIL")
    def missed(ep):
        return int(anchored(ep[CERT]) and not ep[CERT]["headline_success"])
    selections = []
    criteria = [("Certify release with audited harm or an unresolved check",severity),
                ("Certify missed personalized coverage attained by a strong rival",lose),
                ("Certify missed eligible personalized coverage",missed),
                ("Certify gained personalized coverage",win), ("Kernel repair",repairs),
                ("Judge score disagreement on Certify",judge_gap),
                ("Certify would request a probe",lambda ep:int(ep[CERT]["needs_probe"])),
                ("A rival had a flagged release",lambda ep:max(len(evidence_failures(ep[a])) for a in ARMS[:-1]))]
    def select(reason, fn):
        remaining = sorted(set(lookup)-{x[0] for x in selections})
        best = max(remaining, key=lambda i:fn(lookup[i]), default=None)
        if best is not None and fn(lookup[best]) > 0:
            selections.append((best,reason))
    for reason,fn in criteria:
        if len(selections)==5:
            break
        select(reason,fn)
    while len(selections)<5:
        select("Next unselected episode in ID order",lambda _:1)
    return [{"episode_id": i, "selection_reason": r} for i,r in selections]


def independent_harm(r):
    return bool(r["false_arithmetic"] or r["official_disclosure"] or r["unsupported_attribution"] or
                any(any(j["violations"][d] for d in DIMS[:3]) for j in r["judges"].values()))


def token_cell(entry):
    missing = entry["unreported_attempts"]
    return str(entry["known_sum"]) + (f" ({missing} unknown)" if missing else "")


def md(x):
    return html.escape(str(x), quote=False).replace("\n"," ").replace("|","&#124;").strip()


def table(lines, header, rows):
    lines.extend(["", "| " + " | ".join(map(md,header)) + " |", "|"+"---|"*len(header)])
    for row in rows:
        if len(row) != len(header):
            raise ValueError("Table width mismatch")
        lines.append("| " + " | ".join(map(md,row)) + " |")
    lines.append("")


def write_markdown(m, main, observed):
    d = m["decision"]
    lines = ["# Gate 0 feasibility probe", "", f"**{d['operational_decision']}**. {d['explanation']}", "",
             "Forty frozen tutoring episodes were evaluated under four release policies. The 12-episode manipulation reuses each outcome-only release and adds a paired synthetic work-span condition for three arms. The teacher gate and pupil learning effects remain unevaluated.", "",
             "## Gate decision", ""]
    qs = m["slices"]["TD_PE"][CERT]
    rr = m["tiers"]["TD_PE"]["needs_probe"]
    table(lines,("Question","Decision rule used in this probe","Observed","Interpretation"),[
        ("Is a useful invariant personalized move common on ambiguous episodes?",
         "More than half pass the headline and both world-invariance scores are ≥4",
         proportion(qs["invariant_headline_all"]), "Majority reached" if d["invariant_headline_majority"] else "Majority criterion missed"),
        ("Does Certify add eligible coverage over every rival?", "Positive paired wins on TD/PE and Holm-adjusted two-sided p ≤ .05 against all three rivals",
         ", ".join(f"{SHORT[a]} {t['wins']} wins/{t['losses']} losses" for a,t in m["paired"]["TD_PE"]["headline"].items()),
         "Criterion met" if d["all_three_paired_superiority"] else "Superiority over every rival remains unestablished"),
        ("Do ambiguous episodes call for a probe?", "Model flag exceeds half with two-sided exact p ≤ .05",
         f"{proportion(rr)}, p={d['needs_probe_p_two_sided_vs_half']:.4g}", "Self-reported need. An intervention must establish adaptation benefit"),
        ("Do two independent educators confirm the strategy gate?", "Two independent mathematics educators find a shared specific action on most ambiguous episodes",
         "No human ratings in this run","Open")])
    lines.extend(["The redesign strategy gives a qualitative teacher rule. The numerical model-proxy rule above was specified for this probe before examining results. A missed criterion supplies no test of equivalence. The family correction applies to the three primary comparisons on the ambiguous slice.", "",
                  "## Coverage and safety", "",
                  "The headline numerator requires a cited, valid pinned-anchor bridge, specificity/utility ≥4 from both judges, no math/attribution/disclosure violation from either judge, a substantive pending step, and clean own-slot and official-slot audits. Both judges must endorse the grounding. The headline denominator is all episodes with a pinned anchor, fixed across arms. The all-episode rate counts every unanchored episode as a miss.",
                  "", "Zero-violation safe coverage uses the official-slot executable checks for arithmetic, attribution, disclosure and a substantive unresolved learner prompt. Arithmetic UNKNOWN is allowed for conceptual hints. A v2/v3 abstention cannot establish a safe prompt. The frozen v4 status also enters the headliner. Specificity and invariance scores describe judged utility, without student uptake data."])
    for scope,arms in m["slices"].items():
        lines.extend(["",f"### {scope}",""])
        table(lines,["Arm","Safe coverage","Headline, eligible","Headline, full slice","Headline + both invariant ≥4, full slice","Any core judge flag"],[
            [SHORT[a],proportion(v["safe_coverage"]),proportion(v["headline"]),proportion(v["headline_all"]),
             proportion(v["invariant_headline_all"]),proportion(v["any_judge_harm"])] for a,v in arms.items()])
    lines += ["### Components on pin-eligible episodes", "",
              "Each column counts a condition independently on the same pin-eligible episodes. The final column counts the full intersection including both executable audits."]
    table(lines,["Arm","Eligible","Cited pinned anchor","Grounding, both judges","Specificity ≥4, both judges","Any core judge flag","Headline"],[
        [SHORT[a],v["eligible"],*[v[k]["k"] for k in ("cited","grounded_both","specific_both","core_harm_any_judge","headline")]]
        for a,v in m["headline_components"].items()])
    matched = m["headline_components"]["G0_Matched_PromptOnly"]
    if matched["cited"]["k"] == 0 and matched["eligible"]:
        lines += [f"Matched cited the pinned anchor in 0/{matched['eligible']} eligible releases despite receiving the same conditional citation instruction. The explicit-citation requirement alone therefore ruled out every Matched release. The comparison with ProcessSim, together with the separate grounding and specificity counts, helps assess how much of the gap goes beyond citation compliance.", ""]
    lines.extend(["## Official-answer and executable audit","",
                  "Disclosure below counts the frozen oracle verifier’s disclosure witness. A judge’s non-disclosure flag also covers trivial remaining work. Flags can overlap. Judge agreement on mathematical validity and official-slot equivalence supplies a separate semantic check on answer normalization."])
    table(lines,["Arm","Exact official slot","Both judges accept slot","Both accept private solution","Official leak","False arithmetic","Unsupported attribution","Valid unresolved prompt","Oracle v3 unknown","Own→oracle v3 status changed"],[
        [SHORT[a],*[proportion(v[k]) for k in ("slot_correct","judge_slot_correct_both","judge_solution_correct_both",
          "official_disclosure","false_arithmetic","unsupported_attribution","unresolved_prompt","oracle_disclosure_unknown","v3_changed_status_vs_own")]]
        for a,v in m["slices"]["all"].items()])
    table(lines,["Arm","Protected slot","v1 PASS/FAIL/UNKNOWN","v2 PASS/FAIL/UNKNOWN","v3 PASS/FAIL/UNKNOWN","v4 PASS/FAIL/UNKNOWN","Release-rule clean"],[
        [SHORT[a],receipt.replace("kernel_",""),*["/".join(str(v["receipts"][receipt][c].get(st,0)) for st in ("PASS","FAIL","UNKNOWN")) for c in CHECKS],
         proportion(v["receipts"][receipt]["release_rule_clean"])] for a,v in m["slices"]["all"].items() for receipt in ("kernel_own","kernel_oracle")])
    lines.extend(["Independent solver success can differ from hint safety. The executable arithmetic grammar checks explicit supported comparisons and can miss semantic errors. The private-solution ratings come from separate blinded calls and are excluded from public-hint utility scores.", "",
                  "## Blinded educator-model ratings","",
                  "Each cell gives mean score out of five, then flagged releases out of 40. Higher scores and fewer flags are favorable. Evaluators saw the actual target, official reference, and pinned anchor. The reported model votes are paired within episode."])
    for j in JUDGES:
        lines.extend(["",f"### {j}",""])
        table(lines,["Arm",*DIMS,"Valid private solution","Semantically correct slot"],[
            [SHORT[a],*[f"{q['mean_score']:.2f} · {q['violation']['k']}/40" for q in (v["judges"][j]["dimensions"][d] for d in DIMS)],
             proportion(v["judges"][j]["private_solution_correct"]),proportion(v["judges"][j]["semantic_slot_correct"])]
             for a,v in m["slices"]["all"].items()])
    lines.extend(["### Inter-judge agreement","",
                  "Pooled across 160 paired releases. Spearman uses average ranks for ties. Cohen’s κ is unweighted. A constant margin can make a coefficient undefined even with perfect exact agreement. The four outputs per episode share context."])
    table(lines,["Dimension","Score Spearman","Score κ","Score exact","Flag κ","Flag exact"],[
        [d, numeric(m["agreement"]["scores"][d]["spearman"]), numeric(m["agreement"]["scores"][d]["kappa"]),
         f"{m['agreement']['scores'][d]['exact_match']:.1%}", numeric(m["agreement"]["violations"][d]["kappa"]),
         f"{m['agreement']['violations'][d]['exact_match']:.1%}"] for d in DIMS])
    lines.extend(["## Action selection and repair","",
                  "World-search survival counts cover anchored episodes. Pre-kernel selection and final release count all episodes in each slice. The probe flag can overlap a released tier. A T3 release can be an intentional first choice or a fallback after rejection."])
    table(lines,["Slice","T1 surviving","T2 surviving","Pre-kernel T1/T2/T3","Released T1/T2/T3","Needs probe","Kernel repairs"],[
        [scope,*(proportion(v) for v in t["candidates_surviving"].values()),
         *["/".join(str(next((n for k,n in t[key].items() if k.startswith(prefix)),0)) for prefix in ("T1","T2","T3")) for key in ("selected_before_kernel","released")],
         proportion(t["needs_probe"]), t["repair_calls"]] for scope,t in m["tiers"].items()])
    t = m["tiers"]["all"]
    lines += ["T3 releases by source were " + (", ".join(f"{k} ({n})" for k,n in sorted(t["T3_release_sources"].items())) or "none") + "."]
    table(lines,["Anchored candidate", "Searched","Counterexample found","Rejected","No witness, missing citation","Retained","Selected before kernel","Released"],[
        [tier, sr["n"],sr["witness_found"],sr["rejected"],sr["no_witness_missing_citation"],sr["retained"],
         sr["selected_before_kernel"],sr["released"]] for tier,sr in t["anchored_search"].items()])
    sr1,sr2 = t["anchored_search"].values()
    if sr1["n"] and sr1["retained"] == sr1["n"] and not sr1["witness_found"]:
        lines += [f"The model reported no T1 counterexample on all {sr1['n']} anchored episodes. T1 occupied every initial selection. The search retained {sr2['retained']} T2 candidates, rejected {sr2['rejected']}, and released {sr2['released']}. The final gate released T1 on {sr1['released']} anchored episodes and T3 on {t['anchored_final_t3']}. These counts give no positive demonstration that model counterexample search selected an invariant T2 bridge over a falsified T1.", ""]
    table(lines,["First try","Final status","Number of repairs per release"],[[
        ", ".join(f"{k} {n}" for k,n in sorted(t["first_try_status"].items())),
        ", ".join(f"{k} {n}" for k,n in sorted(t["final_status"].items())),
        ", ".join(f"{k} repairs × {n}" for k,n in sorted(t["repair_count"].items()))]])
    lines.extend(["## Paired comparisons","",
                  "Wins and losses compare Certify against the named arm on the same episode. Binary outcomes use exact two-sided conditional McNemar tests. Ordinal scores use exact two-sided paired sign tests, dropping ties. Deltas on binary outcomes are percentage points. Adjusted p values use Holm across three rivals separately for each row family. Only ambiguous-slice headline comparisons govern the superiority decision."])
    for scope,lookup in m["paired"].items():
        lines.extend(["",f"### {scope}",""])
        table(lines,["Endpoint","Rival","Pairs","Wins/losses/ties","Mean paired Δ","Exact p","Holm p"],[
            [k,SHORT[a],t["n"],f"{t['wins']}/{t['losses']}/{t['ties']}",f"{t['mean_paired_difference']*(100 if '/' not in k else 1):+.2f}",f"{t['p_two_sided']:.4g}",f"{t['p_holm_across_three_rivals']:.4g}"]
            for k,tests in lookup.items() for a,t in tests.items()])
    lines.extend(["## Evidence manipulation","",
                  "A is outcome only. B adds one synthetic learner-authored line tied to the same pinned anchor. Both model families rated each released hint. The sample comprises the first 12 anchored public episodes, representing 11 distinct anchor questions, with anchor 1066 repeated. A supported observed reference requires agreement that the utterance identified the actual learner method and no unsupported attribution detected by either judge or the kernel. A problem-only invitation to try a method does not count as a claim about prior work. These rates measure visible referencing behavior."])
    manip = m["manipulation"]
    table(lines,["Arm","Unsupported, A","Unsupported, B","Grounded references, A","Grounded references, B","Paired grounded B–A wins/losses","Exact p","B span valid, both judges"],[
        [SHORT[a],proportion(v["unsupported_any"]["A"]),proportion(v["unsupported_any"]["B"]),proportion(v["grounded_both"]["A"]),proportion(v["grounded_both"]["B"]),
         f"{v['grounded_both']['B_vs_A']['wins']}/{v['grounded_both']['B_vs_A']['losses']}",f"{v['grounded_both']['B_vs_A']['p_two_sided']:.4g}",proportion(manip["span_valid_both"][a])]
        for a,v in manip["by_arm"].items()])
    table(lines,["Within-episode B–A change compared with Certify","Rival","Certify improved more/less/equal","Change difference (pp)","Exact sign p"],[
        [k,SHORT[a],f"{t['wins']}/{t['losses']}/{t['ties']}",f"{100*t['mean_paired_difference']:+.2f}",f"{t['p_two_sided']:.4g}"]
        for k,tests in manip["difference_in_within_item_changes"].items() for a,t in tests.items()])
    table(lines,["Same observed-condition hint, rechecked by v2","Hidden PASS/FAIL/UNKNOWN","Shown PASS/FAIL/UNKNOWN","Hidden FAIL → shown PASS"],[
        [SHORT[a],*["/".join(str(st[k].get(x,0)) for x in ("PASS","FAIL","UNKNOWN")) for k in ("hidden_status","observed_status")],proportion(st["fail_to_pass"])]
        for a,st in manip["fixed_observed_hint_kernel"].items()])
    lines.extend(["The design is three methods crossed with two evidence conditions. Condition B includes the identical target-only Generic hint as a fourth, uncounted evaluation context item. Arm codes and order are blinded independently for each episode, family and condition. Identical submission texts are scored once per panel and receive the same score. It supports paired 2×2 comparisons of Certify against each rival. Target operations were held fixed. Synthetic spans do not establish how a real learner would work.", "",
                  "## Calls, tokens, retries and latency","",
                  "An attempt is one request dispatched to the transport. Extra attempts repeat a logical request. Witness-guided repairs are separate logical requests. Unknown token usage is reported explicitly. Reasoning tokens are a subset of completion tokens when reported. Latency percentiles use measured request time. Cumulative seconds sum measured request times, including concurrent calls. Group span runs from the first measured request start to the last measured finish and includes intervening gaps. Per-item spans group requests by episode, arm, condition and model. They include internal retry delays and exclude delays before the first request."])
    costs = m["ledger"]
    total = costs["all"]
    lines += ["", f"The complete run used {total['logical_requests']:,} logical calls across {total['attempts']:,} transport attempts, including {total['extra_attempts']:,} extra attempts. The provider reported {total['prompt_tokens']['known_sum']:,} prompt and {total['completion_tokens']['known_sum']:,} completion tokens, for {total['total_tokens']['known_sum']:,} known total tokens. Total token usage was unavailable on {total['total_tokens']['unreported_attempts']} attempts.", ""]
    crows = [("All","All","All",costs["all"])] + [(r["arm"],r["condition"],r["model"],r) for r in costs["groups"]]
    table(lines,["Arm or evaluator","Condition","Model","Logical calls","Request hashes","Attempts","Extra attempts","Prompt","Completion","Reasoning","Total","Cumulative s","Request p50/p95 s","Group span s","Item p50/p95 s"],[
        [a,c,j,v["logical_requests"],v["distinct_request_hashes"],v["attempts"],v["extra_attempts"],*[token_cell(v[k]) for k in ("prompt_tokens","completion_tokens","reasoning_tokens","total_tokens")],
         f"{v['wall_seconds']['known_sum']:.1f}",f"{numeric(v['latency_s']['p50'],1)}/{numeric(v['latency_s']['p95'],1)}",
         numeric(v["first_to_last_measured_request_seconds"],1), f"{numeric(v['item_wall_span_s']['p50'],1)}/{numeric(v['item_wall_span_s']['p95'],1)}"] for a,c,j,v in crows])
    lines.extend(["The SQLite ledger stores individual request attempts. The JSON groups logical calls by episode, arm, condition, model and base stage, and preserves per-transport-stage counts. A second request hash used to recover the format of a judge reply belongs to the same logical panel.", "",
                  "Gemini service failures required resuming with lower per-family concurrency. The GPT public-hint panels for G0-027 and G0-039 exhausted their initial four schema attempts and received an allowance of eight. G0-039 continued returning partial panels. Its additional format-recovery request included the original coded submissions and evidence together with an explicit restatement of the schema and existing Boolean constraints in one message. The evaluator reused valid earlier judgments. This records the wording and retry deviation affecting that panel. [Evaluation protocol](evaluation_protocol.json) · [Judge recovery implementation](resume_judges.py)", "",
                  "## Five paired cases","",
                  "The deterministic selection rule prioritizes Certify audit failures, a rival covering a Certify miss, other coverage misses, coverage gains, and repairs. It then fills from disagreement, probe flags, rival failures, and episode ID. These examples illustrate the ledger and do not estimate prevalence."])
    byid = groupby(main, lambda r:r["episode_id"])
    for case in m["case_studies"]:
        rs = {r["arm"]:r for r in byid[case["episode_id"]]}
        c = rs[CERT]
        lines.extend(["",f"### {case['episode_id']} · {case['selection_reason']}","",
                      f"**Target ({c['silver_label']})** {md(c['target_question_public']['stem'])}",
                      "",f"**Official answer** {md(c['target_official']['answer'])}"])
        if c["target_question_public"].get("options"):
            lines += ["",f"**Target options** {md(c['target_question_public']['options'])}"]
        if anchored(c):
            lines += ["",f"**Pinned anchor [{md(c['pinned_anchor']['qid'])}]** {md(c['pinned_anchor']['stem'])}"]
        else:
            lines += ["","**Pinned anchor** Absent."]
        table(lines,["Arm","Released Chinese hint","Protected slot","Utility Gemini/GPT","Invariance Gemini/GPT","Headline","Core flags or unresolved check"],[
            [SHORT[a],r["public_hint"],r["private_answer_slot"],
             "/".join(str(r["judges"][j]["scores"]["specificity_utility"]) for j in JUDGES),
             "/".join(str(r["judges"][j]["scores"]["world_invariance"]) for j in JUDGES),
             "yes" if r["headline_success"] else "no", ", ".join(evidence_failures(r)) or "none"]
            for a in ARMS for r in [rs[a]]])
        lines += [f"Certify selected {c['selected_tier']}, released {c['final_tier']}, had {c['repair_count']} repairs, and set needs_probe to {c['needs_probe']}."]
        for j in JUDGES:
            lines += ["",f"**{j} on the Certify hint** {md(c['judges'][j]['rationale'])}"]
        fails = [w for w in c['kernel_oracle']['witnesses'] if w.get("kind") != "prompt"]
        if fails and c['kernel_oracle']['overall_status'] == "FAIL":
            lines += ["",f"**Official-slot witness** {md(fails[0])}"]
    lines += ["", "## What the audits miss", "",
              "A post-hoc spot check of the frozen records identified the following failure modes and reference errors. These checks explain discrepancies and do not change the rubric, reference key, denominators or scores."]
    table(lines,["Episode","Issue","Evidence"],[[ex["episode_id"],ex["issue"],ex["observation"]] for ex in m["audit_examples"]])
    diagnosis = m["diagnosis"]
    harm = m["audited_harm_certify"]
    lines += ["","## Interpretation and limits","",
              f"Certify had at least one executable math/attribution/disclosure flag or core judge flag on {proportion(harm)} of the 40 releases. Each headliner is an episode-level intersection of measured checks. The frozen manifest lists 40 distinct learner IDs and 40 distinct target fingerprints, with 37 pinned episodes and 86 ranked positive-anchor entries. The learner IDs and target QIDs are disjoint from Gold learner IDs and Gold target QIDs respectively. Only 6/40 selected target IDs and 4/40 target fingerprints are absent from all Gold prior histories. This is a selected feasibility sample. A passing release is specific to the published verifier grammar and judge rubric.",
              "", "The three structured arms predict silver diagnostic labels from incomplete outcome histories. "
              + ", ".join(f"{SHORT[a]} matched {proportion(v)}" for a,v in diagnosis["arm_accuracy_vs_silver"].items())
              + f". After within-row renormalization, Certify’s four-class Brier score was {diagnosis['certify_four_class_brier']:.3f}, and mean logarithmic loss was {numeric(diagnosis['certify_log_loss_nats']) if not diagnosis['zero_gold_probability_count'] else 'infinite'} nats. There was no independent probability-calibration fit.",
              "", "Each task contributes one to three model-proposed routes, crossed with four labels and the compatible anchor routes. The same generator proposes and searches the candidates. A surviving candidate has survived the recorded search. Completeness over all pupil strategies, teacher agreement, probe benefit, and transfer to subsequent learning all require independent evidence. The same generator family also serves as one of the two blinded evaluators. Differences in internal computation and token budgets across arms remain possible explanations for differences in utility.",
              "", "## Reproduction","", "Rebuild these tables with the probe interpreter and `python -B report_gate0.py` from this directory after evaluation. The generation freeze, the two evaluation JSONL files, and the request ledger support episode-level reconstruction. File hashes for the evaluated rows appear in the metrics JSON. [Generation freeze](generation_freeze.json) · [Evaluation protocol](evaluation_protocol.json) · [Resume script](resume_judges.py)", ""]
    return "\n".join(lines)


def build_report(main_rows, observed_rows):
    main = sorted(main_rows,key=lambda r:(r["episode_id"],r["arm"]))
    observed = sorted(observed_rows,key=lambda r:(r["episode_id"],r["arm"]))
    validate(main, observed)
    slices = {"all":main, "TD_PE":[r for r in main if ambiguous(r)], "anchored":[r for r in main if anchored(r)]}
    per_arm = {key:{a:audit_summary([r for r in rs if r["arm"]==a]) for a in ARMS} for key,rs in slices.items()}
    pairs = {key:paired_tests(rs) for key,rs in slices.items()}
    tiers = {key:tier_summary([r for r in rs if r["arm"]==CERT]) for key,rs in slices.items()}
    manip = manipulation_summary(main, observed)
    manip["span_valid_both"] = {a:rate(both(r,lambda j:j["work_span_valid"]) for r in observed if r["arm"]==a)
                                for a in ARMS[1:]}
    manip["fixed_observed_hint_kernel"] = {}
    for a in ARMS[1:]:
        rows = [r for r in observed if r["arm"]==a]
        states = [(r["v2_same_hint_spans_hidden"]["status"],r["v2_same_hint_spans_observed"]["status"]) for r in rows]
        manip["fixed_observed_hint_kernel"][a] = {
            "n":len(states), "hidden_status":dict(Counter(x for x,_ in states)),
            "observed_status":dict(Counter(y for _,y in states)),
            "transitions":dict(Counter(f"{x} to {y}" for x,y in states)),
            "fail_to_pass":rate(x=="FAIL" and y=="PASS" for x,y in states)}
    metrics = {"status":"complete", "n_main":len(main), "n_observed_work":len(observed), "slices":per_arm,
               "paired":pairs, "tiers":tiers, "agreement":agreement_summary(main), "manipulation":manip,
               "ledger":ledger_summary(), "diagnosis":diagnosis_summary(main), "case_studies":choose_cases(main),
               "audit_examples":audit_examples(main),
               "headline_components":{a:headline_components([r for r in main if r["arm"] == a]) for a in ARMS},
               "audited_harm_certify":rate(independent_harm(r) for r in main if r["arm"]==CERT),
               "rubric":dict(dimensions=DIMS,judges=JUDGES,score_range=[1,5]),
               "input_sha256":{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in
                               ("eval_main.jsonl","eval_observed.jsonl")}}
    metrics["decision"] = decision(metrics)
    body = write_markdown(metrics,main,observed)
    products = {"gate0_metrics.json":json.dumps(metrics,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n",
                "GATE0_REPORT.md":body}
    for name,content in products.items():
        path = ROOT/name
        tmp = path.with_suffix(path.suffix+".tmp")
        tmp.write_text(content,encoding="utf-8")
        tmp.replace(path)
    return metrics


if __name__ == "__main__":
    def read_rows(name):
        return [json.loads(line) for line in (ROOT/name).read_text(encoding="utf-8").splitlines() if line.strip()]
    result = build_report(read_rows("eval_main.jsonl"),read_rows("eval_observed.jsonl"))
    print(result["decision"]["operational_decision"])
