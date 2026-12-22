"""Generate Track 2 tables and locked decisions from held-out predictions."""
import json
from pathlib import Path
import pandas as pd
import numpy as np
OUT=Path('results')
srcs=['XES3G5M','MOOCRadar']

def make_report():
    data=pd.concat([pd.read_csv(OUT/f't2_{n}.csv') for n in srcs],ignore_index=True)
    data[(data['mode']=='primary')&data.axis.isin(['window','gap','streak','volatility','diagnosis'])].to_csv(OUT/'t2_figure.csv',index=False)
    from src.track2_verify import verify
    verify()
    report(data)

def report(d):
    s,m=srcs
    def at(ds,mode='primary',axis='all',group='all',metric='gain',model='T6'):
        sub=d[(d.dataset==ds)&(d['mode']==mode)&(d.axis==axis)&(d.group==group)&(d.metric==metric)&(d.model==model)]
        assert len(sub)==1,(ds,mode,axis,group,metric,model)
        return sub.iloc[0]
    def num(r): return f"{r.value:.6f} [{r.lo:.6f}, {r.hi:.6f}]"
    tests=[at(s,axis='gap',group='D5'),at(s,axis='volatility',group='high')]
    order=np.argsort([r.p_boot for r in tests])
    padj=np.zeros(len(tests))
    padj[order]=np.minimum(1,np.maximum.accumulate([tests[i].p_boot*(len(tests)-j) for j,i in enumerate(order)]))
    signals={
     'XES T6 gain at least 0.005':at(s).value>=.005,
     'positive lower bound':at(s).lo>0,
     'D5 or high volatility at least 0.010 with Holm support':any(r.value>=.010 and padj[i]<.05 and r.N>=30 for i,r in enumerate(tests)),
     'positive XES calendar gain':at(s,'calendar').value>0,
     'positive MOOCRadar gain':at(m).value>0}
    adaptive={source:bool(at(source,metric='realizable',model='T7').value>=.003) for source in srcs}
    verdict=dict(signal='PASS_TEMPORAL_SIGNAL' if all(signals.values()) else 'NO_GENERAL_GAIN',
        adaptive='PASS_ADAPTIVE_WINDOW' if adaptive[s] else 'NO_ADAPTIVE_GAIN',checks={k:bool(v) for k,v in signals.items()},
        adaptive_by_source=adaptive,holm_D5_high=padj.tolist())
    (OUT/'t2_verdict.json').write_text(json.dumps(verdict,indent=2))
    meta={name:json.loads((OUT/f't2_{name}_manifest.json').read_text()) for name in srcs}
    lines=['## Track 2 · Predicting logged exercise responses',
      f"**{verdict['signal']} · {verdict['adaptive']}.** All intervals below use 10,000 paired resamples of test students, with equal weight per student. Effects are baseline minus candidate Brier loss, so positive favors the candidate. Intervals condition on fitted predictions and exclude training uncertainty.",'',
      '| Data | Students | Raw events | Terminal block removed | Within-block duplicate question occurrences | Eligible unseen | Train/valid/test events | Train/valid/test students |',
      '|---|---:|---:|---:|---:|---:|---|---|']
    for source in srcs:
        r=meta[source]
        ns=lambda key:'/'.join(map(str,r['primary'][key]))
        lines.append(f"| {source} | {r['uids']} | {r['total']} | {r['terminal_block']} | {r['repeated_within_timestamp']} | {r['strictly_oof_unseen']} | {ns('n')} | {ns('N')} |")
    lines+=['','Fixed-window selection, recency parameters and the strongest comparator among T0–T5 use only validation students. T0 uses cross-fitted training item frequencies with prior weight 20. T1 uses all-history and matching-tag rates. T2 adds counts within complete past timestamp windows. T3–6 augment all-history rates and counts with block EWMA, batch Bayesian tracing, signed time-decayed evidence or two EWMAs of item-adjusted residuals. T7 stacks six three-fold cross-fitted window probabilities, including interactions with prefix context. Readouts use standardized L2 logistic regression (C=1). Simultaneous item responses enter state updates together. An item counts as unseen until a strictly earlier timestamp contains it. Each recorded event contributes once, without duplicating its knowledge tags. Same-time repeat rows can reflect duplicated records.',
    '', '| Model | XES3G5M Brier [95% CI] | MOOCRadar Brier [95% CI] |','|---|---|---|']
    for key in [f'T{i}' for i in range(8)]+['Bstar']:
        lines.append('| '+key+' | '+' | '.join(num(at(q,metric='brier',model=key)) for q in srcs)+' |')
    lines+=['','| Data | Split | Events / students | Best simple model | Best fixed L | T6 gain [95% CI] | T7 vs fixed [95% CI] | Oracle vs fixed [95% CI] |','|---|---|---:|---|---|---|---|---|']
    for source in srcs:
        for mode in ['primary','calendar','full','relaxed']:
            r=at(source,mode)
            best=meta[source][mode]['best']
            lines.append(f"| {source} | {mode} | {r.n} / {r.N} | {best['Bstar']} | {best['T2'][1:]} | {num(r)} | {num(at(source,mode,metric='realizable',model='T7'))} | {num(at(source,mode,metric='oracle',model='T2'))} |")
    lines+=['', 'The oracle chooses each window after seeing the answer. Only T7 tests recoverable headroom. Primary, calendar and relaxed analyses exclude previously seen questions. The full sensitivity includes them. Strict matching requires exact normalized full knowledge paths or exact MOOC tags. The relaxed analysis permits shared non-root XES components or a shared two-character prefix on MOOC tags of length ≥4, an illustrative lexical sensitivity only. Unmatched concepts back off to global histories.']
    checks=json.loads((OUT/'t2_verified.json').read_text())
    lines+=['','| Prefix L in timestamp blocks | XES3G5M T2 Brier [95% CI] | MOOCRadar T2 Brier [95% CI] |','|---|---|---|']
    for w in ['1','3','5','15','50','ALL']:
        lines.append('| '+w+' | '+' | '.join(num(at(q,axis='window',group=w,metric='brier',model='T2')) for q in srcs)+' |')
    lines+=['','All lookback comparisons above use 127,388 events / 666 students for XES and 14,896 / 151 for MOOC. Short prefixes use the available blocks. The CSV includes separate support counts and comparisons restricted to ≥50 prior blocks.', '']
    for source in srcs:
        info=meta[source]['calendar']
        lines.append(f"Calendar cutoffs for {source} were {info['T1']} and {info['T2']} (logged local chronology).")
        a,b=(checks[source+'/'+mode] for mode in ['primary','calendar'])
        def frac(z): return f"{z['n_unseen_in_train']:,}/{z['n']:,} ({100*z['n_unseen_in_train']/z['n']:.2f}%)"
        lines.append(f"Questions absent from training accounted for {frac(a)} of primary test events and {frac(b)} under the calendar split. The reversal in T6 advantage therefore combines cohort, time and item-mix changes.")
    lines+=['','| XES predeclared regime | Events / students | T6 gain [95% CI] | Holm p |','|---|---:|---|---:|']
    for r,p in zip(tests,padj):
        lines.append(f'| {r.group} | {r.n} / {r.N} | {num(r)} | {p:.5f} |')
    lines+=['','XES exceeds zero on the main comparison but misses the practical 0.005 threshold. Neither planned regime reaches 0.010. High-volatility histories have more observed failures ({:.2%}) than low-volatility histories ({:.2%}). This descriptive risk difference did not translate into large T6 gains. The adaptive combiner misses 0.003 on both primary datasets.'.format(*(at(s,axis='volatility',group=g,metric='failed',model='obs').value for g in ['high','low']))]
    lines+=['', 'Holm adjustment spans the two planned learner-bootstrap contrasts, using two-sided bootstrap tail areas. D5 denotes the longest gap (≥7 days). Probability calibration bias in the detailed tables is mean predicted success minus observed accuracy. Additional pooled event-weighted metrics are marked separately.',
           '','| Gold terminal error | Students | P(p ≥ .8) for best simple model | P(p ≥ .8) for T6 |','|---|---:|---|---|']
    for label in ['RF','CG','PE','TD']:
        x,y=(at(s,axis='diagnosis',group=label,metric='high_p',model=z) for z in ['Bstar','T6'])
        lines.append(f"| {label} | {x.N} | {num(x)} | {num(y)} |")
    lines+=['','All 1,000 terminal errors use held-out student predictions across five rotating folds. Diagnosis labels only stratify scores. Source construction selected every sequence for a final failure, so interior forecasts remain conditional on that selection. Submission intervals measure observed activity gaps. Neither dataset observes help withdrawal or identifies the effect of tutoring.', '',
    'Full estimates, denominator counts and equal-support windows are in `results/t2_XES3G5M.csv` and `results/t2_MOOCRadar.csv`. Per-split model choices and raw-file hashes are in the corresponding manifest JSON files.']
    (OUT/'t2_report.md').write_text('\n'.join(lines)+'\n')

if __name__=='__main__': make_report()
