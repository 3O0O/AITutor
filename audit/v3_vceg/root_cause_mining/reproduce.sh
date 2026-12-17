#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export TMPDIR="$PWD" PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0
for file in quant.py checks.py screens.py semantic.py deeper.py census.py crosscheck.py section5.py tables.py verify.py; do
  printf '%s\n' "$file"
  python3 -BS "$file"
done
