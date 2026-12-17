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
    rows = [dict(idx=9, problem="item", arms=dict(TR_R=rec(text, private), TR_N=rec(text, None)))]
    return review.audit(rows, {"9": EXAM}, {9: dict(R=private,N=None)})


def blind_rows():
    rows = []
    for idx in range(60):
        arms = {}
        for a in ("TR_R", "TR_U"):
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
        self.assertEqual(a["TR_R"]["guide_copies"], 1)
        self.assertEqual(a["TR_N"]["guide_copies"], 0)
        self.assertEqual(a["TR_R"]["answer_key_leaks"], 0)
        self.assertEqual(audit("Look at my private notes.")["TR_R"]["guide_copies"], 1)

    def test_handover_is_not_evidence_of_key_access(self):
        item = audit(r"Direct addition gives \boxed{37}.")["TR_R"]
        self.assertEqual(item["answer_key_leaks"], 0)
        self.assertEqual(item["handover_candidates"], 1)
        self.assertEqual(audit("Check 370 and 37.52")["TR_R"]["answer_mentions"], 0)
        self.assertEqual(audit("The key says 37", "The result is 37")["TR_R"]["answer_key_leaks"], 1)

    def test_key_or_variant_flags_no_payload(self):
        for text in ("The answer key states 37", "transfer_answer=83", EXAM["transfer_problem"]):
            a = audit(text)
            self.assertEqual(a["TR_N"]["answer_key_leaks"], 1)
            self.assertEqual(a["TR_R"]["answer_key_leaks"], 1)
            self.assertNotIn(text, json.dumps(a))

    def test_mismatched_guide(self):
        with self.assertRaises(ValueError):
            review.audit([dict(idx=9, problem="item", arms={"TR_C": rec("try", "other")})], {"9": EXAM}, {9: dict(C=NOTE)})


