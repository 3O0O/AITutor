"""Build and atomically install an allowlisted offline runtime. No automatic dispatch."""
from pathlib import Path
import hashlib
import io
import json
import subprocess
import tarfile

from .wave3_hash import ROOT, manifest, code_hash
from .manifest import load_manifest

PROJECT = "<CLUSTER_DATA_ROOT>/projects/acl-main-vceg"
HELPER = "<REPO_ROOT>/scripts/local_connection_adapter.sh"
SCRIPTS = ("launch.sh", "submit.sh", "wave18_canary16.sbatch", "wave18_pilot_qwen.sbatch", "wave18_pilot_tutorrl.sbatch",
           "wave18_pilot_score.sbatch")
MODULE = "audit.v3_vceg.v3.h100_benchmarks.wave18_candidate"


def files():
    load_manifest()
    v3 = ROOT.parents[1]
    source = ROOT.parents[4]
    paths = [v3 / k for k in manifest()]
    paths += [v3/"__init__.py", ROOT/"pilot128_manifest.json"]
    paths += [v3.parent/"formal"/(m+".py") for m in ("__init__", "dual_align", "op_map", "solver_exec", "spec")]
    runtime = {"src/"+str(p.relative_to(source)):p.read_bytes() for p in paths}
    runtime.update({s:(ROOT/s).read_bytes() for s in SCRIPTS})
    return runtime


def sha(data):
    return hashlib.sha256(data).hexdigest()


def payload():
    data = files()
    sums = "".join(f"{sha(v)}  {k}\n" for k,v in sorted(data.items())).encode()
    return sha(sums), dict(data, SHA256SUMS=sums)


def publish(expected):
    from .manifest import serialize
    from .open_domain_screen import pilot_screen

    build, data = payload()
    # Keep the original v2 gate intact when publishing subsequent builds.
    evidence = ROOT / "evidence"
    root = evidence / build
    if not root.exists():
        root = evidence / "v2"
    gate = json.loads((root / "gate.json").read_bytes())
    screen = pilot_screen()
    if (not screen["counts"].get("open_domain") or len(screen["rows"]) != 128
            or (root.parent / "public_screen_v2.json").read_bytes() != serialize(screen)):
        raise ValueError("public eligibility gate missing or stale")
    if (expected != build or gate["release_sha256"] != build or gate["code_sha256"] != code_hash()
            or gate["pytest_exit"] != 0 or gate["passed"] <= 882 or
            data["SHA256SUMS"] != (root/"SHA256SUMS").read_bytes() or
            gate["pytest_sha256"] != sha((root/"pytest.log").read_bytes())):
        raise ValueError("local gate missing or source drift")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, raw in data.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(raw)
            entry.mode = 0o600
            tf.addfile(entry, io.BytesIO(raw))
    # The server verifies the path digest and every file before publishing.
    # A repeated identical push only reads/verifies the existing release.
    remote = f"""set -euo pipefail
umask 077
cd {PROJECT}
mkdir -p wave18-releases
cd wave18-releases
build={build}
if [[ ! -e "$build" ]]; then
    tmp=$(mktemp -d .install.XXXXXXXX)
    tar -xzf - -C "$tmp"
    (cd "$tmp" && printf '%s  SHA256SUMS\\n' "$build" | sha256sum -c - && sha256sum -c SHA256SUMS >/dev/null)
    mv -Tn "$tmp" "$build"
else
    cat >/dev/null
fi
[[ ! -L "$build" ]]
cd "$build"
printf '%s  SHA256SUMS\\n' "$build" | sha256sum -c -
sha256sum -c SHA256SUMS
test "$(find . -type f | wc -l)" = {len(data)}
test -z "$(find . -type l -print -quit)"
"""
    subprocess.run([HELPER, "ensure", "slurm"], check=True)
    subprocess.run([HELPER, "exec", "slurm", "--", "bash", "-c", remote],
                   input=buf.getvalue(), check=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", metavar="EXPECTED_SHA256")
    args = parser.parse_args()
    if args.publish:
        publish(args.publish)
    else:
        print(payload()[0])
