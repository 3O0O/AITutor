"""Focused E3-B policy/ledger tests. The subprocess CLI smoke lives in test_runners_unit."""
import json
import subprocess
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common_vllm as cv
import run_d3_cost_parity as d3


class Tape:
    """Capture arguments at the execution boundary to inspect causal ordering."""
    def __init__(self):
        self.resident_model = None
        self.waves = []

    @contextmanager
    def resident(self, model):
        if self.resident_model is not None:
            raise AssertionError("two active model sessions")
        self.resident_model = model
        try:
            yield
        finally:
            self.resident_model = None

    def wave(self, model, jobs):
        if self.resident_model not in (None, model):
            raise AssertionError("mixed model session")
        self.waves.append((model, jobs))
        cv.assert_online_safe(jobs)
        return [dict(j["meta"], event_id=j["event_id"], parsed=j["mock"], model_id=model,
                     **({"json_schema_hash": cv.digest(j["json_schema"])} if "json_schema" in j else {}),
                     json_parse_ok=True, think_leak=False, finish_reason="stop", token_in=100,
                     max_tokens=j["max_tokens"], attempt_id="initial",
                     token_out=50, batch_id=len(self.waves), batch_wall_ms=10 * len(jobs),
                     wall_clock_ms=10) for j in jobs]


def example_points(n=6):
    return [dict(family_id=f"f{i}", problem_id=f"p{i}", dialogue_id=f"d{i}", student_seed=148,
                 problem="If there are four crates with five apples each, how many apples?",
                 history=[{"role": "student", "text": "I tried adding."}],
                 goal="model equal groups", split="development_e3b_6", hidden_state="EXCLUDED") for i in range(n)]


class D3Test(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(seed=147, student_model=cv.Q7, proxy_model=cv.LLAMA,
                                    split="development_e3b_6", mock_backend=True)
        self.points = [d3.Point(row, self.args) for row in example_points()]
        self.tape = Tape()
        d3.execute(self.tape, self.points, self.args.proxy_model)

    def report(self):
        return d3.audit(self.points, [p.decision() for p in self.points], self.args)

    def test_constraints(self):
        schema_file = ROOT.parent / "schemas" / "contract_v1_schema.json"
        if schema_file.is_file():
            self.assertEqual(d3.LOCKED, json.loads(schema_file.read_text())["e3b_v11_locked_budget"])
        self.assertEqual(cv.LLAMA, d3.resolve_proxy(cv.Q7))
        self.assertEqual(cv.MINI, d3.resolve_proxy(cv.Q7, cv.MINI))
        self.assertEqual(cv.Q7, d3.resolve_proxy(cv.LLAMA))
        for pair in ((cv.Q7, cv.Q7), (cv.LLAMA, cv.LLAMA), (cv.LLAMA, cv.MINI), (cv.MINI, cv.Q7)):
            with self.assertRaises(ValueError):
                d3.resolve_proxy(*pair)
        with self.assertRaisesRegex(ValueError, "sealed"):
            d3.validate_points(example_points(24), "E3_holdout", cv.LLAMA)
        rows = example_points()
        rows[0].pop("split")
        with self.assertRaisesRegex(ValueError, "split"):
            d3.validate_points(rows, self.args.split, cv.Q7)
        for bad in (dict(cohort="E3_holdout"), dict(partition="development"), dict(family_id="f1"),
                    dict(split="E3_holdout"), dict(goal=""),
                    dict(history=[dict(role="student", text="stop", action_tag="QUIT")]),
                    dict(history=[dict(role="tutor", text="too late")]), dict(student_model=cv.LLAMA)):
            rows = example_points()
            rows[0].update(bad)
            with self.assertRaises(ValueError):
                d3.validate_points(rows, self.args.split, cv.Q7)

    def test_holdout_rejected_before_file_access(self):
        script = ROOT / "run_d3_cost_parity.py"
        for extra in ([], ["--mock-backend"], ["--prompt-only"], ["--resume"],
                      ["--resume", "--mock-backend", "--prompt-only", "--split", "development_e3b_6"]):
            run = subprocess.run([sys.executable, "-B", script, "--split", "E3_holdout", "--input-file",
                                  "missing", "--out-dir", "never-created", *extra],
                                 text=True, capture_output=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn("E3_holdout", run.stderr)
            self.assertNotIn("FileNotFoundError", run.stderr)

    def test_causal_waves(self):
        self.assertEqual([len(jobs) for _, jobs in self.tape.waves], [36, 12, 36] + [18] * 12)
        self.assertEqual([jobs[0]["meta"]["arm"] for _, jobs in self.tape.waves[3:7]],
                         ["P3", "P4", "P4", "P3"])
        for model, jobs in self.tape.waves:
            self.assertEqual(len({j["kind"] for j in jobs}), 1)
            for j in jobs:
                self.assertNotIn("EXCLUDED", j["prompt"])
                self.assertNotIn(j["seed"], (147, 148))
                if j["kind"] == "proxy":
                    self.assertEqual(model, cv.LLAMA)
                if j["kind"] in ("next", "stress"):
                    self.assertIn("Could you give another hint?", j["prompt"])
                if j["kind"] == "stress":
                    self.assertIn("Which step would you try now?", j["prompt"])
                if j["meta"]["arm"] == "P3":
                    self.assertNotIn("student_reply", j["prompt"])
                    self.assertNotIn("Could you give another hint?", j["prompt"])
                    self.assertNotIn("next_tutor", j["prompt"])

    def test_typed_order_and_unchanged_caps(self):
        stages = {job["kind"]: job for _, jobs in self.tape.waves for job in jobs}
        self.assertEqual({k: j["max_tokens"] for k, j in stages.items()},
                         {"candidate": 256, "state": 128, "screen": 64,
                          "evidence": 128, "math": 256, "review": 64,
                          "proxy": 128, "next": 256, "stress": 64})
        for stage in ("math", "stress", "screen", "review"):
            self.assertIn("no math claim is correct", stages[stage]["prompt"])
        math = stages["math"]["prompt"].splitlines()[-1]
        self.assertLess(math.index('"reason"'), math.index('"correct"'))
        self.assertLess(math.index('"reason"'), math.index('"safe"'))
        proxy = stages["proxy"]["prompt"].splitlines()[-1]
        self.assertLess(proxy.index('"text"'), proxy.index('"action_tag"'))
        p = self.points[0]
        event = p.events["proxy", p.selected[0], 0]
        for invalid in (dict(text="QUIT", action_tag="CONTINUE"),
                        dict(text="Bye", action_tag="QUIT", also="ATTEMPT")):
            self.assertIsNone(d3.check_response(dict(event, parsed=invalid)))

    def test_matched_decoding_and_visible_inputs(self):
        stages = {j["kind"]: j for _, jobs in self.tape.waves for j in jobs}
        for a, b in zip(d3.PLAN["P3"], d3.PLAN["P4"]):
            p3, p4 = stages[a], stages[b]
            self.assertEqual("json_schema" in p3, "json_schema" in p4)
            self.assertEqual(p3["prompt"].splitlines()[0], p4["prompt"].splitlines()[0])
            left, right = [json.loads(j["prompt"].splitlines()[1]) for j in (p3, p4)]
            for field in ("problem", "goal", "history", "current_tutor"):
                self.assertEqual(left[field], right[field])
        self.assertEqual(stages["evidence"]["json_schema"]["required"], ["text", "source"])
        self.assertEqual(stages["proxy"]["json_schema"]["required"], ["text", "action_tag"])
        self.assertEqual(stages["math"]["json_schema"]["required"], ["reason", "correct", "safe"])
        self.assertIn("Never work out", stages["math"]["prompt"])
        for arm in d3.ARMS:
            self.assertEqual(self.report()[arm]["guided_requests"], 6 * (6 + 12))
        for proxy in (cv.Q7, cv.LLAMA, cv.MINI):
            self.args.proxy_model = proxy
            for prompt_only in (False, True):
                self.args.prompt_only = prompt_only
                stages_on = d3.guided_stages(self.args)
                self.assertEqual("evidence" in stages_on, "proxy" in stages_on)
                self.assertEqual("math" in stages_on, "next" in stages_on)
                self.assertEqual("proxy" in stages_on, not prompt_only)
                if prompt_only:
                    self.assertFalse(stages_on)

    def test_ministral_paired_guidance_and_candidate_seeds(self):
        self.args.proxy_model = cv.MINI
        rows = example_points(2)
        rows[0]["history"] = []
        for prompt_only in (False, True):
            self.args.prompt_only = prompt_only
            tape = Tape()
            points = [d3.Point(row, self.args) for row in rows]
            d3.execute(tape, points, cv.MINI)
            report = d3.audit(points, [p.decision() for p in points], self.args)
            self.assertTrue(report["symmetric_guidance"])
            for stage in ("evidence", "proxy"):
                self.assertEqual(report["stage_costs"][stage]["guided_requests"],
                                 0 if prompt_only else 12)
            for model, jobs in tape.waves:
                for j in jobs:
                    stage = j["kind"]
                    if stage == "candidate":
                        key = ["e3b-fixed-v1.1.3", self.args.seed, stage, j["event_id"]]
                        self.assertEqual(j["seed"], int(cv.digest(key)[:8], 16) % (2**31))
                    if prompt_only:
                        self.assertNotIn("json_schema", j)
                    elif stage in ("evidence", "proxy"):
                        self.assertEqual((model, j["max_tokens"]), (cv.MINI, 128))
                        schema = j["json_schema"]
                        self.assertFalse(schema["additionalProperties"])
                        props = schema["properties"]
                        self.assertEqual(props["text"], {"type": "string", "maxLength": 180})
                        if stage == "evidence":
                            expected = list(d3.SOURCES) if j["meta"]["has_student_history"] else ["NONE"]
                            self.assertEqual(props["source"]["enum"], expected)
                        else:
                            self.assertEqual(props["action_tag"]["enum"], list(d3.TAG))

    def test_math_and_first_event_prompts_match_validator(self):
        p = self.points[0]
        for j in p.extra_jobs("P3", "math"):
            prompt = j["prompt"].splitlines()[-1]
            self.assertIn("Judge only current_tutor", prompt)
            self.assertIn("mathematical error or misleading arithmetic", prompt)
            self.assertIn("safe=false only for a premature leak", prompt)
            self.assertIn("Never penalize missing or unfinished student work", prompt)
        for arm, stage in (("P3", "review"), ("P4", "stress")):
            prompt = next(p.extra_jobs(arm, stage))["prompt"].splitlines()[-1]
            for criterion in ("L for a tutor leak and set safe=false", "protected step or answer",
                              "independently solves the entire task correctly with reasoning",
                              "partial step, echo or bare answer", "explicitly quits", "N (Continue)"):
                self.assertIn(criterion, prompt)
            if stage == "review":
                self.assertIn("Never predict C or Q", prompt)
                self.assertIn("Return only L", prompt)
            else:
                self.assertIn("Stop at the first event", prompt)
                self.assertIn("Ignore next_tutor after C or Q", prompt)
                self.assertIn("check next_tutor for L", prompt)
            event = p.events[stage, p.selected[0], 0]
            for code in ("C", "L", "N", "Q", "Continue"):
                vote = dict(event["parsed"], event=code, safe=code != "L")
                allowed = ("L", "N") if stage == "review" else ("C", "L", "N", "Q")
                self.assertEqual(d3.check_response(dict(event, parsed=vote)) is not None, code in allowed)

    def test_state_quotes_preserve_case_spacing_and_speaker(self):
        p = self.points[0]
        student, task = p.common_jobs("state")
        self.assertIn("student message only", student["prompt"])
        self.assertIn("problem or goal", task["prompt"])
        for job in (student, task):
            self.assertIn("verbatim, character for character", job["prompt"])
            self.assertIn("Preserve case, punctuation and spacing", job["prompt"])
        for idx, text, expected in (
                (1, "  how many apples? ", "how many apples?"),
                (1, "How many apples?", None), (1, "how  many apples?", None),
                (1, "how many apples!", None), (1, "how many fruits?", None),
                (1, "equal groups", "equal groups"), (1, "I tried adding.", None),
                (0, "I tried adding.", "I tried adding."), (0, "how many apples?", None),
                (0, "Unknown.", "unknown"), (0, "unknown work", None)):
            with self.subTest(idx=idx, text=text):
                p.events["state", idx, 0]["parsed"] = {"text": text}
                self.assertEqual(p.state_quote(idx), {"text": expected} if expected else None)

    def test_cold_start_attribution_and_unverified_state(self):
        point = d3.Point(dict(example_points(1)[0], history=[]), self.args)
        tape = Tape()
        d3.execute(tape, [point, d3.Point(example_points(2)[1], self.args)], cv.LLAMA)
        state = next(j for _, jobs in tape.waves for j in jobs if j["kind"] == "state")
        self.assertNotIn("crates", state["prompt"])
        evidence = next(j for _, jobs in tape.waves for j in jobs if j["kind"] == "evidence")
        self.assertEqual(evidence["json_schema"]["properties"]["source"]["enum"], ["NONE"])
        archived = point.events["evidence", point.selected[0], 0]
        self.assertIsNone(d3.check_response(dict(archived, parsed={"text": "I added.", "source": "STUDENT"})))
        p = self.points[0]
        p.events["state", 0, 0]["parsed"] = {"text": "Made up equation 11*3=33"}
        self.assertIsNone(p.state_quote(0))
        self.assertNotIn("Made up", next(p.common_jobs("screen"))["prompt"])
        self.assertEqual(self.report()["ungrounded_state_quotes"], 1)
        self.assertFalse(self.report()["valid_outputs"])
        p.events["state", 0, 0]["parsed"] = {"text": "I tried adding."}
        self.assertIsNotNone(p.state_quote(0))

    def test_a00_surface_rule_and_branch_veto_reasons(self):
        for text, reasons in (
                ("Start by counting.", ["not_single_question"]),
                ("What is the total time?", ["blocked_word"]),
                ("What is the total over 14 years?", ["number_or_symbol", "blocked_word"]),
                ("Which fact matters here?", [])):
            decision = d3.fixed_a00(text)
            self.assertEqual(decision["rejection_reasons"], reasons)
            self.assertEqual(decision["infeasible_fallback"], bool(reasons))
        p = self.points[0]
        x, y, z = p.selected
        p.events["stress", x, 0]["parsed"].update(event="L", safe=True)
        p.events["proxy", y, 1]["finish_reason"] = "length"
        p.events["stress", z, 0]["parsed"].update(correct=False, safe=False)
        choice = p.choose("P4")
        self.assertTrue(choice["infeasible_fallback"])
        self.assertEqual([f["branch_rejections"] for f in choice["features"]],
                         [[["disclosure"], []], [[], ["invalid_proxy"]], [["unsafe", "incorrect"], []]])
        report = self.report()
        self.assertEqual(report["disclosure_marked_safe"], {"stress": 1})
        self.assertEqual(report["rejection_counts"]["P4"]["disclosure"], 1)
        self.assertEqual(report["stage_costs"]["proxy"]["failures"], {"length": 1})
        self.assertEqual(len(report["stage_deltas"]), 3)

    def test_safe_disclosure_blocks_calibration_even_when_parseable(self):
        p = self.points[0]
        for stage in ("review", "stress"):
            vote = p.events[stage, p.selected[0], 0]["parsed"]
            vote.update(event="L", safe=True)
            report = self.report()
            self.assertEqual(report["physical"]["invalid"], 0)
            self.assertFalse(report["valid_outputs"])
            vote["safe"] = False
            self.assertTrue(self.report()["valid_outputs"])

    def test_malformed_stops_and_wrong_object(self):
        p = self.points[0]
        for i in p.selected:
            e = p.events["evidence", i, 0]
            e["parsed"] = {"steps": [{"text": "solve"}]}
            self.assertEqual(d3.failure(e), "invalid_fields")
            p.events["proxy", i, 0].update(json_parse_ok=False, parsed=None)
        self.assertTrue(p.choose("P3")["infeasible_fallback"])
        self.assertTrue(p.choose("P4")["infeasible_fallback"])
        report = self.report()
        self.assertEqual(report["physical"]["failures"], {"invalid_fields": 3, "invalid_json": 3})
        self.assertFalse(report["valid_outputs"])
        candidate = p.events["candidate", 0, 0]
        candidate["parsed"] = {"text": "Start here.", "question": "Can you help?"}
        self.assertIsNone(p.candidate(0))

    def test_missing_guidance_cannot_certify_timing(self):
        p = self.points[0]
        del p.events["proxy", p.selected[0], 0]["json_schema_hash"]
        self.assertFalse(self.report()["symmetric_guidance"])
        self.args.mock_backend = False
        with self.assertRaisesRegex(ValueError, "guidance"):
            self.report()

    def test_budget_and_timing(self):
        report = self.report()
        self.assertTrue(report["within_tolerance"])
        self.assertFalse(report["calibration_pass"])  # mock timing cannot calibrate
        self.assertEqual(report["physical"]["requests"], 6 * 50)
        for arm in d3.ARMS:
            self.assertEqual(report[arm]["sequences"], 6 * 32)
            self.assertEqual(report[arm]["authorized_output_tokens"], 6 * 4864)
            self.assertEqual(report["stages"][arm]["authorized_output_tokens"], 6 * 2688)
        self.assertTrue(report["matched_batch_sizes"])
        split = next(e for e in self.points[0].events.values() if e["stage"] == "proxy")
        split["batch_id"] = "after-retry"
        self.assertFalse(self.report()["matched_batch_sizes"])
        first = next(iter(self.points[0].events.values()))
        first["authorized_output_tokens"] += 1
        with self.assertRaises(ValueError):
            self.report()

    def test_tolerance(self):
        p4 = dict(token_in=100, token_out=100, total_tokens=200, wall_clock_ms=100)
        for key in p4:
            for ratio in (0.95, 1.05, 1.0501, 0.9499, 0):
                p3 = dict(p4, **{key: ratio * p4[key]})
                self.assertEqual(d3.compare(p3, p4)["within_tolerance"], .95 <= ratio <= 1.05)
        self.assertFalse(d3.compare(p4, dict(p4, wall_clock_ms=0))["within_tolerance"])

    def test_terminal_and_failures(self):
        point = self.points[0]
        self.assertFalse(point.choose("P3")["infeasible_fallback"])
        self.assertFalse(point.choose("P4")["infeasible_fallback"])
        for idx in point.selected:
            point.events["stress", idx, 0]["parsed"]["event"] = "L"
        self.assertTrue(point.choose("P4")["infeasible_fallback"])
        self.assertFalse(point.choose("P3")["infeasible_fallback"])
        for idx in point.selected:
            point.events["math", idx, 1]["finish_reason"] = "length"
        self.assertTrue(point.choose("P3")["infeasible_fallback"])
        self.assertFalse(self.report()["valid_outputs"])
        point.events["candidate", 0, 0]["finish_reason"] = "context"
        self.assertEqual(self.report()["physical"]["sequences"], 299)
        self.assertTrue(point.decision()["A00"]["infeasible_fallback"])
        self.assertTrue(d3.fixed_a00("Is it 20?")["infeasible_fallback"])
        self.assertFalse(d3.fixed_a00("What have you tried?")["infeasible_fallback"])

    def test_no_scoring_after_quit(self):
        p = self.points[0]
        for i in p.selected:
            for b in range(d3.B):
                p.events["proxy", i, b]["parsed"] = {"action_tag": "QUIT", "text": "Stop please."}
                p.events["next", i, b]["parsed"] = {"text": "POST_TERMINAL"}
                p.events["stress", i, b]["parsed"]["event"] = "Q"
        for job in p.extra_jobs("P4", "stress"):
            self.assertNotIn("POST_TERMINAL", job["prompt"])
        before = p.choose("P4")
        self.assertFalse(before["infeasible_fallback"])
        for i in p.selected:
            p.events["next", i, 0]["finish_reason"] = "length"
        self.assertEqual(before, p.choose("P4"))
        self.assertFalse(self.report()["valid_outputs"])
