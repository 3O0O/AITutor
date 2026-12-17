"""Operations only. Never access answer keys or compare with answers."""
from transfer import *
from gate import schedule,seed
import math
def check(c):
 assert c
def verify(stage,blocks,cap):
 p=W/'results'/stage
 j=(W/'logs'/(stage+'.job')).read_text().strip()
 rows={r[0]:r for r in (l.rstrip('|').split('|')for l in (p/'accounting.psv').read_text().splitlines())if r[0]in(j,j+'.batch')}
 u,v=rows[j],rows[j+'.batch']
 assert u[1:3]==v[1:3]==['COMPLETED','0:0'] and 0<int(u[3])<=cap and 0<=int(v[3])<=int(u[3])+1 and 'gres/gpu=1'in u[4].split(',')
 assert get(p/'run_record.json')==dict(job=j,stage=stage,bundle=digest(p/'stage.sha256'))
 for manifest in ['stage.sha256','results.sha256']:
  for r in (p/manifest).read_text().splitlines():
   h,k=r.split('  ',1)
   assert '..'not in k and not Path(k).is_absolute() and digest(p/k)==h
 cfg=get(p/'stage.json')
 assert cfg['stage']==stage and cfg['upstream']==other_hash(T) and cfg['ceiling_seconds']==cap and cfg['blocks']==blocks and cfg['amendment']==digest(W/'protocol/amendment.sha256')
 assert {q.name for q in (p/'outputs').iterdir()}=={b+'.json' for b in blocks}
 for b in blocks:
  history=material(b)
  assert history==get(p/'in'/b/'history.json') and digest(p/'in'/b/'alpha.json')==digest(FROZEN/b/'alpha.json')
  data=get(p/'outputs'/(b+'.json'))
  assert [tuple(r['key']) for r in data]==schedule(sorted(history)) and len(data)==960
  for r in data:
   assert r['seed']==r['key'][-1] and r['cap']==1600 and r['finish']in ('stop','length')
   assert len(r['ids'])<=1600 and r['closed_n']<=800 and ('redo'in r)==(len(r['ids'])>736)
   if 'redo'in r:
    y=r['redo']
    assert y['seed']==seed(r['seed'],'close') and y['finish']in ('stop','length')
    assert 0<y['cap']<64 and r['closed_n']==800-y['cap']+len(y['ids'])
   else:assert r['closed_n']==len(r['ids'])and r['closed']==r['n1600']==r['n800']
 return int(u[3]),digest(p/'results.sha256')
def plan(p,s,three):
 h=max(0,p-s);single=math.ceil(h+7*s*1.1+30); lim=(2520-p-60)//60*60
 out=dict(p=p,s=s,overhead_s=h,reference=single,remaining=lim,three_free=three,passed=False,plans=[])
 for groups in ([[3,2,2],[4,3]]if three else [[4,3]]):
  lower=[math.ceil(h+1.10*n*s+30)for n in groups]
  caps=[math.ceil(t/60)*60 for t in lower]
  out['plans'].append(dict(groups=groups,min_s=lower,min_reserve=caps[:]))
  if max(caps)>1740 or sum(caps)>lim or single>lim:continue
  while sum(caps)+60<=lim and min(caps)<1740:
   k=min([i for i in range(len(caps))if caps[i]<1740],key=lambda i:((caps[i]-lower[i])/groups[i],i))
   caps[k]+=60
  blocks={};start=1
  for i,n in enumerate(groups,1):
   blocks['s'+str(i)]=['b%02d'%b for b in range(start,start+n)]
   start+=n
  out.update(passed=True,blocks=blocks,wall_s=dict(zip(blocks,caps)),reserved=p+sum(caps))
  assert out['reserved']<=2460 and start==8
  break
 return out
def gateprobe():
 reg()
 f=W/'results/probe'
 p,h=verify('probe',['b00'],480)
 m=get(f/'probe_metrics.json');s=m['elapsed_block_s'];data=get(f/'outputs/b00.json')
 assert m['n']==960 and m['sha256']==digest(f/'outputs/b00.json')and 0<s<=p+1 and 0<m['peak_mib']<81920
 assert m['tokens']==sum(len(r['ids'])+len(r.get('redo',{}).get('ids',[]))for r in data)
 assert m['truncated']==sum(r['finish']=='length'for r in data) and m['closed']==sum('redo'in r for r in data)
 avail=read('sinfo -p gpu -N -h -O NodeList:12,StateCompact:14,Gres:80,GresUsed:90;echo ----;squeue -p gpu -u <CLUSTER_USER> -h -o "%i"')
 (W/'logs/avail.txt').write_text(avail)
 free=0
 for line in avail.split('----')[0].splitlines():
  flds=line.split()
  if len(flds)<4 or flds[1]not in ('idle','mix'):continue
  nums=[re.search('gpu:nvidia_h100_80gb_hbm3:([0-9]+)',u) for u in flds[2:4]]
  if all(nums):free+=int(nums[0][1])-int(nums[1][1])
 a=plan(p,s,free>=3 and not avail.split('----')[1].strip())
 a.update(probe_sha=h,job=(W/'logs/probe.job').read_text().strip(),metrics=m)
 store(W/'logs/probe_gate.json',a);print(a,flush=True)
def go():
 reg();a=get(W/'logs/probe_gate.json'); assert a['passed']
 p,h=verify('probe',['b00'],480)
 assert p==a['p']and a['probe_sha']==h and all(a[k]==v for k,v in plan(p,a['s'],a['three_free']).items())
 for stage,blocks in a['blocks'].items():
  sec=a['wall_s'][stage]
  if not (W/'logs'/(stage+'.job')).exists():
   if len(read('squeue -p gpu -u <CLUSTER_USER> -h -o "%i"').splitlines())>=3:break
   q=build(stage,blocks,sec,p,a)
   send(q,'discovery.sbatch')
  p+=sec
def release(check_only=False):
 reg();a=get(W/'logs/probe_gate.json');assert a['passed']
 stages={'probe':['b00'],**a['blocks']}
 sec=0; hashes={}
 for name,blocks in stages.items():
  t,h=verify(name,blocks,480 if name=='probe'else a['wall_s'][name])
  if name=='probe':assert a['p']==t and a['probe_sha']==h
  else:assert get(W/'results'/name/'stage.json')['probe_data']==a
  sec+=t;hashes[name]=h
 assert sec<=a['reserved']<=2460 and [b for g in stages.values()for b in g]==['b%02d'%b for b in range(8)]
 r=dict(passed=True,stages=stages,results_sha256=hashes,seconds=sec)
 q=W/'logs/full_release.json'
 if check_only:assert r==get(q)
 else:store(q,r)
 print('All 7680 positions authorized',sec)
if __name__=='__main__':{'probe':gateprobe,'go':go,'seal':release,'verify':lambda:release(True)}[sys.argv[1]]()
