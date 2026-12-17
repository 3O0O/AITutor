"""Replay Wave 13 captures without regenerating either compiler wire."""
import json
from wave13_report import H, read, evidence
from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph

def replay():
    from wave12_grounding import varied_alignment
    from wave12_literals import check
    from wave14_slots import check_public_slots
    folder,rows,captures=evidence(read(H/"wave13_inventory.json"))
    assert folder.name=="113320"
    results={}
    for i,role in ((20,"target"),(8,"target"),(9,"target"),(17,"anchor"),(18,"anchor")):
        packet=captures[i]["pairs"][role]
        graphs=[ExecutableProblemGraph.from_dict(packet[k]) for k in ("primary","independent")]
        stem=graphs[0].stem
        proof=varied_alignment(*graphs,stem)
        expected="UNSAT" if i in (20,8) else "UNKNOWN"
        assert proof["status"]==expected,(i,proof)
        results[str(i)]=dict(key=rows[i]["key"],role=role,answers=[packet["alignment"][k+"_result"]["answers"] for k in ("primary","independent")],graphs=[g.sha256 for g in graphs],proof=proof)
    g=ExecutableProblemGraph.from_dict(captures[22]["pairs"]["target"]["independent"])
    assert g.requested_slots[0].expression=="x"
    for equation in ([c.expression for c in g.constraints],["x == 20 * 3 - 15 - 25"]):
        check(dict(objective={"expr":None},requested=["x"],mode="equations",constraints=equation,variables=[]),g.stem,retry=True)
    results["22"]=dict(key=rows[22]["key"],wire="independent",graph=g.sha256,constraints=[c.expression for c in g.constraints],also_tested="x == 20 * 3 - 15 - 25",accepted=True,primary_archived=False)
    return results
if __name__=="__main__":
    from pathlib import Path
    import sys
    sys.path.insert(0,str(H/"wave14_candidate"))
    (H/"wave14-cpu-replay.json").write_text(json.dumps(replay(),ensure_ascii=False,indent=2)+"\n")
