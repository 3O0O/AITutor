#!/bin/bash
#SBATCH -A default
#SBATCH -p gpu
#SBATCH --qos=gpu_queue
#SBATCH --nodes=1
#SBATCH --gres=gpu:nvidia_h100_80gb_hbm3:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=00:55:00
#SBATCH --export=NONE
#SBATCH -o ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/logs/%x-%j.out
#SBATCH -e ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/logs/%x-%j.err
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=42 PYTHONNOUSERSITE=1 TOKENIZERS_PARALLELISM=false
export HF_HOME="$PWD/outputs/hfcache" XDG_CACHE_HOME="$PWD/outputs/cache" OMP_NUM_THREADS=4
export PYTHONPATH="$PWD/src"
export TMPDIR="$PWD/outputs/tmp/$SLURM_JOB_ID"
mkdir -p "$TMPDIR"
harness="$PWD/src/h100_benchmarks"
candidate=""
if [[ $1 == --release ]]; then
  candidate=$2
  [[ $candidate =~ ^[0-9a-f]{64}$ ]]
  shift 2
  harness="$PWD/src/wave5-releases/$candidate"
  (cd "$harness" && sha256sum -c SHA256SUMS >/dev/null)
fi
"$PWD/.venv/bin/python" -IB "$PWD/src/h100_benchmarks/wave5_provenance.py" "$harness" "$@"
now=$(date +%s)
end=${SLURM_JOB_END_TIME:-}
if [[ ! $end =~ ^[0-9]+$ ]]; then
  end=$(date -d "$(squeue -h -j "$SLURM_JOB_ID" -o %e)" +%s)
fi
# Leave five minutes for the final transaction, scoring and shutdown.
reserve=300
export WAVE_DEADLINE=$(( end - reserve ))
if (( WAVE_DEADLINE > now + 3000 )); then export WAVE_DEADLINE=$(( now + 3000 )); fi
if (( WAVE_DEADLINE <= now )); then echo "No compute time left" >&2; exit 1; fi
echo "slice=$SLURM_JOB_ID end=$end compute_deadline=$WAVE_DEADLINE"
py="$PWD/.venv/bin/python"
test -s outputs/canary.json
if [[ $1 == eduardo ]]; then
  shift
  "$py" -Bu src/h100_benchmarks/eduardo.py "$@"
  if [[ $1 == cold ]]; then
    exec "$py" -Bu src/h100_benchmarks/eduardo_score.py
  elif [[ $1 == post ]]; then
    tag=$(sha256sum "${!#}" | cut -d" " -f1)
    exec "$py" -Bu src/h100_benchmarks/eduardo_score.py --phase "$tag"
  fi
  exit 0
fi
if [[ ${2:-} == Omni-* || ${2:-} == Eduardo-* ]]; then py="$PWD/.venv-omni/bin/python"; fi
if [[ $1 == lt-baselines ]]; then
  export WAVE3_BLIND_COMPILER=Qwen2.5-7B-Instruct
  exec "$PWD/.venv-vllm/bin/python" -Bu src/h100_benchmarks/lt_comparators.py "$2"
fi
if [[ $1 == controls || ( $1 == rollout && ( $2 == vceg || $2 == ignore-response ) ) ]]; then
  py="$PWD/.venv-vllm/bin/python"
  WAVE3_BLIND_COMPILER=$("$py" -IB -c 'import json; print(json.load(open("outputs/vceg-12item-canary.json")).get("compiler","Qwen2.5-7B-Instruct"))')
  if [[ -n $candidate ]]; then WAVE3_BLIND_COMPILER=Qwen2.5-Math-7B-Instruct; fi
  export WAVE3_BLIND_COMPILER
fi
case "$1" in
  controls)
    "$py" -Bu "$harness/controls.py" "$2" "$3"
    if [[ $2 == lt ]]; then names=(vceg r u PLCD CLEAR-Mem RegulaTutor); else names=(vceg prompt_only); fi
    for arm in "${names[@]}"; do "$py" -Bu src/h100_benchmarks/score.py "$2" "$3" "$arm"; done
    exit 0 ;;
  rollout|score) mode="$1"; shift; exec "$py" -Bu "$harness/$mode.py" "$@" ;;
esac
"$py" -Bu src/h100_benchmarks/run.py "$@"
if [[ $1 == lt || -f outputs/canary.json ]]; then
  score_py="$py"
  if [[ -e outputs/canary.json ]]; then score_py="$PWD/.venv/bin/python"; fi
  "$score_py" -Bu src/h100_benchmarks/score.py "$1" "$2" "$3"
fi
