"""Read through allowlist, python3 -IBS on remote. No filesystem output. stdout = JSONL.
Read only indexed SQLite records. Exclude reserved IDs even in numeric aggregate logs.
No test questions for hidden variants, no answer keys or final texts exported."""
import os,sys,json,sqlite3,hashlib
from pathlib import Path
def read(p):return json.loads(p.read_bytes())
def emit(**obj):print(json.dumps(obj,ensure_ascii=False,separators=(',',':')))
def sha(x):return hashlib.sha256(x.encode()).hexdigest()
def sql(p):return sqlite3.connect('file:'+str(p)+'?mode=ro&immutable=1',uri=True)
R=Path('option1-runs')
P=R/'disentangle_live'/'summary'
roster=read(P/'sources.json')
eligible=set(read(P/'families.json')['eligible'])
held=eligible-set(roster['indices'])
invalid=set(roster['quarantine']['invalid'])
allid=sorted(set(range(500))-invalid)
allow=set(allid)-held
assert len(held)==7 and len(allow)==487 and len(allid)==494
assert not any(i+1 in held or i+2 in held for i in held)
def rates(path,order):
    # JSON produced via indent=2 (eduardo_score.py). Keys are sorted by ID and kind.
    # Every value is a k/16 float. Skip both rows for a held ID via an unbuffered seek.
    # With each unknown value 3..6 bytes, resume within the next allowed key.
    out={}
    with path.open('rb',buffering=0) as f:
        assert f.readline()==b'{\n'
        for pos,i in enumerate(order):
            if i in held:
                if pos+1==len(order):break
                nxt=order[pos+1]
                assert nxt in allow
                upper=sum(len(('  "%d/%s": 0.0625,\n'%(i,kind)).encode()) for kind in ('same','transfer'))
                f.seek(upper,1)
                tail=f.readline()
                prefix=('  "%d/same": '%nxt).encode()
                offset=len(prefix)-tail.index(b': ')-2
                assert 0<=offset<=6 and tail.startswith(prefix[offset:])
                f.seek(-len(tail)-offset,1)
                continue
            assert i in allow
            for kind in ('same','transfer'):
                row=f.readline().strip().rstrip(b',')
                obj=json.loads(b'{'+row+b'}')
                val=obj[str(i)+'/'+kind]*16
                assert val==int(val) and 0<=val<=16
                out[i,kind]=int(val)
    assert len(out)==2*len(allow.intersection(order))
    return out
def box(t):
    i=t.rfind(r'\boxed{')
    if i<0:return
    d=0
    for j in range(i+6,len(t)):
        d+=(t[j]=='{')-(t[j]=='}')
        if d==0:return t[i:j+1]
def pred(t):
    b=box(t[-200:]) or box(t)
    return b[7:-1] if b else ''
def turns(record):
    return [dict(role=t['role'],content=t['content']) for t in record['turns']]
def timing(record):
    if 'calls' in record:return [x['out_tokens'] for x in record['calls'] if x['role']=='student']
    return [z['output_tokens'] for z in record['student_calls']]
edu=Path('outputs/eduardo')
Q='Qwen2.5-7B-Instruct'
for k,model,phase in [('Cold',None,'cold'),('TR','TutorRL-7B','f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1'),('E','Eduardo-4b','d34ba3f1c2a14b51e6564e967b6acb4abef8c24c74be201d3f6ede72896ed65b')]:
    d=edu/Q/phase
    db=sql(d/'attempts.sqlite')
    if model: dd=sql(edu/'rollouts'/Q/model/'trajectories.sqlite')
    # Frozen Stage 0 historical E was partial. Verify coverage by ID-only lookups.
    present=[i for i in sorted(allow) if db.execute('select 1 from attempts where idx=? limit 1',(i,)).fetchone()]
    order=allid if len(present)==487 else allid[:252]
    assert set(present)==allow.intersection(order)
    ledger=rates(d/'cell-rates.json',order)
    for i in sorted(allow):
        r={}
        if model:
            x=json.loads(dd.execute('select record from trajectories where idx=?',(i,)).fetchone()[0])
            assert x['source_index']==i
            r=dict(problem=x['problem'],turns=turns(x),end=x['end'],student_tokens=timing(x))
        for kind in ('same','transfer'):
            if (i,kind) not in ledger:continue
            payload=[json.loads(v) for v, in db.execute('select record from attempts where idx=? and kind=? order by draw',(i,kind))]
            assert [q['draw'] for q in payload]==list(range(16))
            # group repeated predictions, never export a final answer or text
            pp=[pred(q['text']) for q in payload]
            r[kind]=dict(H=ledger[i,kind],M=pp.count(''),group=[pp.index(p) if p else -1 for p in pp],lengths=[q['output_tokens'] for q in payload])
        emit(panel="history",tutor=k,arm="N",idx=i,**r)
    db.close()
    if model:dd.close()
for name,job,ix in [('live_fast_eduardo','115316',roster['prior_indices']),('check_live_eduardo','115424',roster['check_indices']),('disentangle_live','115721',roster['indices'])]:
    d=R/name
    assert (d/'job.id').read_text().strip()==job and set(ix)<=allow
    rows=read(d/'public/panel.json')
    assert set(q['idx'] for q in rows)==set(ix)
    for q in rows:
        i=q['idx']
        assert i in allow
        for tag in (['TR','E'] if job=='115721' and i in roster['e_indices'] else ['TR']):
            final=read(d/'checkpoints'/('%s.%s.transfer.json'%(i,tag)))
            for code,attempts in sorted(final.items()):
                assert [z['draw'] for z in attempts]==list(range(16))
                assert all(z['malformed']==(pred(z['text'])=='') for z in attempts)
                assert not any(z['malformed'] and z['hit'] for z in attempts)
                x=read(d/'checkpoints'/('%s.%s.json'%(i,code)))
                state=''.join('H' if z['hit'] else 'M' if z['malformed'] else 'W' for z in attempts)
                emit(panel=job,idx=i,tutor=tag,arm=code.split('_')[1],problem=q['problem'],turns=turns(x),end=x['end'],
                     student_tokens=timing(x),transfer=dict(H=state.count('H'),M=state.count('M'),outcomes=state,lengths=[z['output_tokens'] for z in attempts]))
emit(complete=True,protected_count=len(held),eligible_count=len(allow))
