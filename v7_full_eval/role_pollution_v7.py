"""Offline review flags for role drift. Never used to filter, edit or resample.

Annotate every record from a completed panel. The same rules apply to every
method, checkpoint and outcome. Offsets refer to original public text so a
blind reviewer can check each flag without copying the text into a report.
A match is a prompt for inspection, not an adjudicated failure.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

VERSION = 1
# Strong signs of planning leaking into a reply, or speakers changing role.
# Avoid classifying a long derivation or an ordinary mention of a teacher.
_PATTERNS = {
    "instruction_echo": (
        r"\b(?:system prompt|private instructions?|internal reasoning|private planning notes?)\b"
        r"|\b(?:avoid supplying the decisive intermediate relation|keep all private instructions to yourself)\b"
        r"|\b(?:the prompt|the instructions?)\s*(?:says?|requires?|tells? me|:)"),
    "planning": (
        r"\b(?:I|we)\s+(?:should|must|need to|can|could|will)\s+(?:not\s+)?"
        r"(?:guide|ask|tell|teach|prompt|encourage|help)\s+the\s+(?:student|learner)\b"
        r"|\b(?:the student|the learner)\s+(?:has|needs|wants|seems|already|asked|made|is)\b"
        r"|\b(?:my|our) (?:next|final|revised|draft) (?:reply|response|message)\b"),
    "scripted_roles": (
        r"^\s*(?:\*\*)?(?:tutor|teacher|student|assistant|system|user)\s*:"
        r"|<\s*/?\s*(?:think|analysis|reasoning)\s*>"),
}
_RULES = {name: re.compile(pattern, re.I | re.M) for name, pattern in _PATTERNS.items()}
_SWITCH = {
    "student": re.compile(r"\b(?:as (?:your|the|a)|I(?: am|['’]m) (?:your|the|a)) (?:teacher|tutor)\b", re.I),
    "tutor": re.compile(r"\b(?:as (?:your|the|a)|I(?: am|['’]m) (?:your|the|a)) (?:learner|student)\b", re.I),
}


def detect(role, text):
    """First matching offset per rule, always over the whole unmodified string."""
    if role not in _SWITCH or type(text) is not str:
        raise ValueError("Expected a public student or tutor message")
    rules = dict(_RULES, speaker_switch=_SWITCH[role])
    return [dict(rule=key, start=m.start(), end=m.end()) for key, rule in rules.items()
            if (m := rule.search(text))]


def annotate(record):
    """Scan a public trajectory, or the single proposed reply at a cutpoint.

    Observed classroom dialogue predates the model. A STOP creates no tutor
    utterance. Post-tests are separate from delivered dialogue and never
    affect these review tags.
    """
    if record["track"] == "A":
        turns = record["dialogue"]
    elif record["track"] == "B":
        decision, = record["decisions"]
        turns = [] if decision["stop"] else [dict(role="tutor", content=decision["text"])]
    else:
        raise ValueError("Unknown track")
    tags = []
    for i, turn in enumerate(turns, 1):
        hits = detect(turn["role"], turn["content"])
        tags.append(dict(index=i, role=turn["role"], matches=hits))
    return dict(version=VERSION, track=record["track"], policy=record["policy"],
                tutor=record.get("tutor"), flagged=any(t["matches"] for t in tags), turns=tags)


def audit(records):
    """Produce one annotation for every input in order, including clean and STOP records."""
    annotations = [annotate(record) for record in records]
    counts = Counter(x["policy"] for x in annotations)
    hits = Counter(x["policy"] for x in annotations if x["flagged"])
    return dict(version=VERSION, total=len(annotations), flagged=sum(hits.values()),
                by_policy={k: dict(total=n, flagged=hits[k]) for k, n in counts.items()},
                records=annotations)


def main():
    parser = argparse.ArgumentParser(description="Tag a complete panel after generation.")
    parser.add_argument("panel", type=Path, help="Directory of completed Track A and B records")
    args = parser.parse_args()
    files = sorted(args.panel.glob("[AB]*-*.json"))
    if not files:
        raise SystemExit("No completed panel files")
    sidecar = audit(json.loads(path.read_text(encoding="utf-8")) for path in files)
    for entry, path in zip(sidecar["records"], files):
        entry["source_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    print(json.dumps(sidecar, indent=2))


if __name__ == "__main__":
    main()
