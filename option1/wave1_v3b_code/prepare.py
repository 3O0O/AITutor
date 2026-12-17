"""CPU-only freeze. Source adjudication has no access to family identities or gold."""
from common import *
import random,math,collections
import oracle,scorer,observability,extract,controller as ctl,interface as it
from grammar import Grammar,prefixes
from collections import Counter
def contract(f,i,v):
    z=f['variants'][v]
    return dict(public_sha256=digest(z['public']),family=i,variant=v,kind=f['kind'],
         mediated=f['mediated'],stratum=f['stratum'],truth=z['truth'],gold=z['gold'])
def counts(g):
    return {k:dict(Counter(f[k] for f in g['facts'])) for k in ('origin','role','scope','condition','validity')}
def direct_lookup(public,g):
    """Independent port of the task local recency rule. No parent pointers or annotations."""
    facts=[{k:f[k] for k in ('step','scope','condition','validity','origin','role','turn','quote')} for f in g['facts']]
    def local(step):
        pool=[f for f in facts if f['scope']=='same' and f['step']==step]
        events=[e for e in pool if e['role']=='result']
        x=([e for e in events if e['condition']=='covers'] or events)[-1]
        assert x['quote']==public['turns'][x['turn']-1]['text']
        return x,any(e['role']=='stall' for e in pool)
    name,other=[s['name'] for s in g['steps']]
    z,impasse=local(name)
    y,_=local(other)
    action=('Contrast' if z['condition']=='changed' else 'Repair' if z['validity']=='refuted' else
            'Recognize' if z['origin']=='learner' else 'Enable' if impasse else 'Elicit')
    eid='E'+str(z['turn'])
    # For provenance use the latest in-scope adjusted calculation if present.
    starts=[e for e in facts if e['scope']=='same' and e['step']==name and e['turn']<=z['turn']
            and ' at ' in e['quote'] and ' on ' in e['quote'] and '=' in e['quote']]
    return dict(move=action,focus=name,sibling=other,evidence=eid,
        source='E'+str(starts[-1]['turn']) if starts else eid,keep='E'+str(y['turn']))
def controls(fams):
    tally=Counter()
    for i,f in enumerate(fams):
        a,b,s=[f['variants'][v] for v in VARS]
        assert counts(a['gold'])==counts(b['gold'])
        assert a['truth']['move']!=b['truth']['move'] and a['truth']==s['truth']
        tally['collisions']+=1
        good=[];simple=[];move=[];sham=[]
        for v in VARS:
            c=contract(f,i,v);p=f['variants'][v]['public']
            state=extract.validate(p,c['gold'])
            linked=ctl.decide(p,state,'L0')
            g=scorer.score(p,c,linked,ctl.ideal(linked))
            sham.append(g['signature']);good.append(g['pass'])
            x=direct_lookup(p,c['gold'])
            simple.append(scorer.score(p,c,x,ctl.ideal(x))['pass'])
            move.append(x['move']==c['truth']['move'])
        tally['gold']+=int(all(good) and sham[0]==sham[2])
        axis='mediated' if f['mediated'] else 'direct'
        tally[axis]+=all(simple);tally[axis+'_move_only']+=all(move)
    assert tally['gold']==tally['collisions']==120 and tally['direct']>=48 and tally['mediated']<=12,tally
    assert tally['direct_move_only']>=48 and tally['mediated_move_only']<=12,tally
    return dict(tally)
def design():
    families=oracle.build()
    assert len(families)==len({x['template'] for x in families})==144
    blind=dict(families=random.Random(42).sample(range(120),32),
          interface_order=random.Random('v3|order|42').sample(range(64),64))
    random.Random('v3|audit|42').shuffle(blind['families'])
    r=random.Random('v3|sides|42')
    blind.update(mech_sides=[r.randrange(2) for _ in range(32)],interface_sides=[r.randrange(2) for _ in range(64)])
    files={'sealed/blind.json':blind}
    meta=dict(seed=42,controls=controls(families[:120]),blind_sha256=digest(blind),search=False)
    for name,panel in [('dev',families[120:]),('main',families[:120])]:
        rows=[(i,v) for i in range(len(panel)) for v in VARS]
        random.Random('42|'+name).shuffle(rows)
        pub=[panel[i]['variants'][v]['public'] for i,v in rows]
        # Compare one-record-at-a-time blind judgments only after all responses have been committed.
        judgements=[observability.judge(p) for p in pub]
        keys=[contract(panel[i],i,v) for i,v in rows]
        for d,k in zip(judgements,keys):
            if d['source']=='self':d['source']=d['evidence']
            assert d=={s:t for s,t in k['truth'].items() if s!='forbidden'}
        assert len(set(map(digest,pub)))==len(pub)
        n=len(panel)
        moves=Counter(k['truth']['move'] for k in keys)
        assert moves=={m:(n*3//2 if m=='Recognize' else n*3//8) for m in MOVES}
        strat=Counter((x['stratum'],x['mediated']) for x in panel)
        assert len(strat)==8 and set(strat.values())=={n//8}
        for transition in set(MOVES)-{'Recognize'}:
            assert sum(x['variants']['original']['truth']['move']==transition for x in panel)==n//8
        rel={z:sum(len(f[z]) for k in keys for f in k['gold']['facts']) for z in ('support','corrects')}
        assert min(rel.values())>=20
        files['public/'+name+'.json']=pub
        files['sealed/'+name+'.json']=keys
        files['sealed/'+name+'_blind_read.json']=judgements
        meta[name]=dict(families=n,records=len(pub),direct=n//2,mediated=n//2,moves=moves,positive_edges=rel,
             kind=dict(Counter(x['kind'] for x in panel)),source_only_agreement=len(pub),
             inputs=digest(pub),contracts=digest(keys),blind_read=digest(judgements))
    return files,meta

def layouts(files):
    import engine,torch,transformers
    assert torch.__version__=='2.6.0+cu124' and transformers.__version__=='4.51.3'
    q,t=[engine.tokenizer(n) for n in (Q,TR)]
    assert prefixes(q)==prefixes(t)==8
    def width(ps,pad=0,tok=q):
        return math.ceil((max(len(engine.encode(tok,p)) for p in ps)+pad)/64)*64
    # Enumerate token automata over public words and turn IDs only. Include termination.
    synth=files['public/main.json']+files['public/dev.json']
    upper=max(Grammar(q,[extract.schema(p)],1024).maximum for p in synth)
    plan=max(Grammar(q,[ctl.plan_schema(p)],128).maximum for p in synth)
    def trial(p):
        w=max(extract.vocab(p),key=lambda s:len(q.encode(' '+s)))
        return dict(move='Enable',focus=w,sibling=w,keep='E10',source='E10',evidence='E10')
    render=max(Grammar(q,[ctl.render_schema(p,trial(p))],192).maximum for p in synth)
    allowance=max(320,math.ceil((upper+48)/64)*64)
    caps=dict(extract=allowance,reason=allowance,plan=max(48,plan+8),draft=144,
        render=max(96,render+16),free=896,tutor=2048,audit=4)
    layout=dict(caps=caps,extraction_max=upper,grammar_max=dict(plan=plan,render=render),
        token_prefix_checks=8,torch=torch.__version__,transformers=transformers.__version__,
        template={Q:digest(q.chat_template),TR:digest(t.chat_template)},batch=16,seed=42,
        precision='BF16',padding='left',kernel='sdpa',sample=False)
    high={Q:0,TR:0}
    for name in ('dev','grounded','main','interface'):
        rows=files['public/'+name+'.json']
        blocks=[]
        for ix in batches(len(rows)):
            items=[rows[j] for j in ix]
            if name in ('main','dev'):
                w=dict(extract=width([extract.prompt(p) for p in items]),reason=width([ctl.raw_prompt(p) for p in items]),
                       plan=width([ctl.raw_decision(p,'') for p in items],allowance+64),
                       render=width([ctl.render_prompt(p,trial(p),'',True) for p in items],caps['draft']+96),
                       draft=width([ctl.draft_prompt(p) for p in items]))
                for p in items:
                    Grammar(q,[extract.schema(p)],allowance)
            else:
                w=dict(free=width([extract.prompt(p,True) for p in items]))
                if name=='interface':
                    w.update(tutor=width([it.tutor(p) for p in items],1440,t),
                             audit=width([extract.prompt(p,True) for p in items],caps['tutor']+1440))
            for k,v in w.items():
                model=TR if k=='tutor' else Q
                high[model]=max(high[model],v)
                assert v+caps[k]<=min(16384,json.loads((ROOT/'models'/model/'config.json').read_bytes())['max_position_embeddings'])
            blocks.append(dict(ix=ix,**w))
        layout[name]=blocks
    layout['worst']=high
    return layout

def main():
    import natural
    assert OUT==ROOT/'option1-runs/stage1_wave1_v3b' and not os.getenv('CUDA_VISIBLE_DEVICES') and __debug__
    assert not (OUT/'submission').exists() and not (OUT/'frozen.sha256').exists()
    files,meta=design()
    pairs,rows,keys,split=natural.build()
    files.update({'public/interface.json':pairs,'public/grounded.json':rows,'sealed/grounded.json':keys})
    layout=layouts(files)
    files['public/layout.json']=layout
    for name,data in files.items():save(name,data)
    meta['admission_pin']=digest([meta['dev'],split['admission_sha256'],split['key_sha256']])
    save('summary/design.json',meta);save('summary/splits.json',split);save('summary/layout.json',layout)
    print(wire(meta),wire(layout['worst']),wire(layout['caps']))
if __name__=='__main__':main()

