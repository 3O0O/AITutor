#!/bin/bash
# Only our own pending H7, no changes to allocation, model, seeds or samples.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd "$(dirname "$0")"
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
opt=(-S "$HOME/.ssh/${SSH_SOCKET:?}" -o BatchMode=yes -o ControlMaster=no -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ProxyCommand=false)
test "$(cat logs/H7.job)" = 116442
test ! -e logs/H7.pending
ssh "${opt[@]}" "$host" 'set -e;cd ${CLUSTER_DATA_ROOT:?}/projects/acl-calib-20261217-0013/hard;sha256sum --quiet -c frozen.sha; test "$(squeue -h -u "$USER" -j 116442 -o "%j-%T-%Z")" = "calteach-PENDING-$PWD";test ! -e logs/116442.out;scancel --state=PENDING --name=calteach --user="$USER" 116442'
mv logs/H7.job logs/H7.pending
ssh "${opt[@]}" "$host" 'cd ${CLUSTER_DATA_ROOT:?}/projects/acl-calib-20261217-0013/hard && sha256sum --quiet -c frozen.sha && sbatch --parsable --partition=gpu --qos=gpu_queue --gres=gpu:nvidia_h100_80gb_hbm3:1 --time=00:07:00 code/run.sbatch H7' | tee logs/H7.job
ssh "${opt[@]}" "$host" 'sacct -j 116442 -nP -o JobID,JobName,Partition,State,ExitCode,ElapsedRaw,Submit,Start,End,AllocTRES,ReqTRES'|tee logs/cancelled.psv
