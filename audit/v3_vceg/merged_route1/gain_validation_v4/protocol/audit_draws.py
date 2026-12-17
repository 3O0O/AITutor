"""Optional prospective guard. Analyze only frozen real draws. No inference is performed here."""
import argparse, hashlib, itertools, json, math, random, runpy, sys
from pathlib import Path
from collections import Counter
from functools import lru_cache
from bisect import bisect_left
here=Path(__file__).resolve().parent
rule=runpy.run_path(str(here/'confirm.py'))
check,digest=rule['check'],rule['digest']

@lru_cache(maxsize=33)
def conditional(s):
    # U | S=s from a uniform split of 32 labels into two groups of 16.
    xs=list(range(max(0,s-16),min(16,s)+1))
    weights=[math.comb(16,u)*math.comb(16,s-u) for u in xs]
    check(sum(weights)==math.comb(32,s),'Invalid weights')
    return list(itertools.accumulate(weights)),[(2*u-s)**2 for u in xs]

def audit_dispersion(pairs):
    value=sum((a-b)**2 for a,b in pairs)
    totals=Counter(a+b for a,b in pairs)
    rng=random.Random(891864)
    le=ge=0
    R=9999
    fixed=0
    draws=[]
    for s,r in sorted(totals.items()):
        c,ds=conditional(s)
        if len(set(ds))==1:fixed+=r*ds[0]
        else:draws.append((c,ds,r))
    for _ in range(R):
        v=fixed
        for c,ds,r in draws:
            v+=sum(ds[bisect_left(c,rng.randrange(c[-1])+1)] for k in range(r))
        le+=v<=value
        ge+=v>=value
    return {'statistic':value, 'conditional_mean':sum(r*s*(32-s)/31 for s,r in totals.items()),
            'two_sided_MC_p':min(1.,2*(min(le,ge)+1)/(R+1)), 'resamples':R}

def verify(pool_bytes,frozen_bytes,manifest,records):
    check(digest(pool_bytes)==manifest['pool_sha256'] and digest(frozen_bytes)==manifest['frozen_sha256'],'frozen file or pool changed')
    pool=[x.strip() for x in pool_bytes.decode('utf-8-sig').splitlines() if x.strip()]
    ids=frozen_bytes.decode('utf-8').splitlines()
    check(len(pool)==len(set(pool))>=192 and ids==sorted(pool,key=rule['h'])[:192],'selection mismatch')
    config=manifest['configuration']
    check(all(config.get(k) for k in ('dataset_version','model_version','seed_plan','decoder','grader','prompt_version','engine','overlap_audit')),'unfrozen settings')
    config_hash=digest(json.dumps(config,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
    expected=manifest['requests']
    check(set(expected)==set(ids),'request ID set')
    used=set();seen=set();hits=Counter()
    for r in records:
        uid,arm,draw=r['unique_id'],r['arm'],r['draw']
        k=(uid,arm,draw)
        check(uid in expected and arm in ('A','B') and type(draw)==int and 0<=draw<16 and k not in seen,'unknown or duplicate draw')
        check(r['configuration_sha256']==config_hash,'configuration mismatch')
        check(r['seed']==expected[uid][arm][draw] and type(r['seed'])==int and r['seed']>=0 and r['seed'] not in used,'invalid seed')
        check(r['prompt_sha256']==expected[uid]['prompt_sha256']==digest(r['prompt'].encode('utf8')),'prompt mismatch')
        check(r['text_sha256']==digest(r['text'].encode('utf8')),'output hash mismatch')
        check(type(r['correct'])==int and r['correct'] in (0,1) and r['status'] in ('complete','capped','malformed'),'invalid grade or generation failure')
        used.add(r['seed']);seen.add(k);hits[(uid,arm)]+=r['correct']
    check(len(seen)==6144,'missing draw')
    return [(hits[(u,'A')],hits[(u,'B')]) for u in ids]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['pool','frozen','manifest','sealed_manifest_sha256','jsonl']:p.add_argument(key)
    a=p.parse_args()
    raw=Path(a.manifest).read_bytes()
    check(digest(raw)==a.sealed_manifest_sha256,'unrecognized manifest')
    with Path(a.jsonl).open(encoding='utf8') as lines:
        pairs=verify(Path(a.pool).read_bytes(),Path(a.frozen).read_bytes(),json.loads(raw),(json.loads(line) for line in lines))
    vals=rule['analyze'](pairs);probe=audit_dispersion(pairs)
    decision=vals.pop('conditional_recommendation_after_protocol_QA')
    raw=vals['raw_B_minus_A_pp']
    # Supplementary warnings only. No automatic promotion.
    flags=[]
    if probe['two_sided_MC_p']<.01:flags.append('NONEXCHANGEABLE_OR_ABNORMAL_DISPERSION')
    if not (raw['lo']>=-2 and raw['hi']<=2):flags.append('RAW_DRIFT_NOT_BOUNDED_WITHIN_2PP')
    print(json.dumps(dict(aggregates=vals,dispersion=probe,flags=flags,decision='REVIEW_BEFORE_USE' if flags else decision,
                          limitation='Independent inference and grading still require provenance review.'),indent=2))
if __name__=='__main__': main()
