"""Fail closed. No SSH, no Internet, no training. Run from any directory with Python 3.12 + NumPy 2.3.5."""
from pathlib import Path
import argparse,hashlib,re,subprocess,sys

ROOT=Path(__file__).resolve().parent
TESTS=['cluster_null/test_analyze.py','paired_gate/test_gate.py','size_only/test_size.py',
       'estimate/test_estimate.py','rerank/test_rerank.py','allocation/test_precision.py',
       'interactive/test_interactive.py','cluster/test_resume.py']
SCRIPTS=['cluster_null/analyze.py','paired_gate/replay.py','paired_gate/three.py',
         'paired_gate/gain.py paired_gate/example.csv --pair-randomization',
         'size_only/size_test.py','estimate/estimate.py','estimate/estimate.py --counts estimate/example.csv',
         'rerank/discover.py','rerank/validate.py','rerank/explain.py',
         'allocation/precision.py','interactive/build.py --check','cluster/controller.py pack-check','cluster/resume.py pack']
RAW=['rerank/extract.py discovery','rerank/extract.py test','rerank/crosscheck.py']


def integrity():
    files=set()
    for row in (ROOT/'V4.sha256').read_text().splitlines():
        h,f=row.split('  ',1)
        path=ROOT/f
        if (path.resolve()!=path or path.is_absolute() and ROOT not in path.parents or f in files or
            not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=h):
            raise SystemExit('V4 integrity check failed at '+f)
        files.add(f)
    if not all(cmd.split()[0] in files for cmd in TESTS+SCRIPTS+RAW):
        raise SystemExit('incomplete manifest')
    print('V4 verified files:',len(files),flush=True)


def run(cmd):
    res=subprocess.run([sys.executable,'-I','-B',*cmd.split()],cwd=ROOT,
          text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if res.returncode:
        print(res.stdout[-2500:])
        raise SystemExit('Failed: '+cmd)
    print('OK',cmd,flush=True)
    return res.stdout


if __name__=='__main__':
    if not __debug__: raise SystemExit('Disable optimization for verification')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw',action='store_true',help='Additionally verify local source Parquet. Requires PyArrow.')
    p.add_argument('--quick',action='store_true',help='Check hashes and tests, omit full statistical recomputation.')
    args=p.parse_args()
    integrity()
    baseline=run('replay_v3.py'+(' --quick' if args.quick else '')+(' --raw' if args.raw else ''))
    old=int(re.search(r'(\d+) tests passed',baseline)[1])
    new=sum(int(re.search(r'Ran (\d+) tests?',run(test))[1]) for test in TESTS)
    if not args.quick:
        for cmd in SCRIPTS:run(cmd)
    if args.raw:
        for cmd in RAW:run(cmd)
    integrity()
    print(f'Passed {new} new + {old} earlier = {new+old} tests. No model or remote calls.')
