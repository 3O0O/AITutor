"""Read-only verification of the third release. No network or GPU. Fail closed."""
import argparse, hashlib, sys, subprocess, re, json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
opt=argparse.ArgumentParser(description=__doc__)
opt.add_argument('--quick',action='store_true',help='Only integrity checks and unit tests')
opt.add_argument('--raw',action='store_true',help='Also verify public inputs already on disk (PyArrow)')
a=opt.parse_args()
if not __debug__: raise SystemExit('Run without optimization')
total=0
def run(command,tests=False):
    global total
    res=subprocess.run([sys.executable,'-I','-B',*command.split()],cwd=ROOT,
        text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if res.returncode:
        print(res.stdout[-2800:])
        raise SystemExit('Replay failed at '+command)
    suffix=''
    if tests:
        count=int(re.search(r'Ran (\d+) tests?',res.stdout).group(1))
        total+=count
        suffix=' (%s tests)'%count
    print('OK',command+suffix,flush=True)

manifest=ROOT/'V3.sha256'
if not manifest.is_file(): raise SystemExit('Missing V3.sha256')
for line in manifest.read_text().splitlines():
    h,f=line.split('  ',1)
    path=ROOT/f
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=h: raise SystemExit('Mismatch: '+f)
print('Verified input and snapshot digests',flush=True)
for script in ['checks/stage1.py','replication/test_protocol.py','labels/test_audit.py','score_audit/test_audit.py',
               'selection/test_selection.py','selection/test_train.py','upstream/test_replicate.py',
               'selection/test_stress.py','replication/test_power.py','replication/test_joint.py']:
    run(script,True)
print(total,'tests passed',flush=True)
run('replication/decision.py --counts replication/example.csv')
run('replication/joint.py --counts replication/joint_example.csv')
if not a.quick:
    for task in ['replication/paired.py','replication/decision.py','replication/fft_check.py','labels/audit.py',
        'selection/analyze.py --check','selection/train.py --check','selection/stress.py',
        'score_audit/audit.py','upstream/replicate.py','replication/power.py','replication/joint.py']:
        run(task)
if a.raw:
    for task in ['stage1/decode_edu.py','replication/import_public.py','labels/audit.py --extract','selection/train.py --verify-source --check']:
        run(task)
print('Validation complete. No model calls or submissions.')
