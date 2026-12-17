"""Whole-term factor instructions and provenance of generated learner quotations."""
import pytest

from audit.v3_vceg.v3.epistemic_v3 import ClaimLink, EvidenceLedger, audit_whole_text
from audit.v3_vceg.v3.gate1_v3.factor_grounding import factor_task
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import _history_menu, write_candidate
from audit.v3_vceg.v3.gate1_v3.run_io import SMOKE_R5, read


def test_only_complete_public_terms_enter_the_factor_check():
    task = factor_task(r"计算：$$18\times 4 + 6\times 12 + 3\times 8 =$$。")
    assert task.terms == ("18×4", "6×12", "3×8")
    choice, _ = task.questions()
    assert all(term in choice for term in task.terms)
    assert task.ground(choice) == choice
    assert factor_task("(18×4+6×12)×7") is None
    assert factor_task("18×4+6×12+7") is None
    assert factor_task("2×3+5×7") is None


def test_any_claimed_factor_is_checked_against_every_addend():
    task = factor_task("9×8+12×9")
    def claim(d, greatest=""):
        return f"9×8和12×9的{greatest}公因数是{d}，怎样改写各项？"
    for correct in (claim(6), claim(36, "最大")):
        assert task.ground(correct) == correct
    with pytest.raises(ValueError, match="不能整除每个"):
        task.ground(claim(8))
    with pytest.raises(ValueError, match="最大公因数"):
        task.ground(claim(6, "最大"))
    with pytest.raises(ValueError):
        task.ground("求9和12的最大公因数，再把它从每项里提出。")
    with pytest.raises(ValueError):
        task.ground("9×8和12×9都是奇数，各项有什么公因数？")


def test_rewriter_rejects_r5_subfactor_pair_then_grounds_repaired_question():
    row = read(SMOKE_R5 / "checkpoints/outcome_only/G0-026.json")
    released = row["releases"]["VCEG_v3_AlwaysVerified"]
    ledger = EvidenceLedger.from_dict(released["ledger"])
    attempts = []
    def ask(_key, _system, packet):
        attempts.append(packet)
        question = "先求22和42的最大公因数，并把它从每一项的乘数中提出来。"
        if len(attempts) > 1:
            question = packet["factor_questions"][0]
        return dict(unit=0, operation="REPLACE_UNIT", evidence_index=0, question=question)
    result = write_candidate(ask, "rewrite", "historical", ledger, row["work_context"], operation="factor")
    assert len(attempts) == 2
    assert "完整乘积" in attempts[-1]["verifier_feedback"]
    assert result["decision"] == "edit" and "22×84" in result["hint"] and "42×156" in result["hint"]
    assert result["whole_text_audit"]["passed"] and result["edit_receipt"]
    assert result["factor_proof"] == {"terms": ["22×84", "42×156"], "verified": True}


def test_generated_observed_quotes_bind_prior_qid_and_exact_source_interval():
    ledger = EvidenceLedger("student", "now", "两组人各有多少？", anchor_qid="old-6",
                            anchor_stem="用两个队的人数求相差多少。", observed_work="我用31减18，先算人数差。")
    for evidence_id, sentence in _history_menu(ledger):
        assert sentence.startswith("在之前的[old-6]题中你写道：“")
        link = ClaimLink(0, len(sentence), evidence_id)
        audit = audit_whole_text(sentence, ledger, claim_links=(link,))
        claim, = audit["claims"]
        assert audit["passed"] and claim["qid"] == "old-6" and claim["linked"]
        assert claim["evidence_class"] == "OBSERVED_LEARNER_STEP" and claim["grounding"] == "verbatim_quote"
        assert sentence.split("“")[1].split("”")[0] == ledger.observed_work[claim["source_start"]:claim["source_end"]]
    wrong = sentence.replace("old-6", "now")
    assert not audit_whole_text(wrong, ledger)["passed"]
    extra_method = sentence.replace("你写道", "你先用了列表法并写道")
    assert not audit_whole_text(extra_method, ledger)["passed"]


def test_a_retained_subfactor_instruction_cannot_survive_a_safe_replacement():
    task = factor_task("14×8+7×9")
    question = task.questions()[0]
    with pytest.raises(ValueError):
        task.check_retained("先求14和7的最大公因数。"+question, question)
    task.check_retained("先读题。"+question, question)
