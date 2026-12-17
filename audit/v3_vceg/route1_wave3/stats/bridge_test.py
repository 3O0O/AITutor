"""Self-contained tests using only synthetic families. Run with python3 -B stats/bridge_test.py."""
import hashlib
import io
import json
import math
import random
import unittest
from unittest.mock import patch

import bridge as b


def fixture():
    rows = []
    for i in range(b.N):
        arms = {}
        for a, math_code, repair, l, p in zip(b.ARMS, "SEN", "DMU", (1, -1, 0), (.5, .5, 0)):
            grades = [dict(student="E", math=math_code, repair=repair) for _ in range(2)]
            arms[a] = dict(raters=grades, L=l, P=p, long=0.0)
        pairs = {pair: {s: [win, win] for s in b.SYSTEMS}
                 for pair, win in zip(b.PAIRS, "AAC")}
        pairs["AB"]["I1"] = ["A", "B"]
        pairs["AC"]["I1"] = ["?", "C"]
        pairs["BC"]["I1"] = ["?", "?"]
        rows.append(dict(id="synthetic-%d" % i, arms=arms, pairs=pairs))
    return rows


def varied_fixture():
    rows = fixture()
    rng = random.Random(11991)
    for r in rows:
        for a in b.ARMS:
            for grade in r["arms"][a]["raters"]:
                grade.update(math=rng.choice("SSSEEN"), repair=rng.choice("DWMFU"))
            for key in b.OUTCOMES:
                r["arms"][a][key] = rng.randint(-8, 8) / 8
        for p in b.PAIRS:
            for s in b.SYSTEMS:
                x = rng.choice(p)
                r["pairs"][p][s] = [x, x if rng.random() < .65 else rng.choice(p + "?")]
    return rows


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stats = b.analyze(fixture(), reps=101)
        cls.native = cls.stats["systems"]["native"]
        cls.no_choice = cls.stats["systems"]["I1"]

    def test_se_and_sensitivities(self):
        targets = self.native["targets"]
        self.assertEqual(targets["SE"]["all"]["correct"], 64)
        self.assertEqual(targets["SNE"]["all"]["correct"], 128)
        self.assertEqual(targets["repair"]["all"]["correct"], 64)
        self.assertEqual(targets["R1"], targets["SE"])
        self.assertEqual(targets["R2"], targets["SE"])
        self.assertIsNone(targets["SE"]["AC"]["strict"])
        self.assertIsNone(targets["SE"]["AC"]["strict_ci"])
        self.assertTrue(targets["SE"]["AC"]["insufficient"])
        self.assertFalse(targets["SE"]["AB"]["insufficient"])
        arms = fixture()[0]["arms"]
        arms["A"]["raters"][1].update(math="N", repair="W")
        arms["B"]["raters"][1].update(repair="F")
        self.assertIsNone(b.reference(arms, "SE")["AB"])
        for t in ("SNE", "R1", "repair"):
            self.assertEqual(b.reference(arms, t)["AB"], "A")
        self.assertIsNone(b.reference(arms, "R2")["AB"])
        arms["A"]["raters"][1].update(math="U", repair="U")
        for t in ("SE", "SNE", "R2", "repair"):
            self.assertIsNone(b.reference(arms, t)["AB"])

    def test_conflict_missing_fallback(self):
        d = self.no_choice["decisions"]["all"]
        self.assertEqual([d[k] for k in ("valid", "conflict", "one_missing", "both_missing")],
                         [0, 64, 64, 64])
        self.assertEqual(self.no_choice["ranking"], "A=B=C")
        self.assertEqual(self.no_choice["scores"], dict(A=.5, B=.5, C=.5))
        t = self.no_choice["targets"]["L"]["all"]
        self.assertEqual((t["strict"], t["coverage"], t["conditional"]), (0, 0, None))
        self.assertEqual(t["strict_ci"], [0, 0])
        self.assertIsNone(t["conditional_ci"])
        outcome = self.no_choice["outcomes"]["L"]
        self.assertEqual(outcome["lift_ci"], [0, 0])
        self.assertEqual(outcome["global_correct"], 0)
        self.assertEqual(outcome["global_eligible"], 3)
        self.assertEqual(outcome["random"], outcome["policy"])

    def test_ranking_policy_ties(self):
        self.assertEqual(self.native["ranking"], "A>C>B")
        self.assertEqual(self.native["scores"], dict(A=1, B=0, C=.5))
        self.assertEqual(self.stats["outcomes"]["P"]["ranking"], "A=B>C")
        t = self.native["targets"]["P"]["all"]
        self.assertEqual((t["correct"], t["eligible"], t["excluded"]), (64, 128, 64))
        self.assertEqual(t["conditional"], .5)
        o = self.native["outcomes"]
        self.assertEqual((o["P"]["global_correct"], o["P"]["global_eligible"]), (1, 2))
        self.assertEqual(o["long"]["global_eligible"], 0)
        self.assertEqual(o["L"]["n"], 192)
        self.assertAlmostEqual(o["L"]["lift"], 2 / 3)
        self.assertAlmostEqual(o["L"]["by_pair"]["AB"]["lift"], 1)
        self.assertAlmostEqual(o["P"]["random"], 1 / 3)
        self.assertAlmostEqual(o["P"]["lift"], 0)
        self.assertEqual(b.exact_value(1 / 3) + b.exact_value(1 / 6), b.exact_value(.5))

    def test_policy_includes_failed_decisions_and_ties(self):
        rows = fixture()
        choices = [dict(AB=("A", "valid"), AC=(None, "conflict"), BC=(None, "both_missing"))
                   for _ in rows]
        rows[0]["arms"]["B"]["L"] = 1
        result = b.policy(rows, choices, "L", "all", b.Blocks(12))
        self.assertAlmostEqual(result["lift"], 63 / 192)
        self.assertAlmostEqual(result["policy"] - result["random"], 63 / 192)

    def test_rater_denominators(self):
        r = self.stats["raters"]
        self.assertEqual(r["student"]["n"], 64)
        self.assertEqual(r["math"]["n"], 192)
        self.assertEqual(r["math"]["kappa"], 1)
        self.assertIsNone(r["student"]["kappa"])
        self.assertEqual(r["repair"]["n"], 192)
        rows = fixture()
        for row in rows:
            for arm in row["arms"].values():
                arm["raters"][1].update(student="I", repair="X")
            self.assertIsNone(b.reference(row["arms"], "repair")["AB"])
        b.validate(rows)
        result = b.agreement(rows, "repair", b.ARMS, b.Blocks(10))
        self.assertEqual(result["n"], 0)
        self.assertIsNone(result["agreement"])
        self.assertIsNone(result["kappa"])
        self.assertEqual(b.kappa(4, 2, 8), 0)
        self.assertEqual(b.kappa(4, 0, 8), -1)

    def test_bootstrap_keeps_families_intact_and_excludes_undefined_draws(self):
        # Family 0 has two correct comparisons, family 1 has one wrong.
        # A few bootstrap samples will have neither family.
        refs = [dict(AB=None, AC=None, BC=None) for _ in range(b.N)]
        refs[0].update(AB="A", AC="A")
        refs[1].update(AB="B")
        choices = [{p: (p[0], "valid") for p in b.PAIRS} for _ in range(b.N)]
        blocks = b.Blocks(500)
        t = b.concordance(choices, refs, "SE", "all", blocks)
        self.assertEqual((t["families"], t["eligible"], t["correct"]), (2, 3, 2))
        self.assertTrue(t["insufficient"])
        rng = random.Random(17032026)
        expected = []
        for _ in range(500):
            draw = rng.choices(range(64), k=64)
            d = 2 * draw.count(0) + draw.count(1)
            if d:
                expected.append(2 * draw.count(0) / d)
        self.assertLess(len(expected), 500)
        self.assertEqual(t["strict_ci_n"], len(expected))
        self.assertEqual(t["strict_ci"], b.interval(expected)[0])
        self.assertEqual(t["strict_ci"], t["conditional_ci"])
        for count, multi, flag in ((19, 19, True), (20, 9, True), (20, 10, False)):
            refs = [dict(AB="A" if i < count else None, AC="A" if i < multi else None, BC=None)
                    for i in range(b.N)]
            self.assertEqual(b.concordance(choices, refs, "SE", "all", blocks)["insufficient"], flag)

    def test_rejects_bad_joins(self):
        for mutate in (lambda x: x.pop(),
                       lambda x: x[0].update(id=x[1]["id"]),
                       lambda x: x[0]["arms"]["C"].update(P=math.nan),
                       lambda x: x[0]["pairs"]["AB"].update(I1=["A", "C"]),
                       lambda x: x[0]["pairs"]["AB"].pop("J4"),
                       lambda x: x[0]["arms"]["B"]["raters"][1].update(student="C", repair="X"),
                       lambda x: x[0]["arms"]["C"]["raters"][0].update(repair="X")):
            rows = fixture()
            mutate(rows)
            with self.assertRaises(ValueError):
                b.validate(rows)
        with self.assertRaises(ValueError):
            json.loads('{"AB": 1, "AB": 2}', object_pairs_hook=b.unique_keys)

    def test_cli_in_memory(self):
        class Output(io.StringIO):
            def close(self):
                self.contents = self.getvalue()
                super().close()

        payload = json.dumps(fixture()).encode()
        outputs = [Output(), Output()]
        analyze = b.analyze
        with patch("sys.argv", ["bridge.py", "synthetic", "out.json", "out.md"]), \
             patch.object(b.Path, "resolve", lambda path: path), \
             patch.object(b.Path, "exists", return_value=False), \
             patch.object(b.Path, "read_bytes", return_value=payload) as read, \
             patch.object(b.Path, "open", side_effect=outputs), \
             patch.object(b, "analyze", lambda rows: analyze(rows, reps=45)):
            b.main()
        read.assert_called_once()
        encoded, document = [x.contents for x in outputs]
        result = json.loads(encoded)
        digest = hashlib.sha256(payload).hexdigest()
        self.assertEqual(result["join_sha256"], digest)
        self.assertIn(digest, document)
        self.assertIn("不可判", document)
        self.assertIn("证据不足", document)
        self.assertIn("95%", document)
        self.assertNotIn("None", document)
        self.assertEqual(result["bootstrap"]["reps"], 45)
        self.assertEqual(set(result["systems"]), set(b.SYSTEMS))

    def test_deterministic_and_serializable(self):
        rows = varied_fixture()
        one = b.analyze(rows, reps=40)
        two = b.analyze(rows, reps=40)
        self.assertEqual(one, two)
        json.dumps(one, allow_nan=False)
        for system in one["systems"].values():
            self.assertEqual(sum(system["scores"].values()), 1.5)
            for t in b.TARGETS:
                v = system["targets"][t]["all"]
                self.assertEqual(v["eligible"], v["valid"] + v["one_missing"] +
                                 v["both_missing"] + v["conflict"])
                self.assertEqual(v["correct"] + v["wrong"], v["valid"])
                if v["conditional"] is not None:
                    self.assertAlmostEqual(v["strict"], v["coverage"] * v["conditional"])


if __name__ == "__main__":
    unittest.main()
