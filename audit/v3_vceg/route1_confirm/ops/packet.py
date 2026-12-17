"""Only source, cold and tutor actions in the two blinded views and standalone J4 ballots."""
from allocate import *
from collections import Counter
import random,itertools,math
sys.path.insert(0,str(W/'src/core'))
import gate
blocks=[['b00'],['b%02d'%i for i in range(1,9)],['b%02d'%i for i in range(9,17)],['b%02d'%i for i in range(17,24)]]
vote_sets=[blocks[0]+blocks[3],blocks[1],blocks[2]]
def secure(n):
 p=W/'raw'/n
 lock(W/'protocol'/(n+'.sha256'));lock('stage.sha256',p);lock('results.sha256',p)
 j=(W/'logs'/(n+'.job')).read_text().strip()
 r={v[0]:v[1:] for v in (t.split('|')for t in (p/'accounting.psv').read_text().splitlines())}
 assert r[j][:2]==r[j+'.batch'][:2]==['COMPLETED','0:0'] and 'gres/gpu=1'in r[j][3].split(',')
 assert data(p/'run_record.json')==dict(stage=n,job=j,bundle=digest(p/'stage.sha256'))
 assert data(p/'stage.json')['reg']==digest('reg.sha256')
 return p,int(r[j][2])
def teachdir(b):return W/'raw'/('t'+str(next(i for i,ls in enumerate(blocks)if b in ls)))
def recipe(b):
 u=teachdir(b);q=data(S/b/'source.json');c=data(S/b/'demo.json');k=sorted(q)
 for f in ['source.json','demo.json']:assert digest(u/'in'/b/f)==digest(S/b/f)
 root=u/'outputs'/b
 hist=data(root/'cold.json')
 tutors={a:data(root/(a+'.json'))for a in 'AB'}
 assert all(sorted(x)==k for x in [c,hist,*tutors.values()])and len(q)==8
 for i,key in enumerate(k):
  assert hist[key]['seed']==gate.seed(key,'cold') and hist[key]['cap']==800
  for a in 'AB':
   x=tutors[a][key]
   assert x['batch_index']==i and x['batch_seed']==gate.seed(a,b) and len(x['ids'])<=256
   assert x['prompt_sha']==gate.sha(gate.code(gate.teacher(q[key],hist[key]['text'])))
 rooms=data(root/'room.json')
 assert len(rooms)==64 and {(v['k'],v['a'],v['t'])for v in rooms}==set(itertools.product(k,'ABCR',range(2)))
 for v in rooms:
  for turn,t in enumerate(['x','y'],1):
   assert v[t]['seed']==gate.seed(v['k'],v['a'],v['t'],turn)and v[t]['cap']==500 and len(v[t]['ids'])<=500
 return {y:dict(problem=q[y],student=hist[y]['text'],A=tutors['A'][y]['text'],B=tutors['B'][y]['text'],C=c[y])for y in k}
def rehearse(p,secs):
 commits=[l.split()for l in next(p.glob('gate-*.out')).read_text().splitlines()if l.startswith('COMMIT ')]
 assert set((t[1],t[2])for t in commits)==set(itertools.product(['A','B','cold','room'],['b00']))
 work=sum(float(t[3])for t in commits); overhead=max(0,secs-work)
 teach_est=math.ceil(3*overhead+23*max(work,610/8))
 expected=secs+teach_est+849+4908
 d=dict(seconds=secs,per_block=work,fixed=overhead,remaining_teach=teach_est,expected=expected,reserve_seconds=10800-expected)
 d['pass']=expected+120<10800 and len(recipe('b00'))==8
 return d
def tag(*idx):return gate.sha(gate.code(('confirm192',*idx)))[:24]
def material(b):
 db=recipe(b);order=sorted(db)
 for n in [1,2]:
  pack=[];key={}
  g=random.Random(tag('r',n,b));ks=order.copy();g.shuffle(ks)
  for k in ks:
   actors=list('ABC');g.shuffle(actors)
   u=tag(n,b,k);row=db[k];key[u]=[k,*actors]
   pack.append(dict(id=u,question=row['problem'],student=row['student'],replies=[row[a]for a in actors]))
  yield 'blind/r%d/%s.json'%(n,b),pack
  yield 'protocol/r%d_%s.json'%(n,b),key
def issue(b):
 for name,d in material(b):
  p=W/name;p.parent.mkdir(exist_ok=True)
  if p.exists():assert data(p)==d
  else:dump(p,d);p.chmod(0o400)
def jpacket(i):
 key={};pack=[]
 for b in vote_sets[i]:
  for k,r in recipe(b).items():
   for a,c in itertools.permutations('ABC',2):
    u=tag('j4',k,a,c);key[u]=[k,a,c]
    pack.append(dict(id=u,problem=r['problem'],student=r['student'],candidates=[r[a],r[c]]))
 assert len(pack)==len(key)==384
 random.Random(tag('ballot',i)).shuffle(pack)
 return pack,key
def judge(i):
 for n in ([0,3] if i==0 else [i]):secure('t'+str(n))
 items,key=jpacket(i);name='j'+str(i)
 dump('protocol/'+name+'_key.json',key)
 x=W/'inputs'/(name+'.json');dump(x,items)
 p=begin(name,vote_sets[i],480,dict(partition='gpu',task='B',roles=['qwen'],nfamilies=64,input=digest(x)))
 shutil.copyfile(x,p/'inputs.json');launch(p)
def vote_check(i):
 n='j'+str(i);p,secs=secure(n)
 pack,key=jpacket(i)
 assert data('protocol/'+n+'_key.json')==key and data(p/'inputs.json')==pack
 d=data(p/'outputs/qwen.json')
 assert d['record']['input']==digest(p/'inputs.json') and set(d['runs'])=={'J4'}
 assert len(d['solutions'])==len(d['tools'])==64
 z=d['runs']['J4'];sol={v['id']:v for v in d['solutions']};letters={int(k):v for k,v in d['letters'].items()}
 assert len(letters)==3 and sorted(letters.values())==['?','A','B']
 assert [r['id']for r in z]==[r['id']for r in pack]
 assert len(sol)==64 and set(d['tools'])==set(sol)
 for r in z:
  assert r['solve_cap']==sol[r['sid']]['truncated'] and r['letter']==letters[r['letter_id']]
  assert r['vote']==('?'if r['solve_cap']else r['letter'])
  assert r['draft_cap']==(r['draft_reason']=='length')and len(r['draft_ids'])<=192 and r['n_final']<4096
 return len(z)

