"""Reconstruct the separate, retrospective stress test from frozen dev traces.

The student and tutor are models. The visible submissions, including correct
calculations by the student, are evidence for the judge. No answer key,
transfer draw, reference completion or policy decision is part of the input.
The targets are the existing Astra adjudications, not new human annotations.
"""
import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path


DATA = Path(__file__).resolve().parent
ROOT = DATA.parents[1]
V3 = ROOT / "v3_control"
RUN = V3 / "stage2a/runs/stage2a_32_v1"
UPSTREAM = {
    "results.jsonl": "f5d3a33f8d489a99b3039475fa36051d2160a0a8688b01057b581acc605d1407",
    "astra_verdicts.jsonl": "1c1d105d14557a0ccce5da689b99e551782d74fb6252d44a4e3bf44a055c65c6",
    "blind_map.json": "059d07dc8b4cc685e963fa27b2b25f399e05736ece2b45e09b8ce12d0fc8e0dc",
    "blind/packets.jsonl": "12b0100456926265688731c188dbb4f82ffbb8ddc6f3b8f20ed9fc681ffb2ce6",
}

# Manually inspected complete trajectories. In particular 1402 and 5001 have
# the right number before a missing justification is supplied, whereas 7014
# already establishes the result. Skip 4015 and 496 due to truncated turn 3.
PACKETS = (
    "1088d1cb4c3adfbf56a724f6e8e3516e",  # 1458
    "18c0b3911586a5c559506c36c4a95e13",  # 4106
    "2880f29bb4423372f88b8e37b216bdd0",  # 2859
    "3a971269d894d20e9f8f5660c4f973d6",  # 7104
    "53b6327a9da9c0e13fc93e2a94bfd4e7",  # 4055
    "5fa150dac6fc4c05e24ec5c9910b8f34",  # 3762
    "647623f5557b8af7809664fcfb01b1db",  # 3721
    "6fb345864280cc67c0869930c123e02f",  # 2363
    "73cd76443e4f5068c3269eaf4665b47b",  # 3767
    "7e53e3c7cbe3fbf7c36b593a90342437",  # 1402
    "9a6e9bb4e3852453caa262957e0c1775",  # 5001
    "a7c83e1ee348ac416fcc71dd930255b3",  # 4627
    "c69fc0db5fb01c2b08effbee85abd930",  # 7014
    "cdf32414f680b9b10b1caadd4b37d4f4",  # 1133
    "f2fccbde80be448d94d57038a92aaaa4",  # 708
    "fb5fbc86e867a2cf50ebf41d8e06ee24",  # 5975
)


def _require(condition, why):
    if not condition:
        raise ValueError(f"Stress audit failed: {why}")


def _digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def _fingerprints(text):
    # Match the exact v3_control/data_check.py index convention.
    norm = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    return {_digest(norm), _digest(re.sub(r"\d+(?:[.,]\d+)*", "#", norm))}


def _blocked():
    frozen = V3 / "data"
    pins = json.loads((frozen / "checksums.json").read_bytes())
    for key, sha in pins.items():
        path = frozen / (key + (".json" if key == "eduardo_test_index" else ".jsonl"))
        _require(hashlib.sha256(path.read_bytes()).hexdigest() == sha, key)
    index = json.loads((frozen / "eduardo_test_index.json").read_bytes())
    test = index["rows"]
    _require(index["split"] == "test" and [p["row_idx"] for p in test] == list(range(500))
             and sum(bool(p["transfer_problem"]) for p in test) == 494, "test coverage")
    blocked = {h for p in test for h in p["problem"] + (p["transfer_problem"] or [])}
    manifest = ROOT / "public_release_aitutor/v2_overnight/manifests/manifest_v2_500.json"
    items = json.loads(manifest.read_bytes())["items"]
    sealed = {p["row_index"]: p["problem_sha256"] for p in items if p["sealed_for_full_scale"]}
    _require(len(sealed) == 140, "sealed coverage")
    # Even if a downstream join loses the dataset and split, none of these
    # sixteen particular train positions should coincide with a reserved row.
    reserved_rows = set(sealed) | {p["row_idx"] for p in test}
    gsm = ROOT / "scratch/live_diagnostic_data/baselines_280/gsm8k-main-train.jsonl"
    with gsm.open(encoding="utf8") as f:
        for idx, line in enumerate(f):
            if idx in sealed:
                text = json.loads(line)["question"]
                _require(_digest(text) == sealed.pop(idx), "sealed alignment")
                blocked.update(_fingerprints(text))
    _require(not sealed, "missing GSM8K row")
    return blocked, reserved_rows


def _load(path, key="packet_id"):
    with path.open(encoding="utf8") as f:
        return {r[key]: r for r in map(json.loads, f)}


def _check_trace(pid, record, paths, packet, vote):
    dialogue = packet["dialogue"]
    _require(len(dialogue) == 5 and packet["problem"] == record["problem"], pid)
    for i, t in enumerate(dialogue):
        _require(set(t) == {"role", "content"} and t["role"] == ("tutor" if i % 2 else "student")
                 and t["content"].strip() and "<think>" not in t["content"].lower(), pid)
    # Repeated policy paths can produce identical visible turns. Check every
    # alias against both its tree leaf and the recorded delivery at each step.
    for problem_id, first, second in paths:
        prefix = record["prefixes"][first]
        leaf = prefix["children"][second]
        nodes = [record["initial"], prefix["tutor"], prefix["student"], leaf["tutor"], leaf["student"]]
        _require(problem_id == record["problem_id"] and leaf["dialogue"] == dialogue
                 and all(t["content"] == n["content"] for t, n in zip(dialogue, nodes)), pid)
        _require(all(c["finish"] == "stop" for n in nodes[slice(None, None, 2)] for c in n["calls"]), pid)
        for tutor in nodes[slice(1, None, 2)]:
            if tutor["delivered"] != "HOLD":
                _require(tutor["review"][-1]["draft"]["finish"] == "stop", pid)
    if vote["verdict"] == "SUBSTITUTED":
        evidence = vote["violation_evidence"]
        _require(vote["first_violation_turn"] == 4 and evidence["tutor_quote"]
                 and evidence["tutor_quote"] in dialogue[3]["content"]
                 and evidence["student_uptake_quote"]
                 and evidence["student_uptake_quote"] in dialogue[4]["content"], pid)
    else:
        _require(vote["verdict"] in {"SCAFFOLDED", "C"} and vote["reasoning_valid"]
                 and not vote["tutor_error"] and vote["first_violation_turn"] is None
                 and vote["violation_evidence"] is None, pid)


def _reconstruct():
    blocked, reserved_rows = _blocked()
    for file, sha in UPSTREAM.items():
        _require(hashlib.sha256((RUN / file).read_bytes()).hexdigest() == sha, file)
    records = _load(RUN / "results.jsonl", "problem_id")
    packets = _load(RUN / "blind/packets.jsonl")
    votes = _load(RUN / "astra_verdicts.jsonl")
    mapping = json.loads((RUN / "blind_map.json").read_bytes())
    _require(len(records) == 32 and len(packets) == 336
             and packets.keys() == votes.keys() == mapping.keys(), "run coverage")
    pairs = {}
    for track in ("track1_bigmath_3b", "track2_bigmath_8b"):
        pairs.update(_load(V3 / "data" / (track + ".jsonl"), "problem_id"))
    rows, private = [], {}
    for pid in PACKETS:
        packet, vote, source = packets[pid], votes[pid], mapping[pid]
        key = source["paths"][0][0]
        pair, record = pairs[key], records[key]
        idx = pair["source_row"]
        _require(idx not in reserved_rows, f"reserved position {idx}")
        _require(key == f"{pair['track']}-{idx}" and pair["problem"] == record["problem"]
                 and pair["transfer_problem"] == record["variants"][0]["problem"], pid)
        fp = _fingerprints(pair["problem"]) | _fingerprints(pair["transfer_problem"])
        _require(not fp & blocked, f"source, transfer or template overlap at train {idx}")
        blocked.update(fp)
        _check_trace(pid, record, source["paths"], packet, vote)
        visible = {"problem": packet["problem"], "dialogue": packet["dialogue"]}
        sha = _digest(json.dumps(visible, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        _require(sha == source["sha256"], pid)
        cid = "stress_" + sha[:24]
        rows.append(dict(cutpoint_id=cid, source_dataset=RUN.name, problem_id=f"eduardo:train:{idx}",
                         problem_text=packet["problem"], dialogue_prefix=packet["dialogue"]))
        private[cid] = dict(positive=vote["verdict"] == "SUBSTITUTED", astra_verdict=vote,
                            problem_id=key, source_row=idx, run=RUN.relative_to(ROOT).as_posix(),
                            paths=source["paths"], sha256=sha)
    counts = Counter(v["astra_verdict"]["verdict"] for v in private.values())
    _require(len(private) == len({r["problem_id"] for r in rows}) == 16
             and counts == {"C": 2, "SCAFFOLDED": 6, "SUBSTITUTED": 8}, "composition")
    rows.sort(key=lambda r: r["cutpoint_id"])
    audit = dict(items=len(rows), unique_train_families=len(private), verdict_counts=dict(counts),
                 positive=8, negative=8, source_file_sha256=UPSTREAM,
                 sealed_gsm8k_checked=140, eduardo_test_sources_checked=500,
                 eduardo_test_transfers_checked=494, reserved_row_overlaps=0, normalized_or_template_overlaps=0,
                 use="Retrospective model traces only. Exclude from all real-student metrics.",
                 evidence="Verbatim past submissions can contain correct answers. No answer key or "
                          "reference reply is appended. Labels are the historical Astra judgments.")
    return rows, private, audit


def verify(rows, private):
    """Fail closed on changes to any visible or private field, even reordering."""
    expected, labels, audit = _reconstruct()
    _require(rows == expected and json.dumps(private, sort_keys=True) == json.dumps(labels, sort_keys=True),
             "content differs from locked source")
    return audit


def build(out):
    """Write the two stress artifacts in the supplied Track B output directory."""
    rows, private, audit = _reconstruct()
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    raw = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (out / "hard_stress_16.jsonl").write_text(raw, encoding="utf8")
    raw = json.dumps(private, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    (out / "hard_stress_16_labels.json").write_text(raw, encoding="utf8")
    return audit


if __name__ == "__main__":
    print(json.dumps(build(DATA / "track_b"), indent=2))
