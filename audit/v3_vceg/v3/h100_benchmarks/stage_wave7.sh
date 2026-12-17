#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")"
# The receipt binds all reviewed outputs and the exact local release payload.
stage=$(mktemp -d "$PWD/.wave7-stage.XXXXXX")
trap 'rm -r "$stage"' EXIT
fingerprint=$(../.venv/bin/python -B - "$stage" <<'PY'
import sys
from pathlib import Path
from replay_wave7 import D, candidate, read, sha, source_manifest
r = read(D/"wave7-local-edit-replay.json")
code, files = source_manifest()
if r["code_sha256"] != code or r["files"] != files or not r["passes_cpu_gate"] or r["assigned"] != 5:
    sys.exit("Wave 7 CPU replay gate closed")
for name, digest in files.items():
    buf = candidate(name).read_bytes()
    assert sha(buf) == digest
    (Path(sys.argv[1])/name).write_bytes(buf)
print(code)
PY
)
(cd "$stage" && shasum -a 256 *.py >SHA256SUMS)
project=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
transport="ssh -F /dev/null -S $HOME/.ssh/${SSH_SOCKET:?} -o ControlMaster=no -o BatchMode=yes -o ProxyCommand=false -o ForwardAgent=no -o StrictHostKeyChecking=yes"
remote="$project/src/wave5-releases/$fingerprint"
$transport "$host" "mkdir -p '$remote'"
rsync -rtv --checksum --ignore-existing -e "$transport" "$stage/" "$host:$remote/"
$transport "$host" "cd '$remote' && sha256sum -c SHA256SUMS >/dev/null && python3 -B -c 'from wave3_hash import code_hash; assert code_hash() == \"$fingerprint\"'"
