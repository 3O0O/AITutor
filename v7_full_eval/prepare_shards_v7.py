"""Locked V3 materialization. Requires duckdb 1.3.2 and the frozen v4 modules.

First freeze in a complete workspace requires private/gsm_hashes.json (hashes
only). --download on a public checkout reconstructs the rows from pinned HF
sources and the published registry, without needing historical runs. --verify
is offline and read-only. Historical exclusions are rederived when available;
public recovery verifies identical membership and bytes, not historical inputs.
"""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import groupby
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME.parent))
from v4_multiturn import prepare_data as a
from v4_multiturn.data import build_eedi as e, build_tm_bridge as tm
from protocol_v7 import CORE, MAIN, ABLATION, methods
from grading_v7 import extract_answer

SEED = "aitutor-v3-pyramid-320-160-100-v1"
REGISTRY = HOME / "registry/v3_shard_registry.json"
CHECKS = a.DATA / "validation_v42/checksums.json"
PIN = "c05ded2ae26f8cc66337d60980391253401d1b6b3048f4244a718db9a510303d"
REPAIR = ("NoRepair", "GenericRepair", "Full")
SOURCES = ("eedi", "tutormoments", "bridge")
require = a.require


def order(*parts):
    return a.sha("|".join(map(str, (SEED, *parts))))


def lines(rows):
    return "".join(a.dump(x)+"\n" for x in rows).encode()


def pinned(path, digest):
    raw = path.read_bytes()
    require(a.sha(raw) == digest, "Digest mismatch: " + path.name)
    return raw


def install(path, data, verify=False, public=False):
    """Never replace an existing file, including across concurrent builders."""
    require(not path.is_symlink(), "Symlink rejected")
    if path.exists() or verify:
        pinned(path, a.sha(data))
        return
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
            if public:
                tmp.chmod(0o644)
            try:
                os.link(tmp, path)
            except FileExistsError:
                pinned(path, a.sha(data))
        finally:
            tmp.unlink(missing_ok=True)


def obtain(path, repo, rev, name, digest, download):
    if path.exists() or not download:
        pinned(path, digest)
        return
    url = f"https://huggingface.co/datasets/{repo}/resolve/{rev}/{name}"
    data = subprocess.check_output(["curl", "--disable", "-fsSL", "--retry", "3",
                                    "--proto", "=https", "--proto-redir", "=https", url])
    require(a.sha(data) == digest, "Download checksum failed: " + name)
    install(path, data)


def test_pairs(private, download):
    import duckdb
    name = "test-00000-of-00001.parquet"
    path = private / "raw" / name
    obtain(path, a.REPO, a.REV, "data/"+name, a.PARQUET["test"], download)
    with duckdb.connect(":memory:", config={"threads": 1}) as db:
        result = db.execute("select * from read_parquet(?)", [str(path)])
        require(tuple(c[0] for c in result.description) == a.COLUMNS, "Test schema drift")
        rows = [dict(zip(a.COLUMNS, r)) for r in result.fetchall()]
    require(len(rows) == 500 and sum(bool(r["transfer_problem"]) for r in rows) == 494,
            "Unexpected official coverage")
    projected = lines(dict(row_idx=i, **dict(zip(a.TEXTS, a.hashes(r)))) for i, r in enumerate(rows))
    require(a.sha(projected) == a.PINS["test"], "Row fingerprint mismatch")
    ref = a.RAW / "test.jsonl"
    if ref.exists():
        require(projected == pinned(ref, a.PINS["test"]), "Local row cache drift")
    return rows


def b_sources(private, download):
    base = a.DATA / "track_b_raw"
    pins = {"eedi/"+k: v for k, v in e.SHA.items()}
    pins.update(tm.SHA)
    if all((base/k).is_file() for k in pins):
        root = base
    else:
        root = private / "raw/track_b_raw"
        for rel, digest in pins.items():
            source, name = rel.split("/", 1)
            repo, rev = {"eedi": (e.REPO, e.REVISION), **tm.REPOS}[source]
            if (base/rel).exists() and download and not (root/rel).exists():
                install(root/rel, pinned(base/rel, digest))
            obtain(root/rel, repo, rev, name, digest, download)
    e.RAW, tm.RAW = root/"eedi", root
    return pins


def historical(checks, rel):
    path = CHECKS.parent / rel
    pinned(path, checks[rel])
    return a.read(path)


def historical_stems(history):
    """Rehash only the frozen v3 input/run list, never reopen old model tasks."""
    texts = set()

    def visit(node):
        if isinstance(node, dict):
            for key, x in node.items():
                if key in (*a.TEXTS, "question") and x:
                    texts.add(x)
                visit(x)
        elif isinstance(node, list):
            for x in node:
                visit(x)
    for name, digest in history["files_sha256"].items():
        if not name.startswith("v3_control/"):
            continue
        path = a.ROOT / name
        pinned(path, digest)
        if path.suffix in (".json", ".jsonl") and path.name != "eduardo_test_index.json":
            visit(a.read(path))
    require(len(texts) == history["observed_distinct_texts"], "Incomplete prior stems")
    return texts


def historical_blocks(private, preliminary=False):
    checks = json.loads(pinned(CHECKS, PIN))
    for part in ("track_a", "track_b"):
        historical(checks, "../"+part+"/checksums.json")
    history = historical(checks, "../track_a/exclusion_audit.json")["history"]
    blocks = {k: a.Block() for k in ("train", "development", "v3_control", "sealed_140")}
    train = historical(checks, "../track_a_raw/train.jsonl")
    require(len(train) == 10000 and checks["../track_a_raw/train.jsonl"] == a.PINS["train"],
            "Unexpected train cache")
    # The official HF splits each restart their ordinal numbering at zero.
    for i, row in enumerate(train):
        blocks["train"].add(f"eduardo:train:{i}", a.hashes(row))
    for rel in ["../track_a/"+s+".jsonl" for s in a.SPLITS] + ["train_32_extra.jsonl"]:
        for row in historical(checks, rel):
            blocks["development"].add(row["source_id"], a.hashes(row))
    b_dev = historical(checks, "../track_b/pilot_32.jsonl")+historical(checks, "eedi_val_32.jsonl")
    for row in b_dev:
        blocks["development"].add(row["problem_id"], [a.fingerprints(row["problem_text"])])
    old = blocks["v3_control"]
    for i in history["train_ids"]:
        old.add(i, a.hashes(train[i]))
    for text in historical_stems(history):
        old.add(None, [a.fingerprints(text)])

    manifest = historical(checks, "../../../public_release_aitutor/v2_overnight/manifests/manifest_v2_500.json")
    sealed = {r["row_index"]: r for r in manifest["items"] if r["sealed_for_full_scale"]}
    require(len(sealed) == 140 and sorted(sealed) == history["sealed_rows"] and
            sorted(r["family_id"] for r in sealed.values()) == history["sealed_family_ids"],
            "Sealed index drift")
    # The earlier audit is a body-free ID and compact hash cross-check.
    audit = historical(checks, "../../../validation_story3/contract_v1/sealed_truth/gsm8k_audit.jsonl")
    compact = {r["problem_id"]: r["stem_hash"] for r in audit}
    ids = set(sealed) | set(history["gsm_ids"])
    if preliminary:
        for i in ids:
            block = blocks["sealed_140"] if i in sealed else old
            block.ids.add(i)
            block.views["compact"].add(compact[f"train:{i}"])
            if i in sealed:
                block.views["compact"].add(sealed[i]["family_id"])
        return blocks, b_dev, None
    hashes = a.read(private/"gsm_hashes.json")
    require(set(hashes) == set(map(str, ids)), "Incomplete GSM hash index")
    for i in ids:
        data = hashes[str(i)]
        views = data["views"]
        require(set(data) == {"sha256", "views"} and len(views) == 4 and
                all(re.fullmatch("[a-f0-9]{64}", x) for x in [*views, data["sha256"]]) and
                views[2] == compact[f"train:{i}"], "GSM fingerprint mismatch")
        if i in sealed:
            require(data["sha256"] == sealed[i]["problem_sha256"], "GSM index mismatch")
            blocks["sealed_140"].add(i, [views])
        if i in history["gsm_ids"]:
            old.add(i, [views])
    return blocks, b_dev, a.sha(a.dump(hashes))


def balanced(indices, rows):
    ids = sorted(indices, key=lambda i: (rows[i]["pre_solve_rate"], order("tie", i)))
    groups = [[] for _ in range(4)]
    for j, i in enumerate(ids):
        groups[4*j//len(ids)].append(i)
    for group in groups:
        group.sort(key=lambda i: order("quartile", i))
    return [(group[k], q) for k in range((len(ids)+3)//4)
            for q, group in enumerate(groups, 1) if k < len(group)]


def select_a(rows, blocks):
    deny, used, rejected, keep = a.Block(), a.Block(), Counter(), []
    for block in blocks.values():
        deny.merge(block)
    for i in sorted(range(len(rows)), key=lambda i: order("dedup", i)):
        row = rows[i]
        pair = a.hashes(row)
        reason = a.quality(row)
        if not reason:
            match = deny.collision(i, pair)
            if match:
                reason = "historical_"+match
            elif used.collision(i, pair):
                reason = "within_test_"+used.collision(i, pair)
        if reason:
            rejected[reason] += 1
            continue
        require(0 <= row["pre_solve_rate"] <= 1, "Missing upstream difficulty")
        used.add(i, pair)
        keep.append(i)
    overlap = {k: used.overlap(b) for k, b in blocks.items()}
    require(not any(any(x.values()) for x in overlap.values()), "Track A collision")
    return balanced(keep, rows), dict(excluded=dict(rejected), overlap=overlap,
                                      historical_sizes={k: b.counts() for k, b in blocks.items()})


# Preserve the v4.2 modality and role-length exclusions. Also reject image rows
# with captions: a caption alone is not a verified replacement for the image.
VISUAL = re.compile(r"image|diagram|pictured|graph|shown|chart|which|below|table |figure|"
                    r"options?|following|select |tick |circle the|choices?", re.I)
CONTEXT = re.compile(r"\b(?:image|diagram|illustration|picture|screenshot|graph|chart|"
                     r"options?|choices?|screen|photo|whiteboard)\b|https?://|\ufffd", re.I)


def boundary(d, seq):
    valid = [j for j in range(2, min(15, len(seq))) if seq[j-1][0] == "student"
             and seq[j][0] == "tutor" and len(seq[j-1][1].strip()) >= 6
             and all(t.strip() and not CONTEXT.search(t) for _, t in seq[:j])
             and any(role == "tutor" for role, _ in seq[:j])]
    return min(valid, key=lambda j: order("boundary", d, j), default=None)


def eedi_candidate(index, dialogs, stems, images, d):
    text = stems[d]
    if d in images or not text.strip() or len(text) > 450 or VISUAL.search(text) or CONTEXT.search(text):
        return None
    j = boundary(d, dialogs[d])
    if j is None:
        return None
    turns = [dict(role=role, content="\n".join(t for _, t in msgs))
             for role, msgs in groupby(dialogs[d][:j], key=lambda x: x[0])]
    ctx = dict(problem_text=text, dialogue_prefix=turns)
    row = dict(cutpoint_id=f"eedi:{d}:{j}", source_dataset="eedi",
               problem_id=index[d]["problem_id"], online_context=ctx, **ctx)
    a.check_visible(row)
    return row


def reserve_data(pins):
    index, dialogs, stems = e._read()
    _, held, _ = e._partition(index, dialogs, stems)
    images = {r["InterventionId"] for r in e._csv("dq-question-metadata.csv")
              if r["Label"] == "Question Image"}
    _, reserved, _ = tm.assemble()
    indices = dict(eedi=[index[d] for d in sorted(held, key=int)])
    candidates = {src: {} for src in SOURCES}
    for i, entry in enumerate(indices["eedi"]):
        row = eedi_candidate(index, dialogs, stems, images, entry["dialogue_id"])
        if row:
            candidates["eedi"][i] = row
    for src in SOURCES[1:]:
        data = sorted(((r, ix) for r, _, ix in reserved if r["source_dataset"] == src),
                      key=lambda item: item[1]["cutpoint_id"])
        indices[src] = [ix for _, ix in data]
        require(len(data) == 16, "Reserve count drift")
        for i, (row, _) in enumerate(data):
            a.check_visible(row)
            candidates[src][i] = row
    for src, rows in indices.items():
        name = src+"_stage4b_reserved.jsonl"
        require(a.sha(lines(rows)) == pins[src], "Reserve re-extraction drift")
        path = a.DATA / "track_b" / name
        if path.exists():
            pinned(path, pins[src])
    return candidates, dict(reserve_dialogues=len(held),
                            reserve_problems=len({index[d]["problem_id"] for d in held}),
                            eligible_dialogues=len(candidates["eedi"]),
                            eligible_problems=len({r["problem_id"] for r in candidates["eedi"].values()}))


def b_keys(row):
    src, cid, pid, text = (row[k] for k in ("source_dataset", "cutpoint_id", "problem_id", "problem_text"))
    keys = [("cut", cid), ("problem", src, pid), ("normalized", a.normal(text)),
            ("template", e._template(text))]
    if src == "eedi":
        keys.append(("dialogue", cid.split(":")[1]))
    return keys


def select_b(candidates, dev, blocks):
    seen, indices = set(), {}
    for row in dev:
        seen.update(b_keys(row))
    # Source-specific concrete IDs, prefixes, students and sessions for the
    # two curated panels are also checked by tm.assemble(). Empty letters-only
    # hashes do not identify a numeric-only exercise.
    templates, empty, rejected = [], 0, Counter()
    for src in ("tutormoments", "bridge", "eedi"):
        selected = []
        for i in sorted(candidates[src], key=lambda ix: order(src, ix)):
            row = candidates[src][i]
            keys = b_keys(row)
            text = row["problem_text"]
            pair = [a.fingerprints(text)]
            if src == "eedi":
                reason = next((k[0] for k in keys if k in seen), None)
                if not reason:
                    reason = next((name for name, b in blocks.items()
                                   if b.collision(row["problem_id"], pair)), None)
                if reason:
                    rejected[reason] += 1
                    continue
            else:
                require(not any(k in seen and k[0] != "template" for k in keys),
                        "Specialist panel ID or task overlap")
                templates.append(e._template(text))
                empty += pair[0][-1] == a.sha("")
            seen.update(keys)
            selected.append(i)
            if len(selected) == 240:
                break
        indices[src] = selected
    return indices, dict(excluded_dialogues=dict(rejected), curated_numeric_only=empty,
                         curated_repeated_templates=len(templates)-len(set(templates)))


def materialize_a(rows, order_a):
    require(len(order_a) >= 320 and order_a == balanced([i for i, _ in order_a], rows),
            "Insufficient or unbalanced Track A")
    seen, panel = a.Block(), []
    for rank, (i, quartile) in enumerate(order_a, 1):
        row = rows[i]
        sig = a.hashes(row)
        require(not a.quality(row) and not seen.collision(i, sig) and
                all(extract_answer(row[k]) is not None for k in ("answer", "transfer_answer")),
                "Invalid selected pair")
        seen.add(i, sig)
        identity = f"eduardo:test:{i}"
        online = dict(family_id=identity, problem=row["problem"])
        panel.append(dict(**online, online_input=online, source_id=i, answer=row["answer"],
                          transfer_problem=row["transfer_problem"], transfer_answer=row["transfer_answer"],
                          metadata=dict(rate_quartile=quartile, upstream_pass_rate=row["pre_solve_rate"]),
                          rank=rank, diagnostic=rank <= 80, methods=list(methods(rank) if rank <= 320 else CORE)))
    return panel, seen


def materialize_b(candidates, order_b, chosen_a):
    panel, seen, all_b = [], set(), a.Block()
    for src in SOURCES:
        ids = order_b[src]
        require((100 <= len(ids) <= 240 if src == "eedi" else len(ids) == 16)
                and ids == sorted(set(ids), key=lambda ix: order(src, ix)), "Invalid Track B membership")
        for rank, i in enumerate(ids, 1):
            row = candidates[src][i]
            sig = [a.fingerprints(row["problem_text"])]
            keys = b_keys(row)
            require(not any(k in seen and (k[0] != "template" or src == "eedi") for k in keys),
                    "Duplicate Track B identity")
            all_b.add(row["problem_id"], sig)
            seen.update(keys)
            panel.append(dict(source_dataset=src, cutpoint_id=row["cutpoint_id"],
                              problem_id=row["problem_id"], online_context=row["online_context"],
                              rank=rank, methods=list(methods(rank, "B", src == "eedi"))))
    overlap = all_b.overlap(chosen_a)
    require(not any(overlap.values()), "Cross-track overlap")
    return panel, overlap


def package(panel_a, panel_b, order_b):
    outputs, shards, stage2 = {}, {}, {}

    def add(name, rows, track, stage=1):
        directory = "shards" if stage == 1 else "stage2"
        rel = f"{directory}/{name}.jsonl"
        outputs[rel] = lines(rows)
        indices = ([row["source_id"] for row in rows] if track == "A" else
                   [dict(source=r["source_dataset"], index=order_b[r["source_dataset"]][r["rank"]-1])
                    for r in rows])
        counts = Counter(m for row in rows for m in row["methods"])
        item = dict(file=rel, sha256=a.sha(outputs[rel]), count=len(rows), track=track,
                    indices=indices, arms=dict(counts), stage=stage)
        (shards if stage == 1 else stage2)[name] = item

    for i in range(0, len(panel_a), 40):
        add("S"+str(1+i//40), panel_a[i:i+40], "A")
        if i >= 320:
            shards["S"+str(1+i//40)]["stage"] = 2
    for i in range(4):
        add("TB"+str(i+1), [r for r in panel_b if (r["rank"]-1) % 4 == i], "B")
    for key, subset, arms in (("Main160", panel_a[160:320], MAIN), ("Ablation60", panel_a[100:160], ABLATION),
                              ("Repair160", panel_a[:160], REPAIR), ("Nemo80", panel_a[:80], CORE),
                              ("Repeat40", panel_a[:40], CORE)):
        add(key, [dict(row, methods=list(arms)) for row in subset], "A", 2)
    return outputs, shards, stage2


def registry_bytes(reg):
    return (json.dumps(reg, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)+"\n").encode()


def verify_outputs(private, reg, preliminary=False):
    require(isinstance(reg, dict) and reg["seed"] == SEED, "Unknown registry")
    require(reg["verified"] is (not preliminary), "Audit status mismatch")
    for section in ("shards", "stage2"):
        for key, spec in reg[section].items():
            require(re.fullmatch(r"[A-Za-z0-9]+", key) and spec["file"] == f"{section}/{key}.jsonl",
                    "Unexpected manifest path")
            raw = pinned(private/spec["file"], spec["sha256"])
            require(len(raw.splitlines()) == spec["count"] == len(spec["indices"]), "Count mismatch")


def run(private, download=False, verify=False, public=False, preliminary=False):
    private = private.resolve()
    require(any(private.is_relative_to(HOME / base) for base in ("private", "runs")),
            "Private directory must remain in private or runs")
    target = private/"preliminary" if preliminary else private
    registry = target/"preliminary_registry.json" if preliminary else REGISTRY
    for sub in ("raw", "raw/track_b_raw", *(f"raw/track_b_raw/{s}" for s in SOURCES)):
        require((private/sub).resolve().is_relative_to(private), "External raw path")
    require(target.resolve().is_relative_to(private), "External preliminary path")
    for sub in ("shards", "stage2"):
        require((target/sub).resolve().is_relative_to(private), "External output path")
    if not verify:
        private.mkdir(mode=0o700, exist_ok=True, parents=True)
    public_preview = (REGISTRY.exists() and a.read(REGISTRY).get("verified") is False)
    if preliminary and not registry.exists() and public_preview:
        # Private replay of a clearly marked, non-production selection.
        old = a.read(REGISTRY)
    else:
        old = a.read(registry) if registry.exists() else None
    replacing = not preliminary and public_preview and not public and CHECKS.exists() and not verify
    if replacing:
        require(old and "pending" in old["audit"], "Unexpected staging state")
        prior_hash = a.sha(REGISTRY.read_bytes())
        old = None
    if verify:
        require(old is not None, "Registry missing")
        verify_outputs(target, old, preliminary)
    rows = test_pairs(private, download)
    raw_pins = b_sources(private, download)
    if CHECKS.exists() and not public:
        checks = json.loads(pinned(CHECKS, PIN))
        reserve_pins = {s: checks["../track_b/"+s+"_stage4b_reserved.jsonl"] for s in SOURCES}
        blocks, dev, gsm_sha = historical_blocks(private, preliminary)
        order_a, stats_a = select_a(rows, blocks)
        audit = dict(checks_sha256=PIN, gsm_fingerprints_sha256=gsm_sha, track_a=stats_a)
        audit["id_policy"] = "Official train/test ordinals are split-qualified. Prior and development numeric IDs also excluded by bare ordinal."
        if preliminary:
            audit["pending"] = "GSM hashes limited to IDs and compact stems. No production use."
            print(audit["pending"])
        else:
            print("Rechecking historical inputs and all five exclusion views")
    else:
        require(old is not None and old.get("verified") is (not preliminary),
                "New freeze requires the full historical audit inputs")
        reserve_pins = old["inputs"]["reserve_sha256"]
        audit = old["audit"]
        order_a = balanced(old["panels"]["A_full"], rows)
        print("Replaying frozen membership and shard digests only. Historical inputs were not re-audited.")
    candidates, stats_b = reserve_data(reserve_pins)
    panel_a, chosen_a = materialize_a(rows, order_a)
    if CHECKS.exists() and not public:
        order_b, counts = select_b(candidates, dev, {**blocks, "track_a": chosen_a})
        audit["track_b"] = {**counts, **stats_b}
        audit["track_b"]["eedi_requested"] = 240
        audit["track_b"]["eedi_shortfall"] = 240-len(order_b["eedi"])
        for src in SOURCES:
            merged = a.Block()
            for ix in order_b[src]:
                r = candidates[src][ix]
                merged.add(r["problem_id"], [a.fingerprints(r["problem_text"])])
            overlap = {k: merged.overlap(b) for k, b in blocks.items()}
            for name, counts in overlap.items():
                for k, n in counts.items():
                    require(not n or (src != "eedi" and k == "letters" and n == 1 and
                                      merged.views[k] & blocks[name].views[k] == {a.sha("")}),
                            "Track B exclusion drift")
            audit["track_b"][src+"_overlap"] = overlap
    else:
        order_b = {s: old["panels"][s] for s in SOURCES}
    panel_b, cross = materialize_b(candidates, order_b, chosen_a)
    outputs, shards, stage2 = package(panel_a, panel_b, order_b)
    a_ids = [i for i, _ in order_a]
    panels = dict(A_full=a_ids, diagnostic80=a_ids[:80], **{"A"+str(n): a_ids[:n] for n in (40,100,160,320)},
                  **order_b, eedi100=order_b["eedi"][:100])
    totals = dict(A_full=len(panel_a), A_stage1_trajectories=2*sum(len(r["methods"]) for r in panel_a[:320]),
                  A_stage2_trajectories=2*sum(sum(item["arms"].values()) for item in
                                             [*shards.values(), *stage2.values()] if item["stage"] == 2),
                  eedi=len(order_b["eedi"]), B_scenarios=len(panel_b),
                  B_stage1_replies=2*sum(len(r["methods"]) for r in panel_b))
    require(totals["A_stage1_trajectories"] == 4240 and
            totals["B_stage1_replies"] == 14*len(panel_b)+800, "Arm count mismatch")
    inputs = dict(test_repo=a.REPO, test_revision=a.REV, test_parquet_sha256=a.PARQUET["test"],
                  test_fingerprint_sha256=a.PINS["test"], train_sha256=a.PINS["train"],
                  b_sources=dict(eedi=[e.REPO, e.REVISION], **tm.REPOS),
                  raw_b_sha256=raw_pins, reserve_sha256=reserve_pins)
    reg = dict(seed=SEED, version=1, verified=not preliminary,
               indices="zero-based in test or per-source reserved registry",
               quartiles="pre_solve_rate ascending, SHA-256 tie-break, round robin by quartile",
               inputs=inputs, panels=panels, shards=shards, stage2=stage2,
               audit=audit, cross_track_overlap=cross, totals=totals)
    data = registry_bytes(reg)
    if old is not None:
        pinned(registry if registry.exists() else REGISTRY, a.sha(data))
    for rel, blob in outputs.items():
        install(target/rel, blob, verify=verify)
    if replacing:
        # Never overwrite a verified registry. Preserve the previous receipt.
        require(not audit.get("pending") and audit["gsm_fingerprints_sha256"], "Incomplete freeze")
        require((private/"preliminary").resolve().is_relative_to(private), "External preliminary path")
        install(private/"preliminary"/"earlier_registry.json", pinned(REGISTRY, prior_hash))
        with tempfile.NamedTemporaryFile(dir=REGISTRY.parent, delete=False) as temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        pinned(REGISTRY, prior_hash)
        Path(temp.name).replace(REGISTRY)
    else:
        install(registry, data, verify=verify, public=not preliminary)
    if preliminary and not verify and not REGISTRY.exists() and CHECKS.exists():
        install(REGISTRY, data, public=True)
    verify_outputs(target, reg, preliminary)
    print(a.dump(dict(**totals, registry_sha256=a.sha(data))))
    return reg


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir", type=Path, default=HOME/"private")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download", action="store_true")
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--replay-registry", action="store_true",
                        help="Reproduce published membership only, skip private history audit")
    parser.add_argument("--preliminary", action="store_true",
                        help="Isolated exploratory build without full GSM views. Never authorizes launch.")
    args = parser.parse_args()
    run(args.private_dir, args.download, args.verify, args.replay_registry, args.preliminary)
