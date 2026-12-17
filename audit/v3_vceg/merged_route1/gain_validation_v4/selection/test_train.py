"""Read-only cross-checks using projected counts, no original task text."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train


class TrainAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = train.read_counts()
        cls.result = train.report()

    def test_snapshot(self):
        self.assertEqual(json.loads(train.SNAPSHOT.read_bytes()), self.result)

    def test_previously_published_test_numbers(self):
        old = json.loads((HERE / "two_gates.json").read_bytes())["random_screen"]["Llama"]["both"]
        new = self.result["test"]["two_gate_4_4"]["exact"]
        for name, col in [("reuse_raw_pp", "reuse_raw_pp"), ("held_raw_pp", "held_raw_pp"),
                          ("reuse_eq", "reuse_eq"), ("held_eq", "held_eq"),
                          ("extra_eq", "reuse_minus_held_eq"), ("reuse_naive_centered", "reuse_centered")]:
            self.assertEqual(new[name], old["pooled_exact"][col])

    def test_partitions_and_thresholds(self):
        for label, expected in [("train", (10000, 9876, 9268, 5943, 8238)),
                                ("test", (500, 494, 473, 307, 433))]:
            entries = self.data[label]
            valid = [(s/16, t/16) for _, _, s, t in entries if t is not None]
            lengths = (len(entries), len(valid),
                       sum(b <= .75 and abs(a-b) <= .375 for a, b in valid),
                       sum(0 < a <= .9 and 0 < b <= .9 for a, b in valid),
                       sum(not (a == b == 0 or (a > .9 and b > .9)) for a, b in valid))
            self.assertEqual(lengths, expected)
            for j, name in enumerate(("valid", "E1", "E2_literal", "E2_candidate"), 1):
                self.assertEqual(self.result[label]["groups"][name]["transfer_8_8"]["n"], lengths[j])

    def test_table_and_shared_stems(self):
        for label, mismatches in (("train", []), ("test", ["source_max"])):
            group = self.result[label]["groups"]
            self.assertEqual(group["E2_candidate"]["table5"]["mismatches_at_3dp"], mismatches)
            self.assertEqual(group["E2_literal"]["table5"]["matched_fields"], 0)
        grids = self.result["overlap"]
        self.assertEqual([grids[k]["unique_shared"] for k in ("source_source", "transfer_transfer",
                         "source_transfer", "transfer_source", "full_pair")], [17, 2, 0, 0, 1])
        self.assertEqual(grids["full_pair"]["zero_based_row_groups"], [{"train": [3212], "test": [318]}])
        for label, expected in (("train", 20), ("test", 18)):
            matched = {i for grid in grids.values() for group in grid["zero_based_row_groups"] for i in group[label]}
            self.assertEqual(len(matched), expected)
            self.assertTrue(all(self.data[label][i][3] is not None for i in matched))

    def test_heldout_control_and_centering(self):
        for label in self.data:
            for group in ("two_gate_4_4", "no_shared_first_source_4_4"):
                record = self.result[label][group]
                self.assertEqual(record["exact"]["held_raw_pp"], "0")
                self.assertEqual(record["exact"]["reuse_gate_centered"], "0")
                self.assertGreater(record["reuse_naive_centered"], 0)
                self.assertAlmostEqual(record["reuse_eq"]-record["held_eq"], record["extra_eq"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
