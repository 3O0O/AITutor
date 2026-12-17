"""Fixed-prefix intervention. Load examination data only after all teaching is finished."""
import os,sys,json,hashlib,time,random,math,datetime
from pathlib import Path
root=Path(os. environ['ROOT'])
start=time.monotonic()
def log(*x):print('EVENT',datetime.datetime.now().isoformat(timespec='seconds'),round(time.monotonic()-start,1),*x,flush=True)
def read(f):return json.loads(Path(f).read_bytes())
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def write(f,x):
 f=Path('follow')/f
 assert not f.exists()
 tmp=f.with_suffix('.part'+os. environ['SLURM_JOB_ID'])
 with tmp.open('x') as b:
  json.dump(x,b,ensure_ascii=False,separators=(',',':'));b.flush();os.fsync(b.fileno())
 os.rename(tmp,f)
def launch():
 log('initializing')
 cases=read('sealed/cases.json')
 assert len(cases)==len({q['idx'] for q in cases})>=60
 allowed={p:set(read(root/'option1-runs/disentangle_live/summary/sources.json')[key]) for p,key in [('115316','prior_indices'),('115424','check_indices'),('115721','indices')]}
 assert all(q['idx'] in allowed[q['panel']] for q in cases)
 assert len(set.union(*allowed.values()))==336
 import torch,transformers,vllm
 from vllm import LLM,SamplingParams
 assert torch.cuda.device_count()==1
 log(torch.cuda.get_device_name(),round(torch.cuda.get_device_properties(0).total_memory/2**30,1),vllm.__version__)
 model=root/'models/Qwen2.5-7B-Instruct'
 llm=LLM(model=str(model),tokenizer=str(model),dtype='bfloat16',seed=621041,max_model_len=8192,max_num_seqs=128,max_num_batched_tokens=8192,enable_prefix_caching=True,gpu_memory_utilization=.88,disable_log_stats=True,tensor_parallel_size=1,swap_space=1,disable_custom_all_reduce=True,trust_remote_code=False)
 tok=llm.get_tokenizer()
 directory=root/'data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc/eduardo/configs/prompts'
 sp=(directory/'student_prompt.txt').read_text().strip()
 def gen(inputs,limit):
  params=[SamplingParams(temperature=.6,top_p=.95,top_k=20,repetition_penalty=1.05,max_tokens=limit,seed=q['seed'],skip_special_tokens=True) for q in inputs]
  seq=[tok.apply_chat_template(x['messages'],tokenize=True,add_generation_prompt=True) for x in inputs]
  assert max(map(len,seq))+limit<=8192
  pred=llm.generate([dict(prompt_token_ids=x) for x in seq],params,use_tqdm=False)
  assert len(pred)==len(inputs)
  rows=[]
  for q,p,z in zip(inputs,pred,seq):
   y=p.outputs[0];ids=list(y.token_ids)
   assert tuple(p.prompt_token_ids)==tuple(z) and len(ids)<=limit
   r={k:v for k,v in q.items() if k!='messages'}
   r.update(input_n=len(z),input_sha=digest(str(z)),length=len(ids),finish=y.finish_reason,text=y.text)
   if limit==1600:
    r['text800']=tok.decode(ids[:800],skip_special_tokens=True) if len(ids)>800 else y.text
    r['tokens_sha']=digest(str(ids))
   rows.append(r)
  log('generation complete',len(rows),sum(r['length'] for r in rows),'tokens',limit)
  return rows
 def render(q,arm):
  sysmsg=dict(role='system',content=sp.format(problem=q['problem']))
  return [sysmsg]+[dict(role='assistant' if t['role']=='student' else 'user',content=t['content']) for t in q['turns']]+[dict(role='user',content=q['arms'][arm])]
 # No variant, answers or grade in student generation
 req=[dict(id=q['id'],arm=a,messages=render(q,a),seed=q['seeds'][a]) for q in cases for a in q['order']]
 turn_file=Path('results/students.json')
 assert turn_file.exists();student=read(turn_file)
 stu={(v['id'],v['arm']):v for v in student}
 assert len(stu)==len(req) and all(stu[r['id'],r['arm']]['seed']==r['seed'] for r in req)
 log('all students frozen',sha(turn_file))
 # Only examination after this point. No tutor model here. Use only three stored public panels.
 exam={}
 for p,name in [('115316','live_fast_eduardo'),('115424','check_live_eduardo'),('115721','disentangle_live')]:
  e=read(root/'option1-runs'/name/'sealed/exam.json')
  assert set(map(int,e))==allowed[p]
  for q in cases:
   if p==q['panel']:exam[q['id']]=e[str(q['idx'])]['transfer_problem']
 tp=(directory/'student_final_transfer_prompt.txt').read_text().strip()
 def masked(q,a):
  var=exam[q['id']]
  history=render(q,a)
  history.append(dict(role='assistant',content=stu[q['id'],a]['text']))
  history.append(dict(role='user',content='(hidden)'))
  for m in history:
   if m['role']=='user':m['content']='(hidden)'
   assert var not in m['content']
  assert all(m['content']=='(hidden)' for m in history if m['role']=='user')
  history.append(dict(role='user',content=tp.replace('{transfer_problem}',var)))
  assert history[-1]['content'].count(var)==1
  return history
 prompts={(q['id'],a):masked(q,a) for q in cases for a in q['order']}
 # Addendum: assessment-only branches, never generate a tutor or a new teaching response.
 meta=read('results/done.json')
 assert meta['sha']==sha('sealed/cases.json') and meta['student_prompt']==digest(sp) and meta['transfer_prompt']==digest(tp)
 def ids(ms):return tok.apply_chat_template(ms,tokenize=True,add_generation_prompt=True)
 def enc(s):return tok.encode(s,add_special_tokens=False)
 def dec(t):return tok.decode(t,skip_special_tokens=True)
 nud=enc('\n\nTherefore, the final answer is \\boxed{')
 assert 1<len(nud)<32
 forced=[];pending=[];params=[];pp=[]
 for d in range(4):
  old=read('results/final%d.json'%d)
  assert len(old)==372
  for v in old:
   k=v['id'];a=v['arm'];ms=prompts[k,a];tokens=ids(ms)
   assert digest(str(tokens))==v['input_sha'] and v['text'].startswith(v['text800'])
   z=dict(id=k,arm=a,draw=d,seed=v['seed'],intervene=v['length']>736,base_length=v['length'],base_input=v['input_sha'])
   forced.append(z)
   if not z['intervene']:
    z.update(text=v['text800'],length=v['length']);continue
   # Never take text from beyond the 800-token ceiling.
   t=enc(v['text800']);pre=t[:736];p=dec(pre)
   if not v['text800'].startswith(p):
    while pre and not v['text800'].startswith(dec(pre)):pre.pop()
    p=dec(pre)
   assert len(pre)>600 and v['text800'].startswith(p)
   z.update(prefix=p,pre=len(pre),retok=len(t),injected=len(nud))
   pp.append(dict(prompt_token_ids=tokens+pre+nud))
   params.append(SamplingParams(temperature=.6,top_p=.95,top_k=20,repetition_penalty=1.05,max_tokens=64-len(nud),seed=v['seed'],skip_special_tokens=True))
   pending.append((z,pre))
 log('force',len(pending),len(nud))
 outputs=llm.generate(pp,params,use_tqdm=False)
 assert len(outputs)==len(pending)
 for (z,pre),o,q in zip(pending,outputs,pp):
  assert list(o.prompt_token_ids)==q['prompt_token_ids']
  g=o.outputs[0];t=pre+nud+list(g.token_ids)
  assert len(t)<=800
  z.update(text=dec(t),length=len(t),finish=g.finish_reason)
 assert len(forced)==1488
 write('forced.json',forced);log('forced saved')
 for d in range(4):
  rr=[]
  for q in cases:
   k=q['id'];m=prompts[k,'T']
   assert m[-2]['content']==m[-4]['content']=='(hidden)' and m[-3]['content']==stu[k,'T']['text']
   assert m[-5]['content']==q['turns'][-1]['content'] and m[0]['role']=='system'
   for a,mm in [('D',[m[0],m[-1]]),('E',m[:-3]+m[-1:])]:
    assert mm[-1]==m[-1] and mm[0]==m[0]
    rr.append(dict(id=k,arm=a,draw=d,messages=mm,seed=q['exam_seeds'][d]))
  random.Random(7151+d).shuffle(rr)
  write('ablate%d.json'%d,gen(rr,1600));log('ablation saved',d)
 log('complete')
if __name__=='__main__':launch()
