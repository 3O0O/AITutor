"""Replay captured graph pairs and identify counterexamples to mandatory launch conditions."""
import json
import sys
from pathlib import Path
H=Path(__file__).resolve().parent

def replay():
    from wave14_report import evidence,read,sha
    from audit_wave14 import restore_english_context
    from test_wave6_candidate import context,build_ledger
    from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph as Graph
    from audit.v3_vceg.v3.gate1_v3 import rewrite_gen_v3 as native
    from wave12_grounding import varied_alignment
    from wave12_literals import magnitudes
    from wave15_targets import check_projection
    from wave14_slots import check_public_slots
    from english_edit import write_english_candidate,verify_chain
    from dataclasses import replace
    d,rows,solvers=evidence(read(H/'wave14_inventory.json'))
    assert d.name=='113338'
    result={'source_job':d.name,'receipt_sha256':sha((d/'receipt.json').read_bytes()),'items':{}}
    for i in (1,8,9,10,11,13,14,16,17,18,19,20,21,22,23,24,6):
        row=rows[i]
        report=result['items'][str(i)]={'key':row['key'],'roles':{}}
        for role,packet in solvers[i]['pairs'].items():
            stem=row['public_problem'] if role=='target' else row['pinned_anchor']
            rec=report['roles'][role]={'archived_status':packet['alignment']['status'],'source_sha256':sha(stem.encode())}
            try:
                check_public_slots(stem,1)
            except ValueError as e:
                rec['single_slot_diagnostic']=str(e)
            if not all(packet[k] for k in ('primary','independent')):
                rec['missing_graphs']=[k for k in ('primary','independent') if not packet[k]]
                continue
            gs=[Graph.from_dict(packet[k]) for k in ('primary','independent')]
            rec['graphs']=[g.sha256 for g in gs]
            rec['answers']=[packet['alignment'][k+'_result']['answers'] for k in ('primary','independent')]
            rec['variation']=varied_alignment(*gs,stem)
            if i in (1,23):
                rec['rejections']=[]
                for g in gs:
                    # Graph-bound projections are sufficient to demonstrate the
                    # rejected shapes. Raw Stage-2 responses were not archived.
                    wire=dict(mode='equations',variables=[dict(name=v.name,lb=v.lower,ub=v.upper) for v in g.symbols],
                              requested=[r.expression for r in g.requested_slots],constraints=[c.expression for c in g.constraints])
                    try:check_projection(wire,stem,magnitudes(stem)[0])
                    except ValueError as e:rec['rejections'].append(str(e))
                assert len(rec['rejections'])==2
            if i==14 and role=='target':
                from audit.v3_vceg.v3.formal_v3.sandbox_solver import check_sat
                from audit.v3_vceg.v3.formal_v3.ir import SymbolSpec
                # Check the actual stored predicates at a strictly positive
                # remainder as well as the global varied-input proof.
                assert rec['variation']['status']=='SAT'
                variables=(SymbolSpec('axis0','integer'),SymbolSpec('given0','integer'))
                witness=check_sat(variables,[rec['variation']['query'],'given0 == 1','axis0 == 2'],timeout_ms=1500)
                assert witness.status=='SAT'
                rec['positive_remainder_counterexample']=witness.to_dict()
                rec['transfer_status']='Ineligible: the target varied-input proof is SAT'
            if i not in (8,20) or role!='target':
                continue
            assert packet['alignment']['status']=='VERIFIED' and rec['variation']['status']=='UNSAT'
            ctx=restore_english_context(context,gs,packet,stem)
            for path,g in zip([ctx,*ctx['additional_paths']],gs):
                path['executable_graph']=g.to_dict()
            uid,qid=(row['key'],row['key']) if i==20 else (row['key'].split('/')[0],'source')
            ledger=build_ledger(learner_id=uid,target_qid=qid,target_stem=stem,cached_b=row['baseline'])
            out=write_english_candidate(None,ledger,ctx,[t['text'] for t in row['visible_turns']])
            proof=out.get('edit_receipt')
            report.update(before=row['baseline'],after=out['hint'],decision=out['decision'],reason=out['reason'],
                          baseline_work=native._selected_work(row['baseline'],ctx)[0].to_dict(),
                          empty_work=native._selected_work('',ctx)[0].to_dict(),
                          native_units=len(native.segment_baseline(row['baseline'])),receipt=proof,
                          replayed=bool(proof and verify_chain(row['baseline'],out['hint'],ledger,proof,ctx)))
            if out['decision']=='abstain':
                assert row['baseline'].encode()==out['hint'].encode()
    # Round trip only the two archived divisor wires. Verify the exact original
    # executable digests before applying the same independent lowering as production.
    from wave11_alignment import compile_math_pair
    from wave15_targets import symbolic_remainder_bounds
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
    from audit.v3_vceg.v3.gate1_v3.bridge import verify_aligned_subgraph_transfer
    stem=rows[14]["public_problem"]
    packet=solvers[14]["pairs"]["target"]
    provenance={}
    def lower_side(stage,system,payload):
        side=stage.split("/")[1]
        g=Graph.from_dict(packet[side])
        raw=dict(reason="replaying archived integer divisor bounds",mode="optimize",
                 variables=[dict(name=v.name,domain="int",lb=v.lower,ub=v.upper) for v in g.symbols],
                 constraints=[c.expression for c in g.constraints],requested=[s.expression for s in g.requested_slots],
                 objective=dict(kind=g.objective.sense,expr=g.objective.expression))
        assert _graph(raw,stem,side=="independent").sha256==g.sha256
        new,changes=symbolic_remainder_bounds(raw,stem,magnitudes(stem)[0])
        provenance[side]=dict(source=g.sha256,changes=changes,repaired=_graph(new,stem,side=="independent").sha256)
        return new
    control=compile_math_pair(lower_side,"target",stem)
    transfer=verify_aligned_subgraph_transfer(solvers[14]["pairs"]["anchor"],control)
    result["repaired_lowering_5734"]=dict(provenance=provenance,target=control["alignment"],
        transfer=transfer.to_dict() if transfer else None)
    it=result['items']
    result["archived_edit_outcomes"]={"eduardo_0_emitted":it["8"]["replayed"],
                                     "lt_5734_transfer":transfer.status if transfer else None}
    result['launch_checks']={
        'wrong_targets_rejected':all(len(it[k]['roles']['target']['rejections'])==2 for k in ('1','23')),
        'loan_clean_edit':it['20']['replayed'],
        'eduardo_aligned_and_guard_respected':it['8']['roles']['target']['variation']['status']=='UNSAT' and
            (it['8']['replayed'] or (it['8']['decision']=='abstain' and it['8']['empty_work']['remaining_decisions']==0 and it['8']['after']==it['8']['before'])) ,
        'lt_repaired_target_and_anchor_aligned':control['alignment']['status']=='VERIFIED' and control['alignment']['wave12_perturbation']['status']=='UNSAT' and it['14']['roles']['anchor']['variation']['status']=='UNSAT' and transfer is not None,
        'universal_and_partial_anchors_rejected':all(it[k]['roles'][role].get('single_slot_diagnostic') for k,role in [('9','target'),('17','anchor'),('18','anchor')])}
    result['passes_cpu_gate']=all(result['launch_checks'].values())
    return result
if __name__=='__main__':
    for n in (5,9,10,11,12,13,14,15):
        sys.path.insert(0,str(H/f'wave{n}_candidate'))
    from wave15_build import manifest
    receipt=replay();receipt['build']=manifest()['code']
    (H/'wave15-cpu-replay.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False)+'\n')
    print(receipt['launch_checks'])
