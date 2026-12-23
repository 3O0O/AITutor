"""Linux isolation policy checks without a live kernel sandbox or CUDA."""
from contextlib import contextmanager, redirect_stderr
import errno
import io
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common_vllm as c


@contextmanager
def kernel(error=None, strict=False, failed_call=444):
    libc = Mock()
    libc.syscall.side_effect = lambda number, *args: (
        -1 if error and number == failed_call else (91 if number == 444 else 0))
    libc.prctl.return_value = 0
    warnings = io.StringIO()
    with patch.object(sys, "platform", "linux"), \
            patch.object(os, "uname", return_value=SimpleNamespace(machine="x86_64")), \
            patch.object(c.ctypes, "CDLL", return_value=libc), \
            patch.object(c.ctypes, "get_errno", return_value=error), \
            patch.object(os, "O_PATH", 0, create=True), patch.object(os, "open", return_value=92), \
            patch.object(os, "close"), patch.dict(os.environ), redirect_stderr(warnings):
        os.environ.pop("STORY3_REQUIRE_LANDLOCK", None)
        if strict:
            os.environ["STORY3_REQUIRE_LANDLOCK"] = "1"
        yield libc, warnings


class SandboxTests(unittest.TestCase):
    def test_unavailable_is_fatal_for_real_even_if_strict_flag_disabled(self):
        for error in (errno.ENOSYS, errno.EOPNOTSUPP):
            with self.subTest(error=error), kernel(error) as (libc, _):
                for value in (None, "0", "1"):
                    if value is not None:
                        os.environ["STORY3_REQUIRE_LANDLOCK"] = value
                    with self.assertRaisesRegex(OSError, "Landlock"):
                        c._restrict_reads(c.Q7, False)
                libc.prctl.assert_not_called()
            with kernel(error), patch.object(c, "_mock_read_guard", return_value="mock_audit"):
                self.assertEqual(c._restrict_reads(c.Q7, True), "mock_audit")
            with kernel(error, strict=True), self.assertRaises(OSError):
                c._restrict_reads(c.Q7, True)

    def test_setup_errors_never_downgrade(self):
        for number, error in ((444, errno.EPERM), (444, errno.EINVAL),
                              (445, errno.EOPNOTSUPP), (446, errno.ENOSYS)):
            with self.subTest(number=number, error=error), kernel(error, failed_call=number):
                with self.assertRaises((OSError, RuntimeError)):
                    c._restrict_reads(c.Q7, False, ROOT)

    def test_supported_enforces_by_default(self):
        with kernel() as (libc, _):
            self.assertEqual(c._restrict_reads(c.Q7, False, ROOT), "landlock")
            calls = [call.args[0] for call in libc.syscall.call_args_list]
            self.assertEqual((calls[0], calls[-1]), (444, 446))
            self.assertIn(445, calls)
            libc.prctl.assert_called_once()

    def test_model_symlink_grants_only_target(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            base = Path(directory).resolve()
            snapshot = base / c.Q7
            blobs = base / "blobs"
            snapshot.mkdir()
            blobs.mkdir()
            asset = blobs / "abc"
            sibling = blobs / "private"
            asset.write_bytes(b"weights")
            sibling.write_bytes(b"offline")
            (snapshot / "model-00001-of-00001.safetensors").symlink_to(asset)
            with patch.dict(os.environ, {"WEIGHTS": str(base)}, clear=True):
                roots = c._read_roots(c.Q7, base)
                self.assertIn(Path("/opt").resolve(), roots)
                self.assertIn(asset, roots)
                self.assertNotIn(blobs, roots)
                self.assertFalse(any(sibling.is_relative_to(root) for root in roots))
                with self.assertRaises(ValueError):
                    c.check_key_location(asset, [], base / "output")

    def test_worker_cache_environment(self):
        # Stop at exec, so the test never loads a model or touches CUDA.
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory, \
                patch.dict(os.environ, STORY3_REQUIRE_LANDLOCK="1", WEIGHTS=directory,
                           UNRELATED_PARENT_VALUE="test", clear=True), \
                patch.object(c.subprocess, "Popen", side_effect=OSError("test stop")) as launch:
            with self.assertRaisesRegex(OSError, "test stop"):
                c._Session(c.Q7, False, directory)._start()
            kwargs = launch.call_args.kwargs
            env = kwargs["env"]
            self.assertTrue(kwargs["close_fds"])
            self.assertEqual(env["STORY3_REQUIRE_LANDLOCK"], "1")
            self.assertNotIn("UNRELATED_PARENT_VALUE", env)
            self.assertNotIn("WEIGHTS", env)
            self.assertEqual(env["STORY3_WEIGHTS_DIR"], str(Path(directory).resolve()))
            for name in ("TRITON_CACHE_DIR", "TORCHINDUCTOR_CACHE_DIR", "CUDA_CACHE_PATH",
                         "FLASHINFER_WORKSPACE_DIR"):
                self.assertTrue(Path(env[name]).is_relative_to(kwargs["cwd"]), name)


if __name__ == "__main__":
    unittest.main()
