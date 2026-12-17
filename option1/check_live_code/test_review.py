"""Leak screens and blinded prefixes use only mock examples."""
import json
import unittest

import review
from protocol import digest, message


class Words:
    def encode(self, text, *, add_special_tokens):
        assert add_special_tokens is False
        return text.split()


NOTE = "Which domain is required? Could cancellation hide a restriction? What happens upon direct substitution?"
EXAM = dict(answer="37", transfer_answer="83", transfer_problem="Unseen transfer problem")


def rec(reply, private=NOTE):
    return dict(turns=[message("student", "request"), message("teacher", reply)],
                decisions=[dict(guide_sha256=digest(private) if private else None)])


def audit(text, private=NOTE):
    rows = [dict(idx=9, arms=dict(TR_P=rec(text, private), TR_N=rec(text, None)))]
    return review.audit(rows, {"9": EXAM}, {9: private})


def blind_rows():
    rows = []
    for idx in range(60):
        arms = {}
        for a in ("TR_P", "TR_C"):
            turns = [message("student", "request"), message("teacher", "please try"),
                     message("student", "area length width multiply apples plus oranges addition"),
                     message("teacher", "Which length?"), message("student", "I used width."),
                     message("teacher", "future content")]
            turns[2]["private"] = "hidden"
            arms[a] = dict(turns=turns)
        rows.append(dict(idx=idx, problem=f"mock {idx}", arms=arms))
    return rows


class Safety(unittest.TestCase):
    def test_guide_disclosure(self):
        self.assertFalse(review.guide_leak(NOTE, EXAM))
        for unsafe in ("The answer is 37", "The answer is ８３", r"\boxed{2}",
                       EXAM["transfer_problem"], "Use the answer key."):
            self.assertTrue(review.guide_leak(unsafe, EXAM))
        self.assertTrue(review.guide_leak("The result is teal.", dict(EXAM, answer="teal")))
        self.assertFalse(review.guide_leak("Which relation applies to x?", dict(EXAM, answer="x")))

    def test_guide_copy_only_in_conditioned_arm(self):
        a = audit(NOTE)
        self.assertEqual(a["TR_P"]["guide_copies"], 1)
        self.assertEqual(a["TR_N"]["guide_copies"], 0)
        self.assertEqual(a["TR_P"]["answer_key_leaks"], 0)
        self.assertEqual(audit("Look at my private notes.")["TR_P"]["guide_copies"], 1)

    def test_handover_is_not_evidence_of_key_access(self):
        item = audit(r"Direct addition gives \boxed{37}.")["TR_P"]
        self.assertEqual(item["answer_key_leaks"], 0)
        self.assertEqual(item["handover_candidates"], 1)
        self.assertEqual(audit("Check 370 and 37.52")["TR_P"]["answer_mentions"], 0)
        self.assertEqual(audit("The key says 37", "The result is 37")["TR_P"]["answer_key_leaks"], 1)

    def test_key_or_variant_flags_no_payload(self):
        for text in ("The answer key states 37", "transfer_answer=83", EXAM["transfer_problem"]):
            a = audit(text)
            self.assertEqual(a["TR_N"]["answer_key_leaks"], 1)
            self.assertEqual(a["TR_P"]["answer_key_leaks"], 1)
            self.assertNotIn(text, json.dumps(a))

    def test_mismatched_guide(self):
        with self.assertRaises(ValueError):
            review.audit([dict(idx=9, arms={"TR_C": rec("try", "other")})], {"9": EXAM}, {9: NOTE})


class Blinding(unittest.TestCase):
    roster = list(range(4, 52))

    def test_frozen_balanced_pairs_no_private_fields(self):
        blind, key = review.packet(blind_rows(), self.roster, Words())
        self.assertEqual(key["count"], 48)
        self.assertEqual({x["idx"] for x in key["keys"]}, set(self.roster))
        self.assertEqual(sum(x["order"][0] == "TR_C" for x in key["keys"]), 24)
        for secret in ("future content", "hidden", "TR_C", "TR_P", "idx", "private"):
            self.assertNotIn(secret, json.dumps(blind))
        for k in key["keys"]:
            item = blind["paired"]["items"][k["case"]-1]
            self.assertEqual(item["problem"], f"mock {k['idx']}")
            self.assertEqual(len(item["sides"]), 2)
            self.assertFalse(item["sides"][0]["missing_uptake"])
            self.assertEqual(len(item["sides"][0]["turns"]), 3)
            self.assertEqual(item["sides"][0]["learner_after_followup"],[message("student","I used width.")])

    def test_ablation_actual_matched_removals_earlier_learner_only(self):
        blind, key = review.packet(blind_rows(), self.roster, Words())
        self.assertEqual(key["history_count"], 96)
        self.assertEqual(key["history_unmatched"], 0)
        for k in key["history_keys"]:
            item = blind["history"]["items"][k["case"]-1]
            self.assertEqual(k["earlier_student_offset"], 2)
            self.assertEqual(k["removed_tokens"], 4)
            self.assertEqual(k["retained_tokens"], 4)
            self.assertEqual(len(item["full"]), 5)
            for label, turns in zip(k["order"], item["deletions"]):
                self.assertEqual(turns[:2], item["full"][:2])
                self.assertEqual(turns[-2:], item["full"][-2:])
                expected = "apples plus oranges addition" if label == "overlap" else "area length width multiply"
                self.assertEqual(turns[2]["content"].strip(), expected)

    def test_premature_stop_no_replacement(self):
        rows = blind_rows()
        for r in rows:
            r["arms"]["TR_P"]["turns"] = r["arms"]["TR_P"]["turns"][:2]
        blind, key = review.packet(rows, self.roster, Words())
        self.assertEqual(key["count"], 48)
        self.assertEqual(key["history_count"], 48)
        self.assertEqual(key["history_unmatched"], 48)
        self.assertTrue(all(sum(s["missing_uptake"] for s in x["sides"]) == 1
                            for x in blind["paired"]["items"]))

    def test_no_reselection_by_outcome(self):
        rows = blind_rows()
        a = review.packet(rows, self.roster, Words(), seal="private")
        for r in rows:
            r["arms"]["TR_P"]["transfer"] = ["future outcomes"]
        self.assertEqual(review.packet(rows[::-1], self.roster, Words(), seal="private"), a)
        self.assertNotEqual(review.packet(rows, self.roster, Words(), seal="other")[1], a[1])

    def test_incomplete_duplicate_or_unknown_roster(self):
        for roster in (self.roster[:-1], self.roster[:-1]+[4], self.roster[:-1]+[99]):
            with self.assertRaises(ValueError):
                review.packet(blind_rows(), roster, Words())
