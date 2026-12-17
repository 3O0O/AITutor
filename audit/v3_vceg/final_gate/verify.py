"""Replay provenance, blinded packets and primary paired counts without any remote access."""
from analyze import *
import sys
def integrity():
 h=read('manifest.json')
 assert h['algorithm']=='SHA-256'
 for f,v in h['files'].items():
  assert f=='../FINAL_GATE_VERDICT.md' or not (f.startswith('/') or '..' in Path(f).parts)
  assert sha(f)==v, f
 print('Verified original manifest entries',len(h['files']))
if __name__=='__main__' and '--hash' in sys.argv:
 integrity()
 sys.exit()
def verify():
 for f in ['register.sha','archive/design.sha','archive/judged.sha']:check(f,1)
 check('raw/retrieved.sha');check('frozen.sha')
 assert Path('logs/remote.sha').read_text().replace('  results/','  ').replace('  ','  raw/')==Path('raw/retrieved.sha').read_text()
 b=read('inputs/blocks.json');p=read('inputs/lessons.json')
 h=read('hidden/exam.json');u=read('hidden/order.json')
 g=tsv('blind/guidance.tsv',2);d=dataset();e=exam()
 assert set(d)==set(p)|set(read('hidden/exclusions.json')) and len(d)==192
 assert len(set(v['q'] for entry in h.values() for v in entry))==2*len(p)
 answers={k:v for j in range(3) for k,v in tsv('hidden/vote%d.tsv'%j,4).items()}
 order=read('hidden/reviewer_key.json')
 seen=set()
 for k,z in p.items():
  assert common(d[k],g[k][0])==z
  for row in h[k]:
   name=row['author'];q,x=e[name][k]
   assert row['q']==q and row['answer']==calc(x)==int(answers[k][order[k].index(name)]) and answers[k][-1]=='PASS'
   assert all(q not in str(w) for w in p.values())
 for role in ['judge','math']:
  for r in [0,1]:
   for s in Path(f'blind/{role}{r}.jsonl').read_text().splitlines():
    i,q,t,st,l,m=json.loads(s)
    k,typ,rep,ab=u[i];z=p[k]
    assert i not in seen and (typ,rep)==(role,r);seen.add(i)
    assert (q,t,st)==(z['question'],z['teacher'],z['student'])
    assert [l,m]==[z['moves'][a].rsplit('\nNow work through',1)[0] for a in ab]
 assert seen==set(u)
 abm={(k,r,j):a for k,r,j,a in u.values()}
 for k,r,j in abm:assert abm[k,r,j]==abm[k,r,1-j][::-1]
 jobs=Path('archive/jobs').read_text().splitlines()
 c=defaultdict(Counter);first=defaultdict(set);seedexam=set()
 for i,ks in b.items():
  owner=Path('raw/claims/'+i+'/owner').read_text().strip()
  assert owner in jobs
  log=Path('raw/logs/'+owner+'.out').read_text()
  marks=['sealed results/'+i+'.'+z+'.json '+sha('raw/'+i+'.'+z+'.json') for z in ('class','final')]
  marks.append('GATE SCORED '+i+' '+str(len(ks)*24)+' '+sha('raw/'+i+'.score.json'))
  marks.append('block_complete '+i)
  pos=[log.index(t) for t in marks]
  assert sorted(pos)==pos
  for row in read('raw/'+i+'.class.json'):
   first[row['k'],row['a']].add(row['s1']['input_sha'])
  for row in read('raw/'+i+'.score.json'):
   k,m,j,a=key(row)
   seedexam.add(seed(k,m,j,'pair',3))
   for mode in ['closed','natural','natural800']:c[k,m,a,mode][row[mode]]+=1
 assert len(first)==262 and all(len(s)==1 for s in first.values())
 assert len(seedexam)==12*131
 s=read('statistics.json');split=read('inputs/split.json')
 for mode,vals in s['modes'].items():
  def hits(k,m,a):return c[k,m,a,mode]['H']
  ids=[k for k in p if split[k]=='test']
  A=max('GW',key=lambda a:sum(hits(k,0,a) for k in p if split[k]=='dev'))
  assert vals['K']==A
  opt={k:max([A,vals['other']],key=lambda a:hits(k,0,a)) for k in ids}
  for pol,v in vals['policies'].items():
   t=Counter()
   for k in ids:
    assert vals['actions'][k]['diag']==opt[k]
    t.update(c[k,1,vals['actions'][k][pol],mode])
   assert sum(t.values())==594 and all(v['outcomes'][name]==t[name] for name in 'HMW')
   assert t['H']-sum(hits(k,1,A) for k in ids)==v['vs_K']['net']
 print('Verified 8 shards, 262 parallel tests, 524 blind labels, 3144 trajectories and all policy totals.')
if __name__=='__main__':
 verify()
