import pytest

from audit.v3_vceg.v3.epistemic_v3 import EvidenceLedger, audit_whole_text
from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
from audit.v3_vceg.v3.gate1_v3.eval_v3 import FLAG_SYSTEM
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import (
    _analogy_options, _analogy_relation, _assumption_witness, _history_menu, _verbal_terminal,
)


def test_cited_objective_fact_has_anchor_span_and_attribution_boundary():
    ledger = EvidenceLedger("student","current","两排花盆该怎样比较？",anchor_qid="prev-17",
                            anchor_stem="计算4×6+4×8。",outcome="correct",
                            verified_problem_facts=("各项都有公因数4",))
    _, citation = _history_menu(ledger)[0]
    assert citation == "旧题[prev-17]的算式中各项都有公因数4。"
    audit = audit_whole_text(citation+"这两排花盆该怎样比较？",ledger)
    assert audit["passed"] and audit["claims"][0]["qid"] == "prev-17"
    assert audit["claims"][0]["evidence_class"] == "PROBLEM_FACT"
    false_method = "你当时在旧题[prev-17]中用了提取公因数的方法。"
    assert not audit_whole_text(false_method,ledger)["passed"]
    assert "你当时用了" in FLAG_SYSTEM and "之前做对过" in FLAG_SYSTEM


def test_prospective_value_instruction_requires_current_role_binding():
    stem = "红笔和蓝笔装在盒子里，两种笔各有多少？"
    base = "把红笔和蓝笔的数量分别设为a和b。"
    ledger = EvidenceLedger("student","target",stem,cached_b=base)
    assert audit_whole_text(base+"代入等式，求出b的值。",ledger)["passed"]
    assert "UNBOUND_CURRENT_CLAIM" in audit_whole_text(base+"求出z的值。",ledger)["reason_codes"]
    assert _assumption_witness("假设全是红笔，总价与题目中的总价会相差多少？",stem)
    assert not _assumption_witness("把a代入等式，求出b的值。",stem)
    assert not _assumption_witness("如果都是铅笔，再比较红笔数量呢？",stem)


def test_partition_analogy_checks_relation_even_for_freeform_draft():
    ledger = EvidenceLedger("student","target","把相同贝壳分给相同的小盒子，每盒至少一枚。")
    graph = SolutionGraph((SolutionStep("s","enumerate_partitions","","classes"),),("classes",))
    path = dict(coverage_complete=True,solution_graph=graph.to_dict())
    menu = _analogy_options(ledger,path,(),75)
    assert [e["relation"] for e in menu] == ["无序正整数分拆"]
    assert _analogy_relation(menu[0]["setup"],menu[0]["equation"],ledger,path) == "无序正整数分拆"
    with pytest.raises(ValueError,match="操作未对齐"):
        _analogy_relation("棋子前进8格又退3格时净前进的格数是","8-3=5",ledger,path)


def test_analogy_dividend_question_can_close_only_dimensionally_feasible_path():
    graph = SolutionGraph((
        SolutionStep("s1","compare","fast-slow","rate"),
        SolutionStep("s2","divide","distance/rate","time",("rate",),cues=("用24除以速度差",)),
    ),("time",))
    path = dict(public_facts={"distance":"24","fast":"8","slow":"5"},
                solution_graph=graph.to_dict(),protected_answers={"time":"8"},coverage_complete=True,source="test")
    stem = "路程是24米，甲的速度是8米/秒，乙的速度是5米/秒。"
    text = "用甲的速度减去乙的速度。用哪个数去除以上一步的速度差？"
    assert _verbal_terminal(text,path,stem,check_unique_dividend=True)
    assert _verbal_terminal("怎样比较甲和乙的速度？",path,stem,check_unique_dividend=True) is None
    extra = {**path,"public_facts":{**path["public_facts"],"distance2":"36"}}
    assert _verbal_terminal(text,extra,stem+"另一路程是36米。",check_unique_dividend=True) is None
