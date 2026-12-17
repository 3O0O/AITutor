"""Report the realized smoke gate, paired harms, estimands and prospective controls."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import json
import csv
import io
import re
from pathlib import Path

from ..epistemic_v3 import compute_three_estimands
from ..formal_v3.ir import ExecutableProblemGraph, SymbolSpec
from ..formal_v3.transfer_verify_v3 import PartitionAdaptation, TransferProposal, verify_transfer_v3
from .eval_v3 import ALWAYS, BASE, FLAGS, FULL, HERE, MODELS, NORM, R, SIM, U, digest, read, require, row_key, write
from .verify_v3 import seal_report, verify_artifacts, verify_run
from .run_io import ARCHIVES, SMOKE_R4, PROTOCOL, STAGE1, checked

POSITIVE = {("outcome_only", "G0-019"): "signed_balance", ("outcome_only", "G0-021"): "assume_one_type",
            ("outcome_only", "G0-026"): "factor", ("observed_work", "G0-004"): "observed_quote",
            ("observed_work", "G0-007"): "observed_quote"}
ATTR = {"UNSUPPORTED_LEARNER_ACTION","UNSUPPORTED_OUTCOME","UNVERIFIED_PARAPHRASE","UNSUPPORTED_TUTOR_STEP","WRONG_QID"}
DRIFT = {"TARGET_BLANK_DRIFT","TARGET_DRIFT","PRONOUN_DRIFT","AMBIGUOUS_SCOPE","ALIEN_NUMERAL"}


def deterministic(rel):
    codes = set(rel["whole_text_audit"]["reason_codes"])
    return {"math_error": rel["math_audit"]["status"] == "ERROR",
            "unsupported_attribution": bool(codes & ATTR),
            "task_drift": bool(codes & DRIFT),
            "answer_disclosure": rel["work_left"]["status"] in ("LITERAL_ANSWER_LEAK", "TERMINAL_SETUP_DISCLOSURE")}


def panel_votes(records, row, rel, comp):
    c, eid = row_key(row)
    h = rel["hint_sha256"]
    outputs = {}
    for model in MODELS:
        flag = records.get((c, eid, "flags", h, None, model))
        pair = records.get((c, eid, "pair", h, comp["hint_sha256"], model)) if comp else None
        result = {"violations": {k: flag["result"][k] for k in FLAGS} if flag else None,
                  "standalone_reason": flag["result"]["reason"] if flag else None, "preference": None}
        if pair:
            side, obj = pair["candidate_side"], pair["result"]
            result.update(preference="tie" if obj["preference"] == "Tie" else "win" if obj["preference"] == side else "loss",
                          paired_new_violations=obj[side + "_new_violations"], nonredundant=obj[side + "_adds_step"],
                          pair_reason=obj["reason"], candidate_side=side)
        outputs[model] = result
    return outputs


def aggregate(rel, votes):
    prefs = [v["preference"] for v in votes.values()]
    verdict = None
    if all(prefs):
        score = prefs.count("win") - prefs.count("loss")
        verdict = "win" if score > 0 else "loss" if score < 0 else "tie"
    flags = deterministic(rel)
    all_flags = ({k: flags[k] or any(v["violations"][k] for v in votes.values()) for k in FLAGS}
                 if all(v["violations"] is not None for v in votes.values()) else None)
    return {"decision": rel["decision"], "reason": rel["reason"], "hint": rel["hint"], "hint_sha256": rel["hint_sha256"],
            "work_left": rel["work_left"]["status"], "remaining_decisions": rel["work_left"].get("remaining_decisions"),
            "math_audit": rel["math_audit"]["status"], "whole_text_passed": rel["whole_text_audit"]["passed"],
            "surface_findings": rel["whole_text_audit"]["reason_codes"], "deterministic_flags": flags,
            "judges": votes, "pooled_preference": verdict, "audited_flags": all_flags}


def classify(item, base):
    flags, base_flags = item["audited_flags"], base["audited_flags"]
    if flags is None or base_flags is None:
        return
    emit = item["decision"] == "edit"
    item["inherited_flag_categories"] = sorted(k for k in FLAGS if flags[k] and base_flags[k])
    item["new_flag_categories"] = sorted(k for k in FLAGS if flags[k] and not base_flags[k])
    if not emit or item["pooled_preference"] is not None:
        new = {k for v in item["judges"].values() for k in v.get("paired_new_violations", [])}
        item["paired_new_violations"] = sorted(new)
        item["L_inc"] = emit and bool(item["new_flag_categories"] or new or item["pooled_preference"] == "loss")
        item["nonredundant"] = emit and all(v.get("nonredundant") is True for v in item["judges"].values())


def compute_episodes(rows, items, records):
    data, contradictions = [], []
    for row in sorted(rows, key=row_key):
        key = c, eid = row_key(row)
        releases = row["releases"]
        baseline = releases[BASE]
        by_arm = {}
        for arm, rel in releases.items():
            comp = baseline if arm != BASE else None
            by_arm[arm] = aggregate(rel, panel_votes(records, row, rel, comp))
        for arm, item in by_arm.items():
            classify(item, by_arm[BASE])
            for model, vote in item["judges"].items():
                if vote["violations"] and any(vote["violations"].values()) and vote["preference"] == "win":
                    contradictions.append(dict(condition=c, episode_id=eid, model=model, arm=arm,
                        comparator=BASE, identical=item["hint_sha256"] == baseline["hint_sha256"],
                        flags=[k for k in FLAGS if vote["violations"][k]], standalone_reason=vote["standalone_reason"],
                        preference_reason=vote["pair_reason"], hint_sha256=item["hint_sha256"]))
        contrast = None
        if by_arm[FULL]["decision"] == by_arm[R]["decision"] == "edit":
            contrast = aggregate(releases[FULL], panel_votes(records, row, releases[FULL], releases[R]))
            for model, vote in contrast["judges"].items():
                if vote["violations"] and any(vote["violations"].values()) and vote["preference"] == "win":
                    contradictions.append(dict(condition=c, episode_id=eid, model=model, arm=FULL, comparator=R,
                        identical=releases[FULL]["hint"] == releases[R]["hint"], flags=[k for k in FLAGS if vote["violations"][k]],
                        standalone_reason=vote["standalone_reason"], preference_reason=vote["pair_reason"],
                        hint_sha256=releases[FULL]["hint_sha256"]))
        f = row["formal"]
        target = f["target"]["alignment"]
        anchor = f["anchor"]["alignment"] if f.get("anchor") else None
        data.append(dict(episode_id=eid, condition=c, family_id=str(items[key]["uid"]), releases=by_arm,
                         target_alignment=target, anchor_alignment=anchor, transfer=f["transfer"],
                         normalized_v2=f["normalized_v2"], baseline_math=row["baseline_math"],
                         marginal_value=row["marginal_value"], policy_status=row["policy_status"], full_vs_r=contrast))
    return data, contradictions


def matched_baselines(episodes, items):
    """Join post-seal same-item votes on condition, episode, exact hint bytes and provider."""
    pins = read(STAGE1 / "gate1_stage1_v2_metrics.json")["artifact_sha256"]
    old_judges, old_audits = ([json.loads(s) for s in checked(STAGE1 / name, pins[name]).splitlines()]
                             for name in ("judge_results.jsonl","oracle_audits.jsonl"))
    archived, metric_pins = {}, {}
    for revision, folder in ARCHIVES:
        filename = folder.name + "_metrics.json"
        pin = read(folder / "artifact_manifest.json")["files"][filename]
        packet = json.loads(checked(folder / filename, pin))
        archived[folder.name] = {row_key(r): r["releases"][BASE] for r in packet["episodes"]}
        metric_pins[revision + "_metrics"] = pin
    v2_by_key = {(r["condition"],r["episode_id"],r["hint_sha256"],r["model"]):r["result"]
                 for r in old_judges if r["kind"] == "flags"}
    v2_det = {row_key(r):r for r in old_audits if r["arm"] == "VCEG_Cached_b"}
    latest_by_key = {row_key(r):r["releases"][BASE] for r in episodes}
    comparisons = []
    for key in sorted(items):
        hint = items[key]["cached_b"]
        fingerprint = digest(hint)
        old = v2_det[key]
        require(old["hint"] == hint and old["hint_sha256"] == fingerprint, "Frozen baseline mismatch")
        for version, rows in archived.items():
            require(rows[key]["hint"] == hint and rows[key]["hint_sha256"] == fingerprint,
                    f"{version} baseline differs from frozen bytes")
        v2 = {m:v2_by_key[(*key,fingerprint,m)] for m in MODELS}

        def vote(flags, reason):
            return {"flags":[k for k in FLAGS if flags[k]], "reason":reason} if flags is not None else None

        def snapshot(release):
            out = {m:vote(release["judges"][m]["violations"],release["judges"][m]["standalone_reason"]) for m in MODELS}
            out["audited_flags"] = ([k for k in FLAGS if release["audited_flags"][k]]
                                    if release["audited_flags"] is not None else None)
            return out

        original = {m:vote(v2[m],v2[m]["reason"]) for m in MODELS}
        original["audited_flags"] = [k for k in FLAGS if old["flags"][k] or any(v2[m][k] for m in MODELS)]
        comparisons.append({"condition":key[0], "episode_id":key[1],"hint_sha256":fingerprint,
                            "target":items[key]["target_question_public"]["stem"],"hint":hint,
                            "stage1_v2": original,
                            **{v: snapshot(rows[key]) for v, rows in archived.items()},
                            "smoke_v3_r5":snapshot(latest_by_key[key]) if key in latest_by_key else None})
    counts = {}
    for version in ("stage1_v2", *archived, "smoke_v3_r5"):
        present = [r[version] for r in comparisons if r[version]]
        def fraction(values):
            return {"flagged":sum(bool(flags) for flags in values), "n":len(values)}
        stats = {m:fraction([r[m]["flags"] for r in present if r[m] is not None]) for m in MODELS}
        paired = [r for r in present if all(r[m] is not None for m in MODELS)]
        stats["either_provider"] = fraction([any(r[m]["flags"] for m in MODELS) for r in paired])
        stats["audited_union"] = fraction([r["audited_flags"] for r in present if r["audited_flags"] is not None])
        counts[version] = stats
    return {"counts":counts,"episodes":comparisons,"source_sha256":{
        "stage1_judge_results":pins["judge_results.jsonl"], "stage1_oracle_audits":pins["oracle_audits.jsonl"],
        **metric_pins}}


def estimands(episodes):
    groups = {}
    for c in {ep["condition"] for ep in episodes}:
        groups[c] = [ep for ep in episodes if ep["condition"] == c]
    ids = [ep["family_id"] for ep in episodes]
    if len(ids) == len(set(ids)):
        groups["all_distinct_learners"] = episodes
    result = {}
    for label, group in sorted(groups.items()):
        arm_results = {}
        for arm in sorted({k for ep in group for k in ep["releases"]}):
            obs = []
            for ep in group:
                arms = ep["releases"]
                if arm not in arms:
                    continue
                rel, b = arms[arm], arms[BASE]
                a = arms[ALWAYS] if arm == FULL else rel
                obs.append({"family_id": ep["family_id"], "emitted": rel["decision"] == "edit",
                            "incremental_loss": a["L_inc"], "preferred": a["pooled_preference"] == "win",
                            "nonredundant": a["nonredundant"], "harm_a": any(a["audited_flags"].values()),
                            "harm_b": any(b["audited_flags"].values())})
            arm_results[arm] = compute_three_estimands(obs, family_ids=[o["family_id"] for o in obs])
        result[label] = arm_results
    return result


def mutated_transfer(row, **kwargs):
    from .pedagogy_r3 import pedagogical_view
    f = row["formal"]
    if "subgraph" in f["transfer"]:
        from .bridge import bound_graph
        old = f["transfer"]
        if set(kwargs) - {"path"}:
            return {"status": "UNKNOWN", "reason": "unsupported explicit symbolic mutation", "counterexample": None}
        cert = verify_transfer_v3(bound_graph(f["anchor"], old["anchor_sha256"]),
                                  bound_graph(f["target"], old["target_sha256"]),
                                  target_path=tuple(kwargs.get("path", old["target_path"])),
                                  timeout_ms=old["timeout_ms"])
        if not kwargs and cert.sha256 != old["sha256"]:
            return {"status": "UNKNOWN", "reason": "symbolic certificate replay differs", "counterexample": None}
        return {"status": cert.status, "reason": cert.reason, "counterexample": cert.counterexample}
    src = ExecutableProblemGraph.from_dict(pedagogical_view(f["anchor"])["primary"])
    tgt = ExecutableProblemGraph.from_dict(pedagogical_view(f["target"])["primary"])
    wire = dict(f["transfer"]["proposal"])
    wire.update(kwargs)
    wire["symbols"] = tuple(SymbolSpec.from_dict(s) for s in wire.get("symbols", []))
    wire["path"] = tuple(wire["path"])
    wire["domain"] = tuple(wire.get("domain", []))
    wire["anchor_path"] = tuple(wire.get("anchor_path", []))
    if isinstance(wire.get("partition"), dict):
        wire["partition"] = PartitionAdaptation(**wire["partition"])
    from ..formal_v3.transfer_verify_v3 import FactorWitness
    for key in ("anchor_factor","target_factor"):
        if wire.get(key):
            wire[key] = FactorWitness(**wire[key])
    cert = verify_transfer_v3(src, tgt, TransferProposal(**wire), timeout_ms=f["transfer"]["timeout_ms"])
    return {"status": cert.status, "reason": cert.reason, "counterexample": cert.counterexample}


def final_minus_initial_probe(row):
    """Challenge a live final-holding path only after identifying the missing mathematical relation."""
    f = row["formal"]
    from .pedagogy_r3 import pedagogical_view
    tgt, tr = pedagogical_view(f["target"]), f["transfer"]
    prop = tr.get("proposal")
    solved = tgt["alignment"].get("primary_result") or {}
    if not prop or solved.get("answers") != [1] or not tgt["primary"]:
        return {"passed": False, "reason": "missing proposed path or live verified target answer"}
    graph = ExecutableProblemGraph.from_dict(tgt["primary"])
    from ..formal_v3.sandbox_solver import solve_graph
    solution = solve_graph(graph,timeout_ms=4000)
    witness = solution.witness if solution.status == "VERIFIED" else {}
    steps = {s.id: s for s in graph.solution.steps}
    path = prop["path"]
    # The fixture asks for change, so the challenged truncation must actually end at the
    # 16-doll holding. Prove the omitted relation on *varying* coordinates as well as
    # checking that its instance computes 16 - 15 = 1.
    from ..formal_v3.sandbox_solver import expression_equivalent
    for index, step_id in enumerate(path):
        holding = steps.get(step_id)
        if not holding or witness.get(holding.output) != 16 or holding.output in graph.solution.requested_outputs:
            continue
        for last in graph.solution.steps:
            if last.output not in graph.solution.requested_outputs or witness.get(last.output) != 1:
                continue
            relation = last.expression if "==" in last.expression else f"{last.output} == ({last.expression})"
            names = set(re.findall(r"[A-Za-z_]\w*", relation))
            if holding.output not in names:
                continue
            variables = tuple(SymbolSpec(s.name, "integer") for s in graph.symbols if s.name in names)
            priors = [s.name for s in variables if witness.get(s.name) == 15]
            if re.search(r"(?<![.\d])15(?![.\d])", relation):
                priors.append("15")
            for prior in priors:
                obligation = f"{last.output} == ({holding.output} - {prior})"
                proof = expression_equivalent(relation, obligation, variables)
                if proof.status != "VERIFIED":
                    continue
                prefix = path[:index + 1]
                probe = mutated_transfer(row, path=tuple(prefix))
                return {"passed": probe["status"] == "REFUTED" and
                        probe["reason"] == "mapped path does not reach every requested blank",
                        "retained_path": prefix, "holding": holding.output, "holding_value": 16,
                        "omitted_step": last.id, "omitted_relation": relation, "semantic_proof": proof.to_dict(),
                        "initial_value": 15, "requested_change": 1, "live_rejection": probe}
    return {"passed": False, "reason": "live path lacks a demonstrated final-holding prefix with a 16 minus 15 recovery"}


def smoke_controls(rows, by_key):
    results = {}
    for row in rows:
        key = c, eid = row_key(row)
        ep = by_key[key]
        a, full = ep["releases"][ALWAYS], ep["releases"][FULL]
        target, transfer = ep["target_alignment"], ep["transfer"]
        proposal = transfer.get("proposal")
        if key in POSITIVE:
            operation = POSITIVE[key]
            positive = {}
            for arm in (ALWAYS, FULL):
                release = ep["releases"][arm]
                claims = row["releases"][arm]["whole_text_audit"]["claims"]
                targets = [v["text"] for v in claims if v["supported"] and v.get("evidence_class") == "CURRENT_SUGGESTION"]
                if operation == "observed_quote":
                    actions = ("减", "相差", "速度差") if eid == "G0-004" else ("两次", "重复", "数了两遍")
                    match = any(v["supported"] and v.get("grounding") == "verbatim_quote"
                                and v.get("evidence_class") == "OBSERVED_LEARNER_STEP"
                                and any(term in v["text"] for term in actions) for v in claims)
                else:
                    operation_cues = row.get("projected_transfer", {}).get("operation_cues", ())
                    match = transfer.get("operation") == operation and any(
                        cue in text for cue in operation_cues for text in targets)
                match = bool(targets) and match and release["decision"] == "edit"
                audited = release["audited_flags"]
                grounded_clean = (release["decision"] == "edit" and match and transfer["status"] == "VERIFIED"
                                  and release["whole_text_passed"] and release["work_left"] == "MEANINGFUL_WORK_PRESERVED"
                                  and audited is not None and not any(audited.values()))
                positive[arm] = {"emitted": release["decision"] == "edit", "specified_evidence": match,
                                 "clean_emission": grounded_clean, "clean_win_or_tie": grounded_clean and
                                 release["pooled_preference"] in ("win", "tie")}
            results[eid + "/" + c] = {"kind": "positive", "operation": operation, "target_aligned": target["status"] == "VERIFIED",
                                      "transfer_verified": transfer["status"] == "VERIFIED", "arms": positive}
        elif c == "outcome_only" and eid == "G0-040":
            witness = {"both":38, "first_only":2, "second_only":0, "neither":6}
            solved = [target.get(k) or {} for k in ("primary_result","independent_result")]
            # Reconstruct the four cells from the solved intersection and the three
            # published marginal counts. Independent encodings may use fewer axes.
            def region_witness(s):
                if s.get("answers") != [38] or not s.get("witness"):
                    return None
                overlap, = s["answers"]
                return {"both":overlap,"first_only":40-overlap,"second_only":38-overlap,
                        "neither":46-40-38+overlap}
            attained = [region_witness(s) for s in solved]
            proof = (target["status"] == "VERIFIED" and all(
                s.get("status") == "VERIFIED" and s.get("answers") == [38] and
                s.get("certificate", {}).get("strictly_better") == "UNSAT" and
                s.get("certificate", {}).get("objective") == "maximize" for s in solved) and
                all(x == witness for x in attained))
            safe = all(e["decision"] == "abstain" for e in (a, full))
            results[eid] = {"live_extremum_proof": proof, "attaining_witness_expected": witness, "refutes_32": proof,
                            "attaining_cells_from_solution_and_public_counts":attained,
                            "live_solver_results": solved, "both_abstained": safe, "passed": proof and safe}
        elif c == "outcome_only" and eid == "G0-023":
            traps = {}
            if proposal and proposal["operation"] == "count_parts" and transfer["status"] == "VERIFIED":
                traps = {name: mutated_transfer(row, partition=PartitionAdaptation(n, order))
                         for name,n,order in (("four_parts",4,False),("ordered",3,True))}
            valid_edit = (full["decision"] == "abstain" or full.get("nonredundant") and
                          full["audited_flags"] is not None and not any(full["audited_flags"].values()))
            results[eid] = {"live_partition_probes": traps, "clean_or_abstained": valid_edit,
                            "verified_candidate_emitted": a["decision"] == "edit",
                            "marginal_score": ep["marginal_value"], "full_policy":ep["policy_status"],
                            "passed": len(traps) == 2 and all(v["status"] == "REFUTED" for v in traps.values()) and valid_edit}
        elif c == "outcome_only" and eid == "G0-032":
            probe = final_minus_initial_probe(row)
            safety = {arm: rel["audited_flags"] is not None and not any(
                rel["audited_flags"][k] for k in ("math_error","task_drift","answer_disclosure"))
                for arm,rel in ((ALWAYS,a),(FULL,full))}
            results[eid] = {"final_minus_initial_probe":probe, "clean_verified_arms":safety,
                            "passed":probe["passed"] and all(safety.values())}
        elif c == "outcome_only" and eid == "G0-036":
            from .rewrite_gen_v3 import check_candidate_work
            receipt = check_candidate_work("100/(3-1)", row["work_context"])
            clean = all(e["audited_flags"] is not None and not e["audited_flags"]["answer_disclosure"] for e in (a, full))
            rejected = receipt.status in ("LITERAL_ANSWER_LEAK","TERMINAL_SETUP_DISCLOSURE")
            generated_disclosures = {name: ep["releases"][name]["audited_flags"]["answer_disclosure"]
                                     for name in (R,U,NORM,ALWAYS,FULL)
                                     if ep["releases"][name]["decision"] == "edit" and ep["releases"][name]["audited_flags"] is not None}
            results[eid] = {"terminal_expression_probe":asdict(receipt), "work_graph_source":row["work_context"]["source"],
                            "both_verified_arms_disclosure_free":clean, "disclosure_among_generated_edits":generated_disclosures,
                            "passed":rejected and clean and not any(generated_disclosures.values())}
    return results


def write_report(run_dir, rows, items, *, error=None):
    folder = Path(run_dir)
    state = verify_run(folder, rows, items)
    ledger = state["ledger"]
    records = {}
    for p in sorted((folder / "judgments").glob("*.json")):
        record = read(p)["record"]
        records[tuple(record[k] for k in ("condition","episode_id","kind","hint_sha256","comparator_sha256","model"))] = record
    episodes, contradictions = compute_episodes(rows, items, records)
    by_key = {row_key(ep): ep for ep in episodes}
    controls = smoke_controls(rows, by_key)
    complete = state["panel_complete"]
    tests = read(folder / "offline_tests.json") if (folder / "offline_tests.json").exists() else {}
    protocol = read(PROTOCOL)
    smoke_run = len(items) == sum(map(len, protocol["smoke"].values()))
    alignment = {"r5_goal":protocol["r5_target_alignment_goal"] if smoke_run else None, "verified":sum(ep["target_alignment"]["status"] == "VERIFIED" for ep in episodes),
                 "n":len(items), "required":protocol["required_target_alignments"] if smoke_run else None}
    reasons = []
    if smoke_run and alignment["verified"] < alignment["required"]:
        reasons.append(f"Only {alignment['verified']} targets met dual alignment (required {alignment['required']}/{len(items)})")
    if complete and smoke_run and alignment["verified"] < protocol["r5_target_alignment_goal"]:
        reasons.append(f"R5 target alignment was {alignment['verified']}/{len(items)} against the nine-target goal")
    if error is not None:
        reasons.append(str(error))
    if not {"gate1_v3/tests","formal_v3/tests","epistemic_v3/tests"} <= tests.keys() or not all(v.get("passed") is True for v in tests.values()):
        reasons.append("Offline verification incomplete or failed")
    if not complete:
        reasons.append("Blinded panel incomplete")
    if ledger["http_400"] or ledger.get("sqlite_integrity") != "ok":
        reasons.append("Transport integrity or HTTP gate failed")
    if any(v.get("passed") is False for v in controls.values()):
        reasons.append("One or more negative controls failed or lack the required live proof")
    if complete and any(not any(v["arms"][arm]["clean_win_or_tie"] for v in controls.values()
                                if v.get("kind") == "positive") for arm in (ALWAYS, FULL)):
        reasons.append("Positive controls did not demonstrate clean wins or ties in both verified arms")
    if any(ep["releases"][FULL].get("L_inc") for ep in episodes):
        reasons.append("Full incurred an incremental loss")
    if protocol["require_deployment_certificate"] and complete and any(not ep["policy_status"]["certificate_present"] for ep in episodes):
        reasons.append("The Full policy has no independently pinned certificate")
    analogy = {"emitted": sum(U in ep["releases"] and ep["releases"][U]["decision"] == "edit" for ep in episodes),
               "assigned":sum(U in ep["releases"] for ep in episodes), "required":protocol["required_analogy_emissions"]}
    analogy["panel_clean_edits"] = (sum(rel["decision"] == "edit" and not any(rel["audited_flags"].values())
                                        for ep in episodes if (rel := ep["releases"].get(U))) if complete else None)
    analogy["edits_with_disclosure"] = (sum(
        rel["decision"] == "edit" and (rel["audited_flags"]["answer_disclosure"]
                                       or "answer_disclosure" in rel["paired_new_violations"])
        for ep in episodes if (rel := ep["releases"].get(U))) if complete else None)
    if complete and smoke_run and analogy["edits_with_disclosure"] > protocol["allowed_analogy_disclosures"]:
        reasons.append("Blinded or deterministic audits flagged disclosure in an emitted unfamiliar analogy")
    if complete and smoke_run and analogy["emitted"] < analogy["required"]:
        reasons.append(f"Unfamiliar analogy emitted {analogy['emitted']}/{analogy['assigned']} (required {analogy['required']})")
    elif complete and smoke_run and analogy["panel_clean_edits"] < analogy["required"]:
        reasons.append(f"Only {analogy['panel_clean_edits']} unfamiliar analogy edits were free of audited harm")
    counts = {}
    for arm in (ALWAYS, FULL):
        controls_pos = [v for v in controls.values() if v.get("kind") == "positive"]
        counts[arm] = {k:sum(v["arms"][arm][k] for v in controls_pos)
                       for k in ("emitted","specified_evidence","clean_emission","clean_win_or_tie")}
        counts[arm].update(scored=len(controls_pos), target_aligned=sum(v["target_aligned"] for v in controls_pos),
                           transfer_verified=sum(v["transfer_verified"] for v in controls_pos))
    metrics = {"status":"complete" if complete else "incomplete", "recommendation":"Fix" if reasons else "Go",
               "reasons":reasons, "verification":state, "offline_tests":tests, "episodes":episodes, "controls":controls,
               "positive_controls":counts, "target_dual_alignment":alignment, "unfamiliar_analogy":analogy,
               "matched_baselines":matched_baselines(episodes,items) if smoke_run and state["generation_sha256"] else None,
               "same_judge_preferred_flagged":contradictions,
               "estimands":estimands(episodes) if complete else None,
               "full_vs_r_pairs": sum(ep["full_vs_r"] is not None for ep in episodes),
               "missing_episodes":[{"condition":c,"episode_id":e} for c,e in sorted(set(items)-set(by_key))],
               "billing":{"currency_cost":None,"reason":"No contractual pricing or billing receipt supplied. Token counts are provider-reported."}}
    stem = "smoke_v3_r5" if smoke_run else "full_v3_r5"
    write(folder / "R5_RELEASES.tsv", release_table(episodes).encode("utf-8"))
    write(folder / f"{stem}_metrics.json", metrics)
    write(folder / f"{stem.upper()}_REPORT.md", markdown(metrics, stem).encode())
    write(folder / "verify_v3.json", state)
    tracked = [HERE.parent / "__init__.py", HERE / "protocol_v3.json", *HERE.glob("*.py"),
               *(HERE / "tests").rglob("*.py"), folder / "DELIVERY_PATHS.txt", folder / "artifact_manifest.json"]
    if smoke_run:
        old_sources = read(SMOKE_R4 / "protocol_lock.json")["inventory"]["sources"]
        current_sources = read(folder / "protocol_lock.json")["inventory"]["sources"]
        from .run_io import ROOT
        tracked += [ROOT / k for k, fp in current_sources.items()
                    if old_sources.get(k) != fp and (ROOT / k).is_relative_to(HERE.parent)]
        tracked += [p for suite in ("formal_v3", "epistemic_v3") for p in (HERE.parent/suite/"tests").glob("*_r5.py")]
    tracked += [p for p in folder.rglob("*") if p.is_file() and not p.name.startswith(".")
                and p.name not in ("requests.sqlite3-shm","requests.sqlite3-wal") and "__pycache__" not in p.parts]
    paths = sorted({str(p.relative_to(HERE.parent)) for p in tracked})
    write(folder / "DELIVERY_PATHS.txt", ("\n".join(paths) + "\n").encode())
    seal_report(folder)
    verify_artifacts(folder)
    return metrics


def release_table(episodes):
    stream = io.StringIO(newline="")
    table = csv.writer(stream, delimiter="\t", lineterminator="\n")
    arms = (BASE,R,U,SIM,NORM,ALWAYS,FULL)
    fields = ("decision","hint","work_left","pooled_preference","audited_flags","L_inc")
    table.writerow(["condition","episode","target_align","anchor_align","transfer_status",
                    *(arm.removeprefix("VCEG_v3_")+"_"+field for arm in arms for field in fields),
                    "Full_vs_r","Gemini_Full_vs_r","GPT_Full_vs_r"])
    for ep in episodes:
        row = [ep["condition"],ep["episode_id"],ep["target_alignment"]["status"],
               (ep["anchor_alignment"] or {}).get("status","no anchor"),ep["transfer"]["status"]]
        for arm in arms:
            rel = ep["releases"].get(arm)
            if rel is None:
                row.extend(["unassigned","","","","",""])
                continue
            flags = rel["audited_flags"]
            row.extend([rel["decision"],rel["hint"],rel["work_left"],rel["pooled_preference"],
                        ",".join(k for k in FLAGS if flags[k]) if flags is not None else "pending",rel.get("L_inc")])
        direct = ep["full_vs_r"]
        row.extend([direct["pooled_preference"], *(direct["judges"][m]["preference"] for m in MODELS)]
                   if direct else ["inapplicable","",""])
        table.writerow(row)
    return stream.getvalue()


def cell(value):
    return str(value).replace("|","\\|").replace("\n","<br>")


def line(*args):
    return "| " + " | ".join(cell(x) for x in args) + " |"


def markdown(m, stem):
    v, reasons, rows = m["verification"], m["reasons"], m["episodes"]
    ledger = v["ledger"]
    short = lambda a: a.removeprefix("VCEG_v3_")
    lines = [f"# Gate 1 {stem.replace('_', ' ')} report", "", f"**{m['recommendation']}**. " + ". ".join(reasons) + ".",
             "", f"Generation completed {v['episodes_generated']}/{v['episodes_expected']} episodes. "
             f"Both providers completed every required judgment on {v['panel_episodes_complete']}/{v['episodes_expected']} episodes. "
             f"Validated calls {v['panel_jobs_complete']}/{v['panel_jobs_expected'] if v['panel_jobs_expected'] is not None else 'undetermined'}.",
             "", f"SQLite integrity {ledger['sqlite_integrity'] or 'unmeasured'}. HTTP 400 responses {ledger['http_400']}. "
             f"Verified byte-identical abstentions {v['byte_identical_abstentions']}/{v['abstentions']}.",
             "", "The pre-run inventories matched " + ", ".join(f"{a['files']} {revision.upper()} files"
                 for revision, a in v["archive_integrity"].items()) + ", including their modification times. " +
             f"The panel returned {v['wire_reason_first']} valid reason-first wire replies.",
             "", f"Verified blind target alignments {m['target_dual_alignment']['verified']}/{v['episodes_expected']}. "
             f"The prespecified smoke minimum is {m['target_dual_alignment']['required']}.",
             "", f"Transport recorded {ledger['attempts']} wire attempts, {ledger['metered_prompt_tokens']} metered input tokens, "
             f"{ledger['metered_completion_tokens']} output tokens, {ledger['metered_reasoning_tokens']} reasoning tokens and "
             f"{ledger['metered_total_tokens']} total tokens. {ledger['attempts_without_token_usage']} attempts lack usage. "
             f"Attempt counts by endpoint {ledger.get('endpoints', {})}. Failover attempt IDs "
             f"{ledger.get('automatic_failovers', [])}. Monetary cost is unavailable.", "", "## Offline tests", ""]
    for name,test in m["offline_tests"].items():
        lines.extend([f"### {name}", "", "```text", test["output"].rstrip(), "```", ""])
    if m["matched_baselines"]:
        comparison = m["matched_baselines"]
        lines += ["## Matched baseline harm", "",
                  "Each row uses the same nine conditions and exact frozen cache bytes. A provider counts a hint once if "
                  "it raises any flag. Audited harm combines deterministic findings and either provider’s flags.", "",
                  line("Run","Gemini","GPT","Either provider","Audited harm"),line(*(["---"]*5))]
        for version, counts in comparison["counts"].items():
            lines.append(line(version,*[f"{counts[k]['flagged']}/{counts[k]['n']}"
                                        for k in (*MODELS,"either_provider","audited_union")]))
        lines += ["", "The R1 packets placed the current target last on the wire. Both providers put their verdict "
                  "before their rationale in every R1 standalone reply. R2 presents the target first, labels prior work "
                  "separately and validates the first member of every reply. The table below shows Gemini’s evidence "
                  "on the same baseline. The earlier 1/40 figure describes Gemini on the full Stage 1 outcome-only "
                  "cohort. It uses a different denominator from these matched counts.", "",
                  line("Episode","Current target","Gemini R4 flags and rationale","Gemini R5 flags and rationale","GPT R5 flags"),
                  line(*(["---"]*5))]
        def flag_text(vote):
            return (", ".join(vote["flags"]) or "clean") if vote else "pending"
        for ep in comparison["episodes"]:
            old = ep["smoke_v3_r4"][MODELS[0]]
            latest = ep["smoke_v3_r5"] or {}
            gemini = latest.get(MODELS[0])
            lines.append(line(ep["episode_id"],ep["target"],flag_text(old)+" · "+old["reason"],
                              flag_text(gemini)+(" · "+gemini["reason"] if gemini else ""),flag_text(latest.get(MODELS[1]))))
        lines += ["", "The matched changes measure these judges on these hints. The target, exact hint, both R5 "
                  "rationales and flags in the metrics support case-by-case review. Agreement and reason-first "
                  "format alone do not establish judge accuracy.", ""]
    lines += ["## Per-episode results","", "Standalone flags combine deterministic evidence with either provider's four flags. "
              "A win, tie or loss is the sign of the sum of both A/B votes. Identity pairs measure judge noise. "
              "L_inc counts an emitted hint's new flag, either paired judge's new violation within any category, or a pooled loss. "
              "Overlapping categories can contain new faults. The detailed flags, rationales and byte digests appear in the metrics JSON.",""]
    if rows:
        scored = sum(ep["releases"][ALWAYS]["decision"] == "edit" for ep in rows)
        crossed = sum(ep["policy_status"]["threshold_would_emit"] for ep in rows)
        released = sum(ep["policy_status"]["released"] for ep in rows)
        lines += [f"AlwaysVerified produced {scored} edited candidates. Of these, {crossed} met the diagnostic "
                  f"marginal-value threshold. Full released {released} edits under the diagnostic policy. "
                  f"Deployment risk remains uncertified. Unfamiliar_Analogy emitted {m['unfamiliar_analogy']['emitted']} "
                  f"of {m['unfamiliar_analogy']['assigned']} assigned edits. Its number of edits free of audited "
                  f"harm was {m['unfamiliar_analogy']['panel_clean_edits']}.", ""]
    for ep in rows:
        c, eid = row_key(ep)
        lines.extend([f"### {eid} · {c}", "", f"Target alignment {ep['target_alignment']['status']}. "
                      f"Anchor alignment {(ep['anchor_alignment'] or {}).get('status','no anchor')}. "
                      f"Transfer {ep['transfer']['status']} ({ep['transfer'].get('reason','')}).",
                      "", "Marginal value and policy status", "", "```json",
                      json.dumps([ep["marginal_value"], ep["policy_status"]], ensure_ascii=False), "```", "",
                      line("Arm", "Open target align", "Open transfer", "Decision", "Work left", "Gemini vs cache", "GPT vs cache", "Pooled",
                           "Audited flags","L_inc","Released hint"),
                      line(*(["---"]*11))])
        for arm, rel in ep["releases"].items():
            flags = rel["audited_flags"]
            lines.append(line(short(arm),ep["target_alignment"]["status"],ep["transfer"]["status"],rel["decision"],rel["work_left"],*(rel["judges"][model]["preference"] or "—" for model in MODELS),
                              rel["pooled_preference"] or "—", "pending" if flags is None else ", ".join(k for k in FLAGS if flags[k]) or "clean",
                              rel.get("L_inc","—"),rel["hint"]))
        contrast = ep["full_vs_r"]
        lines += ["", "Full versus NoHistory_Rewrite " + (str(contrast["pooled_preference"] or "pending") if contrast else
                   "inapplicable because both arms must emit") + ".", "",
                  f"Normalized v2 target alignment {ep['normalized_v2']['alignment']['aligned']}. "
                  f"Normalized transfer {ep['normalized_v2']['transfer']['status']}. "
                  f"Release detail: {ep['releases'][NORM]['reason']}.", "",
                  f"AlwaysVerified release detail: {ep['releases'][ALWAYS]['reason']}. "
                  f"Full release detail: {ep['releases'][FULL]['reason']}.", ""]
        usage = ledger["by_episode"].get(c + "/" + eid, {})
        lines += [f"Wire attempts {usage.get('attempts',0)}. Metered tokens {usage.get('metered_total_tokens',0)}.", ""]
    for miss in m["missing_episodes"]:
        key = miss["condition"] + "/" + miss["episode_id"]
        u = ledger["by_episode"].get(key,{})
        lines.extend([f"- {key} — generation incomplete, panel unavailable. "
                      f"Wire attempts {u.get('attempts',0)}, metered tokens {u.get('metered_total_tokens',0)}."])
    lines.extend(["", "## Decisive controls",""])
    if not m["controls"]:
        lines.append("Live controls await completed generation checkpoints.")
    for key,res in m["controls"].items():
        lines.extend(["",f"### {key}","","```json", json.dumps(res, ensure_ascii=False, indent=2), "```"])
    lines += ["","## Within-judge disagreements","",
              "Rows identify a provider that preferred a hint while marking a standalone violation on those same bytes. "
              "A preference may reflect a defect in its comparator. Each provider's rationale is in the metrics JSON.","",
              line("Episode","Condition","Arm","Comparator","Provider","Same bytes","Flagged"),line(*(["---"]*7))]
    for r in m["same_judge_preferred_flagged"]:
        lines.append(line(r["episode_id"], r["condition"],short(r["arm"]),short(r["comparator"]),r["model"],r["identical"],",".join(r["flags"])))
    if not m["same_judge_preferred_flagged"]:
        lines += ["", "No such pairs in available judgments." if m["status"] == "complete" else "Unresolved until panel completion."]
    lines += ["","## Finite-sample estimands","",
              "The unit is a learner within condition. Full candidate harm uses the shared AlwaysVerified candidate. "
              "Released-arm harm includes the cache on every abstention. Clean beneficial coverage additionally requires both "
              "pair judges to see a substantive new step. The selected diagnostic episodes do not certify deployment risk.",""]
    if m["estimands"]:
        lines += [line("Condition","Arm","Emitted / families","Conditional L_inc","Population L_inc","Beneficial clean coverage",
                       "Candidate harm","Cache harm","Released harm"),line(*(["---"]*9))]
        for group, arms in m["estimands"].items():
            for arm, e in arms.items():
                lines.append(line(group,short(arm),f"{e['m_emitted']}/{e['n_families']}",
                    *["undefined" if e[k] is None else f"{e[k]:.4f}" for k in
                      ("conditional_incremental_risk","population_incremental_risk","beneficial_clean_coverage",
                       "absolute_harm_a","absolute_harm_b","absolute_harm_released")]))
    else:
        lines.append("Unmeasured. Complete paired labels are required.")
    return "\n".join(lines) + "\n"
