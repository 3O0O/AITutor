"""The source quote does not correct an invalid addition in the current problem."""
from dataclasses import fields

import pytest

from audit.v3_vceg.v3.epistemic_v3 import EvidenceLedger, score_marginal_value, verify_edit_receipt
from audit.v3_vceg.v3.formal_v3.transfer_verify_v3 import TransferCertificate
from audit.v3_vceg.v3.gate1_v3.bridge import text_sha256
from audit.v3_vceg.v3.gate1_v3.eval_v3 import ALWAYS, R
from audit.v3_vceg.v3.gate1_v3.overlap_instruction import check_overlap_instruction, overlap_questions
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import write_candidate
from audit.v3_vceg.v3.gate1_v3.run_io import SMOKE_R5, read


def test_historical_quote_cannot_substitute_for_overlap_decision_on_current_operands():
    row = read(SMOKE_R5 / "checkpoints/observed_work/G0-007.json")
    ledger = EvidenceLedger.from_dict(row["releases"][ALWAYS]["ledger"])
    ctx = dict(row["work_context"], public_stem=ledger.target_stem)
    cert = TransferCertificate(**{f.name: row["formal"]["transfer"][f.name] for f in fields(TransferCertificate)})
    attempts = []

    def ask(stage, system, payload):
        attempts.append(payload)
        assert payload["strategy_replacement"]["authorized_units"] == [0, 1]
        assert all("数了两次" in s["sentence"] for s in payload["evidence_menu"])
        question = ("先把答对第一题的25人和答对第二题的22人相加吗？" if len(attempts) == 1 else
                    payload["overlap_questions"][0])
        return dict(unit=0, operation="REPLACE_UNIT", evidence_index=0, question=question)

    released = write_candidate(ask, "rewrite", "historical", ledger, ctx, operation=cert.operation, transfer_cert=cert)
    assert len(attempts) == 2 and "相加" in attempts[1]["verifier_feedback"]
    assert released["decision"] == "edit", released["reason"]
    hint = released["hint"]
    assert "重复计算" in hint and "25人" in hint and "22人" in hint
    assert "这样可以得到并集" not in hint and "全错" not in hint
    assert released["work_left"]["status"] == "MEANINGFUL_WORK_PRESERVED"
    work = released["projected_work"]
    assert verify_edit_receipt(ledger.cached_b, hint, released["script"], ledger, work, released["edit_receipt"])
    transfer = dict(row["projected_transfer"], candidate_sha256=text_sha256(hint), transfer_receipt_sha256=cert.sha256)
    score = score_marginal_value(hint, ledger.cached_b, row["releases"][R]["hint"], transfer, work,
                                 released["whole_text_audit"])
    assert score["eligible"] and score["score"] >= 0.5


def test_open_question_must_not_be_followed_by_a_claim_of_having_the_union():
    ctx = {"solution_graph": {"steps": []}, "public_facts": {}}
    stem = "图中两组物品有一些是相同的。"
    question, = overlap_questions(ctx, stem)
    check_overlap_instruction(question, "", ctx, stem)
    with pytest.raises(ValueError, match="已求出并集"):
        check_overlap_instruction(question, "这样可以得到并集的人数，再把两题全错的人加回去得到总人数。", ctx, stem)
