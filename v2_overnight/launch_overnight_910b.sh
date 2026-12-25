#!/usr/bin/env bash
# Fail before detaching on any preflight error. Resolve relative paths from the repo.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
runner=(python3 -B -u -m v2_overnight.run_overnight_v2)
train=${GSM8K_TRAIN:-}
worker_waves=1,2,4
foreground=false
sealed=false
while (($#)); do
    case "$1" in
        --output-dir|--output-dir=*)
            echo "Use OUTPUT_DIR for this launcher." >&2
            exit 2 ;;
        --waves|--waves=*) foreground=true; runner+=("$1") ;;
        --allow-sealed) sealed=true; runner+=("$1") ;;
        --observer-model|--observer-model=*) worker_waves=1,2,3,4; runner+=("$1") ;;
        -h|--help) exec "${runner[@]}" --help ;;
        --gsm8k-train|--gsm8k-train-path)
            if (($# < 2)) || [[ $2 == --* ]]; then
                echo "Missing training path argument" >&2
                exit 2
            fi
            train=$2
            shift ;;
        --gsm8k-train=*|--gsm8k-train-path=*) train=${1#*=} ;;
        *) runner+=("$1") ;;
    esac
    shift
done
# An empty path would become "." in argparse. Omit it to use the HF dataset.
if [[ -n $train ]]; then
    runner+=(--gsm8k-train-path "$train")
fi

output=${OUTPUT_DIR:-v2_overnight/runs/overnight_v2_2_1}
if [[ $foreground == true ]]; then
    # Explicit waves run synchronously. The CLI requires both --allow-sealed
    # and --resume for calibration and extension, and enforces pilot readiness.
    exec "${runner[@]}" --output-dir "$output"
fi
if [[ $sealed == true ]]; then
    echo "Use explicit --waves for sealed evaluation." >&2
    exit 2
fi
runner+=(--output-dir "$output" --resume)
"${runner[@]}" --waves 0

log="$output/overnight-$(date -u +%Y%m%dT%H%M%SZ).log"
# Preserve progress and exit status without persisting native library paths,
# service responses, shell arguments or tracebacks from third-party code.
nohup bash -c '
    "$@" 2>&1 | while IFS= read -r line; do
        if [[ $line =~ ^(Wave\ [1-4]|Stage\ [AB])([[:space:]_[:alnum:].-]+)$ ]]; then
            printf "%s\n" "$line"
        elif [[ $line =~ ^([[:alnum:]_.]+(Error|Exception)): ]]; then
            printf "%s\n" "${BASH_REMATCH[1]}"
        fi
    done
    status=${PIPESTATUS[0]}
    printf "Exit status %d\n" "$status"
    exit "$status"
' overnight "${runner[@]}" --waves "$worker_waves" </dev/null >>"$log" 2>&1 &
worker_pid=$!
printf 'Waves %s worker PID %d. Log %s\n' "$worker_waves" "$worker_pid" "${log##*/}"
sleep 2
if kill -0 "$worker_pid" 2>/dev/null; then
    echo "Worker is running."
elif wait "$worker_pid"; then
    echo "Worker already completed."
else
    echo "Worker stopped during startup. Check the launch log." >&2
    exit 1
fi
