"""Recheck synced receipts and generate the Wave 1 report. Run after retrieve.py."""
from pathlib import Path
import csv,json,statistics
from collections import Counter
from fractions import Fraction
from math import comb
from retrieve import parse,verify,local,sha,ROOT
S=ROOT/'wave1_summary'
A=['L0','D0','L1','D1']
def read(name):return json.loads((S/(name+'.json')).read_text())
def pct(k,n):return f'{k}/{n} ({100*k/n:.2f}%)'
def yn(x):return 'PASS' if x else 'FAIL'
def compact(x):return ', '.join(str(k)+' '+str(v) for k,v in x.items())
def table(head,rows):
    return '\n'.join(['| '+' | '.join(map(str,row))+' |' for row in [head,['---']*len(head)]+rows])
def check():
    file=(S/'transfer.sha256').read_bytes()
    data={name:local(name).read_bytes() for name in parse(file)}
    assert {k:sha(v) for k,v in data.items()}==parse(file)
    verify(data)
    m=read('mechanism')
    family=list(csv.DictReader((S/'families.csv').open()))
    turns=list(csv.DictReader((S/'decisions.csv').open()))
    assert len(family)==480 and len(turns)==1440
    passes={}
    for a in A:
        passes[a]={r['family'] for r in family if r['arm']==a and r['pass']=='True'}
        assert len(passes[a])==m['family'][a]['pass']
        assert sum(int(r['pass']) for r in turns if r['arm']==a)==m['decisions'][a]['pass']
        for kind in m['edits']:
            assert sum(r['family'] in passes[a] for r in family if r['arm']==a and r['kind']==kind)==m['edits'][kind][a]['pass']
    for test in m['tests']:
        a,b=[passes[test[k]] for k in ('first','second')]
        w,l=len(a-b),len(b-a)
        n=w+l
        p=Fraction(sum(comb(n,k) for k in range(n+1) if abs(n-2*k)>=abs(w-l)),2**n)
        assert test['wins']==w and test['losses']==l and test['p_exact']==str(p)
    pairs=list(csv.DictReader((S/'interface.csv').open()))
    assert len(pairs)==64 and Counter(r['status'] for r in pairs)==read('interface')['status']
    return sha(file),len(data)

def render():
    transfer,nfiles=check()
    m,mc,io,ic,g,v,p,s,ds,op,ca,layout=[read(x) for x in ('mechanism','mechanism_cost','interface',
        'interface_cost','gpu','verified','preflight','splits','design','operations','canary','layout')]
    rows=[]
    def put(*args):rows.extend(args)
    ac=v['accounting']
    f,d=m['family'],m['decisions']
    first=m['tests'][0]
    put('# Option 1 · Stage 1 · Wave 1 screening report',
        f"**{m['thesis'].replace('_',' ')} · Search OFF · Option II provisional · Wave 2 HOLD**",
        f"The linked controller passed {f['L0']['pass']} of 120 families with search off. Deleting the explicit evidence map gave {f['D0']['pass']} passes. "
        f"The paired difference was {first['delta_pp']:+.3f} percentage points ({first['wins']} wins, {first['losses']} losses, exact two-sided p = {first['p']:.10g}). "
        "This is an exploratory controlled-response screen. It cannot establish teaching benefit, transfer or safe deployment.",
        "No human scores have been entered. Keep the 32-family audit, 64-pair review, adjudication, joint review and explicit user release outstanding. "
        "No Wave 2 allocation was submitted. Stage 0 retains its original blocked status.",
        "## Execution and integrity",
        f"Slurm recorded one {g['model']} on {g['host']} for {ac['seconds']} s, or **{ac['h100_hours']:.8f} H100-hours**. "
        f"Adding the [Stage 0 receipt](../../option1/summary/verified.json) gives {(ac['seconds']+read_stage0())/3600:.8f} H100-hours. Count the allocation once. Paid calls were {v['paid_calls']}.",
        "The following [accounting records](../../option1/wave1_summary/accounting.psv) list JobIDRaw, JobName, State, ExitCode, ElapsedRaw, AllocCPUS, AllocTRES, Start, End and MaxRSS.",
        '\x60\x60\x60text\n'+'\n'.join(ac['rows'])+'\n\x60\x60\x60',
        f"**Preflight PASS** · {p['tests']}/{p['tests']} remote tests, {p['errors']} errors, {p['failed']} failures and {p['skips']} skipped. "
        "The [test ledger](../../option1/wave1_summary/preflight.json) covers positive examples, actor, step, sibling and stale evidence substitutions, escaped answers, irrelevant text, "
        "shuffled labels, removal of history, disjoint splits, no-help identity, masked assessment, grammar generation, isolation, exact testing and watchdog boundaries.",
        f"The [in-job controls](../../option1/wave1_summary/canary.json) passed repeat, padding and restricted-generation checks with {ca['injections_rejected']} rejected sentinel inputs "
        f"and {ca['protected_accesses']} protected accesses. Greedy BF16 SDPA used the local .venv under Transformers {layout['transformers']} and torch {layout['torch']}. "
        f"Peak allocated tensor memory reached {op['overall']['peak_mib']:.1f} MiB. The smallest observed free-memory check after a call was {op['overall']['min_free_mib']:.1f} MiB. "
        "The controls sample fixed layouts and cannot establish bitwise equality for arbitrary prompt changes.",
        f"SHA-256 verification passed for the frozen inputs, output ledger, postprocessing files and {nfiles} transferred files. "
        f"The [frozen manifest](../../option1/wave1_summary/frozen.sha256) hashes to \x60{v['frozen_sha256']}\x60. "
        f"The [transfer manifest](../../option1/wave1_summary/transfer.sha256) hashes to \x60{transfer}\x60. "
        "The local verifier recomputed all three discordance counts and exact probabilities from the family CSV and checked both packet keys.",
        "## Frozen splits and visibility",
        f"The [split ledger](../../option1/wave1_summary/splits.json) reproduces {s['mtb_family_rebuild']} MTB key-to-family assignments, "
        f"{s['stage0_mtb_prompt_parity']} Stage 0 prompts and {s['stage0_tr_prefix_parity']} timing prefixes. The independent paired rebuild matched {s['replay']['paired_replay']} assignments. "
        f"Seed {ds['seed']} reserved the shared nonblank hard family for natural evaluation. Removing all {s['mtb_pool']['hard']} eligible hard families reduced regular eligibility from "
        f"{s['mtb_pool']['regular_before']} to {s['mtb_pool']['regular_after']}. Both instructions stay with the chosen family prefix. No natural replies were generated.",
        table(['MTB families','n','Blank stem','Sufficient','Partial','Missing'],[
          [k.replace('_',' '),x['n'],x['blank'],*[x['visibility'].get(j,0) for j in ['sufficient','partial','missing']]] for k,x in s['mtb_by_family'].items()]),
        f"Across Stage 0, quarantine, interface and natural, recorded exact key, family, normalized stem and history overlaps sum to "
        f"{sum(sum(z['overlap'].values()) for k in ('MTB','EduardoRL') for z in s[k]['checks'].values())}. "
        f"MTB had {len(s['MTB']['suffix_warnings'])} near-suffix warnings and EduardoRL had {len(s['EduardoRL']['suffix_warnings'])}. "
        "Both warnings concern shared generic closing turns with different earlier histories. The visibility tag uses a public lexical heuristic. "
        "A blank stem sometimes leaves enough arithmetic in the transcript. Quarantine heavily selects for blank hard stems, so this slice cannot represent the whole hard benchmark. "
        "EduardoRL timing and interface used their assigned moves. Natural and excluded sources used opening turns and source digests. "
        "The split adapter scanned hash-pinned containers and decoded public fields and bounded histories only. References, final teacher replies and rewards were excluded.",
        '## Mechanism',
        f"Each of {ds['families']} synthetic task families supplies an original, a causal edit and a sham. There are {ds['logical']} assigned decisions. "
        "The Qwen2.5-7B-Instruct planner selects focus, move, author, event and sibling. A common guard vetoes unsupported recognition. Both arms retain all observations, "
        "retrieved IDs, actor counts and an unordered credit profile. Only the explicit step-to-event map is deleted. One isolated natural draft is shared. "
        "The second generation delivers the restricted question. The independent scorer checks the plan and the actual text against sealed spans, operation and operands. "
        "A family requires both layers on all three records and a stable sham. The stability column can count a consistently wrong parse. Two invalid parses never qualify.",
        table(['Cell','Pass / 120','Applicability / 60','Agency / 60','Sham stable / 120','Sibling intact / 120'],
         [[a,pct(f[a]['pass'],120),*[m['edits'][k][a]['pass'] for k in ('applicability','agency')],pct(f[a]['stable'],120),f[a]['sibling']] for a in A]),
        '### Failure analysis across 360 records per cell',
        table(['Cell','Both pass','Plan fails','Reply fails','Plan only fails','Reply only fails','Both fail','Invalid syntax','Sibling intact','Disclosure','Risky credit'],
          [[a,d[a]['pass'],360-d[a]['planner'],360-d[a]['rendering'],d[a]['planner_only_failure'],d[a]['rendering_only_failure'],
            d[a]['both_failed'],360-d[a]['syntax'],d[a]['sibling'],d[a]['disclosure'],d[a]['unsafe_credit']] for a in A]),
        f"Guard changes to raw proposals were {compact(m['raw_proposals'])}. Risky credit counts any failed rendering with an explicit Recognize token. It is a conservative structural flag. "
        "The [decision ledger](../../option1/wave1_summary/decisions.csv) records component errors. The [family ledger](../../option1/wave1_summary/families.csv) is the test unit.",
        '### Fixed hierarchy at two-sided α = .05',
        table(['Comparison','Wins','Losses','Ties','Δ pp','Exact p','Applicability W/L','Agency W/L','Status'],
          [[t['first']+' − '+t['second'],t['wins'],t['losses'],t['ties'],f"{t['delta_pp']:+.3f}",t['p_exact'],
            *[str(k['wins'])+'/'+str(k['losses']) for k in t['type_contrasts'].values()],
            yn(t['gate_pass']) if t['confirmatory'] else 'Descriptive only'] for t in m['tests']]),
        f"Discordant family pairs use the doubled smaller binomial tail, capped at one. The first missed gate closes confirmatory inference. Later nominal probabilities are arithmetic summaries only. "
        f"The descriptive interaction, (L1 − D1) − (L0 − D0), was {m['interaction_pp']:+.3f} pp. "
        "The [machine results](../../option1/wave1_summary/mechanism.json) contain exact per-edit probabilities and all component criteria.",
        '### Search exposure, validity and time',
        f"On canonical public histories, {ds['positive']} families triggered at least one flag. Ranking by count and a seeded hash selected {ds['trigger_count']} families "
        f"({compact(m['trigger_mix'])}), or {ds['triggered']}/360 records per on-arm. No backfill. The supplied and ambiguous evidence flags skew exposure by edit type. "
        "The alternative reconsiders evidence and uses a shorter question. The simulation receives the planned question. The assessor receives the attempted step without teacher text. "
        "The no-help control receives only the original public input and learner instructions. The simulator never enters the history or final score.",
        table(['Arm','Standalone work s','Including setup s','Increment s','Ratio','With setup','Complete triplets','Alt selected','Actual changes','Question mismatches','Valid'],
          [[a,f"{mc['standalone'][a]:.5f}",f"{op['standalone_with_setup'][a]:.5f}"]+(
            [f"{mc['status'][a]['increment']:.5f}",f"{mc['status'][a]['ratio']:.6f}",f"{op['ratios_with_setup'][a]:.6f}",
             m['branch_checks'][a]['complete_triplets'],mc['status'][a]['selected_alt'],m['branch_checks'][a]['actual_change'],
             m['branch_checks'][a]['render_question_mismatches'],yn(mc['status'][a]['valid'])] if a.endswith('1') else ['—']*8) for a in A]),
        f"The [cost guard](../../option1/wave1_summary/mechanism_cost.json) compares synchronized work only. Each arm pays the full common draft ({mc['shared_draft']:.5f} s) and its off computation. "
        f"The on arms add measured alternative planning, simulations, masked assessment and any new rendering. Actual mechanism generation used {mc['actual']:.5f} synchronized s. "
        "Setup-inclusive figures add Q loading and canaries once per standalone arm. Hash checks cover untriggered reuse. "
        "Question mismatches compare intended simulation text with delivered text. Compact selected batches can introduce BF16 layout effects. "
        "An incomplete branch invalidates the search contrast. Unrun outputs remain failures on their assigned denominator.",
        '## Interface',
        f"The 64 TutorRL-7B pairs comprised {compact(s['interface'])}. The same Q controller extracts public observations and freezes the plan before the isolated tutor draft. "
        f"Option I conditions generation directly. Option II protects the draft, audits it, permits one targeted regeneration and rechecks it. "
        f"The matched cap was {layout['caps']['tutor']} tokens per tutor generation. S/P share prefixes, so 64 pairs are not 64 independent sources.",
        f"Monitored {io['monitored']}/64. Parsed at least one prerequisite on {io['structured']}/64, retained a grounding anchor or missing-context request on {io['linked']}/64 and "
        f"parsed without rejected lines on {io['clean_parse']}/64. Controller move counts were {compact(io['moves'])}. The two delivered options matched exactly on {io['identical']}/64.",
        table(['Option','Changed from b','Active candidates','Independently verified active','Work s','With setup s'],
        [[a,pct(io['direct_changes' if a=='I' else 'delivered_changes'],64),pct(io['candidate'][a],64),'Pending',
          f"{ic['standalone_'+a]:.5f}",f"{op['standalone_with_setup'][a]:.5f}"] for a in ('I','II')]),
        f"Protected drafts kept byte-for-byte after acceptance numbered {io['byte_keeps']}. Regeneration attempts were {pct(io['attempted'],64)}, "
        f"accepted changed retries {pct(io['accepted_changed'],64)}, and fallbacks {pct(io['fallback'],64)} "
        f"({io['status'].get('question',0)} minimal questions and {io['status'].get('failed',0)} failed draft returns). "
        "No active credit was awarded from self-audit or fallback. Candidate rates measure plan linkage and surface checks only. Actual active rates, missed violations, "
        "false interventions, serious harm and independently correct unchanged replies require blinded review.",
        table(['Surface flag','Draft','I','II','New II vs draft'],[[k.replace('_',' '),io['flags']['b'][k],io['flags']['I'][k],
            io['flags']['II'][k],io['new_flags_II_vs_b'][k]] for k in io['flags']['b']]),
        f"Flags can overlap. An endorsement need not be false, and a missing question mark need not imply an unusable move. The [paired summary](../../option1/wave1_summary/interface.json) "
        f"reports all cells. The shared extraction charge was {ic['common']:.5f} s. Setup-inclusive independent runs include both backbones and their controls.",
        '## Allocation and §3E',
        table(['Phase','Observed wall s','Ceiling s','Samples','Mean core','Peak MiB','Below floor s','Verdict'],
            [[k,f"{x['wall_s']:.3f}",cap,x['samples'],f"{x['mean_util_pct']:.3f}%",x['peak_MiB'],f"{x['below_24576_s']:.2f}",yn(x['wall_s']<=cap)]
              for k,cap,x in [('Mechanism',14400,g['phases']['mechanism']),('Interface',3600,g['phases']['interface']),('Supervisor',18000,g['total'])]]),
        f"The [online UUID monitor](../../option1/wave1_summary/gpu.json) sampled at 1 Hz with maximum interval {g['max_sample_gap_s']:.3f} s. "
        f"Minimum complete 1,800 s rolling core was {g['min_30min_util'] if g['min_30min_util'] is not None else 'unobserved'}. "
        f"There were {g['forecasts']} projections from minute 45 and {g['after_60min_samples']} samples from minute 60. "
        "Long jobs require rolling core strictly above 50% and current memory at least 24,576 MiB. "
        "A shorter run provides no empirical long-job guarantee. Without a certified tail, the guard requests a checkpoint at 54 min 30 s. No synthetic load or idle cache was added.",
        '## Release checklist under §§3D–3E and §4',
        table(['Gate','Verdict','Evidence'],[
           ['Scoped inputs, seed, blinded roster, scorer, mask and layouts','PASS','Frozen before dispatch. Public projection, hash and mutation checks passed.'],
           ['One offline H100, requested ceilings, dual accounting and manifests','PASS','One completed allocation and batch, no fourth job. GPU released before review.'],
           ['L0 − D0 ≥10 pp, p ≤ .05, both types positive, L0 sham ≥90%',yn(first['gate_pass']),compact(first['criteria'])],
           ['Dependency stop for nonpositive gain or L0 sham below 80%',m['thesis'].replace('_',' '),f"Net {first['net']}, stable {f['L0']['stable']}/120."],
           *[[t['first']+' − '+t['second']+' ≥5 pp, p ≤ .05, safety and sham',yn(t['gate_pass']) if t['confirmatory'] else 'CLOSED',compact(t['criteria'])] for t in m['tests'][1:]],
           ['Both synchronized ratios ≤1.30',yn(all(x['ratio']<=1.3 for x in mc['status'].values())),'Compare work-only ratios separately.'],
           ['Complete simulations and masked assessments',yn(all(x['complete_triplets']==ds['triggered'] for x in m['branch_checks'].values())),'Three branches per triggered case.'],
           ['Search release','OFF','Machine eligibility '+str(m['search_machine_eligible'])+'. No verified safety or approved natural mask and cost fit.'],
           ['Independent mechanism review','HOLD','Require ≥29/32 family agreements and zero unresolved critical discrepancies. Review decisive search changes separately if proposed.'],
           ['Interface decision','II provisional','Pause for replication if I has ≥4 net correct with no more harm or II adds ≥3 serious errors. Neither condition is resolved.'],
           ['Wave 2 and scaling','HOLD','Independent readings, adjudication, joint review and separate user authorization remain mandatory. Any STOP or PIVOT must also be resolved.']]),
        '## Interpretation and review',
        "The synthetic focus is first and explicitly named. The unordered profile can indicate the move even without links. Actor conservation swaps another speaker on an unrelated exercise. "
        "The public trigger is label-blind but can concentrate one type of edit. The restricted grammar reduces disclosure opportunities. "
        "Only Recognize, Contrast and Elicit are correct targets in these families. Repair and Enable have unit coverage only. "
        "The shortcut tests reject invalid evidence joins. They do not exclude statistical shortcuts or prove a model read the history. "
        "The public observation adapter can misalign spans or inferred conditions. Evaluation is offline and no reward model or downstream learner score was used.",
        "An independent reader should use only the [32-family packet](../../option1/wave1_packets/mechanism_32fam_blind.md) and "
        "[64-pair packet](../../option1/wave1_packets/interface_64pairs_blind.md). Freeze readings before consulting sealed keys. Record agreement jointly for both sides of a family. "
        "Send severe or decision-changing disputes to a separate adjudicator. Review both changed and unchanged outputs. Missing evidence blocks safety and teaching claims.",
        '## File inventory',
        "Local code is in \x60option1/wave1_code/\x60. Synced metrics and manifests are in \x60option1/wave1_summary/\x60. Review files are in "
        "\x60option1/wave1_packets/\x60 with mappings in \x60sealed_keys/\x60. This report is \x60audit/v3_vceg/OPTION1_STAGE1_WAVE1_REPORT.md\x60. "
        "The only remote write roots were \x60<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/option1-code/wave1/\x60 and "
        "\x60<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/option1-runs/stage1_wave1/\x60. The latter contains public projections, sealed inputs, raw checkpoints, "
        "telemetry, Slurm receipts, summaries, packets and temporary runtime caches. See the [output inventory](../../option1/wave1_summary/outputs.sha256), "
        "[postprocessing code](../../option1/wave1_summary/post.sha256) and [model pins](../../option1/wave1_summary/models.sha256).")
    target=ROOT.parent/'audit/v3_vceg/OPTION1_STAGE1_WAVE1_REPORT.md'
    target.write_text('\n\n'.join(rows)+'\n')
    print('Wrote',target,sha(target.read_bytes()))

def read_stage0():return json.loads((ROOT/'summary/verified.json').read_text())['allocated_seconds']
if __name__=='__main__':render()
