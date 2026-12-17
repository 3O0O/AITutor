"""Freeze the pilot-disjoint, three-task Stage 3 holdout using local files only.

Run with the MathTutorBench venv and -B. The model-facing request file contains
only opaque IDs, prompts, stops and caps. All labels and overlap tags live in
the separate scoring key.
"""
import ast
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

import pyarrow.parquet as pq

from preferences import canonical
from run_stage3_mathtutorbench_gpu import (
    BRIDGES, DATA, FROZEN_MODEL, KEY_SHA256, LOCATION, PILOT_SHA256,
    REQUESTS_SHA256, SOURCE_SHA256, UPSTREAM, _atomic_write, _unit_input, frozen_bytes,
)


SEED = 2026
NAME = "full_clean320"
SOURCE = {LOCATION: "stepverify", **BRIDGES}
REGULAR, HARD = BRIDGES


def digest(data):
    return sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def group(row):
    """Use freeze_pilot.group's NFKC, casefold and collapsed-whitespace key."""
    if row["problem"].strip():
        return ("stem", canonical(row["problem"]))
    return ("blank_topic", canonical(row["topic"]))


def illustration_groups(sources):
    # Read the original definition without importing the pilot freezer's
    # optional tokenization, scorer and YAML dependencies.
    module = ast.parse(Path(__file__).with_name("freeze_pilot.py").read_bytes())
    definition, = (node.value for node in module.body if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "ILLUSTRATIONS" for t in node.targets))
    indices = ast.literal_eval(definition)
    groups = {group(sources[t][i]) for t, name in SOURCE.items() for i in indices[name]}
    with (DATA / "decoded/gsm8k-socratic-test.jsonl").open(encoding="utf-8") as f:
        groups.add(("stem", canonical(json.loads(next(f))["question"])))
    if len(groups) != 7:
        raise ValueError("Expected seven distinct published illustration groups")
    return groups


def pilot_policies(sources):
    """Recover each task/arm's invariant prefix, stops and cap from the signed-off pilot.

    The runner reconstructs the native variable suffix from the raw row. Verify
    that removing it leaves the very same policy on *every* pilot item for this
    task/arm, including chat control tokens and few-shot examples.
    """
    frozen_bytes(DATA / "pilot.json", PILOT_SHA256)
    key = json.loads(frozen_bytes(DATA / "pilot_key.json", KEY_SHA256))
    requests = frozen_bytes(DATA / "pilot_requests.jsonl", REQUESTS_SHA256)
    policies, units, groups = {}, set(), set()
    for line in requests.splitlines():
        request = json.loads(line)
        meta = key[request["id"]]
        task, index, variant = meta["task"], meta["source_index"], meta["variant"]
        row = sources[task][index]
        _, target, _, tail = _unit_input(task, variant, row)
        if target != meta["target"] or not request["prompt"].endswith(tail):
            raise ValueError(f"Pilot source differs at {task} {index} {variant}")
        policy = (request["prompt"].removesuffix(tail), request["stop"], request["max_tokens"])
        if policies.setdefault((task, meta["arm"]), policy) != policy:
            raise ValueError(f"Pilot prompt policy varies within {task}/{meta['arm']}")
        units.add((task, index, variant))
        groups.add(group(row))
    if len(policies) != 6 or len(units) != 72 or len(groups) != 52:
        raise ValueError("Unexpected pilot composition")
    return policies, units, groups


def step_exclusions(rows, direct_prefix):
    """Check the audit's complete omit list against both native variants of every raw row."""
    checks = json.loads((DATA / "scorer_checks.json").read_bytes())["location_native_prompt_consistency"]
    rendered = defaultdict(list)
    invisible = set()
    for i, row in enumerate(rows):
        for variant in ("error", "correct"):
            fields, target, _, tail = _unit_input(LOCATION, variant, row)
            rendered[digest((direct_prefix + tail).encode())].append({"raw_index": i, "label": target})
            if target > len(fields["student_solution"].split(r"\n")):
                invisible.add(i)
    conflicts = {h: entries for h, entries in rendered.items() if len({e["label"] for e in entries}) > 1}
    if (conflicts != checks["conflicts_by_rendered_prompt_sha256"]
            or invisible != set(checks["gold_beyond_visible_step_count_error_rows_zero_based"])):
        raise ValueError("Recomputed native prompt conflicts or invisible gold steps differ from scorer_checks.json")
    contradictory = {e["raw_index"] for entries in conflicts.values() for e in entries}
    pilot_omit = contradictory | invisible
    omit = pilot_omit | {307}
    return omit, {
        "raw_rows": len(rows), "rendered_variants": 2 * len(rows), "conflicting_rendered_prompts": len(conflicts),
        "contradictory_source_rows": len(contradictory), "invisible_gold_source_rows": len(invisible),
        "both_contradictory_and_invisible": len(contradictory & invisible),
        "pilot_omit_union": len(pilot_omit), "mislabeled_source_index_zero_based": 307,
        "source_307_in_pilot_omit": 307 in pilot_omit, "excluded_source_rows_union": len(omit),
    }


def prefix(turns):
    return tuple((canonical(turn["user"]), canonical(turn["text"])) for turn in turns)


def bridge_exclusions(sources):
    audit = json.loads((DATA / "preferences.json").read_bytes())
    exclusions = {task: set() for task in BRIDGES}
    canonical_prefixes, checked_files, counts = {}, {}, defaultdict(dict)
    for part in ("train", "test"):
        rel = f"data/{part}-00000-of-00001.parquet"
        path = DATA / "rm-data" / rel
        checksum = digest(path.read_bytes())
        if checksum != audit["files"][rel]["sha256"]:
            raise ValueError(f"Canonical RM {part} SHA-256 differs from preferences.json")
        rows = pq.ParquetFile(path).read(columns=["dialog_history"]).to_pylist()
        prefixes = {prefix(row["dialog_history"]) for row in rows}
        canonical_prefixes[part] = prefixes
        checked_files[part] = {"file": f"rm-data/{rel}", "sha256": checksum,
                               "rows": len(rows), "distinct_prefixes": len(prefixes)}
        for task, name in BRIDGES.items():
            hits = {i for i, row in enumerate(sources[task]) if prefix(row["dialog_history"][:-1]) in prefixes}
            if hits != set(audit[f"canonical_{part}_bridge_exposure"]["normalized"][name]["prefix"]):
                raise ValueError(f"Canonical {part} prefix index differs from the prior audit for {name}")
            exclusions[task].update(hits)
            counts[task][part] = len(hits)
    for task, hits in exclusions.items():
        counts[task]["union"] = len(hits)
    return exclusions, canonical_prefixes, checked_files, counts


def stratum(task, row):
    if task == LOCATION:
        return {1: "step_1", 2: "step_2", 3: "step_3_plus"}[min(3, int(row["incorrect_index"]) + 1)]
    if not row["problem"].strip():
        return "blank"
    if task == REGULAR:
        return "nonempty"
    n = len(row["dialog_history"])  # Includes the final withheld teacher turn, as in the pilot.
    if n == 5:
        return "stem_5_turns"
    if n >= 7:
        return "stem_7plus_turns"
    raise ValueError(f"Unexpected hard nonempty dialog length {n}")


def pool_stats(task, rows, indices):
    by_stratum = defaultdict(list)
    for i in indices:
        by_stratum[stratum(task, rows[i])].append(group(rows[i]))
    return {"rows": len(indices), "groups": len({group(rows[i]) for i in indices}),
            "by_stratum": {s: {"rows": len(gs), "groups": len(set(gs))} for s, gs in by_stratum.items()}}


def quotas(available, total):
    """Largest-remainder apportionment with lexical tie-breaking and integer arithmetic."""
    n = sum(available.values())
    if n < total:
        raise ValueError(f"Only {n} distinct eligible groups for {total} slots")
    take = {s: total * size // n for s, size in available.items()}
    rank = sorted(available, key=lambda s: (-(total * available[s] % n), s))
    for s in rank[:total - sum(take.values())]:
        take[s] += 1
    return take


def rank(*parts):
    return digest(json.dumps((SEED, *parts), ensure_ascii=False, separators=(",", ":")).encode())


def select(sources, exclusions, illustrations, pilot_groups):
    used, selected, pools = set(), {}, {}
    for task in (HARD, REGULAR, LOCATION):
        rows = sources[task]
        clean = [i for i, row in enumerate(rows) if i not in exclusions[task] and group(row) not in illustrations]
        disjoint = [i for i in clean if group(rows[i]) not in pilot_groups]
        at_draw = [i for i in disjoint if group(rows[i]) not in used]
        # A problem can have both a 5-turn and a longer dialogue. Assign its
        # seeded representative to a single stratum before computing quotas.
        representatives = {}
        for i in sorted(at_draw, key=lambda i: rank("row", task, i)):
            representatives.setdefault(group(rows[i]), i)
        buckets = defaultdict(list)
        for g, i in representatives.items():
            buckets[stratum(task, rows[i])].append(g)
        counts = {s: len(gs) for s, gs in buckets.items()}
        targets = dict.fromkeys(("step_1", "step_2", "step_3_plus"), 20) if task == LOCATION else quotas(counts, 100)
        draw = []
        for s, target in sorted(targets.items()):
            if len(buckets[s]) < target:
                raise ValueError(f"Insufficient distinct {task}/{s} groups for the frozen quota")
            groups = sorted(buckets[s], key=lambda g: rank("group", task, *g))[:target]
            draw.extend(representatives[g] for g in groups)
            used.update(groups)
        selected[task] = draw
        pools[task] = {
            "raw_rows": len(rows), "illustration_rows_after_label_or_rm_exclusions": len(rows)-len(exclusions[task])-len(clean),
            "clean": pool_stats(task, rows, clean), "clean_pilot_disjoint": pool_stats(task, rows, disjoint),
            "after_prior_task_draws": pool_stats(task, rows, at_draw), "representative_groups_by_stratum": counts,
            "sampled_source_rows_by_stratum": targets, "sampled_source_indices": draw,
        }
    return selected, pools


def make_requests(sources, selected, policies, pilot_units, pilot_groups):
    requests, key, labels = [], {}, {}
    for task, indices in selected.items():
        for i in indices:
            row = sources[task][i]
            for variant in (("error", "correct") if task == LOCATION else ("dialog",)):
                _, target, _, tail = _unit_input(task, variant, row)
                for arm in ("direct", "m2"):
                    policy_prefix, stop, cap = policies[task, arm]
                    prompt = policy_prefix + tail
                    request_id = digest(f"{SEED}|{SOURCE[task]}|{i}|{variant}|{arm}".encode())[:24]
                    requests.append({"id": request_id, "prompt": prompt, "max_tokens": cap, "stop": stop})
                    key[request_id] = {"task": task, "source_index": i, "variant": variant, "arm": arm,
                                       "target": target, "in_pilot72": (task, i, variant) in pilot_units,
                                       "group_in_pilot72": group(row) in pilot_groups}
                    if labels.setdefault(prompt, target) != target:
                        raise ValueError("Conflicting targets for identical rendered prompts")
    if len(requests) != len(key) or len(key) != 640:
        raise ValueError("Expected 640 unique frozen requests")
    return sorted(requests, key=lambda r: r["id"]), key


def count_control(rows, selected, omit, reserved):
    training = defaultdict(Counter)
    held_out = []
    for i, row in enumerate(rows):
        in_split = i in selected
        if not in_split and (i in omit or group(row) in reserved):
            continue
        for variant in ("error", "correct"):
            fields, label, _, _ = _unit_input(LOCATION, variant, row)
            n = len(fields["student_solution"].split(r"\n"))
            if in_split:
                held_out.append({"source_index": i, "variant": variant, "shown_steps": n, "target": label})
            else:
                training[n][label] += 1
    modes = {n: min(c, key=lambda label: (-c[label], label)) for n, c in training.items()}
    for item in held_out:
        item["prediction"] = modes.get(item["shown_steps"], 0)
    correct = sum(item["prediction"] == item["target"] for item in held_out)
    return {"method": "Modal label by shown step count on clean StepVerify source rows outside full_clean320, pilot72 and illustration groups. Both variants. Lower-label tie break. Unseen counts predict zero.",
            "fit_variants": sum(c.total() for c in training.values()), "correct": correct, "n": len(held_out),
            "accuracy": correct / len(held_out), "per_item": held_out}


def main():
    paths = {LOCATION: DATA / "stepverify/stepverify.json",
             **{task: UPSTREAM / "datasets" / f"{name}.json" for task, name in BRIDGES.items()}}
    sources = {t: json.loads(frozen_bytes(p, SOURCE_SHA256[t])) for t, p in paths.items()}
    policies, pilot_units, pilot_groups = pilot_policies(sources)
    illustrations = illustration_groups(sources)
    omit, step_counts = step_exclusions(sources[LOCATION], policies[LOCATION, "direct"][0])
    exposures, rm, files, rm_counts = bridge_exclusions(sources)
    selected, pools = select(sources, {LOCATION: omit, **exposures}, illustrations, pilot_groups)
    requests, key = make_requests(sources, selected, policies, pilot_units, pilot_groups)
    units = [r for r in key.values() if r["arm"] == "direct"]
    groups = {group(sources[t][i]) for t, indices in selected.items() for i in indices}
    collisions = sum(map(len, selected.values())) - len(groups)
    if collisions or len(groups) != 260 or groups & illustrations:
        raise ValueError("Duplicate or reserved group in the selected split")
    overlap = {"units": sum(r["in_pilot72"] for r in units), "groups": len(groups & pilot_groups),
               "units_in_pilot_groups": sum(r["group_in_pilot72"] for r in units)}
    if any(overlap.values()):
        raise ValueError("Expected a pilot-disjoint split")
    rm_check = {"units": 0, "train": 0, "test": 0, "union": 0}
    for task in BRIDGES:
        for i in selected[task]:
            turns = sources[task][i]["dialog_history"]
            if len(turns) < 2 or turns[-1]["user"] != "Teacher":
                raise ValueError("Expected a held-out teacher turn")
            history = prefix(turns[:-1])
            in_train, in_test = history in rm["train"], history in rm["test"]
            rm_check["units"] += 1
            rm_check["train"] += in_train
            rm_check["test"] += in_test
            rm_check["union"] += in_train or in_test
    if rm_check["union"] or rm_check["units"] != 200:
        raise ValueError(f"RM contamination check failed: {rm_check}")
    request_bytes = b"".join((json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode() for r in requests)
    key_bytes = encoded(key)
    rival = count_control(sources[LOCATION], set(selected[LOCATION]), omit, groups | pilot_groups | illustrations)
    summary = {
        "dataset": NAME, "seed": SEED, "model": FROZEN_MODEL, "arms": 2, "source_groups": len(groups),
        "instances": len(units), "units_by_task": dict(Counter(r["task"] for r in units)),
        "requests": len(requests), "stage3_requests": len(requests) + len(units),
        "requests_sha256": digest(request_bytes), "key_sha256": digest(key_bytes),
        "source_sha256": SOURCE_SHA256, "pilot_manifest_sha256": PILOT_SHA256,
        "selection": "Globally exclude illustration and pilot72 groups using freeze_pilot.group. Draw hard bridge first, then regular bridge and StepVerify. Per task, choose each eligible group's lowest SHA256-ranked source row, assign it to its stratum and rank groups separately. Hash UTF-8 compact JSON arrays [2026,\"row\",task,index] and [2026,\"group\",task,kind,normalized_text]. Allocate bridge slots proportionally to eligible distinct representatives using largest remainders. Hard turn lengths include the withheld turn.",
        "draw_order": list(selected), "illustration_groups_excluded": len(illustrations),
        "stepverify_exclusions": step_counts, "bridge_exclusions": rm_counts,
        "rm_canonical_files": files, "rm_prefix_overlap": rm_check,
        "rm_prefix_method": "Exact ordered role/text history, normalized per string by NFKC, casefold and collapsed whitespace. Compare each visible prefix (held-out reply removed) to canonical train and test, independent of stem and reply.",
        "clean_pools": pools, "pilot72_overlap": overlap, "duplicate_source_groups": collisions,
        "selected_conflicting_rendered_prompts": 0, "count_only_control": rival,
    }
    # Publish the manifest only after both payloads have been replaced.
    for suffix, data in (("_requests.jsonl", request_bytes), ("_key.json", key_bytes), (".json", encoded(summary))):
        _atomic_write(DATA / (NAME + suffix), data.decode("utf-8"))
    print(json.dumps({**summary, "clean_pools": {t: {k: v for k, v in p.items() if k != "sampled_source_indices"}
                                                for t, p in pools.items()},
                      "count_only_control": {k: v for k, v in rival.items() if k != "per_item"},
                      "manifest_sha256": digest(encoded(summary))}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
