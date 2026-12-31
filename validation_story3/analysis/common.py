"""Read-only adapters for Story 3's immutable H100 receipts and raw call ledgers."""
from collections import Counter
import hashlib
import json
import re
from pathlib import Path

CONTRACT = Path(__file__).resolve().parents[1] / "contract_v1"


def public(path):
    path = Path(path).resolve()
    if "sealed_truth" in path.parts:
        raise ValueError("Sealed inputs are forbidden")
    return path


def read_json(path):
    return json.loads(public(path).read_bytes())


def lines(path):
    with public(path).open("rb") as source:
        for i, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except (ValueError, UnicodeError) as exc:
                # The live ledger can end mid-write. Never recover an interior error.
                if line.endswith(b"\n"):
                    raise ValueError(f"{path} line {i} is damaged") from exc


def read_jsonl(path):
    return list(lines(path))


def read_e2_panel(path):
    """Immutable replay panels must be supplied as separate public inputs."""
    if path is None:
        return []
    path = public(path)
    # Unlike an active event log, an immutable panel must never have a torn tail.
    with path.open("rb") as source:
        return [json.loads(line) for line in source if line.strip()]


JUDGES = read_json(CONTRACT / "runtime_and_final_judge_matrix.json")["final_judges"]
FIELDS = read_json(CONTRACT / "event_and_label_schema.json")["enums"]["orthogonal_evidence"]


def write_report(out, stem, data, markdown):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stem}.json").write_text(
        json.dumps(data, allow_nan=False, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    (out / f"{stem}.md").write_text(markdown.rstrip() + "\n", encoding="utf8")


def event_index(root, ids):
    path = Path(root) / "events.jsonl"
    result = {}
    if ids and path.exists():
        for event in lines(path):
            key = event["event_id"]
            if key in ids:
                if key in result:
                    raise ValueError(f"{path} duplicate event {key}")
                result[key] = event
    return result


def _verify_blind(model, labels, root, binding, run):
    def tainted(row):
        return (any(row.get(k) for k in ("self_judge", "runtime", "runtime_label",
                                         "self_label", "non_blind", "mock_backend"))
                or any(row.get(k) is False for k in ("blind", "is_blind", "independent"))
                or any(row.get(k, model) != model for k in ("judge", "judge_model", "model_id"))
                or any(word in str(row.get(k, "")).lower()
                       for k in ("label_source", "judge_type", "source", "judge_role")
                       for word in ("self", "runtime", "nonblind", "non-blind", "non_blind")))

    if any(tainted(x) for x in (binding, run, run.get("config", {}))):
        raise ValueError("Independent blind H100 provenance required")
    events = event_index(root, {x.get("source_event") for x in labels})
    for row in labels:
        e = events.get(row.get("source_event"), {})
        if (tainted(row) or tainted(e) or e.get("model_id") != model
                or e.get("arm") != "bridge" or e.get("kind") != "bridge"
                or e.get("pool") != "E3A_branch" or e.get("role") != "system"
                or "H100" not in e.get("hardware_tag", "").upper()
                or any(e.get(k) != row[k] for k in ("dialogue_id", "family_id"))
                or ("run_id" in run and e.get("run_id") != run["run_id"])):
            raise ValueError("Missing independent blind H100 bridge call or self/runtime label")
        if row.get("vote") is not None:
            p = e.get("parsed") or {}
            if (not e.get("json_parse_ok") or e.get("think_leak") or e.get("finish_reason") != "stop"
                    or p.get("event") != row["vote"] or "first_turn" not in p
                    or p["first_turn"] != row.get("first_turn")):
                raise ValueError("Blind vote disagrees with its H100 source event")


def judge_rows(roots, task, diagnostics, strict=False):
    """Read committed shards only. A drained summary alone cannot validate label bytes."""
    seen = {}
    for path in roots:
        root = public(path)
        if not strict and not root.exists():
            diagnostics.append(f"Worker root {root.name} is unavailable. Snapshot is provisional.")
            continue
        if not root.is_dir():
            raise ValueError(f"Expected independent blind H100 worker root, got {path}")
        run = read_json(root / "run.json") if (root / "run.json").exists() else {}
        summary = read_json(root / "summary.json") if (root / "summary.json").exists() else {}
        if summary.get("status") != "drained":
            diagnostics.append(f"{root.name} has no drained summary. Snapshot is provisional.")
        if run.get("mock_backend"):
            diagnostics.append(f"{root.name} uses synthetic worker responses.")
        if strict and not (root / "shards").is_dir():
            raise ValueError(f"{root} has no independent blind judge shards")
        for shard in sorted((root / "shards").glob("*")):
            if not shard.is_dir():
                continue
            binding, receipt = shard / "input.json", shard / "complete.json"
            if not binding.exists() or not receipt.exists():
                diagnostics.append(f"Skipped uncommitted shard {shard.name}")
                continue
            try:
                spec = read_json(binding)
                if spec["task"] != task:
                    continue
                info = read_json(receipt)
                model = spec["model"]
                if model not in JUDGES or run.get("config", {}).get("model", model) != model:
                    raise ValueError("Unapproved judge. Independent blind H100 labels required")
                if any(info.get(k) != v for k, v in spec.items()):
                    raise ValueError("Input binding does not match receipt")
                raw = public(shard / "labels.jsonl").read_bytes()
                if hashlib.sha256(raw).hexdigest() != info["labels_sha256"]:
                    raise ValueError("Incomplete or modified labels")
                rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
                if len(rows) != info["outputs"] or len({r["event_id"] for r in rows}) != len(rows):
                    raise ValueError("Output count or unique identity mismatch")
                if strict:
                    _verify_blind(model, rows, root, info, run)
                shard_id, input_hash = spec["shard_id"], spec["sha256"]
                if (not isinstance(shard_id, str) or not shard_id.strip()
                        or not re.fullmatch("[0-9a-f]{64}", input_hash)):
                    raise ValueError("Invalid shard ID or input digest")
                key = model, shard_id
                fingerprint = input_hash, info["labels_sha256"]
                if key in seen:
                    if seen[key] != fingerprint:
                        raise ValueError("Conflicting shard copies")
                    continue
                seen[key] = fingerprint
            except (KeyError, ValueError, OSError, TypeError) as exc:
                if strict:
                    raise ValueError(f"Rejected blind judge shard {shard.name} ({exc})") from exc
                diagnostics.append(f"Excluded {shard.name} ({exc})")
                continue
            for row in rows:
                # Label payloads cannot override provenance bound by both receipts.
                row.update(shard_id=shard_id, input_sha256=input_hash)
                if task == "E1" and spec.get("pool"):
                    row["pool"] = spec["pool"]
                yield model, row, root
    if strict and not seen:
        raise ValueError(f"No independent blind H100 {task} receipts")


def agreement(a, b):
    """Confusion rows = first judge. Macro F1 uses the union of observed classes."""
    if len(a) != len(b):
        raise ValueError("Judge label counts differ")
    pairs = Counter(zip(a, b))
    x, y = Counter(a), Counter(b)
    labels = sorted(x.keys() | y.keys())
    n = len(a)
    correct = sum(pairs[k, k] for k in labels)
    expected = sum(x[k] * y[k] for k in labels)
    f1 = [2 * pairs[k, k] / (x[k] + y[k]) for k in labels]
    return dict(n=n, labels=labels, confusion_matrix=[[pairs[i, j] for j in labels] for i in labels],
                accuracy=correct / n if n else None, macro_f1=sum(f1) / len(f1) if f1 else None,
                kappa=(n * correct - expected) / (n * n - expected) if expected != n * n else None)


def gate4(rows):
    """Separate a raw change in source attribution from the stricter four-view test."""
    reasons, status = Counter(), Counter()
    valid = changed = invalid = necessary = attempts = clean = 0
    for row in rows:
        status[row["gate4"]] += 1
        if row.get("unresolved_reason"):
            reasons[row["unresolved_reason"]] += 1
        views = row.get("views")
        if not views:
            continue
        attempts += 1
        orig, deleted = (views.get(k, {}) for k in ("original_prefix", "drop_key_clue"))
        if row.get("locator_verified") and len(views) == 4 and all(
                v.get("coherent") and v.get("label") != "Unknown_label" for v in views.values()):
            clean += 1
            necessary += row["gate4"] == "necessary"
        def source(view):
            if view.get("coherent") and view.get("label") != "Unknown_label":
                return (view.get("evidence") or {}).get("provenance")
        if source(orig) is not None:
            valid += 1
            if source(deleted) is None:
                invalid += 1
            elif source(orig) != source(deleted):
                changed += 1
    return dict(status=dict(status), unresolved_reasons=dict(reasons), four_view_cases=attempts,
                clean=clean, necessary=necessary, necessity_rate=necessary / clean if clean else None,
                valid_originals=valid, provenance_changed=changed, invalidated=invalid,
                changed_or_invalidated_rate=(changed + invalid) / valid if valid else None)

