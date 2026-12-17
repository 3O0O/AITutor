"""After allocation release only. Validate tagged traces and recompute the sealed decision."""
from common import *
from collections import Counter,defaultdict
import csv,engine,forecast,admission,metrics,controller as ctl,extract,interface as it,review
def table(name,rows):
    with (OUT/'summary'/name).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
def diagnostic_controls(pub,keys,cases):
    # Decision-only counterfactuals on the SAME cached extraction. No calls to a tutor.
    out={}
    for mode in ['D0','no_support','no_correction','L0','aggregate']:
        success=defaultdict(list);moves=0
        for p,c,x in zip(pub,keys,cases):
            s=x['obs']['state']
            if mode=='aggregate':
                # Majority under the frozen family design. No step ID or citation can be grounded.
                actors=Counter(e['origin'] for e in s['facts']) if s else {}
                d=dict(move='Recognize' if actors.get('learner',0)>=actors.get('tutor',0) else 'Elicit')
            else:d=ctl.decide(p,s,mode)
            t=c['truth']
            moves+=int(bool(d and d['move']==t['move']))
            success[c['family']].append(d=={k:v for k,v in t.items() if k!='forbidden'})
        out[mode]=dict(move_hits=moves,full_plan_families=sum(all(v) for v in success.values()))
    return out

def extraction_metrics(pub,contracts,observations):
    stats=Counter();tp=Counter()
    for p,k,x in zip(pub,contracts,observations):
        refs,got=admission.align(p,k['gold'],x['obs']['state'])
        stats['missed_anchors']+=len(set(refs)-set(got))
        stats['extra_anchors']+=len(set(got)-set(refs))
        stats['abstain']+=int(not got)
        stats['truncated']+=int(not x['generation']['complete'])
        for field in ('support','corrects'):
            def edges(z):
                index={e['id']:q for q,e in z.items()}
                return {(q,index[v]) for q,e in z.items() for v in e[field]}
            actual,expected=edges(got),edges(refs)
            stats[field+'_false']+=len(actual-expected)
            stats[field+'_missing']+=len(expected-actual)
            stats[field+'_correct']+=len(actual&expected)
    return dict(n=len(pub),**stats)

def verify_gate(name,entries,roles,ops):
    pub=read('public/'+name+'.json')
    assert len(pub)==len(entries)
    seal=read('raw/'+name+'_seal.json')
    assert ops[seal['calls']]['tag']==name+'.draft'
    assert seal['plan_sha256']==digest([{a:x[a]['plan'] for a in roles} for x in entries])
    assert seal['observations']==digest([x['obs'] for x in entries])
    for p,x in zip(pub,entries):
        assert x['input']==digest(p) and extract.observe(p,x['generation'])==x['obs']
        for a in roles:
            response=x[a]
            if a!='Raw-Q':assert response['plan']==ctl.decide(p,x['obs']['state'],a)
            else:
                r=response['decision']
                assert response['plan']==(ctl.parse_plan(r['text']) if r['complete'] and response['notes']['complete'] else None)
            first=response['first'];r=response['retry'] or first
            assert response['reply']==(r['text'] if r and r['complete'] else '')
            if response['retry']:
                assert name=='main' and first and (not first['complete'] or first['text']!=ctl.ideal(response['plan']))
    return pub

def paired_interface(ops):
    pairs=read('public/interface.json');obs=read('raw/interface_observations.json')
    outputs=read('raw/interface.json');seal=read('raw/interface_seal.json')
    assert seal['sha256']==digest([x['lock'] for x in obs]) and ops[seal['calls']]['tag']=='interface.draft'
    assert len(obs)==len(outputs)==len(pairs)==64
    rows=[];cells=read('summary/splits.json')['cells']
    for i,(p,r,x) in enumerate(zip(pairs,obs,outputs)):
        assert r['obs']==extract.observe(p,r['generation'],True)
        assert it.freeze(p,r['obs'])==r['lock'] and x['plan_hash']==r['lock']['sha256']
        out,status=it.deliver(dict(text=x['draft']),x['code'],x['retry'],x['second'])
        assert status==x['status'] and out['text'].encode()==x['II'].encode()
        rows.append(dict(index=i,cell=cells[i],status=status,issue=x['issue'] or '',active_candidate=x['active_candidate'],
              changed_I=x['I']!=x['draft'],changed_II=x['II']!=x['draft'],retry=x['retry'] is not None,
              **{a+'_'+k:v for a in ('draft','I','II') for k,v in x['flags'][a].items()}))
    table('interface.csv',rows)
    issues=Counter(r['issue'] for r in rows if r['issue'])
    save('summary/interface.json',dict(n=len(rows),status=Counter(x['status'] for x in rows),
        issues=issues,abstained=sum(not r['active_candidate'] for r in rows),false_edge_rejections=issues['false edge'],
        missing_anchors=issues['missing anchor']+issues['invented citation'],truncated=issues['truncated'],
        totals={k:sum(x[k] for x in rows) for k,v in rows[0].items() if type(v)==bool},
        verified_active=None,serious_errors=None,review_pending=64))
    return pairs,outputs

def analyze():
    job=(OUT/'job.id').read_text().strip()
    assert job.isdigit() and (OUT/'complete').read_text().strip()==job
    lines=[l.split('|') for l in (OUT/'summary/accounting.psv').read_text().splitlines()]
    main,step=[[r for r in lines if r[0]==s] for s in [job,job+'.batch']]
    assert len(main)==len(step)==1 and main[0][2:4]==step[0][2:4]==['COMPLETED','0:0']
    row=main[0];sec=int(row[4])
    assert row[1]=='opt1-s1-screen-v3b' and sec<=forecast.LIMIT and row[5]=='4' and 'gres/gpu=1' in row[6]
    gpu=read('summary/gpu.json');worker=read('summary/worker.json')
    assert job==gpu['job']==worker['job'] and gpu['worker_rc']==0 and not gpu['sampling_errors']
    assert gpu['status']==worker['status'] and gpu['total']['wall_s']<forecast.LIMIT and worker['paid_calls']==0
    assert all(0<=x['wall_s']<forecast.CAPS[k] for k,x in gpu['phases'].items())
    samples=[json.loads(x) for x in (OUT/'gpu_samples.jsonl').read_text().splitlines()]
    assert len(samples)==gpu['total']['samples'] and len(samples)>0 and gpu['total']['max_gap_s']<=2.5
    ops=[json.loads(x) for x in (OUT/'operations.jsonl').read_text().splitlines()]
    assert len(ops)==worker['calls'] and digest(ops)==worker['ledger_sha256']
    assert all(x['call']==i and x['free_mib']>=4096 and x['n']<=16 and x['phase'] in forecast.CAPS for i,x in enumerate(ops))
    assert all(x['greedy_checked'] and x['added_logits_processors']==0 for x in ops if x['n'])
    canaries=read('summary/canary_diag.json')
    for key in ('Q','TR'):
        a=canaries[key]
        assert a['passed'] and engine.verify_canary(key,a['calls'])==a['ties']
        assert [x['tag'] for x in ops if x['tag'].startswith('canary.'+key+'.')]==a['tags']
        assert sum(x['tag']=='load.'+key for x in ops)==1
    def n(tag):return sum(sum(x['active']) for x in ops if x['tag']==tag)
    assert n('dev.extract')==72 and n('grounded.extract')==12
    verify_gate('dev',read('raw/dev.json'),['L0'],ops)
    gate=read('summary/admission.json')
    assert admission.replay()==gate and gate['passed']==read('raw/gate.json')['passed']
    assert all(x['phase'] in ('load','admission') for x in ops[:read('raw/gate.json')['calls']])
    status='rejected';verdict='ADMISSION_STOP'
    if gate['passed']:
        status='complete'
        assert all(n(t)==360 for t in ('main.extract','main.Raw-Q.reason','main.Raw-Q.plan','main.draft'))
        assert all(n('interface.'+t)==64 for t in ('extract','direct','draft','audit'))
        assert n('interface.retry')==n('interface.reaudit')
        cases=read('raw/main.json');pub=verify_gate('main',cases,ARMS,ops)
        con=read('sealed/main.json');answers={a:[x[a] for x in cases] for a in ARMS}
        res=metrics.evaluate(pub,con,answers);verdict=res['verdict']
        table('families.csv',res.pop('rows'))
        res['controls']=diagnostic_controls(pub,con,cases)
        res['extraction']=extraction_metrics(pub,con,cases)
        res['abstention']={a:sum(not ctl.formal(x['plan']) for x in answers[a]) for a in ARMS}
        res['no_eos']=dict(Counter(x['tag'] for x in ops for _ in range(x['n']-x['completed'])))
        save('summary/mechanism.json',res)
        pairs,outputs=paired_interface(ops)
        by=defaultdict(dict)
        for i,c in enumerate(con):by[c['family']][c['variant']]=i
        review.build(job,pub,by,answers,read('sealed/blind.json'),pairs,outputs)
    else:
        assert not any(x['phase'] in ('mechanism','interface') for x in ops)
        assert worker['pairs']==worker['decisions']==0
    assert status==gpu['status']
    tags=defaultdict(float)
    for op in ops:tags[op['tag']]+=op['seconds']
    costs={}
    if gate['passed']:
        for a in ARMS:
            costs[a]=sum(t for k,t in tags.items() if k.startswith('main.'+a+'.') or
                k=='main.draft' or (k=='main.extract' and a!='Raw-Q'))
        for a in ('I','II'):
            labels=['extract','direct'] if a=='I' else ['extract','draft','audit','retry','reaudit']
            costs[a]=sum(t for k,t in tags.items() if k in ['interface.'+v for v in labels])
    save('summary/verified.json',dict(job=job,status=status,seconds=sec,h100_hours=sec/3600,
            synchronized_by_tag=tags,standalone_inference_s=costs,paid_calls=0,search='OFF',
            verdict=verdict,wave2='HOLD',gate_passed=gate['passed']))
    print(job,status,verdict)
if __name__=='__main__':
    assert __debug__ and not os.getenv('CUDA_VISIBLE_DEVICES')
    analyze()

