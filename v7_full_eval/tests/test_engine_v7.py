"""Offline scheduler, replay, parity, recovery and durable accounting checks."""
import asyncio
import json
from pathlib import Path
import tempfile

import pytest

from engine_v7 import Engine, GenerationError, LLAMA, QWEN
from wal_v7 import WAL

E = "Eduardo-27b"
ENDPOINTS = {QWEN: ["http://localhost:9100/v1", "http://localhost:8100"],
             LLAMA: "http://localhost:9101/v1", E: "http://localhost:9102/v1"}
MSG = [{"role": "user", "content": "A π, é, $17 and 你好 test."}]


@pytest.fixture
def out():
    base = Path(__file__).resolve().parents[1] / "runs" / "tmp"
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as folder:
        yield Path(folder)


class Wire:
    def __init__(self, outcomes=()):
        self.calls, self.encodings = [], []
        self.outcomes = iter(outcomes)

    async def __call__(self, url, body):
        if url.endswith("/tokenize"):
            self.encodings.append((url, body))
            return dict(count=3, tokens=[2, 3, 4])
        self.calls.append((url, body))
        finish, text = next(self.outcomes, ("stop", "ok"))
        return dict(choices=[dict(finish_reason=finish, message=dict(content=text))],
                    usage=dict(prompt_tokens=3, completion_tokens=5, total_tokens=8,
                               prompt_tokens_details=dict(cached_tokens=2)))


def engine(out, wire, **kw):
    return Engine(out, ENDPOINTS, transport=wire, model_root=None, **kw)


def bind(e, policy="p", tutor=QWEN, turn=1, history=(), track="A"):
    return e.bind(policy=policy, family="a", history=history, turn=turn, tutor=tutor, track=track)


def test_dag_pool_sharing_and_divergence(out):
    async def check():
        wire = Wire()
        async with engine(out, wire) as e:
            async def pool(policy, track, history=()):
                call = bind(e, policy=policy, track=track, history=history)
                return await asyncio.gather(*(
                    call(r, MSG, slot=f"Native_{i}", temperature=t)
                    for r,t in (("draft", 1.), ("gate", 0.)) for i in range(5)))

            for track in ("A", "B"):
                rows = await asyncio.gather(*(pool(p, track) for p in ("v", "s", "g")))
                assert len({x.key for row in rows for x in row}) == 10
                assert len({x.seed for x in rows[0]}) == 10
            # The masked request text happens to coincide, the histories do not.
            branches = await asyncio.gather(*(pool(p, "A", [p]) for p in ("u","c")))
            assert len({x.key for row in branches for x in row}) == 20
            assert len(wire.calls) == 40
            assert len({url for url,_ in wire.calls}) == 1
            summary = e.summary()
            assert summary["logical_calls"] == 80 and summary["physical_calls"] == 40
            assert summary["logical_tokens"] == 640 and summary["physical_tokens"] == 320
            assert summary["cached_tokens"] == 80
            assert summary["by_policy"]["s"]["logical_calls"] == 20
            assert summary["by_role"]["gate"]["physical_calls"] == 20
    asyncio.run(check())


def test_shared_initialization_cross_tutor_and_crash_tail(out):
    async def once(wire):
        async with engine(out, wire) as e:
            async def trajectory(policy, tutor):
                call = bind(e, policy, tutor, turn=0)
                opening = await call("student", MSG, slot="opening", temperature=.6)
                cold = await asyncio.gather(*(
                    call("post_test", MSG, slot=f"cold:{i}", temperature=.6) for i in range(16)))
                return [opening.key] + [d.key for d in cold]
            keys = await e.run([lambda p=p,t=t: trajectory(p,t) for p in ("v","u") for t in (QWEN,E)])
            assert len(set(keys[0])) == 17 and all(row == keys[0] for row in keys)
            assert e.summary()["logical_calls"] == 68
            assert e.summary()["physical_calls"] == 17
            return e.summary()
    wire = Wire()
    asyncio.run(once(wire))
    assert len(wire.calls) == 17
    for url, payload in wire.calls:
        assert payload["max_tokens"] == 3072 and ":9101" in url
        assert payload["chat_template_kwargs"]["date_string"] == "25 Dec 2026"
    log = out / "wal.jsonl"
    with log.open("ab") as f:
        f.write(b'{"kind":')
    retry = Wire()
    assert asyncio.run(once(retry))["recovered_tail_bytes"] == 8
    assert retry.calls == retry.encodings == []
    assert len(log.read_bytes().splitlines()) == 85


@pytest.mark.parametrize("role", ["student", "post_test"])
def test_seeded_retry_and_exhaustion(out, role):
    async def check():
        wire = Wire([("length","X"), ("stop",""), ("stop","last"), ("stop","EOC")] +
                    [("length","X")] * 2)
        async with engine(out, wire) as e:
            call = bind(e)
            result = await call(role, MSG, slot="a", temperature=.6)
            assert result == "last" and result.attempt == 2
            with pytest.raises(GenerationError) as exc:
                await call(role, MSG, slot="b", temperature=.6)
            assert exc.value.finish_reason == "length" and exc.value.attempt == 2
            assert e.summary()["truncated"] == 3 and e.summary()["student_retries"] == 4
            assert len({p["seed"] for _,p in wire.calls}) == 6
            assert all(p["max_tokens"] == 3072 for _,p in wire.calls)
        repeat = Wire()
        async with engine(out, repeat) as e:
            replay = await bind(e)(role, MSG, slot="a", temperature=.6)
            assert replay.seed == result.seed and len(repeat.calls) == 0
    asyncio.run(check())


def test_transport_parity_and_no_silent_clamp(out):
    async def check():
        wire = Wire()
        async with engine(out, wire, max_len=10242) as e:
            assert not (await e.parity(QWEN, MSG))["equal"]
            async def local(*args):
                return [2,3,4]
            e._local = local
            assert (await e.parity(LLAMA, MSG))["equal"]
            with pytest.raises(ValueError, match="No clipping"):
                await bind(e)("pass1", MSG, slot="x", temperature=.6, thinking=True, budget=1400)
            assert not wire.calls
            e.max_len = 24576
            x = await bind(e)("pass1", MSG, slot="x", temperature=.6, thinking=True, budget=1400,
                               schema=True)
            body = wire.calls[-1][1]
            assert len(wire.encodings) == 2
            assert body["response_format"]["type"] == "json_object"
            assert body["max_tokens"] == 10240 and body["thinking_token_budget"] == 1400
            y = await bind(e,"q")("pass1", MSG, slot="x", temperature=.6, thinking=True, budget=2048)
            assert x.key != y.key
            with pytest.raises(ValueError, match="slot"):
                await bind(e)("pass1", MSG, slot="x", temperature=.7, thinking=True, budget=1400)
            async def wrong(*args):
                return [1,2]
            e._local = wrong
            with pytest.raises(RuntimeError, match="differs"):
                await bind(e)("pass1", MSG, slot="z", temperature=.6)
    asyncio.run(check())


def test_single_flight_survives_cancelled_waiter(out):
    async def check():
        entered, release = asyncio.Event(), asyncio.Event()
        wire = Wire()
        async def paused(url, body):
            entered.set()
            await release.wait()
            return await wire(url, body)
        async with engine(out, paused) as e:
            t = asyncio.create_task(bind(e)("draft", MSG, slot="a", temperature=1.))
            await entered.wait()
            t.cancel()
            with pytest.raises(asyncio.CancelledError):
                await t
            release.set()
            answer = await bind(e, "q")("draft", MSG, slot="a", temperature=1.)
            assert answer == "ok" and len(wire.calls) == 1
        assert e.summary()["logical_calls"] == 2
    asyncio.run(check())


def test_group_commit_and_corruption_detection(out):
    log = out / "wal.jsonl"
    async def check():
        async with WAL(log) as w:
            rows = [dict(i=i) for i in range(64)]
            positions = await asyncio.gather(*(w.append(r) for r in rows))
            assert w.commits == 2
            assert [w.read(p) for p in positions] == rows
            with pytest.raises(BlockingIOError):
                async with WAL(log):
                    pass
        log.write_bytes(log.read_bytes().replace(b'"i":0', b'"i":9', 1))
        with pytest.raises(ValueError, match="checksum"):
            async with WAL(log):
                pass
    asyncio.run(check())


def test_orphan_physical_write_recovery(out):
    """Simulate a crash after durable physical ack, before logical accounting."""
    async def invoke(wire):
        async with engine(out, wire) as e:
            response = await bind(e)("draft", MSG, slot="one", temperature=1.)
            assert e.summary()["logical_calls"] == e.summary()["physical_calls"] == 1
            return response.key
    first = asyncio.run(invoke(Wire()))
    path = out / "wal.jsonl"
    rows = path.read_bytes().splitlines(keepends=True)
    assert [json.loads(r)["kind"] for r in rows] == ["physical", "logical"]
    path.write_bytes(rows[0] + rows[1][:17])
    second = Wire()
    assert asyncio.run(invoke(second)) == first
    assert not second.calls and not second.encodings
    assert path.read_bytes() == b"".join(rows)


def test_role_depth_queue_no_lockstep(out):
    """Other trajectories advance while one is blocked on an independent peer."""
    async def check():
        waiting, advance = asyncio.Event(), asyncio.Event()
        wire = Wire()

        async def slow_draft(url, payload):
            if url.endswith("/chat/completions") and payload["messages"][0]["content"] == "slow":
                waiting.set()
                await advance.wait()
            return await wire(url, payload)

        async with engine(out, slow_draft, active=2, concurrency=2) as e:
            async def slow():
                return await bind(e)("draft", [dict(role="user",content="slow")], slot="s", temperature=1.)

            async def fast():
                await waiting.wait()
                await bind(e)("gate", MSG, slot="g", temperature=0.)
                await bind(e, turn=2)("pass1", MSG, slot="p", temperature=.6, thinking=True, budget=1400)
                advance.set()
                return "deeper"
            assert await asyncio.wait_for(e.run([slow, fast]), 5.) == ["ok", "deeper"]
    asyncio.run(check())


def test_flush_failure_is_fatal_for_all_waiters(out):
    async def check():
        def failure(_):
            raise OSError("sync failed")
        with pytest.raises(OSError, match="sync failed"):
            async with WAL(out/"wal.jsonl", batch=2) as wal:
                wal._commit = failure
                responses = await asyncio.gather(*(wal.append({"i": i}) for i in range(3)),
                                                 return_exceptions=True)
                assert all(isinstance(e, OSError) for e in responses)
                with pytest.raises(OSError):
                    await wal.append({"i": 4})
    asyncio.run(check())


def test_bounded_128_active_trajectories(out):
    async def check():
        wire = Wire()
        live = peak = running = active = 0

        async def physics(url, payload):
            nonlocal running, peak
            if not url.endswith("/chat/completions"):
                return await wire(url, payload)
            running += 1
            peak = max(peak, running)
            await asyncio.sleep(0)
            running -= 1
            return await wire(url, payload)

        async with engine(out, physics, active=128, concurrency=16) as e:
            async def one(i):
                nonlocal live, active
                live += 1
                active = max(active, live)
                result = await bind(e)("draft", MSG, slot=str(i), temperature=1.)
                live -= 1
                return result
            results = await e.run([lambda i=i: one(i) for i in range(256)])
            assert len({row.key for row in results}) == 256
            assert active == 128 and peak == 16
            assert e.summary()["logical_calls"] == e.summary()["physical_calls"] == 256
    asyncio.run(check())

def test_no_public_wal(tmp_path, monkeypatch):
    import engine_v7
    monkeypatch.setattr(engine_v7, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="private"):
        Engine(tmp_path/"registry"/"run", ENDPOINTS)
    out=tmp_path/"runs"/"sample"
    out.mkdir(parents=True)
    (out/"wal.jsonl").symlink_to(tmp_path/"registry"/"stray")
    with pytest.raises(ValueError, match="Linked"):
        Engine(out, ENDPOINTS)
    assert not (tmp_path/"registry").exists()
