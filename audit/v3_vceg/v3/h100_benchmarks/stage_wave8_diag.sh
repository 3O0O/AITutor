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
import re
from pathlib import Path
suite=Path(".wave5-tests/wave8-suite.log").read_text().strip().splitlines()[-1]
if not re.fullmatch(r"447 passed, 111 subtests passed in [0-9.]+s",suite):
    sys.exit("Full Wave 8 suite receipt missing")
if code != "863fe8ab0fe2d32d3b7d9761b6662cd7538e0f2f3354917a7a29880c54ea2656":
    sys.exit("Unexpected diagnostic candidate")
if r["code_sha256"] != code or r["files"] != files or r["assigned"] != 5:
    sys.exit("Wave 7 archived build mismatch")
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
rsync -rt --checksum -e "$transport" "$host:$remote/SHA256SUMS" "$stage/remote-manifest"
cmp "$stage/SHA256SUMS" "$stage/remote-manifest"
