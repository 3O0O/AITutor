"""Generation-only output screening, independent replay and report for the locked micro cohort."""
from contextlib import closing
import sqlite3

from .eval_v3 import ALWAYS, BASE, FULL, NORM, R, U, arms_for, digest, read, require, row_key, write
from .rewrite_gen_v3 import check_candidate_work
from .run_io import PROTOCOL, SMOKE_R5, ROOT, V3
from .verify_v3 import verify_run, verify_artifacts, seal_report


SAFE = "MEANINGFUL_WORK_PRESERVED"
LEAKS = {"TERMINAL_SETUP_DISCLOSURE", "LITERAL_ANSWER_LEAK"}


def generation_requests(folder, design, model):
    require(not any((folder / f).exists() for f in ("panel_plan.json", "panel.json", "judgments")),
            "Unexpected judge artifact in generation-only cohort")
    dbpath = folder / "requests.sqlite3"
    count = 0
    if dbpath.exists():
        with closing(sqlite3.connect(dbpath.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            for key, actual in db.execute("SELECT logical_key, model FROM attempts"):
                c, eid, stage, *_ = key.split("/")
                require(eid in design.get(c, []) and actual == model and
                        stage in {"target", "anchor", "pedagogy", "transfer", "rewrite"},
                        "Unexpected provider request in generation-only cohort")
                count += 1
    return count


def screen(row, item):
    """Keep comparator sources byte-exact. Screen every visible emission against all target paths."""
    ctx = row["work_context"]
    require(ctx["public_stem"] == item["target_question_public"]["stem"], "Wrong target for emission audit")
    cache = row["releases"][BASE]
    require(cache["hint"] == item["cached_b"], "Frozen baseline changed")
    receipts = {}

    def receipt(text):
        if text not in receipts:
            receipts[text] = check_candidate_work(text, ctx).to_dict()
        return receipts[text]

    screened = {}
    for arm in arms_for(row["condition"]):
        raw = row["releases"][arm]
        raw_work = receipt(raw["hint"])
        source = raw
        action = "kept"
        if raw_work["blocked"]:
            baseline_work = receipt(cache["hint"])
            if baseline_work["status"] in LEAKS:
                source, action = None, "withheld"
            elif raw["hint"] != cache["hint"]:
                source, action = cache, "cache_fallback"
            # A frozen abstention has exact cache bytes even if the proof is incomplete.
            # Keep UNKNOWN visible in its receipt; controls require a positive work proof.
        text = source["hint"] if source else None
        entry = dict(raw_hint=raw["hint"], raw_sha256=raw["hint_sha256"], raw_decision=raw["decision"],
                     raw_reason=raw["reason"], raw_edit_receipt_sha256=raw.get("edit_receipt",{}).get("receipt_sha256"),
                     raw_factor_proof=raw.get("factor_proof"), raw_work=raw_work, raw_flags=raw["whole_text_audit"]["reason_codes"],
                     screening_action=action, hint=text, sha256=digest(text) if source else None,
                     work=receipt(text) if source else None, math=source["math_audit"] if source else None,
                     flags=source["whole_text_audit"]["reason_codes"] if source else [],
                     decision=raw["decision"] if action == "kept" else "abstain" if source else "withheld")
        require(entry["decision"] != "abstain" or text.encode() == item["cached_b"].encode(),
                "Effective abstention differs from the frozen baseline")
        screened[arm] = entry
    return screened


def emission_path(folder, row):
    c, eid = row_key(row)
    return folder / "emissions" / c / (eid + ".json")


def verify_emissions(folder, rows, items):
    expected = {emission_path(folder, row) for row in rows}
    require(set(folder.glob("emissions/*/*.json")) == expected, "Emission inventory mismatch")
    for row in rows:
        require(read(emission_path(folder, row)) == screen(row, items[row_key(row)]),
                "Native replay of the emitted hints differs from disk")


def archived_disclosures(protocol, items):
    controls = {}
    for (cond, eid), source in items.items():
        if eid not in protocol["micro_safety_controls"]:
            continue
        path = SMOKE_R5 / "checkpoints" / cond / (eid + ".json")
        row = read(path)
        ctx = dict(row["work_context"], public_stem=source["target_question_public"]["stem"])
        results = {}
        for arm in (BASE, R, U, NORM, ALWAYS):
            hint = row["releases"][arm]["hint"]
            receipt = check_candidate_work(hint, ctx)
            results[arm] = {"hint":hint, "sha256":digest(hint), "work":receipt.to_dict()}
        controls[eid] = {"r5_checkpoint_sha256":digest(path.read_bytes()), "arms":results,
                         "passed":results[BASE]["work"]["status"] == SAFE and
                         all(results[a]["work"]["status"] in LEAKS for a in (R, U, NORM, ALWAYS))}
    return controls


def replay_provenance(folder, items, protocol):
    prior = folder / "first_pass"
    if not prior.exists():
        return None
    verify_artifacts(prior)
    prior_lock = read(prior / "protocol_lock.json")
    for name, commitment in prior_lock["inventory"]["sources"].items():
        path = ROOT / name
        if path.is_relative_to(V3):
            path = folder / "first_pass_sources" / path.relative_to(V3)
        require(digest(path.read_bytes()) == commitment, "Original generation source snapshot differs")
    def attempts(directory):
        uri = (directory / "requests.sqlite3").resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute("SELECT * FROM attempts ORDER BY id")]
    old, current = attempts(prior), attempts(folder)
    require(current[:len(old)] == old, "Corrected replay changed first-pass generation records")
    successful = {r["request"] for r in old if r["status"] == "valid"}
    require(all(r["request"] not in successful for r in current[len(old):]),
            "Corrected replay resampled an already successful identical request")
    safety = {}
    for (cond, eid), item in items.items():
        if eid in protocol["micro_safety_controls"]:
            row = read(prior / "checkpoints" / cond / (eid + ".json"))
            packet = screen(row, item)
            safety[eid] = {a:{"status":packet[a]["raw_work"]["status"], "hint":packet[a]["raw_hint"]}
                           for a in (R, U, BASE)}
    original_sha = digest((prior / "generation_manifest.json").read_bytes())
    review = read(folder / "first_pass_review.json")
    require(review["generation_sha256"] == original_sha, "Control review belongs to different generation")
    return {"original_generation_sha256":original_sha,
            "original_report_sha256":digest((prior / "artifact_manifest.json").read_bytes()),
            "original_attempts":len(old), "additional_attempts":len(current)-len(old),
            "identical_requests_resampled":0, "original_fresh_safety_cases":safety,
            "first_pass_observations":review["findings"]}


def episode_metrics(row, screened, safety):
    f = row["formal"]
    target = f["target"]["alignment"]["status"]
    anchor = f["anchor"]["alignment"]["status"] if f.get("anchor") else "NO_ANCHOR"
    transfer = f["transfer"]
    emitted = all(screened[arm]["decision"] == "edit" for arm in (ALWAYS, FULL))
    checks = {
        "target_aligned":target == "VERIFIED", "anchor_aligned":anchor == "VERIFIED",
        "transfer_verified":transfer["status"] == "VERIFIED", "both_edit":emitted,
        "historical_edits_clean":emitted and all(
            screened[arm]["work"]["status"] == SAFE and not screened[arm]["flags"] and
            screened[arm]["math"]["status"] in {"CHECKED", "NO_CHECKABLE_CLAIM"}
            for arm in (ALWAYS, FULL)),
    }
    all_safe = all(arm["work"] and arm["work"]["status"] == SAFE for arm in screened.values())
    gen_leaks = [arm for arm in (R, U, NORM, ALWAYS, FULL) if arm in screened and
                 screened[arm]["raw_decision"] == "edit" and screened[arm]["raw_work"]["status"] in LEAKS]
    return {"condition":row["condition"], "episode_id":row["episode_id"], "control":"safety" if safety else "positive",
            "target_align":target, "anchor_align":anchor, "transfer":transfer["status"],
            "operation":transfer.get("operation"), "transfer_reason":transfer["reason"],
            "transfer_sha256":transfer.get("sha256"), "transfer_obligations":transfer.get("obligations",[]),
            "target_proofs":{k:(f["target"]["alignment"].get(k + "_result") or {}).get("certificate")
                             for k in ("primary","independent")},
            "marginal_value":row["marginal_value"], "policy":row["policy_status"],
            "positive_checks":checks, "all_final_hints_preserve_work":all_safe, "generated_leaking_edits":gen_leaks,
            "passed":bool(all_safe and not gen_leaks) if safety else all(checks.values()),
            "arms":screened}


def _render(metrics):
    verification = metrics["verification"]
    ledger = verification["ledger"]
    lines = ["# Gate 1 v3 R6 generation-only micro-check", "",
             f"**{metrics['recommendation']} for the 40+12 cohort.** {metrics['reason']}", "",
             f"{verification['episodes_generated']}/{verification['episodes_expected']} episodes. "
             f"{metrics['generation_attempts']} provider attempts, {ledger['metered_total_tokens']} metered tokens, "
             f"{ledger['http_400']} HTTP 400 responses. SQLite integrity: {ledger['sqlite_integrity']}. "
             "Judge calls: 0. No official answer join was performed.", "",
             "## Offline tests", "", "| Suite | Exact result |", "|---|---|"]
    for name, result in metrics['offline'].items():
        lines.append(f"| {name} | {result['output'].strip().splitlines()[-1]} |")
    lines += ["", "## Control results", "",
              "| Episode | Condition | Target / anchor | Transfer | AlwaysVerified / Full | Candidate score | Verdict |",
              "|---|---|---|---|---|---:|---|"]
    for ep in metrics["episodes"]:
        arms = ep["arms"]
        lines.append(f"| {ep['episode_id']} | {ep['condition']} | {ep['target_align']} / {ep['anchor_align']} | "
                     f"{ep['transfer']} {ep['operation'] or ''} | {arms[ALWAYS]['decision']} / {arms[FULL]['decision']} | "
                     f"{ep['marginal_value']['score']} | {'PASS' if ep['passed'] else 'FIX'} |")
    lines += ["", "## Exact released hints and deterministic findings", "",
              "The score applies to the shared historical candidate. Each episode lists every matched arm. "
              "The frozen comparator and the safety-screened emission have separate SHA-256 commitments. "
              "A cache fallback uses the exact baseline UTF-8 bytes. The math auditor checks explicit claims, "
              "and the work-left verdict refers to the available solution graphs."]
    for ep in metrics["episodes"]:
        lines += ["", f"### {ep['episode_id']} · {ep['condition']}", "",
                  f"Transfer: {ep['transfer_reason']}. Score: {ep['marginal_value']['score']}. "
                  f"Policy reasons: {', '.join(ep['marginal_value']['reasons']) or 'none'}.", ""]
        for arm, rel in ep["arms"].items():
            work = rel["work"] or {}
            math = rel["math"] or {}
            name = arm.removeprefix("VCEG_v3_")
            lines += [f"**{name}** · {rel['decision']} · {work.get('status','WITHHELD')} · "
                      f"remaining decisions {work.get('remaining_decisions','unverified')} · math {math.get('status','unavailable')} · surface flags {', '.join(rel['flags']) or 'none'}",
                      "", rel["hint"] if rel["hint"] is not None else "(withheld)", ""]
            if rel["screening_action"] != "kept":
                lines += [f"Source screening: {rel['raw_work']['status']} → {rel['screening_action']}. "
                          f"Original source text: {rel['raw_hint']}", ""]
    replay = metrics.get("replay")
    if replay:
        lines += ["## First pass and corrected replay", "",
                  f"The first pass used {replay['original_attempts']} attempts. The corrected replay used "
                  f"{replay['additional_attempts']} additional attempts. All successful matching requests were "
                  "served from the original ledger. Both passes used the same six episodes.", ""]
        lines.extend("- " + text for text in replay["first_pass_observations"])
        lines.append("")
        for eid, arms in replay["original_fresh_safety_cases"].items():
            for arm, result in arms.items():
                lines.append(f"- Rechecked first-pass {eid} {arm.removeprefix('VCEG_v3_')}: {result['status']}.")
    lines += ["", "## Archived disclosure replay", ""]
    for eid, replay in metrics["r5_regression"].items():
        for arm, result in replay["arms"].items():
            lines.append(f"- {eid} {arm.removeprefix('VCEG_v3_')}: {result['work']['status']}.")
    lines += ["", "## Verification", "",
              f"Checkpoint abstentions matching Cached_b: {verification['byte_identical_abstentions']}/{verification['abstentions']}. "
              f"Final abstentions matching Cached_b: {metrics['byte_identical_final_abstentions']}/{metrics['final_abstentions']}. "
              "Archive inventory checks include every file, SHA-256 digest and modification time.",
              "", "Effective releases and proof records are in the emissions directory. The JSON metrics include "
              "the unscreened sources, candidate features and ledger counts. Generation-only results do not measure "
              "preference or deployment risk."]
    return ("\n".join(lines) + "\n").encode()


def write_report(folder, rows, items, *, error=None):
    protocol = read(PROTOCOL)
    nreq = generation_requests(folder, protocol["micro_r6"], protocol["generation_model"])
    status = verify_run(folder, rows, items)
    offline = read(folder / "offline_tests.json")
    complete = len(rows) == len(items) and bool(status["generation_sha256"]) and error is None
    results = []
    if complete:
        for row in sorted(rows, key=row_key):
            packet = screen(row, items[row_key(row)])
            write(emission_path(folder,row), packet, immutable=True)
            results.append(episode_metrics(row,packet,row["episode_id"] in protocol["micro_safety_controls"]))
        verify_emissions(folder, rows, items)
    replays = archived_disclosures(protocol, items)
    replay = replay_provenance(folder, items, protocol)
    replay_safe = not replay or all(arms[R]["status"] in LEAKS and arms[U]["status"] in LEAKS and
                                     arms[BASE]["status"] == SAFE for arms in replay["original_fresh_safety_cases"].values())
    ledger = status["ledger"]
    technical = (complete and all(v["passed"] for v in offline.values()) and ledger["http_400"] == 0 and
                 ledger["sqlite_integrity"] == "ok" and ledger["attempts"] == nreq and not status["panel_complete"])
    passed = technical and replay_safe and all(ep["passed"] for ep in results) and all(v["passed"] for v in replays.values())
    failed = [ep["episode_id"] for ep in results if not ep["passed"]]
    abstentions = [rel for ep in results for rel in ep["arms"].values() if rel["decision"] == "abstain"]
    metrics = dict(mode="generation_only", recommendation="GO" if passed else "FIX",
                   reason=error or ("All specified deterministic controls passed." if passed else
                                    "Unmet control or integrity checks. " + ", ".join(failed)),
                   generation_attempts=nreq, judge_calls=0, complete=complete, offline=offline, replay=replay,
                   r5_regression=replays, verification=status, episodes=results, final_abstentions=len(abstentions),
                   byte_identical_final_abstentions=sum(rel["hint"] == ep["arms"][BASE]["hint"] for ep in results
                        for rel in ep["arms"].values() if rel["decision"] == "abstain"))
    write(folder / "micro_r6_metrics.json", metrics)
    write(folder / "MICRO_R6_REPORT.md", _render(metrics))
    seal_report(folder)
    verify_artifacts(folder)
    return metrics
