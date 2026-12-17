"""Preflight A with the StudentBench git clone. No prompts, cases or labels exported.
The manifest digest binds source directories to the deterministic choice of swapped histories.
"""
from sb_probe import sessions,rev
from collections import defaultdict,Counter
import hashlib,sys
key=lambda k:hashlib.sha256(('scout-A-v1/'+k).encode()).hexdigest()
arms=defaultdict(list);strata=defaultdict(list)
for k,d in sessions():
    if k.startswith('gre_quant/'):
        arms[k.split('/')[1]].append(k)
        st=d['student'];strata[(st['assessment_form_order'],st['pretest_score_points'])].append(k)
n=sum(map(len,arms.values()));take={a:450*len(v)//n for a,v in arms.items()}
for a in sorted(arms,key=lambda a:(-(450*len(arms[a])%n),a))[:450-sum(take.values())]:take[a]+=1
other={}
for s,seq in strata.items():
    if len(seq)<2:continue
    seq.sort(key=key);other.update(dict(zip(seq,seq[1:]+seq[:1])))
chosen=sorted(k for a,v in arms.items() for k in sorted(v,key=key)[:take[a]])
print(rev,n,len(chosen),len(set(chosen)&set(other)))
print('per-arm',sorted(take.items()))
print('SHA256',hashlib.sha256(''.join(k+'\t'+other.get(k,'')+'\n' for k in chosen).encode()).hexdigest())
