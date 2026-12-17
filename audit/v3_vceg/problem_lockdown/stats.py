from freeze import read,tsv
from pathlib import Path
import json,hashlib,collections,random,itertools,math,statistics,datetime
from collections import Counter,defaultdict
from statistics import mean
def save(f,v):Path(f).write_text(json.dumps(v,indent=1,ensure_ascii=False,allow_nan=False)+'\n')
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def checkfile(fname,skip=False):
 for line in Path(fname).read_text().splitlines()[int(skip):]:
  h,f=line.split('  ',1); assert h==sha(f),f
def inference(d,scale=1):
 # d are signed integer source differences, family IDs are unique by freeze check
 n=len(d);assert n
 rng=random.Random(621041); rep=20000
 estimates=sorted(sum(rng.choices(d,k=n)) for _ in range(rep))
 def pct(k):return k*100/(n*scale)
 def ci(a):return [pct(estimates[math.floor(a*rep/2)]),pct(estimates[math.ceil((1-a/2)*rep)-1])]
 # exact two-sided paired sign reversal under exchangeability of each nonzero paired difference
 ways=Counter({0:1});nz=0
 for u in d:
  if not u:continue
  new=Counter()
  for k,w in ways.items():new[k+u]+=w;new[k-u]+=w
  ways=new;nz+=1
 p=sum(w for k,w in ways.items() if abs(k)>=abs(sum(d)))/2**nz
 return dict(n=n,net=sum(d),delta_pp=pct(sum(d)),ci95=ci(.05),simultaneous=ci(.05/3),signflip_p=p,plus=sum(v>0 for v in d),minus=sum(v<0 for v in d),zero=d.count(0))
def grade_read():
 p=read('sealed/key.json');d=read('sealed/dkey.json');assert not set(p)&set(d)
 stu={(v['id'],v['arm']):v for v in read('raw/students.json')}
 rates={};dups={};by_reader={}
 for i in range(10):
  inp={q['id']:q for q in read('blind/g%d.json'%i)}
  g=tsv('blind/g%d.tsv'%i,3)
  assert set(inp)==set(g),(i,len(g))
  work=rates if i<9 else dups
  by_reader[i]=Counter()
  for k,(r,excerpt) in g.items():
   x=inp[k]
   assert set(x)=={'id','problem','history','quote','criterion','response'}
   id,a,batch=(p if i<9 else d)[k]
   assert r in ('Y','P','N') and i==batch and (id,a) not in work,(k,i)
   assert x['response']==stu[id,a]['text']
   assert (excerpt=='EMPTY' and not x['response'].strip()) or excerpt in x['response'],(k,excerpt)
   work[id,a]=r;by_reader[i][r]+=1
 assert len(rates)==len(p)==len(stu)==372 and len(dups)==len(d)>=len(p)*.1
 def kappa(binary):
  t=lambda z:z=='Y' if binary else z
  n=len(dups);a=[t(rates[k]) for k in dups];b=[t(dups[k]) for k in dups]
  same=sum(x==y for x,y in zip(a,b))
  pe=sum(a.count(x)*b.count(x) for x in set(a))/n**2
  return dict(n=n,same=same,kappa=(same/n-pe)/(1-pe) if pe!=1 else None,table=Counter(str(x)+'/'+str(y) for x,y in zip(a,b)))
 return rates,dups,dict(binary=kappa(True),three=kappa(False),by_reader=by_reader)
def trial():
 checkfile('registered.sha',True);checkfile('freeze.sha',True);checkfile('grading_freeze.sha',True)
 rates,dups,iaa=grade_read()
 c=read('sealed/cases.json')
 ids=[q['id'] for q in c];n=len(ids);assert len(set(q['idx'] for q in c))==len(set(q['family'] for q in c))==n==124
 assert set(ids).isdisjoint(read('sealed/exclusions.json')) and len(read('sealed/exclusions.json'))+n==143
 student={(v['id'],v['arm']):v for v in read('raw/students.json')}
 data=defaultdict(dict)
 for q in c:
  k=q['id']
  assert set(q['order'])==set('TFU') and len(set(q['seeds'].values()))==3
  for a in 'TUF':
   u=student[k,a];assert u['seed']==q['seeds'][a] and u['length']<=500
   data[k][a]=dict(vote=rates[k,a],repair=int(rates[k,a]=='Y'),len=u['length'],replicate=dups.get((k,a)),teacher_words=len(q['arms'][a].split()),teacher_chars=len(q['arms'][a]),input_tokens=u['input_n'],panel=q['panel'],idx=q['idx'])
 res=dict(n=n,iaa=iaa)
 def difference(sub,x,y,f):
  return [data[k][x][f]-data[k][y][f] for k in sub]
 res['blind']={a:dict(counts=Counter(data[k][a]['vote'] for k in ids),mean_student=mean(data[k][a]['len'] for k in ids),cap500=sum(data[k][a]['len']==500 for k in ids),teacher_words=mean(data[k][a]['teacher_words'] for k in ids),input_tokens=mean(data[k][a]['input_tokens'] for k in ids)) for a in 'TUF'}
 res['repair']={}
 for x,y in ['FU','FT','UT']:
  alt=[int(dups.get((k,x),rates[k,x])=='Y')-int(dups.get((k,y),rates[k,y])=='Y') for k in ids]
  res['repair'][x+y]=dict(main=inference(difference(ids,x,y,'repair')),replicate_substitution=inference(alt),transition=Counter(rates[k,y]+rates[k,x] for k in ids))
 if not Path('raw/grades4.json').exists():
  save('local_repair_only.json',res);return
 done=read('raw/done.json')
 assert done['sha']==sha('sealed/cases.json') and done['n']==n
 gr=read('raw/grades4.json')
 grade={(z['id'],z['arm'],z['draw']):z for z in gr}
 assert len(gr)==len(grade)==n*3*4
 for t in range(4):
  rr=read('raw/final%d.json'%t);assert len(rr)==3*n
  idx={(v['id'],v['arm']):v for v in rr}
  assert set(idx)==set(student)
  for q in c:
   k=q['id']
   for a in 'TUF':
    f=idx[k,a];r=grade[k,a,t];z=data[k][a]
    assert f['draw']==t and f['seed']==q['exam_seeds'][t] and f['length']==r['length']<=1600
    assert r['y800'] in 'HWM' and r['y1600'] in 'HWM'
    if f['length']<=800:assert f['text']==f['text800'] and r['y800']==r['y1600']
    z.setdefault('draws',[]).append([r['y800'],r['y1600'],r['length']])
 for k in ids:
  for a in 'TUF':
   z=data[k][a]
   for i,b in enumerate([800,1600]):
    for f in 'HWM':z[f+str(b)]=sum(d[i]==f for d in z['draws'])
   z['cap_delta']=z['H1600']-z['H800']
   z['additional_tokens']=sum(max(0,x[2]-800) for x in z['draws'])
 def core(sub):
  o=dict(n=len(sub),arms={},contrasts={})
  for a in 'TUF':
   v=[data[k][a] for k in sub]
   trans=Counter(y+z for x in v for y,z,_ in x['draws'])
   o['arms'][a]=dict(totals={f:sum(x[f] for x in v) for f in ('repair','H800','M800','W800','H1600','M1600','W1600','additional_tokens')},moves=trans,cap=inference([x['cap_delta'] for x in v],4),long=sum(u[2]>800 for x in v for u in x['draws']),hit_cap1600=sum(u[2]>=1600 for x in v for u in x['draws']))
  for a,b in ['FU','FT','UT']:
   o['contrasts'][a+b]={f:inference(difference(sub,a,b,f),1 if f=='repair' else 4) for f in ('repair','H800','H1600','cap_delta')}
   for f in ('M800','W800','M1600','W1600'):
    o['contrasts'][a+b][f]=sum(difference(sub,a,b,f))
  return o
 res['overall']=core(ids)
 res['panel']={j:core([q['id'] for q in c if q['panel']==j]) for j in sorted(set(q['panel'] for q in c))}
 res['conditional_cap']={a:{str(v):Counter(y+z for k in ids if data[k][a]['repair']==v for y,z,_ in data[k][a]['draws']) for v in [0,1]} for a in 'TUF'}
 res['first2_vs_last2']={f:{a:[sum(data[k][a]['draws'][t][i]=='H' for k in ids for t in ts) for ts in [(0,1),(2,3)]] for a in 'TUF'} for i,f in enumerate(['800','1600'])}
 fu=res['overall']['contrasts']['FU'];ft=res['overall']['contrasts']['FT']
 hit=fu['H800'];local=fu['repair'];cap=res['overall']['arms']['T']['cap']
 ok=lambda x,min_eff:x['delta_pp']>=min_eff and x['simultaneous'][0]>0
 res['decision']=dict(manipulation=ok(local,15),feedback_transfer=ok(local,15) and ok(hit,5) and fu['W800']<0 and ft['H800']['delta_pp']>0,transfer_5pp_excluded=hit['simultaneous'][1]<5,capacity=ok(cap,5),cap5_excluded=cap['simultaneous'][1]<5,duration_majority=cap['net']>(4*n-res['overall']['arms']['T']['totals']['H800'])/2)
 save('joined.json',data);save('trial_stats.json',res)
if __name__=='__main__':trial()
