#!/bin/bash
# Must only be run on the complete, authenticated, successful new chain.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export PYTHONDONTWRITEBYTECODE=1
shasum -a 256 -c protocol/repair_controller.sha256
python3 -B ops/recovery.py check
python3 -B ../route1_preflight/experiment/decision.py results/teach recovery/results/probe recovery/results/remaining results/decision.json
python3 -B stats/discovery.py results/decision.json inventory/roster64.json results/diagnostic.json
