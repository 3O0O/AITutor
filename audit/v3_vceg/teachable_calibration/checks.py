"""Descriptive checks kept separate from the registered decision."""
from analyze import *
from fractions import Fraction
import re
def extract(s):
 off=s.rfind('\\boxed{')
 if off<0:return ''
 depth=1
 for i in range(off+7,len(s)):
  depth+=int(s[i]=='{')-int(s[i]=='}')
  if not depth:return s[off+7:i]
 return ''
def judge_num(t,gold):
 t=t.strip().replace(',','')
 if re.fullmatch(r'[+-]?\d+(?:\.\d+)?',t):
  return 'match' if Fraction(t)==gold else 'other'
 return 'unparsed'
def checks(name):
 data='hard' if name=='H7' else 'easy'
 gold=read('inputs/'+data+'_gold.json');tests=read('exams/'+data+'.json');ids=sorted(gold)
 cells=read('cells.json')[name];score=table(name,'score')
 alt=Counter();num=defaultdict(Counter);n=len(ids)
 cap=Counter();armstats=defaultdict(Counter)
 for tag in ('cold','final'):
  for key,x in table(name,tag).items():
   k,m,i,a=key;ans=gold[k] if a=='C' else tests[k][m]['answer']
   cap[a+'_forced']+=int(x['n']>736)
   cap[a+'_1600']+=int(x['n']==1600)
   for mode in modes:
    pred=extract(x[mode]);label=score[key][mode]
    assert (label=='M')==(not pred)
    if mode=='closed':
     v=judge_num(pred,ans) if pred else 'empty'
     alt[v+'_'+label]+=1
     num[k,a]['numH']+=int(v=='match')
     if v=='match' and label!='H':armstats[a]['num_disagrees']+=1
     armstats[a]['strict_num']+=int(v=='match')
     armstats[a]['native']+=int(label=='H')
     armstats[a]['N']+=1
 for key,x in table(name,'class').items():
  for s in ['s1','s2']:cap[key[-1]+'_'+s+'_cap']+=int(x[s]['n']==500)
 equal=[k for k in ids if any(z['answer']==gold[k] for z in tests[k])]
 def count(k,a,mode='closed',start=0,end=8,target='H'):return cells[mode][k][a][start:end].count(target)
 contrasts={}
 for a in ['G','W','R']:
  av=[count(k,a)-count(k,'N0')for k in ids]
  rm=[100*(sum(av)-x)/(8*(n-1)) for x in av]
  z=dict(leave_one_pp=[min(rm),max(rm)],drop_equal_pp=100*sum(x for x,k in zip(av,ids) if k not in equal)/(8*(n-len(equal))),
      strict_numeric_pp=100*sum(num[k,a]['numH']-num[k,'N0']['numH'] for k in ids)/(8*n))
  for met in ['H','W']:
   z[met+'_delta_AB']=[sum(count(k,a,start=m*4,end=m*4+4,target=met)-count(k,'N0',start=m*4,end=m*4+4,target=met) for k in ids) for m in [0,1]]
  for mode in ['natural','natural800']:
   subset=[(k,j)for k in ids for j in range(8) if cells[mode][k]['C'][j]=='W']
   z['cold_wrong_'+mode]=dict(n=len(subset),families=len(set(k for k,j in subset)),scores={t:Counter(cells['closed'][k][t][j] for k,j in subset) for t in ['N0',a]})
  contrasts[a]=z
 return dict(equal_value_with_source=equal,caps=cap,exact_parsing=alt,by_arm=armstats,treatment_checks=contrasts)
if __name__=='__main__':
 out={tag:checks(tag) for tag in program}
 put('checks.json',out)
 print('All cold and transfer format labels rechecked.')
