"""Freeze LongTutor Stage 3 from the source Gold lines. Use --check for read-only replay."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import combinations, islice
import json
import os
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True

import numpy as np
import scipy
from scipy.optimize import Bounds, LinearConstraint, milp

import audit_diagnosis_separability as separability
from audit_gold_kc_mismatch import FeatureSink, official_tools
import run_baseline as baseline
from run_rivals_dev30 import _parse_visible_turn

AUDIT = baseline.ROOT
FROZEN = AUDIT / "frozen"
DATA = baseline.REPO / "data/XES3G5M"
CLASSES = separability.CLASSES
SEED = 42


def jsonline(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def keyed(rows, field):
    index = {r[field]: r for r in rows}
    check(len(rows) == len(index), f"Duplicate {field}")
    return index


def kc_flags(counts):
    official, l1, reviewed = (counts[k] for k in ("official", "L1", "L1+reviewed_L2"))
    check(0 <= official <= l1 <= reviewed <= 199, "Unexpected KC count")
    return ([label for label, added in (("L1", l1 > official), ("reviewed-L2", reviewed > l1)) if added])


def load_population():
    previous = json.loads((AUDIT / "diagnosis_separability_audit.json").read_bytes())
    previous_episodes = previous["episode_features"]
    mismatch = keyed(json.loads((AUDIT / "kc_mismatch_and_triage.json").read_bytes())["episodes"], "key")
    dev = {}
    dev_paths = [FROZEN / f"dev60.{suffix}.jsonl" for suffix in ("manifest", "features", "tests")]
    for entry, sample, test in zip(*(separability.jsonl(p) for p in dev_paths), strict=True):
        check(entry["_key"] == baseline.tutor._sample_key(sample) == test["_key"], "Frozen dev60 join changed")
        dev[entry["_key"]] = entry, sample, test
    data_paths = [DATA / name for name in ("questions.jsonl", "sequences_long.jsonl", "human_an_updated.jsonl")]
    inputs = [*dev_paths, *data_paths, AUDIT / "kc_mismatch_and_triage.json",
              AUDIT / "diagnosis_separability_audit.json", Path(__file__).resolve(),
              *(AUDIT / "scripts" / name for name in ("audit_diagnosis_separability.py", "audit_gold_kc_mismatch.py",
                "audit_data.py", "run_baseline.py", "run_rivals_dev30.py")),
              *(baseline.REPO / "scripts" / name for name in ("compute_history_stats.py", "gpt_memory_diagnose.py",
                "eval_ai_tutor.py", "openai_helper.py"))]
    root = AUDIT.parents[1]
    hashes = {str(p.relative_to(root)): separability.file_hash(p) for p in inputs}
    for p, h in hashes.items():
        if p in previous["input_sha256"]:
            check(previous["input_sha256"][p] == h, f"Input differs from the original audit: {p}")
    check(len(dev) == 60 and all(separability.file_hash(p) == baseline.SLICE_HASHES[p.name] for p in dev_paths),
          "Dev60 does not match the pinned release")
    raw_gold = separability.jsonl(DATA / "human_an_updated.jsonl")
    bank = {str(r["id"]): r["info"] for r in separability.jsonl(DATA / "questions.jsonl")}
    # The official renderer takes the 2-decimal cohort error rate. The independently verified
    # full-cohort rates in the earlier audit reproduce this otherwise unused compatibility field.
    rates = {}
    for row in previous_episodes.values():
        rate = row["features"]["cur_question_error_rate"]
        check(rates.setdefault(row["current_qid"], rate) == rate, "Inconsistent archived QID rate")
    records = []
    seen_keys, seen_uids = set(), set()
    s1_columns = separability.feature_columns("L1")
    with (DATA / "sequences_long.jsonl").open(encoding="utf-8") as source:
        sequences = [json.loads(line) for line in islice(source, 1000)]
    check(len(sequences) == len(raw_gold) == len(mismatch) == len(previous_episodes) == 1000,
          "Expected exactly the first 1,000 Gold lines")
    tools = official_tools()

    def accept(sample):
        line = len(records) + 1
        seq, gold = sequences[line - 1], raw_gold[line - 1]
        uid, key = sample["uid"], tools["_sample_key"](sample)
        cur = _parse_visible_turn(sample["question_info"])
        old = previous_episodes[key]
        kc = mismatch[key]
        check(key == gold["_key"] and uid == str(seq["uid"]) == key.split("||")[0] == old["uid"] == kc["uid"],
              f"Unaligned Gold/feature UID or current key at {line}")
        check(uid not in seen_uids and key not in seen_keys, "Duplicate student or key")
        seen_uids.add(uid)
        seen_keys.add(key)
        check(cur["qid"] == old["current_qid"] == kc["current_qid"] == str(seq["sequence"][-1]["question"])
              and len(seq["sequence"]) == 200 and len(sample["history_info"]) == 199
              and seq["sequence"][-1]["response"] == 0, "Sequence/current QID mismatch")
        check(kc["gold_and_sequence_line"] == line and gold["diagnosis"] == kc["diagnosis"]
              and separability.CODES[gold["diagnosis"]] == old["diagnosis"], "Misaligned diagnosis")
        image = bool(separability.IMAGE_PATTERN.search(sample["question_info"]))
        check(int(image) == old["features"]["has_image_marker"], "Image marker mismatch")
        levels = kc_flags(kc["counts"])
        messages = baseline.tutor.build_messages(*baseline.tutor._build_prompts(sample, gold))
        entry = dict(_key=key, uid=uid, source="XES3G5M", diagnosis=gold["diagnosis"], gold_line=line,
                     sequence_line=line, prompt_sha256=baseline.digest(messages))
        if key in dev:
            check(dev[key] == (entry, sample, gold), "Release reconstruction differs from frozen dev60")
        entry.update(current_qid=cur["qid"], leaf_kc=cur["leaf"], has_image_marker=image,
                     kc_mismatch=levels[-1] if levels else None, kc_mismatch_levels=levels,
                     s1_features={name: old["features"][name] for name in s1_columns})
        records.append((entry, sample, gold))

    sink = FeatureSink()
    sink.verify = accept
    tools["_iter_jsonl"] = lambda _: iter(sequences)
    tools["build_history_features"](None, bank, rates, sink, recent_k=10)
    check(len(records) == 1000 and dev.keys() <= seen_keys, "Incomplete reconstruction")
    return records, dev.keys(), hashes


def select_holdout(remaining, dev):
    """Exact class quotas with whole QID families. Minimize dev-QID overlap, then seeded cost."""
    groups = defaultdict(list)
    for row in remaining:
        groups[row["current_qid"]].append(row)
    families = {q: rows for q, rows in groups.items() if all(not r["has_image_marker"] for r in rows)}
    qids = sorted(families, key=lambda q: hashlib.sha256(f"{SEED}|{q}".encode()).digest())
    dev_qids = {r["current_qid"] for r in dev}
    matrix = np.array([[sum(separability.CODES[r["diagnosis"]] == label for r in families[q])
                        for q in qids] for label in CLASSES])
    quota = min(25, int(min(matrix.sum(axis=1))))
    total = quota * len(CLASSES)
    dominance = 1 + len(qids) * total
    costs = [len(families[q]) * ((q in dev_qids) * dominance + rank)
             for rank, q in enumerate(qids, 1)]
    result = milp(costs, integrality=np.ones(len(qids)), bounds=Bounds(0, 1),
                  constraints=LinearConstraint(matrix, quota, quota), options={"mip_rel_gap": 0})
    check(result.success, f"No balanced whole-QID solution: {result.message}")
    selected = {q for q, bit in zip(qids, result.x, strict=True) if round(bit)}
    keys = {r["_key"] for q in selected for r in families[q]}
    check(len(keys) == total, "Invalid number selected by solver")
    return keys, quota


def subset_stats(rows):
    counts = Counter(separability.CODES[r["diagnosis"]] for r in rows)
    return dict(n=len(rows), unique_uid=len({r["uid"] for r in rows}),
                unique_current_qid=len({r["current_qid"] for r in rows}),
                unique_leaf_kc=len({r["leaf_kc"] for r in rows if r["leaf_kc"]}),
                diagnosis=dict((c, counts[c]) for c in CLASSES),
                pure_text=sum(not r["has_image_marker"] for r in rows),
                clean=sum(r["kc_mismatch"] is None for r in rows))


def frequencies(rows, field):
    return dict(sorted(Counter(r[field] for r in rows).items(), key=lambda p: (-p[1], p[0])))


def cross_tab(rows):
    def cell(cell_rows):
        counts = Counter(tuple(r["kc_mismatch_levels"]) for r in cell_rows)
        return dict(total=len(cell_rows), clean=counts[()], mismatch=len(cell_rows)-counts[()],
                    L1_only=counts[("L1",)], reviewed_L2_only=counts[("reviewed-L2",)],
                    both=counts[("L1", "reviewed-L2")])
    out = {}
    for name, image in (("pure_text", False), ("image_placeholder", True)):
        selected = [r for r in rows if r["has_image_marker"] == image]
        out[name] = {label:cell([r for r in selected if separability.CODES[r["diagnosis"]] == label])
                     for label in CLASSES}
        out[name]["total"] = cell(selected)
    return out


def build_split():
    records, dev_keys, input_hashes = load_population()
    entries = [m for m, _, _ in records]
    dev = [r for r in entries if r["_key"] in dev_keys]
    remaining = [r for r in entries if r["_key"] not in dev_keys]
    held, quota = select_holdout(remaining, dev)
    splits = {"dev60": dev, "stage3_holdout": [r for r in remaining if r["_key"] in held],
              "train_fit": [r for r in remaining if r["_key"] not in held]}
    holdout, train = splits["stage3_holdout"], splits["train_fit"]
    train_qids = {r["current_qid"] for r in train}
    train_leaves = {r["leaf_kc"] for r in train if r["leaf_kc"]}
    for r in holdout:
        r.update(qid_seen_in_train_fit=r["current_qid"] in train_qids,
                 leaf_kc_seen_in_train_fit=bool(r["leaf_kc"]) and r["leaf_kc"] in train_leaves)
    split_stats = {k:subset_stats(v) for k, v in splits.items()}
    checks = {}
    for a,b in combinations(splits, 2):
        comparison = {}
        for field in ("uid", "_key", "current_qid", "leaf_kc"):
            a_values = {r[field] for r in splits[a]}
            b_values = {r[field] for r in splits[b]}
            comparison[field] = len(a_values & b_values)
        check(not comparison["uid"] and not comparison["_key"], "Student or episode leakage")
        checks[f"{a}__{b}"] = comparison
    check(checks["stage3_holdout__train_fit"]["current_qid"] == 0, "Current QID leakage")
    check(len(remaining) == 940 and len(holdout) + len(train) == len(remaining), "Invalid partition")
    check(all(v == quota for v in split_stats["stage3_holdout"]["diagnosis"].values()), "Unbalanced holdout")
    check(all(not r["has_image_marker"] for r in holdout), "Image marker in holdout")
    frozen = {}
    triple = [r for r in records if r[0]["_key"] in held]
    for i, name in enumerate(("manifest", "features", "tests")):
        frozen[f"stage3_holdout.{name}.jsonl"] = "".join(jsonline(r[i]) for r in triple).encode()
    frozen["stage3_train_fit.manifest.jsonl"] = "".join(map(jsonline, train)).encode()
    pure_text = [r for r in remaining if not r["has_image_marker"]]
    dev_qids = {r["current_qid"] for r in dev}
    report = dict(
        seed=SEED, source="XES3G5M sequences_long and final human_an_updated physical lines 1–1000",
        policy="Use the requested 25 episodes per class when available, preserving additional TD for training. "
               "Take whole pure-text current-QID families. Integer optimization first minimizes the number "
               "of holdout rows with a dev60 current QID, then the sum of episode-weighted QID ranks sorted "
               "by SHA-256 of '42|<qid>'. Restore ascending physical line order in every output.",
        solver=f"scipy.optimize.milp HiGHS, scipy {scipy.__version__}, relative optimality gap 0",
        leaf_definition="Normalized final visible segment from run_rivals_dev30._parse_visible_turn. "
                        "Multi-path annotations use the same single visible leaf as M2.",
        mismatch_definition="Compare official, L1, and L1+reviewed_L2 counts in kc_mismatch_and_triage. "
                            "kc_mismatch_levels records both additions when present. kc_mismatch gives the "
                            "highest level (reviewed-L2 before L1) or null. Count dual-flag rows once.",
        global_rate_provenance="Only frozen official features include the archived release-wide rounded "
                               "current-question error rate. It is excluded from s1_features and gate fitting.",
        historical_scope="The earlier diagnosis_separability audit analyzed all 1,000 labels, including "
                         "both new partitions, and earlier train940 diagnostics included these holdout episodes. "
                         "The current split establishes isolation for new train_fit-only fitting and prospective runs.",
        input_sha256=input_hashes, frozen_sha256={k:hashlib.sha256(v).hexdigest() for k,v in frozen.items()},
        remaining_940=subset_stats(remaining), remaining_940_by_image_diagnosis_kc=cross_tab(remaining),
        remaining_pure_text=subset_stats(pure_text),
        pure_text_current_qid_frequencies=frequencies(pure_text, "current_qid"),
        pure_text_leaf_kc_frequencies=frequencies(pure_text, "leaf_kc"),
        splits=split_stats, overlaps=checks, holdout_quota_per_class=quota,
        eligible_pure_text_outside_dev_qids=subset_stats([r for r in pure_text if r["current_qid"] not in dev_qids]),
        holdout_current_qid_seen_in_dev60_rows=sum(r["current_qid"] in dev_qids for r in holdout),
        holdout_qid_unseen_in_train_fit_rows=sum(not r["qid_seen_in_train_fit"] for r in holdout),
        holdout_leaf_seen_in_train_fit_rows=sum(r["leaf_kc_seen_in_train_fit"] for r in holdout),
        holdout_clean=subset_stats([r for r in holdout if r["kc_mismatch"] is None]),
        holdout_by_image_diagnosis_kc=cross_tab(holdout),
    )
    return frozen, report


def write_or_check(path, payload, verify):
    if path.is_symlink() or path.parent.resolve() != FROZEN:
        raise ValueError(f"Unexpected frozen artifact path: {path}")
    if path.exists():
        check(path.read_bytes() == payload, f"Existing frozen artifact differs: {path.name}")
    elif verify:
        raise FileNotFoundError(path)
    else:
        # Publish complete bytes atomically. A simultaneous writer cannot replace an existing freeze.
        with tempfile.NamedTemporaryFile(dir=FROZEN, prefix="stage3_build_") as f:
            f.write(payload)
            f.flush()
            os.link(f.name, path)


def offline_guard(event, _):
    if event.startswith("socket.") and event != "socket.__new__":
        raise PermissionError(f"Offline split generation blocked {event}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Reconstruct and byte-verify every frozen split file")
    args = parser.parse_args()
    check(os. environ.get("PYTHONHASHSEED") == str(SEED), "Start Python with PYTHONHASHSEED=42")
    sys.addaudithook(offline_guard)
    frozen, report = build_split()
    frozen["stage3_split_statistics.json"] = (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode()
    for filename, payload in frozen.items():
        write_or_check(FROZEN / filename, payload, args.check)
    print(json.dumps({k:report[k] for k in ("remaining_940_by_image_diagnosis_kc", "splits", "overlaps",
                      "holdout_qid_unseen_in_train_fit_rows", "holdout_leaf_seen_in_train_fit_rows")}, indent=2))


if __name__ == "__main__":
    main()
