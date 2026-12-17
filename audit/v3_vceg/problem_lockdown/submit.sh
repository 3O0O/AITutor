#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd "$(dirname "$0")"
remote=${CLUSTER_DATA_ROOT:?}/projects/acl-lockdown-20261216-2030
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
opts=(-S "$HOME/.ssh/${SSH_SOCKET:?}" -o BatchMode=yes -o ControlMaster=no -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ProxyCommand=false)
ssh "${opts[@]}" -O check "$host"
test ! -e job.id
tail -n +2 registered.sha | shasum -a 256 -c -
python3 -BS freeze.py
(date -u; shasum -a 256 PREREG.md code/* freeze.py sealed/cases.json sealed/exclusions.json blind/*.tsv rubric.md pack.py) > freeze.sha
shasum -a 256 PREREG.md code/* sealed/cases.json > inputs.sha
tar --no-xattrs --no-mac-metadata -cf - sealed/cases.json inputs.sha freeze.sha | ssh "${opts[@]}" "$host" "umask 077; cd $remote && tar -kxmf -"
ssh "${opts[@]}" "$host" "cd $remote && sha256sum -c --quiet inputs.sha && sbatch --parsable code/run.sbatch" | tee job.id
