"""Reconstruct exact membership and numerical consistency of every Track 2 result."""
from src.track2 import read, splits, MODELS, SOURCE, OUT, person_mean
import numpy as np
import pandas as pd
import json

def verify():
    checks={}
    for name in SOURCE:
        frame,_,manifest=read(name)
        actual=json.loads((OUT/f't2_{name}_manifest.json').read_text())
        summary=pd.read_csv(OUT/f't2_{name}.csv')
        assert all(actual[k]==v for k,v in manifest.items())
        for mode in ['primary','calendar','relaxed','full']:
            tr,va,te,g,cut=splits(frame,mode)
            assert not np.any((te&va)|(tr&te)|(tr&va))
            assert not (set(frame.u[tr])&set(frame.u[te]) or set(frame.u[tr])&set(frame.u[va]) or set(frame.u[te])&set(frame.u[va]))
            if mode=='calendar':
                assert frame.t[tr].max()<frame.t[va].min() and frame.t[va].max()<frame.t[te].min()
            d=pd.read_csv(OUT/f'oof_predictions/t2_{name}_{mode}.csv.gz')
            idx=np.flatnonzero(te)
            assert np.array_equal(d.row,idx)
            assert np.array_equal(d.y,frame.y.to_numpy()[idx])
            assert np.array_equal(d.u,frame.u.to_numpy()[idx])
            assert not frame.terminal.to_numpy()[idx].any()
            if mode!='full': assert frame.unseen.to_numpy()[idx].all()
            for model in MODELS:
                assert d[model].between(0,1).all()
                line=summary[(summary['mode']==mode)&(summary.axis=='all')&(summary.metric=='brier')&(summary.model==model)].iloc[0]
                assert line.n==len(d) and line.N==d.u.nunique()
                assert abs(person_mean(d.u,(d[model]-d.y)**2)-line.value)<1e-8
            assert np.array_equal(d.T2,d[actual[mode]['best']['T2']])
            assert np.array_equal(d.Bstar,d[actual[mode]['best']['Bstar']])
            checks[f'{name}/{mode}']=dict(n=len(d),N=int(d.u.nunique()),
                n_unseen_in_train=int((~frame.q[te].isin(frame.q[tr])).sum()),
                n_cold=int((d.L==0).sum()),n_no_prior_matching_kc=int((d.kc_gap=='cold').sum()))
        if name==SOURCE[0]:
            g=pd.read_csv(OUT/'oof_predictions/t2_terminal.csv')
            assert len(g)==g.u.nunique()==1000
            assert (g.y==0).all()
            assert np.array_equal(g.fold,frame.split.to_numpy()[g.row])
            assert np.array_equal(g.diagnosis,frame.label.to_numpy()[g.row])
            assert frame.gold_target.to_numpy()[g.row].all() and frame.terminal.to_numpy()[g.row].all()
            checks['gold']=g.diagnosis.value_counts().to_dict()
    (OUT/'t2_verified.json').write_text(json.dumps(checks,indent=2))
    print(json.dumps(checks,indent=2))
if __name__=='__main__':
    verify()
