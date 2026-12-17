import tempfile,unittest,os,subprocess
from package import *
from decision import *
import worker
keys=['k'+str(i)for i in range(64)]
class Suite(unittest.TestCase):
 def test_layout(self):
  a=schedule(keys)
  assert len(a)==7680 and len(schedule(keys[:8]))==960
  assert len(set(seed(k,a,t,j)for k in keys for a in ARMS for t in (0,1)for j in (1,2)))==1024
  assert all(len(subset(k))==8 for k in keys)
  assert len(set(map(lambda r:r[-1],a)))==64*120
 def test_formula(self):
  assert gain(F(15,16),F(1))==1 and gain(F(1),F(15,16))==F(-1,16)
  assert gain(F(1),F(1))==0
 def test_score(self):
  for inp,ans,z in [(r'\boxed{1 2}','12','W'),(r'\boxed{1\,2}','12','W'),(r'\boxed{1\,234}','1234','H'),(r'\boxed{\frac{3}{6}}','1/2','H'),(r'\boxed{1}\boxed{2}','2','H'),(r'\boxed{1}\boxed{','1','M'),('45','45','M'),(r'\boxed{-0.75}','-3/4','H'),(r'\boxed{1/0}','0','W'),(r'\boxed{__import__("os")}','7','W'),(r'\boxed{1,200}','1200','H'),(r'\boxed{1/3}','1/4','W')]:assert mark(inp,ans)==z
 def test_lengths(self):
  for n in (1,735,736,737,800,1600):
   plan=close_plan([88]*n,[33,44])
   if n<=736:assert plan is None
   else:assert len(plan[0])+plan[1]==800 and plan[0][:736]==[88]*736
 def test_heldback(self):
  for arm in ['A','B','R','C','N0']:
   m=masked('abc','NEVERBEFORE',arm,'h0','h1','h2')
   assert m[-1]['content'].count('NEVERBEFORE')==1 and all('NEVERBEFORE'not in v['content']for v in m[:-1])
   assert len(m)==(2 if arm=='N0'else 8)
  with self.assertRaises(AssertionError):masked('q','leak','A','leak','h1','h2')
  assert all('NEVERBEFORE'not in str(c)for c in [cold('abc'),classroom('abc','pre','move'),teacher('abc','pre')])
 def test_null(self):
  data=[dict(key=r,n800='H',closed='H',n1600='H')for r in schedule(keys)]
  ops={k:dict(A='a',B='b',C='c')for k in keys}
  assert not decide(data,keys,ops)['advance']
  with self.assertRaises(AssertionError):rates(data[:-1],keys)
  with self.assertRaises(AssertionError):rates(data+[data[0]],keys)
 def test_direction(self):
  data=[];ops={k:dict(A='a',B='b',C='c')for k in keys}
  for r in schedule(keys):
   _,a,l,j,g,t=r
   y='H'if j%2==0 else 'W'
   if a=='N0' or a=='R':u=v=y
   else:u,v=('H','W')if a=='A'else ('W','H')if a=='B'else ('W','W')
   data.append(dict(key=r,n800=u,closed=v,n1600=v))
  z=decide(data,keys,ops)
  assert z['advance']and z['L']=='A'and z['P']=='B'
  for k in keys[:13]:ops[k]['B']='a'
  assert not decide(data,keys,ops)['advance']
 def test_payloads_and_stub(self):
  before=Path.cwd()
  class Fake:
   def __call__(self,ms,ss,cap=0,final=False):
    if final:return [dict(seed=s,cap=1600,finish="stop",ids=[1],n800='x',n1600='x',closed='x',closed_n=1)for s in ss]
    return [dict(text='TEST-ONLY',ids=[1]) for m in ms]
  with tempfile.TemporaryDirectory(dir=ROOT.parent/'logs')as td:
   try:
    ran={}
    for nm in ('teach','probe','remaining'):
     root=Path(td)/nm
     bundle(nm,root,ran.get('teach'),ran.get('probe'))
     os.chdir(root);ran[nm]=root
     subprocess.run(['/bin/bash','-n','discovery.sbatch'],check=True)
     assert not (root/'RELEASE.json').exists()
     c=get('stage.json')
     assert not list(root.rglob('*beta*'))and not list(root.rglob('*keys*'))
     Path('outputs').mkdir()
     if nm=='teach':
      assert not list(root.rglob('alpha.json'))
      for b in c['blocks']:
       for phase in ('cold','A','B','room'):worker.teach(phase,b,Fake())
      (root/'in/b00/alpha.json').write_text('{}')
      with self.assertRaises(AssertionError):worker.teach('cold','b00',Fake())
      (root/'in/b00/alpha.json').unlink()
     else:
      for b in c['blocks']:worker.exam(b,Fake())
     job=str(1700+len(ran))
     (root/'accounting.psv').write_text(''.join(job+s+'|COMPLETED|0:0|150|gres/gpu=1\n'for s in ('','.batch')))
     if nm=='probe':
      store('probe_metrics.json',dict(n=960,peak_mib=23000,elapsed_block_s=125,tokens=960,truncated=0,closed=0,sha256=sha(Path('outputs/b00.json').read_bytes())))
     store('run_record.json',dict(stage=nm,job=job,bundle=sha(Path('stage.sha256').read_bytes())))
     sealed=list(Path('outputs').rglob('*.json'))+[Path('run_record.json')]
     if nm=='probe':sealed.append(Path('probe_metrics.json'))
     (root/'results.sha256').write_text(''.join(sha(p.read_bytes())+'  '+str(p)+'\n'for p in sorted(sealed)))
    decision,rows=statistics(ran['teach'],ran['probe'],ran['remaining'])
    assert len(rows)==7680 and not decision['advance']
    (ran['probe']/'in/b00/alpha.json').write_text('{}')
    with self.assertRaises(AssertionError):statistics(ran['teach'],ran['probe'],ran['remaining'])
   finally:os.chdir(before)
if __name__=='__main__':unittest.main(verbosity=2)

