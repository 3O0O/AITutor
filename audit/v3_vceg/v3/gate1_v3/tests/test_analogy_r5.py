"""Worked examples must lead back to an open decision on the current problem."""
import pytest

from audit.v3_vceg.v3.epistemic_v3 import EvidenceLedger
from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
from audit.v3_vceg.v3.gate1_v3.analogy_r3 import target_questions
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import _check_retained_bindings, write_candidate


def test_signed_worked_example_licenses_its_own_negative_literal():
    ledger = EvidenceLedger("student", "target", "原式中可以把加号换成减号，怎样选择减数？",
                            cached_b="怎样选择减数？")
    graph = SolutionGraph((SolutionStep("flip", "signed_balance", "", "signs"),
                           SolutionStep("decide", "choose_witness", "", "choice", ("signs",))), ("choice",))
    ctx = dict(solution_graph=graph.to_dict(), public_facts={}, protected_answers={"choice":"13"},
               coverage_complete=True, source="fixture")
    def select(_, system, packet):
        entry, = packet["worked_examples"]
        assert entry["relation"] == "翻转正负时两次计入差额"
        assert "answer" not in str(packet) and "anchor" not in str(packet)
        return dict(example_index=0, action_index=0)
    u = write_candidate(select, "rewrite/u", "analogy", ledger, ctx,
                        operation="unfamiliar_example", match_length=45)
    assert u["decision"] == "edit" and "−(−" in u["hint"]
    assert u["example_proof"]["target_only_audit"]["passed"] and u["whole_text_audit"]["passed"]
    assert u["work_left"]["remaining_decisions"] >= 1
    assert u["example_proof"]["target_action_source"] == "verified_target_mapping"
    assert u["example_proof"]["characters"] <= 1.5*u["example_proof"]["budget"]


def test_target_questions_use_operands_and_entities_from_current_stem():
    qs = target_questions("提取共同因数", "计算 8×32 + 16×57。")
    assert qs and all("8×32" in q and "16×57" in q for q in qs)
    qs = target_questions("按份数加权", "货车和客车共有19辆，总共有82个座位。")
    assert qs and "货车和客车" in qs[0] and "82个座位" in qs[0]
    assert not target_questions("提取共同因数", "纸板的长和宽都未知。")


def test_second_flat_assignment_does_not_duplicate_cached_binding_task():
    kept = "把蓝笔和红笔的数量分别设为a和b，写出两条方程。"
    with pytest.raises(ValueError, match="同样的变量和两条方程"):
        _check_retained_bindings(kept, "把蓝笔记作a，红笔记作b，列出两条方程。")
