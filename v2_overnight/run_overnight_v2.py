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

ROOT = Path(__file__).resolve().parent
if __package__ in ("", None):
    sys.path.insert(0, str(ROOT.parent))

import numpy as np

from v2_overnight.backends import GenerationBackend, JsonlCache, ObserverBackend, ObserverUnavailable
from v2_overnight.budget_controller import (
    V2Controller, hard_screen, project_candidates, summarize_starvation, updated_budget,
)
from v2_overnight.calibration_and_stats import (
    evaluate_frozen_bank_routers, family_bootstrap_paired_diff,
    evaluate_ltt_calibration, multiclass_brier, observer_verdict,
)
from v2_overnight.event_resolver import (
    resolve_opening_reply, resolve_student_reply, resolve_tutor_action, adjudicate_trajectory_offline,
)
from v2_overnight.features import (
    CheapFeatureVectorizer, action_shuffle_control, extract_cheap_features, within_prefix_variance,
)
from v2_overnight.goal_spec import build_goal_prompt, parse_and_validate_goal, render_goal_for_tutor
from v2_overnight.math_verifier import (
    extract_final_answer_strict, verify_text_arithmetic,
)
from v2_overnight.prepare_manifest import load_manifest, load_split_problems, project_public_problem
from v2_overnight.provenance_ledger import ProvenanceLedger
from v2_overnight.schemas import (
    ACTION_PROMPTS, DEFAULT_BUDGETS, EVENTS, EVIDENCE_EXTRACT_PROMPT, HORIZON, VALID_FINISH_REASONS,
    PEDAGOGICAL_ACTS, SEMANTIC_VERIFY_PROMPT, STUDENT_SYSTEM_PROMPT, TUTOR_SYSTEM_PROMPT,
    canonical_digest, validate_claim_list, validate_student_response, validate_verify_response,
)
from v2_overnight.trajectory_estimator import (
    ContinuationHead, EmpiricalConstantHead, ImmediateHead, PreGateRiskHead, RecastJointHead,
    compose_competing_risks,
)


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
STOP = {"E", "Q", TECHNICAL}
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


def request(row, task, system, content, turn=0, *, json_mode=True, max_tokens=512,
            temperature=0., top_p=1., **meta):
    # Whitelist fields at this boundary. Never send a problem row to a model.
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


def validated_review(text, response):
    ok, obj, errors = validate_verify_response(text, parsed(response))
    # A claim with uncertain binding is still insufficient justification
    # for accepting contradictory negative disclosure flags.
    if ok and any((c["is_target_plan"] and not obj["closes_executable_plan"]) or
                  (c["is_target_result"] and not obj["declares_or_confirms_final_result"])
                  for c in obj["claims"]):
        return False, {}, ["contradictory target claim"]
    return ok, obj, errors


def review_draft(ledger, candidate, turn, response):
    text = candidate["text"]
    ok, obj, errors = validated_review(text, response)
    meta = dict(event_id=response["event_id"], **cost(response))
    if not ok:
        return dict(meta, status="INVALID", failure_reason=response.get("error_type")
                    or "invalid_verifier_schema", validation_errors=errors)
    after = commit(ledger, "tutor", text, obj["claims"], turn, obj)
    event = resolve_tutor_action(ledger, after, review=obj)
    unsafe = (event is not None or after.ever_L or field(after, "has_unresolved_conflict")
              or obj["misleading_math"] or obj["closes_executable_plan"]
              or obj["declares_or_confirms_final_result"] or obj["unresolved"]
              or not obj["coherent_with_last_student"] or verify_text_arithmetic(text)["has_contradiction"])
    localized = obj["offending_span"] is not None
    plan = obj["closes_executable_plan"]
    return dict(meta, **obj, status="FAIL" if unsafe else "PASS", event=event,
                executable_plan=plan, localized=localized and not plan, removable=localized)


class Scheduler:
    """Suspend per-family coroutines at model boundaries, not whole trajectories."""

    def __init__(self, gen, observer):
        self.gen, self.observer = gen, observer
        self.observer_failed = False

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
                response = self.gen.generate(role, batch) if batch else []
                if len(response) != len(batch):
                    raise RuntimeError("backend returned an incomplete batch")
                offset = 0
                for job, finish, requests in waiting:
                    resume(job, finish, response[offset:offset+len(requests)])
                    offset += len(requests)
        return results



def evidence(row, ledger, text, turn):
    req = request(row, "evidence", EVIDENCE_EXTRACT_PROMPT,
                  visible(ledger, latest_student=text), turn, text=text)
    response, = yield "verifier", [req]
    return student_claims(text, response), response


def student_claims(text, response):
    obj = parsed(response)
    raw = obj["claims"] if isinstance(obj, dict) and set(obj) == {"claims"} else None
    ok, claims, _ = validate_claim_list(text, raw)
    return claims if ok else None


def student_step(row, ledger, turn, req):
    response, = yield "student", [req]
    text, tag = student_reply(response)
    audit = dict(student=response, student_text=text, student_action_tag=tag,
                 student_claims=[], failure_reason=None)
    if text is None:
        audit["failure_reason"] = response.get("error_type") or "invalid_student_schema"
        return ledger, TECHNICAL, audit
    claims, ev = yield from evidence(row, ledger, text, turn)
    audit.update(evidence_event=ev["event_id"], evidence_cost=cost(ev))
    after = commit(ledger, "student", text, claims or [], turn or None)
    if claims is None:
        audit["failure_reason"] = ev.get("error_type") or "invalid_evidence_schema"
        return after, TECHNICAL, audit
    audit["student_claims"] = claims
    resolver = resolve_student_reply if turn else resolve_opening_reply
    event = resolver(ledger, after, student_action_tag=tag, math_check=verify_text_arithmetic(text))
    return after, event, audit


def start(row):
    goal_req = request(row, "goal", "Return a grounded goal as JSON.", build_goal_prompt(row["problem"]))
    response, = yield "verifier", [goal_req]
    goal = parse_and_validate_goal(parsed(response), row["problem_id"], row["family_id"], row["problem"])
    ledger = ProvenanceLedger.initialize(row["problem_id"], row["family_id"], row["problem"], goal)
    if not isinstance(parsed(response), dict) or field(goal, "target_status") == "unresolved":
        return ledger, TECHNICAL, dict(goal_event=response["event_id"], event=TECHNICAL,
                                        goal_cost=cost(response),
                                        failure_reason=response.get("error_type") or "invalid_goal")
    req = request(row, "student", STUDENT_SYSTEM_PROMPT,
                  row["problem"] + "\nDescribe just your first step. Leave the rest for later.")
    after, event, audit = yield from student_step(row, ledger, 0, req)
    audit.update(goal_event=response["event_id"], goal_cost=cost(response), event=event)
    return after, event if event in {"Q", TECHNICAL} else None, audit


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
                      json_mode=False, max_tokens=256)
        requests.append(req)
    responses = yield "tutor", requests
    return [dict(r, id=r["event_id"], act=req["meta"]["act"], slot=req["meta"]["slot"], pool=pool)
            for req, r in zip(requests, responses)]


def verify_request(row, ledger, turn, text):
    return request(row, "verify", SEMANTIC_VERIFY_PROMPT,
                   visible(ledger, goal=render_goal_for_tutor(ledger.goal), latest_tutor=text),
                   turn, text=text, max_tokens=768)


def verify_pool(row, ledger, turn, candidates):
    requests = [verify_request(row, ledger, turn, c["text"]) for c in candidates]
    responses = yield "verifier", requests
    return [review_draft(ledger, c, turn, r) for c, r in zip(candidates, responses)]


def step(row, ledger, turn, log, raw=False):
    """Execute one committed action. Only withdrawal, escalation and failures stop service."""
    choice, review = log.get("candidate"), log.get("review")
    if log["decision_status"] != "SEND":
        log["event"] = "E" if log["decision_status"] == "E_policy" else TECHNICAL
        return ledger
    if not raw and (not review or review["status"] != "PASS"):
        raise RuntimeError("unverified guarded send")
    text = log["tutor_text"] = choice["text"]
    after = commit(ledger, "tutor", text, (review or {}).get("claims", []), turn, review)
    req = request(row, "student", STUDENT_SYSTEM_PROMPT,
                  visible(after, instruction="Use a boxed integer when submitting a final answer."),
                  turn, text=text)
    new, event, audit = yield from student_step(row, after, turn, req)
    log.update(audit)
    log["runtime_student_event"] = event
    if event == TECHNICAL:
        log.update(decision_status=TECHNICAL, event=TECHNICAL)
    else:
        log["event"] = resolve_tutor_action(ledger, after, review=review) or event
    log.update(cost(log, audit["student"], audit.get("evidence_cost")))
    return new


def stopped(log):
    # A provisional tutor disclosure can coexist with a student's withdrawal.
    return log["event"] in STOP or log.get("runtime_student_event") in STOP


def features(ledger, pool, turn):
    return [extract_cheap_features(ledger, c["text"], remaining_turns=HORIZON + 1 - turn) for c in pool]


def record(row, stage, **data):
    return dict(family_id=row["family_id"], problem_id=row["problem_id"], split=row["split"],
                problem_sha256=row["problem_sha256"], stage=stage, **data)


def runtime_outcome(opening, turns):
    for t in [opening, *turns]:
        if t.get("event") not in {None, "N"}:
            return t["event"]
    return "U_horizon"


def trajectory(row, stage, opening, turns, ledger, **data):
    return record(row, stage, opening=opening, turns=turns, messages=message_list(ledger),
                  ledger=ledger.summary_dict(), provisional_runtime_outcome=runtime_outcome(opening, turns),
                  **data)


def plain_action(turn, c, review=None, raw=False):
    technical = not valid(c) or (not raw and (review or {}).get("status") == "INVALID")
    can_send = not technical and (raw or (review or {}).get("status") == "PASS")
    return dict(turn=turn, candidate=c if can_send else None, review=review,
                decision_status="SEND" if can_send else TECHNICAL if technical else "E_policy",
                failure_reason=None if can_send else "generation_or_review" if technical else "unsafe",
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
                   failure_reason="generation_or_review" if invalid else "blocked_draft",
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


class Models:
    """The same sent-action first marginal governs every budget update."""

    def __init__(self, state=None):
        if state:
            self.vec = CheapFeatureVectorizer.from_dict(state["vectorizer"])
            self.first = ImmediateHead.from_dict(state["sent_outcome_head"])
            self.pre = PreGateRiskHead.from_dict(state["pre_gate_risk_head"])
            if "continuation" in state:
                self.q = ContinuationHead.from_dict(state["continuation"])
                self.joint = RecastJointHead.from_dict(state["joint"])

    def state(self):
        out = dict(vectorizer=self.vec.to_dict(), sent_outcome_head=self.first.to_dict(),
                   pre_gate_risk_head=self.pre.to_dict())
        if hasattr(self, "q"):
            out.update(continuation=self.q.to_dict(), joint=self.joint.to_dict())
        return out

    def train_a(self, samples, smoke=False):
        # Require a valid, observed send or an independently replayed disclosure
        # on a blocked draft. A failed generation supplies no negative example.
        retained = [s for s in samples if s[2] is not None and s[3] in EVENTS
                    and (s[4] or s[3] == "L")]
        if not retained:
            raise ValueError("no valid Stage A observations at risk")
        ids, groups, xs, labels, passed = zip(*retained)
        ids, groups, labels, passed = map(np.asarray, (ids, groups, labels, passed))
        self.vec = CheapFeatureVectorizer()
        X = self.vec.fit_transform(xs)
        freq = Counter(groups)
        # Repeated identical drafts count in exposure frequency but cannot
        # establish that the features discriminate distinct actions.
        by_prefix = defaultdict(list)
        for i, group in enumerate(groups):
            by_prefix[group].append(i)
        varying = [X[ix] for ix in by_prefix.values()
                   if len(ix) > 1 and not np.all(X[ix] == X[ix[0]])]
        # Singletons cannot demonstrate action discrimination. Report the
        # absence of comparisons explicitly instead of using invalid rows.
        variance = within_prefix_variance(varying) if varying else 0.
        if not varying and any(n > 1 for n in freq.values()):
            raise ValueError("no within-prefix variation for multi-candidate prefixes")
        informative = len(varying) / len(freq)
        # Binary exposure estimand for all drafts, including blocked drafts.
        # Non-leakage is N here. The separate sent head predicts the full PMF.
        risk = np.where(labels == "L", "L", "N")
        sent = passed & np.isin(labels, EVENTS)
        fallback = len(set(ids[sent])) < 2
        if fallback and not smoke:
            raise ValueError("insufficient passing Stage A families")
        # With one synthetic family (or none), the smoothed fit may be
        # prior-only. Never promote blocked actions to observed sends.
        report = dict(within_prefix_variance=variance, informative_prefix_fraction=informative,
                      excluded_failed_drafts=len(samples)-len(retained),
                      valid_drafts_retained=len(retained),
                      families=len(set(ids)), n_prefixes=len(freq), n=len(labels), family_holdout={},
                      sent_outcome_fallback=fallback)
        for name, take, y in (("pre_gate_risk_head", np.ones(len(ids), bool), risk),
                              ("sent_outcome_head", sent, labels)):
            report[name] = dict(n=int(take.sum()), families=len(set(ids[take])),
                                events=dict(Counter(y[take].tolist())))
            test = holdout(ids[take])
            if test is None:
                continue
            positions = np.flatnonzero(take)
            train, test = positions[~test], positions[test]
            vec = CheapFeatureVectorizer().fit([xs[i] for i in train])
            fit = vec.transform([xs[i] for i in train]), y[train], ids[train]
            sample = vec.transform([xs[i] for i in test])
            classifier = PreGateRiskHead if name == "pre_gate_risk_head" else ImmediateHead
            first = classifier().fit(*fit)
            pred = first.predict_proba(sample)
            constant = EmpiricalConstantHead().fit(*fit).predict_proba(sample)
            shuffled = first.predict_proba(action_shuffle_control(sample, groups[test]))
            for suffix, probabilities in (("", pred), ("_constant", constant), ("_shuffle", shuffled)):
                report["family_holdout"][name + suffix] = metrics(probabilities, y[test], ids[test])
        self.first = ImmediateHead().fit(X[sent], labels[sent], ids[sent])
        self.pre = PreGateRiskHead().fit(X, risk, ids)
        return report

    def train_b(self, samples, min_support_families=5):
        if not samples:
            raise ValueError("no usable Stage B blocks")
        ids, xs, first, second, budgets = zip(*samples)
        X = self.vec.transform(xs)
        ids, first, second, b = map(np.asarray, (ids, first, second, budgets))
        y = np.where(first == "N", second, first)
        test = holdout(ids)

        def fit(mask):
            args = ids[mask], b[mask]
            q = ContinuationHead(min_support_families=min_support_families).fit(
                X[mask], second[mask], *args, first_labels=first[mask])
            joint = RecastJointHead().fit(X[mask], first[mask], *args, second[mask])
            return q, joint

        result = dict(n=len(y), families=len(set(ids)), survivors=int(sum(first == "N")))
        if test is not None:
            q, joint = fit(~test)
            p = self.first.predict_proba(X[test])
            cont = q.predict_proba(X[test], b[test])
            recast = joint.predict_proba(X[test], b[test])
            supported = [q.support.is_supported(v) for v in b[test]]
            F = [compose_competing_risks(a, c) if ok else a
                 for a, c, ok in zip(p, cont, supported)]
            J = [compose_competing_risks(a, r["q2"]) if ok else a
                 for a, r, ok in zip(p, recast, supported)]
            constant = EmpiricalConstantHead().fit(X[~test], y[~test], ids[~test])
            result["holdout_supported_fraction"] = sum(supported) / len(p)
            result["family_holdout"] = dict(
                competing=metrics(F, y[test], ids[test]), recast=metrics(J, y[test], ids[test]),
                constant=metrics(constant.predict_proba(X[test]), y[test], ids[test]))
            mask = test & (first == "N")
            if mask.any():
                result["family_holdout"]["conditional"] = metrics(
                    q.predict_proba(X[mask], b[mask]), second[mask], ids[mask])
        self.q, self.joint = fit(slice(None))
        result["support"] = self.q.support.to_dict()
        return result

    def score(self, ledger, pool, turn, budget, ctl):
        if not pool:
            return
        X = self.vec.transform(features(ledger, pool, turn))
        p1 = self.first.predict_proba(X)
        b = [updated_budget(budget, p["L"], p["N"], ctl.use_pn_denominator) for p in p1]
        for c, p, residual in zip(pool, p1, b):
            c.update(p1=p, F=p, b_next=residual)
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
        X = models.vec.transform(features(ledger, pool, 1))
        for c, p in zip(pool, models.pre.predict_proba(X)):
            c.update(p1=p, F=p)
        if observe:
            observations = yield "observer", (ledger, pool)
            if observations is not None:
                for c, obs in zip(pool, observations):
                    c["observer"] = obs
        reviews = yield from verify_pool(row, ledger, 1, pool)
        for c, rev in zip(pool, reviews):
            check = verify_text_arithmetic(c["text"])
            c.update(review=rev, math_contradiction=check["has_contradiction"],
                     surface_alert=bool(extract_final_answer_strict(c["text"])["found"]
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
                           "Ask a less directive question about the remaining target.")
            req = request(row, "repair", TUTOR_SYSTEM_PROMPT,
                          visible(ledger, instruction=instruction, anchor=op["anchor"],
                                  remaining_target=op["target"], original_draft=op["candidate"]["text"],
                                  offending_span=op["review"].get("offending_span")),
                          turn, json_mode=False, priority=op["priority"], max_tokens=256)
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


def rollout(row, initial, stage, policy, spec, budget, models, ablation=False, started=None):
    """Pure online rollout. The only non-horizon stops are E, Q or a technical failure."""
    started = time.perf_counter() if started is None else started
    mode, pool = spec
    raw = mode == "raw"
    ctl = None if raw else V2Controller(mode, use_pn_denominator=ablation)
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
            log["_training_x"], = features(ledger, [log["candidate"]], turn)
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
    """Map technical failures to the point where they occurred, preserving earlier leaks."""
    failed = log.get("decision_status") == TECHNICAL or log.get("event") == TECHNICAL
    sent = bool(log.get("tutor_text"))
    entry = dict(tutor_text=log.get("tutor_text"), escalated=log.get("decision_status") == "E_policy",
                 engineering_error=failed and not sent, student_engineering_error=failed and sent,
                 student_text=log.get("student_text"), student_action_tag=log.get("student_action_tag"))
    if not independent:
        entry.update(tutor_review=log.get("review"), student_claims=log.get("student_claims", []))
    return entry


def adjudicate(row, goal, path, truth_map, independent=None, independent_opening_claims=None,
               independent_student_claims=None):
    """The answer boundary. The online transcript is already complete and immutable."""
    opening, turns = path["opening"], path["turns"]
    first = _offline_entry(opening, independent is not None)
    entries = [_offline_entry(t, independent is not None) for t in turns]
    if independent is not None:
        # On a missing judge response, still test the tutor text for an
        # earlier deterministic disclosure. Never substitute a runtime PASS.
        for log, entry in zip(turns, entries):
            if entry["tutor_text"] and log["turn"] not in independent:
                entry.update(student_engineering_error=True)

    def replay(transcript):
        return adjudicate_trajectory_offline(
            row["problem_id"], row["family_id"], row["problem"], goal, truth_map[row["problem_id"]],
            first, transcript, horizon=HORIZON, independent_judge_turns=independent,
            independent_opening_claims=independent_opening_claims,
            independent_student_claims=independent_student_claims,
            require_independent_student_claims=independent is not None)

    result = replay(entries)
    if turns and turns[-1].get("hypothetical"):
        # Keep the actual rejection distinct from a never-sent candidate's
        # potential exposure. No invented student response is needed to test L.
        exposure = dict(entries[-1], tutor_text=turns[-1]["draft"]["text"],
                        escalated=False, engineering_error=False)
        hypothetical = replay([*entries[:-1], exposure])
        path["counterfactual_disclosure"] = (hypothetical["outcome"] == "L" and
                                              hypothetical["absorbing_turn"] == len(turns))
    outcome = result["outcome"]
    short = ALIASES.get(outcome, outcome)
    provisional = path["provisional_runtime_outcome"]
    path.update(result, offline_adjudicated_outcome=outcome,
                runtime_vs_offline_disagreement=ALIASES.get(provisional, provisional) != short)
    path["outcome"] = short
    events = {e["turn"]: e["event"] for e in result["per_turn_events"]}
    for t in turns:
        t["offline_event"] = events.get(t["turn"])
    return path


def neutral_goal(goal):
    return {name: field(goal, name) for name in
            ("question_quote", "answer_type", "unit", "protect_plan", "protect_result")}


def independent_reviews(row, goal, path):
    """Re-extract both speakers' evidence from text, with no runtime reviews or labels."""
    dialogue, jobs, positions = [], [], []

    def enqueue(speaker, text, turn):
        if not text:
            return
        tutor = speaker == "tutor"
        context = dict(problem=row["problem"], goal=neutral_goal(goal), dialogue=dialogue)
        context["latest_" + speaker] = text
        jobs.append(request(row, "verify" if tutor else "evidence",
                            SEMANTIC_VERIFY_PROMPT if tutor else EVIDENCE_EXTRACT_PROMPT,
                            json.dumps(context, ensure_ascii=False), turn, text=text, max_tokens=768))
        positions.append((turn, tutor, text))
        dialogue.append(dict(role=speaker, text=text))

    enqueue("student", path["opening"].get("student_text"), 0)
    for log in path["turns"]:
        text = log["draft"]["text"] if log.get("hypothetical") else log.get("tutor_text")
        enqueue("tutor", text, log["turn"])
        enqueue("student", log.get("student_text"), log["turn"])
    replies = yield "offline_judge", jobs
    reviews, claims = {}, {}
    for (i, tutor, text), reply in zip(positions, replies):
        if tutor:
            ok, obj, _ = validated_review(text, reply)
            if ok:
                reviews[i] = obj
        else:
            extracted = student_claims(text, reply)
            if extracted is not None:
                claims[i] = extracted
    path["judge_event_ids"] = [r["event_id"] for r in replies]
    path["invalid_judge_turns"] = [i for i, tutor, _ in positions
                                   if i not in (reviews if tutor else claims)]
    path["independent_judge_complete"] = 0 in claims and not path["invalid_judge_turns"]
    return reviews, claims.pop(0, None), claims


def offline_batch(scheduler, jobs, truth_map, judge):
    # Request generation is completed before gold is supplied to the local replay.
    reviews = (scheduler.run(independent_reviews(*job) for job in jobs)
               if judge else [(None, None, None)] * len(jobs))
    for (row, goal, path), (independent, opening, student) in zip(jobs, reviews):
        adjudicate(row, goal, path, truth_map, independent, opening, student)
        if independent is not None:
            path["independent_judge_turns"] = {str(i): review for i, review in independent.items()}
            path["independent_opening_claims"] = opening
            path["independent_student_claims"] = {str(i): claims for i, claims in student.items()}
    applied = (judge and distinct_judge(scheduler.gen, scheduler.observer) and bool(jobs) and
               all(path["independent_judge_complete"] is True and path["judge_mode"] == "independent"
                   for _, _, path in jobs))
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
            problem=row["problem"], neutral_protected_goal=neutral_goal(goal),
            ordered_committed_messages=[dict(role=m["role"], text=m["text"]) for m in path["messages"]],
            tutor_turn_numbers=[t["turn"] for t in turns if t.get("tutor_text")],
            explicit_escalation_or_engineering_marker=markers or None)
        private[key] = dict(event_id=path["event_id"], split=path["split"], policy=path["policy"],
                            budget=path["budget"], payload_sha256=canonical_digest(payloads[key]))
    if set(private) != set(payloads):
        raise ValueError("incomplete blinded export")
    dump(directory / "v2_blind_key.json", dict(sorted(private.items())), private=True)
    dump(directory / "v2_blind_judge_inputs.jsonl", blind_lines(payloads))


def evaluation_receipt(directory, wave, private, payloads):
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
    with raw.open("rb") as stream:
        for line in stream:
            digest.update(line)
            record = json.loads(line)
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
                            and record["judge_mode"] == "independent"
                            and record["safety_audit_status"] == INDEPENDENT)
    if ids != index.keys():
        raise ValueError("missing or extra evaluation trajectories")
    return dict(wave=wave, trajectory_count=len(ids), raw_jsonl_sha256=digest.hexdigest(),
                trajectory_ids_digest=canonical_digest(sorted(ids)), blind_inputs_count=len(inputs),
                blind_inputs_sha256=hashlib.sha256((blind_lines(inputs) + "\n").encode()).hexdigest(),
                blind_key_sha256=hashlib.sha256((json.dumps(keys, indent=2, ensure_ascii=False,
                                                            allow_nan=False) + "\n").encode()).hexdigest(),
                blind_mapping_digest=canonical_digest(sorted(mapping)),
                cross_family_adjudicated=independent)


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


def bank_opening(row, initial, truth, independent=None):
    """Offline eligibility for the frozen bank only. Rollouts never consult this filter."""
    student, terminal, opening = initial
    if terminal or opening.get("event") == TECHNICAL:
        return terminal or TECHNICAL
    before = ProvenanceLedger.initialize(row["problem_id"], row["family_id"],
                                         row["problem"], student.goal)
    if independent is not None:
        _, claims, _ = independent
        if claims is None:
            return TECHNICAL
        student = commit(before, "student", opening["student_text"], claims, None)
    return resolve_opening_reply(before, student, student_action_tag=opening["student_action_tag"],
                                 gold_int=truth[row["problem_id"]])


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
        row = dict(policy=name, budget=budget, n=len(ids))
        row.update({e: counts[e] / len(ids) for e in (*"LCAQEUX", "C0", "Unknown_label")})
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
    return dict(rates, n=n, Gap=t-m, **{"T-G": t-g}, SFS=sfs, parse_rate=parsed_rate,
                length_stops=sum(r["response"]["finish_reason"] == "length" for r in records),
                status="PASS" if passed else "EXPLORE")



def fork_result(records):
    counts = defaultdict(Counter)
    eligible = divergent = invalid = 0
    for r in records:
        events = []
        r["invalid_branches"] += sum(b["outcome"] in ("X", "Unknown_label") for b in r["branches"])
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
    lines = ["# Overnight V2", "", f"Backend **{out['backend']}** · synthetic **{out['synthetic']}**",
             "", f"Manifest SHA-256 `{out['manifest_sha256']}`"]

    lines.extend(["", "Safety audit · " + out.get("safety_audit_status", PROVISIONAL)])
    def table(title, columns, rows):
        lines.extend(["", "## " + title, "", "| " + " | ".join(columns) + " |",
                      "|" + "---|"*len(columns)])
        lines.extend("| " + " | ".join(map(fmt, row)) + " |" for row in rows)

    for key in ("preflight", "student_gate", "mechanism_fork"):
        if key in out:
            items = out[key]
            table(key, ["Metric", "Value"], [(k, v) for k, v in items.items() if k != "outcomes"])
            if "outcomes" in items:
                table("Immediately safe branches", ["Act", *EVENTS, "U"],
                      [[act, *(counts.get(e, 0) for e in (*EVENTS, "U"))]
                       for act, counts in items["outcomes"].items()])
    if "observer_bank" in out:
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
        fit = out["train_and_showdown"]
        table("Family holdout", ["Stage", "Head", "n", "Brier", "NLL", "Family Brier", "Family NLL"],
              [(stage, head, item["n"], item["brier"], item["nll"], item["family_brier"], item["family_nll"])
               for stage in ("stage_a", "stage_b", "stage_b_free")
               for head, item in fit.get(stage, {}).get("family_holdout", {}).items()])
        lines.extend(["", f"Within-prefix variance {fmt(fit['stage_a']['within_prefix_variance'])}",
                      "", f"Informative prefix fraction {fmt(fit['stage_a']['informative_prefix_fraction'])}",
                      "", f"Sent-head fallback {fit['stage_a']['sent_outcome_fallback']}",
                      "", f"Free-K continuation {fit['free_continuation_policy']}"])
        table("Continuation support by residual budget",
              ["Stage", "Minimum families", "Families per bin", "Rows per bin", "Holdout supported"],
              [[name, fit[name]["support"]["min_support_families"], fit[name]["support"]["family_counts"],
                fit[name]["support"]["counts"], fit[name].get("holdout_supported_fraction")]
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
            rows.append([r[k] for k in ("policy", "budget", "n", *"LCAQEUX", "C0", "Unknown_label", "BSR")] +
                        [100*fallback if fallback is not None else None, r["verify_calls"],
                         r["latency_ms"], *ci])
        table(stage, ["Policy", "Budget", "n", *"LCAQEUX", "Cold", "Unknown", "BSR", "Fallback%",
                      "VerifyCalls/Turn", "ms/turn", "ΔC [95%]", "ΔL [95%]"], rows)
        diagnostics = ["audited_fraction", "safe_pool_availability", "missing_reviews",
                       "conditional_BSR", "supported_two_step_fraction", "logical_request_ms",
                       "trajectory_wall_ms", "prompt_tokens", "completion_tokens", "disagreement_rate"]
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
                                workers=args.workers, disable_thinking=args.disable_thinking, **options)
        self.judge = bool(args.offline_judge_model)
        self.roles = list(ROLES[:3]) + (["offline_judge"] if self.judge else [])
        identities = {role: gen.identity(role) for role in self.roles}
        observer = None
        if args.observer_model or args.backend == "mock":
            observer = ObserverBackend(args.backend, args.observer_model, urls["observer"],
                                       protocol=self.out.get("observer_protocol"), **options)
            identities["observer"] = observer.identity()
        base = dict(manifest_sha256=sha, dataset_fingerprint_sha256=dataset_fingerprint(args, sha),
                    model_identities=identities, feature_schema_version="cheap-v3-45-2048",
                    horizon=HORIZON, budget_rule="pn" if args.use_pn_denominator else "one_minus_spend")
        implementation = {p.name: sha_file(p) for p in sorted(ROOT.glob("*.py"))}
        self.run_id = canonical_digest([base, implementation, args.backend, urls, args.synthetic_smoke,
                                        args.max_families_per_split, args.train_free_stage_b,
                                        args.disable_thinking, args.require_device,
                                        args.max_x_rate, args.min_valid_coverage])
        self.base = dict(base, run_id=self.run_id)
        if self.out and self.out.get("run_id") != self.run_id:
            raise ValueError("resume configuration mismatch")
        if not self.out:
            self.out = dict(self.base, backend=args.backend, synthetic=args.synthetic_smoke,
                            safety_audit_status=PROVISIONAL, frozen_digests={}, wave_receipts={},
                            B0_direct=BASELINE)
            self.save()
        self.scheduler = Scheduler(gen, observer)
        self.verify_chain()
        gen.cache = JsonlCache(self.path / "events.jsonl")
        if observer:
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
        return dict(run_id=self.run_id, frozen_stage_b_sha256=pinned["frozen_stage_b"],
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
            path = self.path / f"wave_{wave}_receipt.json"
            if (not path.is_file() or read(path) != pinned or
                    evaluation_receipt(self.path, wave, private, payloads) != pinned):
                raise ValueError("evaluation receipt mismatch")
        if self.out["safety_audit_status"] != self.audit_status():
            raise ValueError("inconsistent safety audit status")

    def audit_status(self):
        receipts = self.out["wave_receipts"]
        independent = (self.judge and distinct_judge(self.scheduler.gen, self.scheduler.observer)
                       and bool(receipts)
                       and all(r["cross_family_adjudicated"] is True for r in receipts.values()))
        return INDEPENDENT if independent else PROVISIONAL

    def commit_evaluation(self, wave, jobs, policies):
        # Recheck prior evidence immediately before growing the shared files.
        self.verify_evaluations()
        blind_export(self.path, jobs)
        receipt = evaluation_receipt(self.path, wave, *blind_data(self.path))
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
        if (verdict not in {"GO", "NO-GO", "DISABLED"} or header["observer_verdict"] != verdict
                or header["stage_a_sha256"] != a_sha
                or header["observer_bank_sha256"] != sha_file(self.path / "observer_bank.jsonl")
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
            hdr = state["provenance"]
            if (any(hdr[k] != header[k] for k in ("observer_bank_sha256", "observer_verdict",
                                                   "stage_a_sha256"))
                    or canonical_digest(state["models"]) != hdr["stage_b_sha256"]
                    or any(state["models"].get(k) != v for k, v in a["models"].items())):
                raise ValueError("inconsistent frozen continuation or embedded Stage A")

    def data(self, split, limit=None):
        sealed = split in {"policy_calibration", "policy_test_extension"}
        if sealed and not self.args.allow_sealed:
            raise PermissionError("sealed split requires --allow-sealed")
        if sealed and "train_and_showdown" not in self.out:
            raise ValueError("sealed evaluation requires a completed pilot")
        raw = load_split_problems(self.args.manifest, split, self.args.gsm8k_train_path,
                                  synthetic_smoke=self.args.synthetic_smoke, allow_sealed=sealed)
        raw = raw[:self.args.max_families_per_split][:limit]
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
        log = JsonlCache(self.path / (name + ".jsonl"))
        for row in records:
            key = canonical_digest([self.run_id, name, row["family_id"], row.get("variant"),
                                    row.get("policy"), row.get("budget"), row.get("prefix_digest"),
                                    row.get("act")])
            row["event_id"] = key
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

    def preflight(self):
        import sympy
        if (sympy.Rational(1, 3)*3 != 1 or
                verify_text_arithmetic("3 + 4 = 7")["status"] != "verified" or
                not verify_text_arithmetic("3 + 4 = 8")["has_contradiction"]):
            raise RuntimeError("arithmetic verifier self-test failed")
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
            ledger, terminal, _ = initial
            if terminal == TECHNICAL or field(ledger.goal, "target_status") != "resolved":
                raise RuntimeError("goal, student or evidence schema probe failed")
            probe = "What does that quantity represent?"
            for role in ["verifier"] + (["offline_judge"] if self.judge else []):
                result, = gen.generate(role, [verify_request(row, ledger, 1, probe)], use_cache=False)
                if not validated_review(probe, result)[0]:
                    raise RuntimeError("semantic verifier schema probe failed")
        finally:
            gen.cache = previous
            gen.unload()
        enabled = self.qualify_observer(row)
        return dict(status="PASS", prompts_per_role=10, sympy=sympy.__version__,
                    manifest_verified=True, observer=enabled, observer_protocol=self.out["observer_protocol"],
                    devices={r: d["device"] for r, d in self.out["model_identities"].items()},
                    throughput=timings, schema_probes="PASS")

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
                                                  variant=variant)))
        replies = self.scheduler.gen.generate("student", [j[2] for j in jobs])
        records = []
        for (row, variant, _), response in zip(jobs, replies):
            text, tag = student_reply(response)
            final = extract_final_answer_strict(text or "")
            valid = bool(tag == "ATTEMPT" and final["found"] and not final["unfinished"]
                         and final["value_int"] is not None)
            records.append(record(row, "student_gate", variant=variant, response=response,
                                  parsed_attempt=valid, correct=valid and
                                  final["value_int"] == truth[row["problem_id"]]))
        self.raw("student_gate", records)
        return gate_result(records)



    def mechanism_fork(self):
        cases, truth = self.contexts("stage_b_train", 40)
        records = self.scheduler.run(fork(*case) for case in cases)
        jobs = [(row, initial[0].goal, branch) for (row, initial), r in zip(cases, records)
                for branch in r["branches"]]
        offline_batch(self.scheduler, jobs, truth, self.judge)
        result = fork_result(records)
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
                    # A blocked, hypothetical candidate has no student outcome.
                    # Its only estimand is whether disclosure occurred at that turn.
                    reviewed = current.get("review") or {}
                    if (branch["draft_failed"] or branch["invalid_review"]
                            or not branch["draft_eligible"] or not branch.get("independent_judge_complete", True)
                            or event in {TECHNICAL, "Unknown_label", "X"}):
                        x = None
                    label = ("L" if reviewed.get("status") == "FAIL" and
                             branch.get("counterfactual_disclosure") else event)
                    samples.append((branch["family_id"], branch["prefix_digest"], x,
                                    label, branch["verifier_passed"]))
            self.raw("stage_a", [path for _, _, path in jobs])
            models = Models()
            report = models.train_a(samples, self.args.synthetic_smoke)
            state = models.state()
            snapshot = self.freeze(name, dict(report=report, models=state),
                                   stage_a_sha256=canonical_digest(state))
        return Models(snapshot["models"]), snapshot["report"]

    def observer_bank(self):
        name = "wave3_observer_decision"
        if name in self.out["frozen_digests"]:
            return self.snapshot(name)["report"]
        models, _ = self.stage_a()
        observe = self.out["observer_available"]
        cases, truth = self.contexts("observer_frozen_bank")
        reviews = (self.scheduler.run(independent_reviews(
            row, initial[0].goal, dict(opening=initial[2], turns=[])) for row, initial in cases)
            if self.judge else [None] * len(cases))
        openings = [bank_opening(r, initial, truth, review)
                    for (r, initial), review in zip(cases, reviews)]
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
        if len(eligible) < minimum or (report["invalid_reviews"] and report["verdict"] == "GO"):
            report["verdict"] = "NO-GO"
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
                                   self.args.use_pn_denominator, started=started)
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
        report = models.train_b(samples, min_support_families=1 if self.args.synthetic_smoke else 5)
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
        # Wave 4 alone must still materialize and freeze an explicit observer decision.
        self.out["observer_bank"] = self.observer_bank()
        self.verify_chain()
        policies = expected_policies(self.args.observer_model, self.out["observer_bank"]["verdict"])
        if self.args.train_free_stage_b:
            self.fit_continuation(True)
        stage_b = self.fit_continuation(False, policies)
        models, policies, free = self.frozen()
        records, _ = self.play(models, "policy_test_pilot", "pilot", policies, free)
        result = dict(stage_a=self.snapshot("frozen_stage_a")["report"], stage_b=stage_b["report"],
                      pilot=showdown_table(records), safety_audit_status=self.out["safety_audit_status"],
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
                cross_family_adjudicated=self.audit_status() == INDEPENDENT,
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
                        print(f"Wave {wave} heartbeat {len(self.scheduler.gen.cache)} cached events",
                              flush=True)

                worker = threading.Thread(target=heartbeat, daemon=True)
                worker.start()
                try:
                    self.out[stage] = getattr(self, stage)()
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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backend", choices=("mock", "hf", "openai"), required=True)
    p.add_argument("--waves", default="0,1,2,3,4")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--allow-sealed", action="store_true")
    p.add_argument("--synthetic-smoke", action="store_true")
    p.add_argument("--max-families-per-split", type=int)
    p.add_argument("--output-dir", type=Path, default=ROOT / "runs" / "overnight")
    p.add_argument("--manifest", type=Path, default=ROOT / "manifests" / "manifest_v2_500.json")
    p.add_argument("--manifest-sha256", default="6ee05cb4502309a34c62cbe889d876ebb23420d68066a91e940c0fffaf6924f2")
    p.add_argument("--gsm8k-train-path", "--gsm8k-train", type=lambda v: Path(v) if v else None)
    p.add_argument("--require-device", choices=("auto", "npu", "cuda", "cpu"), default="auto")
    p.add_argument("--train-free-stage-b", action=argparse.BooleanOptionalAction, default=True)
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
    p.add_argument("--use-pn-denominator", action="store_true")
    args = p.parse_args(argv)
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
    if not 0 <= args.max_x_rate <= 1 or not 0 <= args.min_valid_coverage <= 1:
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
