"""Replay mixed numeric sorts on the exact two graphs saved by the H100 observer."""
from dataclasses import replace
import json
import sys
from wave11_report import H, read, evidence, sha

sys.path.insert(0,str(H/"wave11_candidate"))
sys.path.insert(0,str(H.parents[3]))
from wave11_alignment import ExecutableProblemGraph, compare, native, same_slots


def main():
    folder,rows,solvers=evidence(read(H/"wave11_inventory.json"))
    assert len(rows)==25 and (folder/"receipt.json").is_file()
    cases=[]
    for i in sorted(rows):
        for role,pair in solvers[i]["pairs"].items():
            final=pair["alignment"]
            cert=final.get("numeric_coordinate_proof")
            conflicts=[cert["original_sorts"]] if cert else final.get("conflicts",[])
            for conflict in conflicts:
                if conflict.get("field")!="coordinate_sort" or {conflict["primary"],conflict["independent"]}!={"real","integer"}:
                    continue
                gs=[ExecutableProblemGraph.from_dict(pair[k]) for k in ("primary","independent")]
                stem=gs[0].stem
                assert stem==gs[1].stem
                original=native._align(*gs,stem)
                reproduced=compare(*gs,stem,original)
                assert reproduced["status"]==final["status"] and bool(reproduced.get("numeric_coordinate_proof"))==bool(cert)
                lifted=[replace(g,symbols=tuple(replace(s,domain="real") if s.name==n else s for s in g.symbols)) for g,n in zip(gs,conflict["coordinates"])]
                trial=native._align(*lifted,stem)
                if cert:
                    assert [g.sha256 for g in lifted]==cert["real_graph_sha256"] and trial["status"]=="VERIFIED"
                    for k in ("primary_result","independent_result"):
                        assert same_slots(trial[k]["answers"],cert["verified"][k]["answers"])
                cases.append(dict(index=i,role=role,key=rows[i]["key"],recorded=final["status"],replayed=reproduced["status"],accepted_proof=bool(cert),
                    original_sorts=conflict,original_graphs=[g.sha256 for g in gs],normalized=trial))
    result=dict(job="113117",receipt_sha256=sha((folder/"receipt.json").read_bytes()),solver_log_sha256=sha((folder/"wave11-solvers.jsonl").read_bytes()),cases=cases)
    (folder/"wave11-sort-replay.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+"\n")
    for c in cases:print(c["index"],c["role"],c["recorded"],c["normalized"]["status"])
if __name__=="__main__":main()
