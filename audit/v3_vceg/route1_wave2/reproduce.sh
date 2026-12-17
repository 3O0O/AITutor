#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
unset PYTHONOPTIMIZE PYTHONPATH
shasum -a 256 -c SHA256SUMS >/dev/null
for f in protocol/*.sha256; do shasum -a 256 -c "$f" >/dev/null; done
python3 -B stats/test_matrix.py
python3 -B stats/test_gate.py
python3 -B stats/offline.py
echo 'Wave 2 offline verification passed.'
