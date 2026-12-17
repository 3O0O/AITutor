"""Recheck archived public graphs, native guards and edit chains under the candidate."""
import json
import sys
from dataclasses import replace
from pathlib import Path

H=Path(__file__).resolve().parent
def replay():
    from wave16_report import evidence,read,sha
    from wave15_replay import replay as safety
    from wave17_build import manifest
    from wave17_grounding import shortfall_alignment,expand_pair_subtotals
    from wave12_grounding import varied_alignment
    from english_edit import write_english_candidate, verify_chain
    from test_wave6_candidate import context,build_ledger,ExecutableProblemGraph as G
    from audit_wave16 import restore_english_context
    from audit.v3_vceg.v3.formal_v3.ir import ConstraintNode
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _align
    folder,rows,solvers=evidence(read(H/"wave16_inventory.json"))
    assert folder.name=="113373"
    results={}
    for i,row in rows.items():
        if row["track"]!="mtb":continue
        packet=solvers[i]["pairs"]["target"]
        graphs=[G.from_dict(packet[k]) for k in ("primary","independent")]
        original=[g.sha256 for g in graphs]
        for j,g in enumerate(graphs):
            w={"constraints":[c.expression for c in g.constraints],"requested":[slot.expression for slot in g.requested_slots]}
            revised=expand_pair_subtotals(w,g.stem)
            if revised!=w:graphs[j]=replace(g,constraints=tuple(ConstraintNode(c) for c in revised["constraints"]))
        stem=row["public_problem"]
        aligned=_align(*graphs,stem)
        shortfall=shortfall_alignment(*graphs,aligned)
        if shortfall:aligned=shortfall
        elif aligned["status"]=="VERIFIED":
            varied=varied_alignment(*graphs,stem)
            aligned.update(wave12_perturbation=varied)
            if varied["status"]!="UNSAT":aligned["status"]=varied["status"]
        entry=results[str(i)]=dict(key=row["key"],original_graphs=original,graphs=[g.sha256 for g in graphs],
            alignment=aligned,before=row["baseline"],after=row["baseline"],replayed=False)
        if aligned["status"]!="VERIFIED":continue
        updated=dict(packet,alignment=aligned,primary=graphs[0].to_dict(),independent=graphs[1].to_dict())
        ctx=restore_english_context(context,graphs,updated,stem)
        for path,g in zip([ctx,*ctx['additional_paths']],graphs):path["executable_graph"]=g.to_dict()
        ledger=build_ledger(learner_id=row["key"],target_qid=row["key"],target_stem=stem,cached_b=row["baseline"])
        history=[t["text"] for t in row["visible_turns"]]
        out=write_english_candidate(None,ledger,ctx,history)
        entry.update(reason=out["reason"],attempts=out.get("attempts",[]),after=out["hint"])
        if out["decision"]=="edit":
            from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
            from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph
            prior=[t['text'] for t in row['visible_turns'] if t['role']=='teacher']
            entry["cumulative"]=[check_work_left(SolutionGraph.from_dict(path["solution_graph"]),path["public_facts"],
                prior,out["hint"],protected_answers=path["protected_answers"],coverage_complete=True,public_stem=stem).to_dict() for path in (ctx,*ctx["additional_paths"])]
            entry.update(replayed=bool(verify_chain(row["baseline"],out["hint"],ledger,out["edit_receipt"],ctx)
                  and out["whole_text_audit"]["passed"] and not out["whole_text_audit"]["findings"]
                  and all(w["status"]=="MEANINGFUL_WORK_PRESERVED" for w in entry["cumulative"])),edit_receipt=out["edit_receipt"])
            assert entry["replayed"]
        else:assert out["hint"]==row["baseline"]
    control=safety()
    assert control["passes_cpu_gate"]
    passed=all(results[str(i)]["replayed"] for i in (3,20,22,23))
    return dict(source_job=folder.name,receipt_sha256=sha((folder/'receipt.json').read_bytes()),build=manifest()['code'],
                archived_mtb=results,safety_checks=control['launch_checks'],passes_cpu_gate=passed)
if __name__=="__main__":
    for n in (5,9,10,11,12,13,14,15,16,17):sys.path.insert(0,str(H/f"wave{n}_candidate"))
    data=replay()
    (H/"wave17-cpu-replay.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    for i,a in sorted(data["archived_mtb"].items()):print(i,a["alignment"]["status"],a.get("reason"),a["after"] if a["replayed"] else "")
    raise SystemExit(int(not data["passes_cpu_gate"]))
