"""Public-only generation. Scoring lives in a separate CPU interpreter."""
from common import *
import sys,subprocess,time
BLOCKED=('oracle','observability','prepare','natural','admission','metrics','scorer','analyze','review')
def firewall(event,args):
    if event=='import' and args[0].split('.')[0] in BLOCKED:raise PermissionError('evaluation code')
    if event!='open' or not isinstance(args[0],(str,bytes)):return
    p=Path(os.path.realpath(os.fsdecode(args[0])))
    if (p.parent==HERE and (p.stem in BLOCKED or p.stem.startswith('test_')) or
        any(t in str(p) for t in ('/sealed/','/inputs/','/outputs/','/stage0/','/wave18-','/summary/admission.',
             '/summary/design.','/summary/preflight.','/summary/splits.','/data/MathTutorBench','/data/EduardoRL','/data/LongTutor'))):
        raise PermissionError('non-public input')
if __name__=='__main__':sys.addaudithook(firewall)

import controller as ctl,extract,interface as it,forecast
from engine import Engine,canary

def generate(engine,tag,b,field,items,prompts,grammar=None,active=None):
    if active is None:active=[True]*len(items)
    if not any(active):return [None]*len(items)
    assert len(active)==len(items)==len(b['ix'])<=16
    # Vacancies keep the slot map, take no model decision and terminate at EOS.
    payload=[prompts(i) if live else chat('','') for i,live in enumerate(active)]
    schemas=[grammar(i) if live else [['A']] for i,live in enumerate(active)] if grammar else None
    out=engine.gen(tag,payload,b[field],layout['caps'][field],grammar=schemas,active=None if all(active) else active)
    return [r if active[i] else None for i,r in enumerate(out)]

def checkpoint(name,rows,stage):
    save(name,rows)
    save('raw/last_checkpoint.json',dict(stage=stage,file=name,sha256=digest(rows),calls=len(ledger),timestamp=time.time_ns()))

def evidence(q,name,prefixes):
    free=name in ('interface','grounded')
    result=[]
    for b in layout[name]:
        ps=[prefixes[i] for i in b['ix']]
        tag=name+'.extract'
        gen=generate(q,tag,b,'free' if free else 'extract',ps,lambda i:extract.prompt(ps[i],free),
               None if free else lambda i:extract.schema(ps[i]))
        for p,r in zip(ps,gen):
            observed=extract.observe(p,r,free)
            s=observed['state']
            row=dict(input=digest(p),generation=r,obs=observed,retrieval=extract.retrieve(s) if s else {})
            if free:
                lock=it.freeze(p,observed)
                row.update(plan=lock['plan'],lock=lock)
            else:
                for arm in (['L0'] if name=='dev' else ['L0','D0']):
                    row[arm]=dict(plan=ctl.decide(p,s,arm))
            result.append(row)
        checkpoint('raw/'+name+'_observations.json',result,tag)
    return result

def synthetic(q,name):
    ps=read('public/'+name+'.json')
    cases=evidence(q,name,ps)
    arms=['L0'] if name=='dev' else ARMS
    if name=='main':
        for b in layout[name]:
            ix=b['ix'];block=[ps[j] for j in ix]
            notes=generate(q,'main.Raw-Q.reason',b,'reason',block,lambda i:ctl.raw_prompt(block[i]))
            actions=generate(q,'main.Raw-Q.plan',b,'plan',block,lambda i:ctl.raw_decision(block[i],notes[i]['text']),
                            lambda i:ctl.plan_schema(block[i]))
            for j,n,a in zip(ix,notes,actions):
                cases[j]['Raw-Q']=dict(notes=n,decision=a,plan=ctl.parse_plan(a['text']) if n['complete'] and a['complete'] else None)
            checkpoint('raw/main_plans.json',cases,'raw decisions')
    def lock():return [{a:r[a]['plan'] for a in arms} for r in cases]
    stamp=dict(calls=len(ledger),plan_sha256=digest(lock()),observations=digest([r['obs'] for r in cases]))
    checkpoint('raw/'+name+'_seal.json',stamp,'pre-draft')
    for slot,b in enumerate(layout[name]):
        ix=b['ix'];block=[ps[j] for j in ix]
        draft=generate(q,name+'.draft',b,'draft',block,lambda i:ctl.draft_prompt(block[i]))
        for j,r in zip(ix,draft):cases[j]['draft']=r
        for a in arms[slot%len(arms):]+arms[:slot%len(arms)]:
            plans=[cases[j][a]['plan'] for j in ix]
            active=[ctl.formal(plan) and r['complete'] and bool(r['text'].strip()) for plan,r in zip(plans,draft)]
            def draw(mask,retry):
                return generate(q,name+'.'+a+('.retry' if retry else '.render'),b,'render',block,
                    lambda i:ctl.render_prompt(block[i],plans[i],draft[i]['text'],retry),
                    lambda i:ctl.render_schema(block[i],plans[i]),mask)
            first=draw(active,False)
            bad=[bool(r and (not r['complete'] or r['text']!=ctl.ideal(plans[i]))) for i,r in enumerate(first)]
            # Admission is strictly single draw, no retries.
            again=draw(bad,True) if name=='main' else [None]*len(ix)
            for j,r,t in zip(ix,first,again):
                selected=t or r
                cases[j][a].update(first=r,retry=t,reply=selected['text'] if selected and selected['complete'] else '')
        checkpoint('raw/'+name+'.json',cases,name+'.delivery')
    assert stamp['plan_sha256']==digest(lock()) and stamp['observations']==digest([r['obs'] for r in cases])

def natural(q,tr):
    pairs=read('public/interface.json')
    rows=evidence(q,'interface',pairs)
    locks=[r['lock'] for r in rows]
    save('raw/interface_seal.json',dict(calls=len(ledger),sha256=digest(locks)))
    out=[]
    for b in layout['interface']:
        ix=b['ix'];ps=[pairs[j] for j in ix];ls=[locks[j] for j in ix]
        def teach(tag,violations=None):
            mask=[v!='A' for v in violations] if violations else None
            raw=generate(tr,'interface.'+tag,b,'tutor',ps,
                    lambda i:it.tutor(ps[i],None if tag=='draft' else ls[i],violations[i] if violations else None),
                    active=mask)
            return [it.visible(p,g) if g else None for p,g in zip(ps,raw)]
        def audit(tag,items):
            out=generate(q,'interface.'+tag,b,'audit',ps,lambda i:it.audit(ps[i],ls[i],items[i]['text']),
                         lambda i:[list('ABCDEF')],[bool(r) for r in items])
            return [it.verdict(r,g) if g else None for r,g in zip(items,out)]
        draft=teach('draft');direct=teach('direct')
        checkpoint('raw/interface_block.json',dict(ix=ix,draft=draft,direct=direct),'interface drafts')
        codes=audit('audit',draft)
        retry=teach('retry',codes)
        again=audit('reaudit',retry)
        for i,j in enumerate(ix):
            out.append(it.result(ls[i],draft[i],direct[i],codes[i],retry[i],again[i],rows[j]['obs']['issue']))
        checkpoint('raw/interface.json',out,'interface paired')
    assert len(out)==64 and digest(locks)==read('raw/interface_seal.json')['sha256']

def admission_bit():
    env=dict(os. environ,CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1')
    result=subprocess.run([sys.executable,'-B',str(HERE/'admission.py')],capture_output=True,env=env,check=True,timeout=20)
    if result.stdout not in (b'0',b'1'):raise RuntimeError('ambiguous gate')
    return result.stdout==b'1'

def execute():
    global layout,ledger
    assert __debug__ and os. environ['HF_HUB_OFFLINE']=='1'
    assert not set(sys.modules)&set(BLOCKED)
    forecast.phase('load')
    layout=read('public/layout.json')
    ledger=[]
    import torch
    torch.manual_seed(42)
    q=Engine(Q,ledger);tr=Engine(TR,ledger)
    save('summary/canary.json',{key:canary(e,layout['worst'][e.name]) for key,e in [('Q',q),('TR',tr)]})
    forecast.phase('admission')
    synthetic(q,'dev')
    grounded=evidence(q,'grounded',read('public/grounded.json'))
    checkpoint('raw/grounded.json',grounded,'admission ready')
    ok=admission_bit()
    save('raw/gate.json',dict(passed=ok,calls=len(ledger)))
    if ok:
        forecast.phase('mechanism')
        synthetic(q,'main')
        forecast.phase('interface')
        natural(q,tr)
    forecast.phase('release')
    outcome='complete' if ok else 'rejected'
    save('summary/worker.json',dict(status=outcome,job=os. environ['SLURM_JOB_ID'],calls=len(ledger),
         ledger_sha256=digest(ledger),search=False,paid_calls=0,decisions=1080 if ok else 0,pairs=64 if ok else 0))
    forecast.finish(outcome)
if __name__=='__main__':execute()

