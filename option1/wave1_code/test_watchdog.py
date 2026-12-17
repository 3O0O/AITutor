"""CPU-only watchdog preflight. No CUDA, scheduler, files or child processes."""
from collections import deque
import subprocess
import unittest
from unittest.mock import MagicMock, patch

import watchdog as w


def history(core, end=w.LAST_SAFE):
    result = w.Window()
    for t in range(end + 1):
        value = core(t) if callable(core) else core
        roll = result.update(t * w.NANO, value)
    return result, roll


def decision(core, used, end=w.LAST_SAFE, fixed=True, **extra):
    win, roll = history(core, end)
    stage = dict(phase="interface", stage="last", fixed_through_exit=fixed, **extra)
    measurements = [(t, core(t) if callable(core) else core, used) for t in range(end-120, end+1)]
    return w.guard(end, "interface", 2000, roll, used, stage, win, deque(measurements))


class WatchdogTest(unittest.TestCase):
    def test_exact_time_weighted_rolling(self):
        win = w.Window()
        self.assertIsNone(win.update(0, 100))
        self.assertIsNone(win.update(w.NANO // 2, 0))
        for t in range(1, 1800):
            self.assertIsNone(win.update(t * w.NANO, 0))
        self.assertAlmostEqual(win.update(1800 * w.NANO, 80), 50 / 1800)
        self.assertAlmostEqual(win.update(1800 * w.NANO + w.NANO // 4, 0), 45 / 1800)
        self.assertAlmostEqual(win.update(1801 * w.NANO, 0), 20 / 1800)
        self.assertAlmostEqual(win.projected_min(0), 0)

    def test_missing_telemetry(self):
        win = w.Window()
        win.update(0, 90)
        with self.assertRaisesRegex(RuntimeError, "telemetry_gap"):
            win.update(3 * w.NANO, 90)
        self.assertFalse(w.healthy(None, 80000))

    def test_uuid_only(self):
        with patch("subprocess.check_output", return_value="GPU-ok, NVIDIA H100, 81559, 24576, 51") as query:
            self.assertEqual(w.sample("GPU-ok")["used"], w.MEM)
            self.assertEqual(query.call_args[0][0][1:3], ["-i", "GPU-ok"])
            with self.assertRaisesRegex(RuntimeError, "device_or_sample"):
                w.sample("GPU-wrong")

    def test_clock_from_slurm(self):
        with patch.dict("os" + "." + "environ", {"SLURM_JOB_START_TIME": ""}), \
                patch("subprocess.check_output", return_value=" JobId=42 RunTime=00:45:03 EndTime=..."):
            self.assertEqual(w.since_start("42"), 2704)

    def test_online_start_at_minute45(self):
        self.assertEqual(decision(10, 2000, end=2699), (None, None))
        reason, info = decision(10, 2000, end=2700)
        self.assertIsNone(reason)
        self.assertFalse(info["current_ok"])
        self.assertTrue(info["possible_crossing"])
        self.assertFalse(info["safe_to_cross"])

    def test_strict_core_inclusive_memory(self):
        for core in (49, 50, 51):
            for used in (24575, 24576, 24577):
                with self.subTest(core=core, used=used):
                    ok = core == 51 and used >= 24576
                    reason, info = decision(core, used)
                    self.assertEqual(info["current_ok"], ok)
                    self.assertEqual(info["safe_to_cross"], ok)
                    self.assertEqual(reason is None, ok)
                    self.assertEqual(decision(core, used, end=3600)[0],
                                     None if ok else "live_threshold")
        self.assertLess(w.LAST_SAFE + 8 + 5 + 3 + 3, 55 * 60)

    def test_unverified_tail_stops_even_when_current_ok(self):
        reason, info = decision(91, 40000, fixed=False)
        self.assertTrue(info["current_ok"])
        self.assertFalse(info["safe_to_cross"])
        self.assertEqual(reason, "unsafe_or_unverified_tail")

    def test_projected_dip_in_rolling_window(self):
        # Old high readings about to age out, long idle interval, then active.
        profile = lambda t: 100 if t < w.LAST_SAFE - 900 else (60 if t >= w.LAST_SAFE - 120 else 0)
        reason, info = decision(profile, 30000)
        self.assertTrue(info["current_ok"])
        self.assertLess(info["projected_min_core"], 50)
        self.assertEqual(reason, "unsafe_or_unverified_tail")

    def test_short_bound_and_unknown_handoff(self):
        reason, info = decision(30, 20000, fixed=False, remaining_upper_s=60)
        self.assertFalse(info["possible_crossing"])
        self.assertIsNone(reason)
        for bad_bound in [float("nan"), -1, 500, "20", True]:
            self.assertEqual(decision(40, 15000, remaining_upper_s=bad_bound)[0],
                             "unsafe_or_unverified_tail")
        win, roll = history(99)
        reason, info = w.guard(w.LAST_SAFE, "mechanism", 0, roll, 60000,
                               {"phase": "interface", "remaining_upper_s": 1}, win, [])
        self.assertTrue(info["handoff_pending"])
        self.assertEqual(reason, "unsafe_or_unverified_tail")

    def test_phase_caps(self):
        self.assertEqual(w.guard(14400, "mechanism", 0, None, 0, {}, None, [])[0], "phase_limit")
        self.assertEqual(w.guard(4000, "interface", 400, None, 0, {}, None, [])[0], "phase_limit")
        self.assertEqual(w.guard(18000, "interface", 16000, None, 0, {}, None, [])[0], "allocation_limit")

    def test_checkpoint_stop_and_escalation(self):
        worker, root = MagicMock(), MagicMock()
        worker.poll.return_value = None
        worker.pid = 12345
        worker.wait.side_effect = [subprocess.TimeoutExpired("sim", 8), 1]
        with patch("os.killpg") as kill:
            w.stop_worker(root, worker, "unsafe_or_unverified_tail")
            root.__truediv__.assert_called_once_with("STOP")
            root.__truediv__.return_value.write_text.assert_called_once_with("unsafe_or_unverified_tail\n")
            kill.assert_called_once_with(12345, w.signal.SIGTERM)

    def test_no_backfill_before_first_sample(self):
        rows = [dict(elapsed=0.5, util=100, used=22000), dict(elapsed=1.5, util=0, used=30000)]
        got = w.stats(rows, 0, 2)
        self.assertEqual(got["observed_s"], 1.5)
        self.assertEqual(got["below_24576_s"], 1.0)
        self.assertAlmostEqual(got["mean_util_pct"], 100 / 1.5)


if __name__ == "__main__":
    unittest.main()
