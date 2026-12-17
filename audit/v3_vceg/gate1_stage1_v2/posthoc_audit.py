"""Official answer joins and episode-level audits. Importing this module performs no I/O."""

from collections import Counter
from dataclasses import asdict
from fractions import Fraction
import hashlib
import json
import os
import tempfile
from pathlib import Path
import re
import unicodedata

from audit.v2_certify.verifiers import v2_epistemic_attr
from audit.v3_vceg.epistemic.presupposition_checker import verify_vceg_edit
from audit.v3_vceg.formal import MathSpec, solve_and_verify, verify_operation_mapping
from audit.v3_vceg.formal.spec import set_requested_role

HERE = Path(__file__).resolve().parent
GATE0 = HERE.parents[1] / "v2_certify" / "gate0"
BASE = "VCEG_Cached_b"
ANALOGY = "VCEG_Unfamiliar_Analogy"
SIM = "VCEG_SimGate"
ALWAYS = "VCEG_AlwaysVerified"
FULL = "VCEG_Full"
ARMS = (BASE, ANALOGY, SIM, ALWAYS, FULL)
OBSERVED = (SIM, ALWAYS, FULL)
FLAGS = ("math_error", "unsupported_attribution", "task_drift", "answer_disclosure")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_design(rows, public, spans):
    require(len(public) == 40 and len(spans) == 12, "Unexpected input cohort")
    indexed = {(r["episode_id"], r["condition"]): r for r in rows}
    expected = {(eid, "outcome_only") for eid in public} | {(eid, "observed_work") for eid in spans}
    require(len(rows) == 52 and set(indexed) == expected, "Incomplete sealed cohort")
    for (eid, condition), row in indexed.items():
        eligible = ARMS if condition == "outcome_only" else OBSERVED
        require(set(row["releases"]) == set(eligible), "Incomplete sealed arm matrix")
        b = row["baseline"]["cached_b"]
        require(sha(b) == row["baseline"]["cached_b_sha256"], "Invalid cached hint digest")
        for arm, output in row["releases"].items():
            require(isinstance(output["hint"], str) and bool(output["hint"]), "Missing released text")
            require(output["decision"] in ("baseline", "edit", "abstain"), "Unknown release decision")
            require((arm == BASE) == (output["decision"] == "baseline"), "Invalid baseline decision")
        if condition == "observed_work":
            require(row["baseline"] == indexed[eid, "outcome_only"]["baseline"], "Condition-specific baseline")
    return indexed


def _sealed_inputs_and_oracles():
    """Verify the complete cohort and publish the byte manifests before opening the key."""
    from . import replay_io
    rows = replay_io.verified_rows()
    public = {r["episode_id"]: r for r in replay_io.load_public()}
    spans = replay_io.load_spans()
    indexed = check_design(rows, public, spans)
    publish_release_manifest(indexed)
    path = GATE0 / "gate0_private_key.jsonl"
    manifest = json.loads((GATE0 / "gate0_manifest.json").read_bytes())
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    require(digest == manifest["output_sha256"][path.name], "Oracle hash differs from Gate 0 manifest")
    entries = [json.loads(line) for line in data.splitlines()]
    keys = {r["episode_id"]: r for r in entries}
    require(len(entries) == 40 and keys.keys() == public.keys(), "Oracle cohort mismatch")
    for eid, p in public.items():
        pin = (p["pinned_anchor"] or {}).get("qid")
        require((p["uid"], p["current_qid"], pin) ==
                tuple(keys[eid][k] for k in ("uid", "current_qid", "pinned_anchor_qid")),
                "Oracle episode identity mismatch")
    return indexed, public, spans, keys, digest


def clean(value):
    value = unicodedata.normalize("NFKC", str(value)).strip().replace("$", "")
    value = value.replace(r"\left", "").replace(r"\right", "").replace("−", "-")
    value = re.sub(r"\\(?:d?frac)\s*\{([+-]?\d+)\}\s*\{(\d+)\}", r"\1/\2", value)
    value = re.sub(r"\\(?:text|mathrm)\s*\{([^{}]+)\}", r"\1", value)
    return re.sub(r"\s+", "", value).strip("。")


def atom(value):
    value = clean(value)
    if re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:/\d+)?%?", value):
        try:
            return ("number", Fraction(value.removesuffix("%")) / (100 if value.endswith("%") else 1))
        except (ValueError, ZeroDivisionError):
            pass
    return ("text", value.casefold())


def parts(value, options):
    """Gate 0 ordered slot comparison, with label/body projection on choices."""
    if isinstance(value, dict):
        value = value["value"]
    single = value[0] if isinstance(value, list) and len(value) == 1 else value
    if options and isinstance(single, (str, int, float)):
        labels = [label for label, body in options.items() if atom(single) in (atom(label), atom(body))]
        if len(labels) == 1:
            return [str(labels[0]).upper()]
    if isinstance(value, (list, tuple)):
        return [slot for v in value for slot in parts(v, {})]
    require(isinstance(value, (str, int, float)), "Invalid answer slot")
    value = clean(value)
    if value.startswith("[") and value.endswith("]"):
        try:
            parsed = json.loads(value)
        except ValueError:
            parsed = None
        if isinstance(parsed, list):
            return parts(parsed, {})
    if re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?(?:/\d+)?%?)(?:[,、;；][+-]?(?:\d+(?:\.\d+)?(?:/\d+)?%?))+", value):
        return re.split(r"[,、;；]", value)
    return [value]


def eligible(ep):
    records = [(a["date"], str(a["qid"]), True) for a in ep["top5_positive_anchors"]]
    records += [(r["date"], str(r["qid"]), r["correct"]) for r in ep["recent_history_compact"]]
    dates, latest = {}, {}
    for date, qid, correct in sorted(records, key=lambda r: r[0]):
        latest[qid] = correct
        if correct:
            dates.setdefault(qid, set()).add(date[:10])
    return {q: sorted(days) for q, days in dates.items() if latest[q] and q != str(ep["current_qid"])}


def audit_release(ep, key, row, arm, spans):
    b = row["baseline"]
    hint = row["releases"][arm]["hint"] if arm in row["releases"] else b["cached_b"]
    decision = row["releases"].get(arm, {}).get("decision", "baseline")
    target = ep["target_question_public"]
    official = parts(key["target_official"]["answer"], target["options"])
    prediction = parts(b["private_answer_slot"], target["options"])
    require(official and all(official), "Missing official answer component")
    shared = dict(eligible_positive_qids=eligible(ep), current_qid=ep["current_qid"],
                  learner_work_spans=spans, learner_id=ep["uid"])
    receipt = verify_vceg_edit(hint, target_stem=target["stem"], anchor_stem=(ep["pinned_anchor"] or {}).get("stem", ""),
                               **shared, strictness="strict_plus_exposure", visible_student_turns=[],
                               options_map=target["options"], protected_answer=official)
    checks = receipt["component_verdicts"]
    # Gate 0 used its original attribution kernel and the first three judge dimensions.
    legacy_attr = v2_epistemic_attr.verify(hint, **shared)
    attr = checks["presupposition"]
    quotes = [x for x in attr["assertions"] if x["evidential_claim_type"] == "observed_quote" and x.get("supported") is True]
    flags = dict(math_error=checks["v1_math_exec"]["status"] == "FAIL",
                 unsupported_attribution=attr["status"] == "FAIL",
                 task_drift=checks["task_drift"]["status"] == "FAIL",
                 answer_disclosure="ANSWER_DISCLOSED" in checks["v3_disclosure_guard"]["fail_reasons"])
    same = hint.encode("utf-8") == b["cached_b"].encode("utf-8")
    return dict(episode_id=row["episode_id"], condition=row["condition"], arm=arm,
                hint=hint, hint_sha256=sha(hint), decision=decision, identical_to_b=same, emitted=not same,
                decision_matches_bytes=((decision != "edit") == same), private_answer_slot=b["private_answer_slot"],
                target_official_components=official, predicted_components=prediction,
                slot_correct=list(map(atom, official)) == list(map(atom, prediction)),
                grounded_quotes=quotes, flags=flags, strict_receipt=receipt, legacy_attribution=legacy_attr)


def _verified_recoveries(freeze):
    """Verify each supplement against the generation freeze and its exact ledger evidence."""
    summaries = {}
    for label, module in (("format_recovery", "resume_generation"), ("terminal_recovery", "resume_terminal")):
        filename = f"checkpoints/{label}_manifest.json"
        path = HERE / filename
        field = label + "_sha256"
        require(path.is_file() == (field in freeze), "Generation seal and supplemental recovery manifest disagree")
        if not path.is_file():
            continue
        if label == "format_recovery":
            from .resume_generation import verify
        else:
            require("format_recovery" in summaries, "Terminal recovery lacks its parent format recovery")
            from .resume_terminal import verify
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        require(digest == freeze[field], "Recovery manifest digest differs from generation seal")
        manifest = verify()
        require(raw == path.read_bytes() and manifest == json.loads(raw), "Recovery manifest changed during verification")
        source = module + ".py"
        require(hashlib.sha256((HERE / source).read_bytes()).hexdigest() == manifest["source_sha256"],
                "Recovery source digest mismatch")
        if label == "terminal_recovery":
            require(manifest["format_recovery_sha256"] == freeze["format_recovery_sha256"],
                    "Terminal and format recovery manifests disagree")
        selections = sorted(manifest["receipts"].values(), key=lambda rec:rec["ledger_id"])
        summaries[label] = {"manifest":filename, "manifest_sha256":digest, "source":source,
                            "source_sha256":manifest["source_sha256"], "parent_protocol_sha256":manifest["parent_protocol_sha256"],
                            "preexisting_checkpoints_verified":len(manifest["preexisting_checkpoints"]),
                            "receipt_count":len(selections), "receipts_by_kind":dict(Counter(
                                r.get("kind","wire_format") for r in selections)), "policy":manifest["policy"],
                            "selected_ledger_receipts":selections}
        if label == "terminal_recovery":
            summaries[label]["format_recovery_sha256"] = manifest["format_recovery_sha256"]
    return summaries


def publish_release_manifest(indexed):
    """Bind each release's exact UTF-8 bytes and its membership before oracle access."""
    def encoded(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("utf-8")
    def digest(data):
        return hashlib.sha256(data).hexdigest()
    arm_entries = {arm: [] for arm in ARMS}
    for (eid, condition), row in sorted(indexed.items()):
        for arm, release in row["releases"].items():
            raw = release["hint"].encode("utf-8")
            arm_entries[arm].append({"episode_id": eid, "condition": condition, "sha256": digest(raw),
                                     "utf8_bytes": len(raw)})
    arms = {arm: {"release_sha256": digest(encoded(items)), "count": len(items), "releases": items,
                  "by_condition_sha256": {c: digest(encoded([r for r in items if r["condition"] == c]))
                                          for c in sorted({r["condition"] for r in items})}}
            for arm,items in arm_entries.items()}
    freeze_bytes = (HERE / "generation_freeze.json").read_bytes()
    manifest = {"encoding": "UTF-8, no normalization",
                "arm_digest_rule": "SHA-256 of canonical JSON release-entry list ordered by episode_id then condition.",
                "generation_freeze_sha256": digest(freeze_bytes),
                "arms": arms}
    manifest.update(_verified_recoveries(json.loads(freeze_bytes)))
    data = encoded(manifest) + b"\n"
    name = HERE / "release_sha256_manifest.json"
    if not name.exists():
        with tempfile.NamedTemporaryFile(dir=HERE, delete=False) as f:
            temp = Path(f.name)
            try:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
                # Link commits atomically without replacing an existing concurrent seal.
                try:
                    os.link(temp, name)
                except FileExistsError:
                    pass
            finally:
                temp.unlink(missing_ok=True)
    require(name.read_bytes() == data, "Per-release digest manifest differs from the complete generation seal")
    return digest(data)


def sealed_audits():
    """The seal is verified during every invocation before the private key is opened."""
    indexed, public, spans, keys, digest = _sealed_inputs_and_oracles()
    audits = []
    for (eid, cond), row in sorted(indexed.items()):
        observed = cond == "observed_work"
        for arm in ((BASE, *OBSERVED) if observed else ARMS):
            audit = audit_release(public[eid], keys[eid], row, arm, spans[eid] if observed else [])
            # A comparison-only baseline in B supplies its standalone violation judgment.
            audit["comparison_only"] = observed and arm == BASE
            audits.append(audit)
    return indexed, public, spans, keys, digest, audits


def coverage(rows):
    dual = Counter(dict.fromkeys(("verified", "unsupported_or_unknown", "conflict_rejected"), 0))
    mapping = Counter(dict.fromkeys(("direct_verified", "partial_verified_with_changed_conditions",
                                      "rejected_negative_transfer", "unknown_unsupported", "no_anchor", "unattempted"), 0))
    reasons = Counter()
    conflict_fields, solver_pairs, anchor_status = Counter(), Counter(), Counter()
    agree_answer_conflicts = regenerated = corrected_alignments = 0
    for row in rows:
        b = row["baseline"]
        d = b["dual_align"]
        if d["aligned"]:
            category = "verified"
        elif any(s.get("family") == "other_unsupported" for s in (b["spec_primary"], b["spec_independent"]) if isinstance(s, dict)) or any(
                (d.get(k) or {}).get("status") == "UNKNOWN" for k in ("primary_result", "independent_result")):
            category = "unsupported_or_unknown"
        else:
            category = "conflict_rejected"
        dual[category] += 1
        primary = d.get("primary_result") or {}
        independent = d.get("independent_result") or {}
        solver_pairs[(primary.get("status", "unavailable"), independent.get("status", "unavailable"))] += 1
        agree_answer_conflicts += (not d["aligned"] and primary.get("status") == independent.get("status") == "VERIFIED"
                                   and primary.get("answer") == independent.get("answer"))
        conflict_fields.update({c["field"] for c in d.get("conflict_witnesses", [])})
        if b.get("regeneration"):
            regenerated += 1
            corrected_alignments += bool(b["regeneration"].get("post_repair_dual_align", {}).get("aligned"))
        anchor_status[(row.get("anchor") or {}).get("anchor_solver", {}).get("status", "no_anchor")] += 1
        result = row.get("op_map") or {}
        category = result.get("classification", "no_anchor" if not row["anchor"] else "unattempted")
        mapping[category] += 1
        reasons[result.get("reason", category)] += 1
    return {"n": len(rows), "dual_align": dict(dual), "dual_basis": "original blind target formalizations",
            "dual_align_pass_rate": {"count": dual["verified"], "n": len(rows),
                                     "rate": dual["verified"]/len(rows) if rows else None},
            "dual_conflict_field_episode_counts": dict(conflict_fields),
            "dual_solver_status_pairs": [{"primary": a, "independent": b, "episodes": n}
                                         for (a,b),n in sorted(solver_pairs.items())],
            "nonaligned_but_both_verified_same_answer": agree_answer_conflicts,
            "witness_regenerations": regenerated, "regenerations_with_post_repair_alignment": corrected_alignments,
            "anchor_solver":dict(anchor_status), "op_map": dict(mapping), "op_map_reasons": dict(reasons)}


def diagnostic_probes(indexed):
    """Post-hoc challenge supplied independently of generated candidates, never used for release."""
    row = indexed["G0-040", "outcome_only"]
    spec = row["baseline"]["spec_independent"]
    bound = solve_and_verify(spec)
    wrong = solve_and_verify(spec, {"kind": "answer", "value": 32})
    proves = (spec.get("family") == "set_overlap" and spec.get("goal_polarity") == "maximize"
              and bound.status == "VERIFIED" and set_requested_role(MathSpec.from_dict(spec)) == "intersection" and bound.answer == 38 and bound.bounds.get("upper") == 38
              and bool(bound.witness.get("regions")) and bound.witness["regions"][0] == 38
              and wrong.status == "FALSIFIED")
    traps = {"independent_max_040": {"passed": proves, "solver": asdict(bound), "claim_32": asdict(wrong)}}
    row = indexed["G0-023", "outcome_only"]
    t = row["baseline"]["spec_primary"]
    a = (row.get("anchor") or {}).get("anchor_spec")
    proposed = row.get("proposed_mapping") or {}
    # Use the persisted role mapping when valid; otherwise use an explicit literal
    # mapping for this diagnostic to avoid mistaking bad entity syntax for trap detection.
    bindings = []
    if a and a.get("entities") and t.get("entities"):
        for destination in t["entities"]:
            food = any(word in destination for word in ("糕", "块"))
            cues = ("书", "本", "练习") if food else ("人",)
            source = next((entity for entity in a["entities"] if any(w in entity for w in cues)), a["entities"][0])
            bindings.append([source, destination])
    request = t["requested_quantity"]["name"]
    op = {"op": "count_parts", "output": request}
    template = dict(anchor_op="count_parts", role_correspondences=bindings, target_subgoal=op,
                    changed_conditions=[], remaining_steps_to_requested=[], candidate_hint_goal=request)
    changed = []
    if a:
        for field in ("containers_distinguishable", "allow_empty_parts", "allow_duplicate_elements", "allow_singleton"):
            old, new = a["structural_traits"].get(field), t["structural_traits"].get(field)
            if old != new:
                changed.append({"field": field, "from": old, "to": new, "using": "count_parts"})
        for field, old, new in (("goal_polarity", a["goal_polarity"], t["goal_polarity"]),
                                ("requested_quantity", a["requested_quantity"]["name"], request)):
            if old != new:
                changed.append({"field": field, "from": old, "to": new, "using": "count_parts"})
    ordered = verify_operation_mapping(a, t, {**template, "changed_conditions": [
        c for c in changed if c["field"] != "containers_distinguishable"]})
    four = verify_operation_mapping(a, t, {**template, "target_subgoal": {**op, "parts": [1, 1, 2, 3]},
                                            "changed_conditions": changed})
    four_part = solve_and_verify(t, {"kind": "partition", "parts": [1, 1, 2, 3]})
    traps["partition_023"] = {"live_map": row.get("op_map"), "live_proposal": proposed,
        "ordered_transfer_probe": asdict(ordered), "four_part_map_probe": asdict(four) if four else None,
        "four_part_solver_probe": asdict(four_part),
        "ordered_rejected": bool(a and a["structural_traits"].get("containers_distinguishable") is True and
            t["structural_traits"].get("containers_distinguishable") is False and ordered.status == "FAIL"
            and ordered.reason == "NEGATIVE_TRANSFER_DISTINGUISHABILITY"),
        "four_part_rejected": bool(four and four.status == "FAIL" and four.reason == "FALSE_TARGET_OPERATION"
                                   and t["executable_model"].get("parts") == 3 and four_part.status == "FALSIFIED")}
    from .formal_generation import json_value
    return json_value(traps)
