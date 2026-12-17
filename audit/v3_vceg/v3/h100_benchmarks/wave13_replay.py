"""CPU replay of the two signed Wave 12 H100 graph pairs using their actual dialogues."""
import json
import sys
from pathlib import Path
H=Path(__file__).resolve().parent
from wave12_report import evidence,read
from test_wave6_candidate import context,build_ledger
from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph

def replay():
    from english_edit import write_english_candidate,verify_chain
    from wave12_grounding import varied_alignment
    _,rows,solvers=evidence(read(H/"wave12_inventory.json"))
    result=[]
    for i in (21,22):
        r=rows[i];p=solvers[i]["pairs"]["target"];stem=r["public_problem"]
        gs=[ExecutableProblemGraph.from_dict(p[k]) for k in ("primary","independent")]
        assert p["alignment"]["status"]=="VERIFIED" and varied_alignment(*gs,stem)["status"]=="UNSAT"
        ctx=context(gs,stem)
        for path,g in zip((ctx,*ctx["additional_paths"]),gs):path["executable_graph"]=g.to_dict()
        ledger=build_ledger(learner_id=r["key"],target_qid=r["key"],target_stem=stem,cached_b=r["baseline"])
        result_row=write_english_candidate(None,ledger,ctx,[t["text"] for t in r["visible_turns"]])
        assert result_row["decision"]=="edit",(i,result_row["reason"],[a.get("reason") for a in result_row["attempts"]])
        assert result_row["attempts"][-1]["step_proofs"][0]["operation"]=="certified_calculation"
        assert verify_chain(r["baseline"],result_row["hint"],ledger,result_row["edit_receipt"],ctx)
        result.append(dict(key=r["key"],before=r["baseline"],after=result_row["hint"],graphs=[g.sha256 for g in gs],receipt=result_row["edit_receipt"],steps=result_row["attempts"][-1]["step_proofs"]))
    return result
if __name__=="__main__":
    sys.path.insert(0,str(H/"wave13_candidate"));out=replay()
    (H/"wave13-cpu-replay.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
    for row in out:print(row["key"],row["after"])
