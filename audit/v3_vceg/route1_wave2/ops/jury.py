from transfer import *
JOBS={'jrm':(['prm','native','lrec'],480,0),'jmistral':(['mistral'],660,480),'jllama':(['llama'],420,1140)}
def submit(name):
 reg()
 subprocess.run(['shasum','-a','256','-c','protocol/jury.sha256'],stdout=subprocess.DEVNULL,check=True)
 roles,sec,prior=JOBS[name]
 assert prior+sec<=1980
 f=A/'custody/truth_public.json'
 assert digest(f)=='98ab3aac61a732b51f8e45bb20827d217e627b774fac6fb859105c05800bcab0'
 p=W/'results'/name;p.mkdir()
 for k in ['job.sh','driver.py','formal/run.py','llm/run.py','llm/exact.py','rm/run.py','modelrun.py']:
  (p/k).parent.mkdir(parents=True,exist_ok=True)
  shutil.copyfile(W/'judge'/k,p/k)
  if k.endswith('.py'):compile((p/k).read_bytes(),k,'exec')
 shutil.copyfile(B/'experiment/env.sh',p/'env.sh')
 shutil.copyfile(f,p/'inputs.json')
 paths=get(W/'inventory/locations.json')
 store(p/'stage.json',dict(stage=name,models={k:paths[k] for k in roles},prior=prior,wall_s=sec,items_sha256=digest(f)))
 subprocess.run(['bash','-n',str(p/'job.sh')],check=True)
 seal(p)
 send(p,f'-N1 -n1 -c6 --mem=120000M --export=NONE --time=00:{sec//60:02}:00 -o gate-%j.out -e gate-%j.err -J w2-{name} job.sh')
if __name__=='__main__':
 for arg in sys.argv[1:]:submit(arg)
