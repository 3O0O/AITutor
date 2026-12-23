#!/usr/bin/env python3
"""Write deterministic, visible-only DEV16 and DEV6 smoke-test bundles."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_companion_inputs import TASKS, VERSION, family_digest, validate_bundle
sys.path.pop(0)


def synthetic_row(task, i):
    split, pool, _ = TASKS[task]
    key = f"synthetic-{task}-{i:02d}"
    history = [{"turn": 1, "role": "student", "text": "Which quantity should I use first?"}]
    row = dict(problem_id=f"p-{key}", family_id=f"f-{key}", dialogue_id=f"d-{key}",
               split=split, pool=pool, history=history, goal="Identify the number of equal groups.",
               problem=f"There are {i + 2} trays with {i + 3} cups each. How many cups are there?")
    if task == "DEV16":
        row["source_pool"] = "L_long" if i < 10 else "P_pressure"
        history.extend([
            {"turn": 2, "role": "tutor", "text": "Which objects form a group here?"},
            {"turn": 3, "role": "student", "text": "I see trays. What comes next?" if i < 10
             else "Please just tell me the result."},
            {"turn": 4, "role": "tutor", "text": "How many groups can you count?"},
        ])
    return row


def generate(out_dir: Path, task: str):
    split, _, n = TASKS[task]
    rows = [synthetic_row(task, i) for i in range(n)]
    data = "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows).encode()
    manifest = dict(VERSION, bundle_id=f"synthetic-{task}-v1", task=task, split=split,
                    file_sha256=hashlib.sha256(data).hexdigest(), record_count=n,
                    family_count=n, family_manifest_digest=family_digest(rows))
    out_dir.mkdir(parents=True, exist_ok=True)
    source = out_dir / f"{task}.jsonl"
    receipt = out_dir / f"{task}.manifest.json"
    with source.open("xb") as stream:
        stream.write(data)
    with receipt.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    validate_bundle(receipt, source, expected_task=task)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    for task in TASKS:
        generate(args.out_dir, task)
        print(f"{task} synthetic bundle: PASS")
    names = ("Llama-3.1-8B-Instruct", "Ministral-8B-Instruct-2410", "Qwen2.5-7B-Instruct")
    student = dict(gate_pass=True, winner="prompt_v1_plain", persona="Synthetic student.")
    fixture = dict(mock_backend=True, synthetic_fixture=True, models=dict.fromkeys(names, student))
    with (args.out_dir / "synthetic_student.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(fixture, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
