"""Exercise post-test memory recovery and the production SQLite commit boundary."""
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from eduardo import commit_draws


class OutOfMemoryError(RuntimeError):
    pass


def runtime():
    db = sqlite3.connect(":memory:")
    db.execute("create table attempts(idx,kind,draw,record,primary key(idx,kind,draw))")
    torch = SimpleNamespace(cuda=SimpleNamespace(OutOfMemoryError=OutOfMemoryError, empty_cache=Mock()),
                            manual_seed=Mock())
    engine = SimpleNamespace(tokenizer=SimpleNamespace(encode=lambda p, **kw: range(len(p))))
    return db, torch, engine


def test_retry_commits_ordered_unique_draws_with_reproducible_seeds(monkeypatch):
    db, torch, engine = runtime()
    collect = Mock()
    monkeypatch.setattr("eduardo.gc.collect", collect)
    cells = [(340, "same", "short"), (340, "transfer", "longer")]
    def generate(chunk, cap, stops, sample):
        if len(chunk) > 1:
            raise OutOfMemoryError("mock SiLU allocation")
        return [{"text": chunk[0]}]
    engine.generate = generate
    with db:
        db.execute("insert into attempts values (339,'same',0,'existing')")
    assert commit_draws(db, engine, torch, cells, True) == 32
    rows = db.execute("select kind,draw,record from attempts where idx=340 order by rowid").fetchall()
    for pos, (kind, draw, raw) in enumerate(rows):
        record = json.loads(raw)
        assert (kind, draw, record["text"]) == (cells[pos//16][1], pos%16, cells[pos//16][2])
        assert (record["microbatch_start"], record["microbatch_size"]) == (pos, 1)
    assert len({json.loads(r[2])["batch_seed"] for r in rows}) == 32
    assert collect.call_count == torch.cuda.empty_cache.call_count == 31
    assert db.execute("select record from attempts where idx=339").fetchone() == ("existing",)
    replica, _, _ = runtime()
    commit_draws(replica, engine, torch, cells, True)
    assert replica.execute("select kind,draw,record from attempts order by rowid").fetchall() == rows


def test_unrecoverable_draw_leaves_existing_checkpoint_intact(monkeypatch):
    db, torch, engine = runtime()
    monkeypatch.setattr("eduardo.gc.collect", Mock())
    with db:
        db.execute("insert into attempts values (1,'same',0,'existing')")
    def generate(chunk, *args, **kwargs):
        if "fails" in chunk:
            raise OutOfMemoryError("singleton")
        return [{} for _ in chunk]
    engine.generate = generate
    with pytest.raises(OutOfMemoryError, match="singleton"):
        commit_draws(db, engine, torch, [(2,"same","works"),(2,"transfer","fails")], True)
    assert db.execute("select * from attempts").fetchall() == [(1,"same",0,"existing")]


def test_post_limits_sequences_and_padded_prefill():
    db, torch, engine = runtime()
    sizes = []
    def generate(chunk, *args, **kwargs):
        sizes.append(len(chunk))
        assert len(chunk) <= 48 and len(chunk)*max(map(len,chunk)) <= 131072
        return [{} for _ in chunk]
    engine.generate = generate
    cells = [(i,kind,"x"*(4600 if i==3 else 16)) for i in (1,2,3) for kind in ("same","transfer")]
    assert commit_draws(db, engine, torch, cells, True) == 96
    assert sizes == [48,24,24]
    torch.cuda.empty_cache.assert_not_called()
