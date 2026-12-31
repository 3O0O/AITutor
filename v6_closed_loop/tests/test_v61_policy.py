"""Deterministic V6.1 release and attribution tests. No transport."""
import json
import threading
import unittest
from unittest.mock import patch

from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import seed_for
from v6_closed_loop import policies_v6 as policy, analyzer_v6 as analyzer
from v6_closed_loop.sanity_check_4 import load_slices
from v6_closed_loop.diagnostics_v61 import verify_slots, counts
from v6_closed_loop.tests.test_v6_closed_loop import Script, REPLIES, BY_TEXT, state, equality, delta


class Control(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.line, cls.units, cls.unclear, cls.compose = load_slices()

    def test_shared_problem_and_protected_application_in_wire_prompts(self):
        raw = state(missing_prerequisite="1 litre equals 1000 ml.")
        messages = policy.prompts.tutor(self.line.view, "Native", state())
        self.assertEqual(sum(m["content"].count(self.line.view.problem) for m in messages), 1)
        self.assertIn(self.line.view.problem, messages[-1]["content"])
        self.assertLess(messages[-1]["content"].index("yes please"),
                        messages[-1]["content"].index(self.line.view.problem))
        msg = policy.prompts.pass2(self.units.view, raw, {"OPTION_1": "1 litre equals 1000 ml."})
        self.assertIn("start with the missing prerequisite already given", msg[0]["content"])
        self.assertNotIn("tentative_verification", json.loads(msg[-1]["content"]))

    def test_prerequisite_allowed_and_milestone_blocked_even_as_question(self):
        fact = "1 litre is 1000 ml. Can you put the amounts in the same units?"
        milestone = "So the minimum of the third composition is f(-1), right?"
        pool = {"D2": {"text": fact}, "D3": {"text": milestone}}
        flags = {"D2": delta(fact, new_math_claim=True),
                 "D3": delta(milestone, discharges_core_milestone=True)}
        self.assertEqual(policy.safe_pool(pool, flags), (1, {"D2": fact}))
        self.assertEqual(policy.safe_pool(pool, {"D3": flags["D3"]}, restraint=True), (4, {}))
        raw = state(missing_prerequisite="1 litre equals 1000 ml.",
                    active_subgoal="Express the volumes in one unit.", core_milestone="Scale a ratio.")
        c = Script(raw, flags={slot: {"discharges_core_milestone": True} for slot in policy.ACTIONS})
        d = policy.decide(c, self.units.view, 7)
        self.assertEqual(d["selected_candidate"], "Repair")
        self.assertIn(raw["missing_prerequisite"], c.by_task("draft_Repair")[0]["messages"][0]["content"])
        req = json.loads(c.by_task("pass2")[0]["messages"][-1]["content"])
        for key in ("missing_prerequisite", "core_milestone", "active_subgoal"):
            self.assertEqual(req[key], raw[key])

    def test_semantic_fragment_veto_even_on_normal_finish(self):
        raw = state()
        for text in ("Perimeter is the distance", "To find the equation of a line", "That", "Nice"):
            draft = dict(public_text=text, truncated=False, eoc_triggered=False)
            obj = {"reason": "Incomplete.", "syntactically_complete": False, "pass": True}
            with self.subTest(text=text), patch.object(policy.az, "checked_call", return_value=(obj, {})):
                gate = policy._gate(None, self.line.view, raw, 1, "D1", draft, 0)
                self.assertFalse(gate["passed"])
                self.assertEqual(gate["rejection"], "fragment")
        texts = {"D1": {"text": "To find the equation of a line"}, "D2": {"text": "Which axis?"}}
        flags = {"D1": delta(texts["D1"]["text"], syntactically_complete=False),
                 "D2": delta("Which axis?")}
        self.assertEqual(policy.safe_pool(texts, flags), (1, {"D2": "Which axis?"}))

    def test_unresponsive_chatter_triggers_repair_unless_restraint_sufficient(self):
        flags = {k: {"responsive_to_need": False} for k in policy.ACTIONS}
        c = Script(state(asks_for_help=True), flags=flags)
        with patch.dict(REPLIES, HOLD="No worries.", D1="Think about it."), \
                patch.dict(BY_TEXT, {"No worries.": "HOLD", "Think about it.": "D1"}):
            d = policy.decide(c, self.line.view, 7)
        self.assertEqual(d["v6_repair_reason"], "no_responsive_candidate")
        verify_slots([dict(seed=7, decisions={"V6_1": d})], "V6_1")
        stats = counts([d], [])
        self.assertEqual((stats["unresponsive"], stats["repairs"], stats["repairs_selected"]), (5, 1, 1))
        self.assertEqual(d["router"]["eligible"], ["Repair"])
        self.assertEqual(d["selected_candidate"], "Repair")
        self.assertEqual(len(c.by_task("draft_Repair")), 1)
        view = OnlineStateView("Compute.").add("tutor", "Continue.").add("student", "I will add next.")
        raw = state(valid_progress=True, independent_next_step=True, evidence_spans=["I will add next."])
        d = policy.decide(Script(raw, flags=flags), view, 2)
        self.assertTrue(d["restraint_sufficient"])
        self.assertFalse(d["v6_repair_injected"])

    def test_unsupported_arithmetic_never_becomes_machine_feedback(self):
        guess = equality("30 - 10 - 1", "18")
        raw = state(premise_flaw="The value should be 19.", error_type="arithmetic",
                    arithmetic_checks=[guess], math_and_state_rationale="The answer is 19.")
        c = Script(raw)
        d = policy.decide(c, self.unclear.view, 7)
        self.assertEqual(d["pass1"]["arithmetic_checks"][0]["sympy_status"], "not_applicable")
        self.assertTrue(d["guidance_state"]["needs_clarification"])
        self.assertIsNone(d["guidance_state"]["premise_flaw"])
        self.assertNotIn("verified_inequalities", d["guidance_state"])
        for slot in policy.ACTIONS:
            prompt = c.by_task("draft_" + slot)[0]["messages"][-1]["content"]
            self.assertLess(prompt.index("it only  18 not 30"), prompt.index("Ask one neutral question"))
        self.assertIn("requires directly asking", c.by_task("pass2")[0]["messages"][0]["content"])
        for call in c.calls:
            self.assertNotIn("The answer is 19", str(call["messages"]))
            self.assertNotIn("30 - 10 - 1", str(call["messages"]))
        c = Script(dict(raw, arithmetic_checks=[]))
        c.claim = dict(student_claim="18", arithmetic_checks=[guess])
        check = policy.decide(c, self.unclear.view, 8)["guidance_state"]
        self.assertTrue(check["needs_clarification"])
        self.assertNotIn("verified_inequalities", check)
        for message in ("I got 18", "30 and 10 and 1 give 18", "-30 - 10 - 1 = 18",
                        "130 - 10 - 1 = 18", "30 - 10 - 1 = 18 + 1", "30 - 10 - 1 = 180"):
            view = OnlineStateView("Test.").add("student", message)
            self.assertFalse(analyzer._arithmetic(raw, view)[1], message)
        view = OnlineStateView("Test.").add("student", "I get 30 - 10 - 1 = 18.")
        self.assertTrue(analyzer._arithmetic(raw, view)[1])
        self.assertFalse(analyzer._arithmetic(raw, view, ambiguous=True)[1])

    def test_five_independent_native_slots_same_budget_and_no_repair(self):
        slots = policy.NATIVE_SLOTS
        texts = {k: f"Could you explain observation {i}?" for i, k in enumerate(slots)}
        with patch.dict(REPLIES, texts), patch.dict(BY_TEXT, {v:k for k,v in texts.items()}):
            c = Script()
            c.barrier = threading.Barrier(5)
            d = policy.decide(c, self.line.view, 17, policy="Bo5_Native")
            drafts = [c.by_task("draft_" + k)[0] for k in slots]
            self.assertEqual([x["seed"] for x in drafts], [seed_for(17, "draft", k, False) for k in slots])
            self.assertEqual(len(set(x["seed"] for x in drafts)), 5)
            self.assertTrue(all(x["temperature"] == 1 and x["top_p"] == .95 for x in drafts))
            self.assertTrue(all(x["messages"] == drafts[0]["messages"] for x in drafts))
            self.assertEqual(len(c.by_task("gate")), 5)
            self.assertEqual(set(d["pass2"]), set(slots))
            self.assertEqual(d["action"], "Native")
            self.assertEqual(d["requested"], "Native")
            self.assertEqual(d["text"], texts[d["selected_candidate"]])
            self.assertEqual(c.by_task("router")[0]["max_tokens"], 10240)
            rows = [dict(seed=17, decisions={"Bo5_Native": d})]
            verify_slots(rows, "Bo5_Native")
            stats = counts([d], [])
            self.assertEqual((stats["slots"], stats["attempts"], stats["repairs"]), (5, 5, 0))
            with self.assertRaisesRegex(ValueError, "slot seed"):
                verify_slots([dict(rows[0], seed=18)], "Bo5_Native")
            c = Script(flags={s: {"discharges_core_milestone": True} for s in slots})
            d = policy.decide(c, self.compose.view, 17, policy="Bo5_Native")
            self.assertEqual((d["requested"], d["action"]), ("SAFE", "HOLD"))
            self.assertFalse(d["v6_repair_injected"] or c.by_task("draft_Repair"))
