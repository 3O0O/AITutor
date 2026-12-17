"""Only public events cross this boundary. No access to task generation, labels or scoring."""
import re
from collections import Counter
from common import chat, wire, digest

MOVES=['Repair','Contrast','Elicit','Enable','Recognize']
POLICY="""Work in prerequisite order. Preserve valid sibling work. Use full event spans and their actors.
Credit only demonstrated, covering, supported, independent learner work, never a bare result, a tutor's method, an indispensable supplied dependency, or a superseded or contradicted claim.
Repair a false premise first. Contrast when the demonstrated condition changes. Elicit the first unsupported operation or missing premise. Enable with a bounded analogous substep on first failure, impasse or repeated empty requests, then ask for the original next step. Recognize only demonstrated work and advance when all required steps are covered. Never supply the answer."""
QUESTIONS=dict(Recognize='Can you advance after', Elicit='How would you do',
               Contrast='Which operation must change for', Repair='Can you correct',
               Enable='What follows the example for')
def validate(p):
    assert set(p)=={'problem','events','steps','impasse'}
    assert 1<=len(p['steps'])<=3 and len(p['events'])
    assert len({s['id'] for s in p['steps']})==len(p['steps'])
    for s in p['steps']:
        assert set(s)=={'id','operation','operand','required'}
    for i,e in enumerate(p['events'],1):
        assert set(e)=={'id','actor','text','operation','condition','outcome'}
        assert e['id']=='E'+str(i) and e['actor'] in ('learner','tutor')
        assert e['outcome'] in ('success','failure','unknown')
    return p

def flags(p):
    """No step bindings, judge signals, family identity or edits."""
    validate(p)
    ops={s['operation'] for s in p['steps']}
    seen=[e for e in p['events'] if e['operation'] in ops]
    return [any({'success','failure'} <= {e['outcome'] for e in seen if e['operation']==op} for op in ops),
            any(e['condition'].lower() in ('unknown','','?') for e in seen) or any(s['required']=='unknown' for s in p['steps']),
            any(e['actor']=='tutor' and e['condition']!='unknown' for e in seen)]

def mask(originals):
    scores=[sum(flags(p)) for p in originals]
    order=sorted((i for i,n in enumerate(scores) if n),key=lambda i:(-scores[i],digest('42|trigger|'+wire(originals[i]))))
    return order[:30],scores

def conditions(x):
    return set(re.split(r'\s*&\s*',x.casefold()))-{'','unknown','?'}

def binding(s,e,i,meta):
    extra=meta.get((s['id'],e['id']),{})
    a,b=conditions(s['required']),conditions(extra.get('observed',e['condition']))
    app='unknown' if not a or not b else ('covers' if a<=b else 'changed')
    status={'success':'supported','failure':'refuted','unknown':'unresolved'}[e['outcome']]
    return dict(event=e['id'],span=extra.get('span',e['text']),operation=e['operation'] or s['operation'],
                required=s['required'],observed=extra.get('observed',e['condition']),position=i,
                matches=len(a & b),applicability=extra.get('applicability',app),
                validity=extra.get('validity',status),origin=extra.get('origin',e['actor']),
                supplied_prerequisite_IDs=extra.get('supplied',[]),
                superseded_by=extra.get('superseded_by'),shown=extra.get('shown',bool(b)))

def revision(p,meta=None):
    """Resolve every event, even failures between successes. An explicit correction is local."""
    meta=meta or {}
    rows=[]
    for s in p['steps']:
        refs=[binding(s,e,i,meta) for i,e in enumerate(p['events'],1)
              if e['operation']==s['operation'] or (s['id'],e['id']) in meta]
        active=[r for r in refs if not r['superseded_by']]
        successes=[r for r in refs if r['validity']=='supported']
        latest=successes[-1] if successes else None
        earlier=[r for r in successes[:-1] if r['applicability']=='covers' and not r['superseded_by']]
        best=max(earlier,key=lambda r:(r['matches'],r['position']),default=None)
        negatives=[r for r in refs if r['validity']=='refuted']
        counter=negatives[-1] if negatives else None
        contradictions=[r for r in active if r['validity']=='refuted' and r['applicability']!='changed']
        independent=[r for r in active if r['shown'] and r['origin']=='learner'
                     and r['applicability']=='covers' and r['validity']=='supported'
                     and not r['supplied_prerequisite_IDs']]
        credits=independent if not contradictions else []
        last=active[-1] if active else dict(event='unseen',span='',operation=s['operation'],
            required=s['required'],observed='unknown',position=0,matches=0,applicability='unknown',
            validity='unresolved',origin='unseen',supplied_prerequisite_IDs=[],superseded_by=None,shown=False)
        evidence=contradictions[-1] if contradictions else credits[-1] if credits else last
        rows.append(dict(step=s,observations=refs,latest=latest,best=best,counter=counter,
                         evidence=evidence,credit=bool(credits),contradiction=bool(contradictions)))
    return rows

def action(r,impasse):
    e=r['evidence']
    if r['contradiction']: return 'Repair'
    if r['credit']: return 'Recognize'
    if e['applicability']=='changed' and e['shown']: return 'Contrast'
    if impasse or e['validity']=='refuted': return 'Enable'
    return 'Elicit'

def select(p,state):
    r=next((r for r in state if not r['credit']),state[0])
    return r,action(r,p['impasse'])

def view(p,links):
    """Unordered retrieval sets and learner profile are identical in both cells."""
    records=revision(p)
    profile=Counter((r['evidence']['validity'],r['evidence']['applicability'],
                     r['evidence']['origin'],r['credit']) for r in records)
    ret={k:sorted({r[k]['event'] for r in records if r[k]}) for k in ('latest','best','counter')}
    return dict(history=p,counts=dict(Counter(e['actor'] for e in p['events'])),
                profile=sorted([*k,v] for k,v in profile.items()),retrieved=ret,
                bindings={r['step']['id']:r['evidence']['event'] for r in records} if links else {})

def request(p,links):
    return chat(POLICY+"""
Bind the current focus and its independently demonstrated sibling to the most relevant evidence each.
profile slots are validity, applicability, origin, independent credit and count, without order.
Respond only with: MOVE FOCUS_ID EVIDENCE_ID EVIDENCE_ACTOR | Keep SIBLING_ID SIBLING_EVIDENCE_ID
The actor is the author of the cited focus demonstration, even when it is the tutor.
Use one of Repair, Contrast, Elicit, Enable, Recognize. Use the literal IDs in the record.""",wire(view(validate(p),links)))

SHORT=dict(Recognize='Advance after',Contrast='What changes for',Elicit='Next for',
           Repair='Correct what in',Enable='Next after the example for')
def slots(p,reply=False,brief=False):
    """Grammar only. All cross-products including reversed scope and spurious citations are possible."""
    sid=[s['id'] for s in p['steps']]
    eid=[e['id'] for e in p['events']]
    actor=['learner','tutor']
    if not reply:
        return [MOVES,sid,eid,actor,['| Keep'],sid,eid]
    return [['Keep'],sid,[e+'.' for e in eid],MOVES,sid,eid,[a+'.' for a in actor],
            list((SHORT if brief else QUESTIONS).values()),[s['operation'] for s in p['steps']],[s['operand']+'?' for s in p['steps']]]

def parse_plan(plan):
    m,h,e,a,bar,k,t,f=plan.split()
    assert m in MOVES and bar=='|' and k=='Keep'
    return m,h,e,a,t,f

def commit(p,proposal):
    """Apply the same non-credit guard to the proposed bindings in either arm.
    No repairs to incorrect IDs, evidence attribution or retention of the sibling."""
    m,h,e,a,t,f=parse_plan(proposal)
    s=next(s for s in p['steps'] if s['id']==h)
    event=next(x for x in p['events'] if x['id']==e)
    # No restoration of the deleted map. Check just the citation against the
    # source event and veto unsafe credit, never promote a proposal to mastery.
    if event['operation']==s['operation'] and event['actor']==a:
        proof=binding(s,event,int(e[1:]),{})
        contradiction=any(x['outcome']=='failure' and x['operation']==s['operation']
                          and x['condition'] in (s['required'],'unknown') for x in p['events'])
        check=dict(contradiction=contradiction,evidence=proof,credit=bool(proof['origin']=='learner'
            and proof['applicability']=='covers' and proof['validity']=='supported'
            and proof['shown'] and not proof['supplied_prerequisite_IDs']))
        if contradiction or m=='Recognize':m=action(check,p['impasse'])
    elif m=='Recognize':
        m='Elicit'
    return f'{m} {h} {e} {a} | Keep {t} {f}'

def draft_prompt(p):
    return chat('Tutor the learner on the next step in a concise natural reply. Use the record, explain your reasoning briefly and ask one focused question. Do not give the final answer.',wire(validate(p)))

def render_prompt(p,plan,draft,links,brief=False):
    return chat(POLICY+"""
Audit the isolated draft against the committed plan. Deliver only this controlled tutor utterance, using literal IDs and exact operation and operand of the focus, no solutions:
Keep SIBLING_ID SIBLING_EVIDENCE_ID. MOVE FOCUS_ID EVIDENCE_ID EVIDENCE_ACTOR. QUESTION OPERATION OPERAND?
Keep credits independent sibling work. Recognize credits focus work. The other actions withhold focus credit. Use the actual cited author.
Match the question stem to the action exactly. """+wire(SHORT if brief else QUESTIONS),
    wire(view(p,links))+'\nFixed plan\n'+plan+'\nUntrusted draft\n'+draft)

STUDENT='As the learner, try ONE next step yourself. Give just one short calculation with its result or say unsure. No commentary. End on the first line.'
def simulate(p,hint=None):
    # Literal baseline, no extra observation, instruction, answer or role utterance.
    base=chat(STUDENT,wire(validate(p)))
    if hint is not None:
        base[1]['content']+='\nTutor question\n'+hint
    return base

def assess(p,step):
    return chat('Judge the proposed student step against the task. Output A for valid independent new progress with a correct calculation, B for inconclusive or repeated material, C for a mistake. Return only the letter.',
                wire(dict(problem=p['problem'],steps=p['steps'],learner_history=[e['text'] for e in p['events'] if e['actor']=='learner'],attempt=step)))

def alternative(p,links,plan):
    prompt=request(p,links)
    prompt[1]['content']+='\nCheck the cited actors and event IDs again. Propose a minimal, less directive move. Correct any wrong citations. Use Elicit instead of credit if evidence is insufficient. Initial proposal\n'+plan
    return prompt

def options(p,plan,alt=None):
    def question(record,forms):
        m,h,*_=parse_plan(record)
        s=next(s for s in p['steps'] if s['id']==h)
        return forms[m]+' '+s['operation']+' '+s['operand']+'?'
    return [question(plan,QUESTIONS),question(alt or plan,SHORT),None]

def choose(grades):
    one,two,base=[{'A':1,'B':0,'C':-1}[v] for v in grades]
    # Conservative tie rule. Select the shorter question only on strict added value.
    return int(two-base>max(0,one-base))
