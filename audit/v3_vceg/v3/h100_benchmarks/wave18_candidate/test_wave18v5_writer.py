"""Real writer regressions, character and merged-token paths, and greedy bounds."""
from contextlib import nullcontext
from hashlib import sha256
from itertools import product
import json
import sys
from types import SimpleNamespace

import pytest

from . import bounded, writer_cfg as cfg
from .controls import revision_packet
from .manifest import HERE, dialogues
from .pilot128 import public_input
from .public_cache import canonical
from .run import Engine
from .writer_benchmark import Synthetic, check_sentences, exercise, packet


TRACES = json.loads((HERE / "fixtures/canary114647_writer.json").read_bytes())
SCHEMA = cfg.Writer.for_packet(packet())


def surface(text):
    patch = dict(packet()["moves"][0], text=text, links=["target"])
    return json.dumps(dict(patches=[patch]), separators=(",", ":"), ensure_ascii=False)


OPEN = surface("TEST").split("TEST")[0]


@pytest.fixture(scope="module")
def tokenizer():
    class Pieces(Synthetic):
        def encode(self, raw, **kwargs):
            return [cfg.tables(self).index[c] for c in raw]

    tok = Pieces(256)
    tok.words.extend(['. ', '! ', '? ', 'A. B', 'A! B', 'A? B', 'A!', 'A?', 'A.',
                      '.5', '3.5', '3.', '5!', '5.5', '...','!!', '?!', 'a.5', '.5?',
                      '3.5"', '!"', '."', '!"X', '5! ', ' 5', 'A;B', 'A。B', '；', '！',
                      '？', '。', '’', '“', '”', '‘', '「', '」', '『', '』',
                      '“3.', '“.', '“3.5”', '“3.5”!', '”!', '”?"', '” and “', '“Yes! No”',
                      '"Yes! More', '"Yes!', '한', 'it’s', "'s", '3.５', '3.5. More'])
    return tok


@pytest.fixture(scope="module")
def source():
    return (json.loads((HERE / "fixtures/canary114556.json").read_bytes()),
            dialogues(HERE.parents[4] / "third_party/MathTutorBench/datasets"))


@pytest.mark.parametrize("key", sorted(TRACES))
def test_logged_prompts_and_mask_at_exact_second_sentence(key, source, tokenizer):
    archive, dataset = source
    record = TRACES[key]
    q, history, base = public_input(dict(question=archive[key]["stem"], text=archive[key]["b"],
                                         history=dataset[key]["dialog_history"][:-1]))
    control = revision_packet(q, history, bounded.segment_draft(base))
    prompt = ("<|im_start|>system\n" + bounded.SYSTEM + "<|im_end|>\n<|im_start|>user\n"
              + canonical(control) + "<|im_end|>\n<|im_start|>assistant\n")
    assert sha256(prompt.encode()).hexdigest() == record["prompt_sha256"]
    raw = record["raw"]
    assert sha256(raw.encode()).hexdigest() == record["raw_sha256"]
    before, after = bounded.segment_draft(json.loads(raw)["patches"][0]["text"])
    assert before.text.endswith(("! ", ". ")) and after.text
    with pytest.raises(ValueError, match="malformed_patch"):
        bounded.parse_response(control, json.loads(raw), verified=False)
    verified = dict(moves=[dict(m, allowed=["Where?"]) for m in record["moves"]])
    for arm in (control, verified):
        schema = cfg.Writer.for_packet(arm)
        assert schema == cfg.Writer.for_packet(record)
        with pytest.raises(ValueError, match="sentence"):
            cfg.decode(raw, schema)
        prefix = raw.split(before.text)[0] + before.text.rstrip()
        callback = cfg.Prefix(tokenizer, schema, 384, prompt_length=0)
        options = callback(0, tokenizer.encode(prefix))
        assert options and all(tokenizer.words[i].startswith('"') for i in options)


def test_replay_shares_real_benchmark_path(tokenizer):
    assert len(TRACES) == 10
    assert check_sentences(tokenizer, TRACES) == dict(decimal_eos=True, quote_eos=True,
                                                     blocked=3, replay_blocked=10)


@pytest.mark.parametrize("text", [
    "2. Next", "Ok! Next", "Really? Yes", "2..", "3.5. More", "a.5", "3.５",
    "Try .5", "Hello?!", "Yes!?", "No!!", "Wait...", "Try; Next", "Try；Next",
    "One。Two", "One！Two", "One？Two", "It ‘is", "abc ”", "'missing", "a. b",
    "“uncLOSED", "“first! next”", "“first?”", "“3.”", "“3.5. More”", "““term””",
])
def test_full_decoded_reply_rejects_internal_boundaries_and_quotes(text):
    with pytest.raises(ValueError):
        cfg.decode(surface(text), SCHEMA)


@pytest.mark.parametrize("text", [
    "Which?", "That's it!", "Is it 3.5?", "Try 3.5.", "Use 0.01", "It’s 123.456",
    "Done。", "Try！", "Try？", "How much is 1.25 plus 2.5?", "3.", "x" * 159 + ".",
    "How would you decide which operation connects “$5” and “20 students”?",
    "How about “$3.5”?", "x" * 155 + "“3.5”",
])
def test_decimal_and_final_punctuation_survive_both_arms(tokenizer, text):
    raw = surface(text)
    legal = dict(moves=[dict(packet()["moves"][0], allowed=[text])])
    exercise(tokenizer, raw, cfg.Writer.for_packet(legal), 384)
    proposal = cfg.decode(raw, SCHEMA)
    for verified in (True, False):
        assert bounded.parse_response(legal, proposal, verified=verified)


def test_complete_pieces_and_near_budget_closure(tokenizer):
    table = cfg.tables(tokenizer)
    callback = cfg.Prefix(tokenizer, SCHEMA, 384, prompt_length=0)

    def options(prefix, budget=180):
        state = callback.advance(callback.start, prefix)
        return {table.text[i] for i in callback.choices(state, budget)}

    assert '"Yes!' in options(OPEN[:-1]) and '"Yes! More' not in options(OPEN[:-1])
    assert {'A!', 'A?', 'A.', '3.5', '3.5"', 'it’s'} <= options(OPEN)
    assert not {'A. B', 'A! B', 'A? B', '. ', '! ', '? ', '...', '!!', '?!',
                '5! ', 'A;B', 'A。B', 'a.5', '3.５', '3.5. More'} & options(OPEN)
    assert '.5' in options(OPEN + '3') and '.5' not in options(OPEN + 'a')
    assert {'5!', '5.5', '"'} <= options(OPEN + '3.')
    assert all(piece[0] in '"0123456789' for piece in options(OPEN + "3."))
    for text, budget in product(("A.", "A?", "A!", "A。", "A；"), (180, len(cfg.TAIL + cfg.END) + 2)):
        assert all(piece.startswith('"') for piece in options(OPEN + text, budget))
    assert options(OPEN + "3.", len(cfg.TAIL + cfg.END) + 2) == set('"0123456789')
    assert options(OPEN + "3.", len(cfg.TAIL + cfg.END) + 1) == {'"'}
    assert options(OPEN + "“3.", len(cfg.TAIL + cfg.END) + 3) == set("0123456789")
    assert options(OPEN + "“3.5", len(cfg.TAIL + cfg.END) + 2) == {"”"}
    assert "“" not in options(OPEN + "x"*159)
    assert "“3." not in options(OPEN + "x"*156)
    assert options(OPEN + "x"*155 + "“3.5") == {"”"}
    assert '"' not in options(OPEN + "“5")


def test_mask_and_bounded_segmentation_agree_for_all_synthetic_pieces(tokenizer):
    # These prefixes span every writer state, including a pending digit.
    callback = cfg.Prefix(tokenizer, SCHEMA, 384, prompt_length=0)
    for prefix in ("", "A ", "A", "3", "!", "3.", "+", "“", "“A ", "“A", "“3", "“3."):
        state = callback.advance(callback.start, OPEN + prefix)
        for token in callback.choices(state, 180):
            word = tokenizer.words[token]
            nxt = callback.advance(state, word)
            text = prefix + word.partition('"')[0]
            if nxt.quoted:
                text += "0”" if nxt.mode == cfg.POINT else "”"
            elif text[-1].isspace():
                text += "A"
            assert len(bounded.segment_draft(text)) == 1


@pytest.mark.parametrize("schema, cap, text", [(cfg.BACK, 96, "What?"), (SCHEMA, 384, '{"patches":[]}')])
def test_constrained_generation_has_only_one_minimum(monkeypatch, tokenizer, schema, cap, text):
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(inference_mode=nullcontext))

    class Batch(dict):
        input_ids = SimpleNamespace(shape=(1, 1), size=lambda _: 1)
        attention_mask = SimpleNamespace(sum=lambda _: SimpleNamespace(tolist=lambda: [1]))

        def to(self, device):
            return self

    class Output:
        def __getitem__(self, index):
            return SimpleNamespace(tolist=lambda: [tokenizer.encode(text) + [tokenizer.eos_token_id]])

    def generate(**options):
        assert options["min_length"] == 0 and options.get("min_new_tokens") is None
        assert options["num_beams"] == 1 and options["do_sample"] is False
        return Output()

    engine = Engine.__new__(Engine)
    engine.tokenizer = lambda *args, **kwargs: Batch()
    engine.tokenizer.pad_token_id = engine.tokenizer.eos_token_id = tokenizer.eos_token_id
    engine.tokenizer.decode = tokenizer.decode
    engine.tokenizer.get_vocab = tokenizer.get_vocab
    engine.tokenizer.all_special_ids = tokenizer.all_special_ids
    engine.model = SimpleNamespace(generate=generate, generation_config=engine.tokenizer)
    engine.window, engine.deadline = 8192, None
    reply, = engine.generate(["x"], cap, [], schema=schema)
    assert reply["finish_reason"] == "eos" and reply["text"] == text
