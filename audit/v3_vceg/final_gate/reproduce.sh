#!/bin/bash
# Local only. Deliberately does not call sbatch, ssh, an LLM or a model server.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 TMPDIR="$PWD"
python3 -BS verify.py --hash
python3 -BS accounting.py
python3 -BS judge_check.py
python3 -BS analyze.py
python3 -BS diagnostics.py
python3 -BS headroom.py
python3 -BS rescore.py
python3 -BS verify.py
