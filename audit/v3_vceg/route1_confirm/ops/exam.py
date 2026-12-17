"""Stage II. No numeric key access, decisions or summaries here."""
from seal import *
from collections import Counter
def beta_files(dest,confirm=True):
 if confirm:verify()
 root=W.parent/'route1_preflight/frozen/confirmation'
 roster=data(S/'design.json')
 all_uid=set();seen=set()
 for b in allblocks():
  p=root/b;n=p/'beta.json';q=getbeta=n
  assert n.is_file()and not n.is_symlink()and digest(n)==data(p/'checkpoint.json')['beta']
  text=data(n);assert set(text)=={k for k,v in roster.items()if v['shard']==b} and len(text)==8
  assert all(t.strip() for t in text.values())and seen.isdisjoint(text.values())
  seen.update(text.values());all_uid.update(text.keys())
  d=dest/b;d.mkdir(exist_ok=False,parents=True)
  shutil.copyfile(n,d/'beta.json')
 assert len(seen)==len(all_uid)==192
 (dest/'beta.sha256').write_text(''.join(digest(dest/b/'beta.json')+'  '+b+'/beta.json\n' for b in allblocks()))
def authorize():
 verify()
 assert not (W/'inputs/beta').exists()
 beta_files(W/'inputs/beta')
 dump('protocol/release_beta.json',dict(receipt=digest('protocol/predictions.sha256'),manifest=digest('inputs/beta/beta.sha256'),stamp=str(datetime.now().astimezone())))
 print('Released independent beta stimuli only for exam. No labels.',flush=True)
def approval():
 q=data('protocol/release_beta.json');lock('protocol/predictions.sha256')
 assert q['receipt']==digest('protocol/predictions.sha256')and q['manifest']==digest('inputs/beta/beta.sha256')
 assert datetime.fromisoformat(q['stamp'])>datetime.fromisoformat(data('protocol/receipt.json')['stamp'])
 lock('beta.sha256',W/'inputs/beta')
def history(b):
 u=teachdir(b)/'outputs'/b
 cold=data(u/'cold.json');qs=data(S/b/'source.json')
 cells={x['k']+x['a']+str(x['t']):[x['x']['text'],x['y']['text']]for x in data(u/'room.json')}
 return {k:dict(source=qs[k],prior=cold[k]['text'],rooms={a+str(t):cells[k+a+str(t)] for a in 'ABCR' for t in [0,1]})for k in sorted(qs)}
def exam(i):
 approval()
 if i:
  plan=data('logs/exam_probe.json');assert plan['pass'] and 1<=i<=3
  seconds=plan['walls'][i-1]
 else:seconds=480
 p=begin('e'+str(i),blocks[i],seconds,dict(receipt=digest('protocol/predictions.sha256'),release=digest('protocol/release_beta.json')))
 for b in blocks[i]:
  loc=p/'in'/b;loc.mkdir(parents=True)
  shutil.copyfile(W/'inputs/beta'/b/'beta.json',loc/'beta.json')
  gate.store(loc/'history.json',history(b))
  assert sorted(q.name for q in loc.iterdir())==['beta.json','history.json']
 launch(p)
def validate(i):
 approval()
 p,secs=secure('e'+str(i))
 cfg=data(p/'stage.json')
 assert cfg['blocks']==blocks[i]and cfg['receipt']==digest('protocol/predictions.sha256')and cfg['release']==digest('protocol/release_beta.json')
 assert sorted(q.stem for q in (p/'outputs').glob('*.json'))==blocks[i]
 for b in blocks[i]:
  assert digest(p/'in'/b/'beta.json')==digest(W/'inputs/beta'/b/'beta.json')
  assert data(p/'in'/b/'history.json')==history(b)
  q=data(p/'in'/b/'beta.json')
  rows=data(p/'outputs'/(b+'.json'))
  assert len(rows)==960 and [tuple(r['key'])for r in rows]==gate.schedule(sorted(q))
  for r in rows:
   assert r['seed']==r['key'][-1] and r['finish']in ('length','stop') and r['cap']==1600 and len(r['ids'])<=1600
   assert len(r['ids'])+r['n_in']<=6144 and 0<=r['closed_n']<=800
   if len(r['ids'])<=736:assert 'redo' not in r and r['closed']==r['n800']==r['n1600']
   else:assert r['redo']['seed']==gate.seed(r['seed'],'close') and len(r['redo']['ids'])<=r['redo']['cap']
   if len(r['ids'])<=800:assert r['n800']==r['n1600']
 return secs
def probe():
 secs=validate(0)
 m=data('raw/e0/probe_metrics.json')
 assert m['n']==960 and m['sha256']==digest('raw/e0/outputs/b00.json')
 block=m['elapsed_block_s'];fixed=max(0,secs-block)
 budget=10800-reserved()
 # The effective cost per subsequent block is compared with the historical per-block average including loads.
 proj=[math.ceil(max(1636/8,block)*n+fixed)for n in (8,8,7)]
 avail=budget-3*60-60
 walls=[60*min(49,math.floor(avail*cost/sum(proj)/60))for cost in proj]
 plan=dict(spent=reserved(),elapsed=secs,block=block,fixed=fixed,expected=reserved()+sum(proj),projection=proj,available=budget,walls=walls)
 plan['pass']=all(w>cost+30 for w,cost in zip(walls,proj))and sum(walls)+180<budget
 print(plan,flush=True)
 dump('logs/exam_probe.json',plan)
 assert plan['pass']
def tick():
 ids={p.stem:p.read_text().strip()for p in Path('logs').glob('e*.job')}
 r=read('sacct -nP -j'+','.join(ids.values())+' -o JobIDRaw,State,ExitCode,ElapsedRaw,AllocTRES')
 state={l.split('|')[0]:l.split('|')[1] for l in r.splitlines()}
 msg=' '.join(n+'='+state.get(j,'unknown')for n,j in sorted(ids.items()))
 f=Path('logs/phase2.txt')
 if not f.exists() or not f.read_text().splitlines()[-1].endswith(msg):
  with f.open('a')as z:print(datetime.now(),msg,file=z)
  print(datetime.now(),msg,flush=True)
 done=set()
 for n,j in ids.items():
  if any(state.get(k)not in ('COMPLETED','FAILED','TIMEOUT','CANCELLED','NODE_FAIL','OUT_OF_MEMORY')for k in (j,j+'.batch')):continue
  if not (W/'raw'/n/'results.sha256').exists():assert pull(n)==0
  mark=W/'logs'/(n+'.accept')
  if not mark.exists():
   if n=='e0'and not (W/'logs/exam_probe.json').exists():probe()
   else:validate(int(n[1:]))
   dump(mark,dict(job=j,result=digest(W/'raw'/n/'results.sha256'),stamp=str(datetime.now().astimezone())))
  done.add(n)
 if 'e0'in done:
  for k in (1,2,3):
   if 'e'+str(k)not in ids and checkalloc()<3:exam(k)
 return len(done)==4
if __name__=='__main__':
 if sys.argv[1]=='run':
  authorize();exam(0)
 elif sys.argv[1]=='resume':approval()
 else:raise SystemExit('run or resume')
 for _ in range(1300):
  if tick():break
  time.sleep(21)

