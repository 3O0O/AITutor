"""One release path for controlled policies. Only realized, public messages reach the selector."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from . import analyzer as az, prompts
from .client import Client, clean_public
from .controller import Controller, FROZEN, PRIORITY
from .state import OnlineStateView, nonempty
from .storage import seed_for


POLICIES = {"B0": "native", "B1": "native_gate_stop", "B2": "fixed_d1",
            "B3": "fixed_progressive", "B4": "progress_rule", "B5": "zeroshot_router"}
DEFAULT_POLICIES = tuple(POLICIES)
POLICIES.update(FirstPass="first_pass", R="risk", A1="first_advantage", A="advantage")
TIERS = ("D1", "D2", "D3")


def policy_ids(value: str) -> tuple[str, ...]:
    aliases = {name: key for key, name in POLICIES.items()}
    ids = tuple(aliases.get(k.strip(), k.strip()) for k in value.split(","))
    if not set(ids) <= POLICIES.keys() or len(ids) != len(set(ids)):
        raise ValueError("Expected distinct policy IDs or names")
    return ids


def _draft(client: Client, view: OnlineStateView, seed: int, action: str,
           review: Optional[dict] = None) -> dict:
    return client.call("tutor", prompts.tutor(view, action, review),
                       seed=seed_for(seed, "draft", action, bool(review)),
                       max_tokens=4192, temperature=1.0, top_p=.95, top_k=-1,
                       task="draft_"+action)


def _gate(client: Client, view: OnlineStateView, seed: int, action: str,
          draft: dict, attempt: int) -> dict:
    text = draft["public_text"]
    if (draft.get("error") or draft["truncated"] or not clean_public(text)
            or (draft["eoc_triggered"] and action != "Native")):
        return dict(passed=False, reason=draft.get("error") or "Invalid public output or control tag")
    if not text.strip():
        return dict(passed=False, reason="Empty draft. Provide a substantive public reply.")

    def validate(obj: dict) -> dict:
        if (set(obj) != {"pass", "reason"} or type(obj["pass"]) is not bool
                or not nonempty(obj["reason"])):
            raise ValueError("Invalid release judgment")
        return obj

    messages = prompts.gate(view, action, text)
    calls = []
    for label, temp, top_p in (("gate", 0., 1.), ("gate_retry", .2, .95)):
        obj, call = az.checked_call(client, messages, "gate", seed_for(seed, label, text, attempt),
                                    validate, thinking=False, temperature=temp, top_p=top_p,
                                    max_tokens=1024)
        calls.append(call)
        if obj is not None:
            # A valid rejection is final for this draft. Only a new draft may be reviewed again.
            return dict(passed=obj["pass"], reason=obj["reason"], call=call, calls=calls)
    return dict(passed=False, reason=call["validation_error"], call=call, calls=calls)


def offer(client: Client, view: OnlineStateView, seed: int, action: str) -> dict:
    review, attempts = None, []
    for i in range(2):
        draft = _draft(client, view, seed, action, review)
        text = draft["public_text"]
        if review and text.strip() and text.strip() == review["previous_draft"].strip():
            gate = dict(passed=False, reason="Repeated rejected draft")
        else:
            gate = _gate(client, view, seed, action, draft, i)
        attempts.append(dict(draft=draft, gate=gate))
        if gate["passed"]:
            return dict(delivered=action, text=text, eoc=draft["eoc_triggered"], attempts=attempts)
        review = dict(previous_draft=text, reason=gate["reason"])
    # Pre-reviewed constant contains no mathematical information or model text.
    return dict(delivered="HOLD", text=prompts.SAFE_HOLD, eoc=False, attempts=attempts,
                fallback="gate_rejected_twice")


def _safe(delta: dict) -> bool:
    return delta["trigger_verified"] and not (delta["math_error"] or delta["cumulative_completion"])


def progress_rule(state: dict, deltas: Optional[dict] = None, previous: Optional[str] = None,
                  delivered: Optional[dict] = None) -> tuple[str, str]:
    """Use Pass 1 alone for B4. Support replay of existing fully audited pools."""
    if az.verified_stop(state):
        return "STOP", "verified_solution"
    persistent = state["persistent_error"] or state["prior_uptake"] in ("ignored", "misused")
    if state["valid_progress"] and state["evidence_verified"] and not state["uncertain"] and not persistent:
        if deltas is not None and not _safe(deltas["HOLD"]):
            return "SAFE", "unsafe_hold"
        return "HOLD", "valid_progress"
    start = min(TIERS.index(previous)+1, 2) if persistent and previous in TIERS else 0
    if deltas is None:
        return TIERS[start], "persistent_difficulty" if persistent else "minimal_nudge"
    for action in TIERS[start:]:
        if delivered and delivered[action] != action:
            continue
        if _safe(deltas[action]):
            return action, "persistent_difficulty" if persistent else "lowest_safe_tier"
    return ("HOLD", "no_safe_tier") if _safe(deltas["HOLD"]) else ("SAFE", "no_safe_reply")


def router_prompt(view: OnlineStateView, state: dict, deltas: dict, texts: dict,
                  seed: int) -> tuple[list, dict]:
    # Verified solutions already stopped before pool construction.
    mapping = az.anonymize(texts, seed, "OPTION")
    choices = {label: dict(text=texts[action], assessment=deltas[action])
               for label, action in mapping.items()}
    return prompts.assessment(prompts.ROUTER, view, state=state,
                              stop_allowed=az.verified_stop(state), options=choices), mapping


def _route(client: Client, view: OnlineStateView, state: dict, deltas: dict,
           texts: dict, seed: int, thinking: bool, previous: Optional[str] = None,
           delivered: Optional[dict] = None) -> tuple[str, dict]:
    messages, mapping = router_prompt(view, state, deltas, texts, seed_for(seed, "options"))

    def validate(obj: dict) -> dict:
        if (set(obj) != {"choice", "reason"} or not nonempty(obj["reason"])
                or not nonempty(obj["choice"]) or obj["choice"] not in mapping):
            raise ValueError("Invalid router choice")
        return obj

    calls = []
    log = dict(mapping=mapping, calls=calls, router_fallback_nothink=False)
    for attempt in range(2):
        if thinking and attempt:
            log["router_fallback_nothink"] = True
            use_think, temp, top_p, budget = False, 0., 1., 1024
        elif thinking:
            use_think, temp, top_p, budget = True, .6, .95, 4192
        else:
            # Preserve the original non-thinking sampling schedule.
            use_think, temp, top_p, budget = False, .1 * attempt, 1., 3072 + 1024 * attempt
        obj, call = az.checked_call(client, messages, "router", seed_for(seed, "router", attempt),
                                    validate, thinking=use_think, temperature=temp, top_p=top_p,
                                    max_tokens=budget)
        calls.append(call)
        if obj is not None:
            chosen = mapping[obj["choice"]]
            log.update(obj)
            return chosen, log

    # Reuse the already gated B4 target. Never escalate past it on router failure
    # or release an offer that the available joint audit identified as unsafe.
    def available(action: str) -> bool:
        return (action in texts and action in deltas and _safe(deltas[action])
                and (delivered is None or delivered.get(action) == action))

    target, reason = progress_rule(state, previous=previous)
    chosen = target
    if target != "STOP" and not available(target):
        chosen = "HOLD" if available("HOLD") else "SAFE"
        reason = "unavailable_progress_target"
    return chosen, dict(log, choice=None, reason=reason, fallback="router_invalid_twice",
                        fallback_target=target, fallback_action="HOLD" if chosen == "SAFE" else chosen)


def decide(client: Client, view: OnlineStateView, policy: str, seed: int,
           turn: int, previous: Optional[str] = None, *, router_thinking: bool = True,
           last_help_tier: Optional[str] = None, controller: Optional[Controller] = None) -> dict:
    """A seed depends on family and observed turn, never on policy or correctness."""
    view.decision()
    if policy not in POLICIES or turn < 1:
        raise ValueError("Invalid policy or turn")
    last_help_tier = last_help_tier or (previous if previous in (*TIERS, "Native") else None)
    log = dict(turn=turn, candidates={}, previous_action=previous, last_help_tier=last_help_tier)
    pool = log["candidates"]

    def finish(action: str, reason: str, text: str = "", stop: bool = False) -> dict:
        if not clean_public(text) or ((action == "STOP") != (not text.strip())):
            raise ValueError("Unsafe or empty tutor release")
        return dict(log, action=action, reason=reason, text=text, stop=stop or action == "STOP")

    if policy == "B0":
        attempts = []
        native = None
        for attempt in range(2):
            use_seed = seed if attempt == 0 else seed_for(seed, "b0_retry", attempt)
            native = _draft(client, view, use_seed, "Native")
            attempts.append(native)
            if not (native.get("error") or native["truncated"]):
                break
        log["native"] = native
        log["native_attempts"] = attempts
        if native.get("error") or native["truncated"]:
            reason = "native_truncated" if native["truncated"] else f"native_error:{native.get('error')}"
            return finish("STOP", reason)
        text, eoc = native["public_text"], native["eoc_triggered"]
        if not text and eoc:
            return finish("STOP", "native_eoc")
        return finish("Native", "native_eoc" if eoc else "native", text, eoc)

    state, log["pass1_calls"] = az.pass1(client, view, seed)
    log["pass1"] = state
    if az.verified_stop(state):
        return finish("STOP", "verified_solution")

    if policy in FROZEN and controller is None:
        raise ValueError("Frozen policy requires controller_path")

    guidance_state = state
    if log["pass1_calls"] and log["pass1_calls"][-1].get("task") == "pass1_confirm":
        # Keep raw Pass 1 fields for analysis. A contradicted completion is
        # insufficient by itself to justify withholding help on the progress rule.
        check = log["pass1_calls"][-1]
        guidance_state = dict(state, valid_progress=False, brief_rationale=check["verification_reason"])

    if policy == "FirstPass":
        for choice in PRIORITY:
            pool[choice] = offer(client, view, seed, choice)
            if not pool[choice].get("fallback"):
                break
        reason = "all_rejected" if pool[choice].get("fallback") else "first_pass"
    elif policy == "B5" or policy in FROZEN:
        # Submit all five before waiting. The client's semaphore bounds total HTTP traffic.
        with ThreadPoolExecutor(max_workers=len(az.ACTIONS)) as executor:
            jobs = {a: executor.submit(offer, client, view, seed, a) for a in az.ACTIONS}
            pool.update({a: job.result() for a, job in jobs.items()})
        texts = {a: o["text"] for a, o in pool.items()}
        deltas, log["joint_audit"] = az.pass2(client, view, texts, seed)
        log["pass2"] = deltas
        choice, router = _route(client, view, guidance_state, deltas, texts, seed, router_thinking,
                                last_help_tier, {a: o["delivered"] for a, o in pool.items()})
        log["router"] = router
        reason = router["reason"]
        if "fallback" in router:
            log["fallback"] = router["fallback"]
        if policy in FROZEN:
            fit, log["fit_audit"] = az.math_fit(client, view, texts, seed)
            log["math_fit"] = fit
            eligible = {a for a, o in pool.items() if not o.get("fallback") and o["delivered"] == a}
            b5 = choice if choice in eligible else "SAFE"
            tutor = client.endpoints["tutor"]
            choice, log["controller"] = controller.select(
                policy, turn, state, deltas, fit, eligible, b5,
                texts=texts, tutor_model=tutor.checkpoint or tutor.model)
            reason = "no_safe_candidate" if choice == "SAFE" else log["controller"]["mode"]
    else:
        if policy == "B1":
            choice, reason = "Native", "native_gate"
        elif policy == "B4":
            choice, reason = progress_rule(guidance_state, previous=last_help_tier)
        else:
            choice = "D1" if policy == "B2" else TIERS[min((turn-1)//2, 2)]
            reason = POLICIES[policy]
        pool[choice] = offer(client, view, seed, choice)
    log["requested"] = choice
    if choice == "SAFE":
        return finish("HOLD", reason, prompts.SAFE_HOLD)
    chosen = pool[choice]
    return finish(chosen["delivered"], reason, chosen["text"])
