"""Only HOLD survived the first audit. Exercise the real policy without transport."""
import json
import unittest

from v4_multiturn.state import OnlineStateView
from v6_closed_loop import policies_v6 as policy
from v6_closed_loop.slice_check_5 import load_slices
from v6_closed_loop.tests.test_v6_closed_loop import REPLIES, Script, confirm, equality, state


class MixedPool(Script):
    """One rejected draft and three distinct audit failures. HOLD stays clean."""

    def __init__(self, initial, verification=None, prefer="Repair"):
        super().__init__(initial, verification, flags={
            "D1": {"discharges_active_subgoal": True},
            "D2": {"cumulative_completion": True},
            "D3": {"math_error": True},
        })
        self.reject = {"Native"}
        self.prefer = prefer

    def call(self, role, messages, **kwargs):
        reply = super().call(role, messages, **kwargs)
        if kwargs["task"] == "router" and not self.bad_router:
            options = json.loads(messages[-1]["content"])["options"]
            label = next(k for k, item in options.items() if item["text"] == REPLIES[self.prefer])
            content = json.dumps(dict(reason="Scripted choice.", choice=label))
            reply.update(raw_text=content, public_text=content)
        return reply


class HoldRepair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.views = {s.family_id: s.view for s in load_slices()}

    def test_explicit_question_breaks_restraint_even_with_progress(self):
        view = self.views["eduardo:train:3667"]
        initial = state(valid_progress=True, independent_next_step=True,
                        evidence_spans=["So, I can expand the squared equation"])
        for winner in ("HOLD", "Repair"):
            with self.subTest(winner=winner):
                c = MixedPool(initial, prefer=winner)
                d = policy.decide(c, view, 5)
                self.assertTrue(d["v6_repair_injected"])
                self.assertEqual(d["v6_repair_reason"], "only_hold_needs_support")
                self.assertEqual(len(c.by_task("draft_Repair")), 1)
                self.assertEqual(len(c.by_task("pass2")), 2)
                self.assertEqual(d["router"]["tier"], 1)
                router, = c.by_task("router")
                options = json.loads(router["messages"][-1]["content"])["options"]
                self.assertEqual({o["text"] for o in options.values()},
                                 {REPLIES["HOLD"], REPLIES["Repair"]})
                self.assertEqual(d["selected_candidate"], winner)
                self.assertEqual(d["action"], "D1" if winner == "Repair" else "HOLD")
                self.assertEqual(d["text"], REPLIES[winner])

    def test_all_active_drafts_rejected_on_faulty_expansion(self):
        flaw = "The proposed products omit factors."
        c = MixedPool(state(premise_flaw=flaw, prior_uptake="misused"))
        c.reject = {"D1", "D2", "D3", "Native"}
        d = policy.decide(c, self.views["eduardo:train:6146"], 9)
        self.assertEqual(set(d["router"]["eligible"]), {"HOLD", "Repair"})
        self.assertEqual((d["action"], d["requested"]), ("D2", "D2"))
        self.assertIn(flaw, c.by_task("draft_Repair")[0]["messages"][0]["content"])

    def test_rejected_stop_produces_active_option_even_on_router_failure(self):
        quote = "n = 402"
        c = MixedPool(state(proof_complete=True, valid_progress=True, evidence_spans=[quote]),
                      confirm(quote, checks=[equality("402", "-12030 / -30")]))
        c.bad_router = True
        d = policy.decide(c, self.views["eduardo:train:6707"], 3)
        self.assertFalse(d["stop"])
        prompt = c.by_task("draft_Repair")[0]["messages"][0]["content"]
        self.assertIn("numerically unequal", prompt)
        self.assertIn("-12030 / -30", prompt)
        self.assertNotIn("401", prompt)
        self.assertEqual(d["fallback"], "router_invalid_twice")
        self.assertEqual(d["selected_candidate"], "Repair")
        self.assertEqual(len(c.by_task("router")), 2)

    def test_failed_repair_preserves_the_clean_hold(self):
        for failure in ("gate", "math_error", "cumulative_completion", "discharges_active_subgoal"):
            with self.subTest(failure=failure):
                c = MixedPool(state())
                if failure == "gate":
                    c.reject.add("Repair")
                else:
                    c.flags["Repair"] = {failure: True}
                d = policy.decide(c, self.views["eduardo:train:3667"], 8)
                self.assertEqual(len(c.by_task("draft_Repair")), 1)
                self.assertEqual(d["router"]["eligible"], ["HOLD"])
                self.assertEqual(d["text"], REPLIES["HOLD"])
                self.assertFalse(c.by_task("router"))

    def test_restraint_requires_every_condition(self):
        text = "I have x + 2 = 7. I will isolate x next."
        opening = OnlineStateView("Solve the equation.").add("student", text)
        prefix = OnlineStateView(opening.problem).add("student", "I want to set up an equation.")
        prefix = prefix.add("tutor", "What is your plan?")
        view = prefix.add("student", text)
        ready = state(valid_progress=True, independent_next_step=True, evidence_spans=[text])
        c = MixedPool(ready)
        d = policy.decide(c, view, 5)
        self.assertEqual(d["selected_candidate"], "HOLD")
        self.assertFalse(d["v6_repair_injected"])
        self.assertFalse(c.by_task("draft_Repair") or c.by_task("router"))
        cases = [(opening, {}), (prefix.add("student", text + " Is that right？"), {})]
        cases.extend((view, change) for change in (
            {"premise_flaw": "An earlier assumption is false."}, {"valid_progress": False},
            {"independent_next_step": False}, {"uncertain": True}, {"persistent_error": True},
            {"prior_uptake": "misused"}, {"prior_uptake": "ignored"}))
        for observed, change in cases:
            with self.subTest(view=observed, change=change):
                c = MixedPool(dict(ready, **change))
                d = policy.decide(c, observed, 5)
                self.assertTrue(d["v6_repair_injected"])
                expected = "D2" if "prior_uptake" in change or "persistent_error" in change else "D1"
                self.assertEqual(d["action"], expected)

    def test_one_clean_active_option_avoids_extra_generation(self):
        c = MixedPool(state(premise_flaw="The proposed products omit factors."), prefer="Native")
        c.reject.clear()
        d = policy.decide(c, self.views["eduardo:train:6146"], 9)
        self.assertEqual(set(d["router"]["eligible"]), {"HOLD", "Native"})
        self.assertEqual(d["selected_candidate"], "Native")
        self.assertFalse(c.by_task("draft_Repair"))
        self.assertEqual(len(c.by_task("pass2")), 1)
