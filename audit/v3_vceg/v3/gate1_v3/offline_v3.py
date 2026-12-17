"""Run each prespecified offline suite and retain its exact output and code fingerprint."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

from .run_io import HERE, ROOT, V3, atomic, encoded, read, sha, output_path

SUITES = {
    "formal_v3/tests": (V3/"formal_v3/tests", 178),
    "epistemic_v3/tests": (V3/"epistemic_v3/tests", 68),
    "gate1_v3/tests": (HERE/"tests", 136),
    "gate1_v3/tests/test_v3_integration.py": (HERE/"tests/test_v3_integration.py", 15),
}


def sources():
    paths = sorted({path for folder in (V3/"formal_v3", V3/"epistemic_v3", HERE)
                    for path in folder.glob("*.py")} | set((HERE/"tests").glob("*.py"))
                   | {p for suite, _ in SUITES.values() if suite.is_dir() for p in suite.glob("*.py")}
                   | {V3/"formal_v3/receipt_schemas.json", HERE/"protocol_v3.json"})
    return sha(encoded({str(p.relative_to(V3)):sha(p.read_bytes()) for p in paths}))


def offline(run_dir=HERE/"full_v3", names=None):
    import re
    run_dir = output_path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    dest = run_dir / "offline_tests.json"
    results = read(dest) if dest.exists() else {}
    for name in names or SUITES:
        path, minimum = SUITES[name]
        stamp = sources()
        old = results.get(name, {})
        if old.get("source_sha256") == stamp and old.get("passed") is True:
            continue
        args = [sys.executable, "-B", "-m", "pytest", "-q", "--disable-warnings",
                "-p", "no:cacheprovider", str(path.relative_to(ROOT))]
        with tempfile.TemporaryDirectory(dir=run_dir) as temp:
            env = dict(os. environ, PYTHONDONTWRITEBYTECODE="1", TMPDIR=temp, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
            listing = subprocess.run([*args, "--collect-only"], cwd=ROOT, env=env,
                                     capture_output=True, text=True, check=True)
            count = len([line for line in listing.stdout.splitlines() if "::test_" in line])
            if count < minimum:
                raise RuntimeError(f"Lost tests in {name}: collected {count}, expected at least {minimum}")
            if name == "gate1_v3/tests":
                for required_file in ("test_v3_integration.py", "test_transport_v3.py",
                                      "test_compiler_r2.py", "test_judge_r2.py", "test_flat_math_r3.py",
                                      "test_pedagogy_r3.py", "test_analogy_r3.py", "test_diagnostic_r3.py",
                                      "test_compiler_r4.py", "test_failover_r4.py", "test_pedagogy_flow.py",
                                      "test_surface_r4.py", "test_compiler_pedagogy_r5.py",
                                      "test_analogy_r5.py", "test_terminal_context_r5.py"):
                    if required_file+"::" not in listing.stdout:
                        raise RuntimeError(f"Missing required test module: {required_file}")
            proc = subprocess.run(args, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, check=False)
        passed = (proc.returncode == 0 and bool(re.search(rf'\b{count} passed\b', proc.stdout))
                  and not re.search(r'\b\d+ (?:failed|skipped|xfailed|xpassed|deselected|errors?)\b',proc.stdout))
        results[name] = dict(command=args, output=proc.stdout, returncode=proc.returncode,
                             passed=passed, expected=count, source_sha256=stamp)
        atomic(dest, results)
        print(name, proc.stdout.rstrip().splitlines()[-1:], flush=True)
        if not passed:
            raise RuntimeError(f"Offline gate failed: {name}")
    return results


if __name__ == "__main__":
    offline(names=sys.argv[1:] or None)
