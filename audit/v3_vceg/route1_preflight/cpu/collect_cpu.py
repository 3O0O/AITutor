"""CPU-only math microdialogues. No access to keys, official pools or future data."""
import sys,time,json,hashlib,re
from pathlib import Path
B=Path(__file__).resolve().parent
sys.path.insert(0,str(B/'lib'))
from tokenizers import Tokenizer
import onnxruntime as ort,numpy as np
def sha(b):return hashlib.sha256(b).hexdigest()
def setup():
 for line in (B/'weights.sha256').read_text().splitlines():
  h,q=line.split()
  with (B/'data'/q).open('rb')as f:assert hashlib.file_digest(f,'sha256').hexdigest()==h
 tok=Tokenizer.from_file(str(B/'data/tokenizer.json'))
 so=ort.SessionOptions();so.intra_op_num_threads=4;so.inter_op_num_threads=1
 so.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
 ses=ort.InferenceSession(str(B/'data/model_q4.onnx'),sess_options=so,providers=['CPUExecutionProvider'])
 assert ses.get_providers()==['CPUExecutionProvider']
 return tok,ses
def context(q):
 return [('system','You are a student practicing math in English.'),('user',q),('assistant','Let me try that.'),('user','What exact value do you get? Give just one number, using a fraction if needed.')]
def solve(ts,rows):
 tok,ses=ts
 text=[''.join('<|im_start|>'+a+'\n'+b+'<|im_end|>\n'for a,b in context(q))+'<|im_start|>assistant\n'for _,q in rows]
 xs=tok.encode_batch(text,add_special_tokens=False)
 n=max(len(t.ids) for t in xs)
 ids=np.array([[151643]*(n-len(x.ids))+x.ids for x in xs],np.int64)
 mask=(ids!=151643).astype(np.int64)
 keys=[s.name for s in ses.get_inputs()[3:]]
 past={s:np.zeros((len(rows),2,0,64),np.float32)for s in keys}
 terms=[[]for x in xs];done=set()
 for j in range(32):
  positions=(mask.cumsum(axis=1)-1).clip(0)[:,-ids.shape[1]:]
  out=ses.run(None,dict(input_ids=ids,attention_mask=mask,position_ids=positions,**past))
  ids=out[0][:,-1,:].argmax(axis=1)[:,None].astype(np.int64)
  mask=np.concatenate([mask,np.ones_like(ids)],axis=1)
  past=dict(zip(keys,out[1:]));del out
  for m,w in enumerate(ids[:,0]):
   if int(w) in [151645,151643]:done.add(m)
   if m not in done:terms[m].append(int(w))
  if len(done)==len(rows):break
 return [dict(id=k,prompt_sha=sha(t.encode()),ids=y,response=tok.decode(y),stopped=i in done)for i,((k,q),t,y)in enumerate(zip(rows,text,terms))]
def main():
 ts=setup()
 target=B/'raw';target.mkdir(exist_ok=True)
 print(ort.__version__,ts[1].get_providers(),np.__version__,flush=True)
 for f in sorted((B/'prompts').glob('*.tsv')):
  xs=[a.split('\t')for a in f.read_text().splitlines()]
  for j in range(0,len(xs),8):
   b=xs[j:j+8];p=target/(f.stem+'_%02d.json'%(j//8))
   if p.exists():
    v=json.loads(p.read_text());assert [z['id']for z in v]==[x[0]for x in b];continue
   t=time.time();r=solve(ts,b)
   with p.open('x')as o:json.dump(r,o)
   print('COMMIT',p.name,len(r),round(time.time()-t,2),sha(p.read_bytes()),flush=True)
if __name__=='__main__':main()

