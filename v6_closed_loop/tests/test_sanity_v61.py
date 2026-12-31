"""Offline replay of the four preregistered V6_1 decisions. No transport."""
import contextlib
import io
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import parse_object, read_jsonl, seed_for, snapshot
from v6_closed_loop import sanity_check_4 as sanity


class SanityReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = sanity.load_slices()

    def setUp(self):
        tmp = TemporaryDirectory(dir=sanity.ROOT)
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "offline"
        self.client = Mock()
        self.client.public_config.return_value = {"offline": True}

    def test_exact_historical_prefixes_and_read_only_default(self):
        with patch.object(sanity, "make_client", side_effect=AssertionError), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            sanity.main(["--out", str(self.out)])
            sanity.main(["--dry-run", "--out", str(self.out)])
        self.assertFalse(self.out.exists())
        self.assertEqual([c.case_id for c in self.cases], [
            "eedi:12378:6", "eedi:4265:11", "eedi:8194:7", "eduardo:train:7673"])
        self.assertEqual([c.seed for c in self.cases], [1740726337, 162717266, 228352683, 47535476])
        self.assertEqual([c.turn for c in self.cases], [3, 5, 3, 4])
        self.assertEqual([len(c.view.turns) for c in self.cases], [4, 8, 4, 7])
        for c in self.cases:
            self.assertIn(c.case_id, output.getvalue())
            self.assertIs(type(c.view), OnlineStateView)
            self.assertEqual(c.view.turns[-1][0], "student")
            self.assertNotIn(c.original["text"], [text for _, text in c.view.turns])
            if c.track == "B":
                self.assertEqual(c.seed, seed_for(0, "track_b", c.view))
        self.assertEqual([c.view.turns[-1][1] for c in self.cases[:3]],
                         ["yes please", "i don't know", "it only  18 not 30"])
        self.assertEqual(self.cases[0].original["text"], "To find the equation of a line")
        self.assertEqual(self.cases[1].original["text"], "Think about it")
        self.assertIn("we got 19", self.cases[2].original["text"])
        self.assertIn("will actually be $f(-1)$", self.cases[3].view.turns[-1][1])
        self.assertIn("minimum of the third composition", self.cases[3].original["text"])

    def test_concurrent_resume_provenance_and_verbatim_report(self):
        by_seed = {c.seed: c for c in self.cases}
        barrier = threading.Barrier(4)
        interrupted = self.cases[1].seed

        def mock_decision(client, view, seed, *, turn, policy, router_thinking, **history):
            case = by_seed[seed]
            self.assertIs(client, self.client)
            self.assertEqual((view, turn, policy, router_thinking),
                             (case.view, case.turn, "V6_1", True))
            self.assertEqual(history, {} if case.track == "B" else {"previous": "D1", "last_help_tier": "D1"})
            if barrier is not None:
                barrier.wait(timeout=5)
                if seed == interrupted:
                    raise RuntimeError("Synthetic interruption")
            return dict(turn=turn, stop=False, action="D1", text=f"Test student reply\n{seed}",
                        pass1_calls=[dict(task="pass1", public_text="Verbatim analyzer output.")],
                        candidates={}, router=dict(calls=[], reason="Offline decision."))

        path = self.out / "diagnostics.jsonl"
        report = self.out / "comparison.md"
        with patch.object(sanity, "decide", side_effect=mock_decision) as decide:
            with self.assertRaisesRegex(RuntimeError, "Synthetic interruption"):
                sanity.run(self.client, self.out)
            self.assertEqual([r["seed"] for r in read_jsonl(path)], [s for s in by_seed if s != interrupted])
            self.assertFalse(report.exists())
            barrier = None
            rows = sanity.run(self.client, self.out)
            self.assertEqual(rows, read_jsonl(path))
            self.assertEqual([r["seed"] for r in rows], list(by_seed))
            self.assertEqual(decide.call_count, 5)
            self.assertEqual(parse_object((self.out / "config.json").read_text())["policy"], "V6_1")
            text = report.read_text()
            self.assertIn("Verbatim analyzer output.", text)
            for case, row in zip(self.cases, rows):
                self.assertEqual(row["V6"], case.original)
                self.assertEqual(row["dialogue"], case.view.dialogue)
                for msg in row["dialogue"]:
                    self.assertIn(msg["content"], text)
                for policy in ("V6", "V6_1"):
                    self.assertIn(row[policy]["text"], text)
            report.unlink()
            self.assertEqual(sanity.run(self.client, self.out), rows)
            self.assertEqual(report.read_text(), text)
            rows[0]["seed"] += 1
            snapshot(path, rows)
            with self.assertRaisesRegex(ValueError, "checkpoint"):
                sanity.run(self.client, self.out)
            self.assertEqual(decide.call_count, 5)
        self.client.call.assert_not_called()
