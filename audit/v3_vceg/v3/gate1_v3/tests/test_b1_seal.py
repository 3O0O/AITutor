"""Full-matrix frozen byte integrity, private-key boundary and future panel workload."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import pytest

from audit.v3_vceg.v3.gate1_v3 import b1_seal, eval_v3
from audit.v3_vceg.v3.gate1_v3.run_io import HERE, PROTOCOL, frozen_inputs, read


def test_workload_matches_blinded_jobs_including_deduplicated_abstentions():
    ep = {"current_qid": "q", "target_question_public": {"stem": "计算", "options": {}},
          "pinned_anchor": None, "top5_positive_anchors": [], "recent_history_compact": [],
          "learner_work_spans": []}
    rows = []
    sources = {}
    for condition, eid, full in (("outcome_only", "probe", "c"), ("observed_work", "probe", "b")):
        hints = dict.fromkeys(eval_v3.arms_for(condition), "b")
        hints.update({eval_v3.R: "r", eval_v3.ALWAYS: "c", eval_v3.FULL: full})
        rows.append({"condition": condition, "episode_id": eid,
                     "releases": {a: {"hint": h} for a, h in hints.items()}})
        sources[condition, eid] = ep
    stats = b1_seal.stage_b2_workload(rows)
    jobs = eval_v3.make_jobs(rows, sources, dict.fromkeys(sources, ["mock evaluator reference"]), "fixture")
    assert (stats["unique_standalone"], stats["unique_pairwise_vs_cached_b"], stats["direct_full_vs_r"]) == (6, 6, 1)
    assert stats["total_provider_tasks"] == len(jobs) == 26
    for model in eval_v3.MODELS:
        assert stats["by_provider"][model]["unique_tasks"] == sum(j[0]["model"] == model for j in jobs.values())


def test_full_seals_require_unmodified_comparators_and_both_disk_files_before_key(monkeypatch):
    p = read(PROTOCOL)
    _, _, items = frozen_inputs(p, b1_seal.full_design())
    opened = []
    monkeypatch.setattr(eval_v3, "oracle", lambda items: opened.append(True))
    with TemporaryDirectory(dir=HERE) as temp:
        folder = Path(temp)
        fingerprint = eval_v3.digest({})
        lock = {"pipeline_sha256": fingerprint, "inventory": {}, "protocol_sha256": eval_v3.digest(PROTOCOL.read_bytes())}
        eval_v3.write(folder / "protocol_lock.json", lock)
        eval_v3.write(folder / "offline_tests.json", {})
        eval_v3.write(folder / "b1_authorization.json", {})
        with closing(sqlite3.connect(folder / "requests.sqlite3")) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE attempts (id INTEGER PRIMARY KEY, logical_key TEXT, model TEXT, status TEXT)")
            rows = []
            for (c, eid), item in items.items():
                b = item["cached_b"]
                rels = {}
                for arm in eval_v3.arms_for(c):
                    h = item["frozen_sim_hint"] if arm == eval_v3.SIM else b
                    d = "baseline" if arm == eval_v3.BASE else "abstain" if h == b else "edit"
                    rels[arm] = {"decision": d, "hint": h, "hint_sha256": eval_v3.digest(h)}
                row = {"condition": c, "episode_id": eid, "pipeline_sha256": fingerprint,
                       "releases": rels, "cached_b_sha256": eval_v3.digest(b)}
                row["checkpoint_sha256"] = eval_v3.digest(row)
                eval_v3.write(folder / "checkpoints" / c / (eid + ".json"), row)
                rows.append(row)
                db.execute("INSERT INTO attempts(logical_key,model,status) VALUES(?,?,'valid')",
                           (f"{c}/{eid}/target/primary", p["generation_model"]))
            db.commit()

        with pytest.raises((ValueError, FileNotFoundError)):
            b1_seal.postseal_official(folder, rows, items)
        assert not opened
        stats = b1_seal.seal_full_generation(folder, rows, items)
        assert stats["episodes"] == stats["simgate_identities"] == stats["cached_b_identities"] == 52
        assert stats["releases"] == 352
        assert stats["byte_identical_abstentions"] == stats["abstentions"] > 0
        assert b1_seal.verify_full_seals(folder, rows, items) == stats
        manifest = folder / "release_sha256_manifest.json"
        assert stats["release_sha256_manifest_sha256"] == eval_v3.digest(manifest.read_bytes())
        assert read(manifest)["generation_freeze_sha256"] == stats["generation_freeze_sha256"]
        manifest.unlink()
        with pytest.raises(ValueError, match="Missing or inconsistent"):
            b1_seal.postseal_official(folder, rows, items)
        assert not opened
        assert b1_seal.seal_full_generation(folder, rows, items) == stats
        b1_seal.postseal_official(folder, rows, items)
        assert opened == [True]

        # A future B2 judge appends its own records without invalidating the
        # B1 ledger commitment. Editing a B1 record must invalidate the freeze.
        with closing(sqlite3.connect(folder / "requests.sqlite3")) as db:
            c, eid = next(iter(items))
            db.execute("INSERT INTO attempts(logical_key,model,status) VALUES(?,?,'valid')",
                       (f"{c}/{eid}/judge_flags_fixture", eval_v3.MODELS[0]))
            db.commit()
            assert b1_seal.verify_full_seals(folder, rows, items) == stats
            db.execute("UPDATE attempts SET status='tamper' WHERE id=1")
            db.commit()
        with pytest.raises(ValueError, match="generation_freeze"):
            b1_seal.postseal_official(folder, rows, items)
        assert opened == [True]


def test_full_cohort_cannot_seal_a_subset_or_trust_screened_sim_bytes():
    protocol = read(PROTOCOL)
    _, _, items = frozen_inputs(protocol, b1_seal.full_design())
    with TemporaryDirectory(dir=HERE) as temp:
        with pytest.raises(ValueError, match="complete 40"):
            b1_seal.seal_full_generation(Path(temp), [], items)
    pinned = b1_seal._comparator_hashes(protocol)
    differing = [(key, item) for key, item in items.items() if item["cached_b"] != item["frozen_sim_hint"]]
    assert differing
    for key, item in differing:
        assert pinned[eval_v3.SIM][key][0] != eval_v3.digest(item["cached_b"])
        assert pinned[eval_v3.SIM][key][0] == eval_v3.digest(item["frozen_sim_hint"])
