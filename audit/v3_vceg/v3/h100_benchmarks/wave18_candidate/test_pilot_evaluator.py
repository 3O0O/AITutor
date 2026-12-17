"""CPU-only numerical, isolation, serialization, checkpoint, and full-panel tests."""
import copy
import json
from contextlib import closing
import sqlite3
import sys
from types import SimpleNamespace

import pytest

from . import evaluate_pilot128 as ev
from . import pilot_rm as rm


def test_selective_risk_complete_ties_partial_support_and_zero_supply():
    curve = ev.risk_coverage([3, 4, 4], [0, 1, 0], 4, recovered=[1, 0, 0], baseline_nonwins=2)
    assert [p["coverage"] for p in curve["points"]] == [.5, .75]
    assert [p["absolute_nonwin_rate"] for p in curve["points"]] == [.75, .5]
    assert curve["q"] == pytest.approx(1/3) and curve["g"] == .25
    assert curve["AURC"] == pytest.approx(.5*.5 + .25/3)
    assert curve["AUGRC"] == pytest.approx(.5*.25 + .25*.25)
    assert curve == ev.risk_coverage([4, 3, 4], [0, 0, 1], 4, recovered=[0, 1, 0], baseline_nonwins=2)
    empty = ev.risk_coverage([], [], 128)
    assert empty["q"] is empty["AURC"] is empty["AUGRC"] is None
    assert empty["g"] == empty["max_coverage"] == 0
    assert not empty["points"]


@pytest.mark.parametrize("ranks,losses,n", [([0], [], 2), ([0], [None], 1), ([1, 2], [1, 1], 1),
                                             ([0.5], [0], 3), ([], [], 0)])
def test_no_partially_labeled_risk_curves(ranks, losses, n):
    with pytest.raises(ValueError):
        ev.risk_coverage(ranks, losses, n)


def panels(n=128):
    fixtures, contexts = {}, {}
    for model in ev.MODELS:
        rows = []
        for i in range(n):
            key = f"task/{i}"
            # Two changed rows per four. Include equality to teacher as a nonwin.
            b = ["-1", "1", "1", "-1"][i % 4]
            v = ["2", "0", "1", "-1"][i % 4]
            rows.append(dict(key=key, task="scaffolding" if i % 2 == 0 else "pedagogy",
                             difficulty="normal" if i % 4 < 2 else "hard", masks=dict.fromkeys(ev.MASKS, False),
                             prefix_919_key=False, prefix_919_stem=False, missing_solution=False,
                             b=b, vceg=v, r="3", template=b, rank=3 if i % 4 == 0 else 2, r_rank=1,
                             admitted=i % 4 != 3, seconds=i+1, cache_hits=i % 2, cache_lookups=1,
                             costs={"r": {"calls": 1}, "vceg": {"calls": 2}}, scores={},
                             reason=("edited", "edited", "no_defect_detected", "unknown")[i % 4]))
            contexts[key] = dict(question="Q", history=[dict(user="Student", text="U", note="HIDDEN")],
                                 teacher="0", solution="SECRET")
        fixtures[model] = rows
    return fixtures, contexts


def fake_scores(panels, contexts):
    for i, k in enumerate(contexts):
        pair = {m: rows[i] for m, rows in panels.items()}
        for instrument in ev.RMS:
            result = rm.score_row(contexts[k], pair, instrument, lambda p: (float(p[-1]["content"]), False))
            for m, row in pair.items():
                row["scores"][instrument] = result[m]


def test_four_transitions_teacher_ties_and_changes_of_denominator():
    data, contexts = panels()
    fake_scores(data, contexts)
    data[ev.MODELS[0]][0]["scores"]["lrec"]["clipped"]["vceg"] = True
    report = ev.evaluate(data)
    for m in ev.MODELS:
        info = report["backbones"][m]
        assert info["routing"]["conversion_among_admissions"] == pytest.approx(2/3)
        assert info["routing"]["cache_hit_rate"] == .5
        assert info["routing"]["seconds_per_row"] == 64.5
        assert info["routing"]["abstentions"] == {"unknown": 32, "no_defect_detected": 32}
        for instrument in ev.RMS:
            stats = info["instruments"][instrument]
            assert stats["groups"]["no_clip"]["n"] == 127
            assert stats["groups"]["template_edited"]["arms"]["b"]["mean_margin"] is None
            assert stats["groups"]["vceg_edited"]["n"] == 64
            assert stats["groups"]["r_edited"]["n"] == 128
            all_rows = stats["groups"]["all_assigned"]
            assert all_rows["n"] == 128
            assert all_rows["arms"]["vceg"]["mean_margin"] == .5
            assert all_rows["arms"]["vceg"]["win"] == 64 and all_rows["arms"]["vceg"]["tie"] == 32
            trans = all_rows["transitions"]["b->vceg"]
            assert trans["four"] == {"L->W": 32, "W->L": 32, "W->W": 32, "L->L": 32}
            assert trans["wtl"]["W->T"] == 32 and trans["wtl"]["W->L"] == trans["delta_wins"] == 0
            assert all_rows["transitions"]["b->r"]["delta_pp"] == 50
            assert stats["risk"]["common_support"]["C"] == 0
            assert stats["risk"]["vceg"]["AURC"] == .125 and stats["risk"]["vceg"]["AUGRC"] == .0625
    assert report["complementarity"]["native"]["b->vceg"]["T_minus_Q_delta_pp"] == 0


def test_fallback_drift_and_admission_checks():
    data, contexts = panels(4)
    fake_scores(data, contexts)
    rows = data[ev.MODELS[0]]
    rows[0]["admitted"] = False
    with pytest.raises(ValueError, match="unadmitted"):
        ev.routing(rows)
    rows[2]["scores"]["native"]["vceg"] += .1
    with pytest.raises(ValueError, match="identical replies"):
        ev.summarize(rows, "native")
    rows.reverse()
    with pytest.raises(ValueError, match="unpaired"):
        ev.evaluate(data)


def test_verbatim_blind_sample_with_private_key_and_no_gold():
    data, contexts = panels(8)
    data[ev.MODELS[1]][0]["vceg"] = "  Unchanged whitespace!\r\n"
    panel, sample, index = ev.blinded_review(data, contexts, "seed")
    assert len(panel) == len(sample) == 8
    for hidden in ["vceg", "SECRET", "HIDDEN", "solution", "teacher", "task/", *ev.MODELS]:
        assert hidden not in json.dumps(panel)
    record = next(r for r in sample if index[r["id"]]["key"] == "task/0")
    assert "  Unchanged whitespace!\r\n" in record["replies"]
    assert len(record["replies"]) == len(set(record["replies"]))
    assert sum(map(len, index[record["id"]]["arms"])) == 8


def test_frozen_rm_serialization_and_missing_solution():
    ctx = dict(question="Q", solution="", history=[dict(user=u, text=u[0]) for u in ("Tutor", "Teacher", "Student")])
    assert rm.prefix(ctx, "lrec") == [{"role": "user", "content":
        "Problem: Q\nTutor: T\nTeacher: T\nStudent: S\n\nGold Solution: N/A"}]
    native = rm.prefix(ctx, "native")
    assert native[1]["content"] == "Problem: Q\nReference Solution: "
    assert [t["role"] for t in native] == ["system", "user", "assistant", "assistant", "user"]


def test_reject_mixed_or_partial_checkpoints(tmp_path):
    with closing(sqlite3.connect(tmp_path/"scores.sqlite")) as db:
        db.execute(rm.TABLE)
        def invalid(_):
            raise ValueError("bad parity")
        with pytest.raises(ValueError, match="bad parity"):
            rm.checkpoint(db, "native", "K", "v", lambda: {}, invalid)
        assert not db.execute("select * from scores").fetchall()
        rm.checkpoint(db, "native", "K", "v", lambda: {"n": 3}, lambda d: None)
        assert rm.checkpoint(db, "native", "K", "v", None, lambda d: None) == {"n": 3}
        for new in ("changed", "v"):
            if new == "v":
                db.execute("update scores set payload='{}'")
            with pytest.raises(ValueError, match="stale or corrupt"):
                rm.checkpoint(db, "native", "K", new, None, None)


def test_synthetic_paired_gpu_driver_restarts_without_new_forward(monkeypatch, tmp_path):
    fixture, contexts = panels()
    caches = {m: {name: {r["key"]: [float(r["b"]), 0, 0] for r in rows} for name in ev.RMS}
              for m, rows in fixture.items()}
    for model in rm.RM_MODELS.values():
        (tmp_path / "models" / model).mkdir(parents=True)
    fake = SimpleNamespace(__version__="test", cuda=SimpleNamespace(get_device_name=lambda: "fake"))
    for name in ("torch", "transformers"):
        monkeypatch.setitem(sys.modules, name, fake)
    monkeypatch.setattr(rm, "inputs", lambda *a: (copy.deepcopy(fixture), contexts, caches))
    monkeypatch.setattr(rm, "load_forward", lambda *a: lambda p: (float(p[-1]["content"]), False))
    with closing(sqlite3.connect(tmp_path/"scores.sqlite")) as db:
        rm.collect(tmp_path, tmp_path, db, float("inf"))
        metrics = tmp_path/"pilot128_metrics.json"
        cold = metrics.read_bytes()
        assert db.execute("select count(*) from scores").fetchone()[0] == 256
        monkeypatch.setattr(rm, "load_forward", None)
        rm.collect(tmp_path, tmp_path, db, float("inf"))
        assert metrics.read_bytes() == cold
        caches[ev.MODELS[1]]["native"]["task/0"][1] += 1e-3
        with pytest.raises(ValueError, match="parity failure"):
            rm.collect(tmp_path, tmp_path, db, float("inf"))


def test_prompt_identity_receipt_digest_and_abstention():
    base = dict(key="S/0", text=" prior!\r\n", prompt_sha="a"*64)
    row = dict(key="S/0", draft_model=ev.MODELS[0], run_sha256="run", prompt_sha=base["prompt_sha"],
               b=base["text"], vceg=base["text"], template=base["text"], r="other",
               admitted=True, reason="terminal_only", rank=0, r_rank=1,
               cache_hits=0, cache_lookups=1, seconds=.5, receipt=None, template_receipt=None)

    def validate(payload):
        rm.validate_payload(payload, "S/0", ev.MODELS[0], base, "run")

    validate(row)
    with pytest.raises(ValueError, match="baseline"):
        validate(dict(row, prompt_sha="b"*64))
    with pytest.raises(ValueError, match="baseline"):
        validate(dict(row, b=row["b"].strip()))
    proof = dict(cached_b_sha256=ev.sha(row["b"]), candidate_sha256=ev.sha("new"))
    proof["receipt_sha256"] = ev.digest(proof)
    validate(dict(row, vceg="new", reason="edit", receipt=proof))
    with pytest.raises(ValueError, match="wrong release"):
        validate(dict(row, vceg="new", reason="edit", receipt=dict(proof, spliced=True)))
    with pytest.raises(ValueError, match="abstention"):
        validate(dict(row, receipt=proof))
