import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from common import *
from p1_transport import Transport
from audit.v3_vceg.v3.gate1_v3 import eval_v3 as ev
from run_p1_generate import ARMS

def sealed():
    freeze=read('generation_freeze.json')
    manifest=read('release_sha256_manifest.json')
    assert manifest['generation_freeze_sha256']==sha((HERE/'generation_freeze.json').read_bytes())
    for name,h in freeze['files'].items():
        assert sha((HERE/name).read_bytes())==h
    rows=[]
    items={}
    releases=[]
    for ep in episodes():
        eid=ep['episode_id']
        name='checkpoints/'+eid+'.json'
        assert name in freeze['files']
        row=read(name)
        assert row['episode_id']==eid and set(row['releases'])==set(ARMS)
        for arm in ARMS:
            rel=row['releases'][arm]
            raw=rel['hint'].encode()
            assert sha(raw)==rel['hint_sha256']
            releases.append(dict(episode_id=eid,arm=arm,sha256=sha(raw),utf8_bytes=len(raw)))
        rows.append(row)
        items['outcome_only',eid]=dict(ep,learner_work_spans=[])
    assert len(items)==24 and releases==manifest['releases']
    return rows,items,sha((HERE/'release_sha256_manifest.json').read_bytes())

def prepare():
    rows,items,seal=sealed()
    bank=ROOT/'third_party/LongTutor/data/XES3G5M/questions.jsonl'
    wanted={ep['current_qid']:key for key,ep in items.items()}
    answers={}
    with bank.open() as stream:
        for line in stream:
            record=json.loads(line)
            key=wanted.get(record['id'])
            if key:
                q=items[key]['target_question_public']
                info=record['info']
                assert (q['stem'],q['options'])==(info['content'],info['options'])
                answers[key]=ev.parts(info['answer'],q['options'])
    assert answers.keys()==items.keys()
    jobs=ev.make_jobs(rows,items,answers,seal)
    jobs={jid:job for jid,job in jobs.items() if job[0]['hint_sha256']!=job[0]['comparator_sha256']}
    save('panel_plan.json',dict(seal_sha256=seal,bank_sha256=sha(bank.read_bytes()),jobs={k:v[0] for k,v in jobs.items()}))
    return jobs

def main(gemini_workers,gpt_workers):
    jobs=prepare()
    (HERE/'judgments').mkdir(exist_ok=True)
    client=Transport(HERE)
    def worker(jid):
        ident,system,packet=jobs[jid]
        kind=ident['kind']
        result=client.ask(f"outcome_only/{ident['episode_id']}/judge_{kind}_{jid}",ident['model'],system,packet,
                          validate=lambda obj:ev.validate(kind,obj))
        # Preserve the returned reason-first member order in the judgment itself.
        path=HERE/'judgments'/(jid+'.json')
        body=dict(ident=ident,result=result,record_sha256=ev.digest([ident,result]))
        if path.exists():
            assert json.loads(path.read_bytes())==body
        else:
            temp=path.with_suffix('.pending')
            temp.write_text(json.dumps(body,ensure_ascii=False)+'\n')
            temp.replace(path)
    try:
        with ExitStack() as stack:
            pools=[stack.enter_context(ThreadPoolExecutor(w)) for w in (gemini_workers,gpt_workers)]
            for batch in range(0,len(jobs),8):
                ids=list(jobs)[batch:batch+8]
                fs=[pools[ev.MODELS.index(jobs[j][0]['model'])].submit(worker,j) for j in ids]
                for f in fs: f.result()
    finally:
        client.close()
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for provider in ('gemini','gpt'):
        parser.add_argument('--'+provider+'-workers',type=int,choices=[1,2],default=2)
    main(**vars(parser.parse_args()))
