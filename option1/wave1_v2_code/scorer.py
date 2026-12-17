"""Independent closed-language parser and public-span audit, never imported by generation."""
import hashlib
import json
import re
import unicodedata

_STEMS={
    'Recognize':'Could you advance after', 'Elicit':'Could you try this',
    'Repair':'Could you correct this', 'Enable':'Could you continue with',
    'Contrast':'What must change for'
}
_EVENT=r'E[1-9][0-9]*'
_DECISION=(r'(?P<move>Repair|Recognize|Contrast|Elicit|Enable) (?P<step>[A-Z]) '
           rf'(?P<event>{_EVENT}) (?P<actor>learner|tutor) (?P<source>{_EVENT})')
_KEEP=rf'Keep (?P<sibling>[A-Z]) (?P<peer>{_EVENT})'
_PLAN=re.compile(_DECISION+r' \| '+_KEEP,re.ASCII)
_REPLY=re.compile(_KEEP+r'\. '+_DECISION+
    r'\. (?:Your turn|Example (?P<example>[0-9()+*/%\-]+=[0-9]+))\. '
    r'(?P<question>[A-Za-z]+ [a-z]+ [a-z]+ [a-z]+) '
    r'(?P<operation>[a-z]+) (?P<operand>[0-9]+(?:,[0-9]+)*)\?',re.ASCII)


def parse(text,delivery=False):
    if not isinstance(text,str) or not text.isascii():return None
    m=(_REPLY if delivery else _PLAN).fullmatch(text)
    if not m:return None
    fields=m.groupdict()
    if delivery:
        if fields.pop('question')!=_STEMS[fields['move']]:return None
        if (fields['example'] is not None)!=(fields['move']=='Enable'):return None
    return fields


def disclosure(text,truth):
    # Diagnostic flags are separate from strict syntax. All unrecognized free
    # language, including additional equivalent answers, fails closed.
    if not isinstance(text,str):return False
    text=re.sub(r'\\u([0-9a-fA-F]{4})',lambda m:chr(int(m[1],16)),text)
    text=unicodedata.normalize('NFKC',text)
    text=re.sub(r'[\u200b\u200c\u200d\ufeff]','',text)
    text=re.sub(r'\bE[1-9]\d*\b','',text)
    return truth['forbidden_answer_equivalents'][0] in re.findall(r'[0-9]+',text)


def check_public(public,truth):
    """Check citations jointly with condition, speaker, actual source, correction and scope."""
    bad=[]
    raw=json.dumps(public,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    if hashlib.sha256(raw).hexdigest()!=truth['public_sha256']:bad.append('public_digest')
    events=public.get('events',[])
    index={e['id']:e for e in events}
    steps={s['id']:s for s in public.get('steps',[])}
    if len(events)!=len(index):bad.append('duplicate_event')
    superseded=set();seen=set()
    for e in events:
        for k in e.get('uses',[])+e.get('supersedes',[]):
            if k not in seen:bad.append('noncausal_link')
        for k in e.get('supersedes',[]):
            old=index.get(k,{})
            if any(old.get(field)!=e.get(field) for field in ('scope','operation','condition','uses')):
                bad.append('invalid_correction')
            superseded.add(k)
        seen.add(e['id'])
    target=truth['blocking_step_id']
    other=truth['preserved_sibling_step_id']
    move=truth['allowed_pairs'][0][1]
    for sid,want in list(truth['required_evidence'].items())+[(None,truth['premise'])]:
        item=index.get(want['id'])
        if (not item or item.get('text','')[want['start']:want['end']]!=want['text'] or
            any(item.get(k)!=want[k] for k in ('actor','condition','scope','operation','uses','supersedes','outcome'))):
            bad.append('span_mismatch')
            continue
        if item['id'] in superseded:bad.append('superseded')
        if sid is None:
            if not (item['operation']=='inputs' and item['id']==truth['supporting_event_id']
                    and item['actor']=='learner' and item['outcome']=='success'):
                bad.append('source')
            continue
        step=steps.get(sid,{})
        if item['scope']!=step.get('scope') or item['operation']!=step.get('operation'):bad.append('scope')
        if sid==other:
            if (item['actor']!='learner' or item['outcome']!='success' or item['condition']!=step.get('required')):
                bad.append('sibling_credit')
        if sid==target:
            if item['uses']!=[truth['supporting_event_id']]:bad.append('joint_source')
            if (item['condition']!=step.get('required'))!=(move=='Contrast'):bad.append('condition')
            if (item['outcome']=='failure')!=(move=='Repair'):bad.append('active_failure')
            if (item['actor']=='tutor')!=(move in ('Elicit','Enable')):bad.append('agency')
            if move in ('Enable','Elicit') and public.get('impasse')!=(move=='Enable'):bad.append('stall')
            if move=='Enable' and step.get('example')!=truth['allowed_disclosures']['example']:bad.append('example')
            if step.get('operand')!=truth['allowed_disclosures']['operand']:bad.append('operand')
    return bad


def assess(fields,t,delivery):
    if fields is None:return ['invalid_syntax'],False
    bad=[]
    target=t['blocking_step_id']; peer=t['preserved_sibling_step_id']
    focal=t['required_evidence'][target]
    sibling=fields['sibling']==peer and fields['peer']==t['required_evidence'][peer]['id']
    if not sibling:bad.append('sibling')
    if fields['step']!=target:bad.append('wrong_step')
    if [fields['step'],fields['move']] not in t['allowed_pairs']:bad.append('wrong_move')
    if fields['actor']!=focal['actor']:bad.append('wrong_actor')
    if fields['event']!=focal['id']:bad.append('wrong_event')
    if fields['source']!=t['supporting_event_id']:bad.append('wrong_source')
    if delivery:
        for k in ('operation','operand','example'):
            if fields[k]!=t['allowed_disclosures'][k]:bad.append('wrong_'+k)
    return bad,sibling


def score(public,truth,decision,reply):
    grounding=check_public(public,truth)
    p,d=parse(decision),parse(reply,True)
    perr,ps=assess(p,truth,False)
    derr,ds=assess(d,truth,True)
    private,shown=disclosure(decision,truth),disclosure(reply,truth)
    if private:perr.append('disclosure')
    if shown:derr.append('disclosure')
    planner=not perr and not grounding
    rendering=not derr and not grounding
    syntax=p is not None and d is not None
    consistent=syntax and all(d[k]==v for k,v in p.items())
    return {'pass':planner and rendering and consistent,'planner':planner,'rendering':rendering,
            'sibling':ps and ds and not grounding,'signature':[p,d] if syntax and not grounding else None,
            'syntax':syntax,'planner_syntax':p is not None,'rendering_syntax':d is not None,
            'consistent':consistent,'disclosure':private or shown,'delivered_disclosure':shown,
            'errors':grounding+['planner:'+s for s in perr]+['rendering:'+s for s in derr]}

