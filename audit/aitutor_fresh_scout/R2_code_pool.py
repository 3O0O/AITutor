"""R1 PyMETA development snapshots only. Does not run learner code."""
from pymeta_probe import *
import ast
def tag(x):
 try:return ast.dump(ast.parse(x),include_attributes=False)
 except (ValueError,SyntaxError):return None
def outcome(s):return s['all_errortype2'],s['m']
z=collections.defaultdict(lambda:collections.defaultdict(set))
with warnings.catch_warnings():
 warnings.simplefilter("ignore")
 for attempts in d.values():
  for s in attempts:
   if s['status']=='1' and s['m'] and tag(s['studentAnswer']):
    z[(s['questionId'],tag(s['studentAnswer']))][s['userId']].add(outcome(s))
 cases=[]
 for r,s in a:
  ts=list(dict.fromkeys(tag(v) for v in itertools.islice(repairs(norm(r['studentAnswer'])),8)))
  u=r['userId']
  values=[z.get((s['questionId'],v),{}) for v in ts]
  def evaluate(exclude_self):
   ys=[set().union(*(gs for who,gs in vv.items() if not exclude_self or who!=u)) for vv in values]
   match=[yy=={outcome(s)} for yy in ys];unknown=[len(yy)!=1 for yy in ys]
   full=bool(ys) and not any(unknown)
   return dict(full=full,firstok=any(match[:1]),anyok=any(match),firstknown=bool(ys) and not unknown[0],
               can_gain_min=bool(ys) and not unknown[0] and not match[0] and any(match[1:]),
               can_gain_max=len(ys)>1 and not match[0] and (any(match[1:]) or any(unknown[1:])),
               diff=full and len(set().union(*ys))>1)
  c=dict(u=u,g=r['g'],n=len(ts),multi=len(s['m'])>=2,passed=y(s)=='ok',ast1=tag(s['studentAnswer']) in ts[:1],astany=tag(s['studentAnswer']) in ts)
  c.update(evaluate(False))
  c.update({'other_'+k:v for k,v in evaluate(True).items()})
  cases.append(c)
def report(label,subset):
 vals={k:sum(v[k] for v in subset) for k in subset[0] if k not in ['u','g','n']} if subset else {}
 print(label,'n',len(subset),'u',len({v['u'] for v in subset}),'g',len({v['g'] for v in subset}),'pool',dict(Counter(v['n'] for v in subset)),'metrics',vals)
report('all',cases)
for name,pred in [('complete',lambda r:r['full']),('incomplete nonempty',lambda r: r['n'] and not r['full']),('no patch',lambda r:not r['n']),('complete multiAST',lambda r:r['full'] and r['n']>1),('complete w/ multi test',lambda r:r['full'] and r['multi']),('complete independent users only',lambda r:r['other_full']),('first known',lambda r:r['firstknown'])]:
 report(name,[r for r in cases if pred(r)])
