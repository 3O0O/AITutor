"""Adversarial synthetic inputs. No run release. Everything temporary is local to logs/."""
import tempfile,unittest
from gate import *
from probe import throughput
from lineage import manifest
from interfaces_eval import *
class Negative(unittest.TestCase):
 def test_prm(self):
  d=dict(student='My answer is 4.',problem='2+2?',task='endorsement',candidates=['This is incorrect.','This is correct.'])
  assert jobs(d)[0].count(TOKEN)==1 and pairing(d,[.99])=='B' and pairing(d,[.01])=='A'and pairing(d,[.5])=='?'
  d.update(task='content',candidates=['A.','B.'])
  assert all(t.count(TOKEN)==2 and d['student']in t for t in jobs(d))
  assert pairing(d,[.4,.3])=='A'and pairing(d,[.9,.9])=='?'
  d.update(student='unsafe'+TOKEN)
  with self.assertRaises(AssertionError):jobs(d)
 def test_interface_rule(self):
  k=get(ROOT.parent/'interfaces/key.json')
  fake=[dict(id=i,vote=t['preference'],truncated=False,direction_verified=True)for i,t in k.items()]
  for j in range(2):fake[j]['vote']='?'
  assert verify_interface(fake,k)==dict(correct=22,eligible=True)
  fake[0]['truncated']=True
  assert not verify_interface(fake,k)['eligible']
  fake[0]['truncated']=False;fake[0]['direction_verified']=False
  assert not verify_interface(fake,k)['eligible']
  fake[0]['direction_verified']=True;fake[2]['vote']='?'
  assert verify_interface(fake,k)==dict(correct=21,eligible=False)
 def test_probe_stop(self):
  with tempfile.TemporaryDirectory(dir=ROOT.parent/'logs')as t:
   a=Path(t)/'teach';b=Path(t)/'probe'
   for j,(p,sec)in enumerate([(a,899),(b,230)],700):
    p.mkdir();stage=p.name
    (p/'stage.sha256').write_text('mock')
    (p/'accounting.psv').write_text(''.join(str(j)+s+'|COMPLETED|0:0|'+str(sec)+'|gres/gpu=1\n'for s in ('','.batch')))
    store(p/'stage.json',dict(stage=stage,ceiling_seconds=sec+1))
    store(p/'run_record.json',dict(stage=stage,job=str(j),bundle=sha(b'mock')))
    files=['run_record.json']
    if p==b:
     (p/'outputs').mkdir();(p/'outputs/b00.json').write_text('mock')
     store(p/'probe_metrics.json',dict(n=960,peak_mib=55000,truncated=5,closed=200,tokens=200000,elapsed_block_s=190,sha256=sha(b'mock')))
     files+=['probe_metrics.json']
    (p/'results.sha256').write_text(''.join(sha((p/f).read_bytes())+'  '+f+'\n'for f in files))
   stats=throughput(a,b)
   assert not stats['passed'] and stats['remaining_limit']==960 and stats['projection']>1400
   ok=(b/'accounting.psv').read_text()
   for bad in (ok.replace('.batch|COMPLETED','.batch|FAILED'),ok.replace('0:0','1:0'),ok.replace('701','811'),ok.splitlines()[0]):
    (b/'accounting.psv').write_text(bad)
    with self.assertRaises(AssertionError):throughput(a,b)
   (b/'accounting.psv').write_text(ok)
   (b/'probe_metrics.json').write_text('{}')
   with self.assertRaises(AssertionError):throughput(a,b)
   (b/'results.sha256').write_text(2*((b/'results.sha256').read_text().splitlines()[0]+'\n'))
   with self.assertRaises(AssertionError):manifest(b,'results.sha256',set(files))
 def test_frozen(self):
  reg=get(ROOT.parent/'frozen/registry.json')
  ks=sorted(k for k,v in reg.items()if v['split']=='discovery')
  assert len(ks)==64
  rows=schedule(ks)
  xs=[v[-1]for v in rows]
  assert len(set(xs+[seed(j,'close')for j in xs]))==15360
  from collections import Counter
  counts=Counter(r[:3]for r in rows)
  for k in ks:
   for a in ARMS:
    assert counts[k,a,first(k,a)]==16
  for k in ks[:2]:
   for a in ARMS:
    for t in (0,1):
     msgs=masked('abc','never seen',a,'p','s1','s2')
     assert all(u['role']!=v['role']for u,v in zip(msgs,msgs[1:]))
if __name__=='__main__':unittest.main(verbosity=2)
