"""W2 discovery infrastructure only. No answer scoring."""
from pull import *
W=ROOT;A=W.parent/'route1_wave1';B=W.parent/'route1_preflight'
sys.path.insert(0,str(B/'experiment'))
from gate import get,store,code,sha,ARMS
from lineage import check_stage,other_hash
from package import FROZEN
from probe import audit_run
T=A/'results/teach'
def reg():
 os.chdir(W)
 assert digest(W/'protocol/amendment.sha256')=='001599b86cc63ff3d6275df19dc446e4ab51233225a3a7f9be992dddf4855399'
 subprocess.run(['shasum','-a','256','-c','protocol/amendment.sha256'],stdout=subprocess.DEVNULL,check=True)
 check_stage(T,'teach',FROZEN)
 assert audit_run(T,'teach')['job']=='116517'
 assert digest(T/'results.sha256')=='86df7a5b5e0d10c804b0e5c2bd4c89489d82017b7fcfa9445f7e73f54343a585'
 assert sorted(k for b in range(8)for k in get(T/'in'/('b%02d'%b)/'source.json'))==get(W/'inventory/roster64.json')
def material(b):
 q=get(T/'in'/b/'source.json');c=T/'outputs'/b
 cold=get(c/'cold.json');rooms=get(c/'room.json')
 z={(m['k'],m['a'],m['t']):[m['x']['text'],m['y']['text']]for m in rooms}
 assert len(z)==len(rooms)==64
 return {k:{'source':u,'prior':cold[k]['text'],'rooms':{a+str(i):z[k,a,i]for a in ARMS for i in range(2)}}for k,u in q.items()}
def build(name,blocks,secs,spent,gate=None):
 reg();assert 0<secs<=1740 and not secs%60 and secs+spent<=2520
 assert (name=='probe'and blocks==['b00']and gate is None and secs==480 and not spent)or(name in ['s1','s2','s3']and gate['passed']and blocks==gate['blocks'][name]and secs==gate['wall_s'][name])
 p=W/'results'/name;p.mkdir()
 for f in ('env.sh','student_prompt.txt','student_final_transfer_prompt.txt','weights.json','gate.py'):
  shutil.copyfile(B/'experiment'/f,p/f)
 worker=(B/'experiment/worker.py').read_text()
 w=worker.replace("cfg['stage']in ['probe','remaining']","cfg['stage']in ['probe','s1','s2','s3']")
 i=w.index(" assert 'confirmation' not in cfg");j=w.index(' engine=student()',i)
 w=w[:i]+" assert 'confirmation' not in cfg and cfg['blocks']=="+repr(blocks)+" and torch.cuda.get_device_properties(0).total_memory>=75*2**30\n"+w[j:]
 assert w.split('def main(')[0]==worker.split('def main(')[0]
 compile(w,'worker.py','exec');(p/'worker.py').write_text(w)
 for b in blocks:
  assert re.fullmatch('b0[0-7]',b)
  dest=p/'in'/b;dest.mkdir(parents=True);q=FROZEN/b/'alpha.json'
  assert digest(q)==get(FROZEN/b/'checkpoint.json')['alpha']
  shutil.copyfile(q,dest/'alpha.json');store(dest/'history.json',material(b))
  if b=='b00':
   for n in ['history.json','alpha.json']:assert digest(dest/n)==digest(A/'results/probe/in/b00'/n)
 store(p/'stage.json',dict(stage=name,blocks=blocks,ceiling_seconds=secs,spent=spent,upstream=other_hash(T),amendment=digest(W/'protocol/amendment.sha256'),probe_data=gate))
 h=(B/'experiment/discovery.sbatch.in').read_text().replace('@LIMIT@','00:%02d:00'%(secs//60)).replace('<=2120','<=2520').replace("if s=='remaining':","if s!='probe':").replace('#SBATCH --job-name=route1-discovery','#SBATCH --job-name=w2-'+name)
 (p/'discovery.sbatch').write_text(h)
 subprocess.run(['bash','-n',str(p/'discovery.sbatch')],check=True)
 seal(p)
 store(p/'RELEASE.json',dict(stage=name,authorized=True,preflight='CLEARED',bundle=digest(p/'stage.sha256'),prior_gpu_seconds=spent,teach_sealed=True,probe_passed=bool(gate)))
 return p
def seal(p):
 (p/'stage.sha256').write_text(''.join(digest(f)+'  '+str(f.relative_to(p))+'\n'for f in sorted(p.rglob('*'))if f.is_file()))
def pack(p):
 a=W/'custody'/(p.name+'.tar')
 with tarfile.open(a,'x',format=tarfile.USTAR_FORMAT)as z:z.add(p,arcname=p.name)
 return a
def send(p,script):
 a=pack(p);n=p.name
 assert len(read('squeue -u <CLUSTER_USER> -h -p gpu -o "%i"').splitlines())<3
 cmd=f'set -eu;umask 077;cd {SERVER};test ! -e {n};tar -xf -;cd {n};sha256sum --quiet -c stage.sha256; test $(squeue -u <CLUSTER_USER> -h -p gpu|wc -l) -lt 3;sbatch --parsable --partition=gpu --qos=gpu_queue --gres=gpu:1 --no-requeue '+script
 with a.open('rb')as src:j=subprocess.check_output(SSH+[cmd],stdin=src).decode().strip().split(';')[0]
 assert j.isdecimal()
 with (W/'logs'/(n+'.job')).open('x')as f:print(j,file=f)
 print(n,j,digest(p/'stage.sha256'),flush=True)
if __name__=='__main__'and sys.argv[1:]==['probe']:
 p=build('probe',['b00'],480,0)
 read('umask 077;mkdir '+SERVER)
 send(p,'discovery.sbatch')
