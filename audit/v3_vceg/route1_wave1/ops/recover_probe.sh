#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
test ! -e recovery/logs/probe.job
shasum -a 256 -c protocol/recovery.sha256 >/dev/null
shasum -a 256 -c protocol/v1.sha256 >/dev/null
python3 -B ops/quarantine.py|diff - logs/probe_stop.json
test "$(cat logs/teach.job)" = 116517
test "$(cat logs/probe.job)" = 116521
python3 -B -c 'import time,datetime;assert time.time()<datetime.datetime(2026,12,17,3,12).timestamp()'
ssh -S ~/.ssh/${SSH_SOCKET:?} -o BatchMode=yes -o ControlMaster=no -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ProxyCommand=false -o UpdateHostKeys=no ${CLUSTER_USER:?}@${CLUSTER_HOST:?} 'set -eu; umask 077;cd ${CLUSTER_DATA_ROOT:?}/projects/acl-route1-t1-20261217;mkdir recovery;cd recovery;tar -xf -;cd probe;sha256sum --quiet -c stage.sha256;test $(squeue -u ${CLUSTER_USER:?} -p gpu -h|wc -l) -lt 3;sbatch --parsable --partition=gpu --qos=gpu_queue --gres=gpu:1 discovery.sbatch' <custody/probe.tar|tee recovery/logs/probe.job
