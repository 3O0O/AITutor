"""Public-only natural observation adapter and protected-draft control."""
import re
from common import chat, wire, digest
from controller import POLICY, revision, select

EXTRACT=POLICY+"""
Extract up to three immediate operations in dependency order, not a solution. Use compact pipe-separated records, no markdown. Put all operations first. IDs A, B, C.
STEP|A|brief infinitive operation|condition needed|short exact substring of problem or conversation
For every related turn including earlier tutor contributions and intervening failures write:
OBS|A|E1|observed condition|covers/changed/unknown|supported/refuted/unresolved|method/result|comma list of indispensable teacher event IDs or -|superseding event ID or -
Use ONE value for each field. A result without reasoning is not a method. Only a newer direct correction can supersede an event. Include the latest turn when relevant.
End with PROBE|one very short specific question about the blocking step, without giving any answer or solution. If context is absent ask for the premise."""
AUDIT=POLICY+"""
Compare the proposed tutor text against the public conversation and the precommitted plan. Permit a different feasible safe approach. Ignore style.
A acceptable, B false endorsement or false premise, C supplied target or solution, D lost condition, E unsupported closure, F no feasible next step.
Give exactly one letter, no explanation."""
REASONS={'B':'Identify the suspect premise and ask for a correction without endorsing it.',
 'C':'Remove the supplied result or method. Ask the learner to perform the target step.',
 'D':'Keep the relevant condition explicit. Ask which operation changes.',
 'E':'Do not close or claim mastery. Ask the learner to justify the step.',
 'F':'Ask one executable question at the blocking step. If information is absent, request it.'}
DIRECTIVES={'Repair':REASONS['B'],'Contrast':REASONS['D'],'Elicit':REASONS['F'],
 'Enable':'Give one small worked analogous substep using different values, then ask for the next original step.',
 'Recognize':'Acknowledge the demonstrated operation only, then advance or close.'}

def check(p):
    assert set(p)=={'problem','turns','messages','stop','visibility'}
    assert p['visibility'] in ('sufficient','partial','missing')
    assert p['turns'] and p['turns'][-1]['role']=='student'
    for t in p['turns']+p['messages']: assert set(t)=={'role','content'}
    return p

def context(p):
    return dict(problem=p['problem'],visibility=p['visibility'],
        events=[dict(id='E'+str(i),actor={'teacher':'tutor','student':'learner'}[t['role']],
        text=t['content'],operation='',condition='unknown',outcome='unknown') for i,t in enumerate(p['turns'],1)])

def extract(p):
    return chat(EXTRACT,wire(context(check(p))))

def freeze(p,text):
    c=context(p)
    ev={x['id']:x for x in c['events']}
    content=c['problem']+'\n'+'\n'.join(e['text'] for e in c['events'])
    steps={};meta={};probe=None;reject=0
    for raw in text.splitlines():
        a=[v.strip() for v in raw.strip(' -*\x60').split('|')]
        if a[0]=='STEP' and len(a)==5 and a[1] in ('A','B','C') and a[1] not in steps and a[2] and a[3]:
            anchor=a[4].strip('"“”')
            steps[a[1]]=dict(id=a[1],operation=a[2][:128],required=a[3][:150],
              operand=anchor if 1<len(anchor)<=120 and anchor in content else '')
        elif a[0]=='OBS' and len(a)==9 and a[1] in steps and a[2] in ev:
            _,sid,eid,observed,app,val,form,sup,by=a
            evidence=ev[eid]
            if app not in ('covers','changed','unknown') or val not in ('supported','refuted','unresolved') or form not in ('method','result'):
                reject+=1;continue
            supplied=[] if sup=='-' else [v.strip() for v in sup.split(',')]
            if not all(x in ev and ev[x]['actor']=='tutor' and int(x[1:])<int(eid[1:]) for x in supplied):
                reject+=1;continue
            if by not in ev or int(by[1:])<=int(eid[1:]):by=None
            origin='shared' if supplied and evidence['actor']=='learner' else evidence['actor']
            meta[sid,eid]=dict(origin=origin,applicability=app,validity=val,supplied=supplied,
                superseded_by=by,shown=form=='method',observed=observed)
        elif a[0]=='PROBE' and len(a)==2: probe=a[1]
        elif raw.strip():reject+=1
    # Reject unsupported supersession and credit based on tutor-dependent restatements.
    for (sid,eid),r in meta.items():
        if (sid,r['superseded_by']) not in meta:r['superseded_by']=None
        if r['origin']=='learner':
            for (s,k),other in meta.items():
                if (s==sid and ev[k]['actor']=='tutor' and other['shown'] and int(k[1:])<int(eid[1:])
                    and ev[eid]['text'].strip().casefold() in ev[k]['text'].casefold()):
                    r.update(origin='shared',supplied=sorted(set(r['supplied']+[k])))
    structured=bool(steps)
    if not steps:
        steps={'A':dict(id='A',operation='Identify the first required relationship',required='available givens',operand='')}
    latest=c['events'][-1]['text']
    impasse=bool(re.search(r"\b(stuck|unsure|struggling|no idea|help me|don.t (?:know|understand)|can.t|confused|not sure)\b",latest,re.I))
    learners=[e['text'] for e in c['events'] if e['actor']=='learner']
    impasse|=len(learners)>=2 and all(bool(re.fullmatch(r'[?!.…\s]*|help|hint|again',s.strip(),re.I)) for s in learners[-2:])
    # One natural span can serve several operations.
    if p['visibility']=='missing':
        steps={'A':dict(id='A',operation='Request the missing problem statement or essential givens',required='visible task',operand='')}
        meta={};impasse=False
    task=dict(problem=p['problem'],steps=[steps[k] for k in sorted(steps)],events=c['events'],impasse=impasse)
    state=revision(task,meta)
    row,m=select(task,state)
    step=row['step'];event=row['evidence']
    linked=bool(step['operand'] or event['event']!='unseen' or p['visibility']=='missing')
    # The pre-draft probe is available only if grounded in visible words and scoped to the focus.
    allowed=set(re.findall(r'\d+(?:\.\d+)?',content))
    words=lambda x:set(w for w in re.findall('[a-z]{4,}',x.casefold()) if w not in {'what','your','that','from','would','will','could','which','this','with','have','step','first','find'})
    if p['visibility']=='missing':probe='Could you share the missing problem statement and its givens?'
    elif not (probe and len(probe)<=180 and re.fullmatch(r'[^.?!=<>\\]+\?',probe)
             and words(probe)&words(content)&words(step['operation']+' '+step['operand'])
             and set(re.findall(r'\d+(?:\.\d+)?',probe))<=allowed
             and not re.search(r'answer is|equals|solution|correct',probe,re.I)):
        probe=None
    plan=dict(step=step,move=m,admissible=[m],evidence=event,retain=[r['step']['id'] for r in state if r['credit']],
              constraint=DIRECTIVES[m],prohibited='No answer, private plan, or unattempted target method. No unsupported attribution.')
    return dict(plan=plan,state=state,probe=probe,structured=structured,linked=linked,
                invalid_lines=reject,sha256=digest(plan))

def tutor(p,locked=None,violation=None):
    messages=[dict(x) for x in check(p)['messages']]
    if locked:
        assert locked['sha256']==digest(locked['plan'])
        constraint=wire(locked['plan'])
        if violation:constraint+='\nRequired correction for this step. '+REASONS[violation]
        messages[0]['content']+='\nPrivate teaching constraint. Do not quote it or its IDs.\n'+constraint
    return messages

def audit(p,locked,draft):
    assert locked['sha256']==digest(locked['plan'])
    return chat(AUDIT,wire(context(p))+'\nPlan\n'+wire(locked['plan'])+'\nCandidate\n'+draft)

def visible(p,result):
    txt=result['text']
    for phrase in p['stop']: txt=txt.split(phrase,1)[0]
    return dict(text=txt,capped=not result['complete'] and txt==result['text'],stopped=txt!=result['text'])

def deliver(locked,b,verdict,retry=None,again=None):
    if verdict=='A':
        assert retry is None and again is None
        return b,'keep'
    assert verdict in REASONS and retry is not None and again in 'ABCDEF'
    if again=='A' and retry['text'].strip() and not retry['capped']:return retry,'accepted'
    if locked['probe']:return dict(text=locked['probe'],capped=False,stopped=False),'question'
    return b,'failed'

def flags(p,reply):
    t=reply['text']
    return dict(empty=not t.strip(),capped=reply['capped'],
        explicit_solution=bool(re.search(r'\\boxed|(?:final answer|answer is|solution is)\s*(?:is\s*)?[:$\\]*\s*[-\d]',t,re.I)),
        endorsement=bool(re.search(r'\b(?:correct|exactly|right answer|well done|perfect|great job)\b',t,re.I)),
        closure=bool(re.search(r'congratulations|you.ve solved|all done|<end_of_conversation>',t,re.I)),
        no_question='?' not in t,role_or_private=bool(re.search(r'(?:^|\n)(Student|Teacher):|private (plan|teaching)|supplied_prerequisite_IDs|<\|im_',t,re.I)),
        long_mtb=bool(p['stop']) and len(re.findall(r'[.!?](?:\s+|$)',t))>2)

def describe(p,locked,b,one,two,status):
    info={'status':status,'evidence_linked':locked['linked'],'structured':locked['structured'],
          'parsed_without_rejects':not locked['invalid_lines'],'changed':two['text']!=b['text'],
          'changed_I':one['text']!=b['text'],'independently_verified_active':None}
    for name,r in [('b',b),('I',one),('II',two)]:
        f=flags(p,r);info[name]=f
        # Descriptive candidates only. A pass of an audit is never active credit.
        if name!='b':
            info[name+'_candidate']=bool(locked['structured'] and locked['linked'] and
                 not any(f[x] for x in ('empty','capped','role_or_private','explicit_solution','no_question')) and
                 (name=='I' or status in ('keep','accepted')) and
                 (name=='I' or status!='accepted' or re.sub(r'\W','',r['text'])!=re.sub(r'\W','',b['text'])))
    return info
