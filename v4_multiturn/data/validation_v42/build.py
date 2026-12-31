"""Offline. python3 -B build.py [--verify]. Read-only imports of the frozen parsers."""
import sys
import json
import re
import os
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
DATA = OUT.parent
ROOT = DATA.parents[1]
sys.path[:0] = [str(DATA.parent),str(DATA)]
import prepare_data as a
import build_eedi as e

A, B = DATA/'track_a', DATA/'track_b'
SEED = 'validation_v42/20261230/1'
INPUTS = set()
REJECT_A = {6501: 'No interval for average rate',
            2256: 'Inline HTML superscript in source',
            2504: 'Literal n inserted in second equation after TeX line break',
            3031: 'Zero ratio not explicitly excluded',
            4032: 'Variance convention and sample size implicit',
            4423: 'Zero ratio ambiguity',
            4766: 'Three blanks and nonunique estimation rule',
            4851: 'Moving one requires 42 students, not 7',
            5558: 'Escaped underscores in coefficient indices',
            6327: 'Singleton sets permit positive solution too',
            8007: 'Nine residue chains permit 54 selected, so 51 fails',
            }
REJECT_B = {'6607':'Ambiguous arrow endpoints',
            '4123': 'Near duplicate of 2619 despite different grouping',
            '5943': 'Unseen answer options',
            '7871': 'Tile layout absent',
            '99': 'Ambiguous arrow endpoints',
            '754': 'References unavailable options',
            '1073': 'Prior option letters with no choices',
            '4850': 'Last message only Question',
            '10626': 'Star missing from table',
            '10641': 'Off-task last message',
            '11588': 'Requests unrelated task',
            '11763': 'Missing exterior angle placement',
            }


def rel(p):
    return str(p.relative_to(ROOT))


def rank(label,x):
    return a.sha(f'{SEED}|{label}|{x}')


def read(p):
    INPUTS.add(p)
    return a.read(p)


def extra_sealed():
    # Use text and identity fields only. Some directories also contain non-dataset keys.
    base = ROOT/'validation_story3/contract_v1/sealed_truth'
    dirs = [base,ROOT/'option1/stage0_packets/sealed_keys']
    dirs += [ROOT/'audit/v3_vceg'/d for d in ('problem_lockdown/sealed','root_cause_mining/sealed','mtb_step1_sealed/raw/sealed')]
    paths = [p for d in dirs for p in d.rglob('*.json*')]
    paths.extend([ROOT/'audit/v3_vceg/mtb_step1_sealed/sealed_key.json',ROOT/'audit/ts_diag_gate/audit/gate0_key_sealed.json'])
    compact = {r['problem'][2] for r in read(a.RAW/'test.jsonl')}
    for p in sorted(paths):
        data = read(p)
        group = a.Block()
        families, pids, stems, bare = set(), set(), set(), set()
        def visit(v):
            if isinstance(v,dict):
                for k,x in v.items():
                    if isinstance(x,(str,int)):
                        if k in ('family','family_id'):
                            families.add(str(x))
                        if k in ('problem_id','source_id','idx','qid'):
                            pids.add(str(x))
                            if re.fullmatch(r'(?:eduardo:train:|eduardo_|test:|train:)?[0-9]+',str(x)):
                                bare.add(int(re.search(r'\d+$',str(x))[0]))
                        if k in ('problem','question','problem_text','transfer_problem') and isinstance(x,str) and x.strip():
                            group.add(None,[a.fingerprints(x)])
                        if k in ('stem_hash','source_problem_hash') and isinstance(x,str):
                            stems.add(x)
                    else:
                        visit(x)
            elif isinstance(v,list):
                for x in v:
                    visit(x)
        visit(data)
        if p.name == 'eduardo_audit.jsonl':
            assert len(data)==494
            assert len(stems)==493 and stems <= compact
        if p.name == 'gsm8k_audit.jsonl':
            # Whole GSM corpus, not a sealed split. Bare offsets would exclude
            # unrelated BigMath train rows. Compare texts by upstream stem hash.
            bare.clear()
        group.ids.update(bare)
        group.views['compact'].update(stems)
        yield rel(p), group, families, pids, len(data)


def train_sample():
    train, blocks, h = a.upstream()
    assert h == read(A/'exclusion_audit.json')['history']
    INPUTS.update(ROOT/k for k in h['files_sha256'])
    INPUTS.update(a.RAW/(s+'.jsonl') for s in a.PINS)
    sources = {}
    for k,g in blocks.items():
        path = {'sealed':rel(a.SEALED),'prior':'v3_control/runs + stage2a/runs + pools + excluded_prior_ids',
                'backup_scan':rel(a.RAW/'train.jsonl')+' [0..337]'}.get(k,rel(a.RAW/(k+'.jsonl')))
        fam = set(h['sealed_family_ids']) if k=='sealed' else set()
        if k in ('prior','backup_scan'):
            fam = {f'eduardo:train:{i}' for i in g.ids}
        sources[path] = g,fam,set(),len(g.ids) if k!='prior' else len(h['prior_ids'])
    paired = a.Block()
    for r in read(a.RAW/'test.jsonl'):
        if r['transfer_problem']:
            paired.add(r['row_idx'],[r[k] for k in a.TEXTS])
    assert len(paired.ids)==494
    sources[rel(a.RAW/'test.jsonl')+' [paired only]'] = paired,set(),set(),494
    for p in sorted(A.glob('*.jsonl')):
        g, fam, rs = a.Block(), set(), read(p)
        for r in rs:
            g.add(r['source_id'],a.hashes(r))
            fam.add(r['family_id'])
        sources[rel(p)] = g,fam,set(),len(rs)
    for name,g,fam,pids,n in extra_sealed():
        sources[name] = g,fam,pids,n
    stress = read(B/'hard_stress_16.jsonl')
    g = a.Block()
    for r in stress:
        g.add(int(r['problem_id'].split(':')[-1]),[a.fingerprints(r['problem_text'])])
    sources[rel(B/'hard_stress_16.jsonl')] = g,{r['problem_id'] for r in stress},set(),len(stress)
    banned = a.Block()
    for g,_,_,_ in sources.values():
        banned.merge(g)
    pop = sorted(r['pre_solve_rate'] for r in train)
    targets = [pop[(2*i+1)*len(pop)//64] for i in range(32)]
    pools = defaultdict(list)
    for i,r in enumerate(train):
        if i in a.REJECT or a.quality(r) or banned.collision(i,a.hashes(r)):
            continue
        pools[r['pre_solve_rate']].append(i)
    for pool in pools.values():
        pool.sort(key=lambda i:rank('sample',i),reverse=True)
    chosen = a.Block()
    ids, dropped = [], {}
    for rate in targets:
        while True:
            i = pools[rate].pop()
            fail = chosen.collision(i,a.hashes(train[i])) or REJECT_A.get(i)
            if not fail:
                break
            dropped[str(i)] = fail
        chosen.add(i,a.hashes(train[i]))
        ids.append(i)
    result, table = [], {}
    for q in range(1,5):
        order = sorted(ids[8*q-8:8*q],key=lambda i:rank('tutor',i))
        for j,tutor in enumerate(a.TUTORS):
            for z,i in enumerate(sorted(order[4*j:4*j+4],key=lambda i:rank('policy',i))):
                r = train[i]
                pol = ('B2','B5')[z//2]
                table.setdefault(tutor,{}).setdefault(str(q),Counter())[pol]+=1
                meta = dict(source=a.REPO,revision=a.REV,source_split='train',split='train_32_extra',
                            difficulty=1-r['pre_solve_rate'],upstream_pass_rate=r['pre_solve_rate'],
                            rate_quartile=q,assigned_tutor=tutor,target_fork_after_turn=2,prefix_policy=pol,
                            **{k:r[k] for k in a.COLUMNS if 'rate' in k})
                fid = f'eduardo:train:{i}'
                result.append(dict(family_id=fid,source_id=i,metadata=meta,
                                   online_input=dict(family_id=fid,problem=r['problem']),
                                   **{k:r[k] for k in (*a.TEXTS,'answer','transfer_answer')}))
    assert all(x=={'B2':2,'B5':2} for t in table.values() for x in t.values())
    families = {r['family_id'] for r in result}
    assert len(families)==len(chosen.ids)==len(result)==32
    prior = read(A/'stage0b_32.jsonl')[0]
    for r in result:
        assert r.keys()==prior.keys() and r['metadata'].keys()==prior['metadata'].keys()|{'prefix_policy'}
        assert r['online_input'].keys()==prior['online_input'].keys()
    audit = {}
    for path,(g,fam,pids,n) in sources.items():
        overlap = chosen.overlap(g)
        overlap['source_id'] = overlap.pop('ids')
        overlap['family_id'] = len(families & fam)
        overlap['literal_problem_id'] = len((families|set(map(str,ids))) & pids)
        assert not any(overlap.values()),(path,overlap)
        audit[path] = dict(top_level_entries_or_rows=n,available=g.counts(),family_ids=len(fam),problem_ids=len(pids),overlap=overlap)
    return result,dict(comparisons=audit,targets=targets,skipped=dropped,balance=table,
                       source_ids=ids,official={k:h[k] for k in ('test','all_test','test_vs_all_test')},
                       history_files=h['files_sha256'])


def eedi_pool():
    index,dialogs,stems = e._read()
    INPUTS.update(e.RAW/k for k in e.SHA)
    pool,held,_ = e._partition(index,dialogs,stems)
    for ds,name in ((pool,'eedi_stage0_pool'),(held,'eedi_stage4b_reserved')):
        assert read(B/(name+'.jsonl'))==[index[d] for d in sorted(ds,key=int)]
    pilot = read(B/'pilot_32.jsonl')
    private = read(B/'pilot_32_private_meta.json')
    assert e.verify(pilot,private)
    pilots = {private[r['cutpoint_id']]['dialogue_id'] for r in pilot if r['source_dataset']=='eedi'}
    def views(ds):
        return dict(problem_id={index[d]['problem_id'] for d in ds},dialogue_id=set(ds),
                    normalized={a.normal(stems[d]) for d in ds},template={e._template(stems[d]) for d in ds})
    blocked = views(held|pilots)
    chosen = []
    for d in sorted(pool,key=lambda x:rank('dialogue',x)):
        if any(v & blocked[k] for k,v in views([d]).items()):
            continue
        text,seq = stems[d],dialogs[d]
        if len(text)>450 or re.search(r'(?i)image|diagram|pictured|graph|shown|chart|which|below|table |figure|options?|following|select |tick |circle the|choices?',text):
            continue
        ends = [j for j in range(2,min(15,len(seq))) if seq[j-1][0]=='student' and seq[j][0]=='tutor'
                and len(seq[j-1][1].strip())>=6 and all(s.strip() for _,s in seq[:j])
                and any(role=='tutor' for role,_ in seq[:j])]
        if not ends or d in REJECT_B:
            continue
        end = min(ends,key=lambda j:rank('boundary',f'{d}:{j}'))
        prefix = [dict(role=role,content='\n'.join(s for _,s in msgs)) for role,msgs in groupby(seq[:end],lambda x:x[0])]
        ctx = dict(problem_text=text,dialogue_prefix=prefix)
        chosen.append(dict(cutpoint_id=f'eedi:{d}:{end}',source_dataset='eedi',
                           problem_id=index[d]['problem_id'],online_context=ctx,**ctx))
        for k,v in views([d]).items():
            blocked[k].update(v)
        if len(chosen)==32:
            break
    def boundaries(ds):
        return {f'eedi:{d}:{j}' for d in ds for j in range(1,len(dialogs[d]))
                if dialogs[d][j-1][0]=='student' and dialogs[d][j][0]=='tutor'}

    coords = {r['cutpoint_id']:r['cutpoint_id'].split(':')[1] for r in chosen}
    actual = views(set(coords.values()))
    actual['cutpoint_id'] = set(coords)
    assert len(chosen)==32 and all(len(v)==32 for v in actual.values())
    assert actual['dialogue_id']<=pool and actual['cutpoint_id']<=boundaries(pool)
    for r in chosen:
        cid = r['cutpoint_id']
        d,j = coords[cid],int(cid.split(':')[-1])
        assert r.keys()==pilot[0].keys() and r['online_context']=={k:r[k] for k in ('problem_text','dialogue_prefix')}
        assert r['problem_id']==index[d]['problem_id'] and index[d]['official_split']=='train'
        assert r['problem_text']==stems[d] and r['dialogue_prefix'][-1]['role']=='student'
        pos = 0
        for m in r['dialogue_prefix']:
            start = pos
            while pos<j and dialogs[d][pos][0]==m['role']:
                pos+=1
            assert pos>start and m['content']=='\n'.join(s for _,s in dialogs[d][start:pos])
        assert pos==j and dialogs[d][j][0]=='tutor'
    checks = {}
    def compare(name,n,other):
        overlap = {k:len(actual[k] & v) for k,v in other.items()}
        assert not any(overlap.values()),(name,overlap)
        checks[name] = dict(rows=n,distinct={k:len(v) for k,v in other.items()},overlap=overlap)
    for p in sorted(B.glob('*.jsonl')):
        rs = read(p)
        if p.stem=='eedi_stage0_pool':
            continue
        if p.stem=='eedi_stage4b_reserved':
            other = dict(views(held),cutpoint_id=boundaries(held))
        else:
            other = dict(problem_id={r['problem_id'] for r in rs},cutpoint_id={r['cutpoint_id'] for r in rs})
            if 'problem_text' in rs[0]:
                other.update(normalized={a.normal(r['problem_text']) for r in rs},
                             template={e._template(r['problem_text']) for r in rs})
            if p.stem=='pilot_32':
                other['dialogue_id'] = {private[r['cutpoint_id']]['dialogue_id'] for r in rs}
            elif 'dialogue_id' in rs[0]:
                other['dialogue_id'] = {r['dialogue_id'] for r in rs}
        compare(rel(p),len(rs),other)
    compare('pilot_32.jsonl (Eedi only, all boundaries)',len(pilots),
            dict(views(pilots),cutpoint_id=boundaries(pilots)))
    return chosen,dict(comparisons=checks,distinct={k:len(v) for k,v in actual.items()},
                       pool=rel(B/'eedi_stage0_pool.jsonl'),pool_dialogues=len(pool),
                       pool_problems=len(views(pool)['problem_id']),cutpoint_ids=sorted(coords),
                       membership_in_source_pool=len(actual['dialogue_id'] & pool),
                       reviewed_exclusions=REJECT_B)


def main():
    if not __debug__ or sys.argv[1:] not in ([],['--verify']):
        raise SystemExit(__doc__)
    verify = bool(sys.argv[1:])
    INPUTS.update([Path(a.__file__),Path(e.__file__),DATA/'DATA_REPORT.md'])
    # Pin the calibration evidence separately from any selection criterion.
    runs = DATA.parent/'runs'
    node = runs/'node3_lean_ef'
    INPUTS.update([runs/'new_eval_pilot32/new_rubric.md',node/'score_node3_ef.py',
                   node/'run_out/fork_results.jsonl',ROOT/'validation_story3/scripts/build_stage0_contract.py'])
    for stage in ('audit_s1_tutor','audit_s2_student'):
        folder = node/stage
        INPUTS.update(folder.glob('*_map.json'))
        for filename in ('rubric.md','packets.jsonl','verdicts.jsonl'):
            INPUTS.update(folder.glob('shard_*/'+filename))
    for d in (A,B):
        pins = read(d/'checksums.json')
        assert {p.name for p in d.glob('*.jsonl')} == {k for k in pins if k.endswith('.jsonl')}
        for k,v in pins.items():
            assert a.sha((d/k).read_bytes())==v
            INPUTS.add(d/k)
    tr,ta = train_sample()
    val,tb = eedi_pool()
    # Also test the two new sets against one another, and all Eedi stems
    # against supplemental sealed fingerprints (different source namespaces).
    new = a.Block()
    for r in val:
        new.add(None,[a.fingerprints(r['problem_text'])])
    train_views = a.Block()
    for r in tr:
        train_views.add(r['source_id'],a.hashes(r))
    cross = new.overlap(train_views)
    del cross['ids']
    assert not any(cross.values())
    extra = {}
    for path,g,fam,pids,n in extra_sealed():
        overlap = new.overlap(g)
        del overlap['ids']
        assert not any(overlap.values()),(path,overlap)
        extra[path] = overlap
    tb['supplemental_sealed_text_intersections'] = extra
    ta['sealed_gsm8k_source'] = rel(a.GSM)
    ta['sealed_eduardo_494'] = dict(records=494,distinct_compact=493,
                                      compact_matched_in_test=493)
    audit = dict(seed=SEED,checksum_paths='Relative to validation_v42, includes build and rubric evidence. Excludes checksums.json itself.',
        reviewed_scope='All inspected math manifests. ID-only keys and unrelated datasets cannot establish additional semantic guarantees.',
        rank='ascending SHA256(UTF-8 seed|label|value)',
        train_32_extra=ta,eedi_val_32=tb,
        cross_manifest_text_overlap=cross,
        rules=[
        'Each comparison is new vs exclusion, never old vs old. Source pool membership is required. Paths relative to secsa.',
        'Track A uses zero-based physical train offsets, family_id eduardo:train:<offset>. Exclude bare offsets across both test splits, sealed GSM, v3 history, prior manifests and backup scan. Official test registries contain row_idx and hashes, no family IDs. Both source and transfer compared across both sides.',
        'SHA256 of UTF-8 NFKC casefold split/join with one space. Other views mask numbers including comma and decimal groups, keep only ASCII alphanumerics, or keep only ASCII letters. Each excludes independently. Does not guarantee semantic disjointness.',
        'Supplemental math sealed manifests and key files checked for available IDs, problems, questions and stem hashes. Missing fields have zero available entries, not evidence of text coverage. Story3 compact hashes use its ASCII alphanumeric rule. Whole GSM catalog offsets are namespaced. Unrelated BFCL tool-call data excluded.',
        'Reuse prepare_data.upstream history scan, quality and REJECT. Sample one per empirical midpoint of 32 equal bins of all 10000 pre_solve_rate values using sample|offset. Ties retained. Quartile 1 hardest. Skip recorded review failures. Within each quartile sort by tutor|offset, first four Qwen then Eduardo. Within tutor sort by policy|offset, first two B2 then B5. Fork after two completed tutor turns for T3. Keep metadata private.',
        'Eedi dialogue|InterventionId order. Require unseen question, conversation, normalized stem and build_eedi numeric template. Drop ambiguous modality/choice stems and reviewed failures. Choose minimum rank boundary|InterventionId:MessageSequence among ends 2..14 after tutor context, nonblank prefix, last student message at least six stripped characters, next speaker tutor. Join same-role messages with LF. No future reply content used to sample.',
        'Count all possible student-to-tutor boundaries of reserved dialogues because the registry has no cutpoint IDs. Pilot conversation IDs joined from private metadata. Non-Eedi splits compared on fields present. Distinct Eedi templates do not exclude all near paraphrases.'
        ])
    def emit(name,content):
        path = OUT/name
        if verify:
            assert path.read_bytes()==content.encode(),name
        else:
            path.write_bytes(content.encode())
    def pretty(obj):
        return json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n'
    for name,rows in [('train_32_extra',tr),('eedi_val_32',val)]:
        emit(name+'.jsonl',''.join(a.dump(r)+'\n' for r in rows))
    emit('overlap_audit.json',pretty(audit))
    names = ['build.py','rubric_v2.md','train_32_extra.jsonl','eedi_val_32.jsonl','overlap_audit.json']
    sums = {os.path.relpath(p,OUT):a.sha(p.read_bytes()) for p in INPUTS | {OUT/k for k in names}}
    emit('checksums.json',pretty(sums))
    print('Verified' if verify else 'Built',len(tr),len(val),tb['distinct'],len(sums),'checksums')
    print('Comparisons',len(ta['comparisons']),len(tb['comparisons']),len(extra),'all zero')


if __name__=='__main__':
    main()
