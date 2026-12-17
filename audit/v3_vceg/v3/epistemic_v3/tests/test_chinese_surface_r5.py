from audit.v3_vceg.v3.epistemic_v3 import EvidenceLedger, audit_whole_text


def test_arbitrary_single_unit_is_distinct_from_an_asserted_quantity():
    ledger = EvidenceLedger("s", "t", "[fixture omitted]")
    hint = "想一想每把一辆自行车变成三轮车，轮子数怎样变化？"
    assert audit_whole_text(hint, ledger)["passed"]
    for text in ("算一算8个苹果的数量。", "9个灯泡如何分组？", "算出36枚的总价。",
                 "三轮车只剩下一辆。", "每把十一辆自行车换成三轮车，轮数怎样变化？"):
        assert "ALIEN_NUMERAL" in audit_whole_text(text, ledger)["reason_codes"], text


def test_stated_quantity_in_a_different_classifier_is_not_an_article():
    ledger = EvidenceLedger("s", "t", "两种邮票的数量和套数该怎样比较？")
    assert audit_whole_text("任选一套邮票比较数量。", ledger)["passed"]
    assert "ALIEN_NUMERAL" in audit_whole_text("邮票只剩下一套。", ledger)["reason_codes"]


def test_singular_math_object_requires_an_immediate_grounded_antecedent():
    ledger = EvidenceLedger("s", "t", "计算：12×35+7×24。")
    head = "找出12×35和7×24的共同因数"
    assert audit_whole_text(head + "，把它提出。", ledger)["passed"]
    for text in ("把它提出。", "用它。", head + "。再试一试。把它提出。"):
        assert "UNBOUND_CURRENT_CLAIM" in audit_whole_text(text, ledger)["reason_codes"]


def test_format_note_belongs_to_its_expression_but_cannot_hide_other_claims():
    ledger = EvidenceLedger("s", "t", "想一想速度和时间是什么关系。")
    text = "把你选的除法式写出来（注明单位，不必算出值）。"
    v = audit_whole_text(text, ledger)
    assert v["passed"] and len(v["claims"]) == 1
    assert v["claims"][0]["text"] == text[:-1]
    evidence = audit_whole_text("写出除法算式（注明单位，你当时用了列表法）。", ledger)
    assert "UNSUPPORTED_LEARNER_ACTION" in evidence["reason_codes"]
