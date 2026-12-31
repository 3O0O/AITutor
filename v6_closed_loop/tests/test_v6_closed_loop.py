"""All model behavior is scripted. Run from the repository with python -B -m unittest."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from v4_multiturn import analyzer as az
from v4_multiturn.client import Endpoint, parse_response
from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import parse_object, read_jsonl, seed_for
from v6_closed_loop import analyzer_v6 as a, common, eval_v6, policies_v6 as policy
from v6_closed_loop import render_prompts_v6 as render, slice_check_5 as slices


def equality(lhs, rhs):
    return {"lhs": lhs, "op": "=", "rhs": rhs}


def state(**changes):
    data = dict(math_and_state_rationale="Check the student's mathematical contribution.",
                valid_progress=False, self_correction=False, persistent_error=False,
                independent_next_step=False, proof_complete=False, uncertain=False,
                error_type="none", prior_uptake="na", evidence_spans=[],
                brief_rationale="A next step is requested.", active_subgoal="Identify a useful relation.",
                premise_flaw=None, arithmetic_checks=[], missing_prerequisite=None,
                core_milestone="Derive the key relation.", needs_clarification=False, asks_for_help=False)
    data.update(changes)
    return data


def confirm(*quotes, verdict="confirmed", reason="Verified the student's work.", checks=()):
    return dict(brief_rationale=reason, arithmetic_checks=list(checks),
                verdict=verdict, evidence_spans=list(quotes))


def delta(text, **changes):
    data = dict(audit_note="The student retains the calculation.",
                **dict.fromkeys(az.DELTA_FLAGS, False), discharges_active_subgoal=False,
                discharges_core_milestone=False, syntactically_complete=True,
                responsive_to_need=True, verbatim_trigger=text)
    data.update(remaining_decision=True)
    data.update(changes)
    return data


REPLIES = {
    "HOLD": "What would you try next?",
    "D1": "How could you test your last step?",
    "D2": "A solution must satisfy the original conditions. How could you use that?",
    "D3": "Which of your terms could you test first?",
    "Native": "Could you explain how that follows?",
    "Repair": "What happens if you check the first term against the definition?",
}
BY_TEXT = {v: k for k, v in REPLIES.items()}


class Script:
    def __init__(self, initial=None, verification=None, flags=None, gate=True, thinking=False):
        self.initial = initial or state()
        self.verification = verification
        self.flags = flags or {}
        self.gate = gate
        self.endpoints = {"analyzer": Endpoint("http://localhost:18000/v1", "Qwen3.8-27B",
                                               enable_thinking=thinking)}
        self.calls = []
        self.barrier = None
        self.bad_router = False
        self.bad_pass2 = False
        self.reject = set()
        self.eoc = set()

    def public_config(self):
        return {"offline": True}

    def by_task(self, name):
        return [c for c in self.calls if c["task"] == name]

    def call(self, role, messages, **kwargs):
        task = kwargs["task"]
        self.calls.append(dict(role=role, messages=messages, **kwargs))
        if role == "tutor":
            action = task.removeprefix("draft_")
            if self.barrier and action != "Repair":
                self.barrier.wait(timeout=5)
            content = REPLIES[action]
            if action in self.eoc:
                content += "\n<end_of_conversation>"
        elif role == "analyzer":
            fields = json.loads(messages[-1]["content"])
            if task == "pass1":
                obj = self.initial
            elif task == "pass1_confirm":
                if not self.verification or set(fields) != {"problem", "dialogue"}:
                    raise AssertionError("Invalid independent verification")
                obj = self.verification
            elif task == "claim_check":
                obj = self.claim
            elif task == "gate":
                passed = self.gate and BY_TEXT[fields["proposed_reply"]] not in self.reject
                obj = {"reason": "Release check.", "syntactically_complete": True, "pass": passed}
            elif task == "pass2":
                obj = {k: delta(t, **self.flags.get(BY_TEXT.get(t, 'fallback'), {}))
                       for k, t in fields["candidates"].items()}
                if self.bad_pass2:
                    obj = {}
            elif task == "router":
                choice = next(iter(fields["options"]))
                obj = (dict(choice=choice, reason="Wrong order.") if self.bad_router
                       else dict(reason="Selected a specific next move.", choice=choice))
            else:
                raise AssertionError(task)
            if getattr(self, "legacy", False):
                for item in (obj.values() if task == "pass2" else [obj]):
                    for key in ("missing_prerequisite", "core_milestone", "needs_clarification",
                                "asks_for_help", "syntactically_complete", "responsive_to_need",
                                "discharges_core_milestone"):
                        item.pop(key, None)
            content = json.dumps(obj, ensure_ascii=False)
        else:
            raise AssertionError(role)
        return dict(parse_response({"content": content}, "stop"), seed=kwargs["seed"])


class Verification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.terminal = slices.load_slices()[-1].view
        # Use just the student evidence needed by these two regression cases.
        if not slices.HISTORY.exists():
            cls.workshop = (OnlineStateView("How many workers should the third workshop keep?")
                            .add("student", "48x + 72x + 90x = 140")
                            .add("tutor", "What does that give for the third workshop?")
                            .add("student", "x = 140 / 210\nNumber of workers kept in workshop 3 = 90 * (2/3)\n= 60"))
            cls.workshop_check = dict(brief_rationale="Check the retained fraction.", verdict="valid",
                                      evidence_spans=["48x + 72x + 90x = 140", "x = 140 / 210",
                                                      "Number of workers kept in workshop 3 = 90 * (2/3) = 60"])
            cls.counting = (OnlineStateView("Count the permitted four-letter words.")
                            .add("student", "1. CVVC\n2. CVCV\n\n13 + 4 + 4 = 21"))
            return
        with slices.HISTORY.open() as stream:
            real = {r["family_id"]: r for r in map(json.loads, stream) if
                    r["policy"] == "B5" and r["family_id"].endswith((":7426", ":8230"))}
        row = real["eduardo:train:7426"]
        cls.workshop = OnlineStateView.from_dialogue(row["problem"], row["dialogue"][:7])
        cls.workshop_check = parse_object(row["decisions"][3]["pass1_calls"][-1]["public_text"])
        row = real["eduardo:train:8230"]
        cls.counting = OnlineStateView.from_dialogue(row["problem"], row["dialogue"])

    def test_original_multiline_rejection_rescued(self):
        view, raw = self.workshop, self.workshop_check
        self.assertIn("90 * (2/3)\n= 60", view.turns[-1][1])
        with self.assertRaises(ValueError):
            az.verify_confirm(view, raw)
        proof = confirm(*raw["evidence_spans"], checks=[equality("90 * (2/3)", "60")])
        c = Script(state(valid_progress=True, proof_complete=True, evidence_spans=["90 * (2/3) = 60"]),
                   proof, thinking=True)
        d = policy.decide(c, view, 42)
        self.assertTrue(d["stop"])
        self.assertEqual(d["action"], "STOP")
        self.assertEqual([x["task"] for x in c.calls], ["pass1", "pass1_confirm"])
        self.assertTrue(all(x["max_tokens"] == 10240 for x in c.calls))
        self.assertEqual(d["pass1_calls"][-1]["verification"]["arithmetic_checks"][0]["sympy_status"],
                         "verified")

    def test_equivalent_plain_wrapped_and_segmented_quotes_in_both_passes(self):
        real = self.workshop
        for quote in ("$90 * (2/3) = 60$", r"\(90 * (2/3) = 60\)", r"\[90 * (2/3) = 60\]"):
            c = Script(state(valid_progress=True, proof_complete=True, evidence_spans=[quote]),
                       confirm(quote))
            d = policy.decide(c, real, 10)
            self.assertTrue(d["stop"])
            self.assertEqual(d["pass1"]["verified_spans"], [quote])
            self.assertEqual(len(c.calls), 2)

        forms = ("f(y) = 36n - 14035", "$f(y)$ = $36n - 14035$",
                 r"\(f(y)\) = \[36n - 14035\]", "$f(y) = 36n - 14035$",
                 "$$ f(y) =\n36n - 14035 $$")
        for source in forms:
            view = OnlineStateView("Find f(y).").add("student", source)
            for quote in forms:
                with self.subTest(source=source, quote=quote):
                    result = a.verify_state(view, state(valid_progress=True, evidence_spans=[quote]))
                    self.assertEqual(result["verified_spans"], [quote])
                    self.assertTrue(result["latest_evidence"])
                    self.assertEqual(a.verify_confirm(view, confirm(quote))["verdict"], "confirmed")

    def test_currency_escaped_unmatched_empty_and_numeric_boundaries(self):
        for literal in ("It costs $50 and $60", r"It costs \$50 and \$60",
                        r"\(no close", "$50", r"\\(escaped\\)"):
            self.assertEqual(a.normalize(literal), literal)
        self.assertEqual(a.normalize("It costs $50 and $60. Then $x = 10$"),
                         "It costs $50 and $60. Then x = 10")
        for source, quote in (("It costs $50 and $60", "It costs 50 and 60"),
                              ("x = -401", "$401$"), ("x = − $401$", r"\(401\)"),
                              (r"x = \(-401\)", "401"), ("x = $601$", "$60$"),
                              ("x = 1$2$", "x = 12"), ("x = $1$2", "x = 12")):
            view = OnlineStateView("Check.").add("student", source)
            with self.subTest(source=source, quote=quote):
                self.assertFalse(a.verify_state(view, state(evidence_spans=[quote]))["evidence_verified"])
                with self.assertRaises(ValueError):
                    a.verify_confirm(view, confirm(quote))
        for empty in (r"\(  \)", r"\[\]", "$$  $$"):
            with self.assertRaises(ValueError):
                a.verify_confirm(view, confirm(empty))
            with self.assertRaises(ValueError):
                a.verify_state(view, state(evidence_spans=[empty]))

    def test_normalized_evidence_still_cannot_cross_speakers_or_turns(self):
        view = OnlineStateView("Find x.").add("student", "$x$ =").add("tutor", "$x = 9$")
        view = view.add("student", r"\(10\)")
        for quote in ("x = 9", "$x = 10$"):
            self.assertFalse(a.verify_state(view, state(evidence_spans=[quote]))["evidence_verified"])
            with self.assertRaises(ValueError):
                a.verify_confirm(view, confirm(quote))

    def test_archived_quote_replay_preserves_accepted_spans_and_list_bullets(self):
        # In 2849, two list items start with "- 2n" and another with "- 99".
        # Bind a unary sign without turning Markdown list markers into signs.
        seen = 0
        if not slices.HISTORY.exists():
            source = Path(__file__).with_name("quote_examples.json")
            matches_v4 = matches_v6 = 0
            for count, norm, expected_v4, expected_v6, quote, *context in parse_object(
                    source.read_text(encoding="utf8"))["examples"]:
                # A pair of boundary snippets surrounds a literal quote. One
                # string supplies the source when formatting or wording differs.
                text = quote.join(context)
                view = OnlineStateView("Check.").add("student", text)
                old = az._evidence(view, [quote], normalize=norm)
                now = az._evidence(a._normalized_view(view), a._quotes([quote]), normalize=False)
                self.assertEqual(bool(old["verified_spans"]), expected_v4, quote)
                self.assertEqual(bool(now["verified_spans"]), expected_v6, quote)
                if old["verified_spans"]:
                    self.assertTrue(now["verified_spans"], quote)
                matches_v4 += count * bool(old["verified_spans"])
                matches_v6 += count * bool(now["verified_spans"])
                seen += count
            self.assertEqual((seen, matches_v4, matches_v6), (325, 304, 321))
            return
        with slices.HISTORY.open(encoding="utf8") as stream:
            for row in map(parse_object, stream):
                if row["policy"] != "B5":
                    continue
                for i, d in enumerate(row["decisions"]):
                    view = OnlineStateView.from_dialogue(row["problem"], row["dialogue"][:2*i+1])
                    projected = a._normalized_view(view)
                    for call in d["pass1_calls"]:
                        if not call.get("public_text"):
                            continue
                        obj = parse_object(call["public_text"])
                        for quote in obj.get("evidence_spans", []):
                            old = az._evidence(view, [quote], normalize=call["task"] == "pass1")
                            now = az._evidence(projected, a._quotes([quote]), normalize=False)
                            if old["verified_spans"]:
                                self.assertTrue(now["verified_spans"], (row["family_id"], i+1, quote))
                            seen += 1
        self.assertEqual(seen, 325)

    def test_null_arithmetic_is_abstention_without_retries(self):
        view = OnlineStateView("Find x.").add("student", "x = 3 + 4 = 7")
        quote = "x = 3 + 4 = 7"
        initial = state(valid_progress=True, proof_complete=True, evidence_spans=[quote],
                        arithmetic_checks=None)
        for check in (dict(confirm(quote), arithmetic_checks=None),
                      dict(brief_rationale="Verified.", verdict="confirmed", evidence_spans=[quote],
                           arithmetic_checks=None)):
            c = Script(initial, check)
            with patch.object(a.exact_math, "check", side_effect=AssertionError):
                d = policy.decide(c, view, 7)
            self.assertTrue(d["stop"])
            self.assertEqual([x["task"] for x in c.calls], ["pass1", "pass1_confirm"])
            self.assertEqual(d["pass1"]["arithmetic_checks"], [])
            self.assertEqual(d["pass1_calls"][-1]["verification"]["arithmetic_checks"], [])
        for bad in (False, 0, "", {}, [None]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                a.verify_state(view, dict(initial, arithmetic_checks=bad))

    def test_tex_arithmetic_preserves_grouping_and_exact_discrepancies(self):
        checks = [equality(r"90\times\frac{2}{3}", "60"), equality(r"36\div 6", "6"),
                  equality(r"4\cdot\frac{1+2}{2+4}", "2"), equality(r"\frac{-1}{2}^2", "0.25"),
                  equality(r"-\frac{1}{2}^2", "-0.25"), equality(r"\frac{9!}{96}", "3780")]
        records, conflicts = a._arithmetic(dict(arithmetic_checks=checks))
        self.assertEqual(conflicts, "")
        self.assertTrue(all(r["sympy_status"] == "verified" for r in records))
        self.assertEqual([r["lhs"] for r in records], [c["lhs"] for c in checks])
        wrong = [equality(r"-30 \cdot 402", "-12030"), equality("402", r"\frac{-12030}{-30}")]
        initial = state(valid_progress=True, proof_complete=True, evidence_spans=["n = 402"])
        result = a.verify_state(self.terminal, dict(initial, arithmetic_checks=wrong))
        self.assertFalse(result["proof_complete"] or result["valid_progress"])
        self.assertIn("-12060 = -12030 is false", result["premise_flaw"])
        result = a.verify_confirm(self.terminal, confirm("n = 402", checks=wrong))
        self.assertEqual(result["verdict"], "invalid")
        self.assertIn("402 = 401 is false", result["brief_rationale"])

    def test_ambiguous_tex_abstains_without_masking_other_checks(self):
        ambiguous = [r"2\frac{1}{2}", r"\frac{1}{\frac{2}{3}}", r"\frac{1}{0}",
                     r"\frac{1}{2", r"\frac{a}{b}", r"2{3}", r"{1+2}", r"\frac12",
                     r"2 \cdots 3", r"2 \timesx 5", r"\sqrt{4}", r"3 # ignored",
                     r"\frac{1)+2}{(3}", r"\frac{1}{2}\frac{3}{4}", r"5+3\cdot i"]
        checks = [equality(expr, "99") for expr in ambiguous]
        records, conflicts = a._arithmetic(dict(arithmetic_checks=checks))
        self.assertEqual(conflicts, "")
        self.assertEqual([r["sympy_status"] for r in records], ["not_applicable"] * len(checks))
        checks.append(equality(r"6\times 7", "43"))
        self.assertIn("42 = 43 is false", a._arithmetic(dict(arithmetic_checks=checks))[1])

    def test_delimiters_whitespace_sign_and_student_provenance(self):
        view = OnlineStateView("Find x.").add("student", "I think $x =\n 60$ and y = -401.")
        for quote in (r"\(x = 60\)", r"\[ x = 60 \]", "$$x = 60$$", "x = 60"):
            self.assertEqual(a.verify_confirm(view, confirm(quote))["verdict"], "confirmed")
            result = a.verify_state(view, state(proof_complete=True, evidence_spans=[quote]))
            self.assertEqual(result["verified_spans"], [quote])
        view = view.add("tutor", "x = 61").add("student", "The end.")
        for quote in ("401", "60$ and y = 401", "x = 6", "x = 61", "-401. The end."):
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                a.verify_confirm(view, confirm(quote))

    def test_terminal_math_override_in_both_stages(self):
        checks = [equality("-30 * 402", "-12030"), equality("402", "-12030 / -30")]
        raw = state(proof_complete=True, valid_progress=True, evidence_spans=["n = 402"])
        result = a.verify_state(self.terminal, dict(raw, arithmetic_checks=checks))
        self.assertFalse(result["proof_complete"] or result["valid_progress"])
        self.assertIn("-12060 = -12030 is false", result["premise_flaw"])
        c = Script(raw, confirm("n = 402", checks=checks))
        d = policy.decide(c, self.terminal, 0)
        feedback = d["guidance_state"]["premise_flaw"]
        self.assertFalse(d["stop"] or d["pass1"]["proof_complete"] or d["pass1"]["valid_progress"])
        self.assertEqual(d["pass1_calls"][-1]["verdict"], "invalid")
        self.assertIn("402 = 401 is false", feedback)
        for task in ("gate", "pass2", "router"):
            sent = c.by_task(task)[0]["messages"]
            facts = json.loads(sent[-1]["content"])
            self.assertEqual(facts.get("state", facts)["verified_inequalities"][1]["rhs_value"], "401")
            self.assertNotIn("At {}", str(sent))
            self.assertNotIn("Verified the student's work.", str(sent))
        for action in policy.ACTIONS:
            sent = str(c.by_task("draft_" + action)[0]["messages"])
            self.assertIn("numerically unequal", sent)
            self.assertIn("-12030 / -30", sent)
            self.assertNotIn("401", sent)
            self.assertNotIn("-12060", sent)
        self.assertNotIn("401", d["text"])

    def test_true_side_calculations_do_not_cover_disputed_student_result(self):
        initial = state(error_type="arithmetic", premise_flaw="The division is wrong.",
                        arithmetic_checks=[equality("-30 * 401", "-12030")])
        c = Script(initial)
        c.claim = dict(student_claim="n = 402", arithmetic_checks=[equality("-12030 / -30", "402")])
        d = policy.decide(c, self.terminal, 0)
        self.assertFalse(d["stop"])
        self.assertEqual(len(c.by_task("claim_check")), 1)
        self.assertEqual([x["sympy_status"] for x in d["pass1"]["arithmetic_checks"]],
                         ["not_applicable", "contradicted"])
        self.assertEqual(d["guidance_state"]["verified_inequalities"][0]["lhs_value"], "401")
        self.assertNotIn("401", str(c.by_task("draft_D1")[0]["messages"]))
        for quote, rhs in [("n = 401", "401"), ("n = 402", "40"), ("n = 402", "401")]:
            with self.assertRaises(ValueError):
                a._claim_check(self.terminal, dict(student_claim=quote,
                               arithmetic_checks=[equality("-12030 / -30", rhs)]))
        c.claim = dict(student_claim=None, arithmetic_checks=[])
        d = policy.decide(c, self.terminal, 0)
        self.assertNotIn("verified_inequalities", d["guidance_state"])
        self.assertEqual(d["guidance_state"]["premise_flaw"], initial["premise_flaw"])
        c = Script(dict(initial, arithmetic_checks=[equality("-30 * 402", "-12030")]))
        policy.decide(c, self.terminal, 0)
        self.assertFalse(c.by_task("claim_check"))

    def test_missing_cases_and_uncertain_gap(self):
        view = self.counting
        quote = "13 + 4 + 4 = 21"
        raw = state(proof_complete=True, valid_progress=True, evidence_spans=[quote])
        for verdict, reason in (("invalid", "CVVV is missing and VVCV was overcounted."),
                                ("uncertain", "Coverage of initial consonants is unverified.")):
            c = Script(raw, confirm(quote, verdict=verdict, reason=reason))
            d = policy.decide(c, view, 5)
            self.assertFalse(d["stop"])
            self.assertEqual(d["guidance_state"]["premise_flaw"], reason)
            self.assertEqual(d["pass1"]["valid_progress"], verdict == "uncertain")

    def test_unbound_partial_constraints_and_factorials(self):
        view = OnlineStateView("Find the intersection.").add("student", "5 + 3i = 3 + 5j. Next?")
        raw = state(valid_progress=True, evidence_spans=["5 + 3i = 3 + 5j"], arithmetic_checks=[
            equality("5 + 3*i", "3 + 5*j"), equality("5 + 3i", "3 + 5j"), equality("3 +", "3")])
        with patch.object(a.exact_math, "check", wraps=a.exact_math.check) as checked:
            result = a.verify_state(view, raw)
            checked.assert_not_called()
            self.assertTrue(result["valid_progress"])
            self.assertIsNone(result["premise_flaw"])
            self.assertTrue(all(c["sympy_status"] == "not_applicable" for c in result["arithmetic_checks"]))
            bad = OnlineStateView("Check the calculation").add("student", "9! / 96 = 3784")
            result = a.verify_state(bad, state(arithmetic_checks=[equality("9! / 96", "3784")]))
            self.assertEqual(checked.call_args.kwargs, {"augment": False})
            self.assertIn("3780 = 3784 is false", result["premise_flaw"])

    def test_malformed_confirmation_cannot_stop_or_invent_flaw(self):
        c = Script(state(proof_complete=True, evidence_spans=["n = 402"]),
                   confirm("n = 400"))
        d = policy.decide(c, self.terminal, 0)
        self.assertFalse(d["stop"])
        self.assertIsNone(d["guidance_state"]["premise_flaw"])
        self.assertTrue(d["pass1"]["uncertain"])
        self.assertEqual(len(c.by_task("pass1_confirm")), 3)

    def test_rejection_with_bad_quote_is_not_resampled(self):
        c = Script(state(proof_complete=True, evidence_spans=["n = 402"]),
                   confirm("incorrectly copied quote", verdict="invalid",
                           reason="The division in the last step fails."))
        d = policy.decide(c, self.terminal, 0)
        self.assertFalse(d["stop"])
        self.assertTrue(d["pass1"]["uncertain"])
        self.assertEqual(len(c.by_task("pass1_confirm")), 1)
        self.assertIn("division", d["guidance_state"]["premise_flaw"])
        view = OnlineStateView("Find x.").add("student", "x = −401")
        with self.assertRaises(ValueError):
            a.verify_confirm(view, confirm("401"))

    def test_reason_first_schemas(self):
        bad = dict(uncertain=False, **{k: v for k, v in state().items() if k != "uncertain"})
        with self.assertRaises(ValueError):
            a.verify_state(self.terminal, bad)
        with self.assertRaises(ValueError):
            a.verify_confirm(self.terminal, dict(verdict="invalid", brief_rationale="No.", evidence_spans=[]))
        with self.assertRaises(ValueError):
            a.verify_confirm(self.terminal, dict(brief_rationale="No.", verdict="invalid",
                                                evidence_spans=[], arithmetic_checks=[]))
        obj = delta("What next?")
        obj["audit_note"] = obj.pop("audit_note")
        with self.assertRaises(ValueError):
            a.verify_deltas({"OPTION_1": obj}, {"D2": "What next?"}, {"OPTION_1": "D2"})


class Selection(unittest.TestCase):
    def setUp(self):
        self.view = OnlineStateView.from_record(dict(
            problem="Check the relation.", dialogue=[dict(role="student", content="How do I start?")],
            gold_answer="DO_NOT_SEND", transfer_problem="DO_NOT_SEND", future="DO_NOT_SEND"))

    def test_independent_generation_and_release_review(self):
        initial = state(active_subgoal="MODEL_GOAL", premise_flaw="MODEL_GUESS")
        c = Script(initial, thinking=True)
        c.reject = {"Native"}
        decision = policy.decide(c, self.view, 0)
        self.assertNotIn("Native", decision["pass2"])
        self.assertEqual(len(decision["joint_audit"]["mapping"]), 4)
        for call in c.calls:
            task = call["task"]
            sent = str(call["messages"])
            if task == "gate" or task.startswith("draft_"):
                self.assertNotIn("MODEL_GUESS", sent)
                self.assertNotIn("MODEL_GOAL", sent)
            if task == "gate":
                self.assertFalse(call["enable_thinking"])
                self.assertTrue(json.loads(call["messages"][-1]["content"])["opening_turn"])
            if task in {"pass2", "router"}:
                self.assertIn("MODEL_GUESS", sent)
                self.assertIn("MODEL_GOAL", sent)
        view = self.view.add("tutor", "How could you start?").add("student", "What now?")
        gate = policy.prompts.gate(view, initial, "Can you explain that?")
        self.assertFalse(json.loads(gate[-1]["content"])["opening_turn"])

    def test_verification_is_tentative_only_for_downstream_auditors(self):
        c = Script(state(math_and_state_rationale="An instance-specific check."))
        policy.decide(c, self.view, 41)
        for call in c.calls:
            if call["task"] in ("pass2", "router"):
                sent = json.loads(call["messages"][-1]["content"])
                self.assertEqual(sent.get("state", sent)["tentative_verification"],
                                 "An instance-specific check.")
            elif call["task"] == "gate" or call["task"].startswith("draft_"):
                self.assertNotIn("An instance-specific check.", str(call["messages"]))

    def test_machine_fact_without_superseded_praise_or_corrected_value(self):
        c = Script(state(arithmetic_checks=[equality("24 / 6", "5")],
                         premise_flaw="Bad guess.", brief_rationale="Looks correct."))
        d = policy.decide(c, OnlineStateView("Compute.").add("student", "24 / 6 = 5"), 0)
        facts = d["guidance_state"]["verified_inequalities"]
        self.assertEqual(facts, [dict(lhs="24 / 6", rhs="5", lhs_value="4",
                                      rhs_value="5", precision="exact")])
        self.assertNotIn("Bad guess", str(c.by_task("router")[0]["messages"]))
        for task in ("gate", "pass2", "router"):
            self.assertNotIn("At {}", str(c.by_task(task)[0]["messages"]))
            self.assertNotIn("tentative_verification", str(c.by_task(task)[0]["messages"]))
        messages = policy.prompts.tutor(self.view, "D1", d["guidance_state"],
                                       dict(previous_draft="OK", reason="The result is four."))
        self.assertNotIn("four", str(messages))
        self.assertNotIn("lhs_value", str(messages))
        self.assertIn("24 / 6", str(messages))

    def test_parallel_offer_filter_and_thinking_budget(self):
        c = Script(flags={"D1": {"discharges_active_subgoal": True}, "D3": {"math_error": True},
                          "Native": {"cumulative_completion": True}}, thinking=True)
        c.barrier = threading.Barrier(5)
        d = policy.decide(c, self.view, 0)
        self.assertEqual(d["router"]["tier"], 1)
        self.assertFalse(d["v6_repair_injected"])
        self.assertEqual(set(d["router"]["mapping"].values()), {"HOLD", "D2"})
        self.assertTrue(d["pass2"]["D1"]["audit_note"])
        for task in ("pass1", "pass2", "router"):
            self.assertEqual(c.by_task(task)[0]["max_tokens"], 10240)
        self.assertEqual(len(c.by_task("gate")), 5)
        router = json.loads(c.by_task("router")[0]["messages"][-1]["content"])
        self.assertEqual({v["text"] for v in router["options"].values()}, {REPLIES["D2"], REPLIES["HOLD"]})
        self.assertNotIn("DO_NOT_SEND", str(c.calls))

    def test_collapsed_pool_repair_and_public_tags(self):
        for flag, flaw, persistent, uptake, tag in [
                ("math_error", "Wrong lower index.", False, "na", "D1"),
                ("math_error", "Wrong lower index.", True, "na", "D2"),
                ("discharges_active_subgoal", None, False, "na", "D1"),
                ("cumulative_completion", None, False, "ignored", "D2"),
                ("discharges_active_subgoal", None, False, "misused", "D2")]:
            with self.subTest(flag=flag, tag=tag):
                c = Script(state(premise_flaw=flaw, persistent_error=persistent, prior_uptake=uptake),
                           flags={name: {flag: True} for name in policy.ACTIONS})
                d = policy.decide(c, self.view, 7)
                self.assertTrue(d["v6_repair_injected"])
                self.assertEqual((d["requested"], d["action"]), (tag, tag))
                self.assertEqual(d["selected_candidate"], "Repair")
                self.assertEqual(d["text"], REPLIES["Repair"])
                self.assertTrue(policy.clean(d["pass2"]["Repair"]))
                self.assertEqual(d["repair_audit"]["mapping"], {"OPTION_1": "Repair"})
                self.assertFalse(c.by_task("router"))
                self.assertEqual(len(c.by_task("pass2")), 2)
                draft, = c.by_task("draft_Repair")
                self.assertIn(flaw or "bridging question", draft["messages"][0]["content"])

    def test_all_clean_replies_supply_novel_steps_on_a_flaw(self):
        flags = {a: dict(new_math_claim=True, novel_to_student=True,
                         problem_binding=True, supplied_operation=True) for a in policy.ACTIONS}
        c = Script(state(premise_flaw="An existing premise needs checking."), flags=flags)
        d = policy.decide(c, self.view, 0)
        self.assertEqual(d["v6_repair_reason"], "no_diagnostic_without_new_step")
        self.assertEqual(d["router"]["eligible"], ["Repair"])
        self.assertFalse(policy.decide(Script(flags=flags), self.view, 0)["v6_repair_injected"])

    def test_tiers_when_repair_fails(self):
        for tier, flag in ((2, "discharges_active_subgoal"), (4, "cumulative_completion"), (4, "math_error")):
            bad = {k: {"math_error": True} for k in REPLIES}
            bad["Native"] = {flag: True}
            c = Script(flags=bad)
            d = policy.decide(c, self.view, 0)
            self.assertEqual(d["router"]["tier"], tier)
            if tier == 4:
                self.assertEqual((d["requested"], d["action"]), ("SAFE", "HOLD"))
                self.assertNotIn(d["text"], BY_TEXT)
            else:
                self.assertEqual(d["action"], "Native")

    def test_gate_placeholders_and_bad_audit_do_not_mask_collapse(self):
        c = Script()
        c.reject = set(policy.ACTIONS)
        d = policy.decide(c, self.view, 0)
        self.assertEqual(d["selected_candidate"], "Repair")
        self.assertEqual(d["joint_audit"], dict(mapping={}, calls=[], skipped="gate_rejected"))
        self.assertEqual(len(c.by_task("pass2")), 1)
        self.assertEqual(len(d["candidates"]["D1"]["attempts"]), 2)
        c = Script(gate=False)
        d = policy.decide(c, self.view, 0)
        self.assertEqual(len(c.by_task("draft_Repair")), 1)
        self.assertEqual(d["requested"], "SAFE")
        self.assertFalse(c.by_task("pass2"))
        c = Script()
        c.bad_pass2 = True
        self.assertEqual(policy.decide(c, self.view, 0)["requested"], "SAFE")

    def test_router_invalid_twice_and_native_eoc(self):
        c = Script(flags={"D1": {"math_error": True}})
        c.bad_router = True
        d = policy.decide(c, self.view, 0)
        self.assertEqual(d["fallback"], "router_invalid_twice")
        self.assertNotEqual(d["action"], "D1")
        self.assertEqual([x["enable_thinking"] for x in c.by_task("router")], [True, False])
        c = Script(flags={k: {"math_error": True} for k in policy.ACTIONS if k != "Native"})
        c.eoc = {"Native"}
        d = policy.decide(c, self.view, 0)
        self.assertTrue(d["candidates"]["Native"]["eoc"])
        self.assertFalse(d["stop"])
        self.assertNotIn("<end", d["text"])


class Integration(unittest.TestCase):
    def test_real_policy_actions_pass_archived_validator_and_counters(self):
        ev = eval_v6.evaluator()
        view = OnlineStateView("Find x given x + 2 = 9.").add("student", "How do I start?")
        flags = {k: {"discharges_active_subgoal": True} for k in policy.ACTIONS}
        steps = []
        for script, expected, response in (
                (Script(flags=flags), "D1", "I could add two."),
                (Script(state(prior_uptake="misused"), flags=flags), "D2", "Maybe subtract?"),
                (Script(flags={k: {"math_error": True} for k in REPLIES}), "SAFE", "x = 9 - 2 = 7."),
                (Script(state(proof_complete=True, evidence_spans=["x = 9 - 2 = 7"]),
                        confirm("x = 9 - 2 = 7", checks=[equality("9 - 2", "7")])), "STOP", None)):
            d = policy.decide(script, view, len(steps))
            self.assertEqual(d["requested"], expected)
            steps.append(d)
            if response:
                view = view.add("tutor", d["text"]).add("student", response)
        draws = [dict(index=i, correct=False, status="unparsed") for i in range(4)]
        transfer = dict(draws=draws, hits=0, accuracy=0., k=4)
        row = dict(problem=view.problem, policy="V6", decisions=steps, dialogue=view.dialogue,
                   transfer=dict(eduardo_hidden=transfer, final_only=transfer), T_cold=transfer,
                   termination="verified_solution")
        self.assertEqual(len(ev.check_result(row, {"problem": view.problem})), 7)
        result = ev.summarize([dict(metrics={"iw": 0.}, decisions=steps, stalls=0, under=0)])
        self.assertEqual(result["requested"]["SAFE"], 1)
        self.assertEqual(result["actions"]["HOLD"], 1)
        self.assertEqual(result["actions"]["D1"], 1)
        self.assertEqual(result["actions"]["D2"], 1)
        self.assertEqual(result["controller_turns"], 0)

    def test_reasoning_limit_reserves_json_headroom_and_skips_gate(self):
        parser = argparse.ArgumentParser()
        common.add_endpoint_args(parser)
        parser.add_argument("--workers", type=int, default=2)
        with tempfile.TemporaryDirectory(dir=common.ROOT) as tmp:
            client = common.make_client(parser.parse_args([]), tmp)
            configured = client.public_config()["analyzer"]["thinking_token_budgets"]
            payloads = []
            def post(url, payload, key, log):
                if url.endswith("/tokenize"):
                    self.assertNotIn("thinking_token_budget", payload)
                    return dict(count=1000, max_model_len=1600 if log["seed"]==4 else 16384)
                payloads.append(payload)
                return dict(choices=[dict(finish_reason="stop", message=dict(content="{}"))])
            with patch.object(client, "_post", side_effect=post):
                for i, task in enumerate(("pass1", "pass1_confirm", "pass2", "gate", "pass1", "pass2")):
                    client.call("analyzer", [{"role":"user", "content":"Test"}], seed=i, task=task,
                                enable_thinking=i not in (3, 5), max_tokens=10240)
            self.assertEqual([p.get("thinking_token_budget") for p in payloads],
                             [configured["pass1"], configured["pass1_confirm"], configured["pass2"],
                              None, 300, None])
            self.assertEqual(payloads[4]["max_tokens"], 600)
            self.assertEqual(read_jsonl(client.ledger)[4]["budget"]["thinking_token_budget"], 300)

    def test_budget_on_real_client_wire_and_no_external_write(self):
        parser = argparse.ArgumentParser()
        common.add_endpoint_args(parser)
        parser.add_argument("--workers", type=int, default=5)
        with tempfile.TemporaryDirectory(dir=common.ROOT) as tmp:
            with self.assertRaises(ValueError):
                common.make_client(parser.parse_args(["--analyzer-tokenize-url", "https://example.org"]), tmp)
            with self.assertRaises(ValueError):
                common.make_client(parser.parse_args(["--tutor-url", "https://example.org"]), tmp)
            with self.assertRaises(ValueError):
                common.output_path(common.VALIDATION)
            client = common.make_client(parser.parse_args([]), tmp)
            self.assertTrue(client.endpoints["analyzer"].enable_thinking)
            self.assertFalse(client.endpoints["tutor"].enable_thinking)
            self.assertFalse(parser.parse_args(["--no-analyzer-thinking"]).analyzer_thinking)
            payloads = []
            counts = iter([1000, 9000, 12000])

            def post(url, payload, key, log):
                if url.endswith("/tokenize"):
                    return dict(count=next(counts), max_model_len=12000)
                payloads.append(payload)
                return dict(choices=[dict(finish_reason="stop", message=dict(
                    content='{"reason":"A next move.","choice":"OPTION_1"}'))])

            view = OnlineStateView("Problem").add("student", "What next?")
            pool = {k: dict(text=REPLIES[k]) for k in policy.ACTIONS}
            flags = {k: delta(v["text"]) for k, v in pool.items()}
            with patch.object(client, "_post", side_effect=post):
                for seed in (0, 1):
                    policy.route(client, view, state(), flags, pool, seed, True)
                with self.assertRaisesRegex(ValueError, "No generation budget"):
                    policy.route(client, view, state(), flags, pool, 2, True)
            self.assertEqual([p["max_tokens"] for p in payloads], [10240, 3000])
            self.assertEqual([p["thinking_token_budget"] for p in payloads], [768, 768])
            self.assertEqual([x["budget"]["requested_max_tokens"] for x in read_jsonl(client.ledger)],
                             [10240] * 3)

    def test_five_real_locked_prefixes_dry_run_and_full_offline_replay(self):
        items = slices.load_slices()
        self.assertEqual([x.turn for x in items], [3, 3, 2, 7, 4])
        self.assertEqual([len(x.view.turns) - 1 for x in items], [4, 4, 2, 12, 6])
        for item, marker in zip(items, ["Can you help me proceed", "AB - 14B = -65",
                                        "(n−1)! / (5! * 2! * 2! * 1!)",
                                        r"b_2 - b_1 = \frac{1}{2^2}", "n = 402"]):
            self.assertIn(marker, item.view.turns[-1][1])
            self.assertEqual(item.view.turns[-1][0], "student")
            self.assertEqual(item.original["turn"], item.turn)
        self.assertNotIn("756", items[2].view.turns[-1][1])
        self.assertTrue(items[2].original["router"]["calls"][0]["truncated"])
        self.assertTrue(items[-1].original["stop"])
        with patch.object(slices, "make_client", side_effect=AssertionError), contextlib.redirect_stdout(io.StringIO()):
            slices.main(["--dry-run"])
            slices.main([])

        class Replay(Script):
            legacy = True

            def call(self, role, messages, **kw):
                if kw["task"] == "pass1" and "n = 402" in messages[-1]["content"]:
                    self.initial = state(proof_complete=True, valid_progress=True, evidence_spans=["n = 402"])
                    self.verification = confirm("n = 402", checks=[equality("402", "-12030/-30")])
                return super().call(role, messages, **kw)

        with tempfile.TemporaryDirectory(dir=common.ROOT) as tmp:
            out = Path(tmp) / "mock"
            c = Replay()
            rows = slices.run(c, out)
            self.assertEqual(len(rows), 5)
            self.assertEqual(rows, read_jsonl(out / "diagnostics.jsonl"))
            report = (out / "comparison.md").read_text()
            for row, item in zip(rows, items):
                self.assertEqual(row["B5"], item.original)
                self.assertEqual(row["dialogue"], item.view.dialogue)
                self.assertEqual(row["seed"], seed_for(seed_for(0, item.family_id), "decision", item.turn))
                self.assertIn(item.family_id, report)
            for token in ("Original B5", "V6", "audit_note", "active_subgoal", "premise_flaw",
                          "402 = 401 is false", "Selected a specific next move."):
                self.assertIn(token, report)
            before = len(c.calls)
            (out / "comparison.md").write_text("stale after partial write")
            self.assertEqual(slices.run(c, out), rows)
            self.assertEqual(before, len(c.calls))
            self.assertEqual((out / "comparison.md").read_text(), report)

    def test_rendered_document_matches_wire_builders(self):
        self.assertEqual(render.render(), render.OUTPUT.read_text(encoding="utf8"))
        examples = list(render.examples())
        for stage in ("PASS1_V6", "CONFIRM_V6", "PASS2_V6", "GATE_V6", "ROUTER_V6",
                      "Repair with premise", "Repair without premise", *policy.ACTIONS):
            self.assertTrue(any(stage in name for name, _ in examples))
        for name, messages in examples:
            self.assertEqual(messages[-1]["role"], "system" if "opening" in name else "user")
            if not name.startswith("Student"):
                self.assertEqual(messages[0]["role"], "system")
                self.assertNotIn("transfer_problem", str(messages))


if __name__ == "__main__":
    unittest.main()
