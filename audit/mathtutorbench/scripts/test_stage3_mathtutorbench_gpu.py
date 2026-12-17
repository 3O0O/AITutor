"""Offline verification of the frozen Stage 3 GPU runner. Run with python -B."""

from __future__ import annotations

import __future__
import ast
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack, nullcontext, redirect_stdout
from hashlib import sha256
import io
import json
import logging
import math
import os
from pathlib import Path
import random
import re
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unicodedata
import unittest
from unittest import mock
from urllib.error import HTTPError
import warnings
import weakref

sys.dont_write_bytecode = True
os. environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import numpy as np
import run_stage3_mathtutorbench_gpu as run

try:
    from sklearn.metrics import f1_score as sklearn_f1
except ModuleNotFoundError as exc:
    if exc.name != "sklearn":
        raise
    sklearn_f1 = None

AUDIT = Path(__file__).resolve().parents[1]
DATA = AUDIT / "data"
UPSTREAM = AUDIT.parents[1] / "third_party" / "MathTutorBench"
LOCATION = "mistake_location"
BRIDGES = {"scaffolding_generation": "mathdial_bridge",
           "scaffolding_generation_hard": "mathdial_bridge_hard"}
ARMS = ("direct", "m2_prompt_only", "m2_structured")
RM_FILE = "reward_model/compute_scaffolding_score.py"
REQUESTS_SHA = "806148341773cde6e99e3425da0b8d6a166231b7b2fb8221e8a223503b07d3c7"
KEY_SHA = "1a057018f07efdc69909a0b42a8422c2893f117931eb71103319f761c83623bf"
REPLIES = ("Try drawing a box.", "What can you label?", "Which quantity belongs in the box?")
PRIVATE_MARKER = "UNSCORED_FIXTURE_VALUE"


def source_method(file, name, **dependencies):
    """Run the original function body, omitting imports and GPU-only decorators."""
    path = UPSTREAM / file
    scope = ast.parse(path.read_text()).body
    for part in name.split("."):
        node = next(item for item in scope if getattr(item, "name", "") == part)
        scope = node.body
    node.decorator_list = []
    namespace = {"re": re, **dependencies}
    module = ast.Module(body=[node], type_ignores=[])
    exec(compile(module, str(path), "exec", flags=__future__.annotations.compiler_flag), namespace)
    return namespace[node.name]


def source_system_prompt():
    for node in ast.parse((UPSTREAM / RM_FILE).read_text()).body:
        if isinstance(node, ast.Assign) and node.targets[0].id == "SYSTEM_PROMPT":
            return ast.literal_eval(node.value)
    raise AssertionError("Missing upstream SYSTEM_PROMPT")


@contextmanager
def disconnected():
    """Fail immediately on DNS lookup or socket connection."""
    with ExitStack() as patches:
        for obj, name in ((socket, "getaddrinfo"), (socket.socket, "connect"), (socket.socket, "connect_ex")):
            patches.enter_context(mock.patch.object(obj, name, side_effect=AssertionError("Network attempted")))
        yield


def stdlib_cli(*args):
    """Run the actual script in a fresh interpreter with no site packages or network."""
    harness = """
import runpy, sys
def check(event, args):
    if event in ("socket.getaddrinfo", "socket.connect"):
        raise AssertionError("Network attempted")
sys.addaudithook(check)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    runner = Path(run.__file__).resolve()
    return subprocess.run([sys.executable, "-I", "-B", "-S", "-c", harness, str(runner), *args],
                          check=True, capture_output=True, text=True)


def read_json(path):
    return json.loads(path.read_bytes())


def step_json(value):
    return json.dumps({"private_solution": PRIVATE_MARKER, "step_audit": "Check each line.",
                       "first_error_step": value})


def reply_json(reply):
    return json.dumps({"private_solution": PRIVATE_MARKER, "key_condition_check": "Check units.",
                       "student_demonstrated": "The student named a unit.", "teacher_reply": reply})


class Tensor(np.ndarray):
    """NumPy array with the CPU/GPU transfer interface used by the wrappers."""

    def __new__(cls, values):
        return np.asarray(values).view(cls)

    def to(self, device):
        return self

    def cpu(self):
        return self


class Batch(dict):
    def to(self, device):
        return self


class TinyTokenizer:
    eos_token_id = 1
    pad_token_id = 2
    model_max_length = 4096

    def __init__(self):
        self.texts = {1: "", 2: ""}
        self.tokens = {}
        self.prompt_calls = []
        self.template_calls = []

    def token(self, text):
        if text not in self.tokens:
            token_id = len(self.texts) + 10
            self.tokens[text] = token_id
            self.texts[token_id] = text
        return self.tokens[text]

    def encode(self, text, *, add_special_tokens):
        assert add_special_tokens is False
        return [self.token(text)]

    def decode(self, ids, **kwargs):
        return "".join(self.texts[int(token)] for token in ids)

    def __call__(self, text, *, add_special_tokens, return_tensors="pt", **kwargs):
        self.prompt_calls.append((text, add_special_tokens))
        ids = self.encode(text, add_special_tokens=add_special_tokens)
        return Batch(input_ids=Tensor([ids]), attention_mask=Tensor([[1] * len(ids)]))

    def apply_chat_template(self, messages, **kwargs):
        self.template_calls.append((messages, kwargs))
        if kwargs.get("tokenize") is False:
            assert kwargs["add_generation_prompt"] is True
            return "\n".join(m["content"] for m in messages) + "\n<assistant>"
        assert kwargs == {"tokenize": True, "return_tensors": "pt"}
        # Lossless stand-in for the RM wire tokenization.
        return Tensor([[self.token(json.dumps(messages, ensure_ascii=False))]])


class TinyLM:
    device = "cuda"
    generation_config = SimpleNamespace(eos_token_id=[1, 3], pad_token_id=2)
    config = SimpleNamespace(eos_token_id=1, max_position_embeddings=4096, pad_token_id=2)

    def __init__(self, tokenizer):
        self.tokenizer = tokenizer
        self.calls = []
        self.eval_called = False
        self.fail_at = None

    def eval(self):
        self.eval_called = True
        return self

    def generate(self, input_ids, *, do_sample, max_new_tokens, **kwargs):
        assert do_sample is False
        if self.fail_at == len(self.calls):
            raise RuntimeError("simulated Slurm interruption")
        prompt = self.tokenizer.decode(input_ids[0])
        self.calls.append((prompt, max_new_tokens))
        if max_new_tokens == 640:
            result = step_json(1)
        elif max_new_tokens == 512:
            result = reply_json(REPLIES[2])
        elif max_new_tokens == 8:
            result = "The step is 2." if prompt.startswith("Privately solve") else "0"
        else:
            assert max_new_tokens == 96
            result = REPLIES[int("Privately solve and verify" in prompt)]
        return Tensor([list(input_ids[0]) + [self.tokenizer.token(result), 1]])


class TinyRM:
    device = "cuda"

    def __init__(self, tokenizer):
        self.tokenizer = tokenizer
        self.calls = []

    def eval(self):
        return self

    def modules(self):
        return [self]

    def __call__(self, ids):
        conversation = json.loads(self.tokenizer.decode(ids[0]))
        self.calls.append(conversation)
        # Reference logits equal the middle arm exactly. A second scalar catches
        # any accidental class-axis max/softmax in place of upstream logits[0][0].
        logit = dict(zip(REPLIES, (0.25, 1.0, 3.75))).get(conversation[-1]["content"], 1.0)
        return SimpleNamespace(logits=Tensor([[logit, 13.0]]))


class FrozenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = run.build_requests()
        cls.key = read_json(DATA / "pilot_key.json")
        cls.frozen = {r["id"]: r for r in map(json.loads, (DATA / "pilot_requests.jsonl").read_bytes().splitlines())}

    def test_digests_counts_and_pairing(self):
        self.assertEqual(sha256((DATA / "pilot_requests.jsonl").read_bytes()).hexdigest(), REQUESTS_SHA)
        self.assertEqual(sha256((DATA / "pilot_key.json").read_bytes()).hexdigest(), KEY_SHA)
        self.assertEqual(len(self.rows), 216)
        self.assertEqual(len({r["id"] for r in self.rows}), 216)
        self.assertEqual(self.rows, run.build_requests())
        unit_arms = defaultdict(list)
        for r in self.rows:
            unit_arms[r["task"], r["source_index"], r["variant"]].append(r["arm"])
        self.assertEqual(len(unit_arms), 72)
        self.assertTrue(all(sorted(arms) == sorted(ARMS) for arms in unit_arms.values()))
        for arm in ARMS:
            counts = Counter(r["task"] for r in self.rows if arm == r["arm"])
            self.assertEqual(counts, {LOCATION: 40, **dict.fromkeys(BRIDGES, 16)})
        step_pairs = {(i, variant) for task, i, variant in unit_arms if task == LOCATION}
        self.assertEqual(set(Counter(i for i, _ in step_pairs).values()), {2})
        self.assertEqual(len({i for i, _ in step_pairs}), 20)

    def test_exact_native_prompts_and_policy(self):
        by_unit = {(v["task"], v["source_index"], v["variant"], v["arm"]): self.frozen[k]
                   for k, v in self.key.items()}
        tokenizer = TinyTokenizer()
        for r in self.rows:
            if r["arm"] == "m2_structured":
                continue
            name = "direct" if r["arm"] == "direct" else "m2"
            native = by_unit[r["task"], r["source_index"], r["variant"], name]
            with self.subTest(id=r["id"]):
                self.assertEqual(run.render_prompt(r, tokenizer), native["prompt"])
                self.assertEqual(r["stop"], native["stop"])
                self.assertEqual(r["max_new_tokens"], native["max_tokens"])
                self.assertEqual(r["prompt"].startswith("<|im_start|>system"), r["task"] in BRIDGES)
        self.assertFalse(tokenizer.template_calls)

    def test_structured_prompts_against_native_source_formatters(self):
        format_step = source_method("tasks/mistake_location.py", "MistakeLocationTask._format_dataset")
        steps = read_json(DATA / "stepverify" / "stepverify.json")
        load_bridge = source_method("dataloaders/mathbridge.py", "MathBridge.load", json=json)
        bridges = {t: load_bridge(SimpleNamespace(file_path=UPSTREAM / "datasets" / (name + ".json")))
                   for t, name in BRIDGES.items()}
        tokenizer = TinyTokenizer()
        for r in (r for r in self.rows if r["arm"] == "m2_structured"):
            with self.subTest(id=r["id"]):
                text = run.render_prompt(r, tokenizer)
                self.assertIn("private_solution", text)
                i = r["source_index"]
                if r["task"] == LOCATION:
                    native = format_step(None, [steps[i]])[int(r["variant"] == "correct")]
                    self.assertIn(native["question"], text)
                    self.assertEqual(r["student_solution"], native["student_solution"])
                    self.assertIn(native["student_solution"].replace(r"\n", "\n"), text.replace(r"\n", "\n"))
                    self.assertIn("first_error_step", text)
                    self.assertIn("step_audit", text)
                    self.assertEqual(r["target"], native["error_step"])
                    self.assertEqual(r["max_new_tokens"], 640)
                else:
                    native = bridges[r["task"]][i]
                    self.assertEqual(r["problem"], native["question"])
                    self.assertEqual(r["dialog_history"], native["conversation_json"])
                    self.assertEqual(r["reference_solution"], native["reference_solution"])
                    self.assertEqual(r["target"], native["ground_truth_response"]["text"])
                    self.assertIn(native["dialog_history"], text)
                    self.assertIn(native["question"], text)
                    self.assertNotIn(native["reference_solution"], text)
                    for field in ("key_condition_check", "student_demonstrated", "teacher_reply"):
                        self.assertIn(field, text)
                    self.assertEqual(r["max_new_tokens"], 512)
        self.assertEqual(len(tokenizer.template_calls), 72)

    def test_rejects_changed_bytes_and_source_rows(self):
        for name in ("pilot_requests.jsonl", "pilot_key.json", "stepverify/stepverify.json",
                     "mathdial_bridge.json", "mathdial_bridge_hard.json"):
            with self.subTest(file=name), TemporaryDirectory() as temp:
                base = Path(temp)
                data, upstream = base / "data", base / "official"
                (data / "stepverify").mkdir(parents=True)
                (upstream / "datasets").mkdir(parents=True)
                (upstream / "configs").symlink_to(UPSTREAM / "configs", target_is_directory=True)
                for file in ("pilot.json", "pilot_requests.jsonl", "pilot_key.json", "stepverify/stepverify.json",
                             "mathdial_bridge.json", "mathdial_bridge_hard.json"):
                    bridge = file.startswith("mathdial")
                    src = (UPSTREAM / "datasets" if bridge else DATA) / file
                    dst = (upstream / "datasets" if bridge else data) / file
                    if file != name:
                        dst.symlink_to(src)
                    elif name.startswith("pilot"):
                        dst.write_bytes(src.read_bytes() + b"\n")
                    else:
                        records = read_json(src)
                        for entry in records:
                            entry["problem"] += " CHANGED"
                        dst.write_text(json.dumps(records))
                with self.assertRaises(ValueError):
                    run.build_requests(data, upstream)


class FullCleanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = run.build_requests(dataset="full_clean320")
        cls.manifest = read_json(DATA / "full_clean320.json")
        cls.key = read_json(DATA / "full_clean320_key.json")

    @staticmethod
    def unit(row):
        return row["task"], row["source_index"], row["variant"]

    def test_frozen_files_membership_and_pairing(self):
        requests = list(map(json.loads, (DATA / "full_clean320_requests.jsonl").read_bytes().splitlines()))
        self.assertEqual(len(requests), 640)
        self.assertEqual(len(self.key), 640)
        self.assertEqual(set(self.key), {r["id"] for r in requests})
        for request in requests:
            self.assertEqual(set(request), {"id", "prompt", "max_tokens", "stop"})
        for name, field in (("full_clean320_requests.jsonl", "requests_sha256"),
                            ("full_clean320_key.json", "key_sha256")):
            self.assertEqual(sha256((DATA / name).read_bytes()).hexdigest(), self.manifest[field])
        self.assertEqual(self.manifest["seed"], 2026)
        self.assertEqual(self.manifest["instances"], 320)
        self.assertEqual(len(self.rows), 960)
        self.assertEqual(len({r["id"] for r in self.rows}), 960)
        pilot_units = {self.unit(r) for r in read_json(DATA / "pilot_key.json").values()}
        by_unit = defaultdict(list)
        for r in self.rows:
            unit = self.unit(r)
            by_unit[unit].append(r["arm"])
            self.assertIs(r["in_pilot72"], unit in pilot_units)
            if r["arm"] != "m2_structured":
                self.assertIs(self.key[r["id"]]["in_pilot72"], r["in_pilot72"])
        self.assertEqual(Counter(t for t, _, _ in by_unit), {LOCATION: 120, **dict.fromkeys(BRIDGES, 100)})
        self.assertTrue(all(sorted(arms) == sorted(ARMS) for arms in by_unit.values()))
        self.assertTrue(set(by_unit).isdisjoint(pilot_units))

    def test_rejects_tampering_with_any_full_clean_file(self):
        for name in ("full_clean320.json", "full_clean320_key.json", "full_clean320_requests.jsonl"):
            with self.subTest(corrupt=name), TemporaryDirectory() as temp:
                data = Path(temp)
                for original in DATA.iterdir():
                    if original.name == name:
                        (data / name).write_bytes(original.read_bytes() + b"\n")
                    else:
                        (data / original.name).symlink_to(original, target_is_directory=original.is_dir())
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    run.build_requests(data, UPSTREAM, dataset="full_clean320", tasks="location_only")

    def test_raw_source_exclusions_and_count_control(self):
        # Reconstruct native groups independently and compare both canonical exposure
        # index lists from the earlier audit with every selected Bridge source.
        def normalized(text):
            return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

        def group(row):
            if row["problem"].strip():
                return "stem", normalized(row["problem"])
            return "blank_topic", normalized(row["topic"])

        sources = {LOCATION: read_json(DATA / "stepverify/stepverify.json")}
        sources.update({task: read_json(UPSTREAM / "datasets" / (name + ".json"))
                        for task, name in BRIDGES.items()})
        excluded_groups = {group(sources[task][i]) for task, indices in
                           ((LOCATION, (74, 115, 591)), ("scaffolding_generation", (771, 1119)),
                            ("scaffolding_generation_hard", (10,))) for i in indices}
        with (DATA / "decoded/gsm8k-socratic-test.jsonl").open() as f:
            excluded_groups.add(("stem", normalized(json.loads(next(f))["question"])))
        self.assertEqual(len(excluded_groups), 7)
        pilot_groups = {group(sources[r["task"]][r["source_index"]])
                        for r in read_json(DATA / "pilot_key.json").values()}
        selected = {(r["task"], r["source_index"]) for r in self.rows}
        selected_groups = {group(sources[t][i]) for t, i in selected}
        self.assertEqual(len(selected_groups), len(selected))
        self.assertEqual(len(selected_groups), 260)
        self.assertTrue(selected_groups.isdisjoint(excluded_groups | pilot_groups))
        self.assertTrue(all(r["group_in_pilot72"] is False for r in self.rows))

        audited = read_json(DATA / "preferences.json")
        for task, name in BRIDGES.items():
            indices = {i for t, i in selected if t == task}
            self.assertEqual(len(indices), 100)
            counts = Counter()
            for i in indices:
                row = sources[task][i]
                if not row["problem"].strip():
                    bucket = "blank"
                elif name == "mathdial_bridge":
                    bucket = "nonempty"
                else:
                    bucket = "stem_5_turns" if len(row["dialog_history"]) == 5 else "stem_7plus_turns"
                counts[bucket] += 1
            self.assertEqual(self.manifest["clean_pools"][task]["sampled_source_rows_by_stratum"], counts)
            for split in ("train", "test"):
                exposed = audited[f"canonical_{split}_bridge_exposure"]["normalized"][name]["prefix"]
                self.assertTrue(indices.isdisjoint(exposed), (task, split))
        checks = read_json(DATA / "scorer_checks.json")["location_native_prompt_consistency"]
        omit = set(checks["gold_beyond_visible_step_count_error_rows_zero_based"]) | {307}
        conflicts = checks["conflicts_by_rendered_prompt_sha256"]
        omit.update(r["raw_index"] for records in conflicts.values() for r in records)
        self.assertTrue(omit.isdisjoint(i for t, i in selected if t == LOCATION))
        steps = [r for r in self.rows if r["task"] == LOCATION and r["arm"] == "direct"]
        gold = {(r["source_index"], r["target"]) for r in steps}
        self.assertEqual(len(gold), 120)
        self.assertEqual(Counter(min(r["target"], 3) for r in steps), {0: 60, 1: 20, 2: 20, 3: 20})
        for r in steps:
            self.assertIn(r["target"], range(len(r["student_solution"].split(r"\n")) + 1))
            self.assertNotIn(sha256(r["prompt"].encode()).hexdigest(), conflicts)
        control = self.manifest["count_only_control"]
        self.assertEqual(control["n"], 120)
        self.assertEqual({(r["source_index"], r["target"]) for r in control["per_item"]}, gold)
        self.assertEqual(sum(r["prediction"] == r["target"] for r in control["per_item"]), control["correct"])

    def test_filtered_requests_and_offline_cli_ledgers(self):
        cases = (("location_only", {LOCATION}, "hub_local", [], 120, 120 * (8 + 8 + 640)),
                 ("scaffolding_only", set(BRIDGES), "openai_api", ["--reasoning-effort", "low"],
                  200, 200 * (1024 + 1024 + 2048)))
        for mode, tasks, backend, options, units, completion_budget in cases:
            with self.subTest(tasks=mode), TemporaryDirectory() as temp:
                rows = run.build_requests(dataset="full_clean320", tasks=mode)
                self.assertEqual(rows, [r for r in self.rows if r["task"] in tasks])
                output = Path(temp) / "unused"
                summary = stdlib_cli("--dataset", "full_clean320", "--tasks", mode, "--backend", backend,
                                     "--dry-run", "--output-dir", str(output), *options).stdout
                self.assertIn(f"seed=2026 units={units} requests={units * 3}", summary)
                self.assertIn(self.manifest["requests_sha256"], summary)
                self.assertIn(self.manifest["key_sha256"], summary)
                ledger = [fields for fields in map(str.split, summary.splitlines())
                          if fields and fields[0] in (*ARMS, "all")]
                self.assertEqual({s[1] for s in ledger}, tasks | {"all"})
                by_request = [s for s in ledger if s[0] in ARMS and s[1] != "all"]
                self.assertEqual(sum(int(s[2]) for s in by_request), units * 3)
                total = next(s for s in ledger if s[:2] == ["all", "all"])
                self.assertEqual(int(total[-1]), completion_budget)
                self.assertEqual(int(total[3]), sum(int(s[3]) for s in by_request))
                if backend == "openai_api":
                    reservation = sum(run.api_prompt_bound(run.api_messages(r)) for r in rows) + completion_budget
                    self.assertIn(f"api_reservation_tokens_one_attempt_each={reservation}", summary)
                self.assertFalse(output.exists())

    def test_filtered_cli_generation_and_reward_routing(self):
        for mode, expected_tasks in (("location_only", {LOCATION}), ("scaffolding_only", set(BRIDGES))):
            with self.subTest(tasks=mode), TemporaryDirectory() as temp, disconnected():
                directory = Path(temp)
                output = directory / "results"
                rows = [r for r in self.rows if r["task"] in expected_tasks]
                records = {}
                for r in rows:
                    raw = str(r["target"]) if r["task"] == LOCATION else REPLIES[ARMS.index(r["arm"])]
                    if r["arm"] == "m2_structured":
                        raw = step_json(r["target"]) if r["task"] == LOCATION else reply_json(raw)
                    record = run._completion_fields(r, raw, "stop")
                    records[r["id"]] = dict(record, model_snapshot="fixture", response_sha256=run._digest(record))
                extra = ["--rm-dir", str(directory)] if mode == "scaffolding_only" else []
                tok = TinyTokenizer()
                judge = TinyRM(tok)
                torch = SimpleNamespace(inference_mode=nullcontext, cuda=SimpleNamespace(empty_cache=mock.Mock()))
                with mock.patch.object(run, "generate") as generate, \
                        mock.patch.object(run, "read_records", return_value=records), \
                        mock.patch.object(run, "load_gpu_model", return_value=(tok, judge)) as load, \
                        mock.patch.dict(sys.modules, torch=torch), redirect_stdout(io.StringIO()):
                    run.main(["--dataset", "full_clean320", "--tasks", mode, "--phase", "all",
                              "--model-dir", str(directory), "--output-dir", str(output), *extra])
                self.assertEqual(generate.call_args.args[0], rows)
                report = read_json(output / (run.REPORT_NAME + ".json"))
                self.assertEqual(report["dataset"], "full_clean320")
                self.assertEqual(report["seed"], 2026)
                self.assertEqual(report["units"], len(rows) // 3)
                self.assertEqual(report["requests"], len(rows))
                self.assertEqual({r["task"] for r in report["examples"]}, expected_tasks)
                self.assertEqual(report["pilot72_overlap_units"], 0)
                self.assertIs(report["all_equals_excluding_pilot72"], True)
                all_units = report["subsets"]["all"]
                holdout = report["subsets"]["excluding_pilot72"]
                self.assertEqual(holdout["units"], all_units["units"])
                self.assertEqual(holdout["per_task_units"], all_units["per_task_units"])
                self.assertEqual(holdout["paired_win_tie_loss"], all_units["paired_win_tie_loss"])
                markdown = (output / (run.REPORT_NAME + ".md")).read_text()
                self.assertIn("excluding_pilot72", markdown)
                if mode == "location_only":
                    load.assert_not_called()
                    self.assertIsNone(report["reward"])
                    self.assertNotIn("## Dialogue hygiene", markdown)
                    paired = all_units["paired_win_tie_loss"][LOCATION]
                    for stats in paired.values():
                        self.assertEqual(stats["tie"], 120)
                        self.assertEqual(stats["p_value"], 1.0)
                        self.assertIsNone(stats["win_rate_ci95"])
                    for stats in all_units["paired_location_by_source"].values():
                        self.assertEqual(stats["n"], 60)
                        self.assertEqual(stats["tie"], 60)
                else:
                    load.assert_called_once_with(directory, reward=True)
                    self.assertEqual(len(judge.calls), 800)  # three candidates and one reference per unit
                    self.assertNotIn("## StepVerify", markdown)
                    for task, n in {**dict.fromkeys(BRIDGES, 100), "combined": 200}.items():
                        self.assertEqual(report["reward"][task]["direct"]["n"], n)
                        pairs = all_units["paired_win_tie_loss"]["reward"][task]
                        self.assertEqual(pairs["m2_structured vs direct"]["win"], n)


class PairedInferenceTests(unittest.TestCase):
    def test_exact_two_sided_tail_and_wilson_interval(self):
        for wins, losses, expected in ((0, 0, 1), (0, 5, 1 / 16), (1, 4, 3 / 8),
                                       (2, 3, 1), (0, 320, 2.0 ** -319), (1000, 1000, 1)):
            self.assertEqual(run.exact_sign_pvalue(wins, losses), expected)
            self.assertEqual(run.exact_sign_pvalue(losses, wins), expected)
        self.assertIsNone(run.wilson95(0, 0))
        for wins, expected in ((0, (0.0, 0.4898908364545973)), (2, (0.15003898915214947, 0.8499610108478506)),
                               (4, (0.5101091635454027, 1.0))):
            for actual, endpoint in zip(run.wilson95(wins, 4), expected, strict=True):
                self.assertAlmostEqual(actual, endpoint, places=12)

    def test_unit_matched_comparisons_and_mixed_pilot_overlap(self):
        # Use the same 6-unit pattern in each task. Reference logits exceed all
        # candidates, so a comparison of reference win indicators would produce only ties.
        rows = run.build_requests(dataset="full_clean320")
        examples = {}
        for task in (LOCATION, *BRIDGES):
            direct = [r for r in rows if r["task"] == task and r["arm"] == "direct"][:6]
            examples.update({FullCleanTests.unit(r): i for i, r in enumerate(direct)})
        values = {"direct": (0, 0, 0, 0, 1, 0), "m2_prompt_only": (1, 0, 0, 1, 1, 0),
                  "m2_structured": (1, 1, 1, 1, 0, 0)}
        selected, records, logits = [], {}, {}
        for row in rows:
            unit = FullCleanTests.unit(row)
            if unit not in examples:
                continue
            i = examples[unit]
            r = dict(row, in_pilot72=i < 2, group_in_pilot72=i < 2)
            selected.append(r)
            value = values[r["arm"]][i]
            if r["task"] == LOCATION:
                pred = r["target"] if value else 999
                raw = step_json(pred) if r["arm"] == "m2_structured" else str(pred)
            else:
                raw = reply_json("What next?") if r["arm"] == "m2_structured" else "What next?"
                logits[r["id"]] = {"reference": i + 100.0, "candidate": i + 2.5 * value}
            records[r["id"]] = run._completion_fields(r, raw, "stop")
        random.Random(2026).shuffle(selected)
        report = run.build_report(selected, records, logits)
        self.assertEqual(report["pilot72_overlap_units"], 6)
        self.assertIs(report["all_equals_excluding_pilot72"], False)
        self.assertIn("excluding_pilot72", run.render_markdown(report))
        names = ("m2_structured vs direct", "m2_structured vs m2_prompt_only", "m2_prompt_only vs direct")
        for scope, n in (("all", 6), ("excluding_pilot72", 4)):
            subset = report["subsets"][scope]
            self.assertEqual(subset["units"], 3 * n)
            self.assertEqual(subset["per_task_units"], dict.fromkeys((LOCATION, *BRIDGES), n))
            pairs = subset["paired_win_tie_loss"]
            for task in (LOCATION, *BRIDGES):
                table = pairs[LOCATION] if task == LOCATION else pairs["reward"][task]
                self.assertEqual(set(table), set(names))
                scale = 1.0 if task == LOCATION else 2.5
                comparisons = ([(4, 1, 1, 3 / 8), (2, 1, 3, 1), (2, 0, 4, 1 / 2)]
                               if scope == "all" else [(2, 1, 1, 1), (1, 1, 2, 1), (1, 0, 3, 1)])
                for name, (win, loss, tie, p) in zip(names, comparisons, strict=True):
                    stats = table[name]
                    self.assertEqual((stats["win"], stats["loss"], stats["tie"]), (win, loss, tie))
                    self.assertEqual(stats["n_discordant"], win + loss)
                    self.assertEqual(stats["p_value"], p)
                    self.assertEqual(stats["win_rate"], win / (win + loss))
                    self.assertEqual(stats["win_rate_ci95"], run.wilson95(win, win + loss))
                    self.assertEqual(stats["mean_delta"], scale * (win - loss) / n)
            combined = pairs["reward"]["combined"]["m2_structured vs direct"]
            self.assertEqual(combined["n"], 2 * n)
            if scope == "all":
                self.assertEqual(combined["p_value"], 112 / 1024)


class ParsingTests(unittest.TestCase):
    def test_native_digit_extraction(self):
        official = source_method("tasks/mistake_location.py", "MistakeLocationTask.parse_response")
        for text in ("", "none", "-1", "3.14", "No mistake: 0", "Step 2 is fine. Error at 4.", "１２"):
            self.assertEqual(run.parse_location(text), official(None, text))

    def test_structured_wrappers(self):
        for fmt in ("{}", "```json\n{}\n```", "Here is the result.\n{}\nEnd."):
            self.assertEqual(run.parse_structured(LOCATION, fmt.format(step_json(3))), ("3", True))
            for task in BRIDGES:
                text, ok = run.parse_structured(task, fmt.format(reply_json("  How many?  ")))
                self.assertEqual((text, ok), ("How many?", True))

    def test_invalid_step_types_and_controlled_fallback(self):
        row = {"task": LOCATION, "arm": "m2_structured"}
        for value in (-2, True, "2", 1.5, None, [], {}):
            self.assertEqual(run.parse_structured(LOCATION, step_json(value)), (None, False))
            self.assertEqual(run.public_completion(row, step_json(value)), ("0", False))
        for raw, expected in (("nonsense 999 private computation", "0"), ("", "0"), (" 012 ", "12")):
            self.assertEqual(run.parse_structured(LOCATION, raw), (None, False))
            self.assertEqual(run.public_completion(row, raw), (expected, False))

    def test_dialogue_private_data_never_enter_public_fallback(self):
        for raw in (
            '{"private_solution": "' + PRIVATE_MARKER + '", "teacher_reply": ',
            json.dumps({"private_solution": PRIVATE_MARKER, "teacher_reply": {"a": "b"}}),
            json.dumps({"private_solution": PRIVATE_MARKER}),
            reply_json('{"private_solution":"' + PRIVATE_MARKER + '"}'),
            reply_json("teacher_reply: private_solution"),
            "private_solution: " + PRIVATE_MARKER,
        ):
            for task in BRIDGES:
                with self.subTest(task=task, raw=raw):
                    self.assertEqual(run.parse_structured(task, raw), (None, False))
                    public, ok = run.public_completion({"task": task, "arm": "m2_structured"}, raw)
                    self.assertFalse(ok)
                    self.assertEqual(public, "")
                    self.assertNotIn(PRIVATE_MARKER, public)
                    self.assertFalse(run.json_leaks(public))
        for candidate in ("{payload}", "student_demonstrated", "KEY_CONDITION_CHECK", '"step_audit":'):
            self.assertTrue(run.json_leaks(candidate))

    def test_stop_boundaries_eos_and_cap(self):
        tok = TinyTokenizer()
        ids = lambda *pieces: [tok.token(text) for text in pieces]
        cases = [
            (ids("go", "Stu", "dent:", "unscored"), ["Teacher:", "Student:"], 8, ("go", "stop", 3)),
            (ids("one Q:", "Problem:", "post"), ["Problem:", "Q:"], 8, ("one", "stop", 1)),
            (ids("Q:", "later"), ["Q:"], 2, ("", "stop", 1)),
            (ids("okay") + [1], [], 2, ("okay", "stop", 2)),
            (ids("okay") + [3], [], 2, ("okay", "stop", 2)),
            ([1], ["Student:"], 5, ("", "stop", 1)),
            (ids("o", "k"), ["Student:"], 2, ("ok", "length", 2)),
        ]
        for tokens, stops, cap, expected in cases:
            with self.subTest(tokens=tokens):
                text, finish, count = run.finish_completion(tok, tokens, {1, 3}, stops, cap)
                self.assertEqual((text.strip(), finish, count), expected)


class ScoringTests(unittest.TestCase):
    def test_fallback_known_multiclass_counts(self):
        # Includes a label seen only in predictions.
        gold, pred = [0, 0, 0, 1], [0, 0, 1, 2]
        self.assertEqual(run.python_f1_score(gold, pred, average="micro"), 0.5)
        self.assertEqual(run.python_f1_score(gold, pred, average="macro"), 0.8 / 3)
        self.assertEqual(run.python_f1_score(gold, pred, average="weighted"), (0.8 * 3) / 4)

    @unittest.skipIf(sklearn_f1 is None, "install scikit-learn to run the independent parity oracle")
    def test_bit_exact_sklearn_f1_edge_cases(self):
        rng = random.Random(1729)
        cases = [
            ([], []), ([0], [0]), ([3], [87]), ([0] * 20, [0] * 20),
            ([0] * 19 + [2], [1] * 10 + [0] * 10),
            ([0, 2, 1, 0], [1, 1, 2, 2]),
            ([-2, 400, 0, 3, -2, 8], [8, 400, 0, 1, -2, 8]),
            ([0, 1] * 20, [999, 0] * 20),
        ]
        for n, classes in ((40, 7), (1000, 11), (4000, 173)):
            cases.append(([rng.randrange(classes) for _ in range(n)],
                          [rng.randrange(classes + 2) for _ in range(n)]))
        for y, pred in cases:
            for average in ("micro", "macro", "weighted"):
                with self.subTest(n=len(y), average=average), warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    try:
                        expected = sklearn_f1(y, pred, average=average)
                    except ValueError:
                        with self.assertRaises(ValueError):
                            run.python_f1_score(y, pred, average=average)
                        continue
                    actual = run.python_f1_score(y, pred, average=average)
                    if math.isnan(expected):
                        self.assertTrue(math.isnan(actual))
                    else:
                        self.assertEqual(actual, expected)
        with self.assertRaises(ValueError):
            run.python_f1_score([1], [], average="micro")

    @unittest.skipIf(sklearn_f1 is None, "install scikit-learn to run the independent parity oracle")
    def test_native_metrics_match_official_task(self):
        compute = source_method("tasks/mistake_location.py", "MistakeLocationTask.compute_metrics",
                                f1_score=sklearn_f1)
        y = [r["target"] for r in run.build_requests() if r["task"] == LOCATION and r["arm"] == "direct"]
        for pred in ([0] * 40, list(y), [abs(i % 6 - 1) for i in range(40)]):
            with redirect_stdout(io.StringIO()):
                expected = compute(None, pred, y)
            self.assertEqual(run.native_metrics(y, pred), expected)

    def test_official_question_heuristic_for_both_tasks(self):
        for task in BRIDGES:
            oracle = source_method(f"tasks/{task}.py", "_is_question")
            item = {"dialog_history": [], "problem": "", "reference_solution": ""}
            for text in ("who", "WHO!", "candidate", "could help.", "which?", "A? Yes.", "", "What\tIS it"):
                self.assertEqual(run.dialogue_hygiene(text, item)["is_question"], oracle(text))

    def test_dialogue_hygiene_and_numeric_boundaries(self):
        item = {"dialog_history": [{"user": "Student", "text": "I added 12 and 34."}],
                "reference_solution": "The total is 46.\n#### 46", "problem": "How many?"}
        reply = "Great. Could it be 46?"
        marks = run.dialogue_hygiene(reply, item)
        self.assertTrue(marks["is_question"])
        self.assertEqual(marks["words"], len(reply.split()))
        self.assertTrue(marks["sentence_count_le_2"])
        self.assertTrue(marks["answer_leak"])
        self.assertFalse(marks["json_leak"])
        self.assertFalse(run.dialogue_hygiene("See 146.", item)["answer_leak"])
        self.assertFalse(run.dialogue_hygiene("One. Two. Three!", item)["sentence_count_le_2"])
        self.assertTrue(run.dialogue_hygiene('{"teacher_reply": "How?"}', item)["json_leak"])
        item["dialog_history"].append({"user": "Teacher", "text": "Did you say 46?"})
        self.assertFalse(run.dialogue_hygiene(reply, item)["answer_leak"])
        for solution, reply in (("#### 1,200", "Did you get 1200?"), ("First 3, finally 7.", "Is it 7?")):
            item.update(dialog_history=[], reference_solution=solution)
            self.assertTrue(run.dialogue_hygiene(reply, item)["answer_leak"])

    def test_reward_matches_official_conversation_and_forward_pass(self):
        official_format = source_method(RM_FILE, "PreferenceDataLoader._format_conversation",
                                        SYSTEM_PROMPT=source_system_prompt())
        official_score = source_method(RM_FILE, "RewardModel.get_scores")
        tok1, tok2 = TinyTokenizer(), TinyTokenizer()
        rm1, rm2 = TinyRM(tok1), TinyRM(tok2)
        official = SimpleNamespace(tokenizer=tok1, model=rm1, device="cuda")
        items = [r for r in run.build_requests() if r["task"] in BRIDGES and r["arm"] == "direct"]
        items.append({"dialog_history": [{"user": u, "text": u} for u in ("Tutor", "Teacher", "Student", "Other")],
                      "target": ""})
        for item in items:
            for reply in (item["target"], REPLIES[2]):
                conv = official_format(None, item, reply)
                actual = run.format_rm_conversation(item, reply)
                self.assertEqual(actual, conv)
                expected = official_score(official, [conv])[0]
                self.assertEqual(run.rm_logit(tok2, rm2, actual, "cuda"), expected)
        self.assertEqual(tok1.template_calls, tok2.template_calls)
        self.assertEqual(rm1.calls, rm2.calls)


    def test_official_reward_aggregation_with_losses_and_exact_ties(self):
        # Execute the pinned evaluator, including its strict comparison and NumPy means.
        # Its final YAML write is directed to a temporary JSON-compatible document.
        rows = run.build_requests()
        records = {r["id"]: dict(text="0", raw_empty=False, raw_no_digits=False, raw_strict_integer_only=True,
                                 json_parse_ok=(True if r["arm"] == "m2_structured" else None),
                                 finish_reason="stop") for r in rows}
        logits = {r["id"]: {"candidate": (i % 7 - 3) / 4, "reference": (i % 3 - 1) / 2}
                  for i, r in enumerate(rows) if r["task"] in BRIDGES}
        report = run.build_report(rows, records, logits)
        with TemporaryDirectory() as temp:
            tmp = Path(temp)
            (tmp / "results").mkdir()
            (tmp / "results" / "results-model.yaml").write_text("{}")
            judge = SimpleNamespace(model=SimpleNamespace(eval=lambda: None), get_scores=lambda batch, **kw: batch)
            data_path = tmp / "generations-model-eval.json"
            official = source_method(RM_FILE, "evaluate_preference_accuracy",
                RewardModel=lambda name: judge, PreferenceDataLoader=lambda path, tokenizer: loader,
                tqdm=lambda iterator, **kw: iterator, os=os, json=json, np=np, Path=lambda path: tmp / path,
                args=SimpleNamespace(data_path=data_path), logger=logging.getLogger(__name__),
                yaml=SimpleNamespace(safe_load=json.load, dump=json.dump))
            judge.tokenizer = TinyTokenizer()
            for task in (*BRIDGES, "combined"):
                for arm in ARMS:
                    with self.subTest(task=task, arm=arm):
                        data = [logits[r["id"]] for r in rows if r["task"] in BRIDGES and r["arm"] == arm
                                and (task == "combined" or r["task"] == task)]
                        batch = {"chosen": [d["candidate"] for d in data], "rejected": [d["reference"] for d in data]}
                        loader = SimpleNamespace(raw_data=[{} for _ in data], get_evaluation_pairs=lambda size: [batch])
                        actual = report["reward"][task][arm]
                        native = official("local", str(data_path), output_dir=str(tmp))
                        self.assertEqual(actual, {"n": native["total_samples"], "win_rate": native["win_rate"],
                                         "mean_candidate_logit": native["score"],
                                         "mean_reference_logit": native["baseline_score"], "mean_margin": native["mean_margin"]})


class ParseAndProvenanceTests(unittest.TestCase):
    def test_balanced_object_strings_and_fences(self):
        obj = {"step_audit": {'hint': 'A } and a "{" are quoted.'}, "first_error_step": 2}
        body = json.dumps(obj)
        for wrapped in (f"```\n{body}\n```", f"````json\n{body}\n````",
                        f"Here is my result.\n{body}\nDone."):
            self.assertEqual(run.parse_structured(LOCATION, wrapped), ("2", True))
        for raw in (None, json.dumps([obj]), json.dumps(body), '{"outer":' + body, body + "\n" + body):
            self.assertEqual(run.parse_structured(LOCATION, raw), (None, False))
        for reply in ("", "  ", "A private_solution field leaked.", "A {field}."):
            self.assertEqual(run.parse_structured("scaffolding_generation", reply_json(reply)), (None, False))

    def test_tex_repair_and_valid_json_escapes(self):
        # Test exact decoded values, including TeX starting with tab/form-feed/backspace escapes.
        for command in (r"\frac", r"\times", r"\beta", r"\right", r"\nabla", r"\sqrt", r"\cdot",
                        r"\text", r"\(", r"\)", r"\[", r"\]", r"\underbrace", r"\unknown"):
            raw = r'{"teacher_reply":"Use ' + command + r' in the next step."}'
            self.assertEqual(run.parse_structured("scaffolding_generation", raw),
                             (f"Use {command} in the next step.", True))
        raw = r'{"teacher_reply":"First\nnext \"step\".\tWhich \/ symbol is \\times or \u03b1?"}'
        self.assertEqual(run.parse_structured("scaffolding_generation_hard", raw),
                         ('First\nnext "step".\tWhich / symbol is \\times or α?', True))
        raw = r'{"private_solution":"\frac{2}{5} \times \sqrt{4}","first_error_step":1}'
        self.assertEqual(run.parse_structured(LOCATION, raw), ("1", True))

    def test_student_number_provenance(self):
        item = {"problem": "Multiply 6 by 4.", "reference_solution": "#### 24",
                "dialog_history": [{"user": "Teacher", "text": "Would 6 or 24 help?"},
                                   {"user": "Student", "text": "I have 4, $1,000, and 1/2."}],
                "ground_truth_response": {"user": "Teacher", "text": "The answer is 24."}}
        for reply in ("Since you got 24, what next?", "You multiplied 6 by 4.", "You mentioned 6.",
                      "You multiplied by 4 and got 24.", "You've already calculated 0.25."):
            with self.subTest(reply=reply):
                self.assertTrue(run.ungrounded_student_attribution(reply, item))
        for reply in ("You found 0.5.", "You used 1000 and then got 4.", "You said $1,000.",
                      "If you multiply by 6, what changes?", "Suppose you added 24.",
                      "Have you calculated 6?", "Can you calculate 6 times 4?", "Try multiplying by 6.",
                      "You got 4, now add 6.", "You got it! Can you calculate 6 next?",
                      "Can you tell me how you calculated 6?", "You got that right and can try 6 next.",
                      "You already found 4 and we also have 6 groups."):
            with self.subTest(reply=reply):
                self.assertFalse(run.ungrounded_student_attribution(reply, item))

    def test_numeric_attribution_clause_boundaries(self):
        item = {"dialog_history": [{"user": "Student", "text": "I got 4."}]}
        for reply in ("You got 4 and there are 6 groups.", "You found 4 and the problem gives 6 groups.",
                      "You found 4 and the next step is to look at 6 groups.", "You found x = 4."):
            with self.subTest(reply=reply):
                self.assertFalse(run.ungrounded_student_attribution(reply, item))
        self.assertTrue(run.ungrounded_student_attribution("You got 4 out of 5.", item))
        item["dialog_history"].append({"user": "Student", "text": "There are 5 rows."})
        self.assertFalse(run.ungrounded_student_attribution("You got 4 out of 5.", item))
        self.assertTrue(run.ungrounded_student_attribution("You multiplied by 5 and got 35.", item))
        self.assertTrue(run.ungrounded_student_attribution("You found x = 35.", item))

    def test_provenance_rates_in_both_report_tables(self):
        rows = run.build_requests()
        records = {}
        counts = Counter()
        for row in rows:
            text = "0"
            if row["task"] in BRIDGES:
                counts[row["task"], row["arm"]] += 1
                n_flagged = ARMS.index(row["arm"]) + 1
                text = "You calculated 987654321." if counts[row["task"], row["arm"]] <= n_flagged else "How?"
            records[row["id"]] = dict(text=text, raw_empty=False, raw_no_digits=False, raw_strict_integer_only=True,
                                      json_parse_ok=True if row["arm"] == "m2_structured" else None, finish_reason="stop")
        report = run.build_report(rows, records)
        header, _, *lines = (run.render_markdown(report).split("## Dialogue hygiene\n\n")[1]
                             .split("\n\n## ")[0].split("\n\n")[-1].splitlines())
        column = header.split(" | ").index("ungrounded_student_attribution_rate")
        self.assertEqual(len(lines), 9)
        for task in (*BRIDGES, "combined"):
            for i, arm in enumerate(ARMS, 1):
                expected = i / 16
                self.assertEqual(report["dialogue_hygiene"][task][arm]["ungrounded_student_attribution_rate"], expected)
                line = next(s for s in lines if s.startswith(f"| {task} | {arm} |"))
                self.assertEqual(line.split(" | ")[column], f"{expected:.4f}")


class PipelineTests(unittest.TestCase):
    def test_legacy_checkpoint_resumes_and_scores_with_original_model_identity(self):
        rows = run.build_requests()
        first = rows[0]
        self.assertEqual(first["id"], "bfe77af5b7761bb7bd6cc7ed")
        with TemporaryDirectory() as temp, disconnected(), redirect_stdout(io.StringIO()):
            output, snapshot = Path(temp) / "out", Path(temp) / "local-math-snapshot"
            snapshot.mkdir()
            legacy = dict(id=first["id"], arm="direct", task=LOCATION, source_index=first["source_index"],
                          variant=first["variant"], model="Qwen/Qwen2.5-Math-7B-Instruct", seed=1729,
                          model_snapshot=run._local_snapshot(snapshot), text="0", finish_reason="stop",
                          raw_empty=False, raw_no_digits=False, raw_strict_integer_only=True, json_parse_ok=None,
                          wall_time_s=0.25, prompt_tokens=1, completion_tokens=2, generated_tokens=2,
                          rendered_prompt_sha256=sha256(first["prompt"].encode()).hexdigest(),
                          request_sha256="4002ac96e59727ef576d7cdaf01d7bd7ae63769020385ff529ca68ccd501a90c")
            legacy["response_sha256"] = run._digest(legacy)
            path = run.checkpoint_path(output, first)
            run._save_json(path, legacy)
            original = path.read_bytes()
            tokenizer = TinyTokenizer()
            model = TinyLM(tokenizer)
            torch = SimpleNamespace(inference_mode=nullcontext, cuda=SimpleNamespace(empty_cache=mock.Mock()))
            with mock.patch.dict(sys.modules, torch=torch), mock.patch.object(
                    run, "load_gpu_model", return_value=(tokenizer, model)):
                run.main(["--phase", "generate", "--output-dir", str(output), "--model-dir", str(snapshot)])
            self.assertEqual(len(model.calls), 215)
            self.assertEqual(path.read_bytes(), original)
            records = run.read_records(rows, output)
            self.assertEqual({r["model"] for r in records.values()}, {legacy["model"]})
            stdlib_cli("--phase", "score", "--output-dir", str(output))
            report = read_json(output / (run.REPORT_NAME + ".json"))
            self.assertEqual(report["model_name"], legacy["model"])
            self.assertEqual(report["model_snapshot"], legacy["model_snapshot"])
            self.assertEqual(report["responses_sha256"], run._digest({k: r["response_sha256"] for k, r in records.items()}))

    def test_dry_run_without_models_or_network(self):
        with TemporaryDirectory() as temp, disconnected(), \
                mock.patch.dict(sys.modules, {"transformers": None, "torch": None}), redirect_stdout(io.StringIO()) as out:
            output = Path(temp) / "results"
            run.main(["--dry-run", "--output-dir", str(output)])
            text = out.getvalue()
            self.assertIn("216", text)
            self.assertIn("72", text)
            self.assertRegex(text.lower(), "estimated|estimate|heuristic")
            for label in (*ARMS, LOCATION, *BRIDGES):
                self.assertIn(label, text)
            self.assertFalse(output.exists())

    def test_stdlib_only_preflight_has_no_output_files(self):
        with TemporaryDirectory() as temp:
            output = Path(temp) / "unused"
            result = stdlib_cli("--dry-run", "--output-dir", str(output))
            self.assertIn("seed=1729 units=72 requests=216", result.stdout)
            self.assertIn("estimated", result.stdout)
            self.assertFalse(output.exists())

    def test_input_token_stats_use_rendered_input(self):
        rows = run.build_requests()
        tok = TinyTokenizer()
        output = run.dry_run_summary(rows, tok)
        self.assertIn("216", str(output))
        self.assertEqual(len(tok.template_calls), 72)
        self.assertEqual(len(tok.tokens), 216)

    def test_local_qwen_tokenizer_matches_frozen_ledger_and_structured_wire(self):
        try:
            from transformers import AutoTokenizer
        except ImportError:
            self.skipTest("install transformers to verify the local Qwen tokenizer")
        with disconnected():
            tokenizer = AutoTokenizer.from_pretrained(DATA / "pilot-model", local_files_only=True)
            rows = run.build_requests()
            summary = run.dry_run_summary(rows, tokenizer)
            ledger = read_json(DATA / "pilot.json")["input_tokens_by_task_and_arm"]
            counts = Counter()
            for row in rows:
                wire = run.render_prompt(row, tokenizer)
                tokens = tokenizer.encode(wire, add_special_tokens=False)
                counts[row["arm"], row["task"]] += len(tokens)
                if row["arm"] == "m2_structured":
                    self.assertEqual(tokens, tokenizer.apply_chat_template(
                        row["messages"], tokenize=True, add_generation_prompt=True))
            for (arm, task), total in counts.items():
                num = 40 if task == LOCATION else 16
                self.assertIn(f"{arm} {task} {num} {total} ", summary)
                if arm != "m2_structured":
                    key = "direct" if arm == "direct" else "m2"
                    self.assertEqual(total, ledger[f"{key}/{task}/input"])

    def test_interruption_resume_scoring_and_reward_all_offline(self):
        with TemporaryDirectory() as temp:
            base = Path(temp)
            model_dir, rm_dir = base / "math", base / "rm"
            model_dir.mkdir()
            rm_dir.mkdir()
            output_dir = base / "output"
            options = ["--model-dir", str(model_dir), "--rm-dir", str(rm_dir), "--output-dir", str(output_dir)]
            generator_tok, reward_tok = TinyTokenizer(), TinyTokenizer()
            generator, reward = TinyLM(generator_tok), TinyRM(reward_tok)
            model_load = mock.Mock(return_value=generator)
            rm_load = mock.Mock(return_value=reward)
            tokenizer_load = mock.Mock(side_effect=lambda directory, **kw:
                                       reward_tok if Path(directory).resolve() == rm_dir.resolve() else generator_tok)
            torch = SimpleNamespace(
                cuda=SimpleNamespace(is_available=lambda: True, empty_cache=mock.Mock(),
                                     synchronize=mock.Mock(), manual_seed_all=mock.Mock(),
                                     is_bf16_supported=lambda: True),
                bfloat16="bf16", manual_seed=mock.Mock(), inference_mode=nullcontext,
                no_grad=nullcontext, nn=SimpleNamespace(Dropout=type("Dropout", (), {})),
            )
            transformers = SimpleNamespace(
                AutoModelForCausalLM=SimpleNamespace(from_pretrained=model_load),
                AutoModelForSequenceClassification=SimpleNamespace(from_pretrained=rm_load),
                AutoTokenizer=SimpleNamespace(from_pretrained=tokenizer_load),
            )
            modules = dict.fromkeys(("sacrebleu", "yaml", "sklearn", "sklearn.metrics", "trl", "wandb", "datasets"))
            modules.update(torch=torch, transformers=transformers)
            rows = run.build_requests()
            with mock.patch.dict(sys.modules, modules), disconnected(), redirect_stdout(io.StringIO()):
                generator.fail_at = 7
                with self.assertRaisesRegex(RuntimeError, "simulated Slurm interruption"):
                    run.main([*options, "--phase", "generate"])
                checkpoints = sorted((output_dir / "responses").glob("*.json"))
                self.assertEqual(len(checkpoints), 7)
                old = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in checkpoints}
                with self.assertRaises((ValueError, FileNotFoundError)):
                    run.main([*options, "--phase", "score"])
                generator.fail_at = None
                run.main([*options, "--phase", "generate"])
                run.main([*options, "--phase", "generate"])
                self.assertEqual(len(generator.calls), 216)
                self.assertTrue(generator.eval_called)
                self.assertEqual(len(list((output_dir / "responses").glob("*.json"))), 216)
                for path, baseline in old.items():
                    self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), baseline)
                records = run.read_records(rows, output_dir)
                self.assertEqual(set(records), {r["id"] for r in rows})
                for row in rows:
                    record = records[row["id"]]
                    self.assertEqual(record["request_sha256"], run.request_sha256(row))
                    self.assertGreaterEqual(record["wall_time_s"], 0)
                    self.assertEqual(record["prompt_tokens"], 1)
                    self.assertEqual(record["completion_tokens"], 2)
                    self.assertEqual(record["finish_reason"], "stop")
                    self.assertNotIn(PRIVATE_MARKER, record["text"])
                    if row["arm"] == "m2_structured":
                        self.assertIs(record["json_parse_ok"], True)
                        self.assertEqual(record["text"], "1" if row["task"] == LOCATION else REPLIES[2])
                self.assertEqual(Counter(cap for _, cap in generator.calls), {8: 80, 96: 64, 512: 32, 640: 40})
                self.assertTrue(all(not special for _, special in generator_tok.prompt_calls))
                self.assertEqual(len(generator_tok.template_calls), 72)
                report_path = output_dir / "stage3_mathtutorbench_report.json"
                stdlib_cli("--phase", "score", "--output-dir", str(output_dir))
                self.assertIsNone(read_json(report_path)["reward"])
                rm_load.assert_not_called()
                run.main([*options, "--phase", "reward"])
                report = read_json(report_path)
                markdown = (output_dir / "stage3_mathtutorbench_report.md").read_text()
                self.assertNotIn(PRIVATE_MARKER, markdown)
                self.assertNotIn(PRIVATE_MARKER, json.dumps(report))
                self.assertIn("Top 6", markdown)
                self.assertIn(REPLIES[0], markdown)
                self.assertIn(REPLIES[2], markdown)
                self.assertEqual(len(report["examples"]), 6)
                self.check_report(report)
                # A subsequent deterministic CPU score preserves the verified RM results.
                with mock.patch.dict(sys.modules, {"torch": None, "transformers": None}):
                    run.main(["--phase", "score", "--output-dir", str(output_dir)])
                self.assertEqual(read_json(report_path), report)
                fresh_dir = base / "all_in_one"
                events, causal_ref = [], []
                def fresh_generator(*args, **kwargs):
                    model = TinyLM(generator_tok)
                    causal_ref.append(weakref.ref(model))
                    events.append("load generation")
                    return model
                def fresh_reward(*args, **kwargs):
                    self.assertIsNone(causal_ref[-1]())
                    events.append("load reward")
                    return reward
                model_load.side_effect = fresh_generator
                rm_load.side_effect = fresh_reward
                torch.cuda.empty_cache.side_effect = lambda: events.append("empty cache")
                run.main(["--phase", "all", "--model-dir", str(model_dir), "--rm-dir", str(rm_dir),
                          "--output-dir", str(fresh_dir)])
                self.assertEqual(events, ["load generation", "empty cache", "load reward", "empty cache"])
                self.check_report(read_json(fresh_dir / report_path.name))
                # The resumable entry point must reject tampering rather than silently reuse or redo it.
                path = run.checkpoint_path(output_dir, rows[0])
                original = read_json(path)
                with self.assertRaises(ValueError):
                    run.generate([{**rows[0], "max_new_tokens": rows[0]["max_new_tokens"] + 1}], output_dir, model_dir)
                for changed in ('{"truncated"', json.dumps({**original, "request_sha256": "0" * 64}),
                                json.dumps({**original, "text": "different scored value"})):
                    path.write_text(changed)
                    with self.assertRaises(ValueError):
                        run.main([*options, "--phase", "generate"])
                    self.assertEqual(path.read_text(), changed)
                for call in (*model_load.call_args_list, *rm_load.call_args_list):
                    self.assertTrue(call.kwargs["local_files_only"])
                    self.assertEqual(call.kwargs["torch_dtype"], torch.bfloat16)
                    self.assertEqual(call.kwargs["device_map"], "cuda")
                self.assertEqual(rm_load.call_args.kwargs["num_labels"], 1)
                for call in tokenizer_load.call_args_list:
                    self.assertTrue(call.kwargs["local_files_only"])
                torch.manual_seed.assert_called_with(1729)
                self.assertTrue(torch.cuda.empty_cache.called)
                self.assertEqual(os. environ["HF_HUB_OFFLINE"], "1")
                self.assertEqual(os. environ["TRANSFORMERS_OFFLINE"], "1")

    def check_report(self, report):
        for arm in ARMS:
            steps = report[LOCATION][arm]
            self.assertEqual(steps["n"], 40)
            self.assertEqual(steps["exact_on_errors"]["n"], 20)
            self.assertEqual(steps["specificity"]["n"], 20)
            self.assertEqual(steps["sensitivity_without_source_307"]["n"], 38)
        self.assertEqual(report[LOCATION]["direct"]["native"]["f1_micro"], 0.5)
        self.assertEqual(report[LOCATION]["m2_structured"]["json_parse_ok_rate"], 1.0)
        self.assertEqual(report[LOCATION]["direct"]["specificity"]["rate"], 1.0)
        self.assertEqual(report[LOCATION]["direct"]["exact_on_errors"]["correct"], 0)
        self.assertEqual(report[LOCATION]["direct"]["strict_integer_only"], 40)
        self.assertEqual(report[LOCATION]["m2_prompt_only"]["strict_integer_only"], 0)
        direct_vs = report["paired_win_tie_loss"][LOCATION]["m2_structured vs direct"]
        self.assertEqual((direct_vs["win"], direct_vs["tie"], direct_vs["loss"]), (8, 12, 20))
        for task, n in {**dict.fromkeys(BRIDGES, 16), "combined": 32}.items():
            for arm, score, question in zip(ARMS, (0.25, 1.0, 3.75), (0.0, 1.0, 1.0)):
                rm = report["reward"][task][arm]
                self.assertEqual(rm["n"], n)
                self.assertEqual(rm["mean_candidate_logit"], score)
                self.assertEqual(rm["mean_reference_logit"], 1.0)
                self.assertEqual(rm["mean_margin"], score - 1.0)
                self.assertEqual(rm["win_rate"], float(score > 1.0))
                hygiene = report["dialogue_hygiene"][task][arm]
                self.assertEqual(hygiene["question_rate"], question)
                self.assertEqual(hygiene["json_leak_rate"], 0.0)
                self.assertEqual(hygiene["sentence_count_le_2"], 1.0)
            pairs = report["paired_win_tie_loss"]["reward"][task]
            for key in ("m2_structured vs direct", "m2_structured vs m2_prompt_only", "m2_prompt_only vs direct"):
                self.assertEqual((pairs[key]["win"], pairs[key]["tie"], pairs[key]["loss"]), (n, 0, 0))


class BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = run.build_requests()

    def setUp(self):
        fixtures = ExitStack()
        self.addCleanup(fixtures.close)
        self.tmp = Path(fixtures.enter_context(TemporaryDirectory()))
        self.output = self.tmp / "local"
        fixtures.enter_context(disconnected())
        fixtures.enter_context(redirect_stdout(io.StringIO()))
        fixtures.enter_context(mock.patch.dict(os. environ, OPENAI_API_KEY="offline-fixture",
                                               OPENAI_BASE_URL="https://example.invalid/v1/"))
        fixtures.enter_context(mock.patch.dict(sys.modules, {"torch": None, "transformers": None}))
        self.http = fixtures.enter_context(mock.patch("urllib.request.urlopen"))
        self.sleep = fixtures.enter_context(mock.patch("time.sleep"))

    def generate(self, rows, *options):
        with mock.patch.object(run, "build_requests", return_value=rows):
            run.main(["--phase", "generate", "--backend", "openai_api",
                      "--output-dir", str(self.output), *options])

    @staticmethod
    def completion(content, usage=None, reason="stop"):
        value = {"choices": [{"message": {"content": content}, "finish_reason": reason}]}
        if usage is not None:
            value["usage"] = usage
        return io.BytesIO(json.dumps(value).encode())

    @staticmethod
    def http_error(code, message):
        body = json.dumps({"error": {"message": message}}).encode()
        return HTTPError("https://example.invalid/v1/chat/completions", code, message, {}, io.BytesIO(body))

    def test_stdlib_dry_runs_resolve_model_names_and_budgets(self):
        os. environ.pop("OPENAI_API_KEY")
        hub_name = "Qwen/Qwen2.5-7B-Instruct"
        cases = [
            ("openai_api", [], "gpt-5-mini"),
            ("hub_local", [], hub_name),
            ("hub_local", ["--model-dir", str(self.tmp / "snapshot")], "snapshot"),
            ("hub_local", ["--model-dir", str(self.tmp / "snapshot"), "--model-name", hub_name], hub_name),
        ]
        for backend, extra, expected in cases:
            with self.subTest(backend=backend, args=extra):
                summary = stdlib_cli("--backend", backend, "--output-dir", str(self.output),
                                     "--max-total-tokens", "500000", "--dry-run", *extra).stdout
                self.assertIn(f"backend={backend}", summary)
                self.assertIn(f"model_name={expected}", summary)
                self.assertIn("max_total_tokens=500000", summary)
                self.assertIn("max_completion_tokens", summary)
                self.assertIn("estimated", summary)
        self.assertFalse(self.output.exists())

    def test_hub_snapshot_name_and_accelerate_fallback(self):
        directory = self.tmp / "Qwen2.5-7B-Instruct"
        cached = self.tmp / "local-snapshot-revision"
        cached.mkdir()
        directory.symlink_to(cached, target_is_directory=True)
        (directory / "config.json").write_text('{"architectures":["Qwen2ForCausalLM"]}')
        row = next(r for r in self.rows if r["arm"] == "m2_structured")
        tokenizer = TinyTokenizer()
        model = TinyLM(tokenizer)
        model.to = mock.Mock(return_value=model)
        load = mock.Mock(side_effect=[ImportError("device_map requires accelerate"), model])
        transformers = SimpleNamespace(AutoModelForCausalLM=SimpleNamespace(from_pretrained=load),
                                       AutoModelForSequenceClassification=mock.Mock(),
                                       AutoTokenizer=SimpleNamespace(from_pretrained=mock.Mock(return_value=tokenizer)))
        torch = SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: True, empty_cache=mock.Mock()),
                                inference_mode=nullcontext, manual_seed=mock.Mock(), bfloat16="bf16")
        with mock.patch.dict(sys.modules, torch=torch, transformers=transformers), \
                mock.patch.object(run, "build_requests", return_value=[row]):
            run.main(["--backend", "hub_local", "--model-dir", str(directory), "--output-dir", str(self.output),
                      "--phase", "generate"])
        self.assertEqual(load.call_args_list, [
            mock.call(str(directory.resolve()), device_map="cuda", torch_dtype="bf16", local_files_only=True),
            mock.call(str(directory.resolve()), torch_dtype="bf16", local_files_only=True),
        ])
        model.to.assert_called_once_with("cuda")
        self.http.assert_not_called()
        record = run.read_records([row], self.output)[row["id"]]
        self.assertEqual(record["backend"], "hub_local")
        self.assertEqual(record["model_name"], directory.name)
        self.assertEqual(record["raw_preview"], step_json(1)[:400])

    def test_generate_requires_api_key_only_for_live_work(self):
        os. environ.pop("OPENAI_API_KEY")
        with self.assertRaisesRegex(RuntimeError, "OPENAI_API_KEY"):
            self.generate(self.rows[:1])
        self.http.assert_not_called()

    def test_response_format_rejection_retries_once_and_only_for_that_option(self):
        row = next(r for r in self.rows if r["arm"] == "m2_structured")
        for code, keyword in ((400, "response_format"), (422, "json_object")):
            with self.subTest(code=code):
                self.output = self.tmp / str(code)
                self.http.reset_mock()
                self.http.side_effect = [self.http_error(code, f"Unsupported parameter {keyword}"),
                                         self.completion(step_json(2))]
                self.generate([row], "--max-retries", "0")
                self.assertEqual(self.http.call_count, 2)
                first, second = [json.loads(c.args[0].data) for c in self.http.call_args_list]
                self.assertEqual(first.pop("response_format"), {"type": "json_object"})
                self.assertEqual(second, first)
                record = run.read_records([row], self.output)[row["id"]]
                self.assertEqual(record["text"], "2")
                self.assertTrue(record["json_parse_ok"])
                self.assertGreater(record["usage"]["total_tokens"], 0)
        self.output = self.tmp / "unrelated"
        self.http.reset_mock()
        self.http.side_effect = self.http_error(400, "bad credentials")
        with self.assertRaisesRegex(RuntimeError, "400"):
            self.generate([row])
        self.http.assert_called_once()

    def test_transient_http_exponential_backoff_and_exhaustion(self):
        row = self.rows[0]
        self.http.side_effect = [self.http_error(429, "busy"), self.http_error(503, "unavailable"),
                                 self.completion("1")]
        self.generate([row], "--max-retries", "2", "--base-url", "https://override.invalid/api/")
        self.assertEqual(self.http.call_count, 3)
        self.assertEqual(self.http.call_args.args[0].full_url, "https://override.invalid/api/chat/completions")
        self.assertEqual(self.sleep.call_count, 2)
        delays = [c.args[0] for c in self.sleep.call_args_list]
        self.assertGreater(delays[0], 0)
        self.assertGreater(delays[1], delays[0])
        self.output = self.tmp / "exhausted"
        self.http.reset_mock()
        self.http.side_effect = [self.http_error(503, "busy") for _ in range(2)]
        with self.assertRaisesRegex(RuntimeError, "503"):
            self.generate([row], "--max-retries", "1")
        self.assertEqual(self.http.call_count, 2)
        self.assertFalse(run.checkpoint_path(self.output, row).exists())

    def test_timeout_and_provider_temperature_fallback(self):
        row = self.rows[0]
        self.http.side_effect = [TimeoutError("read timed out"),
                                 self.http_error(400, "temperature only supports the default"),
                                 self.completion("2", {"prompt_tokens": 50, "completion_tokens": 1})]
        self.generate([row], "--model-name", "local-chat-provider-model", "--max-retries", "1")
        first, retry, fallback = [json.loads(c.args[0].data) for c in self.http.call_args_list]
        self.assertEqual(first, retry)
        self.assertEqual(retry.pop("temperature"), 0.0)
        self.assertEqual(fallback, retry)
        self.sleep.assert_called_once()
        record = run.read_records([row], self.output)[row["id"]]
        self.assertIsNone(record["temperature"])
        reservation = run.api_prompt_bound(first["messages"]) + first["max_completion_tokens"]
        self.assertEqual(record["budget_tokens"], reservation + 51)

    def test_budget_counts_cached_responses_even_after_pending_rows(self):
        rows = [r for r in self.rows if r["task"] == LOCATION and r["arm"] == "direct"][:2]

        def reservation(row):
            return run.api_prompt_bound(run.api_messages(row)) + 1024

        rows.sort(key=reservation)
        cap = reservation(rows[-1])
        usage = {"prompt_tokens": 50, "completion_tokens": 100, "total_tokens": 150}
        self.http.side_effect = lambda *a, **kw: self.completion("1", usage)
        options = ["--reasoning-effort", "low", "--max-total-tokens", str(cap)]
        with self.assertRaisesRegex(RuntimeError, "token"):
            self.generate(rows, *options)
        self.http.assert_called_once()
        saved = run.checkpoint_path(self.output, rows[0])
        original = saved.read_bytes()
        self.assertFalse(run.checkpoint_path(self.output, rows[1]).exists())
        self.http.reset_mock()
        with self.assertRaisesRegex(RuntimeError, "token"):
            self.generate(list(reversed(rows)), *options)
        self.http.assert_not_called()
        self.generate(rows, "--reasoning-effort", "low", "--max-total-tokens", str(cap + 150))
        self.http.assert_called_once()
        self.assertEqual(saved.read_bytes(), original)
        self.assertEqual(len(run.read_records(rows, self.output)), 2)

    def test_budget_reserves_ambiguous_provider_failure_across_restarts(self):
        row = self.rows[0]
        reservation = run.api_prompt_bound(run.api_messages(row)) + 1024
        self.http.side_effect = self.http_error(503, "upstream connection lost")
        options = ["--reasoning-effort", "low", "--max-total-tokens", str(reservation)]
        with self.assertRaisesRegex(RuntimeError, "token"):
            self.generate([row], *options)
        self.http.assert_called_once()
        self.http.reset_mock()
        with self.assertRaisesRegex(RuntimeError, "token"):
            self.generate([row], *options)
        self.http.assert_not_called()
        self.assertFalse(run.checkpoint_path(self.output, row).exists())

    def test_resume_rejects_changes_in_model_endpoint_or_reasoning_effort(self):
        rows = self.rows[:2]
        self.http.return_value = self.completion("0")
        self.generate(rows[:1], "--reasoning-effort", "low")
        saved = run.checkpoint_path(self.output, rows[0])
        original = saved.read_bytes()
        self.http.reset_mock()
        for options in (["--reasoning-effort", "medium"],
                        ["--reasoning-effort", "low", "--model-name", "other-model"],
                        ["--reasoning-effort", "low", "--base-url", "https://other.invalid/v1"]):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.generate(list(reversed(rows)), *options)
            self.http.assert_not_called()
            self.assertFalse(run.checkpoint_path(self.output, rows[1]).exists())
            self.assertEqual(saved.read_bytes(), original)

    def test_missing_and_partial_api_usage(self):
        row = self.rows[0]
        reserve = run.api_prompt_bound(run.api_messages(row)) + 1024
        cases = [(None, reserve), ({"prompt_tokens": 48, "completion_tokens": 2}, 50),
                 ({"total_tokens": 60}, 60)]
        for i, (usage, expected) in enumerate(cases):
            with self.subTest(usage=usage):
                self.output = self.tmp / str(i)
                self.http.return_value = self.completion("1", usage)
                self.generate([row], "--reasoning-effort", "low")
                record = run.read_records([row], self.output)[row["id"]]
                self.assertEqual(record["usage"]["total_tokens"], expected)
                self.assertEqual(record["budget_tokens"], expected)

    def test_unwrapped_prompt_and_omitted_reasoning_effort(self):
        original = next(r for r in self.rows if r["arm"] == "direct" and r["task"] in BRIDGES)
        row = dict(original, prompt=" An unwrapped dialogue prompt. \n")
        self.http.return_value = self.completion("Try this.\n\nDiscard this.", reason="length")
        self.generate([row], "--model-name", "gpt-5-mini", "--reasoning-effort", "none")
        payload = json.loads(self.http.call_args.args[0].data)
        self.assertEqual(payload["messages"], [{"role": "user", "content": row["prompt"].strip()}])
        self.assertEqual(payload["max_completion_tokens"], row["max_new_tokens"])
        self.assertNotIn("reasoning_effort", payload)
        self.assertNotIn("temperature", payload)
        record = run.read_records([row], self.output)[row["id"]]
        self.assertEqual(record["text"], "Try this.")
        self.assertEqual(record["finish_reason"], "stop")

    def test_empty_length_capped_reasoning_completion_is_billed_and_scored(self):
        row = next(r for r in self.rows if r["task"] in BRIDGES and r["arm"] == "m2_structured")
        usage = {"prompt_tokens": 700, "completion_tokens": 2048}
        self.http.return_value = self.completion(None, usage, reason="length")
        self.generate([row], "--reasoning-effort", "low")
        record = run.read_records([row], self.output)[row["id"]]
        self.assertEqual(record["finish_reason"], "length")
        self.assertEqual(record["text"], "")
        self.assertTrue(record["raw_empty"])
        self.assertFalse(record["json_parse_ok"])
        self.assertEqual(record["raw_preview"], "")
        self.assertEqual(record["usage"]["total_tokens"], 2748)

    def test_api_generate_stdlib_score_and_reward_from_copied_checkpoints(self):
        inputs = iter(self.rows)
        raw_by_id = {}
        usage = {"prompt_tokens": 200, "completion_tokens": 115, "total_tokens": 315}

        def serve(request, **kwargs):
            row = next(inputs)
            self.assertEqual(request.full_url, "https://example.invalid/v1/chat/completions")
            self.assertEqual(request.get_header("Authorization"), "Bearer offline-fixture")
            self.assertEqual(kwargs["timeout"], 4.5)
            payload = json.loads(request.data)
            self.assertEqual(payload["model"], "gpt-5-mini")
            self.assertEqual(payload["reasoning_effort"], "low")
            self.assertNotIn("temperature", payload)
            self.assertNotIn("stop", payload)
            reply = REPLIES[ARMS.index(row["arm"])]
            if row["arm"] == "m2_structured":
                self.assertEqual(payload["messages"], row["messages"])
                self.assertEqual(payload["response_format"], {"type": "json_object"})
                self.assertEqual(payload["max_completion_tokens"], 2048)
                raw = step_json(1) if row["task"] == LOCATION else reply_json(reply)
                raw = raw.replace(PRIVATE_MARKER, PRIVATE_MARKER * 20)
            else:
                self.assertEqual(payload["max_completion_tokens"], 1024)
                self.assertNotIn("response_format", payload)
                if row["task"] == LOCATION:
                    self.assertEqual(payload["messages"], [{"role": "user", "content": row["prompt"]}])
                    raw = "0\nQ: More output" if row["arm"] == "direct" else "2 Problem: More output"
                else:
                    prefix = "<|im_start|>system\n"
                    suffix = "<|im_end|>\n<|im_start|>assistant\n"
                    system, user = payload["messages"]
                    self.assertEqual(system["role"], "system")
                    self.assertEqual(system["content"].strip(), row["prompt"][len(prefix):-len(suffix)].strip())
                    self.assertEqual(user, {"role": "user", "content": "Reply with the next teacher turn."})
                    raw = reply + "\nStudent: Extra text"
            raw_by_id[row["id"]] = raw
            return self.completion(raw, usage)

        self.http.side_effect = serve
        self.generate(self.rows, "--reasoning-effort", "low", "--timeout-seconds", "4.5")
        self.assertEqual(self.http.call_count, 216)
        records = run.read_records(self.rows, self.output)
        for row in self.rows:
            record = records[row["id"]]
            self.assertEqual(record["backend"], "openai_api")
            self.assertEqual(record["model_name"], "gpt-5-mini")
            self.assertEqual(record["reasoning_effort"], "low")
            self.assertEqual((record["prompt_tokens"], record["completion_tokens"]), (200, 115))
            self.assertEqual(record["usage"]["total_tokens"], 315)
            if row["arm"] == "m2_structured":
                self.assertTrue(record["json_parse_ok"])
                self.assertEqual(record["raw_preview"], raw_by_id[row["id"]][:400])
            expected = (("0", "2", "1") if row["task"] == LOCATION else REPLIES)[ARMS.index(row["arm"])]
            self.assertEqual(record["text"], expected)

        os. environ.pop("OPENAI_API_KEY")
        self.http.reset_mock()
        stdlib_cli("--backend", "openai_api", "--phase", "score", "--output-dir", str(self.output))
        local_report = read_json(self.output / (run.REPORT_NAME + ".json"))
        self.assertIsNone(local_report["reward"])
        self.assertEqual(local_report["model_name"], "gpt-5-mini")
        remote = self.tmp / "remote"
        shutil.copytree(self.output / "responses", remote / "responses")
        rm_dir = self.tmp / "rm"
        rm_dir.mkdir()
        tokenizer = TinyTokenizer()
        rm = TinyRM(tokenizer)
        torch = SimpleNamespace(inference_mode=nullcontext, cuda=SimpleNamespace(empty_cache=mock.Mock()))
        with mock.patch.dict(sys.modules, torch=torch), \
                mock.patch.object(run, "load_gpu_model", return_value=(tokenizer, rm)) as load:
            run.main(["--phase", "reward", "--rm-dir", str(rm_dir), "--output-dir", str(remote)])
        load.assert_called_once_with(rm_dir, reward=True)
        self.http.assert_not_called()
        report = read_json(remote / (run.REPORT_NAME + ".json"))
        self.assertEqual(report["backend"], "openai_api")
        self.assertEqual(report["model"], "gpt-5-mini")
        self.assertEqual(report["reasoning_effort"], "low")
        for key in ("responses_sha256", "model_snapshot", "model_name", LOCATION, "dialogue_hygiene"):
            self.assertEqual(report[key], local_report[key])
        for task in (*BRIDGES, "combined"):
            for arm, logit in zip(ARMS, (0.25, 1.0, 3.75)):
                scored = report["reward"][task][arm]
                self.assertEqual(scored["win_rate"], float(logit > 1.0))
                self.assertEqual(scored["mean_margin"], logit - 1.0)
        markdown = (remote / (run.REPORT_NAME + ".md")).read_text()
        self.assertIn("gpt-5-mini", markdown)
        self.assertIn("Win rate vs reference", markdown)
        self.assertNotIn(PRIVATE_MARKER, markdown)
        self.assertNotIn(PRIVATE_MARKER, json.dumps(report))


if __name__ == "__main__":
    unittest.main(verbosity=2)
