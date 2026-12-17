#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/option1-runs/stage0
j=$(cat job.id)
[[ "$j" =~ ^[0-9]+$ ]]
date -Is
squeue -u "$USER" -h --name=opt1-stage0-all -o '%i|%j|%T|%r|%M|%S|%N'
sacct -j "$j" -n -P --format=JobIDRaw,JobID,State,ExitCode,ElapsedRaw,AllocCPUS,AllocTRES,Start,End,MaxRSS | tee summary/accounting.psv
if test -s "slurm-$j.stdout"; then
  grep -E '^(BEGIN |END |FINISHED |ALLOCATED |mtb |EDU |LT |Loaded )' "slurm-$j.stdout" | tail -5 | cut -c1-420 || true
fi
if test -s gpu_samples.jsonl; then tail -1 gpu_samples.jsonl; fi
if test -s "slurm-$j.stderr"; then
  grep -E '^(Traceback|[a-zA-Z0-9_.]*(Error|Exception):|slurmstepd:)' "slurm-$j.stderr" | tail -6 | cut -c1-240 || true
fi
if test -f complete; then
  test "$(cat complete)" = "$j"
  (cd ../.. && sha256sum --quiet -c option1-runs/stage0/frozen.sha256)
  printf 'Completion marker and frozen hashes checked\n'
fi

if test -s complete; then
  cd ../..
  source option1-code/offline.sh
  .venv/bin/python -Bu option1-code/mtb_verify.py
  .venv/bin/python -Bu option1-code/reconcile.py
fi
