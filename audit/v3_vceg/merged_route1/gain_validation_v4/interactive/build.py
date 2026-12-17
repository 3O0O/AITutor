"""Build the stand-alone classroom exchange demo, or verify it without writing."""
import argparse
import collections
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
GATE = HERE.parent/'paired_gate'
TARGET = HERE/'secsa_筛题与课堂重排.html'
sys.path.insert(0,str(GATE))
import gain
import replay

def point(rows,cap,saved=None):
    r=gain.audit(rows,n=16,cap=cap)
    if saved is not None:
        gain.require(r==saved,'reference snapshot changed')
    chosen=[row for row in rows if row[1]<=cap]
    fixed=sum(y-x for _,x,y in chosen if y>cap)
    delta=r['y_hits']-r['x_hits']
    off,w=gain.poly(chosen,16,cap,'pair_screen')
    # Make rounded values close to 100% distinguishable from exact equality.
    tests=[]
    for k in gain.KEYS:
        item=r['tests'][k]
        sure=item['critical_max_x']>=off+len(w)-1
        tests.append([item['false_rejection'],item['stored_orientation_p'],sure])
    return dict(n=r['accepted'],x=r['x_hits'],y=r['y_hits'],fixed=fixed,rest=delta-fixed,
                counts=[r['fixed'],r['informative'],r['ties'],len(rows)-r['accepted']],tests=tests)

def prepare():
    data=replay.data()
    snapshots=json.loads((GATE/'results.json').read_text())
    tables={}
    for family in ['N_TR','N_C']:
        rows=data[family]
        grid=collections.Counter((x,y) for _,x,y in rows)
        coords=[[x,y,c] for (x,y),c in sorted(grid.items())]
        rec=dict(grid=coords,states=[[],[]])
        for reverse,batch in enumerate([rows,[(i,y,x) for i,x,y in rows]]):
            refs={12:snapshots[family]['reversed' if reverse else 'N_first']}
            if not reverse:
                refs[16]=snapshots[family]['unfiltered']
            for cap in range(17):
                rec['states'][reverse].append(point(batch,cap,refs.get(cap)))
        tables[family]=rec
    gain.require(gain.KEYS==('answer','answer_screen','pair','pair_screen'),'test order')
    return tables

def render(data):
    tpl=(HERE/'page.tpl').read_text(encoding='utf-8')
    token='__PAIR_COUNTS__'
    gain.require(tpl.count(token)==1,'missing data block')
    payload=json.dumps(data,separators=(',',':'),allow_nan=False)
    gain.require('<' not in payload,'unsafe payload')
    return tpl.replace(token,payload).encode('utf-8')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true',help='read-only verification')
    args=p.parse_args()
    out=render(prepare())
    if args.check:
        gain.require(TARGET.read_bytes()==out,'HTML drift')
        print('PASS 68 settings and 6 reference snapshots, exact document match')
    else:
        TARGET.write_bytes(out)
        print('Built',TARGET.name,len(out),'bytes')

if __name__=='__main__':
    main()
