"""Bind human assessments to both model outputs and their native verifier evidence."""
import json
import sys
from wave17_report import H,read,evidence,sha,answer,group,reasons,write_status

def restore_english_context(context,graphs,packet,stem):
    from audit.v3_vceg.v3.gate1_v3.pedagogy_r3 import attach_pedagogy,pedagogical_view
    from audit.v3_vceg.v3.p1_supply_24.p1_context import work_context
    ctx=context(graphs,stem)
    pedagogy=work_context({},pedagogical_view(attach_pedagogy(None,"target",dict(packet))),public_stem=stem)
    ctx["additional_paths"].extend(p for p in (pedagogy,*pedagogy["additional_paths"]) if p["solution_graph"]["steps"])
    return ctx

def finalize():
    inv=read(H/"wave17_inventory.json")
    folder,rows,solvers=evidence(inv)
    assert len(rows)==len(solvers)==25 and len(inv["receipt_digests"])==27
    path=folder/"wave17-forensic-review.json"
    ledger=read(path)
    assert set(ledger['assessments'])=={str(i) for i in rows}
    for wave in (5,9,10,11,12,13,14,15,16,17):
        sys.path.insert(0,str(H/f"wave{wave}_candidate"))
    from english_edit import verify_chain
    from test_wave6_candidate import context,build_ledger
    from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph
    from wave5_cohort import digest
    fields=("track","key","public_problem","pinned_anchor","visible_turns")
    public=lambda i:{field:rows[i][field] for field in fields}
    cohort=read(folder/"cohort.json")
    combined=read(folder/"receipt.json")
    assert digest([public(i) for i in range(12)])==cohort["pinned"]==combined["pinned_sha256"]
    assert digest(cohort["manifest"])==cohort["supplemental"]==combined["supplemental_sha256"]
    for i,record in enumerate(cohort["manifest"],12):
        assert (record["key"],record["target"]["stem"],record["anchor"]["stem"])==(rows[i]["key"],rows[i]["public_problem"],rows[i]["pinned_anchor"])
    regression=read(folder/"regression-manifest.json")
    assert [dict(public(i),baseline_sha256=sha(rows[i]["baseline"].encode())) for i in range(20,25)]==regression["items"]
    assert digest(regression["items"])==regression["sha256"]==combined["regression_sha256"]
    ledger["regression_sha256"]=regression["sha256"]
    totals={}
    for i,row in sorted(rows.items()):
        note=ledger["assessments"][str(i)]
        assert sha(row['output'].encode())==note['output_sha256'] and sha(row['baseline'].encode())==note['before_sha256']
        if row["emitted"] and row["track"]!="lt":
            packet=solvers[i]["pairs"]["target"]
            graphs=[ExecutableProblemGraph.from_dict(packet[k]) for k in ("primary","independent")]
            stem=row['public_problem'];base=row['baseline']
            ctx=restore_english_context(context,graphs,packet,stem)
            # Eduardo uses source as its public question key and the trajectory index for its learner.
            uid,qid=(row['key'],row['key']) if row['track']=='mtb' else (row['key'].split('/')[0],'source')
            licenses=build_ledger(learner_id=uid,target_qid=qid,target_stem=stem,cached_b=base)
            assert verify_chain(base,row['output'],licenses,row['edit_receipt'],ctx),(i,"native replay")
            note['native_chain_cpu_replayed']=True
        elif row["emitted"]:
            from audit.v3_vceg.v3.epistemic_v3 import verify_edit_receipt
            from audit.v3_vceg.v3.epistemic_v3.evidence_ledger import EvidenceLedger
            packet=solvers[i]["historical_replay"]
            assert packet["edit_receipt"]==row["edit_receipt"] and row["transfer_status"]=="VERIFIED"
            assert verify_edit_receipt(row["baseline"],row["output"],packet["script"],
                EvidenceLedger.from_dict(packet["ledger"]),packet["projected_work"],row["edit_receipt"])
            note["native_chain_cpu_replayed"]=True
        elif not row["emitted"]:assert row['baseline'].encode()==row['output'].encode()
        note["soft_repair_fallbacks"]=[{"stage":c["stage"],"reason":c["soft_repair_fallback"]} for c in row["calls"] if c.get("soft_repair_fallback")]
        note.update(cohort=group(i),index=i,key=row['key'],stem=row['public_problem'],history=row['visible_turns'],
                    before=row['baseline'],after=row['output'],emitted=row['emitted'],blind_admitted=row['blind_admitted'],
                    work_pass=row['work_pass'],whole_text_pass=row['audit_pass'],reason=row['reason'],diagnostics=reasons(row),
                    solver_answers={role:answer(solvers[i],role) for role in solvers[i]['pairs']},
                    solver_proofs={role:p['alignment'].get('wave12_perturbation') for role,p in solvers[i]['pairs'].items()},
                    work_receipt=row['work_receipt'],audit_receipt=row['audit_receipt'],edit_receipt=row['edit_receipt'],
                    target_attempts=row['target_attempts'],anchor_attempts=row['anchor_attempts'],
                    transfer_status=row['transfer_status'],transfer_proof=row['transfer_proof'])
        calls=[c for c in row['calls'] if c.get('phase')=='lower']
        group_stats=totals.setdefault(group(i),{})
        for k,v in dict(items=1,lowerings=len(calls),json_parsed=sum(c['json_parsed'] for c in calls),
                        flat_ir=sum(c['flat_ir'] for c in calls),native_validated=sum(c.get('native_validated',False) for c in calls),
                        escape_sanitized=sum(bool(c.get('json_escape_sanitized')) for c in calls),
                        derived_hints=sum(bool(c.get('derived_hint')) for c in calls),aligned=int(row['blind_admitted']),
                        false_admissions=int(note["false_admission"]),soft_fallbacks=len(note["soft_repair_fallbacks"]),
                        native_edits=int(row['emitted']),human_clean_edits=int(row['emitted'] and note['clean'])).items():
            group_stats[k]=group_stats.get(k,0)+v
    ledger.update(job=inv['diagnostic']['submitted'],build=inv['diagnostic']['sha256'],pinned=inv['diagnostic']['pinned'],
                  supplemental=inv['diagnostic']['supplemental'],digests=inv['receipt_digests'],cohorts=totals)
    tmp=path.with_suffix('.partial');tmp.write_text(json.dumps(ledger,indent=2,ensure_ascii=False)+'\n');tmp.replace(path)
    write_status()

if __name__=='__main__':finalize()
