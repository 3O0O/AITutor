"""Exercise the pinned release with an in-memory transport and no credentials."""
import contextlib
import copy
import io
import json
import re
from collections import Counter
from importlib.metadata import version
from pathlib import Path
import sys
import tempfile
import types
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3] / "third_party" / "LongTutor"
sys.path.insert(0, str(ROOT / "scripts"))


def forbid_network(event, args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise AssertionError(f"Offline audit forbids {event}")


def forbid_client(*args, **kwargs):
    raise AssertionError("Offline audit forbids SDK client construction")


sys.addaudithook(forbid_network)
fake_sdk = types.ModuleType("openai")
fake_sdk.OpenAI = forbid_client
sys.modules["openai"] = fake_sdk
import compute_ai_tutor_eval_metrics as metrics
import eval_ai_tutor as tutor
from openai_helper import extract_json
from rouge_score.rouge_scorer import RougeScorer

SCORE_KEYS = ("history_score", "strategy_score", "coherence_score",
              "comprehension_score", "overall_score")
CFG = metrics.GradeConfig("offline-fixture", 0, 2500, 2, False)


def score_reply(value):
    return json.dumps({**dict.fromkeys(SCORE_KEYS, value), "reason": "mock fixture"})


def summarize(row):
    return {k: row[k] for k in ("memory_correct", "diagnosis_correct",
                                "content_scores", "content_reason", "rouge_l")}


def main():
    result = {"rouge_score_version": version("rouge-score")}
    golds = list(metrics._iter_jsonl(ROOT / "data/XES3G5M/human_an_updated.jsonl"))
    gold = golds[0]
    queries = [m["query"] for m in gold["memory"]]
    cfg = types.SimpleNamespace(model="offline-fixture", temperature=0,
                                max_completion_tokens=3000, debug=False)

    parser = {}
    for label, candidate in {
        "empty": "", "garbage": "bad answer", "broken": "{invalid}",
        "two_objects": '{"match":true} {"match":false}',
        "fenced": '```json\n{"match":false}\n```',
        "array_with_one_object": '[{"match":true}]',
    }.items():
        try:
            parser[label] = extract_json(candidate)
        except ValueError as exc:
            parser[label] = type(exc).__name__
    assert parser == {"empty": None, "garbage": None, "broken": "JSONDecodeError",
                      "two_objects": "JSONDecodeError", "fenced": {"match": False},
                      "array_with_one_object": {"match": True}}
    result["extract_json"] = parser

    skeleton = dict(memory=[], diagnosis="Conceptual Gap", strategy="Conceptual Explanation",
                    reason="", content="")
    inference = {
        "empty_list_empty_texts_valid": tutor._validate_output(skeleton, queries) is None,
        "lowercase_diagnosis": tutor._validate_output({**skeleton, "diagnosis": "conceptual gap"}, queries),
        "wrong_strategy": tutor._validate_output({**skeleton, "strategy":"Retrieval Practice"}, queries),
        "missing_answer": tutor._validate_output({**skeleton, "memory":[{"id":"Q1"}]}, queries),
    }
    assert inference["empty_list_empty_texts_valid"] and inference["lowercase_diagnosis"] == "bad_diagnosis"
    assert inference["wrong_strategy"] == "strategy_not_match"
    responses = [{"id":"Q1", "answer":"first"}, {"id":" q1 ", "answer":None}, {"id":"bogus", "answer":"last"}]
    with patch.object(tutor, "chat_completion_with_retry", return_value=json.dumps({**skeleton, "memory":responses})):
        aligned = tutor.process_one_sample(cfg, {}, gold)["memory"]
    inference["duplicate_id_null_unknown_id_aligned"] = aligned
    assert [it["answer"] for it in aligned] == ["None", "", ""]
    with patch.object(tutor, "chat_completion_with_retry", return_value="{broken}") as transport:
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                tutor.process_one_sample(cfg, {}, gold)
            except (RuntimeError, UnboundLocalError) as exc:
                inference["all_malformed"] = [transport.call_count, type(exc).__name__]
    assert inference["all_malformed"] == [5,"UnboundLocalError"]
    result["inference"] = inference

    with patch.object(metrics, "chat_completion_with_retry", side_effect=AssertionError("unexpected mock call")) as t:
        empty = metrics._process_one_sample(key=gold["_key"], pred={}, gold=gold, grade_cfg=CFG)
        absent = metrics._process_one_sample(key="malformed-gold", pred={}, gold={}, grade_cfg=CFG)
        assert t.call_count == 0
    assert empty["memory_correct"] == [False] * 3 and empty["diagnosis_correct"] is False
    assert set(empty["content_scores"].values()) == {1} and empty["rouge_l"] == 0
    assert absent["memory_correct"] == [True] * 3 and absent["diagnosis_correct"] is False
    result["empty_prediction_real_gold"] = {"_key":gold["_key"], **summarize(empty)}
    result["absent_gold_and_pred_memory"] = absent["memory_correct"]

    wrong = {**skeleton, "memory":[{"answer":"nonsense"} for _ in queries],
             "diagnosis":"wrong label", "content":"nonsense"}
    def mock_wrong(**kwargs):
        return '{"match":false}' if kwargs["messages"][1]["content"].startswith("TASK:") else score_reply(1)

    for label, effect in [("judge_false_low", mock_wrong),
                          ("judge_unparseable", lambda **kwargs: "{broken}"),
                          ("judge_transport_error", OSError("offline simulated transport failure"))]:
        with patch.object(metrics, "chat_completion_with_retry", side_effect=effect) as t:
            graded = metrics._process_one_sample(key=gold["_key"], pred=wrong, gold=gold, grade_cfg=CFG)
        assert graded["memory_correct"] == [False] * 3 and graded["diagnosis_correct"] is False
        assert graded["content_scores"] == (dict.fromkeys(SCORE_KEYS, 1) if label == "judge_false_low" else None)
        result[label] = {"mock_calls":t.call_count, **summarize(graded)}
    assert result["judge_unparseable"]["mock_calls"] == 10 and result["judge_transport_error"]["mock_calls"] == 5

    match_inputs = {}
    for value in ("false", False, 1):
        with patch.object(metrics, "chat_completion_with_retry", return_value=json.dumps({"match":value})) as t:
            matched = metrics._judge_match_with_gpt(CFG, task="memory", query="q", gold_answer="a", pred_answer="b")
        match_inputs[json.dumps(value)] = [matched,t.call_count]
    assert list(match_inputs.values()) == [[None,2],[False,1],[None,2]]
    result["match_schema"] = match_inputs

    coercions = {}
    for v in (True, 4.9, "5", 0, 6):
        with patch.object(metrics, "chat_completion_with_retry", return_value=score_reply(v)):
            scores, _, err = metrics._grade_content_with_gpt(CFG, "wrong", "reference")
        coercions[json.dumps(v)] = scores["overall_score"] if scores else err
    assert list(coercions.values()) == [1,4,5,"bad_history_score","bad_history_score"]
    result["scale_coercions"] = coercions
    em = metrics._exact_match_memory
    result["whitespace_and_case"] = [
        em({"answer":"A B"},{"answer":" A\nB "}), em({"answer":"Unknown"},{"answer":"unknown"})]
    assert result["whitespace_and_case"] == [True, False]
    unknown_floor = [
        sum(em(row["memory"][slot], {"answer":"Unknown"}) for row in golds)
        for slot in range(len(metrics.MEM_TYPES))
    ]
    result["always_unknown_exact_floor"] = {
        "samples":len(golds), "correct_by_position":unknown_floor,
        "joint_correct":sum(unknown_floor), "joint_slots":len(golds) * len(metrics.MEM_TYPES),
    }

    scorer = RougeScorer(["rougeL"], use_stemmer=True)
    def rouge(pred, ref):
        return scorer.score(ref, pred)["rougeL"].fmeasure
    result["rouge_controls"] = {
        "identical_chinese":rouge("正确", "正确"), "opposite_chinese_shared_digit":rouge("正确1","错误1"),
        "identical_english":rouge("correct", "correct")}
    assert list(result["rouge_controls"].values()) == [0.0, 1.0, 1.0]
    self_scores = Counter(rouge(r["content"], r["content"]) for r in golds)
    result["expert_gold_content_copied_rouge_l"] = dict(sorted(self_scores.items()))
    assert sum(self_scores.values()) == len(golds)
    ascii_scores = Counter(rouge(re.sub(r"[^A-Za-z0-9]+", " ", r["content"]), r["content"]) for r in golds)
    result["ascii_letters_and_digits_only_vs_expert_gold_rouge_l"] = dict(sorted(ascii_scores.items()))
    assert ascii_scores == self_scores
    result["diagnosis_support_file_order"] = {
        label: dict(sorted(Counter(r["diagnosis"] for r in rows).items()))
        for label, rows in (("first_500", golds[:500]), ("all", golds))
    }

    # Exercise the release CLI aggregator; one mocked equivalent label, one failed content grade.
    # Both gold labels are identical. Semantic accuracy and raw-label macro-F1 then diverge.
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        gold_rows, pred_rows = [], []
        for i in range(2):
            r = copy.deepcopy(gold)
            r["_key"] = f"mock-{i}"
            gold_rows.append(r)
            p = copy.deepcopy(r)
            if i == 1:
                p["diagnosis"] = p["diagnosis"].lower()
                p["content"] = "MALFORMED-JUDGE"
            pred_rows.append(p)
        for fname, docs in (("gold", gold_rows), ("pred", pred_rows)):
            (directory / fname).write_text("".join(json.dumps(r) + "\n" for r in docs))
        def mock_summary(**kwargs):
            prompt = kwargs["messages"][1]["content"]
            if prompt.startswith("TASK:diagnosis"):
                return '{"match":true}'
            return "{broken}" if "MALFORMED-JUDGE" in prompt else score_reply(5)
        buf = io.StringIO()
        with patch.object(metrics, "chat_completion_with_retry", side_effect=mock_summary), contextlib.redirect_stdout(buf):
            status = metrics.main(["--pred",str(directory/"pred"),"--gold",str(directory/"gold"),
                "--out",str(directory/"out"),"--workers","1","--max_retries","2","--model","offline-fixture"])
        assert status == 0
        stdout = buf.getvalue()
        summary = json.loads(stdout[stdout.index('{\n  "pred":'):])
    result["two_sample_summary"] = {k:summary[k] for k in ("samples","diagnosis","diagnosis_macro_f1","content")}
    assert summary["diagnosis"]["acc"] == 1.0 and summary["diagnosis_macro_f1"] == 0.333
    assert summary["content"]["scored"] == 1 and summary["content"]["avg_scores"]["overall_score"] == 5.0
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
