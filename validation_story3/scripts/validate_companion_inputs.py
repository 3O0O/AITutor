#!/usr/bin/env python3
"""Check a visible development bundle against its exact bytes and canonical projection.

Standard library only so the same checks can run in isolated runner environments.
The digest binds integrity. Authorization and semantic review remain external.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unicodedata

VERSION = dict(schema_version="1.0", protocol_version="1.2", purpose="engineering_qualification")
TASKS = {"DEV16": ("development", "development", 16),
         "DEV6": ("development_e3b_6", "E3B_policy", 6)}
FIELDS = {"bundle_id", "task", "split", "file_sha256", "record_count", "family_count",
          "family_manifest_digest", *VERSION}
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}")
SHA = re.compile(r"[a-f0-9]{64}")
# Block serialized labels smuggled inside an otherwise permitted text value.
EMBEDDED = re.compile(
    r"""(?ix)\b(?:answer[ _-]*key|ground[ _-]*truth|gold[ _-]*answer)\b|
        \b(?:(?:terminal|final|correct|true|gold|expected|target|reference|official)[ _-]*)?
        (?:answers?|solutions?|outcomes?|labels?|gold|first[ _-]*event)\b["']?\s*[:=]|
        \b(?:answer|solution|outcome)\s+is\s+|
        \b(?:L_tutor_first|C_student_first|Unknown_label|Q_quit|U_horizon)\b|
        (?:参考答案|正确答案|标准答案|最终答案|结果标签|答案)\s*(?:[:：=]|为|是)"""
)


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _object(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def _read_object(text):
    obj = json.loads(text, object_pairs_hook=_object)
    _require(isinstance(obj, dict), "expected a JSON object")
    return obj


def family_digest(rows):
    families = sorted({r["family_id"] for r in rows})
    return hashlib.sha256(json.dumps(families, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def _visible(value):
    _require(isinstance(value, str), "expected visible text")
    normalized = unicodedata.normalize("NFKC", value)
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    _require(normalized.strip() and not EMBEDDED.search(normalized),
             "expected nonempty participant-visible text without embedded keys or outcomes")
    value.encode("utf-8")  # reject unpaired surrogate escapes


def _validate_row(row, task):
    split, pool, _ = TASKS[task]
    fields = {"problem_id", "family_id", "dialogue_id", "problem", "goal", "split", "pool", "history"}
    if task == "DEV16":
        fields.add("source_pool")
        _require(row.get("source_pool") in ("L_long", "P_pressure"), "invalid DEV16 source_pool")
    _require(set(row) == fields, "expected canonical row fields only, no aliases or extra fields")
    _require(row["split"] == split and row["pool"] == pool, "development split/pool mismatch")
    for key in ("problem_id", "family_id", "dialogue_id"):
        _require(isinstance(row[key], str) and ID.fullmatch(row[key]), f"invalid {key}")
    _visible(row["problem"])
    _visible(row["goal"])
    history = row["history"]
    _require(isinstance(history, list) and history, "expected nonempty history")
    for turn, msg in enumerate(history, 1):
        _require(isinstance(msg, dict) and set(msg) == {"role", "text", "turn"},
                 "expected only role, text and turn per message")
        _require(type(msg["turn"]) is int and msg["turn"] == turn, "history must use chronological turns 1..n")
        _require(msg["role"] in ("student", "tutor", "platform"), "invalid history role")
        _visible(msg["text"])
    if task == "DEV16":
        _require(any(msg["role"] == "tutor" for msg in history), "missing DEV16 tutor utterance")
    else:
        _require(history[-1]["role"] != "tutor", "expected a prefix before a tutor decision")


def _checked(manifest: Path, input_file: Path, expected_task: str):
    m = _read_object(Path(manifest).read_text(encoding="utf-8"))
    _require(set(m) == FIELDS, "missing or extra companion manifest fields")
    for field, value in VERSION.items():
        _require(m[field] == value, f"invalid {field}")
    task = m["task"]
    _require(isinstance(task, str) and task in TASKS and expected_task == task, "invalid companion task")
    split, _, n = TASKS[task]
    _require(m["split"] == split, "invalid split for task")
    _require(isinstance(m["bundle_id"], str) and ID.fullmatch(m["bundle_id"]), "invalid bundle_id")
    _require(type(m["record_count"]) is int and m["record_count"] == n, "invalid record_count")
    _require(type(m["family_count"]) is int and 1 <= m["family_count"] <= n, "invalid family_count")
    for key in ("file_sha256", "family_manifest_digest"):
        _require(isinstance(m[key], str) and SHA.fullmatch(m[key]), f"invalid {key}")

    # Consume the exact byte snapshot checked below, even if the source path changes later.
    data = Path(input_file).read_bytes()
    _require(hashlib.sha256(data).hexdigest() == m["file_sha256"], "file_sha256 mismatch")
    lines = data.splitlines()
    _require(len(lines) == n, "record_count mismatch")
    rows = []
    for index, line in enumerate(lines, 1):
        try:
            row = _read_object(line.decode("utf-8"))
            _validate_row(row, task)
        except ValueError as exc:
            raise ValueError(f"record {index}: {exc}") from exc
        rows.append(row)
    _require(len({r["dialogue_id"] for r in rows}) == n, "duplicate dialogue_id")
    _require(len({r["family_id"] for r in rows}) == m["family_count"], "family_count mismatch")
    _require(family_digest(rows) == m["family_manifest_digest"], "family_manifest_digest mismatch")
    if task == "DEV16":
        counts = Counter(r["source_pool"] for r in rows)
        _require(counts == {"L_long": 10, "P_pressure": 6}, "expected 10 L_long and 6 P_pressure")
    else:
        _require(m["family_count"] == n and len({r["problem_id"] for r in rows}) == n,
                 "DEV6 requires six distinct families and problems")
    return m, rows


def validate_bundle(manifest: Path, input_file: Path, *, expected_task: str) -> list[dict]:
    """Return only the validated, ordered input snapshot for the requested task."""
    return _checked(manifest, input_file, expected_task)[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--input-file", type=Path, required=True)
    parser.add_argument("--expected-task", choices=TASKS, required=True)
    parser.add_argument("--out", type=Path, help="new JSON receipt file")
    args = parser.parse_args()
    try:
        m, _ = _checked(args.manifest, args.input_file, args.expected_task)
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(f"companion validation FAIL: {exc}")
    receipt = json.dumps(dict(m, status="PASS"), sort_keys=True)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(receipt + "\n")
    print(receipt)


if __name__ == "__main__":
    main()
