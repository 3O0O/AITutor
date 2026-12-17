#!/bin/sh
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -eu
umask 077
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
py="${C192_PYTHON:-${HOME:?}/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3}"
shasum -a 256 -c SHA256SUMS >/dev/null
"$py" -B stats/replay.py "$@"
shasum -a 256 -c SHA256SUMS >/dev/null
echo "Offline evidence verification complete."
