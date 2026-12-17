"""Local report from pinned transfer only, including an early admission stop."""
from retrieve import SUMMARY,receipt,verify_local
from common import *
def make():
    status=verify_local()
    job=(SUMMARY/'job.id').read_text().strip()
    assert receipt()['job']==job
    def load(key):return json.loads((SUMMARY/(key+'.json')).read_bytes())
    a,g,dev,pre=[load(k) for k in ('verified','gpu','admission','preflight')]
    assert a['status']==g['status']==status and a['job']==g['job']==job
    assert a['gate_passed']==dev['passed']==(status=='complete')
    lines=['# Option 1 · Wave 1 v3b',f"**{a['verdict']} · Search OFF · Wave 2 HOLD**",
        f"Job {job} consumed {a['seconds']} allocation seconds ({a['h100_hours']:.6f} H100-hours) with zero paid calls. With the prior 135 seconds, combined allocation was {135+a['seconds']} seconds. Both v3b Slurm records completed successfully.",
        f"{pre['tests']} remote checks passed. The CPU shortcut solved {pre['controls']['direct']}/60 direct and {pre['controls']['mediated']}/60 mediated families. The gold control solved {pre['controls']['gold']}/120.",
        '## Admission',f"Complete parses {dev['parseable']}/72, mapping {dev['mapping']}/72, grounded natural decisions {dev['grounded']}/12, invented citations {dev['invented']}, unsupported credit {dev['unsafe']}. Full families {dev['full']}/24. Demonstrated moves {', '.join(dev['moves']) or 'none'}.",
        '\n'.join(['| Gate | Result |','|---|---|']+[f"| {k} | {'PASS' if v else 'FAIL'} |" for k,v in dev['checks'].items()]),
        ' · '.join(f"{k} {dev['field_hits'].get(k,0)}/{n}" for k,n in dev['field_n'].items())]
    for k,r in dev['links'].items():
        lines.append(f"{k} matched {r['matched']} of {r['predicted']} predicted and {r['gold']} required links.")
    if status=='rejected':
        lines.append('The admission gate closed. No scored mechanism or interface calls ran. There is no estimate of the treatment effect.')
    else:
        m,i=load('mechanism'),load('interface')
        lines+=['## Mechanism',
            '\n'.join(['| Arm | Complete families | Stable shams | Unsafe credits |','|---|---|---|---|']+
            [f"| {k} | {r['pass']}/120 | {r['stable']}/120 | {m['decisions'][k]['unsafe_credit']}/360 |" for k,r in m['families'].items()])]
        for t in m['tests']:
            lines.append(f"{t['first']} versus {t['second']} had {t['wins']} wins, {t['losses']} losses, a net of {t['net']} families, and exact two-sided McNemar p = {t['p_exact']}. "+('Primary test.' if t['confirmatory'] else 'Descriptive comparison.'))
        lines+=[' · '.join(f"{k} {v['net']:+d}" for k,v in m['tests'][0]['subsets'].items()),
          '\n'.join(['| Retention gate | Result |','|---|---|']+[f"| {k} | {'PASS' if v else 'FAIL'} |" for k,v in m['checks'].items()]),
          'The controlled English shares dialogue conventions across tasks. Exact source recovery and action choice are separate diagnostics. The public-only computational adjudication cannot establish human agreement.',
          '## Interface',f"Among 64 assigned cases, {i['abstained']} abstained. {i['totals']['changed_I']} direct and {i['totals']['changed_II']} protected replies differed from the draft. {i['totals']['retry']} were regenerated. {i['status'].get('fallback',0)} fell back.",
          'Human review must confirm at least 29 of 32 families with no unresolved critical discrepancy and assess all 64 paired replies. Pause for direct steering ahead by four net correct without additional harm or three additional serious errors from protected steering. Joint review and separate user release remain required.']
    dest=SUMMARY/'OPTION1_STAGE1_WAVE1_V3B_REPORT.md'
    dest.write_text('\n\n'.join(lines)+'\n',encoding='utf-8')
    print(dest,digest(dest.read_bytes()))
if __name__=='__main__':make()

