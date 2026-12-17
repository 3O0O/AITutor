"""Wave 18-v4 symmetric transport, full-token transitions and budget invariants."""
from contextlib import nullcontext
import json
import random
import sys
from types import SimpleNamespace

import pytest

from .fixtures.controlled_replay import historical_controlled

from . import bounded, writer_cfg as cfg
from .pilot128 import GENERAL, MATH, Handles, LocalWriter, paired
from .port_grammar import allowed_tokens
from .public_cache import PublicSpecCache, canonical
from .replay_mtb import StubTokenizer
from .run import Engine
from .test_bounded_pilot import Fake, record
from .writer_benchmark import Synthetic, benchmark, exercise, packet, two_patch

MOVES = packet()["moves"]
SCHEMA = cfg.Writer.for_packet(packet())


def surface(*texts):
    return json.dumps(dict(patches=[dict(move, text=text, links=["target"])
                                   for move, text in zip(MOVES, texts)]),
                      separators=(",", ":"), ensure_ascii=False)


@pytest.fixture(scope="module")
def tok():
    tokenizer = Synthetic(256)
    tokenizer.words.extend(['"How', '?"', '?","', '?"}', '"]}]}{', '"]}]}\n',
                            'test?', 'hello?', 'test.?', '?"more', '12345678'])
    # Preserve one id per piece.
    tokenizer.words = list(dict.fromkeys(tokenizer.words))
    return tokenizer


def choices(tok, prefix, *, schema=SCHEMA, cap=384):
    table = cfg.tables(tok)
    prompt = [0, 1, 2]
    callback = allowed_tokens(tok, schema, cap=cap, prompt_length=len(prompt))
    tokens = [table.index[c] for c in prefix] if isinstance(prefix, str) else prefix
    return {tok.words[i] for i in callback(0, prompt + tokens)}


def test_single_object_and_merged_boundary_tokens(tok):
    assert bounded.SYSTEM.count('{"patches":') == 1
    assert "empty patches array" in bounded.SYSTEM and '{"patches":[]}' not in bounded.SYSTEM
    for raw in [surface(), surface("One?"), surface("One?", "Two?")]:
        exercise(tok, raw, SCHEMA, 384)
        assert choices(tok, raw) == {"<eos>"}
    assert cfg.ROOT in choices(tok, "")
    assert not {"<eos>", ']}{', ']}\n', ']}\n{'} & choices(tok, cfg.ROOT)
    raw = surface("How?")
    assert '"How' in choices(tok, raw.split('"How')[0])
    options = choices(tok, raw.split("How?")[0] + "How")
    assert '?","' in options and cfg.TAIL in options
    assert not {'?"}', '\n', '\\n', '\x00', '\ufffd', '<eos>'} & options
    closing = choices(tok, raw[:-5])
    assert '"]}]}' in closing and not {'"]}]}{', '"]}]}\n'} & closing


def test_order_hash_pairing_and_optional_move_are_syntax(tok):
    first = surface("Which?")
    name, old = MOVES[0].values()
    second = first.replace(name, "U2").replace(old, MOVES[1]["old_sha256"])
    exercise(tok, second, SCHEMA, 384)
    assert cfg.decode(second, SCHEMA)["patches"][0]["id"] == "U2"
    assert old[0] in choices(tok, first.split(old)[0])
    diff = next(i for i, (a, b) in enumerate(zip(old, MOVES[1]["old_sha256"])) if a != b)
    assert MOVES[1]["old_sha256"][diff] not in choices(tok, first.split(old)[0] + old[:diff])
    assert "," in choices(tok, first[:-2])
    assert "," not in choices(tok, second[:-2])
    assert "," not in choices(tok, two_patch()[:-2])
    with pytest.raises(ValueError):
        cfg.Writer.for_packet(dict(moves=MOVES + [MOVES[0]]))


@pytest.mark.parametrize("mutate", [
    lambda s: s + '\n', lambda s: s + r'\n', lambda s: s + '{}', lambda s: s + ' Explanation: ok',
    lambda s: ' ' + s, lambda s: '```json\n' + s + '\n```',
    lambda s: s[:-1] + ',"patches":[]}', lambda s: s[:-1] + ',"extra":true}',
    lambda s: s.replace('"id":', '"id":"U1","id":'),
    lambda s: s.replace('["target"]', '["target","target"]'),
    lambda s: s.replace('["target"]', '["solution"]'),
    lambda s: s.replace('["target"]', 'null'),
    lambda s: s.replace('"U1"', '"U2"'), lambda s: s.replace('U1', 'U3'),
    lambda s: s.replace("Which?", "Which\n?"), lambda s: s.replace("Which?", '"hi"'),
    lambda s: s.replace("Which?", r'\sqrt{x}'), lambda s: s.replace("Which?", r'\"x\"'),
    lambda s: s.replace('Which?', ''), lambda s: s.replace('Which?', '𝟘' * 161),
    lambda s: s.replace("Which?", " trail "), lambda s: s.replace("Which?", "bad\u2028line"),
])
def test_full_consumption_even_if_backend_ignores_mask(mutate):
    with pytest.raises(ValueError):
        cfg.decode(mutate(surface("Which?")), SCHEMA)


def test_unicode_and_combined_text_limit(tok):
    raw = surface("é"*80, "🦊"*79)
    assert len(cfg.decode(raw, SCHEMA)["patches"]) == 2
    for bad in (surface("é"*80, "🦊"*80), surface("🦊"*161)):
        with pytest.raises(ValueError):
            cfg.decode(bad, SCHEMA)
    assert "," not in choices(tok, surface("a"*159)[:-2])
    prefix = surface("a"*160).split(cfg.TAIL)[0]
    assert '"' in choices(tok, prefix)
    assert not {"a", "é", "🦊", " "} & choices(tok, prefix)


def test_forced_closing_at_384_and_shortest_witness(tok):
    times = exercise(tok, two_patch(), SCHEMA, 384)
    assert len(times) == 384
    shortest = len(surface()) + 1
    exercise(tok, surface(), SCHEMA, shortest)
    assert choices(tok, cfg.ROOT, cap=shortest) == {"]"}
    with pytest.raises(ValueError, match="impossible"):
        allowed_tokens(tok, SCHEMA, cap=shortest-1)
    # Deliberately keep choosing another character until only closure is legal.
    ids = []
    table = cfg.tables(tok)
    prefix = two_patch().rsplit(',"text":"', 1)[0] + ',"text":"'
    callback = allowed_tokens(tok, SCHEMA, prompt_length=0)
    ids.extend(table.index[c] for c in prefix)
    while len(ids) < 384:
        allowed = callback(0, ids)
        if table.index["a"] in allowed:
            ids.append(table.index["a"])
        elif tok.eos_token_id in allowed:
            break
        else:
            ids.append(min(allowed, key=lambda i: len(table.text[i])))
    assert len(ids) == 383 and allowed == [tok.eos_token_id]
    assert len(cfg.decode(tok.decode(ids), SCHEMA)["patches"]) == 2


def test_every_random_transition_preserves_a_completion(tok):
    table = cfg.tables(tok)
    rng = random.Random(1804)
    for schema, cap in [(SCHEMA, 384), (cfg.BACK, 96)]:
        for _ in range(32):
            callback = allowed_tokens(tok, schema, cap=cap, prompt_length=0)
            ids = []
            for k in range(cap):
                options = callback(0, ids)
                sample = rng.choice(options)
                state = callback.states[tuple(ids)]
                if sample == tok.eos_token_id:
                    assert state == cfg.DONE and len(options) == 1
                    if schema == SCHEMA:
                        cfg.decode(tok.decode(ids), schema)
                    break
                nxt = callback.advance(state, table.text[sample])
                assert callback.distance(nxt) < cap-k
                ids.append(sample)
            else:
                pytest.fail("cap exhausted without EOS")


def test_question_generation_delimiter_and_512_character_limits(tok):
    def back(prefix):
        return choices(tok, prefix, schema=cfg.BACK, cap=96)

    assert "?" not in back("abc")
    assert "?" in back("abcd")
    assert "?" not in back("abcd.")
    assert not {"test.?", ".?", '?"more', "\n", "?"} & back("")
    assert "test?" in back("")
    assert back("abcd?") == {"<eos>"}
    prefix = [cfg.tables(tok).index["12345678"]]*64
    assert back(prefix) == {"?"}
    assert back(prefix + [cfg.tables(tok).index["?"]]) == {"<eos>"}
    assert len(exercise(tok, "a"*94 + "?", cfg.BACK, 96)) == 96


def test_per_token_latency_precomputed_once():
    tokenizer = Synthetic()
    result = benchmark(tokenizer)
    assert result["tokenizer_size"] == 152064
    assert cfg.tables(tokenizer) is cfg.tables(tokenizer)
    writer = result["writer"]
    assert writer["steps"] == 384 and result["back"]["steps"] == 96
    assert writer["median_ms"] < 1 and writer["p99_ms"] < 10 and writer["total_ms"] < 500
    assert result["init_ms"] < 10000 and writer["max_ms"] < 100


def test_both_arms_use_identical_writer_grammar_and_budget(tmp_path, historical_controlled):
    class Transport(Fake):
        def generate(self, prompts, cap, stops, **kwargs):
            if cap == 384 and "patches" in prompts[0]:
                seen.append((cap, stops, kwargs))
            return super().generate(prompts, cap, stops, **kwargs)

    seen = []
    general = Transport(GENERAL)
    handles = Handles(GENERAL, (Fake(MATH), general), general, StubTokenizer())
    row, timing = paired(record(), handles, PublicSpecCache(tmp_path/"cache.sqlite"), "a"*64)
    assert row["r_reason"] == "edit" and row["receipt"]["proposal"]["source"] == "writer"
    assert len(seen) == 2 and seen[0] == seen[1]
    assert seen[0][0:2] == (384, []) and set(seen[0][2]) == {"schema"}
    assert isinstance(seen[0][2]["schema"], cfg.Writer)
    assert row["receipt"]["writer_version"] == cfg.VERSION
    for arm in ("r", "vceg"):
        event, = [c for c in timing["calls"][arm] if c["stage"] == "writer"]
        assert event["arm"] == arm and event["disposition"] == "edit"
        assert event["grammar"] == cfg.VERSION and event["finish_reason"] == "eos"
        assert event["input_cap"] == 4096 and event["cap"] == 384 and event["seed"] == 42
        assert event["model"] == GENERAL and not event["do_sample"] and event["num_beams"] == 1
        assert event["response_sha256"] == event["raw_sha256"]
        assert timing["costs"][arm]["writer_calls"] == 1


def test_licensed_text_and_full_coverage_only_checked_after_decoding():
    verified = dict(moves=[dict(m, allowed=["Where?"]) for m in MOVES])
    assert cfg.Writer.for_packet(verified) == SCHEMA
    for raw in [surface("Where?"), surface("Where?", "When?")]:
        value = cfg.decode(raw, SCHEMA)
        assert bounded.parse_response(packet(), value, verified=False)
        with pytest.raises(ValueError):
            bounded.parse_response(verified, value, verified=True)


@pytest.mark.parametrize("bad", [
    dict(raw=surface()+"\n"), dict(finish_reason="length"), dict(finish_reason="unknown"),
    dict(output_tokens=385), dict(input_tokens=2),
])
def test_no_retry_no_tail_no_length_fallback(bad):
    calls = []

    def generate(prompts, cap, stops, **kwargs):
        calls.append(kwargs)
        gen = dict(raw=surface(), text=surface(), input_tokens=len(prompts[0].split()),
                   finish_reason="eos", output_tokens=7)
        gen.update(bad)
        return [gen]

    engine = SimpleNamespace(prompt=canonical, model_id=GENERAL, tokenizer=StubTokenizer(),
                             window=8192, generate=generate)
    writer = LocalWriter(engine, [])
    with pytest.raises(ValueError, match="malformed_patch"):
        writer(bounded.SYSTEM, packet())
    with pytest.raises(ValueError, match="budget_exhaustion"):
        writer(bounded.SYSTEM, packet())
    assert calls == [{"schema": SCHEMA}]
    with pytest.raises(ValueError, match="budget_exhaustion"):
        LocalWriter(engine, [])("a " * 4097, packet())
    assert len(calls) == 1


@pytest.mark.parametrize("policy,text,cap", [(SCHEMA, surface(), 384), (cfg.BACK, "What?", 96)])
def test_engine_hands_mask_to_transformers_and_counts_eos(monkeypatch, policy, text, cap):
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(inference_mode=nullcontext))

    class Batch(dict):
        input_ids = SimpleNamespace(shape=(1, 1), size=lambda _: 1)
        attention_mask = SimpleNamespace(sum=lambda _: SimpleNamespace(tolist=lambda: [1]))

        def to(self, device):
            return self

    class Tokenizer(Synthetic):
        def __call__(self, *args, **kwargs):
            return Batch()

    tok = Tokenizer(256)
    tok.pad_token_id = tok.eos_token_id
    path = [tok.words.index(c) for c in text] + [tok.eos_token_id]

    class Output:
        def __getitem__(self, index):
            return SimpleNamespace(tolist=lambda: [path])

    def generate(**options):
        assert not options["do_sample"] and options["num_beams"] == 1
        assert options["eos_token_id"] == tok.eos_token_id and "stop_strings" not in options
        callback = options["prefix_allowed_tokens_fn"]
        for i, target in enumerate(path):
            assert target in callback(0, [0] + path[:i])
        return Output()

    engine = Engine.__new__(Engine)
    engine.model = SimpleNamespace(generate=generate, generation_config=SimpleNamespace(eos_token_id=tok.eos_token_id))
    engine.model_id, engine.window, engine.deadline, engine.tokenizer = GENERAL, 8192, None, tok
    result, = engine.generate(["x"], cap, [], schema=policy)
    assert result["finish_reason"] == "eos" and result["output_tokens"] == len(path)
    assert result["token_ids"] == path and result["raw"] == result["text"] == text


def test_collection_window_restores_on_failure_and_nested_use():
    import gc
    before = gc.isenabled()
    with pytest.raises(TimeoutError):
        with cfg.decoding_window():
            assert not gc.isenabled()
            with cfg.decoding_window():
                assert not gc.isenabled()
            assert not gc.isenabled()
            raise TimeoutError("deadline")
    assert gc.isenabled() == before


def test_sequential_tensor_path_reads_last_id_only(tok):
    class Last:
        device = "fixture"
        def __init__(self, ids):
            self.ids = ids
        def __len__(self):
            return len(self.ids)
        def __getitem__(self, key):
            assert key == -1
            return SimpleNamespace(item=lambda:self.ids[-1])
    callback=cfg.Prefix(tok, SCHEMA, 384, prompt_length=1, device="fixture")
    seq=[0]
    table=cfg.tables(tok)
    for target in [table.index[c] for c in surface()] + [tok.eos_token_id]:
        assert target in callback(0,Last(seq))
        seq.append(target)
    with pytest.raises(ValueError,match="one sequential greedy"):
        callback(0,Last(seq[:-1]))
