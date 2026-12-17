#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export PYTHONDONTWRITEBYTECODE=1
s="$1"
case "$s" in teach|probe|remaining) ;; *) exit 2;; esac
python3 -B ops/prepare.py "$s" |tee "logs/$s.prepare"
bash -n "results/$s/discovery.sbatch"
cd results
python3 -B -m tarfile -c "../custody/$s.tar" "$s"
ssh -S ~/.ssh/${SSH_SOCKET:?} -o BatchMode=yes -o ControlMaster=no -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ProxyCommand=false -o UpdateHostKeys=no ${CLUSTER_USER:?}@${CLUSTER_HOST:?} "set -eu; umask 077; cd ${CLUSTER_DATA_ROOT:?}/projects/acl-route1-t1-20261217; test ! -e $s; tar -xf -; cd $s; sha256sum --quiet -c stage.sha256; test \$(squeue -u ${CLUSTER_USER:?} -p gpu -h|wc -l) -lt 3; sbatch --parsable --partition=debug --qos=debug_queue --gres=gpu:1 discovery.sbatch" <"../custody/$s.tar" |tee "../logs/$s.job"
