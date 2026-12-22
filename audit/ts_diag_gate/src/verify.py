"""Integrity checks on the actual held-out predictions, including cluster and endpoint identity."""
import hashlib, json, os, re, sys, platform
from pathlib import Path
import numpy as np,pandas as pd,scipy,sklearn,matplotlib
from .common import frozen,fold,save,inroot,CFG
from .models import ALL
from .studentbench import verify_revision
from .inference import read, limits
def verify():
    frozen()
    if __debug__ is False:raise RuntimeError('Do not disable assertions.')
    rev=verify_revision()
    p=inroot('audit/sb_rows.jsonl')
    digest=hashlib.sha256(p.read_bytes()).hexdigest()
    assert digest==inroot('audit/model_input.sha256').read_text().split()[0]
    data=[json.loads(x) for x in p.read_text().splitlines()]
    info=json.loads(inroot('audit/gate0_diagnostics.json').read_text())
    assert info['commit']==rev
    scores=pd.read_csv(inroot('results/track1_metrics.csv'))
    comp=pd.read_csv(inroot('results/gate1_comparison.csv'))
    files={}; extras=[]
    for sec in ['quant','verbal']:
        for name in ['H0','H1a','H1b','H2','H2V','H2R','pair','w1','w2','w3','w5','w10']:
            d=read(sec,name)
            h=name if name in ['H0','H1a','H1b','H2','H2V'] else 'H2'
            e={r['id']:r for r in data if r['section']==sec and r['endpoint']==h}
            if name=='H2R':
                ids=set(read(sec,'H2V').id)
                e={k:r for k,r in e.items() if k in ids}
            assert set(d.id)==set(e) and d.id.is_unique
            for x in d.itertuples():
                assert (e[x.id]['y'],e[x.id]['sid'],fold(x.sid))==(x.y,x.sid,x.fold)
                assert len(e[x.id]['blocks'])==x.avail
            assert (d.groupby('sid').fold.nunique()==1).all()
            for m in set(d)&set(ALL+['Bstatic','Bstar']):
                assert d[m].between(0,1).all() and d[m+'_cal'].between(0,1).all()
                if name=='H2':
                    bs=(d[m]-d.y).pow(2).groupby(d.sid).mean().mean()
                    s=scores[(scores.section==sec)&(scores.model==m)&(scores.endpoint=='H2')].iloc[0]
                    assert abs(s.bs-bs)<1e-12
                    if m!='M2':
                        gain=bs-(d.M2-d.y).pow(2).groupby(d.sid).mean().mean()
                        est=comp[(comp.section==sec)&(comp['sample']=='H2')&(comp.baseline==m)].iloc[0]
                        assert abs(gain-est['mean'])<1e-12
            files[sec+'_'+name]=dict(n=len(d),N=d.sid.nunique())
        d=read(sec,'H2')
        for g,x in [('all',d),('order',d[d.order]),('G2',d[d.group=='G2'])]:
            # Matched comparisons of each history against ALL on exactly the same OOF keys.
            for w in [1,2,3,5,10]:
                u=read(sec,'w'+str(w)); z=u[u.id.isin(x.id)]
                assert x.id.tolist()==z.id.tolist()
                for subset,keep in [('all',np.ones(len(x),bool)),('supported',x.avail.values>=w)]:
                    if keep.sum()==0:continue
                    ci=limits(x[keep],{m:((z[m]-z.y)**2-(x[m]-x.y)**2).to_numpy()[keep] for m in ['M2','B3','B6','A2']})
                    for m,s in ci.items():extras.append(dict(section=sec,group=g,L=w,cohort=subset,model=m,**s))
        for h in ['H0','H1a','H1b','H2','H2V']:
            w=read(sec,h)
            assert np.array_equal([len(w),w.sid.nunique(),int((1-w.y).sum())],
                [info['subjects'][sec]['rows'][h][v] for v in ['n','N','errors']])
    pd.DataFrame(extras).to_csv(inroot('results/lookback_paired.csv'),index=False)
    testlog=inroot('logs/tests.log').read_text()
    assert all(re.search(f'test_L{j:02d} .* ok',testlog) for j in range(1,26))
    assert 'Ran 25 tests' in testlog and testlog.rstrip().endswith('OK')
    a=json.loads(inroot('results/llm_control_status.json').read_text())
    assert a['health_calls']==1 and a['student_requests']==0
    assert len(pd.read_csv(inroot('audit/gate0_annotation_template.csv')))==120
    save(dict(SB_commit=rev,sb_input_sha256=digest,checks='PASS',tests=25,verified_files=files,
              versions=dict(python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__,
                            pandas=pd.__version__,matplotlib=matplotlib.__version__),
              protocol_sha256=hashlib.sha256(inroot('PROTOCOL.md').read_bytes()).hexdigest(),
              freeze_utc=inroot('audit/freeze.utc').read_text().strip(),
              longtutor={s:json.loads(inroot('results/t2_'+s+'_manifest.json').read_text()) for s in ['XES3G5M','MOOCRadar']}),
         'audit/data_manifest.json')
    print('Verified',len(files),'StudentBench OOF files, all 25 tests, pinned archive, derived input, all held-out Brier differences.')
if __name__=='__main__':verify()
