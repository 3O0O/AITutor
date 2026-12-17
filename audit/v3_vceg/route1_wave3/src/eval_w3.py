import time,sys,json,hashlib,os
from pathlib import Path as P
import torch,transformers
import reward as rm
def digest(b):return hashlib.sha256(b).hexdigest()
def prmtext(x,c,i):
 s=x['student'];q=x['problem']
 assert rm.MARK not in s+c+q and '<|im_'not in s+c+q
 if i=='I2':q+='\nStudent: '+s
 content=(s+rm.MARK if i=='I1' else '')+c+rm.MARK
 return '<|im_start|>system\n'+rm.SYSTEM+'<|im_end|>\n<|im_start|>user\n'+q+'<|im_end|>\n<|im_start|>assistant\n'+content+'<|im_end|>'
def rewards(items,task,role,root):
 torch.set_float32_matmul_precision('highest')
 torch.backends.cuda.matmul.allow_tf32=False
 torch.backends.cudnn.allow_tf32=False
 torch.manual_seed(42)
 meta=rm.check_metadata(role,root);rm.check_shards(role,root)
 tok=rm.make_tokenizer(role,root);model=rm.load_model(role,root)
 lim=json.loads((root/'config.json').read_bytes())['max_position_embeddings']
 assert lim>=rm.LIMIT[role]
 old=rm.LIMIT[role]
 if role=='lrec':rm.LIMIT[role]=lim
 methods=['I1','I2','I3'] if role=='prm' else [role]
 cache={};ref={m:[] for m in methods}
 work=[x for x in items if task=='B' or x['task']=='content']
 assert len(work)==(512 if task=='A'else 384)
 with torch.inference_mode():
  for m in methods:
   for x in work:
    if role=='prm':
     seqs=[]
     for c in x['candidates']:
      text=prmtext(x,c,m);ids=tok.encode(text,add_special_tokens=False).ids
      pos=[k for k,t in enumerate(ids)if t==rm.MARK_ID]
      assert len(pos)==(2 if m=='I1'else 1)and ids[-2:]==[rm.MARK_ID,151645]
      assert tok.decode(ids,skip_special_tokens=False)==text
      seqs.append(dict(prompt=text,input_ids=ids,marker_positions=pos,tokens=len(ids)))
     if task=='A' and m=='I1':assert seqs==rm.encode(role,tok,x)
    else:seqs=rm.encode(role,tok,x)
    keys=[]
    for seq in seqs:
     key=digest(seq['prompt'].encode());keys.append(key)
     if key not in cache:
      if seq['tokens']<=lim:rm.score(role,model,seq)
      else:seq['score']=None
      cache[key]=seq
     assert seq['input_ids']==cache[key]['input_ids']
    a,b=[cache[k]['score']for k in keys]
    dec='?' if a is None or b is None or a==b else 'A'if a>b else'B'
    ref[m].append(dict(id=x['id'],keys=keys,vote=dec))
   print('COMMIT',m,len(work),len(cache),time.time(),flush=True)
 return dict(runs=ref,raw=cache,limit=lim,old=old,meta=meta,use_cache=False)
def main():
 role=sys.argv[1];root=P(sys.argv[2]);cfg=json.loads(P('stage.json').read_bytes())
 start=time.time();b=P('inputs.json').read_bytes()
 assert digest(b)==cfg['input'] and cfg['roles'].count(role)==1
 t=cfg['task'];items=json.loads(b);assert len(items)==len(set(x['id']for x in items))==dict(A=1024,B=384)[t]
 gpu=torch.cuda.get_device_properties(0)
 assert torch.cuda.device_count()==1 and 'H100'in gpu.name and (gpu.total_memory>=75*2**30 if cfg['partition']=='gpu'else gpu.total_memory>=36*2**30)
 assert torch.__version__=='2.6.0+cu124' and transformers.__version__=='4.51.3'
 if role in rm.LIMIT:data=rewards(items,t,role,root)
 else:
  from structured import evaluate
  data=evaluate(items,t,role,root)
 data['record']=dict(input=cfg['input'],task=t,role=role,gpu=gpu.name,seconds=time.time()-start,job=os. environ['SLURM_JOB_ID'],torch=torch.__version__,transformers=transformers.__version__)
 with (P('outputs')/(role+'.json')).open('x')as f:json.dump(data,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))
if __name__=='__main__':main()
