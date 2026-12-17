"""Synthetic tests of the scoring boundary, with no model imports or network."""
import copy
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

import phase1_score as scoring
from phase1_utility import LABELS, analyze, summarize, validate_pairs


def row(i, base=0, prompt=0, vceg=0, teacher=0, edit=True, change=True):
    return dict(key=f"scaffolding_generation/{i}", rowids={"receipt": i+1},
                changed=dict(vceg=edit, prompt_only=change), cached={
                    rm: dict(direct=base, prompt_only=prompt, vceg=vceg, teacher=teacher,
                             direct_clipped=0, vceg_clipped=0, prompt_only_clipped=0)
                    for rm in scoring.RMS})


def test_all_nine_transitions_include_teacher_ties():
    symbol = dict(W=3, T=2, L=1)
    rows = [row(i, symbol[t[0]], 2, symbol[t[-1]], 2) for i, t in enumerate(LABELS)]
    s = summarize(rows, "native", True)
    assert s["transitions"]["vceg"]["counts"] == dict.fromkeys(LABELS, 1)
    assert s["transitions"]["vceg"]["any_teacher_tie"] == 5
    assert s["arms"]["direct"]["mean_margin"] == 0
    assert s["arms"]["prompt_only"]["tie"] == 9
    assert s["transitions"]["prompt_only"]["delta_wins"] == -3
    assert s["arms"]["vceg"]["win_rate"] == 1/3


def test_assigned_effect_and_empty_cells():
    rows = [row(0, -1, 1, 1), row(1, 1, -1, 1, edit=False)]
    s = analyze(rows, True)["native"]
    assert s["edited/full"]["transitions"]["vceg"]["delta_pp"] == 100
    assert s["all/full"]["transitions"]["vceg"]["delta_pp"] == 50
    assert s["all/full"]["transitions"]["prompt_only"]["counts"]["W->L"] == 1
    assert s["pedagogy/full"]["arms"]["direct"]["win_rate"] is None
    assert "pedagogy/replay_178" not in s
    assert analyze(rows, False)["lrec"]["all/full"]["arms"].keys() == {"direct"}
    with pytest.raises(ValueError, match="keys"):
        analyze(rows + rows, True)
    rows[1]["cached"]["native"]["vceg"] = 0
    with pytest.raises(ValueError, match="fallback"):
        analyze(rows, True)


@pytest.mark.parametrize("bad", ["duplicate", "missing", "nan", "threshold"])
def test_invalid_cache_and_parity_rejected(tmp_path, bad):
    if bad == "duplicate":
        with pytest.raises(ValueError, match="duplicate"):
            scoring.unique([("a", 1), ("a", 1)])
    elif bad == "missing":
        path = tmp_path / "bad.sqlite"
        with sqlite3.connect(path) as db:
            db.execute("create table scores(key text primary key, a real, b real, clipped integer)")
            db.execute("insert into scores values('wrong', 1, 2, 0)")
        db.close()
        with pytest.raises(ValueError, match="key mismatch"):
            scoring.scores(path, ["expected"])
    else:
        with pytest.raises(ValueError, match="mismatch"):
            scoring.compare(1, float("nan") if bad == "nan" else 1.001, "row")


def test_actual_score_handoff_uses_only_changed_and_ten_probes(tmp_path, monkeypatch):
    rows = [row(i, -1, -1, -1, edit=i == 10, change=i % 2 == 0) for i in range(11)]
    for r in rows:
        for v in r["cached"].values():
            for k in ["prompt_only", "vceg", "prompt_only_clipped", "vceg_clipped"]:
                del v[k]
    plan = dict(n=11, rows=rows, files={}, sanity=[r["key"] for r in rows[:10]])
    records = {a: {r["key"]: {"key": r["key"]} for r in rows} for a in scoring.ARMS}
    calls = []

    def reward(data, dest, rm):
        calls.append((rm, dest.name, len(data)))
        with sqlite3.connect(dest / (rm+".sqlite")) as db:
            db.execute("create table scores(key text primary key, a real, b real, clipped integer)")
            db.executemany("insert into scores values(?, -1, 0, 0)", [(r["key"],) for r in data])
        db.close()

    monkeypatch.setattr(scoring, "OUT", tmp_path)
    monkeypatch.setattr(scoring, "production_hashes", lambda: {})
    monkeypatch.setenv("SLURM_JOB_ID", "fixture")
    monkeypatch.delenv("RM_DEADLINE", raising=False)
    monkeypatch.setitem(sys.modules, "score", SimpleNamespace(
        __file__=scoring.H / "score.py", P=scoring.P, reward=reward))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        __version__="fixture", cuda=SimpleNamespace(is_available=lambda: True, get_device_name=lambda: "fixture")))
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(__version__="fixture"))
    result = scoring.evaluate(copy.deepcopy(plan), records)
    path = tmp_path / "paired.json"
    path.write_text(json.dumps(result))
    assert validate_pairs(plan, tmp_path, "fixture") == result
    assert calls == [(rm, a, n) for rm in scoring.RMS for a, n in (("vceg", 11), ("prompt_only", 6))]
    result["rows"][0]["cached"]["native"]["prompt_only"] = 3
    path.write_text(json.dumps(result))
    with pytest.raises(ValueError, match="arm score"):
        validate_pairs(plan, tmp_path, "fixture")
