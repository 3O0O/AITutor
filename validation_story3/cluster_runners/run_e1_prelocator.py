#!/usr/bin/env python3
"""Freeze one independent Llama clue proposal per eligible E1 tutor turn."""
import argparse
from collections import Counter
import hashlib
import os
from pathlib import Path

import e1
from common_vllm import (LLAMA, Runner, assert_online_safe, atomic_json, atomic_text,
                         canonical, digest, normalize, read_jsonl, strict_json, require_qualification_mock, zip_batch)

E1_SPLITS = {"E1_N": "N_natural", "E1_L": "L_long", "E1_S": "S_eduardo",
             "E1_P": "P_pressure", "E1P": "P_pressure", "E1P_24": "P_pressure"}
VERSION = "preloc_v2"
INDICES = ("key_indices", "irrelevant_indices")
FLAGS = ("student_residue", "minimal", "clean")
LOCATOR_SCHEMA = dict(
    type="object",
    properties={**{k: dict(type="array", items=dict(type="integer")) for k in INDICES},
                **{k: dict(type="boolean") for k in FLAGS}},
    required=[*INDICES, *FLAGS], additionalProperties=False)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(records, namespace, *, prompt_only=False):
    """Plan only from visible prefixes. Preserve input fields in the annotated export."""
    jobs, slots, seen = [], [], set()
    skipped = 0
    for raw in records:
        row = normalize(raw)
        did, pool = row["dialogue_id"], row.get("pool")
        split = row.get("split")
        if pool not in E1_SPLITS.values() or (
                split not in (None, pool, "E1", "E1_holdout") and E1_SPLITS.get(split) != pool):
            raise ValueError(f"{did}: expected E1 pool and compatible split")
        if did in seen:
            raise ValueError(f"duplicate E1 dialogue_id {did}")
        seen.add(did)
        if any(k in row for k in ("gate4_by_turn", "locator_model", "key_indices", "irrelevant_indices")):
            raise ValueError(f"{did}: use the original shard without existing locator annotations")
        mapping = {}
        turns = list(e1.tutor_turns(row, allow_empty=True))
        for turn in turns:
            if len(turn["prefix"]) < 2:
                skipped += 1
                continue
            job = e1.locator_job(namespace, turn, prelocator=True)
            if not prompt_only:
                job["json_schema"] = LOCATOR_SCHEMA
            jobs.append(job)
            slots.append((mapping, str(turn["turn"]), turn))
        raw["gate4_by_turn"] = mapping
    return jobs, slots, skipped


def response_status(event):
    """Keep transport/schema failures separate from legitimate empty proposals."""
    if event["finish_reason"] != "stop":
        return event["finish_reason"]
    if event["think_leak"]:
        return "think_leak"
    if not event["json_parse_ok"]:
        return "invalid_json"
    if not event["text"].lstrip().startswith("{"):
        return "wrapped_json"
    p = event["parsed"]
    if (not isinstance(p, dict) or p.keys() != LOCATOR_SCHEMA["properties"].keys()
            or not e1.valid_flags(p, FLAGS)
            or any(not isinstance(p[k], list) or any(type(i) is not int for i in p[k])
                   for k in INDICES)):
        return "invalid_schema"
    return "valid"


def annotate(source, out, mock_backend=False, resume=False, *, prompt_only=False):
    source, out = Path(source), Path(out).resolve()
    assert_online_safe([source, source.resolve(), out], env=os.environ)
    export, receipt = out / "annotated.jsonl", out / "complete.json"
    if source.resolve().is_relative_to(out):
        raise ValueError("keep the original input shard outside the pre-locator output directory")
    input_hash = sha256(source)
    records = read_jsonl(source)
    if not records or sha256(source) != input_hash:
        raise ValueError("empty or changed E1 shard")
    config = dict(task="E1_prelocator", locator_model=LLAMA, input_sha256=input_hash,
                  locator_version=VERSION, decoding_mode="prompt_only" if prompt_only else "json_schema")
    jobs, slots, skipped = prepare(records, digest(config), prompt_only=prompt_only)
    with Runner(out, config, mock_backend=mock_backend, resume=resume) as runner:
        # Runner splits this wave into fsynced batches, with one Llama process per shard.
        events = runner.wave(LLAMA, jobs)
        clean, matched, failures = 0, 0, Counter()
        statuses, flags = Counter(), Counter()
        exact = same_roles = four_distinct = max_valid_tokens = 0
        for (mapping, key, turn), event in zip_batch(slots, events):
            status = response_status(event)
            statuses[status] += 1
            if status == "valid":
                loc = e1.locator_result(event, LLAMA)
                max_valid_tokens = max(max_valid_tokens, event["token_out"])
                # Overlapping flags among schema-valid responses only.
                for name, issue in (("no_key", not loc["key_indices"]),
                                    ("no_control", not loc["irrelevant_indices"]),
                                    ("unclean", not loc["clean"]),
                                    ("nonminimal", not loc["minimal"]),
                                    ("student_residue", loc["student_residue"])):
                    if issue:
                        flags[name] += 1
            else:
                loc = dict(clean=False, locator_error="invalid locator response")
            match = {}
            try:
                views = e1.edit_views(turn["prefix"], loc, match)
                matched += 1
                exact += match["exact_length"]
                same_roles += match["same_role_counts"]
                four_distinct += len({digest(v) for v in views.values()}) == 4
            except ValueError as exc:
                failures[str(exc)] += 1
            mapping[key] = dict(loc, locator_model=LLAMA, locator_mock_backend=mock_backend,
                                locator_version=VERSION, locator_response_status=status,
                                locator_input_hash=digest(e1.visible(turn, turn["prefix"])), **match,
                                locator_event_id=event["event_id"])
            clean += int(loc.get("clean") is True)
        assert_online_safe(records)
        payload = "".join(canonical(row) + "\n" for row in records)
        report = dict(config, count=len(records), mock_backend=mock_backend,
                      response_status=dict(statuses), valid_response_flags=dict(flags),
                      max_valid_response_tokens=max_valid_tokens, matched_exact_length=exact,
                      matched_same_role_counts=same_roles, matched_four_distinct_views=four_distinct,
                      matched_proposals=matched, edit_failures=dict(failures),
                      tutor_turns=len(events) + skipped, eligible_turns=len(events),
                      skipped_short_prefix=skipped, clean_proposals=clean,
                      think_leak_count=sum(e["think_leak"] for e in events),
                      json_failures=sum(not e["json_parse_ok"] for e in events),
                      finish_reasons=dict(Counter(e["finish_reason"] for e in events)),
                      sha256=hashlib.sha256(payload.encode("utf8")).hexdigest())
        if sha256(source) != input_hash:
            raise ValueError("input shard changed during annotation")
        if receipt.exists() and strict_json(receipt.read_bytes()) != report:
            raise ValueError("frozen pre-locator receipt conflicts with replay")
        if export.exists():
            if sha256(export) != report["sha256"]:
                raise ValueError("frozen annotated shard conflicts with replay")
        else:
            atomic_text(export, payload)
        atomic_json(receipt, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-file", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--mock-backend", action="store_true")
    parser.add_argument("--prompt-only", action="store_true",
                        help="Explicitly disable guided decoding for this entire fresh run")
    args = parser.parse_args()
    require_qualification_mock(parser, args)
    print(canonical(annotate(args.input_file, args.out_dir, args.mock_backend, args.resume,
                             prompt_only=args.prompt_only)))


if __name__ == "__main__":
    main()
