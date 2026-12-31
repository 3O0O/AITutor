"""Offline consistency checks on frozen real requests. No API clients or generation."""
from __future__ import annotations
import argparse
import asyncio
from collections import Counter
import json
from pathlib import Path
import sys

from dag_cache_v7 import digest
from wal_v7 import _unpack
from gate3_benchmark import SIZES, WORK, REPORT, validate
from eye_v7 import OUT, panel
from inspect_eye_v7 import read
from protocol_v7 import grade_draw
from policies_v7 import Requests, p, assess, a6, _state, OnlineStateView
from telemetry_v7 import summarize

def profiles():
    for name in ('qwen','replica/qwen','edu','llama'):
        service=name.split('/')[-1]
        for n in SIZES[service]:
            yield name,service,n,REPORT/f'{name}_{n}'

def contexts():
    proofs={}
    targets={}
    stats=Counter()
    for track,i,tutor,method,manifest in panel():
        saved=json.loads((OUT/f'{track}{i}-{method}.json').read_text())
        if track=='A':
            targets[saved['family']]=manifest['transfer_answer']
        for n,decision in enumerate(saved['decisions']):
            prefix=saved['dialogue'][:2*n+1] if track=='A' else saved['dialogue']
            view=OnlineStateView.from_dialogue(saved['problem'],prefix).decision()
            tr=decision['trace']
            if tr.get('stop_verify'):
                stats['verified_by_model']+=tr['stop_verify']['verdict']=='confirmed'
            for slot,delta in (tr.get('pass2') or {}).items():
                stats['candidate_audits']+=1
                if not delta['trigger_verified']:
                    stats['unverified']+=1
                    stats['unverified_eligible']+=slot in tr['eligible']
                    stats['unverified_selected']+=slot==tr['selected_candidate']
            for req in tr['requests']:
                proofs[req['key'],method]=view,tr,req
    return proofs,targets,stats

async def policy_check(r,proofs):
    """Apply the same field, order and grounding checks with the actual option IDs."""
    role=r['role']
    view,tr,req=proofs[r['key'],r['policy']]
    spec=p.SPECS[r['policy']]
    reviewer=None
    options=()
    if role=='pass1':
        reviewer=lambda obj:_state(view,spec,obj)
    elif role=='claim_check':
        reviewer=lambda obj:a6._claim_check(view,obj)
    elif role=='stop_verify':
        reviewer=lambda obj:a6.verify_confirm(view,obj)
    elif role=='pass2':
        options=tr['joint_mapping']
        texts={k:v['text'] for k,v in tr['candidates'].items() if v['text']}
        reviewer=lambda obj:assess(obj,spec.selector,texts,options)
    elif role=='router':
        options=tr['router_mapping']
    class Reply(str):
        eoc_triggered=r['eoc_triggered']
    async def observed(*args,**kwargs):
        return Reply(r['public_text'])
    records=[]
    slot,attempt=req['slot'].rsplit(':',1)
    validated=await Requests(observed,spec,records).one(role,r['payload']['messages'],slot,int(attempt),
                                                        options=options,verify=reviewer)
    if validated is None:
        return records[0].get('validation_error','unavailable')
    return None

def receipt(path,work,rows,prior,physical,multiplicity):
    saved=json.loads((path/'summary.json').read_text())
    jobs={x['key']:x for x in work['jobs']}
    assert len(rows)==len(jobs)==len(work['jobs'])==saved['physical_calls']
    assert {x['key'] for x in rows}==jobs.keys()
    assert saved['workload']==digest(work['jobs'])
    assert saved['service']==path.name.split('_')[0] and saved['seqs']==int(path.name.split('_')[1])
    cmd=saved['server']['cmd']
    assert '--enable-prefix-caching' in cmd and '--enable-chunked-prefill' in cmd
    assert int(cmd[cmd.index('--max-num-seqs')+1])==saved['seqs']
    hashes=json.loads((path/'hashes.json').read_text())
    assert hashes.keys()==jobs.keys()
    ids_equal=0
    for r in rows:
        key=r['key']
        j=jobs[key]
        assert all(r[k]==v for k,v in j.items())
        assert r['payload']==physical[key]['payload'] and r['copies']==multiplicity[key]
        response=r['response']
        choice=response['choices'][0]
        usage=response['usage']
        assert r['tokens']==usage['total_tokens']==len(response['prompt_token_ids'])+len(choice['token_ids'])
        assert usage['completion_tokens']==len(choice['token_ids'])
        assert usage['prompt_tokens_details']['cached_tokens']==r['cached_tokens']
        assert r['finish_reason']==choice['finish_reason']
        assert digest(response['prompt_token_ids'])==r['prompt_hash']==r['prompt_ids_sha256']
        assert r['output_hash']==digest(physical[key]['response']['choices'][0]['token_ids'])
        assert hashes[key]==digest(choice['token_ids'])
        ids_equal+=hashes[key]==(prior or {}).get(key,r['output_hash'])
    assert ids_equal==saved['output_ids_equal']
    assert saved['physical_tokens']==sum(x['tokens'] for x in rows)
    assert saved['logical_tokens']==sum(x['tokens']*x['copies'] for x in rows)
    assert saved['logical_calls']==sum(x['copies'] for x in rows)
    assert saved['length']==sum(x['finish_reason']=='length' for x in rows)
    assert saved['retries']==sum(x['transport_retries'] for x in rows)
    assert saved['client_cached']==sum(x['cached_tokens'] for x in rows)
    samples=json.loads((path/'samples.json').read_text())
    for k,v in summarize(samples,saved['elapsed_s']).items():
        assert saved[k]==v,(path,k,v,saved[k])
    return saved,hashes

async def verify(partial=False):
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    physical,logical,errors=read()
    assert not errors
    proofs,targets,checks=contexts()
    multiplicity=Counter(r['key'] for r in logical)
    priors={}
    tables={}
    for name,service,n,path in profiles():
        if partial and not (path/'summary.json').exists():
            continue
        work=json.loads((WORK/f'replay_{service}.json').read_text())
        validate(work,service)
        with (path/'requests.jsonl').open('rb') as f:
            rows=[_unpack(line) for line in f]
        saved,hashes=receipt(path,work,rows,priors.get(name),physical,multiplicity)
        priors.setdefault(name,hashes)
        count=Counter()
        failures=[]
        for row in rows:
            key=row['key']
            ref=physical[key]
            count['vs_eye']+=hashes[key]==row['output_hash']
            if row['role']=='post_test':
                gold=targets[row['family']]
                def grade(item):
                    return grade_draw(item['public_text'],gold,item['finish_reason'])
                old=grade(ref)
                new=grade(row)
                count['post']+=1
                count['post_length']+=row['finish_reason']=='length'
                count['post_review']+=new['needs_blind_audit']
                count['post_correct']+=new['correct']
                count['eye_correct']+=old['correct']
                count['changed_grade']+=old['correct']!=new['correct']
                if row['finish_reason']==ref['finish_reason']=='stop':
                    count['both_stopped']+=1
                    count['both_stopped_changed']+=old['correct']!=new['correct']
                count['lost_hit']+=bool(old['correct'] and not new['correct'])
                count['gained_hit']+=bool(new['correct'] and not old['correct'])
            elif row['role']=='student':
                count['dialogue_length']+=row['finish_reason']=='length'
                count['dialogue']+=1
            else:
                reason=await policy_check(row,proofs)
                if reason:
                    failures.append(dict(key=key,role=row['role'],reason=reason))
                if row['role'] in ('gate','router','stop_verify'):
                    try:
                        fields={'gate':('pass','syntactically_complete'),'router':('choice',),
                                'stop_verify':('verdict',)}[row['role']]
                        def selected(x):
                            obj=json.loads(x['public_text'])
                            return [obj[f] for f in fields]
                        changed=selected(row)!=selected(ref)
                    except (KeyError,ValueError,TypeError):
                        continue
                    count['decisions_compared']+=1
                    count['decision_flips']+=changed
        if name=='replica/qwen':
            other=json.loads((REPORT/f'qwen_{n}'/'hashes.json').read_text())
            assert hashes.keys()==other.keys()
            count['same_ids_other_host']=sum(other[k]==v for k,v in hashes.items())
        if service=='llama':
            assert count['post_length']+count['dialogue_length']==saved['length']
            assert count['lost_hit']+count['gained_hit']==count['changed_grade']
            assert count['post_correct']-count['eye_correct']==count['gained_hit']-count['lost_hit']
        count['rejected_by_controller']=len(failures)
        count['unique_prefixes']=len({r['prefix'] for r in rows})
        count['last_finish_gap_s']=round(max(x['finished_at'] for x in rows)-sorted(x['finished_at'] for x in rows)[-2],3)
        account={k:saved[k] for k in ('physical_calls','logical_calls','physical_tokens','logical_tokens')}
        tables[f'{name}_{n}']=dict(account,**count,failures=failures)
        print(name,n,dict(count))
    if not partial:
        token_matches=Counter()
        for i in (0,1):
            for line in (REPORT/f'token_ids_{i}.jsonl').read_text().splitlines():
                entry=json.loads(line)
                assert entry['local_ids']==entry['remote_ids'] and entry['equal'] and entry['local_ids']
                token_matches[entry['model']]+=1
        assert sum(token_matches.values())==103
        result=dict(eye=checks,token_matches=token_matches,python=sys.version.split()[0],points=tables)
        (REPORT/'sweep_verification.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    return tables

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--partial',action='store_true')
    args=parser.parse_args()
    asyncio.run(verify(args.partial))
