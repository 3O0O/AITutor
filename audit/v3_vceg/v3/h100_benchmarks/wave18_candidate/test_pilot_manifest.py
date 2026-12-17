"""Rebuild the paired draw without results, then exercise the release cache loader."""
from collections import Counter
from contextlib import closing
import hashlib
import json
import sqlite3

import pytest

from . import manifest as m


@pytest.fixture(scope="module")
def source():
    return m.dialogues(m.HERE.parents[4] / "third_party/MathTutorBench/datasets")


def test_exact_selection_rebuild_and_masks(source):
    from phase1_masks import load_masks

    doc = m.load_manifest()
    assert m.serialize(m.build_manifest()) == m.PATH.read_bytes()
    rows = doc["rows"]
    assert Counter((r["task"], r["difficulty"]) for r in rows) == {
        (task, diff): 32 for task in ["scaffolding", "pedagogy"] for diff in ["normal", "hard"]}
    masks = load_masks()
    assert len({r["key"] for r in rows}) == len(rows) == 128
    assert all(r["masks"] == masks[r["key"]] for r in rows)
    assert doc["overlap"] == dict(complete_excluded=83, prefix_excluded=63, known_unseen=4,
                                  replay_178=21, missing_stem=0)
    assert doc["overlap"] == m.counts(rows)
    assert all(m.canonical(source[r["key"]]["problem"]) for r in rows)
    assert all(r["rank_sha256"] == hashlib.sha256(
        ("wave18-pilot128-v1/" + r["key"]).encode()).hexdigest() for r in rows)
    assert rows == sorted(rows, key=lambda r: r["rank_sha256"])


def test_exclude_all_variants_of_exposed_stems(source):
    doc = m.load_manifest()
    groups, prefix, _ = m.exclusions(source)
    stem = {k: m.canonical(r["problem"]) for k, r in source.items()}
    chosen = {stem[r["key"]] for r in doc["rows"]}
    assert chosen.isdisjoint(set().union(*groups.values()))
    assert {stem[m.key(k)] for k in
            "Sg10 Sg12 Sh4 Sh5 Sh7 Ph170 Sh215 Pg373 Sg612".split()}.isdisjoint(chosen)
    assert len(groups["prefix_edited"]) == 9
    assert len(groups["mtb_discrepancies_fixtures"]) == 20
    assert len(groups["public_stem_inspection"]) == 103
    assert all(v["overlap"] == 0 for v in doc["dev_sources"].values())
    assert len(prefix) == 919
    assert m.canonical(" \t＄3,000  A\nB ") == "$3,000 a b"


def test_minimum_legacy_overlap_within_quotas(source):
    doc = m.load_manifest()
    groups, prefix, _ = m.exclusions(source)
    stem = {k: m.canonical(r["problem"]) for k, r in source.items()}
    prior = {stem[k] for k in prefix}
    dev = set().union(*groups.values())
    for task in m.STRATA.values():
        available = {k for k in source if k.startswith(task + "/") and stem[k] and stem[k] not in dev}
        selected = {r["key"] for r in doc["rows"] if r["key"].startswith(task + "/")}
        assert len(selected & prefix) == max(0, 32 - len(available - prefix))
        assert sum(stem[k] in prior for k in selected) == max(
            0, 32 - sum(stem[k] not in prior for k in available))
    assert sum(r["prefix_919_key"] for r in doc["rows"]) == 9
    assert sum(r["prefix_919_stem"] for r in doc["rows"]) == 28


def test_manifest_edit_is_rejected(tmp_path):
    doc = m.load_manifest()
    doc["rows"].reverse()
    changed = tmp_path / "pilot128_manifest.json"
    changed.write_bytes(m.serialize(doc))
    with pytest.raises(ValueError, match="digest"):
        m.load_manifest(changed)


def synthetic_cache(root, model, monkeypatch, source, fault=""):
    """Bind a full-key mock table to a test-only digest. Only pilot rows need contents."""
    folder = root / "outputs/mtb" / model / "direct"
    folder.mkdir(parents=True)
    path = folder / "generations.sqlite"
    (folder / "complete.json").write_text(json.dumps(dict(rows=10602, model=model, arm="direct")))
    keys = [r["key"] for r in m.load_manifest()["rows"]]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE results(key TEXT PRIMARY KEY,prompt_sha TEXT,record TEXT)")
        db.executemany("INSERT INTO results VALUES(?,NULL,NULL)",
                       [(f"{t}/{i}",) for t, n in m.COUNTS.items() for i in range(n)])
        for i, k in enumerate(keys):
            row = source[k]
            history = [dict(turn, private="HIDDEN") for turn in row["dialog_history"][:-1]]
            context = dict(question=row["problem"], history=history, teacher="HIDDEN", solution="HIDDEN")
            record = dict(key=k, text="" if not i else "Unchanged. \t\n", target="HIDDEN",
                          raw="HIDDEN", score_context=context)
            if not i and fault == "identity":
                record["key"] = keys[1]
            if not i and fault == "context":
                context["question"] += " "
            db.execute("UPDATE results SET prompt_sha=?,record=? WHERE key=?",
                       ("a" * 64, json.dumps(record), k))
        if fault == "universe":
            db.execute("UPDATE results SET key='bad/1' WHERE key='problem_solving/2'")
    # The production seal and snapshot cannot be reused for a fixture.
    doc = m.load_manifest()
    monkeypatch.setattr(m, "load_manifest", lambda: doc)
    monkeypatch.setitem(m.DIRECT_SHA256, model, m.sha(path.read_bytes()))
    return path


@pytest.mark.parametrize("model", [m.Q, m.T])
def test_frozen_draft_projection_and_exact_bytes(tmp_path, monkeypatch, source, model):
    path = synthetic_cache(tmp_path, model, monkeypatch, source)
    original = path.read_bytes()
    records = m.load_direct(tmp_path, model)
    assert list(records) == [r["key"] for r in m.load_manifest()["rows"]]
    assert "HIDDEN" not in json.dumps(records)
    assert all(set(r) == {"key", "text", "prompt_sha", "history", "question"} for r in records.values())
    assert [r["text"] for r in records.values()] == [""] + ["Unchanged. \t\n"] * 127
    assert original == path.read_bytes() and not path.with_name(path.name + "-wal").exists()
    # Identical public fields permit direct loading, but the independent score join rejects gold drift.
    monkeypatch.setattr(m, "dialogues", lambda p: source)
    with pytest.raises(ValueError, match="scoring context mismatch"):
        m.load_score_records(tmp_path, model)
    path.write_bytes(original + b"X")
    with pytest.raises(ValueError, match="altered"):
        m.load_direct(tmp_path, model)


@pytest.mark.parametrize("fault", ["identity", "context", "universe"])
def test_invalid_direct_table_fails_closed(tmp_path, monkeypatch, source, fault):
    synthetic_cache(tmp_path, m.T, monkeypatch, source, fault)
    with pytest.raises(ValueError, match="context|universe"):
        m.load_direct(tmp_path, m.T)
