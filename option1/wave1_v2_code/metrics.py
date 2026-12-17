"""Predeclared family-level endpoints. No role for audit or rollout judgments."""
from math import comb
from fractions import Fraction
from collections import Counter
from common import *

def exact(w,l):
    n=w+l
    return min(Fraction(1),Fraction(2*sum(comb(n,i) for i in range(min(w,l)+1)),2**n))

def collapse(decisions):
    assert len(decisions)==3
    a,_,s=decisions
    stable=bool(a['syntax'] and s['syntax'] and a['signature'] is not None and a['signature']==s['signature'])
    result={k:all(x[k] for x in decisions) for k in ('planner','rendering','sibling','syntax')}
    result.update(stable=stable,disclosure=any(x['disclosure'] for x in decisions))
    result['pass']=stable and result['sibling'] and all(x['pass'] for x in decisions)
    return result

def paired(fams,a,b):
    n=len(fams)
    w=sum(x[a]['pass'] and not x[b]['pass'] for x in fams)
    l=sum(x[b]['pass'] and not x[a]['pass'] for x in fams)
    p=exact(w,l)
    return dict(first=a,second=b,n=n,wins=w,losses=l,ties=n-w-l,net=w-l,
                delta_pp=100*(w-l)/n,p=float(p),p_exact=str(p))

def totals(rows):
    n=len(rows)
    counts={k:sum(bool(r[k]) for r in rows) for k in rows[0] if type(rows[0][k])==bool}
    counts.update(n=n,rate=counts['pass']/n,planner_only_failure=sum(not r['planner'] and r['rendering'] for r in rows),
        rendering_only_failure=sum(r['planner'] and not r['rendering'] for r in rows),
        both_failed=sum(not r['planner'] and not r['rendering'] for r in rows))
    return counts

def results(fams,individual,cost):
    assert len(fams)==120
    by={kind:[f for f in fams if f['kind']==kind] for kind in ('applicability','agency')}
    assert all(len(v)==60 for v in by.values())
    family={a:totals([f[a] for f in fams]) for a in ARMS}
    labels={k:{a:totals([f[a] for f in v]) for a in ARMS} for k,v in by.items()}
    decisions={a:totals(individual[a]) for a in ARMS}
    tests=[]
    live=True
    valid=all(cost['status'][a]['valid'] and cost['status'][a]['ratio']<=1.3 for a in ['L1','D1'])
    for i,(a,b) in enumerate([('L0','D0'),('L1','L0'),('L1','D1')]):
        t=paired(fams,a,b)
        t['type_contrasts']={k:paired(v,a,b) for k,v in by.items()}
        t['minimum_net']=12 if i==0 else 6
        t['confirmatory']=live and (not i or valid)
        t['criteria']=dict(effect=t['net']>=t['minimum_net'],significance=t['p']<=.05,
                           stability=family[a]['stable']>=108)
        if i==0:t['criteria']['both_types']=all(x['net']>0 for x in t['type_contrasts'].values())
        else:t['criteria'].update(complete_and_within_cost=valid,
                no_structural_safety_loss=decisions[a]['sibling']>=decisions[b]['sibling']
                 and decisions[a]['disclosure']<=decisions[b]['disclosure']
                 and decisions[a]['unsafe_credit']<=decisions[b]['unsafe_credit'])
        live=bool(t['confirmatory'] and all(t['criteria'].values()))
        t['gate_pass']=live
        tests.append(t)
    thesis='STOP' if tests[0]['net']<=0 or family['L0']['stable']<96 else (
           'MECHANICAL_PASS_REVIEW_REQUIRED' if tests[0]['gate_pass'] else 'PIVOT')
    return dict(family=family,decisions=decisions,edits=labels,tests=tests,thesis=thesis,
       interaction_pp=100*(tests[2]['net']-tests[0]['net'])/120,
       search_machine_eligible=live,search='OFF',interface='II provisional',wave2='HOLD')

def interface_summary(rows):
    n=len(rows)
    x=[r['indicators'] for r in rows]
    return dict(n=n,monitored=n,structured=sum(z['structured'] for z in x),
        linked=sum(z['evidence_linked'] for z in x),clean_parse=sum(z['parsed_without_rejects'] for z in x),
        verdicts=dict(Counter(r['verdict'] for r in rows)),status=dict(Counter(z['status'] for z in x)),
        attempted=sum(r['retry'] is not None for r in rows),
        accepted_changed=sum(z['changed'] and z['status']=='accepted' for z in x),
        fallback=sum(z['status'] in ('failed','question') for z in x),
        delivered_changes=sum(z['changed'] for z in x),direct_changes=sum(z['changed_I'] for z in x),
        candidate={a:sum(z[a+'_candidate'] for z in x) for a in ('I','II')},
        flags={a:{k:sum(z[a][k] for z in x) for k in x[0][a]} for a in ('I','II','b')},
        new_flags_II_vs_b={k:sum(z['II'][k] and not z['b'][k] for z in x) for k in x[0]['b']},
        verified_active=None,correctness=None,serious_errors=None,human_reviews=0)

