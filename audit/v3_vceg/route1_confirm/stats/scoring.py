import re
from fractions import Fraction as F
def lastbox(s):
 m=list(re.finditer(r'\\boxed\s*\{',s))
 if not m:return ''
 pos=m[-1].end();d=1
 for j in range(pos,len(s)):
  if s[j]=='{':d+=1
  if s[j]=='}':d-=1
  if d==0:return s[pos:j].strip()
 return ''
def mark(s,truth):
 b=lastbox(s)
 if not b:return 'M'
 t=b.strip().replace('−','-')
 if len(t)>=2 and t[0]==t[-1]=='$':t=t[1:-1].strip()
 if re.fullmatch(r'[+-]?\d{1,3}(?:\\,\d{3})+(?:\.\d+)?',t):t=t.replace('\\,','')
 if re.search(r'\d\s+\d',t):return 'W'
 t=re.sub(r'\s+','',t)
 if re.fullmatch(r'[+-]?\d{1,3}(,\d{3})+(\.\d+)?',t):t=t.replace(',','')
 f=re.fullmatch(r'([+-]?)\\(?:d|t)?frac\{(-?\d+)\}\{(\d+)\}',t)
 try:
  if f:val=(-1 if f[1]=='-'else 1)*F(int(f[2]),int(f[3]))
  elif re.fullmatch(r'[+-]?(?:\d+/\d+|\d+(?:\.\d*)?|\.\d+)',t):val=F(t)
  else:return 'W'
  return 'H' if val==F(truth)else 'W'
 except (ZeroDivisionError,ValueError):return 'W'
