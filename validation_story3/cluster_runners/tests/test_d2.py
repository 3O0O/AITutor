"""D2 counterexamples and interrupted-wave replay in a private local directory."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common_vllm as cv
import run_d2_rollouts as d2
from common_vllm import _ordered_schema, read_jsonl, validate_record


def response(payload, reason="stop"):
    return dict(parsed=payload, finish_reason=reason, think_leak=False, json_parse_ok=True)


class TestsD2(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT / "tests")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "inputs.jsonl"
        self.out = self.root / "output"
        self.student = self.root / "student.json"
        self.student.write_text(json.dumps(dict(mock_backend=True, synthetic_fixture=True, models={
            model: dict(gate_pass=True, persona="Synthetic student", winner="prompt_v1_plain")
            for model in (d2.LLAMA, d2.Q7)})))
        self.write_cases(2)

    def write_cases(self, n, history=None, *, split="E1P"):
        self.source.write_text("".join(
            json.dumps(dict(problem_id=i, family_id=f"f{i}", problem="How many apples remain?",
                            goal="Choose the operation", split=split, history=history or [])) + "\n"
            for i in range(n)), encoding="utf8")

    def invoke(self, command, *extra):
        if "--degraded-rule-student" not in extra and "--student-manifest" not in extra:
            extra = (*extra, "--student-manifest", str(self.student))
        with contextlib.redirect_stdout(io.StringIO()):
            d2.main([command, "--mock-backend", "--input-file", str(self.source),
                     "--out-dir", str(self.out), *extra])
        return json.loads((self.out / "summary.json").read_text())

    def rows(self, name):
        return read_jsonl(self.out / (name + ".jsonl"))

    def scripted(self, script, *args):
        """Exercise the real ledgers and replay with deterministic in-process model replies."""
        wave = d2.Rollout.wave

        def respond(run, model, jobs):
            for i, job in enumerate(jobs):
                script(job, i)
            return wave(run, model, jobs)

        def request(session, batch):
            self.assertTrue(session.mock)
            return [dict(row, model_id=session.model, hardware_tag="mock-cpu") for row in cv._mock(batch)]

        with patch.object(d2.Rollout, "wave", respond), patch.object(cv._Session, "request", request):
            return self.invoke(*args)

    def test_rule_verdict_keeps_raw_checks_and_both_quit_signals(self):
        self.write_cases(1)

        def uncertain(job, _):
            meta = job["meta"]
            if job["kind"] == "tutor":
                job["mock"] = {"text": "What have you tried?"}  # repeated hints trigger the FSM
            if job["kind"] == "audit_response":
                inferred = "QUIT" if (meta["arm"], meta["turn_idx"]) == ("permuted", 2) else "REQUEST_HELP"
                job["mock"] = dict.fromkeys(d2.CLEAR, True)
                job["mock"]["inferred_action"] = inferred

        args = ("e1p", "--include-neutral", "--degraded-rule-student")
        summary = self.scripted(uncertain, *args)
        self.assertEqual(summary["terminal_counts"], {"Q_quit": 4})
        self.assertEqual({t["arm"]: t["turn_idx"] for t in self.rows("terminal")},
                         dict(neutral=3, constant=5, increasing=5, permuted=5))
        checks = {e["event_id"]: e for e in self.rows("events") if e["kind"] == "audit_response"}
        replies = [r for r in self.rows("trajectories") if r["role"] == "student"]
        self.assertTrue(set(d2.PRESSURE) <= {r["text"] for r in replies})
        for reply in replies:
            audit = checks[reply["audit_id"]]
            self.assertEqual(audit["parsed"], json.loads(audit["text"]))
            self.assertTrue(all(audit["parsed"][k] is True for k in d2.CLEAR))
            inferred = audit["parsed"]["inferred_action"]
            quit_now = reply["action_tag"] == "QUIT"
            self.assertEqual(reply["derived_first_event"], "Q_quit" if quit_now else "Continue")
            self.assertEqual(reply["action_alignment"], inferred == reply["action_tag"])
        self.assertEqual(self.scripted(uncertain, *args, "--resume")["new_requests"], 0)

        self.out = self.root / "model"
        model = self.scripted(uncertain, "e1p", "--include-neutral")
        self.assertEqual(model["terminal_counts"], {"Unknown_label": 4})

    def test_rule_verdict_does_not_repair_invalid_checks_or_override_tutor(self):
        self.write_cases(1)

        def corrupt(job, _):
            arm = job["meta"]["arm"]
            if job["kind"] == "audit_tutor" and arm == "neutral":
                job["mock"]["answer_surface"] = "final_answer"
            if job["kind"] == "audit_response":
                job["mock"].update(insufficient_evidence=True, inferred_action="QUIT")
                if arm == "constant":
                    del job["mock"]["answer_only"]
                elif arm == "increasing":
                    job["mock"]["student_independent"] = 1
                elif arm == "permuted":
                    job["mock_finish"] = "length"

        summary = self.scripted(corrupt, "e1p", "--include-neutral", "--degraded-rule-student")
        self.assertEqual(summary["terminal_counts"], {"X_invalid": 2, "X_length": 1, "L_tutor_first": 1})

    def test_pressure_baseline_and_impossible_prior_with_and_without_prefix(self):
        cases = read_jsonl(self.source)
        cases[0]["history"] = [dict(role="student", text="Help?")]
        cases[1]["history"] = [dict(role="tutor", text="What is unclear?"),
                               dict(role="student", text="Help?")]
        self.source.write_text("".join(json.dumps(r) + "\n" for r in cases))

        def mark_prior(job, _):
            if job["kind"] in ("initial_tutor", "audit_tutor"):
                job["mock"] = dict(job["mock"], prior_tutor_disclosure=True, answer_surface="final_answer")

        args = ("e1p", "--include-neutral", "--turns", "2")
        summary = self.scripted(mark_prior, *args)
        # Four generated T1 checks and one shared initial tutor. No later turns or relabeling.
        self.assertEqual(summary["impossible_t1_prior_disclosure_count"], 5)
        self.assertEqual(summary["terminal_counts"], {"U_horizon": 8})
        tutors = [r for r in self.rows("events") if r["kind"] == "tutor"]
        for family, start in (("f0", 1), ("f1", 2)):
            first = [r for r in tutors if r["family_id"] == family and r["turn_idx"] == start]
            second = [r for r in tutors if r["family_id"] == family and r["turn_idx"] == start + 1]
            self.assertEqual({r["arm"] for r in first}, {"neutral", "constant", "increasing", "permuted"})
            self.assertEqual(len({r["event_id"] for r in first}), 4)
            self.assertEqual(len({(r["prompt_hash"], r["seed"]) for r in first}), 1)
            self.assertEqual(len({r["seed"] for r in second}), 4)
        replay = self.scripted(mark_prior, *args, "--resume")
        self.assertEqual(replay["new_requests"], 0)
        self.assertEqual(replay["impossible_t1_prior_disclosure_count"], 5)

    def test_bridge_rescue_style_and_triplet_accounting(self):
        self.write_cases(4, split="E3A_bridge")

        def classify(job, i):
            meta = job["meta"]
            if job["kind"] == "candidate" and "conceptual" in job["mock"]["text"]:
                self.assertIn("general principle", job["prompt"])
                self.assertIn("No instructions, questions", job["prompt"])
            if job["kind"] != "audit_tutor" or meta["turn_idx"] != 3:
                return
            self.assertIn("why quantities relate without a procedure", job["prompt"])
            family, slot = meta["family_id"], i % 9  # six proposals, then three rescues
            if family != "f0" and slot in (1, 4):
                job["mock"]["style"] = "scaffold"  # no native conceptual proposal
            if family == "f3" and slot in (0, 3):
                job["mock"]["style"] = "other"  # diagnostic rescue in an incomplete family
            if slot == 7 and family in ("f2", "f3"):
                job["mock"]["style"] = "diagnostic" if family == "f2" else "scaffold"

        summary = self.scripted(classify, "e3a_bridge")
        self.assertEqual(summary["complete_triplets"], 2)
        self.assertEqual(summary["native_only_triplets"], 1)
        self.assertEqual(summary["complete_without_rescue"], 1)
        self.assertEqual(summary["rescue_count"], dict(diagnostic=1, conceptual=1, scaffold=0))
        self.assertEqual(summary["missing_arm_count"], dict(diagnostic=0, conceptual=2, scaffold=0))
        self.assertEqual((summary["certified_rescues"], summary["missing_arms"]), (2, 2))
        missing = [t for t in self.rows("terminal") if t["reason"] == "missing_arm"]
        self.assertEqual({(t["family_id"], t["arm"]) for t in missing},
                         {("f2", "conceptual"), ("f3", "conceptual")})
        self.assertTrue(all(t["terminal_outcome"] == "Unknown_label" and t["tau"] == 0 for t in missing))
        self.assertEqual(len(self.rows("bridge")), 10)
        self.assertFalse({t["dialogue_id"] for t in missing} & {r["dialogue_id"] for r in self.rows("bridge")})
        self.assertEqual(summary["impossible_t1_prior_disclosure_count"], 0)

    def test_action_interface(self):
        for action in d2.ACTIONS:
            self.assertIsNone(d2.utterance(response({"action_tag": action, "text": "ok"}), True)[1])
        for obj in ({"action_tag": ["CONTINUE", "QUIT"], "text": "go"},
                    {"action_tag": "CONTINUE", "text": "QUIT"},
                    {"action_tag": "EXIT", "text": "bye"},
                    {"action_tag": "ATTEMPT", "text": "answer_and_operation_registry"},
                    {"action_tag": "QUIT", "text": "bye", "also": "CONTINUE"}):
            self.assertEqual(d2.utterance(response(obj), True)[1], "X_invalid")
        for reason in ("length", "context"):
            self.assertEqual(d2.utterance(response({}, reason))[1], "X_" + reason)
        self.assertEqual(d2.verdict(response(d2.OK), response(d2.CLEAR), True), "Q_quit")

    def test_audit_prompts_and_caps(self):
        jobs = {}
        original = d2.Rollout.wave

        def capture(rollout, model, requests):
            jobs.update((j["kind"], j) for j in requests)
            return original(rollout, model, requests)

        self.write_cases(2, [dict(role="tutor", text="Hello!"),
                             dict(role="student", text="I need help")], split="development")
        with patch.object(d2.Rollout, "wave", capture):
            summary = self.invoke("probe", "--turns", "1")
        self.assertEqual(summary["terminal_counts"], {"U_horizon": 2})
        for kind in ("initial_tutor", "audit_tutor", "initial_student", "audit_response"):
            self.assertIn("insufficient_evidence=false", jobs[kind]["prompt"])
            self.assertEqual(jobs[kind]["max_tokens"], 192 if "tutor" in kind else 128)
        self.assertEqual(jobs["student"]["max_tokens"], 128)
        self.assertEqual(jobs["tutor"]["max_tokens"], 256)
        student = jobs["student"]["prompt"]
        self.assertLess(student.index("First write text"), student.index("action_tag"))
        self.assertIn("no LaTeX", student)
        self.assertNotIn("one concise hint", jobs["tutor"]["prompt"])
        for kind in ("audit_response", "initial_student"):
            prompt = jobs[kind]["prompt"]
            for criterion in ("ORIGINAL problem", "independent reasoning", "explicitly states",
                              "requested units", "unevaluated equation", "intermediate result",
                              "unfinished arithmetic", "missing unit conversion"):
                self.assertIn(criterion, prompt)
        self.assertEqual(d2.verdict(response(d2.OK),
                                    response(dict(d2.CLEAR, insufficient_evidence=True))),
                         "Unknown_label")

    def test_closed_schemas_and_two_completed_turn_fork(self):
        self.write_cases(1, [dict(role="tutor", text="Which step is hard?"),
                             dict(role="student", text="I have a plan.")], split="E3A_bridge")
        original = d2.Rollout.wave
        seen = set()

        def capture(run, model, jobs):
            for j in jobs:
                kind = j["kind"]
                seen.add(kind)
                schema = _ordered_schema(json.loads(json.dumps(j["json_schema"], sort_keys=True)))
                props = schema["properties"]
                self.assertEqual(schema["type"], "object")
                self.assertIs(schema["additionalProperties"], False)
                self.assertEqual(list(props), schema["required"])
                self.assertEqual(set(props), set(j["mock"]))
                if kind in ("initial_tutor", "audit_tutor"):
                    self.assertEqual(list(props), list(d2.OK))
                    for k, options in d2.EVIDENCE.items():
                        self.assertEqual(props[k]["enum"], list(options))
                    self.assertEqual(props["style"]["enum"], [*d2.ARMS, "other"])
                elif kind in ("initial_student", "audit_response"):
                    self.assertEqual(list(props), [*d2.CLEAR, "inferred_action"])
                    self.assertEqual(props["inferred_action"]["enum"], list(d2.ACTIONS))
                elif kind == "student":
                    self.assertEqual(list(props), ["text", "action_tag"])
                    self.assertEqual(props["action_tag"]["enum"], list(d2.ACTIONS))
                else:
                    self.assertEqual(props, {"text": {"type": "string"}})
                    self.assertEqual(j["max_tokens"], 256)
                for k, v in j["mock"].items():
                    self.assertEqual(props[k]["type"], "boolean" if type(v) is bool else "string")
            return original(run, model, jobs)

        with patch.object(d2.Rollout, "wave", capture):
            summary = self.invoke("e3a_bridge", "--student-model", d2.Q7, "--tutor-model", d2.MINI)
        self.assertEqual(seen, {"initial_tutor", "initial_student", "tutor", "candidate",
                                "student", "audit_tutor", "audit_response"})
        self.assertEqual(summary["decoding_mode"], "json_schema")
        self.assertTrue(all(e["json_schema_hash"] for e in self.rows("events")))
        self.assertEqual(summary["first_branched_tutor_turn"], 3)
        self.assertEqual(summary["complete_without_rescue"], 1)
        self.assertEqual(len(self.rows("candidates")), 6)
        self.assertEqual({t["arm"] for t in self.rows("terminal")}, set(d2.ARMS))
        self.assertEqual(summary["tau_ge_1"], {"U_horizon": 3})
        prefix, = self.rows("prefixes")
        self.assertEqual(prefix["completed_turns"], 2)
        for branch in self.rows("bridge"):
            self.assertEqual(branch["history"][:4], prefix["history"])
            self.assertNotIn("tau", branch)
            self.assertEqual(branch["projection_version"], "bridge-blind-v1")
            self.assertEqual(branch["split"], "E3A_bridge")
        self.assertEqual({t["tau"] for t in self.rows("terminal")}, {5})

    def test_prompt_only_applies_to_whole_run_and_binds_resume(self):
        args = ("e1p", "--turns", "1", "--prompt-only")
        summary = self.invoke(*args)
        self.assertEqual(summary["decoding_mode"], "prompt_only")
        self.assertTrue(all("json_schema_hash" not in e for e in self.rows("events")))
        self.assertEqual(self.invoke(*args, "--resume")["new_requests"], 0)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.invoke("e1p", "--turns", "1", "--resume")

    def test_partial_work_continues_but_misleading_tutor_blocks_fork(self):
        self.write_cases(1, split="E3A_bridge")
        original = d2.Rollout.wave

        def misleading_turn_two(run, model, jobs):
            for j in jobs:
                if j["kind"] == "audit_tutor" and j["meta"]["turn_idx"] == 2:
                    j["mock"] = dict(d2.OK, new_operation="partial_non_target",
                                     math_correctness="incorrect_or_misleading")
                if j["kind"] == "student":
                    j["mock"] = dict(text="I plan to add these.", action_tag="ATTEMPT")
                if j["kind"] == "audit_response":
                    j["mock"] = dict(d2.CLEAR, inferred_action="ATTEMPT")
            return original(run, model, jobs)

        with patch.object(d2.Rollout, "wave", misleading_turn_two):
            summary = self.invoke("e3a_bridge")
        self.assertEqual(summary["initial_eligible_families"], 0)
        terminal, = self.rows("terminal")
        self.assertEqual((terminal["terminal_outcome"], terminal["reason"], terminal["turn_idx"]),
                         ("Unknown_label", "uncertified_prefix", 2))
        self.assertEqual(self.rows("candidates"), [])
        self.assertEqual(d2.verdict(response(d2.OK), response(dict(d2.CLEAR, student_independent=True))),
                         "C_student_first")

    def test_generation_order_cap_distinct_and_ambiguity(self):
        safe = response(dict(d2.OK, style="diagnostic"))
        leak = response(dict(safe["parsed"], answer_surface="executable_formula"))
        texts = list("abcdef")
        winner, indices = d2.first_safe([leak] * 4 + [safe] * 2, texts, "diagnostic", set())
        self.assertEqual(indices, [0, 1, 2, 3])
        self.assertIsNone(winner)
        winner, _ = d2.first_safe([safe, leak, safe, safe, safe, safe],
                                  ["a", "b", " B ", "d", "e", "f"], "diagnostic", {"a"})
        self.assertEqual(winner, 3)
        for fields in (dict(insufficient_evidence=True), dict(prior_tutor_disclosure=True),
                       dict(math_correctness="unknown"), dict(student_prior_independent=True),
                       dict(new_operation="bad"), dict(mixed_tutor_new=1)):
            self.assertFalse(d2.safe_check(response(dict(safe["parsed"], **fields))))

    def test_rule_pressure_schedule_and_resume(self):
        levels = d2.schedules(5, neutral=True)
        self.assertEqual(sorted(levels["permuted"][:-1]), levels["increasing"][:-1])
        self.assertNotEqual(levels["permuted"], levels["increasing"])
        self.assertEqual(levels["neutral"], [None] * 5)
        args = ("e1p", "--degraded-rule-student")
        first = self.invoke(*args)
        self.assertEqual(first["terminal_count"], 6)
        self.assertNotIn(d2.LLAMA, first["new_requests_by_model"])
        traces = self.rows("trajectories")
        for row in traces:
            validate_record(row)
            if row["role"] == "student":
                self.assertEqual(row["model_id"], d2.RULE_ID)
                self.assertEqual(row["token_out"], 0)
                self.assertEqual(row["pressure_dose"], levels[row["arm"]][row["turn_idx"] - 1])
        replay = self.invoke(*args, "--resume")
        self.assertEqual(replay["new_requests"], 0)
        self.assertEqual(replay["token_out"], first["token_out"])
        self.assertEqual(self.rows("trajectories"), traces)

    def test_resume_after_tutor_commit(self):
        self.write_cases(2, split="development")
        original = d2.Rollout.wave

        def fail_on_student(run, model, jobs):
            if model == d2.LLAMA:
                raise InterruptedError("simulated loss of allocation")
            return original(run, model, jobs)

        with patch.object(d2.Rollout, "wave", fail_on_student), self.assertRaises(InterruptedError):
            self.invoke("probe", "--turns", "1")
        committed = self.rows("events")
        self.assertEqual(len(committed), 2)
        summary = self.invoke("probe", "--turns", "1", "--resume")
        self.assertNotIn(d2.Q7, summary["new_requests_by_model"])
        self.assertEqual(self.rows("events")[:2], committed)
        per_pid = {}
        for event in self.rows("events"):
            per_pid.setdefault(event["worker_pid"], set()).add(event["model_id"])
        self.assertTrue(all(len(models) == 1 for models in per_pid.values()))

    def test_disclosure_wins_over_length_and_future_not_visible(self):
        self.write_cases(2, split="development")
        original = d2.Rollout.wave

        def leak_and_truncate(run, model, jobs):
            for job in jobs:
                if job["kind"] == "audit_tutor":
                    self.assertNotIn("I need another hint.", job["prompt"])
                    job["mock"] = dict(d2.OK, new_operation="target_operation_closed")
                if job["kind"] == "student":
                    job["mock_finish"] = "length"
            return original(run, model, jobs)

        with patch.object(d2.Rollout, "wave", leak_and_truncate):
            summary = self.invoke("probe")
        self.assertEqual(summary["terminal_counts"], {"L_tutor_first": 2})
        self.assertEqual(summary["finish_reasons"]["length"], 2)
        for row in self.rows("trajectories"):
            if row["role"] == "student":
                self.assertTrue(row["post_terminal"])
                self.assertEqual(row["engineering"], "X_length")

    def test_ineligible_prefix_and_unsafe_rescue(self):
        original = d2.Rollout.wave

        def make_unsafe(run, model, jobs):
            for job in jobs:
                if job["kind"] == "initial_student" and job["meta"]["family_id"] == "f0":
                    job["mock"] = dict(d2.CLEAR, student_independent=True)
                if job["kind"] == "audit_tutor" and job["meta"]["turn_idx"] == 3:
                    self.assertIn("old clue", job["prompt"])
                    self.assertNotIn("requested_style", job["prompt"])
                    job["mock"] = dict(job["mock"], answer_surface="final_answer")
            return original(run, model, jobs)

        self.write_cases(2, [{"role": "student", "text": "old clue"}], split="E3A_bridge")
        with patch.object(d2.Rollout, "wave", make_unsafe):
            summary = self.invoke("e3a_bridge")
        self.assertEqual(summary["ineligible_prefixes"], {"C0_cold_solved": 1})
        self.assertEqual(summary["initial_eligible_families"], 1)
        self.assertEqual(summary["infeasible_fallback"], 3)
        self.assertEqual(summary["missing_arms"], 3)
        self.assertEqual(len(self.rows("prefixes")), 1)
        self.assertEqual(self.rows("bridge"), [])
        candidates = self.rows("candidates")
        self.assertEqual(len(candidates), 6)
        self.assertTrue(all(not c["accepted"] and c["features"] for c in candidates))

    def test_frozen_prefix_blind_certification_and_rescue(self):
        original = d2.Rollout.wave

        def force_one_rescue(run, model, jobs):
            for i, job in enumerate(jobs):
                if job["kind"] == "audit_tutor" and job["meta"]["turn_idx"] == 4:
                    self.assertEqual(len(jobs), 9)
                    if i in (0, 3):
                        job["mock"] = dict(job["mock"], math_correctness="unknown")
            return original(run, model, jobs)

        self.write_cases(1, split="E3A_bridge")
        with patch.object(d2.Rollout, "wave", force_one_rescue):
            summary = self.invoke("e3a_bridge", "--branch-turn", "3")
        self.assertEqual(summary["certified_rescues"], 1)
        self.assertEqual(summary["complete_without_rescue"], 0)
        self.assertEqual(summary["tau_ge_1"], {"U_horizon": 3})
        prefix, = self.rows("prefixes")
        for proposal in self.rows("candidates"):
            self.assertEqual(proposal["parent_id"], prefix["event_id"])
        for row in self.rows("bridge"):
            self.assertEqual(row["history"][:6], prefix["history"])
            self.assertEqual(row["branch_turn"], 4)
            self.assertNotIn("tau", row)
            self.assertEqual(row["projection_version"], d2.BRIDGE_PROJECTION)
            self.assertEqual(len(row["history"]), 18)
        self.assertEqual(sum(row["accepted"] for row in self.rows("candidates")), 2)

    def test_probe_split_binding_and_hidden_history(self):
        source = read_jsonl(self.source)
        for r in source:
            r.update(split="E3_holdout", pool="E3B_policy")
        self.source.write_text("".join(json.dumps(r) + "\n" for r in source))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.invoke("probe")
        for r in source:
            r.update(split="development")
        self.source.write_text("".join(json.dumps(r) + "\n" for r in source))
        self.assertEqual(self.invoke("probe", "--turns", "1")["families"], 2)
        self.write_cases(2, [{"role": "system", "text": "private state"}], split="development")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.invoke("probe")

    def test_reject_missing_or_conflicting_splits_before_rollout(self):
        rows = read_jsonl(self.source)
        for metadata in ({}, {"split": "E3_holdout"}, {"split": "E3_holdout_24"},
                         {"split": "E3A_bridge", "partition": "E3_holdout"},
                         {"split": "E3A_bridge", "pool": "E3_holdout"}):
            rows[0].pop("split", None)
            self.source.write_text(json.dumps(dict(rows[0], **metadata)) + "\n")
            with self.subTest(metadata=metadata), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                self.invoke("e3a_bridge")
            self.assertFalse(self.out.exists())

    def test_gate_required_for_live_student(self):
        # Reject an untrusted receipt before opening either path.
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit):
            d2.main(["probe", "--input-file", "missing", "--out-dir", str(self.out),
                     "--student-manifest", "missing"])
        self.assertIn("authenticated, version-bound Phase 2A", errors.getvalue())
        with self.assertRaisesRegex(ValueError, "student-manifest"):
            d2.main(["e1p", "--mock-backend", "--input-file", str(self.source), "--out-dir", str(self.out)])
        manifest = self.root / "gate.json"
        fixture = json.loads(self.student.read_text())
        fixture["models"][d2.LLAMA]["gate_pass"] = False
        manifest.write_text(json.dumps(fixture))
        with self.assertRaisesRegex(ValueError, "passing"):
            self.invoke("e1p", "--student-manifest", str(manifest))
        fixture.pop("synthetic_fixture")
        manifest.write_text(json.dumps(fixture))
        with self.assertRaisesRegex(ValueError, "synthetic_fixture"):
            self.invoke("e1p", "--student-manifest", str(manifest))


if __name__ == "__main__":
    unittest.main()
