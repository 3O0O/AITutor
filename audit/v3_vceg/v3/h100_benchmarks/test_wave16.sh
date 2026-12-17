#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/.wave5-tests" PYTHONPATH="$PWD/../../../..:$PWD"
manifest=$(python3 -B -c 'import json,wave16_build as b; print(json.dumps(b.manifest()))')
../.venv/bin/pytest -p no:cacheprovider -q --basetemp="$PWD/.wave5-tests/pytest-wave16" ../formal_v3/tests ../epistemic_v3/tests ../gate1_v3/tests ../p2_factorial/tests test_wave{5,6,7,9,10,11,12,13,14,15,16}_candidate.py >.wave5-tests/wave16-suite.log 2>&1
python3 -B - "$manifest" <<'PY'
import json,re,sys
from pathlib import Path
from wave16_build import manifest
m=manifest()
assert m==json.loads(sys.argv[1])
suite=Path(".wave5-tests/wave16-suite.log").read_text().strip().splitlines()[-1]
assert re.fullmatch(r"\d+ passed, 111 subtests passed in [\d.]+s",suite),suite
Path("wave16-tested-build.json").write_text(json.dumps(dict(manifest=m,suite=suite),indent=2)+"\n")
print(suite,m["code"])
PY
