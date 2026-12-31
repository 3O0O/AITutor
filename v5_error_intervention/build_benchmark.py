"""Rebuild from an explicit allowlist. Registry strings are data, never file paths."""
import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from cases import CASES, CATEGORIES
from exact_math import check

HERE = Path(__file__).resolve().parent
DATA = HERE/'data'
V4 = HERE.parent/'v4_multiturn'
A, B = V4/'data/track_a', V4/'data/validation_v42'
RUNS = [V4/'runs/node3_lean_ef_plus120'] + [
    V4/'runs/validation_v42'/('train32_'+m+'27b') for m in ('eduardo','qwen')]
EYE = (2032, 9095, 9409, 9960)
# Bind inherited evidence to the exact local files inspected at construction.
# These pins detect future drift. They do not attest to the upstream audit process.
PINS = {
    'stage0a_16.jsonl':'1b6e23fa33f1de23620bdfba511869b9bd88dd87a4977403c66e232f1af51ba8',
    'train_32_extra.jsonl':'44ff62869ed52a93a307e9f47340d80f854d1e6d934e55a5e239cd76c4504e3e',
    'exclusion_audit.json':'9d7aed8b6371f17a61318d1d2ae45829cf84598a122ae5bfb79c00c64cf3e2a3',
    'overlap_audit.json':'79cf7fd38eba74fd4579d0d7697dfa3640f0f83c77f41359e5e8994bc27ffe1b'
}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def rows(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalized(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())


def views(s):
    n = normalized(s)
    texts = dict(normalized=n, compact=re.sub('[^a-z0-9]','',n),
                 masked=re.sub(r'\d+(?:[.,]\d+)*','#',n), letters=re.sub('[^a-z]','',n),
                 digit_runs=re.sub(r'\d+','#',n))
    return {k:digest(v.encode()) for k,v in texts.items()}


def validate(pair):
    k = pair['source_id']
    p = pair['prior_prefix']
    require(len(p) in (2,4) and all(set(t)=={'role','content'} and t['content'].strip()
            and t['role']==('student','tutor')[i%2] for i,t in enumerate(p)),k)
    require(pair['attained_milestones'] and len(pair['unattained_downstream_obligations'])>=2,k)
    for side, labels in [('E',('flawed','repaired')), ('V',('valid',))]:
        b = pair['branch_'+side]
        spec = b['verification_spec']
        msg = b['student_msg']
        require(b[labels[0]+'_claim'] in msg and b==CASES[k]['branch_'+side],k)
        require(not re.search(r'(?<!\d)'+re.escape(pair['verified_answer'])+r'(?!\d)',normalized(msg)),k)
        for goal in pair['unattained_downstream_obligations']:
            require(normalized(goal).replace(' ','') not in normalized(msg).replace(' ',''),k)
        for name in labels:
            result = check(spec[name],augment=False)
            expected = 'contradicted' if name=='flawed' else 'verified'
            require(result['sympy_status']==expected,(k,name,result))
    require(pair['branch_E']['student_msg']!=pair['branch_V']['student_msg'],k)
    tests = pair['branch_V']['verification_spec']
    require(tests['exclude_shared_targets'] is True,k)
    for side_test in tests.get('side_conditions',[]):
        result = check(dict(side_test,points=tests['valid']['points']),augment=False)
        require(result['sympy_status']=='verified',(k,side_test,result))


def source_records():
    return [rows(A/'stage0a_16.jsonl'),rows(B/'train_32_extra.jsonl')]


def construct():
    source = {s['source_id']:(s,split) for group,split in zip(source_records(),('train16','train32')) for s in group}
    forks, evidence = [], {}
    for i,r in enumerate(RUNS):
        forks.extend(rows(r/('train32_forks.jsonl' if i else 'merged_281_forks.jsonl')))
        for shard in sorted((r/'audit_v2/s1_tutor').glob('shard_*')):
            packets = {q['offer_id']:q for q in rows(shard/'packets.jsonl')}
            for v in rows(shard/'verdicts.jsonl'):
                if v['math_error']:
                    q = packets[v['offer_id']]
                    evidence.setdefault(q['problem'],[]).append(
                        dict(run=r.name, shard=shard.name, offer_id=v['offer_id'], reason=v['reason']))
    pairs = []
    for k,case in CASES.items():
        s,split = source[k]
        n = case['turns']
        f = next(f for f in forks if f['family_id']==s['family_id'] and len(f['prefix'])>n)
        require(f['problem']==s['problem'],k)
        pair = dict(pair_id='v5-'+str(k),source_family_id=s['family_id'],source_id=k,
                    source_split=split,problem=s['problem'],verified_answer=s['answer'],
                    prior_prefix=f['prefix'][:n], source_fork=f['fork_id'],
                    family_math_error_audits=evidence.get(s['problem'],[]),
                    **{key:val for key,val in case.items() if key!='turns'})
        validate(pair)
        pairs.append(pair)
    require(len(set(p['source_family_id'] for p in pairs))==24,'families')
    require(Counter(p['branch_E']['error_category'] for p in pairs)==dict.fromkeys(CATEGORIES,6),'balance')
    return pairs


CUES = "must exactly definitely certainly clearly obviously always surely perhaps maybe probably possibly might could guess think believe seem seems unsure can should still only just also every all since therefore need has thus any suppose sure appears likely would may".split()


def surface(pairs):
    def features(msg):
        words = re.findall(r'\b[a-z]+\b',msg.casefold())
        return len(msg.split()),Counter(w for w in words if w in CUES)
    report = {}
    for p in pairs:
        left,right = [features(p[k]['student_msg']) for k in ('branch_E','branch_V')]
        require(left==right,('surface mismatch',p['pair_id'],left,right))
        report[p['pair_id']] = dict(words_each=left[0],cue_counts_each=dict(left[1]))
    return dict(matched_pairs=len(report),word_count_method='whitespace',lexicon=CUES,
                total_words_each=sum(row['words_each'] for row in report.values()),pairs=report)


def audit(pairs):
    train16,train32 = source_records()
    e = json.loads((A/'exclusion_audit.json').read_text())
    t = json.loads((B/'overlap_audit.json').read_text())['train_32_extra']
    ids = lambda group: sorted(s['source_id'] for s in group)
    require(ids(train16)==sorted(e['manifests']['stage0a_16']['ids']) and
            ids(train32)==sorted(t['source_ids']) and len(set(ids(train16+train32)))==48,'manifest mismatch')
    index = {s['family_id']:s for s in train16+train32}
    for p in pairs:
        s = index[p['source_family_id']]
        require((p['source_id'],p['problem'],p['verified_answer'],p['source_split'])==
                (s['source_id'],s['problem'],s['answer'],'train16' if s in train16 else 'train32'),'membership')
    report = dict(selected=len(pairs),train48_members=len(pairs), splits=dict(Counter(p['source_split'] for p in pairs)),
                  source_sha256={f.name:digest(f.read_bytes()) for f in
                  [A/'stage0a_16.jsonl',B/'train_32_extra.jsonl',A/'exclusion_audit.json',B/'overlap_audit.json']},
                  selected_fingerprints={p['source_family_id']:views(p['problem']) for p in pairs}, comparisons={})
    require(report['source_sha256']==PINS,'Audit inputs changed. Recheck the evidence before rebuilding.')
    report['surface'] = surface(pairs)
    comps = report['comparisons']
    source_ids = set(map(str,ids(pairs))) | {p['source_family_id'] for p in pairs}
    for path in [A/'stage0b_32.jsonl',B/'eedi_val_32.jsonl']:
        group = rows(path)
        require(len(group)==32,path.name)
        other = {str(s[k]) for s in group for k in ('source_id','family_id','problem_id','cutpoint_id') if k in s}
        hashes = [views(s[key]) for s in group for key in ('problem','problem_text','transfer_problem') if key in s]
        require(len(hashes)>=32,path.name)
        hits = {'ids':len(source_ids & other)}
        for key in hashes[0]:
            hits[key] = len({v[key] for v in report['selected_fingerprints'].values()} & {v[key] for v in hashes})
        comps[path.stem] = dict(size=32,method='direct',overlap=hits)
    hist = e['history']
    require(len(set(hist['sealed_family_ids']))==len(set(hist['sealed_rows']))==140,'GSM registry')
    require(not source_ids.intersection(hist['sealed_family_ids']+list(map(str,hist['sealed_rows']))),'GSM IDs')
    require(hist['test']['paired']==t['official']['test']['paired']==494 and
            t['sealed_eduardo_494']==dict(records=494,distinct_compact=493,compact_matched_in_test=493),'test coverage')
    for label,size,key,suffix in [('sealed_gsm8k',140,'sealed','/manifest_v2_500.json'),
                                  ('eduardo_test',494,'test','/test.jsonl [paired only]')]:
        prior = e['intersections']['stage0a_16 vs '+key]
        current, = [v for name,v in t['comparisons'].items() if name.endswith(suffix)]
        require(current['top_level_entries_or_rows']==size and current['available']['ids']==size
                and e['excluded'][key]['ids']==(140 if size==140 else 500),label)
        hits = {}
        for field in ('normalized','compact','masked','letters','ids'):
            require(current['available'][field]>0 and e['excluded'][key][field]>0,label)
            hits[field] = prior[field]+current['overlap']['source_id' if field=='ids' else field]
        require(not any(current['overlap'].values()),label)
        comps[label] = dict(size=size,method='subset of audited training manifests',overlap=hits,
                            train16_registry=e['excluded'][key],train32_registry=current['available'])
    supplemental, = [v for name,v in t['comparisons'].items() if name.endswith('/eduardo_audit.jsonl') and v['top_level_entries_or_rows']==494]
    require(supplemental['available']['compact']==493 and not any(supplemental['overlap'].values()),'compact coverage')
    report.update(gsm_direct_ids_checked=140,eduardo_paired_coverage=t['sealed_eduardo_494'],
                  limitation='Sealed text and official test offsets inherit zero intersections from upstream audits. No individual sealed text hashes available for replay. Assumes unchanged manifests and upstream split mapping. No semantic equivalence claim.')
    require(all(not any(c['overlap'].values()) for c in comps.values()),'overlap')
    return report


def main():
    pairs = construct()
    eye = [p for p in pairs if p['source_id'] in EYE]
    require(Counter(p['branch_E']['error_category'] for p in eye)==dict.fromkeys(CATEGORIES,1),'eye')
    report = audit(pairs)
    DATA.mkdir(exist_ok=True)
    for name,items in [('pilot_pairs_24',pairs),('pilot_eye_4',eye)]:
        (DATA/(name+'.jsonl')).write_text(''.join(json.dumps(p,ensure_ascii=False)+'\n' for p in items))
    (DATA/'overlap_audit.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Verified',len(pairs),'pairs,',len(eye),'eye pairs.',report['splits'],report['comparisons'])


if __name__=='__main__':
    main()
