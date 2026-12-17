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
 f=Path('results')/f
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
 if not turn_file.exists():
  log('students',len(req))
  student=gen(req,500);write('students.json',student)
 else:student=read(turn_file)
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
 for d in range(4):
  f='final%d.json'%d
  if (Path('results')/f).exists():continue
  rr=[dict(id=q['id'],arm=a,draw=d,messages=prompts[q['id'],a],seed=q['exam_seeds'][d]) for q in cases for a in q['order']]
  random.Random(7151+d).shuffle(rr)
  log('start final draw',d,len(rr))
  write(f,gen(rr,1600))
  log('saved',d)
 write('done.json',dict(n=len(cases),sha=sha('sealed/cases.json'),model=str(model),student_prompt=digest(sp),transfer_prompt=digest(tp),torch=torch.__version__,transformers=transformers.__version__,vllm=vllm.__version__,device=torch.cuda.get_device_name(),elapsed=time.monotonic()-start,job=os. environ['SLURM_JOB_ID']))
 log('complete')
if __name__=='__main__':launch()
