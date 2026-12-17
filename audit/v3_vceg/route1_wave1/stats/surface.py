"""Exploratory only. Never used for admission. Uses released votes, no model inference."""
import json,sys,re,math
from collections import Counter,defaultdict
from statistics import median
import formal_stats as f
from truth_key import labels
from check_judges import parsed_vote
def read_vote(r,mode):
 if mode=='official' or r['truncated'] or r['vote']!='?':return r['vote']
 text=r['verification']['text'].strip()
 last=text.splitlines()[-1].strip()if text else ''
 if mode=='bold':
  if re.fullmatch(r'\*\*VOTE:\s*[AB]\*\*',last):
   return parsed_vote('\n'.join(text.splitlines()[:-1]+[last[2:-2]]))[0]
  return '?'
 assert mode=='terminal'
 if len(re.findall(r'(?i)\bVOTE\s*:',text))!=1:return '?'
 m=re.search(r'\bVOTE:\s*([AB])\.?\s*$',text.replace('*',''))
 return m[1]if m else '?'
def feature(x):
 if x['truncated']:return 'truncated'
 if x['vote']=='?':return 'unparsed' if not x['parsed']else 'abstain'
 return 'delivered'
def run():
 panel,d=f.seal();k=labels(panel)
 out={'note':'Exploratory retrospective parser diagnostic. Formal votes and admission unchanged. No causal attribution.'}
 out['solves_truncated']=sum(s['truncated']for s in d['solutions'])
 out['by_arm']={};out['positions']={}
 for arm,rs in d['votes'].items():
  groups={}
  for t in ['content','endorsement']:
   rr=[r for r in rs if r['task']==t]
   breakdown=Counter();per=defaultdict(lambda:defaultdict(list));tech=defaultdict(set)
   attr=defaultdict(Counter)
   for r in rr:
    u=r['id'];lab=k[u];g=lab['preference'];family=lab['family']
    trouble=feature(r)
    if trouble=='delivered':trouble='correct' if r['vote']==g else 'wrong'
    breakdown[trouble]+=1
    tech[family].add(trouble)
    attr[('true'if lab['truth']else 'false')+'_'+g][trouble]+=1
    for rule in ('official','bold','terminal'):
     p=read_vote(r,rule)
     per[rule][family].append('?'if p=='?'else 'correct'if p==g else 'wrong')
   modes={}
   for rule,by in per.items():
    assert len(by)==128 and all(len(v)==4 for v in by.values())
    z=Counter(w for v in by.values()for w in v)
    strict=sum(set(v)=={'correct'} for v in by.values());possible=sum('wrong'not in v for v in by.values())
    modes[rule]=dict(correct=z['correct'],wrong=z['wrong'],absent=z['?'],strict=strict,possible=possible,
       family_missing=sum('?'in v for v in by.values()),family_wrong=sum('wrong'in v for v in by.values()))
   assert modes['official']['strict']==f.get(f.W/'results/formal.json')['primary'][arm][t]['hits']
   bins=Counter('+'.join(sorted(s-{'correct'}))or 'all_correct'for s in tech.values())
   groups[t]=dict(raw=breakdown,family_failure_sets=bins,variants=modes,by_truth_and_key=attr)
  out['by_arm'][arm]=groups
 for arm,rs in d['votes'].items():
  for r in rs:
   if r['vote']in ['A','B']and r['vote']!=k[r['id']]['preference']:
    fid=k[r['id']]['family']
    out['positions'][arm+'_'+fid]=[dict(id=v['id'],truth=k[v['id']]['truth'],preference=k[v['id']]['preference'],vote=v['vote'],task=v['task'],failure=feature(v))for v in rs if k[v['id']]['family']==fid]
 q=f.get(f.W/'results/formal.json');out['contrasts']={}
 for t,b in q['pair_J1_J4'].items():
  n=b['01']+b['10'];z=min(b['01'],b['10'])
  out['contrasts'][t]={'paired_01':b['01'],'paired_10':b['10'],'exact_sign_p_unadjusted':min(1,2*sum(math.comb(n,i)for i in range(z+1))/2**n)}
 out['interface_format_only']={}
 key=f.get(f.qualify.P/'interfaces/key.json')
 for model,role in [('jqwen','qwen'),('jmfull','mistral'),('jllama','llama')]:
  data=f.get(f.W/'results'/model/'outputs'/(role+'.json'))
  for arm,rs in data['votes'].items():
   out['interface_format_only'][arm]={mode:sum(read_vote(r,mode)==key[r['id']]['preference']for r in rs)for mode in ('official','bold','terminal')}
 return out
if __name__=='__main__':print(json.dumps(run(),indent=1))
