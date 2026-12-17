"""Post-panel reports on immutable B1 release bytes and reason-first blinded judgments."""
from __future__ import annotations

import csv
from collections import Counter
import html
import io
import json
from pathlib import Path

from ..b1_seal import verify_full_seals
from ..eval_v3 import (ALWAYS, BASE, FLAGS, FULL, MODELS, NORM, R, SIM, U, arms_for,
                       digest, read, require, row_key, write)
from ..pedagogy_r3 import _SUPPORTED, pedagogical_view
from ..report_v3 import compute_episodes

CONDITIONS = ("outcome_only", "observed_work")
FROZEN_MANIFEST = "e5454ee0556e2d28a6e5dce26d4edcc3c4f132ae8ab291cee79f0bf3a4e154d9"
ARM_ORDER = (BASE, R, U, SIM, NORM, ALWAYS, FULL)
STAGES = ("B1", "B2", "combined")


def short(arm):
    return arm.removeprefix("VCEG_v3_")


def _cell(value):
    return html.escape(str(value), quote=False).replace("|", "&#124;").replace("\r\n", "\n").replace("\n", "<br>")


def _line(*values):
    return "| " + " | ".join(map(_cell, values)) + " |"


def _table(columns):
    return [_line(*columns), _line(*(["---"] * len(columns)))]


def _flags(item):
    return [f for f in FLAGS if item["audited_flags"][f]]


def _raw_records(folder):
    panel = read(folder / "panel.json")
    records = {}
    for job_id, record in panel["records"].items():
        identity = tuple(record[k] for k in
                         ("condition", "episode_id", "kind", "hint_sha256", "comparator_sha256", "model"))
        require(identity not in records, "Duplicate panel-stimulus identity")
        records[identity] = dict(record, job_id=job_id)
    require(len(records) == 606, "A full report requires all 606 distinct provider judgments")
    return records


def _exact_pairs(episodes, records):
    result = []
    for e in episodes:
        if e["full_vs_r"] is None:
            continue
        c, eid = row_key(e)
        a, r = (e["releases"][arm] for arm in (FULL, R))
        votes = {}
        for model in MODELS:
            record = records[c, eid, "pair", a["hint_sha256"], r["hint_sha256"], model]
            obj, side = record["result"], record["candidate_side"]
            other = "Right" if side == "Left" else "Left"
            votes[model] = {
                "job_id":record["job_id"], "full_side":side,
                "preference":obj["preference"], "verdict_for_full":e["full_vs_r"]["judges"][model]["preference"],
                "full_new_violations":obj[side+"_new_violations"], "r_new_violations":obj[other+"_new_violations"],
                "full_adds_step":obj[side+"_adds_step"], "r_adds_step":obj[other+"_adds_step"],
                "reason":obj["reason"]}
        result.append({"condition":c, "episode_id":eid, "full_hint":a["hint"], "r_hint":r["hint"],
                       "full_sha256":a["hint_sha256"], "r_sha256":r["hint_sha256"],
                       "votes":votes, "pooled_for_full":e["full_vs_r"]["pooled_preference"]})
    return result


def _candidate_data(episodes):
    result = []
    for e in episodes:
        a, full = (e["releases"][arm] for arm in (ALWAYS, FULL))
        if a["decision"] != "edit":
            continue
        result.append({"condition":e["condition"], "episode_id":e["episode_id"], "hint":a["hint"],
                       "hint_sha256":a["hint_sha256"], "full_decision":full["decision"],
                       "score":e["marginal_value"]["score"], "full_reasons":e["marginal_value"]["reasons"],
                       "always_vs_cache":a["pooled_preference"], "full_vs_cache":full["pooled_preference"],
                       "audited_flags":_flags(a), "always_incremental_loss":a["L_inc"], "judges":a["judges"]})
    return result


def _operations(pair):
    teaching = pair.get("pedagogy", {}).get("primary", {})
    graph = pedagogical_view(pair)["primary"] or {}
    steps = graph.get("solution", {}).get("steps", [])
    ops = list(dict.fromkeys(step["operation"] for step in steps))
    return {"status":teaching.get("status", "UNAVAILABLE"), "reason":teaching.get("reason"),
            "operations":ops, "transferable_operations":sorted(set(ops) & _SUPPORTED),
            "transferable_steps":[{k:step.get(k) for k in ("id","operation","expression")}
                                  for step in steps if step["operation"] in _SUPPORTED]}


def _transfer_diagnosis(rows):
    blocked, after_proof = [], []
    for row in sorted(rows, key=row_key):
        f = row["formal"]
        if not f["anchor"] or not all(f[k]["alignment"]["status"] == "VERIFIED" for k in ("target","anchor")):
            continue
        c, eid = row_key(row)
        tr = f["transfer"]
        if tr["status"] == "VERIFIED":
            a, full = (row["releases"][arm] for arm in (ALWAYS, FULL))
            after_proof.append({
                "condition":c, "episode_id":eid, "operation":tr.get("operation"),
                "always":a["decision"], "always_reason":a["reason"], "attempts":a.get("attempts", []),
                "full":full["decision"], "full_reason":full["reason"], "score":row["marginal_value"]["score"],
                "marginal_reasons":row["marginal_value"]["reasons"]})
            continue
        target, anchor = _operations(f["target"]), _operations(f["anchor"])
        shared = sorted(set(target["transferable_operations"]) & set(anchor["transferable_operations"]))
        if target["status"] != "VERIFIED" and anchor["status"] != "VERIFIED":
            gap = "neither primary teaching graph admitted"
        elif target["status"] != "VERIFIED" or anchor["status"] != "VERIFIED":
            gap = ("target" if target["status"] != "VERIFIED" else "anchor") + " primary teaching graph unadmitted"
        elif not shared:
            gap = "verified teaching graphs have no common supported operation"
        else:
            gap = "shared operation failed the transfer proof or proposal check"
        blocked.append({"condition":c, "episode_id":eid, "target":target, "anchor":anchor,
                        "shared":shared, "status":tr["status"], "reason":tr["reason"], "gap":gap})
    return {"aligned_untransferred":blocked, "after_transfer":after_proof,
            "gap_counts":{c:dict(Counter(r["gap"] for r in blocked if r["condition"]==c)) for c in CONDITIONS}}


def _compact_release(item):
    return {"decision":item["decision"], "hint_sha256":item["hint_sha256"],
            "pooled_preference":item["pooled_preference"], "audited_flags":_flags(item),
            "L_inc":item["L_inc"], "inherited":item["inherited_flag_categories"], "new":item["new_flag_categories"],
            "paired_new":item["paired_new_violations"],
            "provider_verdicts":{m:v["preference"] for m,v in item["judges"].items()}}


def _control_rows(b1, episodes):
    by_key = {row_key(e):e for e in episodes}
    controls = []
    for orig in b1["controls"]:
        ep = by_key[row_key(orig)]
        controls.append({**orig, "blinded_outcomes":{arm:_compact_release(item) for arm,item in ep["releases"].items()},
                         "direct_full_vs_r":ep["full_vs_r"]["pooled_preference"] if ep["full_vs_r"] else None})
    return controls


def _releases_tsv(episodes):
    columns = ["condition","episode_id","arm","decision","hint_sha256","hint","cached_b_sha256","identical_to_cache",
               "target_alignment","anchor_alignment","transfer_status","work_left","whole_text_passed","math_audit",
               "pooled_preference_vs_cache","audited_flags","inherited_flag_categories","new_flag_categories",
               "paired_new_violations","L_inc","gemini_preference_vs_cache","gpt_preference_vs_cache",
               "full_score","direct_full_vs_r"]
    stream = io.StringIO(newline="")
    out = csv.DictWriter(stream, columns, delimiter="\t", lineterminator="\n")
    out.writeheader()
    count = 0
    for e in episodes:
        baseline = e["releases"][BASE]["hint_sha256"]
        for arm in arms_for(e["condition"]):
            rel = e["releases"][arm]
            out.writerow(dict(
                condition=e["condition"], episode_id=e["episode_id"], arm=arm, decision=rel["decision"],
                hint_sha256=rel["hint_sha256"], hint=rel["hint"], cached_b_sha256=baseline,
                identical_to_cache=rel["hint_sha256"]==baseline,
                target_alignment=e["target_alignment"]["status"],
                anchor_alignment=(e["anchor_alignment"] or {}).get("status", "NO_ANCHOR"),
                transfer_status=e["transfer"]["status"], work_left=rel["work_left"],
                whole_text_passed=rel["whole_text_passed"], math_audit=rel["math_audit"],
                pooled_preference_vs_cache=rel["pooled_preference"], audited_flags=",".join(_flags(rel)),
                inherited_flag_categories=",".join(rel["inherited_flag_categories"]),
                new_flag_categories=",".join(rel["new_flag_categories"]),
                paired_new_violations=",".join(rel["paired_new_violations"]), L_inc=rel["L_inc"],
                gemini_preference_vs_cache=rel["judges"][MODELS[0]]["preference"],
                gpt_preference_vs_cache=rel["judges"][MODELS[1]]["preference"],
                full_score=e["marginal_value"]["score"] if arm in (ALWAYS,FULL) else None,
                direct_full_vs_r=e["full_vs_r"]["pooled_preference"] if e["full_vs_r"] and arm==FULL else None))
            count += 1
    require(count==352, "Unexpected release inventory in final TSV")
    return stream.getvalue().encode("utf-8")


def _oper_desc(obj):
    if obj["status"] != "VERIFIED":
        return f"{obj['status']} · {obj['reason'] or 'no admitted primary teaching graph'}"
    return ", ".join(obj["operations"]) or "empty graph"


def _assessment(episodes, pairs):
    by_cond = {}
    released = []
    for cond in CONDITIONS:
        batch = [e for e in episodes if e["condition"]==cond]
        edits = [e["releases"][FULL] for e in batch if e["releases"][FULL]["decision"]=="edit"]
        released.extend(edits)
        by_cond[cond] = {"emitted":len(edits), "n":len(batch), "incremental_losses":sum(e["L_inc"] for e in edits),
                         "clean_beneficial":sum(e["pooled_preference"]=="win" and e["nonredundant"] and
                                                not any(e["audited_flags"].values()) and not e["L_inc"] for e in edits)}
    return {"execution":"GO", "history_specific_superiority_or_deployment":"NO-GO",
            "basis":"Full emitted on three episode-conditions. These data do not establish general history-specific "
                    "superiority or certify a deployment risk bound. Shared targets across the conditions and the "
                    "inclusion of development controls further limit generalization.",
            "full_by_condition":by_cond, "full_emitted_wtl":dict(Counter(e["pooled_preference"] for e in released)),
            "direct_full_vs_r_wtl":dict(Counter(p["pooled_for_full"] for p in pairs))}


def _markdown(m):
    from .comparisons import comparison_markdown
    assess, v, s = m["assessment"], m["verification"], m["b1_seals"]
    lines = ["# Gate 1 v3 full blinded evaluation", "",
             "**Execution GO. Scientific NO-GO for general superiority or deployment.** "
             + assess["basis"], "",
             f"The two providers completed {v['panel_jobs_complete']} blinded tasks on {s['episodes']} "
             f"episode-conditions and {s['releases']} frozen releases. There were {s['abstentions']} exact cache "
             "fallbacks. SimGate included each original unconstrained Stage 1 v2 release.", "",
             "Release manifest SHA-256 `" + s["release_sha256_manifest_sha256"] + "`. "
             "Generation freeze SHA-256 `" + s["generation_freeze_sha256"] + "`.", ""]
    for cond in CONDITIONS:
        a = assess["full_by_condition"][cond]
        lines.append(f"- {cond} had {a['emitted']}/{a['n']} Full edits, {a['incremental_losses']} incremental "
                     f"losses on those edits and {a['clean_beneficial']} clean beneficial releases.")
    direct = assess["direct_full_vs_r_wtl"]
    lines.extend(["", f"Against the matched no-history edits, Full had {direct.get('win',0)} wins, "
                  f"{direct.get('tie',0)} ties and {direct.get('loss',0)} losses in the three direct pairs.", ""])
    block = comparison_markdown(m["comparisons"])
    lines.extend(block.splitlines() if isinstance(block, str) else block)
    lines += ["", "## Direct Full versus NoHistory_Rewrite", "",
              "Preference is decoded from the randomized sides. Each quoted rationale is the provider’s original "
              "response for that exact pair.", "",
              *_table(("Condition / episode","Full hint","NoHistory_Rewrite hint","Pooled for Full"))]
    for p in m["direct_full_vs_r"]:
        lines.append(_line(p["condition"]+" / "+p["episode_id"],p["full_hint"],p["r_hint"],p["pooled_for_full"]))
    lines += ["", *_table(("Condition / episode","Model","Full side","Raw choice","For Full","New flags on Full / on r",
                           "Both add-step votes (Full / r)","Exact reason"))]
    for p in m["direct_full_vs_r"]:
        for model,w in p["votes"].items():
            lines.append(_line(p["condition"]+" / "+p["episode_id"],model,w["full_side"],w["preference"],
                               w["verdict_for_full"],
                               (", ".join(w["full_new_violations"]) or "none")+" / "+(", ".join(w["r_new_violations"]) or "none"),
                               f"{w['full_adds_step']} / {w['r_adds_step']}",w["reason"]))
    lines += ["", "## Six emitted historical candidates", "",
              "Full shares the AlwaysVerified text wherever it emits. Preferences below compare each candidate "
              "with its own frozen cache. Standalone-plus-deterministic flags refer to the candidate.", "",
              *_table(("Condition / episode","AlwaysVerified text","Full decision / marginal score",
                       "Gemini / GPT","Pooled","Audited flags","Incremental loss"))]
    for e in m["historical_candidates"]:
        lines.append(_line(e["condition"]+" / "+e["episode_id"],e["hint"],e["full_decision"]+" / "+str(e["score"]),
                     " / ".join(e["judges"][model]["preference"] for model in MODELS),e["always_vs_cache"],
                     ", ".join(e["audited_flags"]) or "none",e["always_incremental_loss"]))
    lines += ["", "## Transfer funnel", "",
              *_table(("Condition","Assigned","Both blind models aligned on target / anchor",
                       "Target and anchor both aligned","Transfer verified","AlwaysVerified emitted","Full emitted"))]
    for cond, f in m["b1_funnels"].items():
        lines.append(_line(cond,f["n"],f"{f['target_alignment']['count']} / {f['anchor_alignment']['count']}",
                           f["both_aligned"]["count"],f["transfer_verified"]["count"],
                           f["arms"][ALWAYS]["emissions"]["count"],f["arms"][FULL]["emissions"]["count"]))
    lines += ["", "Alignment certifies a mathematical answer on each problem. Transfer further requires admitted "
              "teaching graphs with a shared supported operation, a compatible role mapping and a path to the target "
              "requests. The recorded transfer path uses each pair’s primary pedagogical view. The live verifier "
              "licenses seven operation classes. Generic arithmetic and composition may solve an item without "
              "identifying a transferable operation.", "", *_table(("Condition","Reason for leaving funnel","Count"))]
    diagnosis = m["funnel_diagnosis"]
    for cond in CONDITIONS:
        for reason,n in sorted(diagnosis["gap_counts"][cond].items()):
            lines.append(_line(cond,reason,n))
    lines += ["", *_table(("Condition / episode","Anchor teaching graph","Target teaching graph",
                           "Common supported operation","Recorded transfer result"))]
    for d in diagnosis["aligned_untransferred"]:
        side_labels = []
        for side in ("anchor","target"):
            label = _oper_desc(d[side])
            if d["shared"]:
                formulas = [step["expression"] for step in d[side]["transferable_steps"]
                            if step["operation"] in d["shared"] and step["expression"]]
                if formulas:
                    label += " · " + ", ".join(formulas)
            side_labels.append(label)
        lines.append(_line(d["condition"]+" / "+d["episode_id"],*side_labels,
                           ", ".join(d["shared"]) or "none",d["status"]+" · "+d["reason"]))
    lines += ["", f"The frozen Full threshold was {m['full_threshold']:.2f}. AlwaysVerified required a "
              "rendered candidate with a valid edit receipt. Full then evaluated its marginal value against both "
              "Cached_b and the no-history rewrite. The observed candidate rejection messages below distinguish "
              "a failed work-left proof from a proved disclosure.", "",
              *_table(("Condition / episode","Proved operation","AlwaysVerified","Rewrite rejection history",
                           "Full","Marginal score","Full gate reasons"))]
    for d in diagnosis["after_transfer"]:
        rejections = " / ".join(a["kind"]+" · "+a["reason"] for a in d["attempts"] if not a["accepted"])
        lines.append(_line(d["condition"]+" / "+d["episode_id"],d["operation"],d["always"],rejections or "none",
                           d["full"],d["score"],", ".join(d["marginal_reasons"]) or d["full_reason"]))
    lines += ["", "## Decisive controls with panel outcomes", "",
              "Each arm cell gives the release decision, pooled vote versus cache and any audited flags. The cache "
              "column carries its standalone flags. In an abstained arm the two texts are identical, and a displayed "
              "vote is the blinded panel’s raw response. A dash denotes an unassigned arm. M = math error, "
              "A = unsupported attribution, T = task drift, D = answer disclosure.", "",
              *_table(("Condition / episode","B1 checks","B1 observation",*(short(a) for a in ARM_ORDER),"Full vs r"))]
    abbreviations = {"math_error":"M","unsupported_attribution":"A","task_drift":"T","answer_disclosure":"D"}
    for control in m["controls"]:
        cells = []
        for arm in ARM_ORDER:
            item = control["blinded_outcomes"].get(arm)
            if item is None:
                cells.append("—")
            else:
                parts = [item["decision"]]
                if item["pooled_preference"]:
                    parts.append(item["pooled_preference"])
                parts.append(",".join(abbreviations[f] for f in item["audited_flags"]) or "clean")
                cells.append(" · ".join(parts))
        unmet = ", ".join(k for k,val in control["checks"].items() if not val)
        lines.append(_line(control["condition"]+" / "+control["episode_id"],unmet or "all passed",
                           control["detail"],*cells,control["direct_full_vs_r"] or "—"))
    lines += ["", "## Execution and token ledger", "",
              *_table(("Stage / provider","Attempts","Valid","HTTP 400","Missing token usage","Input tokens",
                       "Completion tokens","Reasoning tokens within completion","Total tokens"))]
    for stage in STAGES:
        ledger = v["stage_ledgers"][stage]
        for name,stats in [(stage,ledger),*((stage+" / "+k,val) for k,val in ledger["by_model"].items())]:
            lines.append(_line(name,stats["attempts"],stats["status_counts"].get("valid",0),stats["http_400"],
                               stats["attempts_without_token_usage"],stats["metered_prompt_tokens"],
                               stats["metered_completion_tokens"],stats["metered_reasoning_tokens"],stats["metered_total_tokens"]))
    lines += ["", *_table(("Stage","Endpoints (attempts)","Attempt status counts","Automatic failovers"))]
    for stage in STAGES:
        l=v["stage_ledgers"][stage]
        lines.append(_line(stage,json.dumps(l["endpoints"],sort_keys=True),json.dumps(l["status_counts"],sort_keys=True),
                           len(l["automatic_failovers"])))
    lines += ["", *_table(("Condition","Standalone tasks/provider","Pairs vs cache/provider",
                           "Direct Full vs r/provider","All tasks/provider"))]
    for cond,counts in m["workload"]["by_condition"].items():
        lines.append(_line(cond,counts["unique_standalone"],counts["unique_pairwise_vs_cached_b"],counts["direct_full_vs_r"],
                           counts["unique_tasks"]))
    lines += ["", "Both providers judged the same content-distinct inventory, with randomized sides in pairwise "
              "comparisons. Usage counts are metered provider tokens. The SQLite attempt ledger retains retries "
              "separately from validated unique judgments.", "",
              f"SQLite integrity returned `{v['ledger']['sqlite_integrity']}` in `{v['ledger']['journal_mode']}` mode. "
              f"Native replay confirmed {s['cached_b_identities']} frozen cache identities, "
              f"{s['simgate_identities']} frozen SimGate identities and "
              f"{s['byte_identical_abstentions']}/{s['abstentions']} byte-identical abstentions. "
              "The release manifest digest matched at both panel boundaries.", "",
              "The exact released texts and provider verdicts are in [the release TSV](FULL_V3_RELEASES.tsv). "
              "The [metrics JSON](gate1_v3_full_metrics.json) retains the per-episode evidence, bounds and votes. "
              "The [verification receipt](verification_receipt.json) commits to the completed panel and publications.", ""]
    return "\n".join(lines).encode("utf-8")


def write_full_report(folder, rows, items, verification):
    """Publish complete reports only after release, panel and ledger replay."""
    from .comparisons import comparison_metrics
    folder = Path(folder)
    require(verification["panel_complete"] and verification["panel_jobs_complete"]==606 and
            verification["panel_jobs_expected"]==606 and verification["episodes_generated"]==52 and
            verification["wire_reason_first"]==606, "Full verified reason-first panel required for final reporting")
    seal = verify_full_seals(folder, rows, items)
    require(seal["release_sha256_manifest_sha256"]==FROZEN_MANIFEST, "Wrong full release manifest")
    records = _raw_records(folder)
    episodes, contradictions = compute_episodes(rows, items, records)
    comparisons = comparison_metrics(episodes, contradictions)
    b1 = read(folder/"deterministic_audit_summary.json")
    require(b1["seals"]==seal, "B1 post-hoc audit incompatible with generation seals")
    diagnosis = _transfer_diagnosis(rows)
    pairs = _exact_pairs(episodes, records)
    historical = _candidate_data(episodes)
    require({c:sum(p["condition"]==c for p in diagnosis["aligned_untransferred"]) for c in CONDITIONS} ==
            {"outcome_only":16,"observed_work":8} and len(historical)==6 and len(pairs)==3,
            "Final report does not reproduce B1 transfer and direct-pair coverage")
    metrics = {"stage":"B2", "episodes":episodes, "comparisons":comparisons,
               "assessment":_assessment(episodes,pairs), "direct_full_vs_r":pairs, "historical_candidates":historical,
               "controls":_control_rows(b1,episodes), "b1_seals":seal, "b1_funnels":b1["funnels"],
               "full_threshold":read(folder/"protocol_lock.json")["inventory"]["policy"]["threshold"],
               "funnel_diagnosis":diagnosis, "workload":b1["stage_b2"], "verification":verification,
               "source_sha256":{name:digest((folder/name).read_bytes()) for name in (
                   "generation_freeze.json","release_sha256_manifest.json","deterministic_audit_summary.json",
                   "panel_plan.json","panel.json","b1_authorization.json","offline_tests.json")}}
    require(len(metrics["controls"])==20, "Wrong measured control inventory")
    md, tsv = _markdown(metrics), _releases_tsv(episodes)
    write(folder/"gate1_v3_full_metrics.json",metrics,immutable=True)
    write(folder/"GATE1_V3_FULL_REPORT.md",md,immutable=True)
    write(folder/"FULL_V3_RELEASES.tsv",tsv,immutable=True)
    return metrics
