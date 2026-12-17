"""Single offline inference process. No task generator, evaluator or sealed files."""
import os,sys,time
from common import *
from collections import Counter
from forecast import Progress
import controller as ctl,interface as it

deny=[]
def quarantine(event,args):
    if event!='open' or not isinstance(args[0],(bytes,str)):return
    name=os.path.realpath(os.fsdecode(args[0]))
    if any(x in name for x in ('/sealed/','/stage1_wave1_v2/summary/design','/stage1_wave1_v2/summary/preflight','/stage1_wave1_v2/summary/splits','/stage0/','/outputs/','/data/MathTutorBench/',
        '/data/EduardoRL','/wave18-','/wave1_v2/oracle','/wave1_v2/scorer','/wave1_v2/splits','/wave1_v2/prepare','/wave1_v2/probes')):
        deny.append(digest(name))
        raise PermissionError('protected source')

def schedule(layout,n):
    caps=layout['caps'];blocks=layout['mechanism'];pairs=layout['interface']
    def high(k):return max(b[k] for b in blocks+pairs if k in b)
    pending={'canary':(12,8,max(high(k) for k in ('render','audit','tutor')),16)}
    def add(tag,k,num,width):pending[tag]=(num,caps[k],width,16)
    add('shared.draft','draft',len(blocks),high('draft'))
    count=(n+15)//16
    for x in 'LD':
        for k in ('reason','plan','render'):add(x+'0.'+k,k,len(blocks),high(k))
        for k in ('sim','assess','alt'):add(x+'1.'+k,k,count*(1 if k=='alt' else 3),layout[k])
        add(x+'1.render','render',count,high('render'))
    for tag,k in [('plan','extract'),('direct','tutor'),('draft','tutor'),('audit','audit'),('regen','tutor'),('reaudit','audit')]:
        add('if.'+tag,k,len(pairs),high(k))
    return pending

def charged(prefix):
    return sum(e['seconds'] for e in ledger if e['tag'].startswith(prefix))

def checkpoint(stage,cur,total,files=(),done=()):
    for name,data in files:save(name,data)
    # The stage record binds progress to completed files and the committed operation count.
    save('raw/checkpoint.json',dict(stage=stage,current=cur,calls=len(ledger),ledger_sha=digest(ledger)))
    progress.commit(phase,stage,cur,total,ledger,loaded=len(resident),live_models=resident,done=done)
    print(phase,stage,cur,total,flush=True)

def budget(arm):
    # Use strictly less than 30% of already MEASURED off work, never future cost.
    return .285*(charged(arm[0]+'0.')+charged('shared.'))-charged(arm+'.')

def branch(q,arm,banks,schedule_ids,layout,off,notes):
    cap=layout['caps']
    search={};valid=True
    for ix in chunks(schedule_ids):
        try:
            inputs=[ctl.plan_prompt(banks[i],arm=='L1',notes[i],off[i]['plan']) for i in ix]
            alt=q.gen(arm+'.alt',inputs,layout['alt'],cap['alt'],
                [ctl.slots(banks[i]['history']) for i in ix],budget=budget(arm))
            assert all(z['complete'] for z in alt)
            batch={}
            for i,r in zip(ix,alt):
                p=banks[i]['history']; move=ctl.commit(p,r['text'])
                batch[i]=dict(alt=move,candidates=ctl.options(p,off[i]['plan'],move),simulations=[],grades=[])
            # Same block order, width and ceiling for the two distinct candidates and literal no-help.
            # If equivalent, simulate that question once and reuse the observation.
            for k in (0,1,-1):
                js=[i for i in ix if k!=1 or len(batch[i]['candidates'])==3]
                if not js:continue
                sims=q.gen(arm+'.sim',[ctl.simulate(banks[i]['history'],batch[i]['candidates'][k]) for i in js],
                           layout['sim'],cap['sim'],line=True,budget=budget(arm))
                assess=q.gen(arm+'.assess',[ctl.assess(banks[i]['history'],s['text']) for i,s in zip(js,sims)],
                    layout['assess'],cap['assess'],[[list('ABC')] for i in js],budget=budget(arm))
                for i,s,g in zip(js,sims,assess):
                    if not (g['complete'] and g['text'] in list('ABC') and s['complete'] and s['text'].strip()):
                        valid=False
                    batch[i]['simulations'].append(s)
                    batch[i]['grades'].append(g['text'])
            for i,r in batch.items():
                r['selected']=ctl.choose(r['grades'])
                r['choice']=(off[i]['plan'],r['alt'])[r['selected']]
                assert ctl.suffix(banks[i]['history'],r['choice'])==r['candidates'][r['selected']]
            search.update(batch)
            checkpoint(arm+' search',len(search),len(schedule_ids),[('raw/'+arm+'_branches.json',search)])
        except Budget:
            valid=False
            break
    checkpoint(arm+' closed',len(search),len(schedule_ids),[('raw/'+arm+'_branches.json',search)],
               done=[arm+'.'+tag for tag in ('sim','assess','alt')])
    return search,valid

def mechanism(q,banks,trigger,layout):
    blocks=layout['mechanism'];cap=layout['caps']
    off=('L0','D0'); notes={a:{} for a in off};plans={a:{} for a in ARMS}
    # Counterbalance which arm executes first per matched block.
    for n,b in enumerate(blocks):
        ix=b['ix']
        for a in off[::1 if n%2==0 else -1]:
            records=q.gen(a+'.reason',[ctl.explain(banks[i],a=='L0') for i in ix],b['reason'],cap['reason'])
            notes[a].update({i:r['text'] for i,r in zip(ix,records)})
            prompts=[ctl.plan_prompt(banks[i],a=='L0',notes[a][i]) for i in ix]
            results=q.gen(a+'.plan',prompts,b['plan'],cap['plan'],[ctl.slots(banks[i]['history']) for i in ix])
            for i,r in zip(ix,results):
                assert r['complete']
                plan=ctl.commit(banks[i]['history'],r['text'])
                plans[a][i]=dict(proposal=r['text'],plan=plan,sha256=digest(plan))
        checkpoint('off planning',ix[-1]+1,360,[('raw/off_plans.json',plans),('raw/observations.json',notes)])
    branches={};valid={}
    for a in off:
        arm=a[0]+'1'
        explored,ok=branch(q,arm,banks,trigger,layout,plans[a],notes[a])
        branches[arm]=explored;valid[arm]=ok
        for i,base in plans[a].items():
            choice=explored[i]['choice'] if i in explored else ('' if i in trigger else base['plan'])
            plans[arm][i]=dict(plan=choice,sha256=digest(choice))
    # No draft has been requested. Seal all four arms, including any failed assignments.
    assert all(len(v)==360 for v in plans.values())
    seal=dict(sha256=digest(json.loads(wire(plans))),calls=len(ledger),time_ns=time.time_ns())
    checkpoint('pre-draft seal',1440,1440,[('raw/pre_draft.json',plans),('raw/seal.json',seal)])
    assert digest(read('raw/pre_draft.json'))==seal['sha256']
    drafts={};final={a:{} for a in ARMS}
    def render(a,ix,width,bound=None):
        prompts=[ctl.render_prompt(banks[i],plans[a][i]['plan'],drafts[i]['text'],a[0]=='L') for i in ix]
        schemas=[ctl.reply_slots(banks[i]['history'],plans[a][i]['plan']) for i in ix]
        rs=q.gen(a+'.render',prompts,width,cap['render'],schemas,budget=bound)
        for i,r in zip(ix,rs):
            plan=plans[a][i]['plan']
            assert r['complete'] and r['text'].endswith(' '+ctl.suffix(banks[i]['history'],plan))
            final[a][i]=dict(plan=plan,reply=r['text'],draft_hash=digest(drafts[i]))
    for n,b in enumerate(blocks):
        ix=b['ix']
        drafts.update(zip(ix,q.gen('shared.draft',[ctl.draft_prompt(banks[i]['history']) for i in ix],b['draft'],cap['draft'])))
        for a in off[::1 if n%2==0 else -1]:render(a,ix,b['render'])
        checkpoint('off render',ix[-1]+1,360,[('raw/drafts.json',drafts)]+[('raw/'+a+'.json',final[a]) for a in off])
    standalone={};status={}
    for a in off:
        arm=a[0]+'1';explored=branches[arm]
        changed=[j for j in trigger if j in explored and explored[j]['selected']]
        for i in range(360):
            if i not in trigger or (i in explored and not explored[i]['selected']):
                final[arm][i]=final[a][i]
        for ix in chunks(changed):
            try:render(arm,ix,max(b['render'] for b in blocks),budget(arm))
            except Budget:
                valid[arm]=False
                break
            checkpoint(arm+' render',len(final[arm]),360,[('raw/'+arm+'.json',final[arm])])
        for i in trigger:
            if i not in final[arm]:
                valid[arm]=False
                final[arm][i]=dict(plan=plans[arm][i]['plan'],reply='',draft_hash=digest(drafts[i]))
            else:
                row=explored[i]
                assert final[arm][i]['reply'].endswith(' '+row['candidates'][row['selected']])
        reuse=lambda x:digest([final[x][i] for i in range(360) if i not in trigger])
        assert reuse(a)==reuse(arm)
        base=charged('shared.')+charged(a+'.');inc=charged(arm+'.')
        standalone[a]=base;standalone[arm]=base+inc
        status[arm]=dict(valid=bool(valid[arm] and len(explored)==len(trigger) and inc<=.30*base),
          triggered=len(trigger),explored=len(explored),selected_alt=len(changed),changed_plan=len(changed),
          deduplicated=sum(len(x['candidates'])==2 for x in explored.values()),increment=inc,
          ratio=(base+inc)/base,reuse_sha256=reuse(a),untriggered=360-len(trigger))
        cost=dict(standalone=standalone,status=status,shared_draft=charged('shared.'),actual=sum(x['seconds'] for x in ledger if x['tag']!='canary'))
        checkpoint(arm+' finished',360,360,[('raw/'+arm+'.json',final[arm]),('summary/mechanism_cost.json',cost)],done=[arm+'.render'])
    assert digest(json.loads(wire(plans)))==seal['sha256'] and all(len(x)==360 for x in final.values())
    if any(x['ratio']>1.30 for x in status.values()):raise RuntimeError('budget overshoot')

def interface(q,tr,pairs,layout):
    locks={};outputs={};cap=layout['caps']
    for b in layout['interface']:
        ix=b['ix']
        ext=q.gen('if.plan',[it.extract(pairs[i]) for i in ix],b['extract'],cap['extract'])
        for i,r in zip(ix,ext):
            locks[i]=dict(**it.freeze(pairs[i],r['text']),extraction=r)
        checkpoint('freeze plan',len(locks),64,[('raw/locked.json',locks)])
    for b in layout['interface']:
        ix=b['ix']
        def generate(js,tag,fail=None):
            prompts=[it.tutor(pairs[i],locks[i] if tag!='draft' else None,fail[i] if fail else None) for i in js]
            results=tr.gen('if.'+tag,prompts,b['tutor'],cap['tutor'])
            return {i:it.visible(pairs[i],r) for i,r in zip(js,results)}
        def audit(js,answers,tag):
            out=q.gen('if.'+tag,[it.audit(pairs[i],locks[i],answers[i]['text']) for i in js],
                b['audit'],cap['audit'],[[list('ABCDEF')] for i in js])
            assert all(r['complete'] for r in out)
            return {i:'F' if not answers[i]['text'].strip() or answers[i]['capped'] else r['text'] for i,r in zip(js,out)}
        base=generate(ix,'draft')
        direct=generate(ix,'direct')
        checkpoint('paired drafts',ix[-1]+1,64,[('raw/draft_block.json',dict(ix=ix,base=base,direct=direct))])
        verdicts=audit(ix,base,'audit')
        js=[i for i in ix if verdicts[i]!='A']
        retries=generate(js,'regen',verdicts) if js else {}
        checks=audit(js,retries,'reaudit') if js else {}
        for i in ix:
            r,status=it.deliver(locks[i],base[i],verdicts[i],retries.get(i),checks.get(i))
            assert status!='keep' or r['text'].encode()==base[i]['text'].encode()
            outputs[i]=dict(I=direct[i],II=r,b=base[i],verdict=verdicts[i],retry=retries.get(i),
                recheck=checks.get(i),plan_hash=locks[i]['sha256'],indicators=it.describe(pairs[i],locks[i],base[i],direct[i],r,status))
        checkpoint('paired',len(outputs),64,[('raw/interface.json',outputs)])
    save('summary/interface_cost.json',dict(common=charged('if.plan'),direct=charged('if.direct'),
        protected=charged('if.')-charged('if.plan')-charged('if.direct'),
        standalone_I=charged('if.plan')+charged('if.direct'),standalone_II=charged('if.')-charged('if.direct')))
    assert len(outputs)==64

def projection():
    pub=read('public/mechanism.json');trigger=read('public/schedule.json');edges=read('public/edges.json')
    pairs=read('public/interface.json');layout=read('public/layout.json')
    assert len(pub)==len(edges)==360 and len(pairs)==64 and len(set(trigger))==len(trigger)<=90
    banks=[dict(history=ctl.validate(p),counts={k:dict(Counter(e[k] for e in p['events'])) for k in ('actor','outcome')},
           edges=edges[i]) for i,p in enumerate(pub)]
    for p in pairs:it.check(p)
    for fn,p in ((ctl.validate,pub[0]),(it.check,pairs[0])):
        try:fn(dict(p,hidden='sentinel'))
        except ValueError:continue
        raise RuntimeError('hidden field passed')
    assert not deny
    return banks,trigger,pairs,layout

if __name__=='__main__':
    sys.addaudithook(quarantine)
    assert __debug__ and 'oracle' not in sys.modules and 'scorer' not in sys.modules and os. environ['HF_HUB_OFFLINE']=='1'
    banks,trigger,pairs,layout=projection()
    ledger=[];resident=[];phase='mechanism'
    progress=Progress(OUT,schedule(layout,len(trigger)))
    checkpoint('load Q',0,360)
    from engine import Engine,Budget,canary,torch
    torch.manual_seed(42);torch.set_num_threads(4)
    q=Engine(Q,ledger);resident.append(q.model)
    ca=dict(Q=canary(q,max(b['render'] for b in layout['mechanism'])),injections_rejected=2,protected_accesses=len(deny))
    checkpoint('canaries',0,360,[('summary/canary.json',ca)])
    mechanism(q,banks,trigger,layout)
    phase='interface'
    checkpoint('load TR',0,64)
    tr=Engine(TR,ledger);resident.append(tr.model)
    ca['TR']=canary(tr,max(b['tutor'] for b in layout['interface']))
    ca['Q_with_TR']=canary(q,max(b['audit'] for b in layout['interface']))
    assert ca['Q_with_TR']['sha256']==ca['Q']['sha256']
    ca['load_seconds']={Q:q.load,TR:tr.load}
    checkpoint('paired canaries',0,64,[('summary/canary.json',ca)])
    interface(q,tr,pairs,layout)
    assert not deny
    result=dict(operations=len(ledger),synchronized_s=sum(e['seconds'] for e in ledger),protected_accesses=0,
           paid_calls=0,mechanism=1440,pairs=64,job=os. environ['SLURM_JOB_ID'])
    checkpoint('finished',64,64,[('summary/worker.json',result)],done=['if.regen','if.reaudit'])
