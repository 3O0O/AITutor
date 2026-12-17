"""Post-readout uncertainty on prespecified winner diagnostics and budget shifts."""
import json
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from discover import D, MODELS, FAMILIES, freeze, sample, to_json, values, verify_pins
from validate import boot, rounded, selected, validate

def stats(d,a,b):
    x = selected(d,a,b)
    def gap(n):
        v = values(x,n)
        return v[:,0]-v[:,1]
    v = gap(16)
    low = d['low']
    s = v[low].mean(axis=0)
    h = v[~low].mean(axis=0)
    threshold = [float(hi/(hi-lo)) if hi*lo<0 else None for lo,hi in zip(s,h)]
    order = ['raw','4','8','16','32','infinite','4_minus_32','4_minus_infinite']
    z = np.column_stack([v[:,0],*[gap(n)[:,1] for n in [4,8,16,32,None]]])
    data = np.column_stack([z,z[:,1]-z[:,4],z[:,1]-z[:,5]])
    ci = boot(data)
    return dict(A=a,B=b,accuracy_pct=(x['q'].mean(axis=0)*100).tolist(),
                level_1_3_weight=float(low.mean()),level_1_3_A_minus_B=s.tolist(),level_4_5_A_minus_B=h.tolist(),
                level_1_3_break_even_fraction=threshold,half_each=((s+h)/2).tolist(),
                A_minus_B={key:[pt,*iv] for key,pt,iv in zip(order,data.mean(axis=0),ci.tolist())})

def main():
    for name in ['validation.sha256','test.sha256']:
        verify_pins(name)
    lock = json.loads((D/'locked.json').read_text())
    out = {}
    for m in MODELS:
        d = sample(m,True)
        for f in FAMILIES:
            top = lock['dev'][m][f]['top']
            out[m+'_'+f+'_dev_top'] = stats(d,top['best_raw'],top['best_eq'])
    for f,pair in lock['locked'].items():
        for split in ['dev','test']:
            d = sample(pair['model'],split=='test')
            out[f+'_locked_'+split] = stats(d,pair['A'],pair['B'])
    freeze('explanation.json',to_json(rounded(out)))

if __name__=='__main__':
    main()
