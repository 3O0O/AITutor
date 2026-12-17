"""Run via Python -B - on the cluster. Only explicitly named MATH training files."""
import pyarrow.parquet as pq, hashlib,json,re
from pathlib import Path
base=Path('../reason-start-over/data/phase2/source/EleutherAI/hendrycks_math/21a5633873b6a120296cce3e2df9d5550074f4a3')
for t in ['number_theory','counting_and_probability','intermediate_algebra','algebra']:
 f=base/t/'train-00000-of-00001.parquet'
 sig=hashlib.sha256(f.read_bytes()).hexdigest()
 records=[]
 for i,row in enumerate(pq.read_table(f,columns=['problem','level']).to_pylist()):
  p=row['problem']
  if row['level'] in ('Level 4','Level 5') and len(p)<260 and '[asy]' not in p and 'figure' not in p.lower():
   records.append(dict(topic=t,file_sha256=sig,index=i,level=row['level'],q=p))
 records.sort(key=lambda x:hashlib.sha256(('calibrate-13'+x['q']).encode()).hexdigest())
 for r in records[:34]:print(json.dumps(r))
