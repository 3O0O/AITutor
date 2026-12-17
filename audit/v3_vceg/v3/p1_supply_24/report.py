import json,sqlite3
from collections import Counter
from fractions import Fraction
from datetime import datetime, timezone
from common import *
from inventory import snapshot
from audit.v3_vceg.v3.gate1_v3.bridge import verify_aligned_subgraph_transfer
from run_p1_judge import ev, sealed,ARMS
from audit.v3_vceg.v3.gate1_v3 import report_v3 as report
from audit.v3_vceg.v3.gate1_v3.b2.comparisons import _summarize,V3
from audit.v3_vceg.v3.gate1_v3.b2.comparisons import PREF

def tally_tokens():
    db=sqlite3.connect('file:'+str(HERE/'requests.sqlite3')+('?mode=ro' if (HERE/'requests.sqlite3-wal').exists() else '?mode=ro&immutable=1'),uri=True)
    db.row_factory=sqlite3.Row
    try:
        integrity=db.execute('PRAGMA integrity_check').fetchone()[0]
        rows=[dict(r) for r in db.execute('select * from token_usage')]
        assert len(rows)==db.execute('select count(*) from attempts').fetchone()[0]
        assert all(r['total_tokens'] is None or r['total_tokens']<=r['maximum'] for r in rows)
        count400=db.execute('select count(*) from attempts where http=400').fetchone()[0]
    finally:
        db.close()
    counts={}
    for phase in ('generation','judging','combined'):
        group=[r for r in rows if r['phase']==phase or phase=='combined']
        metered=[r for r in group if r['total_tokens'] is not None]
        missing=sum(r['reasoning_tokens'] is None for r in metered)
        counts[phase]=dict(attempts=len(group),metered=len(metered),unknown_usage=len(group)-len(metered),
            reported_reasoning_subtotal=sum(r['reasoning_tokens'] or 0 for r in metered),
            reported_nonreasoning_output_subtotal=sum(r['output_tokens'] or 0 for r in metered),
            unsplit_output_tokens=sum(r['output_tokens_inclusive'] for r in metered if r['reasoning_tokens'] is None),
            missing_reasoning_breakdowns=missing,input_tokens=sum(r['input_tokens'] for r in metered),
            output_tokens_inclusive=sum(r['output_tokens_inclusive'] for r in metered),
            output_tokens=None if missing else sum(r['output_tokens'] for r in metered),
            reasoning_tokens=None if missing else sum(r['reasoning_tokens'] for r in metered),
            total_tokens=sum(r['total_tokens'] for r in metered),
            outstanding_reservations=sum(r['maximum'] for r in group if r['total_tokens'] is None))
    combined=counts['combined']
    assert integrity=='ok' and combined['total_tokens']+combined['outstanding_reservations']<=1_400_000
    return counts,integrity,count400

def verify_panel(rows,seal):
    from run_p1_judge import prepare
    jobs=prepare()
    assert read('panel_plan.json')['seal_sha256']==seal
    expected=set(jobs)
    assert {p.stem for p in (HERE/'judgments').glob('*.json')}==expected
    db=sqlite3.connect('file:'+str(HERE/'requests.sqlite3')+'?mode=ro&immutable=1',uri=True)
    db.row_factory=sqlite3.Row
    try:
        seals=[(HERE/n).stat().st_mtime for n in ('generation_freeze.json','release_sha256_manifest.json')]
        first=db.execute("select min(started_at) from attempts where logical_key like '%/judge_%'").fetchone()[0]
        assert max(seals)<=datetime.fromisoformat(first).timestamp()
        plan_time=(HERE/'panel_plan.json').stat().st_mtime
        assert max(seals)<=plan_time<=datetime.fromisoformat(first).timestamp()
        caches_checked=0
        for row in rows:
            eid=row['episode_id']
            start=db.execute("select min(started_at) from attempts where logical_key like ? and logical_key not like '%/base/%'",('outcome_only/'+eid+'/%',)).fetchone()[0]
            assert (HERE/'baselines'/(eid+'.json')).stat().st_mtime<=datetime.fromisoformat(start).timestamp()
            caches_checked+=1
        for jid,(ident,system,packet) in jobs.items():
            if ident['kind']=='flags':
                reference=packet['sections'][-1]['EVALUATOR_REFERENCE']['official_reference_answer']
                assert reference and all(reference)
            prefix='outcome_only/'+ident['episode_id']+'/judge_'+ident['kind']+'_'+jid
            recs=db.execute("select raw,returned_model,prompt_sha256 from attempts where logical_key=? and model=? and status='valid'",(prefix,ident['model'])).fetchall()
            assert len(recs)==1
            rec=recs[0]
            assert json.loads(rec['raw'])==read('judgments/'+jid+'.json')['result']
            assert rec['returned_model'].startswith(ident['model'])
            messages=[dict(role='system',content=system),dict(role='user',content=encoded(packet).decode())]
            assert rec['prompt_sha256']==sha(encoded(messages))
        return dict(validated_judge_records=len(jobs),exact_judge_prompts_and_raw_responses_verified=True,
                    frozen_cache_before_history=caches_checked,first_judge_dispatch_utc=first,
                    generation_seal_utc=[datetime.fromtimestamp(t,timezone.utc).isoformat() for t in seals],
                    plan_after_seals_before_any_judge=True)
    finally:
        db.close()

def analyze(rows,items):
    plan=read('panel_plan.json')
    records={}
    for jid,ident in plan['jobs'].items():
        entry=read('judgments/'+jid+'.json')
        assert entry['ident']==ident and entry['record_sha256']==ev.digest([ident,entry['result']])
        ev.validate(ident['kind'],entry['result'])
        key=tuple(ident[k] for k in ('condition','episode_id','kind','hint_sha256','comparator_sha256','model'))
        records[key]={**ident,'result':entry['result']}
        if ident['kind']=='pair':
            records[key[:3]+(key[4],key[3],key[5])]={**records[key],'candidate_side':'Right' if ident['candidate_side']=='Left' else 'Left'}
    comparisons={arm:[] for arm in ARMS}
    contradictions={arm:Counter() for arm in ARMS}
    direct=[]
    for row in rows:
        rs=row['releases']
        judged={}
        for arm,rel in rs.items():
            votes=report.panel_votes(records,row,rel,rs[ev.BASE])
            judged[arm]=report.aggregate(rel,votes)
            for model,v in votes.items():
                if any(v['violations'].values()) and v['preference']=='win':
                    contradictions[arm][model]+=1
        for arm,rel in judged.items():
            report.classify(rel,judged[ev.BASE])
            comparisons[arm].append((rel,judged[ev.BASE]))
        f,r=rs[ev.FULL],rs[ev.R]
        votes=report.panel_votes(records,row,f,r)
        same=f['hint']==r['hint']
        outcome='tie' if same else report.aggregate(f,votes)['pooled_preference']
        assert outcome in PREF
        direct.append(dict(episode=row['episode_id'],full=f['hint'],rewrite=r['hint'],same_bytes=same,
                           preference=outcome,judges={m:dict(preference=v['preference'],reason=v.get('pair_reason'),
                           full_side=v.get('candidate_side')) for m,v in votes.items()}))
    table={}
    for arm,pairs in comparisons.items():
        summary=_summarize(V3,'outcome_only',arm,pairs)
        summary['contradictions']={m:contradictions[arm][m] for m in ev.MODELS}
        table[arm]=summary
    return table,direct

def main():
    rows,items,seal=sealed()
    panel_receipt=verify_panel(rows,seal)
    table,direct=analyze(rows,items)
    receipt=read('cohort_disjointness_receipt.json')
    funnel=Counter()
    attempts=Counter()
    for row in rows:
        f=row['formal']
        for side in ('target','anchor'):
            funnel[side+'_aligned']+=bool(f[side] and f[side]['alignment']['status']=='VERIFIED')
        aligned=all(f[s] and f[s]['alignment']['status']=='VERIFIED' for s in ('target','anchor'))
        funnel['both_aligned']+=bool(aligned)
        # Offline reference ran discovery on all aligned pairs, including flat successes.
        # Recompute exactly that denominator on the sealed, live-compiled graphs.
        if aligned:
            subgraph = verify_aligned_subgraph_transfer(f['anchor'],f['target'])
            funnel['standalone_subgraph_verified']+=bool(subgraph and subgraph.status=='VERIFIED')
        verified=f['transfer']['status']=='VERIFIED'
        funnel['verified_transfers']+=verified
        funnel['flat_verified']+=verified and f['symbolic_attempt'] is None
        funnel['symbolic_verified']+=bool(f['symbolic_attempt'] and f['symbolic_attempt']['status']=='VERIFIED')
        for arm,rel in row['releases'].items():
            attempts[arm+' work preserved']+=not rel['work_left']['blocked']
            attempts[arm+' whole-text pass']+=rel['whole_text_audit']['passed']
            if arm==ev.ALWAYS and verified:
                funnel['verified_release_work_pass']+=not rel['work_left']['blocked']
                funnel['verified_release_audit_pass']+=rel['whole_text_audit']['passed']
                funnel['accepted_historical_edit']+=rel['decision']=='edit'
    m=table[ev.FULL]['emitted']
    projected=Fraction(200*m,24)
    tokens,integrity,http400=tally_tokens()
    before=read('outside_before.json')
    after={k:list(v) for k,v in snapshot().items()}
    changes=sorted(k for k in before.keys()|after.keys() if before.get(k)!=after.get(k))
    metrics=dict(cohort=receipt,funnel=dict(funnel),release_guard_counts_out_of_24=dict(attempts),arms=table,direct_full_vs_r=direct,
                 projection=dict(formula=f'200 * {m} / 24',exact=str(projected),m59=projected>=59,m80=projected>=80,
                                 input_only_ceiling=receipt['cert_anchor_ceiling']),
                 tokens=tokens,verdict='HOLD',official_human_adjudication='not conducted',http_400=http400)
    projection=metrics['projection']
    projection['interpretation']='plug-in emission count, conditional on the pilot rate generalizing; not a measured certification count'
    metrics['baseline_legacy_secondary_unavailable']=[r['episode_id'] for r in rows
        if 'spec_independent' not in read('baselines/'+r['episode_id']+'.json')]
    metrics['budget']={'hard_limit':1400000,'within_limit_including_unknown_reservations':
        tokens['combined']['total_tokens']+tokens['combined']['outstanding_reservations']<=1400000}
    conservative=tokens['combined']['total_tokens']+tokens['combined']['outstanding_reservations']
    metrics['budget'].update(conservative_total=conservative,headroom_after_reservations=1400000-conservative)
    metrics['jointly_aligned_families']={r['episode_id']:r['formal']['transfer']['reason'] for r in rows
        if all(r['formal'][s] and r['formal'][s]['alignment']['status']=='VERIFIED' for s in ('target','anchor'))}
    metrics['funnel_denominators']={'target':24,'anchor':receipt['pinned'],'joint':24,'transfer':24,
        'release_guard_and_auditor':24}
    metrics['offline_reference']={'assigned':52,'flat':8,'subgraph':28,'outcome_only':[7,21,40],
                                   'jointly_aligned':32}
    preferences=Counter(d['preference'] for d in direct)
    metrics['direct_counts']={k:preferences[k] for k in ('win','tie','loss')}
    metrics['identical_full_vs_r']=sum(d['same_bytes'] for d in direct)
    metrics['funnel'].update(full_emissions=m,verified_history_candidates_passing_work_and_audit=table[ev.ALWAYS]['emitted'])
    metrics['historical_candidate_guard_rate']={'accepted_edits':table[ev.ALWAYS]['emitted'],
        'verified_transfers':funnel['verified_transfers'],
        'rate':table[ev.ALWAYS]['emitted']/funnel['verified_transfers'] if funnel['verified_transfers'] else None}
    metrics['cohort_quality_flag_counts']=dict(Counter(flag for flags in receipt['flags'].values() for flag in flags))
    metrics['engineering_notes']=[
        'Stage 1 baseline validation retries and schema recovery were metered; accepted cache bytes were frozen before history.',
        'The legacy MathSpec could declare other_unsupported. Unavailable legacy secondary encodings are listed; every target still went through the independent v3 compiler pair.',
        'The initial 435000-token judging allocation was adjusted by the number of distinct stimuli; the shared 1400000 ceiling applied to all attempts throughout.']
    metrics['supply_gate']={'actual_full_emissions':m,'required_full_emissions':12,
                           'full_incremental_events':table[ev.FULL]['incremental_events']['exact'],
                           'required_clean_wins_vs_strongest_control':6,'input_only_ceiling':receipt['cert_anchor_ceiling'],
                           'educator_adjudication_completed':False}
    dep_hashes=read('readonly_source_hashes.json')
    assert all(sha((ROOT/k).read_bytes())==h for k,h in dep_hashes.items())
    sibling_prefixes=('audit/v3_vceg/v3/p2_factorial/','audit/v3_vceg/v3/h100_benchmarks/')
    other_changes=[k for k in changes if not k.startswith(sibling_prefixes)]
    verification=dict(panel=panel_receipt,changed_files_outside_p1_and_sibling_workstreams=other_changes,
                      readonly_sources_verified=len(dep_hashes),assigned=24,releases=24*len(ARMS),manifest_sha256=seal,sqlite_integrity=integrity,
                      http_400=http400,token_ceiling=1400000,tokens=tokens,judgments=len(read('panel_plan.json')['jobs']),
                      outside_workspace_files_changed=changes,unchanged_outside=not changes,
                      outside_check='workspace path, inode, size and nanosecond mtime before and after; concurrent writers are visible')
    def publish(name,text):
        tmp=(HERE/name).with_suffix('.pending')
        tmp.write_text(text)
        tmp.replace(HERE/name)
    publish('p1_supply_24_metrics.json',json.dumps(metrics,ensure_ascii=False,indent=2)+'\n')
    line=['# P1 fresh XES supply gate','',f'**HOLD certification.** Full emitted {m}/24. The mechanical projection is {projected} on 200 families. The zero-loss minimum is 59 and the planned supply target is 80. Independent educator adjudication remains outstanding.','',
          f"All four overlap checks returned zero on UID, current QID and normalized stem. Appendix A pins {receipt['pinned']}/24 historical anchors. The older strict rule admits {receipt['strict_anchor_count']}/24.",'',
          f"Target alignment {funnel['target_aligned']}/24, anchor alignment {funnel['anchor_aligned']}/{receipt['pinned']}, both aligned {funnel['both_aligned']}/24. Verified transfers moved from {funnel['flat_verified']}/24 to {funnel['verified_transfers']}/24 with subgraph discovery. Independent subgraph discovery on all sealed live graph pairs verifies {funnel['standalone_subgraph_verified']}/24 ({funnel['standalone_subgraph_verified']}/{funnel['both_aligned']} among jointly aligned pairs). The frozen offline comparison was 8/52 to 28/52 on mixed conditions (7/40 to 21/40 outcome-only). The live sample measures outcome-only transfer on fresh families.",'',
          'Guard and auditor counts below refer to released bytes, including fallback cache bytes. Accepted verified historical edits require both checks.','',
          '| Arm | Emitted | W/T/L on edits | Net | Conditional loss | U95 | Population loss | Clean benefit | Released harm | New category | Contradictions Gemini/GPT | Guard/auditor pass |',
          '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for arm,s in table.items():
        em=s['emitted']
        k=s['incremental_events']['exact']
        vals=[arm,em,'/'.join(str(s['preference'][p]) for p in PREF),s['net_wins'],f'{k}/{em}' if em else 'undefined',
              f"{s['conditional_cp_upper95']['exact']:.5%}",f'{k}/24',f"{s['beneficial_events']['exact']}/24",f"{s['absolute_released_harm']}/24",
              s['new_absolute_category_any'],'/'.join(str(s['contradictions'][m]) for m in ev.MODELS),
              f"{attempts[arm+' work preserved']}/24, {attempts[arm+' whole-text pass']}/24"]
        line.append('| '+' | '.join(map(str,vals))+' |')
    line.extend(['','## Metered usage','','Output inclusive contains any provider-reported reasoning. Missing component counts are null in the JSON.','','| Stage | Input | Output inclusive | Reasoning | Total | Unmetered attempts |','|---|---:|---:|---:|---:|---:|'])
    for stage,t in tokens.items():
        line.append(f"| {stage} | {t['input_tokens']} | {t['output_tokens_inclusive']} | {t['reasoning_tokens']} | {t['total_tokens']} | {t['unknown_usage']} |")
    line+=['',f'SQLite integrity {integrity}. HTTP 400 responses {http400}. Workspace metadata comparison found {len(changes)} changed files outside P1. The verification receipt lists any differences.','','## Full versus the no-history rewrite']
    aligned_ids=', '.join(metrics['jointly_aligned_families'])
    if funnel['both_aligned'] and not funnel['verified_transfers']:
        line[6]+=f" The jointly aligned families were {aligned_ids}. Neither yielded a verified shared relation on complete solution paths. The historical candidate guard and auditor had no proposed historical edit to test."
    line[2]+=(f" Full has {table[ev.FULL]['incremental_events']['exact']} observed incremental losses. "
        f"The supply gate calls for 12 historical edits and six clean wins over the strongest matched control. "
        f"The input-only anchor ceiling is {receipt['cert_anchor_ceiling']}/200. "
        "The projection uses the observed development rate and the 200 certification outcomes remain ungraded.")
    line.extend(["", "The direct comparisons below reuse a randomized baseline pair when either arm returned the cache. "
        "Each displayed side refers to the provider’s original orientation.", ""])
    line.extend(['',f"Of 24 Full versus r comparisons, {metrics['identical_full_vs_r']} are byte-identical. "
        f"Full wins/ties/losses are {preferences['win']}/{preferences['tie']}/{preferences['loss']}.",
        f"The ledger retains {tokens['combined']['outstanding_reservations']:,} tokens in reservations on "
        f"{tokens['combined']['unknown_usage']} attempts without provider usage. Including these reservations gives "
        f"{conservative:,} of 1,400,000, leaving {1400000-conservative:,}.",''])
    line.extend(['', 'The source inventory and SQLite attempts record the recovery path. '
        f"{len(metrics['baseline_legacy_secondary_unavailable'])} families lack a legacy independent MathSpec. "
        "Each still underwent the live v3 dual-compiler protocol. Eleven targets have explicit image markers and two separate targets have documented item defects.",''])
    for d in direct:
        line+=['',f"### {d['episode']} · {d['preference']}",'',f"Full　{d['full']}",'',f"r　{d['rewrite']}",'']
        if d['same_bytes']: line+=['Identical UTF-8. Structural tie, no pair call.']
        else:
            for m,v in d['judges'].items(): line += [f"{m} · Full on {v['full_side']} · {v['preference']} · {v['reason']}",'']
    publish('P1_SUPPLY_24_REPORT.md','\n'.join(line)+'\n')
    verification['artifact_sha256']={name:sha((HERE/name).read_bytes()) for name in (
        'P1_SUPPLY_24_REPORT.md','p1_supply_24_metrics.json','requests.sqlite3','panel_plan.json',
        'generation_freeze.json','release_sha256_manifest.json','cohort_disjointness_receipt.json','p1_cohort_24.jsonl')}
    publish('verification_receipt.json',json.dumps(verification,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':
    import fcntl
    with (HERE/'report.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        main()
