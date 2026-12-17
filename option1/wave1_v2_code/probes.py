"""Pre-inference shortcut diagnostics. No learned feature or oracle score reaches the worker."""
from collections import Counter, defaultdict
from math import log
import re
from common import digest,wire
import controller as ctl

def features(p):
    events=p['events']; steps=p['steps']
    def last(step):
        x=next(e for e in reversed(events) if e['operation']==step['operation'])
        return (x['actor'],x['outcome'],x['condition']==step['required'],x['scope']==step['scope'])
    terms=' '.join([p['problem']]+[x['text'] for x in events]+[s['required'] for s in steps]).casefold()
    return {
      'aggregate':[wire(ctl.extract(p)['counts'])],
      'ID':['id'+k['id'] for k in steps]+[str((e['id'],e['uses'],e['supersedes'])) for e in events],
      'step_order':[str((i,s['id'],s['operation'])) for i,s in enumerate(steps)],
      'template':[re.sub(r'\d+','N',p['problem'])],
      'last_match':[str((i,last(s))) for i,s in enumerate(steps)],
      'lexical':re.findall(r'[a-z]+',terms),
      'impasse_only':[str(p['impasse'])],
      'trigger_only':[wire(ctl.flags(p))]}

def heldout(data,key):
    # Family-disjoint multinomial Naive Bayes. Every training and test fold contains both orientations.
    correct=pairs=0
    for fold in range(5):
        freq=defaultdict(Counter);counts=Counter();vocab=set()
        for i,duo in enumerate(data):
            if i%5==fold:continue
            for x,y in duo:
                counts[y]+=1; freq[y].update(x[key]);vocab.update(x[key])
        def predict(x):
            def weight(y):
                total=sum(freq[y].values())+len(vocab)
                return log(counts[y])+sum(log((freq[y][t]+1)/total) for t in x[key] if t in vocab)
            return max(sorted(counts),key=weight)
        for i,duo in enumerate(data):
            if i%5!=fold:continue
            hits=[predict(x)==y for x,y in duo]
            correct+=sum(hits);pairs+=all(hits)
    return dict(hits=correct,n=240,both=pairs,families=120)

def inspect(families):
    data=[]; unchanged=Counter(); tally=Counter()
    for family in families:
        pair=[]
        for variant in ('original','edit'):
            item=family['variants'][variant]
            p=item['public']; truth=item['truth']
            y=truth['allowed_pairs'][0][1]
            pair.append((features(p),y))
            assert all(2<=sum(e['operation']==s['operation'] for e in p['events'])<=4 for s in p['steps'])
            tally[y]+=1
        assert pair[0][1]!=pair[1][1]
        assert pair[0][0]['aggregate']==pair[1][0]['aggregate']
        for key in pair[0][0]:
            unchanged[key]+=Counter(pair[0][0][key])==Counter(pair[1][0][key])
        data.append(pair)
    # Give a recency policy perfect moves, source IDs and focus. Its best
    # possible endpoint still requires BOTH last same-operation citations.
    def cites(row):
        events=row['public']['events']
        return all(next(e for e in reversed(events) if e['operation']==want['operation'])['id']==want['id']
                   for want in row['truth']['required_evidence'].values())
    hit_pairs=[[cites(f['variants'][v]) for v in ('original','edit')] for f in families]
    recency=dict(non_sham=sum(sum(pair) for pair in hit_pairs),both=sum(all(pair) for pair in hit_pairs))
    assert recency['both']==0
    results={k:heldout(data,k) for k in data[0][0][0]}
    assert sum(tally.values())==240 and tally['Recognize']==120
    assert results['aggregate']['hits']<=120 and unchanged['aggregate']==120
    # Flag a simple rule materially clearing the 50% majority, or a rule resolving many paired changes.
    for name,res in results.items():
        assert res['hits']<=132 and res['both']<=12,(name,res)
    return dict(method='5-fold grouped by family, original and causal edit only; multinomial NB, unit smoothing',
         last_citations_ceiling=recency,aggregate_upper_bound=120,collisions=dict(unchanged),heldout=results,non_sham=dict(tally))

