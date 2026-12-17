#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")"
# The receipt binds all reviewed outputs and the exact local release payload.
python3 -B -c 'import json;from wave17_build import manifest;r=json.load(open("wave17-cpu-replay.json"));assert r["passes_cpu_gate"] and r["build"]==manifest()["code"]'
stage=$(mktemp -d "$PWD/.wave7-stage.XXXXXX")
trap 'rm -r "$stage"' EXIT
fingerprint=$(../.venv/bin/python -B wave17_build.py "$stage")
(cd "$stage" && shasum -a 256 *.py >SHA256SUMS)
project=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
transport="$PWD/wave13_ssh.sh"
remote="$project/src/wave5-releases/$fingerprint"
$transport "$host" "mkdir -p '$remote'"
rsync -rtv --checksum --ignore-existing -e "$transport" "$stage/" "$host:$remote/"
$transport "$host" "cd '$remote' && sha256sum -c SHA256SUMS >/dev/null && python3 -B -c 'from wave3_hash import code_hash; assert code_hash() == \"$fingerprint\"'"
rsync -rt --checksum -e "$transport" "$host:$remote/SHA256SUMS" "$stage/remote-manifest"
cmp "$stage/SHA256SUMS" "$stage/remote-manifest"
