#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export PYTHONDONTWRITEBYTECODE=1
python3 -B ops/capture_judge.py jmfull
test ! -e results/qualification.json
python3 -B ops/qualify.py --full >results/qualification.json
python3 -B stats/interface_patterns.py >results/patterns.json
python3 -B ops/ledger.py >logs/ledger_after_interfaces.json
python3 -B ops/qualify.py --admit-only
shasum -a 256 results/qualification.json results/patterns.json logs/ledger_after_interfaces.json protocol/formal_inputs.sha256 >protocol/qualified.sha256
date
python3 -B ops/formal_job.py qwen 14
if python3 -B -c "import json,sys;sys.exit(0 if json.load(open('results/qualification.json'))['systems']['J2']['eligible']is True else 1)"; then
 sleep 3
 python3 -B ops/formal_job.py mistral 9
fi
