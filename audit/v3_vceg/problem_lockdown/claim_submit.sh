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
test ! -e claim.id
(date -u; shasum -a 256 RM_CONTENT.md mtb/{content.py,content.sbatch,claims.tsv} sealed/mtb_cases.json) > claim_registered.sha
tail -n +2 claim_registered.sha > claim.sha
tar --no-xattrs --no-mac-metadata -cf - RM_CONTENT.md mtb/{content.py,content.sbatch,claims.tsv} claim_registered.sha claim.sha | ssh "${opts[@]}" "$host" "umask 077; cd $remote && tar -kxmf -"
ssh "${opts[@]}" "$host" "cd $remote && sha256sum -c --quiet mtb.sha claim.sha && sbatch --parsable mtb/content.sbatch" | tee claim.id
