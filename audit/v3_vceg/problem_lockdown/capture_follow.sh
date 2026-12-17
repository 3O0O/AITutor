#!/bin/bash
# Run from the audit directory after both submitted jobs exit.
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
ssh "${opts[@]}" "$host" "cd $remote && sacct -j 116318,116322 -P -o JobID,Partition,State,ExitCode,ElapsedRaw,Submit,Start,End,AllocTRES,ReqTRES" > raw/sacct_follow.psv
python3 -BS -c 'import csv; a={z["JobID"]:z for z in csv.DictReader(open("raw/sacct_follow.psv"),delimiter="|")};assert all(a[j]["State"]=="COMPLETED" and a[j]["ExitCode"]=="0:0" for j in ("116318","116318.batch","116322","116322.batch"))'
ssh "${opts[@]}" "$host" "cd $remote && sha256sum -c --quiet inputs.sha follow.sha claim.sha && sha256sum follow/*.json mtb/output_*.json logs/1163{18,22}.{out,err}" > follow_remote.sha
if [[ ! -f follow/scores.json ]]; then
 ssh "${opts[@]}" "$host" "cd $remote && tar -cf - follow/*.json" | tar -xkmf -
fi
ssh "${opts[@]}" "$host" "cd $remote && tar -cf - mtb/output_*.json" | tar -xkmf -
ssh "${opts[@]}" "$host" "cd $remote/logs && tar -cf - 116318.out 116318.err 116322.out 116322.err" | tar -xkmf - -C raw
sed 's@  logs/@  raw/@' follow_remote.sha | shasum -a 256 -c -
