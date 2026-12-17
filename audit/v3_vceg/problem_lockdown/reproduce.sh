#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD"
python3 -BS stats.py
python3 -BS budget.py
python3 -BS rm_analysis.py
python3 -BS extra_stats.py
python3 -BS verify.py
