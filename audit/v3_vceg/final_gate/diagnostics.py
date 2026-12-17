from analyze import *
import itertools,math
from statistics import stdev
r=read('statistics.json')['modes']['closed'];a=r['K'];b=r['other']
labs=dataset();test=sorted(k for k in read("inputs/split.json") if read('inputs/split.json')[k]=='test')
ys={};stud={}
for f in Path('raw').glob('*.score.json'):
 for z in read(f):ys[key(z)]=int(z['closed']=='H')
for f in Path('raw').glob('*.class.json'):
 for z in read(f):stud[key(z)]=z
def hit(k,m,t,ix=range(6)):return sum(ys[k,m,i,t] for i in ix)
def gain(k,m=0,target=1,index=range(6),other=range(6)):
 return hit(k,target,b,other)-hit(k,target,a,other) if hit(k,m,b,index)>hit(k,m,a,index) else 0
deltas=[gain(k) for k in test]
assert r['policies']['diag']['vs_K']==summary(deltas)
def semi(k,m,t):
 return 2*mean([gain(k,m,t,ss,sorted(set(range(6))-set(ss))) for ss in itertools.combinations(range(6),3)])
qr={}
for m in (0,1):
 for t in (0,1):
  qr[str(m)+str(t)]=[semi(k,m,t) for k in test]
qr['within_minus_between']=[(x+y-z-w)/2 for x,y,z,w in zip(qr['00'],qr['11'],qr['01'],qr['10'])]
out=dict(three_three={k:summary(v) for k,v in qr.items()},reverse=summary([gain(k,1,0) for k in test]))
def sg(v):return (v>0)-(v<0)
delta=lambda k,m: hit(k,m,'G')-hit(k,m,'W')
def per(k):return [delta(k,0),delta(k,1)]
out['n_strict_A']=sum(delta(k,0)!=0 for k in test)
out['n_strict_B']=sum(delta(k,1)!=0 for k in test)
out['same']=sum(delta(k,0)*delta(k,1)>0 for k in test)
out['opposite']=sum(delta(k,0)*delta(k,1)<0 for k in test)
out['A_gap']=Counter(abs(delta(k,0)) for k in test)
out['A_binomial_max_SE_independent_one_arm']=math.sqrt(.25/6)
out['A_SE_paired_GminusW_mean']=mean(stdev(ys[k,0,i,'G']-ys[k,0,i,'W'] for i in range(6))/math.sqrt(6) for k in test)
out['reference_always_correct']=sum(hit(k,1,a)==6 for k in test)
out['both_perfect']=sum(hit(k,1,a)==hit(k,1,b)==6 for k in test)
out['same_arms_all6']=sum(all(ys[k,1,i,a]==ys[k,1,i,b] for i in range(6)) for k in test)
out['A_B_both_zero']=sum(per(k)==[0,0] for k in test)
out['categories']={u:summary([gain(k) for k in test if labs[k]['error_category']==u]) for u in sorted({labs[k]['error_category'] for k in test})}
out['test_judges']={}
v=read('archive/choices.json')['votes']
for j in ['math','judge']:
 out['test_judges'][j]=dict(votes=Counter(v[k][j] for k in test),same=sum(v[k][j+'0']==v[k][j+'1'] for k in test),reverse=sum(set([v[k][j+'0'],v[k][j+'1']])=={'G','W'} for k in test))
out['prompt_lengths']={z:mean(len(pub['moves'][z].split()) for pub in read("inputs/lessons.json").values()) for z in 'GW'}
out['class_duplicate_rate']={a:mean(1-len(set((stud[k,m,i,a]['s1']['text'],stud[k,m,i,a]['s2']['text']) for i in range(6)))/6 for k in test for m in range(2)) for a in 'GW'}
out['shared_key_with_source']=[k for k,p in read('hidden/exam.json').items() if any(v['answer']==read('inputs/gold.json')[k] for v in p)]
out['no_equal_target']=summary([gain(k) for k in test if k not in out['shared_key_with_source']])
store('sensitivity.json',out)
