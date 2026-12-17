"""The only GPU worker. Never import the private generator or the scoring and packet code."""
import os,sys,time
from common import *
deny=[]
def quarantine(event,args):
    if event!='open' or not isinstance(args[0],(bytes,str)):return
    name=os.fsdecode(args[0])
    if any(x in os.path.abspath(name) for x in ('/sealed/','/stage0/','/outputs/','/data/MathTutorBench/',
       '/data/EduardoRL','/wave18-','/wave1/oracle','/wave1/scorer','/wave1/splits','/wave1/prepare')):
        deny.append(digest(name))
        raise PermissionError('protected source')
sys.addaudithook(quarantine)
from engine import Engine, Budget, canary, torch, sync
import controller as ctl, interface as it

def progress(phase,stage,current,total):
    check_running()
    save('progress.json',dict(phase=phase,stage=stage,current=current,total=total))
    print(phase,stage,current,total,round(time.monotonic()-started,3),flush=True)

def charged(*tags):
    return sum(x['seconds'] for x in ledger if x['tag'] in tags)

def branch(q,arm,pub,schedule,layout,plans,off):
    """Only immutable public records and committed pre-draft plans. No access to any draft."""
    cap=layout['caps']
    tags=[arm+'.sim',arm+'.assess',arm+'.render',arm+'.alt']
    maximum=.30*off
    def room():return maximum-charged(*tags)
    search={}
    valid=True
    for n,ix in enumerate(chunks(schedule,16)):
        # Batch each candidate separately. Same layout for all three including the no-help reference.
        task=[pub[i] for i in ix]
        try:
            out=q.gen(tags[3],[ctl.alternative(pub[i],arm=='L1',plans[i]) for i in ix],
                layout['alt'],cap['alt'],[ctl.slots(x) for x in task],budget=room())
            assert all(r['complete'] for r in out)
        except Budget:
            valid=False
            break
        alts=[ctl.commit(p,r['text']) for p,r in zip(task,out)]
        candidates=[ctl.options(pub[i],plans[i],a) for i,a in zip(ix,alts)]
        attempts=[[] for i in ix]
        ratings=[[] for i in ix]
        try:
            for k in range(3):
                prompts=[ctl.simulate(x,h[k]) for x,h in zip(task,candidates)]
                results=q.gen(tags[0],prompts,layout['sim'],cap['sim'],line=True,budget=room())
                checks=q.gen(tags[1],[ctl.assess(p,r['text']) for p,r in zip(task,results)],
                         layout['assess'],cap['assess'],grammar=[[['A','B','C']] for _ in ix],budget=room())
                for j,(s,c) in enumerate(zip(results,checks)):
                    attempts[j].append(s);ratings[j].append(c['text'])
                    if not (s['complete'] and s['text'].strip() and c['complete'] and c['text'] in ['A','B','C']):
                        valid=False
            for j,i in enumerate(ix):
                search[i]=dict(candidates=candidates[j],simulations=attempts[j],grades=ratings[j],
                               alt=alts[j],selected=ctl.choose(ratings[j]),
                               choice=[plans[i],alts[j]][ctl.choose(ratings[j])])
            save('raw/'+arm+'_branches.json',search)
            progress('mechanism',arm+' search',len(search),len(schedule))
        except Budget:
            valid=False
            break
    return search,valid,room

def mechanism(q,pub,schedule,layout):
    cap=layout['caps']; blocks=layout['mechanism']
    offcells=('L0','D0')
    committed={a:{} for a in offcells}
    for b in blocks:
        ix=b['ix'];ps=[pub[i] for i in ix]
        for a in offcells:
            res=q.gen(a+'.plan',[ctl.request(p,a=='L0') for p in ps],b['plan'],cap['plan'],
                [ctl.slots(p) for p in ps])
            for i,r in zip(ix,res):
                assert r['complete']
                plan=ctl.commit(pub[i],r['text'])
                committed[a][i]=dict(proposal=r['text'],plan=plan,sha256=digest(plan))
        progress('mechanism','plan',ix[-1]+1,360)
        save('raw/pre_draft.json',committed)
    # Every off-arm plan was sealed before this first draft. The search planner cannot read drafts.
    drafts={}; final={a:{} for a in ARMS}
    for b in blocks:
        ix=b['ix'];ps=[pub[i] for i in ix]
        drafts.update(zip(ix,q.gen('shared.draft',[ctl.draft_prompt(p) for p in ps],b['draft'],cap['draft'])))
        for a in offcells:
            prompts=[ctl.render_prompt(pub[i],committed[a][i]['plan'],drafts[i]['text'],a=='L0') for i in ix]
            res=q.gen(a+'.render',prompts,b['render'],cap['render'],[ctl.slots(p,True) for p in ps])
            for i,r in zip(ix,res):
                assert r['complete']
                final[a][i]=dict(plan=committed[a][i]['plan'],reply=r['text'],draft_hash=digest(drafts[i]))
            save('raw/'+a+'.json',final[a])
        save('raw/drafts.json',drafts)
        progress('mechanism','off render',ix[-1]+1,360)
    costs={};statuses={}
    for a in offcells:
        on=a[0]+'1'
        common=charged('shared.draft',a+'.plan',a+'.render')
        plans={i:x['plan'] for i,x in committed[a].items()}
        explored,valid,room=branch(q,on,pub,schedule,layout,plans,common)
        changed=[i for i,r in explored.items() if r['selected']]
        final[on]=dict(final[a])
        rendered=set()
        for ix in chunks(changed):
            try:
                prompts=[ctl.render_prompt(pub[i],explored[i]['choice'],drafts[i]['text'],a=='L0',True) for i in ix]
                out=q.gen(on+'.render',prompts,max(x['render'] for x in blocks),cap['render'],[ctl.slots(pub[i],True,True) for i in ix],budget=room())
                rendered.update(ix)
                for i,r in zip(ix,out):
                    assert r['complete']
                    final[on][i]=dict(plan=explored[i]['choice'],reply=r['text'],draft_hash=digest(drafts[i]))
            except Budget:
                valid=False
                break
        for i in schedule:
            if i not in explored or (i in changed and i not in rendered) or final[on][i]['plan']!=explored[i]['choice']:
                # Keep the assignment and explicitly fail it, never impute an unrun search.
                final[on][i]=dict(plan='',reply='',draft_hash=digest(drafts[i]))
                valid=False
        untriggered=[i for i in range(360) if i not in schedule]
        h=digest([final[a][i] for i in untriggered])
        assert h==digest([final[on][i] for i in untriggered])
        save('raw/'+on+'.json',final[on])
        increment=charged(on+'.sim',on+'.assess',on+'.render',on+'.alt')
        costs[a]=common; costs[on]=common+increment
        statuses[on]=dict(valid=valid and len(explored)==len(schedule) and increment<=.30*common,
           triggered=len(schedule),explored=len(explored),selected_alt=len(changed),changed_plan=sum(plans[i]!=explored[i]['choice'] for i in changed),increment=increment,
           ratio=costs[on]/common,reuse_sha256=h,untriggered=len(untriggered))
        save('summary/mechanism_cost.json',dict(standalone=costs,shared_draft=charged('shared.draft'),
                 status=statuses,actual=sum(x['seconds'] for x in ledger if x['tag']!='canary')))
    assert all(len(x)==360 for x in final.values())

def interface(q,tr,pairs,layout):
    locks={}; outputs={};cap=layout['caps']
    for b in layout['interface']:
        ix=b['ix']
        ext=q.gen('if.plan',[it.extract(pairs[i]) for i in ix],b['extract'],cap['extract'])
        for i,r in zip(ix,ext):
            locks[i]=dict(**it.freeze(pairs[i],r['text']),extraction=r)
        save('raw/locked.json',locks)
        progress('interface','freeze',len(locks),64)
    for b in layout['interface']:
        ix=b['ix']
        def audit(js,replies,tag):
            res=q.gen('if.'+tag,[it.audit(pairs[i],locks[i],replies[i]['text']) for i in js],
                     b['audit'],cap['audit'],grammar=[[list('ABCDEF')] for i in js])
            assert all(r['complete'] for r in res)
            return {i:('F' if not replies[i]['text'].strip() or replies[i]['capped'] else r['text'])
                    for i,r in zip(js,res)}
        def generate(js,tag,fail=None):
            requests=[it.tutor(pairs[i],locks[i] if tag!='draft' else None,
                       fail[i] if fail else None) for i in js]
            res=tr.gen('if.'+tag,requests,b['tutor'],cap['tutor'])
            return {i:it.visible(pairs[i],r) for i,r in zip(js,res)}
        base=generate(ix,'draft')
        direct=generate(ix,'direct')
        verdicts=audit(ix,base,'audit')
        js=[i for i in ix if verdicts[i]!='A']
        retries=generate(js,'regen',verdicts) if js else {}
        checks=audit(js,retries,'reaudit') if js else {}
        for i in ix:
            r,status=it.deliver(locks[i],base[i],verdicts[i],retries.get(i),checks.get(i))
            assert status!='keep' or r['text'].encode()==base[i]['text'].encode()
            outputs[i]=dict(I=direct[i],II=r,b=base[i],verdict=verdicts[i],retry=retries.get(i),
                recheck=checks.get(i),plan_hash=locks[i]['sha256'],
                indicators=it.describe(pairs[i],locks[i],base[i],direct[i],r,status))
        save('raw/interface.json',outputs)
        progress('interface','paired',len(outputs),64)
    save('summary/interface_cost.json',dict(common=charged('if.plan'),direct=charged('if.direct'),
        protected=charged('if.draft','if.audit','if.regen','if.reaudit'),
        standalone_I=charged('if.plan','if.direct'),
        standalone_II=charged('if.plan','if.draft','if.audit','if.regen','if.reaudit')))
    assert len(outputs)==64

if __name__=='__main__':
    started=time.monotonic();ledger=[]
    assert sys.flags.optimize==0 and 'oracle' not in sys.modules and 'scorer' not in sys.modules
    torch.manual_seed(42);torch.set_num_threads(4)
    assert os. environ['HF_HUB_OFFLINE']=='1'
    pub=read('public/mechanism.json');schedule=read('public/schedule.json')
    pairs=read('public/interface.json');layout=read('public/layout.json')
    assert len(pub)==360 and len(pairs)==64 and len(set(schedule))==len(schedule)<=90
    for p in pub:ctl.validate(p)
    for p in pairs:it.check(p)
    assert not deny
    import copy
    for test,x in [(ctl.validate,pub[0]),(it.check,pairs[0])]:
        bad=copy.deepcopy(x)
        bad['private_sentinel']='EXCLUDED'
        try:test(bad)
        except AssertionError:pass
        else:raise ValueError('hidden key not rejected')
    progress('mechanism','load',0,360)
    q=Engine(Q,ledger)
    canaries={'Q':canary(q,max(b['render'] for b in layout['mechanism'])),'projection_checked':len(pub)+len(pairs),'protected_accesses':len(deny),'injections_rejected':2}
    save('summary/canary.json',canaries)
    mechanism(q,pub,schedule,layout)
    (OUT/'phase').write_text('interface\n')
    progress('interface','load',0,64)
    tr=Engine(TR,ledger)
    canaries['TR']=canary(tr,max(b['tutor'] for b in layout['interface']))
    canaries['Q_with_TR']=canary(q,max(b['audit'] for b in layout['interface']))
    assert canaries['Q_with_TR']['sha256']==canaries['Q']['sha256']
    canaries['load_seconds']={Q:q.load,TR:tr.load}
    save('summary/canary.json',canaries)
    interface(q,tr,pairs,layout)
    assert not deny
    save('summary/worker.json',dict(operations=len(ledger),synchronized_s=sum(x['seconds'] for x in ledger),
        protected_accesses=len(deny),paid_calls=0,mechanism=1440,pairs=64,job=os. environ['SLURM_JOB_ID']))
    progress('interface','finished',64,64)
