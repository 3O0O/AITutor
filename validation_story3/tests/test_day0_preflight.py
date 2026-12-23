"""Day-0 checks use only stub tokenizers, local objects and synthetic service responses."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import day0_910b_preflight as day0
sys.path.pop(0)
import common_vllm as runner


def good_response():
    return dict(choices=[dict(message=dict(content="A small hint."), finish_reason="stop")],
                usage=dict(prompt_tokens=30, completion_tokens=4, total_tokens=34))


@pytest.mark.parametrize("failure,ordinal", [
    ("empty", 1), ("length", 20), ("no_usage", 21), ("no_prompt_count", 39), ("zero", 40),
    ("empty", 41), ("zero", 55), ("length", 60), ("think", 69), ("bad_total", 70),
])
def test_service_checks_every_request(monkeypatch, tmp_path, failure, ordinal):
    payloads = []

    def chat(_url, _key, payload):
        payloads.append(payload)
        data = good_response()
        if len(payloads) == ordinal:
            choice = data["choices"][0]
            if failure == "empty":
                choice["message"]["content"] = " "
            if failure == "length":
                choice["finish_reason"] = "length"
            if failure == "no_usage":
                del data["usage"]
            if failure == "no_prompt_count":
                del data["usage"]["prompt_tokens"]
            if failure == "zero":
                data["usage"].update(completion_tokens=0, total_tokens=30)
            if failure == "think":
                choice["message"]["content"] = "<think>private sample</think>"
            if failure == "bad_total":
                data["usage"]["total_tokens"] = 2
        return data

    monkeypatch.setattr(day0, "openai_chat", chat)
    target = tmp_path / "receipt.json"
    assert day0.main(["--mode", "openai", "--model", runner.Q14, "--out", str(target)]) != 0
    assert len(payloads) == 70
    assert all(len(p["messages"]) == 1 and p["messages"][0]["role"] == "user"
               and p["chat_template_kwargs"] == {"enable_thinking": False} for p in payloads)
    assert [p["temperature"] for p in payloads] == [0.0] * 40 + [0.6] * 30
    receipt = json.loads(target.read_bytes())
    assert receipt["status"] == receipt["inference_check"]["status"] == "FAIL"
    assert list(receipt["inference_check"]["failed_requests"]) == [str(ordinal)]
    assert "private sample" not in target.read_text()


@pytest.mark.parametrize("failure", ["empty", "length"])
def test_identical_bad_outputs_never_pass(monkeypatch, failure):
    response = good_response()
    if failure == "empty":
        response["choices"][0]["message"]["content"] = ""
    else:
        response["choices"][0]["finish_reason"] = "length"
    monkeypatch.setattr(day0, "openai_chat", Mock(return_value=response))
    result = day0.run_openai_preflight("", "", runner.Q7, 32)
    assert result["status"] == "FAIL" and len(result["failed_requests"]) == 70
    assert result["greedy_exact_repeat_match"] == "0/20"


def test_service_pass_and_sanitized_exception(monkeypatch, tmp_path):
    chat = Mock(return_value=good_response())
    monkeypatch.setattr(day0, "openai_chat", chat)
    result = day0.run_openai_preflight("", "", runner.LLAMA, 32)
    assert chat.call_count == result["checked_requests"] == 70
    assert result["status"] == "PASS" and result["greedy_exact_repeat_match"] == "20/20"
    assert result["greedy_total_completion_tokens"] == 160
    assert result["k6_total_completion_tokens"] == 120
    assert chat.call_args.args[2]["chat_template_kwargs"] == {"date_string": "22 Dec 2026"}
    chat.side_effect = RuntimeError("diagnostic value to redact")
    out = tmp_path / "receipt.json"
    assert day0.main(["--mode", "openai", "--out", str(out)]) != 0
    assert json.loads(out.read_bytes())["status"] == "FAIL"
    assert "diagnostic value" not in out.read_text()


def test_native_unavailable_before_loading_weights(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(npu=SimpleNamespace(is_available=lambda: False)))
    monkeypatch.setitem(sys.modules, "torch_npu", SimpleNamespace())
    hf = Mock()
    monkeypatch.setitem(sys.modules, "transformers", hf)
    out = tmp_path / "receipt.json"
    assert day0.main(["--mode", "torch_npu", "--model-path", "dummy", "--out", str(out)]) != 0
    receipt = json.loads(out.read_bytes())
    assert receipt["status"] == receipt["npu"]["status"] == "FAIL"
    assert receipt["inference_check"]["status"] == "UNVERIFIED"
    with pytest.raises(day0.CheckError, match="NPU unavailable"):
        day0.run_torch_npu_preflight("dummy", 32)
    assert not hf.mock_calls


class Tokenizer:
    chat_template = {"default": "synthetic template"}
    eos_token_id = pad_token_id = 2
    bos_token_id = 1

    def __len__(self):
        return 512

    def apply_chat_template(self, msgs, **opts):
        assert msgs == [{"role": "user", "content": "Template probe"}]
        assert opts == dict(enable_thinking=False, tokenize=False, add_generation_prompt=True)
        return "Probe<think>\n</think>"

    def encode(self, text, add_special_tokens):
        return [1] * int(add_special_tokens) + [1, 3, 4]

    def decode(self, ids, skip_special_tokens):
        return "<think>" if 9 in ids and not skip_special_tokens else "Hint"


def test_template_hash_and_native_suffix(monkeypatch, tmp_path):
    tok = Tokenizer()
    monkeypatch.setattr(day0, "_hf_tokenizer", lambda path: tok)
    (tmp_path / "generation_config.json").write_text('{"eos_token_id":[2,5]}')
    result = day0.inspect_tokenizer(str(tmp_path), runner.Q32)
    assert result["chat_template_sha256"] == runner.digest(tok.chat_template)
    assert result["probe_hash"] == runner.digest(runner.render_ids(tok, runner.Q32, "Template probe"))
    assert result["stop_ids"] == [2, 5] and result["duplicate_bos_when_add_special_tokens_true"]
    for end in [2, 5]:
        for padding in [[], [2, 2]]:
            assert day0._generated_suffix(tok, [3, end] + padding, [2, 5]) == [3, end]
    for invalid in [[2, 2], [3, 4], [3, 2, 3], [9, 5]]:
        with pytest.raises(day0.CheckError):
            day0._generated_suffix(tok, invalid, [2, 5])
