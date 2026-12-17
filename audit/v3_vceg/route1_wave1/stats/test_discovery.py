"""Offline invariants only. All IDs, actions and marks here are artificial."""
from fractions import Fraction as F
import itertools
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import discovery as d


def fixture(extreme=False):
    keys = [f"test-{k:02}" for k in range(64)]
    rows = []
    rng = random.Random(1109)
    for key in d.gate.schedule(keys):
        k, a, _, j, *_ = key
        if extreme:
            u = v = "H"
        elif a in "ABC":
            u = "H" if a == "C" else rng.choice("HMW")
            v = "H" if a == "A" else rng.choice("HMW")
        else:
            u = v = "H" if j % 2 == 0 else "W"
        rows.append(dict(key=list(key), n800=u, closed=v,
                         n1600="H" if extreme else rng.choice("HMW")))
    decision = d.gate.decide(rows, keys, {k: dict(A="a", B="b", C="c") for k in keys})
    return keys, {"rows": rows, "result": decision}


class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys, cls.payload = fixture()
        cls.result = d.analyze(cls.payload, cls.keys, 1000)

    def test_cube_direction(self):
        z = self.result
        self.assertEqual(z["decision_contrast"], "C-A")
        self.assertTrue(z["decision"]["advance"])
        self.assertEqual(len(z["scores"]), 12)
        self.assertEqual(len(z["contrasts"]), 4)
        for label, pair in z["contrasts"].items():
            self.assertEqual(len(pair["changes"]), 12)
            self.assertEqual(sum("ci95_bonf_8" in u for u in pair["cells"].values()), 8)
            for edge, change in pair["changes"].items():
                before, after = edge.split("->")
                self.assertEqual(sum(x != y for x, y in zip(before.split("/"), after.split("/"))), 1)
                self.assertEqual(F(change["exact"]), F(pair["cells"][after]["exact"]) -
                                 F(pair["cells"][before]["exact"]))
                self.assertIn("ci95_bonf_12", change)
        c = z["contrasts"]["C-A"]["cells"]
        self.assertGreater(c["n800/1x16/G4"]["points"], 0)
        self.assertLess(c["closed/2x8/D"]["points"], 0)
        self.assertEqual(c["closed/2x8/D"]["ci95"],
                         [-t for t in reversed(z["contrasts"]["A-C"]["cells"]["closed/2x8/D"]["ci95"])])

    def test_counts(self):
        z = self.result
        for label, cell in z["HMW"].items():
            m, v = label.split("/")
            for a, row in cell.items():
                self.assertEqual(sum(row["counts"].values()), 512 if a == "S" else 1024)
                self.assertEqual(sum(F(r["exact"]) for r in row["rates"].values()), 1)
                if m == "n800":
                    continue
                flow = z["transitions"]["n800_to_" + label][a]
                for y in "HMW":
                    self.assertEqual(sum(flow[x+y] for x in "HMW"), row["counts"][y])
                    self.assertEqual(sum(flow[y+x] for x in "HMW"),
                                     z["HMW"]["n800/" + v][a]["counts"][y])
        for label, data in z["J"].items():
            m, a = label.split("/")
            if "-" in a:
                continue
            actual = F(z["scores"][m+"/1x16/G4"][a]["exact"]) - F(z["scores"][m+"/2x8/G4"][a]["exact"])
            self.assertEqual(actual, F(data["G4_1x16_minus_2x8"]["exact"]))
            self.assertEqual(actual, F(data["G4_half_replacement"]["exact"]) +
                             F(data["between_minus_within"]["exact"]))

    def test_extreme_and_empty(self):
        keys, payload = fixture(True)
        out = d.analyze(payload, None, 100)
        self.assertIsNone(out["decision_contrast"])
        self.assertFalse(out["decision"]["advance"])
        self.assertEqual(out["screening"]["closed"], {"n_families": 0})
        self.assertEqual(out["J"]["closed/A"]["J_between"]["exact"], "0")
        z = out["virtual_1x16"]["closed"]["A-B"]
        self.assertIsNone(z["position"]["critical_net_hits"])
        self.assertEqual(z["whole"]["p"], 1)

    def test_integrity(self):
        keys, payload = self.keys, self.payload
        def bad(r):
            with self.assertRaises(ValueError):
                d.audit({"rows": r, "result": payload["result"]}, keys)
        rows = payload["rows"]
        bad(rows[:-1])
        bad(rows[:-1] + rows[:1])
        bad([dict(rows[0], closed="HM")] + rows[1:])
        bad([dict(rows[0], key=rows[0]["key"][:-1] + [0])] + rows[1:])
        bad([dict(rows[0], key=rows[0]["key"][:2] + [True] + rows[0]["key"][3:])] + rows[1:])
        with self.assertRaises(ValueError):
            d.audit(payload, keys[:-1])
        with self.assertRaises(ValueError):
            d.audit(dict(payload, result=dict(payload["result"], advance=False)), keys)
        with self.assertRaises(ValueError):
            json.loads('{"x":0, "x":0}', object_pairs_hook=d.unique_pairs)

    def test_jensen(self):
        for x, u, v in itertools.product(range(17), range(9), range(9)):
            j = d.jensen(F(x, 16), F(u, 8), F(v, 8))
            self.assertGreaterEqual(j, 0)
        self.assertEqual(d.jensen(F(1, 2), F(0), F(1)), F(1, 4))
        for total in range(17):
            self.assertEqual(sum(p for a, b, p in d.splits(total)), 1)
        vals = [d.jensen(F(1, 2), F(sum(i < 8 for i in chosen), 8),
                         F(sum(i >= 8 for i in chosen), 8))
                for chosen in itertools.combinations(range(16), 8)]
        self.assertEqual(d.mean(vals), d.null_j(F(1, 2), 8))
        self.assertGreater(d.null_g(8), 0)

    def test_virtual_controls(self):
        # With 14 total hits, conditioning on S <= 6 forces X = 8, S = 6.
        exact = d.screen_null([F(1)] * 5, [F(6, 8)] * 5)
        self.assertEqual(exact["conditional"]["p"], 1)
        self.assertIsNone(exact["conditional"]["critical_net_hits"])
        self.assertEqual(exact["naive"]["reference_rejection_rate"], 1)
        swap = d.convolve([{1: 1, -1: 1}] * 5)
        tail = d.upper(swap, 5, swap)
        self.assertEqual(tail["critical_net_hits"], 5)
        self.assertEqual(tail["p_exact"], "1/32")
        self.assertEqual(tail["reference_rate_exact"], "1/32")

    def test_full_cli(self):
        with TemporaryDirectory(dir=d.HERE) as td:
            source = Path(td) / "synthetic.json"
            source.write_text(json.dumps(self.payload))
            dest = Path(td) / "synthetic-report.json"
            cmd = [sys.executable, "-B", str(d.HERE / "discovery.py"), source, "-", dest]
            subprocess.run(cmd, check=True)
            report = json.loads(dest.read_bytes())
            self.assertEqual(report["bootstrap"]["reps"], 50_000)
            self.assertFalse(report["allowlist_checked"])
            self.assertEqual(report["sha256"]["decision"], d.digest(source.read_bytes()))
            for edge in report["contrasts"]["C-A"]["changes"].values():
                self.assertIn("ci95_bonf_12", edge)
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)

    def test_bootstrap_equals_direct(self):
        boot = d.Paired(4)
        cols = [[F(-1), F(1, 7), F(4, 3), F(1)], [F(2), F(1, 4), F(-1, 2), F(-1, 3)],
                [F(-1)] * 4]
        records = [boot.add(col, 12) for col in cols]
        boot.run(2000)
        for col, report in zip(cols, records):
            rng = random.Random(d.SEED)
            direct = sorted(d.mean(rng.choices(col, k=4)) for _ in range(2000))
            self.assertEqual(report["ci95"], [float(100*direct[i]) for i in (50, -51)])
            self.assertEqual(report["ci95_bonf_12"], [float(100*direct[i]) for i in (4, -5)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
