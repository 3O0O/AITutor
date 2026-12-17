from pathlib import Path
import csv, hashlib, json, math, collections, sys, itertools as it
from functools import lru_cache
from math import comb
import numpy as np
job=Path(__file__).resolve().parent
root=Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()
b=root/'audit/v3_vceg/v3/h100_benchmarks/outputs/eduardo/Qwen2.5-7B-Instruct'
p=root/'option1'
sources={}
def load(f):
    binary=f.read_bytes()
    sources[str(f.relative_to(root))]=hashlib.sha256(binary).hexdigest()
    return json.loads(binary)
def wr(fn,head,rows):
    with (job/fn).open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f)
        w.writerow(head)
        for row in rows:
            assert len(row)==len(head)
            w.writerow(row)
def extract():
    records={}
    def add(i,key,count):
        assert int(count)==count and 0<=count<=16
        row=records.setdefault(i,{})
        assert key not in row
        row[key]=int(count)
    for pattern,name in [('cold','cold'),('f063*','TR'),('d34*','ED')]:
        [f]=b.glob(pattern+'/cell-rates.json')
        data=load(f)
        metrics=load(f.parent/'objective-metrics.json')
        for k,q in data.items():
            a,t=k.split('/')
            add(int(a),name+'_'+t,16*q)
        for t in ['transfer','same']:
            assert sum(v.get(name+'_'+t,0) for v in records.values())==metrics['strata']['all/'+t]['correct']
    used=set()
    for sub,lab in [('live_fast','316'),('check_live','424'),('disentangle_live','721')]:
        loc=p/(sub+'_summary')
        if lab!='721':
            data=load(loc/'gate.json')
            ids=data['source_order']
        else:
            data=load(loc/'tr_disentangle.json')
            meta=load(loc/'sources.json')
            ids=meta['indices']
            assert ids==[r['idx'] for r in data['routing']['rows']]
        assert not used.intersection(ids) and len(set(ids))==len(ids)
        used.update(ids)
        def parse(arms,code,order):
            for a,vals in arms.items():
                hits=vals['source_hits']
                assert len(hits)==(60 if a=='S' else len(order)) and sum(hits)==vals['hits']
                for i,h in zip(order,hits):
                    add(i,code+'_'+a,h)
        parse(data['arms'],lab,ids)
        if lab=='721':
            other=load(loc/'eduardo4b.json')
            assert meta['e_indices']==[r['idx'] for r in other['routing']['rows']]
            parse(other['arms'],'721ED',meta['e_indices'])
    assert len(used)==336 and len(records)==494
    columns=sorted(set().union(*(set(r) for r in records.values())))
    wr('counts.csv',['id']+columns,[[i]+[r.get(k,'') for k in columns] for i,r in sorted(records.items())])
    (job/'input_hashes.txt').write_text(''.join(h+'  '+f+'\n' for f,h in sources.items()))
if len(sys.argv)>1:
    extract()
data={int(r['id']):{a:int(v) for a,v in r.items() if a!='id' and v!=''} for r in csv.DictReader((job/'counts.csv').open())}
assert len(data)==494
assert all(len(set(['cold_transfer','cold_same','TR_transfer','TR_same'])-r.keys())==0 for r in data.values())
assert sum('ED_transfer' in r for r in data.values())==216


# Calculations use rates on [0,1]. Output uses 100 times these units.
@lru_cache(None)
def hg(N,s,m):
    return [(k,comb(s,k)*comb(N-s,m-k)/comb(N,m)) for k in range(max(0,m-N+s),min(m,s)+1)]
def g(x,y):
    return (y-x)/(1-x) if y>x else y-x
def diff(x,y):
    return y-x
def skew(x,y):
    return (g(x,y)-g(y,x))/2
def weighted(x,y):
    return (y-x)/(1.125-x)
@lru_cache(None)
def swap(c,m,fn):
    # disjoint groups from 16. Draw 2*m observations and split m+m.
    return sum(p*q*fn(x/m,(z-x)/m) for z,p in hg(16,c,2*m) for x,q in hg(2*m,z,m))
@lru_cache(None)
def rescore(c,y,m,fn):
    return sum(q*fn(c/16,z/m) for z,q in hg(16,y,m))
@lru_cache(None)
def mix(c,a,b,fn=g,n=16):
    # i.i.d. choice of one of two recorded contexts on each draw.
    return sum(comb(n,k)/(2**n)*pa*pb*fn(c/n,(i+j)/n) for k in range(n+1)
               for i,pa in hg(n,a,k) for j,pb in hg(n,b,n-k))
def lhs(c,a,b,fn=g):
    return .5*(fn(c/16,a/16)+fn(c/16,b/16))
@lru_cache(None)
def cf(c,y):
    # illustrative weights; average over each of the 16 individual held-out draws
    return sum(prob*(y/16-x)/(1.125-(c-x)/15) for x,prob in hg(16,c,1))
def reps(i):
    return 231 if i==414 else i
B=10000
@lru_cache(maxsize=5)
def ws(keys):
    u,inv=np.unique([reps(k) for k in keys],return_inverse=True)
    rng=np.random.default_rng(4262)
    weights=rng.multinomial(len(u),np.repeat(1/len(u),len(u)),size=B).astype(np.float64)[:,inv]
    return weights/weights.sum(axis=1,keepdims=True)
def bs(keys,values):
    z=np.asarray(values,dtype=float)
    x=ws(tuple(keys))@z
    return np.stack([z.mean(axis=0),*np.quantile(x,[.025,.975],axis=0)],axis=-1)*100
def ready(a):
    return list(np.round(a,7))
def uq(a):
    return [v for s in a for v in (s,s+'_lo',s+'_hi')]
def gather(tag,keys,rows,headers,store):
    for name,trip in zip(headers,bs(keys,rows)):
        store.append([tag,len(keys),len(set(map(reps,keys))),name,*ready(trip)])
def save_list(name,values):
    wr(name,['sample','n_items','n_clusters','stat','mean_x100','lo','hi'],values)
allids=sorted(data)
nn=[]
for task in ('same','transfer'):
    for m in (1,2,3,4,5,6,7,8):
        vals=[[swap(data[i]['cold_'+task],m,fn) for fn in [g,diff,skew,weighted]] for i in allids]
        gather(task+':'+str(m)+'+'+str(m),allids,vals,['Eq4','raw','antisymmetric','same_pre_weight'],nn)
save_list('cold.csv',nn)
bb=[]
for prefix in ['TR','ED']:
    for task in ['same','transfer']:
        name=prefix+'_'+task
        keys=[i for i in allids if name in data[i]]
        cells=[(data[i]['cold_'+task],data[i][name]) for i in keys]
        labels=['raw','Eq4_16','Eq4_8','Eq4_4','Eq4_2','Eq4_1','4_minus_16','8_minus_16','1_minus_16','antisym_4_minus_16','crossfit','simple_weight']
        vals=[]
        for c,y in cells:
            a,b,d,e,f=(rescore(c,y,m,g) for m in (16,8,4,2,1))
            vals.append([(y-c)/16,a,b,d,e,f,d-a,b-a,f-a,rescore(c,y,4,skew)-rescore(c,y,16,skew),cf(c,y),weighted(c/16,y/16)])
            assert all(abs(rescore(c,y,m,diff)-(y-c)/16)<1e-9 for m in (1,2,4,8,16))
        gather(name,keys,vals,labels,bb)
save_list('post_budget.csv',bb)
allpairs={}
plate=[]
for panel in ['316','424','721','721ED']:
    arms=sorted({k for r in data.values() for k in r if k.startswith(panel+'_')})
    plate.append((panel,arms))
    if panel!='721ED':
        for i in allids:
            if panel+'_N' in data[i]:
                assert i not in allpairs
                r=data[i]
                allpairs[i]=(panel,r['cold_transfer'],r['TR_transfer'],r[panel+'_N'])
assert len(allpairs)==336
assert [sum(z[k] for z in allpairs.values()) for k in [1,2,3]]==[3173,3366,3291]
paired=[]
selector=[]
for pcode in ['316','424','721','all']:
    keys=sorted(i for i,v in allpairs.items() if pcode=='all' or v[0]==pcode)
    labels=['raw_old_to_new','old_to_new','new_to_old','Eq4_whole','Eq4_mix','whole_minus_mix','whole_minus_balanced','raw_whole_minus_mix','antisymmetric_whole_minus_mix','crossfit_whole_minus_mix','whole_minus_pool','positive_part','negative_part']
    vals=[]
    for i in keys:
        panel,c,a,b=allpairs[i]
        whole=lhs(c,a,b)
        mixed=mix(c,a,b)
        balanced=lhs(c,(a+b)//2,(a+b+1)//2)
        pool=sum(pr*g(c/16,z/16) for z,pr in hg(32,a+b,16))
        rawgap=lhs(c,a,b,diff)-mix(c,a,b,diff)
        assert abs(rawgap)<1e-10
        assert whole>=balanced-1e-10
        assert abs(.5*(cf(c,a)+cf(c,b))-sum(pr*cf(c,z) for z,pr in hg(32,a+b,16)))<1e-10
        pos=.5*sum(max(g(c/16,y/16),0) for y in (a,b))
        neg=whole-pos
        vals.append([(b-a)/16,g(a/16,b/16),g(b/16,a/16),whole,mixed,whole-mixed,whole-balanced,rawgap,
                     lhs(c,a,b,skew)-mix(c,a,b,skew),0.,whole-pool,pos,neg])
        if pcode=='all':
            selector.append([i,panel,c,a,b,whole,mixed,balanced,pool])
    gather(pcode,keys,vals,labels,paired)
save_list('retest.csv',paired)
wr('protocol_rows.csv',['id','job_suffix','cold','historic','live','whole','iid_mix','balanced','pool'],selector)
ranks=[]
candidates=[('hist','TR_transfer','ED_transfer')]+[(j,a,b) for j,arms in plate for a,b in it.combinations(arms,2)]+[('cross',a,b) for a in plate[2][1] for b in plate[3][1]]
assert len(candidates)==43
for j,a,b in candidates:
    keys=[k for k in allids if a in data[k] and b in data[k]]
    vals=[]
    for k in keys:
        r=data[k]
        c,u,v=r['cold_transfer'],r[a],r[b]
        vals.append([(u-v)/16,g(c/16,u/16)-g(c/16,v/16),cf(c,u)-cf(c,v)])
    raw,gn,cfit=bs(keys,vals)
    flip=raw[0]*gn[0]<-1e-9
    strong=bool(flip and raw[1]*raw[2]>0 and gn[1]*gn[2]>0)
    ranks.append([j,a,b,len(keys),*ready(raw),*ready(gn),*ready(cfit),int(flip),int(strong)])
wr('comparisons.csv',['sample','a','b','n']+uq(['raw','Eq4','crossfit'])+['opposite','both_exclude_zero_opposite'],ranks)
print('ranking checks, sign switches, switches outside marginal 95% intervals',len(ranks),sum(r[-2] for r in ranks),sum(r[-1] for r in ranks))


# Native batch structure from the scheduled seed lists. Repeated entries collapse.
if len(sys.argv)>1:
    split=[]
    for sub,lab in [('live_fast','316'),('check_live','424'),('disentangle_live','721')]:
        m=load(p/(sub+'_summary')/'seeds.json')['groups']
        groups=list(dict.fromkeys(tuple(v[0] for v in q['batch_cells']) for q in m if q['batch_cells'][0][1]=='transfer'))
        ids=[k for u in groups for k in u]
        assert all(len(u)==6 for u in groups) and len(set(ids))==len(ids)
        assert set(ids)=={k for k in allpairs if allpairs[k][0]==lab}
        split.extend([[lab,*u] for u in groups])
    timings=load(p/'summary/edu_timing_TR.json')['posts']['cold']
    wr('groups.csv',['panel']+list('abcdef'),split)
    (job/'timing.json').write_text(json.dumps(timings,indent=2))
    (job/'input_hashes.txt').write_text(''.join(h+'  '+f+'\n' for f,h in sources.items()))
groups=collections.defaultdict(list)
for r in csv.DictReader((job/'groups.csv').open()):
    groups[r['panel']].append([int(r[v]) for v in 'abcdef'])
dg={s[0]:s[5]-s[6] for s in selector}
sens=[]
for labs in [('316','424','721'),('424','721')]:
    rng=np.random.default_rng(9173)
    bvalues=[]
    flat=[]
    for lab in labs:
        m=np.array([np.mean([dg[k] for k in grp]) for grp in groups[lab]])
        bvalues.append(m[rng.integers(0,len(m),(B,len(m)))])
        flat.extend(m)
    d=np.column_stack(bvalues).mean(axis=1)
    sens.append(['+'.join(labs),len(flat),100*np.mean(flat),*list(100*np.quantile(d,[.025,.975]))])
wr('six_item_blocks.csv',['panels','n_blocks','mean_x100','lo','hi'],sens)
# Cross-fitting: random 8+8 cold splits. Leave one of the eight pre draws out
# of the weight calculation; compute a matching observable raw difference.
def split_weight(n,k,t,eps):
    return sum(w*(t/n-i)/(1+eps-(k-i)/(n-1)) for i,w in hg(n,k,1))
def null_cf(s,eps):
    return sum(w*split_weight(8,k,s-k,eps) for k,w in hg(16,s,8))
for s in range(17):
    for eps in (1/16,1/8,1/4):
        assert abs(null_cf(s,eps))<1e-10
        for y in range(17):
            assert abs(cf(s,y)-split_weight(16,s,y,1/8))<1e-12
            for m in (1,4,8):
                assert abs(sum(pr*split_weight(16,s,16*k/m,eps) for k,pr in hg(16,y,m))-split_weight(16,s,y,eps))<1e-11
# Exact iid binomial null under assumed p, not a fitted estimate.
def theory(n,p):
    d=[comb(n,k)*p**k*(1-p)**(n-k) for k in range(n+1)]
    good=bad=val=0.
    for a,b in it.product(range(n+1),repeat=2):
        v=d[a]*d[b]*g(a/n,b/n)
        good+=max(v,0);bad+=min(v,0)
        if b>a:val+=d[a]*d[b]*(b-a)*a/(n*(n-a))
    assert abs(good+bad-val)<1e-10
    return good,bad,good+bad
wr('iid_null_model.csv',['n','true_p','plus','minus','net'],[(n,k/64,*theory(n,k/64)) for n in (1,2,4,8,16,32,64) for k in range(65)])
# Fixed-baseline post aggregation on matched policy comparisons. Exposed exploratory panels.
protocol=[]
for j,a,b in candidates:
    keys=[k for k in allids if a in data[k] and b in data[k]]
    cc=[]
    for k in keys:
        r=data[k];c,u,v=r['cold_transfer'],r[a],r[b]
        d16=g(c/16,u/16)-g(c/16,v/16)
        d4=rescore(c,u,4,g)-rescore(c,v,4,g)
        cc.append([d16,d4,d4-d16])
    a16,a4,gap=bs(keys,cc)
    protocol.append([j,a,b,len(keys),*ready(a16),*ready(a4),*ready(gap),int(a16[0]*a4[0]<-1e-9)])
wr('contrast_budget.csv',['panel','a','b','n']+uq(['k16','k4','k4_minus_k16'])+['opposite'],protocol)
# Confirm all cold 8+8 values with an independent enumerator of 12,870 label partitions.
for s in range(17):
    z=0.
    for A in it.combinations(range(16),8):
        a=sum(i<s for i in A);b=s-a
        z+=(b-a)/(8-a) if b>a else (b-a)/8
    assert abs(z/12870-swap(s,8,g))<1e-11
for n in (4,8,16):
    for i,j in it.product(range(n+1),repeat=2):
        lhs0=g(i/n,j/n)+g(j/n,i/n)
        rhs=0. if i==j else abs(j-i)*min(i,j)/(n*(n-min(i,j)))
        assert abs(lhs0-rhs)<1e-12
# Independent aggregation check comparing iid-like mixing against discrete label enumeration at n=4.
for c,a,b in it.product(range(5),repeat=3):
    avg=0.
    for alloc in it.product([0,1],repeat=4):
        k=sum(alloc)
        sa=list(it.combinations(range(4),k));sb=list(it.combinations(range(4),4-k))
        avg+=sum(g(c/4,(sum(i<a for i in A)+sum(j<b for j in B))/4) for A in sa for B in sb)/(16*len(sa)*len(sb))
    assert abs(avg-mix(c,a,b,g,4))<1e-10
print('6-item blocks',sens)
print('Grouped comparisons sign changes',sum(s[-1] for s in protocol))
print('PASS: checks on splits, identities, iid model, control metrics, and mixing.')


# Explicit mechanism counterexample; hypothetical probabilities, not trained tutors.
def expected(p0,q,decay=1.):
    out=0.
    for h in range(17):
        V=g(p0,h/16)
        out+=comb(16,h)*q**h*(1-q)**(16-h)*V*(decay if V>0 else 1.)
    return out
wr('counterexample.csv',['pre','efficiency','p_const','p_mix1','p_mix2','constant_score','mixture_score'],
   [[.75,e,.77,.60,.90,expected(.75,.77,e),.5*(expected(.75,.6,e)+expected(.75,.9,e))] for e in [1.,.75,.5,.25]])
# Reproduce candidate-triage counts and the prospective cost estimate.
old=load(p/'disentangle_live_summary/cost.json') if len(sys.argv)>1 else None
if old:
    secL=sum(s['seconds'] for s in old['records'] if s['phase']=='TR_live')
    secP=sum(s['seconds'] for s in old['records'] if s['phase']=='TR_draws')
    draws=sum(s['draws'] for s in old['records'] if s['phase']=='TR_draws')
    assert draws==10560
    (job/'input_hashes.txt').write_text(''.join(h+'  '+f+'\n' for f,h in sources.items()))
    (job/'rates.json').write_text(json.dumps(dict(seconds_for_live=secL,live_count=660,seconds_for_masked=secP,draw_count=draws),indent=2))
rr=json.loads((job/'rates.json').read_text())
secC=json.loads((job/'timing.json').read_text())['seconds_per_draw']
extra=(rr['seconds_for_live']/rr['live_count']+16*rr['seconds_for_masked']/rr['draw_count'])*2*192/3600
print('screen H100 hr, plus paired dialogues at 192 items',secC*32*192/3600,extra)
hard=[r for r in data.values() if '721_N' in r and max(r['cold_transfer'],r['cold_same'])<9]
assert len(hard)==39 and sum(max(r['721_'+s] for s in 'NBURC')<9 for r in hard)==29
assert sum(r['721_N']>=9 for r in hard)==5
assert (data[38]['ED_same'],data[38]['ED_transfer'],data[150]['ED_transfer'])==(16,0,15)
assert all(r[-1]==0 for r in ranks)
assert all(r[5]<=0<=r[6] and r[8]<=0<=r[9] for r in ranks if r[-2])
assert all(r[5]<=0<=r[6] and r[8]<=0<=r[9] for r in protocol if r[-1])
print('PASS: historical candidate counts and contrast interval checks.')

