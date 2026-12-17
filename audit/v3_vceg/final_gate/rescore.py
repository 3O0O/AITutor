"""Independent equality crosscheck for this archive only. Original grader remains primary."""
from analyze import *
import decimal
D=decimal.Decimal
def extract(s):
 idx=s.rfind('\\boxed{')
 if idx<0:return ''
 n=1
 for j in range(idx+7,len(s)):
  n+=int(s[j]=='{')-int(s[j]=='}')
  if not n:return s[idx+7:j].strip()
 raise ValueError('incomplete box')
def numeric(v):
 if v.endswith(r'\%'):v=v[:-2] # numeric percent convention observed in this trial
 if re.fullmatch(r'\d+(?:\.\d+)?',v):return Q(D(v))
 frac=re.fullmatch(r'\\frac\{(\d+)\}\{(\d+)\}',v)
 if frac:return Q(int(frac[1]),int(frac[2]))
 raise ValueError(v)
q=read('hidden/exam.json');summary0=defaultdict(Counter)
for b in read('inputs/blocks.json'):
 table={key(t):t for t in read('raw/'+b+'.score.json')}
 for x in read('raw/'+b+'.final.json'):
  k,m,r,a=key(x)
  ans=q[k][m]['answer']
  for mode in ('closed','natural800','natural'):
   v=extract(x[mode])
   result='M' if not v else 'H' if numeric(v)==ans else 'W'
   assert result==table[key(x)][mode],(key(x),mode)
   summary0[mode][result]+=1
gold=read('inputs/gold.json');ky=read('hidden/order.json');split=read('inputs/split.json')
count={}
for j in [0,1]:
 rows=tsv(f'blind/math{j}.tsv',3)
 fits=[]
 for i,(_,text) in rows.items():
  k=ky[i][0]
  if split[k]!='test':continue
  values=re.findall(r'=\s*\$?(\d+(?:\.\d+)?)',text.replace(',',''))
  fits.append(any(Q(z)==gold[k] for z in values))
 count[j]=dict(equation_mentions_key=sum(fits),n=len(fits))
print('Numeric rescore identical',dict(summary0),'math evidence',count)
store('rescore.json',dict(rescore=summary0,mentions=count))
