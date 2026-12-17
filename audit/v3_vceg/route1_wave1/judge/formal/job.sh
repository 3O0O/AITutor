#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
[[ "$(pwd -P)" =~ ^${CLUSTER_DATA_ROOT:?}/projects/acl-route1-t1-20261217/f[a-z0-9]+$ ]]
[[ "${SLURM_JOB_ID:-}" =~ ^[0-9]+$ && ! -e outputs && ! -L outputs ]]
/usr/bin/python3 -IBS - <<'PY'
import hashlib, re
from pathlib import Path
files = {"job.sh", "env.sh", "modelrun.py", "formal/run.py", "formal/driver.py",
         "llm/run.py", "llm/exact.py", "rm/run.py", "stage.json", "inputs.json"}
manifest = Path("stage.sha256")
assert manifest.is_file() and not manifest.is_symlink()
entries = {}
for line in manifest.read_text(encoding="ascii").splitlines():
    digest, name = line.split("  ", 1)
    assert re.fullmatch("[a-f0-9]{64}", digest) and name not in entries
    entries[name] = digest
assert set(entries) == files
for p in Path(".").rglob("*"):
    assert not p.is_symlink()
    if p.is_dir():
        assert str(p) in {"formal", "llm", "rm"}
    else:
        assert p.is_file() and (str(p) in files or p == manifest or
                                re.fullmatch(r"gate-[A-Za-z0-9_.-]+", str(p)))
for name, digest in entries.items():
    assert Path(name).is_file()
    if name != "inputs.json":
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest
PY
source ./env.sh
unset PYTHONOPTIMIZE
mkdir outputs
export PYTHONUNBUFFERED=1 HF_HUB_DISABLE_PROGRESS_BARS=1
VENV="$ROOT/.venv-vllm/bin/python"
"$VENV" -B formal/driver.py
/usr/bin/sha256sum --quiet -c stage.sha256
/usr/bin/python3 -IBS - "$SLURM_JOB_ID" <<'PY'
from pathlib import Path
import hashlib, json, sys
role = json.loads(Path("stage.json").read_bytes())["role"]
target = Path("outputs") / (role + ".json")
assert list(Path("outputs").iterdir()) == [target]
assert target.is_file() and not target.is_symlink() and target.stat().st_size > 0
with open("run_record.json", "x") as f:
    json.dump(dict(job=sys.argv[1], stage=Path.cwd().name,
                   bundle=hashlib.sha256(Path("stage.sha256").read_bytes()).hexdigest()), f)
PY
/usr/bin/sha256sum outputs/*.json run_record.json > results.sha256
/usr/bin/sha256sum --quiet -c results.sha256
