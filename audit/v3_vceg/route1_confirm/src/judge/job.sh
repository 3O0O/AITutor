#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
[[ "$PWD" =~ ^${CLUSTER_DATA_ROOT:?}/projects/acl-route1-confirm192-20261217/j[0-4]$ && "$SLURM_JOB_ID" =~ ^[0-9]+$ && ! -e outputs && ! -e run_record.json && ! -e results.sha256 ]]
/usr/bin/sha256sum --quiet -c stage.sha256
source env.sh
export PYTHONUNBUFFERED=1 HF_HUB_DISABLE_PROGRESS_BARS=1 HF_HUB_DISABLE_TELEMETRY=1 WANDB_MODE=disabled
export VLLM_HOST_IP=localhost MASTER_ADDR=localhost NCCL_SOCKET_IFNAME=lo GLOO_SOCKET_IFNAME=lo
export NO_PROXY=localhost,localhost,::1 no_proxy=localhost,localhost,::1
export http_proxy=http://localhost:1 https_proxy=http://localhost:1 all_proxy=http://localhost:1
export HTTP_PROXY="$http_proxy" HTTPS_PROXY="$https_proxy" ALL_PROXY="$all_proxy"
python_bin="$ROOT/.venv-vllm/bin/python"
wall_s=$("$python_bin" -B -c 'import json; w = json.load(open("stage.json"))["wall_s"]; assert type(w) is int and w > 4; print(w)')
mkdir outputs
/usr/bin/timeout -k 1s "$((wall_s-4))s" "$python_bin" -Bu driver.py
/usr/bin/sha256sum --quiet -c stage.sha256
/usr/bin/sha256sum outputs/qwen.json run_record.json >results.sha256
/usr/bin/sha256sum --quiet -c results.sha256
