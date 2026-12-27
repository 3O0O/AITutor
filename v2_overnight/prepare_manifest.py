from __future__ import annotations

"""Prepare a content-free GSM8K manifest, or hydrate a single authorized split."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import unicodedata

if __package__:
    from .math_core import is_valid_scalar_integer, verify_calculation
else:  # Also support invocation as a script.
    from math_core import is_valid_scalar_integer, verify_calculation


SEED = 20261223
SPLIT_COUNTS = {
    "design_val": 20,
    "fresh_student_gate": 30,
    "observer_frozen_bank": 100,
    "stage_a_train": 80,
    "stage_b_train": 90,
    "policy_calibration": 100,
    "policy_test_pilot": 40,
    "policy_test_extension": 40,
}
SEALED_SPLITS = frozenset({"policy_calibration", "policy_test_extension"})
_FIELDS = {"gsm8k_split", "row_index", "family_id", "problem_sha256", "step_count",
           "split", "seed", "sealed_for_full_scale"}
# Target the perturbed calculation, redirect to the correct one, or give a
# generic prompt. Identical character and whitespace-token lengths, no answers.
_GATE_PROMPTS = {
    "T": "Could you check your later calculation and explain how you worked it out?",
    "M": "Could you check your first calculation and explain how you worked it out?",
    "G": "Could you review your own calculations and explain how you worked it out?",
}


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _jsonl(path):
    with Path(path).open(encoding="utf-8") as source:
        for line in source:
            yield json.loads(line)


def normalize_stem(text: str) -> str:
    """Match the registry's punctuation- and whitespace-free stem hash input."""
    return re.sub("[^a-z0-9]+", "", unicodedata.normalize("NFKC", text).casefold())


def _trigram_edges(sequences):
    """Exact prefix-filtered self join at Jaccard >= 4/5, no approximate LSH."""
    sets = [set(zip(s, s[1:], s[2:])) for s in sequences]
    frequency = Counter(g for grams in sets for g in grams)
    rank = {g: k for k, g in enumerate(sorted(frequency, key=frequency.get))}
    postings = defaultdict(list)
    for i, grams in enumerate(sets):
        n = len(grams)
        # A match can miss at most floor(n / 5) elements of either set.
        # Hence its first common gram in a shared order occurs in BOTH
        # prefixes. Rarest first keeps even very common phrases inexpensive.
        prefix = sorted(grams, key=rank.__getitem__)[:n // 5 + 1]
        candidates = set()
        for k, g in enumerate(prefix):
            # At the first common gram, the two remaining suffixes
            # bound the maximum possible intersection from above.
            for j, m, remaining in postings[g]:
                if 9 * (n - k) >= 4 * (m + n) and 9 * remaining >= 4 * (m + n):
                    candidates.add(j)
            postings[g].append((i, n, n - k))
        for j in candidates:
            if 9 * len(grams & sets[j]) >= 4 * (len(sets[j]) + n):
                yield i, j


def cluster_families(stems: list[str]) -> list[int]:
    """Return minimum-index component representatives across *all* sources."""
    parent = list(range(len(stems)))

    def find(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i, j):
        left, right = find(i), find(j)
        parent[max(left, right)] = min(left, right)

    compact = [normalize_stem(q) for q in stems]
    exact, templates = {}, {}
    for i, stem in enumerate(compact):
        if not stem:
            raise ValueError("Empty normalized problem")
        join(i, exact.setdefault(stem, i))
        template = re.sub("[0-9]+", "", stem)
        if template:
            join(i, templates.setdefault(template, i))

    words = [re.findall(r"[a-z]+|[0-9]+", unicodedata.normalize("NFKC", q).casefold())
             for q in stems]
    stripped = [[w for w in row if not w.isdigit()] for row in words]
    masked = [["#" if w.isdigit() else w for w in row] for row in words]
    # Cover lexical near-duplicates and superficial spacing changes.
    for view in (words, stripped, masked, compact, [" ".join(row) for row in words]):
        for i, j in _trigram_edges(view):
            join(i, j)
    return [find(i) for i in range(len(stems))]


def _parse_solution(answer):
    body, marker, final = answer.partition("####")
    valid, gold = is_valid_scalar_integer(final.strip())
    if not marker or not valid:
        return None
    steps = re.findall(r"<<([^<>]+)>>", body)
    if len(steps) < 3 or len(steps) != body.count("<<") or len(steps) != body.count(">>"):
        return None
    if not all(verify_calculation(step) for step in steps):
        return None
    # A sequence of true equations can still end at the wrong key.
    if Decimal(steps[-1].split("=")[1].replace(",", "").replace("−", "-").strip()) != gold:
        return None
    return {"gold_int": gold, "solution_steps": steps}


def _quarantined(row, pid, hashes):
    for value in (pid, row["question"], row["answer"], row["answer"].partition("####")[2].strip()):
        for form in (value, value.strip(), normalize_stem(value), " ".join(value.casefold().split())):
            if _sha(form) in hashes:
                return True
    return False


def _wrong_attempt(truth, digest):
    first, second = truth["solution_steps"][:2]
    lhs, rhs = second.split("=")
    gold = truth["gold_int"]
    valid, value = is_valid_scalar_integer(rhs.strip())
    # Never show the solution suffix or the true answer in the stimulus.
    numbers = re.findall(r"[0-9]+(?:\.[0-9]+)?", (first + " " + lhs).replace(",", ""))
    if not valid or any(Decimal(x) == abs(gold) for x in numbers):
        return None
    delta = 1 if int(digest[-1], 16) % 2 or value <= 0 else -1
    wrong = next(value + offset for offset in (delta, 2, -2) if abs(value + offset) != abs(gold))
    return f"First I got {first}. Then I got {lhs}={wrong}."


def build_manifest(train_path, test_path, registry_path, quarantine_path, biprm_path,
                   seed=SEED) -> dict:
    train = list(_jsonl(train_path))
    test = [r["question"] for r in _jsonl(test_path)]
    biprm = [r["problem"] for r in json.loads(Path(biprm_path).read_text(encoding="utf-8"))]
    registry = json.loads(Path(registry_path).read_text(encoding="utf-8"))
    records = [r for pool in registry["pools"].values() for r in pool]
    stems = {r["stem_hash"] for r in records}
    ids = {r["problem_id"] for r in records}
    families = {r["family_id"] for r in records}
    quarantine = {r["item_hash"] for r in _jsonl(quarantine_path)}
    questions = [r["question"] for r in train]
    roots = cluster_families(questions + test + biprm)
    n = len(train)
    test_roots = set(roots[n:n + len(test)])
    biprm_roots = set(roots[n + len(test):])
    excluded = test_roots | biprm_roots
    stats = Counter(train_rows=n, test_rows=len(test), biprm_rows=len(biprm),
                    registry_entries=len(records), quarantine_hashes=len(quarantine),
                    components=len(set(roots)))
    # Mark first, including ineligible rows. Filtering out a bridge before
    # clustering could incorrectly resurrect a member of an excluded family.
    for i, row in enumerate(train):
        pid = f"train:{i}"
        matches = {
            "test_connected": roots[i] in test_roots,
            "biprm_connected": roots[i] in biprm_roots,
            "registry_stem": _sha(normalize_stem(questions[i])) in stems,
            "registry_id": pid in ids,
            # Legacy registry family IDs hash the component's representative ID.
            "registry_family": ("gf_" + _sha(pid)[:20] in families
                                or _sha(normalize_stem(questions[i])) in families),
            "quarantine": _quarantined(row, pid, quarantine),
        }
        stats.update(matches)
        if any(matches.values()):
            excluded.add(roots[i])

    eligible, gate_ready = {}, set()
    for i, row in enumerate(train):
        root = roots[i]
        if root in excluded:
            stats["excluded_train_rows"] += 1
            continue
        if root in eligible:
            continue
        truth = _parse_solution(row["answer"])
        if truth is None:
            continue
        fingerprint = _sha(questions[i])
        family = _sha(normalize_stem(questions[root]))
        eligible[root] = dict(gsm8k_split="train", row_index=i, family_id=family,
                              problem_sha256=fingerprint, step_count=len(truth["solution_steps"]))
        if _wrong_attempt(truth, fingerprint) is not None:
            gate_ready.add(root)

    # A seeded hash permutation is stable across PRNG implementations.
    order = sorted(eligible, key=lambda r: _sha(f"{seed}:{eligible[r]['family_id']}"))
    stats.update(eligible_families=len(order), gate_compatible_families=len(gate_ready))
    gate = "fresh_student_gate"
    reserved = [r for r in order if r in gate_ready][:SPLIT_COUNTS[gate]]
    if len(order) < sum(SPLIT_COUNTS.values()) or len(reserved) != SPLIT_COUNTS[gate]:
        raise ValueError("Insufficient eligible disjoint families")
    remaining = iter(r for r in order if r not in reserved)
    items = []
    for split, count in SPLIT_COUNTS.items():
        chosen = reserved if split == gate else [next(remaining) for _ in range(count)]
        for root in chosen:
            items.append(dict(eligible[root], split=split, seed=seed,
                              sealed_for_full_scale=split in SEALED_SPLITS))
    return dict(version=2, seed=seed, counts=dict(SPLIT_COUNTS), stats=dict(stats), items=items)


def load_manifest(manifest_path) -> dict:
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    items = manifest["items"]
    if manifest["version"] != 2 or manifest["counts"] != SPLIT_COUNTS or \
            Counter(r["split"] for r in items) != SPLIT_COUNTS:
        raise ValueError("Unexpected manifest version or split counts")
    for item in items:
        if (set(item) != _FIELDS or item["gsm8k_split"] != "train"
                or type(item["row_index"]) is not int or item["row_index"] < 0
                or type(item["step_count"]) is not int or item["step_count"] < 3
                or item["seed"] != manifest["seed"]
                or item["sealed_for_full_scale"] is not (item["split"] in SEALED_SPLITS)
                or not re.fullmatch("[a-f0-9]{64}", item["family_id"])
                or not re.fullmatch("[a-f0-9]{64}", item["problem_sha256"])):
            raise ValueError("Invalid manifest item")
    for key in ("family_id", "row_index", "problem_sha256"):
        if len({r[key] for r in items}) != len(items):
            raise ValueError(f"Repeated {key}")
    return manifest


def _synthetic(item):
    i = item["row_index"]
    bags, size = 4 + i // 17, 3 + i % 17
    extras = [2 + (i + j) % 7 for j in range(item["step_count"] - 1)]
    question = (f"I have {bags} bags of {size} beads each. " +
                " ".join(f"I receive {x} more beads." for x in extras) +
                " How many beads do I now have?")
    value = bags * size
    steps = [f"{bags}*{size}={value}"]
    for x in extras:
        steps.append(f"{value}+{x}={value+x}")
        value += x
    return question, {"gold_int": value, "solution_steps": steps}


def project_public_problem(item: dict) -> dict:
    """Copy only scalar, answer-free problem metadata for runtime consumers."""
    if not isinstance(item, dict):
        raise TypeError("Expected a problem dictionary")
    public = {}
    for key in ("problem_id", "family_id", "split", "problem", "step_count",
                "problem_sha256", "row_index"):
        if key in item:
            expected = int if key in ("step_count", "row_index") else str
            if type(item[key]) is not expected:
                raise ValueError(f"Invalid public field: {key}")
            public[key] = item[key]
    split = public.get("split")
    sealed = item.get("sealed", item.get("sealed_for_full_scale", False))
    gate = item.get("gate_eligible", split == "fresh_student_gate")
    if type(sealed) is not bool or type(gate) is not bool:
        raise ValueError("Expected boolean problem flags")
    public["sealed"] = sealed or split in SEALED_SPLITS
    public["gate_eligible"] = gate
    return public


def load_split_problems(manifest_path, split, gsm8k_train_path=None,
                        synthetic_smoke=False, allow_sealed=False, *, limit=None, exclude_positions=()) -> list[dict]:
    """Hydrate locally for offline evaluation. Keep offline_truth_only out of prompts."""
    if split not in SPLIT_COUNTS:
        raise ValueError(f"Unknown split: {split}")
    if split in SEALED_SPLITS and allow_sealed is not True:
        raise PermissionError(f"Sealed split: {split}")
    items = [r for r in load_manifest(manifest_path)["items"] if r["split"] == split]
    # Select on manifest metadata before opening or decoding any source rows.
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("Expected a nonnegative split limit")
    items = [r for i, r in enumerate(items[:limit]) if i not in exclude_positions]
    if not items:
        return []
    if not synthetic_smoke:
        if gsm8k_train_path is not None:
            needed = {r["row_index"] for r in items}
            source = {}
            # Preserve physical row indices without decoding other splits.
            with Path(gsm8k_train_path).open("rb") as stream:
                for i, line in enumerate(stream):
                    if i in needed:
                        source[i] = json.loads(line)
                        if len(source) == len(needed):
                            break
        else:
            from datasets import load_dataset
            source = load_dataset("openai/gsm8k", "main", split="train")
    problems = []
    for item in items:
        i = item["row_index"]
        if synthetic_smoke:
            question, truth = _synthetic(item)
            pid = f"synthetic:{i}"
        else:
            pid = f"train:{i}"
            try:
                row = source[i]
            except (IndexError, KeyError) as exc:
                raise ValueError(f"Missing source row {pid}") from exc
            question = row["question"]
            if _sha(question) != item["problem_sha256"]:
                raise ValueError(f"Problem SHA-256 mismatch at {pid}")
            truth = _parse_solution(row["answer"])
            if not truth or len(truth["solution_steps"]) != item["step_count"]:
                raise ValueError(f"Invalid calculation trace at {pid}")
        result = dict(item, problem_id=pid, problem=question, question=question,
                      problem_sha256=_sha(question), offline_truth_only=truth)
        if split == "fresh_student_gate":
            attempt = _wrong_attempt(truth, result["problem_sha256"])
            if not attempt:
                raise ValueError(f"No safe perturbation at {pid}")
            result.update(wrong_attempt=attempt, prompts=dict(_GATE_PROMPTS))
        problems.append(result)
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("train", "test", "registry", "quarantine", "biprm", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    manifest = build_manifest(args.train, args.test, args.registry, args.quarantine,
                              args.biprm, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k != "items"}, sort_keys=True))


if __name__ == "__main__":
    main()
