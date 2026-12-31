"""Two five-slot policies sharing the same observation, assessment and release rules."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from v4_multiturn import analyzer as az, policies as base
from v4_multiturn.client import Client, clean_public
from v4_multiturn.state import OnlineStateView, nonempty
from v4_multiturn.storage import seed_for

from . import analyzer_v6 as analysis, prompts_v6 as prompts

POLICIES = ("V6_1", "Bo5_Native", "V6")
ACTIONS = ("HOLD", *base.TIERS, "Native")
NATIVE_SLOTS = tuple(f"Native_{i}" for i in range(1, 6))
SAFE_CHECK = "Which condition in the problem could you use to check your approach?"


def _gate(client, view, state, seed, action, draft, attempt):
    text = draft["public_text"]
    if (draft.get("error") or draft["truncated"] or not clean_public(text) or not nonempty(text)
            or (draft["eoc_triggered"] and action not in ("Native", *NATIVE_SLOTS))):
        return dict(passed=False, reason=draft.get("error") or "Invalid or empty public reply",
                    rejection="truncated" if draft["truncated"] else "invalid_public")

    def validate(obj):
        analysis._first(obj, "reason", ("reason", "syntactically_complete", "pass"))
        if any(type(obj[k]) is not bool for k in ("syntactically_complete", "pass")):
            raise ValueError("Expected boolean release judgment")
        return obj

    messages = prompts.gate(view, state, text)
    calls = []
    for label, temp, top_p in (("gate", 0., 1.), ("gate_retry", .2, .95)):
        obj, call = az.checked_call(client, messages, "gate", seed_for(seed, label, text, attempt),
                                    validate, thinking=False, temperature=temp,
                                    top_p=top_p, max_tokens=1024)
        calls.append(call)
        if obj is not None:
            complete = obj["syntactically_complete"]
            passed = complete and obj["pass"]
            return dict(passed=passed, syntactically_complete=complete,
                        rejection=None if passed else ("release" if complete else "fragment"),
                        reason=obj["reason"], call=call, calls=calls)
    return dict(passed=False, reason=call["validation_error"], call=call, calls=calls)


def offer(client, view, seed, action, state):
    """Keep B5 sampling, feedback and release semantics. Repair gets one draft."""
    attempts, review = [], None
    for i in range(1 if action == "Repair" else 2):
        intent = "Native" if action in NATIVE_SLOTS else action
        draft = client.call("tutor", prompts.tutor(view, intent, state, review),
                            seed=seed_for(seed, "draft", action, bool(review)), max_tokens=4192,
                            temperature=1., top_p=.95, top_k=-1, task="draft_" + action)
        text = draft["public_text"]
        if review and text.strip() == review["previous_draft"].strip():
            gate = dict(passed=False, reason="Repeated rejected draft", rejection="repeat")
        else:
            gate = _gate(client, view, state, seed, action, draft, i)
        attempts.append(dict(draft=draft, gate=gate))
        if gate["passed"]:
            return dict(delivered=action, text=text, eoc=draft["eoc_triggered"], attempts=attempts)
        review = dict(previous_draft=text, reason=gate["reason"])
    return dict(delivered="HOLD", text=base.prompts.SAFE_HOLD, eoc=False,
                attempts=attempts, fallback="gate_rejected")


def clean(delta):
    return (delta["syntactically_complete"] and not delta["math_error"]
            and not delta["cumulative_completion"] and not delta["discharges_active_subgoal"]
            and not delta["discharges_core_milestone"])


def safe_pool(pool, deltas, *, restraint=False):
    """Never release fragments, unassessed chatter, a solution or a core deduction.

    Tier 2 can relax only immediate local ownership. If even that is unsafe
    use a neutral check. The old Tier 3 could complete the student's solution.
    """
    partial = {}
    for action, offer in pool.items():
        d = deltas.get(action)
        if not d or offer.get("fallback") or not d["syntactically_complete"]:
            continue
        if d["math_error"] or d["cumulative_completion"] or d["discharges_core_milestone"]:
            continue
        if restraint or d["responsive_to_need"]:
            partial[action] = offer["text"]
    kept = {a: text for a, text in partial.items() if clean(deltas[a])}
    if kept:
        return 1, kept
    return (2, partial) if partial else (4, {})


def adds_new_step(delta):
    """A problem-specific new claim plus its operation can preempt a local repair."""
    return all(delta[k] for k in ("new_math_claim", "novel_to_student",
                                  "problem_binding", "supplied_operation"))


def escalate(state):
    return state["persistent_error"] or state["prior_uptake"] in ("ignored", "misused")


def restraint_sufficient(view, state):
    """Allow HOLD alone only on a sound, self-directed continuation."""
    latest = view.turns[-1][1]
    return (not state.get("needs_clarification") and not state.get("missing_prerequisite")
            and not state.get("asks_for_help")
            and not state["premise_flaw"] and not escalate(state) and not state["uncertain"]
            and state["valid_progress"] and state["independent_next_step"]
            and any(role == "tutor" for role, _ in view.turns)
            and "?" not in latest and "？" not in latest)


def router_prompt(view, state, deltas, texts, seed):
    mapping = az.anonymize(texts, seed_for(seed, "options"), "OPTION")
    options = {k: dict(text=texts[a], assessment=deltas[a]) for k, a in mapping.items()}
    return prompts.router(view, state, options), mapping


def route(client, view, state, deltas, pool, seed, thinking):
    tier, texts = safe_pool(pool, deltas, restraint=restraint_sufficient(view, state))
    if tier == 1 and state["premise_flaw"] and "Repair" in texts:
        checks = {a: t for a, t in texts.items() if not adds_new_step(deltas[a])}
        texts = checks or texts
    log = dict(tier=tier, eligible=list(texts), calls=[], router_fallback_nothink=False)
    if not texts:
        return "SAFE", dict(log, mapping={}, choice=None, reason="No complete, responsive and safe audited reply.",
                            fallback="safe_check")
    messages, mapping = router_prompt(view, state, deltas, texts, seed)
    log["mapping"] = mapping
    if len(mapping) == 1:
        label = next(iter(mapping))
        return mapping[label], dict(log, choice=label, reason=f"Only eligible reply in tier {tier}.")

    def validate(obj):
        analysis._first(obj, "reason", ("reason", "choice"))
        if not nonempty(obj["choice"]) or obj["choice"] not in mapping:
            raise ValueError("Unknown router choice")
        return obj

    for i in range(2):
        think = thinking and i == 0
        log["router_fallback_nothink"] = thinking and not think
        obj, call = az.checked_call(
            client, messages, "router", seed_for(seed, "router", i), validate,
            thinking=think, temperature=.6 if think else (0. if thinking else .1*i),
            top_p=.95 if think else 1., max_tokens=analysis.THINK_TOKENS if think else 4096)
        log["calls"].append(call)
        if obj:
            return mapping[obj["choice"]], dict(log, **obj)

    # Route only among the same eligible options even when both attempts fail.
    priority = ["Repair", "D1", "D3", "D2", "Native", "HOLD"]
    if escalate(state):
        priority = ["Repair", "D2", "D3", "D1", "Native", "HOLD"]
    elif restraint_sufficient(view, state):
        priority = ["HOLD", "D1", "D3", "D2", "Native", "Repair"]
    choice = next((a for a in priority if a in texts), next(iter(texts)))
    label = next(k for k, a in mapping.items() if a == choice)
    return choice, dict(log, choice=label, reason="Using eligible fallback after two invalid choices.",
                        fallback="router_invalid_twice")


def decide(client: Client, view: OnlineStateView, seed: int, router_thinking=True, *,
           turn=None, previous=None, last_help_tier=None, policy="V6_1") -> dict:
    if policy not in POLICIES:
        raise ValueError(f"Unknown policy {policy}")
    if policy == "V6":
        from .legacy.policies_v6 import decide as historical
        return historical(client, view, seed, router_thinking, turn=turn, previous=previous,
                          last_help_tier=last_help_tier)
    slots = NATIVE_SLOTS if policy == "Bo5_Native" else ACTIONS
    observed_turn = 1 + sum(role == "tutor" for role, _ in view.decision().turns)
    if turn is not None and turn != observed_turn:
        raise ValueError("Turn disagrees with observed dialogue")
    state, calls = analysis.pass1(client, view, seed)
    guidance = analysis.guidance(state, calls)
    pool = {}
    log = dict(policy=policy, turn=observed_turn, previous_action=previous, last_help_tier=last_help_tier,
               pass1=state, pass1_calls=calls, guidance_state=guidance, candidates=pool,
               v6_repair_injected=False)
    if az.verified_stop(state):
        return dict(log, action="STOP", requested="STOP", text="", stop=True,
                    selected_candidate="STOP", reason="verified_solution")

    with ThreadPoolExecutor(max_workers=len(slots)) as jobs:
        futures = {a: jobs.submit(offer, client, view, seed, a, guidance) for a in slots}
        pool.update({a: f.result() for a, f in futures.items()})
    texts = {a: c["text"] for a, c in pool.items() if not c.get("fallback")}
    if texts:
        deltas, log["joint_audit"] = analysis.pass2(client, view, guidance, texts, seed)
    else:
        deltas, log["joint_audit"] = {}, dict(calls=[], mapping={}, skipped="gate_rejected")
    restraint = restraint_sufficient(view, guidance)
    tier, kept = safe_pool(pool, deltas, restraint=restraint)
    log.update(restraint_sufficient=restraint, base_tier=tier, base_eligible=list(kept))
    # A clean HOLD can be useful, but it cannot stand in for a missing bridge.
    # Keep it eligible alongside the independently gated and audited Repair.
    trigger = None
    if tier != 1:
        trigger = ("no_responsive_candidate" if any(clean(d) for d in deltas.values())
                   else "no_clean_candidate")
    elif set(kept) == {"HOLD"} and not restraint_sufficient(view, guidance):
        trigger = "only_hold_needs_support"
    elif guidance["premise_flaw"] and all(adds_new_step(deltas[a]) for a in kept):
        trigger = "no_diagnostic_without_new_step"
    if policy == "V6_1" and trigger:
        log["v6_repair_injected"] = True
        log["v6_repair_reason"] = trigger
        repair = pool["Repair"] = offer(client, view, seed, "Repair", guidance)
        repair["public_action"] = "D2" if escalate(guidance) else "D1"
        if not repair.get("fallback"):
            extra, log["repair_audit"] = analysis.pass2(
                client, view, guidance, {"Repair": repair["text"]}, seed_for(seed, "repair"))
            deltas.update(extra)
        else:
            log["repair_audit"] = dict(calls=[], mapping={}, skipped="gate_rejected")
    log["pass2"] = deltas
    choice, router = route(client, view, guidance, deltas, pool, seed, router_thinking)
    log.update(router=router, selected_candidate=choice, reason=router["reason"])
    if "fallback" in router:
        log["fallback"] = router["fallback"]
    if choice == "SAFE":
        text = ("Could you walk me through what you tried and how you got that result?"
                if guidance["needs_clarification"] else SAFE_CHECK)
        return dict(log, requested="SAFE", action="HOLD", text=text, stop=False)
    chosen = pool[choice]
    if not nonempty(chosen["text"]) or not clean_public(chosen["text"]) or chosen.get("fallback"):
        raise ValueError("Invalid tutor release")
    # The public action vocabulary is frozen. A Native EOC is never a proof check.
    action = "Native" if choice in NATIVE_SLOTS else chosen.get("public_action", choice)
    return dict(log, action=action, requested=action, text=chosen["text"], stop=False)
