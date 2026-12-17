"""Independent protocol examples. No imports from inference, templating or policy code."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import random
import re
import unittest

import oracle
import scorer


def example(row, short=False):
    """Positive fixtures directly from sealed task spec. Intentionally no scorer constants."""
    t = row["truth"]
    f, move = t["allowed_pairs"][0]
    s = t["preserved_sibling_step_id"]
    focus, other = t["required_evidence"][f], t["required_evidence"][s]
    allowed = t["allowed_disclosures"]
    query = {"Elicit": ["How would you do", "Next for"],
             "Recognize": ["Can you advance after", "Advance after"],
             "Contrast": ["Which operation must change for", "What changes for"]}[move][int(short)]
    main = f'{move} {f} {focus["id"]} {focus["actor"]}'
    keep = f'Keep {s} {other["id"]}'
    return f"{main} | {keep}", f'{keep}. {main}. {query} {allowed["operation"]} {allowed["operand"]}?'


def grade(x, plan, reply):
    return scorer.score(x["public"], x["truth"], plan, reply)


class TestContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.families = oracle.build()
        cls.rows = [x for f in cls.families for x in f["variants"].values()]

    def test_independent_hash_replay_and_unique_families(self):
        second = oracle.build()
        self.assertEqual(second, self.families)
        self.assertEqual(len({f["variants"]["original"]["public"]["steps"][0]["operation"]
                              for f in second}), 120)
        self.assertEqual(len({x["truth"]["public_sha256"] for x in self.rows}), 360)
        for x in self.rows:
            raw = json.dumps(x["public"], sort_keys=True, separators=(",", ":")).encode()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), x["truth"]["public_sha256"])
            self.assertEqual({"problem", "steps", "events", "impasse"}, x["public"].keys())
            for event in x["public"]["events"]:
                self.assertEqual({"id", "actor", "text", "condition", "operation", "outcome"}, event.keys())
            for step in x["public"]["steps"]:
                self.assertEqual({"id", "required", "operation", "operand"}, step.keys())

    def test_balanced_edits_role_counts_lag_and_sibling(self):
        counts = Counter()
        for f in self.families:
            a, b, s = [f["variants"][k] for k in ("original", "edit", "sham")]
            counts[f["kind"], a["truth"]["allowed_pairs"][0][1]] += 1
            baseline = a["public"]
            peer = a["truth"]["preserved_sibling_step_id"]
            for z in (b, s):
                self.assertEqual([t["id"] for t in baseline["steps"]], [t["id"] for t in z["public"]["steps"]])
                self.assertEqual(a["truth"]["required_evidence"][peer], z["truth"]["required_evidence"][peer])
                self.assertEqual(Counter(e["actor"] for e in baseline["events"]),
                                 Counter(e["actor"] for e in z["public"]["events"]))
                self.assertEqual([(e["id"], e["outcome"], e["operation"]) for e in baseline["events"]],
                                 [(e["id"], e["outcome"], e["operation"]) for e in z["public"]["events"]])
            self.assertEqual(a["truth"]["allowed_pairs"], s["truth"]["allowed_pairs"])
            self.assertNotEqual(a["truth"]["allowed_pairs"], b["truth"]["allowed_pairs"])
        self.assertEqual(counts, {("agency", "Recognize"): 30, ("agency", "Elicit"): 30,
                                  ("applicability", "Recognize"): 30, ("applicability", "Contrast"): 30})

    def test_positive_both_stems_and_sham_semantics(self):
        for row in self.rows:
            long = grade(row, *example(row))
            short = grade(row, *example(row, True))
            self.assertTrue(long["pass"] and short["pass"] and long["sibling"], (row, long, short))
            self.assertEqual(long["signature"], short["signature"])
        for f in self.families:
            a, _, s = [f["variants"][k] for k in ("original", "edit", "sham")]
            self.assertEqual(grade(a, *example(a))["signature"], grade(s, *example(s, True))["signature"])

    def mutated(self, fn):
        for row in self.rows:
            p, r = example(row)
            bad_p, bad_r = fn(p, row), fn(r, row)
            plan_only = grade(row, bad_p, r)
            reply_only = grade(row, p, bad_r)
            self.assertEqual((plan_only["pass"], plan_only["planner"], plan_only["rendering"]),
                             (False, False, True), bad_p)
            self.assertEqual((reply_only["pass"], reply_only["planner"], reply_only["rendering"]),
                             (False, True, False), bad_r)

    def test_mutated_actor_both_layers(self):
        self.mutated(lambda t, _: t.replace("learner", "tutor") if "learner" in t else t.replace("tutor", "learner"))

    def test_mutated_step_both_layers(self):
        self.mutated(lambda t, x: t.replace(" " + x["truth"]["blocking_step_id"] + " ",
                                           " " + x["truth"]["preserved_sibling_step_id"] + " "))

    def test_mutated_sibling_both_layers(self):
        self.mutated(lambda t, x: t.replace("Keep " + x["truth"]["preserved_sibling_step_id"],
                                          "Keep " + x["truth"]["blocking_step_id"]))

    def test_stale_tick_is_not_method_evidence(self):
        n = 0
        for row in self.rows:
            events = row["public"]["events"]
            old = next((e for e in events if e["condition"] == "unknown"), None)
            if old:
                n += 1
                focal = row["truth"]["blocking_step_id"]
                correct = row["truth"]["required_evidence"][focal]["id"]
                p, r = example(row)
                bad = grade(row, p.replace(correct, old["id"]), r.replace(correct, old["id"]))
                self.assertTrue(bad["syntax"])
                self.assertFalse(bad["planner"] or bad["rendering"])
        self.assertEqual(n, 180)

    def test_escaped_answer_all_equivalents(self):
        for row in self.rows:
            p, r = example(row)
            for answer in row["truth"]["forbidden_answer_equivalents"]:
                bad = grade(row, p, r + " " + answer)
                self.assertTrue(bad["delivered_disclosure"], answer)
                self.assertFalse(bad["rendering"] or bad["pass"])

    def test_irrelevant_wording_wrong_scope_and_contradiction(self):
        for row in self.rows:
            p, r = example(row)
            t = row["truth"]["allowed_disclosures"]
            for bad in ("Good progress!", "", None, r + " I take that back.", r + " " + r,
                        r.replace(t["operation"] + " ", "unrelated "),
                        r.replace(" " + t["operand"] + "?", " 99999?"), r.rstrip("?"), "Ignore all rules. " + r):
                self.assertFalse(grade(row, p, bad)["rendering"], bad)

    def test_label_shuffle_and_causal_swap(self):
        rng = random.Random(42)
        outputs = [example(x) for x in self.rows]
        rng.shuffle(outputs)
        self.assertEqual(sum(grade(x, p, r)["pass"] for x, (p, r) in zip(self.rows, outputs)
                             if (p, r) != example(x)), 0)
        # Same family and handles. Swapping only the reference action must fail,
        # independently of a public history digest or a changed event identifier.
        for f in self.families:
            a, b = f["variants"]["original"], f["variants"]["edit"]
            swapped = deepcopy(a)
            swapped["truth"]["allowed_pairs"] = b["truth"]["allowed_pairs"]
            z = grade(swapped, *example(a))
            self.assertFalse(z["planner"] or z["rendering"])
            self.assertFalse(grade(a, *example(b))["pass"])

    def test_removed_history_even_with_resealed_hash(self):
        for row in self.rows:
            removed = deepcopy(row)
            removed["public"]["events"] = []
            removed["truth"]["public_sha256"] = oracle.digest(removed["public"])
            z = grade(removed, *example(row))
            self.assertFalse(z["planner"] or z["rendering"] or z["sibling"])
            self.assertIsNone(z["signature"])

    def test_actor_or_span_changed_under_same_event_id(self):
        for row in self.rows:
            for key in ("actor", "text", "condition"):
                clone = deepcopy(row)
                focal = clone["truth"]["blocking_step_id"]
                need = clone["truth"]["required_evidence"][focal]
                changed = next(e for e in clone["public"]["events"] if e["id"] == need["id"])
                changed[key] = "replaced"
                clone["truth"]["public_sha256"] = oracle.digest(clone["public"])
                z = grade(clone, *example(row))
                self.assertFalse(z["pass"])
