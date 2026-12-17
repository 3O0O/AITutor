"""Exploratory metric harmonization. Separate sources, no paired causal comparison between panels."""
from common import *
from bridge import reference,decision
def compute(p):
 a=get(p/'a2.json');b=get(p/'bridge.json');real=get(p/'B_join.json')
 d={};lines=['|系统|受控内容·学生错|受控内容·学生对|课堂 S/E 全部|其中学生 E|','|:---|---:|---:|---:|---:|']
 for judge in ['J1','J2','J4']:
  r={}
  for t in ['wrong','right']:
   u=a[judge]['main']['content'][t]
   r[t]=dict(n=128,correct=u['both_correct'],wrong=u['both_wrong'],conflict=u['unstable'],missing=u['both_missing']+u['A_only']+u['B_only'])
  for name in ['classroom','student_error']:
   t=Counter();families=set()
   for row in real:
    if name=='student_error'and not all(x['student']=='E'for x in row['arms']['A']['raters']):continue
    for key,v in reference(row['arms'],'SE').items():
     if v is None:continue
     winner,mode=decision(row['pairs'][key][judge]);t['n']+=1;families.add(row['id'])
     t['conflict'if mode=='conflict'else'missing'if not winner else'correct'if winner==v else'wrong']+=1
   r[name]={k:t[k]for k in ('n','correct','wrong','conflict','missing')};r[name]['families']=len(families)
  old=b['systems'][judge]['targets']['SE']['all']
  assert all(r['classroom'][k]==old[k]for k in ['families','correct','wrong','conflict'])
  for values in r.values():
   assert sum(values[k]for k in ['correct','wrong','conflict','missing'])==values['n']
   values['strict']=values['correct']/values['n']
  d[judge]=r
  lines.append('|'+judge+'|'+'|'.join(f"{z['correct']}/{z['n']} ({z['strict']:.1%})"for z in r.values())+'|')
 return d,'\n'.join(lines)
if __name__=='__main__':
 q=Path(sys.argv[1]);d,m=compute(q);save(q/'matched.json',dict(stats=d,table=m));print(m);print(d['J4'])
