"""Regression check for English questions, directives and closed-source fallbacks."""
import json
import os
from port import dependencies, P
from english_edit import write_english_candidate


def check_blind_repair_wire():
    from port import LocalTransport
    class Tokenizer:
        def encode(self,prompt,**kwargs):
            return list(range(len(prompt)//4))
    class Stub:
        model_id="Qwen2.5-7B-Instruct"
        window=4096
        tokenizer=Tokenizer()
        def __init__(self):
            self.inputs=[]
        def prompt(self, request):
            text=request["messages"][1]["content"]
            self.inputs.append(json.loads(text))
            return text
        def generate(self,prompts,cap,stops,**options):
            assert len(self.tokenizer.encode(prompts[0]))+cap<=self.window and options["max_time"]==16
            wire=dict(reason="public aggregate",goal="expression",variables=[],constraints=[],requested=["9-2"])
            return [dict(text=json.dumps(wire),input_tokens=10,output_tokens=20)]
    agent=Stub()
    transport=LocalTransport(agent)
    data=dict(stem="Compare 9 and 2.")
    primary="You are the declarative compiler. Return one JSON object."
    other="You are the independent relational compiler. Return one JSON object."
    assert transport.ask("target/primary","stub",primary,data)["objective"]==dict(kind="exact",expr=None)
    transport.ask("target/independent","stub",other,data)
    assert "previous_attempt" not in agent.inputs[-1]
    transport.ask("target/primary/repair_1","stub",primary,dict(data,compiler_feedback="underconstrained"))
    assert agent.inputs[-1]["previous_attempt"]==transport.compiler_wires["target/primary"]
    assert "repair_instruction" in agent.inputs[-1] and "previous_attempt" not in data


def main():
    dependencies()
    check_blind_repair_wire()
    from audit.v3_vceg.v3.epistemic_v3 import EvidenceLedger
    from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
    ledger=EvidenceLedger("student","current","Two warehouses have 18 and 13 bags of rice. How could we compare their inventories?",
                          cached_b="Look at the inventories. Think about the question.")
    graph=SolutionGraph((SolutionStep("difference","subtract","18-13","d"),
                         SolutionStep("explain","choose_model","","explanation",("d",))),("explanation",))
    context=dict(solution_graph=graph.to_dict(),public_facts={},protected_answers={"explanation":"5"},
                 coverage_complete=True,source="synthetic_regression")
    cases={}
    for q,expected in (("Which warehouses would you compare?","edit"),("Compare the inventories of the two warehouses.","edit"),
                       ("Did you already calculate the answer?","abstain")):
        r=write_english_candidate(lambda *_:dict(unit=1,operation="REPLACE_UNIT",question=q),ledger,context)
        assert r["decision"]==expected and (r["hint"]==ledger.cached_b)==(expected=="abstain")
        cases[q]=dict(decision=r["decision"],attempt=r["attempts"][0],receipt=r.get("edit_receipt",{}).get("receipt_sha256"))
    dest=P/"outputs/wave3-diagnostics"/os. environ["SLURM_JOB_ID"]/"english-smoke.json"
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(cases,indent=2))


if __name__=="__main__":
    main()
