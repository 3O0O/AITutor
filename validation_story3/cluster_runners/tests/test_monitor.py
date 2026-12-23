"""No real NVML library, GPUs or Slurm required."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import gpu_uuid_monitor as monitor


def device(mig):
    return dict(gpu_name="MIG" if mig else "GPU", gpu_total_bytes=40 * 2**30,
                gpu_uuid="MIG-demo" if mig else "GPU-demo", is_mig=mig)


class TelemetryTests(unittest.TestCase):
    def test_startup_retries_and_non_mig_debug(self):
        with patch.object(monitor.common, "cuda_device_info",
                          side_effect=[OSError("driver not ready"), device(False)]), \
                patch.object(monitor.subprocess, "check_output", return_value="31000, 80") as cli:
            rows = monitor.observations()
            self.assertIn("driver not ready", next(rows)["unavailable"])
            row = next(rows)
            self.assertFalse(row["is_mig"])
            self.assertEqual(row["rolling_30min_pct"], 80)
            self.assertEqual(cli.call_args.args[0][1:3], ["-i", "GPU-demo"])

    def test_mig_fallback_without_python_binding(self):
        with patch.dict(sys.modules, {"pynvml": None}), \
                patch.object(monitor, "_native_mig_memory", return_value=(17000, None)) as native:
            self.assertEqual(monitor.sample("MIG-demo"), (17000, None))
            native.assert_called_once_with("MIG-demo")

    def test_reject_parent_metrics_and_recover(self):
        with patch.object(monitor.common, "cuda_device_info", return_value=device(True)), \
                patch.object(monitor, "_mig_sample", side_effect=OSError("NVML unavailable")), \
                patch.object(monitor.subprocess, "check_output",
                             side_effect=["GPU-parent, 51000, 80", "MIG-demo, 29000, N/A"]) as cli:
            rows = monitor.observations()
            self.assertIn("requested instance UUID", next(rows)["unavailable"])
            row = next(rows)
            self.assertEqual(row["memory_mib"], 29000)
            self.assertTrue(row["utilization_unavailable"])
            self.assertIsNone(row["utilization_pct"])
            self.assertEqual(cli.call_args.args[0][1:3], ["-i", "MIG-demo"])
            with self.assertRaises(ValueError):
                monitor.sample("0")


if __name__ == "__main__":
    unittest.main()
