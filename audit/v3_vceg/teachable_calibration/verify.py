"""Local reproducibility checks. Never open prior mixed-partition registries."""
import hashlib,sys,random,math
from analyze import *
from mk_hard import build
from codecheck import seed
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def digest(f,skip=0):
 for ln in Path(f).read_text().splitlines()[skip:]:
  h,p=ln.split('  ',1)
  assert sha(p)==h,p
def verify_inputs():
 for p in ['register.sha','logs/design.sha','logs/easy.lock','logs/hard.lock','logs/scoring.lock']:digest(p,1)
 for p in ['logs/easy.sha','logs/hard.sha']:digest(p)
 for f,d in build().items():assert read(f)==d
 assert set(read('inputs/easy.json'))==set(read('exams/easy.json'))==set(read('inputs/easy_gold.json'))
 assert len(read('inputs/easy.json'))==32 and len(read('inputs/hard.json'))==30
 for part in ['easy','hard']:
  e=read('exams/'+part+'.json');p=read('inputs/'+part+'.json')
  assert set(e)==set(p)
  assert len(set(u['q'] for v in e.values() for u in v))==2*len(e)
  assert all(u['q'] not in str(p) for v in e.values() for u in v)
  assert all(v[0]['answer']!=v[1]['answer'] for v in e.values())
  assert all(m.endswith('\nNow work through the original problem yourself, explain the correction, and give your final answer.') for a in p.values() for m in a['moves'].values())
 print('Input SHA, split sizes, exams and independent blind QC verified.')
def verify_raw():
 digest('raw/retrieved.sha')
 assert Path('logs/remote.sha').read_text().replace('  ','  raw/')==Path('raw/retrieved.sha').read_text()
 p=Path('logs/cancelled.psv').read_text().splitlines()
 assert len(p)==1 and p[0].startswith(Path('logs/H7.pending').read_text().strip()+'|calteach|gpu|CANCELLED')
 assert p[0].split('|')[5]=='0' and not p[0].split('|')[9]
 assert len(set(job(k) for k in program))==3
 for tag in program:
  src='hard' if tag=='H7' else 'easy'
  papers=read('exams/'+src+'.json')
  root=Path('raw/'+src)
  logfile=root/'logs'/(job(tag)+'.out')
  log=logfile.read_text()
  assert 'NVIDIA H100' in log
  points=[];n=len(papers)*8
  seeds=set()
  for kind,aa in [('cold',['C']),('class',['G','W','R']),('final',arms[:-1]),('score',arms)]:
   table0=table(tag,kind)
   assert set(table0)=={(k,m,j,a)for k in papers for m in range(2) for j in range(4) for a in aa}
   path='results/'+tag+'.'+kind+'.json';h=sha(root/path)
   need=('sealed '+path) if kind!='score' else ('CAL scored '+tag)
   points.append(log.index(need+' '+str(n*len(aa))+' '+h))
   for (k,m,i,a),z in table0.items():
    if kind=='class':
     for j in (1,2):
      u=z['s'+str(j)];s=seed(tag,k,m,i,a+str(j))
      assert u['seed']==s and s not in seeds and u['n']<=500
      seeds.add(s)
      assert all(y['q'] not in u['text'] for y in papers[k])
    if kind in ('cold','final'):
     s=seed(tag,k,m,i,'cold' if kind=='cold' else 'pair')
     assert z['seed']==s and z['n']<=1600 and z['nclose']<=800
     if a in ('N0','C'):
      assert s not in seeds;seeds.add(s)
     if z['n']<=800:assert z['natural800']==z['natural']
     if z['n']<=736:assert z['closed']==z['natural']
     if a=='C':assert all(v['q'] not in z['natural'] for v in papers[k])
    if kind=='score':assert all(z[mode] in 'HMW' and len(z[mode])==1 for mode in modes)
  assert len(seeds)==8*n
  points.append(log.index('complete '+tag))
  assert points==sorted(points)
  print(tag,job(tag),'cold',n,'class',3*n,'final',4*n,'scores',5*n,'all complete')
def crosscheck():
 stats=read('statistics.json')
 for name in program:
  src='hard' if name=='H7' else 'easy'
  ids=sorted(read('inputs/'+src+'.json'))
  d=table(name,'score')
  # Replay the exact simultaneous bounds without packed lanes for one arm per configuration.
  y=[sum(int(d[k,m,r,'W']['closed']=='H')-int(d[k,m,r,'N0']['closed']=='H')for m in (0,1)for r in range(4)) for k in ids]
  rng=random.Random(7717);u=sorted(sum(rng.choices(y,k=len(y)))for _ in range(60000))
  p=stats[name]['modes']['closed']
  for t,key in [(250,'ci99_1667'),(1500,'ci95')]:
   assert [100*u[i]/(8*len(y)) for i in [t,-t-1]]==p['contrast']['W_N0'][key]
  for m in modes:
   s=stats[name]['modes'][m]
   for a in arms:
    values=Counter(z[m] for z in d.values() if z['a']==a)
    assert all(s['outcomes'][a][v]==values[v] for v in 'HMW')
   for a in ['G','W','R']:
    c=s['transitions'][a+'_N0']
    assert c['net_valid']+c['net_M']==s['outcomes'][a]['H']-s['outcomes']['N0']['H']
 print('Independent counts, pairing and bootstrap intervals verified.')
if __name__=='__main__':
 if '--manifest' in sys.argv:
  d=read('manifest.json')
  for f,h in d['files'].items():assert sha(f)==h,f
  print('Manifest verified',len(d['files']))
 else:
  verify_inputs()
  if '--inputs' not in sys.argv:verify_raw();crosscheck()
