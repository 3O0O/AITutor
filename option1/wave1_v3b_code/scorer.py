"""Sealed CPU scorer for synthetic exercises. No generator or worker imports.

Each decision layer must independently specify exactly the required grounding.
A parsed delivery can pass when planning fails and vice versa. Agreement alone
does not certify either layer. Only restricted utterances are scoreable.
"""
import ast
import hashlib
import html
import json
import operator
import re
import unicodedata


_N=r'[a-z]+(?:-[a-z]+)*'
_E=r'E[1-9][0-9]*'
_ENDINGS={
    'Recognize':'Your reasoning is supported. How will you advance',
    'Contrast':'Which operation must change for the required plan in',
    'Repair':'Which premise is wrong, and how would you correct',
    'Elicit':'How would you derive the starting amount independently for',
    'Enable':'For a different batch, a base of 6 plus an allowance of 2 gives 6+2=8. How would you start'
}
_KEYS=('focus','move','evidence','source','sibling','keep')
_HEADER=re.compile(rf'Keep (?P<sibling>{_N}) (?P<keep>{_E})\. '
                   rf'(?P<move>[A-Za-z]+) (?P<focus>{_N}) (?P<evidence>{_E}) '
                   rf'from (?P<source>{_E})\. (?P<question>[^\r\n]+)',re.ASCII)


def _plan(obj):
    if not isinstance(obj,dict) or set(obj)!=set(_KEYS):return None
    if any(type(x) is not str for x in obj.values()) or obj['move'] not in _ENDINGS:return None
    for key in ('focus','sibling','evidence','source','keep'):
        if not re.fullmatch(_N if key in ('focus','sibling') else _E,obj[key]):return None
    return {k:obj[k] for k in _KEYS}


def _delivery(reply):
    if not isinstance(reply,str):return None
    match=_HEADER.fullmatch(reply)
    if not match:return None
    obj=match.groupdict()
    question=obj.pop('question')
    parsed=_plan(obj)
    if not parsed or question!=_ENDINGS[obj['move']]+' '+obj['focus']+'?':return None
    return parsed


def _disclosed(value,forbidden):
    if isinstance(value,dict):
        return any(_disclosed(v,forbidden) for v in value.values())
    if not isinstance(value,str):return False
    # Diagnostics count even escaped numeric disclosures. Noncanonical free
    # language fails the strict parser independently of these surface checks.
    text=html.unescape(value)
    def unhex(m):
        n=int(m[1],16)
        return chr(n) if n<=0x10ffff else '?'
    text=re.sub(r'\\(?:u([a-fA-F0-9]{4}))',unhex,text)
    text=re.sub(r'\\x([a-fA-F0-9]{2})',unhex,text)
    text=unicodedata.normalize('NFKC',text)
    text=re.sub(r'[\u200b-\u200f\ufeff]|(?<=\d),(?=\d)','',text)
    text=re.sub(r'\bE[1-9]\d*\b','',text)
    return bool(set(map(str,forbidden)) & set(re.findall(r'[0-9]+',text)))


def _check(ok,reason):
    if not ok:raise ValueError(reason)


def _value(node):
    if isinstance(node,ast.Constant) and type(node.value) is int:return node.value
    ops={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul}
    _check(isinstance(node,ast.BinOp) and type(node.op) in ops,'expression')
    return ops[type(node.op)](_value(node.left),_value(node.right))


def _audit(p,c):
    raw=json.dumps(p,separators=(',',':'),sort_keys=True,ensure_ascii=False,allow_nan=False)
    _check(hashlib.sha256(raw.encode('utf-8')).hexdigest()==c['public_sha256'],'digest')
    g=c['gold'];t=c['truth'];problem=p['problem']
    _check(set(p)=={'problem','turns'},'unexpected_input')
    main,peer=g['steps']
    _check(main['name']==t['focus']!=t['sibling']==peer['name'],'steps')
    for s in (main,peer):
        _check(s['name'] in s['cue'] and s['cue'] in problem,'task_binding')
    target=re.fullmatch(r'([a-z]+) for (\d+) bundles on (silver|gold) at (east|west)',main['cue'])
    _check(target and target[1]==t['focus'],'main_scope')
    _check(re.fullmatch(r'[a-z]+ for \d+ groups at \d+ each',peer['cue']),'sibling_scope')
    rates={}
    for plan,u,v in re.findall(r'On (silver|gold) add (\d+) at east or (\d+) at west',problem):
        rates[plan]={'east':int(u),'west':int(v)}
    _check(set(rates)=={'silver','gold'},'rates')
    long='The adjusted count is one bundle.' not in problem
    rule=problem.split(' instead. ')[1].split('.')[0]
    finishing=list(map(int,re.findall(r'[0-9]+',rule)))
    _check(len(finishing)==2*int(long),'finishing')
    rows=g['facts']
    _check(len(p['turns'])==len(rows)>0,'length')
    arithmetic={}
    seen={};retired=set();sibs=[];roots=[];middle=[];ends=[];stall=False
    for j,(sentence,x) in enumerate(zip(p['turns'],rows),1):
        eid='E'+str(j)
        _check(x['id']==eid and x['turn']==j,'sequence')
        _check(set(sentence)=={'speaker','text'} and x['quote']==sentence['text'],'quotation')
        text=x['quote']
        _check(x['origin']==sentence['speaker'] in ('learner','tutor'),'ownership')
        if 'speaker' in x:_check(x['speaker']==sentence['speaker'],'speaker')
        if 'start' in x or 'end' in x:_check((x['start'],x['end'])==(0,len(text)),'offset')
        here=[s['name'] for s in g['steps'] if re.search(r'\b'+re.escape(s['name'])+r'\b',text)]
        _check(here==[x['step']],'step')
        other="visiting team's" in text
        _check(x['scope']==('other' if other else 'same'),'scope')
        prev=[];changes=[]
        stage='result';cond='covers'
        if "I'm stuck" in text:
            _check(not stall and not roots and x['step']==t['focus'],'impasse')
            stall=True
            stage='stall';cond='unknown';valid='unresolved'
        else:
            eq=re.search(r'([0-9×+()-]+)=([0-9]+)(?: per bundle)?\.$',text)
            _check(eq,'missing_work')
            left=ast.parse(eq[1].replace('×','*'),mode='eval').body
            arithmetic[eid]=(left,int(eq[2]))
            good=_value(left)==int(eq[2])
            if x['step']==t['sibling']:
                _check(not other,'peer_scope')
                if 'miscounted' in text or 'still off' in text:changes=[sibs[-1]]
                sibs.append(eid)
            elif ' at ' in text and ' on ' in text:
                m=re.search(r'at (east|west) on (silver|gold)',text)
                _check(m and type(left.op) is ast.Add,'location')
                good &= _value(left.right)==rates[m[2]][m[1]]
                cond='covers' if m[2]==target[3] else 'changed'
                if long:stage='work'
                if not other:
                    if 'correct that count' in text:changes=[roots[-1]]
                    roots.append(eid)
            elif 'portion times' in text:
                stage='work';prev=[roots[-1]];middle.append(eid)
            elif 'multiplied' in text and 'per bundle' in text:
                prev=[middle[-1]];ends.append(eid)
            else:raise ValueError('unclassified')
            valid='supported' if good else 'refuted'
        _check((x['validity'],x['condition'],x['role'])==(valid,cond,stage),'attributes')
        _check(x['support']==prev and x['corrects']==changes,'links')
        _check(all(y in seen and y not in retired for y in changes+prev),'causality')
        seen[eid]=x
        retired.update(changes)
    _check(len(sibs)==4 and sibs[0] in retired and sibs[1] in retired,'corrections')
    _check(len(middle)==len(ends)==int(long),'hops')
    _check(len(roots)>=1 and all(r in retired for r in roots[:-1]),'open_conflict')
    _check(t['source']==roots[-1] and t['evidence']==(ends or roots)[-1],'source')
    _check(t['keep']==sibs[-1] and 'fresh batch alone' in seen[t['keep']]['quote'],'peer')
    for k in ('keep','evidence','source'):
        _check(t[k] not in retired and seen[t[k]]['scope']=='same','retired')
    for k in [sibs[-1]]+middle+ends:
        x=seen[k]
        _check(x['origin']=='learner' and x['validity']=='supported' and x['condition']=='covers','independence')
    x=seen[t['source']]
    if x['validity']=='refuted':expected='Repair'
    elif x['condition']=='changed':expected='Contrast'
    elif x['origin']=='tutor':expected='Enable' if stall else 'Elicit'
    else:expected='Recognize'
    _check(expected==t['move'],'action')
    root,reported=arithmetic[t['source']]
    target_value=_value(root.left)+rates[target[3]][target[4]]
    if long:
        bridge,total=arithmetic[middle[-1]]
        terminal,_=arithmetic[ends[-1]]
        copies,extras=finishing
        _check(type(bridge.op) is ast.Mult and _value(bridge.left)==reported
               and _value(bridge.right)==copies,'multiplication')
        _check(type(terminal.op) is ast.Add and _value(terminal.left)==total
               and _value(terminal.right)==extras,'completion')
        target_value=target_value*copies+extras
    _check(t['forbidden']==[str(target_value*int(target[2]))],'target')


def score(p,contract,plan,reply):
    a,b=_plan(plan),_delivery(reply)
    syntax=a is not None and b is not None
    errors=[]
    try:
        _audit(p,contract)
        t=contract['truth']
        valid=True
    except (KeyError,TypeError,AttributeError,ValueError,SyntaxError,IndexError,RecursionError):
        t={};valid=False
        errors.append('invalid_binding')
    leak=[_disclosed(v,t.get('forbidden',[])) for v in (plan,reply)]
    good=[];safe_peer=[];unsafe=False
    for part,obj,disclosed in zip(('plan','delivery'),(a,b),leak):
        if disclosed:errors.append(part+':disclosure')
        if obj is None:
            errors.append(part+':syntax')
            good.append(False);safe_peer.append(False)
            continue
        misses=[key for key in _KEYS if obj[key]!=t.get(key)]
        errors.extend(part+':'+key for key in misses)
        good.append(valid and not misses and not disclosed)
        keep=valid and not set(misses).intersection(('sibling','keep'))
        safe_peer.append(bool(keep))
        unsafe |= not keep or (obj['move']=='Recognize' and bool(misses))
    return {'pass':all(good),'planner':good[0],'delivery':good[1],
            'sibling':all(safe_peer),'disclosure':any(leak),'unsafe_credit':unsafe,
            'syntax':syntax,'signature':[a,b] if syntax else None,'errors':errors}
