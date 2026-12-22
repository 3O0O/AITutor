"""Build human and machine-readable decisions from the locked tables."""
import hashlib, json, re
from pathlib import Path
import pandas as pd
import numpy as np
from .common import frozen, CFG, inroot, save
from .models import ALL
def readj(path):return json.loads(inroot(path).read_text())
def csv(name):return pd.read_csv(inroot('results/'+name+'.csv'),dtype={'group':str})
def sha(path):return hashlib.sha256(inroot(path).read_bytes()).hexdigest()
def fmt(v,k=6):return '—' if pd.isna(v) else f'{v:.{k}f}'
def ci(r,name='mean',mult=1,digits=6):
    prefix=name+'_' if name!='mean' else ''
    u=[fmt(r[c]*mult,digits) for c in (name,prefix+'lo',prefix+'hi')]
    return '—' if u[0]=='—' else f'{u[0]} [{u[1]}, {u[2]}]'
def pct(r,k='mean'):return ci(r,k,100,2)
def run():
    frozen()
    qa=[]
    for i in range(1,5):
        r=readj(str(next(Path('logs').glob(f'figures{i}*_qa.json'))))
        assert not (r['overlaps'] or r['clipped'] or r['warnings'])
        assert all(sha('results/'+p)==v for p,v in r['input_sha256'].items())
        assert np.allclose(r['dpi'],300,atol=.01)
        qa.append(r)
    t1=readj('results/track1_verdict.json');t2=readj('results/t2_verdict.json')
    tcheck=readj('results/t2_verified.json'); assert sum('/' in k for k in tcheck)==8
    api=readj('results/llm_control_status.json')
    g=readj('audit/gate0_diagnostics.json'); mf=readj('audit/data_manifest.json')
    assert mf['checks']=='PASS' and mf['tests']==25 and mf['protocol_sha256']==sha('PROTOCOL.md')
    time=readj('audit/sb_time_audit.json')['subjects']
    for sec in ('quant','verbal'):
        for h in ('H0','H1a','H1b','H2','H2V'):
            assert time[sec]['rows'][h]['actual_later']==0
    d=csv('plot1'); s=csv('track1_metrics'); c=csv('gate1_comparison'); a=csv('gate2_divergence')
    v=t1['quant']; v1=v['gate1']; v2=v['gate2']
    data=dict(version=CFG['version'],protocol=mf['protocol_sha256'],unit_tests='25/25 PASS',
          automated_decision=v['automatic_verdict'],human_status=v['gate0']['human'],
          scale_up=False if v['overall']!='PASS' else v['automatic_verdict']=='CONDITIONAL GO',
          track1=t1,track2=t2,health=api,figures_checked=len(qa))
    save(data,'results/verdict.json')
    diagnostics=[d.rename(columns={'section':'dataset'}).assign(mode='primary')]
    for source in ('XES3G5M','MOOCRadar'):
        diagnostics.append(csv('t2_'+source).rename(columns={'axis':'panel','value':'mean'}))
    pd.concat(diagnostics,ignore_index=True).to_csv(inroot('results/diagnostic_curves.csv'),index=False)
    out=[]
    def line(st=''):out.extend([str(st),''])
    def table(labels,values):
        out.extend(['| '+' | '.join(labels)+' |','|'+'|'.join(['---']*len(labels))+'|'])
        for r in values:
            assert len(r)==len(labels)
            out.append('| '+' | '.join(str(u) for u in r)+' |')
        out.append('')
    def one(panel,group,m,metric='bs',sec='quant'):
        z=d[(d.section==sec)&(d.panel==panel)&(d.group==str(group))&(d.model==m)&(d.metric==metric)]
        assert len(z)==1,(panel,group,m,metric)
        return z.iloc[0]
    def vs(m,sample='H2',sec='quant'):
        return c[(c.section==sec)&(c['sample']==sample)&(c.baseline==m)].iloc[0]
    def score(m,sec='quant'):
        return s[(s.section==sec)&(s.endpoint=='H2')&(s.model==m)].iloc[0]
    line('# TS-Diag-Gate v1.0 | Evidence after a successful retry')
    line('**Decision for this run — do not scale the proposed assistance-aware dual-timescale predictor.** A successful retry left 119 failures among 484 Quant posttest opportunities. The selected comparator outperformed M2 on average. The paired upper confidence limit on improvement was 0.001224, far below the locked 0.010 threshold. This screen does not resolve whether actual randomized withdrawal of help changes learning.')
    line('The CPU suite passed its software and data checks. Human Gate 0 remains **PENDING HUMAN AUDIT**. The automatic decision is **'+v['automatic_verdict']+'**. No NARROW, PIVOT, policy PASS or conditional GO was earned. The conclusion is specific to these observed help proxies, prefixes, targets and readouts.')
    table(['Checkpoint','Result','Consequence'],[
        ['Gate 0 automated','4/4 volume floors met','The verification and coverage tests below still apply'],
        ['Gate 0 independent review','No human scores entered','Do not certify the semantic alignment or provenance proxy'],
        ['Gate 1','FAIL at first comparison','The A2 test was never unlocked. All further contrasts are descriptive'],
        ['Gate 1 G2 / later evidence','No NARROW or PIVOT','Neither the prespecified subgroup nor observed updates establish an advantage'],
        ['Gate 2','FAIL','Divergence from the ledger and equal-coverage improvements fall short'],
        ['Track 2',t2['signal']+' / '+t2['adaptive'],'Insufficient generalizable gain from longer or adaptive windows'],
        ['Frontier control',api['status'],'No student requests, no frontier comparison']])
    line('## Freeze and inference')
    line(f"Frozen {mf['freeze_utc']}. Protocol SHA-256 `{mf['protocol_sha256']}`. StudentBench Git commit `{mf['SB_commit']}`. [Protocol](PROTOCOL.md) · [configuration](config.yaml) · [input manifests](audit/data_manifest.json) · [test transcript](logs/tests.log). This is a prespecified reanalysis of previously explored public releases.")
    line('For StudentBench, n counts eligible concept anchors and N counts anonymous within-section session IDs. The [pinned README](https://huggingface.co/datasets/handshake-ai-research/studentbench/blob/'+mf['SB_commit']+'/README.md) disallows inferring person links from task numbers. Quant and Verbal never share fitted parameters or statistics. Five folds isolate these IDs, with three training folds and one validation fold per test fold. Person-level isolation across sessions cannot be verified. Repeated opportunities within each key remain together in all 10,000 paired percentile bootstrap draws. Estimates average within key first, then across keys. Matched fade budgets and transition cell counts use opportunities. Intervals condition on the fitted out-of-fold predictions. Rows with fewer than 30 clusters are descriptive only. Brier gains are loss of the comparator minus loss of the candidate.')
    line('## Gate 0 | What the logs support')
    table(['Measure','Quant','Verbal'],([k]+[str(vv['hits'])+'/'+str(vv['base'])+' ('+fmt(100*vv['rate'],2)+'%)' for vv in [g['subjects'][x]['rates'][k] for x in ('quant','verbal')]] for k in ['key.ok','mechanically_broken','single_canonical_evidence','R.pre_first_tutor','R.cue','R.student_first_repeat','R.ambiguous','H1a.new_ai','H1a.new_chat','H1a.cross']))
    line('The original 513/335/126 Quant alignment was reproduced. The stricter pipeline retains 484/321/119 including one skipped formal posttest counted as a failure. All 27 pre/post pairs match on bank metadata in each subject. Practice linkage still depends on the lesson plan. Five focal prompts were identical to the pretest prompt. None matched the paired posttest at the lexical threshold. The analytic indices and exclusions are documented in [extraction notes](audit/sb_methods.md) and [flow counts](audit/cohort_flow.csv).')
    line('Only one Quant H2 anchor lacked a recorded tutor message on the focal practice. This leaves almost no unassisted contrast. The 60 independent-session blind entries therefore comprise G0/G1/G2/G3 counts of 1/25/19/15. GX was excluded from the review strata. Two graphics are included separately. [Reviewer guidance](audit/gate0_review.md) · [blind packet](audit/gate0_blind60.csv) · [blank forms](audit/gate0_annotation_template.csv). Keep the separate owner-only linkage file out of review. No invented ratings or agreement. The floors are 48/60 valid and aligned, 45/60 source identifiable, and κ ≥ 0.60.')
    line('Automatic Quant counts versus floors were 321/250 session keys, 119/75 failures, 268/100 order-distinguishable prefixes and 1,102/100 new attempts without detected new-item aid. Exactly 35 of the 1,102 had no tutor message at all after recovery and before the next submission. They represent 28 sessions. This strict sensitivity cannot support a stable withdrawal inference.')
    line('The [field dictionary](https://huggingface.co/datasets/handshake-ai-research/studentbench/blob/'+mf['SB_commit']+'/field_dictionary.csv) specifies trajectory_position as the causal sequence. In 287 of 484 Quant H2 prefixes a later tutor response had an earlier elapsed timestamp. Sorting by that clock risks exposing the response to the predictor. The separate [clock audit](audit/sb_time_audit.json) found zero later-timestamped model inputs at all five landmarks in both subjects.')
    line('## Curve 1 | How much history is available?')
    w=[]
    for h in CFG['track1_windows']:
        r=one('window',h,'obs','support')
        w.append([h,f'{r.n}/{r.N}',fmt(r['mean'],2)]+[ci(one('window',h,m)) for m in ['B3','B6','M2','A2']])
    table(['Max L','Support n/N','Mean used','B3','EWMA','M2','A2'],w)
    line('Each column scores the same 484 anchors. Only six have ten or more blocks, from five sessions. On the entire cohort, ALL improves over L=1 by 0.000255 [−0.005980, 0.006705]. No conclusion about genuinely long conversations follows from this flat curve. [Matched comparisons](results/lookback_paired.csv).')
    line('## Curve 2 | Prediction landmarks and subsequent failure')
    def horizonrows():
        for sec in ('quant','verbal'):
            for p,h in [('horizon',x) for x in ['H0','H1a','H1b','H2']]+[('sensitivity','strict_clean'),('sensitivity','attempted_post')]+[('matched',x) for x in ['H1a','H1b','H2']]:
                get=lambda k,m='M2':one(p,h,m,k,sec)
                f=get('failure','obs');fm=get('fmr')
                yield [sec,p+' '+h,f'{f.n}/{f.N}',pct(f),ci(get('bs','Bstar')),ci(get('bs')),pct(get('coverage')),pct(fm),f'{fm.n}/{fm.N}']
    table(['Subject','Cohort','n/N','Observed failure %','Bstar Brier','M2 Brier','M2 p≥.8 %','Failures among p≥.8 %','Called n/N'],horizonrows())
    line('H0 forecasts the next same-item retry at first error. H1a, H1b and H2 use only history through first recovery. H1a and H1b share the same next-item outcome by construction on matched rows, although models are refit on different training cohorts. H2 is the paired formal test within the same session. Differences across unmatched horizons cannot identify forgetting. The observed post-recovery failure rate is also the error of calling every recovered learner proficient. Rates weight sessions equally, so 119/484 (24.59% per opportunity) corresponds to 24.84% per session.')
    table(['Subject','Paired n/N','Brier at R','Brier at V','R minus V [95% CI]'],([sec,str(x['n'])+'/'+str(x['N']),ci(one('update','R','M2',sec=sec)),ci(one('update','V','M2',sec=sec)),ci(x)] for sec in ('quant','verbal') for x in [t1[sec]['gate1']['update']]))
    line('R and V models use identical paired training and test anchors for this comparison. V observes the new first response. The decision to offer another problem was not randomized. Using the complete R training cohort as a sensitivity gives '+ci(one('sensitivity','allR-V','M2','gain'))+' on the same Quant test anchors.')
    line('## Curve 3 | Where does M2 help?')
    def regimes():
        for p,groups in [('regime',['G0','G1','G2','G3','GX']),('volatility',['short','stable','moderate','volatile'])]:
            for h in groups:
                f=one(p,h,'obs','failure');gain=one(p,h,'M2','gain')
                yield [h,f'{f.n}/{f.N}',pct(f),ci(one(p,h,'Bstar')),ci(one(p,h,'M2')),ci(gain) if f.N>=30 else fmt(gain['mean'])+' descriptive']
    table(['Quant H2','n/N','Observed failure %','Bstar Brier','M2 Brier','Gain'],regimes())
    line('G0 and G1 have two attempts without an explicit cue, respectively without or with tutor messages. G2 has at least three submissions and no explicit cue. G3 contains an explicit cue. GX flags uncertain attribution. Volatility is the mean absolute change in the three-level proxy. Only 11 sessions occupy the apparently favorable high-volatility bucket. This bucket cannot qualify for NARROW. A one-session bootstrap can be degenerate and carries no inferential weight.')
    line('## Gate 1 | Testing sequential evidence')
    line('Only Quant H2 is primary. Bstar and Bstatic are validation choices made independently for each fold. Bstar selected B7, B2, B1, B1 and B1 respectively. B5 is a ledger heuristic. M2 is a deterministic state recurrence with a logistic readout. Its slow evidence and recent assistance state are behavioral summaries. The cohort does not establish separate latent mechanisms.')
    table(['Quant H2','Brier [95% CI]','Gain over comparator [95% CI]','Log loss','Error %','AUROC','ECE','FMR %','p≥.8 n/N'],([m,ci(r,'bs'),ci(vs(m)) if m!='M2' else 'reference',fmt(r.ll),fmt(100*r.error,2),fmt(r.auroc,4),fmt(r.ece,4),fmt(100*r.fmr,2),str(r.n_fade)+'/'+str(r.N_fade)] for m in ALL+['Bstar','Bstatic'] for r in [score(m)]))
    line('B0 uses training prevalence. B1 uses pretest and difficulty/format, B2 adds attempts, B3 aggregates visible evidence, and B4 uses boosted trees. B5–B7 add the ledger, recency average and Bayesian tracing. M0 removes help from the recurrence, M1 ties the two time scales. A1 averages 20 permutations of the intact history before the fixed last block, weighted once per original training record. A2 aggregates unordered evidence. [All calibration, coverage, error, log loss and event-weighted estimates](results/track1_metrics.csv) · [fold choices](results/fold_choices.csv).')
    line('The first test required at least 0.010 gain and a positive 95% lower bound. It failed. A2 had a favorable nominal interval, but the 0.005 threshold was missed and the gatekeeping sequence stopped earlier. Gains over shuffled histories and over the one-timescale model were also too small to attribute practical benefit to order. M2 won only two folds. Log loss increased by '+fmt(score('M2').ll-score('Bstar').ll)+' versus the 0.005 tolerance.')
    table(['Test','n/N','Brier gain [95% CI]'],([sec+' '+sample+' vs '+m,f'{z.n}/{z.N}',ci(z)] for sec,sample,m in [('quant','G2','Bstar'),('quant','G2','A2'),('quant','permutable','Bstar'),('quant','permutable','A1'),('quant','attempted','Bstar'),('quant','pair_holdout','B3'),('quant','pair_holdout','A2'),('verbal','H2','Bstar'),('verbal','H2','A2')] for z in [vs(m,sample,sec)]))
    line('Within G2 the Holm-adjusted two-sided cluster-bootstrap tail areas were '+', '.join(fmt(x,5) for x in v1['g2_holm'])+' versus Bstar and A2. The ≥0.015 subgroup threshold and ≥0.020 NARROW threshold were missed. Pair sensitivity excludes the held-out pair bucket from training and validation as well as isolating session IDs. Verbal has only 113 anchors from 100 sessions. Comparisons outside the gatekeeping procedure are descriptive.')
    line('## Gate 2 | Model decisions against logged outcomes')
    line('For the primary decision rule a shared monotone validation-calibration procedure precedes thresholds 0.50 and 0.80. Raw scores and other thresholds are sensitivities. More means a move toward stronger support, including fade to probe. Matched risk uses a common number of top-ranked opportunities equal to the M2 fade count with fractional allocation at ties. The matched risk differences and their intervals are in percentage points. Cluster resampling keeps the OOF ranks fixed.')
    a=a[a.section=='quant']
    table(['Policy','Thresholds','Compared with','Changed n/N','q % [95% CI]','More %','Less %','Fade budget %','Base risk %','M2 risk %','Risk reduction pp [95% CI]'],
        ([z.method,f'{z.low:.2f}/{z.high:.2f}',z.baseline,f'{z.changed}/{z.N_changed}',pct(z,'q'),fmt(z.more*100,2),fmt(z.less*100,2),fmt(z.ours_fade_coverage*100,2),fmt(z.matched_base_risk*100,2),fmt(z.matched_ours_risk*100,2),f'{100*z.matched_gain:.2f} [{100*z.matched_lo:.2f}, {100*z.matched_hi:.2f}]'] for _,z in a.iterrows() if z.method=='cal' or z.baseline=='Bstar'))
    line('q averages each session equally. The 83 disagreements with Bstar represent 17.15% of 484 opportunities and 16.61% when sessions receive equal weight. Rows below are baseline actions and columns are M2 actions. Both axes follow the same calibrated rule.')
    q=csv('oof_predictions/quant_H2')
    y0=np.digitize(q.Bstar_cal,[.5,.8]); y1=np.digitize(q.M2_cal,[.5,.8])
    labels=['Escalate','Probe','Fade']
    table(['Bstar to M2']+labels,([lab]+[int(((y0==j)&(y1==k)).sum()) for k in range(3)] for j,lab in enumerate(labels)))
    line('Of 83 differences, 80 exchange probe and fade. No case moves to escalate from another baseline action. The ≥3% changes in both directions do not demonstrate better rescue. The ledger disagreement of 5.87% is below 15%. At the primary equal-coverage budget the gain is one fewer error among 131 selected opportunities, below 3 pp. These are observational selection differences. They do not measure the effect of delivering either action.')
    shift=csv('mismatch').iloc[0]
    line('Expected gain after uniform mismatch of M2 predictions within difficulty is '+fmt(shift.mismatched_gain)+' ['+fmt(shift.lo)+', '+fmt(shift.hi)+']. The original gain is already negative. Its fraction lost is undefined and cannot meet the ≥50% gate. [All transitions, raw and calibrated results](results/gate2_divergence.csv) · [mismatch calculations](results/mismatch.csv).')
    line(inroot('results/t2_report.md').read_text().strip())
    line('### Exploratory split check')
    line('This diagnostic was added after seeing the calendar reversal. It does not enter the verdict. Here “seen” means the training cohort contained the question. Every test target is still new to the test student at strictly earlier timestamps.')
    table(['Data','Split','Training question','n/N','T6 gain [95% CI]'],([z.dataset,z['mode'],z.training_item,f'{z.n}/{z.N}',f'{z.value:.6f} [{z.lo:.6f}, {z.hi:.6f}]'] for _,z in csv('calendar_descriptive').iterrows()))
    line('Only 810 calendar test events in XES used a training question. Effects on both XES strata are negative in that split, with considerable uncertainty on familiar questions. The change in students, content and calendar period prevents attribution to time or question novelty alone.')
    line('## Verification, deviations and reproducibility')
    line(f"All 25 software checks passed, including prefix perturbations, tied timestamps, cross-fitted difficulty and held-out outcomes. The audit reconciled 24 StudentBench OOF tables and all eight general Track 2 cells plus 1,000 terminal predictions. A finite test suite cannot certify unobserved individual identity, the meaning of assistance or the validity of a generated key. The older StudentBench extraction was rechecked, and the final derived input hash was verified against the input consumed by the models.")
    line('One health probe with no student content returned HTTP '+str(api.get('http_status'))+'. The provider error is recorded below with its masked key token removed. No student transcript was sent and no LLM ranking is available.')
    line('~~~json\n'+api['error']+'\n~~~')
    line('Track 2 was rebuilt after raising the logistic iteration limit to resolve convergence warnings and completing the report writer. Selection thresholds, model families and data partitions were unchanged. The complete final run and its row checks are in [training log](logs/t2_run.log) and [verification](results/t2_verified.json).')
    line(f"The four 300 dpi PNGs were visually inspected. Bounding-box checks covered {sum(z['text_count'] for z in qa)} text elements and found zero label overlaps or clipping. The [protocol](PROTOCOL.md) and [configuration](config.yaml) remain fixed. CPU reproduction from this directory uses the pinned bare cache. Health status is reused if present. Only rerun in an analysis copy if preserving the current checksums or completed reviewer files.")
    line('~~~sh\nMPLCONFIGDIR=/tmp/mpl_ts_diag PYTHONDONTWRITEBYTECODE=1 ../longtutor/.venv/bin/python run.py\nshasum -a 256 -c checksums.sha256\n~~~')
    line('## Evidence files')
    line('[All diagnostic curves](results/diagnostic_curves.csv) · [predictions](results/oof_predictions/) · [gate comparisons](results/gate1_comparison.csv) · [decision table](results/gate2_divergence.csv) · [verdict](results/verdict.json) · [health probe](results/llm_control_status.json) · [SHA-256 inventory](checksums.sha256).')
    line('The lookback and paired-update cohorts use within-section IDs. Only six Quant opportunities from five sessions have ten blocks. Posttest and earlier-task samples differ. Neither the real data nor these tests supply alternative outcomes for a change of action. The strongest eligible baseline is selected using validation data in each fold. All calculations use the frozen thresholds. The calendar split by familiar versus unseen training questions is exploratory.')
    line('## Figures')
    for name in ('fig1_lookback_curves','fig2_horizon_transfer','fig3_failure_regimes','fig4_decisions_ablation'):
        line(' · '.join(f'[{name}.{ext}](figures/{name}.{ext})' for ext in ['pdf','svg','png']))
    line('**Research decision.** Keep the recovery-failure and measurement diagnostics. These data do not support scaling the proposed recurrence or interpreting a decision change as a teaching effect. A future causal test would require semantically verified, previously unseen opportunities scheduled independently of the predictor, with variation in safe assistance and subsequent performance. A fresh protocol would be needed for such a test.')
    inroot('REPORT.md').write_text('\n'.join(out)+'\n')
if __name__=='__main__':run()
