"""Synthetic fixtures only. No GPU, data files, or cached scores."""
import json
import unittest
from fractions import Fraction

import metrics as m


def draws(h):
    return [dict(hit=i < h, malformed=(i == 15 and h < 16), output_tokens=800 if i == 0 else 4,
                 draw=i) for i in range(16)]


def dialogue(action, n=3):
    turns = [dict(role="student", content="request")]
    decisions = []
    for i in range(n):
        a = action[i] if isinstance(action, list) else action
        p = dict(native=None, fallback=0, preserve=2, intervene=-2)[a]
        d = dict(action=a, a=f"A{i}", b=f"B{i}", ab=p, ba=-p if p is not None else None)
        decisions.append(d)
        turns.append(dict(role="teacher", content=d["b" if a == "intervene" else "a"]))
        if i < n-1:
            turns.append(dict(role="student", content=f"attempt {i}"))
    return dict(turns=turns, decisions=decisions)


def panel(full=False):
    rows = []
    for i in range(96):
        arms = {}
        for arm in (m.ALL if full else m.TR):
            action = "native" if arm.endswith("_N") else ("preserve" if i % 2 else "intervene")
            arms[arm] = dialogue(action) if arm != "Cold" else {}
            arms[arm]["transfer"] = draws(8)
            if full:
                arms[arm]["same"] = draws(8)
        rows.append(dict(idx=i, problem=f"Problem {i}", arms=arms))
    return rows


class Spending(unittest.TestCase):
    def test_margin_30_stops_31_passes(self):
        rows = panel()
        for i in range(31):
            rows[i]["arms"]["TR_F"]["transfer"] = draws(9)
        for rival in ("TR_G", "TR_N"):
            rows[-1]["arms"][rival]["transfer"] = draws(9)
            receipt = m.gate(rows)
            self.assertEqual(receipt["margin_hits"], 30)
            self.assertFalse(receipt["pass_gate"])
            rows[-1]["arms"][rival]["transfer"] = draws(8)
        receipt = m.gate(rows)
        self.assertTrue(receipt["pass_gate"])
        self.assertEqual(receipt["hits"], dict(N=768, G=768, F=799))
        self.assertEqual((receipt["dialogues"], receipt["draws"]), (288, 4608))
        self.assertNotIn("attempt 1", json.dumps(receipt, allow_nan=False))

    def test_max_after_paired_resampling(self):
        # Every draw below ties F to each rival in expectation. Reselecting
        # the best total makes the upper endpoint exactly zero, never positive.
        n = [4, 12]*48
        g = [12, 4]*48
        b = m._bootstrap([8]*96, [n, g])
        self.assertEqual(b["ci95_hits"][1], 0)
        self.assertLess(b["ci95_hits"][0], 0)
        self.assertGreater(b["ci95_hits"][0], -384)
        self.assertEqual(m._bootstrap(g, [g])["ci95_hits"], [0, 0])

    def test_invalid_panel(self):
        rows = panel()
        with self.assertRaises(ValueError):
            m.gate(rows[:-1])
        rows[0]["problem"] = rows[1]["problem"]
        with self.assertRaises(ValueError):
            m.gate(rows)
        rows[0]["problem"] = "new"
        rows[0]["idx"] = 1
        with self.assertRaises(ValueError):
            m.gate(rows)

    def test_invalid_draws(self):
        for bad in (dict(hit=1), dict(hit=True, malformed=True), dict(output_tokens=801),
                    dict(output_tokens=-1), dict(draw=1)):
            cell = draws(8)
            cell[0].update(bad)
            with self.assertRaises(ValueError):
                m._cell(cell)
        with self.assertRaises(ValueError):
            m._cell(draws(8)[:-1])

    def test_capped_hits_retained_and_malformed_separate(self):
        d = m._stats([draws(8)]*96)
        self.assertEqual((d["draws"], d["cap800"], d["hits"], d["malformed"], d["valid_errors"]),
                         (1536, 96, 768, 96, 672))
        self.assertEqual(d["mean_hits_of_16"], 8)

    def test_native_normalization_boundaries(self):
        self.assertEqual(m._normalized(16, 16), 0)
        self.assertEqual(m._normalized(14, 16), Fraction(-1, 8))
        self.assertEqual(m._normalized(16, 15), 1)
        self.assertEqual(m._normalized(11, 10), Fraction(1, 6))

    def test_majority_boundaries(self):
        d = m._transitions([8, 9, 8, 9], [8, 8, 9, 9])
        self.assertEqual(d["majority"], {"00": 1, "01": 1, "10": 1, "11": 1})
        self.assertEqual(d["regressions_per_passer"], .5)
        self.assertIsNone(m._transitions([9], [8])["regressions_per_passer"])

    def test_full_denominator_and_safety_contrasts(self):
        rows = panel(full=True)
        for i in range(16):
            rows[i]["arms"]["TR_F"]["same"] = draws(7)
            rows[i]["arms"]["E_F"]["transfer"] = draws(9)
        rows[15]["arms"]["TR_G"]["same"] = draws(7)
        d = m.full(rows)
        self.assertEqual((d["dialogues"], d["draws"]), (480, 18432))
        self.assertEqual(d["arms"]["E_F"]["transfer"]["normalized_exact"], "1/48")
        self.assertFalse(d["F_minus_rival"]["TR_N"]["same_loss_at_most_1pp"])
        self.assertTrue(d["F_minus_rival"]["TR_G"]["same_loss_at_most_1pp"])
        self.assertTrue(d["F_minus_rival"]["E_N"]["transfer_positive"])
        json.dumps(d, allow_nan=False)


class DecisionCoverage(unittest.TestCase):
    def test_both_80pct_thresholds(self):
        rows = panel()
        for i, row in enumerate(rows):
            count = 4 if i < 77 else 3
            actions = ["preserve"]*count + ["fallback"]*(5-count)
            row["arms"]["TR_F"] = dialogue(actions, 5)
        stats = m._dialogues(rows, "TR_F")
        self.assertEqual(stats["structurally_covered_dialogues"], 77)
        self.assertEqual(stats["after_opener"]["teacher_turns"], 96*4)
        self.assertTrue(stats["structural_80pct_both_levels"])
        self.assertIsNone(stats["blind_verified_rate"])
        rows[0]["arms"]["TR_F"] = dialogue("fallback")
        self.assertFalse(m._dialogues(rows, "TR_F")["structural_80pct_both_levels"])

    def test_genuine_choice_required(self):
        d = dict(a="Hi<end_of_conversation>", b=" Why? ", action="preserve", ab=1, ba=-2)
        self.assertTrue(m._eligible(d, "question", "Hi"))
        self.assertFalse(m._eligible({**d, "b": " Hi "}, "question", "Hi"))
        self.assertFalse(m._eligible(d, "", "Hi"))
        self.assertFalse(m._eligible({**d, "action": "fallback"}, "question", "Hi"))
        self.assertFalse(m._eligible({**d, "action": "native"}, "question", "Hi"))

    def test_broken_selector_trace(self):
        d = dict(a="A", b="B", action="intervene", ab=-.1, ba=.5)
        for bad in (dict(ab=None), dict(ab=0), dict(ba=-.1), dict(ab=float("nan"))):
            with self.assertRaises(ValueError):
                m._eligible({**d, **bad}, "x", "B")
        with self.assertRaises(ValueError):
            m._eligible(d, "x", "A")


class Review(unittest.TestCase):
    def test_balanced_blinding_and_no_future_turns(self):
        rows = panel(full=True)
        for r in rows:
            for arm in ("TR_F", "E_F"):
                rec = r["arms"][arm]
                rec["turns"].append(dict(role="student", content="future"))
                rec["turns"][2]["private"] = "never"
        blind, sealed = m.packet(rows)
        self.assertEqual(sealed["distinct_sources"], 32)
        self.assertEqual(sorted(sealed["strata"].values()), [8]*4)
        for secret in ("future", "never", "action", "idx", "TR_F", "E_F"):
            self.assertNotIn(secret, json.dumps(blind))
        for key in sealed["keys"]:
            for name, n in (("full", 5), ("ablated", 1)):
                case = blind[name][key[name]["case"]-1]
                self.assertEqual(len(case["turns"]), n)
                self.assertEqual(case["problem"], rows[key["idx"]]["problem"])
                self.assertEqual(case["candidates"], [s.upper()+"2" for s in key[name]["order"]])
                self.assertEqual(case["turns"][-1]["content"], "attempt 1")
            self.assertEqual(key["next_student_offset"], 6)

    def test_no_reselection_on_outcomes(self):
        rows = panel()
        result = m.packet(rows)
        for r in rows:
            r["arms"]["TR_F"]["transfer"] = draws(0)
        self.assertEqual(result, m.packet(rows[::-1]))

    def test_canned_opening_not_earlier_work(self):
        rows = panel()
        for r in rows:
            r["arms"]["TR_F"] = dialogue("intervene", 2)
        blind, sealed = m.packet(rows)
        self.assertEqual(blind["full"], [])
        self.assertEqual(sealed["shortfall"], 32)

    def test_abstentions_only_fill_a_shortfall(self):
        rows = panel()
        for r in rows[10:]:
            r["arms"]["TR_F"] = dialogue("fallback")
        _, sealed = m.packet(rows)
        self.assertEqual(sealed["count"], 32)
        self.assertEqual(sealed["strata"]["TR_F_fallback"], 22)
        self.assertEqual(m._dialogues(rows, "TR_F")["structurally_covered_dialogues"], 10)
