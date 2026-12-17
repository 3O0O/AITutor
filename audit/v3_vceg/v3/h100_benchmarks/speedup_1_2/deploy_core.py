"""Publish exactly two tested production files. Run on the Mac once with the old watcher stopped."""
from phase1_sync import R, H, HELPER, sha
from pathlib import Path
import subprocess, io, tarfile, hashlib, json, shlex
d=H/"speedup_1_2"
build=(d/"build.sha256").read_text().strip()
gate=json.loads((H/"wave18_candidate/evidence"/build/"gate.json").read_bytes())
assert gate["release_sha256"]==build and gate["passed"]>=1053 and gate["pytest_exit"]==0
prod=(d/"production-before-test.sha256").read_text()
names=["wave.sbatch","advance.py"]
assert all(sha(H/name)+"  "+name+"\n" in prod for name in names)
sums="".join(sha(H/n)+"  "+n+"\n" for n in names)
(d/"production.sha256").write_text(sums)
bundle=io.BytesIO()
with tarfile.open(fileobj=bundle,mode="w:gz") as tf:
    for name in names+["production.sha256"]:
        data=(d/name if name=="production.sha256" else H/name).read_bytes()
        entry=tarfile.TarInfo(name)
        entry.mode=0o644
        entry.size=len(data)
        tf.addfile(entry,io.BytesIO(data))
cmd=f"""set -euo pipefail
umask 077
cd {R}
[[ $(pwd -P) == {R} && $(hostname -s) == <CLUSTER_HOST> ]]
[[ ! -L logs/dispatch.lock && ! -L logs && ! -L src && ! -L src/h100_benchmarks ]]
exec 9<>logs/dispatch.lock
flock -n 9
test ! -s logs/dispatch.lock
test ! -e logs/dispatch-intent.json
printf '%s  logs/phase1-hold.json\\n' '{sha(d/"phase1-hold.json")}' | sha256sum -c -
cd src/h100_benchmarks
[[ ! -L advance.py && ! -L wave.sbatch ]]
printf '%s  advance.py\\n%s  wave.sbatch\\n' '{sha(d/"advance.py.before")}' '{sha(d/"wave.sbatch.before")}' | sha256sum -c -
tmp=$(mktemp -d .speedup.XXXXXXXX)
tar -xzf - -C "$tmp"
(cd "$tmp" && printf '%s  production.sha256\\n' '{sha(d/"production.sha256")}' | sha256sum -c - && sha256sum -c production.sha256 && bash -n wave.sbatch && python3 -B -c 'import ast; ast.parse(open("advance.py").read())')
for f in wave.sbatch advance.py; do
    chmod --reference="$f" "$tmp/$f"
    mv -T "$tmp/$f" "$f"
done
sha256sum -c "$tmp/production.sha256"
mv -T "$tmp/production.sha256" ../../logs/speedup-1-2-production.sha256
rmdir "$tmp"
date -Is
"""
subprocess.run([HELPER,"ensure","slurm"],check=True)
p=subprocess.run([HELPER,"exec","slurm","--","bash","-c",cmd],input=bundle.getvalue(),stdout=subprocess.PIPE,check=True)
(d/"production-deploy.log").write_bytes(p.stdout)
print(p.stdout.decode())
