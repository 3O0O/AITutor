from submit import *
import inspect
os.chdir(W)
for f in ['logs/reg.sha256','protocol/conditional.sha256','protocol/PREREG.sha256','protocol/blind.sha256','protocol/a1result.sha256','protocol/bq.sha256']:lock(f)
budget=1260
for j in jobs:
 d=(W/'raw'/j);id=(W/'logs'/(j+'.job')).read_text().strip()
 rs={v[0]:v[1:]for v in (line.split('|')for line in (d/'accounting.psv').read_text().splitlines())}
 assert 'gres/gpu=1'in rs[id][3].split(',') and id+'.batch'in rs
 if j=='bq':assert rs[id][0]=='TIMEOUT' and not(d/'results.sha256').exists()
 else:assert rs[id][:2]==rs[id+'.batch'][:2]==['COMPLETED','0:0']and(d/'results.sha256').exists()
 if j.startswith('b'):budget-=int(rs[id][2])
assert budget>=330
wall=min(480,(budget-5)//60*60)
assert wall>=300
print('time remaining including overrun margin',budget,'registered wall',wall,flush=True)
name='bqr'
d=W/'raw'/name
assert not d.exists()
d.mkdir()
for s in (W/'raw/bq/stage.sha256').read_text().splitlines():
 h,fn=s.split('  ',1)
 orig=W/'raw/bq'/fn
 assert digest(orig)==h
 if fn!='stage.json':shutil.copyfile(orig,d/fn)
assert wall==360 and budget==377
z=d/'job.sh'
v=z.read_text().replace('"$ROOT/.venv-vllm/bin/python"','/usr/bin/timeout -k 1s 356s "$ROOT/.venv-vllm/bin/python"')
assert '356s 'in v
z.write_text(v)
subprocess.run(['bash','-n',str(z)],check=True)
p=d/'structured.py'
v=p.read_text().replace('max_num_seqs=24)','max_num_seqs=32,gpu_memory_utilization=0.946,enable_prefix_caching=True)')
u=v[v.index('  ds=generate'):v.index('  runs[arm]')]
m=u.replace('ds=generate(ps,prm,192)','ds=generate([ps[i]for i in group],prm,192)').replace('zip(chats,ps,ds,records)','zip([chats[i]for i in group],[ps[i]for i in group],ds,[records[i]for i in group])').replace('zip(ys,records)','zip(ys,[records[i]for i in group])')
v=v.replace(u,"  order=sorted(range(len(records)),key=lambda i:(items[i]['problem'],i))\n  for start in range(0,len(order),48):\n   group=order[start:start+48]\n   print('BLOCK',arm,start,time.time(),flush=True)\n"+''.join(' '+s for s in m.splitlines(keepends=True)))
assert 'group' in v and 'prefix_caching=True' in v
compile(v,str(p),'exec')
p.write_text(v)
cfg=json.loads((W/'raw/bq/stage.json').read_bytes());cfg.update(stage=name,wall_s=wall)
(d/'stage.json').write_text(json.dumps(cfg,sort_keys=True))
(d/'stage.sha256').write_text(''.join(digest(p)+'  '+p.name+'\n' for p in sorted(d.iterdir())))
a=W/'custody'/(name+'.tar')
with tarfile.open(a,'x',format=tarfile.USTAR_FORMAT)as arch:arch.add(d,arcname=name)
(W/'protocol'/(name+'.sha256')).write_text(''.join(digest(p)+'  '+str(p.relative_to(W))+'\n' for p in (a,d/'stage.sha256',W/'ops/recover.py',W/'ops/pull.py',W/'protocol/conditional.sha256')))
cmd=f'set -eu;umask 077;cd {SERVER};test ! -e {name};tar -xf -;cd {name};sha256sum --quiet -c stage.sha256;test $(squeue -u <CLUSTER_USER> -h|wc -l) -lt 3;sbatch --parsable -N1 -n1 -c6 -p gpu --qos=gpu_queue --gres=gpu:1 --mem=120000M --no-requeue --export=NONE --time=00:{wall//60:02}:00 -o gate-%j.out -e gate-%j.err -J w3-{name} job.sh'
with a.open('rb')as src:j=subprocess.check_output(SSH+[cmd],stdin=src).decode().strip().split(';')[0]
assert j.isdecimal()
with (W/'logs'/(name+'.job')).open('x')as f:print(j,file=f)
print(name,j,digest(d/'stage.sha256'))
