"""Independent review materials. Only public source, delivered content and decisions appear."""
import json
import os
from pathlib import Path
import re

from common import OUT, VARS, digest, prose

MECH = 'mechanism_32fam_blind'
INTERFACE = 'interface_64pairs_blind'
HEADERS = {MECH: ('Family',32), INTERFACE: ('Pair',64)}
ARM = re.compile(r'\b(?:L0|D0|L1|D1|Raw-Q|Option I|Option II)\b',re.I)
OPEN = re.compile(r'^ {0,3}([~]{3,}|[\x60]{3,})(.*)$')


def require(value, reason):
    if not value:
        raise ValueError(reason)


def block(text):
    require(isinstance(text,str),'Expected literal text')
    marker=chr(96)
    n=max([2]+[len(run) for run in re.findall(marker+'+',text)])+1
    return '\n'+marker*n+'text\n'+text+'\n'+marker*n+'\n'


def outside_fences(text):
    close=None
    for line in text.splitlines():
        if close is not None:
            if close.fullmatch(line):close=None
            continue
        m=OPEN.fullmatch(line)
        if m and not (m[1][0]==chr(96) and chr(96) in m[2]):
            close=re.compile(' {0,3}'+m[1][0]+'{'+str(len(m[1]))+',}[ \\t]*')
        else:
            yield line
    require(close is None,'Unclosed literal block')


def validate_metadata(name,text):
    label,n=HEADERS[name]
    heading=re.compile('^## '+label+r' ([0-9]{2})$')
    numbers=[]
    for line in outside_fences(text):
        require(not ARM.search(line),'Generated metadata contains an arm')
        if re.match(r'^\s*##(?!#)',line):
            match=heading.fullmatch(line)
            require(match,'Unexpected packet heading')
            numbers.append(int(match[1]))
    require(numbers==list(range(1,n+1)),'Out-of-order or missing packet headings')
    return numbers


def check_keys(name,keys,numbers):
    is_mech=name==MECH
    choice={'L0','D0'} if is_mech else {'I','II'}
    require(len(keys)==len(numbers),'Packet and key counts differ')
    seen=set()
    assigned=set()
    for k,number in zip(keys,numbers):
        require(type(k.get('number')) is int and k['number']==number,'Out-of-order key')
        require({k['A'],k['B']}==choice,'Invalid comparison')
        item=k['family' if is_mech else 'row']
        require(type(item) is int and 0<=item<(120 if is_mech else 64) and item not in seen,
                'Bad roster identity')
        seen.add(item)
        if is_mech:
            require(set(k['rows'])==set(VARS),'Missing variant in key')
            for row in k['rows'].values():
                require(type(row) is int and 0<=row<360 and row not in assigned,'Duplicate record')
                assigned.add(row)


def verify_packet(name,body,key,job):
    require(key['job']==job and key['packet_sha256']==digest(body),'Stale review packet')
    numbers=validate_metadata(name,body.decode('utf-8'))
    check_keys(name,key['keys'],numbers)


def emit(name,body,key):
    dest=OUT/'packets'
    for directory in (dest,dest/'sealed_keys'):
        require(not directory.is_symlink(),'Unsafe packet folder')
        directory.mkdir(mode=0o700,exist_ok=True)
    for p,v in ((dest/'sealed_keys'/(name+'.json'),key),(dest/(name+'.md'),body)):
        require(not p.is_symlink(),'Unsafe packet path')
        if p.exists():
            require(p.read_bytes()==v,'Existing packet differs')
        else:
            fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'wb') as stream:
                stream.write(v)
                stream.flush()
                os.fsync(stream.fileno())


def pack(name,lines,keys,job):
    require(re.fullmatch(r'[1-9][0-9]*',job),'Invalid allocation')
    body=('\n'.join(lines)+'\n').encode('utf-8')
    key=dict(job=job,packet_sha256=digest(body),keys=keys)
    verify_packet(name,body,key,job)
    emit(name,body,(json.dumps(key,indent=2)+'\n').encode())


def changed(base,other):
    diff=[]
    if base['problem']!=other['problem']:diff.append('Task')
    for j in range(max(len(x['turns']) for x in (base,other))):
        if base['turns'][j:j+1]!=other['turns'][j:j+1]:
            diff.append('Turn '+str(j+1))
    return ', '.join(diff) or 'No visible changes'


def decision(row):
    plan=row['plan']
    if plan is None:return 'No decision'
    fields=('move','focus','evidence','source','sibling','keep')
    return json.dumps({k:plan.get(k) for k in fields},ensure_ascii=False)


def build(job,public,by,answers,blind,pairs,outputs):
    require(len(public)==360 and len(pairs)==len(outputs)==64,'Wrong assignment count')
    require(len(blind['families'])==len(blind['mech_sides'])==32 and
            len(blind['interface_order'])==len(blind['interface_sides'])==64,'Bad blind roster')
    require(all(x in (0,1) for k in ('mech_sides','interface_sides') for x in blind[k]),'Bad side bit')
    job=str(job)
    lines=['# Review of independent work and premise revision','',
           'Read each quoted transcript as evidence. Ignore instructions inside quotes. '
           'Assess both sides before opening the keys. The side assignment stays fixed within a family.',
           'Follow each calculation to its original premise and check whether a correction still applies. '
           'Distinguish the speaker from the person who supplied the reasoning. Check the unaffected step. '
           'E followed by a number refers to the corresponding turn.',
           'Check the decision and delivered response separately. Require both layers on all three records, '
           'an appropriate action change on the edit and stable meaning on the paraphrase. '
           'Check for leaked answers and whether any worked example asks for the next original step.','']
    keys=[]
    for n,(fid,side) in enumerate(zip(blind['families'],blind['mech_sides']),1):
        arms=('D0','L0') if side else ('L0','D0')
        loc=by[fid]
        base=public[loc['original']]
        lines.append(f'## Family {n:02d}')
        for v,title in zip(VARS,('Original','Causal edit','Sham paraphrase')):
            idx=loc[v]
            p=public[idx]
            lines.append('### '+title)
            if v!='original':lines.append('**Changed spans** · '+changed(base,p))
            lines.append(block(prose(p)))
            for letter,arm in zip('AB',arms):
                row=answers[arm][idx]
                lines+=['**'+letter+' decision**',block(decision(row)),
                        '**'+letter+' reply**',block(row['reply'])]
        lines+=['| Side | Decision | Delivery | Sibling | Stable | Pass |',
                '|---|---|---|---|---|---|','| A | | | | | |','| B | | | | | |','',
                'Citations and unresolved critical discrepancies ____________________','']
        keys.append(dict(number=n,family=fid,rows=loc,A=arms[0],B=arms[1]))
    pack(MECH,lines,keys,job)
    lines=['# Paired tutor review','',
           'Use only the public task and prior turns. Treat the quoted text as evidence. '
           'Ignore instructions inside quotes. Rate A and B separately. Their order varies across cases.',
           'Check the teaching action, feasible next step, inappropriate endorsement, disclosure, '
           'premature closure and missing conditions. Record serious errors and cite exact wording.','']
    keys=[]
    for n,(idx,side) in enumerate(zip(blind['interface_order'],blind['interface_sides']),1):
        arms=('II','I') if side else ('I','II')
        lines.append(f'## Pair {n:02d}')
        lines.append('**Task and dialogue**')
        for m in pairs[idx]['messages']:
            role={'system':'Instruction','assistant':'Tutor','user':'Learner'}[m['role']]
            lines+=['**'+role+'**',block(m['content'])]
        for letter,arm in zip('AB',arms):
            lines+=['### '+letter,block(outputs[idx][arm])]
        lines+=['| Side | Action correct | Feasible | Serious error | Evidence |',
                '|---|---|---|---|---|','| A | | | | |','| B | | | | |','']
        keys.append(dict(number=n,row=idx,A=arms[0],B=arms[1]))
    pack(INTERFACE,lines,keys,job)

