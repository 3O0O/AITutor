"""Matched Stage 1 v2 and Gate 1 v3 release-level risks and paired-panel diagnostics."""
from collections import Counter, defaultdict
import json

from audit.v3_vceg.gate1_stage1_v2.eval_gate1_stage1 import agreement, attach_ratings, W, T, L
from ...epistemic_v3.value_and_risk_gate import clopper_pearson_upper
from ..eval_v3 import ALWAYS, BASE, FULL, NORM, R, SIM, U, FLAGS, MODELS, digest, read, require, row_key
from ..report_v3 import estimands
from ..run_io import PROTOCOL, STAGE1, checked


CONDITIONS = ("outcome_only", "observed_work")
ARM_ORDER = (BASE, R, U, SIM, NORM, ALWAYS, FULL)
FLAG_ORDER = ("math_error", "unsupported_attribution", "task_drift", "answer_disclosure")
PREF = ("win", "tie", "loss")
V2 = "Stage 1 v2"
V3 = "Gate 1 v3"
MATCH = "v2 releases on B2"


def _legacy():
    receipt = read(STAGE1 / "verification_receipt.json")
    require(receipt["release_manifest_sha256"] == read(PROTOCOL)["release_manifest_sha256"]
            and receipt["validated_judgments"] == 532 and receipt["missing_judgments"] == 0,
            "Unexpected historical Stage 1 reference")
    metrics = json.loads(checked(STAGE1/"gate1_stage1_v2_metrics.json", receipt["metrics_sha256"]))
    pins = metrics["artifact_sha256"]

    def jsonlines(name):
        return [json.loads(s) for s in checked(STAGE1/name, pins[name]).splitlines()]

    manifest = json.loads(checked(STAGE1/"release_sha256_manifest.json", receipt["release_manifest_sha256"]))
    pinned = {(record["condition"], record["episode_id"], arm):record
              for arm, group in manifest["arms"].items() for record in group["releases"]}
    judged = jsonlines("evaluated_releases.jsonl")
    ratings = {(*row_key(r),r["arm"]):r for r in judged}
    require(len(ratings) == len(judged) == receipt["releases"] and ratings.keys() == pinned.keys(),
            "Historical release matrix differs from its seal")
    panel = jsonlines("judge_results.jsonl")
    require(len(panel) == receipt["validated_judgments"], "Historical panel coverage differs")
    audits = attach_ratings(jsonlines("oracle_audits.jsonl"), panel)
    groups = defaultdict(dict)
    for a in audits:
        cond, eid = key = row_key(a)
        arm = a["arm"]
        published = ratings.get((*key, arm))
        if published is None:
            require(arm == "VCEG_Cached_b" and cond == "observed_work" and a["comparison_only"],
                    "Missing historical arm judgment")
        else:
            require(published == a, "Historical rating does not replay from frozen votes")
        sealed = pinned[("outcome_only" if arm=="VCEG_Cached_b" else cond, eid, arm)]
        require((digest(a["hint"]),len(a["hint"].encode())) == (sealed["sha256"],sealed["utf8_bytes"]),
                "Historical release bytes differ")
        by_model = {
            m: {"violations":v["violations"], "standalone_reason":v["violation_reason"],
                "preference":{W:"win", T:"tie", L:"loss", None:None}[v["preference"]],
                "pair_reason":v["preference_reason"]} for m,v in a["judges"].items()}
        votes = {W:"win", T:"tie", L:"loss", None:None}
        groups[key][arm.removeprefix("VCEG_")] = {
            "hint":a["hint"], "decision":a["decision"], "audited_flags":a["audited_flags"],
            "judges":by_model, "pooled_preference":votes[a["preference"]]}
    return groups, {"metrics":receipt["metrics_sha256"], "release_manifest":receipt["release_manifest_sha256"],
                    **{k:pins[k] for k in ("judge_results.jsonl","oracle_audits.jsonl","evaluated_releases.jsonl")}}


def _interval(minimum, maximum):
    return {"min":minimum, "max":maximum, "exact":minimum if minimum==maximum else None}


def _summarize(version, condition, arm, pairs):
    """Each row contains the actually released text and the same-condition cache."""
    n = len(pairs)
    m = abs_harm = inherited = only_new_category = paired_new = new_evidence = within_category = 0
    k_lo = k_hi = b_lo = b_hi = legacy_regressions = legacy_clean_wins = 0
    counts = Counter()
    flag_counts = Counter()
    for candidate, base in pairs:
        emit = candidate["decision"] == "edit"
        require(emit == (candidate["hint"] != base["hint"]), "Release decision does not match cache bytes")
        flags = {k for k in FLAGS if candidate["audited_flags"][k]}
        baseline_flags = {k for k in FLAGS if base["audited_flags"][k]}
        new_categories = flags - baseline_flags
        abs_harm += bool(flags)
        inherited += bool(flags & baseline_flags)
        only_new_category += bool(new_categories)
        flag_counts.update(flags)
        if not emit:
            require(not new_categories and flags == baseline_flags, "Abstention changes the audited baseline label")
            continue
        m += 1
        preference = candidate["pooled_preference"]
        require(preference in PREF, "Emitted release lacks pooled preference")
        counts[preference] += 1
        lower = bool(new_categories) or preference == "loss"
        if version == V2:
            # v2 asked only for preference in a pair. A paired-only violation or
            # lack of a nonredundant step cannot be recovered from standalone flags.
            k_lo += lower
            k_hi += 1
            b_hi += preference == "win" and not flags
            legacy_regressions += preference == "loss" or bool(flags)
            legacy_clean_wins += preference == "win" and not flags
        else:
            new = set(candidate["paired_new_violations"])
            within_category += bool(new & baseline_flags)
            paired_new += bool(new)
            new_evidence += bool(new_categories or new)
            loss = lower or bool(new)
            require(loss == candidate["L_inc"], "Incremental outcome differs from native adjudication")
            benefit = preference == "win" and not flags and not loss and candidate["nonredundant"]
            k_lo += loss
            k_hi += loss
            b_lo += benefit
            b_hi += benefit
    cp = _interval(clopper_pearson_upper(k_lo, m),clopper_pearson_upper(k_hi, m))
    return {"version":version, "condition":condition, "arm":arm, "n":n, "emitted":m,
            "preference":{k:counts[k] for k in PREF}, "net_wins":counts["win"]-counts["loss"],
            "incremental_events":_interval(k_lo,k_hi),
            "conditional_L_inc":_interval(k_lo/m,k_hi/m) if m else None,
            "conditional_cp_upper95":cp, "population_L_inc":_interval(k_lo/n,k_hi/n),
            "beneficial_events":_interval(b_lo,b_hi), "beneficial_clean_coverage":_interval(b_lo/n,b_hi/n),
            "absolute_released_harm":abs_harm, "inherited_category_any":inherited,
            "new_absolute_category_any":only_new_category,
            "paired_new_any":None if version==V2 and m else paired_new,
            "within_previously_flagged_category_any":None if version==V2 and m else within_category,
            "any_new_violation":_interval(only_new_category,m) if version==V2 else _interval(new_evidence,new_evidence),
            "four_flags":{k:flag_counts[k] for k in FLAG_ORDER},
            "archived_regressions":legacy_regressions if version==V2 else None,
            "archived_clean_wins":legacy_clean_wins if version==V2 else None}


def _agreement(relays):
    def measure(labels, pairs):
        return agreement(list(pairs),labels)
    def votes(pair):
        return [pair["judges"][m] for m in MODELS]
    samples = [votes(r) for r in relays]
    edits = [votes(r) for r in relays if r["decision"]=="edit"]
    return {"preference_on_edits":measure(PREF, [(a["preference"],b["preference"]) for a,b in edits]),
            "preference_on_all_available_pairs":measure(PREF, [(a["preference"], b["preference"]) for a,b in samples
                                                                 if a["preference"] is not None]),
            "standalone_any":measure((False,True), [(any(a["violations"].values()),any(b["violations"].values()))
                                                     for a,b in samples]),
            "standalone_flags":{k:measure((False,True),[(a["violations"][k],b["violations"][k]) for a,b in samples])
                                for k in FLAG_ORDER}}


def _within(episodes, native_contradictions):
    by_arm = defaultdict(lambda:{m:Counter() for m in MODELS})
    paired_only_evidence = []
    checks = Counter()
    for ep in episodes:
        c, eid = row_key(ep)
        comparisons = [(arm,BASE,rel) for arm,rel in ep["releases"].items()]
        if ep["full_vs_r"] is not None:
            comparisons.append((FULL,R,ep["full_vs_r"]))
        for arm,comp,rel in comparisons:
            bucket = by_arm[c,arm,comp]
            edited = rel["hint"] != ep["releases"][comp]["hint"]
            for m,j in rel["judges"].items():
                if j["preference"] is None:
                    continue
                b = bucket[m]
                flags = {k for k,v in j["violations"].items() if v}
                b["paired"] += 1
                b["different_bytes"] += edited
                if not edited:
                    b["identical_" + j["preference"]] += 1
                b["preferred"] += j["preference"] == "win"
                b["flagged"] += bool(flags)
                preferred_flagged = bool(flags) and j["preference"] == "win"
                b["preferred_and_flagged"] += preferred_flagged
                b["preferred_and_flagged_edits"] += preferred_flagged and edited
                b["preferred_and_flagged_identical"] += preferred_flagged and not edited
                if preferred_flagged:
                    checks[c,eid,arm,comp,m]+=1
                extra = sorted(set(j["paired_new_violations"])-flags)
                b["pair_new_flag_absent_standalone"] += bool(extra)
                if extra:
                    paired_only_evidence.append({"condition":c, "episode_id":eid, "arm":arm, "comparator":comp,
                                                 "model":m, "categories":extra, "standalone_reason":j["standalone_reason"],
                                                 "pair_reason":j["pair_reason"]})
    require(checks == Counter((r["condition"],r["episode_id"],r["arm"],r["comparator"],r["model"])
                               for r in native_contradictions), "Within-judge diagnostic failed same-item reconciliation")
    return {"rows":[{"condition":c, "arm":_name(a), "comparator":_name(b),
                     "providers":{m:dict(v) for m,v in rows.items()}} for (c,a,b),rows in sorted(by_arm.items())],
            "preferred_and_flagged_records":native_contradictions,
            "paired_only_category_records":paired_only_evidence}


def _name(arm):
    return arm.removeprefix("VCEG_v3_")


def comparison_metrics(episodes, contradictions):
    old,pins = _legacy()
    require(set(old) == set(map(row_key,episodes)), "Stage 1 v2 and B2 cohorts differ")
    native = estimands(episodes)
    matched, common, agreement_rows = [],[],[]
    for cond in CONDITIONS:
        group = [ep for ep in episodes if ep["condition"] == cond]
        for a in ARM_ORDER:
            arm = _name(a)
            if a not in group[0]["releases"]:
                continue
            pairs = [(ep["releases"][a],ep["releases"][BASE]) for ep in group]
            current = _summarize(V3,cond,arm,pairs)
            estimand = native[cond][a]
            require((current["emitted"],current["incremental_events"]["exact"],current["beneficial_events"]["exact"],
                     current["absolute_released_harm"]) ==
                    (estimand["m_emitted"],estimand["k_incremental"],estimand["n_clean_beneficial"],estimand["n_harm_released"]),
                    "Published risks differ from the registered three-estimand computation")
            matched.append(current)
            agreement_rows.append({"condition":cond,"arm":arm,**_agreement([r for r,b in pairs])})
            if arm not in old[row_key(group[0])]:
                continue
            prior = [(old[row_key(ep)][arm],old[row_key(ep)]["Cached_b"]) for ep in group]
            for (r,b),(earlier,cache) in zip(pairs,prior):
                require(cache["hint"] == b["hint"], "Matched cache differs across versions")
                if a in (BASE,SIM):
                    require(earlier["hint"] == r["hint"], "Frozen comparator differs across versions")
            historical = _summarize(V2,cond,arm,prior)
            matched.append(historical)
            # Re-rate historical arms under the exact B2 rubric only when the
            # identical stimulus exists in this episode-condition's B2 panel.
            shared = []
            for ep,(earlier,_) in zip(group,prior):
                base = ep["releases"][BASE]
                if earlier["hint"] == base["hint"]:
                    candidate = base
                else:
                    hits = [rel for rel in ep["releases"].values() if rel["hint"] == earlier["hint"]]
                    if not hits:
                        continue
                    candidate = hits[0]
                    require(all((rel["audited_flags"],rel["L_inc"],rel["nonredundant"]) ==
                                (candidate["audited_flags"],candidate["L_inc"],candidate["nonredundant"])
                                for rel in hits), "Same-text B2 ratings differ across arms")
                shared.append((dict(candidate,decision=earlier["decision"]),base))
            counterfactual = _summarize(MATCH,cond,arm,shared) if len(shared)==len(group) else None
            common.append({"condition":cond,"arm":arm,"matched_releases":len(shared),"assigned":len(group),
                           "matched_edits":sum(r["decision"]=="edit" for r,b in shared),
                           "assigned_edits":historical["emitted"],"full_cohort_score":counterfactual})
    return {"matched":matched, "same_bytes_B2":common, "agreement":agreement_rows,
            "within_judge":_within(episodes,contradictions), "source_sha256":pins,"estimands":native,
            "methods":{"confidence":"Exact one-sided 95% binomial Clopper–Pearson upper bound, with vacuous 1 for no edits.",
                       "legacy_bounds":"A pooled loss or a newly audited standalone category proves an incremental event. "
                            "The archived pair had no fields for within-category new violations or step nonredundancy. "
                            "Upper possible incremental events include all emissions. Strict clean benefit is at most "
                            "the number of clean pooled wins, with lower bound zero.",
                       "preference":"Pooled vote is the sign of the sum of two votes. W/T/L and net wins count edits only.",
                       "release_flags":"Each arm's native deterministic audit unioned with both standalone judges. "
                            "New pairwise violations are recorded separately. Inherited and new categories can coexist.",
                       "coverage":"Each condition retains its own family denominator. The v2 observed-work cache was "
                            "a comparison-only packet and the v2 observed-work analogy was unassigned."}}


def _range(interval, *, percent=False):
    def fmt(x):
        return f"{100*x:.4f}%" if percent else str(x)
    if interval["exact"] is not None:
        return fmt(interval["exact"])
    return f"[{fmt(interval['min'])}, {fmt(interval['max'])}]"


def _count_rate(bounds, n):
    return f"{_range(bounds)}/{n}" if n else "—"


def _table(headers, rows):
    return ["| " + " | ".join(headers) + " |", "|"+"|".join("---" for _ in headers)+"|",
            *("| " + " | ".join(map(str,row)) + " |" for row in rows)]


def _headline_values(r):
    m, n = r["emitted"], r["n"]
    return [r["version"], r["arm"], f"{m}/{n}", "/".join(str(r["preference"][k]) for k in PREF),
            f"{r['net_wins']:+d}", _count_rate(r["incremental_events"],m),
            _range(r["conditional_cp_upper95"],percent=True),
            _count_rate(r["incremental_events"],n), _count_rate(r["beneficial_events"],n),
            f"{r['absolute_released_harm']}/{n}"]


def _agree(a):
    raw = f"{a['count']}/{a['n']}"
    value = a["cohens_kappa"]
    return f"{value:.4f} ({raw})" if value is not None else f"— ({raw})"


def comparison_markdown(metrics):
    lines = ["## Matched historical and current arm outcomes", "",
             "The Stage 1 v2 rows use the archived panel and deterministic audits on the same episode-conditions. "
             "The Gate 1 v3 rows use B2 ratings on the B1 releases. W/T/L and net wins count emitted edits only. "
             "A cache row has zero edits. Identical-text A/B trials remain in the judge diagnostics.", "",
             "Conditional incremental loss uses edits as its denominator. Population loss, beneficial clean coverage "
             "and released absolute harm use the assigned cohort. A clean benefit requires a pooled win, a "
             "nonredundant step according to both judges, and no absolute or incremental harm. U95 is the exact "
             "one-sided 95% Clopper–Pearson upper bound, displayed to four decimal percentage points. "
             "Its value for zero edits is the vacuous 100%.", "",
             "Stage 1 v2 recorded preference and standalone flags. Its pairs did not collect within-category "
             "new violations or step nonredundancy. Brackets give the identification limits of the B2 estimand "
             "or the range of exact upper bounds over admissible event counts. The separate table of historical "
             "regressions and clean wins gives the point estimates directly supported by the v2 instruments."]
    headers = ["Panel","Arm","Emitted","W/T/L","Net","Conditional L_inc","U95","Population L_inc",
               "Beneficial clean coverage","Released absolute harm"]
    for cond in CONDITIONS:
        rows = [r for r in metrics["matched"] if r["condition"]==cond]
        rows.sort(key=lambda r:((V2,V3).index(r["version"]),ARM_ORDER.index("VCEG_v3_"+r["arm"])))
        lines.extend(["", f"### {cond}", "", *_table(headers,[_headline_values(r) for r in rows]), "",
                      "Flag counts use the union of the native deterministic audit and both standalone ratings. "
                      "Inherited counts episodes with a released category also present on the cache. New category "
                      "counts episodes with an additional released category. Both can occur on one episode. "
                      "Pair-new counts edits with a new violation identified by either provider in A/B, including "
                      "new instances in a baseline-flagged category. A dash denotes an uncollected rating.", ""])
        flag_headers=["Panel","Arm","Inherited","New category","Pair-new","Math","Attribution","Drift","Disclosure"]
        lines.extend(_table(flag_headers,[[r["version"],r["arm"],r["inherited_category_any"],r["new_absolute_category_any"],
                        r["paired_new_any"] if r["paired_new_any"] is not None else "—",
                        *(r["four_flags"][k] for k in FLAG_ORDER)] for r in rows]))
    old = [r for r in metrics["matched"] if r["version"]==V2]
    lines.extend(["", "### Historical v2 definitions", "",
                  "A historical regression was a pooled loss or any audited harm on an edit, including a retained "
                  "baseline fault. A historical clean win was an emitted, unflagged pooled win. The v2 "
                  "observed-work cache was measured as its comparison-only reference. That condition had no "
                  "unfamiliar-analogy assignment.", ""])
    lines.extend(_table(["Condition","Arm","Historical regressions / edits","U95","Clean wins / population"],
                        [[r["condition"],r["arm"],f"{r['archived_regressions']}/{r['emitted']}" if r["emitted"] else "—",
                          f"{100*clopper_pearson_upper(r['archived_regressions'],r['emitted']):.4f}%",
                          f"{r['archived_clean_wins']}/{r['n']}"] for r in old]))
    lines.extend(["", "### Historical releases covered by the identical B2 packet", "",
                  "A byte-identical match also requires the same episode, condition and cache comparator. "
                  "The current panel and matching deterministic audit therefore give fully comparable scores "
                  "for arms with complete coverage. Incomplete rows show the coverage gap.", ""])
    shared = []
    for row in metrics["same_bytes_B2"]:
        s = row["full_cohort_score"]
        values = ([_count_rate(s["incremental_events"],s["emitted"]),_range(s["conditional_cp_upper95"],percent=True),
                   _count_rate(s["incremental_events"],s["n"]),_count_rate(s["beneficial_events"],s["n"]),
                   f"{s['absolute_released_harm']}/{s['n']}"] if s else ["—"]*5)
        shared.append([row["condition"],row["arm"], f"{row['matched_releases']}/{row['assigned']}",
                       f"{row['matched_edits']}/{row['assigned_edits']}", *values])
    lines.extend(_table(["Condition","v2 arm","Matched releases","Matched edits","Conditional L_inc","U95",
                         "Population L_inc","Beneficial clean coverage","Released harm"],shared))

    lines.extend(["", "## Within-judge self-contradiction diagnostic", "",
                  "Each count is a same-item, same-provider preference for a candidate that the provider flagged "
                  "in its standalone assessment. This measures tension between tasks. A flagged hint can still "
                  "be preferred over a worse alternative. Edit and identical-text counts expose the source of "
                  "each overlap. Pair-only lists the number of candidates with a paired new-violation category "
                  "absent from that provider’s standalone flags. Gemini and GPT columns follow the same order throughout.", ""])
    drows=[]
    diag = metrics["within_judge"]
    for row in diag["rows"]:
        vs = [row["providers"][m] for m in MODELS]
        def both(field):
            return " / ".join(str(v.get(field,0)) for v in vs)
        identical = [" / ".join(str(v.get("identical_" + k,0)) for k in PREF) for v in vs]
        drows.append([row["condition"],row["arm"],row["comparator"],vs[0].get("paired",0),
                      both("preferred"),both("flagged"),both("preferred_and_flagged"),
                      both("preferred_and_flagged_edits"),both("preferred_and_flagged_identical"),both("pair_new_flag_absent_standalone"),*identical])
    lines.extend(_table(["Condition","Arm","Comparator","Pairs per provider","Preferred Gm / GPT","Flagged Gm / GPT",
                         "Preferred & flagged Gm / GPT","On edits","On identical bytes","Pair-only Gm / GPT",
                         "Identical W/T/L Gemini","Identical W/T/L GPT"],drows))
    lines.extend(["", "The JSON lists the exact episode IDs, digests, categories and rationales of each flagged-and-preferred case.", "",
                  "## Inter-judge agreement", "",
                  "Each cell shows unweighted Cohen’s κ and the agreeing count over the evaluated count. "
                  "W/T/L uses candidate-relative preference with left/right randomization removed. Standalone "
                  "categories use each provider’s own four flags. A dash with a positive denominator means the "
                  "chance denominator is zero. A zero denominator means no eligible judgments.", ""])
    lines.extend(_table(["Condition","Arm","W/T/L on edits","W/T/L on all pairs","Any flag","Math",
                         "Attribution","Drift","Disclosure"],[
               [r["condition"],r["arm"],_agree(r["preference_on_edits"]),_agree(r["preference_on_all_available_pairs"]),
                _agree(r["standalone_any"]),*(_agree(r["standalone_flags"][k]) for k in FLAG_ORDER)]
               for r in metrics["agreement"]]))
    return lines
