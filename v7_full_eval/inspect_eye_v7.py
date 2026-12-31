"""Verify completed behavioural runs from the durable ledger. No network calls."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from eye_v7 import ROOT, OUT, panel, pin, save
from protocol_v7 import LOCKED, CORE, LLAMA, QWEN, THINKING
from wal_v7 import _unpack
from dag_cache_v7 import digest, request_key
from grading_v7 import grade_draw
from v4_multiturn.client import parse_response
from v4_multiturn.storage import seed_for
from policies_v7 import POLICIES

REPORT=ROOT/'private/reports'

def read():
    physical={}
    logical={}
    errors=[]
    for line in (OUT/'wal.jsonl').open('rb'):
        if not line.endswith(b'\n'):
            break
        r=_unpack(line)
        if r['kind']=='logical':
            ref=physical[r['key']]
            assert ref['prefix']==r['prefix'] and ref['tokens']==r['tokens']
            assert r['logical_id'] not in logical
            logical[r['logical_id']]=r
        elif r['kind']=='physical':
            assert r['key'] not in physical
            physical[r['key']]=r
        else:
            errors.append(r)
    return physical,list(logical.values()),errors

def verify(records, physical, logical, errors):
    stats=Counter()
    shared=defaultdict(dict)
    review={}
    attempts=defaultdict(list)
    first_prefixes=defaultdict(set)
    for r in physical.values():
        x=r['payload']
        student=r['role'] in ('student','post_test')
        role='student' if student else 'tutor' if r['role']=='draft' else 'analyzer'
        assert request_key(role,x,r['prefix'])==r['key']
        assert x['seed']==seed_for(0,r['family'],r['track'],r['turn'],r['role'],r['slot'],r['attempt'])
        assert x['model']==(LLAMA if student else r['tutor'] if role=='tutor' else QWEN)
        assert x['max_tokens']==(3072 if student else 10240)
        if r['role'] in THINKING:
            budget = THINKING[r['role']]
            if r['role']=='router' and r['slot'].endswith(':1'):
                budget=None
            assert x.get('thinking_token_budget')==budget
        ids=r['response']['prompt_token_ids']
        assert digest(ids)==r['prompt_ids_sha256'] and len(ids)==r['usage']['prompt_tokens']
        stats['prompt_ids_checked']+=1
        stats['http_tokenizer']+=r['tokenizer']=='http'
        out=r['response']['choices'][0]
        assert len(out['token_ids'])==r['usage']['completion_tokens']
        stats['output_ids_checked']+=1
        stats['input_over_6144']+=not student and len(ids)>6144
        stats['length']+=r['finish_reason']=='length'
        stats['reasoning_over_budget']+=int(bool(x.get('thinking_token_budget')) and
            (r['usage'].get('completion_tokens_details') or {}).get('reasoning_tokens',0)>x['thinking_token_budget'])
        if student:
            assert x['temperature']==.6
            token=(r['family'],r['prefix'],r['role'],r['slot'],r['turn'])
            attempts[token].append(r)
    stats['transport_errors']=len(errors)
    for draws in attempts.values():
        draws.sort(key=lambda r:r['attempt'])
        assert [r['attempt'] for r in draws]==list(range(len(draws))) and len(draws)<=3
        assert all(r['error'] for r in draws[:-1])
        stats['student_unique_slots']+=1
        stats['student_initial_length']+=draws[0]['finish_reason']=='length'
        stats['student_attempts']+=len(draws)
        stats['student_exhausted']+=bool(draws[-1]['error'])
    for item in logical:
        if item['role']=='student' and item['turn']==0 or item['slot'].startswith('cold:'):
            first_prefixes[(item['family'],item['slot'],item['attempt'])].add(item['key'])
        if item['role'] in ('draft','gate','pass1') and (item['turn']==1 or item['track']=='B'):
            ident=(item['track'],item['family'],item['prefix'],item['role'],item['slot'])
            shared[ident][item['policy']]=item['key']
    assert all(len(keys)==1 for keys in first_prefixes.values())
    stats['shared_open_cold_unique']=len(first_prefixes)
    for group,policies in [('unguided',('Vanilla_Bo5','Generic_Selector','Selector_Only')),
                           ('guided',('V6_1_Uniform','Collapsed_Boundary'))]:
        for (track,family,prefix,role,slot),keys in shared.items():
            if group=='unguided' and role=='pass1':
                continue
            if all(m in keys for m in policies):
                assert len({keys[m] for m in policies})==1
                stats[f'{track}_{group}_{role}']+=1
    for (track,i,tutor,policy,item),row in zip(panel(),records):
        assert (track,tutor,policy)==(row['track'],row['tutor'],row['policy'])
        stats[track]+=1
        public=row['dialogue']
        for n,d in enumerate(row['decisions']):
            tr=d['trace']
            prefix=public[:2*n+1] if track=='A' else public
            if d['stop']:
                assert tr['stop_verify']['verdict']=='confirmed' and not d['text']
            elif track=='A':
                assert public[n*2+1]==dict(role='tutor',content=d['text'])
            stats['safe_fallback']+=d['action']=='SAFE'
            stats['decisions']+=1
            stats['stop_proposals']+='stop_verify' in tr
            for req in tr['requests']:
                source=physical[req['key']]
                assert source['prefix']==digest([track,row['family'],prefix])
                if 'content' in req:
                    assert req['content']==source['public_text']
                if 'validation_error' in req:
                    stats['logical_validation_errors']+=1
        if track=='B':
            assert len(row['decisions'])==1 and public==item['online_context']['dialogue_prefix']
            continue
        stats[row['termination']]+=1
        if row['termination']=='turn_cap':
            assert len(public)==21 and not row['decisions'][-1]['stop']
        else:
            assert row['decisions'][-1]['stop']
        assert public[-1]['role']=='student'
        for j,s in enumerate(row['students']):
            ref=physical[s['key']]
            assert ref['prefix']==digest([track,row['family'],public[:2*j]])
            assert public[j*2]==dict(role='student',content=ref['public_text'])
        assert {k:g['k'] for k,g in row['transfer'].items()}==LOCKED.counts(i==0)
        for kind,g in row['transfer'].items():
            for sample in g['draws']:
                ref=physical[sample['key']]
                assert ref['prefix']==digest([track,row['family'],[] if kind=='cold' else public])
                if not sample.get('exhausted'):
                    assert sample['text']==ref['public_text']
                    grade=grade_draw(sample['text'],item['transfer_answer'],ref['finish_reason'])
                    assert grade.items()<=sample.items()
                    if grade['needs_blind_audit']:
                        review[sample['key']]=dict(packet=digest(['blind',sample['key']]),
                            problem=row['transfer_problem'],response=sample['text'])
    stats['unparsed_unique_stops']=len(review)
    (ROOT/'private').mkdir(exist_ok=True)
    with (ROOT/'private/eye_review.jsonl').open('w') as f:
        for key in sorted(review):
            print(json.dumps(review[key],ensure_ascii=False),file=f)
    return stats

def report():
    jobs=pin()
    physical,logical,errors=read()
    records=[json.loads((OUT/f'{t}{i}-{m}.json').read_text()) for t,i,u,m,x in jobs]
    summary=json.loads((OUT/'summary.json').read_text())
    assert not summary['failed']
    assert summary['physical_calls']==len(physical) and summary['logical_calls']==len(logical)
    assert summary['logical_tokens']==sum(r['tokens'] for r in logical)
    assert summary['physical_tokens']==sum(r['tokens'] for r in physical.values())
    assert {r['policy'] for r in records}==set(POLICIES)
    checks=verify(records,physical,logical,errors)
    save(REPORT/'eye_checks.json',dict(verification=checks,summary=summary))
    path=REPORT/'gate3_live_eye_transcripts.md'
    with path.open('w',encoding='utf8') as f:
        def write(line):
            print(line,file=f)
        def block(s,lang='text'):
            fence='`'*max(5,max((len(x) for x in __import__('re').findall(r'`+',s)),default=0)+1)
            write('\n'+fence+lang+'\n'+s+'\n'+fence+'\n')
        write('# Gate 3 · 开发样例的原始对话与决策')
        write('\n[开发样例核验、失败案例与建议](behavioral_review.md) · [计数及逐方法成本](eye_checks.json)\n')
        write('\n保密工作记录。在线评审由 Qwen 执行。没有向导师或学生传递答案、里程碑或离线判词。原始请求、返回值、分词编号与失败尝试逐项保存在 runs/dev/eye/wal.jsonl。以下逐字展示公开对话、控制器决策和在线评审输出，同一物理请求的文本在附录仅出现一次。评审给出的理由不等同于独立离线盲评。')
        block(json.dumps(dict(verification=checks,accounting=summary),ensure_ascii=False,indent=2),'json')
        for row in records:
            write(f"## {row['track']} · {row['family']} · {row['tutor']} · {row['policy']}")
            block(row['problem'])
            for i,m in enumerate(row['dialogue']):
                write(f"### {i+1} · {m['role']}")
                block(m['content'])
            if row['track']=='B':
                write('### Proposed reply')
                block(row['decisions'][0]['text'])
            write('### '+row['termination'])
            for i,d in enumerate(row['decisions']):
                write(f"#### Decision {i+1} · {d['action']}")
                block(json.dumps(d,ensure_ascii=False,indent=2),'json')
            if row['track']=='A':
                write('### Transfer')
                block(row['transfer_problem'])
                for name,g in row['transfer'].items():
                    write(f"#### {name} · {g['hits']} / {g['k']}")
                    for d in g['draws']:
                        write(f"- {d['index']} · [response](#k{d['key']}) · {d['finish_reason']} · {d['extracted']!r} · {d['correct']}")
        write('## Raw responses · physical calls')
        for key,r in physical.items():
            write('### k'+key)
            write(f"\n{r['role']} · {r['family']} · {r['slot']} · {r['finish_reason']} · {r['error']}")
            m=r['response']['choices'][0]['message']
            block(m.get('content') or '')
    print(checks,path.stat().st_size)

def status():
    physical,logical,errors=read()
    print(len(physical),len(logical),len(errors),Counter((r['role'],r['error']) for r in physical.values()))
    print('Highest turn',max([0]+[r['turn'] for r in logical if r['track']=='A']))
    for path in sorted(OUT.glob('[AB]*.json')):
        row=json.loads(path.read_text())
        d=row['decisions'][-1]
        print(path.name,len(row['decisions']),d['action'],repr(d['text']),d['trace']['reason'])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--progress',action='store_true')
    status() if parser.parse_args().progress else report()
