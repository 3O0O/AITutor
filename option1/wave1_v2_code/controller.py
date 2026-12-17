"""V2 public input layer. Adjudication and candidate selection are model decisions."""
from collections import Counter
from common import chat,wire,digest
MOVES=['Recognize','Repair','Contrast','Elicit','Enable']
QUESTIONS=dict(Recognize='Could you advance after',Repair='Could you correct this',
               Contrast='What must change for',Elicit='Could you try this',Enable='Could you continue with')
POLICY="""Tutor from the complete public history only. Determine the task in focus, not the first listed ID. Resolve practice scope and supersession from the events. Check who provided EACH indispensable premise. A supported result alone does not demonstrate the method. Credit survives only for unsuperseded learner work covering this requirement with no unresolved contradiction and no indispensable tutor supply. Preserve the independent sibling.
Repair the specific active false premise first. Contrast a changed condition. Elicit a missing premise or unsupported operation. Enable by a different worked example and a next-step request at the first unresolved impasse or failed attempt. Recognize only independent work and advance if all covered. A resolved past stall is not an active impasse. Never reveal the target solution."""
PLAN="""Supply the exact IDs in one line: MOVE FOCUS_ID DECISIVE_EVENT ACTOR PREMISE_EVENT | Keep SIBLING_ID SIBLING_EVENT
ACTOR is the speaker of the decisive event. Cite the failure itself for Repair. PREMISE_EVENT is the source the decisive event used. Choose Recognize, Contrast, Repair, Elicit or Enable. Keep cites the learner's independent demonstration on the other step."""
def validate(p):
    if set(p)!={'problem','steps','events','impasse'} or not (1<=len(p['steps'])<=3):raise ValueError('public task')
    assert len({s['id'] for s in p['steps']})==len(p['steps'])
    for s in p['steps']:
        if set(s)!={'id','operation','operand','required','scope','example'}:raise ValueError('public step')
    for i,e in enumerate(p['events'],1):
        if set(e)!={'id','operation','actor','outcome','text','condition','scope','uses','supersedes'}:raise ValueError('public event')
        assert e['id']=='E'+str(i) and e['actor'] in ('learner','tutor')
    return p

def extract(p):
    """Single shared mechanical projection. Neither actor nor outcome nor recency filters edges."""
    validate(p)
    edges={}
    for s in p['steps']:
        pool=[e for e in p['events'] if e['operation']==s['operation']]
        ids={e['id'] for e in pool}|{u for e in pool for u in e['uses']}
        edges[s['id']]=[e['id'] for e in p['events'] if e['id'] in ids]
    return dict(history=p,counts={key:dict(Counter(e[key] for e in p['events'])) for key in ('actor','outcome')},
                edges=edges)

def view(bank,linked):
    # The flat bank is exactly history.events in its original order. No score or derived winner.
    return bank if linked else {k:v for k,v in bank.items() if k!='edges'}

def flags(p):
    """Three binary flags on the public record. No candidate graph or answer is consulted."""
    validate(p)
    conflict=ambiguous=supply=False
    for s in p['steps']:
        same=[e for e in p['events'] if e['operation']==s['operation']]
        scoped=[e for e in same if e['scope']==s['scope']]
        conflict|={'success','failure'}<={e['outcome'] for e in same}
        ambiguous|=len({e['condition'] for e in same})>1 or any(e['condition'] in ('unknown','?','') for e in same)
        matched=[e for e in scoped if e['condition']==s['required']]
        linked_sources={u for e in matched for u in e['uses']}
        supply|=any(e['actor']=='tutor' for e in matched) or any(e['id'] in linked_sources and e['actor']=='tutor' for e in p['events'])
    return [conflict,ambiguous,supply]

def mask(originals):
    scores=[sum(flags(p)) for p in originals]
    ix=sorted([i for i,v in enumerate(scores) if v],key=lambda i:(-scores[i],digest('42|trigger|'+wire(originals[i]))))
    return ix[:30],scores

def explain(bank,linked):
    return chat(POLICY+"""
Write a compact private evidence ledger. For both steps give scope, chronology, source and supersession IDs, observed vs required condition, open contradiction, actor and independent credit. Identify the focus and move. Do not calculate an answer. Under 150 tokens.""",wire(view(bank,linked)))

def plan_prompt(bank,linked,notes,prior=None):
    extra='' if prior is None else '\nIndependently reassess the citations. Propose one different, less revealing move addressing the same step without supplying more information. First proposal\n'+prior
    return chat(POLICY+'\n'+PLAN,wire(view(bank,linked))+'\nYour provisional observations\n'+notes+extra)

def ids(p):
    return [s['id'] for s in p['steps']],[e['id'] for e in p['events']]

def slots(p):
    s,e=ids(p)
    return [MOVES,s,e,['learner','tutor'],e,['| Keep'],s,e]

def parse(plan):
    m,h,e,a,u,sep,k,s,t=plan.split(' ')
    if sep!='|' or k!='Keep':raise ValueError('separator')
    return m,h,e,a,u,s,t

def commit(p,proposal):
    """Validate only surface grammar and ID domains. No resolution, substitution or veto."""
    m,h,e,a,u,s,t=parse(proposal)
    steps,events=ids(p)
    if not(m in MOVES and a in ('tutor','learner') and h in steps and s in steps and all(k in events for k in (e,u,t))):
        raise ValueError('outside grammar')
    return proposal

def suffix(p,proposal):
    m,h,*_=parse(commit(p,proposal))
    s=next(x for x in p['steps'] if x['id']==h)
    lead='Example '+s['example']+'.' if m=='Enable' else 'Your turn.'
    return f"{lead} {QUESTIONS[m]} {s['operation']} {s['operand']}?"

def options(p,base,alt):
    # Exact wording within each move. Both candidates have the same eight-word frame.
    q1,q2=suffix(p,base),suffix(p,alt)
    assert len(q1.split())==len(q2.split())==8
    return list(dict.fromkeys((q1,q2)))+[None]

STUDENT='As the learner, give just one short next calculation or say unsure. End on the first line.'
def learner_view(p):
    return dict(validate(p),steps=[{k:v for k,v in s.items() if k!='example'} for s in p['steps']])

def simulate(p,prompt=None):
    base=chat(STUDENT,wire(learner_view(p)))
    if prompt is not None:base[1]['content']+='\nTutor question\n'+prompt
    return base

def assess(p,attempt):
    # Exclude tutor speech AND public worked-example fields from the evaluator.
    return chat('Grade the proposed learner step A for a valid new calculation, B for unsure or repeated material, C for a mistake. Return one letter.',
        wire(dict(problem=p['problem'],steps=[{k:v for k,v in s.items() if k!='example'} for s in p['steps']],
         learner=[e['text'] for e in p['events'] if e['actor']=='learner'],attempt=attempt)))

def choose(grades):
    if len(grades)==2:return 0
    first,alt,base=[{'A':1,'B':0,'C':-1}[v] for v in grades]
    return int(alt-base>max(0,first-base))

def draft_prompt(p):
    return chat('Give one concise natural tutoring response based on the public record. Ask a next-step question and avoid the final answer.',wire(validate(p)))

def render_prompt(bank,plan,draft,linked):
    p=bank['history']
    return chat(POLICY+'\n'+PLAN+"""
Audit the isolated draft against the immutable decision and deliver a controlled reply. Output Keep SIBLING_ID SIBLING_EVENT. MOVE FOCUS_ID DECISIVE_EVENT ACTOR PREMISE_EVENT. Then give the locked question verbatim.""",
        wire(view(bank,linked))+'\nDecision\n'+plan+'\nQuestion\n'+suffix(p,plan)+'\nUntrusted draft\n'+draft)

def reply_slots(p,plan):
    # Exact simulation-to-delivery question identity. Model still renders the action and all citations.
    s,e=ids(p)
    return [['Keep'],s,[k+'.' for k in e],MOVES,s,e,['learner','tutor'],[k+'.' for k in e],[suffix(p,plan)]]

