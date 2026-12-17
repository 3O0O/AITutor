"""Five audited production failures plus positive and tamper tests of native replay."""
import importlib.util
import json
from pathlib import Path
import pytest

from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph
from audit.v3_vceg.v3.formal_v3.dag_solution_graph import synthesize_dag
from audit.v3_vceg.v3.gate1_v3.bridge import build_ledger
from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph

H=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("wave6_english",H/"wave5_candidate/english_edit.py")
edit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(edit)
CASES={r["key"]:r for r in json.loads((H/"wave5_mtb_first_slice_review.json").read_bytes())["items"]}
GRAPHS=json.loads((H/"wave6_regression_graphs.json").read_bytes())


def context(graphs,stem):
    paths=[]
    for g in graphs:
        d=synthesize_dag(g)
        paths.append(dict(solution_graph=d.solution.to_dict(),public_facts=d.public_facts,protected_answers=d.protected_answers,coverage_complete=True,source="constraint_dag"))
    return dict(paths[0],public_stem=stem,additional_paths=[paths[1]])


@pytest.mark.parametrize("key",["scaffolding_generation/10","scaffolding_generation/12",
    "scaffolding_generation_hard/4","scaffolding_generation_hard/5","scaffolding_generation_hard/7"])
def test_five_audited_failures(key):
    case=CASES[key]
    base,stem=case["baseline"],case["public_question"]
    ctx=context([ExecutableProblemGraph.from_dict(g) for g in GRAPHS[key].values()],stem)
    ledger=build_ledger(learner_id="unit",target_qid=key,target_stem=stem,cached_b=base)
    result=edit.write_english_candidate(None,ledger,ctx,[case["latest_student_turn"]["text"]])
    assert result["hint"]!=case["output"]
    with pytest.raises(ValueError):
        edit.audit_english(case["output"],["What subtotal can you form?"])
    if result["decision"]=="abstain":
        assert result["hint"].encode()==base.encode()
    else:
        assert not edit.PRAISE.search(result["hint"])
        assert result["whole_text_audit"]["passed"] and not result["whole_text_audit"]["findings"]
        assert edit.verify_chain(base,result["hint"],ledger,result["edit_receipt"],ctx)
        assert all(p["subgoal_receipt"]["status"]=="MEANINGFUL_WORK_PRESERVED"
                   for p in result["attempts"][-1]["step_proofs"])
        assert result["hint"].rstrip("?").lower() not in stem.lower()


@pytest.mark.parametrize("base",["That is correct!","That's correct! You identified the mistake and corrected it."])
def test_whole_replacement_has_real_replay(base):
    stem="A farm has 11 hens in one pen and 7 hens in another. Each hen lays 2 eggs. How many eggs are laid?"
    wire=dict(reason="public pen counts and egg rate",mode="expression",variables=[],constraints=[],
              requested=["(11+7)*2"],objective=dict(kind="exact",expr=None))
    ctx=context([_graph(wire,stem,i) for i in (False,True)],stem)
    ledger=build_ledger(learner_id="unit",target_qid="farm",target_stem=stem,cached_b=base)
    r=edit.write_english_candidate(None,ledger,ctx,[])
    assert r["decision"]=="edit",r
    assert edit.verify_chain(base,r["hint"],ledger,r["edit_receipt"],ctx)
    assert not edit.verify_chain(base+"!",r["hint"],ledger,r["edit_receipt"],ctx)
    assert not edit.PRAISE.search(r["hint"])
