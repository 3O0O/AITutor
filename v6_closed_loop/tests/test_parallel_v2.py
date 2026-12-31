"""Offline concurrency and sparse checkpoint tests for the locked replays."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from v4_multiturn.storage import read_jsonl, seed_for, snapshot
from v6_closed_loop import slice_check_5 as slices


class ParallelReplay(unittest.TestCase):
    def test_interrupted_parallel_run_resumes_only_missing_slice(self):
        client = Mock()
        client.public_config.return_value = {}
        items = slices.load_slices()
        by_view = {s.view: s for s in items}
        ids = [s.family_id for s in items]
        started = threading.Barrier(len(items), timeout=5)
        checkpoints = []

        def decide(_, view, seed, **kwargs):
            item = by_view[view]
            started.wait()
            self.assertEqual(seed, seed_for(seed_for(0, item.family_id), "decision", item.turn))
            self.assertEqual(kwargs, dict(turn=item.turn, router_thinking=True,
                                         previous=item.original["previous_action"],
                                         last_help_tier=item.original["last_help_tier"]))
            if item.family_id == ids[0]:
                raise RuntimeError("one failed call")
            return item.original

        def commit(path, rows):
            self.assertIs(threading.current_thread(), threading.main_thread())
            snapshot(path, rows)
            keys = [r["family_id"] for r in read_jsonl(path)]
            self.assertEqual(keys, [fid for fid in ids if fid in keys])
            checkpoints.append(keys)

        with tempfile.TemporaryDirectory(dir=slices.ROOT) as tmp:
            out = Path(tmp)
            path = out / "diagnostics.jsonl"
            report = out / "comparison.md"
            with patch.object(slices, "decide", decide), patch.object(slices, "snapshot", commit):
                with self.assertRaisesRegex(RuntimeError, "one failed call"):
                    slices.run(client, out, workers=16)
            self.assertEqual(list(map(len, checkpoints)), [1, 2, 3, 4])
            self.assertEqual(checkpoints[-1], ids[1:])
            self.assertFalse(report.exists())

            with patch.object(slices, "decide", return_value=items[0].original) as replay:
                rows = slices.run(client, out, workers=2)
                replay.assert_called_once()
                self.assertEqual(replay.call_args.args[1], items[0].view)
                self.assertEqual(read_jsonl(path), rows)
                self.assertEqual([r["family_id"] for r in rows], ids)
                text = report.read_text()
                headings = [line for line in text.splitlines() if line.startswith("## ")]
                self.assertEqual(headings, [f"## {i} · {item.family_id} · tutor turn {item.turn}"
                                            for i, item in enumerate(items, 1)])
                report.unlink()
                self.assertEqual(slices.run(client, out, workers=1), rows)
                self.assertEqual(report.read_text(), text)
                replay.assert_called_once()

            with patch.object(slices, "decide", side_effect=AssertionError):
                for bad in ([rows[1], rows[1]], [rows[2], rows[0]], [dict(rows[2], seed=1)]):
                    snapshot(path, bad)
                    with self.assertRaisesRegex(ValueError, "checkpoint"):
                        slices.run(client, out, workers=5)

    def test_worker_limit_and_cli_forwarding(self):
        with self.assertRaisesRegex(ValueError, "workers"):
            slices.run(None, slices.ROOT / "unused", workers=0)
        with patch.object(slices, "run", return_value=[]) as run, \
                patch.object(slices, "make_client") as make, patch("builtins.print"):
            slices.main(["--live", "--workers", "3"])
            self.assertEqual(make.call_args.args[0].workers, 3)
            self.assertEqual(run.call_args.kwargs["workers"], 3)
