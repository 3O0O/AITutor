"""One model per allocation. First solve privately, then separate paired checks,
then a constrained A/B/? field. Labels never enter the worker."""
import hashlib,sys,json,time,importlib.metadata
import base,exact
def shaids(seq):return hashlib.sha256(json.dumps(list(seq),separators=(',',':')).encode()).hexdigest()
def evaluate(items,task,role,root):
 assert importlib.metadata.version('vllm')=='0.8.5.post1'
 from vllm import SamplingParams
 assert task=='B' and role=='qwen' and base.ENGINE['enable_prefix_caching']
 eos=base.metadata(root,role)
 gen=base.Generator(root,role,eos);tok=gen.tok
 first={}
 for row in items:first.setdefault(row['problem'],row['id'])
 assert len(first)*6==len(items)
 sols=gen(list(first.values()),[base.solve_prompt(s)for s in first],1536)
 lookup={s['id']:s for s in sols}
 tools={i:exact.check(s)for i,s in lookup.items()}
 letters={}
 for c in 'AB?':
  # Native token ID, without a beginning-of-sequence or implicit leading space.
  z=tok.convert_tokens_to_ids(c)
  assert type(z)is int and tok.decode([z],skip_special_tokens=False).strip()==c
  letters[z]=c
 assert len(letters)==3
 prm=SamplingParams(**base.SAMPLING,max_tokens=192,stop_token_ids=eos,stop=['\nVOTE:','\nVote:','\n**VOTE:'])
 fin=SamplingParams(**base.SAMPLING,max_tokens=1,allowed_token_ids=list(letters))
 def generate(ps,params,limit):
  assert all(0<len(v)<=4096-limit for v in ps)
  outs=gen.model.generate([dict(prompt_token_ids=t)for t in ps],sampling_params=params,use_tqdm=False)
  assert len(outs)==len(ps)
  for v,u in zip(ps,outs):assert v==list(u.prompt_token_ids)and u.finished and len(u.outputs)==1
  return [u.outputs[0]for u in outs]
 arm='J4'
 chats=[];records=[];ps=[]
 for row in items:
  sid=first[row['problem']]
  so=dict(lookup[sid],id=row['id']);tool=dict(tools[sid],id=row['id'])
  msg=base.vote_prompt(row,so,tool)
  a=base.render(tok,role,msg)
  chats.append(msg);ps.append(a)
  records.append(dict(id=row['id'],sid=sid,prompt_sha=shaids(a),n_in=len(a),solve_cap=so['truncated']))
 print('DRAFT',arm,len(ps),max(map(len,ps)),time.time(),flush=True)
 order=sorted(range(len(records)),key=lambda i:(items[i]['problem'],i))
 for start in range(0,len(order),48):
  group=order[start:start+48]
  print('BLOCK',arm,start,time.time(),flush=True)
  ds=generate([ps[i]for i in group],prm,192)
  inputs=[]
  for msg,a,z,r in zip([chats[i]for i in group],[ps[i]for i in group],ds,[records[i]for i in group]):
   assert z.finish_reason in ('length','stop')
   tail=z.text.strip()+'\nVOTE: '
   # Re-encode only the generated text; EOS tokens never go into another chat.
   ids=a+tok.encode(tail,add_special_tokens=False)
   inputs.append(ids)
   r.update(draft=z.text,draft_ids=list(z.token_ids),draft_reason=z.finish_reason,draft_stop=z.stop_reason,draft_cap=z.finish_reason=='length',final_sha=shaids(ids),n_final=len(ids))
  ys=generate(inputs,fin,1)
  for z,r in zip(ys,[records[i]for i in group]):
   assert len(z.token_ids)==1
   out=letters[z.token_ids[0]]
   r.update(letter=out,letter_id=z.token_ids[0],vote='?'if r['solve_cap']else out)
 print('COMMIT',arm,len(records),time.time(),flush=True)
 return dict(runs={arm:records},solutions=sols,tools=tools,engine=base.ENGINE,letters=letters,eos=eos,version=importlib.metadata.version('vllm'))
