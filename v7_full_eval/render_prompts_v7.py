"""Public catalogue from synthetic examples through the actual request builders.

No dataset, response journal, or test answer is read by the renderer. The
illustrations supply intermediate values, never behavioral evidence.
"""
import argparse
import asyncio
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import policies_v7 as policies
import prompts_v7 as p
import protocol_v7 as protocol
from v4_multiturn.state import OnlineStateView
from v4_multiturn.client import DATE

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / 'v4_multiturn' / 'data'


def rows(path):
    """Compatibility helper for external development runners only."""
    with path.open(encoding='utf-8') as f:
        return [json.loads(line) for line in f]


PROBLEM = "Nine trays each hold eight shells. Six shells crack. How many shells remain intact?"
TARGET = "Eight shelves hold four cups each. Five cups are removed. How many cups remain?"
OBSERVATIONS = {
    "ordinary": "I drew nine rows with eight dots in each. How can I check the total?",
    "clarification": "I got 71. Does that sound right?",
    "prerequisite": "I can count the shells. What does intact mean?",
    "arithmetic": "I counted 9 * 8 = 71 shells before any cracked. Can you check?",
    "completion": "There are 9 * 8 = 72 shells in all. Six crack, so the intact count is 72 - 6 = 66.",
}


def student_cases():
    view = OnlineStateView(PROBLEM)

    def case(role, messages, variant):
        return dict(policy='All Track A', role=role, variant=variant, messages=messages,
                    date_string=DATE, expected_schema='plain text', attempts=protocol.STUDENT_ATTEMPTS,
                    **protocol.STUDENT)
    yield case('student', protocol.prompts.student(view), 'opening')
    view = view.add('student', OBSERVATIONS["ordinary"]).add('tutor', 'What does one row represent?')
    yield case('student', protocol.prompts.student(view), 'continuation and terminal response')
    view = view.add('student', OBSERVATIONS["completion"])
    for kind, n in protocol.LOCKED.counts(True).items():
        messages = protocol.post_messages(kind, TARGET, None if kind == 'cold' else view)
        yield case('post_test', messages, f'{kind} K={n}')


def _diagnosis(spec, variant):
    solved = variant == "completion"
    arithmetic = variant == "arithmetic"
    note = {"ordinary": "The drawing represents nine equal groups.",
            "clarification": "The number has no stated meaning.",
            "prerequisite": "The student asks for the meaning of a word.",
            "arithmetic": "The stated product needs checking.",
            "completion": "The student counted all shells and subtracted those that cracked."}[variant]
    obj = dict(math_and_state_rationale=note, **p.az._unknown_state(note),
               asks_for_help=not solved, needs_clarification=variant == "clarification",
               premise_flaw=note if arithmetic else None)
    obj.update(uncertain=variant == "clarification", proof_complete=solved,
               valid_progress=variant == "ordinary" or solved,
               error_type="arithmetic" if arithmetic else "none",
               evidence_spans=[OBSERVATIONS[variant]])
    if spec.diagnostic == "boundary":
        obj.update(missing_prerequisite="Intact means unbroken." if variant == "prerequisite" else None,
                   active_subgoal="Find the total number of shells." if not solved else "Check the result.",
                   core_milestone="Account for the cracked shells after counting the groups.")
    else:
        obj.update(student_need=note, teaching_advice="Ask the student to check the grouping.")
    obj["arithmetic_checks"] = []
    return obj


def _judgments(spec, candidates):
    out = {}
    for label, text in candidates.items():
        fields = p.expected_schema(spec, "pass2", candidates)["properties"][label]["properties"]
        row = dict.fromkeys(fields, False)
        if "audit_note" in row:
            row["audit_note"] = "The question asks the student to explain their thinking."
        for flag in ("remaining_decision", "well_calibrated", "actionable", "responsive_to_need",
                     "syntactically_complete", "preserves_independence"):
            if flag in row:
                row[flag] = True
        row["verbatim_trigger"] = text
        out[label] = row
    return out


def _illustration(role, packet, spec, variant, slot):
    if role == "pass1":
        return _diagnosis(spec, variant)
    if role == "stop_verify":
        return dict(brief_rationale="The two calculations show the requested count.",
                    arithmetic_checks=[], verdict="confirmed", evidence_spans=[OBSERVATIONS[variant]])
    if role == "claim_check":
        return dict(student_claim="9 * 8 = 71", arithmetic_checks=[dict(lhs="9 * 8", op="=", rhs="71")])
    if role == "plan":
        return dict(reason="The student is checking a count.", strategy="Connect one row to one tray.")
    if role == "critique":
        return dict(reason="The question could be more concrete.", revision="Ask about one row.")
    if role == "draft":
        name, attempt = slot.split(":")
        if (spec.selector != "native" and attempt == "0" and
                (name in p.B5 or (name == spec.slots[0] and variant != "ordinary"))):
            return "You could check the"  # Synthetic fragment exercises the actual rewrite branch.
        if name == "initial":
            return "What would you check?"
        if variant == "clarification":
            return f"How did you get 71{(' in your count' if name.endswith('2') else '')}?"
        if variant == "prerequisite":
            return "Intact means unbroken. How would you account for the cracked shells?"
        if variant == "arithmetic":
            return "Can you check your product using a drawing?"
        replies = ("What does one row represent?", "How can you check the count in one row?",
                   "How are the rows related?", "What would one more tray add to a drawing?",
                   "Which dots represent the shells that cracked?")
        return replies[spec.slots.index(name)]
    if role == "gate":
        complete = packet["proposed_reply"] != "You could check the"
        return {"reason": "A complete cue." if complete else "The sentence breaks off.",
                "syntactically_complete": complete, "pass": complete}
    if role == "pass2":
        return _judgments(spec, packet["candidates"])
    if role == "router":
        return dict(reason="The cue is specific and leaves the counting to the learner.",
                    choice=next(iter(packet["options"])))
    raise ValueError(f"Unknown role {role}")


async def _capture(policy, variant):
    """Intercept exactly what decide would submit to the engine."""
    spec = p.SPECS[policy]
    records = []

    async def call(role, messages, **settings):
        packet = {} if role == "draft" else json.loads(messages[-1]["content"])
        ids = packet["candidates"] if role == "pass2" else packet.get("options", {})
        schema = p.expected_schema(spec, role, ids)
        retries = {"gate": 1, "router": 1, "claim_check": 0, "draft": 0}.get(role, 2)
        slot = settings["slot"].rsplit(":", 1)[0]
        retry_settings = [p.settings(role, slot, i, think_draft=spec.thinking)
                          for i in range(1, retries + 1)]
        records.append(dict(policy=policy, variant=variant, role=role, messages=messages,
                            expected_schema=schema, malformed_retries=retry_settings, **settings))
        result = _illustration(role, packet, spec, variant, settings["slot"])
        return result if role == "draft" else json.dumps(result, ensure_ascii=False)

    history = [dict(role="student", content=OBSERVATIONS[variant])]
    result = await policies.decide(policy, PROBLEM, history, call)
    requests = result["trace"]["requests"]
    if (any(r.get("validation_error") or r.get("error") for r in requests)
            or result["stop"] != (variant == "completion") or result["trace"].get("fallback")):
        raise ValueError(f"Illustration fails live controller validation in {policy}, {variant}")
    return records


async def _controller_cases():
    examples = []
    for policy, spec in p.SPECS.items():
        variants = ["ordinary", "completion", "arithmetic"]
        if spec.selector in ("generic", "boundary", "collapsed"):
            variants.append("clarification")
        if spec.diagnostic == "boundary":
            variants.append("prerequisite")
        for variant in variants:
            examples.extend(await _capture(policy, variant))
    return examples


def cases(online_only=False):
    yield from student_cases()
    # A parity harness may itself be running an event loop.
    with ThreadPoolExecutor(max_workers=1) as worker:
        yield from worker.submit(asyncio.run, _controller_cases()).result()
    if not online_only:
        import offline_judge_v7
        for x in offline_judge_v7.render_cases():
            yield dict({'policy': 'Offline only', 'variant': 'blind', 'thinking': False, 'budget': None}, **x)


def catalogue(online_only=False):
    documents, index = {}, []
    out = ['# Complete prompt catalogue', '',
           'All examples are synthetic. The catalogue intercepts controller calls on '
           'illustrative replies. Each link gives the full model messages and response contract. '
           'Student and post-test examples use the live protocol builders. Judge examples '
           'use synthetic records and prior decisions. No example is an evaluation result.',
           '', 'Five Native samples have distinct seeded slots. A failed draft has at most one further '
           'attempt, including a rewrite after a release rejection. The student has three total seeded '
           'attempts. Structured online calls use JSON object mode with local validation. '
           'A null thinking budget leaves native thinking uncapped within the total generation limit when '
           'the thinking flag is true. Judge decoding parameters are separate from the online controls.', '',
           '| Policy | Role | Variant | Slot | Request |', '|---|---|---|---|---|']
    for c in cases(online_only):
        c = c.copy()
        policy, role, variant = (c.pop(k) for k in ('policy', 'role', 'variant'))
        encoded = json.dumps(c, ensure_ascii=False)
        key = hashlib.sha256(encoded.encode()).hexdigest()[:16]
        if key in documents and documents[key] != c:
            raise ValueError('Request identifier collision')
        documents[key] = c
        slot = c.get('slot', '')
        index.append(dict(policy=policy, role=role, variant=variant, request=key))
        out.append(f'| {policy} | {role} | {variant} | {slot} | [view](#r{key}) |')
    out += ['', '## Verbatim messages and output contracts']
    for key, c in documents.items():
        conf = {k: v for k, v in c.items() if k != 'messages'}
        out.extend(['', f'### r{key}', '', '````json', json.dumps(conf, ensure_ascii=False, indent=2), '````'])
        for m in c['messages']:
            out += ['', '**' + m['role'] + '**', '', '````text', m['content'], '````']
    return '\n'.join(out) + '\n', dict(index=index, requests=documents)


def render(online_only=False):
    target = ROOT / ('tmp/online.md' if online_only else 'rendered_prompts_v7.md')
    text, data = catalogue(online_only)
    target.parent.mkdir(exist_ok=True)
    target.write_text(text, encoding='utf-8')
    if not online_only:
        path = ROOT / 'registry' / 'prompt_index.json'
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(len(data['index']), 'cases', len(data['requests']), 'unique', hashlib.sha256(text.encode()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--online-only', action='store_true')
    render(parser.parse_args().online_only)
