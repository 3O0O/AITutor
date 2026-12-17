#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd "$(dirname "$0")"
remote=${CLUSTER_DATA_ROOT:?}/projects/acl-calib-20261217-0013
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
opt=(-S "$HOME/.ssh/${SSH_SOCKET:?}" -o BatchMode=yes -o ControlMaster=no -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ProxyCommand=false)
ssh "${opt[@]}" -O check "$host"
test ! -e raw/retrieved.sha
ids=$(cat logs/{E1,E3,H7,regrade}.job|paste -sd, -)
[[ "$ids" =~ ^[0-9]+,[0-9]+,[0-9]+$ ]]
ssh "${opt[@]}" "$host" "cd $remote && (cd easy && sha256sum --quiet -c frozen.sha) && (cd hard && sha256sum --quiet -c frozen.sha) && sacct -j $ids -nP -o JobID,JobName,Partition,State,ExitCode,ElapsedRaw,Submit,Start,End,AllocTRES,ReqTRES">logs/sacct.psv

files='easy/results/E[13].*.json hard/results/H7.*.json easy/logs/*.out easy/logs/*.err hard/logs/*.out hard/logs/*.err'
ssh "${opt[@]}" "$host" "cd $remote && sha256sum $files">logs/remote.sha
python3 -BS -c 'from accounting import *
paths=[t.split("  ")[1] for t in Path("logs/remote.sha").read_text().splitlines()]
expected=set()
for k in program:
 root="hard/" if k=="H7" else "easy/"
 for tail in ("cold","class","final","score"):expected.add(root+"results/"+k+"."+tail+".json")
 for tail in ("out","err"):expected.add(root+"logs/"+job(k)+"."+tail)
assert set(paths)==expected and len(paths)==len(expected)'
ssh "${opt[@]}" "$host" "cd $remote && tar -cf - $files"|tar -xkmf - -C raw
python3 -BS -c 'from accounting import *
import hashlib
with open("raw/retrieved.sha","x") as f:
 for line in Path("logs/remote.sha").read_text().splitlines():
  h,path=line.split("  ");file="raw/"+path
  assert hashlib.sha256(Path(file).read_bytes()).hexdigest()==h
  print(h+"  "+file,file=f)'
ssh "${opt[@]}" "$host" "cd $remote; tar -cf - auditcpu/sealed.sha auditcpu/regrade.sbatch auditcpu/116456.out auditcpu/116456.err auditcpu/*/results/*.score.json"|tar -xkmf - -C raw
python3 -BS operational.py
