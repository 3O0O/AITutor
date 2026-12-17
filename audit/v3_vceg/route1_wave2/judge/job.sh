#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
[[ "$(pwd -P)" =~ ^${CLUSTER_DATA_ROOT:?}/projects/acl-route1-w2-20261217/j(rm|prm|native|lrec|old|mistral|llama)$ ]]
[[ "${SLURM_JOB_ID:-}" =~ ^[0-9]+$ && ! -e outputs && ! -L outputs ]]
/usr/bin/python3 -IBS - <<'PY'
import hashlib, os, re
from pathlib import Path
files = {"job.sh", "env.sh", "modelrun.py", "formal/run.py", "driver.py",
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
                                str(p) in {"gate-" + os. environ["SLURM_JOB_ID"] + ext for ext in (".out", ".err")})
for name, digest in entries.items():
    assert Path(name).is_file()
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest
PY
source ./env.sh
unset PYTHONOPTIMIZE
mkdir outputs
export PYTHONUNBUFFERED=1 HF_HUB_DISABLE_PROGRESS_BARS=1
export WANDB_MODE=disabled HF_HUB_DISABLE_TELEMETRY=1
export VLLM_HOST_IP=localhost MASTER_ADDR=localhost NCCL_SOCKET_IFNAME=lo GLOO_SOCKET_IFNAME=lo
export NO_PROXY=localhost,localhost,::1 no_proxy=localhost,localhost,::1
export http_proxy=http://localhost:1 https_proxy=http://localhost:1 all_proxy=http://localhost:1
export HTTP_PROXY="$http_proxy" HTTPS_PROXY="$https_proxy" ALL_PROXY="$all_proxy"
VENV="$ROOT/.venv-vllm/bin/python"
"$VENV" -B driver.py
/usr/bin/sha256sum --quiet -c stage.sha256
/usr/bin/python3 -IBS - "$SLURM_JOB_ID" <<'PY'
from pathlib import Path
import hashlib, json, sys
roles = json.loads(Path("stage.json").read_bytes())["models"]
targets = {Path("outputs") / (role + ".json") for role in roles}
assert set(Path("outputs").iterdir()) == targets
for target in targets:
    assert target.is_file() and not target.is_symlink() and target.stat().st_size > 0
with open("run_record.json", "x") as f:
    json.dump(dict(job=sys.argv[1], stage=Path.cwd().name,
                   bundle=hashlib.sha256(Path("stage.sha256").read_bytes()).hexdigest()), f)
PY
/usr/bin/sha256sum outputs/*.json run_record.json > results.sha256
/usr/bin/sha256sum --quiet -c results.sha256
