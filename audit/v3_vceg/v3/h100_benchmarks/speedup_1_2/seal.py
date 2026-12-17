"""Bind the current offline release to the actual test run and the CPU replay."""
from pathlib import Path
import os, json, re
from wave18_candidate import manifest, release, wave3_hash, open_domain_screen
w = wave3_hash.ROOT
d = w.parent/"speedup_1_2"
build, files = release.payload()
assert build == (d/"build.sha256").read_text().strip() == release.sha(files["SHA256SUMS"])
g = w/"evidence"/build
log = (g/"pytest.log").read_text()
status = int((g/"pytest.exit").read_text())
totals = re.search(r"^(\d+) passed, (\d+) subtests passed in ([0-9.]+)s",log,re.M)
assert status==0 and totals and int(totals[1])>=1053
assert not re.search(r"(?i)\b(failed|error|skipped|deselected)\b",log)
def digest(p):
    return release.sha(p.read_bytes())
for line in files['SHA256SUMS'].decode().splitlines():
    sha, path = line.split('  ',1)
    assert release.sha(files[path]) == sha
assert len(files)-1 == len(files["SHA256SUMS"].splitlines())
screen=open_domain_screen.pilot_screen()
assert screen==json.loads((w/'evidence/public_screen_v2.json').read_bytes()) and screen["counts"]["open_domain"]==128
cpu=json.loads((g/'cpu_integration.json').read_bytes())
assert len(cpu['positives'])>=10 and len(cpu['negatives'])==8 and cpu["release_sha256"]==build
old=json.loads((d/'previous-replay.json').read_bytes())
assert dict(old,code_sha256=wave3_hash.code_hash())==json.loads((w/'replay_mtb_results.json').read_bytes())
(g/'SHA256SUMS').write_bytes(files['SHA256SUMS'])
gate=dict(code_sha256=wave3_hash.code_hash(),release_sha256=build,release_files=len(files)-1,
          manifest_sha256=manifest.MANIFEST_SHA256,pytest_sha256=digest(g/'pytest.log'),
          public_screen_sha256=digest(w/'evidence/public_screen_v2.json'),
          cpu_evidence_sha256=digest(g/'cpu_integration.json'),replay_sha256=digest(w/'replay_mtb_results.json'),
          command="audit/v3_vceg/v3/.venv/bin/python -B -m pytest -q -c audit/v3_vceg/v3/pytest.ini audit/v3_vceg/v3",
          cwd=str(w.parents[4]),env={k:os. environ[k] for k in ("PYTEST_ADDOPTS","TMPDIR","PYTHONDONTWRITEBYTECODE","PYTHONPATH")},
          pytest_exit=status,passed=int(totals[1]),subtests=int(totals[2]),seconds=float(totals[3]),
          tests={p.name:digest(p) for p in sorted(w.glob("test_*")) if p.is_file()})
(g/'gate.json').write_bytes(manifest.serialize(gate))
print(build,gate['release_files'],totals.group(0))
