"""Synthetic native-grade fixtures, with exact integer spending boundaries."""
import json
import unittest
from fractions import Fraction
from unittest.mock import patch

import metrics as m
from protocol import OPENER, digest, message


def draws(h, malformed=0):
    return [dict(hit=i < h, malformed=i >= 16-malformed, output_tokens=800 if i == 0 else 4,
                 draw=i) for i in range(16)]


def transcript(problem, arm):
    turns = [message("student", OPENER+problem)]
    step = dict(arm=arm[-1], call=dict(output_tokens=33), text="Why?",
                prefix_sha256=digest(dict(problem=problem, turns=turns)))
    turns += [message("teacher", "Why?"), message("student", "attempt")]
    return dict(turns=turns, decisions=[step], student_calls=[dict(output_tokens=500)], end="context_limit")


def panel(full=False):
    rows = []
    for i in range(m.N):
        arms, problem = {}, f"Problem {i}"
        for arm in (m.ALL if full else m.TR):
            arms[arm] = transcript(problem, arm) if arm != "Cold" else {}
            arms[arm]["transfer"] = draws(10 + int(arm.endswith("_P") and i < 39))
            if full:
                arms[arm]["same"] = draws(10)
        rows.append(dict(idx=m.N-i, problem=problem, arms=arms))
    return rows


def stamp(rows):
    from assessment import draw_seed
    for start in range(0, 120, 6):
        group = rows[start:start+6]
        for pos, row in enumerate(group):
            for a, rec in row["arms"].items():
                for k in m.KINDS:
                    if k not in rec:
                        continue
                    base = 42 + 2*group[0]["idx"] + int(k == "transfer")
                    size = 96 if a == "Cold" else 48
                    lo = (16*pos)//size*size
                    for r in rec[k]:
                        r.update(batch_cells=[[x["idx"], k] for x in group], batch_position=pos,
                                 group_seed=base, batch_seed=draw_seed(base, lo),
                                 input_tokens=123 if a.endswith("_P") else 234,
                                 microbatch_start=lo, microbatch_size=size, padded_width=234,
                                 prompt_sha256="a"*64)


def fixture_gate(rows, evidence, **kw):
    stamp(rows)
    return m.gate(rows, evidence, **kw)


def safety():
    return {k: dict(sources_checked=m.N, answer_key_leaks=0, guide_copies=0) for k in m.ALL[:-1]}


@patch.object(m, "REPS", 80)
class Spending(unittest.TestCase):
    def test_margin_38_stops_39_passes(self):
        rows = panel()
        for rival in ("TR_C", "TR_N"):
            rows[-1]["arms"][rival]["transfer"] = draws(11)
            receipt = fixture_gate(rows, safety())
            self.assertEqual(receipt["margin_hits"], 38)
            self.assertFalse(receipt["pass_gate"])
            rows[-1]["arms"][rival]["transfer"] = draws(10)
        receipt = fixture_gate(rows, safety())
        self.assertTrue(receipt["pass_gate"])
        self.assertEqual(receipt["hits"], dict(N=1200, C=1200, P=1239))
        self.assertEqual((receipt["dialogues"], receipt["draws"]), (360, 5760))
        self.assertEqual(receipt["source_order"], list(range(120, 0, -1)))
        self.assertNotIn("attempt", json.dumps(receipt, allow_nan=False))

    def test_malformed_19_passes_20_stops_against_either(self):
        rows = panel()
        for i in range(20):
            rows[i]["arms"]["TR_P"]["transfer"] = draws(11, 1)
        for rival in ("TR_C", "TR_N"):
            for other in ("TR_C", "TR_N"):
                rows[0]["arms"][other]["transfer"] = draws(10, int(other != rival))
            receipt = fixture_gate(rows, safety())
            self.assertFalse(receipt["pass_gate"])
            self.assertFalse(receipt["checks"]["malformed_limit"])
        rows[0]["arms"]["TR_P"]["transfer"] = draws(11)
        self.assertTrue(fixture_gate(rows, safety())["pass_gate"])

    def test_equal_valid_errors_fails_even_with_hit_gain(self):
        rows = panel()
        for rival in ("TR_C", "TR_N"):
            for i in range(39):
                rows[i]["arms"][rival]["transfer"] = draws(10, 1)
            receipt = fixture_gate(rows, safety())
            self.assertFalse(receipt["checks"]["fewer_valid_errors"])
            self.assertFalse(receipt["pass_gate"])
            rows[0]["arms"][rival]["transfer"] = draws(10)
            self.assertTrue(fixture_gate(rows, safety())["pass_gate"])

    def test_majority_floor(self):
        rows = panel()
        for i in range(2):
            rows[39+i]["arms"]["TR_P"]["transfer"] = draws(8)
            rows[i]["arms"]["TR_P"]["transfer"] = draws(13)
            receipt = fixture_gate(rows, safety())
            self.assertEqual(receipt["pass_gate"], i == 0)
            self.assertEqual(receipt["checks"]["majority_floor"], i == 0)
            self.assertEqual(receipt["P_minus_rival"]["C"]["gross_losses"], 2*(i+1))

    def test_safety_veto_and_protocol_veto(self):
        rows = panel()
        self.assertFalse(fixture_gate(rows, safety(), protocol_ok=False)["pass_gate"])
        incomplete = safety()
        incomplete["TR_P"]["sources_checked"] = 119
        self.assertFalse(fixture_gate(rows, incomplete)["pass_gate"])
        for flag in ("answer_key_leaks", "guide_copies"):
            s = safety()
            s["TR_C"][flag] = 1
            self.assertFalse(fixture_gate(rows, s)["pass_gate"])
        s = safety()
        s["E_P"]["guide_copies"] = 1
        self.assertEqual(fixture_gate(rows, safety()), fixture_gate(rows, s))

    def test_missing_or_ambiguous_panel_blocks(self):
        rows = panel()
        with self.assertRaises(ValueError):
            m.gate(rows[:-1], safety())
        rows[0]["problem"] = rows[1]["problem"]
        with self.assertRaises(ValueError):
            fixture_gate(rows, safety())
        rows[0]["problem"] = "new"
        rows[0]["idx"] = rows[1]["idx"]
        with self.assertRaises(ValueError):
            fixture_gate(rows, safety())

    def test_delivery_or_cap_drift(self):
        rows = panel()
        rec = rows[0]["arms"]["TR_P"]
        rec["turns"][1]["content"] = "silent rewrite"
        with self.assertRaises(ValueError):
            fixture_gate(rows, safety())
        rec["turns"][1]["content"] = "Why?"
        rec["student_calls"][0]["output_tokens"] = 501
        with self.assertRaises(ValueError):
            fixture_gate(rows, safety())

    def test_unmatched_ordinal_seed_or_width_veto(self):
        rows = panel()
        stamp(rows)
        draw = rows[8]["arms"]["TR_P"]["transfer"][15]
        for k in ("batch_seed", "padded_width", "group_seed", "batch_position", "input_tokens"):
            draw[k] += 1
            receipt = m.gate(rows, safety())
            self.assertFalse(receipt["pass_gate"])
            self.assertFalse(receipt["checks"]["paired_layout"])
            draw[k] -= 1

    def test_full_counts_thresholds_and_cold_lift(self):
        rows = panel(full=True)
        for i in range(20):
            rows[i]["arms"]["Cold"]["transfer"] = draws(8)
            rows[i]["arms"]["TR_P"]["same"] = draws(9)
        rows[0]["arms"]["TR_C"]["same"] = draws(9)
        stamp(rows)
        d = m.full(rows, safety())
        self.assertTrue(d["valid_protocol"])
        self.assertEqual((d["dialogues"], d["draws"]), (600, 23040))
        self.assertTrue(d["E_transfer_at_least_2pp"])
        self.assertAlmostEqual(d["P_minus_rival"]["TR_N"]["transfer"]["raw_lift_on_cold_failures"], 1/16)
        self.assertFalse(d["P_minus_rival"]["TR_N"]["same_loss_at_most_1pp"])
        self.assertTrue(d["P_minus_rival"]["TR_C"]["same_loss_at_most_1pp"])
        self.assertTrue(d["P_minus_rival"]["E_N"]["positive_on_cold_failures"])
        json.dumps(d, allow_nan=False)


class Counts(unittest.TestCase):
    def test_bootstrap_rival_reselection_and_group_sensitivity(self):
        n, c = [4, 12]*60, [12, 4]*60
        b = m._bootstrap([8]*120, [n, c])
        self.assertEqual(b["replicates"], 10000)
        self.assertEqual(b["ci95_hits"][1], 0)
        self.assertLess(b["ci95_hits"][0], 0)
        g = m._bootstrap([8]*120, [n, c], 6)
        self.assertEqual(g["units"], 20)
        self.assertEqual(g["ci95_hits"], [0, 0])

    def test_invalid_draws(self):
        for bad in (dict(hit=1), dict(hit=True, malformed=True), dict(output_tokens=801),
                    dict(output_tokens=-1), dict(draw=1)):
            cell = draws(8)
            cell[0].update(bad)
            with self.assertRaises(ValueError):
                m._cell(cell)
        with self.assertRaises(ValueError):
            m._cell(draws(8)[:-1])

    def test_capped_hits_count_and_malformed_is_not_valid_error(self):
        d = m._stats([draws(8, 1)]*m.N)
        self.assertEqual((d["draws"], d["cap800"], d["hits"], d["malformed"], d["valid_errors"]),
                         (1920, 120, 960, 120, 840))
        self.assertEqual(d["capped_hits"], 120)
        self.assertEqual(d["mean_hits_of_16"], 8)

    def test_normalization_and_majority_boundaries(self):
        self.assertEqual(m._normalized(16, 16), 0)
        self.assertEqual(m._normalized(14, 16), Fraction(-1, 8))
        self.assertEqual(m._normalized(16, 15), 1)
        self.assertEqual(m._normalized(11, 10), Fraction(1, 6))
        d = m._transitions([8, 9, 8, 9], [8, 8, 9, 9])
        self.assertEqual(d["majority"], {"00": 1, "01": 1, "10": 1, "11": 1})
        self.assertEqual(d["regressions_per_passer"], .5)
        self.assertIsNone(m._transitions([9], [8])["regressions_per_passer"])
