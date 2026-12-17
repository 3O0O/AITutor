"""Read completed checkpoints only. Recompute design, endpoint joins, timings and ledger integrity offline."""
from common import *
import review,metrics,scorer,controller as ctl,interface as it
from collections import Counter,defaultdict
import math,csv,re,statistics

def numbered(name,n):
    obj=read(name)
    assert set(obj)==set(map(str,range(n))),name
    return [obj[str(i)] for i in range(n)]

def tab(name,rows):
    with (OUT/'summary'/name).open('w',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def accounting():
    job=(OUT/'job.id').read_text().strip()
    assert job==(OUT/'complete').read_text().strip() and job.isdigit()
    rows=(OUT/'summary/accounting.psv').read_text().strip().splitlines()
    main,batch=[x.split('|') for x in rows if x.split('|')[0] in (job,job+'.batch')]
    assert main[0]==job and batch[0]==job+'.batch'
    assert main[2:4]==batch[2:4]==['COMPLETED','0:0'] and int(main[4])<=18000 and main[5]=='4'
    assert 'gres/gpu=1' in main[6]
    g=read('summary/gpu.json')
    assert g['job']==job and g['status']=='complete' and not g['sampling_errors'] and g['worker_rc']==0
    assert g['phases']['mechanism']['wall_s']<=14400 and g['phases']['interface']['wall_s']<=3600
    data=[json.loads(row) for row in (OUT/'gpu_samples.jsonl').read_text().splitlines()]
    assert len(data)==g['total']['samples'] and all(r['uuid']==g['uuid'] and r['stop'] is None for r in data)
    assert all(r['rolling_core_pct']>50 and r['used']>=24576 for r in data if r['elapsed']>=3600)
    assert max(y['elapsed']-x['elapsed'] for x,y in zip(data,data[1:]))<=2.5
    assert all(r['forecast'] is not None for r in data if r['elapsed']>=2700)
    # A second integral over the actual sample times checks the irregular-window endpoints.
    for i,row in enumerate(data):
        end=row['elapsed']
        if end-data[0]['elapsed']<1800-1e-7:continue
        calculated=sum(x['util']*max(0,y['elapsed']-max(x['elapsed'],end-1800))
           for x,y in zip(data[:i],data[1:i+1]))/1800
        assert abs(calculated-row['rolling_core_pct'])<1e-5
    return dict(job=job,seconds=int(main[4]),h100_hours=int(main[4])/3600,rows=rows)

def operations():
    lines=[json.loads(s) for s in (OUT/'operations.jsonl').read_text().splitlines()]
    w=read('summary/worker.json')
    assert len(lines)==w['operations'] and w['paid_calls']==w['protected_accesses']==0
    assert w['mechanism']==1440 and w['pairs']==64
    c=read('summary/canary.json')
    assert c['injections_rejected']==2 and c['protected_accesses']==0
    assert all(c[x]['replay'] and c[x]['grammar'] and c[x]['padding'] for x in ('Q','TR','Q_with_TR'))
    assert all(x['free_mib']>=4096 and x['n']<=16 for x in lines)
    assert math.isclose(sum(x['seconds'] for x in lines),w['synchronized_s'])
    grouped=defaultdict(list)
    for x in lines:grouped[x['tag']].append(x)
    def aggregate(seq):
        return dict(batches=len(seq),n=sum(x['n'] for x in seq),seconds=sum(x['seconds'] for x in seq),
           input_tokens=sum(sum(x['inputs']) for x in seq),output_tokens=sum(sum(x['tokens']) for x in seq),
           unfinished=sum(x['n']-x['completed'] for x in seq),min_free_mib=min(x['free_mib'] for x in seq),
           peak_mib=max(x['allocated_peak_mib'] for x in seq),cutoffs=sum(x['cutoff'] for x in seq))
    data={k:aggregate(v) for k,v in grouped.items()}
    for tag in ('shared.draft','L0.plan','L0.render','D0.plan','D0.render'):
        assert data[tag]['n']==360
    shapes=lambda t:[(x['n'],x['width'],x['cap']) for x in grouped[t]]
    for a,b in [('L0.reason','D0.reason'),('L0.plan','D0.plan'),('L0.render','D0.render'),('if.direct','if.draft')]:
        assert shapes(a)==shapes(b)
    assert data['if.direct']['n']==data['if.draft']['n']==data['if.audit']['n']==data['if.plan']['n']==64
    cost=read('summary/mechanism_cost.json')
    trcost=read('summary/interface_cost.json')
    for a in ARMS:
        off=a[0]+'0'
        base=sum(x['seconds'] for x in lines if x['tag']=='shared.draft' or x['tag'].startswith(off+'.'))
        delta=0 if a==off else sum(x['seconds'] for x in lines if x['tag'].startswith(a+'.'))
        assert math.isclose(base+delta,cost['standalone'][a])
        if a!=off:assert math.isclose(1+delta/base,cost['status'][a]['ratio'])
    setup=c['load_seconds'][Q]+sum(x['seconds'] for x in grouped['canary'][:4])
    common=sum(c['load_seconds'].values())+data['canary']['seconds']
    full={a:cost['standalone'][a]+setup for a in ARMS}
    for arm in ('I','II'):
        trtags=['if.plan','if.direct'] if arm=='I' else ['if.plan','if.draft','if.audit','if.regen','if.reaudit']
        assert math.isclose(trcost['standalone_'+arm],sum(x['seconds'] for x in lines if x['tag'] in trtags))
        full[arm]=trcost['standalone_'+arm]+common
    result=dict(groups=data,overall=aggregate(lines),standalone_with_setup=full,
       ratios_with_setup={a:full[a]/full[a[0]+'0'] for a in ['L1','D1']},q_setup=setup,both_setup=common)
    save('summary/operations.json',result)
    return cost,data

def mechanism(cost,blind):
    pub=read('public/mechanism.json')
    con=read('sealed/contracts.json')
    design=read('summary/design.json')
    assert len(pub)==len(con)==360 and digest(con)==design['contract_sha256'] and digest(pub)==design['inputs_sha256']
    assert digest(blind)==design['audit_sha256']
    by=defaultdict(dict)
    for j,c in enumerate(con):
        assert not scorer.check_public(pub[j],c['truth'])
        by[c['family']][c['variant']]=j
    assert len(by)==120 and all(set(b)==set(VAR) for b in by.values())
    schedule=read('public/schedule.json')
    assert digest(schedule)==design['trigger_sha256']
    mask,_=ctl.mask([pub[by[f]['original']] for f in range(120)])
    assert [j for j,c in enumerate(con) if c['family'] in mask]==schedule
    answers={a:numbered('raw/'+a+'.json',360) for a in ARMS}
    drafts=numbered('raw/drafts.json',360)
    claims=read('raw/pre_draft.json')
    seal=read("raw/seal.json")
    calls=[json.loads(line) for line in (OUT/'operations.jsonl').read_text().splitlines()]
    assert seal['sha256']==digest(claims)
    assert calls[seal['calls']]['tag']=='shared.draft'
    assert all(x['tag']!='shared.draft' and not x['tag'].endswith('.render') for x in calls[:seal['calls']])
    assert all(not x['tag'].endswith(('.plan','.alt','.sim','.assess','.reason')) or x['tag'].startswith('if.') for x in calls[seal['calls']:])
    for a in ARMS:
        for j,p in enumerate(pub):
            raw=claims[a][str(j)]
            assert raw['plan']==answers[a][j]['plan'] and raw['sha256']==digest(raw['plan'])
            if answers[a][j]['reply']:
                assert answers[a][j]['reply'].endswith(' '+ctl.suffix(p,raw['plan']))
    checks={}
    for arm in ['L1','D1']:
        off=arm[0]+'0'
        stat=cost['status'][arm]
        name='raw/'+arm+'_branches.json'
        br=read(name) if (OUT/name).exists() else {}
        assert set(map(int,br))<=set(schedule) and len(br)==stat['explored']
        good=0; changed=0; mismatches=0
        for j,p in enumerate(pub):
            plan=claims[off][str(j)]
            assert plan['sha256']==digest(plan['plan']) and plan['plan']==ctl.commit(p,plan['proposal'])==answers[off][j]['plan']
            assert answers[arm][j]['draft_hash']==answers[off][j]['draft_hash']==digest(drafts[j])
            if j not in schedule:
                assert answers[arm][j]==answers[off][j]
                continue
            row=br.get(str(j))
            if row:
                assert row['candidates']==ctl.options(p,plan['plan'],row['alt'])
                assert row['selected']==ctl.choose(row['grades'])
                assert row['choice']==[plan['plan'],row['alt']][row['selected']]
                done=len(row['simulations'])==len(row['grades'])==len(row['candidates']) and all(
                    s['complete'] and s['text'].strip() for s in row['simulations']) and all(v in ['A','B','C'] for v in row['grades'])
                good+=done
                expected=row['candidates'][row['selected']]
                if not answers[arm][j]['reply'].endswith(expected):mismatches+=1
            changed+=answers[arm][j]!=answers[off][j]
        h=digest([answers[arm][j] for j in range(360) if j not in schedule])
        assert h==stat['reuse_sha256']
        if stat['valid']:assert good==len(schedule) and mismatches==0
        checks[arm]=dict(complete_triplets=good,actual_change=changed,render_question_mismatches=mismatches)
    grades=defaultdict(list); reasons={}; variants=[]; fams=[]; family_metrics=[]
    for a in ARMS:
        for j,x in enumerate(answers[a]):
            truth=con[j]['truth']
            g=scorer.score(pub[j],truth,x['plan'],x['reply'])
            # Treat a malformed reply as a failed render. Count explicit unsupported recognition separately.
            g['unsafe_credit']=bool('Recognize ' in x['reply'] and not g['rendering'])
            grades[a].append(g)
        reasons[a]=dict(Counter(e for g in grades[a] for e in g['errors']))
    for i in range(120):
        j=by[i]['original']
        kind=con[j]['kind']
        f=dict(kind=kind)
        for a in ARMS:
            group=[grades[a][by[i][v]] for v in VAR]
            f[a]=metrics.collapse(group)
            family_metrics.append(dict(family=i,kind=kind,triggered=i in mask,arm=a,**f[a]))
            for v,g in zip(VAR,group):
                variants.append(dict(family=i,kind=kind,variant=v,arm=a,triggered=i in mask,
                       **{k:int(x) for k,x in g.items() if type(x)==bool},errors='|'.join(g['errors'])))
        fams.append(f)
    tab('families.csv',family_metrics)
    tab('decisions.csv',variants)
    res=metrics.results(fams,grades,cost)
    res.update(trigger_mix=dict(Counter(fams[i]['kind'] for i in mask)),branch_checks=checks,errors=reasons,
        raw_proposals={a:sum(claims[a][str(j)]['plan']!=claims[a][str(j)]['proposal'] for j in range(360)) for a in ['L0','D0']},
        within_trigger={a:metrics.paired([fams[i] for i in mask],a,a[0]+'0') for a in ['L1','D1']})
    save('summary/mechanism.json',res)
    review.mechanism(pub,by,answers,blind)
    return res

def interface(ops,blind):
    pairs=read('public/interface.json')
    members=read('sealed/interface.json')
    answers=numbered('raw/interface.json',64)
    locks=numbered('raw/locked.json',64)
    rows=[];cells=defaultdict(list)
    for j,(p,x,l,m) in enumerate(zip(pairs,answers,locks,members)):
        assert x['plan_hash']==digest(l['plan'])==l['sha256']
        assert l['plan']==it.freeze(p,l['extraction']['text'])['plan']
        assert (x['verdict']=='A')==(x['retry'] is None)
        r,status=it.deliver(l,x['b'],x['verdict'],x['retry'],x['recheck'])
        assert r==x['II']
        if status=='keep':assert r['text'].encode()==x['b']['text'].encode()
        info=it.describe(p,l,x['b'],x['I'],x['II'],status)
        assert info==x['indicators']
        cells[m['cell']].append(x)
        rows.append(dict(row=j,cell=m['cell'],visibility=p['visibility'],move=l['plan']['move'],
                    status=status,verdict=x['verdict'],recheck=x['recheck'],changed=info['changed'],
                    structured=l['structured'],linked=l['linked'],candidate_I=info['I_candidate'],
                    candidate_II=info['II_candidate'],identical=x['I']['text']==x['II']['text'],
                    **{a+'_'+k:v for a in ('I','II','b') for k,v in info[a].items()}))
    assert len(rows)==64
    tab('interface.csv',rows)
    agg=metrics.interface_summary(answers)
    assert agg['attempted']==ops.get('if.regen',{}).get('n',0)==ops.get('if.reaudit',{}).get('n',0)
    agg.update(cells={k:metrics.interface_summary(v) for k,v in cells.items()},
        moves=dict(Counter(r['move'] or 'unparsed' for r in rows)),identical=sum(r['identical'] for r in rows),
        active_credited={'I':0,'II':0},unreviewed=64,byte_keeps=agg['status'].get('keep',0))
    save('summary/interface.json',agg)
    review.interface(pairs,answers,blind)

if __name__=='__main__':
    assert __debug__ and not os. environ.get('CUDA_VISIBLE_DEVICES')
    receipt=accounting()
    costs,ops=operations()
    blind=read('sealed/blind.json')
    res=mechanism(costs,blind)
    interface(ops,blind)
    save('summary/verified.json',dict(accounting=receipt,paired_layouts=True,assignments=1440,
       interface_pairs=64,scored=True,human_readings=0,review='HOLD',paid_calls=0,
       preflight=read('summary/preflight.json')['tests'],frozen_sha256=digest((OUT/'frozen.sha256').read_text())))
    print('Verified Wave 1',receipt['job'],res['thesis'],res['search'])
