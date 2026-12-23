"""Contract tests at the vLLM API boundary. No model weights, CUDA or networking."""
from pathlib import Path
import os
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common_vllm as c
import run_d3_cost_parity as d3


class HF:
    bos_token_id = 1
    eos_token_id = 7
    chat_template = "template-test"

    @classmethod
    def from_pretrained(cls, path, *, local_files_only, trust_remote_code):
        assert local_files_only and not trust_remote_code
        return cls()

    def apply_chat_template(self, messages, **kwargs):
        assert kwargs["enable_thinking"] is False
        return messages[0]["content"] + "<think>\n\n</think>\n"

    def encode(self, text, add_special_tokens):
        assert not add_special_tokens
        return [1] + [5] * (4090 if text.startswith("long") else 2)

    def decode(self, token_ids, skip_special_tokens):
        assert not skip_special_tokens
        return "</think>{}"


class Native:
    eos_token_id = 7
    bos_token_id = 1

    @classmethod
    def from_pretrained(cls, path):
        assert Path(path).is_dir()
        return cls()

    def apply_chat_template(self, messages):
        assert messages[0]["role"] == "user"
        return [1, 5, 5]


class StubLLM:
    def __init__(self, **engine):
        self.engine = engine
        self.__class__.instance = self

    def generate(self, inputs, sampling_params, use_tqdm):
        self.params = sampling_params
        assert not use_tqdm
        results = []
        for prompt in inputs:
            assert prompt == {"prompt_token_ids": [1, 5, 5]}
            choice = NS(token_ids=(10, 11), finish_reason="stop", text="{}")
            results.append(NS(prompt_token_ids=[1, 5, 5], outputs=[choice],
                              metrics=NS(arrival_time=0.5, finished_time=0.75)))
        return results


def fake_cuda(total=40, free=39, count=1):
    return NS(device_count=lambda: count, is_bf16_supported=lambda: True,
              mem_get_info=lambda index: (free * 2**30, total * 2**30),
              get_device_name=lambda index: "NVIDIA H100")


class Engine(unittest.TestCase):
    def test_weight_root_reaches_actual_isolated_child(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory).resolve()
            alias = root / "alias"
            alias.symlink_to(root, target_is_directory=True)
            for i, env in enumerate(({}, {"WEIGHTS": str(alias)},
                                     {"STORY3_WEIGHTS_DIR": str(root)},
                                     {"STORY3_WEIGHTS_DIR": str(alias), "WEIGHTS": str(root)})):
                with self.subTest(i=i), patch.dict(os.environ, env, clear=True):
                    with c.Runner(root / str(i), {}, mock_backend=True) as runner:
                        manifest = c.strict_json((runner.root / "run.json").read_bytes())
                        expected = str(root / c.Q7) if env else None
                        self.assertEqual(manifest["model_paths"][c.Q7], expected)
                        row, = runner.wave(c.Q7, [dict(event_id="probe", prompt="hello")])
                        self.assertNotEqual(row["worker_pid"], os.getpid())
                        self.assertEqual(row["worker_model_path_hash"], c.digest(expected))

    def test_reject_bad_or_missing_weight_roots_before_exec(self):
        for env in ({}, {"WEIGHTS": "relative"}, {"STORY3_WEIGHTS_DIR": ""},
                    {"STORY3_WEIGHTS_DIR": "/path/to/weights"}, {"WEIGHTS": "/$MOUNT/models"},
                    {"WEIGHTS": "/<root>/models"}, {"WEIGHTS": "/"},
                    {"STORY3_WEIGHTS_DIR": "/one", "WEIGHTS": "/two"}):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True), \
                    patch.object(c.subprocess, "Popen") as launch:
                with self.assertRaises(ValueError):
                    c._Session(c.Q7, False, ROOT)._start()
                launch.assert_not_called()


    def test_v0_guidance_is_per_request_and_preserves_schema_order(self):
        class LlamaTokenizer(HF):
            def apply_chat_template(self, messages, **kwargs):
                assert kwargs["date_string"] == "22 Dec 2026"
                return messages[0]["content"]

        schema = dict(type="object", properties={"text": {"type": "string"},
                                                 "action_tag": {"type": "string"}},
                      required=["text", "action_tag"], additionalProperties=False)
        jobs = [dict(prompt="p", sample=True, seed=4, max_tokens=128, json_schema=schema),
                dict(prompt="p", sample=False, seed=5, max_tokens=128)]
        jobs.append(dict(jobs[0], seed=6))
        modules = {
            "torch": NS(__version__="test", cuda=fake_cuda()),
            "transformers": NS(__version__="test", AutoTokenizer=LlamaTokenizer),
            "vllm": NS(__version__="0.8.5.post1", LLM=StubLLM, SamplingParams=dict),
            "vllm.inputs": NS(TokensPrompt=dict),
            "vllm.sampling_params": NS(GuidedDecodingParams=NS),
        }
        with tempfile.TemporaryDirectory(dir=ROOT) as folder, patch.dict(sys.modules, modules), \
                patch.object(c, "cuda_uuid", return_value="MIG"):
            (Path(folder) / c.LLAMA).mkdir()
            infer = c._engine(c.LLAMA, Path(folder))
            session = NS(model=c.LLAMA, mock=False,
                         request=lambda batch: infer(c.strict_json(c.canonical(batch))))
            rows = c.run_vllm_batch_isolated(c.LLAMA, jobs, session=session)
        first, plain, last = StubLLM.instance.params
        guide = first["guided_decoding"]
        self.assertEqual(list(guide.json["properties"]), schema["required"])
        self.assertEqual(guide.backend, "lm-format-enforcer")
        self.assertIsNot(guide, last["guided_decoding"])
        self.assertNotIn("guided_decoding", plain)
        self.assertNotIn("guided_backend", rows[1])
        self.assertEqual(rows[0]["json_schema_hash"], c.digest(schema))
        self.assertEqual(rows[0]["guided_backend"], guide.backend)
        self.assertEqual(c.OFFLINE["VLLM_USE_V1"], "0")

    def test_guidance_fail_closed_and_no_repair(self):
        schema = dict(type="object", properties={"text": {"type": "string"}},
                      required=["text"], additionalProperties=False)
        job = dict(prompt="p", json_schema=schema, mock='Based on input: {"text":"a"}')
        for bad in (None, {}, dict(schema, required=[]), dict(schema, additionalProperties=True),
                    dict(schema, required=["text", "text"]),
                    dict(schema, properties={"answer_key": {}}, required=["answer_key"])):
            with self.assertRaises(ValueError):
                c.run_vllm_batch_isolated(c.LLAMA, [dict(job, json_schema=bad)], mock_backend=True)
        with patch.dict(sys.modules, {"vllm.sampling_params": None}):
            self.assertEqual(c._guidance({}), {})
            with self.assertRaises(ImportError):
                c._guidance(job)
        row, = c.run_vllm_batch_isolated(c.LLAMA, [job], mock_backend=True)
        self.assertEqual(row["text"], job["mock"])
        self.assertEqual(row["guided_backend"], "mock")
        self.assertFalse(row["json_parse_ok"])

    @patch.dict(os.environ, CUDA_VISIBLE_DEVICES="0")
    def test_full_card_small_models_and_mig(self):
        for model in c.MODELS:
            full = c._check_device(model, fake_cuda(80, 76))
            self.assertEqual(full["hardware_tag"], "cluster-H100-80GB")
            self.assertFalse(full["is_mig"])
        self.assertEqual(c._check_device(c.Q14, fake_cuda())["hardware_tag"], "cluster-MIG-40GB")
        self.assertFalse(c._device_class("A100-SXM4-40GB", 40 << 30)["is_mig"])
        self.assertTrue(c._device_class("A100 MIG 3g.40gb", 40 << 30)["is_mig"])
        with patch.dict(os.environ, CUDA_VISIBLE_DEVICES="MIG-example"):
            self.assertTrue(c._device_class("A100", 40 << 30)["is_mig"])
        other = fake_cuda(96, 92)
        other.get_device_name = lambda index: "Other accelerator"
        self.assertNotIn("H100", c._check_device(c.Q32, other)["hardware_tag"])

    def test_resume_binds_run_wide_hardware(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder, \
                patch.dict(os.environ, {"STORY3_WEIGHTS_DIR": folder}, clear=True):
            with c.Runner(folder, {}) as runner:
                stamp = dict.fromkeys(("model_assets", "template_hash", "probe_hash", "stop_ids",
                                       "tokenizer_mode", "torch", "transformers", "vllm"), "pinned")
                row = dict(stamp, run_id=runner.run_id, event_id="a", model_id=c.Q7,
                           worker_sandbox_mode="landlock", **c._device_class("H100", 80 << 30))
                runner.store.append_batch([row])
            with c.Runner(folder, {}, resume=True) as resumed:
                resumed._bind_runtime(dict(row, gpu_uuid="GPU-a-different-allocation"))
                for model in (c.Q7, c.MINI):
                    with self.assertRaisesRegex(ValueError, "hardware changed"):
                        resumed._bind_runtime(dict(row, model_id=model, hardware_tag="cluster-MIG-40GB"))
                for mode in ("software_only", "mock_audit", None):
                    with self.assertRaisesRegex(ValueError, "Landlock"):
                        resumed._bind_runtime(dict(row, worker_sandbox_mode=mode))

    def test_device_rejects_insufficient_or_wrong_allocation(self):
        for model, cuda in ((c.Q32, fake_cuda()), (c.Q14, fake_cuda(count=2)),
                            (c.Q7, fake_cuda(free=30)), (c.Q14, fake_cuda(34, 33))):
            with self.assertRaises(RuntimeError):
                c._check_device(model, cuda)
        self.assertTrue(c._check_device(c.M24, fake_cuda(80, 76)))

    def exercise(self, model, native):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder) / model
            root.mkdir()
            if native:
                for name in ("params.json", "tekken.json", "consolidated.safetensors"):
                    (root / name).write_text("{}")
            else:
                (root / "generation_config.json").write_text('{"eos_token_id":[7,8]}')
            modules = {
                "torch": NS(__version__="test", cuda=fake_cuda()),
                "transformers": NS(__version__="test", AutoTokenizer=HF),
                "vllm": NS(__version__="test", LLM=StubLLM, SamplingParams=dict),
                "vllm.inputs": NS(TokensPrompt=dict),
                "vllm.sampling_params": NS(GuidedDecodingParams=NS),
                "vllm.transformers_utils.tokenizers.mistral": NS(MistralTokenizer=Native),
            }
            with patch.dict(sys.modules, modules), \
                    patch.object(c, "cuda_uuid", return_value="MIG-test"):
                infer = c._engine(model, root.parent)
                jobs = [dict(prompt="p", sample=sample, seed=42, max_tokens=128) for sample in (True, False)]
                if native:
                    jobs[0]["json_schema"] = d3.GUIDES["proxy"]
                    jobs[1]["json_schema"] = d3.GUIDES["evidence"]
                else:
                    jobs.insert(1, dict(jobs[0], prompt="long"))
                result = infer(jobs)
            instance = StubLLM.instance
            self.assertFalse(instance.engine["enable_prefix_caching"])
            first, second = instance.params
            self.assertEqual((first["temperature"], first["top_p"]), (0.6, 0.95))
            self.assertEqual((second["temperature"], second["top_p"]), (0., 1.))
            self.assertEqual(result[0]["latency_ms"], 250)
            self.assertEqual((result[0]["token_in"], result[0]["token_out"]), (3, 2))
            self.assertEqual(result[0]["raw_think"], not native)
            if native:
                self.assertEqual(instance.engine["load_format"], "mistral")
                for params, stage in ((first, "proxy"), (second, "evidence")):
                    guide = params["guided_decoding"]
                    self.assertEqual(guide.backend, "lm-format-enforcer")
                    self.assertEqual(guide.json, d3.GUIDES[stage])
            else:
                self.assertEqual(result[1]["finish_reason"], "context")
                self.assertEqual(first["stop_token_ids"], [7, 8])
            binding = NS(mock_backend=False, runtime={})
            result[0]["worker_sandbox_mode"] = "landlock"
            c.Runner._bind_runtime(binding, dict(result[0], model_id=model))
            with self.assertRaisesRegex(ValueError, "changed"):
                c.Runner._bind_runtime(binding, dict(result[0], model_id=model, probe_hash="changed"))

    def test_pretokenized_qwen(self):
        self.exercise(c.Q14, False)

    def test_native_mistral(self):
        self.exercise(c.MINI, True)


if __name__ == "__main__":
    unittest.main()
