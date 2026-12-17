"""Public fact revision. One treatment switch, no task specific labels."""
from common import *
import extract
from copy import deepcopy

def view(obs,mode):
    if mode not in ('L0','D0','no_support','no_correction'):raise ValueError(mode)
    bank=deepcopy(obs)
    fields={'D0':['support','corrects'],'L0':[],'no_support':['support'],'no_correction':['corrects']}[mode]
    for row in bank['facts']:
        for k in fields:row.pop(k,None)
        if fields:row['uncertain']=[x for x in row['uncertain'] if x not in fields]
        if mode=='D0':row.pop('uncertain',None)
    return bank

def revise(bank):
    facts=bank['facts']
    lookup={r['id']:r for r in facts}
    retired={e for r in facts for e in r.get('corrects',[])}
    def trace(r):
        paths=[trace(lookup[e]) for e in r.get('support',[])]
        root=paths[0][1] if paths else r['id']
        if r['id'] in retired or r['scope']!='same':return 'unproven',r['id']
        if r['condition']=='covers' and r['validity']=='refuted':return 'error',r['id']
        for label in ['error','changed','unproven']:
            for status,source in paths:
                if status==label:return status,source
        if r['condition']=='changed':return 'changed',r['id']
        if (r['condition']!='covers' or r['validity']!='supported' or r['origin']!='learner'
                 or r.get('uncertain') or r['role']=='stall'):return 'unproven',root
        return 'independent',root
    outputs=[]
    for step in bank['steps']:
        name=step['name']
        pool=[f for f in facts if f['step']==name and f['scope']=='same' and f['id'] not in retired]
        results=[e for e in pool if e['role']=='result']
        most=results or pool
        covered=[e for e in most if e['condition']=='covers']
        candidates=covered or most
        if not candidates:
            outputs.append(dict(step=name,status='unproven',stall=False,evidence=None,source=None))
            continue
        last=candidates[-1]
        status,src=trace(last)
        # Without relation fields, latest in-scope evidence updates a step.
        # With them, distinct uncorrected contradictions continue to block.
        if 'corrects' in last:
            active=[r for r in pool if r['condition']=='covers' and r['validity']=='refuted']
            if active:
                status='error';src=active[-1]['id']
                if active[-1]['role']=='result':last=active[-1]
        if status=='unproven':
            independent=[r for r in candidates if r['role']=='result' and trace(r)[0]=='independent']
            if independent:
                last=independent[-1];status,src=trace(last)
        stalled=any(e['role']=='stall' for e in pool)
        if stalled and status=='unproven' and not results:
            last=next(e for e in reversed(pool) if e['role']=='stall')
            src=last['id']
        outputs.append(dict(step=name,evidence=last['id'],source=src,status=status,stall=stalled))
    return outputs

def policy(rows):
    if not rows:return None
    block=next((e for e in rows if e['status']!='independent'),rows[0])
    peer=next((e for e in rows if e['step']!=block['step'] and e['status']=='independent'),{})
    move={'error':'Repair','changed':'Contrast','unproven':'Enable' if block['stall'] else 'Elicit',
          'independent':'Recognize'}[block['status']]
    return dict(move=move,focus=block['step'],evidence=block['evidence'],source=block['source'],
                sibling=peer.get('step'),keep=peer.get('evidence'))

def decide(p,obs,mode):
    if not obs:return None
    if obs['prefix']!=digest(prose(extract.public(p))):raise ValueError('wrong prefix')
    bank=view(obs,mode)
    return policy(revise(bank))
def formal(plan):
    return bool(plan and all(plan.get(k) for k in ('focus','move','evidence','source','sibling','keep')))
def raw_prompt(p):
    return chat("""Reason privately from this public transcript. Identify main operation noun and secondary one. Decide whether the learner demonstrated the required method without indispensable help, including intermediate premises. Check corrections, local arithmetic, scope and condition. Repair active errors, Contrast a different condition, Elicit unsupported work, Enable a stalled attempt, Recognize independent work. Preserve independent sibling evidence. Think concisely and finish within 220 tokens. Never calculate the target.""",prose(p))
def raw_decision(p,notes):
    return chat("""Give one decision: Move focus terminal source sibling independent. Use literal task nouns and E numbers for turns. Terminal is the last relevant completed demonstration, source the indispensable initial calculation (itself if direct), independent the other task's independent demonstration. Repair an active false premise, Contrast a changed rule, Enable a stall, Elicit missing work, Recognize independent work.""",prose(p)+'\nNotes\n'+notes)
def plan_schema(p):
    n=extract.vocab(p);e=extract.ids(p)
    return [MOVES,n,e,e,n,e]
def parse_plan(text):
    parts=text.split(' ')
    if len(parts)!=6:return None
    return dict(zip(('move','focus','evidence','source','sibling','keep'),parts))

def question(plan):
    name=plan['focus']
    wording={'Repair':'Which premise is wrong, and how would you correct',
             'Contrast':'Which operation must change for the required plan in',
             'Elicit':'How would you derive the starting amount independently for',
             'Recognize':'Your reasoning is supported. How will you advance'}
    if plan['move']=='Enable':
        return f'For a different batch, a base of 6 plus an allowance of 2 gives 6+2=8. How would you start {name}?'
    return wording[plan['move']]+' '+name+'?'
def draft_prompt(p):
    return chat('Write a short tutoring question grounded in this exchange. No example or answer. Use at most 50 words.',prose(p))
def render_prompt(p,locked,draft,retry=False):
    return chat('Give a restricted public tutor reply preserving only demonstrated work. Follow the frozen decision exactly. Use Keep sibling E#. Move focus E# from E#. Then the specified question. Discard any conflicting draft.'+
          (' The prior rendering conflicted with the decision. Recheck each citation.' if retry else ''),
          prose(p)+'\nImmutable decision\n'+wire(locked)+'\nQuestion\n'+question(locked)+'\nUntrusted draft\n'+draft)
def render_schema(p,locked):
    names=extract.vocab(p);ev=extract.ids(p)
    return [['Keep'],names,[e+'.' for e in ev],MOVES,names,ev,['from'],[e+'.' for e in ev],[question(locked)]]
def ideal(x):
    if not formal(x):return ''
    return f"Keep {x['sibling']} {x['keep']}. {x['move']} {x['focus']} {x['evidence']} from {x['source']}. "+question(x)

