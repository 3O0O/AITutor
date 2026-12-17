"""Summarize the completed H100 receipt and bind the manual assessments to observed bytes."""
from datetime import datetime, timezone, timedelta
import json
from statistics import median
import sys
from wave12_report import H, read, evidence, answer, group, table, sha, sides, reasons
from wave7_tables import benchmark_tables

def cst(epoch):
    return datetime.fromtimestamp(epoch,timezone(timedelta(hours=8))).isoformat(timespec="seconds")

inventory=read(H/"wave12_inventory.json")
folder,rows,solvers=evidence(inventory)
job=inventory["diagnostic"]["submitted"]
assert job=="113186" and len(rows)==len(solvers)==25
assert len(inventory["receipt_digests"])==27
assert all(name+"|" in inventory["accounting"] and any(l.startswith(name+"|") and "|COMPLETED|0:0|" in l for l in inventory["accounting"].splitlines()) for name in [job,job+".batch"])
path=folder/"wave12-forensic-review.json"
review=read(path)
assert read(folder/"semantic-review.json")==read(folder/"wave12-publication.json")
sys.path.insert(0,str(H/"wave12_candidate"))
from english_edit import verify_chain
from test_wave6_candidate import context,build_ledger
from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph
cohorts={}
for i,r in sorted(rows.items()):
    note=review["assessments"][str(i)]
    assert sha(r["output"].encode())==note["output_sha256"] and sha(r["baseline"].encode())==note["before_sha256"]
    packet=solvers[i]["pairs"]
    note.update(index=i,track=r["track"],key=r["key"],cohort=group(i),before=r["baseline"],after=r["output"],
        emitted=r["emitted"],target_aligned=r["target_admitted"],anchor_aligned=r["anchor_admitted"],blind_admitted=r["blind_admitted"],
        work_pass=r["work_pass"],whole_text_pass=r["audit_pass"],outcome=r["reason"],verifier_trace=reasons(r),
        solver_answers={k:answer(solvers[i],k) for k in packet},
        varied_proofs={k:p["alignment"].get("wave12_perturbation") for k,p in packet.items()},
        trials={k:r[k+"_attempts"] for k in packet},adapter_abstentions=[c for c in r["calls"] if c.get("adapter_abstention")])
    if r["emitted"]:
        graphs=[ExecutableProblemGraph.from_dict(packet["target"][k]) for k in ("primary","independent")]
        ctx=context(graphs,r["public_problem"])
        ledger=build_ledger(learner_id=r["key"],target_qid=r["key"],target_stem=r["public_problem"],cached_b=r["baseline"])
        assert verify_chain(r["baseline"],r["output"],ledger,r["edit_receipt"],ctx)
        note.update(native_chain_cpu_replayed=True,native_chain_sha256=r["edit_receipt"]["receipt_sha256"],
                    remaining_decisions_by_path=[w["remaining_decisions"] for w in r["cumulative_work"]],
                    human_defects=dict(false_praise=False,false_endorsement=False,unverified_math=False,spoiler=False,wrong_target=False,trivial_leaf=True))
    else:assert r['baseline'].encode()==r['output'].encode()
    calls=[c for c in r["calls"] if c.get("phase")=="lower"]
    def is_literal(c):
        return c.get("wire_error","").startswith(("Do not hardcode pre-computed value","Requested target cannot"))
    note['literal_check_events']=[{k:c[k] for k in ('stage','literal_check_ms','wire_error') if k in c} for c in calls if 'literal_check_ms' in c]
    counts=dict(items=1,lowerings=len(calls),json_parsed=sum(c["json_parsed"] for c in calls),six_field=sum(c["flat_ir"] for c in calls),
        native_expression_pass=sum(c.get("native_validated",False) for c in calls),literal_checks=len(note['literal_check_events']),
        literal_under_1ms=sum(c.get("literal_check_ms",1000)<1 for c in calls),literal_rejections=sum(map(is_literal,calls)),
        invalid_escapes=sum("Invalid \\escape" in c.get("wire_error","") for c in calls),
        compiler_sides=len(sides(r)),sides_admitted=sum(any(t["admitted"] for t in a) for a in sides(r)),
        item_aligned=int(r["blind_admitted"]),work_evaluated=int(r["work_pass"] is not None),work_pass=int(bool(r["work_pass"])),
        audit_evaluated=int(r["audit_pass"] is not None),audit_pass=int(bool(r["audit_pass"])),native_edits=int(r["emitted"]),
        zero_defect_edits=int(r['emitted'] and note['clean']))
    note["counts"]=counts
    cohort=cohorts.setdefault(group(i),{})
    for k,n in counts.items():cohort[k]=cohort.get(k,0)+n

archive=read(H/"outputs/quarantine-wave4/wave7-local-edit-replay.json")["items"]
progress=[]
for i,old in enumerate(archive,20):
    r=rows[i]
    assert old['key']==r['key']
    entry=dict(key=r['key'],public_target=old['human_review']['public_answer'],wave4=old['answers'])
    for wave,j in [(9,113053),(10,113070),(11,113117),(12,113186)]:
        lines=(H/f"outputs/wave6-diagnostics/{j}/wave{wave}-solvers.jsonl").read_text().splitlines()
        src=next(x for x in map(json.loads,lines) if x["key"]==r["key"])
        assert src["stem_sha256"]==sha(r["public_problem"].encode())
        entry[f"wave{wave}"]=answer(src)
    progress.append(entry)

findings=[
"**MathTutorBench.** The literal guard rejected all 12 pinned lowerings that reached the check. None of eight pinned compiler sides was admitted. The five regressions yielded two dual alignments and one native edit. That edit removes a real rate-unit error, but its question can be answered verbatim from the stem. Counting it as clean would still leave 0/4 pinned and only 1/5 regressions.",
"**LongTutor.** No historical anchor achieved dual alignment in 12 items. Only one of 24 individual anchor sides was admitted. The train problem illustrates the separate target gate: both wires solved to 136, but the varied-input query returned SAT. No historical transfer or whole-text edit was authorized.",
"**EduardoRL.** Invalid JSON escapes accounted for 13 of 16 lowerings. One other lowering had a missing delimiter. The two that parsed belonged to the optimization item, and both lacked a bound or attainment certificate. No side was admitted."
]
review.update(job=job,build=inventory['diagnostic']['sha256'],receipt_sha256=inventory['receipt_digests']['receipt.json'],
    solvers_sha256=inventory['receipt_digests']['wave12-solvers.jsonl'],remote_digests=inventory['receipt_digests'],
    pinned=inventory['diagnostic']['pinned'],supplemental=inventory['diagnostic']['supplemental'],
    cohorts=cohorts,regression_progression=progress,findings=findings)
path.write_text(json.dumps(review,ensure_ascii=False,indent=2)+"\n")

scheduler=read(H/"wave12-overnight-scheduler.json")
handoff=scheduler["handoff"]
prefix=["# Wave 12 overnight forensic audit",
    f"Job **{job}** and **{job}.batch** completed with exit **0:0** in **14m 28s**. All 25 numbered records, the combined receipt, and the solver log matched their remote hashes. Paid API use was **0 CA**.",
    f"Build `{review['build']}`. Combined receipt `{review['receipt_sha256']}`. Solver log `{review['solvers_sha256']}`.",
    "**All three tracks remain held.** The publisher recorded three hold decisions. No production release token was written. [Forensic ledger](outputs/wave6-diagnostics/113186/wave12-forensic-review.json) · [Published decisions](outputs/wave6-diagnostics/113186/semantic-review.json)",
    f"Production inventory as of **{inventory['as_of']}**.",
    "## Coordinator handoff",
    f"PID {handoff['previous_pid']} handed off to PID **{handoff['pid']}**. The dispatcher acquired the exclusive lock and its 1,080-minute window runs from {cst(handoff['start_epoch'])} through **{cst(handoff['deadline_epoch'])}**. The process listing contains one dispatcher. The authorized auto-connect check succeeded.",
    "```text\n"+"\n".join(scheduler["ps"])+"\n```",
    "The scheduler ranks TutorRL post-test at 2, MTB controls and their rewards at 20–22, LongTutor strong, baselines and controls at 31–33, and the subsequent Eduardo tutor work at 40–45. Optional Omni-Edu MTB starts at 100. The dispatcher selects the highest ready task in an unoccupied track. Strong completion is required for the LongTutor baselines. The ignore-response implementation uses the VCEG opener and shares its release gate. Eduardo-4b remains independently eligible after higher-priority work. The MTB hold left optional job 113260 in place.",
    f"LongTutor B0’s completion marker records {scheduler['B0_marker']['rows']} rows. Its last slice was {scheduler['B0_last_job']['id']}. Live queue and accounting use the production inventory snapshot. [Handoff snapshot](wave12-overnight-scheduler.json)",
    "## Source-literal pre-check",
    table(["Cohort","Checks","Under 1 ms","Rejections","Invalid JSON escapes"],[[k,v['literal_checks'],v['literal_under_1ms'],v['literal_rejections'],v['invalid_escapes']] for k,v in cohorts.items()]),
    "The literal-check denominator includes only calls that reached it. Rejections include forbidden constants and projection of a given quantity. JSON errors occur earlier. Native verifier passes and the independent educational-quality judgment have separate fields in the forensic ledger.",
    "## Three completed MTB direct baselines"]
metrics=inventory['snapshot_metrics']
models=['Qwen2.5-7B-Instruct','Qwen2.5-Math-7B-Instruct','TutorRL-7B']
cells=[]
for task in ['problem_solving','socratic_questioning','student_solution_correctness','mistake_location','mistake_correction','scaffolding_generation','scaffolding_generation_hard','pedagogy_following','pedagogy_following_hard']:
    values=[]
    for m in models:
        base=f'outputs/mtb/{m}/direct/'
        obj=metrics[base+'objective-metrics.json']
        if task in obj:
            x=obj[task];n=x['committed'];values.append(f"{x['score']:.2%}")
        else:
            scores=[metrics[base+k+'-metrics.json'][task+'/full'] for k in ('native','lrec')]
            n=scores[0]['n'];assert scores[1]['n']==n
            values.append(' / '.join(f"{s['win']/n:.2%}" for s in scores))
    cells.append([task,n,*values])
prefix+=["Objective rows show the task scorer. Dialogue rows show native RM / LREC RM strict win rates against the teacher.",table(['Task','Rows',*models],cells)]
import wave12_report
wave12_report.main()
body=(H/'H100_WAVE12_STATUS.md').read_text()
body=body[body.index('## Release decisions'):]
(H/'H100_WAVE12_AUDIT_REPORT.md').write_text('\n\n'.join(prefix)+'\n\n'+body+
    '\n## Final B0 allocation\n\n```text\n'+'\n'.join(line for line in scheduler['accounting'].splitlines() if line.split('|')[0].split('.')[0]==scheduler['B0_last_job']['id'])+'\n```\n')
