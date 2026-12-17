#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export TMPDIR="$PWD"
sock="$HOME/.ssh/${SSH_SOCKET:?}"
remote=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
opts=(-S "$sock" -o BatchMode=yes -o ControlMaster=no -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ProxyCommand=false)
ssh "${opts[@]}" -O check "$remote"
ssh "${opts[@]}" "$remote" 'cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/ && python3 -IBS -' < extract_ro.py | gzip -n > allowed.jsonl.gz
