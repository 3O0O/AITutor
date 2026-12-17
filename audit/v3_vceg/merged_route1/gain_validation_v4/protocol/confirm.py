"""Prospective validation only. Standard library. No model calls or retrieval.
freeze  : one reviewed, eligible unique_id per line, before any new predictions.
score   : frozen IDs, its independently recorded digest, a paired count CSV.
selftest: deterministic math and fail-closed checks. No experimental outputs.
"""
import argparse, csv, hashlib, itertools, json, math, random
from pathlib import Path
N=192
n=16
def digest(buf):
    return hashlib.sha256(buf).hexdigest()
def h(uid):
    return digest(('secsa-math500-20261216-v1|'+uid).encode('utf-8'))
def check(cond,message):
    if not cond: raise ValueError(message)
def g(x,y):
    return (y-x)/(1-x) if y>x else y-x
def group(x,z):
    return sum(math.comb(z,i)*math.comb(n-z,4-i)*g(x/n,i/4)
               for i in range(5))/math.comb(n,4)
def values(a,b):
    x=a/n;y=b/n
    both=.5*(g(x,y)+g(y,x))
    return [(y-x), g(x,y),g(y,x),both,.5*(group(a,b)+group(b,a))-both]
def analyze(rows):
    cols=['raw_B_minus_A_pp','Eq4_A_to_B','Eq4_B_to_A','symmetric_component','k4_minus_k16']
    scores=[values(a,b) for a,b in rows]
    check(len(scores)==N,'Require 192 items')
    def mean(seq):return [100*sum(x)/N for x in zip(*seq)]
    est=mean(scores)
    rng=random.Random(4262)
    bs=[mean(rng.choices(scores,k=N)) for _ in range(10000)]
    output={}
    for key,u,v in zip(cols,est,zip(*bs)):
        t=sorted(v);output[key]=dict(mean=u,lo=t[249],hi=t[9749])
    raw=output[cols[0]];pos=output[cols[3]]
    if not (raw['lo']<=0<=raw['hi']):decision='CHECK_DRIFT'
    elif pos['lo']>2:decision='ADVANCE_TO_PAIRED_DIALOGUE_VALIDATION'
    elif pos['hi']<2:decision='STOP_EXPANSION'
    else:decision='INCONCLUSIVE'
    output['conditional_recommendation_after_protocol_QA']=decision
    return output
def main():
    ap=argparse.ArgumentParser()
    cmd=ap.add_subparsers(dest='action',required=True)
    a=cmd.add_parser('freeze');a.add_argument('eligible');a.add_argument('frozen')
    a=cmd.add_parser('score');a.add_argument('frozen');a.add_argument('frozen_sha256');a.add_argument('counts')
    cmd.add_parser('selftest')
    args=ap.parse_args()
    if args.action=='selftest':
        for i,j in itertools.product(range(17),repeat=2):
            v=values(i,j)
            check(v[3]>=-1e-9 and v[-1]>=-1e-9,'convexity check failed')
            check(abs(v[0]+values(j,i)[0])<1e-9,'symmetry check failed')
        check(values(16,14)[3]==.4375 and values(15,16)[3]==.46875,'edge')
        print('PASS: 289 input combinations. No data analyzed.');return
    if args.action=='freeze':
        inp=Path(args.eligible).read_bytes()
        ids=[s.strip() for s in inp.decode('utf-8-sig').splitlines() if s.strip()]
        check(len(ids)==len(set(ids)) and len(ids)>=N,'Need unique eligible IDs')
        selected=sorted(ids,key=h)[:N]
        buf=('\n'.join(selected)+'\n').encode('utf-8')
        with Path(args.frozen).open('xb') as f:f.write(buf)
        print('pool_sha256',digest(inp),'frozen_sha256',digest(buf));return
    buf=Path(args.frozen).read_bytes()
    check(digest(buf)==args.frozen_sha256,'mismatched frozen file')
    ids=buf.decode().splitlines();check(len(ids)==len(set(ids))==N and ids==sorted(ids,key=h),'frozen ID check')
    u={};seeds=set()
    with Path(args.counts).open(encoding='utf-8-sig',newline='') as f:
        for line in csv.DictReader(f):
            uid=line['unique_id'];check(uid in ids and uid not in u,'unexpected/duplicate ID')
            check(int(line['n_a'])==int(line['n_b'])==16,'incomplete draws')
            a,b=int(line['hits_a']),int(line['hits_b'])
            check(0<=a<=16 and 0<=b<=16,'invalid hits')
            for key in ['seed_a','seed_b']:
                z=int(line[key]);check(z>=0 and z not in seeds,'nonunique stream seed');seeds.add(z)
            u[uid]=(a,b)
    check(set(ids)==set(u),'missing items')
    print(json.dumps(analyze([u[i] for i in ids]),indent=2))
if __name__=='__main__': main()

