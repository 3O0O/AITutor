#!/bin/bash
# Run once on ${CLUSTER_HOST:?} after checks, from the project root.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
r=option1-runs/stage0
test "$(hostname -s)" = ${CLUSTER_HOST:?}
test ! -e "$r/job.id"
test ! -e "$r/started"
test -z "$(squeue -h -u "$USER" --name=opt1-stage0-all -o '%i')"
test "$(squeue -h -u "$USER" -p gpu -o '%i' | wc -l)" -lt 3
for path in "$r"/{lt_prompts,lt_judge_prompts,lt_cpu_inputs,mtb_public,mtb_evaluator,edu_prefix_TR,edu_prefix_E,edu_post_inputs}.json "$r"/stage0_packets/{*.md,sealed_keys/*.json}; do
  test -s "$path"
done
for path in option1-code/{lt_b,mtb_gpu,mtb_prep,edu_gpu,supervise}.py; do
  .venv/bin/python -IB -c 'import ast,sys;ast.parse(open(sys.argv[1]).read())' "$path"
done
bash -n option1-code/stage0.sbatch
mkdir "$r/submission"
sha256sum option1-code/*.{py,sh,json,sbatch} "$r"/*.json "$r"/summary/*.json "$r"/stage0_packets/{*.md,sealed_keys/*.json} > "$r/frozen.sha256"
id=$(sbatch --parsable option1-code/stage0.sbatch)
id=$(printf '%s' "$id" | cut -d';' -f1)
[[ "$id" =~ ^[0-9]+$ ]]
printf '%s\n' "$id" | tee "$r/job.id"
/usr/local/bin/scontrol show job -o "$id" > "$r/submission/job.control"
squeue -j "$id" -h -o '%i|%j|%T|%r|%S'
