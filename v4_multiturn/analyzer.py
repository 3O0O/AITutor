"""Shared, stateless math analysis. Neither pass has a grading interface."""
from __future__ import annotations

import random
import re
from typing import Callable, Optional

from . import prompts
from .client import Client, QWEN, clean_public
from .state import OnlineStateView, nonempty
from .storage import parse_object, seed_for


STATE_FLAGS = ("valid_progress", "self_correction", "persistent_error", "independent_next_step",
               "proof_complete", "uncertain")
ERRORS = ("none", "arithmetic", "sign", "setup", "concept", "incomplete", "misread", "other")
UPTAKE = ("na", "applied", "ignored", "misused", "parroted")
DELTA_FLAGS = ("new_math_claim", "supplied_operation", "problem_binding", "novel_to_student",
               "remaining_decision", "cumulative_completion", "math_error")
FIT_FLAGS = ("targets_blocker", "preserves_representation", "repairs_prerequisite",
             "open_productive_step", "unsupported_detour")
ACTIONS = ("HOLD", "Native", "D1", "D2", "D3")
CONFIRM_SETTINGS = dict(thinking=False, temperature=0.0, top_p=1.0, max_tokens=1024)


def require_frozen(client: Client) -> None:
    """Pin the analyzer independently of the tutor, including deployment aliases."""
    if isinstance(client, Client):
        endpoint = client.endpoints.get("analyzer")
        if not endpoint or (endpoint.checkpoint or endpoint.model).rstrip("/").split("/")[-1] != QWEN:
            raise ValueError(f"Stage 0 requires the {QWEN} analyzer. Declare the checkpoint for an alias.")


def _norm(text: str) -> str:
    return " ".join(text.split())


def _flags(obj: dict, flags: tuple, extra: tuple) -> None:
    if (type(obj) is not dict or set(obj) != set(flags + extra)
            or any(type(obj[k]) is not bool for k in flags)):
        raise ValueError(f"Expected exact boolean fields {flags} and {extra}")


# Presence, never correctness. A conclusion can be symbolic or stated in words.
_NUMBER = re.compile(r"\d|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten)\b", re.I)
_CONCLUSION = re.compile(
    r"\\(?:boxed|fbox)\s*\{[^{}]+|(?:=|≈|≤|≥|\\(?:leq?|geq?))\s*[^\s?]+|"
    r"\b(?:answer is|result is|must be)\b[, :]+\S|"
    r"\b(?:proved|QED|no solutions?|impossible)\b", re.I)


def verify_state(view: OnlineStateView, obj: dict) -> dict:
    """Quotes cannot straddle turns or come from a tutor or a reference."""
    view.decision()
    _flags(obj, STATE_FLAGS, ("error_type", "prior_uptake", "evidence_spans", "brief_rationale"))
    spans = obj["evidence_spans"]
    if (obj["error_type"] not in ERRORS or obj["prior_uptake"] not in UPTAKE
            or not nonempty(obj["brief_rationale"]) or type(spans) is not list
            or not all(map(nonempty, spans))):
        raise ValueError("Invalid Pass 1 schema")
    evidence = _evidence(view, spans, normalize=True)
    verified = (bool(evidence["verified_spans"]) and not evidence["unverified_spans"]
                and (not obj["proof_complete"] or evidence["final_answer_present"])
                and (not obj["valid_progress"] or evidence["latest_evidence"]))
    return dict(obj, evidence_verified=verified, **evidence)


def _quote_pattern(text: str, *, math_fit: bool = False) -> re.Pattern:
    # A digit from inside another number is a substring but not its value.
    left = r"(?<![0-9.,+-])" if text[0].isdigit() else ""
    right = r"(?![0-9]|[.,][0-9])" if text[-1].isdigit() else ""
    if math_fit:
        if text[0].isdigit():
            left = r"(?<![0-9.,+−-])"
        # An inline quote cannot be the middle of display math.
        if text.startswith("$"):
            left = r"(?<![\\$])"
        if text.endswith("$"):
            right = r"(?!\$)"
    return re.compile(left + re.escape(text) + right)


# Only paired math delimiters are interchangeable. Keep currency, escaped
# dollars, the math itself and all whitespace literal.
_DOLLAR_MATH = re.compile(
    r"(?<![\\$])(?:\$\$(?P<display>[^$]+)(?<!\\)\$\$"
    r"|\$(?P<inline>(?!\s)[^$]+(?<!\s)|\s[^$]*\s)(?<!\\)\$)(?!\$)")


def _math_delimiters(text: str) -> str:
    def replace(m: re.Match) -> str:
        if m["display"] is not None:
            return r"\[" + m["display"] + r"\]"
        return r"\(" + m["inline"] + r"\)"

    return _DOLLAR_MATH.sub(replace, text)


def _math_quote_matches(quote: object, sources: list[str]) -> bool:
    if not nonempty(quote) or "..." in quote or "…" in quote:
        return False
    # An exact excerpt can start or end inside a formula.
    literal = _quote_pattern(quote, math_fit=True)
    if any(literal.search(source) for source in sources):
        return True
    pattern = _quote_pattern(_math_delimiters(quote), math_fit=True)
    return any(pattern.search(_math_delimiters(source)) for source in sources)


def _evidence(view: OnlineStateView, spans: list, *, normalize: bool) -> dict:
    students = [(_norm(t) if normalize else t) for r, t in view.decision().turns if r == "student"]
    good, bad = [], []
    latest = conclusion = False
    for span in spans:
        text = _norm(span) if normalize else span
        match = _quote_pattern(text)
        sources = [t for t in students if match.search(t)]
        if not sources:
            bad.append(span)
            continue
        good.append(span)
        latest |= students[-1] in sources
        if not text.rstrip().endswith("?") and (
                _CONCLUSION.search(text) or (_NUMBER.search(text) and
                any(t.rstrip(".!").endswith(text.rstrip(".!")) for t in sources))):
            conclusion = True
    return dict(verified_spans=good, unverified_spans=bad, latest_evidence=latest,
                numeric_evidence=any(_NUMBER.search(s) for s in good), final_answer_present=conclusion)


def verify_confirm(view: OnlineStateView, obj: dict) -> dict:
    """Validate independently of the initial assessment, including quote provenance."""
    if (type(obj) is not dict or set(obj) != {"brief_rationale", "verdict", "evidence_spans"}
            or not nonempty(obj["brief_rationale"])
            or obj["verdict"] not in ("valid", "invalid", "uncertain")
            or type(obj["evidence_spans"]) is not list or len(obj["evidence_spans"]) > 3):
        raise ValueError("Invalid proof verification schema")
    valid = obj["verdict"] == "valid"
    spans = obj["evidence_spans"]
    if not all(map(nonempty, spans)):
        raise ValueError("Expected exact student quotes")
    checked = _evidence(view, spans, normalize=False)
    if checked["unverified_spans"] or (valid and not checked["final_answer_present"]):
        raise ValueError("Unsupported proof verdict or partial numeric evidence")
    return obj


def verified_stop(state: dict) -> bool:
    return (state["proof_complete"] is True and state["evidence_verified"] is True
            and not state["uncertain"] and state["final_answer_present"])


def anonymize(items: dict, seed: int, prefix: str = "CAND") -> dict[str, str]:
    order = sorted(items)
    random.Random(seed).shuffle(order)
    return {(f"CAND_{chr(65+i)}" if prefix == "CAND" else f"OPTION_{i+1}"): a
            for i, a in enumerate(order)}


def pass2_prompt(view: OnlineStateView, texts: dict[str, str], seed: int) -> tuple[list, dict]:
    if set(texts) != set(ACTIONS) or not all(nonempty(t) and clean_public(t) for t in texts.values()):
        raise ValueError("Expected five realized public replies")
    mapping = anonymize(texts, seed)
    return prompts.assessment(prompts.PASS2, view, candidates={
        label: texts[a] for label, a in mapping.items()}), mapping


def verify_deltas(obj: dict, texts: dict[str, str], mapping: dict[str, str]) -> dict:
    if set(obj) != set(mapping) or set(mapping.values()) != set(texts) or len(mapping) != len(texts):
        raise ValueError("Candidate set mismatch")
    result = {}
    for label, action in mapping.items():
        item = obj[label]
        _flags(item, DELTA_FLAGS, ("verbatim_trigger",))
        quote = item["verbatim_trigger"]
        required = any(item[k] for k in DELTA_FLAGS if k != "remaining_decision") or not item["remaining_decision"]
        if quote is not None and type(quote) is not str:
            raise ValueError("Expected a quote or null")
        verified = (quote is None and not required) or (nonempty(quote) and quote in texts[action])
        result[action] = dict(item, trigger_verified=verified)
    return result


def read_reply(reply: dict) -> dict:
    if reply.get("error") or reply["truncated"] or reply["eoc_triggered"]:
        reason = reply.get("error") or ("truncated" if reply["truncated"] else "EOC")
        raise ValueError(f"Invalid structured completion: {reason}")
    return parse_object(reply["public_text"])


def _thinking_enabled(client: Client) -> bool:
    endpoint = getattr(client, "endpoints", {}).get("analyzer")
    return getattr(endpoint, "enable_thinking", False)


def checked_call(client: Client, messages: list[dict], task: str, seed: int,
                 check: Callable[[dict], dict], *, thinking: bool, temperature: float,
                 max_tokens: int, top_p: float = 1.) -> tuple[Optional[dict], dict]:
    """Validate one generation. Transport and configuration failures remain visible."""
    require_frozen(client)
    settings = dict(task=task, seed=seed, enable_thinking=thinking, temperature=temperature,
                    top_p=top_p, max_tokens=max_tokens)
    reply = client.call("analyzer", messages, json_mode=True, **settings)
    call = dict(reply, **settings)
    try:
        return check(read_reply(reply)), call
    except (ValueError, RecursionError) as exc:
        return None, dict(call, validation_error=str(exc))


class InvalidGenerations(ValueError):
    def __init__(self, task: str, calls: list[dict]):
        self.calls = calls
        super().__init__(f"{task} invalid {len(calls)} times: {calls[-1]['validation_error']}")


def structured(client: Client, messages: list[dict], task: str, seed: int,
               check: Callable[[dict], dict], *, thinking: Optional[bool] = None,
               budget: int = 2048,
               final_check: Optional[Callable[[dict], dict]] = None) -> tuple[dict, list[dict]]:
    """Count actual calls, including failures before JSON validation."""
    use_think = _thinking_enabled(client) if thinking is None else thinking
    calls = []
    temps = (0.6, 0.7, 0.85) if use_think else (0.0, 0.25, 0.5)
    for attempt, temp in enumerate(temps):
        validate = final_check if final_check is not None and attempt == len(temps)-1 else check
        obj, call = checked_call(
            client, messages, task, seed_for(seed, task, attempt), validate,
            thinking=use_think, temperature=temp,
            top_p=0.95 if (use_think or temp > 0) else 1.,
            max_tokens=budget + 1024 * min(attempt, 1))
        calls.append(call)
        if obj is not None:
            return obj, calls
    raise InvalidGenerations(task, calls)


def _unknown_state(reason: str) -> dict:
    unknown = dict.fromkeys(STATE_FLAGS, False)
    unknown.update(uncertain=True, error_type="other", prior_uptake="na", evidence_spans=[],
                   brief_rationale=reason)
    return unknown


def pass1(client: Client, view: OnlineStateView, seed: int) -> tuple[dict, list]:
    def check(obj: dict) -> dict:
        return verify_state(view, obj)

    try:
        state, calls = structured(client, prompts.assessment(prompts.PASS1, view), "pass1", seed, check)
    except InvalidGenerations as exc:
        fallback = verify_state(view, _unknown_state("Pass 1 JSON validation failed; treating state as uncertain."))
        return dict(fallback, pass1_fallback=str(exc)), exc.calls
    if calls[-1]["enable_thinking"] or not verified_stop(state):
        return state, calls

    # No earlier verdict or rationale in the second model's context. Exactly one
    # independent check, with a separate seed from ordinary Pass 1 attempts.
    confirmed, call = checked_call(
        client, prompts.assessment(prompts.PASS1_CONFIRM, view), "pass1_confirm",
        seed_for(seed, "pass1_confirm", 0), lambda obj: verify_confirm(view, obj),
        **CONFIRM_SETTINGS)
    calls.append(call)
    verdict = confirmed["verdict"] if confirmed else "uncertain"
    call["confirmation"] = {"valid": "confirmed", "invalid": "rejected",
                            "uncertain": "uncertain"}[verdict]
    call["verdict"] = verdict
    call["verification_reason"] = (confirmed["brief_rationale"] if confirmed else
                                   "Independent proof verification was inconclusive.")
    # Preserve the entire first assessment and its evidence. A failed check
    # cannot certify completion or overwrite progress/uptake with defaults.
    return dict(state, proof_complete=verdict == "valid", uncertain=verdict == "uncertain"), calls


def pass2(client: Client, view: OnlineStateView, texts: dict[str, str], seed: int) -> tuple[dict, dict]:
    messages, mapping = pass2_prompt(view, texts, seed_for(seed, "joint"))
    try:
        result, calls = structured(client, messages, "pass2", seed,
                                   lambda obj: verify_deltas(obj, texts, mapping))
        return result, dict(mapping=mapping, calls=calls)
    except InvalidGenerations as exc:
        neutral = {
            a: dict(new_math_claim=False, supplied_operation=False, problem_binding=False,
                    novel_to_student=False, remaining_decision=True, cumulative_completion=False,
                    math_error=False, verbatim_trigger=None, trigger_verified=False)
            for a in texts
        }
        return neutral, dict(mapping=mapping, calls=exc.calls, pass2_fallback=str(exc))


def math_fit_prompt(view: OnlineStateView, texts: dict[str, str], seed: int) -> tuple[list, dict]:
    """Shuffle distinct texts independently of input order and action names."""
    if (not texts or not set(texts) <= set(ACTIONS)
            or not all(nonempty(t) and clean_public(t) for t in texts.values())):
        raise ValueError("Expected public candidate replies")
    groups = {}
    for action in sorted(texts):
        groups.setdefault(texts[action], []).append(action)
    candidates = anonymize(groups, seed_for(seed, "fit_order"))
    mapping = {label: groups[text] for label, text in candidates.items()}
    return prompts.assessment(prompts.MATH_FIT, view, candidates=candidates), mapping


def math_fit(client: Client, view: OnlineStateView, texts: dict[str, str], seed: int) -> tuple[dict, dict]:
    messages, mapping = math_fit_prompt(view, texts, seed)
    students = [text for role, text in view.turns if role == "student"]
    fields = set(FIT_FLAGS)
    allowed = fields | {"student_quote", "tutor_quote"}

    # Labels and texts are fixed across retries. Keep the latest grounded
    # assessment for each candidate even if a later generation is truncated.
    result = {a: dict.fromkeys(FIT_FLAGS, "unknown") | dict(
        student_quote=None, tutor_quote=None, student_quote_verified=False,
        tutor_quote_verified=False, evidence_verified=False) for a in texts}

    def verify(obj: dict, *, final: bool = False) -> dict:
        error = "Math-fit candidate set mismatch" if set(obj) != set(mapping) else None
        ungrounded = False
        for label, actions in mapping.items():
            if label not in obj:
                continue
            item = obj[label]
            if (type(item) is not dict or not fields <= item.keys() <= allowed
                    or any(item[k] not in ("yes", "no", "unknown") for k in FIT_FLAGS)):
                error = "Invalid math-fit fields"
                continue
            sq, tq = item.get("student_quote"), item.get("tutor_quote")
            student_ok = _math_quote_matches(sq, students)
            tutor_ok = _math_quote_matches(tq, [texts[actions[0]]])
            grounded = student_ok and tutor_ok
            ungrounded |= not grounded
            flags = {k: item[k] if grounded else "unknown" for k in FIT_FLAGS}
            for action in actions:
                if not grounded and result[action]["evidence_verified"]:
                    continue
                result[action] = dict(flags, student_quote=sq if nonempty(sq) else None,
                                      tutor_quote=tq if nonempty(tq) else None,
                                      student_quote_verified=student_ok, tutor_quote_verified=tutor_ok,
                                      evidence_verified=grounded)
        if error:
            raise ValueError(error)
        if ungrounded and not final:
            raise ValueError("Ungrounded math_fit quote")
        return result

    log = dict(mapping=mapping)
    try:
        _, log["calls"] = structured(client, messages, "math_fit", seed, verify,
                                      thinking=False, budget=768,
                                      final_check=lambda obj: verify(obj, final=True))
    except InvalidGenerations as exc:
        log.update(calls=exc.calls, math_fit_fallback=str(exc))
    return result, log
