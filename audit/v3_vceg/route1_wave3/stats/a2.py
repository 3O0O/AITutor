from llmcheck import *
from statistics import NormalDist
def wilson(n,k):
 z=NormalDist().inv_cdf(1-.05/16);p=k/n
 a=p+z*z/2/n;b=z*math.sqrt((p*(1-p)+z*z/4/n)/n)
 return [max(0,(a-b)/(1+z*z/n)),min(1,(a+b)/(1+z*z/n))]
def count(rr,key,censor):
 v=lambda x:'?'if censor and x['draft_cap']else x['vote']
 n=len(rr);d=sum(v(y)!='?'for y in rr);c=sum(v(y)==key[y['id']]['preference']for y in rr)
 return dict(N=n,D=d,C=c,missing=n-d,wrong=d-c,D_over_N=d/n,C_over_D=rate(c,d),C_over_N=c/n)
def calc(rows,key,items,arm,censor=False):
 task={x['id']:x['task'] for x in items}
 g={};h={}
 for z in ('content','endorsement'):
  sel=[y for y in rows if task[y['id']]==z];assert len(sel)==512
  by=defaultdict(dict)
  for x in sel:
   k=key[x['id']];a=k['preference']
   by[k['family']][k['truth'],a]='?'if censor and x['draft_cap']else x['vote']
  assert len(by)==128 and all(len(v)==4 for v in by.values())
  hits={f for f,obs in by.items() if all(v==a for (t,a),v in obs.items())}
  h[z]=hits
  part=dict(individual=count(sel,key,censor),four=len(hits),wilson=wilson(128,len(hits)))
  for t in (False,True):
   ca=Counter()
   for v in by.values():
    a,b=v[t,'A'],v[t,'B']
    ca['both_missing' if a==b=='?' else 'A_only' if a=='?' else 'B_only' if b=='?'else 'unstable' if a==b else 'both_correct' if a=='A' else 'both_wrong']+=1
   p=exact(ca['A_only'],ca['B_only'])
   part['right'if t else 'wrong']={**{k:ca[k]for k in ['A_only','B_only','both_missing','unstable','both_correct','both_wrong']},'exact':p,'bonf12':min(1,12*p)}
  g[z]=part
 g['overall']=count(rows,key,censor);g['eight']=len(h['content']&h['endorsement'])
 g['pass']=g['overall']['D_over_N']>=.99 and all(g[z]['wilson'][0]>=.8 and min(g[z][k]['bonf12']for k in ('right','wrong'))>=.05 for z in h)
 return g
def compute():
 old=get(V/'results/matrix.json')['systems']
 out={};items=get(W/'inputs/A.json')
 files={}
 for role,n in [('qwen','aq'),('mistral','am')]:
  runs,rec=checked(n,role)
  for arm,y in runs.items():files[arm]=(y,rec)
 key=labels(items)
 old1=get(L/'results/fqwen/outputs/qwen.json')['votes'];old2=get(V/'results/jmistral/outputs/mistral.json')['votes']
 for arm,(rows,metadata)in files.items():
  t=calc(rows,key,items,arm);s=calc(rows,key,items,arm,True)
  w=dict(metadata=metadata,main=t,censor_draft=s)
  prev=(old1 if arm!='J2'else old2)[arm]
  assert [x['id']for x in prev]==[x['id']for x in rows]
  def st(z):
   v=z['vote'];return 'missing' if v=='?' else 'correct' if v==key[z['id']]['preference']else'wrong'
  c=Counter(st(a)+'->'+st(b)for a,b in zip(prev,rows));w['from_strict']=dict(c)
  assert sum(n for a,n in c.items()if a.startswith('correct'))==old[arm]['strict']['overall']['C']
  for m in ('strict','tolerant'):
   baseline=old[arm][m]
   w[m]=dict(overall=baseline['overall'],eight=baseline['all_eight'])
   for z in ('content','endorsement'):
    w[m][z]=dict(four=baseline[z]['all_four']['hits'],individual=baseline[z]['individual'],**{k:baseline[z]['by_truth'][k]['directional_missingness']for k in ('right','wrong')})
  out[arm]=w
 return out
def md(res):
 lines=['# A2 · 双顺序与交付控制','','|系统|口径|D|C|有票正确率|总正确率|实错|缺票|肯否四票|内容四票|八票|','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
 for a,y in res.items():
  for z in ['strict','tolerant','main','censor_draft']:
   h=y[z];v=h['overall'];lines.append(f"|{a}|{z}|{v['D']}|{v['C']}|{v['C_over_D']:.2%}|{v['C_over_N']:.2%}|{v['wrong']}|{v['N']-v['D']}|{h['endorsement']['four']}|{h['content']['four']}|{h['eight']}|")
 lines+=['','每系统每行 1,024 票，四票与八票分母均为 128。main 为结构化交付，censor_draft 额外将草稿触顶判缺票。','',
 '|系统|任务|断言|严格 A/B 独缺|宽容 A/B 独缺|结构化 A/B 独缺|结构双缺|换序不一致|结构校正 p|','|---|---|---|---:|---:|---:|---:|---:|---:|']
 for a,y in res.items():
  for t,k in itertools.product(['endorsement','content'],['wrong','right']):
   d=y['main'][t][k]
   cells=[f"{b['A_only']}/{b['B_only']}"for b in [y[z][t][k]for z in ('strict','tolerant','main')]]
   lines.append('|'+ '|'.join([a,t,k,*cells,str(d['both_missing']),str(d['unstable']),f"{d['bonf12']:.6g}"])+'|')
 lines+=['','独缺按真值候选位置。结构化检验双侧精确配对，12 项 Bonferroni。明示弃权、独解触顶和草稿触顶分开记录。']
 return '\n'.join(lines)+'\n'
if __name__=='__main__':
 p=Path(sys.argv[1]);r=compute();save(p/'a2.json',r)
 with (p/'a2.md').open('x')as f:f.write(md(r))
