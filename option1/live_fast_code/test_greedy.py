"""CPU checks for the canary schedule and fail-closed controls."""
import logging
import sys
import unittest
import warnings
from types import SimpleNamespace as NS
from unittest.mock import patch

import greedy as g


class FakeModel:
    dtype, training = "bf16", False
    config = NS(_attn_implementation="sdpa")

    def __init__(self):
        self.generation_config = NS(do_sample=True, repetition_penalty=1.05)

    def _prepare_generation_config(self, cfg, use_model_defaults=None):
        if use_model_defaults is not False:
            cfg.do_sample = True
        return cfg, {}

    def _prepare_special_tokens(self, *args, **kwargs):
        pass

    def _get_logits_processor(self, logits_processor, **kwargs):
        return list(logits_processor)


class TestGreedy(unittest.TestCase):
    def setUp(self):
        self.model = FakeModel()
        self.saved = self.model.generation_config
        self.modules = patch.dict(sys.modules, {
            "transformers": NS(GenerationConfig=NS, __version__="4.51.3"), "torch": NS(bfloat16="bf16")})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def test_frozen_schedule(self):
        calls = []
        for tag, width in (("Q", 4672), ("TR", 2496)):
            panel = list(g.specs(tag))
            self.assertEqual(len(panel), 19)
            self.assertEqual([s[3] for s in panel].count(width), 10)
            self.assertEqual(sum(s[4] for s in panel), 4)
            self.assertEqual(panel[-1][1], "forced")
            self.assertEqual(panel[8][2], [0]*16)
            self.assertEqual(panel[4][2], [(7*i+5) % 16 for i in range(16)])
            self.assertEqual([s[0] for s in panel[1::2]], [s[0]+".replay" for s in panel[:-1:2]])
            calls.extend(s[0] for s in panel)
        self.assertEqual(len(set(calls)), 38)

    def test_reference_choices(self):
        owners = [13, 0, 1, 2]
        self.assertEqual(g.expected_ids("binary", owners), [[32, 151645]]*2+[[33, 151645], [32, 151645]])
        for test in ("free", "forced"):
            self.assertEqual(g.expected_ids(test, owners), [[33, 151645], [32, 151645]]*2)

    def test_reject_token_id_change(self):
        with self.assertRaisesRegex(RuntimeError, "token IDs"):
            g.encode(NS(pad_token_id=0, eos_token_id=1))

    def test_reject_chat_template_change(self):
        bad = NS(pad_token_id=g.PAD, eos_token_id=g.EOS, encode=lambda s, **kw: [32+"AB".index(s)],
                 apply_chat_template=lambda *a, **kw: [1, 2, 3])
        with self.assertRaisesRegex(RuntimeError, "input changed"):
            g.encode(bad)

    def test_generation_defaults_suppressed(self):
        resolved = g.resolve(self.model, 64, 4, [object()])
        self.assertIs(resolved.do_sample, False)
        self.assertEqual(resolved.repetition_penalty, 1.)
        self.assertIsNone(resolved.temperature)
        self.assertEqual(resolved.max_new_tokens, 4)

    def test_reject_override_and_hidden_processor(self):
        with patch.object(self.model, "_get_logits_processor", return_value=[object()]):
            with self.assertRaisesRegex(RuntimeError, "processor"):
                g.resolve(self.model, 64, 8, [])
        cfg = NS(**g.GREEDY, max_new_tokens=4)
        cfg.repetition_penalty = 1.05
        with patch.object(self.model, "_prepare_generation_config", return_value=(cfg, {})):
            with self.assertRaisesRegex(RuntimeError, "override"):
                g.resolve(self.model, 64, 4, [])

    def test_no_override_warning(self):
        with self.assertRaisesRegex(RuntimeError, "generation warning"), g.no_overrides():
            logging.getLogger("transformers.generation.utils").warning("default values have been modified")
        with self.assertRaises(UserWarning), g.no_overrides():
            warnings.warn("Generation config default values have been modified")

    def test_restore_native_config_on_stop(self):
        def halt():
            self.assertFalse(self.model.generation_config.do_sample)
            raise RuntimeError("guard stop")
        with patch.object(g, "encode", return_value={}), self.assertRaisesRegex(RuntimeError, "guard"):
            g.check("Q", self.model, None, halt)
        self.assertIs(self.model.generation_config, self.saved)

    def test_same_layout_must_replay(self):
        with patch.object(g, "encode", return_value={}), patch.object(
                g, "run_control", side_effect=[([], "x"), ([], "y")]) as run:
            with self.assertRaisesRegex(RuntimeError, "failed identical-layout replay"):
                g.check("TR", self.model, None, lambda: None)
            self.assertEqual(run.call_count, 2)
        self.assertIs(self.model.generation_config, self.saved)

    def test_reject_unpinned_output(self):
        with patch.object(g, "encode", return_value={}), patch.object(g, "run_control", return_value=([], "x")):
            with self.assertRaisesRegex(RuntimeError, "archived layout"):
                g.check("TR", self.model, None, lambda: None)
        self.assertIs(self.model.generation_config, self.saved)
