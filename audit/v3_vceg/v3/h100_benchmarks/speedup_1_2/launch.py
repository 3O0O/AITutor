from phase1_sync import remote, H, sha
d=H/"speedup_1_2"
build=(d/"build.sha256").read_text().strip()
assert (H/"wave18_candidate/evidence"/build/"remote_smoke.log").is_file()
production={line.split()[1]:line.split()[0] for line in (d/"production.sha256").read_text().splitlines()}
config=dict(hold_sha=sha(d/"phase1-hold.json"),production=production,build=build)
script="\n".join(f"{k}={v!r}" for k,v in config.items())+"\n"+(d/"transfer_slots.py").read_text()
cmd=f"""set -euo pipefail
python3 -B - <<'ADMIN'
{script}
ADMIN
cd wave18-releases/{build}
for arm in canary16 qwen tutorrl; do bash submit.sh "$arm"; done
date -Is
squeue -h -u <CLUSTER_USER> -o '%i|%j|%T|%M|%l|%r'
"""
with (d/"launch.log").open("xb") as out:
    remote("bash","-ec",cmd,target=out)
