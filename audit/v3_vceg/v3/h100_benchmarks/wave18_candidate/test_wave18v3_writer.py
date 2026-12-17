"""Writer transport regressions. 114556 stored drafts and digests, not response text."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from .fixtures.controlled_replay import historical_controlled

from . import bounded as b
from .controls import object_from, unverified_local
from .pilot128 import GENERAL, MATH, Handles, paired
from . import pilot128
from .legacy_writer_v3 import LocalWriter, SYSTEM
from .public_cache import PublicSpecCache, canonical
from .replay_mtb import StubTokenizer
from .test_bounded_pilot import Fake, record

TRACES = json.loads((Path(__file__).parent / "fixtures/canary114556.json").read_bytes())


@pytest.fixture(autouse=True)
def historical_transport(monkeypatch):
    monkeypatch.setattr(pilot128, "LocalWriter", LocalWriter)
    monkeypatch.setattr(b, "SYSTEM", SYSTEM)


def writer_for(reply, log, n=93):
    def generate(prompts, cap, stops):
        assert len(prompts) == 1 and cap == 384 and stops == []
        return [dict(raw=reply + "\n", text=reply, output_tokens=n, finish_reason="eos")]

    engine = SimpleNamespace(prompt=canonical, model_id=GENERAL, tokenizer=StubTokenizer(),
                             window=8192, generate=generate)
    return LocalWriter(engine, log)


@pytest.mark.parametrize("key", TRACES)
def test_real_writer_draft_and_synthetic_two_patch_envelope(key):
    # Synthetic budget stress only. The two real old_sha256 values depend on
    # whitespace-sensitive unit segmentation, including the second leading space.
    trace = TRACES[key]
    old = trace["writer"]
    assert old["rejected"] == "JSONDecodeError" and 0 < old["out"] < old["cap"] == 256
    texts = ["What do the amounts 100, 101, 102, 103, 104, and 105 count in the first chart?",
             "How do the rates 0.15, 0.20, 0.25, 0.30, and 0.35 relate to these amounts?"]
    patches = [dict(**b.identity(unit), text=text, links=["target"])
               for unit, text in zip(b.segment_draft(trace["b"]), texts, strict=True)]
    reply = "```json\n" + json.dumps(dict(patches=patches), indent=2) + "\n```"
    log = []
    writer = writer_for(reply, log, n=287)
    result = unverified_local(writer, trace["stem"], [], trace["b"], StubTokenizer())
    assert result == (" ".join(texts), "edit", 1)
    event, = log
    assert event["response"] == reply and event["response_sha256"] == b.sha(reply)
    assert event["raw"] == reply + "\n" and event["finish_reason"] == "eos"
    with pytest.raises(ValueError, match="budget_exhaustion"):
        writer(b.SYSTEM, {})


def test_both_writers_accept_only_the_same_single_envelope_and_replay(tmp_path, historical_controlled):
    class Wrapped(Fake):
        def generate(self, prompts, cap, stops, **kwargs):
            gen, = super().generate(prompts, cap, stops, **kwargs)
            if "patches" in gen["text"]:
                gen["text"] = "```json\n" + gen["text"] + "\n```\n\nExplanation:\nOne local change."
                gen["output_tokens"] = len(gen["text"].split())
            return [gen]

    cache = PublicSpecCache(tmp_path / "public.sqlite")

    def evaluate(cls):
        general = cls(GENERAL)
        return paired(record(), Handles(GENERAL, (Fake(MATH), general), general, StubTokenizer()),
                      cache, "a"*64)

    before, _ = evaluate(Fake)
    after, stats = evaluate(Wrapped)
    assert canonical(before).encode() == canonical(after).encode()
    assert after["r_reason"] == "edit" and after["receipt"]["proposal"]["source"] == "writer"
    for arm in ("r", "vceg"):
        event, = [c for c in stats["calls"][arm] if c["stage"] == "writer"]
        assert event["cap"] == b.WRITER_CAP == 384
        assert event["response"].endswith("One local change.")
    assert b"One local change." not in cache.path.read_bytes()


@pytest.mark.parametrize("reply", [
    '{"patches":[]} {"patches":[]}', '{"patches":[],"patches":[]}', '{"patches":[',
    '{"patches":[],}', r'{"patches":[{"text":"Compare \sqrt{2}."}]}',
    '```json\n{"patches":[]}\n```\nExplanation:\n[1,2]',
])
def test_invalid_wire_never_silently_salvaged(reply):
    calls = []
    with pytest.raises(ValueError, match="malformed_patch"):
        writer_for(reply, calls)(b.SYSTEM, {})
    assert calls[0]["response"] == reply and calls[0]["rejected"]
    with pytest.raises(ValueError):
        object_from(reply)


@pytest.mark.parametrize("change", [
    dict(links=["solution"]), dict(links=["target", "target"]), dict(id="U2"),
    dict(old_sha256="b"*64), dict(text="Find \frac{1}{2}."), dict(text="Find \times."),
    dict(text="First\rSecond?"), dict(text="First\x00Second?"),
])
@pytest.mark.parametrize("verified", [True, False])
def test_wrappers_cannot_bypass_patch_validation(change, verified):
    move = dict(id="U1", old_sha256="a"*64)
    patch = dict(**move, text="Which quantity comes first?", links=["target"])
    patch.update(change)
    packet = dict(moves=[dict(move, allowed=[patch["text"]])])
    reply = canonical(dict(patches=[patch])) + "\n\nExplanation:\nOne change."
    parsed = writer_for(reply, [])(b.SYSTEM, packet)
    with pytest.raises(ValueError, match="malformed_patch"):
        b.parse_response(packet, parsed, verified=verified)
