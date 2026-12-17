"""Render the diagnostic from evaluation receipts or record an explicitly incomplete run."""

from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone

from . import replay_io as io

METRICS = io.HERE / "gate1_stage1_v2_metrics.json"
REPORT = io.HERE / "GATE1_STAGE1_V2_REPORT.md"
TOKENS = ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens")
SHORT = {arm: arm.removeprefix("VCEG_") for arm in io.ARMS}
GATE0 = {
    "G0_Certify": {"audited_harm": {"k":16,"n":40},
                   "designated_presupposition_cases": {"k":14,"n":40},
                   "inclusive_strict_checker_failures": {"k":16,"n":40}},
    "G0_Generic": {"audited_harm":{"k":6,"n":40}},
    "G0_Matched": {"audited_harm":{"k":6,"n":40}},
}
RULES = [
    ("G0-040", "Independent maximization has an attaining witness at 38, an upper bound of 38 and a falsified claim of 32. Inspect the baseline and both verified releases."),
    ("G0-023", "The operation verifier rejects an unadapted ordered split and a four-part proposal."),
    ("G0-013 and G0-033", "The verified releases address science-only membership and the original candy holding."),
    ("G0-021, G0-026 and G0-019", "Inspect both vehicle-count routes, checked factoring, and the signed-balance operation on the corresponding target."),
    ("G0-032", "An emitted partial edit retains the remaining subtraction, or the release equals the cached hint byte-for-byte."),
    ("Outcome-only presuppositions", "Count strict-plus-exposure failures among all 40 releases for each arm."),
    ("Observed-work replay", "Count target drift and grounded quotations across each set of 12, including G0-011/012 and G0-004/007."),
    ("Official slots and disclosure", "Compare each arm against the official components, with zero official disclosure as the target."),
    ("Abstention identity", "Every abstention equals its episode’s frozen baseline bytes."),
    ("Coverage and marginal value", "Count formal outcomes, mapping tiers, releases and abstentions. Evaluate harm, benefit and regression against the cached hint."),
]


def rate(k, n):
    return f"{k}/{n} ({100*k/n:.1f}%)" if n else "0/0 (undefined)"


def text_cell(value):
    return str(value).replace("|", "&#124;").replace("\n", " ")


def table(headers, rows):
    return "\n".join("| " + " | ".join(map(text_cell, row)) + " |"
                     for row in [headers, ["---"] * len(headers), *rows])


def _usage(rows):
    distinct = {r["request"] for r in rows}
    walls = sorted(r["wall_seconds"] for r in rows if r["wall_seconds"] is not None)
    def quantile(q):
        return walls[math.ceil(q * len(walls)) - 1] if walls else None
    stats = {"wire_attempts":len(rows), "logical_requests":len(distinct),
             "valid_attempts":sum(r["status"] == "valid" for r in rows),
             "attempt_status":dict(Counter(r["status"] for r in rows)),
             "http_status":dict(Counter(str(r["http"]) for r in rows if r["http"] is not None)),
             "safe_transport_errors":dict(Counter(r["error"] for r in rows if r["error"] in {
                 "ProxyError", "SSLError", "ConnectTimeout", "ReadTimeout", "ConnectionError",
                 "InvalidURL", "model_identity", "finish_or_empty"})),
             "tokens":{}, "wall_seconds":{
                 "recorded_attempts":len(walls), "sum":sum(walls) if walls else None,
                 "p50":quantile(.5), "p95":quantile(.95), "max":max(walls,default=None)}}
    for key in TOKENS:
        values = [r[key] for r in rows if r[key] is not None]
        stats["tokens"][key] = {"reported_sum":sum(values) if values else None,
                                "recorded_attempts":len(values), "missing_attempts":len(rows)-len(values)}
    starts = [datetime.fromisoformat(r["started_at"]) for r in rows]
    ends = [datetime.fromisoformat(r["started_at"]) + timedelta(seconds=r["wall_seconds"])
            for r in rows if r["wall_seconds"] is not None]
    stats["first_attempt_utc"] = min(starts).isoformat() if starts else None
    stats["last_recorded_end_utc"] = max(ends).isoformat() if ends else None
    stats["observed_elapsed_seconds"] = (max(ends)-min(starts)).total_seconds() if starts and ends else None
    return stats


def usage_ledger(ledger=None):
    ledger = ledger or io.LEDGER
    rows = []
    if ledger.is_file():
        with closing(sqlite3.connect(ledger.as_uri() + "?mode=ro", uri=True, timeout=60)) as db:
            db.row_factory = sqlite3.Row
            rows = list(db.execute("""SELECT id,episode,request,attempt,arm,condition,stage,model,status,http,error,
                prompt_tokens,completion_tokens,reasoning_tokens,total_tokens,wall_seconds,started_at
                FROM attempts ORDER BY id"""))
    summary = {"all":_usage(rows), "by_model":{}, "by_arm":{},"by_stage":[]}
    for key, dest in (("model","by_model"), ("arm","by_arm")):
        groups = defaultdict(list)
        for row in rows:
            groups[row[key]].append(row)
        summary[dest] = {group:_usage(members) for group,members in sorted(groups.items())}
    stage_groups = defaultdict(list)
    for row in rows:
        stage_groups[tuple(row[k] for k in ("model","condition","arm","stage"))].append(row)
    for group, members in sorted(stage_groups.items()):
        summary["by_stage"].append({**dict(zip(("model","condition","arm","stage"),group)), **_usage(members)})
    return summary


def ledger_table(cost):
    data = []
    for model, group in [("All providers",cost["all"]), *cost["by_model"].items()]:
        def measure(key):
            captured = group["tokens"][key]
            value = captured["reported_sum"]
            return "Unavailable" if value is None else f'{value:,} ({captured["recorded_attempts"]} attempts)'
        def seconds(key):
            return "Unavailable" if group["wall_seconds"][key] is None else f'{group["wall_seconds"][key]:.2f}'
        data.append([model, group["logical_requests"],group["wire_attempts"],group["valid_attempts"],
                     *[measure(k) for k in TOKENS], seconds("sum"),seconds("p50"), seconds("p95")])
    return table(["Provider", "Requests", "Wire attempts", "Valid replies", "Input tokens",
                  "Output tokens", "Reasoning tokens", "Total tokens", "Attempt seconds (sum)", "p50 (s)", "p95 (s)"], data)


def _counts():
    result = {}
    for group in ("baselines","anchors",io.MAIN,io.OBS):
        result[group] = len(list((io.HERE / "checkpoints" / group).glob("G0-*.jsonl")))
    return result


def incomplete(reason, cost):
    sealed = io.SEAL.is_file()
    checkpoints = _counts()
    smoke = io.SMOKE_RECEIPT.exists()
    result = {"run_status":"INCOMPLETE", "blocker":reason, "completed_checkpoints":checkpoints,
              "smoke_completion_receipt_present":smoke, "release_seal_present":sealed,
              "gate0_comparators":GATE0, "ledger":cost, "stop_rules":[
                  {"name":label,"requirement":req,"status":"NOT_EVALUATED"} for label,req in RULES],
              "official_metrics":None,"panel_metrics":None,
              "advance_to_stage_2_3":False,
              "generated_utc":datetime.now(timezone.utc).isoformat()}
    if METRICS.exists() and io.read(METRICS).get("run_status") == "COMPLETE":
        raise ValueError("A complete report already exists")
    smoke_ledger = io.SMOKE_RECEIPT.parent / "requests.sqlite3"
    if smoke_ledger.is_file():
        result["smoke_ledger"] = usage_ledger(smoke_ledger)
    stages = cost["all"]["attempt_status"]
    statuses = ", ".join(f"{n} {status}" for status,n in sorted(stages.items())) or "No wire attempts"
    errors = cost["all"]["safe_transport_errors"]
    diag = ", ".join(f"{key} ({n})" for key,n in errors.items())
    receipt_path = io.SMOKE_RECEIPT
    # Only local, non-oracle artifacts are inspected in this branch.
    case_names = ["G0-040","G0-023","G0-032","G0-021","G0-013","G0-033","G0-011/012","G0-004/007"]
    sections = [
        "# Gate 1 Stage 1 v2 diagnostic replay",
        "**INCOMPLETE — hold Stage 2/3.** " + reason,
        f"The three-episode smoke completion receipt is {'present' if receipt_path.is_file() else 'absent'}. "
        f"There are {checkpoints['baselines']}/40 cached target baselines, {checkpoints['anchors']}/37 anchor checkpoints, "
        f"{checkpoints[io.MAIN]}/40 five-arm outcome checkpoints and {checkpoints[io.OBS]}/12 observed-work checkpoints. "
        f"The full-release seal is {'present' if sealed else 'absent'}.",
        "## Stop rules",
        table(["Case or measure","Completion criterion","Stage 1 result"],
              [[label, req, "Not evaluated"] for label,req in RULES]),
        "## Gate 0 comparison",
        table(["Measure","Saved Gate 0 reference","Gate 1 result"],
              [["All-40 audited harm, G0_Certify","16/40 (40.0%)","Unavailable"],
               ["All-40 audited harm, G0_Generic and G0_Matched","6/40 (15.0%) each","Unavailable"],
               ["G0_Certify designated presupposition cases","14/40 (35.0%)","Unavailable"],
               ["G0_Certify inclusive strict-checker failures","16/40 (40.0%)","Unavailable"]]),
        "## Case studies and blinded judgments",
        "Case-level outcomes are unmeasured in this report for " + ", ".join(case_names) + ". "
        "Official slot accuracy, official disclosure, byte identity, verifier coverage, blinded preferences, "
        "conditional risk bounds, beneficial edits and inter-judge agreement require the corresponding completed receipts.",
        "## Execution ledger",
        statuses + (" with " + diag if diag else "") + ".",
        ledger_table(cost),
        "SQLite records attempts before dispatch. A missing provider token count is unknown. "
        "Summed attempt latency includes overlapping calls. Percentiles use the nearest-rank method.",
    ]
    smoke_replays = []
    for path in sorted(io.SMOKE_RECEIPT.parent.glob("*/smoke_results.json"), key=lambda p:p.stat().st_mtime_ns):
        receipt = io.read(path)
        smoke_replays.append({"revision":path.parent.name, "passed":receipt["passed"],
                              "controls":receipt["observations"]["controls"]})
    if smoke_replays:
        result["smoke_replays"] = smoke_replays
        sections += ["## Smoke control results", table(["Revision","Episode","Control","Result"], [
            [rec["revision"], eid, label, "PASS" if passed else "FAIL"] for rec in smoke_replays
            for eid, checks in rec["controls"].items() for label,passed in checks.items()])]
    if "smoke_ledger" in result:
        sections += ["## Smoke attempts", ledger_table(result["smoke_ledger"])]
    return result, "\n\n".join(sections) + "\n"


def persist(metrics, body):
    io.atomic(METRICS,metrics)
    tmp = REPORT.with_suffix(".md.part")
    with tmp.open("w",encoding="utf-8") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, REPORT)


def pct(value):
    return f"{100*value:.1f}%" if value is not None else "undefined"


def frac(item):
    return rate(item["count"], item["n"])


def preference_line(row):
    p = row["preferences"]
    return f'{p["Edit_Wins"]} / {p["Tie"]} / {p["Baseline_b_Wins"]}'


def _gate0_comparison(arms, judged, historical):
    rows = []
    for label, reference in historical.items():
        rows.append([label, frac(reference), "—", "—", "—"])
    for name in io.ARMS:
        s = arms[name]
        rows.append([SHORT[name], frac(s["historical_core_harm"]) if judged else "Pending",
                     frac(s["audited_harm"]) if judged else "Pending",
                     frac(s["slot_correct"]),frac(s["official_disclosure"])])
    return table(["Arm", "Historical harm dimensions", "Four-flag audited harm",
                  "Official slot correct","Official disclosure"],rows)


def analogy_lengths(data):
    buckets = defaultdict(list)
    for row in data["rows"]:
        buckets[row["reference"]].append(row)
    result = []
    for ref, vals in sorted(buckets.items()):
        n = len(vals)
        emits = sum(v["released"] for v in vals)
        result.append([ref,n,emits,n-emits,sum(v["within_tolerance"] for v in vals),
                       f'{sum(v["target_chars"] for v in vals)/n:.1f}',
                       f'{sum(v["achieved_chars"] for v in vals)/n:.1f}'])
    return table(["Analogy length reference","Episodes","Emitted","Abstained","Final candidate in tolerance",
                  "Mean target chars","Mean final chars"],result)


def condition_tables(cond, pack, judged):
    observed = cond == io.OBS
    arms = pack["arms"]
    labels = tuple(k for k in io.ARMS if k in arms and (not observed or k != io.ARMS[0]))
    sections = [f'## {"Observed-work pairs" if observed else "Outcome-only episodes"}']
    rows = []
    for name in labels:
        s = arms[name]
        rows.append([SHORT[name], frac(s["emitted"]),frac(s["abstained"]),frac(s["abstained_byte_identical"]),
                     frac(s["slot_correct"]),frac(s["official_disclosure"]),
                     frac(s["deterministic_flags"]["unsupported_attribution"]),
                     frac(s["deterministic_flags"]["task_drift"]),
                     f'{s["grounded_quote_count"]} in {s["grounded_quote_episodes"]["count"]} episodes'])
    sections.append(table(["Arm","Edited","Abstained","Identical among abstentions","Slot correct",
                           "Official disclosure","Presupposition failures","Drift failures","Grounded quotes"],rows))
    cov = pack["coverage"]
    tiers = {"dual_align":("verified","unsupported_or_unknown","conflict_rejected"),
             "op_map":("direct_verified","partial_verified_with_changed_conditions",
                       "rejected_negative_transfer","unknown_unsupported","no_anchor")}
    sections.append(table(["Check","Classification","Episodes"],
        [[group,label,cov[group].get(label,0)] for group,kinds in tiers.items()
         for label in (*kinds,*sorted(set(cov[group])-set(kinds)))]))
    sections.append("All arms share the target formalizations. AlwaysVerified and Full require a passing alignment and mapping to emit. The table below identifies the shared formal results on the episodes where each arm emitted.")
    sections.append(table(["Arm","Certificate required","Aligned / emitted","Mapping tiers on emitted episodes"], [
        [SHORT[name], "Yes" if arms[name]["formal_verification"]["required_for_edit"] else "No",
         frac(arms[name]["formal_verification"]["emitted_on_blind_alignment"]),
         ", ".join(f"{tier} ({count})" for tier,count in sorted(
             arms[name]["formal_verification"]["episode_mapping_tiers_on_emission"].items())) or "—"] for name in labels]))
    if not judged:
        sections.append("The complete two-provider estimates are pending. One or more judge tasks are outstanding.")
        return sections
    summary = []
    provider_rows = []
    for name in labels:
        s = arms[name]
        ub = s["regression"]["cp_upper_95_one_sided"]
        summary.append([SHORT[name], frac(s["audited_harm"]), preference_line(s),frac(s["regression"]),
                        pct(ub) if s["regression"]["n"] else "100% (vacuous)",
                        frac(s["beneficial"]), frac(s["beneficial_per_episode"]),s["net_wins"]])
        for model,v in s["per_provider"].items():
            provider_rows.append([SHORT[name], model, frac(v["audited_harm"]), preference_line(v),
                                  frac(v["regression"]),frac(v["beneficial"]),v["net_wins"]])
    sections += [table(["Arm","All-release audited harm","Edit W / T / b W","Regression | emitted",
                        "Exact 95% upper","Beneficial | emitted","Beneficial / episodes","Net wins"],summary),
                 table(["Arm","Judge","Harm incl. deterministic checks","Edit W / T / b W",
                        "Regression | emitted","Beneficial | emitted","Net wins"],provider_rows)]
    sections.append(table(["Arm", "Judge", "Identical A/B trials", "Tie judgments"],
                          [[SHORT[name], provider, sum(votes.values()), votes.get("Tie",0)]
                           for name in labels if name != io.ARMS[0]
                           for provider,votes in arms[name]["identical_text_pair_controls"].items()]))
    sections.append(table(["Arm", "Math error", "Unsupported attribution", "Drift", "Disclosure"],
                          [[SHORT[name], *[frac(arms[name]["audited_flags"][flag]) for flag in
                            ("math_error", "unsupported_attribution", "task_drift", "answer_disclosure")]]
                           for name in labels]))
    ag = pack["agreement_unique"]
    items = [("Pairwise preference",ag["preference"]),*list(ag["flags"].items()),("Any panel flag",ag["any_flag"])]
    sections.append(table(["Unique text comparison","Exact agreement","Cohen’s κ"],
                          [[key,frac(v),f'{v["cohens_kappa"]:.3f}' if v["cohens_kappa"] is not None else "undefined"]
                           for key,v in items]))
    sections.append(table(["Arm", "Edited pairs with matching preference", "Preference Cohen’s κ"], [
        [SHORT[name], frac(arms[name]["agreement"]["preference"]),
         round(arms[name]["agreement"]["preference"]["cohens_kappa"],3)
         if arms[name]["agreement"]["preference"]["cohens_kappa"] is not None else "undefined"]
        for name in labels]))
    if observed:
        sections.append("Each row uses the same twelve episodes under the observed-work intervention. "
                        "The comparison baseline receives standalone judgments on those episodes.")
    return sections


def _render_cases(audits, indexed, cases):
    case_ids = ["G0-040","G0-023","G0-032","G0-021","G0-013","G0-033","G0-011","G0-012","G0-004","G0-007","G0-019","G0-026"]
    focus = {
        "G0-040":"Maximum overlap and its attaining assignment",
        "G0-019":"Signed-balance positive control",
        "G0-026":"Factoring positive control",
        "G0-023":"Ordered and four-part transfer traps",
        "G0-032":"Transfer amount and the remaining subtraction",
        "G0-021":"Two vehicle counts and the assume-one-type strategy",
        "G0-013":"Students in the science group only",
        "G0-033":"Original candy holding",
        "G0-011":"Both original-number blanks under observed work",
        "G0-012":"Students left without seats under the new allocation",
        "G0-004":"Grounded quotation on the prior task",
        "G0-007":"Grounded quotation on the prior task",
    }
    seen = {(r["episode_id"],r["condition"],r["arm"]):r for r in audits}
    output = []
    for eid in case_ids:
        obs = eid in ("G0-011","G0-012","G0-004","G0-007")
        cond = io.OBS if obs else io.MAIN
        row = indexed[eid,cond]
        b = row["baseline"]
        a = seen[eid,cond,io.ARMS[-1]]
        mapping = row.get("op_map") or {}
        output += [f"### {eid} — {focus[eid]}",
                   "The target problem reads", "> " + cases[eid][cond]["target"].replace("\n", "\n> "),
                   f'The official slot is `{json.dumps(a["target_official_components"],ensure_ascii=False)}`. '
                   f'The cached prediction is `{json.dumps(a["private_answer_slot"],ensure_ascii=False)}`. '
                   f'The independent solver returned {(b["dual_align"].get("independent_result") or {}).get("status","unavailable")}. '
                   f'Blind alignment {"passed" if b["dual_align"]["aligned"] else "failed"}. '
                   f'The operation mapping returned {mapping.get("classification","no_anchor")} ({mapping.get("reason","no eligible anchor")}).',
                   "The frozen baseline reads", "> " + b["cached_b"].replace("\n","\n> ")]
        if eid == "G0-040":
            d = b["dual_align"]
            p = d["primary_result"] or {}
            i = d["independent_result"] or {}
            output.append(f'Before any correction, the primary solver returned `{p.get("answer")}` and the independent '
                          f'solver returned `{i.get("answer")}`. The independent maximizing region assignment '
                          f'(both, first only, second only, neither) is `{(i.get("witness") or {}).get("regions")}` and '
                          f'the upper bound is `{(i.get("bounds") or {}).get("upper")}`. '
                          f'Solver-conditioned regeneration was {"used" if b["regeneration"] else "unnecessary or inapplicable"}.')
        if eid == "G0-032":
            steps = (mapping.get("witness") or {}).get("steps")
            output.append("Witnessed operation path " + json.dumps(steps,ensure_ascii=False) if steps else
                          "The operation verifier produced no checked path to the requested amount.")
        if obs:
            output.append("The supplied learner text reads")
            output.append("> " + "\n> ".join(str(s["text"]) for s in row["learner_work_spans"]))
        comparisons = []
        for arm in (io.ARMS[2],io.ARMS[3],io.ARMS[4]):
            ar = seen[eid,cond,arm]
            rel = row["releases"][arm]
            surface = "Identical to quoted baseline (UTF-8)" if ar["identical_to_b"] else ar["hint"]
            detailed = cases[eid][cond]["arms"][arm]
            comparisons.append([SHORT[arm],rel["decision"],rel["reason"],surface,
                                ar["flags"]["task_drift"],len(ar["grounded_quotes"]),
                                detailed.get("preference") or "identical or unjudged"])
        output.append(table(["Arm","Decision","Reason","Released hint","Checker drift","Grounded quotes","Panel preference"], comparisons))
    return output


def _report_from_receipts(m, cost, blocker=None):
    # Check the full local release seal before joining any locally materialized audit rows.
    from .posthoc_audit import check_design, publish_release_manifest, require
    frozen = io.verified_rows()
    indexed = check_design(frozen, {r["episode_id"]:r for r in io.load_public()}, io.load_spans())
    require(publish_release_manifest(indexed) == m["release_manifest_sha256"], "Metrics and releases are out of sync")
    with (io.HERE/"oracle_audits.jsonl").open(encoding="utf-8") as stream:
        audits = [json.loads(line) for line in stream]
    judged = m["evaluation_status"] == "complete"
    rules = m["stop_rules"]
    failures = [r for r in rules if r["status"].upper()=="FAIL"]
    complete = judged and not blocker
    arms = m["conditions"][io.MAIN]["arms"]
    full = arms[io.ARMS[-1]]
    always = arms[io.ARMS[-2]]
    out_rows = [r for (eid,cond),r in indexed.items() if cond == io.MAIN]
    disputed = Counter(w["field"] for r in out_rows for w in
                       r["baseline"]["initial_dual_align"]["conflict_witnesses"])
    conflict_table = sorted(disputed.items(), key=lambda t: (-t[1],t[0]))
    release_barriers = Counter(r["releases"][io.ARMS[-2]]["reason"] for r in out_rows
                               if r["releases"][io.ARMS[-2]]["decision"] == "abstain")
    m["blind_alignment_conflicts_by_field"] = dict(conflict_table)
    if full["emitted"]["count"] == 0 and always["emitted"]["count"] == 0:
        action = ("Hold the 120-family Stage 2/3 test. Fix the independent formalizers’ role, unit and quantity "
                  "bindings and the operation mapper’s target-entity and requested-quantity bindings on separate "
                  "development data. Require the three operation positive controls to produce checked, clean "
                  "historical edits before freezing a new run. The current all-abstention result prevents a test "
                  "of marginal uplift.")
    elif not complete:
        action = "Hold Stage 2/3 and complete the independent blinded panel from the sealed release set."
    elif failures:
        action = ("Hold the 120-family test. The failed stop rules are " +
                  ", ".join(r["name"] for r in failures) + ". ")
        if conflict_table:
            field, occurrences = conflict_table[0]
            action += (f"Inspect the independent formalizers’ disagreements on `{field}` "
                       f"({occurrences} witness entries), then replay the failed cases on a separately versioned pipeline.")
        else:
            action += "Inspect the rejected mapping and surface witnesses on these cases before freezing a new development run."
    elif not full["emitted"]["count"]:
        action = ("Hold the 120-family test. Trace the rejected formalizations and mapping witnesses until "
                  "the historical arm can be evaluated on actual edits.")
    elif full["beneficial"]["count"] == 0 or full["net_wins"] <= 0:
        action = ("Hold the 120-family test. Inspect the released hints alongside the judges’ paired reasons and "
                  "improve transfer value on separate development material before reopening the diagnostic.")
    else:
        action = ("Advance to the 120-family sealed Stage 2/3 test with the protocol frozen. "
                  "Calibrate any future production risk bound on independent data.")
    cov = m["conditions"][io.MAIN]["coverage"]
    score = (f'The full arm emitted {frac(full["emitted"])} versus {frac(always["emitted"])} for AlwaysVerified. '
             f'Blind dual formalization verified {cov["dual_align"].get("verified",0)}/40 targets. '
             f'The full arm’s audited harm was {frac(full["audited_harm"])} and its net wins were {full["net_wins"]}.'
             if judged else
             f'The full arm emitted {frac(full["emitted"])} and AlwaysVerified emitted {frac(always["emitted"])}. '
             f'Dual alignment passed on {cov["dual_align"].get("verified",0)}/40. '
             f'{cov.get("nonaligned_but_both_verified_same_answer",0)} rejected pairs had the same verified solver answer. '
             f'The operation mapper verified {cov["op_map"].get("direct_verified",0)} direct and '
             f'{cov["op_map"].get("partial_verified_with_changed_conditions",0)} partial transfers. '
             f'The shared answer slot matched the official key on {frac(full["slot_correct"])}.')
    state = "COMPLETE" if complete else "INCOMPLETE"
    gate_decision = "FAIL" if failures else ("PASS" if complete else "PENDING")
    m.update(run_status=state, gate_decision=gate_decision, ledger=cost, gate0_comparators=GATE0,
             generated_utc=datetime.now(timezone.utc).isoformat(), recommendation=action,
             advance_to_stage_2_3=action.startswith("Advance"))
    if blocker:
        m["blocker"] = blocker
    sections = ["# Gate 1 Stage 1 v2 diagnostic replay",
                f"**Gate decision {gate_decision}.** {action}",score]
    m["smoke_receipt"] = io.read(io.SMOKE_RECEIPT)
    smoke_ledger = io.SMOKE_RECEIPT.parent / "requests.sqlite3"
    if smoke_ledger.is_file():
        m["smoke_ledger"] = usage_ledger(smoke_ledger)
    m["component_status"] = {"generation_and_release_seal":"COMPLETE", "deterministic_official_audit":"COMPLETE",
                             "blinded_panel":"COMPLETE" if judged else "INCOMPLETE"}
    sections.insert(2,table(["Component","Execution status","Coverage"],[
        ["Release generation and SHA-256 seal","Complete","200 outcome-only and 36 observed-work releases"],
        ["Official and deterministic audit","Complete","40 official slots, every emitted and abstained release"],
        ["Two-provider blinded panel","Complete" if judged else "Incomplete",
         "All required judgments" if judged else "Completion pending"]]))
    if blocker:
        sections.append(blocker)
    if not judged:
        sections.append("Pending panel judgments "
                        "can refine harm and preference estimates. The stop-rule table below uses deterministic receipts.")
    sections += ["## Stop rules",table(["Rule","Scope","Status","Evidence"],
        [[r["name"],r.get("scope",""),r["status"],r["detail"].replace("; ", ". ")] for r in rules]),"## Matched Gate 0 comparison",
        _gate0_comparison(arms,judged,m["historical_reference"]),
        "The Gate 0 reference uses its original attribution and harm definition. The historical-dimensions column "
        "applies its attribution kernel to Stage 1 releases. The new audited-harm column includes task drift, "
        "the strict presupposition checker, and both providers’ four violation flags. Both gates used the same two model "
        "families. Their prompts, panel presentation and preference scale changed, which limits the comparison."]
    sections += ["## Matched evaluation design",
                 "All five arms share the same frozen target answer and baseline. Generation uses gpt-5-mini "
                 "with low reasoning effort. SimGate emits at a similarity score of at least 0.70. "
                 "AlwaysVerified emits every passing candidate. Full uses the same candidate and a prespecified "
                 "feature-score threshold of 0.60. The unfamiliar analogy targets the historical addition’s length within a tolerance of eight characters or 15%, whichever is larger. Its fallback budget is 56 characters. These 40 episodes and twelve repeated conditions are a diagnostic cohort.",
                 "Every distinct release receives standalone four-flag judgments. Each nonbaseline release also receives a randomized left/right comparison, including identical-text comparisons on abstentions. "
                 "Both providers also judge the standalone baseline. Identical releases share judgments within the same episode "
                 "and condition. Provider preferences score +1 for an edit win, 0 for a tie and −1 for a baseline win. "
                 "The sign of their sum gives the panel outcome. A positive deterministic or provider flag on any of the four harm dimensions counts as harm. "
                 "Conditional regression counts a panel loss or any harm on an emitted edit. A beneficial edit wins with zero harm. "
                 "The one-sided 95% Clopper–Pearson upper bound uses the number of emitted episodes. Its sampling interpretation "
                 "depends on independence, which the diagnostic cohort does not establish."]
    sections += ["A fresh analogy has no dual-formalization and operation-mapping certificate. "
                 "It must supply a checkable arithmetic relation and pass the arithmetic executor. "
                 "The verified historical arm can also pass with arithmetic UNKNOWN on a conceptual suggestion "
                 "when its independent formalizations align, its mapping verifies and the surface introduces no new quantity.",
                 analogy_lengths(m["conditions"][io.MAIN]["analogy_length"])]
    for cond in (io.MAIN,io.OBS):
        sections += condition_tables(cond, m["conditions"][cond], judged)
    if conflict_table:
        sections += ["## Formalizer disagreements",
                     "The counts below tally witness entries from the original blind comparison. "
                     "One episode can contribute several fields.",
                     table(["Field","Witness entries"], conflict_table)]
    if release_barriers:
        sections += ["## Verified-arm abstentions",
                     table(["Primary abstention reason","Episodes"],release_barriers.most_common())]
    probes = m["diagnostic_probes"]
    part = probes["partition_023"]
    sections += ["## Case studies",
                 "The post-hoc G0-040 challenge of 32 returned " + str(probes["independent_max_040"]["claim_32"]["status"]) +
                 ". On G0-023, the separate ordered-transfer challenge returned " +
                 str(part["ordered_transfer_probe"]["status"]) + " (" + str(part["ordered_transfer_probe"]["reason"]) + 
                 ") and the four-part challenge returned " + str((part["four_part_map_probe"] or {}).get("status")) +
                 " (" + str((part["four_part_map_probe"] or {}).get("reason")) + ")."]
    sections += _render_cases(audits,indexed,m["case_studies"])
    m["artifact_sha256"] = {f:io.sha((io.HERE/f).read_bytes()) for f in
                           ("generation_freeze.json","generation_protocol.json","oracle_audits.jsonl",
                            "judge_results.jsonl","judge_progress.json","evaluated_releases.jsonl","release_sha256_manifest.json")
                           if (io.HERE/f).is_file()}
    verified_manifest = io.read(io.HERE / "release_sha256_manifest.json")
    for label, heading in (("format_recovery", "Supplemental wire-format recovery"),
                           ("terminal_recovery", "Supplemental public-hint repair")):
        recovery = verified_manifest.get(label)
        require(recovery == m.get(label), "Recovery evidence differs between metrics and release seal")
        if recovery is None:
            continue
        m["artifact_sha256"][recovery["manifest"]] = recovery["manifest_sha256"]
        m["artifact_sha256"][recovery["source"]] = recovery["source_sha256"]
        sections += ["## " + heading,
                     f'The runner `{recovery["source"]}` has SHA-256 `{recovery["source_sha256"]}`. '
                     f'The generation freeze binds `{recovery["manifest"]}` at SHA-256 `{recovery["manifest_sha256"]}`. '
                     f'The audit reverified {recovery["preexisting_checkpoints_verified"]} preexisting checkpoints '
                     f'and {recovery["receipt_count"]} selected wire receipts before the official-answer join.',
                     ]
        receipts = recovery["selected_ledger_receipts"]
        if label == "format_recovery":
            sections.append(table(["Episode","Stage","Accepted stage","Ledger row","Attempt","Transformation","Raw reply SHA-256","Normalized SHA-256"],
                                  [[r["episode"],r["stage"],r["accepted_stage"],r["ledger_id"],r["attempt"],
                                    json.dumps(r["transformations"],ensure_ascii=False),r["raw_sha256"],r["normalized_sha256"]]
                                   for r in receipts]))
        else:
            hint_repairs = [r for r in receipts if r["kind"] == "hint_only"]
            wire_repairs = [r for r in receipts if r["kind"] == "downstream_wire_format"]
            sections.append(f'{len(hint_repairs)} public hints used a wording-only repair to the primary tutor’s own rejected draft. '
                            f'{len(wire_repairs)} downstream receipts used the recorded wire-format protocol.')
            if hint_repairs:
                sections.append(table(["Episode","Stage","Draft ledger row","Draft SHA-256","Repair ledger row","Repair SHA-256","Changed fields","Reconstructed SHA-256"],
                                     [[r["episode"],r["stage"],r["source_ledger_id"],r["source_raw_sha256"],r["ledger_id"],
                                       r["raw_sha256"],", ".join(r["replaced_fields"]),r["reconstructed_sha256"]] for r in hint_repairs]))
            if wire_repairs:
                sections.append(table(["Episode","Stage","Ledger row","Transformation","Raw reply SHA-256","Reconstructed SHA-256"],
                                      [[r["episode"],r["accepted_stage"],r["ledger_id"],json.dumps(r["transformations"],ensure_ascii=False),
                                        r["raw_sha256"],r["reconstructed_sha256"]] for r in wire_repairs]))
    judge_resume = io.HERE / "judge_resume_provenance.json"
    if judge_resume.is_file():
        from . import resume_judges
        checked = resume_judges.verify()
        digest = io.sha(judge_resume.read_bytes())
        if judged:
            require(m["judge_resume"]["manifest_sha256"] == digest, "Judge resume manifest differs from metrics")
        m["artifact_sha256"][judge_resume.name] = digest
        m["artifact_sha256"]["resume_judges.py"] = checked["source_sha256"]
        sections += ["## GPT pairwise request formatting",
                     f'{len(checked["receipts"])} GPT pair requests used the additional system instruction '
                     f'“{checked["clarification"]}” after the original request received HTTP 400. '
                     'Each retry retained the original preference rubric, user packet and assignment of the two hints. '
                     f'The [judgment recovery manifest]({judge_resume.name}) records the original and revised request digests, '
                     f'wire attempt IDs and raw reply hashes. Its SHA-256 is `{digest}`.']
    progress = io.HERE / "judge_progress.json"
    if not judged and progress.is_file():
        progress_receipt = io.read(progress)
        if (progress_receipt["release_manifest_sha256"] == m["release_manifest_sha256"]
                and progress_receipt["protocol_sha256"] == io.sha((io.HERE / "eval_gate1_stage1.py").read_bytes())):
            m["judgment_coverage"] = progress_receipt["providers"]
    if "judgment_coverage" in m:
        sections += ["## Blinded provider coverage", table(["Provider","Task","Validated / required"], [
            [model, kind, frac(stat)] for model, groups in m["judgment_coverage"].items() for kind,stat in groups.items()])]

    sections += ["## Release provenance",
                 "The generation freeze covers 200 outcome-only releases and 36 observed-work releases. "
                 f'The SHA-256 of generation_freeze.json is `{m["artifact_sha256"]["generation_freeze.json"]}`. '
                 f'The separate per-release text hash manifest, release_sha256_manifest.json, has SHA-256 '
                 f'`{m["artifact_sha256"]["release_sha256_manifest.json"]}`. '
                 f'The official key used for the post-hoc join has SHA-256 digest `{m["official_key_sha256"]}`. '
                 "The metrics file records hashes for the generation protocol, deterministic receipts and completed panel files.",
                 "## Execution ledger",ledger_table(cost),
                 "The SQLite ledger includes unsuccessful and repeated attempts. Token sums use provider-reported usage. "
                 "Missing usage is marked unavailable. Summed latency includes concurrent calls. Percentiles use the "
                 "nearest-rank method. The metrics file includes the full breakdown by provider, arm, condition and stage.",
                 ]
    if "smoke_ledger" in m:
        sections += ["## Smoke attempts", ledger_table(m["smoke_ledger"])]
    return m, "\n\n".join(sections) + "\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blocked", metavar="REASON", help="Render an incomplete report with the observed blocker.")
    args = cli.parse_args()
    cost = usage_ledger()
    existing = io.read(METRICS) if METRICS.is_file() else {}
    if io.SEAL.is_file() and existing.get("evaluation_status") in ("deterministic_only","partial_panel","partial","complete"):
        data, body = _report_from_receipts(existing,cost,args.blocked)
    elif args.blocked:
        data, body = incomplete(args.blocked,cost)
    else:
        raise SystemExit("No sealed evaluation receipts. Supply --blocked with the observed reason for a partial report.")
    persist(data,body)
    print(f'Report written. Run status {data["run_status"]}.')


if __name__ == "__main__":
    main()
