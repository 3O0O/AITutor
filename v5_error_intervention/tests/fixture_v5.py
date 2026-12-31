"""Temporary inputs for exercising V5 benchmark construction without the private archive."""
import copy
from unittest.mock import patch

import build_benchmark as build
import runner

# The authored examples and split membership are public. All histories,
# registry records, audit flags and comparison problems here are synthetic.
TRAIN16 = {4158,8235,4098,8595,2493,4042}
ERROR_CASES = {9409,9095,9960,2087,9344}


def synthetic_pairs():
    for k,case in build.CASES.items():
        prefix = [dict(role=('student','tutor')[i%2],content=f'Example {k} turn {i}')
                  for i in range(case['turns'])]
        marks = []
        if k in ERROR_CASES:
            marks.append(dict(run='fixture',shard='shard_test',offer_id=str(k),reason='Test flag'))
        yield dict(pair_id=f'v5-{k}',source_family_id=f'fixture-{k}',source_id=k,
                   problem=f'Example problem {k}',verified_answer=str(100000+k),
                   prior_prefix=prefix,source_fork=f'fork-{k}',family_math_error_audits=marks,
                   source_split='train16' if k in TRAIN16 else 'train32',
                   **{name:copy.deepcopy(value) for name,value in case.items() if name!='turns'})


def synthetic_sources(root):
    # Exercise the actual file-based joins, prefix slicing, registry checks and
    # digest checks in build_benchmark without putting fixtures in data/.
    a,b,run = root/'a',root/'b',root/'fixture'
    shard = run/'audit_v2/s1_tutor/shard_test'
    for d in (a,b,shard):
        d.mkdir(parents=True)

    def source(k):
        return dict(source_id=k,family_id=f'fixture-{k}',problem=f'Example problem {k}',
                    answer=str(100000+k))

    keys16 = sorted(TRAIN16)+list(range(10))
    keys32 = sorted(set(build.CASES)-TRAIN16)+list(range(10,24))
    write = runner.write_rows
    write(a/'stage0a_16.jsonl',map(source,keys16))
    write(b/'train_32_extra.jsonl',map(source,keys32))
    for path in (a/'stage0b_32.jsonl',b/'eedi_val_32.jsonl'):
        write(path,[dict(source_id=i,problem=f'Unrelated comparison {i}') for i in range(100,132)])
    write(run/'merged_281_forks.jsonl',[
        dict(family_id=p['source_family_id'],problem=p['problem'],fork_id=p['source_fork'],
             prefix=p['prior_prefix']+[dict(role='student',content='Later turn')]) for p in synthetic_pairs()])
    write(shard/'packets.jsonl',[dict(offer_id=str(k),problem=f'Example problem {k}') for k in build.CASES])
    write(shard/'verdicts.jsonl',[dict(offer_id=str(k),math_error=k in ERROR_CASES,reason='Test flag')
                                  for k in build.CASES])

    def counts(n):
        return dict(ids=n,normalized=n,compact=n,masked=n,letters=n)

    def comparison(n):
        return dict(top_level_entries_or_rows=n,available=counts(n),
                    overlap=dict(source_id=0,normalized=0,compact=0,masked=0,letters=0))

    official = dict(test=dict(paired=494))
    exclusion = dict(manifests=dict(stage0a_16=dict(ids=keys16)),
                     history=dict(**official,sealed_family_ids=[f'other-{i}' for i in range(140)],
                                  sealed_rows=list(range(200,340))),
                     intersections={'stage0a_16 vs '+k:counts(0) for k in ('test','sealed')},
                     excluded=dict(test=counts(500),sealed=counts(140)))
    supplement = comparison(494)
    supplement['available']['compact'] = 493
    training = dict(source_ids=keys32,official=official,
                    sealed_eduardo_494=dict(records=494,distinct_compact=493,compact_matched_in_test=493),
                    comparisons={'fixture/manifest_v2_500.json':comparison(140),
                                 'fixture/test.jsonl [paired only]':comparison(494),
                                 'fixture/eduardo_audit.jsonl':supplement})
    (a/'exclusion_audit.json').write_text(runner.dump(exclusion))
    (b/'overlap_audit.json').write_text(runner.dump(dict(train_32_extra=training)))
    pins = {f.name:build.digest(f.read_bytes()) for f in [
        a/'stage0a_16.jsonl',b/'train_32_extra.jsonl',a/'exclusion_audit.json',b/'overlap_audit.json']}
    return patch.multiple(build,A=a,B=b,RUNS=[run],PINS=pins)
