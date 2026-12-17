#!/bin/bash
# Offline. Requires only the local frozen archive and Python 3.9+ stdlib.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export TMPDIR="$PWD" PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
python3 -BS verify.py --manifest
python3 -BS operational.py
python3 -BS mk_hard.py
python3 -BS analyze.py
python3 -BS checks.py
python3 -BS verify.py
python3 -BS tables.py
python3 -BS format_probe.py
