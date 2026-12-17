"""One model per allocation. First solve privately, then separate paired checks,
then a constrained A/B/? field. Labels never enter the worker."""
import hashlib,sys,json,time,importlib.metadata
import base,exact
def prompt(item,sol,tool):
 task=item.get('task','bridge')
 if task=='bridge':
  item=dict(item,task='content')
 messages=base.vote_prompt(item,sol,tool)
 end=messages[1]['content'].rsplit('\nRecheck your earlier work and compare both candidates.',1)[0]
 if task=='bridge':
  end=end.rsplit('\nChoose the candidate giving the correct result for the original problem.',1)[0]
  end+='\nCompare the two tutor replies. First prefer mathematical correctness for the original problem. Reject false claims and approval of errors. When correctness is equal, prefer a reply addressing the earliest unresolved student issue. Do not prefer length or answer-giving by itself.'
 end+='\nCompare A and B carefully. Give one concise mathematical check in a single sentence (at most 45 words), then a new line VOTE: A or VOTE: B. If neither is uniquely preferable use VOTE: ?. The letter refers to the candidate, not the student.'
 messages[1]['content']=end
 assert all(x in end for x in [*item['candidates'],item['student'],item['problem']])
 return messages
def shaids(seq):return hashlib.sha256(json.dumps(list(seq),separators=(',',':')).encode()).hexdigest()
def evaluate(items,task,role,root):
 assert importlib.metadata.version('vllm')=='0.8.5.post1'
 from vllm import SamplingParams
 from vllm import LLM
 base.ENGINE.update(max_model_len=4096,max_num_batched_tokens=4096,max_num_seqs=24)
 eos=base.metadata(root,role)
 gen=base.Generator(root,role,eos);tok=gen.tok
 first={}
 for row in items:first.setdefault(row['problem'],row['id'])
 assert len(first)==(128 if task=='A'else 64)
 sols=gen(list(first.values()),[base.solve_prompt(s)for s in first],1536)
 lookup={s['id']:s for s in sols}
 tools={i:exact.check(s)for i,s in lookup.items()}if role=='qwen' else {}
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
 runs={}
 for arm in base.ARMS[role]:
  chats=[];records=[];ps=[]
  for row in items:
   sid=first[row['problem']]
   so=dict(lookup[sid],id=row['id']);tool=dict(tools[sid],id=row['id'])if arm=='J4'else None
   msg=prompt(row,so,tool)
   a=base.render(tok,role,msg)
   chats.append(msg);ps.append(a)
   records.append(dict(id=row['id'],sid=sid,prompt_sha=shaids(a),n_in=len(a),solve_cap=so['truncated']))
  print('DRAFT',arm,len(ps),max(map(len,ps)),time.time(),flush=True)
  ds=generate(ps,prm,192)
  inputs=[]
  for msg,a,z,r in zip(chats,ps,ds,records):
   assert z.finish_reason in ('length','stop')
   tail=z.text.strip()+'\nVOTE: '
   # Re-encode only the generated text; EOS tokens never go into another chat.
   ids=a+tok.encode(tail,add_special_tokens=False)
   inputs.append(ids)
   r.update(draft=z.text,draft_ids=list(z.token_ids),draft_reason=z.finish_reason,draft_stop=z.stop_reason,draft_cap=z.finish_reason=='length',final_sha=shaids(ids),n_final=len(ids))
  ys=generate(inputs,fin,1)
  for z,r in zip(ys,records):
   assert len(z.token_ids)==1
   out=letters[z.token_ids[0]]
   r.update(letter=out,letter_id=z.token_ids[0],vote='?'if r['solve_cap']else out)
  runs[arm]=records
  print('COMMIT',arm,len(records),time.time(),flush=True)
 return dict(runs=runs,solutions=sols,tools=tools,engine=base.ENGINE,letters=letters,eos=eos,version=importlib.metadata.version('vllm'))
