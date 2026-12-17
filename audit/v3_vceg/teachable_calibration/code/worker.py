"""Fixed classroom inputs are generated before any novel assessment is loaded."""
import os,sys,json,time,random,hashlib,subprocess
from pathlib import Path
from datetime import datetime
T=time.monotonic()
def log(*x):print('CAL',datetime.now().isoformat(timespec='seconds'),round(time.monotonic()-T,1),*x,flush=True)
def dig(x):return hashlib.sha256(x).hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
def seal(f,x):
 with open(f,'x') as s:json.dump(x,s,ensure_ascii=False,separators=(',',':'))
 log('sealed',f,len(x),dig(Path(f).read_bytes()))
def seed(name,k,m,r,tag):return int(dig(f'731718|{name}|{k}|{m}|{r}|{tag}'.encode())[:12],16)%2147483647
def msg(role,content):return dict(role=role,content=content)
def user(x):return msg('user',x)
def assistant(x):return msg('assistant',x)
direct='Solve this math problem on your own. Give a step-by-step solution and end with the numerical answer in \\boxed{}.\n\n'
tail='\nNow work through the original problem yourself, explain the correction, and give your final answer.'
redo='Look back at the original problem and review your earlier reasoning carefully.'+tail
def main(name):
 import torch,vllm,transformers
 from vllm import LLM,SamplingParams
 assert torch.cuda.device_count()==1
 model=read('inputs/models.json')[name]['path']
 data='hard' if name=='H7' else 'easy'
 items=read('inputs/'+data+'.json')
 sp=Path('code/student_prompt.txt').read_text().strip()
 tp=Path('code/student_final_transfer_prompt.txt').read_text().strip()
 assert dig(sp.encode())=='1d1f2d2688fb42b89559667f39a03c9110b043f3cf3f551182b6cb18a1671167'
 assert dig(tp.encode())=='746794a1aaa0dc350c537e56dd966ec6d7dc43739ae1ee7a5bbccfe4708811c9'
 dest='results/'+name+'.'
 log('start',name,os. environ['SLURM_JOB_ID'],torch.cuda.get_device_name(),torch.__version__,vllm.__version__,transformers.__version__,len(items))
 model0=LLM(model=model,dtype='bfloat16',seed=731718,max_model_len=6144,max_num_seqs=192,max_num_batched_tokens=8192,enable_prefix_caching=True,gpu_memory_utilization=.88,disable_log_stats=True,tensor_parallel_size=1,swap_space=1,disable_custom_all_reduce=True,trust_remote_code=False)
 tok=model0.get_tokenizer()
 def ids(ms):return tok.apply_chat_template(ms,tokenize=True,add_generation_prompt=True)
 def text(t):return tok.decode(t,skip_special_tokens=True)
 def gen(xs,ps,n):
  assert len(xs)==len(ps)>0 and max(map(len,ps))+n<=6144
  params=[SamplingParams(temperature=.6,top_p=.95,top_k=20,repetition_penalty=1.05,max_tokens=n,seed=x['seed'],skip_special_tokens=True) for x in xs]
  out=model0.generate([dict(prompt_token_ids=p) for p in ps],params,use_tqdm=False)
  assert len(out)==len(xs)
  for x,p,o in zip(xs,ps,out):
   assert p==list(o.prompt_token_ids)
   y=o.outputs[0];x.update(input_sha=dig(str(p).encode()),n_in=len(p),ids=list(y.token_ids),finish=y.finish_reason)
  log('gen',len(xs),n,sum(len(x['ids']) for x in xs))
 def solve(xs,ms):
  ps=[ids(s) for s in ms];gen(xs,ps,1600)
  cue=tok.encode('\n\nTherefore, the final answer is \\boxed{',add_special_tokens=False)
  assert 0<len(cue)<30
  z=[];pp=[];indexes=[]
  for i,x in enumerate(xs):
   t=x.pop('ids')
   x.update(n=len(t),natural=text(t),natural800=text(t[:800]),token_sha=dig(str(t).encode()))
   if len(t)>736:
    pp.append(ps[i]+t[:736]+cue);z.append(dict(seed=x['seed']));indexes.append(i);x['prefix']=t[:736]
   else:x.update(nclose=len(t),closed=x['natural'])
  if z:
   gen(z,pp,64-len(cue))
   for j,a in zip(indexes,z):
    x=xs[j];t=x.pop('prefix')+cue+a['ids']
    x.update(nclose=len(t),closed=text(t),force_input_sha=a['input_sha'],force_finish=a['finish'])
 base=[(k,m,r)for k in items for m in range(2) for r in range(4)]
 rng=random.Random(9812);rng.shuffle(base)
 cold=[dict(k=k,m=m,r=r,a='C',seed=seed(name,k,m,r,'cold')) for k,m,r in base]
 solve(cold,[[user(direct+items[t['k']]['question'])] for t in cold])
 seal(dest+'cold.json',cold)
 cold0={(x['k'],x['m'],x['r']):x['natural800'] for x in cold}
 def initial(k,m,r):
  z=items[k];q=z['question']
  return [msg('system',sp.format(problem=q)),user(z['teacher']),assistant(cold0[k,m,r] if data=='hard' else z['student'])]
 xs=[dict(k=k,m=m,r=r,a=a) for k,m,r in base for a in ['R','G','W']];rng.shuffle(xs)
 hist=[]
 for x in xs:
  k,m,r,a=[x[j] for j in ['k','m','r','a']]
  arm=redo if a=='R' else items[k]['moves'][a]
  assert arm.endswith(tail)
  hist.append(initial(k,m,r)+[user(arm)])
 for step in [1,2]:
  ys=[dict(seed=seed(name,x['k'],x['m'],x['r'],x['a']+str(step))) for x in xs]
  gen(ys,[ids(z) for z in hist],500)
  for y,z,x in zip(ys,hist,xs):
   t=y.pop('ids');y.update(n=len(t),text=text(t));x['s'+str(step)]=y
   z.append(assistant(y['text']))
   if step==1:z.append(user(items[x['k']]['follow']))
 seal(dest+'class.json',xs)
 # Admission of transfer prompts begins only after the whole classroom has been sealed.
 exam=read('exams/'+data+'.json')
 cl={(x['k'],x['m'],x['r'],x['a']):x for x in read(dest+'class.json')}
 rows=[dict(k=k,m=m,r=r,a=a,seed=seed(name,k,m,r,'pair')) for k,m,r in base for a in ['N0','R','G','W']];rng.shuffle(rows)
 prompts=[]
 for x in rows:
  k,m,r,a=[x[j] for j in ['k','m','r','a']]
  q=exam[k][m]['q']
  if a=='N0':s=[user(direct+q)]
  else:
   s=initial(k,m,r);s[1]=user('(hidden)')
   for step in [1,2]:s.extend([user('(hidden)'),assistant(cl[k,m,r,a]['s'+str(step)]['text'])])
   s.append(user('(hidden)'))
   assert all(q not in z['content'] and (z['role']!='user' or z['content']=='(hidden)') for z in s)
   s.append(user(tp.replace('{transfer_problem}',q)))
  assert s[-1]['content'].count(q)==1
  prompts.append(s)
 solve(rows,prompts)
 seal(dest+'final.json',rows)
 root=Path(os. environ['ROOT'])
 subprocess.run([str(root/'.venv/bin/python'),'-Bu','code/grade.py',name,data],check=True)
 log('complete',name)
if __name__=='__main__':main(sys.argv[1])
