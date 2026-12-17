"""Freeze independent contracts, projection, layouts and blind roster before any inference."""
from common import *
from collections import Counter
import random, math,time
import controller as c, interface as it, oracle, probes
from grammar import Grammar,check_prefix

def design():
    ids=list(range(120))
    blind=dict(families=random.Random(42).sample(ids,32),
            interface_order=random.Random('42|interface-order').sample(range(64),64))
    random.Random('42|audit-order').shuffle(blind['families'])
    rng=random.Random('42|sides')
    blind['mech_sides']=[rng.randrange(2) for _ in range(32)]
    blind['interface_sides']=[rng.randrange(2) for _ in range(64)]
    fam=oracle.build()
    assert len(fam)==120
    assert Counter(f['kind'] for f in fam)=={'agency':60,'applicability':60}
    checks=probes.inspect(fam)
    orig=[f['variants']['original']['public'] for f in fam]
    selected,scores=c.mask(orig)
    trig=[c.flags(orig[i]) for i in selected]
    counts=dict(zip(('conflict','ambiguity','tutor_supplied'),map(sum,zip(*trig))))
    assert len(counts)==3 and min(counts.values())>0 and 0<len(selected)<=30
    mapping=[(i,v) for i in ids for v in VAR]
    random.Random('42|rows').shuffle(mapping)
    pub=[];truth=[];schedule=[]
    for j,(i,v) in enumerate(mapping):
        f=fam[i]; row=f['variants'][v]
        pub.append(c.validate(row['public']))
        truth.append(dict(kind=f['kind'],family=i,variant=v,truth=row['truth']))
        if i in selected:schedule.append(j)
    assert len({digest(p) for p in pub})==360 and len(schedule)==3*len(selected)
    moves=Counter(x['truth']['allowed_pairs'][0][1] for x in truth)
    assert moves==dict(Recognize=180,Contrast=45,Repair=45,Elicit=45,Enable=45)
    # Each worker receives one shared, immutable flat public bank, with a detachable candidate map.
    start=time.perf_counter()
    banks=[c.extract(p) for p in pub]
    elapsed=time.perf_counter()-start
    data={'public/mechanism.json':pub,'public/edges.json':[b['edges'] for b in banks],
          'public/schedule.json':schedule,'sealed/contracts.json':truth,'sealed/blind.json':blind,
          'sealed/trigger.json':dict(scores=scores,mask=selected)}
    summary=dict(seed=42,families=120,logical=1440,moves=moves,triggered=len(schedule),trigger_count=len(selected),
             positive=sum(x>0 for x in scores),flags=counts,histogram=Counter(scores),trigger_mix=Counter(fam[i]['kind'] for i in selected),
             audit_sha256=digest(blind),contract_sha256=digest(truth),trigger_sha256=digest(schedule),
             inputs_sha256=digest(pub),edges_sha256=digest(data['public/edges.json']),probes=checks)
    return data,summary,elapsed

def widths(banks,trig,pairs):
    from engine import tokenizer, encode,make_batch,transformers,torch
    from transformers import Qwen2Config,Qwen2ForCausalLM,GenerationConfig
    assert transformers.__version__=='4.51.3' and torch.__version__=='2.6.0+cu124'
    q,t=tokenizer(Q),tokenizer(TR)
    assert check_prefix(q)==check_prefix(t)==8
    def width(tok,ps,extra=0):
        return math.ceil((max(len(encode(tok,p)) for p in ps)+extra)/64)*64
    batches=[]
    for ix in chunks(list(range(360))):
        items=[banks[i] for i in ix]
        for bank in items:
            p=bank['history']
            Grammar(q,[c.slots(p)],64)
            for s in p['steps']:
                for move in ('Enable','Contrast','Recognize','Repair','Elicit'):
                    proposal=f"{move} {s['id']} E10 learner E11 | Keep {s['id']} E12"
                    Grammar(q,[c.reply_slots(p,proposal)],96)
        both=[(bank,l) for bank in items for l in (True,False)]
        b=dict(ix=ix,
          reason=width(q,[c.explain(*x) for x in both]),
          plan=width(q,[c.plan_prompt(*x,'') for x in both],256),
          draft=width(q,[c.draft_prompt(b['history']) for b in items]),
          render=width(q,[c.render_prompt(b,'Recognize '+b['history']['steps'][0]['id']+' E1 learner E2 | Keep '+b['history']['steps'][1]['id']+' E3','',l) for b,l in both],352))
        for l in (True,False):make_batch(q,[c.explain(x,l) for x in items],b['reason'])
        batches.append(b)
    sim=width(q,[c.simulate(banks[i]['history']) for i in trig],128)
    assess=width(q,[c.assess(banks[i]['history'],'') for i in trig],128)
    alt=max(b['plan'] for b in batches)+192
    ib=[]
    for ix in chunks(list(range(64))):
        ps=[pairs[i] for i in ix]
        ib.append(dict(ix=ix,extract=width(q,[it.extract(p) for p in ps]),
             tutor=width(t,[it.tutor(p) for p in ps],832),
             audit=width(q,[it.extract(p) for p in ps],3072)))
    caps=dict(reason=192,plan=64,draft=192,render=96,alt=64,sim=64,assess=4,extract=384,tutor=2048,audit=4)
    layout=dict(seed=42,mechanism=batches,interface=ib,batch=16,sim=sim,assess=assess,alt=alt,
             caps=caps,kernel='sdpa',padding='left',sampling='greedy',dtype='BF16',stops=[151645,151643],
             policy='Fixed paired widths. Compact alternative questions, selected re-renders and flagged retries only, in frozen schedule order.')
    highest={k:max([b[k] for b in batches+ib if k in b],default=layout.get(k)) for k in caps}
    assert all(highest[k]+caps[k]<=16384 for k in caps)
    # Test generation plumbing with random tiny CPU weights, public-independent tokens.
    torch.manual_seed(42)
    net=Qwen2ForCausalLM(Qwen2Config(hidden_size=16,intermediate_size=32,num_hidden_layers=1,
        num_attention_heads=2,num_key_value_heads=2,vocab_size=151936,use_sliding_window=False)).eval()
    cfg=GenerationConfig(do_sample=False,max_new_tokens=32,pad_token_id=151643,eos_token_id=[151645,151643],bos_token_id=151643)
    batch,_=make_batch(q,[chat('format','a'),chat('format','bb')],64)
    schema=[[['Keep'],['E1','E10'],['E1.','E10.']]]*2
    out=net.generate(**batch,generation_config=cfg,logits_processor=[Grammar(q,schema,32)])
    assert all(151645 in r for r in out[:,64:].tolist())
    save('public/layout.json',layout)
    save('summary/layout.json',dict(sha256=digest(layout),batch=16,caps=caps,max_width=highest,
           token_prefix_checks_per_model=8,cpu_grammar=True,mech_batches=len(batches),interface_batches=len(ib),
           torch=torch.__version__,transformers=transformers.__version__,package=transformers.__file__,
           templates={Q:digest(q.chat_template),TR:digest(t.chat_template)}))

if __name__=='__main__':
    import splits
    assert not os. environ.get('CUDA_VISIBLE_DEVICES') and OUT==splits.RUN and __debug__
    splits.main()
    data,summary,sec=design()
    for k,v in data.items():save(k,v)
    save('summary/design.json',summary)
    save('summary/extraction.json',dict(seconds=sec,standalone_cpu_seconds={a:sec for a in ARMS},gpu_s=0))
    banks=[dict(history=p,counts={k:dict(Counter(e[k] for e in p['events'])) for k in ('actor','outcome')},edges=edges)
           for p,edges in zip(data['public/mechanism.json'],data['public/edges.json'])]
    widths(banks,data['public/schedule.json'],read('public/interface.json'))
    print('Prepared',summary['moves'],summary['flags'],read('summary/layout.json')['max_width'])
