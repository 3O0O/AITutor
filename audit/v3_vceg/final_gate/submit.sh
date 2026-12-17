#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")"
umask 077
remote=${CLUSTER_DATA_ROOT:?}/projects/acl-gate-20261216-2328
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
opts=(-S "$HOME/.ssh/${SSH_SOCKET:?}" -o BatchMode=yes -o ControlMaster=no -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ProxyCommand=false)
ssh "${opts[@]}" -O check "$host"
test ! -e archive/submitted
tail -n +2 register.sha|shasum -a 256 -c -
python3 -BS -c 'from screen import *
for f in Path("code").glob("*.py"):compile(f.read_text(),str(f),"exec")
assert len(read("inputs/lessons.json"))>=112'
shasum -a 256 PREREG.md register.sha code/* inputs/*.json hidden/exam.json > frozen.sha
(date -u;shasum -a 256 frozen.sha freeze.py screen.py blind/rules.md archive/roster.json blind/*.jsonl blind/{guidance,action_qc}.tsv hidden/*.tsv hidden/*.json hidden/*.jsonl)>archive/design.sha
tar --no-xattrs --no-mac-metadata -cf - frozen.sha PREREG.md register.sha code/* inputs/*.json hidden/exam.json | ssh "${opts[@]}" "$host" "umask 077; cd $remote && mkdir claims && tar -kxmf - && sha256sum -c --quiet frozen.sha"
date -u > archive/submitted
for n in 0 1; do
 ssh "${opts[@]}" "$host" "cd $remote && sbatch --parsable --partition=gpu --qos=gpu_queue --gres=gpu:nvidia_h100_80gb_hbm3:1 --time=00:26:00 code/run.sbatch 1480" | tee -a archive/jobs
done
ssh "${opts[@]}" "$host" "cd $remote && sbatch --parsable --partition=debug --qos=debug_queue --gres=gpu:1 --time=00:49:00 code/run.sbatch 2850" | tee -a archive/jobs
