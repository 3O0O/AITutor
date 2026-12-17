"""Synthetic telemetry and CPU-only guard tests. No device or disk required."""
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import watch


class RollingTests(unittest.TestCase):
    def test_edges_interpolate_fractional_samples(self):
        win = watch.Window()
        self.assertIsNone(win.add(1, 100))
        for second in range(3, 1801):
            self.assertIsNone(win.add(second, 0))
        self.assertAlmostEqual(win.add(1801.25, 50), 100 * 1.75 / 1800)
        self.assertAlmostEqual(win.add(1803, 0), 50 * 1.75 / 1800)

    def test_expires_oldest_burst(self):
        win = watch.Window()
        for t in range(2701):
            avg = win.add(t, 100 if t < 900 else 0)
            if t == 1800:
                self.assertEqual(avg, 50)
        self.assertEqual(avg, 0)

    def test_gap_and_reversed_clock(self):
        for t in (3, 4, 6.6):
            win = watch.Window()
            win.add(4, 20)
            with self.assertRaisesRegex(RuntimeError, "gap"):
                win.add(t, 20)

    def test_no_extrapolation_from_partial_window(self):
        win = watch.Window()
        win.add(1, 99)
        with self.assertRaisesRegex(RuntimeError, "no full"):
            win.forecast(60)

    def test_tail_with_constant_history(self):
        win = watch.Window()
        for t in range(1801):
            win.add(t, 88)
        self.assertAlmostEqual(win.forecast(150), 62 * 1650 / 1800)

    def test_recent_collapse_beats_high_mean(self):
        win = watch.Window()
        for t in range(1801):
            avg = win.add(t, 100 if t < 1080 else 0)
        self.assertEqual(avg, 60)
        # The busy first 18 minutes expire. Replacing them with a discounted
        # active rate and 150 s of zero activity exposes an unsafe suffix.
        self.assertAlmostEqual(win.forecast(150), 57 * (1080 - 150) / 1800)

    def test_forecast_not_just_endpoints(self):
        win = watch.Window()
        for i in range(901):
            win.add(2 * i, 100 if i < 25 else 60)
        self.assertAlmostEqual(win.forecast(61.3),
                               min(60, win.area / 1800 - 3) * (1800 - 61.3) / 1800)

    def test_forecast_risks_follow_work(self):
        self.assertEqual(watch.remaining_risks("E_live"), watch.RISKS)
        self.assertIn("swap_to_E", watch.remaining_risks("parity"))
        self.assertIn("handoff", watch.remaining_risks("E_draws"))
        self.assertNotIn("handoff", watch.remaining_risks("TR_live"))
        self.assertEqual(watch.remaining_risks("release"), {"release": 15})


class SupervisionTests(unittest.TestCase):
    def test_uuid_not_physical_index(self):
        raw = "GPU-abc, NVIDIA H100 80GB HBM3, 81559, 28555, 67\n"
        with patch.object(watch.subprocess, "check_output", return_value=raw) as call:
            self.assertEqual(watch.sample("GPU-abc")["util"], 67)
            self.assertEqual(call.call_args.args[0][:3], ["nvidia-smi", "-i", "GPU-abc"])

    def test_device_or_reading_drift_raises(self):
        for line in ("GPU-wrong,H100,81920,29000,90", "GPU-x,H100,40700,29000,90",
                     "GPU-x,H100,81920,29000,101", "GPU-x,H100,81920,95000,80",
                     "GPU-x,H100,81920,N/A,80", "GPU-x,A100,81920,30000,80"):
            with patch.object(watch.subprocess, "check_output", return_value=line):
                with self.assertRaises((ValueError, RuntimeError)):
                    watch.sample("GPU-x")

    def test_clock_includes_pre_worker_time(self):
        for values in ({"SLURM_JOB_START_TIME": "30"}, {"SLURM_JOB_END_TIME": str(30 + watch.LIMIT)}):
            with patch.dict(os. environ, values, clear=True), patch.object(watch.time, "time", return_value=45), \
                    patch.object(watch.time, "monotonic", return_value=100):
                self.assertEqual(watch.origin(), 85)

    def test_missing_scheduler_clock(self):
        with patch.dict(os. environ, {}, clear=True), self.assertRaises(RuntimeError):
            watch.origin()

    def test_proactive_stop_before_55(self):
        self.assertEqual(watch.CHECK_FROM, 45 * 60)
        self.assertLess(watch.DECIDE_BY, 55 * 60)
        row = dict(total=81559, elapsed=watch.DECIDE_BY, phase="TR_live", rolling_pct=77, used=24576, projected_min_pct=50.01)
        watch.enforce(row)
        for change in [dict(used=24575), dict(projected_min_pct=50), dict(elapsed=watch.LIMIT - 30)]:
            with self.assertRaises((RuntimeError, TimeoutError)):
                watch.enforce(dict(row, **change))

    def test_bounded_teardown_and_all_samples_reported(self):
        row = dict(total=81559, elapsed=3700, phase="release", used=26000, rolling_pct=73, projected_min_pct=60)
        with self.assertRaisesRegex(TimeoutError, "teardown"):
            watch.enforce(row, 11)
        row["used"] = 10
        stats = watch.summary([dict(row, phase="Cold", elapsed=3699, used=30000), row])
        self.assertEqual(stats["min_memory_after_60"], 10)
        self.assertEqual(stats["min_work_memory_after_60"], 30000)
        self.assertEqual(stats["after_60min_samples"], 2)
        self.assertEqual(stats["after_60min_breaches"], 1)
        self.assertEqual(stats["first_breach"], row)

    def test_no_teardown_grace_during_work(self):
        row = dict(total=81559, elapsed=3610, phase="Cold", used=24575,
                   rolling_pct=100, projected_min_pct=60)
        with self.assertRaisesRegex(RuntimeError,"site limit breached"):
            watch.enforce(row)
        with self.assertRaisesRegex(RuntimeError,"site limit breached"):
            watch.enforce(dict(row,used=24576,rolling_pct=50))
        with self.assertRaisesRegex(RuntimeError, "site limit breached"):
            watch.enforce(dict(row,phase="release"), 1)

    def test_headroom_includes_spare_without_flushing(self):
        torch = SimpleNamespace(cuda=SimpleNamespace(mem_get_info=lambda device: (8192 << 20, 81920 << 20)))
        with patch.dict("sys.modules", torch=torch), patch.object(watch, "guard"), patch.dict(os. environ, LIVE_ORIGIN="0"):
            self.assertEqual(watch.room(4096), 8192)
            for required in (4097, -1, float("nan")):
                with self.assertRaises(MemoryError):
                    watch.room(required)

    def test_reject_unsafe_handoff_before_releasing_anything(self):
        torch = SimpleNamespace(cuda=SimpleNamespace(mem_get_info=lambda device: (40960 << 20, 81920 << 20)))
        with patch.dict("sys.modules", torch=torch), patch.object(watch, "guard"), \
                patch.dict(os. environ, LIVE_ORIGIN="0"), patch.object(watch.time, "monotonic", return_value=3600):
            self.assertEqual(watch.before_free(16384), watch.FLOOR)
            with self.assertRaisesRegex(MemoryError, "unsafe projected"):
                watch.before_free(16385)
            with self.assertRaises(ValueError):
                watch.before_free(-1)

    def test_loading_below_floor_allowed_initially(self):
        with patch.dict(os. environ, LIVE_ORIGIN="0"), patch.object(watch.time, "monotonic", return_value=45):
            self.assertEqual(watch.residency(80000 << 20, 81920 << 20, 0), 1920)

    def test_stop_or_clock_guard(self):
        with patch.dict(os. environ, LIVE_ORIGIN="0"), patch.object(watch, "_next_check", 0), \
                patch.object(watch.time, "monotonic", return_value=watch.LIMIT - 60):
            with self.assertRaises(TimeoutError):
                watch.guard(31)
            with patch.object(Path, "exists", return_value=True), self.assertRaises(InterruptedError):
                watch.guard()

    def test_kill_bound_to_worker_group(self):
        worker = SimpleNamespace(pid=123, wait=lambda timeout: 1)
        with patch.object(watch, "write") as marker, patch.object(os, "killpg") as kill:
            watch.stop(worker, "abort")
            self.assertEqual(marker.call_args.args[0], watch.RUN / "STOP")
            self.assertEqual({args.args[0] for args in kill.call_args_list}, {worker.pid})


if __name__ == "__main__":
    unittest.main()
