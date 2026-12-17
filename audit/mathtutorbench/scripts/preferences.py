"""Inspect the published reward-model preference data and MathDialBridge reference overlap."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

import pyarrow.parquet as pq


AUDIT = Path(__file__).resolve().parents[1]
SOURCE = AUDIT / "data" / "rm-data"
BRIDGE = AUDIT.parents[1] / "third_party" / "MathTutorBench" / "datasets"
SIDES = ("positive", "negative")


def canonical(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def preference_records(rows, norm):
    for row in rows:
        yield (norm(row["problem"]),
               tuple((norm(t["user"]), norm(t["text"])) for t in row["dialog_history"]),
               *(norm(row["teacher_response_" + s]) for s in SIDES))


def digest(*parts):
    return sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).digest()


def context_keys(problem, history):
    keys = {"prefix": digest(history), "problem_prefix": digest(problem, history)}
    if problem:
        keys["nonempty_problem"] = digest(problem)
    return keys


def candidate_keys(problem, history, reply):
    return {"reply": digest(reply), "prefix_reply": digest(history, reply),
            "problem_prefix_reply": digest(problem, history, reply)}


def pair_keys(problem, history, pos, neg):
    return {"problem_prefix_ordered_pair": digest(problem, history, pos, neg),
            "prefix_unordered_pair": digest(history, sorted((pos, neg)))}


def index_preferences(rows, norm):
    keys = defaultdict(set)
    for problem, history, pos, neg in preference_records(rows, norm):
        for key, val in (context_keys(problem, history) | pair_keys(problem, history, pos, neg)).items():
            keys[key].add(val)
        for side, reply in zip(SIDES, (pos, neg)):
            for key, val in candidate_keys(problem, history, reply).items():
                keys[key + "_" + side].add(val)
    return keys


def overlaps(source, targets, matched=None):
    matching_queries = Counter()
    first_indices = {}
    for i, (problem, history, replies) in enumerate(targets):
        for key, val in context_keys(problem, history).items():
            hit = val in source[key]
            matching_queries[key] += hit
            if hit:
                first_indices.setdefault(key, i)
                if matched is not None and key in {"prefix", "problem_prefix"}:
                    matched[key].append(i)
        if set(replies) == set(SIDES):
            for key, val in pair_keys(problem, history, replies["positive"], replies["negative"]).items():
                hit = val in source[key]
                matching_queries[key] += hit
                if hit:
                    first_indices.setdefault(key, i)
        for target_side, reply in replies.items():
            for key, val in candidate_keys(problem, history, reply).items():
                for source_side in SIDES:
                    label = f"{target_side}_against_{source_side}_{key}"
                    hit = val in source[key + "_" + source_side]
                    matching_queries[label] += hit
                    if hit:
                        first_indices.setdefault(label, i)
                        if matched is not None and key != "reply":
                            matched[label].append(i)
    return {"target_rows": len(targets), "target_rows_matched": dict(sorted(matching_queries.items())),
            "first_matching_target_zero_based": dict(sorted(first_indices.items()))}


def features(text):
    return {"characters": len(text), "words": len(text.split()),
            "has_question_mark": "?" in text, "ends_question_mark": text.rstrip().endswith("?"),
            "has_digit": bool(re.search(r"\d", text)), "contains_newline": "\n" in text,
            "question_mark_count": text.count("?"), "contains_equal_sign": "=" in text}


def feature_margins(rows):
    result = defaultdict(Counter)
    for row in rows:
        pos, neg = (features(row["teacher_response_" + s]) for s in SIDES)
        for name in pos:
            margin = pos[name] - neg[name]
            result[name]["higher" if margin > 0 else "lower" if margin < 0 else "tie"] += 1
    return result


def shortcuts(train, test):
    train_margins, test_margins = feature_margins(train), feature_margins(test)
    result = {}
    for name, observed in train_margins.items():
        direction = "higher" if observed["higher"] >= observed["lower"] else "lower"
        measured = test_margins[name]
        result[name] = {"chosen_direction_from_train": direction, "train": dict(observed),
                        "test": dict(measured), "test_wins": measured[direction],
                        "test_ties": measured["tie"], "test_rows": len(test),
                        "test_accuracy_half_credit_ties": (measured[direction] + 0.5 * measured["tie"]) / len(test)}
    return result


def main():
    hub = json.loads((SOURCE / "hub.json").read_text())
    info = hub["cardData"]["dataset_info"]
    splits = {s["name"]: s for s in info["splits"]}
    siblings = [s for s in hub["siblings"] if s["rfilename"].endswith(".parquet")]
    file_info, aliases, sources = {}, defaultdict(list), {}
    for sibling in sorted(siblings, key=lambda s: s["rfilename"]):
        name = sibling["rfilename"]
        path = SOURCE / name
        file_hash = sha256(path.read_bytes()).hexdigest()
        assert file_hash == sibling["lfs"]["sha256"] and path.stat().st_size == sibling["size"], name
        pfile = pq.ParquetFile(path)
        count = pfile.metadata.num_rows
        split = path.name.split("-00000-")[0]
        file_info[name] = {"bytes": path.stat().st_size, "sha256": file_hash, "rows": count,
                           "in_card": split in splits, "schema": str(pfile.schema_arrow.remove_metadata())}
        aliases[file_hash].append(name)
        if split in splits:
            assert count == splits[split]["num_examples"]
            sources[split] = pfile.read().to_pylist()
    assert sources.keys() == splits.keys()
    bridge = {f.stem: json.loads(f.read_text()) for f in sorted(BRIDGE.glob("mathdial_bridge*.json"))}
    assert len(bridge) == 2
    derived = {"method": {
        "overlap": "Number of target rows with at least one matching source row. Role-text prefix is ordered. Candidate matching is separately tested on the two preference sides. Prefix_reply ignores problem and reference solution, while problem_prefix_reply includes the problem verbatim. A raw Bridge row supplies the prefix excluding its last Teacher turn and gold text from that turn. Generated candidates do not exist during Route 0. Nonempty_problem ignores blank stems.",
        "normalization": "exact strings or independent NFKC + casefold + collapse Unicode whitespace and strip, applied to each string including roles. No suffix, paraphrase or fuzzy matching.",
        "shortcuts": "Choose higher/lower feature value by more pairwise wins on the card's train only, default higher if equal. Evaluate one unsupervised rule per feature on the card's test, giving feature ties half credit (expected accuracy with fair tie-breaking). This is a preference diagnostic, not a pedagogical RM score."
    }, "hub_repo": hub["id"], "hub_revision": hub["sha"], "model_training_status":
        "Public dataset splits only. Actual examples seen by any particular checkpoint are unverified.",
        "hub_card": {"config": hub["cardData"]["configs"], "info": info}, "files": file_info,
        "byte_identical_file_groups": [paths for paths in aliases.values() if len(paths) > 1],
        "all_parquet_bytes_with_aliases": sum(f["bytes"] for f in file_info.values()),
        "unique_content_bytes": sum(file_info[paths[0]]["bytes"] for paths in aliases.values()),
        "card_split_parquet_bytes": sum(f["bytes"] for f in file_info.values() if f["in_card"]),
        "train_equals_mathdial_then_mrbench_row_for_row": sources["train"] == sources["mathdial_train"] + sources["mrbench_train"],
        "cheap_preference_baselines": shortcuts(sources["train"], sources["test"]),
        "canonical_train_bridge_exposure": {}, "canonical_test_bridge_exposure": {},
        "split_facts": {}, "overlaps": {}}
    # An undeclared older MRBench file is different in content from mrbench_train.
    legacy = pq.ParquetFile(next((SOURCE / "data").glob("mrbench-*"))).read().to_pylist()
    current = sources["mrbench_train"]
    def signature(row):
        return digest(*(row[k] for k in sorted(row)))
    full_counts = [Counter(signature(r) for r in rows) for rows in (legacy, current)]
    pair_counts = [Counter((r["teacher_response_positive"], r["teacher_response_negative"])
                           for r in rows) for rows in (legacy, current)]
    derived["undeclared_mrbench_vs_mrbench_train"] = {
        "full_rows_shared_as_multiset": sum((full_counts[0] & full_counts[1]).values()),
        "ordered_reply_pairs_shared_as_multiset": sum((pair_counts[0] & pair_counts[1]).values()),
        "fields_unequal_at_same_row_index": {k: sum(r[k] != s[k] for r, s in zip(legacy, current, strict=True))
                                             for k in current[0]}}
    for name, rows in sources.items():
        lengths = [len(r['dialog_history']) for r in rows]
        derived["split_facts"][name] = {
            "empty_problem": sum(not r['problem'].strip() for r in rows),
            "unique_problems_including_empty": len({r['problem'] for r in rows}),
            "history_turn_histogram": dict(sorted(Counter(lengths).items())),
            "identical_positive_negative_texts": sum(r["teacher_response_positive"] == r["teacher_response_negative"] for r in rows),
            "identical_positive_negative_texts_normalized": sum(canonical(r["teacher_response_positive"]) == canonical(r["teacher_response_negative"]) for r in rows)}
    for mode, norm in (("exact", str), ("normalized", canonical)):
        comparands = {"rm_test": [(p, h, dict(zip(SIDES, (pos, neg)))) for p, h, pos, neg in preference_records(sources["test"], norm)]}
        for name, rows in bridge.items():
            target = []
            for r in rows:
                h = r["dialog_history"]
                assert h[-1]["user"] == "Teacher"
                target.append((norm(r["problem"]), tuple((norm(t["user"]), norm(t["text"])) for t in h[:-1]),
                               {"gold": norm(h[-1]["text"])}))
            comparands[name] = target
        for name, rows in sources.items():
            index = index_preferences(rows, norm)
            comparisons = {}
            for target, records in comparands.items():
                if target == "rm_test" and name == "test":
                    continue
                matched = None
                if target in bridge and name in {"train", "test"}:
                    matched = {"prefix": [], "problem_prefix": []}
                    matched.update({f"gold_against_{side}_{key}": [] for side in SIDES
                                    for key in ("prefix_reply", "problem_prefix_reply")})
                    derived[f"canonical_{name}_bridge_exposure"].setdefault(mode, {})[target] = matched
                comparisons[target] = overlaps(index, records, matched)
            derived["overlaps"].setdefault(mode, {})[name] = comparisons
    target = AUDIT / "data" / "preferences.json"
    target.write_text(json.dumps(derived, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
