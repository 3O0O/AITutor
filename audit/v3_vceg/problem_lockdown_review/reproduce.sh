#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
for step in history answers detail decision stress verify; do
  python3 -BS "$step.py"
done
