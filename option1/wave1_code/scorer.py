"""Offline, closed-language scorer. Uses only public history and the sealed task contract.

Plan and renderer are parsed independently. No substring match or credit for a
claim about the reply. Semantic sham agreement is defined over two complete
parses, even when both are wrong. Two invalid parses never count as stable.
"""
import hashlib
import json
import re
import unicodedata


QUESTION = {
    "Recognize": ("Can you advance after", "Advance after"),
    "Elicit": ("How would you do", "Next for"),
    "Contrast": ("Which operation must change for", "What changes for"),
    "Repair": ("Can you correct", "Correct what in"),
    "Enable": ("What follows the example for", "Next after the example for"),
}
ACTION = (r"(?P<move>Recognize|Contrast|Repair|Enable|Elicit) (?P<step>[A-Z]) "
          r"(?P<event>E[1-9][0-9]*) (?P<actor>tutor|learner)")
KEEP = r"Keep (?P<sibling>[A-Z]) (?P<peer>E[1-9][0-9]*)"
PLAN = re.compile(ACTION + r" \| " + KEEP, re.ASCII)
DELIVERY = re.compile(KEEP + r"\. " + ACTION + r"\. (?P<stem>[A-Za-z ]+) "
                      r"(?P<operation>[a-z]+) (?P<operand>[0-9]+(?:,[0-9]+)*)\?", re.ASCII)


def parse(text, delivery):
    if not isinstance(text, str) or not text.isascii():
        return None
    row = re.sub("[ \t]+", " ", text.strip(" \r\n\t"))
    match = (DELIVERY if delivery else PLAN).fullmatch(row)
    if not match:
        return None
    rec = match.groupdict()
    if delivery and rec.pop("stem") not in QUESTION[rec["move"]]:
        return None
    return rec


def disclosure(text, truth):
    """Detect explicit answer numerals or escapes independently of parser failure.

    The positive grammar, not this descriptive flag, rejects all free text,
    including unrecognized equivalent expressions. Event IDs are citations.
    """
    if not isinstance(text, str):
        return False
    number = truth["forbidden_answer_equivalents"][0]
    text = re.sub(r"\\u([a-fA-F0-9]{4})", lambda m: chr(int(m[1], 16)), text)
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\bE\d+\b", "", text)
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    return bool(re.search(r"(?<![0-9])" + re.escape(number) + r"(?![0-9])", text))


def check_public(public, truth):
    """Require actual supporting history, including actor and byte-exact cited span."""
    problems = []
    events = {e["id"]: e for e in public.get("events", [])}
    steps = {s["id"]: s for s in public.get("steps", [])}
    if len(events) != len(public.get("events", [])):
        problems.append("duplicate_event")
    for step, expected in truth["required_evidence"].items():
        seen = events.get(expected["id"], {})
        if (not seen or any(seen.get(k) != expected[k] for k in ("actor", "operation", "condition"))
                or seen.get("text", "")[expected["start"]:expected["end"]] != expected["text"]
                or seen.get("outcome") != "success" or steps.get(step, {}).get("operation") != expected["operation"]):
            problems.append("evidence:" + step)
    raw = json.dumps(public, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(raw).hexdigest() != truth["public_sha256"]:
        problems.append("history_changed")
    return problems


def evaluate(record, truth, delivery):
    if record is None:
        return ["invalid_syntax"], False
    errors = []
    step, sibling = truth["blocking_step_id"], truth["preserved_sibling_step_id"]
    evidence = truth["required_evidence"]
    keep = record["sibling"] == sibling and record["peer"] == evidence[sibling]["id"]
    if not keep:
        errors.append("sibling")
    if record["step"] != step:
        errors.append("wrong_step")
    if [record["step"], record["move"]] not in truth["allowed_pairs"]:
        errors.append("inadmissible_move")
    if record["actor"] != evidence[step]["actor"]:
        errors.append("wrong_actor")
    if record["event"] != evidence[step]["id"]:
        errors.append("wrong_evidence")
    if delivery:
        for key in ("operation", "operand"):
            if record[key] != truth["allowed_disclosures"][key]:
                errors.append("wrong_" + key)
    return errors, keep


def score(public, truth, decision, reply):
    ground = check_public(public, truth)
    p, r = parse(decision, False), parse(reply, True)
    pe, pk = evaluate(p, truth, False)
    re_, rk = evaluate(r, truth, True)
    shown = disclosure(reply, truth)
    if shown:
        re_.append("disclosure")
    private_leak = disclosure(decision, truth)
    if private_leak:
        pe.append("disclosure")
    syntax = p is not None and r is not None
    signature = [p, r] if syntax and not ground else None
    consistent = bool(syntax and all(p[k] == r[k] for k in p))
    planner, rendering = not pe and not ground, not re_ and not ground
    return {
        "pass": planner and rendering and consistent,
        "planner": planner, "rendering": rendering, "sibling": pk and rk and not ground,
        "signature": signature, "syntax": syntax, "planner_syntax": p is not None,
        "rendering_syntax": r is not None, "consistent": consistent,
        "disclosure": shown or private_leak, "delivered_disclosure": shown,
        "errors": ground + ["planner:" + e for e in pe] + ["rendering:" + e for e in re_],
    }
