"""Reconstruct the conditional treatment at actual historical student prefixes."""
from collections import Counter
import json
from pathlib import Path
from render_prompts_v7 import ROOT, rows, cases
import prompts_v7 as p
from protocol_v7 import THINKING, methods
from v4_multiturn.state import OnlineStateView
from v4_multiturn import prompts as base

def audit():
    triggers, first, tiers, tasks = Counter(),Counter(),Counter(),Counter()
    cases_read=Counter()
    for case in cases():
        role=case['role']
        cases_read[role]+=1
        messages=case['messages']
        assert all(m['content'] and set(m)=={'role','content'} for m in messages)
        if 'model' in case:
            packet=json.loads(messages[-1]['content'])
            assert not {'policy','seed','family_id','tutor','model','source'} & packet.keys()
            if role=='B_state':
                assert 'text' not in packet and 'candidate_id' not in packet
            if role=='A_offer':
                assert 'student_reply' not in packet
        elif case['policy'] in methods(1):
            assert case['max_tokens']==10240
            if role in THINKING:
                assert case['budget']==THINKING[role]
            if role not in ('draft',):
                packet=json.loads(messages[-1]['content'])
                assert not {'gold','answer','milestones','transfer_problem','policy','transfer_answer'} & packet.keys()
                if role in ('pass1','claim_check','stop_verify'):
                    assert set(packet)=={'problem','dialogue'}
                if case['policy'].startswith('Budget_Matched_Generic'):
                    assert not any(k in str(messages) for k in ('active_subgoal','core_milestone','missing_prerequisite'))
    hist=ROOT.parent/'v6_closed_loop/runs'
    for teacher in ('qwen','edu'):
        for row in rows(hist/f'step2_{teacher}8_bo5/results.jsonl'):
            for i,d in enumerate(row['decisions']):
                if d['stop']:
                    triggers['stop']+=1
                    continue
                v=OnlineStateView.from_dialogue(row['problem'],row['dialogue'][:2*i+1])
                state=d['guidance_state']
                primary,collapsed,selector=[p.draft(v,p.SPECS[m],'Native_1',state)
                    for m in ('V6_1_Uniform','Collapsed_Boundary','Selector_Only')]
                assert primary==collapsed
                trigger=('clarify' if state['needs_clarification'] else
                         'calculator' if state.get('verified_inequalities') else
                         'fact' if state.get('missing_prerequisite') else 'none')
                assert (trigger=='none') == (primary==selector)
                triggers[trigger]+=1
                if i==0:
                    first[trigger]+=1
                tiers[d['base_tier']]+=1
        for suffix in ('v61','bo5','vanilla_dual' if teacher=='qwen' else 'vanilla'):
            for r in rows(hist/f'step2_{teacher}8_{suffix}/call_ledger.jsonl'):
                if r.get('usage') and r['role']!='student':
                    length=r['usage']['prompt_tokens']
                    tasks['max_input']=max(tasks['max_input'],length)
                    tasks['over_6144']+=length>6144
                    tasks['physical']+=1
    return dict(cases=cases_read, historical_triggers=triggers, first=first, tiers=tiers, context=tasks)

if __name__=='__main__':
    data=json.dumps(audit(),indent=2)
    (ROOT/'private/reports/prompt_checks.json').write_text(data+'\n')
    print(data)
