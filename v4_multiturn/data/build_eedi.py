"""Pinned QATD-2k CSV import. Only the two registry manifests are written here.

The registry is exhaustive, not a claim that every question is self-contained.
The hand-reviewed pilot is constructed from question parts and chat messages.
Predicted talk moves and answer-option rows are never used for selection.
"""

import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from itertools import groupby, takewhile
from pathlib import Path
from urllib.request import urlopen

REPO = "Eedi/Question-Anchored-Tutoring-Dialogues-2k"
REVISION = "6d4eb56961aa098a901a1043aa98013dba7cf1ed"
RAW = Path(__file__).resolve().parent / "track_b_raw" / "eedi"
SHA = {
    "README.md": "de6dfd868154c8416b31ecf0b059ab5f3fb2089f1cf94ffea020be642693de96",
    "dialogue-subjects.csv": "610c33ec00df180932e052d7855185660188e8f6ab8bde8719d0c55d675d670c",
    "dq-question-metadata.csv": "54c342c1a9b0b7077672447a88031d63fcb65ee970836f57f5fbd08de825065d",
    "anchored-dialogues/test.csv": "fcd2dd06ad87b1466a14e43f21c50edb5802cad8588cf60b75eb76b60c43d5a2",
    "anchored-dialogues/train.csv": "d77b9fdcb0a7229306d16cc5be84f8503aef11996b5f4cd99c8b8d2d9d2e2a0f",
}

# InterventionId -> (last student MessageSequence inclusive, state, prefix evidence).
# Completion here means the student claims completion, never verified correctness.
# Lock by source coordinates. The SHA checks below prevent drift at those coordinates.
CUTS = {
    "1683": (9, "needs-explanation", "Asks about the superscript 2 in the power."),
    "2162": (14, "repeated-error", "Offers 6x and then 9x after a hint about multiplying."),
    "2266": (12, "progressing", "Splits 105 into 3 and 35 and identifies the prime."),
    "2669": (3, "confused", "Unsure how to handle the squared unit in the conversion."),
    "3043": (5, "needs-explanation", "Asks what finding the mean means."),
    "3140": (14, "progressing", "Corrects the squared fraction and proposes a common denominator."),
    "3746": (11, "progressing", "Proposes the correct multiplier to get a denominator of 100."),
    "3944": (14, "repeated-error", "Misapplies signs in multiplication, then in subtraction."),
    "4290": (7, "completed", "Reports having the answer after initially requesting help."),
    "4496": (10, "needs-explanation", "Asks for the meaning of perpendicular."),
    "7022": (13, "confused", "Still confused even after correcting the difference."),
    "8787": (4, "completed", "Reports being done after watching a video."),
    "9923": (20, "completed", "Says they know the answer after revising the next operation."),
    "10483": (4, "progressing", "Derives the second blue probability without replacement."),
    "10907": (23, "repeated-error", "Proposes 4.8 for 48/60, then 1.08 hours after finding the correct fractional part."),
    "12333": (7, "confused", "Struggling with fraction division and unfamiliar with the reciprocal."),
}


def download():
    """Fetch missing assets only. Never overwrite a changed local snapshot."""
    for name, expected in SHA.items():
        path = RAW / name
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Changed QATD source: {name}")
            continue
        with urlopen(f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{name}",
                     timeout=90) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Unexpected QATD download: {name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _csv(name):
    with (RAW / name).open("r", encoding="utf-8", newline="") as handle:
        yield from csv.DictReader(handle)


def _read():
    for name, expected in SHA.items():
        if hashlib.sha256((RAW / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Changed QATD source: {name}")
    dialogues = defaultdict(list)
    index = {}
    for split in ("train", "test"):
        for row in _csv(f"anchored-dialogues/{split}.csv"):
            d = row["InterventionId"]
            entry = {"problem_id": row["QuestionId_DQ"], "dialogue_id": d, "official_split": split}
            if index.setdefault(d, entry) != entry:
                raise ValueError(f"Ambiguous QATD dialogue {d}")
            if int(row["MessageSequence"]) != len(dialogues[d]) + 1:
                raise ValueError(f"Non-contiguous QATD dialogue {d}")
            role = {"0": "student", "1": "tutor"}[row["IsTutor"]]
            dialogues[d].append((role, row["MessageString"]))
    # Different interventions may have different name substitutions for the
    # same problem. Join by intervention and verify the problem key as well.
    parts = defaultdict(list)
    for row in _csv("dq-question-metadata.csv"):
        if row["Label"] in {"Question Text", "Question Image"}:
            d = row["InterventionId"]
            if row["QuestionId_DQ"] != index[d]["problem_id"]:
                raise ValueError(f"Inconsistent QATD problem key for {d}")
            parts[d].append((int(row["Sequence"]), row["Text"].strip()))
    stems = {d: "\n".join(t for _, t in sorted(parts[d])) for d in index}
    if not all(stems.values()):
        raise ValueError("Missing QATD question text")
    return index, dialogues, stems


def _template(text):
    compact = "".join(unicodedata.normalize("NFKC", text).casefold().split())
    compact = re.sub(r"\\[()\[\]]", "", compact)
    return re.sub(r"\d+(?:[.,]\d+)*", "#", compact)


def _partition(index, dialogues, stems):
    official = {}
    facts = {}
    for split in ("train", "test"):
        ids = {d for d, item in index.items() if item["official_split"] == split}
        official[split] = {index[d]["problem_id"] for d in ids}
        facts[split] = {"dialogues": len(ids), "problems": len(official[split]),
                        "messages": sum(len(dialogues[d]) for d in ids)}

    # Withhold every test question. Propagate through the bipartite
    # problem-ID/template graph until no cross-pool template remains.
    templates = {d: _template(text) for d, text in stems.items()}
    blocked = official["test"].copy()
    while True:
        held = {templates[d] for d, item in index.items() if item["problem_id"] in blocked}
        new = {item["problem_id"] for d, item in index.items() if templates[d] in held}
        if new == blocked:
            break
        blocked = new
    reserved = {d for d, item in index.items() if item["problem_id"] in blocked}
    stage0 = set(index) - reserved
    overlaps = {
        "problem_ids": len({index[d]["problem_id"] for d in stage0} & blocked),
        "dialogue_ids": len(stage0 & reserved),
        "dialogue_content": len({tuple(dialogues[d]) for d in stage0} &
                                {tuple(dialogues[d]) for d in reserved}),
        "numeric_templates": len({templates[d] for d in stage0} & held),
    }
    if any(overlaps.values()) or not CUTS.keys() <= stage0:
        raise ValueError("QATD pilot or registry overlaps holdout")
    audit = {
        "repo": REPO, "revision": REVISION, "raw_sha256": SHA,
        "official": facts,
        "official_shared_problems": len(official["train"] & official["test"]),
        "distinct_problems": len(official["train"] | official["test"]),
        "split_rule": "Reserve all official test problems including every train intervention "
                      "with the same ID. Close over all NFKC casefolded question stems with "
                      "whitespace and LaTeX math delimiters removed and numbers (including decimal "
                      "and grouping separators) masked as single tokens, then over IDs, recursively.",
        "extra_problems_reserved_by_template": len(blocked - official["test"]),
        "stage0_pool": {"dialogues": len(stage0), "problems": len(official["train"] - blocked)},
        "stage4b_reserved": {"dialogues": len(reserved), "problems": len(blocked)},
        "stage0_vs_stage4b_overlap": overlaps,
        "blank_messages_in_raw": sum(not s.strip() for seq in dialogues.values() for _, s in seq),
        "pilot_state_counts": dict(Counter(state for _, state, _ in CUTS.values())),
        "notes": [
            "Pools index all interventions. Check for missing image or answer-choice context "
            "and blank messages before choosing additional cutpoints.",
            "Pilot uses only ordered Question Text and Question Image descriptions. "
            "Answer choices are discarded. No correct-option key is provided.",
            "Adjacent messages by the same speaker are joined verbatim with newline separators.",
            "Pilot states are curated from the prefix. Completed means self-reported completion, "
            "not verified mastery. Upstream prediction columns are ignored.",
            "The raw dataset card specifies non-commercial research. Its YAML and prose "
            "differ about share-alike terms.",
        ],
    }
    return stage0, reserved, audit


def _pilot(index, dialogues, stems):
    rows, private = [], {}
    for d, (end, state, evidence) in CUTS.items():
        messages = dialogues[d]
        if (index[d]["official_split"] != "train" or messages[end - 1][0] != "student"
                or messages[end][0] != "tutor" or any(not s.strip() for _, s in messages[:end])):
            raise ValueError(f"Invalid QATD decision boundary {d}")
        prefix = [
            {"role": role, "content": "\n".join(s for _, s in group)}
            for role, group in groupby(messages[:end], key=lambda m: m[0])
        ]
        context = {"problem_text": stems[d], "dialogue_prefix": prefix}
        cid = f"eedi:{d}:{end}"
        rows.append({"cutpoint_id": cid, "source_dataset": "eedi",
                     "problem_id": index[d]["problem_id"], **context, "online_context": context})
        reply = "\n".join(s for _, s in takewhile(lambda m: m[0] == "tutor", messages[end:]))
        if not reply.strip() or reply in "\n".join(t["content"] for t in prefix):
            raise ValueError(f"Missing or repeated reference reply for QATD {d}")
        private[cid] = {
            "source_dataset": "eedi", **index[d], "last_message_sequence": end,
            "state": state, "state_basis": evidence, "reference_tutor_reply": reply,
        }
    if len({r["problem_id"] for r in rows}) != 16:
        raise ValueError("Expected 16 different QATD pilot problems")
    return rows, private


def build(out):
    index, dialogues, stems = _read()
    stage0, reserved, audit = _partition(index, dialogues, stems)
    rows, private = _pilot(index, dialogues, stems)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, ids in (("stage0_pool", stage0), ("stage4b_reserved", reserved)):
        with (out / f"eedi_{name}.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
            for d in sorted(ids, key=int):
                handle.write(json.dumps(index[d], sort_keys=True, ensure_ascii=False) + "\n")
    return rows, private, audit


def verify(rows, private):
    """Replay every pilot message up to the inclusive CSV sequence boundary."""
    index, dialogues, stems = _read()
    expected, metadata = _pilot(index, dialogues, stems)
    observed = [item for item in rows if item["source_dataset"] == "eedi"]
    assert len(observed) == len(expected) == 16
    assert {item["cutpoint_id"]: item for item in observed} == {
        item["cutpoint_id"]: item for item in expected
    }
    for item in observed:
        cid = item["cutpoint_id"]
        meta = private[cid]
        assert meta == metadata[cid]
        messages = dialogues[meta["dialogue_id"]]
        end = meta["last_message_sequence"]
        cursor = 0
        for turn in item["online_context"]["dialogue_prefix"]:
            first = cursor
            while cursor < len(messages) and messages[cursor][0] == turn["role"]:
                cursor += 1
            assert first < cursor <= end
            assert turn["content"] == "\n".join(s for _, s in messages[first:cursor])
        assert cursor == end and messages[end][0] == "tutor"
    return True
