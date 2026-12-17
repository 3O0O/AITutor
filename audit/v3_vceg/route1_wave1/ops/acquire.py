"""CLUSTER host, public mirror only. Journal never records signed redirects."""
import sys,hashlib,json,time,os,subprocess,shutil,concurrent.futures as cf,threading,re
from pathlib import Path
BASE=Path(__file__).resolve().parent
os.umask(0o077)
def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def digest(f,a):
 h=hashlib.sha256();g=hashlib.sha1(b'blob '+str(a['size']).encode()+b'\0')
 with f.open('rb')as s:
  for b in iter(lambda:s.read(8388608),b''):
   h.update(b)
   if not a.get('lfs'):g.update(b)
 m=h.hexdigest()
 ok=(m==a['lfs']['sha256'])if a.get('lfs')else(g.hexdigest()==a['blobId'])
 return m,ok and f.stat().st_size==a['size']
def fetch(job):
 d,fc,a=job;name=a['rfilename']
 assert re.fullmatch('[A-Za-z0-9_.-]+',name)
 f=fc/name;part=fc/(name+'.part')
 s=time.monotonic()
 if f.exists():
  m,ok=digest(f,a);assert ok
  return [name,m,a['size']]
 for i in range(5):
  if shutil.disk_usage(BASE).free<80*2**30:raise RuntimeError('space stop')
  if not part.exists() or part.stat().st_size!=a['size']:
   ver=d['revision']if i==0 else 'main'
   cmd=['curl','-q','-fsSL','--proto','=https','-C','-','--connect-timeout','20','--max-time','1100','--speed-time','45','--speed-limit','2000','--output',str(part),'-w','%{http_code}','https://huggingface.co/'+d['model']+'/resolve/'+ver+'/'+name]
   r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
   log('transfer',d['model'],name,i,'http',r.stdout.decode()[:3],'rc',r.returncode,'bytes',part.stat().st_size if part.exists()else 0,'elapsed',round(time.monotonic()-s,1))
  if part.exists() and part.stat().st_size>=a['size']:
   m,ok=digest(part,a)
   if ok:
    os.link(part,f);part.unlink()
    log('VERIFIED',name,m)
    return [name,m,a['size']]
   log('HASH-REJECT',name,part.stat().st_size)
   part.rename(fc/(name+'.rejected-'+str(time.time_ns())))
  time.sleep(3+i)
 log('INCOMPLETE',name)
 return None
def tasks(model):
 d=json.loads((BASE/(model+'.json')).read_text())
 folder=BASE/d['model'].split('/')[-1];folder.mkdir(exist_ok=True)
 jobs=[(d,folder,f)for f in d['files']if f['rfilename'] not in ('.gitattributes','README.md','LICENSE','consolidated.safetensors','params.json','tekken.json','SYSTEM_PROMPT.txt','configuration.json')]
 log('start',model,sum(a['size']for d,x,a in jobs))
 return jobs
def each(model):
 jobs=tasks(model)
 with cf.ThreadPoolExecutor(4 if model=='prm'else 5) as pool:
  rows=list(pool.map(fetch,sorted(jobs,key=lambda z:-z[2]['size'])))
 if all(rows):
  idx=json.loads((jobs[0][1]/'model.safetensors.index.json').read_text())
  assert set(idx['weight_map'].values())=={a for a,m,q in rows if a.endswith('.safetensors')}
  f=BASE/(model+'.verified.json')
  if not f.exists():
   with f.open('x')as o:json.dump(rows,o,indent=1)
  log('MODEL_COMPLETE',model)
if __name__=='__main__':
 assert shutil.disk_usage(BASE).free>90*2**30
 with cf.ThreadPoolExecutor(2) as a:list(a.map(each,sys.argv[1:]or ['prm','mistral']))
