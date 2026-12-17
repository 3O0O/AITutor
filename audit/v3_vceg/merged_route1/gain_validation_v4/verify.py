"""Run a clean snapshot replay, an independent rational implementation and offline controls."""
import csv, hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest(p):
    return {name:v for v,name in (s.split('  ',1) for s in p.read_text().splitlines() if s)}
def run(p,wd,*args):
    env={'HOME':str(wd),'TMPDIR':str(wd),'PATH':os.defpath,'LANG':'en_US.UTF-8','OPENBLAS_NUM_THREADS':'1'}
    return subprocess.run([sys.executable,'-I','-B',str(p),*map(str,args)],env=env,cwd=wd,capture_output=True,encoding='utf8',check=True).stdout
def main():
    if not __debug__:raise SystemExit('Assertions required')
    sources=manifest(ROOT/'archive/inputs.sha256')
    assert all(sha(ROOT/f)==d and not (ROOT/f).is_symlink() for f,d in sources.items())
    expected=manifest(ROOT/'archive/reference/expected.sha256')
    dest=ROOT/'results'
    dest.mkdir(exist_ok=True)
    (ROOT/'runtime').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'runtime') as temp:
        tmp=Path(temp)
        for f in (ROOT/'archive/input').iterdir():shutil.copyfile(f,tmp/f.name)
        shutil.copyfile(ROOT/'archive/code/assess.py',tmp/'assess.py')
        assert not any((tmp/f).exists() for f in expected)
        try:
            run(tmp/'assess.py',tmp)
            hashes={f:sha(tmp/f) for f in expected}
            print('Exact archived CSV hashes matched',sum(hashes[f]==d for f,d in expected.items()),'/',len(expected))
            for f,d in expected.items():
                if hashes[f]!=d:raise ValueError('Output differs from historical snapshot: '+f)
            a=json.loads(run(ROOT/'checks/independent.py',tmp))
            (tmp/'rational.json').write_text(json.dumps(a,sort_keys=True,indent=2)+'\n')
            run(ROOT/'code/bridge.py',tmp,tmp)
            print(run(ROOT/'protocol/confirm.py',tmp,'selftest').strip())
            q=json.loads(run(ROOT/'checks/negative_controls.py',tmp))
            (tmp/'unit_tests.json').write_text(json.dumps(q,sort_keys=True,indent=2)+'\n')
        except subprocess.CalledProcessError as ex:
            print(ex.stderr,file=sys.stderr);raise
        def get(file,sample,stat):
            with (tmp/file).open() as stream:
                return float(next(x for x in csv.DictReader(stream) if x['stat']==stat and x['sample']==sample)['mean_x100'])
        comparisons=[]
        for t in ('same','transfer'):
            comparisons.append((get('cold.csv',t+':8+8','Eq4'),a['cold'][t]['split_8_8']))
        for model in a['post']:
            for s,t in [('Eq4_16','all_16'),('Eq4_4','groups_of_4'),('4_minus_16','after_minus_before')]:
                comparisons.append((get('post_budget.csv',model,s),a['post'][model][t]))
        for s,t in [('Eq4_whole','separate'),('Eq4_mix','reallocated')]:
            comparisons.append((get('retest.csv','all',s),a['transfer_sources'][t]))
        assert len(comparisons)==16 and all(abs(u-100*v)<1e-6 for u,v in comparisons)
        assert all(sha(ROOT/f)==d for f,d in sources.items())
        for f in [*expected,'rational.json','coefficients.csv','bridge.json','unit_tests.json']:
            if (dest/f).is_symlink():raise ValueError('output symlink')
            os.replace(tmp/f,dest/f)
        info=dict(snapshot_outputs=len(hashes),rational_checks=len(comparisons),negative_fixtures=len(q['bad_inputs_rejected']),
                  historical_only=True,external_trials_run_by_replay=0)
        (dest/'replay.json').write_text(json.dumps(info,indent=2)+'\n')
        print(json.dumps(info))
if __name__=='__main__':main()
