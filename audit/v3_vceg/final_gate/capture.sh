#!/bin/bash
# Post-run retrieval only. No remote writes.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")"
umask 077
test -s archive/judged.sha
test ! -e raw/retrieved.sha
remote=${CLUSTER_DATA_ROOT:?}/projects/acl-gate-20261216-2328
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
opts=(-S "$HOME/.ssh/${SSH_SOCKET:?}" -o BatchMode=yes -o ControlMaster=no -o ForwardAgent=no -o StrictHostKeyChecking=yes -o ProxyCommand=false)
ssh "${opts[@]}" -O check "$host"
ids=$(paste -sd, archive/jobs)
[[ "$ids" =~ ^[0-9]+(,[0-9]+)*$ ]]
ssh "${opts[@]}" "$host" "cd $remote && sha256sum -c --quiet frozen.sha && sacct -j $ids -nP -o JobID,JobName,Partition,State,ExitCode,ElapsedRaw,Submit,Start,End,AllocTRES,ReqTRES" > logs/sacct.psv
python3 -BS accounting.py
ssh "${opts[@]}" "$host" "cd $remote && sha256sum results/b??.*.json claims/b??/owner logs/*.out logs/*.err" > logs/remote.sha
python3 -BS -c 'from screen import *
files=[t.split("  ")[1] for t in Path("logs/remote.sha").read_text().splitlines()]
assert set(s for s in files if s.startswith("results/"))==set("results/"+k+"."+ext+".json" for ext in ["final","class","score"] for k in read("inputs/blocks.json"))
assert all(re.fullmatch(r"(results/b[0-9]{2}\.(class|score|final)\.json|claims/b[0-9]{2}/owner|logs/[0-9]+\.(out|err))",s) for s in files)'
mkdir -p raw/claims raw/logs
ssh "${opts[@]}" "$host" "cd $remote && tar -cf - results/b??.*.json claims/b??/owner logs/*.out logs/*.err" | tar -xkmf - -C raw
python3 -BS -c 'from screen import *
for line in Path("logs/remote.sha").read_text().splitlines():
 h,f=line.split("  ");v=Path("raw")/f;assert sha(v)==h
 if f.startswith("results/"):v.rename(v.parent.parent/v.name)
with open("raw/retrieved.sha","x") as out:
 for line in Path("logs/remote.sha").read_text().splitlines():
  h,f=line.split("  ");f="raw/"+f.replace("results/","");assert sha(f)==h
  print(h+"  "+f,file=out)'
