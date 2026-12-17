from dataclasses import replace

import pytest

from audit.v3_vceg.v3.formal_v3 import SolutionGraph, SolutionStep, check_work_left, solve_graph, verify_transfer_v3
from audit.v3_vceg.v3.formal_v3.tests.test_transfer import fixture
from audit.v3_vceg.v3.gate1_v3.bridge import build_ledger
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import work_context, write_candidate
from audit.v3_vceg.v3.gate1_v3.tests.control_cases import signed_case


def subset_graph():
    return SolutionGraph((
        SolutionStep("balance", "signed_balance", "allpos-2*neg == goal", "neg"),
        SolutionStep("choose", "maximize", "sum(chosen) == neg", "chosen", ("neg",)),
        SolutionStep("multiply", "multiply", "prod(chosen)", "product", ("chosen",)),
    ), ("product",))


@pytest.mark.parametrize(("text", "status"), (
    ("你会优先尝试用较大的几个数还是用较小的几个数去凑出目标的和？", "MEANINGFUL_WORK_PRESERVED"),
    ("要使结果等于31，哪些数前该填负号？", "MEANINGFUL_WORK_PRESERVED"),
    ("直接算4×3。", "TERMINAL_SETUP_DISCLOSURE"),
    ("减数为3和4。", "TERMINAL_SETUP_DISCLOSURE"),
    ("chosen = {4,3}", "TERMINAL_SETUP_DISCLOSURE"),
    ("求 prod(choose(chosen))。", "UNKNOWN"),
))
def test_inert_aggregate_preserves_actual_selection_work(text, status):
    receipt = check_work_left(subset_graph(), {"allpos": 45, "goal": 31}, (), text,
                              protected_answers={"product": 12})
    assert receipt.status == status
    if status == "MEANINGFUL_WORK_PRESERVED":
        assert {"choose", "multiply"} <= set(receipt.unfinished_decisions)


def test_signed_prompt_separates_verified_target_condition_and_prior_total():
    baseline = fixture(19)["baseline"]
    stem = baseline["spec_primary"]["stem"]
    source, target, proposal = signed_case()
    target = replace(target, stem=stem, solution=subset_graph())
    cert = verify_transfer_v3(source, target, proposal)
    assert cert.status == "VERIFIED", cert.reason
    result = solve_graph(target).to_dict()
    pair = {"primary": target.to_dict(), "independent": target.to_dict(),
            "alignment": {"status": "VERIFIED", "primary_result": result, "independent_result": result}}
    context = work_context(baseline, pair, public_stem=stem)
    fact = "正号总和36要减去负号各数之和的两倍"
    ledger = build_ledger(learner_id="learner", target_qid="current", target_stem=stem,
        cached_b=baseline["cached_b"], anchor_qid="prior", anchor_stem="旧题中的正负号", outcome="correct",
        transfer=cert, verified_problem_facts=(fact,))
    wrong = "根据正号总和36要减去负号各数之和的两倍等于31，你先决定把哪个具体的数作为减数？"

    def propose(question):
        def ask(stage, system, packet):
            assert fact in packet["evidence_menu"][0]["sentence"]
            assert all("36" not in q and "12" not in q and "31" in q for q in packet["signed_questions"])
            return dict(unit=0, operation="REPLACE_UNIT", evidence_index=0,
                        question=question or packet["signed_questions"][0])
        return write_candidate(ask, "rewrite", "historical", ledger, context,
                               operation=cert.operation, transfer_cert=cert)

    bad = propose(wrong)
    assert bad["decision"] == "abstain" and bad["hint"] == baseline["cached_b"]
    assert len(bad["attempts"]) == 3 and all("旧题" in a["reason"] for a in bad["attempts"])
    good = propose(None)
    assert good["decision"] == "edit", good["reason"]
    assert "负号" in good["hint"] and good["work_left"]["status"] == "MEANINGFUL_WORK_PRESERVED"
