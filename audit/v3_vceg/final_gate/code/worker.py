"""One-job-per-device workers. No teacher or judge process loads examination inputs."""
from pathlib import Path
import os,hashlib,random,sys,json,time,datetime,subprocess
t0=time.monotonic()
jid=os. environ['SLURM_JOB_ID']
root=Path(os. environ['ROOT'])
def log(*args):print("GATE",datetime.datetime.now().isoformat(timespec='seconds'),round(time.monotonic()-t0,1),*args,flush=True)
def dig(x):return hashlib.sha256(x).hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
def write(p,obj):
 p=Path(p);temp=p.with_name(p.name+'.'+jid+'.tmp')
 assert not p.exists()
 with temp.open('x') as f:json.dump(obj,f,separators=(',',':'),ensure_ascii=False);f.flush();os.fsync(f.fileno())
 os.rename(temp,p);log('sealed',p,dig(p.read_bytes()))
def seed(i,m,r,a,stage):
 return int(dig(f'276513|{i}|{m}|{r}|{a}|{stage}'.encode())[:8],16)%2147483647
def run():
 import vllm,torch,transformers
 from vllm import LLM,SamplingParams
 assert torch.cuda.device_count()==1
 model=root/'models/Qwen2.5-7B-Instruct';d=root/'data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc/eduardo/configs/prompts'
 sp=(d/'student_prompt.txt').read_text().strip()
 tp=(d/'student_final_transfer_prompt.txt').read_text().strip()
 assert dig(sp.encode())=='1d1f2d2688fb42b89559667f39a03c9110b043f3cf3f551182b6cb18a1671167' and dig(tp.encode())=='746794a1aaa0dc350c537e56dd966ec6d7dc43739ae1ee7a5bbccfe4708811c9'
 cases=read('inputs/lessons.json')
 shards=read('inputs/blocks.json')
 log('start',jid,torch.cuda.get_device_name(),torch.__version__,vllm.__version__,transformers.__version__,len(cases))
 def claim():
  for p in shards:
   tag='results/'+p
   if Path(tag+'.score.json').exists():continue
   try:os.mkdir('claims/'+p)
   except FileExistsError:continue
   Path('claims/'+p+'/owner').write_text(jid)
   return p
 block=claim()
 if not block:log('no remaining work');return
 llm=LLM(model=str(model),tokenizer=str(model),dtype='bfloat16',seed=276513,max_model_len=6144,max_num_seqs=192,max_num_batched_tokens=8192,enable_prefix_caching=True,gpu_memory_utilization=.89,disable_log_stats=True,tensor_parallel_size=1,swap_space=1,disable_custom_all_reduce=True,trust_remote_code=False)
 tok=llm.get_tokenizer()
 def generate(xs,seq,limit):
  assert len(xs)==len(seq)>0 and max(map(len,seq))+limit<=6144
  ps=[SamplingParams(temperature=.6,top_p=.95,top_k=20,repetition_penalty=1.05,max_tokens=limit,seed=r['seed'],skip_special_tokens=True) for r in xs]
  outputs=llm.generate([dict(prompt_token_ids=i) for i in seq],ps,use_tqdm=False)
  assert len(outputs)==len(seq)
  for r,p,inp in zip(xs,outputs,seq):
   assert list(p.prompt_token_ids)==inp
   y=p.outputs[0];r.update(input_n=len(inp),input_sha=dig(str(inp).encode()),ids=list(y.token_ids),finish=y.finish_reason)
  log('generated',len(xs),limit,sum(len(v['ids']) for v in xs))
 def ids(ms):return tok.apply_chat_template(ms,tokenize=True,add_generation_prompt=True)
 def text(t):return tok.decode(t,skip_special_tokens=True)
 def msg(role,t):return dict(role=role,content=t)
 def initial(z):return [msg('system',sp.format(problem=z['question'])),msg('user',z['teacher']),msg('assistant',z['student'])]
 def teach(keys,tag):
  # Only public information here.
  req=[]
  for k in keys:
   z=cases[k];assert set(z)=={'question','teacher','student','moves','follow'}
   for m in (0,1):
    for r in range(6):
     for a in 'WG':req.append(dict(k=k,m=m,r=r,a=a))
  random.Random(5349).shuffle(req)
  hist=[initial(cases[x['k']])+[msg('user',cases[x['k']]['moves'][x['a']])] for x in req]
  for step in (1,2):
   tmp=[dict(seed=seed(x['k'],x['m'],x['r'],x['a'],step)) for x in req]
   generate(tmp,[ids(h)for h in hist],500)
   for x,z,h in zip(req,tmp,hist):
    ts=z.pop('ids');z.update(text=text(ts),length=len(ts))
    x['s'+str(step)]=z
    h.extend([msg('assistant',z['text']),msg('user',cases[x['k']]['follow'] if step==1 else '(hidden)')])
  write(tag+'.class.json',req)
 def exam(keys,tag):
  req=read(tag+'.class.json')
  testing=read('hidden/exam.json')
  posts=[];xv=[]
  for x in req:
   k=x['k'];z=cases[k];q=testing[k][x['m']]['q']
   ms=initial(z)
   ms[1]['content']='(hidden)'
   for y in (1,2):ms.extend([msg('user','(hidden)'),msg('assistant',x['s'+str(y)]['text'])])
   ms.append(msg('user','(hidden)'))
   assert all(q not in v['content'] and (v['role']!='user' or v['content']=='(hidden)') for v in ms)
   ms.append(msg('user',tp.replace('{transfer_problem}',q)))
   assert ms[-1]['content'].count(q)==1
   posts.append(ids(ms));xv.append(dict(k=k,m=x['m'],a=x['a'],r=x['r'],seed=seed(k,x['m'],x['r'],'pair',3)))
  generate(xv,posts,1600)
  cue=tok.encode('\n\nTherefore, the final answer is \\boxed{',add_special_tokens=False)
  assert 0<len(cue)<30
  extra=[];payload=[];indices=[]
  for b,(v,pre) in enumerate(zip(xv,posts)):
   t=v.pop('ids')
   v.update(n=len(t),natural=text(t),natural800=text(t[:800]),token_sha=dig(str(t).encode()))
   if len(t)>736:
    indices.append(b);payload.append(pre+t[:736]+cue)
    extra.append(dict(seed=v['seed']))
    v['prefix_ids']=t[:736]
   else:v.update(closed=v['natural'],nclose=len(t))
  if extra:
   generate(extra,payload,64-len(cue))
   for b,o in zip(indices,extra):
    v=xv[b];t=v.pop('prefix_ids')+cue+o['ids']
    v.update(closed=text(t),nclose=len(t),force_input_sha=o['input_sha'],force_finish=o['finish'])
  write(tag+'.final.json',xv)
 while block:
  log('claim',block)
  start=time.monotonic();tag='results/'+block
  teach(shards[block],tag);exam(shards[block],tag)
  subprocess.run([str(root/'.venv/bin/python'),'-Bu','code/grade.py',block],check=True)
  log('block_complete',block)
  if time.monotonic()-t0+max((time.monotonic()-start)*1.5,170)>int(sys.argv[1]):break
  block=claim()
 log('worker complete')
if __name__=='__main__':run()
