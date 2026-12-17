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
test ! -e follow.id
tail -n +2 follow_registered.sha | shasum -a 256 -c -
python3 -BS -c 'import ast,pathlib;[ast.parse(p.read_text()) for p in pathlib.Path("follow").glob("*.py")]'
shasum -a 256 FOLLOWUP.md follow_registered.sha follow/*.py follow/run.sbatch > follow.sha
shasum -a 256 raw/students.json raw/final?.json raw/done.json | sed 's@  raw/@  results/@' >> follow.sha
tar --no-xattrs --no-mac-metadata -cf - follow/{generate.py,grade.py,run.sbatch} FOLLOWUP.md follow_registered.sha follow.sha | ssh "${opts[@]}" "$host" "umask 077; cd $remote && mkdir follow && tar -kxmf -"
ssh "${opts[@]}" "$host" "cd $remote && sha256sum -c --quiet inputs.sha follow.sha && sbatch --parsable follow/run.sbatch" | tee follow.id
