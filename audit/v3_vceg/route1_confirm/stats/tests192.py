"""Synthetic invariants only. Run with python3 -B tests192.py."""
import json
import unittest
from unittest.mock import patch
import numpy as np
import decision192 as d


def fixture():
    def family(i):
        scores = dict(A=.75, B=.25, C=.5, R=.125, X=1.)
        return dict(id=str(i), domain=str(i % 4), component=str(i % 149),
                    shard=str(i // 8), math=dict(A="SS", B="EE", C="SN"),
                    picks=dict(AB="A", AC="?", BC="B"),
                    **{key: scores.copy() for key in d.ROOMS})
    return [family(i) for i in range(192)]


class Tests(unittest.TestCase):
    def test_weights(self):
        groups, vec = d.family_values(fixture())
        room = groups["all"]["closed"]["means"]
        self.assertAlmostEqual(room["J4"], 1.625 / 3)
        self.assertAlmostEqual(room["ACB"], 2 / 3)
        self.assertAlmostEqual(room["CBA"], 1.25 / 3)
        self.assertAlmostEqual(room["random"], .5)
        self.assertAlmostEqual(room["R"], .125)
        self.assertAlmostEqual(room["permuted"], room["J4"])
        np.testing.assert_allclose(vec["AB", "closed", "CBA"], .5)
        self.assertEqual(groups["all"]["math"]["eligible"], 192)
        self.assertAlmostEqual(groups["all"]["math"]["coverage"], 1 / 3)
        self.assertEqual(groups["all"]["math"]["conditional"]["J4"], 1.)
        np.testing.assert_allclose(vec["all", "math", "CBA"], 1 / 3)
        np.testing.assert_allclose(vec["all", "math", "ACB"], 0.)

    def test_missing(self):
        rows = fixture()
        for r in rows:
            r["picks"] = {p: "?" for p in d.PAIRS}
            r["math"] = dict(A="SE", B="EE", C="UU")
        groups, vec = d.family_values(rows)
        self.assertIsNone(groups["all"]["math"]["conditional"]["J4"])
        for key in vec:
            if key[1] == "math" or key[2] == "random":
                np.testing.assert_allclose(vec[key], 0)

    def test_shards(self):
        rows = fixture()
        for i, r in enumerate(rows):
            a = int(i % 8 == 0 if i < 96 else i % 8 != 0)
            r["picks"]["AB"] = "A" if a else "B"
            r["closed"].update(A=a, B=1 - a)
        groups, _ = d.family_values(rows)
        means = groups["AB"]["closed"]["means"]
        self.assertEqual(means["J4"], 1)
        self.assertEqual(means["permuted"], 50 / 64)

    def test_bootstrap(self):
        rows = fixture()
        # Identity columns expose every family's bootstrap mass.
        for mode in (False, True):
            draws, rejected = d.bootstrap(rows, np.eye(192), mode, 5)
            self.assertEqual(rejected, 0)
            np.testing.assert_allclose(draws.reshape(5, 48, 4).sum(axis=1), .25)
            rng = np.random.Generator(np.random.PCG64(20261217 + int(mode)))
            for mass in draws:
                if mode:
                    sample = rng.integers(149, size=149)
                    counts = [list(sample).count(i % 149) for i in range(192)]
                else:
                    sample = rng.integers(48, size=(4, 48))
                    counts = [list(sample[i % 4]).count(i // 4) for i in range(192)]
                expected = [c / (4 * sum(counts[i % 4::4])) for i, c in enumerate(counts)]
                np.testing.assert_allclose(mass, expected)

    def test_intervals(self):
        out = d.bounds(np.arange(101.), np.arange(101.) + 3, .05)
        self.assertEqual(out["envelope"], [2.5, 100.5])
        with patch.object(d, "REPS", 64):
            result = d.analyze(fixture())
        json.dumps(result, allow_nan=False)
        g = result["groups"]
        tests = {(scope, target, policy) for scope in g for target in g[scope]
                 for policy, c in g[scope][target]["contrasts"].items() if "bonf3" in c}
        self.assertEqual(tests, d.PRIMARY)

    def test_threshold(self):
        with patch.object(d, "REPS", 8):
            g = d.analyze(fixture())["groups"]
        main = g["all"]["closed"]["contrasts"]["ACB"]
        math = g["all"]["math"]["contrasts"]["ACB"]
        main.update(estimate=.03, bonf3=dict(envelope=[.001, .04]))
        self.assertEqual(d.decide(g)["verdict"], "Go")
        main["bonf3"]["envelope"][0] = 0
        self.assertEqual(d.decide(g)["verdict"], "Stop")
        main.update(estimate=.01, bonf3=dict(envelope=[0, .03]))
        math["bonf3"]["envelope"][0] = .001
        self.assertEqual(d.decide(g)["verdict"], "Stop")
        main["bonf3"]["envelope"][1] = .029
        self.assertEqual(d.decide(g)["verdict"], "Narrow")
        math["bonf3"]["envelope"][0] = 0
        self.assertEqual(d.decide(g)["verdict"], "Stop")

    def test_validation(self):
        rows = fixture()
        d.validate(rows)
        for key, change in (("id", "1"), ("domain", "1"), ("shard", "1"),
                            ("component", "bogus"), ("math", {}), ("picks", {}),
                            ("closed", dict(rows[0]["closed"], X=float("nan")))):
            with self.assertRaises(ValueError):
                d.validate([dict(rows[0], **{key: change})] + rows[1:])


if __name__ == "__main__":
    unittest.main()
