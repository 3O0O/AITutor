"""Real 114556 transport, replay boundary, malformed and ambiguous replies."""
from pathlib import Path
import json
from types import SimpleNamespace

import pytest

from . import controls, forensic_writer, manifest, open_domain, port_grammar
from .model_json import loads
from .pilot128 import public_input
from .wave9_compiler import sha

TRACES = json.loads((Path(__file__).parent / "fixtures/canary114556.json").read_bytes())


def test_reconstruction_matches_every_old_prompt():
    source = manifest.dialogues(manifest.HERE.parents[4] / "third_party/MathTutorBench/datasets")

    def chat(packet):
        return "".join("<|im_start|>" + m["role"] + "\n" + m["content"] + "<|im_end|>\n"
                       for m in packet["messages"]) + "<|im_start|>assistant\n"

    for key, trace in TRACES.items():
        history = source[key]["dialog_history"][:-1]
        row = dict(history=history, text=trace["b"], question=trace["stem"])
        prompt = forensic_writer.prompt_v2(SimpleNamespace(prompt=chat), *public_input(row))
        assert sha(prompt) == trace["writer"]["prompt_sha256"]


def test_forensic_diagnostic_cannot_use_a_pilot_panel(tmp_path):
    with pytest.raises(ValueError, match="canary-only"):
        forensic_writer.recover(tmp_path / "qwen", None, dict.fromkeys(range(16)), None, 0)


def test_real_judge_368_and_fenced_lower_754():
    judge = TRACES["scaffolding_generation/368"]["judge"]
    lower = TRACES["pedagogy_following/754"]["lower"]
    for text in (judge, lower):
        with pytest.raises(json.JSONDecodeError):
            json.loads(text)
        assert open_domain._object(text) == controls.object_from(text) == port_grammar.read_object(text)[0]
    assert loads(judge) == dict.fromkeys("compatible entity unit role operation scope".split(), True)
    assert loads(lower)["requested"] == "kids_in_2004"


@pytest.mark.parametrize("prefix, suffix", [
    ("", ""), ("Here is the JSON object:\n```JSON\r\n", "\r\n```\nExplanation: A local fix."),
    ("\ufeff\n```\n", "\n```"), ("JSON: ", "\n\nThe answer is shown above."),
])
def test_json_strings_are_opaque(prefix, suffix):
    obj = dict(items=['[{}] \" \\ \n ```', "é", "a//b"], nested=dict(amount=1))
    assert loads(prefix + json.dumps(obj) + suffix) == obj


@pytest.mark.parametrize("wire", [
    '{"a": 2,"a": 3}', '{"a":[{"b":1,"b":2}]}', '{"x":NaN}', '{"x":Infinity}',
    '{"x":-Infinity}', '{"x":1e9999}', r'{"x":"\ud800"}', r'{"x":"\q"}',
    '{"x":1,}', '{"x": {"a": 2}', '{"x":1 //content\n}', '{}{}', '{}\nfalse',
    '{}\nExplanation: a second object {}', '{}\nExplanation: \n[1]', '{}\n"answer"',
    '{}\nExplanation: compatible is false.', '{}\nExplanation: stuff\n"a":1',
    '{}\nExplanation: ok\n42', '{}\n```', '```json\n{}', '```json\n{}\n{}\n```',
    '```json\n{}\n```\n```json\n{}\n```', 'null\n{}', '[[{}]', 'bad {"x":1}',
    'Here is the JSON: {bad} {"x":1}', 'true', '"{}"', '[]\n{}', '{}\nExplanation: true',
])
def test_fail_closed_across_model_transports(wire):
    for decoder in (open_domain._object, controls.object_from, port_grammar.read_object):
        with pytest.raises(ValueError):
            decoder(wire)


def test_greedy_neutral_options_and_actual_eos_vs_length(monkeypatch):
    import sys
    from contextlib import nullcontext
    from .run import Engine
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(inference_mode=nullcontext))

    class Batch(dict):
        input_ids = SimpleNamespace(shape=(2, 1), size=lambda i: 1)
        attention_mask = SimpleNamespace(sum=lambda dim: SimpleNamespace(tolist=lambda: [1, 1]))

        def to(self, device):
            return self

    class Output:
        def __getitem__(self, index):
            return SimpleNamespace(tolist=lambda: [[6257, 151645], [12, 13]])

    def generate(**options):
        assert options == dict(do_sample=False, num_beams=1, max_new_tokens=2,
                               pad_token_id=151643, temperature=1.0, top_p=1.0, top_k=50)
        return Output()

    engine = Engine.__new__(Engine)
    engine.model = SimpleNamespace(generate=generate, generation_config=SimpleNamespace(
        eos_token_id=[151645, 151643], do_sample=True, temperature=.7, top_p=.8, top_k=20))
    engine.model_id, engine.window, engine.deadline = "Qwen2.5-7B-Instruct", 128, None
    engine.tokenizer = lambda *args, **kw: Batch()
    engine.tokenizer.pad_token_id = 151643
    engine.tokenizer.decode = lambda *args, **kw: "{}"
    assert [g["finish_reason"] for g in engine.generate(["a", "b"], 2, [])] == ["eos", "length"]
    assert engine.model.generation_config.temperature == .7


def test_legacy_rewrite_keeps_the_whole_completion():
    from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply
    from .port import LocalTransport
    from .replay_mtb import StubTokenizer

    def generate(prompts, cap, stops, **kwargs):
        assert cap == 256 and not stops
        return [dict(text=tail, input_tokens=12, output_tokens=20)]

    engine = SimpleNamespace(model_id="fixture", tokenizer=StubTokenizer(), window=1000,
                             prompt=str, generate=generate)
    tr = LocalTransport(engine)
    tail = '"abstain":"unsure"}\n```\nExplanation: No change.'
    assert tr.ask("rewrite/current", "fixture", "Return one JSON object.", {}) == {"abstain": "unsure"}
    tail += '\n{"abstain":"other"}'
    with pytest.raises(InvalidModelReply):
        tr.ask("rewrite/current", "fixture", "Return one JSON object.", {})
