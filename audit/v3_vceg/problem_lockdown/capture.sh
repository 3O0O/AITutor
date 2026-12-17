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
ssh "${opts[@]}" "$host" "cd $remote && sacct -j 116304,116312 -P -o JobID,Partition,State,ExitCode,ElapsedRaw,Submit,Start,End,AllocTRES,ReqTRES" > raw/sacct.psv
python3 -BS -c 'import csv; a={z["JobID"]:z for z in csv.DictReader(open("raw/sacct.psv"),delimiter="|")};assert all(a[j]["State"]=="COMPLETED" and a[j]["ExitCode"]=="0:0" for j in ("116304","116304.batch","116312","116312.batch"))'
ssh "${opts[@]}" "$host" "cd $remote && sha256sum -c --quiet inputs.sha mtb.sha cpu4.sha && cd results && sha256sum *.json" > remote.sha
if [[ ! -f raw/grades4.json ]]; then
 ssh "${opts[@]}" "$host" "cd $remote/results && tar -cf - final0.json final1.json final2.json final3.json grades4.json done.json" | tar -xkmf - -C raw
fi
ssh "${opts[@]}" "$host" "cd $remote/results && tar -cf - mtb_native.json mtb_lrec.json" | tar -xkmf - -C raw
ssh "${opts[@]}" "$host" "cd $remote/logs && tar -cf - 116304.out 116304.err 116312.out 116312.err" | tar -xkmf - -C raw
(cd raw && shasum -a 256 -c ../remote.sha)
