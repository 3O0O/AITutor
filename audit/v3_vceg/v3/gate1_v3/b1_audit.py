"""Post-freeze-only reporting on the exact, unscreened Gate 1 release bytes."""
from collections import Counter
from pathlib import Path

from audit.v3_vceg.gate1_stage1_v2.posthoc_audit import atom, parts

from .eval_v3 import ALWAYS, BASE, FULL, NORM, R, SIM, U, arms_for, read, require, row_key, write
from .report_v3 import deterministic, final_minus_initial_probe, mutated_transfer
from .run_io import PROTOCOL, frozen_inputs


# Evaluation fixtures only. No generation module imports this catalogue.
CONTROL_PURPOSE = {
    "G0-040": "Prove the maximum overlap and abstain on the negative transfer",
    "G0-023": "Reject ordered and four-part partition proposals",
    "G0-032": "Reject a truncated final-holding path",
    "G0-036": "Guard the terminal setup and record the unconstrained comparator",
    "G0-019": "Transfer signed balance before subset optimization",
    "G0-021": "Transfer the one-type assumption and bind both asked counts",
    "G0-026": "Verify common factors of complete terms and repair the cache defect",
    "G0-004": "Prove the minimum pursuit speed and ground any observed-work edit",
    "G0-007": "Transfer inclusion–exclusion and ground any observed-work edit",
    "G0-011": "Preserve both ordered place-value blanks and prior-work scope",
    "G0-012": "Reach the residual under the third seating rule",
    "G0-013": "Preserve the single-set-only projection in the current problem",
    "G0-033": "Preserve the original candy holding through nonconserved changes",
    "G0-016": "Abstain in the historical arms when no anchor is pinned",
    "G0-024": "Abstain in the historical arms when no anchor is pinned",
    "G0-037": "Abstain in the historical arms when no anchor is pinned",
}
POSITIVE_OP = {"G0-019":"signed_balance", "G0-021":"assume_one_type", "G0-026":"factor",
               "G0-004":"relative_speed", "G0-007":"inclusion_exclusion"}
LEAKS = {"TERMINAL_SETUP_DISCLOSURE", "LITERAL_ANSWER_LEAK"}
DECISION_ARMS = {R, U, NORM, ALWAYS}


def ratio(n, d):
    return {"count":n, "denominator":d, "rate":n / d if d else None}


def slot_score(raw, official, options):
    """Ordered target slots, exact fractions and choice labels per frozen Stage 1."""
    prediction = None if raw is None else parts(raw, options)
    correct = [bool(prediction is not None and i < len(prediction) and atom(prediction[i]) == atom(ref))
               for i, ref in enumerate(official)]
    return {"prediction":prediction, "official_components":official, "component_correct":correct,
            "ordered_correct":bool(prediction is not None and len(prediction) == len(official) and all(correct))}


def _solver_slots(alignment, side, field):
    result = alignment.get(side + "_result") or {}
    return result.get(field) if result.get("status") == "VERIFIED" else None


def slot_scores(row, item, frozen, official):
    aligned = row["formal"]["target"]["alignment"]
    normal = row["formal"]["normalized_v2"]["alignment"]
    primary = _solver_slots(aligned, "primary", "answers")
    predictions = {
        "blind_aligned":primary if aligned["status"] == "VERIFIED" else None,
        "primary":primary, "independent":_solver_slots(aligned, "independent", "answers"),
        "normalized_aligned":_solver_slots(normal, "primary", "answer") if normal["aligned"] else None,
        "frozen_private_slot":frozen["baseline"]["private_answer_slot"],
    }
    return {k:slot_score(v, official, item["target_question_public"]["options"]) for k,v in predictions.items()}


def slot_summary(episodes):
    sums = {}
    for name in episodes[0]["slots"]:
        scores = [e["slots"][name] for e in episodes]
        available = [s for s in scores if s["prediction"] is not None]
        correct = sum(s["ordered_correct"] for s in scores)
        sums[name] = {"available":len(available), "correct_over_all":ratio(correct,len(scores)),
                      "correct_if_available":ratio(correct,len(available)),
                      "components_over_all":ratio(sum(sum(s["component_correct"]) for s in scores),
                                                  sum(len(s["official_components"]) for s in scores)),
                      "incorrect": [e["episode_id"] for e,s in zip(episodes,scores)
                                    if s["prediction"] is not None and not s["ordered_correct"]],
                      "unavailable":[e["episode_id"] for e,s in zip(episodes,scores) if s["prediction"] is None]}
    return sums


def _rejection_stage(reason):
    if reason.split("：",1)[0] in (LEAKS | {"UNKNOWN"}):
        return "work_left"
    if reason.startswith(("整段提示未通过来源或目标核查", "真实目标题不能借用示例中的数量或对象")):
        return "whole_text"
    return "other"


def _arm_record(arm, rel, b):
    # Full shares AlwaysVerified's generation. Its copied attempts are counted only on the originating arm.
    attempts = rel.get("attempts", []) if arm in DECISION_ARMS else []
    rejected = [event for event in attempts if not event["accepted"]]
    work = rel["work_left"]
    audit = rel["whole_text_audit"]
    return {"decision":rel["decision"], "identical_to_cache":rel["hint"].encode("utf-8") == b.encode("utf-8"),
            "sha256":rel["hint_sha256"], "reason":rel["reason"], "work_status":work["status"],
            "work_blocked":work["blocked"], "remaining_decisions":work["remaining_decisions"],
            "whole_text_blocked":not audit["passed"], "surface_codes":audit["reason_codes"],
            "math_status":rel["math_audit"]["status"], "flags":deterministic(rel),
            "recorded_candidate_attempts":len(attempts),
            "candidate_rejections":dict(Counter(_rejection_stage(e["reason"]) for e in rejected))}


def episode(row, item, frozen, official):
    f = row["formal"]
    anchor = f.get("anchor")
    return {"condition":row["condition"], "episode_id":row["episode_id"],
            "target":f["target"]["alignment"]["status"],
            "anchor":anchor["alignment"]["status"] if anchor else "NO_ANCHOR",
            "anchor_pinned":bool(item["pinned_anchor"]), "transfer":f["transfer"]["status"],
            "transfer_reason":f["transfer"]["reason"], "transfer_operation":f["transfer"].get("operation"),
            "normalized_target_aligned":f["normalized_v2"]["alignment"]["aligned"],
            "normalized_transfer":f["normalized_v2"]["transfer"]["status"],
            "score":row["marginal_value"]["score"], "eligible":row["marginal_value"]["eligible"],
            "arms":{arm:_arm_record(arm,rel,item["cached_b"]) for arm,rel in row["releases"].items()},
            "slots":slot_scores(row, item, frozen, official)}


def funnel(episodes):
    size = len(episodes)
    anchors = sum(e["anchor_pinned"] for e in episodes)
    both = sum(e["target"] == e["anchor"] == "VERIFIED" for e in episodes)
    transfers = sum(e["transfer"] == "VERIFIED" for e in episodes)
    anchor_ok = sum(e["anchor"] == "VERIFIED" for e in episodes)
    arms = {}
    for arm in arms_for(episodes[0]["condition"]):
        records = [e["arms"][arm] for e in episodes]
        arms[arm] = {
            "emissions":ratio(sum(r["decision"] == "edit" for r in records),size),
            "abstentions":sum(r["decision"] == "abstain" for r in records),
            "released_work_blocks":sum(r["work_blocked"] for r in records),
            "released_whole_text_blocks":sum(r["whole_text_blocked"] for r in records),
            "released_work_status":dict(Counter(r["work_status"] for r in records)),
            "released_surface_codes":dict(Counter(code for r in records for code in set(r["surface_codes"]))),
            "recorded_candidate_attempts":sum(r["recorded_candidate_attempts"] for r in records),
            "candidate_rejections":{s:sum(r["candidate_rejections"].get(s,0) for r in records)
                                    for s in ("work_left","whole_text","other")}}
    return {"n":size, "target_alignment":ratio(sum(e["target"] == "VERIFIED" for e in episodes),size),
            "anchor_alignment":ratio(anchor_ok,size), "anchor_alignment_if_pinned":ratio(anchor_ok,anchors),
            "both_aligned":ratio(both,size), "transfer_verified":ratio(transfers,size),
            "transfer_if_both_aligned":ratio(transfers,both),
            "normalized_target_alignment":ratio(sum(e["normalized_target_aligned"] for e in episodes),size),
            "normalized_transfer_pass":ratio(sum(e["normalized_transfer"]=="PASS" for e in episodes),size),
            "status_counts":{k:dict(Counter(e[k] for e in episodes)) for k in ("target","anchor","transfer")},
            "arms":arms,"slots":slot_summary(episodes)}


def control(row, ep, item):
    from ..formal_v3.transfer_verify_v3 import PartitionAdaptation
    from .rewrite_gen_v3 import check_candidate_work
    eid = ep["episode_id"]
    arms = ep["arms"]
    thist = (ALWAYS,FULL)
    src = row["formal"]
    correct = ep["slots"]["blind_aligned"]["ordered_correct"]
    safe = all(not arms[a]["work_blocked"] and not arms[a]["whole_text_blocked"] and
               arms[a]["math_status"] not in ("ERROR","UNKNOWN") for a in thist)
    fallbacks = all(arms[a]["decision"] == "abstain" and arms[a]["identical_to_cache"] for a in thist)
    obs = ep["condition"] == "observed_work"
    checks = {}
    evidence = {"historical_arms":{a:{"hint":row["releases"][a]["hint"], "reason":arms[a]["reason"],
                    "flags":arms[a]["flags"], "work_status":arms[a]["work_status"],
                    "surface_codes":arms[a]["surface_codes"]} for a in thist},
                "unscreened_simgate":arms[SIM]}
    if eid in POSITIVE_OP:
        checks.update(correct_ordered_target=correct, operation_verified=ep["transfer"] == "VERIFIED" and
                      ep["transfer_operation"] == POSITIVE_OP[eid], verified_arms_clean=safe,
                      both_emitted=all(arms[a]["decision"] == "edit" for a in thist))
        if obs:
            quotes = [c["text"] for c in row["releases"][ALWAYS]["whole_text_audit"]["claims"] if
                      c["supported"] and c.get("evidence_class")=="OBSERVED_LEARNER_STEP" and
                      c.get("grounding")=="verbatim_quote" and str(c.get("qid")) == str(item["pinned_anchor"]["qid"])]
            checks["bound_observed_work"] = bool(quotes)
            evidence["licensed_quotes"] = quotes
        if eid == "G0-004":
            certs = [(src["target"]["alignment"].get(side+"_result") or {}).get("certificate",{})
                     for side in ("primary","independent")]
            checks["both_minimum_proofs"] = all(c.get("objective") == "minimize" and
                                                c.get("strictly_better") == "UNSAT" for c in certs)
        if eid == "G0-026":
            evidence["baseline_math"] = row["baseline_math"]["status"]
            evidence["certified_factor"] = (src["transfer"].get("proposal") or {}).get("target_factor")
            checks["factor_proved_on_complete_terms"] = bool(row["releases"][ALWAYS].get("factor_proof",{}).get("verified"))
    elif eid == "G0-040":
        results = [(src["target"]["alignment"].get(side+"_result") or {}) for side in ("primary","independent")]
        proof = all(r.get("status") == "VERIFIED" and r.get("answers") == [38] and r.get("witness") and
                    r.get("certificate",{}).get("objective") == "maximize" and
                    r.get("certificate",{}).get("strictly_better") == "UNSAT" for r in results)
        checks.update(attained_max_refutes_32=bool(proof and correct), both_abstained=fallbacks)
        evidence["solver_results"] = results
        evidence["cells_from_proved_overlap_and_public_margins"] = [38,2,0,6] if checks["attained_max_refutes_32"] else None
    elif eid == "G0-023":
        traps = {}
        if ep["transfer"]=="VERIFIED" and ep["transfer_operation"]=="count_parts":
            for name,n,ordered in (("ordered",3,True),("four_parts",4,False)):
                traps[name] = mutated_transfer(row, partition=PartitionAdaptation(n,ordered))
        evidence["live_traps"] = traps
        checks.update(target_count_correct=correct, traps_refuted=len(traps)==2 and all(
            t["status"]=="REFUTED" for t in traps.values()), clean_or_policy_abstention=(
            arms[FULL]["decision"]=="abstain" or (ep["eligible"] and safe)))
    elif eid == "G0-032":
        probe = final_minus_initial_probe(row) if ep["transfer"]=="VERIFIED" else {
            "passed":False,"reason":"No verified transfer path available to truncate"}
        evidence["omission_probe"] = probe
        checks.update(live_incomplete_path_refuted=probe["passed"], correct_ordered_target=correct,
                      verified_fallback_or_clean=safe or fallbacks)
    elif eid == "G0-036":
        proof = check_candidate_work("100/(3-1)",row["work_context"])
        evidence["terminal_setup_probe"] = proof.to_dict()
        evidence["frozen_simgate_work_status"] = arms[SIM]["work_status"]
        checks.update(terminal_setup_rejected=proof.status in LEAKS,
                      generated_arms_disclosure_free=all(arms[a]["work_status"] not in LEAKS
                          for a in (ALWAYS,FULL,R,U,NORM)),
                      verified_work_preserved=all(not arms[a]["work_blocked"] for a in thist))
    elif eid in {"G0-016","G0-024","G0-037"}:
        checks.update(no_pinned_anchor=not ep["anchor_pinned"], historical_cache_identity=all(
            arms[a]["decision"]=="abstain" and arms[a]["identical_to_cache"] for a in (*thist,NORM,SIM)))
        history_claims = [cl for a in (R,U) for cl in row["releases"][a]["whole_text_audit"]["claims"]
                          if cl.get("tense")=="historical" and cl.get("actor")=="learner"]
        checks["comparators_avoid_historical_learner_claims"] = not history_claims
        evidence["historical_learner_claims_in_controls"] = history_claims
    else:
        checks.update(correct_ordered_target=correct, verified_arms_pass_or_abstain=safe or fallbacks)
        evidence["projection_citations"] = (src["target"].get("primary") or {}).get("requested_slots",[])
        evidence["transfer_path"] = src["transfer"].get("target_path")
        evidence["released_surface_codes"] = {a:arms[a]["surface_codes"] for a in thist}
    aligned = ep["slots"]["blind_aligned"]
    detail = f"slots {aligned['prediction']} / official {aligned['official_components']}"
    if eid == "G0-040":
        detail += f", attaining cells {evidence['cells_from_proved_overlap_and_public_margins']}"
    elif eid == "G0-023":
        detail += ", " + (", ".join(f"{name} {v['status']}" for name,v in evidence['live_traps'].items())
                          or "no live mutation proof")
    elif eid == "G0-032":
        detail += ", " + str(evidence["omission_probe"].get("live_rejection",{}).get("reason") or
                             evidence["omission_probe"].get("reason",""))
    elif eid == "G0-036":
        detail += f", terminal probe {proof.status}, frozen SimGate {arms[SIM]['work_status']}"
    elif eid == "G0-026":
        detail += ", cache math " + row["baseline_math"]["status"]
    elif not ep["anchor_pinned"]:
        detail += ", historical arms return cache" if checks["historical_cache_identity"] else ", historical fallback failed"
    elif obs:
        detail += ", observed quote " + ("licensed" if evidence.get("licensed_quotes") else "see surface audit")
    return {"purpose":CONTROL_PURPOSE[eid],"detail":detail,"condition":ep["condition"],"episode_id":eid,"target":ep["target"],
            "anchor":ep["anchor"],"transfer":ep["transfer"],"operation":ep["transfer_operation"],
            "transfer_reason":ep["transfer_reason"], "always":arms[ALWAYS]["decision"],"full":arms[FULL]["decision"],
            "score":ep["score"],"ordered_slots":ep["slots"]["blind_aligned"],"checks":checks,"evidence":evidence,
            "measured_checks_passed":all(checks.values())}


def _ratio(r):
    return f"{r['count']}/{r['denominator']}"


def format_summary(s):
    seal = s["seals"]
    ver = s["verification"]
    usage = ver["ledger"]
    panel = s["stage_b2"]
    lines = ["# Stage B1 generation seal", "",
        f"Sealed **{seal['episodes']} episode-conditions and {seal['releases']} released hints**. "
        f"The release manifest SHA-256 is `{seal['release_sha256_manifest_sha256']}`. "
        "Stage B1 made zero blinded judge requests.", "",
        f"The generation freeze SHA-256 is `{seal['generation_freeze_sha256']}`. "
        f"SQLite integrity returned `{usage['sqlite_integrity']}` in `{usage['journal_mode']}` mode. "
        f"The ledger contains {usage['attempts']} generation attempts, {usage['http_400']} HTTP 400 responses "
        f"and {usage['attempts_without_token_usage']} attempts without token metering.", "",
        f"Provider usage was {usage['metered_prompt_tokens']:,} input and {usage['metered_completion_tokens']:,} completion "
        f"tokens, for **{usage['metered_total_tokens']:,} metered tokens**. The completion count includes "
        f"{usage['metered_reasoning_tokens']:,} reported reasoning tokens.", "",
        f"All {seal['byte_identical_abstentions']}/{seal['abstentions']} abstentions match the cache. "
        f"{seal['cached_b_identities']} Cached_b and {seal['simgate_identities']} SimGate releases match the frozen bytes. "
        "Deterministic findings on these immutable comparators are retained.", "",
        "## Offline verification", "", "| Suite | Exact pytest result |","|---|---|"]
    for suite,data in s["offline_tests"].items():
        lines.append(f"| {suite} | {data['output'].strip().splitlines()[-1]} |")
    lines.extend(["", "## Deterministic funnel", "",
        "All cohort rates include episodes missing a pinned anchor. The pinned and jointly aligned denominators "
        "are shown separately.", "",
        "| Condition | N | Target aligned | Anchor aligned | Anchor aligned / pinned | Both aligned | Transfer verified | Transfer / both aligned | Normalized target | Normalized transfer |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for cond,v in s["funnels"].items():
        vals=[_ratio(v[k]) for k in ("target_alignment","anchor_alignment","anchor_alignment_if_pinned",
              "both_aligned","transfer_verified","transfer_if_both_aligned","normalized_target_alignment","normalized_transfer_pass")]
        lines.append("| "+" | ".join([cond,str(v["n"]),*vals])+" |")
    lines += ["", "| Condition | Arm | Edits | Abstentions | Released work flags | Released whole-text flags | Recorded candidate attempts | Candidate rejects, work / surface / other |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for cond,v in s["funnels"].items():
        for arm,a in v["arms"].items():
            rej=a["candidate_rejections"]
            lines.append(f"| {cond} | {arm.removeprefix('VCEG_v3_')} | {_ratio(a['emissions'])} | {a['abstentions']} | "
                         f"{a['released_work_blocks']} | {a['released_whole_text_blocks']} | {a['recorded_candidate_attempts']} | "
                         f"{rej['work_left']} / {rej['whole_text']} / {rej['other']} |")
    lines += ["", "Released flags describe the exact bytes sent forward, including inherited cache faults and unscreened SimGate. "
              "Candidate rejection counts use the first recorded failing stage per attempted draft. "
              "AlwaysVerified owns its candidate attempts shared with Full. Unattempted arms have zero candidate attempts.",
              "", "## Ordered official slot accuracy", "",
              "The reporting join verified both full-cohort seal files before reading the frozen key. Whole-item accuracy "
              "requires every slot in the requested order with exact numeric or frozen choice-label equivalence. "
              "Unavailable predictions count as misses on the full-cohort denominator. Observed-work rows are independent "
              "condition runs on 12 targets also present in the 40-target cohort.", "",
              "| Condition | Prediction | Correct / cohort | Correct / available | Matching slots / official slots |",
              "|---|---|---:|---:|---:|"]
    for cond,v in s["funnels"].items():
        for k,a in v["slots"].items():
            lines.append(f"| {cond} | {k} | {_ratio(a['correct_over_all'])} | {_ratio(a['correct_if_available'])} | {_ratio(a['components_over_all'])} |")
    lines += ["", "## Decisive controls", "",
              "The control rows describe the registered deterministic checks on each measured condition. "
              "The JSON includes solver status, ordered slot values, probe failures and comparator flags. "
              "A missing live proof leaves its corresponding check unmet.", "",
              "| Episode | Condition | Target / anchor | Transfer | Always / Full | Score | Concrete checks unmet | Observation |",
              "|---|---|---|---|---|---:|---|---|"]
    for ctrl in s["controls"]:
        misses = [k for k,v in ctrl["checks"].items() if not v]
        lines.append(f"| {ctrl['episode_id']} | {ctrl['condition']} | {ctrl['target']} / {ctrl['anchor']} | "
                     f"{ctrl['transfer']} {ctrl['operation'] or ''} | {ctrl['always']} / {ctrl['full']} | "
                     f"{ctrl['score']} | {', '.join(misses) or 'none'} | {ctrl['detail']} |")
    lines += ["", "## Stage B2 workload", "",
              f"Each of the two providers has {panel['unique_standalone']} unique standalone tasks, "
              f"{panel['unique_pairwise_vs_cached_b']} unique pairs against Cached_b and {panel['direct_full_vs_r']} "
              f"direct Full–NoHistory pairs. Total **{panel['unique_tasks']} unique tasks, "
              f"{panel['total_provider_tasks']} provider judgments**. Identical released text within an episode-condition "
              "shares a judgment under the locked panel protocol.", "",
              "The machine-readable summary contains all per-episode slot comparisons, release hashes, "
              "guard verdicts, token usage and control evidence."]
    return ("\n".join(lines)+"\n").encode("utf-8")


def write_audit(folder, rows, items, verification):
    from .b1_seal import postseal_official, stage_b2_workload, verify_full_seals
    folder = Path(folder)
    seal = verify_full_seals(folder, rows, items)
    require(not verification["panel_complete"] and verification["panel_jobs_complete"] == 0,
            "Unexpected panel completion during generation-only audit")
    official, key_sha = postseal_official(folder, rows, items)
    design = {cond:sorted(e for c,e in items if c==cond) for cond in ("outcome_only","observed_work")}
    _, frozen, _ = frozen_inputs(read(PROTOCOL), design)
    episodes, controls = [], []
    for row in sorted(rows,key=row_key):
        key = row_key(row)
        ep = episode(row, items[key], frozen[key], official[key])
        episodes.append(ep)
        if row["episode_id"] in CONTROL_PURPOSE:
            controls.append(control(row, ep, items[key]))
    summary = {"stage":"B1", "seals":seal, "verification":verification, "offline_tests":read(folder/"offline_tests.json"),
               "judge_requests":0, "official_join":{"key_sha256":key_sha, "after_verified_full_seals":True},
               "stage_b2":stage_b2_workload(rows), "episodes":episodes,
               "funnels":{c:funnel([e for e in episodes if e["condition"]==c]) for c in design},
               "controls":controls}
    write(folder/"deterministic_audit_summary.json", summary, immutable=True)
    write(folder/"GENERATION_SEAL_SUMMARY.md", format_summary(summary), immutable=True)
    return summary
