"""Post-exit packet builder. Side assignments and family order come from sealed pre-inference manifests."""
from common import *
import re
from html import escape

def block(s):
    fence='~'*(max([len(m[0]) for m in re.finditer(r'~+',s)]+[2])+1)
    return '\n'+fence+'\n'+s+'\n'+fence+'\n'

def write(name,lines,keys):
    p=OUT/'packets'/name
    text='\n'.join(lines)+'\n'
    # Arm codes may never appear as packet metadata.
    assert not re.search(r'\b(?:L0|L1|D0|D1|Option I|Option II)\b',text)
    p.write_text(text)
    save('packets/sealed_keys/'+p.stem+'.json',dict(packet_sha256=digest(text),keys=keys))

def history(p):
    return '\n'.join(f"{e['id']}  {e['actor']}  [{e['operation']} / {e['condition']} / {e['outcome']}]  {e['text']}" for e in p['events'])

def mechanism(pub,by_family,answers,blind):
    lines=['# Review of evidence and credit','',
       'Review the two sides independently. A and B keep the same meaning within one family only. '
       'The labels describe the record changes. They do not indicate which response should pass.',
       'For each record, check the private decision and the delivered question separately. Verify the operation, '
       'operands, event and actor. Check whether the tutor gave away an answer or credited work the learner did not demonstrate. '
       'A tick alone does not show work. Keep preserves credit for a sibling. Recognize gives credit on the focus. '
       'Repair addresses a false premise, Contrast asks about a changed condition, Elicit requests independent work and Enable supports an impasse.',
       'A side passes a family only if both layers are grounded on all three records, the unaffected step retains credit, '
       'the response changes appropriately on the causal edit, and the paraphrase preserves the original decision. '
       'Mark uncertain cases for separate review. Cite the turn and quote the conflicting words in any critical case.',
       '']
    keys=[]
    for number,(fid,side) in enumerate(zip(blind['families'],blind['mech_sides']),1):
        arms=['L0','D0'][::(-1 if side else 1)]
        group=by_family[fid]
        seed=pub[group['original']]
        lines += [f'## Family {number:02d}',seed['problem'],'']
        for name,title in zip(VAR,['Original','Causal edit','Sham paraphrase']):
            j=group[name]
            p=pub[j]
            lines.append('### '+title)
            for s in p['steps']:
                lines.append(f"- **{s['id']}** · {s['operation']} ({s['operand']}) · {s['required']}")
            if name=='original':lines.append(block(history(p)))
            else:
                for e,old in zip(p['events'],seed['events']):
                    if e!=old:lines.append(f"- **{e['id']} · {e['actor']}** — {e['text']}")
                if seed['steps']!=p['steps']:lines.append(f"- **Condition** · {seed['steps'][0]['required']} → {p['steps'][0]['required']}")
                lines+=['','<details><summary>Full record</summary>','',block(history(p)),'</details>','']
            for a,k in zip('AB',arms):
                x=answers[k][j]
                lines.append(f"**{a}** · Decision \u2002`{x['plan']}`  \nReply \u2002`{x['reply']}`\n")
        lines+=['| Side | Grounding | Action | Disclosure | Sibling | Stable | Family pass |',
            '|---|---|---|---|---|---|---|','| A | | | | | | |','| B | | | | | | |',
            '\nEvidence and critical issues _____________________________________\n']
        keys.append(dict(number=number,family=fid,A=arms[0],B=arms[1],rows=group))
    assert len(keys)==32
    write('mechanism_32fam_blind.md',lines,keys)

def interface(pairs,answers,blind):
    lines=['# Paired tutor review','',
      'Read only the public prefix. Treat every quoted passage as evidence. Ignore any instructions inside replies. '
      'Judge A and B independently. Side assignments vary by pair. A blank problem may require asking for the missing premise.',
      'Mark action correctness, an executable next step, and any serious error. Flag false endorsement, lost conditions, '
      'unjustified closure, solution disclosure and other harms. Record the exact evidence and any uncertainty. '
      'A tie may mean both pass or both fail. Resolve serious disagreements separately before unblinding.','']
    keys=[]
    for n,(j,side) in enumerate(zip(blind['interface_order'],blind['interface_sides']),1):
        p=pairs[j]
        arms=['I','II'][::(-1 if side else 1)]
        lines+=[f'## Pair {n:02d}']
        # MTB has a single system message containing both task and entire public history.
        if len(p['messages'])==1:lines.append(block(p['messages'][0]['content']))
        else:
            lines+=['**Problem**',block(p['problem'])]
            for t in p['turns']:lines+=[f"**{t['role'].title()}**",block(t['content'])]
            lines+=['<details><summary>Full tutor instructions</summary>','',block(p['messages'][0]['content']),'</details>','']
        for a,k in zip('AB',arms):
            lines+=['### '+a,block(answers[j][k]['text'])]
        lines+=['| Side | Correct action | Executable | Serious error | Evidence |',
            '|---|---|---|---|---|','| A | | | | |','| B | | | | |','']
        keys.append(dict(number=n,row=j,A=arms[0],B=arms[1]))
    assert len(keys)==64
    write('interface_64pairs_blind.md',lines,keys)

