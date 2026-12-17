"""Run in the same directory as pymeta_probe. Audit known outcomes only, no learner execution.
AST matches are a diagnostic of coverage, never a source of inputs to a policy."""
from pymeta_probe import *
import ast
def tag(x):
 try:return ast.dump(ast.parse(x),include_attributes=False)
 except (ValueError,SyntaxError):return None
def outcome(s):return s['all_errortype2'],s['m']
z=collections.defaultdict(set)
with warnings.catch_warnings():
 warnings.simplefilter("ignore")
 for attempts in d.values():
  for s in attempts:
   if s['status']=='1' and s['m'] and tag(s['studentAnswer']):
    z[(s['questionId'],tag(s['studentAnswer']))].add(outcome(s))
 print('observed ASTs, conflicting outcomes',len(z),sum(len(x)>1 for x in z.values()))
 res=Counter()
 for r,s in a:
    pairs=list(dict.fromkeys(tag(v) for v in itertools.islice(repairs(norm(r['studentAnswer'])),8)))
    target=tag(s['studentAnswer'])
    known=[z.get((s['questionId'],v),set()) for v in pairs]
    res['candidate exists']+=int(bool(pairs))
    res['first same AST']+=int(target in pairs[:1])
    res['any same AST']+=int(target in pairs)
    res['many distinct ASTs']+=int(len(pairs)>1)
    res['first observed w/unique outcome']+=int(bool(known) and len(known[0])==1)
    good=[v=={outcome(s)} for v in known]
    res['first matching outcome observed']+=int(any(good[:1]))
    res['any matching outcome observed']+=int(any(good))
    res['first known false']+=int(bool(known) and len(known[0])==1 and not good[0])
    res['first known false and other known true']+=int(bool(known) and len(known[0])==1 and not good[0] and any(good))
    res['fully mapped']+=int(bool(known) and all(len(v)==1 for v in known))
 print(res)
