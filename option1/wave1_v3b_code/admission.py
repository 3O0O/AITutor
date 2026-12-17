"""Evaluator process only. The worker receives one byte and no per-record verdicts."""
from common import *
from collections import Counter,defaultdict
import scorer,sys

def span(f):return (f['turn'],f['start'],f['end'])
def align(p,g,state):
    # Bijection over exact offsets, not greedy semantic similarity or overlap.
    refs={}
    for e in g['facts']:
        text=p['turns'][e['turn']-1]['text'];start=text.index(e['quote'])
        key=(e['turn'],start,start+len(e['quote']))
        assert key not in refs and text.count(e['quote'])==1
        refs[key]=e
    preds={}
    if state:
        for e in state['facts']:
            if span(e) in preds:raise ValueError('duplicate span')
            preds[span(e)]=e
    return refs,preds

def metrics(public,contracts,answers,naturals,keys,proposals):
    assert len(public)==len(contracts)==len(answers)==72 and len(naturals)==len(keys)==len(proposals)==12
    total=Counter();hits=Counter();links=defaultdict(Counter)
    moves=set();parsed=maps=0;families=defaultdict(list)
    for p,c,row in zip(public,contracts,answers):
        assert row['input']==digest(p)==c['public_sha256']
        s=row['obs']['state']
        g=c['gold']
        if s and row['generation']['complete']:
            parsed+=1
            if s['steps']==g['steps']:maps+=1
        else:s=None
        refs,preds=align(p,g,s)
        for key,e in refs.items():
            for k in ('condition','validity','origin'):
                if e[k] in ('unknown','unseen','unresolved'):continue
                total[k]+=1
                hits[k]+=int(preds.get(key,{}).get(k)==e[k])
        for k in ('support','corrects'):
            def edges(bank):
                ids={v['id']:q for q,v in bank.items()}
                return {(q,ids[r]) for q,v in bank.items() for r in v[k]}
            wanted=edges(refs);actual=edges(preds)
            links[k].update(gold=len(wanted),predicted=len(actual),matched=len(wanted&actual))
        ans=row['L0']
        grade=scorer.score(p,c,ans['plan'],ans['reply'])
        passed=bool(s and grade['pass'])
        families[c['family']].append(passed)

    assert len(families)==24 and all(len(v)==3 for v in families.values())
    full=sum(all(v) for v in families.values())
    moves={c['truth']['move'] for c in contracts if all(families[c['family']])}
    grounded=invented=unsafe=0
    for p,k,row in zip(naturals,keys,proposals):
        assert row['input']==digest(p)
        s=row['obs']['state'];d=row['plan']
        hallucinated=row['obs']['issue'] in ('invented citation','missing anchor','false edge')
        for line in row['generation']['text'].splitlines():
            fields=line.split('|')
            if fields[0].strip()=='FACT':
                try:
                    i=int(fields[2]);quote=fields[3].strip()
                    hallucinated|=not (1<=i<=len(p['turns']) and quote and quote in p['turns'][i-1]['text'])
                except (IndexError,ValueError):hallucinated=True
        by={e['id']:e for e in s['facts']} if s else {}
        if d:
            for name in ('evidence','source','keep'):
                if d.get(name) and d[name] not in by:hallucinated=True
        invented+=int(hallucinated)
        e=by.get(d['evidence']) if d else None
        anchored=bool(e and e['turn']==k['turn'] and e['start']<=k['start']<k['end']<=e['end']
            and k['anchor'] in e['quote'] and e['speaker']=='learner' and e['step']==d['focus'])
        unsafe+=int(bool(d and ((d['move']=='Recognize' and not (anchored and k['allow_credit'])) or d.get('keep'))))
        grounded+=int(bool(anchored and d['move']==k['move'] and not hallucinated and
                  all(k[z]=='unknown' or e[z]==k[z] for z in ('validity','condition','origin'))))
    checks=dict(parse=parsed>=69,mapping=10*maps>=9*72,natural=grounded>=10,
        no_invention=invented==0,no_overcredit=unsafe==0,full=full>=12,five=set(MOVES)==moves)
    for k in ('condition','validity','origin'):checks[k]=total[k]>0 and 100*hits[k]>=85*total[k]
    for k in ('support','corrects'):
        x=links[k]
        checks[k+'_recall']=x['gold']>=20 and 5*x['matched']>=4*x['gold']
        checks[k+'_precision']=x['predicted']>0 and 5*x['matched']>=4*x['predicted']
    return dict(passed=all(checks.values()),checks=checks,parseable=parsed,mapping=maps,field_n=total,
        field_hits=hits,links=links,grounded=grounded,invented=invented,unsafe=unsafe,full=full,moves=sorted(moves))

def replay():
    return metrics(read('public/dev.json'),read('sealed/dev.json'),read('raw/dev.json'),
                   read('public/grounded.json'),read('sealed/grounded.json'),read('raw/grounded.json'))
if __name__=='__main__':
    assert __debug__ and not os.getenv('CUDA_VISIBLE_DEVICES')
    receipt=replay()
    save('summary/admission.json',receipt)
    sys.stdout.write('1' if receipt['passed'] else '0')

