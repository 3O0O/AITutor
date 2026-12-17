"""Build private contracts and blind rosters once, with a public-only inference projection."""
from common import *
import controller as ctl, interface as it
import random
from collections import Counter
import oracle
import math

def prepare():
    # Sampling and packet order do not depend on oracle content, scores or search.
    ids=list(range(120))
    audit=random.Random(42).sample(ids,32)
    random.Random('42|audit-order').shuffle(audit)
    rng=random.Random('42|sides')
    blind=dict(families=audit,mech_sides=[rng.randrange(2) for i in audit],
               interface_order=random.Random('42|interface-order').sample(range(64),64),
               interface_sides=[rng.randrange(2) for i in range(64)])
    save('sealed/blind.json',blind)
    families=oracle.build()
    assert Counter(f['kind'] for f in families)=={'applicability':60,'agency':60}
    originals=[f['variants']['original']['public'] for f in families]
    mask,scores=ctl.mask(originals)
    assert len(mask)<=30 and all(scores[i]>0 for i in mask)
    rows=[(i,v) for i in ids for v in VAR]
    random.Random('42|rows').shuffle(rows)
    pub=[]; private=[]; trigger=[]
    for j,(i,v) in enumerate(rows):
        f=families[i]
        r=f['variants'][v]
        pub.append(ctl.validate(r['public']))
        private.append(dict(family=i,variant=v,kind=f['kind'],truth=r['truth']))
        if i in mask:trigger.append(j)
    assert len({digest(p) for p in pub})==360
    assert len(trigger)==3*len(mask)
    assert len({digest(x['problem']) for x in originals})==120
    save('sealed/contracts.json',private)
    save('sealed/trigger.json',dict(scores=scores,mask=mask))
    save('public/mechanism.json',pub)
    save('public/schedule.json',trigger)
    save('summary/design.json',dict(seed=42,families=120,mixture=dict(Counter(r['kind'] for r in families)),
        trigger_count=len(mask),positive=sum(s>0 for s in scores),histogram=dict(Counter(scores)),triggered=len(trigger),
        contract_sha256=digest(private),inputs_sha256=digest(pub),audit_sha256=digest(blind),
        trigger_sha256=digest(trigger),sample=32,logical=1440))
    return pub,trigger

def widths(pub,trigger,pairs):
    from engine import tokenizer, encode, Grammar, make_batch, transformers, torch
    assert transformers.__version__=='4.51.3' and torch.__version__=='2.6.0+cu124'
    q,tr=tokenizer(Q),tokenizer(TR)
    def length(tok,prompt):return len(encode(tok,prompt))
    def width(tok,prompts,extra=0):
        lengths=[length(tok,p) for p in prompts]
        return math.ceil((max(lengths)+extra)/64)*64
    batches=[]
    for ix in chunks(list(range(360))):
        cases=[pub[i] for i in ix]
        for reply in (False,True):Grammar(q,[ctl.slots(x,reply) for x in cases],64)
        Grammar(q,[ctl.slots(x,True,True) for x in cases],64)
        prompts=[ctl.request(x,l) for x in cases for l in (True,False)]
        b=dict(ix=ix,plan=width(q,prompts),draft=width(q,[ctl.draft_prompt(x) for x in cases]),
               render=width(q,[ctl.render_prompt(x,'','',l) for x in cases for l in (True,False)],320))
        for l in (True,False):make_batch(q,[ctl.request(x,l) for x in cases],b['plan'])
        batches.append(b)
    alt=width(q,[ctl.request(pub[i],True) for i in trigger],160) if trigger else None
    sim=width(q,[ctl.simulate(pub[i]) for i in trigger],96) if trigger else None
    assess=width(q,[ctl.assess(pub[i],'') for i in trigger],96) if trigger else None
    ib=[]
    for ix in chunks(list(range(len(pairs)))):
        ps=[pairs[j] for j in ix]
        # Fixed grids include bounded extraction, the longest visible event and a full draft.
        max_event=max(len(q.encode(t['content'])) for p in ps for t in p['turns'])
        extra=math.ceil(1.5*max_event)+1024
        ib.append(dict(ix=ix,extract=width(q,[it.extract(p) for p in ps]),
            tutor=width(tr,[it.tutor(p) for p in ps],extra),
            audit=width(q,[it.extract(p) for p in ps],extra+2304)))
    layout=dict(batch=16,mechanism=batches,interface=ib,sim=sim,assess=assess,alt=alt,
        caps=dict(plan=64,render=64,draft=192,sim=64,assess=4,alt=64,extract=384,tutor=2048,audit=4),
        padding='left',seed=42,kernel='sdpa',sampling='greedy',dtype='BF16',stops=[151645,151643],
        search_layout='schedule order, blocks of 16, three identical layouts, selected alternatives compacted in schedule order at maximum paired width',
        retry='at most once, compact flagged slots in original block order, retain block width')
    for block in batches+ib:
        assert max(v+layout['caps'][k] for k,v in block.items() if k!='ix')<=16384
    save('public/layout.json',layout)
    save('summary/layout.json',dict(sha256=digest(layout),models={
        name:dict(chat_template_sha256=digest(t.chat_template),pad=t.pad_token_id,eos=t.eos_token_id)
        for name,t in [(Q,q),(TR,tr)]},torch=torch.__version__,transformers=transformers.__version__,
        package=transformers.__file__,max_width={k:max([b[k] for b in batches+ib if k in b],default=layout.get(k)) for k in layout['caps']},
        caps=layout['caps'],batch=16,mech_batches=len(batches),interface_batches=len(ib),
        layout_policy=layout['retry']))
    print('Layout and token grammars validated',read('summary/layout.json'))

if __name__=='__main__':
    assert not os. environ.get('CUDA_VISIBLE_DEVICES')
    pub,trigger=prepare()
    pairs=read('public/interface.json')
    assert len(pairs)==64
    widths(pub,trigger,pairs)
