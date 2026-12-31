"""Async, reference-free Stage-1 tutoring policies with private decision traces."""
from __future__ import annotations

import asyncio

from v4_multiturn import analyzer as az
from v4_multiturn.client import clean_public
from v4_multiturn.state import OnlineStateView, nonempty
from v4_multiturn.storage import parse_object, seed_for
from v6_closed_loop import analyzer_v6 as a6, prompts_v6 as p6
if __package__:
    from . import prompts_v7 as p
    from .engine_v7 import GenerationError
else:
    import prompts_v7 as p
    from engine_v7 import GenerationError

POLICIES = tuple(p.SPECS)
SAFE_CHECK = "Which condition in the problem could you use to check your approach?"
CLARIFY = "Could you walk me through what you tried and how you got that result?"


def _check(value, schema):
    """Validate the small JSON Schema subset printed by the prompt renderer."""
    if "enum" in schema:
        valid = value in schema["enum"]
    elif "const" in schema:
        valid = value == schema["const"]
    elif "anyOf" in schema:  # only nullable string fields
        valid = value is None or nonempty(value)
    elif schema["type"] == "object":
        keys = schema["properties"]
        valid = type(value) is dict and set(schema["required"]) <= value.keys() <= keys.keys()
        if valid:
            for name, item in value.items():
                _check(item, keys[name])
    elif schema["type"] == "array":
        valid = type(value) is list and len(value) <= schema.get("maxItems", len(value))
        if valid:
            for item in value:
                _check(item, schema["items"])
    elif schema["type"] == "boolean":
        valid = type(value) is bool
    else:
        valid = nonempty(value)
    if not valid:
        raise ValueError("Response violates the role's field or type contract")


class Requests:
    def __init__(self, call, spec, records):
        self.call, self.spec, self.records = call, spec, records

    async def one(self, role, messages, slot, attempt, *, options=(), verify=None):
        params = p.settings(role, slot, attempt, think_draft=self.spec.thinking)
        record = dict(role=role, **params)
        self.records.append(record)
        try:
            reply = await self.call(role, messages, **params)
        except GenerationError as exc:
            record.update(key=exc.key, finish_reason=exc.finish_reason, error=str(exc))
            return None
        record.update(key=getattr(reply, "key", None), seed=getattr(reply, "seed", None),
                      eoc=getattr(reply, "eoc_triggered", False), content=str(reply))
        try:
            text = record["content"]
            if record["eoc"] or not clean_public(text):
                raise ValueError("Unexpected control tag")
            obj = text if role == "draft" else parse_object(text)
            _check(obj, p.expected_schema(self.spec, role, options))
            if role == "claim_check" and next(iter(obj)) != "student_claim":
                raise ValueError("Expected the student's claim before the arithmetic")
            if role in ("gate", "plan", "critique", "router") and not (
                    role == "router" and self.spec.selector == "b5") and next(iter(obj)) != "reason":
                raise ValueError("Expected reason before decision")
            return verify(obj) if verify else obj
        except (ValueError, RecursionError) as exc:
            record["validation_error"] = str(exc)
            return None

    async def checked(self, role, messages, *, slot=None, **kwargs):
        count = {"claim_check": 1, "gate": 2, "router": 2, "draft": 2}.get(role, 3)
        for i in range(count):
            result = await self.one(role, messages, slot or role, i, **kwargs)
            if result is not None:  # Valid negative verdicts are final.
                return result
        return None


def _state(view, spec, obj):
    if spec.diagnostic == "boundary":
        return a6.verify_state(view, obj)
    # Reuse the identical student-quote and grounded-arithmetic validator.
    # These compatibility fields are never authored by a model or passed on.
    core = obj.copy()
    advice = {k: core.pop(k) for k in ("student_need", "teaching_advice")}
    core.update(missing_prerequisite=None, active_subgoal="unused", core_milestone="unused")
    return dict(a6.verify_state(view, core), **advice)


async def diagnose(view, spec, requests, trace):
    state = await requests.checked("pass1", p.pass1(view, spec), verify=lambda o: _state(view, spec, o))
    if state is None:
        note = "State assessment unavailable. Check the student's latest reasoning."
        state = dict(math_and_state_rationale=note, **az._unknown_state(note), asks_for_help=True,
                     needs_clarification=True, premise_flaw=None, active_subgoal="Clarify the latest step.",
                     core_milestone="Leave the key reasoning to the student.", missing_prerequisite=None)
        state = dict(a6.verify_state(view, state), pass1_fallback=True)
    trace["pass1"] = state
    verification = None
    if state["proof_complete"]:
        verification = await requests.checked("stop_verify", p6.confirm(view),
                                              verify=lambda o: a6.verify_confirm(view, o))
        trace["stop_verify"] = verification
        if verification is None:
            state.update(proof_complete=False, uncertain=True, confirm_fallback=True)
        elif verification["verdict"] != "confirmed":
            invalid = verification["verdict"] == "invalid"
            state.update(proof_complete=False, uncertain=not invalid or bool(verification.get("unverified_spans")),
                         premise_flaw=verification["brief_rationale"],
                         active_subgoal="Recheck the disputed step or justify the missing link in the conclusion.")
            if invalid:
                state.update(valid_progress=False, error_type="arithmetic" if any(
                    c["sympy_status"] == "contradicted" for c in verification["arithmetic_checks"]) else "other")
            if verification.get("needs_clarification"):
                a6._clarify(state)
        elif not az.verified_stop(state):
            state.update(proof_complete=False, uncertain=True)
    elif (state["error_type"] == "arithmetic" and state["premise_flaw"]
          and not any(c["sympy_status"] == "contradicted" for c in state["arithmetic_checks"])):
        recheck = await requests.checked("claim_check", p6.recheck(view),
                                          verify=lambda o: a6._claim_check(view, o))
        if recheck:
            records, conflict = recheck
            state["arithmetic_checks"].extend(records)
            if conflict:
                state.update(valid_progress=False, proof_complete=False, premise_flaw=conflict,
                             active_subgoal="Recheck the claimed calculation against the preceding step.")
            elif any(c.get("unchecked_status") == "contradicted" for c in records):
                a6._clarify(state)
    guidance = a6.guidance(state, [dict(verification=verification, verdict=verification["verdict"])]
                           if verification else [])
    if spec.diagnostic == "generic":
        for key in ("active_subgoal", "core_milestone", "missing_prerequisite"):
            guidance.pop(key)
            state.pop(key)
        if guidance["needs_clarification"] or guidance.get("verified_inequalities") or trace.get("stop_verify"):
            guidance.update(student_need=guidance["brief_rationale"],
                            teaching_advice="Ask for a focused check or clarification without presuming an error.")
    trace["guidance"] = guidance
    return guidance


async def offer(view, spec, state, requests, slot, notes):
    """Fixed two-attempt release path. Only a changed reply can reverse a rejection."""
    attempts, review = [], None
    for i in range(2):
        messages = p.draft(view, spec, slot, state, review, notes)
        text = await requests.one("draft", messages, slot, i)
        if not text:
            verdict = dict(reason="Invalid model completion.", passed=False)
        elif spec.selector == "native":
            verdict = dict(reason="Raw Native reply. No release gate.", passed=True)
        elif review and text.strip() == review["previous_draft"].strip():
            verdict = dict(reason="Repeated rejected draft.", passed=False)
        else:
            gate = await requests.checked("gate", p.gate(view, spec, state, text), slot=f"{slot}:{i}")
            if gate is None:
                verdict = dict(reason="No valid gate judgment.", passed=False)
            else:
                verdict = dict(gate, passed=gate["pass"] and gate["syntactically_complete"])
        attempts.append(dict(text=text, gate=verdict))
        if verdict["passed"]:
            return dict(text=text, attempts=attempts)
        if text:
            review = dict(previous_draft=text, reason=verdict["reason"])
    return dict(text=None, attempts=attempts, fallback="no_releasable_reply")


def assess(obj, selector, texts, mapping):
    if selector == "boundary":
        return a6.verify_deltas(obj, texts, mapping)
    if selector == "b5":
        return az.verify_deltas(obj, texts, mapping)
    deltas = {}
    for key, slot in mapping.items():
        row = obj[key]
        if next(iter(row)) != "audit_note":
            raise ValueError("Expected audit note first")
        quote = row["verbatim_trigger"]
        ok = bool(quote and quote in texts[slot])
        if selector == "collapsed" and quote is None:
            ok = row["remaining_decision"] and not any(
                row[k] for k in p.COLLAPSED_FLAGS if k != "remaining_decision")
        deltas[slot] = dict(row, trigger_verified=ok)
    return deltas


def restraint_sufficient(view, state):
    return (not state["needs_clarification"] and not state.get("missing_prerequisite")
            and not state["asks_for_help"] and not state["premise_flaw"]
            and not state["persistent_error"] and state["prior_uptake"] not in ("ignored", "misused")
            and not state["uncertain"] and state["valid_progress"] and state["independent_next_step"]
            and any(r == "tutor" for r, _ in view.turns)
            and not any(mark in view.turns[-1][1] for mark in ("?", "？")))


def eligible(texts, deltas, selector, restraint):
    """Keep the joint router free to compare generic alternatives.

    Uniform never relaxes the problem-level boundary. Both boundary selectors
    first prefer candidates without disclosure. Only when that tier is empty
    can the surviving pool relax the local (Uniform) or merged flag.
    """
    if selector in ("vanilla", "b5"):
        return 1, texts
    safe = {slot: text for slot, text in texts.items()
            if (d := deltas.get(slot)) and d["syntactically_complete"]
            and not (d["math_error"] or d["cumulative_completion"] or d.get("discharges_core_milestone"))
            and (restraint or d["responsive_to_need"])}
    if not safe:
        return 4, {}
    if selector == "generic":
        return 1, safe
    key = "discharges_step" if selector == "collapsed" else "discharges_active_subgoal"
    strict = {slot: text for slot, text in safe.items() if not deltas[slot][key]}
    return (1, strict) if strict else (2, safe)


async def choose(view, spec, state, requests, texts, trace):
    selector = spec.selector
    if not texts:
        return "SAFE", "No releasable candidate."
    if selector in ("native", "first"):
        return next(iter(texts)), "First eligible reply."
    seed = seed_for("v7", view.observed())
    deltas = {}
    if selector != "vanilla":
        mapping = az.anonymize(texts, seed_for(seed, "joint"), "OPTION")
        candidates = {k: texts[s] for k, s in mapping.items()}
        out = await requests.checked("pass2", p.audit(view, selector, state, candidates),
                                     verify=lambda o: assess(o, selector, texts, mapping), options=mapping)
        trace["joint_mapping"], trace["pass2"] = mapping, out
        if not out:
            return "SAFE", "No valid joint assessment."
        deltas = out
    restraint = restraint_sufficient(view, state)
    tier, kept = eligible(texts, deltas, selector, restraint)
    mapping = az.anonymize(kept, seed_for(seed, "options"), "OPTION")
    trace.update(restraint_sufficient=restraint, tier=tier, eligible=list(kept), router_mapping=mapping)
    if not kept:
        return "SAFE", "No complete, responsive and safe audited reply."
    if len(kept) == 1 or (selector == "vanilla" and len(set(kept.values())) == 1):
        return next(iter(kept)), "One eligible reply."
    options = {k: (kept[s] if selector == "vanilla" else dict(text=kept[s], assessment=deltas[s]))
               for k, s in mapping.items()}
    result = await requests.checked("router", p.router(view, selector, state, options), options=mapping)
    trace["router"] = result
    if result is not None:
        return mapping[result["choice"]], result["reason"]
    trace["router_fallback"] = True
    if selector == "b5":
        # Historical progress-rule fallback, restricted to verified and released replies.
        target = ("HOLD" if state["valid_progress"] and state["evidence_verified"]
                  and not state["uncertain"] and not state["persistent_error"]
                  and state["prior_uptake"] not in ("ignored", "misused") else "D1")
        for slot in (target, "HOLD"):
            if slot in kept and (d := deltas[slot])["trigger_verified"] and not (
                    d["math_error"] or d["cumulative_completion"]):
                return slot, "B5 progress fallback after invalid selections."
        return "SAFE", "No safe progress fallback."
    return next(iter(mapping.values())), "First anonymous eligible choice after two invalid selections."


async def decide(policy, problem, history, call, *, track="A", turn=1):
    """Decide one tutoring turn. The caller advances the student on every non-STOP."""
    spec = p.SPECS[policy]
    view = OnlineStateView.from_dialogue(problem, history).decision()
    if track not in ("A", "B") or type(turn) is not int or turn < 1:
        raise ValueError("Invalid track or tutor turn")
    if track == "A" and (turn > 10 or sum(r == "tutor" for r, _ in view.turns) != turn - 1):
        raise ValueError("Turn disagrees with observed dialogue")
    trace = dict(policy=policy, track=track, turn=turn, requests=[], candidates={})
    requests = Requests(call, spec, trace["requests"])
    state = await diagnose(view, spec, requests, trace)

    def finish(selected, text, reason):
        action = "Native" if selected in p.NATIVE5 else selected
        if (action == "STOP") != (not text) or not clean_public(text):
            raise ValueError("Invalid public tutor decision")
        trace.update(selected_candidate=selected, action=action, reason=reason)
        return dict(stop=action == "STOP", text=text, action=action, trace=trace)

    if az.verified_stop(state):
        return finish("STOP", "", "Independent verification confirmed the student's complete solution.")

    notes = None
    if spec.guidance == "plan":
        notes = trace["plan"] = await requests.checked("plan", p.plan(view, state))
    elif spec.guidance == "revise":
        first = await requests.checked("draft", p.draft(view, spec, "Native", state), slot="initial")
        if first:
            critique = await requests.checked("critique", p.critique(view, first))
            if critique:
                notes = trace["revision"] = dict(draft=first, critique=critique)
    if spec.guidance in ("plan", "revise") and not notes:
        trace["fallback"] = "invalid_" + spec.guidance
        return finish("SAFE", SAFE_CHECK, "Planning or revision data unavailable.")

    offers = await asyncio.gather(*(offer(view, spec, state, requests, slot, notes) for slot in spec.slots))
    pool = trace["candidates"] = dict(zip(spec.slots, offers))
    texts = {slot: o["text"] for slot, o in pool.items() if o["text"]}
    choice, reason = await choose(view, spec, state, requests, texts, trace)
    if choice == "SAFE":
        trace["fallback"] = "safe_check"
        return finish(choice, CLARIFY if state["needs_clarification"] else SAFE_CHECK, reason)
    return finish(choice, texts[choice], reason)
