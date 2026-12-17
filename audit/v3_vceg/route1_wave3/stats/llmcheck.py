from common import *
def checked(stage,role):
 d=run(stage,role);ts=stage[0].upper();items=get(W/'inputs'/(ts+'.json'))
 r=d['record'];assert r['role']==role
 assert set(d['runs'])==dict(qwen={'J1','J4'},mistral={'J2'},llama={'Llama'})[role]
 letter={int(k):v for k,v in d['letters'].items()};assert sorted(letter.values())==['?','A','B']
 first={}
 for x in items:first.setdefault(x['problem'],x['id'])
 sol={v['id']:v for v in d['solutions']}
 assert list(sol)==list(first.values()) and len(sol)==len(d['solutions'])==dict(A=128,B=64)[ts]
 assert len(d['tools'])==(len(sol) if role=='qwen'else 0)
 for p,sid in first.items():
  s=sol[sid]
  assert ('Problem\n'+p+'\n\n')in s['messages'][1]['content']
  assert s['truncated']==(s['finish_reason']=='length') and 0<len(s['token_ids'])<=1536
  assert len(s['prompt_token_ids'])+1536<=4096
  if d['tools']:assert d['tools'][sid]['covered']==(d['tools'][sid]['status']=='exact')
 meta=dict(solve_n=len(sol),solve_capped=sum(y['truncated']for y in sol.values()),tool_covered=sum(v['covered']for v in d['tools'].values()),gpu=r['gpu'],runs={})
 for arm,z in d['runs'].items():
  assert [y['id']for y in z]==[x['id']for x in items]
  assert len({y['prompt_sha']for y in z})==len(z)
  for x,y in zip(items,z):
   assert first[x['problem']]==y['sid']
   assert y['solve_cap']==sol[y['sid']]['truncated']
   assert y['draft_cap']==(y['draft_reason']=='length') and len(y['draft_ids'])<=192
   assert y['letter']==letter[y['letter_id']] and y['vote']==('?'if y['solve_cap']else y['letter'])
   assert y['n_in']<=4096-192 and y['n_final']<4096
   assert all(re.fullmatch('[0-9a-f]{64}',y[k])for k in ['prompt_sha','final_sha'])
  meta['runs'][arm]=dict(n=len(z),solve_missing=sum(y['solve_cap'] for y in z),draft_cap=sum(y['draft_cap']for y in z),empty_draft=sum(not y['draft'].strip() for y in z),explicit_abstention=sum(y['letter']=='?'and not y['solve_cap']for y in z),max_context=max(y['n_final']for y in z))
 return d['runs'],meta
