"""Offline tests with random tiny Qwen2 weights. No benchmark draws or downloads."""
import random
from copy import deepcopy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import torch
import transformers
from transformers import BatchEncoding, GenerationConfig, Qwen2Config, Qwen2ForCausalLM

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine as E


class ToyTokenizer:
    pad_token_id = E.PAD
    padding_side = "left"

    def __call__(self, prompts, *, add_special_tokens, padding, truncation, return_tensors):
        if (add_special_tokens, padding, truncation, return_tensors) != (False, True, False, "pt"):
            raise ValueError("unexpected tokenizer options")
        rows = [list(map(int, p.split())) for p in prompts]
        width = max(map(len, rows))
        ids = torch.tensor([[E.PAD] * (width - len(r)) + r for r in rows])
        return BatchEncoding(dict(input_ids=ids, attention_mask=ids.ne(E.PAD).long()))

    def decode(self, ids, *, skip_special_tokens):
        assert skip_special_tokens
        return " ".join(str(t) for t in ids if t not in E.EOS)


class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if transformers.__version__ != "4.51.3":
            raise RuntimeError("tests require the pinned Transformers 4.51.3 runtime")
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(12)
            cfg = Qwen2Config(vocab_size=151648, hidden_size=16, intermediate_size=32,
                              num_hidden_layers=1, num_attention_heads=2, num_key_value_heads=2,
                              max_position_embeddings=32768, sliding_window=None,
                              eos_token_id=151645, pad_token_id=151643)
            cls.model = Qwen2ForCausalLM(cfg).eval()
        cls.model.generation_config = GenerationConfig(
            do_sample=True, repetition_penalty=1.05, temperature=0.6, top_k=20, top_p=0.95,
            pad_token_id=151643, eos_token_id=[151645, 151643], max_new_tokens=800)
        cls.tok = ToyTokenizer()

    def test_filters_match_native_4513(self):
        # Includes k-boundary ties, both signs of repeated token, and a dominant token.
        ids = torch.tensor([[7, 4, 4], [2, 3, 6], [5, 0, 23], [17, 1, 5]])
        scores = torch.randn(4, 64, generator=torch.Generator().manual_seed(24))
        scores[0].zero_()
        scores[1, 5] = 99.
        scores[2, 17:] = 0.
        cfg = deepcopy(self.model.generation_config)
        self.model._prepare_special_tokens(cfg, kwargs_has_attention_mask=True, device="cpu")
        native = self.model._get_logits_processor(
            cfg, ids.size(1), ids, None, E.LogitsProcessorList())
        expected = native(ids, scores.clone())
        got = E._filters()(ids, scores.clone())
        self.assertTrue(torch.equal(got, expected))
        self.assertGreater(torch.isfinite(got[0]).sum().item(), 20)
        self.assertEqual(torch.isfinite(got[1]).sum().item(), 1)

    def test_streams_use_all_seed_bits(self):
        seeds = [9, 9 + (1 << 57), (1 << 63) - 1]
        u = E._uniforms(seeds, 800, "cpu")
        self.assertFalse(torch.equal(u[:, 0], u[:, 1]))
        for j, s in enumerate(seeds):
            self.assertTrue(torch.equal(u[:, j], E._uniforms([s], 800, "cpu")[:, 0]))
        for bad in [[], [-1], [True], [1, 1], [2**63]]:
            with self.assertRaises(ValueError):
                E._uniforms(bad, 2, "cpu")

    def test_distribution_and_cdf_boundaries(self):
        # exp(logit / .6) ratios of 1:2:1. U==0 skips earlier masked tokens.
        n = 8192
        draw = E._SeededDraw(list(range(n)), 1, 1, "cpu")
        scores = torch.full((n, 24), -torch.inf)
        scores[:, [3, 9, 23]] = torch.log(torch.tensor([1., 2., 1.])) * .6
        draw.uniforms[0, :4] = torch.tensor([0., .25, .75, .99999], dtype=torch.float64)
        chosen = draw(torch.zeros(n, 1, dtype=torch.long), scores).argmax(-1)
        self.assertEqual(chosen[:4].tolist(), [3, 9, 23, 23])
        self.assertFalse(draw.invalid.item())
        shares = torch.bincount(chosen, minlength=24) / n
        self.assertAlmostEqual(float(shares[[3, 9, 23]].sum()), 1.)
        torch.testing.assert_close(shares[[3, 9, 23]], torch.tensor([.25, .50, .25]),
                                   atol=.025, rtol=0.)
        bad = E._SeededDraw([51], 1, 1, "cpu")
        bad(torch.tensor([[1]]), torch.full((1, 24), -torch.inf))
        self.assertTrue(bad.invalid.item())

    def test_stop_and_text(self):
        self.assertEqual(E._decode(self.tok, [42, E.PAD, E.PAD]),
                         dict(text="42", n_tokens=2, truncated=False))
        self.assertTrue(E._decode(self.tok, [42] * 800)["truncated"])
        self.assertFalse(E._decode(self.tok, [42] * 799 + [E.EOS[0]])["truncated"])
        with self.assertRaises(RuntimeError):
            E._decode(self.tok, [9, E.PAD, 4])
        with self.assertRaises(RuntimeError):
            E._decode(self.tok, [9])
        for raw, expected in [(" <think>draft</think> result  ", "result"),
                              ("<think>unfinished", "")]:
            with patch.object(self.tok, "decode", return_value=raw):
                self.assertEqual(E._decode(self.tok, [6, E.PAD])["text"], expected)

    @patch.object(E, "CAP", 5)
    def test_real_tiny_qwen_forward_and_order(self):
        prompts = ["3 4 6", "10", "3 4 6"]
        seeds = [823, 1 << 60, 1945]
        old_rng = torch.random.get_rng_state()
        old_py = random.getstate()
        call = lambda p, s: E.generate(self.model, self.tok, p, s)
        rows = call(prompts, seeds)
        self.assertEqual(rows, call(prompts[::-1], seeds[::-1])[::-1])
        self.assertEqual(rows, call(prompts, seeds))
        self.assertNotEqual(rows[0]["text"], rows[2]["text"])
        self.assertTrue(torch.equal(old_rng, torch.random.get_rng_state()))
        self.assertEqual(old_py, random.getstate())
        with self.assertRaises(ValueError):
            call(prompts, [2, 3, 2])
        with patch.object(self.model.generation_config, "top_k", 50):
            with self.assertRaises(ValueError):
                call(prompts, seeds)

    def test_batched_early_eos(self):
        def fixed(module, inputs, logits):
            forced = torch.full_like(logits, -100.)
            forced[0, :, E.PAD] = 100.
            forced[1, :, 17 if fixed.first else E.EOS[0]] = 100.
            fixed.first = False
            return forced
        fixed.first = True
        hook = self.model.lm_head.register_forward_hook(fixed)
        try:
            out = E.generate(self.model, self.tok, ["12 13", "11"], [10, 11])
        finally:
            hook.remove()
        self.assertEqual(out, [dict(text="", n_tokens=1, truncated=False),
                               dict(text="17", n_tokens=2, truncated=False)])


if __name__ == "__main__":
    torch.set_num_threads(1)
    unittest.main(verbosity=2)
