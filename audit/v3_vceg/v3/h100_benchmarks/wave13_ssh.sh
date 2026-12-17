#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -eu
${REPO_ROOT:?}/scripts/local_connection_adapter.sh ensure slurm >/dev/null 2>&1
exec ssh -F /dev/null -S "$HOME/.ssh/${SSH_SOCKET:?}" -o ControlMaster=no -o BatchMode=yes -o ProxyCommand=false -o ForwardAgent=no -o StrictHostKeyChecking=yes "$@"
