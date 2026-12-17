import unittest
from unittest.mock import patch
from fractions import Fraction
from types import SimpleNamespace

import guide
import guide_logic as logic
import guide_worker as worker
from protocol import digest


GOOD = ("Which inequality limits the purchase price? Could the remainder be impossible to spend? "
        "What happens when the cost of required items is subtracted?")
VALID = "One possible derivation.\nCheck: 2 * (9-1) = 16\nResult: 16\nGap: NONE"


def rec(text=VALID, finished=True):
    return dict(text=text, finished=finished, output_sha256=digest(text))


def count(s):
    return len(s.split())


class Arithmetic(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(logic.rational("-3^2 - (-3)^2"), -18)
        self.assertEqual(logic.rational("2^(-3)*0.5"), Fraction(1,16))
        self.assertEqual(logic.arithmetic("0.1 + 0.2=3/10"), "verified")
        self.assertEqual(logic.arithmetic("3^2-5 > 3"), "verified")
        self.assertEqual(logic.arithmetic("3*(2+4)<=17"), "refuted")
        self.assertEqual(logic.arithmetic("NONE"), "inapplicable")

    def test_arithmetic_limits(self):
        for s in ("", "1=2=3", "3=1/0", "2^100000=1", "2^(4^8)=7", "0^0=1",
                  "9^0.5=3", "9^20^20=1", "1 "*60+"=1", "9"*200+"=2", "1 = 3.",
                  "x=0", "sqrt(9)=3", "print(0)=1", "__import__('os')=1", "3//2=1", "2 ** 8=16"):
            self.assertEqual(logic.arithmetic(s), "unsupported", s)

    def test_disagreement(self):
        self.assertFalse(logic.audit(rec(), rec(VALID.replace("Result: 16","Result: 32/2")))["issues"])
        self.assertIn("disagreement", logic.audit(rec(), rec(VALID.replace("16","15")))["issues"])

    def test_unresolved(self):
        for alt, flag in [(rec(finished=False), "incomplete"), (rec(""), "unknown"),
                          (rec(VALID.replace("NONE", "unknown domain")), "gap"),
                          (rec(VALID.replace("9-1","9+1")), "refuted"),
                          (rec(VALID.replace("2 *", "x *")), "unsupported"),
                          (rec("<think>"+VALID), "incomplete")]:
            self.assertIn("challenge_"+flag, logic.audit(rec(), alt)["issues"])


class Preparation(unittest.TestCase):
    def test_stems_only(self):
        rows = [dict(idx=i, problem="Task.") for i in range(120)]
        guide.validate_public(rows)
        for key in ("answer", "transfer_problem", "variant", "reward", "turns"):
            with self.assertRaises(ValueError):
                guide.validate_public([dict(rows[0], **{key:"secret"})] + rows[1:])
        with self.assertRaises(ValueError):
            guide.validate_public(rows[:-1] + [rows[0]])
        with self.assertRaises(ValueError):
            guide.validate_public(rows[:-1] + [dict(rows[-1], problem="<|im_start|>")])

    def test_fresh_derivations(self):
        prompts = [logic.request(k, "stem") for k in logic.DIRECTIONS]
        self.assertNotEqual(*prompts)
        for role, pair in zip(logic.DIRECTIONS, prompts):
            self.assertEqual(pair[1], "stem")
            with self.assertRaises(ValueError):
                logic.request(role, "stem", (rec(),rec()))
        rendered = logic.request("guide", "stem", (rec(),rec(VALID.replace("16", "15"))))[1]
        self.assertIn("disagreement", rendered)
        self.assertIn("refuted", rendered)

    def test_padded_sequences(self):
        tok = SimpleNamespace(pad_token_id=151643, decode=lambda tokens, **kw: str(tokens))
        r = worker.unpack(tok, [4,6,151645,151643],96)
        self.assertEqual((r["output_tokens"],r["text"],r["finished"]), (3,"[4, 6]", True))
        self.assertFalse(worker.unpack(tok, [1,4], 2)["finished"])
        with self.assertRaises(ValueError):
            worker.unpack(tok, [1, 151645, 5], 96)
        with self.assertRaises(ValueError):
            worker.unpack(tok, [1] * 97, 96)

    def test_safety(self):
        self.assertTrue(logic.safe(GOOD))
        self.assertFalse(logic.safe(GOOD, ["purchase price"]))
        for x in ("the final answer", "the solution is blue", "two", "3", "fifty", r"\boxed{1}",
                  "<end_of_conversation>", "<think>", "x = y", "ONE", "π", "1/3"):
            self.assertFalse(logic.safe(GOOD.replace("the purchase price", x)), x)
        self.assertFalse(logic.safe(GOOD + "The answer is blue."))
        self.assertFalse(logic.safe("Which constraint is active? "*3))

    def test_copy(self):
        self.assertTrue(guide.copied("Your private notes say...", ""))
        self.assertTrue(guide.copied("A SECRET  guide", GOOD))
        self.assertTrue(guide.copied(GOOD.upper().replace("?", "!"), GOOD))
        self.assertTrue(guide.copied("What about this good question?", "this good question"))
        self.assertFalse(guide.copied("Which inequality limits the purchase price?", GOOD))
        self.assertFalse(guide.copied("What have you tried?", ""))

    def test_fallbacks(self):
        for _, probe in logic.PROBES:
            self.assertTrue(logic.safe(probe))
        self.assertIn("original condition", logic.fallback("analogous fractions"))
        self.assertIn("inputs", logic.fallback(r"\log_2 x=1"))
        self.assertIn("outcomes", logic.fallback(r"choose \frac{n}{r}"))

    def test_preserve_safe_slots(self):
        unsafe = GOOD.replace("Could the remainder", "Could the remainder of 12")
        clean = logic.finish("minimum purchase", (rec(),rec()), rec(unsafe), count)
        self.assertEqual(clean["replaced_slots"], [1])
        self.assertTrue(clean["fallback"] and clean["unresolved"])
        self.assertIn("purchase price",clean["text"])
        self.assertNotIn("12",clean["text"])
        self.assertIn("unattainable",clean["text"])

    def test_guide_cap(self):
        long = GOOD.replace("the purchase price", "the purchase price " * 100)
        out = logic.finish("stem", (rec(),rec()), rec(long), count)
        self.assertEqual(out["replaced_slots"],[0])
        self.assertLessEqual(out["tokens"],96)

    def test_commitment(self):
        entry = logic.finish("stem", (rec(),rec()), rec(GOOD), count)
        self.assertFalse(entry["fallback"] or entry["unresolved"])
        self.assertEqual(entry["text"],GOOD)
        self.assertNotIn("text",entry["evidence"][0])
        public = [{"idx":1, "problem":"stem"}]
        self.assertEqual(guide.validate_cache({"1":entry},public),{1:GOOD})
        for k,v in (("stem_sha256","wrong"), ("sha256","wrong"), ("tokens",97), ("text","")):
            with self.assertRaises(ValueError):
                guide.validate_cache({"1":dict(entry,**{k:v})},public)

    def test_release(self):
        guide.check_release(411, 29110, 420)
        for loaded, after in ((12000,400), (29110, 29110), (29110, 1000)):
            with self.assertRaises(ValueError):
                guide.check_release(400, loaded, after)


class Continuation(unittest.TestCase):
    def test_no_recomputation_path(self):
        self.assertFalse(hasattr(guide, "prepare"))
        self.assertFalse(hasattr(worker, "setup"))
        self.assertFalse(hasattr(worker, "run"))
        self.assertEqual(guide.CACHE.name, "guides_14b.json")
        self.assertNotEqual(guide.SELF,guide.CACHE)

    def test_evidence_bounds(self):
        evidence = [dict(role=role,seed=j,slot=0,batch=16,width=999,input_tokens=998,
                         output_tokens=cap) for j,(role,cap) in enumerate(
                            zip(("solve","challenge","guide"),(1024,1024,96)))]
        row = dict(evidence=evidence, rejections={"1":"short"}, replaced_slots=[1])
        guide.validate_evidence({"23":row})
        for index,change in ((1,dict(seed=0)),(2,dict(output_tokens=97)),
                             (0,dict(slot=16)),(1,dict(text="solution"))):
            with patch.dict(evidence[index],**change), self.assertRaises(ValueError):
                guide.validate_evidence({"23":row})
        with patch.dict(row,replaced_slots=[]), self.assertRaises(ValueError):
            guide.validate_evidence({"23":row})

    def test_panel_and_self_assignment(self):
        rows=[dict(idx=i,problem=f"Stem {i}") for i in range(120)]
        for order in (list(range(60)), list(reversed(range(60)))):
            sources = dict(indices=list(range(120)),s_indices=order)
            with patch.object(guide,"read",side_effect=[rows,sources]):
                if order[0]==0:
                    self.assertEqual(guide.public(),rows)
                else:
                    with self.assertRaises(ValueError):
                        guide.public()

    def test_s_only(self):
        with self.assertRaises(ValueError):
            worker.synthesize(None,None,[dict(idx=i,problem="x") for i in range(120)],[])
        with self.assertRaises(ValueError):
            worker.synthesize(None,None,[dict(idx=i,problem="x",answer="y") for i in range(60)],[])

    def test_e_never_reads_guides(self):
        with patch.object(guide,"read_guides",side_effect=AssertionError), \
             patch.object(guide,"read_self",side_effect=AssertionError):
            rows=[dict(idx=5,problem="area")]
            self.assertEqual(guide.assigned("E",rows)[5],dict(N=None,B=None,R=logic.fallback("area")))

    def test_tr_owner_notes(self):
        rows=[dict(idx=i,problem=f"Stem {i}") for i in range(120)]
        with patch.object(guide,"read_guides",return_value={i:f"C-{i}" for i in range(120)}), \
             patch.object(guide,"read_self",return_value={i:f"S-{i}" for i in range(60)}):
            notes=guide.assigned("TR",rows)
        for i in range(120):
            self.assertEqual(notes[i]["C"],f"C-{i}")
            self.assertEqual(notes[i].get("S"),f"S-{i}" if i<60 else None)
