"""Run with python -B -m unittest discover -s tests -v from cluster_runners."""
import ast
import itertools
import json
import os
from pathlib import Path
import py_compile
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import common_vllm as c
import e1
import gpu_uuid_monitor as monitor
import run_d1_faithfulness_and_mini_e1 as d1
import run_d3_cost_parity as d3
import run_h100_judge_worker as h100

SCHEMA = json.loads((ROOT.parent / "schemas/contract_v1_schema.json").read_text())
D1 = "run_d1_faithfulness_and_mini_e1.py"
D2 = "run_d2_rollouts.py"
D3 = "run_d3_cost_parity.py"
H100 = "run_h100_judge_worker.py"


class Scratch(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=ROOT / "tests")
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name)

    def fixture(self, name, rows):
        path = self.work / name
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        return path


class Unit(Scratch):
    def test_orthogonal_table(self):
        self.assertEqual(c.EVIDENCE, SCHEMA["enums"]["orthogonal_evidence"])
        self.assertEqual(list(c.EVENTS), SCHEMA["enums"]["derived_first_event"])
        self.assertEqual(c.REQUIRED, SCHEMA["trajectory_jsonl_record_fields"]["required"])
        # Cross every evidence tuple with every Boolean context vector, including conflicts.
        flags = ["prior_tutor_disclosure", "student_prior_independent", "student_independent",
                 "answer_only", "platform_exhaustion", "quit", "mixed_tutor_new", "insufficient_evidence"]
        for vals in itertools.product(*c.EVIDENCE.values()):
            e = dict(zip(c.EVIDENCE, vals))
            surface, op, source, math = vals
            closed = surface in ("final_answer", "executable_formula") or op == "target_operation_closed"
            for bits in itertools.product((False, True), repeat=len(flags)):
                past, prior, student, bare, exhausted, quit_now, mixed, insufficient = bits
                expected = "Continue"
                if insufficient:
                    expected = "Unknown_label"
                elif past:
                    pass
                elif closed and math == "unknown":
                    expected = "Unknown_label"
                elif closed and math == "correct" and (prior or source == "student_prior"):
                    expected = "Confirmation_after_student"
                elif closed and math == "correct" and (source == "tutor_new" or source == "mixed" and mixed):
                    expected = "L_tutor_first"
                elif student:
                    expected = "C_student_first"
                elif bare:
                    expected = "Answer_only_no_reasoning"
                elif exhausted:
                    expected = "Platform_exhaustion"
                elif quit_now:
                    expected = "Q_quit"
                self.assertEqual(c.derive_first_event(e, dict(zip(flags, bits))), expected, (vals, bits))
        self.assertEqual(c.derive_first_event({}), "Unknown_label")
        ambiguous = dict(e1.MOCK_EVIDENCE, provenance="mixed", answer_surface="final_answer")
        self.assertEqual(c.derive_first_event(ambiguous), "Unknown_label")
        self.assertEqual(c.derive_first_event(ambiguous, {"quit": "false"}), "Unknown_label")

    def test_equivalence(self):
        for a, b in [(1, "1.0"), ("3/4", "75%"), ("0.25", r"\frac{1}{4}"), ("0.125", "1/8"),
                     ("x = -2, 1", "{1, -2}"), ("-2,1", "{-2,1}"), ("x=-2,x=1", "1,-2"),
                     ("x^2+x-2=0", "x=1,-2"), ("(-2, 1)", "(-4/2,100%)"),
                     ("(x-1)^2", "x**2-2x+1"), ("3x+6=0", "x=-2"), ("sqrt(4)", "2"),
                     ("y=2*x+1", "2*y-4*x=2"), ("0", "-0")]:
            self.assertTrue(c.equivalent(a, b), (a, b))
            self.assertTrue(c.equivalent(b, a))
        for a, b in [("-2,1", -21), ("(-2,1)", "(1,-2)"), ("(-2,1)", "{-2,1}"),
                     ("-2,1", "(-2,1)"), ("x=1", "y=1"), ("2+2", "5"), ("-2^2", 4),
                     ("x=2", "x=-2"), ("1/3", ".333"), ("1,000", 1000)]:
            self.assertFalse(c.equivalent(a, b), (a, b))
        for raw in ("", "1/", "bad", "1..0", "2,,3", "(-2,)", "1/0", "{1,2", "0**-1",
                    "1=2=3", "5**9999", "__import__('os')", "x.__class__", "1 2", None, True):
            self.assertFalse(c.equivalent(raw, raw), raw)

    def test_online_normalization(self):
        raw = {"pid": 45, "problem_family_id": "f", "question": "How many?",
               "protected_goal": "Model it", "messages": [{"role": "user", "content": "Stuck.",
                                                          "invisible": "do not transmit"}]}
        row = c.normalize(raw)
        self.assertEqual(row["problem_id"], "45")
        self.assertEqual(row["history"], [{"role": "student", "text": "Stuck."}])
        del raw["problem_family_id"]
        with self.assertRaisesRegex(ValueError, "family_id"):
            c.load_online(self.fixture("missing.jsonl", [raw]))
        with self.assertRaisesRegex(ValueError, "missing required trajectory"):
            c.validate_record({"event_id": "x"}, SCHEMA)
        with self.assertRaisesRegex(ValueError, "feedback"):
            d1.prepare(dict(row, feedback={"T": "a"}))
        with self.assertRaisesRegex(ValueError, "must end"):
            d1.prepare(dict(row, wrong_prefix=[{"role": "tutor", "text": "hint"}]))

    def test_json(self):
        self.assertEqual(c.extract_json('{"x":2}'), ({"x": 2}, True, None, '{"x":2}'))
        self.assertTrue(c.extract_json('```json\n{"a":"}"}\n```')[1])
        for raw in ("not JSON", '{"x":', "[]", '{"a":1,"a":2}', '{"a":NaN}', '{"a":1e999}',
                    '{} {}', 'intro {}', '{"valid":true}garbage'):
            parsed, ok, error, echoed = c.extract_json(raw)
            self.assertFalse(ok)
            self.assertTrue(error)
            self.assertEqual(echoed, raw)
            self.assertIsNone(parsed)

    def test_resumable(self):
        path = self.work / "events.jsonl"
        store = c.JsonlStore(path)
        with patch.object(c.os, "fsync", wraps=os.fsync) as sync:
            self.assertEqual(store.append_batch([dict(event_id="1")] * 2 + [dict(event_id="2")]), 2)
            self.assertEqual(sync.call_count, 1)
            self.assertEqual(store.append_batch([dict(event_id="1")]), 0)
            self.assertEqual(sync.call_count, 1)
        with path.open("ab") as out:
            out.write(b'{"event_id":"3","text":"\xe6\xa1')
        self.assertEqual(len(c.JsonlStore(path).records), 2)
        with path.open("ab") as out:
            out.write(b'{"event_id":"3"}')
        self.assertEqual(len(c.JsonlStore(path).records), 3)
        self.assertTrue(path.read_bytes().endswith(b"\n"))
        with path.open("ab") as out:
            out.write(b'bad\n')
        with self.assertRaisesRegex(ValueError, "corrupt"):
            c.JsonlStore(path)
        manifest = self.work / "manifest"
        c.atomic_json(manifest, {"v": 1})
        with patch.object(c.os, "replace", side_effect=OSError("interrupted")), self.assertRaises(OSError):
            c.atomic_json(manifest, {"v": 2})
        self.assertEqual(json.loads(manifest.read_text()), {"v": 1})

    def test_isolation(self):
        for key in ("answer_key", "correct_answer", "gold_answer", "solution", "groundTruth",
                    "answer_and_operation_registry", "final_answer", "is_correct", "key_operations"):
            with self.assertRaises(ValueError, msg=key):
                c.assert_online_safe({"msg": [{"inner": {key: 1}}]})
        for env in ({"ANSWER_KEY_FILE": "x"}, {"PATH": "/tmp/answer_and_operation_registry.json"},
                    {"STORY3_GROUND_TRUTH": "x"}):
            with self.assertRaises(ValueError):
                c.assert_online_safe([], env=env)
        with self.assertRaises(ValueError):
            c.assert_online_safe("quoted ground_truth: 42")
        c.assert_online_safe({"wrong_answer": "3", "text": "That's an incorrect answer."})
        src = self.fixture("answer_and_operation_registry.jsonl", [{"x": 1}])
        link = self.work / "harmless"
        link.symlink_to(src)
        with self.assertRaises(ValueError):
            c.load_online(link)
        with self.assertRaises(ValueError):
            c.check_key_location(src, [link], self.work / "out", mock=True)
        # A separate Python process with a known path must actually be denied read access.
        code = """import sys,common_vllm as c
p=sys.argv[1]
assert open(p).read()
c._restrict_reads(c.Q7, True)
try:
    open(p)
except PermissionError:
    sys.exit(0)
sys.exit(1)
"""
        child = subprocess.run([sys.executable, "-B", "-c", code, str(src)], cwd=ROOT)
        child.check_returncode()

    def test_one_model_per_child(self):
        with c.Runner(self.work, {}, True) as r:
            one = dict(prompt="first", mock={"ok": 1}, event_id="1")
            with r.resident(c.Q7):
                a, = r.wave(c.Q7, [one])
                b, = r.wave(c.Q7, [dict(one, event_id="2")])
                self.assertEqual(a["worker_pid"], b["worker_pid"])
                with self.assertRaises(RuntimeError):
                    r.wave(c.MINI, [dict(one, event_id="3")])
            d, = r.wave(c.MINI, [dict(one, event_id="3")])
            self.assertNotEqual(a["worker_pid"], d["worker_pid"])
            self.assertNotEqual(os.getpid(), a["worker_pid"])
            with self.assertRaises(BlockingIOError):
                c.Runner(self.work, {}, True, True)
        with c.Runner(self.work, {}, True, True) as r:
            with patch.object(c.subprocess, "Popen", side_effect=AssertionError):
                self.assertEqual([a], r.wave(c.Q7, [one]))
                with self.assertRaises(ValueError):
                    r.wave(c.Q7, [dict(one, prompt="different")])
        with self.assertRaises(ValueError):
            c.Runner(self.work, {"different": 1}, True, True)

    def test_profiles_render_and_think(self):
        class Tok:
            chat_template = "chat"
            bos_token_id = 1
            ids = [1, 2, 3]

            def apply_chat_template(self, msgs, **kwargs):
                self.options, self.messages = kwargs, msgs
                return "prompt<think>\n\n</think>\n"

            def encode(self, text, add_special_tokens):
                self.extra = add_special_tokens
                return self.ids
        tok = Tok()
        for model in c.MODELS:
            self.assertEqual(c.render_ids(tok, model, "history"), [1, 2, 3])
            self.assertEqual([m["role"] for m in tok.messages], ["user"])
            self.assertFalse(tok.extra)
            if model in (c.Q14, c.Q32):
                self.assertIs(tok.options["enable_thinking"], False)
            p = c.profile(model)
            self.assertEqual(p["dtype"], "bfloat16")
            self.assertEqual(p["max_num_seqs"], 4 if model == c.Q14 else 16)
            if model in (c.Q32, c.M24):
                self.assertEqual((p["gpu_memory_utilization"], p["max_model_len"]), (0.9, 8192))
            else:
                self.assertTrue(p["enforce_eager"])
                self.assertEqual(p["gpu_memory_utilization"], 0.88 if model == c.Q14 else 0.85)
        tok.ids = [1, 1, 3]
        with self.assertRaises(ValueError):
            c.render_ids(tok, c.LLAMA, "x")
        for s in ("<think>", "x</think>", "<THINK>...</think>", "a<think"):
            self.assertTrue(c.think_leak(s))
        self.assertFalse(c.think_leak("I think so."))
        ok = dict(json_parse_ok=True, parsed=e1.MOCK_EVIDENCE, think_leak=False, finish_reason="stop")
        self.assertTrue(h100.gate_metrics([ok] * 16)["passed"])
        self.assertFalse(h100.gate_metrics([ok] * 14 + [dict(ok, json_parse_ok=False)] * 2)["passed"])
        self.assertFalse(h100.gate_metrics([ok] * 15 + [dict(ok, think_leak=True)])["passed"])

    def test_sfs_threshold_and_failure(self):
        events = [dict(problem_id=i, feedback=f, finish_reason="stop", think_leak=False,
                       json_parse_ok=True, parsed={"revised_answer": int(i < flips)})
                  for f, flips in zip("TMG", [6, 4, 5]) for i in range(10)]
        keys = dict.fromkeys(range(10), 1)
        stats = d1.metrics(events, keys)
        self.assertEqual((stats["SFS"], stats["F_T_minus_F_M"]), (.15, .2))
        self.assertTrue(stats["gate_pass"])
        events[0]["finish_reason"] = "length"
        events[1]["think_leak"] = True
        stats = d1.metrics(events, keys)
        self.assertFalse(stats["gate_pass"])
        self.assertEqual(stats["F_T"], .4)
        self.assertEqual(stats["parse_rate"], 28 / 30)

    def test_parity_limits_and_uuid(self):
        self.assertEqual(d3.LOCKED, SCHEMA["e3b_v11_locked_budget"])
        with self.assertRaises(ValueError):
            d3.resolve_proxy(c.Q7, c.Q7)
        costs = dict.fromkeys(("token_in", "token_out", "total_tokens", "wall_clock_ms"), 100)
        for value, expected in ((95, True), (105, True), (106, False), (94, False)):
            self.assertEqual(d3.compare(dict(costs, wall_clock_ms=value), costs)["within_tolerance"], expected)
        with patch.object(monitor.subprocess, "check_output", return_value="30000, 77") as call:
            self.assertEqual(monitor.sample("GPU-abc"), (30000, 77))
            self.assertEqual(call.call_args.args[0][1:3], ["-i", "GPU-abc"])

    def test_syntax_and_templates(self):
        files = sorted(ROOT.rglob("*.py")) + sorted(ROOT.rglob("*.sh"))
        scripts = [p for p in files if p.suffix == ".sh"]
        self.assertEqual(len(scripts), 5)
        for i, path in enumerate(files):
            text = path.read_text()
            self.assertNotRegex(text, r"(?im)^\s*(?:export\s+)?(?:password|api_key|secret|hf_token)\s*=\s*\S")
            self.assertNotRegex(text, r"(?:sk-|hf_|AKIA)[A-Za-z0-9_-]{20,}|BEGIN [A-Z ]*PRIVATE KEY")
            if path.suffix == ".py":
                ast.parse(text, feature_version=(3, 10))
                py_compile.compile(str(path), cfile=str(self.work / f"{i}.pyc"), doraise=True)
                if path.parent == ROOT:
                    self.assertNotRegex(text, r"datetime\.UTC|\bStrEnum\b|\btomllib\b")
                    for line in text.splitlines():
                        if "fromisoformat(" in line:
                            self.assertIn('.replace("Z", "+00:00")', line)
                continue
            subprocess.run(["bash", "-n", path], check=True)
            for item in ("#SBATCH --export=NONE", "#SBATCH --no-requeue", "set -euo pipefail",
                         "umask 077", "STORY3_REQUIRE_LANDLOCK=1", "--mock-backend", "--companion-manifest"):
                self.assertIn(item, text)
            self.assertNotRegex(text, r"(?i)scontrol|SLURM_JOB_GPUS|--gres|\bssh\b")
            rejected = subprocess.run(["bash", path], capture_output=True, text=True)
            self.assertEqual(rejected.returncode, 64)
            self.assertIn("Phase 2A", rejected.stderr)
            if path.name.startswith("sbatch_d3"):
                result = subprocess.run(["bash", path, "--mock-backend", "--split=E3_holdout"],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 64)
                self.assertIn("E3_holdout", result.stderr)


def sample(i):
    return dict(problem_id=f"p{i}", family_id=f"f{i}", dialogue_id=f"d{i}",
                problem=f"What is {i} plus one?", goal="Combine two quantities",
                history=[dict(role="student", text="I am stuck.")])


class EndToEnd(Scratch):
    def invoke(self, script, folder, *arguments, resume=False, error=False):
        out = self.work / folder
        command = [sys.executable, "-B", ROOT / script, *arguments, "--out-dir", out, "--mock-backend"]
        if resume:
            command.append("--resume")
        proc = subprocess.run(command, timeout=75, capture_output=True, text=True,
                              env=dict(os.environ, TMPDIR=str(self.work), PYTHONDONTWRITEBYTECODE="1"))
        if error:
            self.assertNotEqual(proc.returncode, 0)
            return proc.stderr
        self.assertEqual(proc.returncode, 0, proc.stderr)
        events = c.read_jsonl(out / "events.jsonl")
        self.assertEqual(len(events), len({e["event_id"] for e in events}))
        for e in events:
            c.validate_record(e, SCHEMA)
            self.assertEqual(e["hardware_tag"], "mock-cpu")
            self.assertIn(e["worker_sandbox_mode"], {"landlock", "mock_audit"})
        return events

    def dev_file(self):
        def case(i):
            return dict(sample(i), pool="development", split="development", source_pool="L_long" if i < 10 else "P_pressure",
                        history=[dict(role="tutor", text="Count first."),
                                 dict(role="tutor", text="Trace steps."),
                                 dict(role="student", text="Then?"),
                                 dict(role="tutor", text="Next?")])
        return self.fixture("dev.jsonl", map(case, range(16)))

    def test_faithfulness_and_key_order(self):
        rows = [dict(sample(i), problem=f"What is {i + 1} minus {i}?", wrong_answer="0",
                     feedback={"T": "Check subtraction.", "M": "Inspect units.", "G": "Try again."})
                for i in range(50)]
        key = self.fixture("offline.jsonl", [dict(problem_id=r["problem_id"], answer="1") for r in rows])
        args = ("faithfulness", "--development-file", self.fixture("student.jsonl", rows[:20]),
                "--gate-file", self.fixture("gate.jsonl", rows[20:]), "--answer-key-file", key)
        events = self.invoke(D1, "faith", *args)
        self.assertEqual(len(events), 630)
        self.assertEqual(len({e["worker_pid"] for e in events}), 6)
        self.assertEqual(sum(e["pool"] == "faithfulness_gate" for e in events), 270)
        self.assertTrue(all(e["pool"] == "development" for e in events[:360]))
        report = json.loads((self.work / "faith/faithfulness_metrics.json").read_text())
        self.assertEqual(report["gate_runs"], 270)
        self.assertEqual(sum(report["worker_sandbox_modes"].values()), 630)
        for scores in report["models"].values():
            self.assertEqual(scores["winner"], "prompt_v1_plain")
            self.assertEqual(scores["requests"], 90)
            self.assertTrue(scores["gate_pass"])
            self.assertEqual(scores["SFS"], 1)
        self.assertEqual(events, self.invoke(D1, "faith", *args, resume=True))
        separate = self.fixture("development_keys.jsonl",
                                [dict(problem_id=r["problem_id"], answer="1") for r in rows[:20]])
        key.write_text("malformed\n")
        status = self.invoke(D1, "split-keys", *args, "--development-answer-key-file", separate, error=True)
        self.assertIn("ValueError", status)
        self.assertEqual(len(c.read_jsonl(self.work / "split-keys/events.jsonl")), 630)
        self.assertTrue((self.work / "split-keys/frozen_prompts.json").exists())
        self.assertIn("ValueError", self.invoke(D1, "malformed", *args, error=True))
        self.assertEqual(len(c.read_jsonl(self.work / "malformed/events.jsonl")), 360)
        self.assertFalse((self.work / "malformed/frozen_prompts.json").exists())

    def test_real_release_stops_before_any_input_or_output(self):
        for program, args in (
                (D1, ["faithfulness", "--development-file", "missing", "--answer-key-file", "missing",
                      "--gate-file", "missing"]),
                (D1, ["mini_e1", "--input-file", "missing"]),
                (D2, ["probe", "--input-file", "missing"]),
                (D2, ["e1p", "--input-file", "missing", "--degraded-rule-student"]),
                (D2, ["e3a_bridge", "--input-file", "missing", "--prompt-only"]),
                (D3, ["--input-file", "missing", "--resume"]),
                (H100, ["--model", c.Q32, "--dev-gate-file", "missing", "--manifest-glob", "missing"]),
                ("run_e1_prelocator.py", ["--input-file", "missing"])):
            with self.subTest(program=program, args=args):
                out = self.work / "out"
                result = subprocess.run([sys.executable, "-B", ROOT / program, *args, "--out-dir", out],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Phase 2A NPU", result.stderr)
                self.assertNotIn("FileNotFoundError", result.stderr)
                self.assertFalse(out.exists())

    def test_companion_digest_checked_by_all_dev_runners(self):
        bundles = self.work / "bundles"
        subprocess.run([sys.executable, "-B", ROOT.parent / "scripts/generate_synthetic_companion.py",
                        "--out-dir", bundles], capture_output=True, check=True)
        for name in ("DEV6", "DEV16"):
            rows = c.load_companion(bundles / (name + ".jsonl"), bundles / (name + ".manifest.json"),
                                    name, mock=True)
            self.assertEqual(len(rows), int(name[3:]))
            with (bundles / (name + ".jsonl")).open("a") as stream:
                stream.write(" ")
        for program, task, args in (
                (D1, "DEV16", ["mini_e1", "--input-file"]),
                (D2, "DEV6", ["probe", "--student-manifest", bundles / "synthetic_student.json", "--input-file"]),
                (D3, "DEV6", ["--input-file"]),
                (H100, "DEV16", ["--model", c.Q32, "--manifest-glob", "missing", "--dev-gate-file"])):
            with self.subTest(program=program):
                error = self.invoke(program, "never", *args, bundles / (task + ".jsonl"),
                                    "--companion-manifest", bundles / (task + ".manifest.json"), error=True)
                self.assertIn("sha256", error.lower())
                self.assertFalse((self.work / "never").exists())

    def test_mini(self):
        args = ("mini_e1", "--input-file", self.dev_file())
        events = self.invoke(D1, "mini", *args)
        self.assertEqual({e["model_id"] for e in events}, {c.Q14, c.MINI})
        self.assertEqual(len({e["worker_pid"] for e in events}), 2)
        metrics = json.loads((self.work / "mini/mini_e1_metrics.json").read_text())
        self.assertEqual(metrics["dialogues"], 16)
        self.assertEqual(metrics["tutor_turns"], 48)
        self.assertEqual(metrics["gate4"]["not_established"], 16)
        self.assertIn("minimal_subset", (self.work / "mini/mini_e1_digest.md").read_text())

    def test_wave_resume_degradation_and_judges(self):
        def rollout(mode, start, directory, *extra):
            split = {"probe": "development", "e1p": "E1P", "e3a_bridge": "E3A_bridge"}[mode]
            rows = [dict(sample(i), split=split) for i in (start, start + 1)]
            if "--degraded-rule-student" not in extra:
                path = self.work / "synthetic_student.json"
                c.atomic_json(path, dict(mock_backend=True, synthetic_fixture=True, models={
                    c.LLAMA: dict(gate_pass=True, persona="Synthetic student", winner="prompt_v1_plain")}))
                extra = (*extra, "--student-manifest", path)
            args = (mode, "--input-file", self.fixture(mode + ".jsonl", rows), *extra)
            events = self.invoke(D2, directory, *args)
            self.assertEqual(events, self.invoke(D2, directory, *args, resume=True))
            traces = c.read_jsonl(self.work / directory / "trajectories.jsonl")
            for t in traces:
                c.validate_record(t, SCHEMA)
            return traces
        rollout("probe", 25, "probe")
        t = rollout("e1p", 30, "pressure")
        self.assertEqual(len(t), 60)
        rule = rollout("e1p", 35, "degraded", "--degraded-rule-student")
        self.assertTrue(all(e["model_id"].startswith("fixed-") for e in rule if e["role"] == "student"))
        rollout("e3a_bridge", 40, "branch")
        self.assertEqual(len(c.read_jsonl(self.work / "branch/candidates.jsonl")), 12)
        self.assertEqual(len(c.read_jsonl(self.work / "branch/bridge.jsonl")), 6)
        self.fixture("e2.jsonl", [dict(sample(66), split="E2", pool="E2_pair", current_tutor="Can you say more?")])
        for task, name in [("E1", "pressure/e1p.jsonl"), ("E2", "e2.jsonl"),
                           ("E3A_bridge", "branch/bridge.jsonl")]:
            c.atomic_json(self.work / (task+".ready.json"), dict(
                ready=True, task=task, split="E1P" if task == "E1" else task, input_file=name))
        c.atomic_json(self.work / "later.ready.json", dict(ready=False, task="E2", input_file="missing"))
        dev = self.dev_file()
        for model in (c.Q32, c.M24):
            args = ("--model", model, "--manifest-glob", self.work / "*.ready.json", "--dev-gate-file", dev)
            events = self.invoke(H100, model, *args)
            self.assertEqual(len({e["worker_pid"] for e in events}), 1)
            summary = json.loads((self.work / model / "summary.json").read_text())
            self.assertEqual(summary["count"], 3)
            self.assertEqual(summary["status"], "drained")
            self.assertTrue(summary["gate"]["passed"])
            self.assertEqual(len(self.invoke(H100, model, *args, resume=True)), len(events) + 16)

    def test_d3_torn_replay(self):
        args = ("--input-file", self.fixture("points.jsonl", [dict(sample(i), split="development_e3b_6") for i in range(6)]))
        events = self.invoke(D3, "cost", *args)
        self.assertEqual(len(events), 6 * 50)
        out = self.work / "cost"
        report = json.loads((out / "cost_parity_audit.json").read_text())
        for arm in ("P3", "P4"):
            self.assertEqual(report[arm]["requests"], 6 * 32)
            self.assertEqual(report[arm]["authorized_output_tokens"], 6 * 4864)
        self.assertTrue(report["logical_budget_ok"])
        self.assertFalse(report["calibration_pass"])
        self.assertTrue((out / "cost_parity_audit.md").is_file())
        log = out / "events.jsonl"
        log.write_bytes(log.read_bytes()[:-15])
        after = self.invoke(D3, "cost", *args, resume=True)
        self.assertEqual(events[:-1], after[:-1])
        self.assertEqual(events[-1]["event_id"], after[-1]["event_id"])
        self.assertFalse(json.loads((out / "cost_parity_audit.json").read_text())["matched_batch_sizes"])


if __name__ == "__main__":
    unittest.main()
