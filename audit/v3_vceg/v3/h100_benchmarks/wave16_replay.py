"""Replay the saved native graphs and exercise the archived schema-error classes."""
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

H=Path(__file__).resolve().parent
for n in (5,9,10,11,12,13,14,15,16):
    sys.path.insert(0,str(H/f"wave{n}_candidate"))

def main():
    from wave15_replay import replay
    from wave15_report import evidence,read
    from wave16_build import manifest
    from wave9_compiler import parse_wire
    from wave5_cohort import digest
    old_spec=importlib.util.spec_from_file_location("previous_compiler",H/"wave15_candidate/wave9_compiler.py")
    old=importlib.util.module_from_spec(old_spec);old_spec.loader.exec_module(old)
    doc=replay()
    folder,rows,_=evidence(read(H/"wave15_inventory.json"))
    seen=Counter()
    for row in rows.values():
        for call in row["calls"]:
            if call.get("phase")=="lower":
                seen[call.get("wire_error") or "no wire error"]+=1
    attempts=sum(seen.values())
    assert attempts==127 and seen["expected expression array"]==102
    test=dict(reason="fixed schema fixture",mode="equations",variables=[dict(name="x",domain="int",lb=None,ub=None)],
              constraints=["x == 4 * 3"],objective=dict(kind="exact",expr=None),requested="x")
    stem="Four boxes of 3 contain how many objects?"
    try:
        old.parse_wire(json.dumps(test),stem=stem)
    except ValueError as exc:assert str(exc)=="expected expression array"
    else:raise AssertionError("old parser accepted bare string")
    restored=parse_wire(json.dumps(test),stem=stem)
    assert restored==old.parse_wire(json.dumps(dict(test,requested=["x"])),stem=stem)
    doc.update(build=manifest()["code"],wave15_evidence=dict(job=folder.name,attempts=attempts,errors=dict(seen),
        fixture_input=test,fixture_output=restored,verbatim_raw_lowerings_saved=False,
        limitation="Wave 15 archived error strings, not rejected JSON payloads. Singleton-string replay is a representative shape; the actual types of the 102 non-arrays cannot be recovered."))
    from wave11_alignment import compile_math_pair
    from audit_wave15 import restore_english_context
    from test_wave6_candidate import context,build_ledger
    from english_edit import write_english_candidate,verify_chain
    from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph
    example=rows[10]
    def scalar_fixture(stage,system,payload):
        variables=[dict(name=n,domain="real",lb=None,ub=None) for n in ("x","y")]
        wire=dict(reason="scalar value projection fixture",mode="optimize",variables=variables,
                  constraints=["x > 0","y == 1-x-16/x"],objective={"kind":"maximize","expr":"y"},requested="y")
        return parse_wire(json.dumps(wire),stem=payload["stem"])
    packet=compile_math_pair(scalar_fixture,"target",example["public_problem"])
    alignment=packet["alignment"]
    assert all(alignment[k+"_result"]["answers"]==[-7] for k in ("primary","independent"))
    sanity={"source":"Same hand-authored fixture on both wires; checks solver and receipt machinery only.",
            "alignment":alignment}
    if alignment["status"]=="VERIFIED":
        graphs=[ExecutableProblemGraph.from_dict(packet[k]) for k in ("primary","independent")]
        ctx=restore_english_context(context,graphs,packet,example["public_problem"])
        for path,g in zip([ctx,*ctx["additional_paths"]],graphs):path["executable_graph"]=g.to_dict()
        ledger=build_ledger(learner_id="2",target_qid="source",target_stem=example["public_problem"],cached_b=example["baseline"])
        out=write_english_candidate(None,ledger,ctx,[t["text"] for t in example["visible_turns"]])
        sanity.update(decision=out["decision"],reason=out["reason"],after=out["hint"],
                      replayed=bool(out.get("edit_receipt") and verify_chain(example["baseline"],out["hint"],ledger,out["edit_receipt"],ctx)))
        assert sanity["replayed"] or out["decision"]=="abstain" and out["hint"]==example["baseline"]
    doc["eduardo_extremum_sanity"]=sanity
    doc['passes_cpu_gate']=doc['passes_cpu_gate'] and restored['requested']==['x']
    assert doc['passes_cpu_gate']
    (H/'wave16-cpu-replay.json').write_text(json.dumps(doc,indent=2,ensure_ascii=False)+'\n')
    print(doc["build"],doc["launch_checks"])
if __name__=="__main__":main()
