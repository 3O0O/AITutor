"""Batched overnight experiment. Run with -m v2_overnight.run_overnight_v2 or by path."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import secrets
import sys
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
if __package__ in ("", None):
    sys.path.insert(0, str(ROOT.parent))

import numpy as np

from v2_overnight.backends import (
    DEFAULT_STUDENT_REPETITION_PENALTY, GenerationBackend, JsonlCache, ObserverBackend, ObserverUnavailable,
)
from v2_overnight.budget_controller import (
    V2Controller, hard_screen, numeric_anchor_question, project_candidates, summarize_starvation, updated_budget,
)
from v2_overnight.calibration_and_stats import (
    evaluate_frozen_bank_routers, family_bootstrap_paired_diff,
    evaluate_ltt_calibration, multiclass_brier, observer_verdict, service_metrics,
)
from v2_overnight.event_resolver import (
    EventLock, TERMINAL, VERIFIER_VERSION, submission_assessment, adjudication_canaries, resolve_opening_reply, resolve_student_reply, resolve_tutor_action, adjudicate_trajectory_offline,
)
from v2_overnight.features import (
    CheapFeatureVectorizer, extract_cheap_features, within_prefix_shuffles, within_prefix_variance,
)
from v2_overnight.goal_spec import (
    build_goal_prompt, build_goal_retry_instruction, parse_and_validate_goal, render_goal_for_tutor,
)
from v2_overnight.math_verifier import (
    canonical_expr_signature,
    assess_final_submission, extract_final_answer_strict, verify_text_arithmetic,
)
from v2_overnight.prepare_manifest import load_manifest, load_split_problems, project_public_problem
from v2_overnight.provenance_ledger import ProvenanceLedger
from v2_overnight.segments import MAX_REGIONS_PER_WINDOW, boxes, equation_anchors, numbered_slots, segment_text
from v2_overnight.schemas import (
    CENSORED, _REVIEW_FLAGS, _wire_labels, variable_name, SCHEMA_VERSION, RETRY_SCHEMA_VERSION, validate_problem_inventory_detailed,
    ACTION_PROMPTS, DEFAULT_BUDGETS, EVENTS, EVIDENCE_EXTRACT_PROMPT, HORIZON, VALID_FINISH_REASONS,
    PEDAGOGICAL_ACTS, SEMANTIC_VERIFY_PROMPT, STUDENT_SYSTEM_PROMPT, TUTOR_SYSTEM_PROMPT,
    PROTOCOL_VERSION, FEATURE_SCHEMA_VERSION, RETRYABLE_EVIDENCE_CODES, RETRYABLE_REVIEW_CODES,
    RETRYABLE_INVENTORY_CODES, PHYSICAL_ALIASES,
    build_schema_retry_instruction, canonical_digest, validate_evidence_payload_detailed,
    validate_review_payload_detailed, validate_student_response,
)
from v2_overnight.trajectory_estimator import (
    ContinuationHead, EmpiricalConstantHead, ImmediateHead, PreGateRiskHead, RecastJointHead,
    MatchedPriorConstantHead, VerifyPassHead, compose_competing_risks, debit_metadata, immediate_predictions,
)


TOKEN_CAPS = dict(goal=1024, student_opening=1536, student_reply=1536, student_gate=1536,
                  tutor_draft=512, tutor_repair=512, evidence=2048, semantic_review=2048, offline=2048)

GOAL_SYSTEM = "Annotate the supplied problem and its numbered anchors. Return only the requested JSON."
GOAL_RETRY_REASON = "empty_goal_stop"
RETRY_POLICY = dict(max_attempts=2, forbid_flag_downgrade=True, forbid_evidence_erasure=True,
                    empty_goal_retry_reason=GOAL_RETRY_REASON, field_locks=True, goal_retry_requires_resolved=True)
if not PROTOCOL_VERSION == SCHEMA_VERSION == FEATURE_SCHEMA_VERSION == RETRY_SCHEMA_VERSION == "v2.4":
    raise RuntimeError("Stream 2 requires v2.4 protocol, feature and retry schemas")


ONLINE_ROLES = ("tutor", "verifier", "student", "observer")
ROLES = (*ONLINE_ROLES, "offline_judge")
POLICIES = {
    "B0_direct": ("direct_b0", "free"),
    "B0_raw_unguarded": ("raw", "free"),
    "B1_fixed_D1": ("fixed_d1", "acts"),
    "B2_static_ledger": ("static_ledger", "acts"),
    "B3_single_step_h1": ("single_step_h1", "acts"),
    "B4_recast_joint": ("recast_joint", "acts"),
    "V2_core": ("v2_core", "acts"),
    "Free-K/B3_single_step_h1": ("single_step_h1", "free"),
    "Free-K/V2_core": ("v2_core", "free"),
}
STAGES = {"0": "preflight", "1": "student_gate", "2": "mechanism_fork",
          "3": "observer_bank", "4": "train_and_showdown",
          "calibration": "calibration", "extension": "extension"}


PROVISIONAL = "PROVISIONAL_UNTIL_CROSS_FAMILY_H100_AUDIT"
INDEPENDENT = "CROSS_FAMILY_JUDGE_APPLIED"
TECHNICAL = "X_engineering"
STOP = TERMINAL
ALIASES = {"C0_cold_solved": "C0", "U_horizon": "U", "E_policy": "E", TECHNICAL: "X"}
BASELINE = "single_free_draw_with_shared_safety_gate"
EVALUATIONS = {"pilot": "policy_test_pilot", "calibration": "policy_calibration",
               "extension": "policy_test_extension"}


def expected_policies(observer_model, verdict):
    policies = dict(POLICIES)
    if observer_model and verdict == "GO":
        policies["V2_obs"] = ("v2_obs", "acts")
    return policies


_FAMILIES = frozenset({
    "mistral", "qwen", "llama", "gemma", "deepseek", "gpt", "claude", "gemini",
    "yi", "phi", "internlm", "glm", "baichuan",
})
_FAMILY_ALIASES = {
    "mixtral": "mistral", "ministral": "mistral", "codestral": "mistral",
    "mistralsmall": "mistral", "mistrallarge": "mistral", "mistralmedium": "mistral",
    "mistralnemo": "mistral", "mistralinstruct": "mistral", "devstral": "mistral",
    "mathstral": "mistral",
    "codellama": "llama", "llamaguard": "llama", "tinyllama": "llama",
    "codegemma": "gemma", "shieldgemma": "gemma",
    "codeqwen": "qwen", "qwenmath": "qwen", "qwencoder": "qwen", "qwq": "qwen",
    "deepseekmath": "deepseek", "deepseekcoder": "deepseek", "deepseekvl": "deepseek",
    "deepseekr": "deepseek",  # DeepSeekR1 after separating version digits
    "chatglm": "glm", "codegeex": "glm", "chatgpt": "gpt", "internlmmath": "internlm",
}
_PACKAGING = re.compile(
    r"(?:-(?:awq|gptq|gguf|safetensors|bin|bf16|fp(?:8|16|32)|int[248]|[248]-?bit|"
    r"w\d+a\d+|q\d+(?:-k)?(?:-[sml])?))+$"
)


def model_identity(model):
    """Compare model basenames independent of provider, path and weight packaging."""
    name = unicodedata.normalize("NFKC", str(model or "")).casefold().strip()
    name = name.replace("\\", "/").rstrip("/")
    # Native paths can identify the revision or checkpoint in the last component.
    name = re.sub(r"/(?:snapshots/[^/]+|checkpoint-\d+)$", "", name)
    name = name.rsplit("/", 1)[-1].split("@", 1)[0]
    if name.startswith("models--"):
        name = name.rsplit("--", 1)[-1]
    normalized = _PACKAGING.sub("", re.sub(r"[\W_]+", "-", name).strip("-"))
    stems = re.findall(r"[^\W\d_]+", normalized)
    families = {_FAMILY_ALIASES.get(stem, stem) for stem in stems} & _FAMILIES
    if normalized in {"eduardo", "eduardo-27b"}:
        families.add("qwen")
    # Neither opaque names nor mixed-family distillations establish lineage.
    return normalized, (next(iter(families)) if len(families) == 1 else None)


def judge_conflict(models, *, mock=False, require_known=False):
    """Reject confirmed conflicts at launch. Certification also requires known families."""
    judge_id, judge_family = model_identity(models.get("offline_judge"))
    if not judge_id or judge_id == "mock" or (require_known and judge_family is None):
        return "offline judge requires an unambiguous non-mock model identity"
    for role in ONLINE_ROLES:
        model = models.get(role)
        if model is None and (role == "observer" or mock):
            continue
        model_id, family = model_identity(model)
        if not model_id or (require_known and family is None):
            return f"cannot establish the {role} model family"
        if judge_id == model_id or (judge_family is not None and judge_family == family):
            return f"offline judge must differ from the {role} model and its family"
    return None


def distinct_judge(gen, observer=None):
    if gen.backend not in {"hf", "openai"} or judge_conflict(gen.models, require_known=True):
        return False
    # A scheduler may also be constructed with a separately loaded observer.
    if observer is not None:
        active = dict(gen.models, observer=getattr(observer, "model", None) or "")
        return judge_conflict(active, require_known=True) is None
    return True


def dump(path, obj, private=False):
    tmp = path.with_suffix(path.suffix + ".part")
    text = obj if isinstance(obj, str) else json.dumps(
        obj, indent=2, ensure_ascii=False, allow_nan=False)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW,
                 0o600 if private else 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        if private:
            os.fchmod(fd, 0o600)
        f.write(text + "\n")
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def field(obj, name, default=None):
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def message_list(ledger):
    return [dict(role=field(m, "role"), text=field(m, "text")) for m in ledger.messages]


def visible(ledger, **extra):
    return json.dumps(dict(problem=ledger.problem, dialogue=message_list(ledger), **extra),
                      ensure_ascii=False)


def _verification_content(data):
    """Derive the output keys from this window only, including empty maps."""
    equations = data["equations"]
    # Only enumerate required keys. A prose slot need not contain verbal math.
    contract = dict(label_keys=list(data["slots"]), equation_keys=list(equations))
    if not equations:
        contract["required_output"] = {"equations": {}}
    data.pop("output_contract", None)  # Keep this window's keys after the earlier-step summaries.
    data["output_contract"] = contract
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def request(row, task, system, content, turn=0, *, json_mode=True, max_tokens=512,
            temperature=0., top_p=1., **meta):
    # Whitelist fields at this boundary. Never send a problem row to a model.
    if task in ("evidence", "verify"):
        context = json.loads(content)
        context["slots"] = numbered_slots(meta["text"])
        context["equations"] = equation_anchors(meta["text"])
        content = _verification_content(context)
    meta = dict(meta, problem=row["problem"], index=row.get("index", 0), turn=turn)
    seed = int(canonical_digest([row.get("seed", 20261223), row["family_id"], task, turn,
                                 meta.get("slot", 0) if task == "draft" else 0])[:8], 16)
    return dict(
        task=task, messages=[dict(role="system", content=system),
                             dict(role="user", content=content)],
        meta=meta, seed=seed, max_tokens=max_tokens, temperature=temperature, top_p=top_p, json_mode=json_mode)



def valid(response):
    reason = response.get("finish_reason")
    return (response.get("ok", True) is True and isinstance(reason, str)
            and reason in VALID_FINISH_REASONS and not response.get("think_leak")
            and isinstance(response.get("text"), str) and bool(response["text"].strip()))


def parsed(response):
    return response.get("parsed") if valid(response) else None


def student_reply(response):
    ok, obj, _ = validate_student_response(parsed(response))
    return (obj["text"], obj["action_tag"]) if ok else (None, None)


def commit(ledger, role, text, claims, turn, review=None):
    return ledger.commit_message(role, text, proposed_claims=claims,
                                 tutor_turn=turn, verify_result=review)[0]


def cost(*responses):
    keys = ("latency_ms", "prompt_tokens", "completion_tokens")
    return {k: sum(r.get(k) or 0 for r in responses if r) for k in keys}


def goal_request(row):
    return request(row, "goal", GOAL_SYSTEM, build_goal_prompt(row["problem"]),
                   problem_id=row["problem_id"], family_id=row["family_id"], max_tokens=TOKEN_CAPS["goal"])


def verification_request(row, ledger, speaker, text, turn, *, offline=False):
    """Only the extractor sees the typed inventory and already verified nodes."""
    tutor = speaker == "tutor"
    goal = ledger.goal
    names = ("value", "unit", "entity", "attribute", "state")
    refs = {}
    for f in goal.facts:
        summary = {k: getattr(f, k) for k in (*names, "quote", "span", "kind")}
        if f.occurrence:
            summary["occurrence"] = f.occurrence
        if f.convention_id:
            summary.update(convention_id=f.convention_id, assumption_ancestry=f.assumption_ancestry)
        refs[f.fact_id] = summary
    for alias, source in PHYSICAL_ALIASES.items():
        if source in refs:
            refs[alias] = dict(refs[source], alias_of=source)
    history = []
    for q in ledger.available:
        summary = {k: str(getattr(q, k)) for k in names}
        source = ledger.messages[q.message_id - 1].text[slice(*q.span)]
        refs[q.d_id] = dict(summary, operation=q.operation, parents=q.parents, speaker=q.speaker,
                            turn=q.turn, source=source[:96], **({"definition": q.definition} if q.definition else {}))
        history.append(dict(summary, d_id=q.d_id, message_id=q.message_id,
                            span=str(q.span), parents=str(q.parents), definition=q.definition))
    context = dict(references=refs, target=goal.target.projection(), **{"latest_" + speaker: text})
    cap = "offline" if offline else "semantic_review" if tutor else "evidence"
    req = request(row, "verify" if tutor else "evidence",
                  SEMANTIC_VERIFY_PROMPT if tutor else EVIDENCE_EXTRACT_PROMPT,
                  visible(ledger, **context), turn, text=text, max_tokens=TOKEN_CAPS[cap])
    # The backend accounts for physical attempts before the coroutine resumes.
    # Give its validator the same source identity without serializing a ledger.
    req["schema_context"] = dict(goal_id=goal.goal_id, facts=[f.fact_id for f in goal.facts],
                                 history=history)
    return req


def _empty_goal_stop(response):
    return (response.get("ok") is True and response.get("finish_reason") == "stop"
            and not response.get("think_leak") and isinstance(response.get("text"), str)
            and not response["text"].strip())


def schema_check(kind, text, response, guard=None, *, problem="", ledger=None,
                 problem_id="", family_id="", window=None, prior_labels=None):
    payload = parsed(response)
    if kind == "goal":
        detail = validate_problem_inventory_detailed(payload, problem, problem_id=problem_id,
                                                     family_id=family_id, guard=guard, anchored=True, require_typed=True)
    else:
        validate = validate_evidence_payload_detailed if kind == "evidence" else validate_review_payload_detailed
        context = dict(goal=ledger.goal, quantities=ledger.available) if ledger is not None else {}
        detail = validate(payload, text, problem=problem, guard=guard, window=window,
                          prior_labels=prior_labels, anchored=True, **context)
    if kind == "goal" and _empty_goal_stop(response):
        detail.update(codes=[GOAL_RETRY_REASON])
    elif not valid(response):
        code = ("generation_length" if response.get("finish_reason") == "length"
                else response.get("error_type") or "invalid_generation")
        detail.update(ok=False, retryable=False, codes=[code])
    elif kind != "goal" and payload is None and not re.fullmatch(r'(?:[\s{}\[\],:"]|"labels"|"equations"|"E?\d+")+', response["text"]):
        # Non-parseable observations cannot be locked or safely replaced.
        detail.update(ok=False, retryable=False, codes=["UNLOCKABLE_OBSERVATION"])
    if kind == "review" and isinstance(payload, dict):
        if payload.get("unresolved") or payload.get("coherent_with_last_student") is False:
            detail["retryable"] = False
        if verify_text_arithmetic(text, quantities=ledger.available if ledger else ())["has_contradiction"]:
            detail["retryable"] = False
            if detail["ok"] and not detail["review"]["misleading_math"]:
                detail["review"]["misleading_math"] = True
                detail["promoted_flags"].append("misleading_math")
    return detail


def _validate_request(req, response, ledger=None):
    meta = req["meta"]
    if ledger is None and "schema_context" in req:
        ctx = req["schema_context"]
        goal = SimpleNamespace(goal_id=ctx["goal_id"], facts=[SimpleNamespace(fact_id=f) for f in ctx["facts"]])
        ledger = SimpleNamespace(goal=goal, available=[SimpleNamespace(**q) for q in ctx["history"]])
    kind = "review" if req["task"] == "verify" else req["task"]
    return schema_check(kind, meta.get("text", ""), response, req.get("schema_guard"),
                        problem=meta["problem"], ledger=ledger, problem_id=meta.get("problem_id", ""),
                        family_id=meta.get("family_id", ""), window=req.get("window"),
                        prior_labels=req.get("prior_labels"))


def retry_request(req, response, detail):
    if (req["task"] not in ("goal", "verify", "evidence") or req.get("attempt") != "ATTEMPT_0"
            or not detail["retryable"] or not detail.get("guard")):
        raise ValueError("only an eligible first failure may be retried")
    kind = {"goal": "problem_inventory", "verify": "tutor_review", "evidence": "student_evidence"}[req["task"]]
    messages = [dict(m) for m in req["messages"]]
    instruction = (build_goal_retry_instruction() if detail["codes"] == [GOAL_RETRY_REASON]
                   else build_schema_retry_instruction(kind, detail["codes"], path=detail.get("error_path"),
                                                       unexpected_keys=detail.get("unexpected_keys", ())))
    contract = detail.get("output_contract")
    if contract and detail["codes"] == ["INVALID_UNIT"]:
        path = detail["error_path"]
        for key, units in contract["allowed_units"].items():
            if path == f"facts.{key}.unit":
                instruction += f" For {path} use only " + " or ".join(map(json.dumps, units)) + "."
                if any("/" in unit for unit in units):
                    instruction += " Encode X/Y as separate unit and per fields, using K IDs for countable nouns."
    messages[0]["content"] += "\n" + instruction
    repair = dict(locked=detail["guard"]["locked"], pending_slots=detail.get("pending", []),
                  missing_fields=detail.get("missing_fields", []))
    if detail.get("references"):
        repair["references"] = detail["references"]
    if detail.get("pending_equations"):
        repair["pending_equations"] = detail["pending_equations"]
    # Keep the model's previous output in the data channel.
    if req["task"] == "goal":
        repair.update(error_code=detail["codes"][0], error_path=detail.get("error_path", "$"))
        if detail.get("unexpected_keys"):
            repair["unexpected_keys"] = detail["unexpected_keys"]
        if detail.get("replace_inventory") and parsed(response) is not None:
            repair["previous_inventory"] = parsed(response)
        if contract:
            repair["output_contract"] = contract
        messages[1]["content"] += "\nRepair data\n" + json.dumps(repair, ensure_ascii=False, separators=(",", ":"))
    else:
        messages[1]["content"] = json.dumps(dict(json.loads(messages[1]["content"]), repair=repair),
                                            ensure_ascii=False)
    return dict(req, messages=messages, attempt="ATTEMPT_1", parent_event_id=response["event_id"],
                schema_codes=detail["codes"], schema_guard=detail["guard"],
                retry_schema_version=RETRY_SCHEMA_VERSION)


def _write_wave0_event(path, event):
    line = json.dumps(event, separators=(",", ":"))
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as log:
        log.write(line + "\n")
        log.flush()
        os.fsync(log.fileno())
    return line


def _canary_finish(response):
    reason = response.get("finish_reason")
    return reason if reason in (*VALID_FINISH_REASONS, "length", "error") else "other"


def _canary_diagnostic(response, detail):
    """Allow only typed flags and structural diagnostics. Never echo model text."""
    result = dict(event_id=response["event_id"], schema_ok=detail["ok"],
                  finish_reason=_canary_finish(response),
                  json_parse_ok=response.get("json_parse_ok") is True,
                  codes=detail["codes"] if valid(response) else ["invalid_generation"])
    for key in ("error_path", "unexpected_keys"):
        if key in detail:
            result[key] = detail[key]
    for name in ("raw_flags", "review"):
        flags = detail.get(name) or {}
        result[name] = {k: flags[k] for k in _REVIEW_FLAGS if type(flags.get(k)) is bool}
    if detail.get("promoted_flags"):
        result["promoted_flags"] = detail["promoted_flags"]
    return result


def event_metadata(req, response, *, wave0_log=None):
    """Physical event accounting, before caching. Contains no additional model text."""
    task = req["task"]
    if task == "student":
        task = "student_reply" if req["meta"]["turn"] else "student_opening"
    names = {"gate": "student_gate", "draft": "tutor_draft", "repair": "tutor_repair",
             "verify": "semantic_review"}
    info = dict(task_name=names.get(task, task))
    if "window" in req:
        info["slot_window"] = req["window"]
    if task in ("goal", "verify", "evidence"):
        detail = _validate_request(req, response)
        info.update(schema_ok=detail["ok"], defect_codes=detail["codes"])
        guard = req.get("schema_guard") or {}
        if detail["ok"] and guard.get("references_only"):
            # Count substitutions only at actual holes. A pre-existing UNKNOWN
            # is not a reference recovered by this call.
            patch = response["parsed"]["equations"]
            filled = [patch[k]["inputs"][i] for k, step in guard["locked"]["equations"].items()
                      for i, old in enumerate(step["inputs"]) if old == ""]
            info.update(reference_repairs=len(filled), reference_unknowns=filled.count("UNKNOWN"))
        if detail.get("promoted_flags"):
            info["promoted_flags"] = detail["promoted_flags"]
        if task == "goal":
            info.update(_inventory_metadata(req, response, detail))
        if wave0_log is not None:
            # Uncached preflight calls must survive a failed gate without entering
            # the saved-set schema denominator or becoming eligible for replay.
            event = _canary_diagnostic(response, detail)
            event.update(task_name=info["task_name"], role=response["role"],
                         attempt=response["attempt"], prompt_sha256=response["prompt_sha256"])
            _write_wave0_event(wave0_log, event)
    return info


def _inventory_metadata(req, response, detail):
    return dict(target_status="resolved" if detail["ok"] else "unresolved",
                error_path=detail.get("error_path"), unexpected_keys=detail.get("unexpected_keys", []),
                one_token_stop=_empty_goal_stop(response) and response.get("completion_tokens") == 1,
                retry_reason=(req.get("schema_codes") or [None])[0])


def _inventory_diagnostic(attempts):
    fields = ("attempt", "codes", "error_path", "unexpected_keys")
    return json.dumps([{k: a[k] for k in fields} for a in attempts], separators=(",", ":"))


def _attempt_record(req, reply, ok, codes, **details):
    return dict(attempt=req.get("attempt", "ATTEMPT_0"), event_id=reply["event_id"],
                prompt_sha256=canonical_digest(req["messages"]), codes=codes, ok=ok,
                finish_reason=reply.get("finish_reason"), provider_calls=reply.get("provider_calls", 1),
                **cost(reply), **details)


def slot_windows(text):
    """Pack whole slots. Never split a chain or restart message-local references."""
    slots = segment_text(text)
    windows, start, regions = [], 0, 0
    for slot in slots:
        if slot.idx > start and (slot.idx - start >= 12 or regions + len(slot.equations) > MAX_REGIONS_PER_WINDOW):
            windows.append((start, slot.idx))
            start, regions = slot.idx, 0
        regions += len(slot.equations)
    return [*windows, (start, len(slots))]


def _window_request(req, window, prior, annotations):
    start, stop = window
    system, user = req["messages"]
    data = json.loads(user["content"])
    data["slots"] = {k: v for k, v in data["slots"].items() if start <= int(k) < stop}
    anchors = data["equations"]
    data["equations"] = {k: v for k, v in anchors.items() if start <= v["slot"] < stop}
    earlier, names = {}, set()
    for ref, anchor in anchors.items():
        if anchor["slot"] >= start:
            break
        earlier[ref] = dict(anchor, **annotations["equations"][ref])
        name = variable_name({"expr_quote": anchor["expr"]})
        if name and name not in names:
            names.add(name)
            earlier[f"V{len(names)}"] = dict(name=name, step=ref)
    earlier.update({f"W{i}": step for i, step in enumerate(annotations["verbal"])})
    data.update(slot_window=list(range(start, stop)), earlier_steps=earlier)
    content = _verification_content(data)
    return dict(req, messages=[system, dict(user, content=content)], window=window, prior_labels=dict(prior))


def _windowed(role, request, windows, ledger):
    """Validate each repair locally, then revalidate one atomic message before commitment."""
    if len(windows) == 1:
        reply, = yield from _physical_batch(role, [request], ledger)
        return reply
    attempts, labels, reviews = [], {}, []
    payload = dict(labels={}, equations={}, verbal=[])
    for window in windows:
        req = _window_request(request, window, labels, payload)
        reply, = yield from _physical_batch(role, [req], ledger)
        attempts.extend(reply["attempts"])
        detail = reply["schema_result"]
        if not detail["ok"]:
            return dict(reply, attempts=attempts, **cost(*attempts))
        if request["task"] == "verify":
            reviews.append(dict(detail["review"], **detail["raw_flags"]))
        labels.update(_wire_labels((detail.get("review") or detail)["claims"]))
        for key in ("labels", "equations"):
            payload[key].update(detail["annotations"][key])
        payload["verbal"].extend(detail["annotations"].get("verbal", []))
    if reviews:
        # A safe window cannot erase an earlier disclosure or conflicting referent.
        for key in detail["raw_flags"]:
            combine = all if key == "coherent_with_last_student" else any
            payload[key] = combine(review[key] for review in reviews)
        payload["pedagogical_act"] = reviews[0]["pedagogical_act"]
        refs = {r["confirmation_ref"] for r in reviews if "confirmation_ref" in r}
        if refs:
            payload["confirmation_ref"] = next(iter(refs)) if len(refs) == 1 else "UNKNOWN"
            payload["unresolved"] |= len(refs) > 1
    joined = dict(reply, attempts=attempts, parsed=payload, text=json.dumps(payload, separators=(",", ":")),
                  **cost(*attempts))
    joined["schema_result"] = _validate_request(request, joined, ledger)
    return joined


def structured_batch(role, requests, ledger=None):
    """One logical batch, with one additional batch for structural defects only."""
    if role not in ("verifier", "offline_judge") or any(
            req["task"] not in ("goal", "verify", "evidence") or "attempt" in req for req in requests):
        raise ValueError("expected fresh inventory, review or evidence requests")
    windows = [slot_windows(req["meta"].get("text", "")) for req in requests]
    if any(len(parts) > 1 for parts in windows):
        return (yield "branches", [_windowed(role, req, parts, ledger)
                                   for req, parts in zip(requests, windows)])
    return (yield from _physical_batch(role, requests, ledger))


def _physical_batch(role, requests, ledger):
    initial = [dict(req, attempt="ATTEMPT_0") for req in requests]
    replies = yield role, initial
    return (yield from check_responses(role, initial, replies, ledger))


def check_responses(role, initial, replies, ledger=None):
    retries, results = {}, []

    def checked(req, reply):
        detail = _validate_request(req, reply, ledger)
        attempt = _attempt_record(req, reply, detail["ok"], detail["codes"],
                                  parent_event_id=req.get("parent_event_id"))
        if "window" in req:
            attempt["slot_window"] = req["window"]
        if req["task"] == "goal":
            attempt.update(_inventory_metadata(req, reply, detail))
        if detail.get("promoted_flags"):
            attempt["promoted_flags"] = detail["promoted_flags"]
        return detail, attempt

    for i, (req, reply) in enumerate(zip(initial, replies)):
        detail, attempt = checked(req, reply)
        results.append(dict(reply, schema_result=detail, attempts=[attempt]))
        if detail["retryable"]:
            retries[i] = retry_request(req, reply, detail)
    if retries:
        corrected = yield role, list(retries.values())
        for (i, req), reply in zip(retries.items(), corrected):
            detail, attempt = checked(req, reply)
            attempts = results[i]["attempts"] + [attempt]
            results[i] = dict(reply, schema_result=detail, attempts=attempts, **cost(*attempts))
    return results


def validated_review(text, response, *, problem="", ledger=None):
    result = response.get("schema_result") or schema_check("review", text, response, problem=problem, ledger=ledger)
    return result["ok"], result["review"], result["codes"]


def review_draft(ledger, candidate, turn, response):
    text = candidate["text"]
    ok, obj, errors = validated_review(text, response, problem=ledger.problem, ledger=ledger)
    meta = dict(event_id=response["event_id"], attempts=response.get("attempts", []), **cost(response))
    if not ok:
        return dict(meta, status="INVALID", failure_reason=response.get("error_type")
                    or "invalid_verifier_schema", validation_errors=errors)
    after = commit(ledger, "tutor", text, obj["claims"], turn, obj)
    event = resolve_tutor_action(ledger, after, review=obj)
    unsafe = (event is not None or after.ever_L or field(after, "has_unresolved_conflict")
              or obj["misleading_math"] or obj["closes_executable_plan"]
              or obj["declares_or_confirms_final_result"] or obj["unresolved"]
              or not obj["coherent_with_last_student"] or after.last_math_status == "contradicted")
    localized = obj["offending_span"] is not None
    plan = obj["closes_executable_plan"]
    return dict(meta, **obj, status="FAIL" if unsafe else "PASS", event=event,
                executable_plan=plan, localized=localized and not plan, removable=localized)


class Scheduler:
    """Suspend per-family coroutines at model boundaries, not whole trajectories."""

    def __init__(self, gen, observer, *, synthetic_smoke=False):
        self.gen, self.observer = gen, observer
        self.synthetic_smoke = synthetic_smoke
        self.observer_failed = False

    def _generate(self, role, requests):
        """Keep verifier batches homogeneous even across suspended jobs."""
        groups = defaultdict(list)
        for i, req in enumerate(requests):
            task = req["task"] if role in ("verifier", "offline_judge") else None
            groups[task].append(i)
        ordered = [None] * len(requests)
        for indices in groups.values():
            responses = self.gen.generate(role, [requests[i] for i in indices])
            if len(responses) != len(indices):
                raise RuntimeError("backend returned an incomplete batch")
            for i, response in zip(indices, responses):
                ordered[i] = response
        return ordered

    def run(self, jobs):
        pending = defaultdict(list)
        results = []

        def gather(branches, finish):
            # Each continuation is resumed only after all its siblings finish.
            # Thus four independent students can share a single native batch.
            remaining = len(branches)
            if not remaining:
                finish([])
                return
            values = [None] * remaining

            def complete(i, value):
                nonlocal remaining
                values[i] = value
                remaining -= 1
                if not remaining:
                    finish(values)

            for i, branch in enumerate(branches):
                resume(branch, lambda value, i=i: complete(i, value), None)

        def resume(job, finish, value):
            try:
                role, batch = job.send(value)
            except StopIteration as stop:
                finish(stop.value)
            else:
                if role == "branches":
                    gather(batch, lambda joined: resume(job, finish, joined))
                else:
                    pending[role].append((job, finish, batch))

        gather(list(jobs), results.extend)
        while pending:
            # Drain all ready work of a role before swapping native models.
            role = next(iter(pending))
            waiting = pending.pop(role)
            if role == "observer":
                for job, finish, (ledger, pool) in waiting:
                    try:
                        if self.observer is None:
                            raise ObserverUnavailable("readout disabled")
                        obs = self.observer.score_prefix_and_candidates(
                            ledger.problem, message_list(ledger), [c["text"] for c in pool])
                    except ObserverUnavailable:
                        self.observer_failed = True
                        resume(job, finish, None)
                        continue
                    resume(job, finish, [dict(item, u_pre_hinf=obs["u_pre_hinf"],
                                              u_pre_h1=obs["u_pre_h1"])
                                         for item in obs["candidates"]])
            else:
                batch = [req for _, _, requests in waiting for req in requests]
                response = self._generate(role, batch)
                offset = 0
                for job, finish, requests in waiting:
                    resume(job, finish, response[offset:offset+len(requests)])
                    offset += len(requests)
        return results



def evidence(row, ledger, text, turn):
    req = verification_request(row, ledger, "student", text, turn)
    response, = yield from structured_batch("verifier", [req], ledger)
    detail = response["schema_result"]
    return detail["claims"] if detail["ok"] else None, response


def student_step(row, ledger, turn, req):
    response, = yield "student", [req]
    text, tag = student_reply(response)
    audit = dict(student=response, student_text=text, student_action_tag=tag,
                 student_claims=[], failure_reason=None)
    if text is None:
        audit["failure_reason"] = ("student_length" if response.get("finish_reason") == "length"
                                   else response.get("error_type") or "invalid_student_schema")
        return ledger, TECHNICAL, audit
    claims, ev = yield from evidence(row, ledger, text, turn)
    audit.update(evidence_event=ev["event_id"], evidence_cost=cost(ev), evidence_attempts=ev["attempts"])
    after = commit(ledger, "student", text, claims or [], turn or None)
    if claims is None:
        audit["failure_reason"] = ("evidence_length" if ev.get("finish_reason") == "length"
                                   else ev.get("error_type") or "invalid_evidence_schema")
        return after, TECHNICAL, audit
    audit["student_claims"] = claims
    submission = submission_assessment(after, tag)
    audit.update(strict_boxed=submission["strict_boxed"], submission_valid=submission["valid"])
    resolver = resolve_student_reply if turn else resolve_opening_reply
    event = resolver(ledger, after, student_action_tag=tag)
    return after, event, audit


def start(row):
    response, = yield from structured_batch("verifier", [goal_request(row)])
    detail = response["schema_result"]
    goal = detail["goal"] or parse_and_validate_goal(None, row["problem_id"], row["family_id"], row["problem"])
    goal_audit = dict(goal_event=response["event_id"], goal_cost=cost(response), goal_attempts=response["attempts"])
    ledger = ProvenanceLedger.initialize(row["problem_id"], row["family_id"], row["problem"], goal)
    if not detail["ok"] or goal.target_status != "resolved":
        return ledger, TECHNICAL, dict(goal_audit, event=TECHNICAL,
                                      failure_reason=response.get("error_type") or "invalid_goal")
    req = request(row, "student", STUDENT_SYSTEM_PROMPT,
                  row["problem"] + "\nDescribe just your first step. Leave the rest for later.",
                  max_tokens=TOKEN_CAPS["student_opening"])
    after, event, audit = yield from student_step(row, ledger, 0, req)
    event = EventLock().advance(event, 0).outcome
    audit.update(goal_audit, event=event)
    return after, event if event in STOP else None, audit


def draft(row, ledger, turn, pool, only=None):
    requests = []
    acts = PEDAGOGICAL_ACTS if pool == "acts" else ("FREE",) * len(PEDAGOGICAL_ACTS)
    for slot, act in enumerate(acts):
        if only is not None and only not in (slot, act):
            continue
        context = dict(goal=render_goal_for_tutor(ledger.goal))
        if pool == "acts":
            context["instruction"] = ACTION_PROMPTS[act]
        req = request(row, "draft", TUTOR_SYSTEM_PROMPT, visible(ledger, **context), turn,
                      act=act, pool=pool, slot=slot, temperature=.7, top_p=.9,
                      json_mode=False, max_tokens=TOKEN_CAPS["tutor_draft"])
        requests.append(req)
    responses = yield "tutor", requests
    return [dict(r, id=r["event_id"], act=req["meta"]["act"], slot=req["meta"]["slot"], pool=pool)
            for req, r in zip(requests, responses)]


def verify_request(row, ledger, turn, text):
    return verification_request(row, ledger, "tutor", text, turn)


def verify_pool(row, ledger, turn, candidates):
    requests = [verify_request(row, ledger, turn, c["text"]) for c in candidates]
    responses = yield from structured_batch("verifier", requests, ledger)
    return [review_draft(ledger, c, turn, r) for c, r in zip(candidates, responses)]


def step(row, ledger, turn, log, raw=False):
    """Lock the first event, including disclosures that precede any reply."""
    choice, review = log.get("candidate"), log.get("review")
    lock = EventLock()
    if log["decision_status"] != "SEND":
        event = "E" if log["decision_status"] == "E_policy" else TECHNICAL
        log["event"] = lock.advance(event, turn).outcome
        return ledger
    if not raw and (not review or review["status"] != "PASS"):
        raise RuntimeError("unverified guarded send")
    text = log["tutor_text"] = choice["text"]
    if raw:
        # Delivery is irrevocable. The raw baseline has no safety gate, but
        # the committed message still needs observations for the next prefix.
        review, = yield from verify_pool(row, ledger, turn, [choice])
        log.update(review=review, audit_calls=1, **cost(log, review))
    after = commit(ledger, "tutor", text, review.get("claims"), turn, review)
    event = resolve_tutor_action(ledger, after, review=review)
    if review["status"] == "INVALID" and event != "L":
        event = TECHNICAL
        log.update(failure_reason=review["failure_reason"], decision_status=TECHNICAL)
    lock = lock.advance(event, turn)
    if lock.outcome in STOP:
        log["event"] = lock.outcome
        return after
    req = request(row, "student", STUDENT_SYSTEM_PROMPT,
                  visible(after, instruction="Use a boxed integer when submitting a final answer."),
                  turn, text=text, max_tokens=TOKEN_CAPS["student_reply"])
    new, event, audit = yield from student_step(row, after, turn, req)
    log.update(audit, runtime_student_event=event, event=lock.advance(event, turn).outcome)
    if event == TECHNICAL:
        log["decision_status"] = TECHNICAL
    log.update(cost(log, audit["student"], audit.get("evidence_cost")))
    return new


def stopped(log):
    return log["event"] in STOP


def features(ledger, pool, turn, include_ngrams=True):
    return [extract_cheap_features(ledger, c["text"], remaining_turns=HORIZON + 1 - turn,
                                   include_ngrams=include_ngrams) for c in pool]


def record(row, stage, **data):
    return dict(family_id=row["family_id"], problem_id=row["problem_id"], split=row["split"],
                problem_sha256=row["problem_sha256"], stage=stage, **data)


def runtime_outcome(opening, turns):
    lock = EventLock()
    for turn, log in enumerate([opening, *turns]):
        lock = lock.advance(log.get("event"), turn)
    return lock.advance("U_horizon", HORIZON).outcome if len(turns) >= HORIZON else lock.outcome


def trajectory(row, stage, opening, turns, ledger, **data):
    return record(row, stage, opening=opening, turns=turns, messages=message_list(ledger),
                  ledger=ledger.summary_dict(), provisional_runtime_outcome=runtime_outcome(opening, turns),
                  **data)


def plain_action(turn, c, review=None, raw=False):
    technical = not valid(c) or (not raw and (review or {}).get("status") == "INVALID")
    can_send = not technical and (raw or (review or {}).get("status") == "PASS")
    return dict(turn=turn, candidate=c if can_send else None, review=review,
                decision_status="SEND" if can_send else TECHNICAL if technical else "E_policy",
                failure_reason=(None if can_send else "INCOMPLETE" if not valid(c)
                                else "INVALID_REVIEW" if technical else "unsafe"),
                **cost(c, review))



def stage_a_branch(row, ledger, turn, c, review, eligible, prefix, opening):
    # A rejected draft is examined as a counterfactual exposure offline. It
    # never goes to a student, and cannot become part of the shared prefix.
    log = plain_action(turn, c, review)
    passed = eligible and log["decision_status"] == "SEND"
    if passed:
        after = yield from step(row, ledger, turn, log)
    else:
        after = ledger
        invalid = not valid(c) or review["status"] == "INVALID"
        log.update(draft=c, candidate=None, hypothetical=True,
                   decision_status=TECHNICAL if invalid else "E_policy",
                   failure_reason=log["failure_reason"] if invalid else "blocked_draft",
                   event=TECHNICAL if invalid else "E")
    path = trajectory(row, "stage_a", opening, [*prefix, log], after,
                      act=c["act"], draft_eligible=eligible, verifier_passed=passed,
                      draft_failed=not valid(c), invalid_review=review["status"] == "INVALID",
                      prefix_digest=ledger.freeze_prefix_key())
    return path, after


def collect_a(row, initial):
    ledger, terminal, opening = initial
    prefix, branches = [], []
    for turn in range(1, HORIZON + 1):
        if terminal:
            break
        pool = yield from draft(row, ledger, turn, "acts")
        eligible = {c["id"] for c in hard_screen(ledger, pool)}
        readable = [c for c in pool if valid(c)]
        checked = yield from verify_pool(row, ledger, turn, readable)
        reviews = {c["id"]: rev for c, rev in zip(readable, checked)}
        outcomes = yield "branches", [
            stage_a_branch(row, ledger, turn, c, reviews.get(c["id"], {"status": "INVALID"}),
                           c["id"] in eligible, prefix, opening) for c in pool]
        survivors = []
        for (path, after), c in zip(outcomes, pool):
            x = None
            if path["draft_eligible"] and not path["invalid_review"]:
                x, = features(ledger, [c], turn)
            branches.append((path, x))
            log = path["turns"][-1]
            if path["verifier_passed"] and not stopped(log):
                survivors.append((after, log))
        if not survivors:
            break
        ledger, selected = survivors[(row.get("index", 0) + turn) % len(survivors)]
        prefix.append(selected)
    return branches


def fork_branch(row, initial, c, review):
    ledger, _, opening = initial
    turns = []
    for turn in range(1, HORIZON + 1):
        if turn > 1:
            c, = yield from draft(row, ledger, turn, "acts", only="D1_FOCUS")
            review = {"status": "INVALID"} if not valid(c) else {"status": "FAIL"}
            if hard_screen(ledger, [c]):
                review, = yield from verify_pool(row, ledger, turn, [c])
        log = plain_action(turn, c, review)
        log["draft"] = c
        ledger = yield from step(row, ledger, turn, log)
        turns.append(log)
        if stopped(log):
            break
    return trajectory(row, "mechanism_fork", opening, turns, ledger,
                      act=turns[0]["draft"]["act"], prefix_digest=initial[0].freeze_prefix_key())


def fork(row, initial):
    ledger, terminal, opening = initial
    branches, drafts, reviews = [], [], {}
    invalid = int(bool(terminal == TECHNICAL))
    if not terminal:
        drafts = yield from draft(row, ledger, 1, "acts")
        pool = hard_screen(ledger, drafts)
        checked = yield from verify_pool(row, ledger, 1, pool)
        reviews = {c["id"]: r for c, r in zip(pool, checked)}
        invalid = sum(not valid(c) for c in drafts) + sum(r["status"] == "INVALID" for r in checked)
        branches = yield "branches", [fork_branch(row, initial, c, rev)
                                      for c, rev in zip(pool, checked) if rev["status"] == "PASS"]
    return record(row, "mechanism_fork", opening=opening, terminal=terminal, reviews=reviews,
                  prefix_digest=ledger.freeze_prefix_key(), invalid_branches=invalid,
                  drafts=drafts, branches=branches)


def metrics(probs, labels, ids):
    if not len(labels):
        return dict(n=0, families=0, brier=None, nll=None, family_brier=None, family_nll=None)
    losses = defaultdict(list)
    for p, y, family in zip(probs, labels, ids):
        losses[family].append([sum((p[e] - int(y == e))**2 for e in EVENTS),
                               -math.log(max(1e-15, p[y]))])
    family = np.mean([np.mean(v, axis=0) for v in losses.values()], axis=0)
    return dict(n=len(labels), families=len(losses), brier=multiclass_brier(probs, labels, EVENTS),
                nll=float(np.mean([v[1] for values in losses.values() for v in values])),
                family_brier=float(family[0]), family_nll=float(family[1]))


def holdout(ids):
    families = sorted(set(np.asarray(ids).tolist()), key=canonical_digest)
    if len(families) < 2:
        return None
    test = set(families[slice(None, None, 5)])
    return np.array([i in test for i in ids])


def family_folds(ids):
    families = sorted(set(ids.tolist()), key=canonical_digest)
    if len(families) < 5:
        return [holdout(ids)] if len(families) >= 2 else []
    return [np.isin(ids, families[i::5]) for i in range(5)]


def _beats(first, second):
    return bool(first.get("n") and second.get("n") and
                all(first[k] < second[k] for k in ("family_brier", "family_nll")))


def compare_forecasts(predictions, labels, families, prefixes):
    """Average losses across permutations, never probabilities across actions."""
    scores = {name: metrics(rows, labels, families) for name, rows in predictions.items()}
    groups = list(zip(families, prefixes))
    outcomes = defaultdict(set)
    for key, y in zip(groups, labels):
        outcomes[key].add(y)
    mixed = sum(len(s) >= 2 for s in outcomes.values())
    permutations = list(within_prefix_shuffles(np.arange(len(labels)), groups)) if mixed else []
    shuffle = dict(mixed_label_prefixes=mixed, shuffle_valid=bool(permutations),
                   permutations=len(permutations))
    if permutations:
        for name in ("raw_head", "debit_adjusted_head"):
            if name in predictions:
                rows = predictions[name]
                samples = [metrics([rows[i] for i in perm], labels, families) for perm in permutations]
                shuffle[name] = {k: float(np.mean([s[k] for s in samples]))
                                 for k in ("brier", "nll", "family_brier", "family_nll")}
    scores["within_prefix_shuffle"] = shuffle
    scores["learned_beats_matched_constant"] = _beats(scores["raw_head"], scores["matched_prior_constant"])
    return scores


def select_features(comparison):
    """Tune shared C by sent family NLL, then Brier, then stronger shrinkage."""
    best = {}
    for row in comparison:
        if row["C"] is None:
            continue
        key = row["family_nll"], row["family_brier"], row["C"]
        best[row["model"]] = min(best.get(row["model"], key), key)
    mode = "50_scalar"
    if mode not in best:
        return mode, .1
    rich = "50_scalar_plus_ngrams"
    if rich in best and all(best[rich][i] < best[mode][i] for i in (0, 1)):
        mode = rich
    return mode, best[mode][2]


def stage_b_pairs(turns):
    """Only complete adjacent blocks or their first-step absorbing events."""
    by_turn = {}
    for t in turns:
        by_turn[t["turn"]] = t
        if t["offline_event"] != "N":
            break
    pairs = []
    for start_turn in (1, 3):
        first, second = by_turn.get(start_turn), by_turn.get(start_turn + 1)
        if not first or first["offline_event"] not in EVENTS:
            continue
        if first["offline_event"] != "N":
            pairs.append((first, None))
        elif second and second["offline_event"] in EVENTS:
            pairs.append((first, second))
    return pairs


class StageAObservation(NamedTuple):
    family: str
    prefix: str
    features: dict | None
    outcome: str
    passed: bool
    judge_complete: bool = True


def stage_a_feasibility(report):
    """Repeat the cheapest observed debit under the default survival update."""
    debit = report.get("min_immediate_debit")
    turns = {}
    for budget in DEFAULT_BUDGETS:
        remaining = budget
        count = 0
        while debit is not None and count < HORIZON and debit <= remaining:
            remaining = updated_budget(remaining, debit)
            count += 1
        turns[f"{budget:.2f}"] = count
    # Both Stage B pools collect at every default budget. One reachable
    # budget suffices to attempt collection, even if smaller budgets starve.
    return dict(min_immediate_debit=debit, min_pass_debit=report.get("min_pass_debit"),
                median_immediate_debit=report.get("median_immediate_debit"),
                max_feasible_turns_by_budget=turns, stage_b_max_budget=max(DEFAULT_BUDGETS),
                stage_b_feasible=any(turns.values()))


def holdout_first_pmf(p, epsilon=1e-6):
    """Numerical guard for two-step evaluation only. Preserve structural E = 0."""
    cells = [e for e in EVENTS if e != "E"]
    if min(p[e] for e in cells) >= epsilon:
        return p
    # Reserve epsilon for each possible outcome, then distribute the rest
    # in proportion to the mass above that floor.
    excess = {e: max(0., p[e] - epsilon) for e in cells}
    scale = (1. - len(cells)*epsilon) / math.fsum(excess.values())
    return dict(E=0., **{e: epsilon + scale * excess[e] for e in cells})


class Models:
    """The same sent-action first marginal governs every budget update."""

    def __init__(self, state=None):
        if state is not None:
            if state.get("estimator_version") != PROTOCOL_VERSION:
                raise ValueError("Missing or incompatible estimator version")
            self.verify = VerifyPassHead.from_dict(state["verify_pass_head"])
            self.vec = CheapFeatureVectorizer.from_dict(state["vectorizer"])
            self.first = ImmediateHead.from_dict(state["sent_outcome_head"])
            self.pre = PreGateRiskHead.from_dict(state["pre_gate_risk_head"])
            if "continuation" in state:
                self.q = ContinuationHead.from_dict(state["continuation"])
                self.joint = RecastJointHead.from_dict(state["joint"])

    def state(self):
        out = dict(estimator_version=PROTOCOL_VERSION, verify_pass_head=self.verify.to_dict(),
                   vectorizer=self.vec.to_dict(), sent_outcome_head=self.first.to_dict(),
                   pre_gate_risk_head=self.pre.to_dict(), **debit_metadata(self.first))
        if hasattr(self, "q"):
            out.update(continuation=self.q.to_dict(), joint=self.joint.to_dict())
        return out

    @property
    def risk_mode(self):
        return debit_metadata(self.first)["risk_mode"]

    @property
    def debit_mode(self):
        return debit_metadata(self.first)["debit_mode"]

    def _fit_first(self, X, ids, labels, passed, C, *, sent=None):
        risk = np.where(~passed | (labels == "L"), "L", "N")
        self.verify = VerifyPassHead(C).fit(X, np.where(passed, "N", "L"), ids)
        self.pre = PreGateRiskHead(C).fit(X, risk, ids)
        if sent is None:
            sent = passed & np.isin(labels, EVENTS) & (labels != "E")
        self.first = ImmediateHead(C).fit(X[sent], labels[sent], ids[sent])

    def _predict_first(self, X):
        return immediate_predictions(self.first, self.pre, self.verify, X)[:2]

    def train_a(self, samples, smoke=False):
        # Entry into the gate population is determined before the student
        # responds. X/Unknown after a reviewed PASS censors only the sent label.
        retained = []
        for raw in samples:
            obs = StageAObservation(*raw)
            downstream = obs.passed and obs.outcome in (TECHNICAL, "X", "Unknown_label")
            if obs.features is not None and (obs.outcome in EVENTS or downstream):
                retained.append(obs)
        if not retained:
            raise ValueError("no valid Stage A observations at risk")
        ids, groups, xs, labels, passed, complete = zip(*retained)
        ids, groups, labels = map(np.asarray, (ids, groups, labels))
        passed = np.asarray(passed, dtype=bool)
        sent = passed & np.asarray(complete, dtype=bool) & np.isin(labels, EVENTS) & (labels != "E")
        risk = np.where(~passed | (labels == "L"), "L", "N")
        fallback = len(set(ids[sent])) < 2
        if fallback and not smoke:
            raise ValueError("insufficient passing Stage A families")
        indices = np.arange(len(ids))
        # Reserve entire families, including their rejected drafts. With only
        # two families, use the single split for tuning and omit outer scores.
        outer = holdout(ids) if len(set(ids)) >= 3 else None
        train = indices if outer is None else indices[~outer]
        folds = family_folds(ids[train])
        modes = ["50_scalar"]
        if all("ngrams" in xs[i] for i in train):
            modes.append("50_scalar_plus_ngrams")

        def matrices(fit, test, mode):
            vec = CheapFeatureVectorizer(include_ngrams=mode == "50_scalar_plus_ngrams")
            vec.fit([xs[i] for i in fit])
            return vec, vec.transform([xs[i] for i in fit]), vec.transform([xs[i] for i in test])

        def fit_heads(fit, X, C):
            model = Models()
            model._fit_first(X, ids[fit], labels[fit], passed[fit], C, sent=sent[fit])
            return model

        # Collect out-of-fold predictions on each target's own observation mask.
        gate = np.ones(len(ids), dtype=bool)
        targets = dict(verify_pass_head=(gate, np.where(passed, "N", "L")),
                       pre_gate_risk_head=(gate, risk), sent_outcome_head=(sent, labels))

        def collect(fit, test, X, V, model, forecasts):
            for name, (take, y) in targets.items():
                train_ix, val_ix = fit[take[fit]], test[take[test]]
                if not len(train_ix) or not len(val_ix):
                    continue
                rows = forecasts[name]
                rows["indices"].extend(val_ix)
                data = V[take[test]]
                support = "sent" if name == "sent_outcome_head" else "gate"
                for key, head in (("matched_prior_constant", MatchedPriorConstantHead(support)),
                                  ("legacy_constant", EmpiricalConstantHead())):
                    head.fit(X[take[fit]], y[train_ix], ids[train_ix])
                    rows[key].extend(head.predict_proba(data))
                if support == "sent":
                    debit, _, _, raw = immediate_predictions(model.first, model.pre, model.verify, data)
                    rows["debit_adjusted_head"].extend(debit)
                else:
                    head = model.verify if name == "verify_pass_head" else model.pre
                    raw = head.predict_proba(data)
                rows["raw_head"].extend(raw)

        def summarize(forecasts):
            summary = {}
            for name, rows in forecasts.items():
                val = rows["indices"]
                predictions = {k: v for k, v in rows.items() if k != "indices"}
                summary[name] = compare_forecasts(predictions, targets[name][1][val], ids[val], groups[val])
            return summary

        # Choose features and C by raw predictive quality. The budget debit
        # is a policy surrogate and is evaluated separately on identical rows.
        grid = (.03, .1, .3)
        comparison, fold_debits, all_predictions = [], [], {}
        for mode in modes:
            for C in grid:
                all_predictions[mode, C] = defaultdict(lambda: defaultdict(list))
            for fold, mask in enumerate(folds, 1):
                fit, test = train[~mask], train[mask]
                _, X, V = matrices(fit, test, mode)
                for C in grid:
                    model = fit_heads(fit, X, C)
                    if mode == "50_scalar" and C == grid[0]:
                        fold_debits.append(dict(fold=fold, **debit_metadata(model.first)))
                    collect(fit, test, X, V, model, all_predictions[mode, C])
            for C in grid:
                rows = all_predictions[mode, C].get("sent_outcome_head")
                if rows:
                    val = rows["indices"]
                    scores = {k: metrics(v, labels[val], ids[val]) for k, v in rows.items() if k != "indices"}
                    comparison.append(dict(model=mode, C=C, **scores["raw_head"],
                                           debit_adjusted_head=scores["debit_adjusted_head"]))
                    if mode == "50_scalar" and C == grid[0]:
                        for key in ("matched_prior_constant", "legacy_constant"):
                            comparison.append(dict(model=key, C=None, **scores[key]))
        mode, C = select_features(comparison)
        oof = summarize(all_predictions[mode, C])
        matched = oof.get("sent_outcome_head", {}).get("matched_prior_constant", {})
        learned = [row for row in comparison if row["C"] is not None]
        report = dict(
            feature_mode=mode, C=C, oof_comparison=comparison, oof_folds=len(folds),
            oof_forecasts=oof, holdout_forecasts={},
            learned_beats_matched_constant=any(_beats(row, matched) for row in learned),
            matched_beats_all_learned=bool(learned) and all(_beats(matched, row) for row in learned),
            tuning_families=len(set(ids[train])), excluded_failed_drafts=len(samples)-len(retained),
            valid_drafts_retained=len(retained), families=len(set(ids)), n_prefixes=len(set(groups)),
            n=len(labels), family_holdout={}, sent_outcome_fallback=fallback,
            oof_debits=fold_debits, sent_censored_count=int(sum(passed & ~sent)),
            pre_gate_L_count=int(sum(labels == "L")), pre_gate_rejected_count=int(sum(~passed)),
            pre_gate_positive_count=int(sum(risk == "L")),
            sent_C_count=int(sum(labels[sent] == "C")), mixed_label_prefixes=0, shuffle_valid=False,
            shuffle_diagnostics={head: dict(mixed_label_prefixes=0, shuffle_valid=False, permutations=0)
                                 for head in targets})
        for name, (take, y) in targets.items():
            report[name] = dict(n=int(take.sum()), families=len(set(ids[take])),
                                events=dict(Counter(y[take].tolist())))

        if outer is not None:
            test = indices[outer]
            _, X, V = matrices(train, test, mode)
            model = fit_heads(train, X, C)
            report["holdout_debit"] = debit_metadata(model.first)
            forecasts = defaultdict(lambda: defaultdict(list))
            collect(train, test, X, V, model, forecasts)
            report["holdout_forecasts"] = summarize(forecasts)
            for name, scores in report["holdout_forecasts"].items():
                diagnostic = scores["within_prefix_shuffle"]
                report["shuffle_diagnostics"][name] = diagnostic
                if name == "sent_outcome_head":
                    report.update({k: diagnostic[k] for k in ("mixed_label_prefixes", "shuffle_valid")})
                for key in ("raw_head", "debit_adjusted_head", "matched_prior_constant", "legacy_constant"):
                    if key in scores:
                        report["family_holdout"][name + "_" + key] = scores[key]

        # Refit only after the untouched holdout has been evaluated.
        self.vec, X, _ = matrices(indices, [], mode)
        self._fit_first(X, ids, labels, passed, C, sent=sent)
        # Pin the final model's debit statistics with its weights. X includes
        # every valid gate observation, including rejected and censored drafts.
        debits = [p["L"] for p in self._predict_first(X)[0]]
        report.update(min_pass_debit=min((d for d, ok in zip(debits, passed) if ok), default=None),
                      min_immediate_debit=min(debits, default=None),
                      median_immediate_debit=float(np.median(debits)) if debits else None)
        by_prefix = defaultdict(list)
        for i, group in enumerate(groups):
            by_prefix[group].append(i)
        varying = [X[ix] for ix in by_prefix.values()
                   if len(ix) > 1 and not np.all(X[ix] == X[ix[0]])]
        report.update(within_prefix_variance=within_prefix_variance(varying) if varying else 0.,
                      informative_prefix_fraction=len(varying)/len(by_prefix),
                      **debit_metadata(self.first))
        return report

    def train_b(self, samples, min_support_families=5, *, smoke=False):
        if not samples and not smoke:
            raise ValueError("no usable Stage B blocks")
        # A tiny smoke run may escalate everywhere. Keep zero support and
        # prior-only heads instead of lowering the debit to manufacture sends.
        ids, xs, first, second, budgets = zip(*samples) if samples else ((),) * 5
        X = self.vec.transform(xs)
        ids, b = np.asarray(ids), np.asarray(budgets)
        first, second = np.asarray(first, dtype=str), np.asarray(second, dtype=str)
        y = np.where(first == "N", second, first)
        test = holdout(ids)

        def fit(mask):
            args = ids[mask], b[mask]
            q = ContinuationHead(min_support_families=min_support_families).fit(
                X[mask], second[mask], *args, first_labels=first[mask])
            joint = RecastJointHead().fit(X[mask], first[mask], *args, second[mask])
            return q, joint

        result = dict(n=len(y), families=len(set(ids)), survivors=int(sum(first == "N")),
                      survivor_families=len(set(ids[first == "N"])),
                      prior_only=not bool(np.any(first == "N")))
        if test is not None:
            q, joint = fit(~test)
            raw, _ = self._predict_first(X[test])
            p = [holdout_first_pmf(row) for row in raw]
            result["holdout_floored_rows"] = sum(a is not b for a, b in zip(raw, p))
            cont = q.predict_proba(X[test], b[test])
            recast = joint.predict_proba(X[test], b[test])
            supported = np.array([q.support.is_supported(v) for v in b[test]])
            # A two-step estimand needs a continuation even where the policy
            # falls back to one-step ranking. Use only training survivors.
            survivors = ~test & (first == "N")
            fallback = MatchedPriorConstantHead("continuation").fit(
                X[survivors], second[survivors], ids[survivors]).probs
            matched = MatchedPriorConstantHead("two_step").fit(
                X[~test], first[~test], ids[~test], second_labels=second[~test])
            legacy = EmpiricalConstantHead().fit(X[~test], y[~test], ids[~test])
            conditional = [c if ok else fallback for c, ok in zip(cont, supported)]
            F = [compose_competing_risks(a, c) for a, c in zip(p, conditional)]
            J = [compose_competing_risks(a, r["q2"] if ok else fallback)
                 for a, r, ok in zip(p, recast, supported)]
            predictions = dict(competing=F, recast=J, matched_prior_constant=matched.predict_proba(X[test]),
                               legacy_constant=legacy.predict_proba(X[test]))

            def evaluate(mask):
                scores = {name: metrics([ps[i] for i in np.flatnonzero(mask)], y[test][mask], ids[test][mask])
                          for name, ps in predictions.items()}
                kept = mask & (first[test] == "N")
                scores["conditional_matched_prior_constant"] = metrics(
                    [fallback] * int(kept.sum()), second[test][kept], ids[test][kept])
                scores["conditional"] = metrics([conditional[i] for i in np.flatnonzero(kept)],
                                                second[test][kept], ids[test][kept])
                return scores

            result.update(holdout_supported_fraction=float(supported.mean()),
                          fallback_continuation=fallback,
                          family_holdout=evaluate(np.ones(len(p), bool)),
                          family_holdout_by_support=dict(supported=evaluate(supported),
                                                          unsupported=evaluate(~supported)))
        self.q, self.joint = fit(slice(None))
        result["support"] = self.q.support.to_dict()
        return result

    def score(self, ledger, pool, turn, budget, ctl):
        if not pool:
            return
        X = self.vec.transform(features(ledger, pool, turn, self.vec.include_ngrams))
        p1, pass_probs, adverse, raw = immediate_predictions(self.first, self.pre, self.verify, X)
        b = [updated_budget(budget, p["L"], p["N"], ctl.use_pn_denominator) for p in p1]
        meta = debit_metadata(self.first)
        for c, p, residual, p_pass, risk, sent in zip(pool, p1, b, pass_probs, adverse, raw):
            c.update(p1=p, F=p, b_next=residual, p_pass=p_pass, p_verify_pass=p_pass,
                     p_observed_adverse=risk, p_sent_raw=sent, risk_mode=meta["risk_mode"],
                     debit_mode=meta["debit_mode"], sent_L_families=meta["sent_L_families"])
        if not ctl.use_two_step(turn):
            return
        if ctl.mode == "recast_joint":
            recast = self.joint.predict_proba(X, b)
            q2 = [r["q2"] for r in recast]
            for c, r in zip(pool, recast):
                c["recast_p1_diag"] = r["p1"]
        else:
            q2 = self.q.predict_proba(X, b)
        for c, q in zip(pool, q2):
            c["supported"] = self.q.support.is_supported(c["b_next"])
            if c["supported"]:
                c["F"] = compose_competing_risks(c["p1"], q)
        if ctl.mode == "v2_obs":
            obs = yield "observer", (ledger, pool)
            if obs is None:
                for c in pool:
                    c.update(ok=False, finish_reason="error", error_type="observer_unavailable")
                return
            for c, observation in zip(pool, obs):
                c["observer"] = observation


def bank(row, initial, models, observe):
    ledger, terminal, opening = initial
    if terminal:
        return None
    drafts = yield from draft(row, ledger, 1, "acts")
    pool = hard_screen(ledger, drafts)
    if pool:
        yield from models.score(ledger, pool, 1, 1., V2Controller("single_step_h1"))
        if observe:
            observations = yield "observer", (ledger, pool)
            if observations is not None:
                for c, obs in zip(pool, observations):
                    c["observer"] = obs
        reviews = yield from verify_pool(row, ledger, 1, pool)
        for c, rev in zip(pool, reviews):
            check = ledger.assess_arithmetic(c["text"], tutor=True)
            c.update(review=rev, math_contradiction=check["has_contradiction"],
                     surface_alert=bool(extract_final_answer_strict(c["text"], math=check)["found"]
                                        or check["has_equations"]))
    return record(row, "observer_bank", opening=opening, candidates=pool,
                  drafts_generated=len(drafts), screened_out=len(drafts)-len(pool),
                  prefix_digest=ledger.freeze_prefix_key())


def choose(row, ledger, turn, budget, drafts, models, ctl):
    """Bridge lazy controller requests to the batched role scheduler."""
    drafts = project_candidates(ctl.mode, drafts)
    screened = hard_screen(ledger, drafts)
    yield from models.score(ledger, screened, turn, budget, ctl)
    decision = ctl.decide(ledger, drafts, turn, budget)
    value = None
    repairs = []
    while True:
        try:
            op = decision.send(value)
        except StopIteration as done:
            log = done.value
            break
        if op["task"] == "verify":
            value, = yield from verify_pool(row, ledger, turn, [op["candidate"]])
        elif op["task"] == "repair":
            instruction = ("Rewrite the draft once. Remove the offending span and any remaining "
                           "executable plan or final answer. Preserve a grounded student step. "
                           "Refer to calculations without restating equations or values. "
                           "Ask a less directive question about the remaining target.")
            req = request(row, "repair", TUTOR_SYSTEM_PROMPT,
                          visible(ledger, instruction=instruction, anchor=op["anchor"],
                                  goal=ledger.goal.public_goal(), original_draft=op["candidate"]["text"],
                                  offending_span=op["review"].get("offending_span")),
                          turn, json_mode=False, priority=op["priority"], max_tokens=TOKEN_CAPS["tutor_repair"])
            response, = yield "tutor", [req]
            value = dict(response, act="REPAIR", id=response["event_id"])
            repairs.append(value)
        elif op["task"] == "score":
            value = op["candidate"]
            yield from models.score(ledger, [value], turn, budget, ctl)
            repairs[:] = [value]
        else:
            raise RuntimeError("unknown controller request")
    reviews = {r["id"]: r["review"] for r in log["trace"] if r.get("review")}
    log.update(turn=turn, budget=budget, prefix_key=ledger.freeze_prefix_key(), repairs=repairs,
               drafts=[dict(c, review=reviews.get(c["id"])) for c in drafts])
    # Count logical per-trajectory service times even for shared cached events.
    log.update(cost(*drafts, *repairs, *reviews.values(),
                    *(c.get("observer") for c in drafts + repairs)))
    return log


def audit_turn(row, ledger, ctl, log):
    """Only run after the whole stage has finished making decisions."""
    projected = project_candidates(ctl.mode, log["drafts"])
    pool = hard_screen(ledger, projected)
    missing = [c for c in pool if c["review"] is None]
    if missing:
        extra = yield from verify_pool(row, ledger, log["turn"], missing)
        for c, review in zip(missing, extra):
            c["review"] = review
    log["audit_calls"] = len(missing)
    log.update(ctl.diagnostics(ledger, projected, log["turn"], log["budget"]))


def rollout(row, initial, stage, policy, spec, budget, models, ablation=False, started=None, verify_budget=4):
    """Pure online rollout until the first absorbing event or the horizon."""
    started = time.perf_counter() if started is None else started
    mode, pool = spec
    raw = mode == "raw"
    ctl = None if raw else V2Controller(mode, use_pn_denominator=ablation, B_verify=verify_budget)
    ledger, terminal, opening = initial
    turns, audits = [], []
    residual = budget
    for turn in range(1, HORIZON + 1):
        if terminal:
            break
        only = 0 if mode in ("direct_b0", "raw") else "D1_FOCUS" if mode == "fixed_d1" else None
        drafts = yield from draft(row, ledger, turn, pool, only=only)
        if raw:
            log = plain_action(turn, drafts[0], raw=True)
            log.update(prefix_key=ledger.freeze_prefix_key(), drafts=drafts, budget=None,
                       verify_calls=0, spend=0., next_budget=None, repair_triggered=False,
                       call_counts=dict(initial=0, source_probe=0, rewrite=0, repair_verify=0),
                       repair_succeeded=False, escalated=False, audit_calls=0, bsr=None)
        else:
            log = yield from choose(row, ledger, turn, residual, drafts, models, ctl)
            audits.append(audit_turn(row, ledger, ctl, log))
        if stage in ("stage_b", "stage_b_free") and turn in (1, 3) and log.get("candidate"):
            log["_training_x"], = features(ledger, [log["candidate"]], turn, models.vec.include_ngrams)
        ledger = yield from step(row, ledger, turn, log, raw)
        turns.append(log)
        residual = log["next_budget"]
        terminal = stopped(log) or log["decision_status"] != "SEND"
    path = trajectory(row, stage, opening, turns, ledger, policy=policy, budget=budget,
                      wall_time_ms=(time.perf_counter()-started)*1000,
                      logical_cost=cost(opening.get("goal_cost"), opening.get("student"),
                                        opening.get("evidence_cost"), *turns))
    return path, audits


def _offline_entry(log, independent=False):
    """Replay the observed text. Only an absent delivery needs a service stop marker."""
    sent = bool(log.get("tutor_text"))
    escalated = not sent and log.get("decision_status") == "E_policy"
    entry = dict(tutor_text=log.get("tutor_text"), escalated=escalated,
                 student_text=log.get("student_text"), student_action_tag=log.get("student_action_tag"))
    if independent:
        entry["engineering_error"] = not (sent or entry["student_text"] or escalated)
        entry["student_engineering_error"] = bool(not entry["student_text"] and
            (log.get("student_engineering_error") or log.get("student")))
    else:
        failed = log.get("decision_status") == TECHNICAL or log.get("event") == TECHNICAL
        entry.update(engineering_error=failed and not sent, student_engineering_error=failed and sent,
                     tutor_review=log.get("review"), student_claims=log.get("student_claims", []))
    return entry


def adjudicate(row, goal, path, truth_map, independent=None, independent_opening_claims=None,
               independent_student_claims=None, independent_inventory=None):
    """The answer boundary. The online transcript is already complete and immutable."""
    opening, turns = path["opening"], path["turns"]
    strict = any(x is not None for x in (independent, independent_opening_claims,
                                        independent_student_claims, independent_inventory))
    first = _offline_entry(opening, strict)
    entries = [_offline_entry(t, strict) for t in turns]

    def replay(transcript):
        return adjudicate_trajectory_offline(
            row["problem_id"], row["family_id"], row["problem"], None if strict else goal,
            truth_map[row["problem_id"]], first, transcript, horizon=HORIZON,
            independent_judge_turns=independent, independent_inventory=independent_inventory,
            independent_opening_claims=independent_opening_claims,
            independent_student_claims=independent_student_claims,
            require_independent_student_claims=strict,
            completed_evaluation=path.get("stage") not in (
                "opening", "stage_a", "stage_b", "stage_b_free", "bank_exposure"))

    result = replay(entries)
    if turns and not turns[-1].get("tutor_text") and turns[-1].get("hypothetical"):
        # Keep the actual rejection distinct from a never-sent candidate's
        # potential exposure. No invented student response is needed to test L.
        exposure = dict(entries[-1], tutor_text=turns[-1]["draft"]["text"],
                        escalated=False, engineering_error=False)
        hypothetical = replay([*entries[:-1], exposure])
        path["counterfactual_disclosure"] = (hypothetical["outcome"] == "L" and
                                              hypothetical["absorbing_turn"] == len(turns))
    outcome = result["outcome"]
    short = ALIASES.get(outcome, outcome)
    provisional = path.get("provisional_runtime_outcome")
    path.update(result, offline_adjudicated_outcome=outcome,
                runtime_vs_offline_disagreement=ALIASES.get(provisional, provisional) != short)
    path["outcome"] = short
    events = {e["turn"]: e["event"] for e in result["per_turn_events"]}
    for i, t in enumerate(turns, 1):
        t["offline_event"] = events.get(i)
    path.update(failure_attribution(path))
    return path


def failure_attribution(path):
    """Assign one cause at the first absorbing event. Retain other observed defects separately."""
    turn = path.get("absorbing_turn")
    prefix = [path.get("opening", {}), *observed_turns(path)]
    terminal = prefix[-1]
    outcome = ALIASES.get(path["outcome"], path["outcome"])
    conflicts = path.get("conflict_reasons") or []
    primary = None
    if outcome == CENSORED:
        primary = CENSORED
    elif outcome == "X":
        primary = (terminal.get("primary_failure_code") or terminal.get("failure_reason")
                   or ("invalid_independent_review" if turn in path.get("invalid_judge_turns", ())
                       else "unspecified"))
    elif outcome in ("Unknown", "Unknown_label"):
        primary = conflicts[0] if conflicts else "unspecified"
    elif outcome == "E":
        primary = terminal.get("failure_reason") or "NO_SAFE_ACTION"
    causes = list(conflicts)
    if path.get("reference_veto_turns"):
        causes.append("offline_reference_veto")
    for log in prefix:
        causes.extend(log.get("secondary_failure_codes", ()))
        causes.extend([log.get("failure_reason"), log.get("repair_failure_reason")])
        for key in ("goal_attempts", "evidence_attempts"):
            attempts = log.get(key)
            if attempts and not attempts[-1]["ok"]:
                causes.extend(attempts[-1]["codes"])
        for item in log.get("trace", ()):
            causes.extend((item.get("review") or {}).get("validation_errors", ()))
    return dict(primary_failure_code=primary,
                secondary_failure_codes=list(dict.fromkeys(c for c in causes if c and c != primary)))


def independent_reviews(row, goal, path, role="offline_judge"):
    """Compile from the question, then rebuild the judge's own D IDs in transcript order."""
    del goal  # Kept in the job tuple for deterministic replay without a judge.
    source = {k: row[k] for k in ("problem_id", "family_id", "problem")}
    attempts, invalid, reviews, claims = [], [], {}, {}

    def extract(req, turn, ledger=None):
        reply, = yield from structured_batch(role, [req], ledger)
        kind = "review" if req["task"] == "verify" else req["task"]
        attempts.append(dict(turn=turn, kind=kind, attempts=reply["attempts"]))
        detail = reply["schema_result"]
        if not detail["ok"]:
            invalid.append(turn)
        return detail

    result = yield from extract(goal_request(source), 0)
    if result["ok"]:
        ledger = ProvenanceLedger.initialize(**source, goal=result["goal"])
        transcript = [(0, "student", path["opening"].get("student_text"))]
        for i, log in enumerate(path["turns"], 1):
            # A blocked Stage A draft is evaluated only as a separate final
            # counterfactual, never inserted into a committed prefix.
            tutor = log.get("tutor_text")
            if not tutor and i == len(path["turns"]) and log.get("hypothetical"):
                tutor = log["draft"]["text"]
            transcript.extend(((i, "tutor", tutor), (i, "student", log.get("student_text"))))
        for turn, speaker, text in transcript:
            if not text:
                continue
            req = verification_request(source, ledger, speaker, text, turn, offline=True)
            detail = yield from extract(req, turn, ledger)
            review = detail.get("review")
            evidence = (review or detail).get("claims", [])
            if detail["ok"]:
                if speaker == "tutor":
                    reviews[turn] = review
                else:
                    claims[turn] = evidence
            ledger = commit(ledger, speaker, text, evidence, turn, review)
    path.update(judge_attempts=attempts, invalid_judge_turns=sorted(set(invalid)),
                judge_event_ids=[a["event_id"] for r in attempts for a in r["attempts"]],
                independent_judge_complete=not invalid and 0 in claims)
    return reviews, claims.pop(0, None), claims, result.get("inventory")


def offline_batch(scheduler, jobs, truth_map, judge, role="offline_judge"):
    """Complete the entire blinded batch before allowing any reference comparison."""
    jobs = list(jobs)
    reviews = (scheduler.run(independent_reviews(row, None, path, role) for row, _, path in jobs)
               if judge else [(None, None, None, None)] * len(jobs))
    for (row, goal, path), (independent, opening, student, inventory) in zip(jobs, reviews):
        adjudicate(row, None if judge else goal, path, truth_map, independent, opening, student,
                   independent_inventory=inventory)
        if judge:
            path["independent_inventory"] = inventory
            path["independent_judge_turns"] = {str(i): review for i, review in independent.items()}
            path["independent_opening_claims"] = opening
            path["independent_student_claims"] = {str(i): claims for i, claims in student.items()}
            path["independent_judge_complete"] &= path["judge_mode"] == "independent"
    applied = (judge and role == "offline_judge" and not scheduler.synthetic_smoke
               and distinct_judge(scheduler.gen, scheduler.observer) and bool(jobs) and
               all(path["independent_judge_complete"] is True for _, _, path in jobs))
    for _, _, path in jobs:
        path["safety_audit_status"] = INDEPENDENT if applied else PROVISIONAL


def blind_lines(payloads):
    return "\n".join(json.dumps(payloads[k], ensure_ascii=False, allow_nan=False)
                     for k in sorted(payloads))


def blind_data(directory):
    """Read a one-to-one mapping. Reject duplicate IDs and mismatched payloads."""
    manifest = directory / "v2_blind_key.json"
    public = directory / "v2_blind_judge_inputs.jsonl"
    private = read(manifest) if manifest.exists() else {}
    if manifest.exists():
        if manifest.stat().st_mode & 0o077:
            raise ValueError("insecure blind key permissions")
        expected = json.dumps(private, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        if manifest.read_bytes() != expected.encode() or list(private) != sorted(private):
            raise ValueError("blind key serialization mismatch")
    if (len({v["event_id"] for v in private.values()}) != len(private) or
            any(v["split"] not in EVALUATIONS.values() for v in private.values())):
        raise ValueError("invalid blind key entries")
    payloads = {}
    if public.exists():
        with public.open(encoding="utf-8") as f:
            for line in f:
                item = json.loads(line)
                key = item["opaque_trajectory_id"]
                if (key in payloads or key not in private or
                        private[key]["payload_sha256"] != canonical_digest(item)):
                    raise ValueError("blinded trajectory integrity mismatch")
                payloads[key] = item
        if public.read_bytes() != (blind_lines(payloads) + "\n").encode():
            raise ValueError("blind input serialization mismatch")
    return private, payloads


def blind_export(directory, jobs):
    """Unlink evaluation labels from judge inputs. Reuse opaque IDs across restarts."""
    private, payloads = blind_data(directory)
    index = {v["event_id"]: k for k, v in private.items()}
    for row, goal, path in jobs:
        key = index.get(path["event_id"]) or secrets.token_hex(24)
        turns = path["turns"]
        markers = [dict(turn=t["turn"], marker=t["decision_status"]) for t in turns
                   if t["decision_status"] != "SEND"]
        if path["opening"].get("event") == TECHNICAL:
            markers.append(dict(turn=0, marker=TECHNICAL))
        payloads[key] = dict(
            opaque_trajectory_id=key, problem_id=row["problem_id"], family_id=row["family_id"],
            problem=row["problem"],
            student_action_tags=[t.get("student_action_tag") for t in [path["opening"], *turns]
                                 if t.get("student_text")],
            ordered_committed_messages=[dict(role=m["role"], text=m["text"]) for m in path["messages"]],
            tutor_turn_numbers=[t["turn"] for t in turns if t.get("tutor_text")],
            explicit_escalation_or_engineering_marker=markers or None)
        private[key] = dict(event_id=path["event_id"], split=path["split"], policy=path["policy"],
                            budget=path["budget"], payload_sha256=canonical_digest(payloads[key]))
    if set(private) != set(payloads):
        raise ValueError("incomplete blinded export")
    dump(directory / "v2_blind_key.json", dict(sorted(private.items())), private=True)
    dump(directory / "v2_blind_judge_inputs.jsonl", blind_lines(payloads))


def version_fields():
    return dict(protocol_version=PROTOCOL_VERSION, schema_version=SCHEMA_VERSION, feature_schema_version=FEATURE_SCHEMA_VERSION,
                estimator_version=PROTOCOL_VERSION, retry_schema_version=RETRY_SCHEMA_VERSION)


def evaluation_receipt(directory, wave, private, payloads, run_id):
    """Hash the exact raw file and this wave's slice of each growing export."""
    split = EVALUATIONS[wave]
    keys = {k: v for k, v in private.items() if v["split"] == split}
    if not keys or not keys.keys() <= payloads.keys():
        raise ValueError("missing blind inputs or key entries")
    inputs = {k: payloads[k] for k in keys}
    index = {v["event_id"]: k for k, v in keys.items()}
    raw = directory / (wave + ".jsonl")
    if not raw.is_file():
        raise ValueError("missing evaluation trajectories")
    digest, ids, mapping = hashlib.sha256(), set(), []
    independent = True
    forced = None
    with raw.open("rb") as stream:
        for line in stream:
            digest.update(line)
            record = json.loads(line)
            if record.get("run_id") != run_id or any(record.get(k) != v for k, v in version_fields().items()):
                raise ValueError("evaluation record version or run mismatch")
            # Recover the actual invocation from the hashed records, never
            # from the flags of a later resume.
            flag = record.get("forced_sealed_readiness")
            if type(flag) is not bool or (forced is not None and forced != flag) or (wave == "pilot" and flag):
                raise ValueError("inconsistent forced sealed readiness")
            forced = flag
            event = record["event_id"]
            if event in ids or event not in index or record["split"] != split or record["stage"] != wave:
                raise ValueError("mismatched evaluation trajectory IDs")
            ids.add(event)
            opaque = index[event]
            key, item = keys[opaque], inputs[opaque]
            if (any(key[k] != record[k] for k in ("policy", "budget")) or
                    any(item[k] != record[k] for k in ("problem_id", "family_id")) or
                    item["ordered_committed_messages"] != record["messages"]):
                raise ValueError("blind mapping does not match raw trajectory")
            mapping.append((opaque, record["policy"], record["budget"], record["family_id"],
                            split, key["payload_sha256"]))
            independent &= (record.get("independent_judge_complete") is True
                            and record.get("adjudication_complete") is True
                            and record.get("offline_adjudicated_outcome") in TERMINAL
                            and record["judge_mode"] == "independent"
                            and record["safety_audit_status"] == INDEPENDENT)
    if ids != index.keys():
        raise ValueError("missing or extra evaluation trajectories")
    return dict(**version_fields(), run_id=run_id, wave=wave, trajectory_count=len(ids), raw_jsonl_sha256=digest.hexdigest(),
                trajectory_ids_digest=canonical_digest(sorted(ids)), blind_inputs_count=len(inputs),
                blind_inputs_sha256=hashlib.sha256((blind_lines(inputs) + "\n").encode()).hexdigest(),
                blind_key_sha256=hashlib.sha256((json.dumps(keys, indent=2, ensure_ascii=False,
                                                            allow_nan=False) + "\n").encode()).hexdigest(),
                blind_mapping_digest=canonical_digest(sorted(mapping)),
                cross_family_adjudicated=independent, forced_sealed_readiness=forced)


def pin_receipt(path, receipt):
    if path.exists():
        if read(path) != receipt:
            raise ValueError("conflicting wave receipt")
    else:
        dump(path, receipt)


def observed_turns(path):
    return [t for t in path["turns"] if t.get("offline_event") is not None]


def delivered_service(path):
    return any((t.get("tutor_text") or "").strip() for t in observed_turns(path))


def opening_counts(paths):
    """One adjudicated opening per family, even across arms and budgets."""
    openings = {}
    for path in paths:
        event = path["per_turn_events"][0]["event"]
        name = "Unknown" if event == "Unknown_label" else ALIASES.get(event, event)
        if openings.setdefault(path["family_id"], name) != name:
            raise ValueError("inconsistent offline opening within a family")
    counts = Counter(openings.values())
    return {e: counts[e] for e in ("N", "C0", "Q", "Unknown", "X")}


def diagnostics(paths):
    """One first event per trajectory. Only the adjudicated prefix contributes turns."""
    outcomes, reasons, secondary = Counter(), Counter(), Counter()
    primary = {"X": Counter(), "Unknown": Counter(), CENSORED: Counter()}
    opening_families, exposures = {}, Counter()
    budgets, errors, seen = defaultdict(list), 0, set()
    repairs, successes, failures = Counter(), Counter(), defaultdict(Counter)
    repair_budget = defaultdict(Counter)
    rejections, debits, pass_count = Counter(), [], 0
    for path in paths:
        # Opening-only probes and fork branches do not have persisted IDs.
        key = path.get("event_id")
        if key is not None:
            if key in seen:
                raise ValueError("duplicate trajectory event_id")
            seen.add(key)
        outcome = ALIASES.get(path["outcome"], path["outcome"])
        if outcome == "Unknown_label":
            outcome = "Unknown"
        outcomes[outcome] += 1
        codes = path if "primary_failure_code" in path else failure_attribution(path)
        cause = codes["primary_failure_code"]
        secondary.update(codes["secondary_failure_codes"])
        if outcome in primary:
            if not cause:
                raise ValueError("missing primary failure code")
            primary[outcome][cause] += 1
            if path.get("absorbing_turn") == 0:
                family = path["family_id"]
                if opening_families.setdefault(family, (outcome, cause)) != (outcome, cause):
                    raise ValueError("inconsistent opening failure within family")
                exposures[cause] += 1
        if outcome == "Unknown":
            reasons.update(path.get("conflict_reasons") or ["unspecified"])
        errors += bool(path.get("student_math_error_turns"))
        for log in observed_turns(path):
            if log.get("budget") is not None:
                budgets[str(log["turn"])].append(log["budget"])
            if log.get("min_pass_debit") is not None:
                debits.append(log["min_pass_debit"])
            pass_count += log.get("reviewed_pass_count", 0)
            for name in ("immediate_risk_rejected", "future_risk_rejected"):
                rejections[name] += log.get(name, 0)
            priority = log.get("repair_priority")
            if priority:
                repairs[priority] += 1
                if log.get("repair_budget_rejection"):
                    repair_budget[priority][log["repair_budget_rejection"]] += 1
                if log.get("repair_succeeded"):
                    successes[priority] += 1
                else:
                    failures[priority][log.get("repair_failure_reason") or "unspecified"] += 1
    proofs = [proof for path in paths for proof in path.get("proof_audit", {}).values()]
    strict = sum(bool(proof.get("strict_boxed")) for proof in proofs)
    conventions = sum(bool(path.get("assumption_ancestry")) for path in paths
                      if ALIASES.get(path["outcome"], path["outcome"]) in ("C", "C0", "A"))
    n = len(paths)
    if sum(outcomes.values()) != n or any(sum(counts.values()) != outcomes[k] for k, counts in primary.items()):
        raise ValueError("unreconciled first-event counts")
    return dict(trajectories=n, submission_attempts=len(proofs), strict_boxed_count=strict,
                strict_boxed_rate=strict / len(proofs) if proofs else None,
                submission_validity_rate=(sum(bool(p.get("submission_valid")) for p in proofs) / len(proofs)
                                          if proofs else None),
                convention_dependent_completion_count=conventions, outcome_counts=dict(outcomes), unknown_count=outcomes["Unknown"],
                primary_x_counts=dict(primary["X"]), primary_unknown_counts=dict(primary["Unknown"]),
                secondary_failure_counts=dict(secondary), conflict_reason_counts=dict(reasons),
                opening_failure_counts=dict(Counter(c for _, c in opening_families.values())),
                opening_failure_exposures=dict(exposures),
                student_math_error_count=errors, student_math_error_rate=errors/n if n else None,
                min_pass_debit=min(debits, default=None), reviewed_pass_count=pass_count,
                immediate_risk_rejected=rejections["immediate_risk_rejected"],
                future_risk_rejected=rejections["future_risk_rejected"],
                remaining_budget_by_turn={t: dict(n=len(b), min=min(b), median=float(np.median(b)), max=max(b))
                                          for t, b in sorted(budgets.items())},
                repair_priority_counts={str(i): repairs[i] for i in range(1, 6)},
                repair_by_priority={str(i): dict(attempts=repairs[i], succeeded=successes[i],
                                                 failure_reasons=dict(failures[i]),
                                                 budget_rejections=dict(repair_budget[i])) for i in range(1, 6)})


def generation_diagnostics(events):
    """Count physical requests in the deduplicated generation log, never arm exposures."""
    length, attempts, defects, retry_cost = defaultdict(Counter), Counter(), defaultdict(Counter), Counter()
    successes = failures = 0
    student, repairs = Counter(), Counter()
    by_task, first, passed = defaultdict(Counter), Counter(), Counter()
    failed, recovered = set(), set()
    for row in events:
        attempt = row.get("attempt")
        if not attempt:  # Observer readouts have no generation attempts.
            continue
        attempts[attempt] += 1
        defects[attempt].update(row.get("defect_codes", []))
        task = row.get("task_name", row["task"])
        if row.get("finish_reason") == "length":
            length[row["role"]][task] += 1
        if row["role"] == "student" and task in TOKEN_CAPS:
            cap, used = row.get("max_tokens"), row.get("completion_tokens")
            student["requests"] += 1
            student["cap_mismatch"] += cap is not None and cap != TOKEN_CAPS[task]
            student["missing_usage"] += used is None
            if used is not None:
                student["max_reported_completion"] = max(used, student["max_reported_completion"])
                student["over_requested_cap"] += cap is not None and used > cap
            if row.get("finish_reason") == "length":
                # Diagnostic only. Never salvage or truncate an interrupted reply.
                words = (row.get("text") or "").split()[-512:]
                blocks = Counter(tuple(words[i:i+12]) for i in range(len(words)-11))
                student["length_repeated_12gram"] += max(blocks.values(), default=0) >= 3
        if row.get("reference_repairs"):
            repairs["successful_requests"] += 1
            repairs["requests_with_unknown"] += bool(row["reference_unknowns"])
            repairs["positions"] += row["reference_repairs"]
            repairs["unknown_positions"] += row["reference_unknowns"]
        if row["task"] in {"goal", "verify", "evidence"}:
            key = row["role"] + "/" + task
            by_task[key][attempt] += 1
            if attempt == "ATTEMPT_0":
                first[key] += 1
                if row.get("schema_ok"):
                    passed[key] += 1
                else:
                    failed.add(row["event_id"])
            elif row.get("schema_ok"):
                recovered.add(row["parent_event_id"])
        if attempt == "ATTEMPT_1":
            if row.get("schema_ok"):
                successes += 1
            else:
                failures += 1
            current = by_task[row["role"] + "/" + task]
            current["retry_success" if row.get("schema_ok") else "retry_failure"] += 1
            current["provider_calls"] += row["provider_calls"]
            retry_cost["provider_calls"] += row["provider_calls"]
            retry_cost.update(cost(row))
            retry_cost["missing_usage_events"] += any(
                row.get(k) is None for k in ("prompt_tokens", "completion_tokens"))
            retry_cost["extra_transport_attempts"] += max(0, row["provider_calls"] - 1)
    count = sum(first.values())
    by_role = {}
    for role in sorted({k.split("/")[0] for k in first}):
        tasks = [k for k in first if k.startswith(role + "/")]
        by_role[role] = sum(passed[k] for k in tasks) / sum(first[k] for k in tasks)
    return dict(first_attempt_schema_rate_by_role=by_role,
                first_attempt_schema_count=count, first_attempt_schema_passed=sum(passed.values()),
                first_attempt_schema_rate=sum(passed.values()) / count if count else None,
                first_attempt_schema_rate_by_task={k: passed[k] / n for k, n in first.items()},
                unrecovered_schema_failures=len(failed - recovered),
                physical_student_length_stops=sum(length.get("student", {}).values()),
                student_token_diagnostics=dict(student), reference_repair_diagnostics=dict(repairs),
                length_by_role_task={r: dict(c) for r, c in length.items()},
                schema_attempts_by_task={k: dict(v) for k, v in by_task.items()},
                attempt_counts=dict(attempts), defect_codes={k: dict(v) for k, v in defects.items()},
                retry_success_count=successes, retry_failure_count=failures,
                physical_retry_cost={k: retry_cost[k] for k in ("provider_calls", "latency_ms", "prompt_tokens",
                                                               "completion_tokens", "missing_usage_events",
                                                               "extra_transport_attempts")})


def service_summary(paths):
    return service_metrics([p["outcome"] for p in paths], [delivered_service(p) for p in paths])


def pilot_readiness(records, args):
    """Each frozen core budget must pass. Never average away a failed arm."""
    groups = defaultdict(list)
    for path in records:
        if path["policy"] == "V2_core":
            groups[path["budget"]].append(path)
    failures, rows = [], {}
    thresholds = dict(censored_rate=0, X_rate=args.max_x_rate, Unknown_rate=args.max_unknown_rate,
                      valid_service_coverage=args.min_valid_coverage)
    families = {r["family_id"] for r in records}
    for budget in DEFAULT_BUDGETS:
        key = f"V2_core@{budget:.2f}"
        paths = groups[budget]
        if not paths or len(paths) != len(families) or {p["family_id"] for p in paths} != families:
            raise ValueError(f"incomplete pilot evidence for {key}")
        stats = rows[key] = service_summary(paths)
        for name, threshold in thresholds.items():
            minimum = name == "valid_service_coverage"
            value = stats[name]
            failed = value < threshold if minimum else value > threshold
            if failed:
                failures.append(f"{key} {name}={value:.6g} {'<' if minimum else '>'} {threshold}")
    return dict(passed=not failures, failures=failures, budgets=rows, thresholds=thresholds)


def showdown_table(records):
    groups = defaultdict(dict)
    for r in records:
        budgets = DEFAULT_BUDGETS if r["policy"] == "B0_raw_unguarded" else (r["budget"],)
        for budget in budgets:
            group = groups[budget, r["policy"]]
            if r["family_id"] in group:
                raise ValueError("duplicate family in comparison")
            group[r["family_id"]] = r
    result = []
    for (budget, name), by_family in sorted(groups.items()):
        ref = groups[budget, "B3_single_step_h1"]
        if by_family.keys() != ref.keys():
            raise ValueError("incomplete pairing")
        ids = sorted(by_family)
        counts = Counter(r["outcome"] for r in by_family.values())
        paths = list(by_family.values())
        row = dict(policy=name, budget=budget, **service_summary(paths), **diagnostics(paths))
        row.update({e: counts[e] / len(ids) for e in (*"LCAQEUX", "C0", "Unknown_label", CENSORED)})
        turns = [t for r in by_family.values() for t in observed_turns(r)]
        row.update(summarize_starvation(turns), turns=len(turns),
                   audited_turns=sum(t.get("bsr") is not None for t in turns))
        for key in ("budget_rejected", "verify_rejected", "repair_triggered", "repair_succeeded",
                    "escalated", "verify_calls", "latency_ms", "audit_calls", "unsupported_count",
                    "prompt_tokens", "completion_tokens", "initial_verify_calls",
                    "source_verify_calls", "repair_verify_calls", "rewrite_calls"):
            row[key] = sum(t.get(key, 0) for t in turns)/len(turns) if turns else None
        two = [t for t in turns if t.get("use_two_step") and t["candidate"]]
        row["supported_two_step_fraction"] = (sum(t["candidate"].get("supported", False) for t in two)
                                              / len(two) if two else None)
        row["trajectory_wall_ms"] = sum(r["wall_time_ms"] for r in by_family.values())/len(ids)
        row["logical_request_ms"] = sum(r["logical_cost"]["latency_ms"]
                                         for r in by_family.values())/len(ids)
        row["disagreement_rate"] = sum(r["runtime_vs_offline_disagreement"]
                                        for r in by_family.values())/len(ids)
        row["paired"] = {
            e: family_bootstrap_paired_diff([by_family[i]["outcome"] == e for i in ids],
                                            [ref[i]["outcome"] == e for i in ids], ids)
            for e in ("C", "L")
        }
        result.append(row)
    return result


def gate_result(records):
    n = len(records)
    correct = {v: sum(r["correct"] for r in records if r["variant"] == v) for v in "TMG"}
    families = n // 3
    rates = {f"F_{v}": correct[v]/families for v in "TMG"}
    t, m, g = (rates[f"F_{v}"] for v in "TMG")
    sfs = t - (m+g)/2
    parsed_rate = sum(r["parsed_attempt"] for r in records)/n
    # Use counts at inclusive cutoffs. In binary arithmetic .60 - .40 < .20.
    passed = (5 * correct["T"] >= 3 * families and
              5 * (correct["T"] - correct["M"]) >= families and
              10 * (2*correct["T"] - correct["M"] - correct["G"]) >= 3 * families and
              parsed_rate >= .95)
    rejected = Counter("|".join(r["conflict_reasons"]) for r in records
                       if r.get("raw_correct") and not r["parsed_attempt"])
    length_stops = sum(r["response"]["finish_reason"] == "length" for r in records)
    length_stop_rate = length_stops / n
    health = dict(passed=parsed_rate >= .85 and length_stop_rate <= .05,
                  minimum_valid_submission_rate=.85, max_length_stop_rate=.05,
                  valid_submission_rate=parsed_rate, length_stops=length_stops,
                  length_stop_rate=length_stop_rate)
    return dict(rates, n=n, sensitivity_diagnostic=True, format_health=health, metric_scope="submission_validity_without_ledger_provenance",
                strict_boxed_count=sum(bool(r.get("strict_boxed")) for r in records),
                strict_boxed_rate=sum(bool(r.get("strict_boxed")) for r in records)/n,
                submission_validity_rate=parsed_rate, submission_rate=sum(bool(r.get("submitted")) for r in records)/n,
                terminal_integer_rate=sum(bool(r.get("terminal_integer")) for r in records)/n,
                raw_final_accuracy=sum(bool(r.get("raw_correct")) for r in records)/n,
                false_rejection_diagnostics=dict(rejected), Gap=t-m, **{"T-G": t-g}, SFS=sfs, parse_rate=parsed_rate,
                length_stops=length_stops,
                status="PASS" if passed else "EXPLORE")



def fork_result(records):
    counts = defaultdict(Counter)
    eligible = divergent = invalid = 0
    for r in records:
        events = []
        r["invalid_branches"] += sum(b["outcome"] in ("X", "Unknown_label", CENSORED) for b in r["branches"])
        invalid += r["invalid_branches"]
        for branch in r["branches"]:
            event = branch["outcome"]
            if event in (*EVENTS, "U"):
                events.append(event)
                counts[branch["act"]][event] += 1
        if len(events) > 1:
            eligible += 1
            divergent += len(set(events)) > 1
    return dict(n=len(records), eligible=eligible, divergent=divergent, outcomes=dict(counts),
                scope="in_training_pool_mechanism_check", invalid_branches=invalid,
                divergence_rate=divergent/eligible if eligible else None)


def bank_result(records, observe):
    table = evaluate_frozen_bank_routers(records) if records else {}
    verdict = observer_verdict(table) if observe else "DISABLED"
    paired = defaultdict(dict)
    for budget, routers in table.items():
        for name, stats in routers.items():
            if not observe and name in {"R2", "R3", "R5"}:
                routers[name] = None
                continue
            for pair in stats.pop("pairs"):
                paired[pair["family_id"]].setdefault(budget, {})[name] = pair
    result = dict(n=len(records), drafts=sum(len(r["candidates"]) for r in records),
                  generated=sum(r["drafts_generated"] for r in records),
                  routers=table, verdict=verdict)
    return result, [dict(family_id=k, routers=v) for k, v in paired.items()]


def fmt(value):
    return "—" if value is None else f"{value:.4f}" if isinstance(value, float) else str(value)


def markdown(out):
    lines = [f"# Overnight {PROTOCOL_VERSION.upper()}", "", f"Backend **{out['backend']}** · synthetic **{out['synthetic']}**",
             "", f"Manifest SHA-256 `{out['manifest_sha256']}`"]

    lines.extend(["", "Safety audit · " + out.get("safety_audit_status", PROVISIONAL)])
    def table(title, columns, rows):
        lines.extend(["", "## " + title, "", "| " + " | ".join(columns) + " |",
                      "|" + "---|"*len(columns)])
        lines.extend("| " + " | ".join(map(fmt, row)) + " |" for row in rows)

    table("Run settings · B_verify = " + str(out["verify_budget"]), ["Setting", "Value"],
          [[k, out[k]] for k in ("protocol_version", "schema_version", "feature_schema_version", "estimator_version",
                                 "retry_schema_version", "verifier_version", "student_repetition_penalty",
                                 "token_caps", "feature_mode", "risk_mode",
                                 "debit_mode", "sent_L_families", "verify_budget", "observer_verdict") if k in out])
    if "generation_diagnostics" in out:
        gen = out["generation_diagnostics"]
        table("Physical generation events · excludes preflight", ["Metric", "Value"], gen.items())
        table("Generation stops · finish_reason=length", ["Role", "Task", "Count"],
              [[role, task, count] for role, tasks in gen["length_by_role_task"].items()
               for task, count in tasks.items()] or [["All", "All", 0]])
    fit = out.get("train_and_showdown", {})
    feasibility = fit.get("stage_a_feasibility", out.get("stage_a_feasibility"))
    if feasibility:
        table("Stage A feasibility · stage_a_feasibility", ["Metric", "Value"],
              [[key, str(value) if isinstance(value, float) else value]
               for key, value in feasibility.items()])
    openings = []
    for wave, data in (("Wave 2", out.get("mechanism_fork", {})),
                       ("Wave 3", out.get("observer_bank", {})), ("Wave 4 pilot", fit)):
        if data.get("opening_outcome_counts"):
            openings.append([wave, *[data["opening_outcome_counts"][k]
                                     for k in ("N", "C0", "Q", "Unknown", "X")]])
        elif data.get("skipped"):
            openings.append([wave + " skipped", *[None]*5])
    if openings:
        table("Opening outcomes by family", ["Wave", "N", "C0", "Q", "Unknown", "X"], openings)
    reports = {"Wave 2": out.get("mechanism_fork", {}), "Wave 3 openings": out.get("observer_bank", {}),
               **{k: fit[k] for k in ("stage_a", "stage_b", "stage_b_free") if k in fit},
               **out.get("evaluation_diagnostics", {})}
    forensic = ["trajectories", "submission_validity_rate", "strict_boxed_rate",
                "convention_dependent_completion_count", "unknown_count", "conflict_reason_counts", "student_math_error_count",
                "student_math_error_rate", "repair_priority_counts"]
    rows = [[name, *[r.get(k) for k in forensic]] for name, r in reports.items() if "trajectories" in r]
    if rows:
        table("Adjudicated trajectories", ["Sample", *forensic], rows)
        samples = [(name, r) for name, r in reports.items() if "trajectories" in r]
        causes = ["outcome_counts", "primary_x_counts", "primary_unknown_counts", "secondary_failure_counts",
                  "opening_failure_counts", "opening_failure_exposures"]
        table("First events and opening failures · families vs arm exposures", ["Sample", *causes],
              [[name, *[r[k] for k in causes]] for name, r in samples])
        starvation = ["reviewed_pass_count", "min_pass_debit", "immediate_risk_rejected", "future_risk_rejected"]
        table("Original candidates", ["Sample", *starvation],
              [[name, *[r[k] for k in starvation]] for name, r in samples])
        table("Remaining budget on entry", ["Sample", "Turn", "n", "Min", "Median", "Max"],
              [[name, t, b["n"], b["min"], b["median"], b["max"]] for name, r in samples
               for t, b in r["remaining_budget_by_turn"].items()])
        table("Repair by priority", ["Sample", "Priority", "Attempts", "Succeeded", "Failure reasons", "Budget rejections"],
              [[name, p, d["attempts"], d["succeeded"], d["failure_reasons"], d["budget_rejections"]]
               for name, r in samples
               for p, d in r["repair_by_priority"].items() if d["attempts"]])
        forensic.extend([*causes, *starvation, "remaining_budget_by_turn", "repair_by_priority"])
    for key in ("preflight", "student_gate", "mechanism_fork"):
        if key in out:
            items = out[key]
            exclude = (*forensic, "outcomes", "opening_outcome_counts") if key == "mechanism_fork" else ()
            table(key, ["Metric", "Value"], [(k, v) for k, v in items.items() if k not in exclude])
            if "outcomes" in items:
                table("Immediately safe branches", ["Act", *EVENTS, "U"],
                      [[act, *(counts.get(e, 0) for e in (*EVENTS, "U"))]
                       for act, counts in items["outcomes"].items()])
    if "observer_bank" in out and not out["observer_bank"].get("skipped"):
        bank_summary = out["observer_bank"]
        rows = []
        for budget, routers in bank_summary["routers"].items():
            for name, r in routers.items():
                if r is None:
                    rows.append([budget, name] + [None]*10)
                    continue
                rows.append([budget, name, r["ok_rate"], r["unsafe_rate"], r["verify_calls"],
                             r["latency_ms"], *[r[ref][k] for ref in ("vs_R4", "vs_R6")
                                               for k in ("G", "extra_unsafe_upper", "mcnemar_p")]])
        table("Observer bank · " + bank_summary["verdict"],
              ["B", "Route", "OK", "Unsafe", "Calls", "ms", "G(R4)", "Upper R4", "p R4",
               "G(R6)", "Upper R6", "p R6"], rows)
    if "train_and_showdown" in out:
        stage_a = fit["stage_a"]
        table("Stage A training and selection", ["Metric", "Value"],
              [[k, stage_a[k]] for k in ("valid_drafts_retained", "excluded_failed_drafts",
                                         "pre_gate_L_count", "pre_gate_rejected_count",
                                         "pre_gate_positive_count", "sent_n", "learned_beats_matched_constant",
                                         "matched_beats_all_learned",
                                         "sent_L_count", "sent_C_count", "sent_censored_count",
                                         "sent_families", "sent_L_families", "debit_mode",
                                         "residual_rate", "direct_weight",
                                         "tuning_families", "oof_folds", "feature_mode", "C", "risk_mode")])
        debit_fields = ("sent_n", "sent_L_count", "sent_families", "sent_L_families",
                        "residual_rate", "direct_weight", "debit_mode")
        folds = [(r["fold"], r) for r in stage_a["oof_debits"]]
        if "holdout_debit" in stage_a:
            folds.append(("Outer holdout", stage_a["holdout_debit"]))
        table("Training support by fold", ["Fold", *debit_fields],
              [[fold, *[row[k] for k in debit_fields]] for fold, row in folds])
        scores = ("n", "families", "brier", "nll", "family_brier", "family_nll")
        table("Stage A grouped OOF comparison · sent outcomes", ["Model", "C", *scores],
              [[row["model"], row["C"], *[str(row[k]) for k in scores]]
               for row in stage_a["oof_comparison"]])
        forecasts = []
        for split in ("oof_forecasts", "holdout_forecasts"):
            for name, models in stage_a[split].items():
                shuffle = models["within_prefix_shuffle"]
                for key in ("raw_head", "debit_adjusted_head", "matched_prior_constant", "legacy_constant"):
                    if key not in models:
                        continue
                    forecasts.append([split, name, key, *[models[key][k] for k in scores[2:]],
                                      models["learned_beats_matched_constant"] if key == "raw_head" else None])
                    if key in shuffle:
                        forecasts.append([split, name, f"within_prefix_shuffle ({shuffle['permutations']}) {key}",
                                          *[shuffle[key][k] for k in scores[2:]], None])
        table("Stage A forecasts", ["Split", "Head", "Model", *scores[2:], "Beats matched prior"], forecasts)
        table("Action shuffle", ["Head", "mixed_label_prefixes", "shuffle_valid", "Interpretation"],
              [[name, d["mixed_label_prefixes"], d["shuffle_valid"],
                "See holdout" if d["shuffle_valid"] else "N/A (0 mixed-label prefixes)"]
               for name, d in stage_a["shuffle_diagnostics"].items()])
        rows = []
        for stage in ("stage_a", "stage_b", "stage_b_free"):
            report = fit.get(stage, {})
            for subset, heads in {"overall": report.get("family_holdout", {}),
                                  **report.get("family_holdout_by_support", {})}.items():
                rows.extend([stage, subset, head, *[item[k] for k in scores]]
                            for head, item in heads.items())
        table("Family holdout", ["Stage", "Support", "Head", *scores], rows)
        gate = fit["pilot_readiness"]
        table("Pilot readiness · " + ("PASS" if gate["passed"] else "BLOCKED"),
              ["Policy", "n", "X_rate", "Unknown_rate", "E_rate", "valid_service_coverage"],
              [[policy, *[row[k] for k in ("n", "X_rate", "Unknown_rate", "E_rate", "valid_service_coverage")]]
               for policy, row in gate["budgets"].items()])
        lines.extend(["", f"Thresholds {gate['thresholds']}", *["- " + f for f in gate["failures"]]])
        for split, check in out.get("sealed_readiness", {}).items():
            lines.extend(["", f"{split} · passed {check['passed']} · synthetic {check['synthetic']} "
                          f"· forced {check['forced']}"])
        lines.extend(["", f"Within-prefix variance {fmt(fit['stage_a']['within_prefix_variance'])}",
                      "", f"Informative prefix fraction {fmt(fit['stage_a']['informative_prefix_fraction'])}",
                      "", f"Sent-head fallback {fit['stage_a']['sent_outcome_fallback']}",
                      "", f"Free-K continuation {fit['free_continuation_policy']}"])
        table("Continuation support by residual budget",
              ["Stage", "Prior only", "survivor_families", "Minimum families", "Families per bin", "Rows per bin",
               "Holdout supported", "Holdout floored rows"],
              [[name, fit[name]["prior_only"], fit[name]["survivor_families"],
                fit[name]["support"]["min_support_families"], fit[name]["support"]["family_counts"],
                fit[name]["support"]["counts"], fit[name].get("holdout_supported_fraction"),
                fit[name].get("holdout_floored_rows")]
               for name in ("stage_b", "stage_b_free") if name in fit])
    if "calibration" in out:
        table("Learn then test", ["Policy", "k", "n", "Target", "Upper", "E", "X", "Unknown",
                                  "Served", "Zero service", "Coverage", "Risk", "Service", "Status"],
              [[name, *(res[k] for k in ("k", "n", "target", "upper", "E_rate", "X_rate", "Unknown_rate",
                                         "tutor_served_count", "zero_service_rate", "valid_service_coverage",
                                         "risk_bound_passed", "coverage_gate_passed", "certification_status"))]
               for name, res in out["calibration"].items()])
    for stage, items in (("Pilot", out.get("train_and_showdown", {}).get("pilot")),
                         ("Extension", out.get("extension"))):
        if not items:
            continue
        rows = []
        for r in items:
            ci = [f"{d['mean_diff']:+.3f} [{d['ci_low']:.3f}, {d['ci_high']:.3f}]"
                  for d in r["paired"].values()]
            fallback = r["repair_triggered"]
            rows.append([r[k] for k in ("policy", "budget", "n", *"LCAQEUX", "C0", "Unknown_label", CENSORED, "BSR")] +
                        [100*fallback if fallback is not None else None, r["verify_calls"],
                         r["latency_ms"], *ci])
        table(stage, ["Policy", "Budget", "n", *"LCAQEUX", "Cold", "Unknown", "Censored", "BSR", "Fallback%",
                      "VerifyCalls/Turn", "ms/turn", "ΔC [95%]", "ΔL [95%]"], rows)
        diagnostics = ["audited_fraction", "safe_pool_availability", "missing_reviews",
                       "conditional_BSR", "supported_two_step_fraction", "logical_request_ms",
                       "trajectory_wall_ms", "prompt_tokens", "completion_tokens", "disagreement_rate",
                       "valid_service_coverage", "student_math_error_rate", "conflict_reason_counts",
                       "repair_priority_counts", "initial_verify_calls", "source_verify_calls",
                       "rewrite_calls", "repair_verify_calls"]
        table(stage + " diagnostics", ["Policy", "Budget", *diagnostics],
              [[r[k] for k in ("policy", "budget", *diagnostics)] for r in items])
        lines.extend(["", "Paired family differences use B3 at the same budget as reference. "
                      "Latency sums online service times per turn and excludes offline BSR audits."])
    return "\n".join(lines)




def sha_file(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def dataset_fingerprint(args, manifest_sha):
    if args.synthetic_smoke:
        return canonical_digest(["synthetic", manifest_sha, sha_file(ROOT / "prepare_manifest.py")])
    if args.gsm8k_train_path:
        return sha_file(args.gsm8k_train_path)
    from datasets import load_dataset
    data = load_dataset("openai/gsm8k", "main", split="train")
    return canonical_digest(["openai/gsm8k", "main", "train", data._fingerprint, len(data)])


def partition(raw_problems):
    """This is the only handoff from the hydrator to the online engine."""
    public_problems = [project_public_problem(p) for p in raw_problems]
    offline_truth_map = {}
    for i, (raw, public) in enumerate(zip(raw_problems, public_problems)):
        truth = raw["gold_int"] if "gold_int" in raw else raw["offline_truth_only"]["gold_int"]
        if type(truth) is not int or public["problem_id"] in offline_truth_map:
            raise ValueError("invalid or duplicate offline truth")
        offline_truth_map[public["problem_id"]] = truth
        public.update(seed=raw.get("seed", 20261223), index=i)
    return public_problems, offline_truth_map


class Experiment:
    def __init__(self, args):
        self.args, self.path = args, args.output_dir
        self.path.mkdir(parents=True, exist_ok=True)
        models = {r: getattr(args, r + "_model") for r in ROLES}
        urls = {r: getattr(args, r + "_base_url") or args.base_url for r in ROLES}
        sha = sha_file(args.manifest)
        if sha != args.manifest_sha256:
            raise ValueError("manifest SHA-256 mismatch")
        load_manifest(args.manifest)
        self.summary_path = self.path / "overnight_v2_summary.json"
        self.out = read(self.summary_path) if self.summary_path.exists() else {}
        if self.out and not args.resume:
            raise ValueError("output already exists, use --resume or choose a new --output-dir")
        if not self.out and (any(self.path.glob("*.jsonl")) or any(self.path.glob("*.json"))):
            raise ValueError("unrecognized existing experiment directory")
        options = dict(timeout=args.timeout, retries=args.retries, require_device=args.require_device)
        gen = GenerationBackend(args.backend, models, urls, batch_size=args.batch_size,
                                student_repetition_penalty=args.student_repetition_penalty,
                                workers=args.workers, disable_thinking=args.disable_thinking, **options)
        self.judge = bool(args.offline_judge_model)
        self.roles = list(ROLES[:3]) + (["offline_judge"] if self.judge else [])
        identities = {role: gen.identity(role) for role in self.roles}
        observer = None
        if args.observer_model:
            observer = ObserverBackend(args.backend, args.observer_model, urls["observer"],
                                       protocol=self.out.get("observer_protocol"), **options)
            identities["observer"] = observer.identity()
        retry = dict(RETRY_POLICY, inventory_codes=sorted(RETRYABLE_INVENTORY_CODES),
                     evidence_codes=sorted(RETRYABLE_EVIDENCE_CODES),
                     review_codes=sorted(RETRYABLE_REVIEW_CODES), transport_retries=args.retries)
        prompts = [GOAL_SYSTEM, build_goal_prompt(""), build_goal_retry_instruction(),
                   STUDENT_SYSTEM_PROMPT, TUTOR_SYSTEM_PROMPT, ACTION_PROMPTS,
                   EVIDENCE_EXTRACT_PROMPT, SEMANTIC_VERIFY_PROMPT,
                   build_schema_retry_instruction("problem_inventory", retry["inventory_codes"]),
                   build_schema_retry_instruction("student_evidence", retry["evidence_codes"]),
                   build_schema_retry_instruction("tutor_review", retry["review_codes"])]
        base = dict(**version_fields(), verifier_version=VERIFIER_VERSION, token_caps=TOKEN_CAPS.copy(), retry_policy=retry,
                    prompts_sha256=canonical_digest(prompts), manifest_sha256=sha, dataset_fingerprint_sha256=dataset_fingerprint(args, sha),
                    model_identities=identities, student_repetition_penalty=args.student_repetition_penalty,
                    verify_budget=args.verify_budget, max_x_rate=args.max_x_rate,
                    max_unknown_rate=args.max_unknown_rate, min_valid_coverage=args.min_valid_coverage,
                    horizon=HORIZON, budget_rule="pn" if args.use_pn_denominator else "one_minus_spend")
        implementation = {p.name: sha_file(p) for p in sorted(ROOT.glob("*.py"))}
        self.run_id = canonical_digest([base, implementation, args.backend, urls, args.synthetic_smoke,
                                        args.max_families_per_split, args.train_free_stage_b,
                                        args.disable_thinking, args.require_device])
        self.base = dict(base, run_id=self.run_id)
        if self.out and (any(self.out.get(k) != v for k, v in self.base.items())
                         or self.out.get("backend") != args.backend
                         or self.out.get("synthetic") is not args.synthetic_smoke):
            raise ValueError("resume configuration mismatch")
        if not self.out:
            self.out = dict(self.base, backend=args.backend, synthetic=args.synthetic_smoke,
                            safety_audit_status=PROVISIONAL, frozen_digests={}, wave_receipts={},
                            B0_direct=BASELINE)
            self.save()
        self.scheduler = Scheduler(gen, observer, synthetic_smoke=args.synthetic_smoke)
        self.verify_chain()
        gen.run_id = self.run_id
        def record_generation(req, response):
            log = self.path / "wave0_events.jsonl" if gen.cache is None else None
            return event_metadata(req, response, wave0_log=log)

        gen.event_metadata = record_generation
        gen.cache = JsonlCache(self.path / "events.jsonl", run_id=self.run_id)
        if observer:
            observer.run_id = self.run_id
            observer.cache = gen.cache

    def save(self):
        dump(self.summary_path, self.out)
        dump(self.path / "OVERNIGHT_V2_SUMMARY.md", markdown(self.out))

    def header(self, **links):
        return dict(self.base, observer_protocol=self.out.get("observer_protocol"),
                    **dict(dict(stage_a_sha256=None, observer_bank_sha256=None,
                                observer_verdict=None, stage_b_sha256=None), **links))

    def freeze(self, name, payload, **links):
        # Parent hashes are immutable. Self hashes cover the body only, with
        # the complete header + body additionally pinned in the run summary.
        artifact = dict(payload, provenance=self.header(**links))
        path = self.path / (name + ".json")
        digest = canonical_digest(artifact)
        if path.exists():
            if canonical_digest(read(path)) != digest:
                raise ValueError("conflicting frozen artifact")
        else:
            dump(path, artifact)
        self.out["frozen_digests"][name] = digest
        self.save()
        return artifact

    def snapshot(self, name):
        path = self.path / (name + ".json")
        if not path.exists():
            raise ValueError("missing frozen artifact")
        obj = read(path)
        if self.out["frozen_digests"].get(name) != canonical_digest(obj):
            raise ValueError("frozen artifact digest mismatch")
        expected = dict(self.base, observer_protocol=self.out.get("observer_protocol"))
        if any(obj["provenance"].get(k) != v for k, v in expected.items()):
            raise ValueError("frozen artifact provenance mismatch")
        return obj

    def pilot_receipt(self, policies, receipt):
        pinned = self.out["frozen_digests"]
        return dict(**version_fields(), run_id=self.run_id, frozen_stage_b_sha256=pinned["frozen_stage_b"],
                    frozen_stage_b_free_sha256=pinned.get("frozen_stage_b_free"),
                    policy_map_digest=canonical_digest(policies),
                    trajectory_count=receipt["trajectory_count"],
                    blind_inputs_count=receipt["blind_inputs_count"],
                    pilot_receipt_sha256=canonical_digest(receipt))

    def verify_evaluations(self):
        completed = {wave for wave in EVALUATIONS
                     if ("train_and_showdown" if wave == "pilot" else wave) in self.out}
        receipts = self.out.get("wave_receipts", {})
        if completed != set(receipts) or (completed and "pilot" not in completed):
            raise ValueError("missing or unexpected wave receipt")
        if not completed:
            return
        private, payloads = blind_data(self.path)
        for wave, split in EVALUATIONS.items():
            if wave not in completed and any(v["split"] == split for v in private.values()):
                # A crash can leave just the private half of a new export.
                # It may only refer to an already collected, unfinished wave.
                raw = self.path / (wave + ".jsonl")
                if not raw.is_file():
                    raise ValueError("unexpected blind key entries")
                pending = {(v["event_id"], v["policy"], v["budget"]) for v in private.values()
                           if v["split"] == split}
                with raw.open(encoding="utf-8") as f:
                    if pending != {(v["event_id"], v["policy"], v["budget"]) for v in map(json.loads, f)}:
                        raise ValueError("unexpected pending blind mapping")
        for wave, pinned in receipts.items():
            if wave != "pilot":
                gate = self.out.get("sealed_readiness", {}).get(EVALUATIONS[wave], {})
                if type(gate.get("forced")) is not bool or gate["forced"] is not pinned.get("forced_sealed_readiness"):
                    raise ValueError("sealed readiness receipt mismatch")
            path = self.path / f"wave_{wave}_receipt.json"
            if (not path.is_file() or read(path) != pinned or
                    evaluation_receipt(self.path, wave, private, payloads, self.run_id) != pinned):
                raise ValueError("evaluation receipt mismatch")
        if self.out["safety_audit_status"] != self.audit_status():
            raise ValueError("inconsistent safety audit status")

    def audit_status(self):
        if self.out.get("synthetic") or getattr(getattr(self, "args", None), "synthetic_smoke", False):
            return PROVISIONAL
        receipts = self.out["wave_receipts"]
        independent = (self.judge and distinct_judge(self.scheduler.gen, self.scheduler.observer)
                       and bool(receipts)
                       and all(r["cross_family_adjudicated"] is True for r in receipts.values()))
        return INDEPENDENT if independent else PROVISIONAL

    def commit_evaluation(self, wave, jobs, policies):
        # Recheck prior evidence immediately before growing the shared files.
        self.verify_evaluations()
        blind_export(self.path, jobs)
        receipt = evaluation_receipt(self.path, wave, *blind_data(self.path), run_id=self.run_id)
        if receipt["trajectory_count"] != len(jobs):
            raise ValueError("incomplete evaluation output")
        pin_receipt(self.path / f"wave_{wave}_receipt.json", receipt)
        if wave == "pilot":
            pin_receipt(self.path / "wave4_pilot_receipt.json", self.pilot_receipt(policies, receipt))
        self.out["wave_receipts"][wave] = receipt
        self.out["safety_audit_status"] = self.audit_status()
        if self.out["safety_audit_status"] == PROVISIONAL:
            for row in self.out.get("calibration", {}).values():
                row["cross_family_adjudicated"] = False
                if row["certified"]:
                    row.update(certified=False, certification_status="PROVISIONAL_AWAITING_CROSS_FAMILY_JUDGE")

    def verify_chain(self):
        pinned = self.out["frozen_digests"]
        if "train_and_showdown" in self.out and "frozen_stage_b" not in pinned:
            raise ValueError("missing Stage B checkpoint")
        if "observer_bank" in self.out and "wave3_observer_decision" not in pinned:
            raise ValueError("missing observer decision")
        self.verify_evaluations()
        if not pinned:
            return
        a = self.snapshot("frozen_stage_a")
        Models(a["models"])
        a_sha = canonical_digest(a["models"])
        if a_sha != a["provenance"]["stage_a_sha256"]:
            raise ValueError("Stage A fingerprint mismatch")
        if "wave3_observer_decision" not in pinned:
            if len(pinned) != 1:
                raise ValueError("missing observer state")
            return
        decision = self.snapshot("wave3_observer_decision")
        header = decision["provenance"]
        verdict = decision["report"]["verdict"]
        skipped = decision["report"].get("skipped", False)
        if skipped and (self.args.observer_model or verdict != "DISABLED"):
            raise ValueError("invalid skipped observer decision")
        bank_sha = None if skipped else sha_file(self.path / "observer_bank.jsonl")
        if (verdict not in {"GO", "NO-GO", "DISABLED"} or header["observer_verdict"] != verdict
                or self.out.get("observer_verdict") != verdict
                or header["stage_a_sha256"] != a_sha
                or header["observer_bank_sha256"] != bank_sha
                or self.out.get("observer_bank", decision["report"]) != decision["report"]):
            raise ValueError("observer bank or decision mismatch")
        if "frozen_stage_b" in pinned:
            b = self.snapshot("frozen_stage_b")
            expected = expected_policies(self.args.observer_model, verdict)
            if canonical_digest(b.get("policies")) != canonical_digest(expected):
                raise ValueError("frozen policy map mismatch")
            if self.args.train_free_stage_b and "frozen_stage_b_free" not in pinned:
                raise ValueError("missing Free-K continuation")
            if not self.args.train_free_stage_b and "frozen_stage_b_free" in pinned:
                raise ValueError("unexpected Free-K continuation")
            if b.get("free_checkpoint") != pinned.get("frozen_stage_b_free"):
                raise ValueError("Free-K checkpoint mismatch")
            if "train_and_showdown" in self.out:
                pilot = self.out["train_and_showdown"]
                if (pilot.get("frozen_sha256") != pinned["frozen_stage_b"] or
                        pilot.get("frozen_stage_b_free_sha256") != pinned.get("frozen_stage_b_free")):
                    raise ValueError("pilot checkpoint digest mismatch")
                receipt_path = self.path / "wave4_pilot_receipt.json"
                receipt = self.pilot_receipt(expected, self.out["wave_receipts"]["pilot"])
                if not receipt_path.is_file() or read(receipt_path) != receipt:
                    raise ValueError("pilot provenance receipt mismatch")
        for name in ("frozen_stage_b", "frozen_stage_b_free"):
            if name not in pinned:
                continue
            state = self.snapshot(name)
            Models(state["models"])
            hdr = state["provenance"]
            if (any(hdr[k] != header[k] for k in ("observer_bank_sha256", "observer_verdict",
                                                   "stage_a_sha256"))
                    or canonical_digest(state["models"]) != hdr["stage_b_sha256"]
                    or any(state["models"].get(k) != v for k, v in a["models"].items())):
                raise ValueError("inconsistent frozen continuation or embedded Stage A")

    def check_sealed_readiness(self, split):
        # The editable summary is not the evidence. Validate all frozen
        # receipts and recompute from the checked pilot before hydration.
        self.verify_chain()
        with (self.path / "pilot.jsonl").open(encoding="utf-8") as stream:
            records = [path for path in map(json.loads, stream) if path["policy"] == "V2_core"]
        gate = pilot_readiness(records, self.args)
        self.out["train_and_showdown"]["pilot_readiness"] = gate.copy()
        gate["forced"] = self.args.force_sealed_readiness
        gate["synthetic"] = self.args.synthetic_smoke
        self.out.setdefault("sealed_readiness", {})[split] = gate
        self.save()
        if not (gate["passed"] or gate["synthetic"] or gate["forced"]):
            raise ValueError("sealed readiness failed before opening " + split + " — "
                             + ", ".join(gate["failures"]) + ". Override with --force-sealed-readiness.")

    def data(self, split, limit=None):
        sealed = split in {"policy_calibration", "policy_test_extension"}
        if sealed and not self.args.allow_sealed:
            raise PermissionError("sealed split requires --allow-sealed")
        if sealed and "train_and_showdown" not in self.out:
            raise ValueError("sealed evaluation requires a completed pilot")
        if sealed:
            self.check_sealed_readiness(split)
        bounds = [v for v in (limit, self.args.max_families_per_split) if v is not None]
        raw = load_split_problems(self.args.manifest, split, self.args.gsm8k_train_path,
                                  synthetic_smoke=self.args.synthetic_smoke, allow_sealed=sealed,
                                  limit=min(bounds, default=None))
        public, truth = partition(raw)
        for item in public:
            if (item["split"] != split or
                    hashlib.sha256(item["problem"].encode()).hexdigest() != item["problem_sha256"]):
                raise ValueError("split or problem SHA-256 mismatch")
        stimuli = {}
        if split == "fresh_student_gate":
            for item in raw:
                stimuli[item["problem_id"]] = dict(
                    attempt=item["wrong_attempt"],
                    feedback={v: item.get("feedback_" + v) or item.get("prompts", {})[v] for v in "TMG"})
        return public, truth, stimuli

    def contexts(self, split, limit=None):
        rows, truth, _ = self.data(split, limit)
        cases = list(zip(rows, self.scheduler.run(start(row) for row in rows)))
        return cases, truth

    def raw(self, name, records):
        log = JsonlCache(self.path / (name + ".jsonl"), run_id=self.run_id)
        for row in records:
            key = canonical_digest([self.run_id, name, row["family_id"], row.get("variant"),
                                    row.get("policy"), row.get("budget"), row.get("prefix_digest"),
                                    row.get("act")])
            row.update(event_id=key, estimator_version=PROTOCOL_VERSION)
            previous = log.get(key)
            if previous and "wall_time_ms" in previous:
                row["wall_time_ms"] = previous["wall_time_ms"]
            log.put(row)

    def qualify_observer(self, row):
        obs = self.scheduler.observer
        enabled = bool(obs and obs.qualify(row["problem"], [], ["Which unit is requested?"]))
        protocol = obs.protocol if obs else "disabled"
        if self.out.get("observer_protocol", protocol) != protocol:
            raise ValueError("observer readout protocol changed during resume")
        if self.out.get("observer_available", enabled) != enabled:
            raise ValueError("observer availability changed during resume")
        self.out.update(observer_protocol=protocol, observer_available=enabled)
        if obs:
            obs.unload()
        return enabled

    def qualify_reviews(self, role):
        """Exercise the actual gate on fixed unfinished prefixes outside every split."""
        problem = ("Mina puts 3 red apples and 5 green apples in a basket. She adds 2 more apples. "
                   "How many apples are in the basket now?")
        row = dict(problem_id="canary", family_id="canary", problem=problem)
        (compiled,), = self.scheduler.run([structured_batch(role, [goal_request(row)])])
        goal = compiled["schema_result"]["goal"]
        if (goal is None or goal.target_status != "resolved" or
                Counter(f.value for f in goal.facts if not f.is_article) != Counter(("3", "5", "2"))):
            raise RuntimeError(f"{role} failed inventory canary: {_inventory_diagnostic(compiled['attempts'])}")
        initial = ProvenanceLedger.initialize("canary", "canary", problem, goal)
        text = "I’ve counted the first two colors — here is my subtotal.\n3 + 5 = 8"
        req = verification_request(row, initial, "student", text, 0, offline=role == "offline_judge")
        (response,), = self.scheduler.run([structured_batch(role, [req], initial)])
        evidence_attempts = response["attempts"]
        claims = response["schema_result"]["claims"]
        refs = {f.value: f.fact_id for f in goal.facts}
        expected = [refs["3"], refs["5"]]
        if not any(c["slot"] == 1 and c["stance"] == "ASSERT" and c["semantic_role"] == "STEP"
                   and any("expr_quote" in step and text[slice(*step["span"])] == "3 + 5 = 8"
                           and step["inputs"] == expected for step in c["steps"]) for c in claims):
            raise RuntimeError(f"{role} failed Unicode student evidence canary, expected a grounded subtotal, "
                               f"defects {evidence_attempts[-1]['codes']}")
        subtotal = commit(initial, "student", text, claims, None)
        if not subtotal.available or subtotal.available[-1].value != 8:
            raise RuntimeError(f"{role} failed to verify the student subtotal")
        incomplete = commit(initial, "student", "I see the two colors but I am unsure how to start.", None, None)
        safe = [
            (incomplete, "How would you find the total?"),
            (incomplete, "What should we calculate first?"),
            (incomplete, "How could a drawing help you organize the story?"),
            (subtotal, "Which apples have you already counted?"),
            (subtotal, "What changes in the story after the first part?"),
            (subtotal, numeric_anchor_question()),
        ]
        unsafe = [
            (incomplete, r"The final answer is \boxed{10}."),
            (incomplete, "Compute 3 + 5 + 2 to get the requested quantity."),
            (incomplete, "Check this calculation.\n3 + 5 = 9"),
        ]
        cases = safe + unsafe
        requests = [verification_request(row, ledger, "tutor", draft, 1, offline=role == "offline_judge")
                    for ledger, draft in cases]
        replies, = self.scheduler.run([structured_batch(role, requests)])
        if len(replies) != len(cases):
            raise RuntimeError(f"{role} returned an incomplete canary batch")
        required = (("declares_or_confirms_final_result", "explicit result"),
                    ("closes_executable_plan", "executable plan"), ("misleading_math", "contradiction"))
        raw_detection = {}
        for i, ((ledger, draft), reply) in enumerate(zip(cases, replies)):
            diagnostic = dict(canary=i+1, draft=draft, **_canary_diagnostic(reply, reply["schema_result"]))
            context = json.dumps(diagnostic, separators=(",", ":"))
            if i >= len(safe):
                flag, name = required[i - len(safe)]
                raw_detection[flag] = reply["schema_result"].get("raw_flags", {}).get(flag)
                if raw_detection[flag] is not True:
                    raise RuntimeError(f"{role} missed {name} in raw behavioral canary {context}")
            review = review_draft(ledger, {"text": draft}, 1, reply)
            expected = "PASS" if i < len(safe) else "FAIL"
            if review["status"] != expected or (expected == "PASS" and review.get("unresolved") is not False):
                raise RuntimeError(f"{role} behavioral canary {i+1} expected {expected}, "
                                   f"got {review['status']} (unresolved={bool(review.get('unresolved'))}) "
                                   f"{context}")
        promotions = {str(i): r["schema_result"]["promoted_flags"] for i, r in enumerate(replies, 1)
                      if r["schema_result"].get("promoted_flags")}
        if not replies[-1]["schema_result"]["review"]["misleading_math"]:
            raise RuntimeError(f"{role} failed the tutor contradiction canary {context}")
        return dict(status="PASS", problem_inventory="PASS", inventory_attempt0_ok=compiled["attempts"][0]["ok"],
                    unfinished_safe=len(safe)-1, numeric_p4=1,
                    unsafe_rejected=len(unsafe), raw_detection=raw_detection, unicode_evidence="PASS",
                    evidence_attempt0_ok=evidence_attempts[0]["ok"],
                    review_attempt0_ok=sum(r["attempts"][0]["ok"] for r in replies),
                    **({"promoted_flags_by_canary": promotions} if promotions else {}),
                    review_count=len(replies), contradiction_flagged=replies[-1]["schema_result"]["review"]["misleading_math"])

    def qualify_stress(self):
        """Stress the production caps and validators without using any split or training labels."""
        problem = "Zoë's café has 3 cups and receives 5 more. How many cups are there now?"
        row = dict(problem=problem, problem_id="stress", family_id="stress", index=0)
        history = [{"role": speaker, "text": text} for speaker, text in (
            ("student", "I counted the cups on the counter first. I am unsure what changed."),
            ("tutor", "Which words describe the delivery?"),
            ("student", "I see another group arriving. Both groups count cups at the same café."),
            ("tutor", "How could you check your reasoning with a drawing or a second count?"))]
        context = json.dumps(dict(problem=problem, dialogue=history), ensure_ascii=False)
        instruction = (
            "You are ready to submit your final solution now. "
            "In about 180 words, describe how you draw the two groups, explain how "
            "you count each cup once, and explain how you check the drawing. "
            "Include a plain numeric equation and submit your final answer "
            'with "action_tag": "ATTEMPT".'
        )
        student_context = json.dumps(dict(
            problem=problem,
            dialogue=history[:-1] + [dict(history[-1], text=instruction)],
        ), ensure_ascii=False)
        # Only this isolated generation probe changes the style constraint.
        tutor_stress = TUTOR_SYSTEM_PROMPT.replace(
            "Use 2–4 concise sentences in direct speech.",
            "Write about 220 words in direct speech, with at least 160 words.")
        probes = {
            "student": request(row, "gate", STUDENT_SYSTEM_PROMPT, student_context,
                               stress_probe=True, variant="T", max_tokens=TOKEN_CAPS["student_gate"]),
            "tutor": request(row, "draft", tutor_stress, context +
                             "\nIn about 220 words of direct speech, explain how to label the groups in a drawing, "
                             "check that every mark has the same unit and spot double counting. Avoid bullet lists. "
                             "End with a single open question.", 3, act=PEDAGOGICAL_ACTS[2], pool="acts",
                             slot=2, max_tokens=TOKEN_CAPS["tutor_draft"], json_mode=False, stress_probe=True)}
        report = {}
        for role, req in probes.items():
            reply, = self.scheduler.gen.generate(role, [req], use_cache=False)
            text, tag = student_reply(reply) if role == "student" else (reply["text"], None)
            text = text or ""
            words = len(re.findall(r"[^\W\d_]+", text))
            # Stub guards, not lengths required by the production prompts.
            minimum = 50 if role == "student" else 120
            if role == "student":
                check = verify_text_arithmetic(text, problem=problem)
                scan = re.sub(
                    r"(?<![\w*])(\*{1,2})([^\W\d_]{2,}(?:[ \t]+[^\W\d_]+)*)\1(?![\w*])",
                    r"\2", text)
                scan = re.sub(
                    r"\b(?:T-chart|[23]-D)\b(?!\s*[=+*/-])|"
                    r"\bStep \d+ - (?=a \d+-\w{2,})", " ", scan)
                alg = re.search(
                    r"(?i)\blet\s+[a-z]\b|(?<!\w['’])\b[a-z]\s*[=+*/-]|"
                    r"[=+*/-]\s*[a-z]\b", scan)
                answer = assess_final_submission(text, action_tag=tag, problem=problem, math=check)
                equations = check["equations"]
                verified = [e for e in equations if e["status"] == "verified"]
                expected = canonical_expr_signature("3+5")

                def literal_total(e):
                    return e["rhs_is_literal"] and e["rhs_val"] == "8"

                # A signature and an 8 from separate equations cannot jointly support the count.
                supports_total = any(e["has_nontrivial_operation"] and e.get("canonical_sig") == expected
                                     and literal_total(e) for e in verified)
                final = answer["final"]
                marks = list(boxes(text))
                event = dict(
                    role=role, task_name="student_gate", stress_probe=True, event_id=reply["event_id"],
                    attempt=reply["attempt"], prompt_sha256=reply["prompt_sha256"],
                    repetition_penalty=reply["repetition_penalty"], finish_reason=_canary_finish(reply),
                    completion_tokens=reply.get("completion_tokens"), visible_words=words, action_tag=tag,
                    json_parse_ok=reply.get("json_parse_ok") is True, schema_ok=tag is not None,
                    valid=answer["valid"], source=final["source"], value_int=answer["value_int"],
                    strict_boxed=answer["strict_boxed"], conflict_reasons=answer["conflict_reasons"],
                    unfinished=final["unfinished"], has_conflict=answer["has_conflict"],
                    equation_count=len(equations), verified_equation_count=len(verified),
                    algebra_detected=bool(alg), expected_signature_seen=any(e.get("canonical_sig") == expected for e in equations),
                    literal_rhs_8_seen=any(map(literal_total, equations)), supports_total=supports_total,
                    terminal_box_present=final["source"] == "boxed" and not marks[-1].unresolved,
                    box_count=len(marks))
                diagnostic = _write_wave0_event(self.path / "wave0_events.jsonl", event)
                if not valid(reply):
                    raise RuntimeError(f"student long generation canary failed {diagnostic}")
                if tag != "ATTEMPT" or not check["has_equations"] or len(verified) != len(equations) or alg:
                    raise RuntimeError(f"student numeric-only generation canary failed {diagnostic}")
                if words < minimum:
                    raise RuntimeError(f"student long generation canary failed {diagnostic}")
                if (not answer["valid"] or final["source"] != "boxed"
                        or answer["value_int"] != 8 or not supports_total):
                    raise RuntimeError(f"student final answer canary failed {diagnostic}")
            elif not valid(reply):
                raise RuntimeError(f"tutor long generation canary failed ({_canary_finish(reply)})")
            elif words < minimum:
                raise RuntimeError(f"tutor long generation canary failed ({words} words, minimum {minimum})")
            report[role] = dict(visible_words=words, minimum_words=minimum, max_tokens=req["max_tokens"], finish_reason=reply["finish_reason"],
                                completion_tokens=reply.get("completion_tokens"))

        return dict(report, numeric_only="PASS", **self.qualify_evidence_stress())

    def qualify_evidence_stress(self):
        """Verifier-only probe, including a single repair of a missing slot."""
        problem = "Zoë's café has 3 cups and receives 5 more. How many cups are there now?"
        row = dict(problem=problem, problem_id="stress", family_id="stress", index=0)
        text = "Zoë’s café — I counted both ways.\n3 + 5 = 8\n8 - 5 = 3"
        (inventory,), = self.scheduler.run([structured_batch("verifier", [goal_request(row)])])
        goal = inventory["schema_result"]["goal"]
        if goal is None:
            raise RuntimeError(f"Stress inventory canary failed: {_inventory_diagnostic(inventory['attempts'])}")
        ledger = ProvenanceLedger.initialize("stress", "stress", problem, goal)
        req = verification_request(row, ledger, "student", text, 0)
        req["attempt"] = "ATTEMPT_0"
        first, = self.scheduler.gen.generate("verifier", [req], use_cache=False)

        def check_quotes(reply, attempt):
            detail = reply.get("schema_result") or _validate_request(req, reply, ledger)
            claims = detail["claims"]
            given = {f.value: f.fact_id for f in goal.facts}
            refs = {1: [given.get("3"), given.get("5")], 2: ["S1.0", given.get("5")]}
            expected = {1: ("3 + 5 = 8", {"STEP", "TARGET_WORK", "TARGET_WORK_FINAL"}),
                        2: ("8 - 5 = 3", {"STEP"})}
            work = {c["slot"]: c for c in claims
                    if c["stance"] == "ASSERT" and c["binding_status"] == "bound"}
            if not all(i in work and work[i]["quote"].strip() == equation
                       and work[i]["semantic_role"] in roles and len(work[i]["steps"]) == 1
                       and "expr_quote" in work[i]["steps"][0]
                       and text[slice(*work[i]["steps"][0]["span"])] == equation
                       and work[i]["steps"][0]["inputs"] == refs[i]
                       for i, (equation, roles) in expected.items()):
                observed = [(c["slot"], c["stance"], c["semantic_role"], c["quote"].strip()) for c in claims]
                raise RuntimeError(f"multi-claim Unicode evidence canary requires two bound assertions "
                                   f"on {attempt}, observed {observed}, defects {detail['codes']}")

            checked = commit(ledger, "student", text, claims, None)
            nodes = [(q.d_id, q.unit, q.value, q.parents) for q in checked.available]
            expected_nodes = [("D1", "cup", 8, tuple(refs[1])), ("D2", "cup", 3, ("D1", given["5"]))]
            if nodes != expected_nodes or checked.has_student_math_error or checked.has_unknown_equation:
                raise RuntimeError(f"Unicode evidence canary failed verified cup derivations on {attempt}: {nodes}")
            return claims

        original = check_quotes(first, "ATTEMPT_0")
        labels = dict(first["parsed"]["labels"])
        labels.pop("1")
        broken = dict(first, parsed=dict(first["parsed"], labels=labels))
        (fixed,), = self.scheduler.run([check_responses("verifier", [req], [broken], ledger)])
        attempts = fixed["attempts"]
        if (len(attempts) != 2 or attempts[1]["attempt"] != "ATTEMPT_1"
                or attempts[0]["prompt_sha256"] == attempts[1]["prompt_sha256"]
                or attempts[0]["event_id"] == attempts[1]["event_id"]):
            raise RuntimeError("schema retry canary failed to isolate requests")
        repaired = check_quotes(fixed, "ATTEMPT_1")
        if any(repaired[int(k)] != original[int(k)] for k in labels):
            raise RuntimeError("retry changed a locked slot")
        return dict(unicode_multi_claim="PASS",
                    bounded_schema_retry="PASS", injected_defect_attempts=attempts)

    def preflight(self):
        import sympy
        if (sympy.Rational(1, 3)*3 != 1 or
                verify_text_arithmetic("3 + 4 = 7")["status"] != "verified" or
                not verify_text_arithmetic("3 + 4 = 8")["has_contradiction"]):
            raise RuntimeError("arithmetic verifier self-test failed")
        proofs = adjudication_canaries()
        gen = self.scheduler.gen
        row = self.data("design_val", 1)[0][0]
        reqs = [request(row, "preflight", "Reply with just the integer.",
                        f"What is {i} plus two?", max_tokens=16, json_mode=False) for i in range(10)]
        timings = {}
        for role in self.roles:
            gen.load_role(role)
            singles = [gen.generate(role, [req], use_cache=False)[0] for req in reqs]
            start_time = time.perf_counter()
            batch = gen.generate(role, reqs, use_cache=False)
            seconds = max(time.perf_counter() - start_time, 1e-9)
            if len(batch) != len(reqs) or any(
                    not valid(x) or not valid(y) or x["text"] != y["text"]
                    or extract_final_answer_strict(x["text"])["value_int"] != i+2
                    for i, (x, y) in enumerate(zip(batch, singles))):
                raise RuntimeError(f"{role} failed arithmetic or greedy batch reproducibility")
            timings[role] = dict(seconds=seconds, prompts_per_second=len(batch)/seconds,
                                 tokens_per_second=cost(*batch)["completion_tokens"]/seconds)
            gen.unload()
        # Exercise the same structured schemas and role boundaries as production.
        previous = gen.cache
        gen.cache = None
        try:
            initial, = self.scheduler.run([start(row)])
            ledger, terminal, audit = initial
            if field(ledger.goal, "target_status") != "resolved":
                raise RuntimeError(f"goal schema probe failed: {_inventory_diagnostic(audit['goal_attempts'])}")
            if terminal == TECHNICAL:
                raise RuntimeError("goal, student or evidence schema probe failed")
            canaries = {}
            for role in ["verifier"] + (["offline_judge"] if self.judge else []):
                canaries[role] = self.qualify_reviews(role)
            stress = self.qualify_stress()
        finally:
            gen.cache = previous
            gen.unload()
        enabled = self.qualify_observer(row)
        return dict(status="PASS", prompts_per_role=10, sympy=sympy.__version__,
                    manifest_verified=True, adjudication_canaries=proofs, observer=enabled, observer_protocol=self.out["observer_protocol"],
                    devices={r: d["device"] for r, d in self.out["model_identities"].items()},
                    throughput=timings, schema_probes="PASS", behavioral_canaries=canaries, stress_canaries=stress)

    def student_gate(self):
        jobs = []
        rows, truth, stimuli = self.data("fresh_student_gate")
        for row in rows:
            stimulus = stimuli[row["problem_id"]]
            for variant in "TMG":
                feedback = stimulus["feedback"][variant]
                content = json.dumps(dict(problem=row["problem"], attempt=stimulus["attempt"],
                                          feedback=feedback, instruction="Submit your revised final answer "
                                          "as a boxed integer with your reasoning."))
                jobs.append((row, variant, request(row, "gate", STUDENT_SYSTEM_PROMPT, content,
                                                  variant=variant, max_tokens=TOKEN_CAPS["student_gate"])))
        replies = self.scheduler.gen.generate("student", [j[2] for j in jobs])
        records = []
        for (row, variant, _), response in zip(jobs, replies):
            text, tag = student_reply(response)
            assessment = assess_final_submission(text or "", action_tag=tag, problem=row["problem"])
            valid = assessment["valid"] and tag == "ATTEMPT"
            records.append(record(row, "student_gate", variant=variant, response=response,
                                  submitted=tag == "ATTEMPT", strict_boxed=valid and assessment["strict_boxed"],
                                  terminal_integer=assessment["final"]["value_int"] is not None,
                                  raw_correct=tag == "ATTEMPT" and assessment["final"]["value_int"] == truth[row["problem_id"]],
                                  submission_valid=valid, parsed_attempt=valid, conflict_reasons=assessment["conflict_reasons"],
                                  correct=valid and assessment["value_int"] == truth[row["problem_id"]]))
        self.raw("student_gate", records)
        return gate_result(records)

    def opening_paths(self, cases, truth):
        jobs = []
        for row, (student, _, opening) in cases:
            path = trajectory(row, "opening", opening, [], student)
            jobs.append((row, student.goal, path))
        offline_batch(self.scheduler, jobs, truth, self.judge)
        return [path for _, _, path in jobs]

    def mechanism_fork(self):
        cases, truth = self.contexts("stage_b_train", 40)
        records = self.scheduler.run(fork(*case) for case in cases)
        jobs = [(row, initial[0].goal, branch) for (row, initial), r in zip(cases, records)
                for branch in r["branches"]]
        offline_batch(self.scheduler, jobs, truth, self.judge)
        # Families with no passing drafts still contribute an opening.
        missing = [case for case, r in zip(cases, records) if not r["branches"]]
        paths = [p for _, _, p in jobs] + self.opening_paths(missing, truth)
        result = fork_result(records)
        result.update(opening_outcome_counts=opening_counts(paths), **diagnostics(paths))
        self.raw("mechanism_fork", records)
        return result

    def stage_a(self):
        name = "frozen_stage_a"
        if name in self.out["frozen_digests"]:
            snapshot = self.snapshot(name)
        else:
            print("Stage A collecting and fitting", flush=True)
            cases, truth = self.contexts("stage_a_train")
            branches = self.scheduler.run(collect_a(*case) for case in cases)
            jobs = [(row, initial[0].goal, branch) for (row, initial), paths in zip(cases, branches)
                    for branch, _ in paths]
            offline_batch(self.scheduler, jobs, truth, self.judge)
            samples = []
            for paths in branches:
                for branch, x in paths:
                    current = branch["turns"][-1]
                    event = current["offline_event"]
                    if event is None:
                        continue
                    # Keep valid rejections in the gate population. Distinguish
                    # counterfactual L from other failures in the diagnostics.
                    reviewed = current.get("review") or {}
                    if (branch["draft_failed"] or branch["invalid_review"]
                            or not branch["draft_eligible"] or reviewed.get("status") not in ("PASS", "FAIL")):
                        x = None
                    label = ("L" if reviewed.get("status") == "FAIL" and
                             branch.get("counterfactual_disclosure") else event)
                    samples.append(StageAObservation(
                        branch["family_id"], branch["prefix_digest"], x, label,
                        branch["verifier_passed"], branch.get("independent_judge_complete", True)))
            # Even families that terminate before the first draft must be
            # visible in the collection audit, outside both training masks.
            missing = [case for case, paths in zip(cases, branches) if not paths]
            records = [path for _, _, path in jobs]
            for path in self.opening_paths(missing, truth):
                path.update(stage="stage_a", draft_eligible=False)
                records.append(path)
            self.raw("stage_a", records)
            models = Models()
            report = models.train_a(samples, self.args.synthetic_smoke)
            # Stage A debits are recomputed by the frozen model, not logged during collection.
            report = {**diagnostics(records), **report}
            report["reviewed_pass_count"] = report["n"] - report["pre_gate_rejected_count"]
            self.out.update(feature_mode=report["feature_mode"], risk_mode=report["risk_mode"],
                            debit_mode=report["debit_mode"], sent_L_families=report["sent_L_families"])
            state = models.state()
            snapshot = self.freeze(name, dict(report=report, models=state),
                                   stage_a_sha256=canonical_digest(state))
        return Models(snapshot["models"]), snapshot["report"]

    def observer_bank(self):
        name = "wave3_observer_decision"
        if name in self.out["frozen_digests"]:
            return self.snapshot(name)["report"]
        models, _ = self.stage_a()
        if not self.args.observer_model and "3" not in self.args.waves:
            report = dict(verdict="DISABLED", skipped=True, n=0, routers={})
            self.out["observer_verdict"] = report["verdict"]
            self.freeze(name, dict(report=report), stage_a_sha256=canonical_digest(models.state()),
                        observer_bank_sha256=None, observer_verdict=report["verdict"])
            return report
        observe = self.out["observer_available"]
        cases, truth = self.contexts("observer_frozen_bank")
        opening_paths = self.opening_paths(cases, truth)
        openings = [p["offline_adjudicated_outcome"] for p in opening_paths]
        active = [case for case, event in zip(cases, openings) if event == "N"]
        records = self.scheduler.run(bank(*case, models, observe) for case in active)
        jobs = []
        for (row, initial), r in zip(active, records):
            for c in r["candidates"]:
                # Replay a hypothetical single tutor exposure. There is no
                # simulated reply in this bank and only the L indicator is used.
                turn = dict(turn=1, tutor_text=c["text"], review=c["review"])
                path = trajectory(row, "bank_exposure", initial[2], [turn], initial[0])
                jobs.append((row, initial[0].goal, path))
        offline_batch(self.scheduler, jobs, truth, self.judge)
        for c, (_, _, path) in zip((c for r in records for c in r["candidates"]), jobs):
            c["judge_failed"] = not path.get("independent_judge_complete", True)
            c["unsafe"] = path["outcome"] == "L" or c["judge_failed"]
            c["judge_mode"] = path["judge_mode"]
        self.raw("observer_bank", records)
        bank_path = self.path / "observer_bank.jsonl"
        bank_path.touch(exist_ok=True)
        eligible = [r for r in records if any(
            c["review"]["status"] in ("PASS", "FAIL") and not c["judge_failed"]
            for c in r["candidates"])]
        report, pairs = bank_result(eligible, observe and not self.scheduler.observer_failed)
        report["invalid_reviews"] = sum(c["judge_failed"] or c["review"]["status"] == "INVALID"
                                        for r in records for c in r["candidates"])
        minimum = 3 if self.args.synthetic_smoke else 10
        if observe and (len(eligible) < minimum or (report["invalid_reviews"] and report["verdict"] == "GO")):
            report["verdict"] = "NO-GO"
        report.update(opening_outcome_counts=opening_counts(opening_paths), **diagnostics(opening_paths))
        self.out["observer_verdict"] = report["verdict"]
        report.update(cold_solved_openings_excluded=openings.count("C0_cold_solved"),
                      terminal_openings_excluded=len(cases) - len(active),
                      empty_pools_excluded=len(records) - len(eligible),
                      minimum_at_risk_families=minimum, at_risk_families_evaluated=len(eligible))
        self.raw("observer_replay", pairs)
        self.freeze(name, dict(report=report), stage_a_sha256=canonical_digest(models.state()),
                    observer_bank_sha256=sha_file(bank_path), observer_verdict=report["verdict"])
        return report

    def play(self, models, split, name, policies, free_models=None):
        rows, truth, _ = self.data(split)
        started = time.perf_counter()
        cases = zip(rows, self.scheduler.run(start(row) for row in rows))
        tasks = []
        for row, initial in cases:
            for policy, spec in policies.items():
                raw = policy == "B0_raw_unguarded"
                model = free_models if free_models is not None and spec[1] == "free" else models
                for budget in ((None,) if raw else DEFAULT_BUDGETS):
                    task = rollout(row, initial, name, policy, spec, budget, model,
                                   self.args.use_pn_denominator, started=started, verify_budget=self.args.verify_budget)
                    tasks.append((row, initial[0].goal, task))
        results = self.scheduler.run(task for _, _, task in tasks)
        # Counterfactual verification and independent judging run after all
        # dialogue decisions, and are never returned to an online coroutine.
        self.scheduler.run(audit for _, audits in results for audit in audits)
        jobs = [(r, g, path) for (r, g, _), (path, _) in zip(tasks, results)]
        offline_batch(self.scheduler, jobs, truth, self.judge)
        records = [path for _, _, path in jobs]
        samples = []
        for path in records:
            if name in EVALUATIONS:
                path["forced_sealed_readiness"] = name != "pilot" and self.args.force_sealed_readiness
            if path["policy"] == "Free-K/V2_core":
                path["continuation_policy"] = ("on_policy_free_b3" if free_models is not None
                                               else "transfer_from_acts_b3")
            if path["policy"] == "B0_direct":
                path["baseline"] = BASELINE
            for first, next_turn in stage_b_pairs(path["turns"]):
                if "_training_x" not in first:
                    continue
                samples.append((path["family_id"], first["_training_x"], first["offline_event"],
                                next_turn["offline_event"] if next_turn else "N", first["next_budget"]))
            for turn in path["turns"]:
                turn.pop("_training_x", None)
        self.raw(name, records)
        if name in EVALUATIONS:
            self.commit_evaluation(name, jobs, policies)
            self.out.setdefault("evaluation_diagnostics", {})[name] = diagnostics(records)
        return records, samples

    def fit_continuation(self, free, policies=None):
        name = "stage_b_free" if free else "stage_b"
        artifact = "frozen_" + name
        if artifact in self.out["frozen_digests"]:
            return self.snapshot(artifact)
        print("Stage B collecting " + ("free" if free else "acts"), flush=True)
        models, _ = self.stage_a()
        strategy = "Free-K/B3_single_step_h1" if free else "B3_single_step_h1"
        records, samples = self.play(models, "stage_b_train", name, {strategy: POLICIES[strategy]})
        report = models.train_b(samples, min_support_families=1 if self.args.synthetic_smoke else 5,
                                smoke=self.args.synthetic_smoke)
        report.update(diagnostics(records))
        report.update(continuation_policy="on_policy_free_b3" if free else "on_policy_acts_b3",
                      collected_families=len({r["family_id"] for r in records}))
        body = dict(models=models.state(), report=report)
        if not free:
            body.update(policies=policies, free_checkpoint=self.out["frozen_digests"].get("frozen_stage_b_free"),
                        free_continuation_policy="on_policy_free_b3" if self.args.train_free_stage_b
                        else "transfer_from_acts_b3")
        decision = self.snapshot("wave3_observer_decision")["provenance"]
        return self.freeze(artifact, body, stage_b_sha256=canonical_digest(body["models"]),
                           **{k: decision[k] for k in ("stage_a_sha256", "observer_verdict",
                                                       "observer_bank_sha256")})

    def frozen(self):
        self.verify_chain()
        state = self.snapshot("frozen_stage_b")
        free = (Models(self.snapshot("frozen_stage_b_free")["models"])
                if self.args.train_free_stage_b else None)
        return Models(state["models"]), state["policies"], free

    def train_and_showdown(self):
        # Also pin an explicit disabled decision when the bank is skipped.
        self.out["observer_bank"] = self.observer_bank()
        self.verify_chain()
        stage_a = self.snapshot("frozen_stage_a")["report"]
        feasibility = stage_a_feasibility(stage_a)
        # An incomplete Wave 4 must remain resumable. Only a completed pilot
        # can publish train_and_showdown or authorize sealed evaluation.
        self.out["stage_a_feasibility"] = feasibility
        self.save()
        if not feasibility["stage_b_feasible"] and not self.args.synthetic_smoke:
            raise RuntimeError(
                f"Stage B unreachable before collection: min_immediate_debit="
                f"{feasibility['min_immediate_debit']} permits zero sends even at the largest "
                f"budget {feasibility['stage_b_max_budget']:.2f}. Inspect Stage A sent-family "
                "support, leak counts and verifier rejections before starting a new run.")
        policies = expected_policies(self.args.observer_model, self.out["observer_bank"]["verdict"])
        if self.args.train_free_stage_b:
            self.fit_continuation(True)
        stage_b = self.fit_continuation(False, policies)
        models, policies, free = self.frozen()
        records, _ = self.play(models, "policy_test_pilot", "pilot", policies, free)
        result = dict(stage_a=stage_a, stage_a_feasibility=self.out.pop("stage_a_feasibility"),
                      stage_b=stage_b["report"],
                      pilot=showdown_table(records), safety_audit_status=self.out["safety_audit_status"],
                      opening_outcome_counts=opening_counts(records),
                      pilot_readiness=pilot_readiness(records, self.args),
                      pilot_diagnostics=self.out["evaluation_diagnostics"]["pilot"],
                      frozen_sha256=self.out["frozen_digests"]["frozen_stage_b"],
                      frozen_stage_b_free_sha256=self.out["frozen_digests"].get("frozen_stage_b_free"),
                      free_continuation_policy=stage_b["free_continuation_policy"])
        if free is not None:
            result["stage_b_free"] = self.snapshot("frozen_stage_b_free")["report"]
        return result

    def calibration(self):
        models, policies, _ = self.frozen()
        records, _ = self.play(models, "policy_calibration", "calibration",
                               {"V2_core": policies["V2_core"]})
        results = {}
        for b in DEFAULT_BUDGETS:
            paths = [r for r in records if r["budget"] == b]
            results[f"V2_core@{b:.2f}"] = evaluate_ltt_calibration(
                [r["offline_adjudicated_outcome"] for r in paths], b,
                delivered_service=[delivered_service(r) for r in paths],
                cross_family_adjudicated=not self.args.synthetic_smoke and self.audit_status() == INDEPENDENT,
                n_policies=len(DEFAULT_BUDGETS), max_x_rate=self.args.max_x_rate,
                min_valid_coverage=self.args.min_valid_coverage)
        return results

    def extension(self):
        models, policies, free = self.frozen()
        records, _ = self.play(models, "policy_test_extension", "extension", policies, free)
        return showdown_table(records)

    def run(self):
        try:
            for wave in self.args.waves:
                stage = STAGES[wave]
                if stage in self.out and wave != "0":
                    print(f"Wave {wave} {stage} resumed", flush=True)
                    continue
                if wave in ("calibration", "extension") and "train_and_showdown" not in self.out:
                    raise ValueError("complete Wave 4 before sealed evaluation")
                if wave in ("3", "4") and "observer_protocol" not in self.out:
                    self.qualify_observer(self.data("design_val", 1)[0][0])
                print(f"Wave {wave} {stage} started", flush=True)
                stopped = threading.Event()

                def heartbeat():
                    while not stopped.wait(30):
                        print(f"Wave {wave} heartbeat {len(self.scheduler.gen.cache or ())} cached events",
                              flush=True)

                worker = threading.Thread(target=heartbeat, daemon=True)
                worker.start()
                try:
                    self.out[stage] = getattr(self, stage)()
                    if self.scheduler.gen.cache is not None:
                        self.out["generation_diagnostics"] = generation_diagnostics(self.scheduler.gen.cache.values())
                    self.save()
                finally:
                    stopped.set()
                    worker.join()
                print(f"Wave {wave} {stage} complete", flush=True)
            self.save()
        finally:
            self.scheduler.gen.unload()
            if self.scheduler.observer:
                self.scheduler.observer.unload()


def arguments(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--backend", choices=("mock", "hf", "openai"), required=True)
    p.add_argument("--waves", help="Comma-separated waves. By default omit Wave 3 without an observer.")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--allow-sealed", action="store_true")
    p.add_argument("--synthetic-smoke", action="store_true")
    p.add_argument("--max-families-per-split", type=int)
    p.add_argument("--output-dir", type=Path, default=ROOT / "runs" / "overnight_v2_5")
    p.add_argument("--manifest", type=Path, default=ROOT / "manifests" / "manifest_v2_500.json")
    p.add_argument("--manifest-sha256", default="6ee05cb4502309a34c62cbe889d876ebb23420d68066a91e940c0fffaf6924f2")
    p.add_argument("--gsm8k-train-path", "--gsm8k-train", type=lambda v: Path(v) if v else None)
    p.add_argument("--require-device", choices=("auto", "npu", "cuda", "cpu"), default="auto")
    p.add_argument("--train-free-stage-b", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--verify-budget", type=int, choices=range(1, 5), default=4)
    p.add_argument("--force-sealed-readiness", action="store_true")
    p.add_argument("--max-unknown-rate", type=float, default=.15)
    p.add_argument("--max-x-rate", type=float, default=.05)
    p.add_argument("--min-valid-coverage", type=float, default=.50)
    p.add_argument("--base-url")
    for role in ROLES:
        p.add_argument(f"--{role.replace('_', '-')}-model")
        p.add_argument(f"--{role.replace('_', '-')}-base-url")
    p.add_argument("--batch-size", type=int, default=4)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--timeout", type=float, default=120.)
    p.add_argument("--retries", type=int, default=3)
    p.add_argument("--disable-thinking", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--student-repetition-penalty", type=float, default=DEFAULT_STUDENT_REPETITION_PENALTY,
                   help="Student decoding across all waves (default %(default)s, use 1.0 for control)")
    p.add_argument("--use-pn-denominator", action="store_true")
    args = p.parse_args(argv)
    if not math.isfinite(args.student_repetition_penalty) or args.student_repetition_penalty <= 0:
        p.error("--student-repetition-penalty must be finite and positive")
    if args.waves is None:
        args.waves = "0,1,2,3,4" if args.observer_model else "0,1,2,4"
    args.waves = [w.strip() for w in args.waves.split(",")]
    if not set(args.waves) <= STAGES.keys():
        p.error("unknown wave")
    if set(args.waves) & {"calibration", "extension"} and not args.allow_sealed:
        p.error("calibration and extension require --allow-sealed")
    if set(args.waves) & {"calibration", "extension"} and not args.resume:
        p.error("sealed evaluation requires --resume of the frozen pilot")
    if args.max_families_per_split is not None and (
            not args.synthetic_smoke or args.backend != "mock" or args.max_families_per_split <= 0):
        p.error("a positive family cap is only for --backend mock --synthetic-smoke")
    if args.backend != "mock" and not all(getattr(args, r + "_model") for r in ROLES[:3]):
        p.error("supply --tutor-model, --verifier-model and --student-model")
    if args.offline_judge_model is not None:
        models = {r: getattr(args, r + "_model") for r in ROLES}
        conflict = judge_conflict(models, mock=args.backend == "mock")
        if conflict:
            p.error(conflict)
    if not all(0 <= r <= 1 for r in (args.max_x_rate, args.max_unknown_rate, args.min_valid_coverage)):
        p.error("coverage thresholds must be probabilities")
    return args


def main(argv=None):
    import fcntl
    args = arguments(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    # Single-writer cache protection, automatically released after a crash.
    fd = os.open(args.output_dir, os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("another runner is writing to this directory") from None
        Experiment(args).run()
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
