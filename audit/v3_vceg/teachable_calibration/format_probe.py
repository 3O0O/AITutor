"""Post-hoc only. No selections or new labels for the registered test."""
from analyze import *
import re
from fractions import Fraction
def probe(tag):
 part='hard' if tag=='H7' else 'easy'
 exam=read('exams/'+part+'.json');gold=read('inputs/'+part+'_gold.json')
 marks=table(tag,'score');r={**table(tag,'cold'),**table(tag,'final')};c=table(tag,'class')
 out={'class_finish':{s:Counter(z[s]['finish'] for z in c.values())for s in ('s1','s2')},'by_arm':{}}
 for a in arms:
  b=Counter()
  for (k,m,j,t),x in r.items():
   if t!=a:continue
   b['total']+=1
   ref=gold[k] if a=='C' else exam[k][m]['answer']
   status=marks[k,m,j,t]['closed']
   b[status]+=1
   if status=='M':
    b['M_'+x['finish']]+=1
    if x['n']<=736:b['M_short']+=1
   z=x['closed'][-180:].replace(',','').replace('−','-')
   hits=re.findall(r'(?<!\d)[+-]?\d+(?:\.\d+)?',z)
   if hits:
    b['has_last']+=1
    if Fraction(hits[-1])==ref:
     b['last_match']+=1;b[status+'_last_match']+=1
  out['by_arm'][a]=b
 return out
if __name__=='__main__':
 o={tag:probe(tag)for tag in program}
 put('format_probe.json',o)
 print('Unregistered sensitivity, E1',o['E1'])
