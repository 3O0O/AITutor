"""Allocated GPU worker. No offline import side effects. No model receives a hidden test answer."""
from gate import *
def precheck(role):
 info=get(ROOT/'weights.json')[role]
 path=Path(info['path'])
 for name,w in info['configs'].items():assert sha((path/name).read_bytes())==w
 for name,meta in info['files'].items():
  f=path/name
  assert f.stat().st_size==meta['bytes']
  with f.open('rb') as stream:
   n=int.from_bytes(stream.read(8),'little')
   assert 0<n<50000000 and sha(stream.read(n))==meta['header_sha256']
 return path
def student():
 from vllm import LLM,SamplingParams
 s=LLM(model=str(precheck('student')),trust_remote_code=False,dtype='bfloat16',max_model_len=6144,gpu_memory_utilization=.88,tensor_parallel_size=1,enable_prefix_caching=True,seed=20261217,max_num_seqs=192,max_num_batched_tokens=8192,disable_custom_all_reduce=True,disable_log_stats=True,enforce_eager=True)
 tok=s.get_tokenizer()
 def gen(ps,keys,cap):
  assert len(ps)==len(keys)>0 and max(map(len,ps))+cap<=6144
  kw=[SamplingParams(seed=k,temperature=.6,top_p=.95,top_k=20,repetition_penalty=1.05,max_tokens=cap)for k in keys]
  rs=s.generate([{'prompt_token_ids':w} for w in ps],kw,use_tqdm=False)
  assert len(rs)==len(ps)
  a=[]
  for p,r,k in zip(ps,rs,keys):
   assert list(r.prompt_token_ids)==p and r.outputs[0].finish_reason in ('stop','length')
   t=r.outputs[0]
   a.append(dict(seed=k,n_in=len(p),input_sha=sha(code(p)),ids=list(t.token_ids),finish=t.finish_reason,cap=cap))
  return a
 def run(messages,seeds,cap,final=False):
  ps=[tok.apply_chat_template(m,tokenize=True,add_generation_prompt=True) for m in messages]
  out=gen(ps,seeds,cap)
  def text(z):return tok.decode(z,skip_special_tokens=True)
  if not final:
   for row in out:row.update(text=text(row['ids']))
   return out
  cue=tok.encode('\n\nTherefore, the final answer is \\boxed{',add_special_tokens=False)
  at=[];requests=[]
  for j,row in enumerate(out):
   ids=row['ids'];row.update(n800=text(ids[:800]),n1600=text(ids))
   plan=close_plan(ids,cue)
   if not plan:row.update(closed=text(ids),closed_n=len(ids))
   else:
    at.append(j);requests.append(ps[j]+plan[0])
  if at:
   forced=gen(requests,[seed(seeds[j],'close')for j in at],64-len(cue))
   for j,follow in zip(at,forced):
    ids=out[j]['ids'][:736]+cue+follow['ids']
    assert len(ids)<=800
    out[j].update(closed=text(ids),closed_n=len(ids),redo=follow)
  return out
 return run
def make_teacher(role):
 import torch
 from transformers import AutoTokenizer,GenerationConfig
 if role=='Eduardo':
  from transformers import Qwen3_5ForConditionalGeneration as Model
  options=dict(dtype=torch.bfloat16)
 else:
  from transformers import AutoModelForCausalLM as Model,AutoConfig
  cfg=AutoConfig.from_pretrained(precheck(role),local_files_only=True)
  assert not cfg.use_sliding_window
  cfg.sliding_window=None
  options=dict(torch_dtype=torch.bfloat16,config=cfg,attn_implementation='sdpa')
 path=precheck(role)
 tok=AutoTokenizer.from_pretrained(path,local_files_only=True,padding_side='left')
 model=Model.from_pretrained(path,local_files_only=True,**options).eval().to('cuda:0')
 assert tok.pad_token_id is not None
 def run(chats,seed0):
  raw=[tok.apply_chat_template(c,tokenize=False,add_generation_prompt=True,enable_thinking=False)for c in chats]
  data=tok(raw,padding=True,add_special_tokens=False,return_tensors='pt',return_token_type_ids=False)
  width=data.input_ids.shape[-1];assert width+256<6144
  torch.manual_seed(seed0)
  with torch.inference_mode():
   settings=GenerationConfig(do_sample=True,temperature=.6,top_p=.95,top_k=20,repetition_penalty=1.05,max_new_tokens=256,pad_token_id=tok.pad_token_id,eos_token_id=model.generation_config.eos_token_id,bos_token_id=model.generation_config.bos_token_id,num_beams=1,num_return_sequences=1)
   out=model.generate(input_ids=data.input_ids.cuda(),attention_mask=data.attention_mask.cuda(),generation_config=settings)
  assert len(out)==len(chats)
  ans=[]
  for i,x in enumerate(out[:,width:].cpu().tolist()):
   while x and x[-1]==tok.pad_token_id:x.pop()
   ans.append(dict(text=tok.decode(x,skip_special_tokens=True),ids=x,batch_seed=seed0,batch_index=i,n_in=int(data.attention_mask[i].sum()),prompt_sha=sha(code(chats[i]))))
  return ans
 return run
def teach(phase,block,engine):
 p=Path('in')/block
 assert {f.name for f in p.iterdir()}=={'source.json','demo.json'}
 q=get(p/'source.json');ks=sorted(q);assert len(ks)==8
 save=Path('outputs')/block
 save.mkdir(exist_ok=True,parents=True)
 def load(tag):return get(save/(tag+'.json'))
 if phase=='cold':data=engine([cold(q[k])for k in ks],[seed(k,'cold')for k in ks],800)
 else:
  c=load('cold')
  if phase in ('A','B'):
   data=engine([teacher(q[k],c[k]['text'])for k in ks],seed(phase,block))
  else:
   assert phase=='room'
   actions={'A':load('A'),'B':load('B')}
   demos=get(p/'demo.json')
   jobs=[(k,a,t)for k in ks for a in ARMS for t in [0,1]]
   random.Random(seed('room-order',block)).shuffle(jobs)
   hist=[]
   for k,a,t in jobs:
    z=CONTROL if a=='R' else demos[k]if a=='C'else actions[a][k]['text']
    hist.append(classroom(q[k],c[k]['text'],z))
   t1=engine(hist,[seed(*job,1)for job in jobs],500)
   for d,e in zip(hist,t1):d.extend([msg('assistant',e['text']),msg('user',FOLLOW)])
   t2=engine(hist,[seed(*job,2)for job in jobs],500)
   assert len(t1)==len(t2)==len(jobs)==64
   store(save/'room.json',[dict(k=k,a=a,t=t,x=x,y=y)for (k,a,t),x,y in zip(jobs,t1,t2)])
   return
 assert len(data)==8
 store(save/(phase+'.json'),dict(zip(ks,data)))
def exam(block,engine):
 p=Path('in')/block
 assert {v.name for v in p.iterdir()}=={'history.json','alpha.json'}
 q=get(p/'history.json');x=get(p/'alpha.json')
 assert len(q)==8 and set(q)==set(x)
 rows=schedule(sorted(q))
 ms=[]
 for k,a,t,j,g,z in rows:
  b=q[k]
  first,last=b['rooms'][a+str(t)] if a!='N0'else ('','')
  ms.append(masked(b['source'],x[k],a,b['prior'],first,last))
 out=engine(ms,[row[-1]for row in rows],1600,True)
 assert len(out)==960
 for u,v in zip(rows,out):v['key']=u
 store(Path('outputs')/(block+'.json'),out)
def main(phase):
 import torch
 cfg=get('stage.json')
 assert torch.cuda.device_count()==1 and 'H100' in torch.cuda.get_device_name(0)
 assert (cfg['stage']=='teach' and phase in ['cold','A','B','room'])or(cfg['stage']in ['probe','remaining'] and phase=='exam')
 assert sorted(t.name for t in Path('in').iterdir())==cfg['blocks']
 assert 'confirmation' not in cfg and all(x=='b%02d'%i for i,x in enumerate(cfg['blocks'],0 if cfg['stage']!='remaining' else 1))
 engine=student() if phase in ['cold','room','exam'] else make_teacher({'A':'TutorRL','B':'Eduardo'}[phase])
 for b in cfg['blocks']:
  start=time.monotonic()
  if phase=='exam':exam(b,engine)
  else:teach(phase,b,engine)
  print('COMMIT',phase,b,round(time.monotonic()-start,3),flush=True)
  if cfg['stage']=='probe':
   stats=get(Path('outputs')/(b+'.json'))
   store('probe_metrics.json',dict(elapsed_block_s=round(time.monotonic()-start,3),peak_mib=math.ceil(torch.cuda.max_memory_reserved()/2**20),n=len(stats),truncated=sum(r['finish']=='length' for r in stats),closed=sum('redo'in r for r in stats),tokens=sum(len(r['ids'])+len(r.get('redo',{}).get('ids',[])) for r in stats),sha256=sha((Path('outputs')/(b+'.json')).read_bytes())))
if __name__=='__main__':
 if not os. environ.get('SLURM_JOB_ID')or os. environ.get('ROUTE1_APPROVED')!='YES':sys.exit('locked')
 main(sys.argv[1])

