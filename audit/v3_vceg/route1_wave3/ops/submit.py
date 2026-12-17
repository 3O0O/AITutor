from pull import *
W=ROOT
jobs={'aprm':('debug',180,['prm']),'aq':('gpu',720,['qwen']),'am':('gpu',420,['mistral']),
 'brm':('debug',240,['prm','native','lrec']),'bll':('debug',240,['llama']),'bq':('gpu',420,['qwen']),'bm':('gpu',300,['mistral'])}
def lock(f):subprocess.run(['shasum','-a','256','-c',str(f)],check=True,stdout=subprocess.DEVNULL)
def submit(name):
 os.chdir(W);lock('logs/reg.sha256');lock('protocol/PREREG.sha256')
 assert name in jobs and not (W/'logs'/(name+'.job')).exists()
 task=name[0].upper();part,seconds,roles=jobs[name]
 assert sum(v[1]for k,v in jobs.items()if k[0]==name[0])<={'A':1440,'B':1260}[task]-60
 if task=='B':
  lock('protocol/blind.sha256');assert json.loads((W/'logs/blind_closed.json').read_bytes())['rows']==384
  lock('protocol/a1result.sha256')
 assert not(part=='debug' and read('squeue -h -u <CLUSTER_USER> -p debug -o "%i"').strip())
 assert len(read('squeue -h -u <CLUSTER_USER> -o "%i"').splitlines())<3
 d=W/'raw'/name;d.mkdir()
 names=['env.sh','job.sh','eval_w3.py','driver.py','reward.py','modelrun.py','models.json']
 if roles[0]in ('qwen','llama','mistral'):names+=['base.py','exact.py','structured.py']
 for k in names:
  shutil.copyfile(W/'src'/k,d/k)
  if k.endswith('.py'):compile((d/k).read_bytes(),k,'exec')
 subprocess.run(['bash','-n',str(d/'job.sh')],check=True)
 shutil.copyfile(W/'inputs'/(task+'.json'),d/'inputs.json')
 cfg=dict(stage=name,task=task,partition=part,roles=roles,input=digest(d/'inputs.json'),wall_s=seconds,reg=digest(W/'protocol/PREREG.sha256'))
 (d/'stage.json').write_text(json.dumps(cfg,sort_keys=True))
 (d/'stage.sha256').write_text(''.join(digest(p)+'  '+p.name+'\n'for p in sorted(d.iterdir())))
 a=W/'custody'/(name+'.tar')
 with tarfile.open(a,'x',format=tarfile.USTAR_FORMAT)as arch:arch.add(d,arcname=name)
 (W/'protocol'/(name+'.sha256')).write_text(''.join(digest(p)+'  '+str(p.relative_to(W))+'\n' for p in (a,d/'stage.sha256',W/'ops/submit.py',W/'ops/pull.py')))
 mem=120000 if roles[0]in ('mistral','qwen')else 72000
 cmd=f'set -eu;umask 077;cd {SERVER};test ! -e {name};tar -xf -;cd {name};sha256sum --quiet -c stage.sha256;test $(squeue -u <CLUSTER_USER> -h|wc -l) -lt 3;sbatch --parsable -N1 -n1 -c6 -p {part} --qos={part}_normal --gres=gpu:1 --mem={mem}M --no-requeue --export=NONE --time=00:{seconds//60:02}:00 -o gate-%j.out -e gate-%j.err -J w3-{name} job.sh'
 with a.open('rb')as src:j=subprocess.check_output(SSH+[cmd],stdin=src).decode().strip().split(';')[0]
 assert j.isdecimal()
 with (W/'logs'/(name+'.job')).open('x')as f:print(j,file=f)
 print(name,j,digest(d/'stage.sha256'))
if __name__=='__main__':
 for arg in sys.argv[1:]:submit(arg)
