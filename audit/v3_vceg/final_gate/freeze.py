from screen import *
from collections import Counter
import itertools
r=random.Random(396157)
data=dataset()
g=tsv('blind/guidance.tsv',2);qc=tsv('blind/action_qc.tsv',3)
assert set(qc)=={k for k in data if not g[k][0].startswith('SKIP')}
assert all(v[0] in ('PASS','FAIL') for v in qc.values())
examdata=exam();rv=read('hidden/reviewer_key.json')
judgments={}
for i in range(3):
 z=tsv('hidden/vote%d.tsv'%i,4)
 assert set(z)==set(list(data)[i::3])
 judgments.update(z)
exc={};kept=[]
def keytxt(s):return re.sub('[^a-z]','',s.lower())
seen=set(keytxt(z['problem']) for z in data.values())
for k in data:
 if k not in qc:exc[k]=['source',g[k][0]];continue
 if qc[k][0]!='PASS':exc[k]=['lesson',qc[k][1]];continue
 u,v,ok=judgments[k]
 if ok!='PASS':
  exc[k]=['semantic',ok];continue
 pair=[]
 for m,name in enumerate(rv[k]):
  question,expr=examdata[name][k]
  try:
   ans=calc(expr);assert ans.denominator==1 and ans>0
   assert ans==int([u,v][m])
  except Exception:exc[k]=['verification',name];break
  if keytxt(question) in seen or len(question)<36:
   exc[k]=['duplicate',name];break
  pair.append(int(ans));seen.add(keytxt(question))
 if k in exc:continue
 if pair[0]==pair[1]:exc[k]=['equal answer'];continue
 kept.append(k)
print('screened',len(data),len(kept),Counter(z[0] for z in exc.values()))
assert len(kept)>=112
r.shuffle(kept)
cols={};assignment={};public={};gold={};cases={}
for ix,k in enumerate(kept):
 z=data[k];public[k]=common(z,g[k][0]);gold[k]=int(z['reference_solution'].strip().splitlines()[-1].strip())
 assignment[k]='dev' if ix<32 else 'test'
for s in ['dev','test']:
 seq=[k for k in kept if assignment[k]==s];r.shuffle(seq)
 for j,k in enumerate(seq):
  dirs=['dawn','dusk'][::1 if j%2==0 else -1]
  cases[k]=[dict(author=name,q=examdata[name][k][0],answer=int(calc(examdata[name][k][1]))) for name in dirs]
  for t in cases[k]:
   assert all(t['q'] not in json.dumps(v,ensure_ascii=False) for v in public.values())
save('hidden/exclusions.json',exc);save('inputs/lessons.json',public);save('inputs/split.json',assignment);save('inputs/gold.json',gold);save('hidden/exam.json',cases)
blocks={}
for bi in range(8):
 blocks['b%02d'%bi]=kept[bi::8]
save('inputs/blocks.json',blocks)
# Separate order-independent packets. Judges never get source key, arm, metadata, exam, full reference or future response.
mapping={}
for role in ('judge','math'):
 order=(['G','W']*((len(kept)+1)//2))[:len(kept)]
 r.shuffle(order)
 for rep in (0,1):
  packets=[]
  for k,first in zip(kept,order):
   z=public[k];names=[first,('W' if first=='G' else 'G')][::1 if rep==0 else -1]
   bid='J'+str(r.getrandbits(48));assert bid not in mapping
   mapping[bid]=[k,role,rep,names]
   tail='\nNow work through the original problem yourself, explain the correction, and give your final answer.'
   assert all(x.endswith(tail) for x in z['moves'].values())
   packets.append([bid,z['question'],z['teacher'],z['student']]+[z['moves'][a][:-len(tail)] for a in names])
  r.shuffle(packets)
  with open('blind/%s%d.jsonl'%(role,rep),'x') as f:
   for v in packets:f.write(json.dumps(v,ensure_ascii=False)+'\n')
save('hidden/order.json',mapping)
print('trial',len(kept)*24,Counter(assignment.values()))
