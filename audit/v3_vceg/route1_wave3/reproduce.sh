#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
shasum -a 256 -c SHA256SUMS >/dev/null
python3 -B stats/offline.py "$@"
shasum -a 256 -c SHA256SUMS >/dev/null
echo "Offline replay and SHA-256 verification passed."
