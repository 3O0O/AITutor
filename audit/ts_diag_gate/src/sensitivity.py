"""Post hoc decomposition for interpretation only. Does not modify any gate or fit."""
from .track2 import SOURCE,read,splits,boot
from .common import frozen,inroot
import pandas as pd
import numpy as np

def run():
    frozen()
    tab=[]
    for src in SOURCE:
        f,_,_=read(src)
        for mode in ('primary','calendar'):
            tr,va,te,_,_=splits(f,mode)
            d=pd.read_csv(inroot('results/oof_predictions/t2_'+src+'_'+mode+'.csv.gz'))
            assert np.array_equal(f.index[te].values,d.row.values)
            known=f.loc[te,'q'].isin(f.loc[tr,'q']).values
            for k in [True,False]:
                s=d.loc[known==k]
                if s.empty:continue
                gain=((s.Bstar-s.y)**2-(s.T6-s.y)**2).values
                z=boot(s,{'gain':gain})['gain']
                tab.append(dict(dataset=src,mode=mode,training_item='seen' if k else 'unseen',total=len(d),**z))
    pd.DataFrame(tab).drop(columns='p_boot').to_csv(inroot('results/calendar_descriptive.csv'),index=False)
if __name__=='__main__':run()
