#!/bin/sh
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
PYTHON="${PLOT_PYTHON:-${HOME:?}/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3}"
exec "$PYTHON" -B fig123.py "$@"
